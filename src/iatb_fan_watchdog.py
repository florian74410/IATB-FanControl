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
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

VERSION = "2.1.0"
STATE_DIR = Path("/run/iatb-fan")
STATE_FILE = STATE_DIR / "watchdog-status.json"
ENV_FILE = Path("/etc/iatb-fan/controller.env")
POLL_SECONDS = 2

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


def hardware_writes_enabled() -> bool:
    try:
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if line.strip() == "IATB_FAN_HARDWARE_WRITES=enabled":
                return True
    except OSError:
        pass
    return False


def collect_status(runner: Callable = subprocess.run) -> dict:
    mbpfan = systemd_state("mbpfan.service", runner)
    controller = systemd_state("iatb-fan-controller.service", runner)
    writes_enabled = hardware_writes_enabled()
    recovery_attempted = False
    if mbpfan == "inactive" and (controller == "inactive" or not writes_enabled):
        try:
            runner(["systemctl", "start", "mbpfan.service"],
                   capture_output=True, text=True, timeout=10, check=False)
            recovery_attempted = True
            mbpfan = systemd_state("mbpfan.service", runner)
            controller = systemd_state("iatb-fan-controller.service", runner)
        except (OSError, subprocess.TimeoutExpired):
            pass
    writes_enabled = hardware_writes_enabled()
    selected = "unknown"
    message = "Aucun contrôleur confirmé actif."
    if mbpfan == "active" and controller == "active":
        selected = "conflict"
        message = "CONFLIT : mbpfan et IATB sont actifs simultanément."
    elif controller == "active" and writes_enabled and mbpfan != "active":
        selected = "iatb"
        message = "IATB pilote les ventilateurs."
    elif mbpfan == "active" and controller != "active":
        selected = "mbpfan"
        message = "mbpfan pilote les ventilateurs."
    elif controller == "active" and not writes_enabled:
        selected = "unknown"
        message = "Le service IATB est lancé mais les écritures matérielles sont désactivées."
    elif mbpfan != "active" and controller != "active":
        message = "ATTENTION : aucun contrôleur actif."
    return {
        "schema": 1,
        "version": VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "requested_mode": "hardware" if selected == "iatb" else "mbpfan" if selected == "mbpfan" else "unknown",
        "hardware_writes_enabled": bool(writes_enabled and selected == "iatb"),
        "controller": selected,
        "services": {
            "mbpfan.service": mbpfan,
            "iatb-fan-controller.service": controller,
        },
        "handover_ready": selected == "iatb",
        "recovery_attempted": recovery_attempted,
        "message": message if not recovery_attempted or mbpfan == "active" else "ATTENTION : aucun contrôleur actif et la reprise mbpfan a échoué.",
    }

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
