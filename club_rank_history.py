# -*- coding: utf-8 -*-
"""
club_rank_history.py -- 11.1.0 : historique des classements d'un club en
championnat (onglet "Palmarès" de la fiche club).

Aucune dépendance et AUCUN nouvel état à sauvegarder : tout est reconstruit à
la demande à partir de ce qui existe déjà dans chaque contexte de saison
(`context["domestic_leagues"][clé]`, cf. run_simulation.build_domestic_leagues_context),
qui contient les classements complets de la D1 et de ses divisions
inférieures (chaînées dans "lower_division"), avec le détail par poule pour
les divisions multi-groupes ("groups"). Conséquence : l'historique est
rétroactif (les saisons déjà simulées sont incluses) et suit
automatiquement les retours en arrière par checkpoint, puisque `history`
en fait partie.

Limite : seuls les championnats de LEAGUE_REGISTRY (et leurs divisions
inférieures) figurent dans `domestic_leagues` ; un club d'un autre
championnat n'aura simplement pas d'historique.
"""

# Noms des divisions inférieures (clé de championnat, niveau), relevés dans
# saison.py / generated_leagues_batch*.py. Repli sur "Division N" si un jour
# une division est ajoutée sans être listée ici.
LOWER_DIVISION_NAMES = {
    ("pl", 2): "Championship",
    ("pl", 3): "League One",
    ("sa", 2): "Serie B",
    ("sa", 3): "Serie C",
    ("bl", 2): "2.Bundesliga",
    ("bl", 3): "3.Liga",
    ("l1", 2): "Ligue 2",
    ("l1", 3): "National",
    ("liga", 2): "Laliga Hypermotion",
    ("liga", 3): "Primera RFEF",
    ("jpl", 2): "Challenger Pro League",
    ("jpl", 3): "National Division 1",
    ("fl", 2): "Chance Narodni Liga",
    ("sl", 2): "Trendyol 1.Lig",
    ("slg", 2): "Super League 2",
    ("lp", 2): "Liga Portugal 2",
    ("lp", 3): "Liga 3",
    ("er", 2): "Eerste Divisie",
    ("plis", 2): "Leumit League",
    ("sld", 2): "Betinia Liga",
    ("sld", 3): "CampoBet 2. Division",
    ("en", 2): "OBOS-ligaen",
    # v11.10.0 : 3e division norvégienne
    ("en", 3): "2. divisjon",
    ("ek", 2): "I liga",
    ("ps", 2): "Scottish Championship",
    ("hnl", 2): "Prva NL",
    ("hnl", 3): "Druga NL",
    ("az", 2): "I Liqa",
    ("cssl", 2): "Challenge League",
    ("cssl", 3): "Promotion League",
    ("nl", 2): "MONACObet liga",
    ("ba", 2): "Admiral 2.Liga",
    # v12.16.0 : 3e division autrichienne
    ("ba", 3): "Regionalliga",
    ("otp", 2): "Merkantil Bank Liga",
    ("plb", 2): "Vtora Liga",
    ("ru", 2): "Pervaïa Liga",
    ("plu", 2): "Persha Liha",
    ("slv", 2): "2. SNL",
    ("fin", 2): "Ykkosliiga",
    ("cl", 2): "Défteri Katigoría",
    ("slr", 2): "Liga 2",
    ("kaz", 2): "Birinchi Liga",
    ("kos", 2): "Liga e Pare",
    ("ilf", 2): "1. Deild",
    ("boh", 2): "Prva Liga RS/FBiH",
    ("arm", 2): "First League",
    ("lux", 2): "Kategoria e Parë",
    ("mol", 2): "Liga 1",
    ("all", 2): "Superettan",
    ("vl", 2): "1 Deild karla",
    ("bel", 2): "Pershaya Liga",
    ("let", 2): "Nakotnes liga",
    ("pdi", 2): "First Division",
    ("mal", 2): "BOV Challenge League",
    ("mcd", 2): "2. MFL",
    ("sls", 2): "Mozzart Prva Liga",
    ("mont", 2): "Druga Liga",
    ("geo", 2): "Crystalbet Erovnuli Liga 2",
    ("irn", 2): "NIFL Championship",
    ("lun", 2): "I Lyga",
    ("cp", 2): "Cymru South/North",
    ("est", 2): "Esiliiga",
}


