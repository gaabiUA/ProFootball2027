# -*- coding: utf-8 -*-
"""
v11.6.0 -- Historique et RECORDS des COMPÉTITIONS (coupes d'Europe et compétitions de sélections), pour la fiche
« Compétition » (onglets Aperçu / Records joueurs / Records équipes / Titres, cf. report_generator.py::_COMP_TABS)
et pour les records affichés sur les fiches Joueur (onglet Palmarès).

Comme nation_history.py / coach_history.py, AUCUN registre supplémentaire n'est ajouté à la sauvegarde : tout est
DÉDUIT de données déjà conservées :
  - les contextes de saison (`history` + contexte courant) : vainqueur / finaliste / détail de chaque édition
    (ucl_detail, uel_detail, uecl_detail, usc, national_competitions) et les matchs réellement joués
    (club_match_events / nation_match_events : buteurs, passeurs, composition de chaque match) ;
  - Player.season_history (âge du joueur à chaque saison -> plus jeune / plus vieux buteur) ;
  - Player.trophy_history / Coach.trophy_history (titres par joueur / par entraîneur).
Les fiches fonctionnent donc aussi sur les sauvegardes existantes, sans migration ; l'historique ne remonte qu'aux
saisons dont le contexte est encore conservé.

Ce module est PUR (aucun import du moteur) : il se teste avec de simples dicts.

Adaptations par rapport à un championnat (une compétition de coupe n'a pas de « saison de championnat ») :
  - « record de points en une saison de championnat » -> points en PHASE DE LIGUE (coupes d'Europe, Océanie, Ligue des
    Nations) ou en PHASE DE GROUPES (Coupe du Monde, Euro, Copa América, CAN, Coupe d'Asie) ;
  - les records de buts d'une équipe par édition ne comptent que les équipes ayant disputé au moins `min_matches`
    matchs (sinon un club éliminé en 2 matchs détiendrait tous les « plus faibles »).
"""

import re

from league_registry import LEAGUE_INFO   # v11.8.0 : championnats (clé, nom, pays)

