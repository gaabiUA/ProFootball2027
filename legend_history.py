# -*- coding: utf-8 -*-
"""
11.2.3 -- LÉGENDES d'un club / d'une sélection (onglet « Légendes » des fiches
Club et Nation, cf. report_generator.py).

Comme nation_history.py et coach_history.py, aucun registre supplémentaire
n'est ajouté à la sauvegarde : tout est DÉDUIT de données déjà conservées sur
chaque joueur (actif OU retraité) :
  - `Player.season_history` : une ligne par saison (club, matchs, buts, passes,
    clean sheets, matchs de capitanat, et les mêmes chiffres en sélection) ;
  - `Player.trophy_history` : titres collectifs datés, rattachés à une équipe ;
  - `Player.award_history`  : distinctions individuelles datées, rattachées à
    une équipe (club pour Ballon d'Or / TOTY / compétitions de club, nation
    pour les compétitions de sélection).
Les sauvegardes antérieures n'ont donc de légendes que sur les saisons déjà
enregistrées dans ces historiques.

QU'EST-CE QU'UNE LÉGENDE ?
Un joueur n'est pas une légende « en général » : il l'est POUR une équipe. On
calcule donc, pour chaque couple (joueur, équipe), un SCORE DE LÉGENDE qui
additionne quatre familles de critères, toutes mesurées UNIQUEMENT avec cette
équipe :
  1. Longévité  -- saisons passées sous ses couleurs (+ bonus « homme d'un
                   seul club » pour un fidèle de longue date) ;
  2. Impact     -- matchs joués, buts, passes décisives (clean sheets pour un
                   gardien), matchs avec le brassard de capitaine ;
  3. Palmarès   -- titres collectifs gagnés avec l'équipe, pondérés par leur
                   prestige (Ligue des Champions > championnat > coupe...) ;
  4. Distinctions -- trophées individuels obtenus sous ses couleurs (Ballon
                   d'Or, meilleur buteur, équipe type...).
Un joueur devient « Légende » au-delà d'un seuil de score ET d'un minimum de
saisons (pour qu'un feu de paille couvert de trophées ne soit pas légendaire),
et « Légende immortelle » au-delà du double du seuil.

Tous les barèmes sont des constantes en tête de fichier : pour rendre les
légendes plus rares ou plus fréquentes, ajuster LEGEND_THRESHOLD_* ou les poids.
"""

import player_history

# ---------------------------------------------------------------------------
# Barèmes (modifiables)
# ---------------------------------------------------------------------------

# Seuil de score pour être « Légende » d'un club / d'une sélection, et nombre
# minimal de saisons passées avec cette équipe.
LEGEND_THRESHOLD_CLUB = 100
LEGEND_THRESHOLD_NATION = 80
MIN_SEASONS_CLUB = 5
MIN_SEASONS_NATION = 5
# Au-delà de IMMORTAL_FACTOR x le seuil : « Légende immortelle ».
IMMORTAL_FACTOR = 2.0
# Un joueur sous le seuil mais à au moins cette fraction de celui-ci est listé
# comme « Futur(e) légende » (utile pour voir qui monte, surtout en début de
# simulation quand peu de joueurs atteignent le seuil).
RISING_FRACTION = 0.6
# Nombre maximal de lignes affichées dans l'onglet.
MAX_ROWS = 40

# --- Longévité / impact : points par unité ---
W_SEASON = 3.0
W_MATCH = 0.05
W_GOAL = 0.15
W_ASSIST = 0.10
W_CLEAN_SHEET = 0.10        # gardiens : leurs « buts » sont les clean sheets
W_CAPTAIN_MATCH = 0.05
# Bonus « homme d'un seul club » : un seul club sur toute la carrière et au
# moins ONE_CLUB_MIN_SEASONS saisons.
ONE_CLUB_BONUS = 15.0
ONE_CLUB_MIN_SEASONS = 8

