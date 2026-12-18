# -*- coding: utf-8 -*-
"""
11.2.2 -- Historique des SÉLECTIONNEURS / ENTRAÎNEURS d'une équipe (onglet
« Sélectionneur » des fiches Nation et Club, cf. report_generator.py).

Comme nation_history.py, aucun registre supplémentaire n'est ajouté à la
sauvegarde : tout est DÉDUIT de données déjà conservées :
  - `Coach.season_history` (une ligne par saison dirigée : équipe, titres...),
    cf. coaches.record_season_history ;
  - `Player.season_history` (matchs joués par club / en sélection et par saison)
    pour le « joueur le plus utilisé » ;
  - les contextes de saison (`nation_match_events` / `club_match_events`) pour
    le bilan V/N/D de chaque mandat.
L'onglet fonctionne donc sur les sauvegardes existantes ; l'historique ne
remonte toutefois qu'aux saisons où `season_history` des coachs existe.

Un « mandat » (stint) = saisons CONSÉCUTIVES d'un même coach sur une même
équipe ; un coach qui revient après un autre a donc un second mandat.
"""

import re

import nation_history


def _season_year(label):
    """'2027/2028' -> 2027 (None si illisible)."""
    m = re.match(r"\s*(\d{4})", str(label or ""))
    return int(m.group(1)) if m else None


def team_stints(coach_list, team_name, is_nation):
    """Mandats de `team_name`, du plus ancien au plus récent.

    Chaque mandat : {coach, first, last, seasons[], titles[]}.
    `is_nation` sépare sélections et clubs (type de la ligne de saison)."""
    wanted = "selection" if is_nation else "club"
    by_season = {}
    for c in coach_list or []:
        for h in getattr(c, "season_history", None) or []:
            if h.get("equipe") != team_name:
                continue
            if (h.get("type") or "club") != wanted:
                continue
            by_season.setdefault(h.get("saison"), (c, h))
    stints = []
    for season in sorted(by_season, key=lambda s: (_season_year(s) is None, _season_year(s) or 0, str(s))):
        c, h = by_season[season]
        last = stints[-1] if stints else None
        y, ly = _season_year(season), (_season_year(last["last"]) if last else None)
        contiguous = last is not None and y is not None and ly is not None and y - ly <= 1
        if last and last["coach"] is c and contiguous:
            last["last"] = season
            last["seasons"].append(season)
            last["titles"].extend(h.get("titres") or [])
        else:
            stints.append({"coach": c, "first": season, "last": season,
                           "seasons": [season], "titles": list(h.get("titres") or [])})
    return stints


def build_usage_index(players, is_nation):
    """{(équipe, saison): {nom_joueur: matchs}} d'après Player.season_history.

    Clubs : ligne["club"] / "matchs_joues". Sélections : nation du joueur /
    "matchs_joues_selection". À construire UNE fois puis réutiliser."""
    idx = {}
    for p in players or []:
        for h in getattr(p, "season_history", None) or []:
            if is_nation:
                n = h.get("matchs_joues_selection") or 0
                team = getattr(getattr(p, "nat", None), "nom", None)
            else:
                n = h.get("matchs_joues") or 0
                team = h.get("club")
            if not n or not team:
                continue
            slot = idx.setdefault((team, h.get("saison")), {})
            slot[p.name] = slot.get(p.name, 0) + n
    return idx


def most_used_player(index, team_name, seasons):
    """(nom, matchs cumulés sur ces saisons) ou None."""
    total = {}
    for s in seasons:
        for name, n in (index.get((team_name, s)) or {}).items():
            total[name] = total.get(name, 0) + n
    if not total:
        return None
    name = max(total, key=lambda k: (total[k], k))
    return name, total[name]


def stint_record(contexts, team_name, seasons, is_nation):
    """Bilan V/N/D/buts du mandat sur les saisons `seasons` (None si aucun match)."""
    key = "nation_match_events" if is_nation else "club_match_events"
    wanted = set(seasons)
    sub = [ctx for ctx in contexts or [] if ctx.get("season_label") in wanted]
    return nation_history.all_time_summary(sub, team_name, key)
