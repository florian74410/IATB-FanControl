#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
CONFIG_DIR="${HOME}/.config/iatb-fan"

mkdir -p "$BIN_DIR" "$CONFIG_DIR"
install -m 0755 "$ROOT/src/iatb_fan.py" "$BIN_DIR/iatb-fan"
for name in curve.json rules.json; do
  if [[ ! -e "$CONFIG_DIR/$name" ]]; then
    install -m 0644 "$ROOT/config/$name" "$CONFIG_DIR/$name"
  else
    echo "Configuration existante conservée : $CONFIG_DIR/$name"
  fi
done

echo
echo "Installation terminée — simulation uniquement."
echo 'Si nécessaire, ajoute ~/.local/bin au PATH :'
echo '  export PATH="$HOME/.local/bin:$PATH"'
echo
echo "Commandes : iatb-fan status | test | dashboard | curve show | rules show"
