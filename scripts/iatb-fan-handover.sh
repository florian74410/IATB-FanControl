#!/usr/bin/env bash
set -euo pipefail
ACTION="${1:-}"
ENV_FILE=/etc/iatb-fan/controller.env
FAN_DIR=/sys/devices/platform/applesmc.768
if [[ $EUID -ne 0 ]]; then echo "Ce script doit être exécuté en root." >&2; exit 1; fi
hardware_enabled=0
if [[ -r "$ENV_FILE" ]] && grep -Eq '^[[:space:]]*IATB_FAN_HARDWARE_WRITES=enabled[[:space:]]*$' "$ENV_FILE"; then hardware_enabled=1; fi
case "$ACTION" in
 start)
  if (( hardware_enabled == 0 )); then logger -t iatb-fan-handover "Lecture seule : mbpfan reste actif."; exit 0; fi
  for attr in fan1_input fan1_min fan1_max fan1_output fan1_manual; do [[ -r "$FAN_DIR/$attr" ]] || { echo "Attribut SMC absent : $attr" >&2; exit 1; }; done
  [[ -w "$FAN_DIR/fan1_output" && -w "$FAN_DIR/fan1_manual" ]] || { echo "Attributs SMC non inscriptibles." >&2; exit 1; }
  min="$(cat "$FAN_DIR/fan1_min")"; max="$(cat "$FAN_DIR/fan1_max")"
  [[ "$min" =~ ^[0-9]+$ && "$max" =~ ^[0-9]+$ && "$min" -ge 1 && "$max" -gt "$min" ]] || { echo "Limites SMC invalides." >&2; exit 1; }
  systemctl stop mbpfan.service
  for _ in {1..50}; do state="$(systemctl is-active mbpfan.service || true)"; [[ "$state" != active ]] && break; sleep .1; done
  if systemctl is-active --quiet mbpfan.service; then systemctl start mbpfan.service || true; echo "Arrêt mbpfan non confirmé." >&2; exit 1; fi
  logger -t iatb-fan-handover "mbpfan arrêté; transfert exclusif préparé."
  ;;
 stop)
  if (( hardware_enabled == 1 )) && [[ -w "$FAN_DIR/fan1_manual" ]]; then printf '0\n' > "$FAN_DIR/fan1_manual" || true; fi
  systemctl start mbpfan.service
  for _ in {1..50}; do systemctl is-active --quiet mbpfan.service && break; sleep .1; done
  if ! systemctl is-active --quiet mbpfan.service; then logger -p user.crit -t iatb-fan-handover "ÉCHEC reprise mbpfan"; echo "CRITIQUE : mbpfan ne s'est pas réactivé." >&2; exit 1; fi
  logger -t iatb-fan-handover "mbpfan actif après transfert retour."
  ;;
 *) echo "Usage: $0 start|stop" >&2; exit 2 ;;
esac
