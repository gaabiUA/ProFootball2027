# ProFootball 2027

Simulateur de football en Python : il simule des saisons complètes, de toutes les divisions européennes aux compétitions internationales, et les affiche dans le navigateur.

> Projet personnel en cours, commencé en 2024.

## Ce que fait le projet

- **Simulation saison par saison** : championnats, montées et descentes, coupes nationales, coupes d'Europe, compétitions de sélections (Euro, Coupe du monde, CAN, Copa América…).
- **Monde vivant** : joueurs avec potentiel et progression, contrats, transferts et prêts, centres de formation, équipes réserves et U21, entraîneurs, blessures, rivalités.
- **Historique et récompenses** : palmarès des clubs, records, Ballon d'or, Golden Boy, classements de buteurs.
- **Viewer web local** : un petit serveur Python construit chaque page (saison, club, joueur, compétition) au moment où on l'ouvre, et permet de lancer la saison suivante ou de revenir à une saison précédente.

## Technos

- Python 3 (environ 66 000 lignes réparties en 75 modules)
- SQLite (`profootball.db` : clubs, joueurs, ligues, nations, entraîneurs, rivalités)
- matplotlib pour les graphiques
- HTML, CSS et JavaScript pour les pages du viewer

## Lancer le projet

```bash
pip install -r requirements.txt
python viewer.py
```

Le navigateur s'ouvre sur la page d'accueil. Le bouton « Simuler la saison » lance la simulation. La base d'origine `profootball.db` n'est jamais modifiée : la simulation travaille sur une copie dans `simulation_workdir/`.

## Organisation

- `run_simulation.py` : boucle de simulation, sauvegarde de l'état après chaque saison et retour en arrière
- `viewer.py` : serveur web local qui affiche les résultats
- `match*.py` : moteur de match (déroulé, statistiques, temps forts, animation)
- `saison.py`, `competition*.py`, `promotion_relegation.py` : calendriers et compétitions
- `players.py`, `contracts.py`, `loans.py`, `academy.py`… : gestion des joueurs et des clubs

## Comment je l'ai construit

J'ai conçu le projet, les règles de simulation et la structure de la base de données, et j'ai alimenté les données. Le code a été écrit avec l'aide d'outils d'IA générative, que j'ai pilotés : découpage en modules, rédaction des demandes, tests et correction des résultats.

## Prochaines étapes

- [ ] Ajouter des captures d'écran du viewer à ce README
- [ ] Nettoyer les scripts ponctuels (`fix_*`, `generated_leagues_*`)

---
Gabriel Frouard – étudiant en BUT Informatique, IUT de La Rochelle