# ---------------------------------------------------------------------------
# Registre des compétitions
# ---------------------------------------------------------------------------
# key          : identifiant stable (slug des pages : comp_apercu/<key>.html...)
# title        : nom affiché
# event        : étiquette posée sur les matchs (cf. saison.py / nations.py)
# scope        : "club" (club_match_events) ou "nation" (nation_match_events)
# detail_key   : clé du contexte portant le détail d'une édition (coupes d'Europe) ; None sinon
# winner_key   : clé du contexte portant (vainqueur, finaliste) ; None pour les sélections
# nat_label    : libellé dans context["national_competitions"] (sélections) ; None sinon
# player_kind  : compteur de titre côté JOUEUR (cf. player_history.py : attention, "usc" = Supercoupe d'Europe)
# coach_kind   : « kind » de titre côté ENTRAÎNEUR (cf. coaches.py : "sup_cupn" = Supercoupe d'Europe)
# min_matches  : matchs minimum d'une équipe sur une édition pour entrer dans les records « plus faible » (None = pas de
#                record par édition : compétition à match unique)
# phase        : libellé de la phase qui distribue des points (None si aucune)
# cadence      : v11.6.0 : années entre deux éditions (coupes d'Europe : 1 ; Coupe du Monde et coupes continentales : 4 ;
#                Ligue des Nations : 2, cf. nations.py::national) -- sert aux séries de titres CONSÉCUTIFS
COMPETITIONS = [
    {"key": "ucl", "title": "Ligue des Champions", "event": "Ligue des Champions", "scope": "club",
     "detail_key": "ucl_detail", "winner_key": "ucl", "nat_label": None, "player_kind": "ucl", "coach_kind": "ucl",
     "min_matches": 6, "phase": "phase de ligue", "family": "Europe", "cadence": 1},   # v11.6.0 : 8 -> 6 (phase de ligue complète : 6 matchs)
    {"key": "uel", "title": "Ligue Europa", "event": "Ligue Europa", "scope": "club",
     "detail_key": "uel_detail", "winner_key": "uel", "nat_label": None, "player_kind": "uel", "coach_kind": "uel",
     "min_matches": 6, "phase": "phase de ligue", "family": "Europe", "cadence": 1},   # v11.6.0 : 8 -> 6
    {"key": "uecl", "title": "Ligue Europa Conférence", "event": "Ligue Europa Conférence", "scope": "club",
     "detail_key": "uecl_detail", "winner_key": "uecl", "nat_label": None, "player_kind": "uecl", "coach_kind": "uecl",
     "min_matches": 6, "phase": "phase de ligue", "family": "Europe", "cadence": 1},
    {"key": "usc", "title": "Supercoupe d'Europe", "event": "Supercoupe d'Europe (UEFA Super Cup)", "scope": "club",   # v11.6.0 : étiquette réelle (saison.py::last_match)
     "detail_key": "usc_detail", "winner_key": "usc", "nat_label": None, "player_kind": "usc", "coach_kind": "sup_cupn",   # v11.6.2 : usc_detail (finale, barrage, compositions)
     "min_matches": None, "phase": None, "family": "Europe", "cadence": 1},
    {"key": "wc", "title": "Coupe du Monde", "event": "Coupe du Monde", "scope": "nation",
     "detail_key": None, "winner_key": None, "nat_label": "Coupe du Monde", "player_kind": "wc", "coach_kind": "wc",
     "min_matches": 3, "phase": "phase de groupes", "family": "Sélections", "cadence": 4},
    {"key": "euro", "title": "Euro", "event": "Euro", "scope": "nation",
     "detail_key": None, "winner_key": None, "nat_label": "Euro", "player_kind": "euro", "coach_kind": "euro",
     "min_matches": 3, "phase": "phase de groupes", "family": "Sélections", "cadence": 4},
    {"key": "copa", "title": "Copa América", "event": "Copa América", "scope": "nation",
     "detail_key": None, "winner_key": None, "nat_label": "Copa América", "player_kind": "copa_america",
     "coach_kind": "copa_america", "min_matches": 3, "phase": "phase de groupes", "family": "Sélections", "cadence": 4},
    {"key": "can", "title": "Coupe d'Afrique des Nations", "event": "Coupe d'Afrique des Nations", "scope": "nation",
     "detail_key": None, "winner_key": None, "nat_label": "Coupe d'Afrique des Nations", "player_kind": "can",
     "coach_kind": "can", "min_matches": 3, "phase": "phase de groupes", "family": "Sélections", "cadence": 4},
    {"key": "asie", "title": "Coupe d'Asie des Nations", "event": "Coupe d'Asie des Nations", "scope": "nation",
     "detail_key": None, "winner_key": None, "nat_label": "Coupe d'Asie des Nations", "player_kind": "coupe_asie",
     "coach_kind": "coupe_asie", "min_matches": 3, "phase": "phase de groupes", "family": "Sélections", "cadence": 4},
    {"key": "oceanie", "title": "Coupe d'Océanie", "event": "Coupe d'Océanie", "scope": "nation",
     "detail_key": None, "winner_key": None, "nat_label": "Coupe d'Océanie", "player_kind": "coupe_oceanie",
     "coach_kind": "coupe_oceanie", "min_matches": 3, "phase": "phase de ligue", "family": "Sélections", "cadence": 4},
    {"key": "nlr", "title": "Ligue des Nations (UEFA)", "event": "UEFA Nations League", "scope": "nation",
     "detail_key": None, "winner_key": None, "nat_label": "UEFA Nations League", "player_kind": "nation_league",
     "coach_kind": "nation_league", "min_matches": 1, "phase": "groupes de la Ligue A", "family": "Sélections", "cadence": 2},   # v11.6.0 : tournoi final seul (1 à 3 matchs)
]
# v11.8.0 : un championnat national (division 1) = une compétition « kind = league », même fiche à 4 onglets que les coupes.
#   - key « champ_<clé du championnat> » (ex. champ_pl) ; title « <nom> (<pays>) » (plusieurs championnats portent le même
#     nom : « Premier League » en Angleterre et à Malte...) ;
#   - édition = classement final de la division 1 (context["domestic_leagues"][<clé>]["table"]) : champion = 1er, « finaliste » =
#     vice-champion, « demis » = 3e place ; la phase qui distribue des points est le championnat entier ;
#   - les matchs sont étiquetés « Championnat » pour TOUTES les divisions du monde : on les rattache à un championnat grâce au
#     classement de la saison (équipe présente dans la division 1 de ce championnat cette saison-là), cf. _champ_team_map ;
#   - pas de compteur de titre dédié (« champ » est commun à tous les championnats) : les titres de joueurs / d'entraîneurs sont
#     rattachés à un championnat via (saison, équipe championne) de l'édition, cf. build_stats ;
#   - min_matches : calculé dans build_stats (taille de la division - 1, soit au moins un tour complet).
for _lk, _lname, _lcountry in LEAGUE_INFO:
    COMPETITIONS.append({"key": f"champ_{_lk}", "title": f"{_lname} ({_lcountry})", "event": "Championnat", "scope": "club",
                         "kind": "league", "league_key": _lk, "country": _lcountry,
                         "detail_key": None, "winner_key": None, "nat_label": None, "player_kind": None, "coach_kind": None,
                         "min_matches": None, "phase": "championnat", "family": "Championnat", "cadence": 1})
