# -*- coding: utf-8 -*-
"""
u21_competitions.py -- Compétitions des équipes U21 (v12.5.0).

Une U21 joue SI elle peut aligner un onze complet : au moins un joueur valide par poste de sa tactique, en nombre de
titulaires de ce poste (cf. u21_teams.can_field_eleven).

  1. CHAMPIONNAT U21 NATIONAL : toutes les U21 qualifiées d'un même pays, toutes divisions confondues (le niveau de
     division de l'équipe première n'a aucune importance), s'affrontent en matchs aller-retour. Plus de
     MAX_GROUP_SIZE équipes dans un pays : poules tirées au sort puis finale entre les vainqueurs de poule.
  2. YOUTH LEAGUE : les U21 qualifiées dont l'équipe première a disputé une coupe d'Europe (Ligue des Champions,
     Ligue Europa, Ligue Europa Conférence) cette saison. Poules de 4 (aller-retour), les deux premiers se
     qualifient, puis élimination directe en un match (tirs au but en cas d'égalité).

# v12.5.4 : ces compétitions se jouent APRÈS le mercato (juste avant player_saison), avec les effectifs de la nouvelle saison.
Les matchs sont de vrais match.Club.match() : ils alimentent Club.historique, donc les buts / passes / matchs de
chaque joueur U21 (players.player_saison les répartit comme pour n'importe quelle équipe).

Les titres sont ajoutés à `trophy_history` de chaque joueur de l'équipe titrée (et de son coach), ce qui les fait
apparaître dans l'historique des joueurs (« Détail des titres » et « Historique des Saisons ») ; les compteurs
`u21_champ` / `youth_league` du joueur sont aussi incrémentés.
"""

import random

import u21_teams

# v12.5.0
MAX_GROUP_SIZE = 20            # au-delà, un pays est scindé en poules
YOUTH_GROUP_SIZE = 4
EUROPE_LABELS = ("Ligue des Champions", "Ligue Europa", "Ligue Europa Conférence", "Barrage - Ligue")
LABEL_NATIONAL = "Championnat U21"
LABEL_YOUTH = "Youth League"
KIND_NATIONAL = "u21_champ"
KIND_YOUTH = "youth_league"


def _goal_diff(club, competition):
    gd = 0
    for h in club.historique:
        if h.get("competition", "").startswith(competition):
            gd += h["score_pour"] - h["score_contre"]
    return gd


# v12.6.7 : matchs d'une équipe dans une phase (infobulle au survol du nom dans les classements, comme les compétitions seniors :
# même format que match.py::phase_matches = [{"adv", "pf", "pc", "t"}])
def phase_matches_of(club, competition):
    return [{"adv": h["adversaire"], "pf": h["score_pour"], "pc": h["score_contre"], "t": h.get("terrain")}
            for h in club.historique if h.get("competition") == competition]


def _table(clubs, competition):
    """Classement trié : points, différence de buts, buts marqués, tirage."""
    def gf(c):
        return sum(h["score_pour"] for h in c.historique if h.get("competition", "").startswith(competition))
    return sorted(clubs, key=lambda c: (-c.point, -_goal_diff(c, competition), -gf(c), random.random()))


def _round_robin(clubs, competition):
    import match as _match_mod   # v13.5.17 : rondes (temps de saison des blessures)
    _match_mod.begin_round_robin(clubs, competition)
    for c in clubs:
        c.point = 0
    for i, j in _match_mod.rr_play_order(clubs, competition):   # v13.5.19 : ordre du calendrier (ronde par ronde)
        clubs[i].match(clubs[j], competition=competition)
    return _table(clubs, competition)


# v12.6.4 : séances de tirs au but jouées cette saison, par match_id : {mid: {"a", "b", "pa", "pb", "attempts"}} (les tireurs
# sont tirés ensuite avec table.penalty_takers, comme pour les coupes seniors). Lu par play_season et par u21_nations.
PENALTIES = {}


def shooters_of(plist, team_name, score, attempts, squads):
    """v12.6.4 : tireurs d'une séance de tirs au but (table.penalty_takers, comme les coupes seniors). Les équipes U21 n'ont que
    quelques joueurs suivis : un joueur ne tire qu'une fois, les tirs suivants sont attribués à « Tireur N » (joueurs non suivis)."""
    import table
    takers = table.penalty_takers(plist, team_name, score, attempts, squads=squads)
    seen = set()
    for i, t in enumerate(takers, start=1):
        if t["name"] in seen:
            t["name"] = f"Tireur {i}"
        seen.add(t["name"])
    return takers


