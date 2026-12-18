# -*- coding: utf-8 -*-
"""
captaincy.py — Système de CAPITANAT (ProFootball2027 7.0, "Captain Update").

Calqué sur coaches.py (même esprit : score composite recalculé chaque
intersaison, journal des mouvements pour le rapport HTML), mais pour le
brassard de capitaine/vice-capitaine, en club comme en sélection nationale.

Principe :
  - Chaque club (et chaque sélection) désigne un Capitaine ("C") et un
    Vice-capitaine ("VC") à l'intersaison, à partir de l'effectif tel qu'il
    se présente à ce moment-là (cf. run_simulation.py, appelé juste après
    coach_saison()).
  - Le choix repose sur un score de légitimité composite : ancienneté au
    club (poids le plus fort), âge/expérience (pic 27-34 ans), palmarès
    personnel, puis niveau/valeur du joueur (poids le plus faible).
  - Un FORT bonus de continuité est appliqué au capitaine et, dans une
    moindre mesure, au vice-capitaine en poste : le brassard ne change de
    tête qu'en cas de départ du club ou de chute nette de légitimité, pas
    pour un simple point d'écart d'une saison à l'autre.
"""

# ---------------------------------------------------------------------------
# Score de légitimité
# ---------------------------------------------------------------------------

# Pondérations (cf. décisions produit 7.0) : 1) ancienneté, 2) âge/expérience,
# 3) palmarès personnel, 4) niveau/valeur — du plus au moins important.
_TENURE_WEIGHT = 4.0        # jusqu'à 10 saisons prises en compte -> max 40
_TENURE_CAP_SEASONS = 10

_AGE_PEAK_LOW, _AGE_PEAK_HIGH = 27, 34   # pic de légitimité "âge/expérience"
_AGE_MAX_SCORE = 25.0
_AGE_FALLOFF = 2.2           # points perdus par année d'écart au pic

_TROPHY_WEIGHT = 1.0         # max 15 pts (troph. collectifs, plafonnés à 15)
_TROPHY_CAP = 15
_AWARD_WEIGHT = 1.0          # max 5 pts (distinctions individuelles, plafonnées à 5)
_AWARD_CAP = 5

_LEVEL_CAP_VALEUR = 150.0    # valeur marchande au-delà de laquelle le score plafonne
_LEVEL_MAX_SCORE = 12.0

# Bonus de continuité : FORT (cf. décision produit) — le titulaire du
# brassard doit être nettement dépassé pour être détrôné, pas juste devancé
# d'un point.
_CONTINUITY_CAPTAIN_BONUS = 22.0
_CONTINUITY_VICE_BONUS = 9.0

# Une indisponibilité longue durée (blessure encore lourde au moment du choix)
# fragilise nettement la légitimité, sans pour autant exclure d'office le
# joueur (il peut rester Vice-capitaine, ou redevenir Capitaine ensuite).
_LONG_INJURY_THRESHOLD_MONTHS = 6
_LONG_INJURY_MALUS_FACTOR = 0.6


def _individual_awards_count(player):
    return (
        getattr(player, "bo", 0) + getattr(player, "toty", 0) + getattr(player, "gobo", 0)
        + getattr(player, "uefam", 0) + getattr(player, "sdom", 0) + getattr(player, "yas", 0)
        + getattr(player, "bocaf", 0) + getattr(player, "pk", 0)
    )