COMP_BY_KEY = {c["key"]: c for c in COMPETITIONS}
# v11.8.0 : les championnats sont exclus de ces index (player_kind / coach_kind None, étiquette « Championnat » commune)
_BY_PLAYER_KIND = {c["player_kind"]: c["key"] for c in COMPETITIONS if c.get("player_kind")}
_BY_COACH_KIND = {c["coach_kind"]: c["key"] for c in COMPETITIONS if c.get("coach_kind")}
_BY_NAT_LABEL = {c["nat_label"]: c["key"] for c in COMPETITIONS if c["nat_label"]}
_KEYS_BY_EVENT = {"club": {}, "nation": {}}
for _c in COMPETITIONS:
    if _c.get("kind") == "league":   # v11.8.0
        continue
    _KEYS_BY_EVENT[_c["scope"]][_c["event"]] = _c["key"]


def is_league(comp):
    """v11.8.0 : True pour la fiche d'un championnat national (et non d'une coupe)."""
    return comp.get("kind") == "league"


def _champ_team_map(ctx):
    """v11.8.0 : {équipe: clé de compétition} des clubs de division 1 de chaque championnat dans le contexte `ctx`
    (classements de context["domestic_leagues"]) : sert à rattacher les matchs « Championnat » à leur championnat."""
    out = {}
    for lk, det in (ctx.get("domestic_leagues") or {}).items():
        ck = f"champ_{lk}"
        if ck not in COMP_BY_KEY:
            continue
        for r in (det or {}).get("table") or []:
            if r.get("name") is not None:
                out[r["name"]] = ck
    return out

TOP_N = 10          # lignes des classements
TOP_AGE = 5         # lignes de « plus jeune / plus vieux buteur »


def season_year(label):
    """'2031/2032' -> 2031 (None si illisible)."""
    m = re.match(r"\s*(\d{4})", str(label or ""))
    return int(m.group(1)) if m else None


def event_key(competition, scope):
    """Clé de compétition (« ucl », « wc »...) d'une étiquette de match, ou None.

    Coupes d'Europe : l'étiquette exacte ou « <étiquette> - <suffixe> » (finale, phase de ligue...) ; les barrages
    (« Barrage - Ligue des Champions ») sont des qualifications, donc exclus. Sélections : l'étiquette exacte ou
    « <étiquette> - Finale » ; qualifications et phase de ligue de la Ligue des Nations (suffixes distincts) exclues."""
    label = (competition or "").strip()
    if not label:
        return None
    table = _KEYS_BY_EVENT.get(scope) or {}
    if label in table:
        return table[label]
    if " - " in label:
        base, _, suffix = label.partition(" - ")
        key = table.get(base)
        if key is None:
            return None
        if scope == "club":
            return key
        return key if suffix == "Finale" else None
    return None


# ---------------------------------------------------------------------------
# Éditions (historique des vainqueurs)
# ---------------------------------------------------------------------------
def _norm_rows(rows):
    return [{"rank": r.get("rank"), "name": r.get("name"), "points": r.get("points")}
            for r in (rows or []) if r.get("name") is not None and r.get("points") is not None]


# v12.6.7 : équipes engagées dans une édition (pour le record « Plus de participations » de toutes les compétitions)
def _participants_of(detail, champion, finaliste, demis):
    names = {champion, finaliste, *(demis or [])}

    def _walk(node):
        if isinstance(node, dict):
            for k in ("winner", "loser", "champion", "finaliste", "finalist"):
                if isinstance(node.get(k), str):
                    names.add(node[k])
            if isinstance(node.get("name"), str) and node.get("points") is not None:   # ligne de classement
                names.add(node["name"])
            for v in node.values():
                if isinstance(v, (dict, list)):
                    _walk(v)
        elif isinstance(node, (list, tuple)):
            for v in node:
                if isinstance(v, (dict, list, tuple)):
                    _walk(v)
    _walk(detail or {})
    return sorted(n for n in names if isinstance(n, str) and n)


