#!/usr/bin/env python3
"""IATB-FanControl: diagnostic et simulation en lecture seule."""
from __future__ import annotations

import argparse
import curses
import gzip
import json
import logging
import os
import sqlite3
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

VERSION = "0.3.0"
BASE = Path.home() / ".config" / "iatb-fan"
CURVE_PATH = BASE / "curve.json"
RULES_PATH = BASE / "rules.json"
LOG_DIR = Path.home() / ".local" / "state" / "iatb-fan"
LOG_PATH = LOG_DIR / "iatb-fan.log"
REPORT_DIR = Path.home() / "Documents" / "Rapport" / "IA-FanControl"
FAN_SYSFS = Path("/sys/devices/platform/applesmc.768")


def setup_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=LOG_PATH, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")


def read_int(path: Path) -> int | None:
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


def read_cpu_temperature() -> float | None:
    """Lire uniquement coretemp; préférer Package id 0, sinon le cœur le plus chaud."""
    package: list[float] = []
    cores: list[float] = []
    for hwmon in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            if (hwmon / "name").read_text().strip() != "coretemp":
                continue
        except OSError:
            continue
        for label_path in hwmon.glob("temp*_label"):
            try:
                label = label_path.read_text().strip().lower()
                input_path = label_path.with_name(label_path.name.replace("_label", "_input"))
                temp = int(input_path.read_text().strip()) / 1000.0
            except (OSError, ValueError):
                continue
            if "package" in label:
                package.append(temp)
            elif "core" in label:
                cores.append(temp)
    if package:
        return max(package)
    return max(cores) if cores else None


def read_cpu_load() -> float | None:
    def sample() -> tuple[int, int] | None:
        try:
            fields = Path("/proc/stat").read_text().splitlines()[0].split()[1:]
            values = [int(x) for x in fields]
            idle = values[3] + (values[4] if len(values) > 4 else 0)
            return sum(values), idle
        except (OSError, ValueError, IndexError):
            return None

    first = sample()
    if first is None:
        return None
    time.sleep(0.12)
    second = sample()
    if second is None:
        return None
    total_delta = second[0] - first[0]
    idle_delta = second[1] - first[1]
    if total_delta <= 0:
        return None
    return max(0.0, min(100.0, 100.0 * (total_delta - idle_delta) / total_delta))


def read_fan() -> dict[str, int | str | None]:
    try:
        label = (FAN_SYSFS / "fan1_label").read_text().strip()
    except OSError:
        label = "fan1"
    return {
        "label": label,
        "rpm": read_int(FAN_SYSFS / "fan1_input"),
        "min": read_int(FAN_SYSFS / "fan1_min"),
        "max": read_int(FAN_SYSFS / "fan1_max"),
        "output": read_int(FAN_SYSFS / "fan1_output"),
        "manual": read_int(FAN_SYSFS / "fan1_manual"),
    }


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: un objet JSON est attendu.")
    return data


def validate_curve(curve: dict[str, Any]) -> None:
    points = curve.get("points")
    if not isinstance(points, list) or len(points) < 2:
        raise ValueError("La courbe doit contenir au moins deux points.")
    temps: list[float] = []
    for point in points:
        if not isinstance(point, dict):
            raise ValueError("Chaque point doit être un objet.")
        temp, percent = point.get("temp_c"), point.get("percent")
        if not isinstance(temp, (int, float)) or not isinstance(percent, (int, float)):
            raise ValueError("Chaque point doit définir temp_c et percent numériques.")
        if not 0 <= percent <= 100:
            raise ValueError("Les pourcentages doivent être entre 0 et 100.")
        temps.append(float(temp))
    if temps != sorted(temps) or len(set(temps)) != len(temps):
        raise ValueError("Les températures doivent être uniques et croissantes.")