# --- Titres collectifs (clé = compteur Player, cf. player_history) ---
TITLE_POINTS_CLUB = {
    "ucl": 25, "uel": 10, "uecl": 6, "usc": 4,
    "champ": 12, "cupn": 6, "sup_cupn": 2,
}
TITLE_POINTS_NATION = {
    "wc": 50, "euro": 25, "copa_america": 25, "can": 20, "coupe_asie": 15,
    "coupe_oceanie": 8, "nation_league": 10,
}

# v12.6.3 : titres des équipes U21 (sélections : kinds « u21n_<clé> » ; clubs : Championnat U21 / Youth League)
TITLE_POINTS_NATION.update({
    "u21n_wc": 10, "u21n_euro": 6, "u21n_copa": 6, "u21n_can": 5, "u21n_asie": 4, "u21n_oceanie": 2,
    "u21n_jo": 6, "u21n_arab": 3, "u21n_six": 3, "u21n_gold": 3,
})
TITLE_POINTS_CLUB.update({"u21_champ": 3, "youth_league": 6})

# --- Distinctions individuelles (clé = `kind` de award_history) ---
AWARD_POINTS = {
    "bo": 30, "bocaf": 12, "gobo": 8, "toty": 6, "uefam": 10,
    "sdom": 8, "pk": 4, "yas": 10,
}
# Distinctions « de compétition » (meilleur buteur / passeur / joueur / équipe
# type) : poids selon le préfixe, majoré pour les plus grosses compétitions.
_PREFIX_POINTS = {"mb": 4, "mp": 3, "mvp": 5, "totc": 2}
_BIG_COMPETITIONS = {"ucl": 1.5, "wc": 2.0, "euro": 1.5, "copa": 1.2}
DEFAULT_AWARD_POINTS = 2

# Compétitions de SÉLECTION : leurs distinctions comptent pour la nation, les
# autres (championnat, coupes d'Europe, Ballon d'Or...) pour le club.
_SELECTION_SUFFIXES = {"wc", "euro", "copa", "can", "asie", "oceanie", "lnations"}
# v12.6.3 : distinctions des compétitions de sélections U21 (comptent pour « <nation> U21 »)
_SELECTION_SUFFIXES |= set(player_history.U21_SEL_SUFFIXES)

_NON_TEAM = {"Libre", "Retraite", "Suspendu", "Not_Selected", "Free", "Sans club", "", None}


def _is_selection_award(kind):
    parts = str(kind or "").split("_", 1)
    return len(parts) == 2 and parts[0] in _PREFIX_POINTS and parts[1] in _SELECTION_SUFFIXES


def award_points(kind):
    """Points d'une distinction individuelle (cf. AWARD_POINTS / _PREFIX_POINTS)."""
    if kind in AWARD_POINTS:
        return AWARD_POINTS[kind]
    parts = str(kind or "").split("_", 1)
    if len(parts) == 2 and parts[0] in _PREFIX_POINTS:
        return _PREFIX_POINTS[parts[0]] * _BIG_COMPETITIONS.get(parts[1], 1.0)
    return DEFAULT_AWARD_POINTS


def _season_year(label):
    """'2027/2028' -> 2027 (None si illisible)."""
    digits = "".join(ch for ch in str(label or "")[:4] if ch.isdigit())
    return int(digits) if len(digits) == 4 else None


def _new_record(player):
    return {
        "player": player, "seasons": set(), "matches": 0, "goals": 0,
        "assists": 0, "cleans": 0, "captain": 0, "titles": [], "awards": [],
    }


