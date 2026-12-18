"""
v13.8.0 : compléments de match déduits de données déjà présentes (idées n°4 et n°6) :

  * annotate() ajoute à chaque entrée des journaux de matchs (club_match_events / nation_match_events) :
      "formation" : schéma réellement aligné, déduit des postes des 11 titulaires (ex. "4-3-3" = défenseurs-milieux-attaquants) ;
                    absent si la composition n'est pas complète (petites équipes dont seule une partie du onze est suivie) ;
      "tactique" / "style" : tactique et style de l'entraîneur EN POSTE pendant la saison (liste des coachs d'avant l'intersaison).
    Le journal de chaque équipe contient son propre exemplaire du match (même match_id chez l'adversaire) : la formation de
    l'adversaire s'obtient donc en retrouvant l'entrée de l'autre équipe par match_id.
  * timeline() reconstitue, à la demande et sans rien stocker, la chronologie remplacements + cartons d'un match d'après
    "lineup" (entrée / sortie / cartons avec leur minute).

Aucun appel au générateur aléatoire. Arbitre et stade ne sont pas ajoutés : ces données n'existent pas dans le moteur et les
inventer demanderait de les modéliser (décision à prendre séparément).
"""

_DEF = {"DC", "DG", "DD"}
_MID = {"M", "MD", "MO"}
_ATT = {"BU", "AG", "AD"}


def formation_of(lineup):
    """'4-3-3' d'après les postes des titulaires ; None si le onze n'est pas complet ou si un poste est inconnu."""
    starters = [v.get("post") for v in (lineup or {}).values() if v.get("titulaire")]
    if len(starters) != 11:
        return None
    d = sum(p in _DEF for p in starters)
    m = sum(p in _MID for p in starters)
    a = sum(p in _ATT for p in starters)
    g = sum(p == "G" for p in starters)
    if g != 1 or d + m + a != 10:
        return None
    return f"{d}-{m}-{a}"


def _coach_maps(coaches):
    clubs, nations = {}, {}
    for c in coaches or []:
        team = getattr(c, "club", None)
        if not isinstance(team, str):
            continue
        (nations if getattr(c, "team_type", "club") == "selection" else clubs).setdefault(team, c)
    return clubs, nations


def annotate(club_match_events, nation_match_events, season_coaches):
    """Ajoute formation / tactique / style aux matchs (idempotent). Renvoie le nombre de matchs annotés."""
    clubs, nations = _coach_maps(season_coaches)
    done = 0
    for events, coach_by_team in ((club_match_events, clubs), (nation_match_events, nations)):
        for team, matches in (events or {}).items():
            coach = coach_by_team.get(team)
            for m in matches or []:
                if "formation" in m:
                    continue
                m["formation"] = formation_of(m.get("lineup"))
                m["tactique"] = getattr(coach, "tactic", None) if coach else None
                m["style"] = getattr(coach, "style", None) if coach else None
                done += 1
    return done


_CARD = {"J": "carton_jaune", "R": "carton_rouge"}


def timeline(match):
    """[{"min", "type": "entree"|"sortie"|"carton_jaune"|"carton_rouge", "joueur", "raison"?}] trié par minute."""
    events = []
    for name, v in ((match or {}).get("lineup") or {}).items():
        if v.get("entree") is not None:
            events.append({"min": v["entree"], "type": "entree", "joueur": name})
        if v.get("sortie") is not None:
            events.append({"min": v["sortie"], "type": "sortie", "joueur": name, "raison": v.get("raison")})
        for card in v.get("cards") or []:
            events.append({"min": card.get("m"), "type": _CARD.get(card.get("t"), str(card.get("t"))), "joueur": name})
    return sorted(events, key=lambda e: (e["min"] is None, e["min"] or 0, e["type"]))