def legitimacy_score(player, prev_role=None):
    """Score composite de légitimité au capitanat pour `player`, sachant son
    rôle de brassard AVANT ce recalcul (`prev_role` : None / "C" / "VC"),
    utilisé uniquement pour le bonus de continuité — jamais lu directement
    sur l'objet (cf. assign_captains, qui snapshote les rôles avant de les
    remettre à zéro)."""
    tenure = min(getattr(player, "club_tenure_seasons", 0) or 0, _TENURE_CAP_SEASONS)
    tenure_score = tenure * _TENURE_WEIGHT

    age = getattr(player, "age", 25) or 25
    if age < _AGE_PEAK_LOW:
        ecart = _AGE_PEAK_LOW - age
    elif age > _AGE_PEAK_HIGH:
        ecart = age - _AGE_PEAK_HIGH
    else:
        ecart = 0
    age_score = max(0.0, _AGE_MAX_SCORE - ecart * _AGE_FALLOFF)

    trophies = player.get_trophies() if hasattr(player, "get_trophies") else 0
    awards = _individual_awards_count(player)
    palmares_score = min(trophies, _TROPHY_CAP) * _TROPHY_WEIGHT + min(awards, _AWARD_CAP) * _AWARD_WEIGHT

    valeur = getattr(player, "valeur", 0) or 0
    level_score = min(valeur, _LEVEL_CAP_VALEUR) / _LEVEL_CAP_VALEUR * _LEVEL_MAX_SCORE

    score = tenure_score + age_score + palmares_score + level_score

    if getattr(player, "injured_months", 0) >= _LONG_INJURY_THRESHOLD_MONTHS:
        score *= _LONG_INJURY_MALUS_FACTOR

    if prev_role == "C":
        score += _CONTINUITY_CAPTAIN_BONUS
    elif prev_role == "VC":
        score += _CONTINUITY_VICE_BONUS

    return score


# ---------------------------------------------------------------------------
# Attribution club
# ---------------------------------------------------------------------------

HIERARCHY_DEPTH = 6   # v13.6.0 : nombre de joueurs classés dans la hiérarchie du brassard (C, VC, 3e, ...)


def assign_captains(club_list, player_list, season_label=None):
    """Recalcule le Capitaine/Vice-capitaine de CHAQUE club à partir de
    l'effectif actuel (`player_list`), avec bonus de continuité pour le
    titulaire en poste.

    Retourne une liste de "moves" (même esprit que coach_moves) : une entrée
    par club ayant un effectif suivi, avec le type de mouvement (premier
    capitaine / reconduction / changement) pour le rapport HTML. Chaque
    entrée porte aussi "level" (niveau du club, `club.nv`) pour permettre au
    rapport de ne mettre en avant que les mouvements des meilleurs clubs.
    """
    moves = []

    # Snapshot des rôles AVANT remise à zéro : nécessaire pour le bonus de
    # continuité (legitimacy_score) et pour le texte narratif ("X succède à
    # Y"), sans risquer de lire un rôle déjà réassigné à un autre joueur.
    prev_roles = {id(p): getattr(p, "captain_role", None) for p in player_list}
    for p in player_list:
        p.captain_role = None
        p.captain_rank = None   # v13.6.0 : rang dans la hiérarchie du brassard (0 = capitaine, 1 = vice, 2 = 3e...)

    # v12.3.0 : un joueur prêté ne porte pas le brassard de son club d'accueil (il reste « propriétaire » ailleurs)
    active = [p for p in player_list if getattr(p, "club", None) not in ("Suspendu", "Libre", "Retraite")
              and getattr(p, "loan_parent", None) is None]
    by_club = {}
    for p in active:
        by_club.setdefault(p.club, []).append(p)

    club_by_name = {c.nom: c for c in club_list}

    for club_name, squad in by_club.items():
        club_obj = club_by_name.get(club_name)
        if club_obj is None or not squad:
            continue

        prev_captain = next((p for p in squad if prev_roles.get(id(p)) == "C"), None)

        ranked = sorted(squad, key=lambda p: legitimacy_score(p, prev_roles.get(id(p))), reverse=True)
        new_captain = ranked[0]
        new_vice = ranked[1] if len(ranked) > 1 else None
        for _i, _p in enumerate(ranked[:HIERARCHY_DEPTH]):   # v13.6.0 : hiérarchie complète du brassard (sert aux matchs réels)
            _p.captain_rank = _i

        new_captain.captain_role = "C"
        if new_vice is not None:
            new_vice.captain_role = "VC"

        if prev_captain is None:
            move_type = "Premier capitaine"
            text = f"{new_captain.name} est désigné premier capitaine de {club_name}."
        elif prev_captain.name != new_captain.name:
            move_type = "Changement de capitaine"
            text = f"{new_captain.name} succède à {prev_captain.name} comme capitaine de {club_name}."
        else:
            move_type = "Reconduction"
            text = f"{new_captain.name} conserve le brassard de {club_name}."

        for p in (new_captain, new_vice):
            if p is None:
                continue
            role_label = "Capitaine" if p is new_captain else "Vice-capitaine"
            if not hasattr(p, "captain_history"):
                p.captain_history = []
            p.captain_history.append({"saison": season_label, "club": club_name, "role": role_label})

        moves.append({
            "club": club_name,
            "season": season_label,
            "type": move_type,
            "text": text,
            "captain": new_captain.name,
            "captain_note": new_captain.note,
            "captain_nat": new_captain.nat.gent,
            "vice_captain": new_vice.name if new_vice else None,
            "level": getattr(club_obj, "nv", 0),
        })

    return moves