def build_legend_index(players):
    """Agrège, pour chaque équipe, les statistiques de chaque joueur avec elle.

    Renvoie {"club": {équipe: {nom_joueur: fiche}}, "nation": {...}}, où la
    fiche contient seasons (set), matches, goals, assists, cleans, captain,
    titles (liste de dicts trophy_history) et awards (liste de dicts
    award_history). À construire UNE fois par saison puis réutiliser : la
    construction parcourt tous les joueurs (actifs et retraités)."""
    club_idx, nation_idx = {}, {}
    one_club = {}   # nom -> nb de clubs distincts connus (pour le bonus fidélité)

    def rec(idx, team, p):
        return idx.setdefault(team, {}).setdefault(p.name, _new_record(p))

    for p in players or []:
        nation = getattr(getattr(p, "nat", None), "nom", None)
        is_goalkeeper = getattr(getattr(p, "post", None), "zn", None) == "Gardien"
        clubs_seen = set()
        for h in getattr(p, "season_history", None) or []:
            season = h.get("saison")
            club = h.get("club")
            if club not in _NON_TEAM and club != "Suspendu":
                clubs_seen.add(club)
                n = h.get("matchs_joues") or 0
                if n:
                    r = rec(club_idx, club, p)
                    r["seasons"].add(season)
                    r["matches"] += n
                    r["goals"] += h.get("buts") or 0
                    r["assists"] += h.get("passes_decisives") or 0
                    if is_goalkeeper:
                        r["cleans"] += h.get("clean_sheets") or 0
                    r["captain"] += h.get("matchs_capitanat") or 0
            n_nat = h.get("matchs_joues_selection") or 0
            if n_nat and nation:
                r = rec(nation_idx, nation, p)
                r["seasons"].add(season)
                r["matches"] += n_nat
                r["goals"] += h.get("buts_selection") or 0
                r["assists"] += h.get("passes_selection") or 0
                r["captain"] += h.get("matchs_capitanat_selection") or 0
        # v12.6.3 : matchs / buts / passes en SÉLECTION U21 (p.u21n_log, stocké à part de season_history) -> « <nation> U21 »
        for e in getattr(p, "u21n_log", None) or []:
            team_u21 = e.get("equipe")
            if team_u21 and team_u21 not in _NON_TEAM and (e.get("matchs") or 0):
                r = rec(nation_idx, team_u21, p)
                r["seasons"].add(e.get("saison"))
                r["matches"] += e.get("matchs") or 0
                r["goals"] += e.get("buts") or 0
                r["assists"] += e.get("dpas") or 0
        one_club[p.name] = len(clubs_seen)

        for t in player_history.trophy_history_of(p):
            team, kind = t.get("equipe"), t.get("kind")
            if not team or team in _NON_TEAM:
                continue
            # v12.6.3 : titres U21 (sélections « u21n_* » -> nation U21 ; Championnat U21 / Youth League -> club U21)
            if kind in player_history.NATION_TITLE_ATTRS or str(kind).startswith("u21n_"):
                rec(nation_idx, team, p)["titles"].append(t)
            elif kind in player_history.CLUB_TITLE_ATTRS or kind in ("u21_champ", "youth_league"):
                rec(club_idx, team, p)["titles"].append(t)
        for a in player_history.award_history_of(p):
            team = a.get("equipe")
            if not team or team in _NON_TEAM:
                continue
            target = nation_idx if _is_selection_award(a.get("kind")) else club_idx
            rec(target, team, p)["awards"].append(a)

    # Marque les fidèles (un seul club sur toute la carrière connue).
    for team_recs in club_idx.values():
        for name, r in team_recs.items():
            r["one_club"] = one_club.get(name) == 1
    return {"club": club_idx, "nation": nation_idx}


def score_record(r, is_nation):
    """Score de légende d'une fiche (cf. docstring du module) + détail."""
    title_pts = TITLE_POINTS_NATION if is_nation else TITLE_POINTS_CLUB
    seasons = len(r["seasons"])
    longevity = seasons * W_SEASON
    if not is_nation and r.get("one_club") and seasons >= ONE_CLUB_MIN_SEASONS:
        longevity += ONE_CLUB_BONUS
    impact = (r["matches"] * W_MATCH + r["goals"] * W_GOAL + r["assists"] * W_ASSIST
              + r["cleans"] * W_CLEAN_SHEET + r["captain"] * W_CAPTAIN_MATCH)
    honours = sum(title_pts.get(t.get("kind"), 0) for t in r["titles"])
    awards = sum(award_points(a.get("kind")) for a in r["awards"])
    return {
        "longevity": longevity, "impact": impact, "honours": honours,
        "awards": awards, "total": longevity + impact + honours + awards,
    }