def _edition_from(comp, ctx):
    """Édition de `comp` dans le contexte `ctx` : {saison, annee, champion, finaliste, demis, score, penalties,
    penalty_score, league (lignes), groups ([{name, table}])} ou None si la compétition n'a pas eu lieu."""
    saison = ctx.get("season_label")
    detail = None
    if is_league(comp):   # v11.8.0 : édition d'un championnat = classement final de la division 1
        det = (ctx.get("domestic_leagues") or {}).get(comp["league_key"])
        rows = _norm_rows((det or {}).get("table"))
        if not rows:
            return None
        return {
            "saison": saison, "annee": None, "champion": rows[0]["name"],
            "finaliste": rows[1]["name"] if len(rows) > 1 else None,
            "demis": [rows[2]["name"]] if len(rows) > 2 else [],   # v11.8.0 : « demis » = 3e place pour un championnat
            "score": "", "penalties": False, "penalty_score": "",
            "points": rows[0]["points"], "runner_points": rows[1]["points"] if len(rows) > 1 else None,
            "league": rows, "groups": [],
            "participants": [r["name"] for r in rows],   # v12.6.7
        }
    if comp["scope"] == "club":
        detail = ctx.get(comp["detail_key"]) if comp["detail_key"] else None
        if detail:
            champion, finaliste = detail.get("champion"), detail.get("finaliste")
        else:
            t = ctx.get(comp["winner_key"]) if comp["winner_key"] else None
            if not t:
                return None
            champion, finaliste = t[0], t[1]
        # v11.6.2 : anciens contextes de la Supercoupe : « finaliste » = vainqueur du barrage, parfois égal au champion
        if finaliste == champion:
            finaliste = None
        annee = None
    else:
        detail = next((c for c in (ctx.get("national_competitions") or []) if c.get("label") == comp["nat_label"]), None)
        if not detail:
            return None
        champion, finaliste, annee = detail.get("champion"), detail.get("finaliste"), detail.get("annee")
    if not champion:
        return None
    detail = detail or {}
    finale = detail.get("finale") or {}
    # v11.6.0 : sélections -> pas de "demi_finalistes" dans le détail : on prend les perdants des demi-finales
    demis = [d for d in (detail.get("demi_finalistes") or []) if d]
    if comp["key"] == "usc":   # v11.6.2 : pour la Supercoupe, « demi_finalistes » = clubs du barrage, pas des demi-finalistes
        demis = []
    if not demis and comp["key"] != "usc":
        demis = [e.get("loser") for e in (detail.get("demi") or []) if isinstance(e, dict) and e.get("loser")]
    return {
        "saison": saison, "annee": annee, "champion": champion, "finaliste": finaliste,
        "demis": demis,
        "score": finale.get("score") or "", "penalties": bool(finale.get("penalties")),
        "penalty_score": finale.get("penalty_score") or "",
        "match_ids": finale.get("match_ids"),   # v13.5.0 : score de la finale cliquable (fiche du match)
        "league": _norm_rows(detail.get("league_phase")),
        "groups": [{"name": g.get("name"), "table": _norm_rows(g.get("table"))} for g in (detail.get("groups") or [])],
        "participants": _participants_of(detail, champion, finaliste, demis),   # v12.6.7
    }


def participation_counts(eds):
    """v12.6.7 : {équipe: nombre d'éditions disputées} sur les éditions conservées."""
    out = {}
    for ed in eds or []:
        for n in ed.get("participants") or []:
            out[n] = out.get(n, 0) + 1
    return out


def editions(contexts, key):
    """Éditions de la compétition `key`, de la plus ancienne à la plus récente."""
    comp = COMP_BY_KEY[key]
    out, seen = [], set()
    for ctx in contexts or []:
        ed = _edition_from(comp, ctx)
        if ed and ed["saison"] not in seen:
            seen.add(ed["saison"])
            out.append(ed)
    return out


def phase_rows(edition):
    """[(équipe, points, libellé de groupe | None)] de la phase de ligue / de groupes d'une édition."""
    rows = [(r["name"], r["points"], None) for r in edition.get("league") or []]
    for g in edition.get("groups") or []:
        rows += [(r["name"], r["points"], g.get("name")) for r in g.get("table") or []]
    return rows


def title_counts(eds):
    """{équipe: {"titres", "finales", "demis", "saisons": [...]}} d'après les éditions."""
    out = {}
    for ed in eds:
        t = out.setdefault(ed["champion"], {"titres": 0, "finales": 0, "demis": 0, "saisons": []})
        t["titres"] += 1
        t["saisons"].append(ed["saison"])
        if ed.get("finaliste"):
            out.setdefault(ed["finaliste"], {"titres": 0, "finales": 0, "demis": 0, "saisons": []})["finales"] += 1
        for d in ed.get("demis") or []:
            out.setdefault(d, {"titres": 0, "finales": 0, "demis": 0, "saisons": []})["demis"] += 1
    return out