# ---------------------------------------------------------------------------
# Noms des divisions lus dans la base (table `leagues` : name, div, nation_name,
# la même qui alimente club_search() dans match.py). Ainsi un renommage dans la
# base (ex. la D3 française) est repris sans toucher au code. Si la base est
# introuvable, ou si un pays compte PLUSIEURS ligues pour une même division
# (divisions en poules), on retombe sur LOWER_DIVISION_NAMES / le libellé du
# registre.
# ---------------------------------------------------------------------------
import os
import sqlite3
import unicodedata

# Pays du registre (run_simulation.LEAGUE_REGISTRY) dont l'écriture diffère de
# `nation_name` en base.
_NATION_ALIASES = {
    "Bosnie-Herzégovine": "Bosnie Herzegovine",
    "République d'Irlande": "République Irlande",
}

_DB_CACHE = {}


def _norm(text):
    t = unicodedata.normalize("NFD", str(text)).encode("ascii", "ignore").decode("ascii")
    return "".join(ch for ch in t.lower() if ch.isalnum())


def _db_candidates(db_path):
    if db_path:
        return [db_path]
    here = os.path.dirname(os.path.abspath(__file__))
    return ["profootball.db", os.path.join(here, "profootball.db")]


def load_db_division_names(db_path=None, refresh=False):
    """{(nation normalisée, niveau): nom de la division} d'après la table
    `leagues`. Mis en cache ; {} si la base est illisible."""
    key = db_path or "<default>"
    if key in _DB_CACHE and not refresh:
        return _DB_CACHE[key]
    names = {}
    for path in _db_candidates(db_path):
        if not os.path.isfile(path):
            continue
        try:
            con = sqlite3.connect(path)
            try:
                rows = con.execute("SELECT name, div, nation_name FROM leagues").fetchall()
            finally:
                con.close()
        except sqlite3.Error:
            continue
        found = {}
        for lname, div, nation in rows:
            try:
                k = (_norm(nation), int(div))
            except (TypeError, ValueError):
                continue
            found.setdefault(k, []).append(lname)
        # Une seule ligue pour (pays, niveau) : sans ambiguïté. Plusieurs : poules,
        # on laisse le repli statique + le nom de poule déduit des tableaux.
        names = {k: v[0] for k, v in found.items() if len(v) == 1}
        break
    _DB_CACHE[key] = names
    return names


DEFAULT_WINDOW = 10


def short_season(label):
    """'2026/2027' -> '26/27' (déjà court : renvoyé tel quel)."""
    try:
        a, b = str(label).split("/")
        return f"{a.strip()[-2:]}/{b.strip()[-2:]}"
    except ValueError:
        return str(label)


def _division_name(key, level, league_label):
    """Nom affiché de la division `level` du championnat `key` : base de
    données d'abord, puis table statique, puis libellé du registre."""
    label = league_label or ""
    country = label.rpartition(" (")[2].rstrip(")") if " (" in label else ""
    country = _NATION_ALIASES.get(country, country)
    db_name = load_db_division_names().get((_norm(country), level)) if country else None
    if db_name:
        return db_name
    if level == 1:
        # "Premier League (Angleterre)" -> "Premier League"
        return (label.rpartition(" (")[0] if " (" in label else label) or "Division 1"
    return LOWER_DIVISION_NAMES.get((key, level), f"Division {level}")


def _find_in_table(table, club_name):
    for row in table or []:
        if row.get("name") == club_name:
            return row.get("rank")
    return None


