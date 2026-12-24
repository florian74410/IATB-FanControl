#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
CONFIG_DIR="${HOME}/.config/iatb-fan"

mkdir -p "$BIN_DIR" "$CONFIG_DIR"
install -m 0755 "$ROOT/src/iatb_fan.py" "$BIN_DIR/iatb-fan"
CORE_LIB_DIR="${HOME}/.local/lib/iatb-fan"
mkdir -p "$CORE_LIB_DIR"
install -m 0644 "$ROOT/src/iatb_fan.py" "$CORE_LIB_DIR/iatb_fan.py"
install -m 0755 "$ROOT/src/iatb_fan_gui.py" "$BIN_DIR/iatb-fan-gui"
for name in curve.json rules.json; do
  if [[ ! -e "$CONFIG_DIR/$name" ]]; then
    install -m 0644 "$ROOT/config/$name" "$CONFIG_DIR/$name"
  else
    echo "Configuration existante conservée : $CONFIG_DIR/$name"
  fi
done

PROFILE_DIR="$CONFIG_DIR/profiles"
mkdir -p "$PROFILE_DIR"
install -m 0644 "$ROOT/config/curve.json" "$PROFILE_DIR/curve-linear.json"
install -m 0644 "$ROOT/config/curve-step.json" "$PROFILE_DIR/curve-step.json"

echo
echo "Installation terminée — simulation uniquement."
echo 'Si nécessaire, ajoute ~/.local/bin au PATH :'
echo '  export PATH="$HOME/.local/bin:$PATH"'
echo
echo "Commandes : iatb-fan-gui | iatb-fan status | test | dashboard | curve show | rules show"