def tier_of(score, seasons, is_nation):
    """'immortal' | 'legend' | 'rising' | None selon le score et les saisons."""
    threshold = LEGEND_THRESHOLD_NATION if is_nation else LEGEND_THRESHOLD_CLUB
    min_seasons = MIN_SEASONS_NATION if is_nation else MIN_SEASONS_CLUB
    if score >= threshold and seasons >= min_seasons:
        return "immortal" if score >= threshold * IMMORTAL_FACTOR else "legend"
    if score >= threshold * RISING_FRACTION:
        return "rising"
    return None


def team_legends(index, team_name, is_nation, limit=MAX_ROWS):
    """Légendes (et futures légendes) de `team_name`, meilleur score d'abord.

    Chaque élément : {player, tier, score (dict, cf. score_record), seasons
    (liste triée), first, last, matches, goals, assists, cleans, captain,
    titles, awards}."""
    team_recs = (index.get("nation" if is_nation else "club") or {}).get(team_name) or {}
    out = []
    for r in team_recs.values():
        sc = score_record(r, is_nation)
        tier = tier_of(sc["total"], len(r["seasons"]), is_nation)
        if tier is None:
            continue
        seasons = sorted(r["seasons"], key=lambda s: (_season_year(s) is None, _season_year(s) or 0, str(s)))
        out.append({
            "player": r["player"], "tier": tier, "score": sc, "seasons": seasons,
            "first": seasons[0] if seasons else None, "last": seasons[-1] if seasons else None,
            "matches": r["matches"], "goals": r["goals"], "assists": r["assists"],
            "cleans": r["cleans"], "captain": r["captain"],
            "titles": r["titles"], "awards": r["awards"],
        })
    out.sort(key=lambda e: (-e["score"]["total"], e["player"].name))
    return out[:limit]


# 11.2.5 : légendes d'UN joueur (badges des fiches Joueur et Retraité).
def player_legends(index, player, include_nation=False):
    """Équipes dont `player` est « Légende » ou « Légende immortelle ».

    Renvoie une liste de dicts {team, is_nation, tier, total} triée par tier
    (immortelles d'abord) puis score décroissant. Par défaut seuls les CLUBS
    comptent (`include_nation=True` ajoute les sélections). Les « Prétendants »
    ne sont pas retournés (pas de badge). Le joueur est retrouvé par nom ET
    nation (cf. build_legend_index, indexé par nom)."""
    nation = getattr(getattr(player, "nat", None), "nom", None)
    kinds = [("club", False)] + ([("nation", True)] if include_nation else [])
    out = []
    for key, is_nation in kinds:
        for team, recs in (index.get(key) or {}).items():
            r = recs.get(getattr(player, "name", None))
            if r is None or getattr(getattr(r["player"], "nat", None), "nom", None) != nation:
                continue
            sc = score_record(r, is_nation)
            tier = tier_of(sc["total"], len(r["seasons"]), is_nation)
            if tier in ("legend", "immortal"):
                out.append({"team": team, "is_nation": is_nation, "tier": tier, "total": sc["total"]})
    out.sort(key=lambda e: (e["tier"] != "immortal", -e["total"], e["team"]))
    return out


# ---------------------------------------------------------------------------
# v11.3.6 : RANGS et RECORDS HISTORIQUES d'un joueur (onglet « Palmarès » de la
# fiche Joueur). Même source que les légendes (build_legend_index) : rien n'est
# ajouté à la sauvegarde. Contrairement à player_legends() (clubs seulement,
# légendes confirmées seulement), on renvoie ici CLUBS ET SÉLECTIONS, avec le
# statut « Prétendant » et le rang du joueur dans l'histoire de chaque équipe.
# ---------------------------------------------------------------------------
# v11.3.6 : catégories classées -> (clé, libellé du record, fonction de valeur)
RANK_CATEGORIES = (
    ("score", "Score de légende", lambda r, sc: sc["total"]),
    ("matches", "Matchs", lambda r, sc: r["matches"]),
    ("goals", "Buts", lambda r, sc: r["goals"]),
    ("assists", "Passes décisives", lambda r, sc: r["assists"]),
    ("titles", "Titres collectifs", lambda r, sc: len(r["titles"])),
    ("awards", "Distinctions individuelles", lambda r, sc: len(r["awards"])),
)
# v11.3.6 : un rang n'est signalé que s'il est dans ce top (et la valeur > 0)
RANK_TOP = 10