def club_entry_for_season(context, club_name):
    """Place du club dans le championnat de la saison décrite par `context`,
    ou None s'il n'y figure pas. Le rang est TOUJOURS le rang dans sa
    division (ou dans sa poule pour une division multi-groupes) ; `size` est
    la taille de cette division/poule."""
    for key, d1 in ((context or {}).get("domestic_leagues") or {}).items():
        node, level = d1, 1
        while node:
            groups = node.get("groups")
            places = [(g.get("name"), g.get("table")) for g in groups] if groups else [(None, node.get("table"))]
            for group_name, table in places:
                rank = _find_in_table(table, club_name)
                if rank is not None:
                    division = base_division = _division_name(key, level, d1.get("label"))
                    if group_name:
                        division = f"{division} ({group_name})"
                    return {
                        "season": context.get("season_label"),
                        "short": short_season(context.get("season_label")),
                        "level": level, "rank": rank, "size": len(table or []),
                        "league_key": key, "division": division, "group": group_name,
                        "division_name": base_division,
                        # Drapeaux de FIN de saison (cf. _league_level_detail) : servent
                        # uniquement pour la dernière saison, dont on ne connaît pas encore
                        # la division de la saison suivante.
                        "ctx_promoted": club_name in (node.get("promoted") or []),
                        "ctx_relegated": club_name in (node.get("relegated") or []),
                    }
            node, level = node.get("lower_division"), level + 1
    return None


def club_rank_history(contexts, club_name, window=DEFAULT_WINDOW):
    """Liste de `window` éléments (une par saison, les plus récentes, ordre
    chronologique) : dict de club_entry_for_season, ou {"season", "short",
    "level": None} si le club n'a pas de classement cette saison-là (cas
    d'une saison sans lui : le graphique y laisse un trou). Renvoie [] si le
    club n'apparaît dans aucune de ces saisons."""
    seasons = [c for c in (contexts or []) if c.get("season_label")]
    if window:                       # 11.1.4 : window=None -> toutes les saisons
        seasons = seasons[-window:]
    rows = []
    for ctx in seasons:
        entry = club_entry_for_season(ctx, club_name)
        rows.append(entry or {"season": ctx["season_label"], "short": short_season(ctx["season_label"]), "level": None})
    # Les saisons d'avant la première apparition du club ne servent à rien.
    first = next((i for i, r in enumerate(rows) if r["level"] is not None), None)
    if first is None:
        return []
    rows = rows[first:]
    _tag_outcomes(rows)
    return rows


def _tag_outcomes(rows):
    """Ajoute r["outcome"] ("promoted" / "relegated" / "champion" / None) à
    chaque saison. Le badge est porté par la saison QUI PROVOQUE le
    changement (celle où le club termine dans la zone de promotion ou de
    relégation), pas par la saison suivante où il joue déjà dans sa nouvelle
    division. On lit donc la division de la saison d'après quand elle existe
    (résultat réel, y compris si une règle d'équipe B a modifié la montée ou
    la descente) ; sinon (dernière saison jouée) on se rabat sur les listes
    promus/relégués du contexte."""
    for i, r in enumerate(rows):
        r["outcome"] = None
        if r["level"] is None:
            continue
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        if nxt is not None and nxt["level"] is not None:
            if nxt["level"] < r["level"]:
                r["outcome"] = "promoted"
            elif nxt["level"] > r["level"]:
                r["outcome"] = "relegated"
        elif r.get("ctx_promoted"):
            r["outcome"] = "promoted"
        elif r.get("ctx_relegated"):
            r["outcome"] = "relegated"
        if r["outcome"] is None and r["level"] == 1 and r["rank"] == 1:
            r["outcome"] = "champion"


