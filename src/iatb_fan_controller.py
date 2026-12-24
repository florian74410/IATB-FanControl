#!/usr/bin/env python3
"""IATB-FanControl service controller; hardware writes are explicitly gated."""
from __future__ import annotations
import fcntl, json, os, signal, sys, time
from pathlib import Path
from typing import Any

FAN_DIR = Path(os.environ.get("IATB_FAN_SYSFS", "/sys/devices/platform/applesmc.768"))
CONFIG_DIR = Path(os.environ.get("IATB_FAN_CONFIG_DIR", "/etc/iatb-fan"))
CURVE_FILE = Path(os.environ.get("IATB_FAN_CURVE", str(CONFIG_DIR / "curve.json")))
RULES_FILE = Path(os.environ.get("IATB_FAN_RULES", str(CONFIG_DIR / "rules.json")))
LOCK_FILE = Path("/run/iatb-fan/controller.lock")
STATE_FILE = Path("/run/iatb-fan/controller-status.json")
POLL_SECONDS = 1.0
running = True

def stop_signal(_signum: int, _frame: Any) -> None:
    global running
    running = False

def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()

def read_int(path: Path) -> int:
    return int(read_text(path))

def write_int(path: Path, value: int) -> None:
    with path.open("w", encoding="ascii") as handle:
        handle.write(f"{value}\n")

def cpu_temperature() -> float:
    package, cores = [], []
    for hwmon in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            if read_text(hwmon / "name") != "coretemp":
                continue
        except OSError:
            continue
        for label_path in hwmon.glob("temp*_label"):
            try:
                label = read_text(label_path).lower()
                raw = int(read_text(label_path.with_name(label_path.name.replace("_label", "_input"))))
            except (OSError, ValueError):
                continue
            if raw <= 0:
                continue
            if "package" in label: package.append(raw / 1000.0)
            elif "core" in label: cores.append(raw / 1000.0)
    values = package or cores
    if not values:
        raise RuntimeError("Capteur coretemp indisponible.")
    return max(values)

def cpu_load() -> float:
    def sample():
        values = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
        return sum(values), values[3] + (values[4] if len(values) > 4 else 0)
    total1, idle1 = sample()
    time.sleep(0.12)
    total2, idle2 = sample()
    delta = total2 - total1
    if delta <= 0: raise RuntimeError("Mesure de charge CPU invalide.")
    return max(0.0, min(100.0, 100.0 * (delta - (idle2-idle1)) / delta))

def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict): raise ValueError(f"{path}: objet JSON attendu")
    return value

def curve_target(temp: float, curve: dict[str, Any], minimum: int, maximum: int):
    points = curve.get("points")
    if not isinstance(points, list) or len(points) < 2: raise ValueError("Courbe invalide.")
    temps = [float(p["temp_c"]) for p in points]
    if temps != sorted(temps) or len(set(temps)) != len(temps): raise ValueError("Températures non croissantes.")
    if any(not 0 <= float(p["percent"]) <= 100 for p in points): raise ValueError("Pourcentage hors plage.")
    if curve.get("zero_rpm", {}).get("enabled", False): raise ValueError("ZERO RPM interdit.")
    mode = str(curve.get("interpolation", "linear")).lower()
    if mode not in ("linear", "step"): raise ValueError("Interpolation inconnue.")
    segment = str(points[0].get("name", "P1_MIN"))
    if mode == "step":
        selected = points[0]
        for point in points:
            if temp >= float(point["temp_c"]): selected = point
            else: break
        percent, segment = float(selected["percent"]), str(selected.get("name", "STEP"))
    elif temp <= temps[0]:
        percent = float(points[0]["percent"])
    elif temp >= temps[-1]:
        percent, segment = float(points[-1]["percent"]), str(points[-1].get("name", "P4_MAX"))
    else:
        percent = float(points[0]["percent"])
        for left, right in zip(points, points[1:]):
            if float(left["temp_c"]) <= temp <= float(right["temp_c"]):
                ratio = (temp-float(left["temp_c"]))/(float(right["temp_c"])-float(left["temp_c"]))
                percent = float(left["percent"]) + ratio*(float(right["percent"])-float(left["percent"]))
                segment = f'{left.get("name","P")} -> {right.get("name","P")}'
                break
    # Match the existing application: below the first curve point, use
    # the exact hardware minimum rather than extrapolating its percentage.
    if temp < temps[0]:
        rpm = minimum
    else:
        rpm = max(minimum, min(maximum, round(maximum*percent/100.0)))
    return percent, rpm, segment

