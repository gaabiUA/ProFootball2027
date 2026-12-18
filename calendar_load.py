# -*- coding: utf-8 -*-
# v13.5.8 : NOUVEAU MODULE -- charge calendaire d'un club (congestion) : rotation et blessures.
"""
calendar_load.py -- v13.5.8 : un club qui enchaîne les matchs (championnat + coupes + Europe) fatigue ses joueurs.

INDICE DE CHARGE (0 à 1) d'une saison de club = nombre de matchs HORS championnat / FULL_LOAD_EXTRA, plafonné à 1 :
  0   -> championnat seul (rien d'autre à jouer) ;   1 -> 28 matchs ou plus en plus du championnat (grosse campagne européenne + coupes).

EFFETS (appliqués par le moteur, cf. players.player_saison) :
  - BLESSURES : le tirage de blessure de chaque joueur du club est majoré de `injury_pct(indice)` points de pourcentage (jusqu'à
    +MAX_INJURY_PCT %), au même titre que le style du coach (Gestionnaire d'hommes) ou la fragilité du joueur (cf. Player.blessure) ;
  - ROTATION : le trait « rotation » du coach est majoré de `rotation_bonus(indice)` (jusqu'à +MAX_ROTATION_BONUS) : les titulaires jouent
    moins de matchs, les remplaçants et la rotation davantage (cf. playing_time.simulate_and_store).
Fonction pure du calendrier du club : on la recalcule à l'affichage (page club) à partir des matchs de la saison, sans rien persister.

`row(matchs, date_of)` fournit la ligne d'affichage (nombre de matchs, indice, libellé, effets, pic de charge et repos moyen quand les dates
des matchs sont connues).
"""
import datetime

# v13.5.8 : réglages
FULL_LOAD_EXTRA = 28         # matchs hors championnat pour une charge maximale
MAX_INJURY_PCT = 20          # majoration maximale du tirage de blessure (en %)
MAX_ROTATION_BONUS = 0.25    # majoration maximale du trait « rotation » du coach (0 à 1)
LABELS = ((0.15, "Légère"), (0.45, "Modérée"), (0.75, "Forte"), (1.01, "Extrême"))


# v13.5.8
def _is_league(comp):
    return (comp or "").startswith("Championnat")


# v13.5.8 : indice de charge (0 à 1) d'après les matchs de la saison (historique de Club ou événements de match : champ "competition")
def index_of(matchs):
    n = len(matchs or [])
    if n == 0:
        return 0.0
    league = sum(1 for m in matchs if _is_league(m.get("competition")))
    extra = max(0, n - league)
    return max(0.0, min(1.0, extra / float(FULL_LOAD_EXTRA)))


# v13.5.8
def injury_pct(idx):
    return round(MAX_INJURY_PCT * max(0.0, min(1.0, idx)), 1)


# v13.5.8
def rotation_bonus(idx):
    return round(MAX_ROTATION_BONUS * max(0.0, min(1.0, idx)), 3)


# v13.7.8 : PRESSION CALENDAIRE MATCH PAR MATCH (0 à 1) -- avant, la rotation ne dépendait que d'un indice de SAISON (rotation_bonus) : les cadres se reposaient
# partout de la même façon. Désormais chaque match d'un club a sa propre pression, qui fait tourner l'effectif PENDANT les périodes chargées :
#   - DENSITÉ : nombre de matchs du club dans les PRESSURE_WINDOW_DAYS jours qui précèdent (match compris). PRESSURE_FREE_MATCHES ou moins : 0 ; +PRESSURE_SPAN : 1.
#     (un match tous les 7 jours = 2 matchs sur 10 jours : aucune pression ; un match tous les 3-4 jours = 3 à 4 matchs : pression 0,5 à 1)
#   - BARRAGES EUROPÉENS : un club qui joue des barrages de coupe d'Europe (compétition « Barrage - ... ») sait qu'il aura une saison très longue : de son 1er barrage jusqu'à
#     BARRAGE_PERIOD_AFTER_DAYS jours après le dernier, la pression est au moins BARRAGE_MIN_PRESSURE.
PRESSURE_WINDOW_DAYS = 10
PRESSURE_FREE_MATCHES = 2
PRESSURE_SPAN = 2.0
BARRAGE_MIN_PRESSURE = 1.0
BARRAGE_PERIOD_AFTER_DAYS = 40


