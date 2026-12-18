# -*- coding: utf-8 -*-
# v13.5.15 : nouveau module (onglet « Négatif » des joueurs relié aux matchs et au calendrier)
"""
match_negatif.py -- v13.5.15 : relie les blessures et les suspensions d'un joueur à des MATCHS précis.

Avant la 13.5.15 l'onglet « Négatif » d'une fiche joueur ne contenait que les blessures et suspensions tirées par le moteur
(Player.blessure / Player.ban). Deux choses manquaient :
  - les CARTONS : un carton rouge (2e jaune ou rouge direct) et le cumul de jaunes suspendent bien le joueur dans les compositions
    (cf. match_detail.py), mais cette suspension n'était écrite nulle part dans son historique ;
  - le LIEN avec les matchs : ni le match où la blessure / le carton est survenu, ni les matchs manqués (donc les matchs « enlevés » du
    calendrier du club) n'étaient retraçables.

record() est appelée par players.player_saison() pour chaque équipe, une fois les compositions, les cartons et le détail des matchs posés
(match_detail.finalize). Elle relit les matchs de l'équipe dans l'ordre de l'historique et complète les entrées d'historique des joueurs :

  injury_history[i]["match"]        : match de la blessure (si elle est survenue en match) -- {id, saison, scope, adv, comp, tour, sc, res,
                                      terrain, minute}
  injury_history[i]["manques"]      : matchs manqués sur cette blessure (cette saison ; le reliquat d'une blessure déjà ancienne est rattaché
                                      à elle, saison par saison) -- liste de {id, saison, scope, adv, comp, tour, sc, res, terrain}
  suspension_history[i]             : NOUVELLES entrées « carton » (source = "carton") : motif, match du carton, matchs manqués, durée purgée

stamp_dates() ajoute ensuite la date de chaque match (calendrier de la saison, construit plus tard dans run_simulation) : « d » = AAAA-MM-JJ.
Rien n'est tiré au sort ici : tout vient du détail déjà simulé (cartons, absents, sorties sur blessure).
"""

# v13.5.15 : gravité d'une suspension de carton d'après le nombre de matchs purgés
def _tier_of(duree):
    if duree >= 3:
        return "grave"
    if duree == 2:
        return "moyenne"
    return "légère"


# v13.5.15 : version compacte et stable d'un match (ce qui est écrit dans l'historique du joueur)
def _brief(m, saison, scope, minute=None):
    b = {"id": m.get("match_id"), "saison": saison, "scope": scope, "adv": m.get("adversaire"), "comp": m.get("competition"),
         "tour": m.get("tour"), "sc": f"{m.get('score_pour', 0)}-{m.get('score_contre', 0)}", "res": m.get("resultat"),
         "terrain": m.get("terrain")}
    if minute is not None:
        b["minute"] = minute
    return b


# v13.5.15 : motif affiché d'une suspension de carton
def _red_motif(card, scope):
    why = (card.get("why") or "").lower()
    base = "Carton rouge (2e jaune)" if "jaune" in why else "Carton rouge direct"
    return base + (" en sélection" if scope == "nation" else "")