def title_streaks(eds, cadence=1):
    """Séries de titres CONSÉCUTIFS (éditions successives ; pour une coupe annuelle d'Europe, saisons successives) :
    [{"team", "length", "first", "last"}] triées par longueur décroissante puis date. Une édition manquante dans
    l'historique interrompt la série (on ne suppose rien sur ce qu'on ne connaît pas).
    v11.6.0 : `cadence` = années entre deux éditions (1 pour les coupes d'Europe, 4 pour une Coupe du Monde, 2 pour la
    Ligue des Nations) : deux titres sont consécutifs si l'écart entre les éditions ne dépasse pas la cadence."""
    streaks = []
    cur = None
    prev_year = None
    for ed in eds:
        year = season_year(ed["saison"])
        continuous = (cur is not None and cur["team"] == ed["champion"]
                      and (prev_year is None or year is None or year - prev_year <= cadence))   # v11.6.0 : cadence réelle
        if continuous:
            cur["length"] += 1
            cur["last"] = ed["saison"]
        else:
            cur = {"team": ed["champion"], "length": 1, "first": ed["saison"], "last": ed["saison"]}
            streaks.append(cur)
        prev_year = year
    streaks.sort(key=lambda s: (-s["length"], season_year(s["first"]) or 0, s["team"]))
    return streaks


# ---------------------------------------------------------------------------
# Statistiques de match (une seule passe sur tous les contextes)
# ---------------------------------------------------------------------------
def _new_stats(comp):
    return {
        "comp": comp, "editions": [],
        "players": {},            # nom -> {"goals", "assists", "matches", "teams": {équipe: buts+passes+matchs}, "seasons": set}
        "scorer_seasons": {},     # (nom, saison) -> {"goals", "team"}
        "edition_goals": {},      # saison -> {nom: buts}
        # v12.6.3 : saison -> {nom: passes décisives} (meilleur passeur de l'édition)
        "edition_assists": {},
        "team_editions": {},      # (saison, équipe) -> {"gf", "ga", "played"}
        "best_match_goals": None,  # plus de buts marqués par une équipe en un match
        "best_margin": None,      # plus large victoire
        "n_matches": 0,
        "min_matches": comp.get("min_matches"),   # v11.8.0 : peut être recalculé (championnats), cf. build_stats
    }


def _player_slot(st, name):
    return st["players"].setdefault(name, {"goals": 0, "assists": 0, "matches": 0, "teams": {}, "seasons": set()})


def _better_match(old, new, key):
    return new if (old is None or key(new) > key(old)) else old


def _add_match(st, saison, team, m):
    pour, contre = m.get("score_pour"), m.get("score_contre")
    if pour is None or contre is None:
        return
    st["n_matches"] += 1
    te = st["team_editions"].setdefault((saison, team), {"gf": 0, "ga": 0, "played": 0})
    te["gf"] += pour
    te["ga"] += contre
    te["played"] += 1
    rec = {"saison": saison, "team": team, "adv": m.get("adversaire"), "pour": pour, "contre": contre,
           "tour": m.get("tour"), "competition": m.get("competition")}
    st["best_match_goals"] = _better_match(st["best_match_goals"], rec, lambda r: (r["pour"], r["pour"] - r["contre"]))
    if pour > contre:
        st["best_margin"] = _better_match(st["best_margin"], rec, lambda r: (r["pour"] - r["contre"], r["pour"]))
    for name in (m.get("lineup") or {}):
        p = _player_slot(st, name)
        p["matches"] += 1
        p["seasons"].add(saison)
        p["teams"][team] = p["teams"].get(team, 0) + 1
    ed_goals = st["edition_goals"].setdefault(saison, {})
    for s in m.get("scorers") or []:
        p = _player_slot(st, s["name"])
        p["goals"] += s["buts"]
        p["seasons"].add(saison)
        p["teams"][team] = p["teams"].get(team, 0) + s["buts"]
        ss = st["scorer_seasons"].setdefault((s["name"], saison), {"goals": 0, "team": team})
        ss["goals"] += s["buts"]
        ed_goals[s["name"]] = ed_goals.get(s["name"], 0) + s["buts"]
    # v12.6.3 : cumul des passes par édition (meilleur passeur de l'édition)
    ed_assists = st.setdefault("edition_assists", {}).setdefault(saison, {})
    for s in m.get("passers") or []:
        ed_assists[s["name"]] = ed_assists.get(s["name"], 0) + s["passes"]
        p = _player_slot(st, s["name"])
        p["assists"] += s["passes"]
        p["seasons"].add(saison)
        p["teams"][team] = p["teams"].get(team, 0) + s["passes"]


