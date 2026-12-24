#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "$(id -u)" -ne 0 ]]; then
  echo "Exécute ce script avec sudo : sudo bash install-watchdog-service.sh" >&2
  exit 1
fi

install -d -o root -g root -m 0755 /usr/local/lib/iatb-fan
install -o root -g root -m 0755 "$ROOT/src/iatb_fan_watchdog.py" /usr/local/lib/iatb-fan/iatb_fan_watchdog.py
install -o root -g root -m 0644 "$ROOT/systemd/iatb-fan-watchdog.service" /etc/systemd/system/iatb-fan-watchdog.service
systemctl daemon-reload
systemctl enable --now iatb-fan-watchdog.service

echo
echo "Watchdog installé et démarré en lecture seule."
echo "Aucune écriture SMC et aucune désactivation de mbpfan ne sont effectuées."
echo "État : systemctl status iatb-fan-watchdog.service"
echo "Données : sudo cat /run/iatb-fan/watchdog-status.json"