# ---------------------------------------------------------------------------
# Attribution sélection nationale
# ---------------------------------------------------------------------------

def assign_national_captains(nation_squads, season_label=None, nation_list=None):
    """Même logique que assign_captains, mais pour les sélections
    nationales : `nation_squads` est le dict {nom_nation: [Player, ...]}
    déjà calculé par player_saison() (cf. run_simulation.py ::
    nation_squads_precomputed / players[11]).

    `nation_list` (optionnel) permet de renseigner "level" (niveau `nv` de
    la nation) dans chaque move, pour que le rapport ne mette en avant que
    les mouvements des meilleures sélections.

    Le brassard national (`nat_captain_role`) est totalement indépendant du
    brassard club (`captain_role`) : un joueur peut porter les deux, aucun,
    ou un seul des deux.
    """
    moves = []
    if not nation_squads:
        return moves

    nation_nv_by_name = {n.nom: getattr(n, "nv", 0) for n in (nation_list or [])}

    all_selected = [p for squad in nation_squads.values() for p in squad]
    prev_roles = {id(p): getattr(p, "nat_captain_role", None) for p in all_selected}
    for p in all_selected:
        p.nat_captain_role = None
        p.nat_captain_rank = None   # v13.6.0

    for nation_name, squad in nation_squads.items():
        squad = list(squad or [])
        if not squad:
            continue

        prev_captain = next((p for p in squad if prev_roles.get(id(p)) == "C"), None)

        ranked = sorted(squad, key=lambda p: legitimacy_score(p, prev_roles.get(id(p))), reverse=True)
        new_captain = ranked[0]
        new_vice = ranked[1] if len(ranked) > 1 else None
        for _i, _p in enumerate(ranked[:HIERARCHY_DEPTH]):   # v13.6.0
            _p.nat_captain_rank = _i

        new_captain.nat_captain_role = "C"
        if new_vice is not None:
            new_vice.nat_captain_role = "VC"

        if prev_captain is None:
            move_type = "Premier capitaine"
            text = f"{new_captain.name} est désigné premier capitaine de la sélection {nation_name}."
        elif prev_captain.name != new_captain.name:
            move_type = "Changement de capitaine"
            text = f"{new_captain.name} succède à {prev_captain.name} comme capitaine de {nation_name}."
        else:
            move_type = "Reconduction"
            text = f"{new_captain.name} conserve le brassard de {nation_name}."

        for p in (new_captain, new_vice):
            if p is None:
                continue
            role_label = "Capitaine" if p is new_captain else "Vice-capitaine"
            if not hasattr(p, "captain_history"):
                p.captain_history = []
            p.captain_history.append({"saison": season_label, "club": f"Sélection {nation_name}", "role": role_label})

        moves.append({
            "club": nation_name,
            "season": season_label,
            "type": move_type,
            "text": text,
            "captain": new_captain.name,
            "captain_note": new_captain.note,
            "vice_captain": new_vice.name if new_vice else None,
            "level": nation_nv_by_name.get(nation_name, 0),
        })

    return moves