class Rules:
    def __init__(self, data):
        if data.get("zero_rpm", {}).get("enabled", False): raise ValueError("ZERO RPM interdit.")
        self.data = data
        self.active = {"low_idle": False, "powerful": False, "thermal_guard": False, "thermal_max": False}
        self.clear_since = {"thermal_guard": None, "thermal_max": None}
    def target(self, temp, load, percent, rpm, minimum, maximum, now):
        for name in self.active:
            if not self.data.get(name, {}).get("enabled", False):
                self.active[name] = False
                if name in self.clear_since: self.clear_since[name] = None
        low, powerful = self.data.get("low_idle", {}), self.data.get("powerful", {})
        if low.get("enabled", False):
            if not self.active["low_idle"] and load < float(low["activate_below_cpu_percent"]): self.active["low_idle"] = True
            elif self.active["low_idle"] and load > float(low["deactivate_above_cpu_percent"]): self.active["low_idle"] = False
        if powerful.get("enabled", False):
            if not self.active["powerful"] and load > float(powerful["activate_above_cpu_percent"]): self.active["powerful"] = True
            elif self.active["powerful"] and load < float(powerful["deactivate_below_cpu_percent"]): self.active["powerful"] = False
        for name in ("thermal_guard", "thermal_max"):
            section = self.data.get(name, {})
            if not section.get("enabled", False): continue
            if not self.active[name] and temp >= float(section["activate_at_celsius"]):
                self.active[name], self.clear_since[name] = True, None
            if self.active[name]:
                if temp < float(section["clear_below_celsius"]):
                    if self.clear_since[name] is None: self.clear_since[name] = now
                    if now-float(self.clear_since[name]) >= float(section.get("clear_after_seconds",10)):
                        self.active[name], self.clear_since[name] = False, None
                else: self.clear_since[name] = None
        action = "CURVE"
        if self.active["thermal_max"]: percent, rpm, action = 100.0, maximum, "THERMAL_MAX"
        elif self.active["thermal_guard"]:
            percent = max(percent, float(self.data["thermal_guard"]["minimum_target_percent"]))
            rpm, action = max(minimum,min(maximum,round(maximum*percent/100))), "THERMAL_GUARD"
        elif self.active["powerful"]:
            percent = float(powerful["target_percent"])
            rpm, action = max(minimum,min(maximum,round(maximum*percent/100))), "POWERFUL"
        elif self.active["low_idle"]:
            rpm = max(minimum,min(maximum,int(low["target_rpm"])))
            percent, action = rpm*100.0/maximum, "LOW_IDLE"
        rpm = max(minimum,min(maximum,int(round(rpm))))
        return percent, rpm, action, [k.upper() for k,v in self.active.items() if v]

def publish_status(data):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    os.chmod(tmp, 0o644)
    os.replace(tmp, STATE_FILE)

def main():
    global running
    hardware = os.environ.get("IATB_FAN_HARDWARE_WRITES", "disabled").lower() == "enabled"
    if not hardware: print("Mode lecture seule : les écritures SMC sont désactivées.", flush=True)
    signal.signal(signal.SIGTERM, stop_signal); signal.signal(signal.SIGINT, stop_signal)
    try:
        minimum, maximum = read_int(FAN_DIR/"fan1_min"), read_int(FAN_DIR/"fan1_max")
        if minimum < 1 or maximum <= minimum: raise RuntimeError(f"Limites SMC invalides : {minimum}..{maximum}")
        curve, rules = load_json(CURVE_FILE), Rules(load_json(RULES_FILE))
        LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOCK_FILE.open("w") as lock:
            try: fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: raise RuntimeError("Un autre contrôleur détient le verrou.")
            if hardware:
                import subprocess
                state = subprocess.run(["systemctl","is-active","mbpfan.service"],capture_output=True,text=True,timeout=3).stdout.strip()
                if state == "active": raise RuntimeError("mbpfan actif : refus d'écrire sur le SMC.")
            while running:
                try:
                    temp, load = cpu_temperature(), cpu_load()
                    percent, rpm, segment = curve_target(temp, curve, minimum, maximum)
                    percent, rpm, action, active_rules = rules.target(temp,load,percent,rpm,minimum,maximum,time.monotonic())
                    if hardware:
                        write_int(FAN_DIR/"fan1_manual",1)
                        write_int(FAN_DIR/"fan1_output",rpm)
                    status = {"schema":1,"version":"2.0.0-controller","timestamp":time.time(),
                      "mode":"hardware" if hardware else "simulation","hardware_writes_enabled":hardware,
                      "temperature_c":temp,"cpu_load_percent":load,"fan_min_rpm":minimum,"fan_max_rpm":maximum,
                      "fan_target_rpm":rpm,"fan_actual_rpm":read_int(FAN_DIR/"fan1_input"),
                      "fan_manual":read_int(FAN_DIR/"fan1_manual"),"curve_percent":round(percent,1),
                      "curve_segment":segment,"action":action,"active_rules":active_rules}
                    publish_status(status); print(json.dumps(status,ensure_ascii=False),flush=True)
                except Exception as exc:
                    if hardware:
                        try: write_int(FAN_DIR/"fan1_manual",1); write_int(FAN_DIR/"fan1_output",maximum)
                        except Exception: pass
                    print(f"ERREUR CONTROLEUR: {exc}",file=sys.stderr,flush=True)
                    return 1
                deadline=time.monotonic()+POLL_SECONDS
                while running and time.monotonic()<deadline: time.sleep(min(.1,max(0,deadline-time.monotonic())))
        return 0
    except Exception as exc:
        print(f"ERREUR CONTROLEUR: {exc}",file=sys.stderr,flush=True); return 1

if __name__ == "__main__": raise SystemExit(main())