def _ages_index(players):
    """{nom: {saison: âge}} d'après Player.season_history."""
    ages = {}
    for p in players or []:
        slot = ages.setdefault(p.name, {})
        for h in getattr(p, "season_history", None) or []:
            if h.get("age") is not None and h.get("saison") is not None:
                slot.setdefault(h["saison"], h["age"])
    return ages


def build_stats(contexts, players=None, coaches=None):
    """Statistiques de TOUTES les compétitions : {clé: stats}. À construire UNE fois puis réutiliser.

    Chaque stats contient : editions, players (buts / passes / matchs), scorer_seasons, edition_goals, team_editions,
    best_match_goals, best_margin, plus (dérivés) age_young / age_old (buteurs), titles_players, titles_coaches."""
    stats = {c["key"]: _new_stats(c) for c in COMPETITIONS}
    contexts = list(contexts or [])
    champ_idx = {}   # v11.8.0 : (année de saison, équipe championne) -> clé du championnat, pour rattacher les titres
    for key, st in stats.items():
        st["editions"] = editions(contexts, key)
        if is_league(st["comp"]) and st["editions"]:
            # v11.8.0 : au moins un tour complet de championnat pour entrer dans les records « par édition »
            st["min_matches"] = max(1, min(len(ed["league"]) for ed in st["editions"]) - 1)
            for ed in st["editions"]:
                champ_idx[(season_year(ed["saison"]), ed["champion"])] = key
    for ctx in contexts:
        saison = ctx.get("season_label")
        champ_map = _champ_team_map(ctx)   # v11.8.0
        for scope, evkey in (("club", "club_match_events"), ("nation", "nation_match_events")):
            for team, matches in (ctx.get(evkey) or {}).items():
                for m in matches or []:
                    key = event_key(m.get("competition"), scope)
                    if key is None and scope == "club" and champ_map and (m.get("competition") or "").strip() == "Championnat":
                        key = champ_map.get(team)   # v11.8.0 : match de championnat -> championnat de l'équipe cette saison
                    if key is not None:
                        _add_match(stats[key], saison, team, m)
    ages = _ages_index(players)
    for st in stats.values():
        young, old = [], []
        for (name, saison), ss in st["scorer_seasons"].items():
            age = (ages.get(name) or {}).get(saison)
            if age is None:
                continue
            rec = {"name": name, "age": age, "saison": saison, "team": ss["team"], "goals": ss["goals"]}
            young.append(rec)
            old.append(rec)
        # un joueur n'apparaît qu'une fois : sa meilleure saison pour ce record
        def _dedup(recs, better):
            best = {}
            for r in recs:
                cur = best.get(r["name"])
                if cur is None or better(r, cur):
                    best[r["name"]] = r
            return list(best.values())
        young = _dedup(young, lambda a, b: (a["age"], season_year(a["saison"]) or 0) < (b["age"], season_year(b["saison"]) or 0))
        old = _dedup(old, lambda a, b: (-a["age"], season_year(a["saison"]) or 0) < (-b["age"], season_year(b["saison"]) or 0))
        st["age_young"] = sorted(young, key=lambda r: (r["age"], season_year(r["saison"]) or 0, -r["goals"], r["name"]))
        st["age_old"] = sorted(old, key=lambda r: (-r["age"], season_year(r["saison"]) or 0, -r["goals"], r["name"]))
        st["titles_players"], st["titles_coaches"] = {}, {}
    _seen_player_ids = set()   # v11.8.1 : garde-fou -- un même objet joueur passé deux fois ne doit compter ses titres qu'une fois
    for p in players or []:
        if id(p) in _seen_player_ids:   # v11.8.1
            continue
        _seen_player_ids.add(id(p))   # v11.8.1
        history = getattr(p, "trophy_history", None)
        if history is None:
            # v11.6.2 : joueur sans palmarès daté (ancienne sauvegarde) : on retombe sur ses compteurs de titres
            history = [{"kind": k, "saison": "—"} for k in _BY_PLAYER_KIND for _ in range(int(getattr(p, k, 0) or 0))]
        for t in history:
            if t.get("kind") == "champ":   # v11.8.0 : titre de championnat -> (saison, équipe) de l'édition
                key = champ_idx.get((season_year(t.get("saison")), t.get("equipe")))
            else:
                key = _BY_PLAYER_KIND.get(t.get("kind"))
            if key is None:
                continue
            slot = stats[key]["titles_players"].setdefault(p.name, {"titres": 0, "saisons": []})
            slot["titres"] += 1
            slot["saisons"].append(t.get("saison"))
    for c in coaches or []:
        for t in getattr(c, "trophy_history", None) or []:
            if t.get("kind") == "champ":   # v11.8.0 : titre de championnat -> (saison, équipe) de l'édition
                key = champ_idx.get((season_year(t.get("saison")), t.get("equipe")))
            else:
                key = _BY_COACH_KIND.get(t.get("kind"))
            if key is None:
                continue
            slot = stats[key]["titles_coaches"].setdefault(c.name, {"titres": 0, "saisons": []})
            slot["titres"] += 1
            slot["saisons"].append(t.get("saison"))
    return stats