def target_rpm(temp_c: float, curve: dict[str, Any],
               fan_min: int, fan_max: int) -> tuple[float, int, str]:
    validate_curve(curve)
    points = curve["points"]
    if temp_c < points[0]["temp_c"]:
        # En dessous du premier point, la simulation applique le minimum matériel exact.
        return float(points[0]["percent"]), fan_min, points[0].get("name", "P1_MIN")
    if temp_c == points[0]["temp_c"]:
        percent = float(points[0]["percent"])
        segment = points[0].get("name", "P1_MIN")
    elif temp_c >= points[-1]["temp_c"]:
        percent = float(points[-1]["percent"])
        segment = points[-1].get("name", "P4_MAX")
    else:
        percent, segment = 0.0, "interpolation"
        for left, right in zip(points, points[1:]):
            if left["temp_c"] <= temp_c <= right["temp_c"]:
                ratio = (temp_c - left["temp_c"]) / (right["temp_c"] - left["temp_c"])
                percent = float(left["percent"]) + ratio * (float(right["percent"]) - float(left["percent"]))
                segment = f'{left.get("name", "P")} → {right.get("name", "P")}'
                break
    rpm = round(fan_max * percent / 100.0)
    # Zero-RPM non implémenté : la simulation respecte toujours le minimum matériel.
    rpm = max(fan_min, min(fan_max, rpm))
    return percent, rpm, segment


def service_state(unit: str) -> str:
    try:
        result = subprocess.run(["systemctl", "is-active", unit],
                                capture_output=True, text=True, timeout=3, check=False)
        return result.stdout.strip() or result.stderr.strip() or "inconnu"
    except (OSError, subprocess.TimeoutExpired):
        return "inconnu"


def status_data() -> dict[str, Any]:
    fan = read_fan()
    try:
        curve = load_json(CURVE_PATH)
        validate_curve(curve)
        curve_error = None
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        curve, curve_error = {}, str(exc)
    temp = read_cpu_temperature()
    minimum, maximum = int(fan["min"] or 2000), int(fan["max"] or 6200)
    if temp is not None and curve:
        percent, target, segment = target_rpm(temp, curve, minimum, maximum)
    else:
        percent, target, segment = None, None, "indisponible"
    return {"temperature": temp, "load": read_cpu_load(), "fan": fan,
            "percent": percent, "target": target, "segment": segment,
            "mbpfan": service_state("mbpfan"), "curve_error": curve_error}