def _tie(a, b, competition):
    """Un match sec (terrain neutre) ; tirs au but si égalité. Renvoie (vainqueur, perdant, score_txt, match_id)."""
    sa, sb = a.match(b, domicile=False, competition=competition, knockout=True)
    # v12.5.2 : match_id du match (posé par Club._record_match) : sert à retrouver les buteurs dans club_match_events
    mid = a.historique[-1].get("match_id") if a.historique else None
    if sa > sb:
        return a, b, f"{sa}-{sb}", mid
    if sb > sa:
        return b, a, f"{sb}-{sa}", mid
    w, pa, pb, _attempts = a.penalty(b)
    if mid is not None:   # v12.6.4 : on garde le nombre de tireurs pour détailler la séance (qui a marqué / raté)
        PENALTIES[mid] = {"a": a.nom, "b": b.nom, "pa": pa, "pb": pb, "attempts": _attempts}
    return ((a, b, f"{sa}-{sb} ({pa}-{pb} t.a.b.)", mid) if w == 1
            else (b, a, f"{sb}-{sa} ({pb}-{pa} t.a.b.)", mid))


def _knockout(clubs, competition):
    """Élimination directe ; les meilleurs niveaux reçoivent un exempt si le nombre n'est pas une puissance de 2.
    Renvoie (champion, finaliste, [tours]) avec tours = [(libellé, [(vainqueur, perdant, score, match_id)])] (v12.5.2 : + match_id)."""
    teams = sorted(clubs, key=lambda c: -(c.atq + c.defense))
    rounds = []
    while len(teams) > 1:
        n = len(teams)
        size = 1
        while size * 2 <= n:
            size *= 2
        # n teams -> size*2 > n >= size ; si n n'est pas une puissance de 2, les (2*size - n) mieux classés sont exemptés
        if size < n:
            nb_bye = 2 * size - n
            bye, playing = teams[:nb_bye], teams[nb_bye:]
        else:
            bye, playing = [], teams
        random.shuffle(playing)
        label = {1: "Finale", 2: "Demi-finales", 4: "Quarts de finale", 8: "Huitièmes de finale"}.get(
            (len(playing) + len(bye)) // 2, "Tour préliminaire")
        results, winners = [], []
        for i in range(0, len(playing) - 1, 2):
            w, l, sc, mid = _tie(playing[i], playing[i + 1], f"{competition} - {label}")   # v12.5.2 : + match_id
            results.append((w, l, sc, mid))
            winners.append(w)
        teams = bye + winners
        rounds.append((label, results))
    final = rounds[-1][1][0] if rounds and rounds[-1][1] else None
    champion = teams[0]
    finalist = final[1] if final else None
    return champion, finalist, rounds


def _national(clubs_by_country):
    out = {}
    for country, clubs in sorted(clubs_by_country.items()):
        if len(clubs) < 2:
            continue
        random.shuffle(clubs)
        ngroups = max(1, -(-len(clubs) // MAX_GROUP_SIZE))
        groups = [clubs[i::ngroups] for i in range(ngroups)]
        tables, winners = [], []
        for g in groups:
            t = _round_robin(g, f"{LABEL_NATIONAL} ({country})")
            tables.append(t)
            winners.append(t[0])
        if len(winners) > 1:
            champion, _, _ = _knockout(winners, f"{LABEL_NATIONAL} ({country})")
        else:
            champion = winners[0]
        out[country] = {"champion": champion, "tables": tables}
    return out


def _youth_league(clubs):
    """Poules de 4 (aller-retour) puis élimination directe. Renvoie le détail ou None si < 2 équipes."""
    if len(clubs) < 2:
        return None
    comp = LABEL_YOUTH
    clubs = sorted(clubs, key=lambda c: -(c.atq + c.defense))
    if len(clubs) < 2 * YOUTH_GROUP_SIZE:
        champion, finalist, rounds = _knockout(clubs, comp)
        return {"champion": champion, "finalist": finalist, "groups": [], "rounds": rounds, "participants": clubs}
    ngroups = len(clubs) // YOUTH_GROUP_SIZE
    # chapeaux : les ngroups meilleurs en tête de poule, etc. (tirage dans chaque chapeau)
    hats = [clubs[i * ngroups:(i + 1) * ngroups] for i in range(-(-len(clubs) // ngroups))]
    groups = [[] for _ in range(ngroups)]
    for hat in hats:
        random.shuffle(hat)
        for i, c in enumerate(hat):
            groups[i % ngroups].append(c)
    tables, qualified = [], []
    for g in groups:
        t = _round_robin(g, f"{comp} - Poule")
        tables.append(t)
        qualified.extend(t[:2])
    champion, finalist, rounds = _knockout(qualified, comp)
    return {"champion": champion, "finalist": finalist, "groups": tables, "rounds": rounds, "participants": clubs}


def _award_title(winner, player_list, coach_list, kind, label, season_label):
    """Ajoute le titre à chaque joueur de l'équipe (trophy_history + compteur) et à son coach."""
    entry = {"saison": season_label, "kind": kind, "competition": label, "equipe": winner.nom}
    n = 0
    for p in player_list:
        if p.club == winner.nom:
            if getattr(p, "trophy_history", None) is None:
                p.trophy_history = []
            p.trophy_history.append(dict(entry))
            setattr(p, kind, getattr(p, kind, 0) + 1)
            n += 1
    for c in coach_list:
        if getattr(c, "club", None) == winner.nom:
            if getattr(c, "trophy_history", None) is None:
                c.trophy_history = []
            c.trophy_history.append(dict(entry, major=False))
            setattr(c, kind, getattr(c, kind, 0) + 1)
            break
    return n


def europe_clubs_of(club_objects):
    """Noms des clubs ayant disputé au moins un match de coupe d'Europe (historique de la saison)."""
    out = set()
    for c in club_objects:
        if any(str(h.get("competition", "")).startswith(EUROPE_LABELS) for h in c.historique):
            out.add(c.nom)
    return out


def play_season(u21_clubs, player_list, coach_list, europe_club_names, season_label):
    """Joue les compétitions U21 de la saison. Renvoie (résumé pour le rapport, {nom_u21: [libellés de compétitions]}).

    résumé = {"season", "national": [{"country","champion","table":[{rank,name,points,gd}]}], "youth_league": {...}|None}"""
    u21_teams.update_levels(u21_clubs, player_list, coach_list)
    squads = {}
    for p in player_list:
        if p.club in u21_clubs:
            squads.setdefault(p.club, []).append(p)
    eligible = [c for name, c in u21_clubs.items() if u21_teams.can_field_eleven(name, squad_by_team=squads)]
    for c in u21_clubs.values():
        c.point = 0
        c.historique = []
    summary = {"season": season_label, "national": [], "youth_league": None}
    labels = {}
    if len(eligible) < 2:
        return summary, labels

    by_country = {}
    for c in eligible:
        by_country.setdefault(u21_teams.country_of(c.nom) or "?", []).append(c)
    for country, res in _national(by_country).items():
        champion = res["champion"]
        _award_title(champion, player_list, coach_list, KIND_NATIONAL, f"{LABEL_NATIONAL} ({country})", season_label)
        table = []
        for t in res["tables"]:
            for i, c in enumerate(t, start=1):
                table.append({"rank": i, "name": c.nom, "points": c.point,
                              "gd": _goal_diff(c, f"{LABEL_NATIONAL} ({country})"),
                              "matches": phase_matches_of(c, f"{LABEL_NATIONAL} ({country})")})   # v12.6.7 : survol = matchs de l'équipe
                labels.setdefault(c.nom, []).append(
                    f"{LABEL_NATIONAL} ({country}) : {i}e / {len(t)}" + (" — Champion" if c is champion else ""))
        print(f"[U21 {season_label}] Champion U21 {country} : {champion.nom}")
        summary["national"].append({"country": country, "champion": champion.nom, "table": table})

    euro = [c for c in eligible if u21_teams.parent_of(c.nom) in europe_club_names]
    yl = _youth_league(euro)
    if yl:
        champion = yl["champion"]
        _award_title(champion, player_list, coach_list, KIND_YOUTH, LABEL_YOUTH, season_label)
        print(f"[U21 {season_label}] Youth League : {champion.nom} bat {yl['finalist'].nom if yl['finalist'] else '?'} en finale")
        for c in yl["participants"]:
            labels.setdefault(c.nom, []).append(
                f"{LABEL_YOUTH} : " + ("Vainqueur" if c is champion
                                       else "Finaliste" if c is yl["finalist"] else "Participant"))
        # v12.6.4 : tireurs des séances de tirs au but de la Youth League (même rendu que les coupes seniors)
        _shooters = {}
        for _lbl, _res in yl["rounds"]:
            for w, l, sc, mid in _res:
                pen = PENALTIES.get(mid)
                if pen:
                    pw, pl = (pen["pa"], pen["pb"]) if pen["a"] == w.nom else (pen["pb"], pen["pa"])
                    _shooters[mid] = {w.nom: shooters_of(player_list, w.nom, pw, pen["attempts"], squads),
                                      l.nom: shooters_of(player_list, l.nom, pl, pen["attempts"], squads)}
        summary["youth_league"] = {
            "penalty_shooters": _shooters,
            "champion": champion.nom, "finalist": yl["finalist"].nom if yl["finalist"] else None,
            "participants": [c.nom for c in yl["participants"]],
            # v12.6.7 : + matchs de l'équipe en poule (infobulle au survol du nom)
            "groups": [[{"name": c.nom, "points": c.point, "matches": phase_matches_of(c, f"{LABEL_YOUTH} - Poule")} for c in g]
                       for g in yl["groups"]],
            # v12.5.2 : + match_id de chaque match (buteurs de la page Youth League)
            "rounds": [(lbl, [(w.nom, l.nom, sc, mid) for w, l, sc, mid in res]) for lbl, res in yl["rounds"]],
        }
    return summary, labels
