# -*- coding: utf-8 -*-
"""
v11.9.2 -- Onglet « Exportateur » de la fiche nation (cf. report_generator.py::_nation_exportateur_page_html).

# v11.9.2 : l'onglet est SIMPLIFIÉ. Il ne contient plus qu'UN classement : les clubs triés selon le nombre de joueurs
# qu'ils ont envoyés en sélection nationale (un joueur compte une fois par club sous les couleurs duquel il a disputé
# au moins un match avec la sélection). Exemple pour la France : PSG - 1 (8 joueurs), Real Madrid - 2 (5 joueurs)...
# Les anciens blocs (pyramide des divisions, classement des nations exportatrices) ont été retirés.

Comme legend_history.py / nation_history.py, AUCUN registre supplémentaire n'est ajouté à la sauvegarde : tout est
DÉDUIT de données déjà conservées :
  - `Player.season_history` : une ligne par saison (club, matchs / buts en sélection) ;
  - les contextes de saison (`context["domestic_leagues"]`) : pays et division de chaque club (affichage seulement).
Les sauvegardes antérieures ont donc un onglet Exportateur sur toutes les saisons déjà enregistrées.
"""

import competition_history

# Clubs sans championnat (joueur libre / retraité) : ne comptent pas comme club.
_NON_CLUB = {"Libre", "Retraite", "Free", "Sans club", None, ""}

# v11.9.2 : nombre de lignes affichées dans le classement (cf. report_generator).
MAX_CLUB_ROWS = 50


# ---------------------------------------------------------------------------
# Localisation des clubs : (pays, niveau) -- sert uniquement au sous-titre « Pays · D1 » du classement
# ---------------------------------------------------------------------------
def _league_country(league_key, detail):
    """Pays d'un championnat : fiche de compétition d'abord, puis libellé « Nom (Pays) »."""
    info = competition_history.COMP_BY_KEY.get(f"champ_{league_key}") or {}
    if info.get("country"):
        return info["country"]
    label = (detail or {}).get("label") or ""
    if " (" in label:
        return label.rpartition(" (")[2].rstrip(")")
    return None


def _walk_league(detail):
    """Itère (niveau, noeud) sur la division 1 puis ses divisions inférieures."""
    level, cur = 1, detail
    while cur:
        yield level, cur
        cur = cur.get("lower_division")
        level += 1


def _node_clubs(node):
    """Noms des clubs d'une division (poule unique ou plusieurs poules)."""
    names = []
    groups = node.get("groups")
    tables = [g.get("table") or [] for g in groups] if groups else [node.get("table") or []]
    for table in tables:
        for row in table:
            if row.get("name"):
                names.append(row["name"])
    return names


def build_locator(contexts):
    """Dernier lieu connu de chaque club : {club: (pays, niveau)} d'après les contextes de saison."""
    latest = {}
    for ctx in contexts or []:
        for lk, detail in (ctx.get("domestic_leagues") or {}).items():
            country = _league_country(lk, detail)
            if not country:
                continue
            for level, node in _walk_league(detail):
                for club in _node_clubs(node):
                    latest[club] = (country, level)
    return latest


# ---------------------------------------------------------------------------
# Index global (un seul passage sur tous les joueurs, mis en cache par l'appelant)
# ---------------------------------------------------------------------------
def _nat_name(p):
    nat = getattr(p, "nat", None)
    return getattr(nat, "nom", None) or (nat if isinstance(nat, str) else None)


def build_index(players, contexts):
    """v11.9.2 : passe unique sur `players` (actifs ET retraités, sans doublon) :
      index["clubs"][nation][club] = {"internationals": set(id), "caps": int, "goals": int}
      index["locator"]             = {club: (pays, niveau)}
    Seules les lignes d'historique où le joueur a RÉELLEMENT joué avec la sélection (matchs_joues_selection > 0)
    comptent : un joueur sélectionné mais jamais entré en jeu n'est pas compté.
    `id` = id(objet joueur) : deux homonymes distincts restent deux joueurs (cf. v11.8.1)."""
    clubs = {}
    for p in players or []:
        nat = _nat_name(p)
        if not nat:
            continue
        pid = id(p)
        for row in getattr(p, "season_history", None) or []:
            club = row.get("club")
            if club in _NON_CLUB:
                continue
            caps = row.get("matchs_joues_selection") or 0
            if caps <= 0:
                continue
            e = clubs.setdefault(nat, {}).setdefault(club, {"internationals": set(), "caps": 0, "goals": 0})
            e["internationals"].add(pid)
            e["caps"] += caps
            e["goals"] += row.get("buts_selection") or 0
    return {"clubs": clubs, "locator": build_locator(contexts)}


# ---------------------------------------------------------------------------
# Classement cumulé des clubs selon les joueurs envoyés en sélection
# ---------------------------------------------------------------------------
def clubs_for_nation(index, nation):
    """v11.9.2 : clubs triés par nombre de joueurs envoyés en sélection (puis sélections cumulées, buts, nom).
    Chaque ligne : {rank, club, country, level, players, caps, goals, abroad}. Les ex æquo partagent le même rang."""
    rows = []
    for club, e in (index["clubs"].get(nation) or {}).items():
        loc = index["locator"].get(club)
        rows.append({
            "club": club,
            "country": loc[0] if loc else None,
            "level": loc[1] if loc else None,
            "players": len(e["internationals"]),
            "caps": e["caps"], "goals": e["goals"],
            "abroad": bool(loc and loc[0] != nation),
        })
    rows.sort(key=lambda r: (-r["players"], -r["caps"], -r["goals"], r["club"]))
    prev, rank = None, 0
    for i, r in enumerate(rows, start=1):
        if r["players"] != prev:      # même nombre de joueurs = même rang
            rank, prev = i, r["players"]
        r["rank"] = rank
    return rows