# ---------------------------------------------------------------------------
# v12.10.4 : sélections U21
# ---------------------------------------------------------------------------
def assign_u21_captains(u21_squads, season_label=None):
    """Brassard de la sélection U21 : MÊME règle que assign_national_captains (score de légitimité, bonus de continuité), mais sur
    un attribut séparé (u21n_captain_role : None / "C" / "VC"), indépendant du brassard de la sélection A et du club. Ne touche pas
    à captain_history (les brassards U21 sont journalisés dans p.u21n_squad_log, cf. u21_nations). `u21_squads` :
    {nom de l'équipe (« France U21 »): [joueurs]}. Renvoie {nom de l'équipe: (capitaine, vice-capitaine ou None)}."""
    out = {}
    all_selected = [p for squad in (u21_squads or {}).values() for p in squad]
    prev_roles = {id(p): getattr(p, "u21n_captain_role", None) for p in all_selected}
    for p in all_selected:
        p.u21n_captain_role = None
        p.u21n_captain_rank = None   # v13.6.0
    for team, squad in (u21_squads or {}).items():
        squad = list(squad or [])
        if not squad:
            continue
        ranked = sorted(squad, key=lambda p: legitimacy_score(p, prev_roles.get(id(p))), reverse=True)
        captain, vice = ranked[0], (ranked[1] if len(ranked) > 1 else None)
        for _i, _p in enumerate(ranked[:HIERARCHY_DEPTH]):   # v13.6.0
            _p.u21n_captain_rank = _i
        captain.u21n_captain_role = "C"
        if vice is not None:
            vice.u21n_captain_role = "VC"
        out[team] = (captain, vice)
    return out


# ---------------------------------------------------------------------------
# v13.6.0 : brassard MATCH PAR MATCH (vrais matchs joués en tant que capitaine)
# ---------------------------------------------------------------------------
def _armband_chain(lineup, pos):
    """Porteurs successifs du brassard dans UN match. Le brassard va au 1er de la hiérarchie (plus petit `pos`) présent sur le terrain au coup
    d'envoi ; quand le porteur sort (remplacé, blessé, expulsé), il passe au mieux classé de ceux qui sont alors sur le terrain. Tous les porteurs
    successifs du match comptent une apparition en capitaine."""
    span = {}
    for n, e in lineup.items():
        a = 0 if e.get("titulaire") else e.get("entree")
        if a is None:
            continue
        b = e.get("sortie")
        span[n] = (a, 91 if b is None else b)
    chain, t = [], 0
    while True:
        on = [n for n, (a, b) in span.items() if a <= t < b and n not in chain]
        if not on:
            break
        holder = min(on, key=lambda n: pos.get(n, 999))
        chain.append(holder)
        t = span[holder][1]
        if t >= 91:
            break
    return chain


def armband_matches(squad, lineups, rank_attr):
    """v13.6.0 : ({nom: nombre de matchs joués en capitaine}, [porteurs du brassard de chaque match]) d'après les compositions réelles.
    Hiérarchie = rang posé à l'intersaison (`rank_attr` : captain_rank / nat_captain_rank / u21n_captain_rank), puis, pour les joueurs sans rang
    (arrivés depuis), score de légitimité : un match a donc toujours un capitaine."""
    def key(p):
        r = getattr(p, rank_attr, None)
        return (r if r is not None else 99, -legitimacy_score(p, None))
    pos = {p.name: i for i, p in enumerate(sorted(squad, key=key))}
    counts, per = {}, []
    for lu in lineups or []:
        chain = _armband_chain(lu or {}, pos)
        per.append(chain)
        for n in chain:
            counts[n] = counts.get(n, 0) + 1
    return counts, per
