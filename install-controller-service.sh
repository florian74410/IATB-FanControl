#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "$(id -u)" -ne 0 ]]; then echo "Exécute avec sudo : sudo bash install-controller-service.sh" >&2; exit 1; fi
install -d -o root -g root -m 0755 /usr/local/lib/iatb-fan /etc/iatb-fan
install -o root -g root -m 0755 "$ROOT/src/iatb_fan_controller.py" /usr/local/lib/iatb-fan/iatb_fan_controller.py
install -o root -g root -m 0755 "$ROOT/scripts/iatb-fan-handover.sh" /usr/local/lib/iatb-fan/iatb-fan-handover.sh
install -o root -g root -m 0644 "$ROOT/systemd/iatb-fan-controller.service" /etc/systemd/system/iatb-fan-controller.service
if [[ ! -e /etc/iatb-fan/curve.json ]]; then install -o root -g root -m 0644 "$ROOT/config/curve.json" /etc/iatb-fan/curve.json; fi
if [[ ! -e /etc/iatb-fan/rules.json ]]; then install -o root -g root -m 0644 "$ROOT/config/rules.json" /etc/iatb-fan/rules.json; fi
if [[ ! -e /etc/iatb-fan/controller.env ]]; then
 cat > /etc/iatb-fan/controller.env <<'EOF'
# Les écritures SMC sont désactivées par défaut.
IATB_FAN_HARDWARE_WRITES=disabled
IATB_FAN_CONFIG_DIR=/etc/iatb-fan
EOF
 chmod 0644 /etc/iatb-fan/controller.env
fi
systemctl daemon-reload
echo "Contrôleur installé en mode lecture seule; mbpfan n'a pas été arrêté."
echo "Lance d'abord les tests : python3 -m unittest discover -s tests -v"
echo "Le transfert matériel reste désactivé dans /etc/iatb-fan/controller.env."
