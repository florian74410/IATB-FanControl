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


## Génération v2 — watchdog (prototype en lecture seule)

La branche `feature/v2-watchdog-service-orchestration` ajoute une première étape de l'architecture de services sans modifier l'interface graphique actuelle.

**Limites de sécurité volontaires :**
- Le watchdog observe `mbpfan.service` et `iatb-fan-controller.service`, puis publie un état JSON.
- Il ne désactive ni ne démarre aucun contrôleur, n'écrit pas dans le SMC et garde le transfert matériel verrouillé.
- Si les deux services sont actifs, il signale un conflit potentiel au lieu d'essayer de corriger la situation.
- Le vrai contrôleur matériel IATB et la reprise automatique ne sont pas encore validés ; cette branche ne doit donc pas être considérée comme un pilotage matériel.

### Test sans installation système

Depuis la racine du dépôt :

```bash
python3 -m unittest discover -s tests -v
python3 src/iatb_fan_watchdog.py --once --status-file /tmp/iatb-fan-watchdog-status.json
cat /tmp/iatb-fan-watchdog-status.json
```

Le relevé ponctuel inspecte les états systemd disponibles et écrit uniquement le fichier de statut indiqué.

### Installation facultative du service de surveillance

```bash
sudo bash install-watchdog-service.sh
systemctl status iatb-fan-watchdog.service --no-pager
sudo cat /run/iatb-fan/watchdog-status.json
```

Désinstaller le prototype :

```bash
sudo systemctl disable --now iatb-fan-watchdog.service
sudo rm -f /etc/systemd/system/iatb-fan-watchdog.service
sudo rm -f /usr/local/lib/iatb-fan/iatb_fan_watchdog.py
sudo systemctl daemon-reload
```

L'installation de ce watchdog ne remplace pas l'application GUI : `iatb-fan-gui` reste la commande habituelle.


## Contrôleur v2 — service préparatoire et garde-fous

La branche ajoute maintenant un backend séparé `src/iatb_fan_controller.py`, des hooks systemd de transfert `scripts/iatb-fan-handover.sh`, un service `iatb-fan-controller.service` et des tests unitaires dédiés.

**Les écritures SMC restent désactivées par défaut.** L'installation copie une configuration indépendante dans `/etc/iatb-fan/`, sans écraser les réglages de la GUI dans le dossier utilisateur. Le service peut d'abord être installé et testé en lecture seule :

```bash
python3 -m py_compile src/*.py
python3 -m unittest discover -s tests -v
sudo bash install-controller-service.sh
systemctl cat iatb-fan-controller.service
systemctl is-active mbpfan.service
```

Le transfert matériel est conditionné à la variable explicite `IATB_FAN_HARDWARE_WRITES=enabled` dans `/etc/iatb-fan/controller.env`. Quand elle est activée, le hook de démarrage vérifie les attributs SMC puis arrête `mbpfan`; le contrôleur refuse d'écrire si `mbpfan` est toujours actif. À l'arrêt du service, le hook remet `fan1_manual` en mode automatique puis démarre et vérifie `mbpfan`.

**Ne pas activer les écritures avant d'avoir exécuté les tests et vérifié le service sur le Mac concerné.** La reprise est gérée par les hooks systemd pour les arrêts traités par systemd ; elle ne peut pas être garantie si le système d'exploitation ou systemd lui-même se bloque, ni si le matériel refuse toute écriture SMC. Le watchdog actuel signale les états mais ne réalise pas encore une récupération indépendante. Le statut du contrôleur est publié dans `/run/iatb-fan/controller-status.json`.