def record_snapshot(data: dict[str, Any], report_dir: Path = REPORT_DIR,
                    now: datetime | None = None) -> Path:
    """Enregistrer un relevé SQLite et compresser les bases des jours précédents."""
    moment = now or datetime.now().astimezone()
    report_dir.mkdir(parents=True, exist_ok=True)

    # Archiver les bases terminées. Le fichier source n'est supprimé qu'après
    # une compression réussie; un .gz déjà présent n'est jamais écrasé.
    for old_db in sorted(report_dir.glob("iatb-fan-????-??-??.db")):
        try:
            old_day = datetime.strptime(old_db.stem.removeprefix("iatb-fan-"), "%Y-%m-%d").date()
        except ValueError:
            continue
        if old_day >= moment.date():
            continue
        archive = old_db.with_suffix(old_db.suffix + ".gz")
        if archive.exists():
            # Ne jamais écraser une archive existante ni supprimer sa base source.
            continue
        # Compresser vers un fichier temporaire, puis publier l'archive atomiquement.
        # Si la compression est interrompue, la base originale reste intacte.
        temporary_archive = archive.with_name(archive.name + ".tmp")
        try:
            with old_db.open("rb") as source, gzip.open(temporary_archive, "wb") as target:
                shutil.copyfileobj(source, target)
            os.replace(temporary_archive, archive)
            old_db.unlink()
            logging.info("Base journalière archivée : %s", archive)
        finally:
            try:
                temporary_archive.unlink()
            except FileNotFoundError:
                pass

    db_path = report_dir / f"iatb-fan-{moment:%Y-%m-%d}.db"
    fan = data.get("fan", {})
    with sqlite3.connect(db_path, timeout=5) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS samples (
                id INTEGER PRIMARY KEY,
                timestamp TEXT NOT NULL,
                cpu_temp_c REAL,
                cpu_load_pct REAL,
                fan_label TEXT,
                fan_rpm INTEGER,
                fan_min_rpm INTEGER,
                fan_max_rpm INTEGER,
                fan_output_rpm INTEGER,
                fan_manual INTEGER,
                mbpfan_state TEXT,
                curve_percent REAL,
                target_rpm INTEGER,
                curve_segment TEXT,
                curve_error TEXT
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_samples_timestamp ON samples(timestamp)"
        )
        connection.execute("""
            INSERT INTO samples (
                timestamp, cpu_temp_c, cpu_load_pct, fan_label, fan_rpm,
                fan_min_rpm, fan_max_rpm, fan_output_rpm, fan_manual,
                mbpfan_state, curve_percent, target_rpm, curve_segment, curve_error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            moment.isoformat(timespec="seconds"),
            data.get("temperature"), data.get("load"), fan.get("label"),
            fan.get("rpm"), fan.get("min"), fan.get("max"), fan.get("output"),
            fan.get("manual"), data.get("mbpfan"), data.get("percent"),
            data.get("target"), data.get("segment"), data.get("curve_error"),
        ))
    return db_path


def fmt(value: Any, suffix: str = "") -> str:
    return "N/D" if value is None else f"{value}{suffix}"


def cmd_status(_: argparse.Namespace) -> int:
    data = status_data()
    history_path = record_snapshot(data)
    fan = data["fan"]
    temp = round(data["temperature"], 1) if data["temperature"] is not None else None
    load = round(data["load"], 1) if data["load"] is not None else None
    target = round(data["target"]) if data["target"] is not None else None
    print(f"IATB-FanControl {VERSION} — SIMULATION / LECTURE SEULE")
    print(f"CPU              : {fmt(temp, ' °C')}")
    print(f"Charge CPU       : {fmt(load, ' %')}")
    print(f"Ventilateur      : {fan['label']} — {fmt(fan['rpm'], ' tr/min')}")
    print(f"Plage matérielle : {fmt(fan['min'])}–{fmt(fan['max'])} tr/min")
    print(f"Sortie sysfs     : {fmt(fan['output'], ' tr/min')} (non modifiée)")
    print(f"Mode manuel brut : {fmt(fan['manual'])}")
    print(f"Service mbpfan   : {data['mbpfan']}")
    print(f"Point de courbe  : {data['segment']}")
    print(f"Cible simulée    : {fmt(target, ' tr/min')}")
    if data["curve_error"]:
        print(f"Erreur courbe    : {data['curve_error']}")
    print("Historique enregistré :", history_path)
    print("Aucune commande n'a été envoyée au ventilateur.")
    return 0


def cmd_curve_show(_: argparse.Namespace) -> int:
    curve = load_json(CURVE_PATH)
    validate_curve(curve)
    print(json.dumps(curve, ensure_ascii=False, indent=2))
    return 0


def cmd_rules_show(_: argparse.Namespace) -> int:
    print(json.dumps(load_json(RULES_PATH), ensure_ascii=False, indent=2))
    return 0


def cmd_curve_load(args: argparse.Namespace) -> int:
    source = Path(args.file).expanduser().resolve()
    curve = load_json(source)
    validate_curve(curve)
    BASE.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, CURVE_PATH)
    logging.info("Courbe chargée depuis %s", source)
    print(f"Courbe validée et copiée dans {CURVE_PATH}")
    print("Simulation uniquement : aucun réglage matériel modifié.")
    return 0


def cmd_test(_: argparse.Namespace) -> int:
    curve = load_json(CURVE_PATH)
    validate_curve(curve)
    fan = read_fan()
    minimum, maximum = int(fan["min"] or 2000), int(fan["max"] or 6200)
    print("TEST DE COURBE — simulation, aucune écriture sysfs")
    print(f"{'Température':>13}  {'Demande':>9}  {'Cible simulée':>16}")
    for temp in (25, 30, 40, 50, 60, 70, 80, 86, 90):
        percent, rpm, _ = target_rpm(temp, curve, minimum, maximum)
        print(f"{temp:>10} °C  {percent:>8.1f} %  {rpm:>12} tr/min")
    return 0


def cmd_logs(_: argparse.Namespace) -> int:
    if not LOG_PATH.exists():
        print(f"Aucun journal pour le moment : {LOG_PATH}")
        return 0
    print(LOG_PATH.read_text(encoding="utf-8", errors="replace")[-12000:], end="")
    return 0


def cmd_dashboard(_: argparse.Namespace) -> int:
    def draw(screen: Any) -> None:
        curses.curs_set(0)
        screen.nodelay(True)
        while True:
            data = status_data()
            try:
                history_path = record_snapshot(data)
                history_message = f"Historique : {history_path.name}"
            except (OSError, sqlite3.Error) as exc:
                history_message = f"ERREUR HISTORIQUE : {exc}"
                logging.exception("Impossible d'enregistrer le relevé")
            fan = data["fan"]
            temp = round(data["temperature"], 1) if data["temperature"] is not None else None
            load = round(data["load"], 1) if data["load"] is not None else None
            target = round(data["target"]) if data["target"] is not None else None
            lines = [
                f"IATB-FanControl {VERSION} | SIMULATION / LECTURE SEULE",
                "=" * 58,
                f"CPU                 : {fmt(temp, ' °C')}",
                f"Charge CPU          : {fmt(load, ' %')}",
                f"Ventilateur         : {fan['label']} — {fmt(fan['rpm'], ' tr/min')}",
                f"Plage min/max       : {fmt(fan['min'])} / {fmt(fan['max'])} tr/min",
                f"Cible calculée      : {fmt(target, ' tr/min')}",
                f"Point de courbe     : {data['segment']}",
                f"Service mbpfan      : {data['mbpfan']}",
                history_message,
                "",
                "Aucune commande matérielle n'est envoyée.",
                "Rafraîchissement ~1 s — Q pour quitter."
            ]
            screen.erase()
            rows, cols = screen.getmaxyx()
            for index, line in enumerate(lines[:max(0, rows - 1)]):
                try:
                    screen.addnstr(index, 1, line, max(1, cols - 2))
                except curses.error:
                    pass
            screen.refresh()
            if screen.getch() in (ord("q"), ord("Q")):
                return
            time.sleep(0.75)
    try:
        curses.wrapper(draw)
        return 0
    except KeyboardInterrupt:
        return 130


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="iatb-fan",
        description="Surveillance MacBook et simulation de courbe, sans pilotage matériel.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text, handler in [
        ("status", "Afficher les capteurs et la cible simulée", cmd_status),
        ("dashboard", "Mini tableau de bord terminal", cmd_dashboard),
        ("test", "Simuler la courbe à plusieurs températures", cmd_test),
        ("logs", "Afficher le journal local", cmd_logs),
    ]:
        item = sub.add_parser(name, help=help_text)
        item.set_defaults(func=handler)
    curve = sub.add_parser("curve", help="Gérer la courbe")
    curve_sub = curve.add_subparsers(dest="curve_command", required=True)
    show = curve_sub.add_parser("show", help="Afficher la courbe active")
    show.set_defaults(func=cmd_curve_show)
    load = curve_sub.add_parser("load", help="Valider et charger une courbe JSON")
    load.add_argument("file")
    load.set_defaults(func=cmd_curve_load)
    rules = sub.add_parser("rules", help="Afficher les règles")
    rules_sub = rules.add_subparsers(dest="rules_command", required=True)
    rules_show = rules_sub.add_parser("show", help="Afficher les règles actives")
    rules_show.set_defaults(func=cmd_rules_show)
    return parser


def main() -> int:
    setup_logging()
    args = build_parser().parse_args()
    try:
        return int(args.func(args))
    except (OSError, ValueError, sqlite3.Error, json.JSONDecodeError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        logging.exception("Commande échouée")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