# ---------------------------------------------------------------------------
# Classements et records
# ---------------------------------------------------------------------------
def ranking(st, field, top=TOP_N):
    """Top `top` des joueurs d'après `field` ("goals" | "assists" | "matches") : [{name, value, teams, seasons}]
    (valeur > 0 uniquement, ex æquo départagés par le nombre de saisons puis le nom)."""
    rows = [{"name": n, "value": p[field], "teams": _teams_of(p), "seasons": len(p["seasons"])}
            for n, p in st["players"].items() if p[field] > 0]
    rows.sort(key=lambda r: (-r["value"], r["seasons"], r["name"]))
    return rows[:top]


def _teams_of(p):
    return [t for t, _n in sorted(p["teams"].items(), key=lambda kv: (-kv[1], kv[0]))]


def edition_top_scorer(st, saison):
    """(nom, buts, nb d'ex æquo) du meilleur buteur d'une édition, ou None."""
    goals = st["edition_goals"].get(saison) or {}
    if not goals:
        return None
    best = max(goals.values())
    names = sorted(n for n, g in goals.items() if g == best)
    return names[0], best, len(names) - 1


# v12.6.3 : équivalent de edition_top_scorer pour les passeurs
def edition_top_passer(st, saison):
    """(nom, passes, nb d'ex æquo) du meilleur passeur d'une édition, ou None."""
    assists = (st.get("edition_assists") or {}).get(saison) or {}
    if not assists:
        return None
    best = max(assists.values())
    names = sorted(n for n, g in assists.items() if g == best)
    return names[0], best, len(names) - 1


def titles_ranking(counter, top=TOP_N):
    """Top des titres : [{name, value, saisons}] pour un dict {nom: {"titres", "saisons"}}."""
    rows = [{"name": n, "value": v["titres"], "saisons": v["saisons"]} for n, v in counter.items() if v["titres"] > 0]
    rows.sort(key=lambda r: (-r["value"], r["name"]))
    return rows[:top]


def _team_edition_rows(st, minimum):
    rows = []
    for (saison, team), te in st["team_editions"].items():
        if te["played"] >= (minimum or 1):
            rows.append({"saison": saison, "team": team, **te})
    return rows


def team_records(st):
    """Records d'ÉQUIPES de la compétition : dict de listes d'entrées triées (la première est le record) :
       goals_for_max, goals_for_min, goals_against_min  (par édition, équipes à >= min_matches),
       points_max, points_min, champion_points_min      (phase de ligue / de groupes),
       best_match_goals, best_margin                    (un seul match)."""
    comp = st["comp"]
    minimum = st.get("min_matches", comp.get("min_matches"))   # v11.8.0 : calculé pour les championnats (cf. build_stats)
    out = {"min_matches": minimum}
    rows = _team_edition_rows(st, minimum) if minimum else []
    year = lambda r: season_year(r["saison"]) or 0
    out["goals_for_max"] = sorted(_team_edition_rows(st, 1), key=lambda r: (-r["gf"], r["played"], year(r), r["team"]))[:5] if minimum else []
    out["goals_for_min"] = sorted(rows, key=lambda r: (r["gf"], -r["played"], year(r), r["team"]))[:5]
    out["goals_against_min"] = sorted(rows, key=lambda r: (r["ga"], -r["played"], year(r), r["team"]))[:5]
    prow = []
    champions = {}
    for ed in st["editions"]:
        for team, pts, grp in phase_rows(ed):
            prow.append({"saison": ed["saison"], "team": team, "points": pts, "group": grp})
        champions[ed["saison"]] = ed["champion"]
    out["points_max"] = sorted(prow, key=lambda r: (-r["points"], year(r), r["team"]))[:5]
    # plus faible total : on regroupe les ex æquo (0 point est très courant en phase de groupes)
    if prow:
        low = min(r["points"] for r in prow)
        tied = sorted((r for r in prow if r["points"] == low), key=lambda r: (year(r), r["team"]))
        out["points_min"] = {"value": low, "count": len(tied), "examples": tied[:5]}
    else:
        out["points_min"] = None
    champ_rows = [r for r in prow if champions.get(r["saison"]) == r["team"]]
    out["champion_points_min"] = sorted(champ_rows, key=lambda r: (r["points"], year(r), r["team"]))[:3]
    out["best_match_goals"] = st["best_match_goals"]
    out["best_margin"] = st["best_margin"]
    return out


