# IATB-FanControl

Petit outil Python 3 (bibliothèque standard uniquement) pour surveiller les températures et simuler une courbe de ventilation sur Linux, notamment MacBookPro8,1. Version actuelle : 0.5.0.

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

## Interface graphique

Lancer l’interface responsive avec `iatb-fan-gui`. Elle affiche un compte-tours simulé de 0 à 7000 RPM, la vitesse mesurée en lecture seule, la température CPU (0–120 °C), la charge CPU, la règle appliquée, les rapports SQLite et les réglages. Le sélecteur inférieur permet de passer entre `LINEAR` et `STEP`, de charger un fichier de courbe JSON ou des règles JSON. Les configurations remplacées sont sauvegardées avec un suffixe daté. Tkinter utilise la bibliothèque standard Python.

Deux profils intégrés :
- `config/curve.json` : profil `LINEAR`, quatre points de référence et interpolation linéaire.
- `config/curve-step.json` : profil `STEP`, consigne minimale de 2000 RPM jusqu’à 39 °C, 50 % à partir de 40 °C, 70 % à partir de 70 °C et 100 % à partir de 86 °C.

Le profil STEP utilise une consigne constante entre les seuils. Les deux profils restent soumis aux règles prioritaires et à la simulation en lecture seule.

## Commandes

```bash
iatb-fan-gui
iatb-fan status
iatb-fan curve show
iatb-fan rules show
iatb-fan test
iatb-fan dashboard
python3 -m unittest discover -s tests -v
```

Quitter le tableau de bord avec `q`. Le tableau de bord enregistre un relevé à chaque rafraîchissement (environ une fois par seconde). La commande `iatb-fan status` enregistre également un relevé ponctuel.


## Moteur de règles (simulation uniquement)

Le tableau de bord évalue les règles à chaque rafraîchissement et affiche la règle appliquée ainsi que les drapeaux actifs. Elles modifient uniquement la cible calculée, jamais la vitesse réelle du ventilateur.

Priorité : **THERMAL_MAX > THERMAL_GUARD > POWERFUL > LOW_IDLE > CURVE**.

- **LOW_IDLE** : sous 20 % de charge CPU, cible minimale matérielle (2000 tr/min par défaut); désactivation au-dessus de 25 %.
- **POWERFUL** : au-dessus de 90 % de charge, cible de 85 % du maximum; désactivation sous 80 %.
- **THERMAL_GUARD** : activation à 70 °C; demande au moins 70 %; effacement après 10 secondes continues sous 65 °C.
- **THERMAL_MAX** : activation à 86 °C; demande 100 %; effacement après 10 secondes continues sous 82 °C.
- **ZERO RPM** : désactivé et explicitement refusé par le chargeur de règles.

Les états thermiques restent en mémoire pendant la session du tableau de bord. Une commande status ponctuelle commence une nouvelle évaluation et ne remplace pas l'historique de la session interactive. Les colonnes rule_action et active_rules sont ajoutées automatiquement aux anciennes bases SQLite lors de leur prochaine écriture.

## Configuration

- `~/.config/iatb-fan/curve.json` : courbe simulée active.
- `~/.config/iatb-fan/profiles/` : profils LINEAR et STEP intégrés.
- `~/.config/iatb-fan/rules.json` : seuils documentés.
- `~/.local/state/iatb-fan/iatb-fan.log` : journal local.
- `~/Documents/Rapport/IA-FanControl/iatb-fan-AAAA-MM-JJ.db` : base SQLite quotidienne.
- `~/Documents/Rapport/IA-FanControl/iatb-fan-AAAA-MM-JJ.db.gz` : archive compressée des journées terminées.

Les pourcentages sont appliqués au maximum nominal puis limités à la plage matérielle constatée. Références de la courbe : 30 °C = 35 %, 50 °C = 50 %, 70 °C = 70 %, 86 °C = 100 %. La courbe est interpolée linéairement entre ces points. Sous 30 °C, la cible simulée reste au minimum matériel.

Les bases quotidiennes contiennent l'horodatage, température CPU, charge CPU, RPM mesurés, limites matérielles, valeurs sysfs lues, état de `mbpfan`, pourcentage et RPM simulés, segment de courbe et erreurs de configuration. Au premier relevé d'un nouveau jour, les anciennes bases `.db` sont compressées en `.db.gz`; le fichier original n'est supprimé qu'après une compression réussie. Si une archive portant le même nom existe déjà, elle n'est pas écrasée et la base source est conservée. Aucun service supplémentaire n'est installé : la collecte tourne seulement quand `dashboard` est ouvert, plus les relevés ponctuels de `status`.

La commande `factory` n'est pas encore présente dans cette version : elle sera ajoutée avec une procédure de restauration vérifiée, afin de ne pas écraser une configuration utilisateur sans confirmation.