# ---------------------------------------------------------------------------
# 11.1.4 : historique des saisons (onglet Palmarès) -- division/place, parcours en
# coupe nationale, en coupe d'Europe, titres, + records. Toujours reconstruit à la
# demande à partir des contextes de saison (aucun nouvel état sauvegardé), sauf le
# "tour" posé sur les matchs de coupe depuis la 11.1.4 (cf. competition.any_cup) :
# pour les parties antérieures, le parcours en coupe nationale est approximé par le
# nombre de matchs joués (« Éliminé au tour N »).
# ---------------------------------------------------------------------------
_NATIONAL_CUP_COMPS = ("Coupe", "Coupe nationale")
_LEAGUE_CUP_COMP = "Coupe de la Ligue"

_EURO_COMPETITIONS = (
    ("ucl", "Ligue des Champions", "LdC"),
    ("uel", "Ligue Europa", "Europa"),
    ("uecl", "Ligue Europa Conférence", "Conférence"),
)
_EURO_ROUNDS = (
    ("playoffs", "Tour de qualification"), ("seizieme", "Seizièmes de finale"),
    ("huitiemes", "Huitièmes de finale"), ("quarts", "Quarts de finale"),
    ("demi", "Demi-finales"),
)


def _strip_article(label):
    """'la FA Cup' -> 'FA Cup', "l'ÖFB Cup" -> 'ÖFB Cup'."""
    t = str(label or "").strip()
    for art in ("la ", "le ", "les ", "l'"):
        if t.lower().startswith(art):
            return t[len(art):].strip()
    return t


def _cup_info(context, key, field):
    """{'label', 'champion'} de la coupe `field` (national_cup / league_cup) du
    championnat `key`, ou {}."""
    return ((((context or {}).get("domestic_leagues") or {}).get(key) or {}).get(field)) or {}


def _cup_run(context, club_name, league_key, field, competitions):
    """Parcours du club dans une coupe domestique : dict {"stage", "kind"} ou None
    (club non engagé / pas de donnée). kind : "winner" / "finalist" / "out"."""
    events = ((context or {}).get("club_match_events") or {}).get(club_name) or []
    matches = [m for m in events if m.get("competition") in competitions]
    champion = _cup_info(context, league_key, field).get("champion") if league_key else None
    if champion == club_name:
        return {"stage": "Vainqueur", "kind": "winner"}
    if not matches:
        return None
    last = matches[-1]
    tour = last.get("tour")
    finalist = tour == "Finale"
    if not tour and champion:
        # Parties antérieures à la 11.1.4 : le finaliste est l'adversaire du
        # champion en finale (dernier match de coupe du champion).
        champ_matches = [m for m in ((context.get("club_match_events") or {}).get(champion) or [])
                         if m.get("competition") in competitions]
        finalist = bool(champ_matches) and champ_matches[-1].get("adversaire") == club_name
    if finalist:
        return {"stage": "Finaliste", "kind": "finalist"}
    if tour:
        return {"stage": f"Éliminé en {tour[0].lower() + tour[1:]}", "kind": "out"}
    return {"stage": f"Éliminé au tour {len(matches)}", "kind": "out"}


def _euro_stage(club_name, detail):
    """Étape atteinte par le club dans une coupe d'Europe (None s'il n'y jouait pas)."""
    if detail.get("champion") == club_name:
        return "Vainqueur", "winner"
    if detail.get("finaliste") == club_name:
        return "Finaliste", "finalist"
    if club_name in (detail.get("demi_finalistes") or []):
        return "Demi-finale", "out"
    last_seen = None
    for rkey, rlabel in _EURO_ROUNDS:
        for e in detail.get(rkey) or []:
            if e.get("loser") == club_name:
                return rlabel, "out"
            if e.get("winner") == club_name:
                last_seen = rlabel
    if last_seen:
        return f"Après les {last_seen.lower()}", "out"
    for row in detail.get("league_phase") or []:
        if row.get("name") == club_name:
            return f"Phase de Ligue ({row.get('rank')}e)", "out"
    for g in detail.get("groups") or []:
        for row in g.get("table") or []:
            if row.get("name") == club_name:
                return f"{g.get('name')} ({row.get('rank')}e)", "out"
    return None


