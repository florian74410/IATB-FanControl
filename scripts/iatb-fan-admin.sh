#!/usr/bin/env bash
set -euo pipefail

ACTION="${1:-}"
USER_CURVE="${2:-}"
USER_RULES="${3:-}"
LIB=/usr/local/lib/iatb-fan
CONFIG=/etc/iatb-fan
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ ! -f "$ROOT/src/iatb_fan_controller.py" ]]; then ROOT="$LIB"; fi

if [[ $EUID -ne 0 ]]; then
  echo "Lance ce script avec les privilèges administrateur." >&2
  exit 1
fi

install_files() {
  install -d -o root -g root -m 0755 "$LIB" "$CONFIG"
  if [[ -f "$ROOT/src/iatb_fan_controller.py" ]]; then
    install -o root -g root -m 0755 "$ROOT/src/iatb_fan_controller.py" "$LIB/iatb_fan_controller.py"
    install -o root -g root -m 0755 "$ROOT/src/iatb_fan_watchdog.py" "$LIB/iatb_fan_watchdog.py"
    install -o root -g root -m 0755 "$ROOT/scripts/iatb-fan-handover.sh" "$LIB/iatb-fan-handover.sh"
    install -o root -g root -m 0644 "$ROOT/systemd/iatb-fan-controller.service" /etc/systemd/system/iatb-fan-controller.service
    install -o root -g root -m 0644 "$ROOT/systemd/iatb-fan-watchdog.service" /etc/systemd/system/iatb-fan-watchdog.service
    install -o root -g root -m 0755 "$ROOT/scripts/iatb-fan-admin.sh" "$LIB/iatb-fan-admin.sh"
  fi
  if [[ -n "$USER_CURVE" && -r "$USER_CURVE" ]]; then install -o root -g root -m 0644 "$USER_CURVE" "$CONFIG/curve.json"; fi
  if [[ -n "$USER_RULES" && -r "$USER_RULES" ]]; then install -o root -g root -m 0644 "$USER_RULES" "$CONFIG/rules.json"; fi
  if [[ ! -e "$CONFIG/curve.json" && -f "$ROOT/config/curve.json" ]]; then install -o root -g root -m 0644 "$ROOT/config/curve.json" "$CONFIG/curve.json"; fi
  if [[ ! -e "$CONFIG/rules.json" && -f "$ROOT/config/rules.json" ]]; then install -o root -g root -m 0644 "$ROOT/config/rules.json" "$CONFIG/rules.json"; fi
  if [[ ! -e "$CONFIG/controller.env" ]]; then
    printf 'IATB_FAN_HARDWARE_WRITES=disabled\nIATB_FAN_CONFIG_DIR=/etc/iatb-fan\n' > "$CONFIG/controller.env"
    chmod 0644 "$CONFIG/controller.env"
  fi
  systemctl daemon-reload
}

set_mode() {
  local mode="$1"
  printf 'IATB_FAN_HARDWARE_WRITES=%s\nIATB_FAN_CONFIG_DIR=/etc/iatb-fan\n' "$mode" > "$CONFIG/controller.env"
  chmod 0644 "$CONFIG/controller.env"
}

case "$ACTION" in
  install|watchdog)
    install_files
    systemctl enable --now iatb-fan-watchdog.service
    if ! systemctl is-active --quiet iatb-fan-controller.service; then systemctl start mbpfan.service; fi
    echo "Watchdog actif. Contrôleur actuel : $(systemctl is-active iatb-fan-controller.service || systemctl is-active mbpfan.service || true)."
    ;;
  iatb)
    install_files
    set_mode enabled
    systemctl enable iatb-fan-controller.service
    if ! systemctl restart iatb-fan-controller.service; then
      set_mode disabled
      systemctl disable iatb-fan-controller.service || true
      systemctl stop iatb-fan-controller.service || true
      systemctl start mbpfan.service || true
      echo "Échec du démarrage IATB : retour demandé à mbpfan." >&2
      exit 1
    fi
    systemctl enable --now iatb-fan-watchdog.service
    systemctl is-active --quiet iatb-fan-controller.service
    if systemctl is-active --quiet mbpfan.service; then
      echo "Conflit : mbpfan est encore actif. Retour vers mbpfan." >&2
      set_mode disabled
      systemctl disable iatb-fan-controller.service || true
      systemctl stop iatb-fan-controller.service || true
      systemctl start mbpfan.service || true
      exit 1
    fi
    echo "IATB pilote maintenant les ventilateurs."
    ;;
  sync)
    install_files
    if systemctl is-active --quiet iatb-fan-controller.service && grep -Eq '^[[:space:]]*IATB_FAN_HARDWARE_WRITES=enabled[[:space:]]*
  *)
    echo "Usage : $0 install|watchdog|iatb|mbpfan|sync [courbe.json] [regles.json]" >&2
    exit 2
    ;;
esac
 "$CONFIG/controller.env"; then
      if ! systemctl restart iatb-fan-controller.service; then
        set_mode disabled
        systemctl disable iatb-fan-controller.service || true
        systemctl stop iatb-fan-controller.service || true
        systemctl start mbpfan.service || true
        echo "Échec de l'application des réglages : retour vers mbpfan." >&2
        exit 1
      fi
    fi
    echo "Réglages IATB synchronisés."
    ;;
  mbpfan)
    install_files
    set_mode disabled
    systemctl disable iatb-fan-controller.service || true
    systemctl stop iatb-fan-controller.service || true
    systemctl start mbpfan.service
    systemctl enable --now iatb-fan-watchdog.service
    systemctl is-active --quiet mbpfan.service
    echo "mbpfan pilote maintenant les ventilateurs."
    ;;
  *)
    echo "Usage : $0 install|watchdog|iatb|mbpfan [courbe.json] [regles.json]" >&2
    exit 2
    ;;
esac
