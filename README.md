# IATB-FanControl

Petit outil Python 3 pour surveiller les températures et simuler une courbe de ventilation sur Linux, notamment MacBookPro8,1.

## Sécurité — version initiale

- Mode **simulation / lecture seule** : aucune écriture dans `/sys`.
- `mbpfan` doit rester actif pendant les premiers tests.
- Le zéro RPM est désactivé et non implémenté.
- Une cible calculée n'est pas une garantie du régime réellement obtenu.
- Le pilotage matériel ne sera envisagé qu'après validation et mise en place d'un retour sûr vers `mbpfan`.

## Installation

```bash
./install.sh
export PATH="$HOME/.local/bin:$PATH"
```

## Commandes

```bash
iatb-fan status
iatb-fan curve show
iatb-fan rules show
iatb-fan test
iatb-fan dashboard
python3 -m unittest discover -s tests -v
```

Quitter le tableau de bord avec `q`.

## Configuration

- `~/.config/iatb-fan/curve.json` : courbe simulée.
- `~/.config/iatb-fan/rules.json` : seuils documentés.
- `~/.local/state/iatb-fan/iatb-fan.log` : journal local.

Les pourcentages sont appliqués au maximum nominal puis limités à la plage matérielle constatée. La courbe est interpolée linéairement entre 30, 50, 70 et 86 °C. Sous 30 °C, la cible simulée reste au minimum matériel.

La commande `factory` sera ajoutée seulement avec une procédure de restauration vérifiée : il ne faut pas utiliser une restauration automatique qui écraserait une configuration utilisateur sans confirmation.