def _euro_runs(context, club_name):
    """Liste de {"competition", "short", "stage", "kind"} : une entrée par coupe
    d'Europe jouée cette saison (+ Supercoupe d'Europe)."""
    out = []
    for key, title, short in _EURO_COMPETITIONS:
        detail = (context or {}).get(f"{key}_detail")
        res = _euro_stage(club_name, detail) if detail else None
        if res:
            out.append({"competition": title, "short": short, "stage": res[0], "kind": res[1]})
    if not out:
        # Éliminé en barrage (tour de qualification absent des tableaux ci-dessus).
        events = ((context or {}).get("club_match_events") or {}).get(club_name) or []
        for m in events:
            c = m.get("competition") or ""
            if c.startswith("Barrage - Ligue"):
                short = "LdC" if "des Champions" in c else ("Conférence" if "Conférence" in c else "Europa")
                out = [{"competition": c.replace("Barrage - ", ""), "short": short,
                        "stage": "Éliminé en barrage", "kind": "out"}]
                break
    usc = (context or {}).get("usc")
    if usc and club_name in usc:
        out.append({"competition": "Supercoupe d'Europe", "short": "Supercoupe",
                    "stage": "Vainqueur" if usc[0] == club_name else "Finaliste",
                    "kind": "winner" if usc[0] == club_name else "finalist"})
    return out


def _season_titles(context, club_name, row):
    """Titres remportés cette saison (libellés courts)."""
    titles = []
    key = row.get("league_key")
    if row.get("level") == 1 and row.get("rank") == 1:
        titles.append("Championnat")
    if key:
        cup = _cup_info(context, key, "national_cup")
        if cup.get("champion") == club_name:
            titles.append(_strip_article(cup.get("label")) or "Coupe nationale")
        lcup = _cup_info(context, key, "league_cup")
        if lcup.get("champion") == club_name:
            titles.append(_strip_article(lcup.get("label")) or "Coupe de la Ligue")
        sc = (((context or {}).get("domestic_leagues") or {}).get(key) or {}).get("super_cup") or {}
        if sc.get("champion") == club_name:
            titles.append(sc.get("label") or "Supercoupe nationale")
    for ekey, title, _short in _EURO_COMPETITIONS:
        if ((context or {}).get(f"{ekey}_detail") or {}).get("champion") == club_name:
            titles.append(title)
    usc = (context or {}).get("usc")
    if usc and usc[0] == club_name:
        titles.append("Supercoupe d'Europe")
    return titles


def club_season_history(contexts, club_name):
    """11.1.4 : historique COMPLET (toutes les saisons, la plus ancienne d'abord)
    du club : chaque ligne de club_rank_history() enrichie de "cup" (coupe
    nationale), "league_cup", "euro" (liste) et "titles" (liste). Renvoie
    {"rows": [...], "records": {...}} ; rows == [] si le club n'a aucun classement."""
    seasons = [c for c in (contexts or []) if c.get("season_label")]
    rows = club_rank_history(seasons, club_name, window=None)
    if not rows:
        return {"rows": [], "records": {}}
    ctxs = seasons[len(seasons) - len(rows):]
    for r, ctx in zip(rows, ctxs):
        key = r.get("league_key")
        r["cup"] = _cup_run(ctx, club_name, key, "national_cup", _NATIONAL_CUP_COMPS)
        r["league_cup"] = _cup_run(ctx, club_name, key, "league_cup", (_LEAGUE_CUP_COMP,))
        r["euro"] = _euro_runs(ctx, club_name)
        r["titles"] = _season_titles(ctx, club_name, r) if r["level"] is not None else []
    return {"rows": rows, "records": season_records(rows)}


