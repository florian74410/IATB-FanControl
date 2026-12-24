#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
python3 -m unittest discover -s tests -v
python3 src/iatb_fan_watchdog.py --once --status-file "${TMPDIR:-/tmp}/iatb-fan-watchdog-test-$$.json"
echo
echo "Tests terminés. Le watchdog n'a envoyé aucune commande de contrôle matériel."
