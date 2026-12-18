"""
v13.9.0 : compléments de la ligne de saison des joueurs (idée n°1), ajoutés à `Player.season_history`.

Tout est relu dans les matchs de la saison déjà construits par players.player_saison (club_match_events / nation_match_events) :
composition (`lineup`), buteurs / passeurs (`scorers` / `passers`) et fiche de match (`detail` : notes, joueur du match, penaltys,
absents). Aucun appel au générateur aléatoire, rien de nouveau n'est tiré : seulement des comptages.

Clés ajoutées à chaque ligne de season_history (côté club, puis les mêmes suffixées « _selection » pour la sélection A) :
  - "joueur_du_match"       : nombre de matchs où le joueur a été désigné joueur du match ;
  - "penaltys"              : {"tires", "marques", "rates"} (penaltys pendant le match, hors séances de tirs au but) ;
  - "par_competition"       : {competition: {"matchs", "buts", "passes"}} ("matchs" = apparitions dans la composition) ;
  - "matchs_manques"        : {"blessure", "suspension", "total"} (matchs de l'équipe où le joueur figure parmi les absents).

Convention : une valeur vaut None quand l'équipe n'a ni composition ni fiche de match suivie cette saison (petites équipes, la
plupart des U21...) : on ne sait pas, ce n'est pas 0. Dans "par_competition", "matchs" vaut None pour la même raison, alors que
buts et passes restent connus (ils viennent des buteurs / passeurs, présents même sans composition). Les anciennes lignes
(sauvegardes d'avant la 13.9.0) n'ont pas ces clés : les lecteurs doivent passer par .get().
"""

KEYS_CLUB = ("joueur_du_match", "penaltys", "par_competition", "matchs_manques")
KEYS_SELECTION = tuple(f"{k}_selection" for k in KEYS_CLUB)


def _blank():
    return {"motm": 0, "pens": {"tires": 0, "marques": 0, "rates": 0}, "comp": {}, "miss": {"blessure": 0, "suspension": 0, "total": 0}}


def _comp_entry(stats, comp, tracked):
    return stats["comp"].setdefault(comp or "?", {"matchs": 0 if tracked else None, "buts": 0, "passes": 0})


def build(events_by_team):
    """{équipe: {"tracked": bool, "detail": bool, "players": {nom: stats}}} pour toutes les équipes de `events_by_team`.
    tracked = au moins un match de l'équipe a une composition ; detail = au moins un match a une fiche (notes, penaltys, absents)."""
    out = {}
    for team, matches in (events_by_team or {}).items():
        matches = matches or []
        tracked = any(m.get("lineup") for m in matches)
        has_detail = any(m.get("detail") for m in matches)
        per = {}
        get = lambda n: per.setdefault(n, _blank())
        for m in matches:
            comp = m.get("competition")
            lineup = m.get("lineup")
            if lineup:
                for n in lineup:
                    _comp_entry(get(n), comp, True)["matchs"] += 1
            for s in m.get("scorers") or []:
                _comp_entry(get(s["name"]), comp, tracked)["buts"] += s.get("buts", 0)
            for s in m.get("passers") or []:
                _comp_entry(get(s["name"]), comp, tracked)["passes"] += s.get("passes", 0)
            d = m.get("detail")
            if not d:
                continue
            if d.get("motm") and (lineup is None or d["motm"] in lineup):   # la fiche porte le joueur du match des DEUX équipes
                get(d["motm"])["motm"] += 1
            for pen in d.get("penalties") or []:
                pst = get(pen["name"])["pens"]
                pst["tires"] += 1
                pst["marques" if pen.get("scored") else "rates"] += 1
            for a in d.get("absents") or []:
                name, raison = a[0], (a[1] if len(a) > 1 else "") or ""
                ms = get(name)["miss"]
                ms["suspension" if raison.startswith("suspendu") else "blessure"] += 1
                ms["total"] += 1
        out[team] = {"tracked": tracked, "detail": has_detail, "players": per}
    return out


def row_fields(index, team, name, suffix=""):
    """Les 4 clés à ajouter à une ligne de season_history pour le joueur `name` de l'équipe `team` (suffix "" ou "_selection").
    Équipe absente de l'index (joueur libre, non sélectionné...) : tout à None."""
    info = (index or {}).get(team)
    if info is None:
        return {f"{k}{suffix}": None for k in KEYS_CLUB}
    st = info["players"].get(name) or _blank()
    detail = info["detail"]
    return {
        f"joueur_du_match{suffix}": st["motm"] if detail else None,
        f"penaltys{suffix}": dict(st["pens"]) if detail else None,
        f"par_competition{suffix}": {c: dict(v) for c, v in st["comp"].items()},
        f"matchs_manques{suffix}": dict(st["miss"]) if detail else None,
    }


def penalty_rate(p):
    """(tirés, marqués) en carrière d'après season_history (club + sélection), pour les lignes qui ont l'information."""
    tires = marques = 0
    for h in getattr(p, "season_history", None) or []:
        for k in ("penaltys", "penaltys_selection"):
            v = h.get(k)
            if v:
                tires += v.get("tires", 0)
                marques += v.get("marques", 0)
    return tires, marques