def record(team, matches, players, plans, season_label, scope="club", season_bans=None):   # v13.7.9 : + season_bans
    """v13.5.15 : complète blessures et suspensions des joueurs de `team` d'après ses matchs de la saison.
    `matches` : événements de l'équipe (club_match_events[team] / nation_match_events[team]), dans l'ordre de jeu, avec m["detail"] et les
    compositions déjà posés ; `players` : joueurs de l'équipe ; `plans` : plan de blessures de la saison {nom: {"carry", "new", ...}}
    (players._injury_plan) ; `scope` : "club" ou "nation". Renvoie (nb d'entrées carton créées, nb de blessures reliées à un match).
    v13.7.9 : `season_bans` = liste des suspensions de la SAISON du moteur (player_saison) : chaque suspension de carton y est ajoutée (une ligne par rouge ou cumul de
    jaunes, avec la durée réellement purgée), au lieu de ne contenir que les tirages aléatoires de Player.ban() (~25 par saison pour plus de 600 suspensions de cartons dans le top 5)."""
    by_name = {p.name: p for p in players}
    inj_miss = {}     # nom -> [match] manqués sur blessure, dans l'ordre
    sus_open = {}     # nom -> dernière suspension de carton ouverte (reçoit les matchs de suspension suivants)
    created = linked = 0
    created_entries = []   # v13.7.9 : [(joueur, entrée)] des suspensions de carton créées, pour season_bans
    # v13.5.17 : les matchs sont parcourus dans l'ordre RÉEL du calendrier (date posée par le moteur), pas dans l'ordre où le moteur les a joués :
    # le reliquat d'une blessure ancienne = les PREMIERS matchs de la saison, une suspension purge les matchs SUIVANTS dans le temps
    matches = sorted(matches or [], key=lambda x: (x.get("date") or "9999-99-99", x.get("match_id") or 0))
    for m in matches:
        mid = m.get("match_id")
        if mid is None:
            continue
        det = m.get("detail") or {}
        # 1. absents de CE match : un suspendu purge un match (rattaché à son dernier carton), un blessé manque un match
        for n, why in det.get("absents") or []:
            if str(why).startswith("blessé"):
                inj_miss.setdefault(n, []).append(m)
            elif why == "suspendu":
                e = sus_open.get(n)
                if e is not None:
                    e["manques"].append(_brief(m, season_label, scope))
                    e["duree_matchs"] = len(e["manques"])
        # 2. événements du match : sortie sur blessure, carton rouge, cumul de jaunes (suspension valable dès le match suivant)
        for n, le in (m.get("lineup") or {}).items():
            p = by_name.get(n)
            if p is None:
                continue
            if scope == "club" and le.get("raison") == "blessure" and le.get("blessure"):
                plan = plans.get(n) or {}
                e = plan.get("new")
                if e is not None and e.get("type") == le["blessure"].get("type"):
                    e["match"] = _brief(m, season_label, scope, le.get("sortie"))
                    e.setdefault("manques", [])
                    linked += 1
            motif = minute = None
            for c in le.get("cards") or []:
                if c.get("t") == "R":
                    motif, minute = _red_motif(c, scope), c.get("m")
                elif c.get("t") == "J" and c.get("cumul") and motif is None:
                    motif, minute = "Cumul de cartons jaunes" + (" en sélection" if scope == "nation" else ""), c.get("m")
            if motif is not None:
                entry = {"saison": season_label, "club": getattr(p, "club", None) if scope == "nation" else team,
                         "age": getattr(p, "age", None), "duree_matchs": 0, "motif": motif, "gravite": "légère", "chronique": False,
                         "source": "carton", "scope": scope, "match": _brief(m, season_label, scope, minute), "manques": []}
                if scope == "nation":
                    entry["equipe"] = team
                p.suspension_history.append(entry)
                sus_open[n] = entry
                created += 1
                created_entries.append((p, entry))   # v13.7.9
    # fin de saison : gravité d'après les matchs purgés ; une suspension non purgée (carton en fin de saison) est signalée
    for e in sus_open.values():
        e["gravite"] = _tier_of(e["duree_matchs"])
        if e["duree_matchs"] == 0:
            e["fin_saison"] = True
    # v13.7.9 : TOUTES les suspensions de carton rejoignent la liste des suspensions de la saison (durée finale : une suspension ouverte a reçu ses matchs purgés ci-dessus ;
    # une suspension d'un carton antérieur déjà remplacée par un nouveau carton garde la durée purgée jusque-là)
    if season_bans is not None:
        for p_, e_ in created_entries:
            e_["gravite"] = _tier_of(e_["duree_matchs"])   # aussi pour une suspension remplacée par un carton plus récent (restée « légère » avant)
            season_bans.append({"name": p_.name, "club": e_.get("club"), "post": p_.post.nom, "duree_matchs": e_["duree_matchs"], "motif": e_["motif"],
                                "gravite": e_["gravite"], "chronique": False, "source": "carton", "scope": scope})
    # blessures : les premiers matchs manqués de la saison sont le reliquat d'une blessure ANTÉRIEURE, les suivants la blessure de cette saison
    for n, ms in (inj_miss.items() if scope == "club" else ()):   # v13.5.17 : en sélection, les absents sur blessure sont des blessures de CLUB : pas de rattachement
        p = by_name.get(n)
        if p is None:
            continue
        plan = plans.get(n) or {}
        new = plan.get("new")
        carry = int(plan.get("carry") or 0) if new is not None else len(ms)
        old, mine = ms[:carry], ms[carry:]
        prior = [e for e in (getattr(p, "injury_history", None) or []) if e is not new]
        for m in old:
            if not prior:
                break
            target = next((e for e in prior if "manques" in e and len(e["manques"]) < (e.get("duree_matchs") or 0)), prior[-1])
            target.setdefault("manques", []).append(_brief(m, season_label, scope))
        if new is not None:
            new.setdefault("manques", []).extend(_brief(m, season_label, scope) for m in mine)
    return created, linked


def stamp_dates(players, season_label, cal, date_of):
    """v13.5.15 : pose « d » (date AAAA-MM-JJ du calendrier) sur le match et les matchs manqués des entrées de la saison `season_label`.
    `cal` : calendrier de la saison ; `date_of(cal, match_id)` : calendar_season.date_of. Renvoie le nombre de matchs datés."""
    n = 0
    for p in players or []:
        for hist in (getattr(p, "injury_history", None) or (), getattr(p, "suspension_history", None) or ()):
            for e in hist:
                for b in [e.get("match")] + list(e.get("manques") or []):
                    # le reliquat d'une blessure ancienne reçoit des matchs manqués de la saison en cours : on date par match, pas par entrée
                    if b and b.get("saison") == season_label and b.get("id") is not None and not b.get("d"):
                        d = date_of(cal, b["id"])
                        if d:
                            b["d"] = d
                            n += 1
    return n