def season_records(rows):
    """Records du club sur `rows` : meilleure place (la plus haute division, puis
    le meilleur rang) avec les saisons concernées, nombre de saisons par division
    (de la plus haute à la plus basse), nombre de saisons jouées et de titres de champion."""
    played = [r for r in rows if r.get("level") is not None]
    if not played:
        return {}
    best = min(played, key=lambda r: (r["level"], r["rank"]))
    best_rows = [r for r in played if (r["level"], r["rank"]) == (best["level"], best["rank"])]
    per_division = {}
    for r in played:
        k = (r["level"], r.get("division_name") or r["division"])
        per_division[k] = per_division.get(k, 0) + 1
    return {
        "best": {"level": best["level"], "rank": best["rank"], "division": best.get("division_name") or best["division"],
                 "seasons": [r["short"] for r in best_rows]},
        "per_division": [{"level": lv, "division": name, "seasons": n}
                         for (lv, name), n in sorted(per_division.items())],
        "seasons_played": len(played),
        "league_titles": sum(1 for r in played if r["level"] == 1 and r["rank"] == 1),
    }


# ---------------------------------------------------------------------------
# 11.1.8 : records de saison du club (onglet Record) -- pire place, plus longue
# période sans titre, meilleure saison en points / en attaque / en défense, plus
# gros transfert entrant et sortant. Comme le reste du module : AUCUN état à
# sauvegarder, tout est reconstruit à la demande (donc rétroactif) à partir des
# contextes de saison (classements, matchs « Championnat » du club) et de
# l'historique de transferts des joueurs.
# ---------------------------------------------------------------------------
_LEAGUE_COMP = "Championnat"


def _league_record(context, club_name):
    """(points, buts marqués, buts encaissés, matchs) du club en championnat sur
    la saison de `context`, ou None. Les points viennent du tableau de classement ;
    les buts des matchs étiquetés exactement « Championnat » (les barrages de
    promotion/maintien ont leur propre étiquette et sont donc exclus). Si les
    matchs sont absents (très anciens contextes), buts/matchs valent None."""
    entry = club_entry_for_season(context, club_name)
    if not entry:
        return None
    points = None
    for key, d1 in ((context or {}).get("domestic_leagues") or {}).items():
        if key != entry["league_key"]:
            continue
        node, level = d1, 1
        while node and level <= entry["level"]:
            if level == entry["level"]:
                groups = node.get("groups")
                tables = [g.get("table") for g in groups] if groups else [node.get("table")]
                for table in tables:
                    for row in table or []:
                        if row.get("name") == club_name:
                            points = row.get("points")
                break
            node, level = node.get("lower_division"), level + 1
    matches = [m for m in (((context or {}).get("club_match_events") or {}).get(club_name) or [])
               if m.get("competition") == _LEAGUE_COMP
               and m.get("score_pour") is not None and m.get("score_contre") is not None]
    gf = sum(m["score_pour"] for m in matches) if matches else None
    ga = sum(m["score_contre"] for m in matches) if matches else None
    return {"entry": entry, "points": points, "gf": gf, "ga": ga, "played": len(matches)}


def _best_of(seasons, value, better):
    """Meilleure saison de `seasons` selon `value(s)` (ex-aequo : toutes conservées,
    la plus ancienne en premier). `better` = max ou min."""
    scored = [(value(s), s) for s in seasons if value(s) is not None]
    if not scored:
        return None
    target = better(v for v, _ in scored)
    return [s for v, s in scored if v == target]


def _season_stat_record(winners, field):
    if not winners:
        return None
    first = winners[0]
    return {"value": first[field], "played": first["played"], "division": first["division"],
            "level": first["level"], "seasons": [s["short"] for s in winners]}