# v11.3.6 : même nom de joueur = même personne si la nation concorde (cf. player_legends)
def _same_player(rec_player, player):
    return (getattr(getattr(rec_player, "nat", None), "nom", None)
            == getattr(getattr(player, "nat", None), "nom", None))


# v11.3.6 : valeurs de TOUS les joueurs d'une équipe, par catégorie (mises en cache par index)
_TEAM_VALUES_CACHE = {}


def _team_values(index, key, team, is_nation):
    """{catégorie: [valeurs de chaque joueur de l'équipe]} (cache par index)."""
    cache_key = (id(index), key, team)
    if cache_key not in _TEAM_VALUES_CACHE:
        if len(_TEAM_VALUES_CACHE) > 5000:
            _TEAM_VALUES_CACHE.clear()
        values = {cat: [] for cat, _, _ in RANK_CATEGORIES}
        for r in (index.get(key) or {}).get(team, {}).values():
            sc = score_record(r, is_nation)
            for cat, _, fn in RANK_CATEGORIES:
                values[cat].append(fn(r, sc))
        _TEAM_VALUES_CACHE[cache_key] = values
    return _TEAM_VALUES_CACHE[cache_key]


def player_team_standings(index, player, include_nation=True):
    """v11.3.6 : situation historique de `player` dans CHAQUE équipe (club puis
    sélection) où il a un historique.

    Renvoie une liste de dicts {team, is_nation, tier ('immortal'|'legend'|
    'rising'|None), total (score), threshold (seuil Légende), seasons (nb),
    matches, goals, assists, titles, awards, ranks ({catégorie: (rang, nb de
    joueurs de l'équipe)}), n_players}, triée : immortelles, légendes,
    prétendants, puis meilleur score. `ranks` contient TOUTES les catégories
    (rang 1 = meilleur de l'histoire de l'équipe, égalités : même rang)."""
    out = []
    kinds = [("club", False)] + ([("nation", True)] if include_nation else [])
    name = getattr(player, "name", None)
    for key, is_nation in kinds:
        for team, recs in (index.get(key) or {}).items():
            r = recs.get(name)
            if r is None or not _same_player(r["player"], player):
                continue
            sc = score_record(r, is_nation)
            seasons = len(r["seasons"])
            values = _team_values(index, key, team, is_nation)
            mine = {cat: fn(r, sc) for cat, _, fn in RANK_CATEGORIES}
            ranks = {cat: (1 + sum(1 for v in values[cat] if v > mine[cat]), len(values[cat]))
                     for cat in mine}
            # v11.3.6 : nombre d'AUTRES joueurs à égalité exacte (ex æquo), valeur > 0 uniquement
            ties = {cat: (sum(1 for v in values[cat] if v == mine[cat]) - 1) if mine[cat] > 0 else 0
                    for cat in mine}
            out.append({
                "team": team, "is_nation": is_nation,
                "tier": tier_of(sc["total"], seasons, is_nation),
                "total": sc["total"],
                "threshold": LEGEND_THRESHOLD_NATION if is_nation else LEGEND_THRESHOLD_CLUB,
                "seasons": seasons, "matches": r["matches"], "goals": r["goals"],
                "assists": r["assists"], "titles": len(r["titles"]), "awards": len(r["awards"]),
                "ranks": ranks, "ties": ties, "values": mine, "n_players": len(recs),
            })
    order = {"immortal": 0, "legend": 1, "rising": 2, None: 3}
    out.sort(key=lambda e: (e["is_nation"], order[e["tier"]], -e["total"], e["team"]))
    return out