# ---------------------------------------------------------------------------
# Records vus depuis la fiche d'un JOUEUR
# ---------------------------------------------------------------------------
def _rank_of(values, name):
    """(rang, total, valeur, ex æquo) de `name` dans {nom: valeur} (rang = 1 + nb de valeurs strictement supérieures)."""
    v = values.get(name)
    if not v:
        return None
    rank = 1 + sum(1 for x in values.values() if x > v)
    ties = sum(1 for n, x in values.items() if x == v and n != name)
    return rank, len(values), v, ties


def player_records(stats, name, top=3):
    """Records / rangs d'un joueur dans toutes les compétitions : liste de dicts
    {key, title, category, label, rank, value, total, ties, sub}, les rangs 1 d'abord.
    Catégories : buts, passes, matchs, titres (rang <= `top`, valeur > 0, au moins 2 joueurs classés) et
    plus jeune / plus vieux buteur (rang 1 uniquement)."""
    out = []
    for key, st in stats.items():
        comp = st["comp"]
        for cat, field, label, unit in (("goals", "goals", "Meilleur buteur de l'histoire", "but"),
                                        ("assists", "assists", "Meilleur passeur de l'histoire", "passe D."),
                                        ("matches", "matches", "Recordman de matchs", "match")):
            vals = {n: p[field] for n, p in st["players"].items() if p[field] > 0}
            r = _rank_of(vals, name)
            if r and r[0] <= top and r[1] >= 2:
                out.append({"key": key, "title": comp["title"], "category": cat, "label": label, "rank": r[0],
                            "value": r[2], "total": r[1], "ties": r[3],
                            "sub": f'{r[2]} {unit}{"s" if r[2] > 1 and not unit.endswith(".") else ""}'.replace("passe D.s", "passes D.")})
        tv = {n: v["titres"] for n, v in st["titles_players"].items() if v["titres"] > 0}
        r = _rank_of(tv, name)
        # v11.6.2 : même règle que pour les records de club / de sélection (top 3, valeur > 0, au moins 2 joueurs classés) :
        # le seuil de 2 titres de la v11.6.0 masquait les records de titres
        if r and r[0] <= top and r[1] >= 2:
            out.append({"key": key, "title": comp["title"], "category": "titles", "label": "Joueur le plus titré",
                        "rank": r[0], "value": r[2], "total": r[1], "ties": r[3],
                        "sub": f'{r[2]} titre{"s" if r[2] > 1 else ""}'})
        for cat, label, lst in (("young", "Plus jeune buteur de l'histoire", st.get("age_young") or []),
                                ("old", "Plus vieux buteur de l'histoire", st.get("age_old") or [])):
            # v11.6.0 : au moins 2 buteurs classés (sinon le seul buteur serait à la fois le plus jeune et le plus vieux)
            if lst and len(lst) >= 2 and lst[0]["name"] == name:
                rec = lst[0]
                ties = sum(1 for x in lst[1:] if x["age"] == rec["age"])
                out.append({"key": key, "title": comp["title"], "category": cat, "label": label, "rank": 1,
                            "value": rec["age"], "total": len(lst), "ties": ties,
                            "sub": f'{rec["age"]} ans ({rec["saison"]})'})
    out.sort(key=lambda r: (r["rank"], r["category"], r["title"]))
    return out


def player_competition_ranks(stats, name):
    """v11.6.0 : tableau complet des rangs d'un joueur, une ligne par compétition où il a au moins une statistique :
    [{key, title, family, goals, assists, matches, titles}] où chaque valeur est (rang, total, valeur, ex æquo) ou None.
    Ordre du registre (coupes d'Europe puis sélections)."""
    rows = []
    for key, st in stats.items():
        comp = st["comp"]
        row = {"key": key, "title": comp["title"], "family": comp.get("family")}
        for cat, field in (("goals", "goals"), ("assists", "assists"), ("matches", "matches")):
            row[cat] = _rank_of({n: p[field] for n, p in st["players"].items() if p[field] > 0}, name)
        row["titles"] = _rank_of({n: v["titres"] for n, v in st["titles_players"].items() if v["titres"] > 0}, name)
        if any(row[c] for c in ("goals", "assists", "matches", "titles")):
            rows.append(row)
    return rows