def _drought_records(rows):
    """Plus longues périodes sans titre (en nombre de saisons consécutives) :
    sans titre de champion de D1 et sans aucun trophée. Une saison hors championnat
    suivi compte comme « sans titre ». Le décompte démarre à la 1re saison suivie ;
    `ongoing` = la série court encore à la dernière saison."""
    def longest(has_title):
        best = cur = 0
        best_start = best_end = cur_start = None
        for i, r in enumerate(rows):
            if has_title(r):
                cur, cur_start = 0, None
                continue
            if cur == 0:
                cur_start = i
            cur += 1
            if cur > best:
                best, best_start, best_end = cur, cur_start, i
        if best == 0:
            return None
        return {"nb": best, "debut": rows[best_start]["short"], "fin": rows[best_end]["short"],
                "ongoing": best_end == len(rows) - 1}

    def champion(r):
        return r.get("level") == 1 and r.get("rank") == 1

    def any_title(r):
        return bool(r.get("titles"))

    return {"champion": longest(champion), "any": longest(any_title)}


def club_extended_records(contexts, club_name):
    """Records de saison du club (11.1.8). Renvoie {} si le club n'a aucun classement.

    - worst : pire place (division la plus basse, puis pire rang) ;
    - best_points / best_attack / best_defense : meilleure saison en points, en
      buts marqués, en buts encaissés (le moins). Comparés PAR MATCH, pour ne pas
      favoriser une division à plus de matchs ; le total et le nombre de matchs
      sont fournis pour l'affichage ;
    - drought : cf. _drought_records.
    """
    hist = club_season_history(contexts, club_name)
    rows = hist["rows"]
    played_rows = [r for r in rows if r.get("level") is not None]
    if not played_rows:
        return {}
    worst_key = max((r["level"], r["rank"]) for r in played_rows)
    worst_rows = [r for r in played_rows if (r["level"], r["rank"]) == worst_key]
    worst = {"level": worst_key[0], "rank": worst_key[1], "size": worst_rows[0]["size"],
             "division": worst_rows[0].get("division_name") or worst_rows[0]["division"],
             "seasons": [r["short"] for r in worst_rows]}

    seasons = [c for c in (contexts or []) if c.get("season_label")]
    ctxs = seasons[len(seasons) - len(rows):]
    stats = []
    for r, ctx in zip(rows, ctxs):
        if r.get("level") is None:
            continue
        rec = _league_record(ctx, club_name)
        if not rec:
            continue
        stats.append({"short": r["short"], "division": r.get("division_name") or r["division"],
                      "level": r["level"], "points": rec["points"], "gf": rec["gf"],
                      "ga": rec["ga"], "played": rec["played"]})

    def per_match(field):
        return lambda s: (s[field] / s["played"]) if s[field] is not None and s["played"] else None

    # Pour les points, le nombre de matchs vient des buts ; sans matchs (très ancien
    # contexte), on retombe sur le total brut.
    def points_value(s):
        if s["points"] is None:
            return None
        return s["points"] / s["played"] if s["played"] else None

    return {
        "worst": worst,
        "best_points": _season_stat_record(_best_of(stats, points_value, max), "points"),
        "best_attack": _season_stat_record(_best_of(stats, per_match("gf"), max), "gf"),
        "best_defense": _season_stat_record(_best_of(stats, per_match("ga"), min), "ga"),
        "drought": _drought_records(rows),
    }


def transfer_records(events):
    """Plus gros transfert ENTRANT et SORTANT du club (11.1.8) d'après la liste
    produite par report_generator._club_transfer_events (arrivées/départs payants,
    `montant` > 0). Ex-aequo : le premier en date est conservé. Renvoie
    {"in": event|None, "out": event|None}."""
    paid = [e for e in reversed(events or []) if (e.get("montant") or 0) > 0]   # plus ancien d'abord
    def biggest(sens):
        best = None
        for e in paid:
            if e.get("sens") == sens and (best is None or e["montant"] > best["montant"]):
                best = e
        return best
    return {"in": biggest("Arrivée"), "out": biggest("Départ")}
