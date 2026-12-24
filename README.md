# IATB-FanControl

Petit outil Python 3 (bibliothèque standard uniquement) pour surveiller les températures et simuler une courbe de ventilation sur Linux, notamment MacBookPro8,1. Version actuelle : 0.2.0.

## Sécurité — version initiale

- Mode **simulation / lecture seule** : aucune écriture dans `/sys`.
- `mbpfan` doit rester actif pendant les premiers tests.
- Le zéro RPM est désactivé et non implémenté.
- Une cible calculée n'est pas une garantie du régime réellement obtenu.
- Le pilotage matériel ne sera envisagé qu'après validation et mise en place d'un retour sûr vers `mbpfan`.

## Installation

```bash
bash install.sh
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

Quitter le tableau de bord avec `q`. Le tableau de bord enregistre un relevé à chaque rafraîchissement (environ une fois par seconde). La commande `iatb-fan status` enregistre également un relevé ponctuel.

## Configuration

- `~/.config/iatb-fan/curve.json` : courbe simulée.
- `~/.config/iatb-fan/rules.json` : seuils documentés.
- `~/.local/state/iatb-fan/iatb-fan.log` : journal local.\n- `~/Documents/Rapport/IA-FanControl/iatb-fan-AAAA-MM-JJ.db` : base SQLite quotidienne.\n- `~/Documents/Rapport/IA-FanControl/iatb-fan-AAAA-MM-JJ.db.gz` : archive compressée des journées terminées.

Les pourcentages sont appliqués au maximum nominal puis limités à la plage matérielle constatée. La courbe est interpolée linéairement entre 30, 50, 70 et 86 °C. Sous 30 °C, la cible simulée reste au minimum matériel.

Les bases quotidiennes contiennent l'horodatage, température CPU, charge CPU, RPM mesurés, limites matérielles, valeurs sysfs lues, état de `mbpfan`, pourcentage et RPM simulés, segment de courbe et erreurs de configuration. Au premier relevé d'un nouveau jour, les anciennes bases `.db` sont compressées en `.db.gz`; le fichier original n'est supprimé qu'après une compression réussie. Si une archive portant le même nom existe déjà, elle n'est pas écrasée et la base source est conservée. Aucun service supplémentaire n'est installé : la collecte tourne seulement quand `dashboard` est ouvert, plus les relevés ponctuels de `status`.\n\nLa commande `factory` n'est pas encore présente dans cette version : elle sera ajoutée avec une procédure de restauration vérifiée, afin de ne pas écraser une configuration utilisateur sans confirmation.