def _is_barrage(comp):
    return (comp or "").startswith("Barrage - ")


# v13.7.8 : liste (une valeur par match, MÊME ORDRE que `matchs`) des pressions calendaires. `matchs` = événements / historique du club (champs "match_id" et
# "competition"), `date_of(match_id)` -> date ISO ou None. Sans dates (calendrier non construit) : toutes à 0, donc aucun changement de comportement.
def pressure(matchs, date_of):
    matchs = list(matchs or [])
    n = len(matchs)
    out = [0.0] * n
    if n == 0 or date_of is None:
        return out
    days = [_day(date_of(m.get("match_id"))) if m.get("match_id") is not None else None for m in matchs]
    for i in range(n):
        if days[i] is None:
            continue
        count = 0
        for j in range(i, -1, -1):
            if days[j] is None:
                continue
            if (days[i] - days[j]).days >= PRESSURE_WINDOW_DAYS:
                break
            count += 1
        out[i] = max(0.0, min(1.0, (count - PRESSURE_FREE_MATCHES) / PRESSURE_SPAN))
    barrage_days = [days[i] for i, m in enumerate(matchs) if days[i] is not None and _is_barrage(m.get("competition"))]
    if barrage_days:
        start, end = min(barrage_days), max(barrage_days) + datetime.timedelta(days=BARRAGE_PERIOD_AFTER_DAYS)
        for i in range(n):
            if days[i] is not None and start <= days[i] <= end:
                out[i] = max(out[i], BARRAGE_MIN_PRESSURE)
    return out


# v13.5.8
def label(idx):
    for limit, lab in LABELS:
        if idx < limit:
            return lab
    return LABELS[-1][1]


# v13.5.8
def _day(iso):
    try:
        return datetime.date.fromisoformat(iso)
    except Exception:
        return None


# v13.5.8 : ligne d'affichage de la charge calendaire d'un club. `matchs` = événements de match de la saison (champs "match_id" et
# "competition") ; `date_of(match_id)` -> date ISO ou None (facultatif : sans dates, pas de pic de charge ni de repos moyen).
def row(matchs, date_of=None):
    matchs = list(matchs or [])
    n = len(matchs)
    league = sum(1 for m in matchs if _is_league(m.get("competition")))
    idx = index_of(matchs)
    out = {"matchs": n, "championnat": league, "autres": n - league, "indice": idx, "label": label(idx),
           "injury_pct": injury_pct(idx), "rotation_bonus": rotation_bonus(idx),
           "pic_14j": None, "pic_debut": None, "pic_fin": None, "repos_moyen": None, "repos_min": None}
    if date_of is None or n < 2:
        return out
    days = sorted(d for d in (_day(date_of(m.get("match_id"))) for m in matchs if m.get("match_id") is not None) if d)
    if len(days) < 2:
        return out
    rests = [(b - a).days for a, b in zip(days, days[1:])]
    out["repos_moyen"] = round(sum(rests) / len(rests), 1)
    out["repos_min"] = min(rests)
    best, i = (0, None, None), 0
    for j in range(len(days)):                     # fenêtre glissante de 14 jours : le plus grand nombre de matchs
        while (days[j] - days[i]).days > 13:
            i += 1
        if j - i + 1 > best[0]:
            best = (j - i + 1, days[i], days[j])
    out["pic_14j"], out["pic_debut"], out["pic_fin"] = best[0], best[1].isoformat(), best[2].isoformat()
    return out
