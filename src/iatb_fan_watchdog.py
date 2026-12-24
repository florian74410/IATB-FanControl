#!/usr/bin/env python3
"""IATB-FanControl v2 watchdog prototype.

This first generation deliberately observes services and publishes status only.
It never writes to AppleSMC and never stops mbpfan. Hardware handover is blocked
until the controller backend and recovery path have been validated on-device.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

VERSION = "2.0.0-prototype"
STATE_DIR = Path("/run/iatb-fan")
STATE_FILE = STATE_DIR / "watchdog-status.json"
POLL_SECONDS = 2
SERVICES = ("mbpfan.service", "iatb-fan-controller.service")


def systemd_state(unit: str, runner: Callable = subprocess.run) -> str:
    """Return systemd's observed state; failures are explicit, never assumed inactive."""
    try:
        result = runner(
            ["systemctl", "is-active", unit],
            capture_output=True, text=True, timeout=3, check=False,
        )
        value = (result.stdout or result.stderr).strip().lower()
        return value or "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"


def collect_status(runner: Callable = subprocess.run) -> dict:
    mbpfan = systemd_state("mbpfan.service", runner)
    controller = systemd_state("iatb-fan-controller.service", runner)
    watchdog = {
        "schema": 1,
        "version": VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "requested_mode": "simulation",
        "hardware_writes_enabled": False,
        "controller": "mbpfan" if mbpfan == "active" else "unknown",
        "services": {
            "mbpfan.service": mbpfan,
            "iatb-fan-controller.service": controller,
        },
        "handover_ready": False,
        "message": (
            "Surveillance en lecture seule : mbpfan reste maître. "
            "Le transfert matériel est verrouillé jusqu'à validation du contrôleur."
        ),
    }
    # Two active services is surfaced as a conflict even though this prototype
    # never attempts to change either service.
    if mbpfan == "active" and controller == "active":
        status["message"] = (
            "CONFLIT POTENTIEL : mbpfan et le contrôleur IATB sont actifs. "
            "Aucune action automatique n'a été effectuée."
        )
        status["controller"] = "conflict"
    elif mbpfan != "active":
        status["message"] = (
            "ATTENTION : mbpfan n'est pas confirmé actif. "
            "Ce prototype n'effectue aucune bascule automatique."
        )
    return status


def publish_status(status: dict, state_file: Path = STATE_FILE) -> None:
    """Atomically publish a status document; retain no partial JSON on interruption."""
    state_file.parent.mkdir(parents=True, exist_ok=True)
    temporary = state_file.with_name(state_file.name + f".tmp-{os.getpid()}")
    try:
        temporary.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        os.chmod(temporary, 0o644)
        os.replace(temporary, state_file)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def run_loop(once: bool = False, state_file: Path = STATE_FILE,
             runner: Callable = subprocess.run, sleep: Callable = time.sleep) -> int:
    while True:
        status = collect_status(runner)
        try:
            publish_status(status, state_file)
        except OSError as exc:
            print(f"Erreur de publication du statut : {exc}", file=sys.stderr)
            return 1
        print(json.dumps(status, ensure_ascii=False), flush=True)
        if once:
            return 0
        sleep(POLL_SECONDS)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="IATB-FanControl watchdog v2 (surveillance seule, sans écriture SMC)"
    )
    parser.add_argument("--once", action="store_true", help="faire un relevé puis quitter")
    parser.add_argument("--status-file", type=Path, default=STATE_FILE,
                        help="fichier de statut (option de test)")
    args = parser.parse_args(argv)
    return run_loop(once=args.once, state_file=args.status_file)


if __name__ == "__main__":
    raise SystemExit(main())
