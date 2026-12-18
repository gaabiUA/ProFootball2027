# -*- coding: utf-8 -*-
"""
set_pieces.py — v13.6.1 : HIÉRARCHIE DES TIREURS (penalty / coup franc), en club, en sélection A et en sélection U21.

# v13.6.1 : module NOUVEAU, calqué sur captaincy.py (même esprit : classement recalculé à l'intersaison, rangs posés sur les joueurs,
#           lus ensuite match par match). Deux hiérarchies INDÉPENDANTES (et indépendantes du brassard) :
  - le PENALTY   : le buteur et le défenseur central sont favorisés (sang-froid, finition), mais pas exclusivement : un milieu ou un
                   ailier très en forme / au profil de finisseur peut passer devant ;
  - le COUP FRANC : ailiers et milieux sont favorisés (précision, qualité de passe), mais pas exclusivement non plus.
  Les deux ne reposent PAS sur les mêmes statistiques (finition pour le penalty ; passes décisives / qualité de jeu pour le coup franc)
  et chaque périmètre (club / sélection A / sélection U21) lit SES propres statistiques de carrière.

Périmètres (« scope ») et attributs de rang posés sur les joueurs :
  "club" : pen_rank / fk_rank                (les équipes U21 de clubs sont des clubs : même périmètre)
  "nat"  : nat_pen_rank / nat_fk_rank        (sélection A)
  "u21"  : u21n_pen_rank / u21n_fk_rank      (sélection U21)
  0 = tireur n°1, 1 = n°2... jusqu'à DEPTH - 1 (Top 5). None = pas dans la hiérarchie. Un gardien n'y figure jamais.

Effets en match (cf. players._distribute_matches, match_detail.finalize, match_moments, match_sheet, match.Club.penalty, table.penalty_takers) :
  - penalty accordé : le tireur est le mieux classé des joueurs sur le terrain à ce moment-là ; sa réussite dépend de son niveau de tireur ;
  - coup franc direct : même principe (le but est attribué au meilleur tireur de coup franc présent, avec une fréquence liée à son niveau) ;
  - tirs au but (séances) : l'ordre des tireurs suit la hiérarchie du penalty et le niveau moyen des 5 premiers déplace la réussite de l'équipe.
"""
import random as _random

DEPTH = 5   # v13.6.1 : taille de la hiérarchie affichée (Top 5) et utilisée en match

# ---------------------------------------------------------------------------------------------------------------------
# Périmètres
# ---------------------------------------------------------------------------------------------------------------------
# v13.6.1 : (attribut rang penalty, attribut rang coup franc, buts carrière, matchs carrière, passes décisives carrière)
_SCOPES = {
    "club": ("pen_rank", "fk_rank", "sbut", "smatchs", "sdpas"),
    "nat": ("nat_pen_rank", "nat_fk_rank", "sbut_nat", "smatchs_nat", "sdpas_nat"),
    "u21": ("u21n_pen_rank", "u21n_fk_rank", "sbut", "smatchs", "sdpas"),   # pas de cumul U21 conservé : on lit le profil de carrière en club
}

# v13.6.1 : pondérations par périmètre (note de saison, finition / jeu de passe, expérience, valeur, part du « don » personnel).
#           Les sélections pèsent plus l'expérience et le sang-froid ; les U21 plus la note du moment et le talent brut.
_WEIGHTS = {
    "club": {"note": 0.22, "stat": 1.00, "exp": 1.00, "val": 1.00, "apt": 1.00},
    "nat":  {"note": 0.20, "stat": 0.90, "exp": 1.40, "val": 1.00, "apt": 0.90},
    "u21":  {"note": 0.28, "stat": 0.70, "exp": 0.40, "val": 0.80, "apt": 1.20},
}

# v13.6.1 : bonus de poste. PENALTY : buteur et défenseur central favorisés (mais les autres postes restent en course) ; None = exclu (gardien).
_PEN_POST = {"BU": 16.0, "DC": 12.0, "MO": 8.0, "AG": 6.0, "AD": 6.0, "M": 5.0, "MD": 4.0, "DG": 2.0, "DD": 2.0, "G": None}
# v13.6.1 : COUP FRANC : ailiers et milieux favorisés (mais les autres postes restent en course).
_FK_POST = {"AG": 14.0, "AD": 14.0, "MO": 13.0, "M": 10.0, "MD": 6.0, "DG": 6.0, "DD": 6.0, "BU": 4.0, "DC": 1.0, "G": None}

# v13.6.1 : bonus de continuité (le tireur en poste ne perd pas sa place pour un point d'écart d'une saison à l'autre)
_CONTINUITY = (6.0, 3.0, 1.5)

# v13.6.1 : réglages des effets en match
P_PENALTY = 0.20            # probabilité qu'un penalty soit accordé à l'équipe dans un match (même valeur que match_detail.P_PENALTY)
P_PENALTY_SCORED = 0.78     # réussite moyenne d'un penalty (même valeur que match_detail.P_PENALTY_SCORED)
# v13.6.1 : part des buts du temps réglementaire qui sont des penaltys (tireur moyen) ; probabilité d'un penalty raté par match (tireur moyen)
P_PEN_GOAL = 0.11
P_PENALTY_MISS = 0.045
P_FK_GOAL = 0.06            # part des buts (hors penalty) marqués sur coup franc direct pour un tireur « moyen »
PEN_DELTA_MIN, PEN_DELTA_MAX = -0.10, 0.08    # décalage de réussite au penalty selon le niveau du tireur
FK_MULT_MIN, FK_MULT_MAX = 0.5, 1.8           # multiplicateur de fréquence des coups francs directs marqués selon le niveau du tireur
TEAM_PEN_MAX = 0.04         # décalage maximal de réussite aux tirs au but d'une séance (niveau moyen des 5 premiers tireurs)

# v13.6.1 : registre {nom de l'équipe: décalage de réussite en séance de tirs au but}, posé par assign_*() à l'intersaison et lu par
#           match.Club.penalty (même principe que match._CLUB_STYLE_FX : les clones de tour des sélections gardent le même nom d'équipe)
TEAM_PEN_MOD = {}


def _scope(scope):
    return _SCOPES.get(scope) or _SCOPES["club"]


def rank_attrs(scope):
    """v13.6.1 : (attribut du rang penalty, attribut du rang coup franc) du périmètre."""
    s = _scope(scope)
    return s[0], s[1]


def _apt(kind, name, sigma):
    """v13.6.1 : « don » personnel STABLE (même joueur = même valeur, sans rien stocker) : c'est lui qui laisse un joueur d'un poste
    non favorisé s'imposer comme tireur."""
    return _random.Random(f"{kind}|{name}").gauss(0.0, sigma)


def _stats(p, scope):
    s = _scope(scope)
    return (getattr(p, s[2], 0) or 0, max(1, getattr(p, s[3], 0) or 0), getattr(p, s[4], 0) or 0)


def pen_raw(p, scope="club"):
    """v13.6.1 : niveau de tireur de PENALTY (sans bonus de continuité). None pour un gardien."""
    post = getattr(getattr(p, "post", None), "abrv", None)
    bonus = _PEN_POST.get(post, 3.0)
    if bonus is None:
        return None
    w = _WEIGHTS.get(scope) or _WEIGHTS["club"]
    goals, matches, _ = _stats(p, scope)
    ratio = min(goals / matches, 0.7) / 0.7                       # finition : buts par match (plafonné)
    age = getattr(p, "age", 25) or 25
    exp = min(max(age - 18, 0), 10) * 0.5                         # sang-froid de l'expérience (max 5)
    val = min(getattr(p, "valeur", 0) or 0, 150.0) / 150.0 * 6.0  # statut / niveau (max 6)
    note = (getattr(p, "note", 50) or 50) * w["note"]
    return bonus + note + ratio * 16.0 * w["stat"] + exp * w["exp"] + val * w["val"] + _apt("pen", p.name, 5.0) * w["apt"]


def fk_raw(p, scope="club"):
    """v13.6.1 : niveau de tireur de COUP FRANC (sans bonus de continuité). None pour un gardien. Statistiques DIFFÉRENTES du penalty :
    passes décisives par match (qualité de frappe / de service) plutôt que buts."""
    post = getattr(getattr(p, "post", None), "abrv", None)
    bonus = _FK_POST.get(post, 3.0)
    if bonus is None:
        return None
    w = _WEIGHTS.get(scope) or _WEIGHTS["club"]
    _, matches, assists = _stats(p, scope)
    ratio = min(assists / matches, 0.6) / 0.6                     # jeu de passe : passes décisives par match (plafonné)
    age = getattr(p, "age", 25) or 25
    exp = min(max(age - 18, 0), 8) * 0.4                          # max 3,2
    val = min(getattr(p, "valeur", 0) or 0, 150.0) / 150.0 * 6.0
    note = (getattr(p, "note", 50) or 50) * (w["note"] - 0.02)
    return bonus + note + ratio * 12.0 * w["stat"] + exp * w["exp"] + val * w["val"] + _apt("fk", p.name, 6.0) * w["apt"]


def _cont(prev_rank):
    return _CONTINUITY[prev_rank] if prev_rank is not None and 0 <= prev_rank < len(_CONTINUITY) else 0.0


# ---------------------------------------------------------------------------------------------------------------------
# Niveaux de tireur utilisés par le moteur de match
# ---------------------------------------------------------------------------------------------------------------------
def pen_delta(p, scope="club"):
    """v13.6.1 : décalage de réussite au penalty (en probabilité, de PEN_DELTA_MIN à PEN_DELTA_MAX) selon le niveau de `p`."""
    raw = pen_raw(p, scope)
    if raw is None:
        return PEN_DELTA_MIN
    return max(PEN_DELTA_MIN, min(PEN_DELTA_MAX, (raw - 50.0) * 0.0035))


def fk_mult(p, scope="club"):
    """v13.6.1 : multiplicateur de fréquence des coups francs directs marqués selon le niveau de `p`."""
    raw = fk_raw(p, scope)
    if raw is None:
        return FK_MULT_MIN
    return max(FK_MULT_MIN, min(FK_MULT_MAX, 1.0 + (raw - 45.0) * 0.02))


# ---------------------------------------------------------------------------------------------------------------------
# Attribution (intersaison)
# ---------------------------------------------------------------------------------------------------------------------
def _assign_squad(squad, scope, prev):
    """Classe `squad` (liste de joueurs) et pose les rangs du périmètre. `prev` = {id(joueur): (ancien rang penalty, ancien rang coup franc)}.
    Renvoie (liste des tireurs de penalty classés, liste des tireurs de coup franc classés), Top DEPTH."""
    a_pen, a_fk = rank_attrs(scope)
    pens, fks = [], []
    for p in squad:
        pr, fr = prev.get(id(p), (None, None))
        s = pen_raw(p, scope)
        if s is not None:
            pens.append((s + _cont(pr), p))
        s = fk_raw(p, scope)
        if s is not None:
            fks.append((s + _cont(fr), p))
    pens.sort(key=lambda t: -t[0])
    fks.sort(key=lambda t: -t[0])
    pen_top = [p for _, p in pens[:DEPTH]]
    fk_top = [p for _, p in fks[:DEPTH]]
    for i, p in enumerate(pen_top):
        setattr(p, a_pen, i)
    for i, p in enumerate(fk_top):
        setattr(p, a_fk, i)
    return pen_top, fk_top


def _team_pen_mod(pen_top, scope):
    """v13.6.1 : niveau moyen des tireurs de penalty de la hiérarchie -> décalage de réussite en séance de tirs au but (± TEAM_PEN_MAX)."""
    if not pen_top:
        return 0.0
    m = sum(pen_delta(p, scope) for p in pen_top) / len(pen_top)
    return max(-TEAM_PEN_MAX, min(TEAM_PEN_MAX, m * 0.5))


def assign_clubs(club_list, player_list):
    """v13.6.1 : hiérarchie penalty / coup franc de CHAQUE club (équipes U21 de clubs comprises), mêmes joueurs éligibles que le brassard
    (ni prêté, ni libre / suspendu / retraité). Remplit aussi TEAM_PEN_MOD (niveau des tireurs, lu par Club.penalty en séance de tirs
    au but). Renvoie {nom du club: {"pen": [noms], "fk": [noms]}}."""
    a_pen, a_fk = rank_attrs("club")
    prev = {id(p): (getattr(p, a_pen, None), getattr(p, a_fk, None)) for p in player_list}
    for p in player_list:
        setattr(p, a_pen, None)
        setattr(p, a_fk, None)
    by_club = {}
    for p in player_list:
        if getattr(p, "club", None) in ("Suspendu", "Libre", "Retraite") or getattr(p, "loan_parent", None) is not None:
            continue
        by_club.setdefault(p.club, []).append(p)
    clubs = {c.nom: c for c in club_list}
    out = {}
    for name, squad in by_club.items():
        pen_top, fk_top = _assign_squad(squad, "club", prev)
        if name in clubs:
            TEAM_PEN_MOD[name] = _team_pen_mod(pen_top, "club")
        out[name] = {"pen": [p.name for p in pen_top], "fk": [p.name for p in fk_top]}
    return out


def assign_nations(nation_squads, nation_list=None):
    """v13.6.1 : même chose pour les sélections A (`nation_squads` : {nom de la nation: [joueurs]}, cf. captaincy.assign_national_captains)."""
    out = {}
    if not nation_squads:
        return out
    a_pen, a_fk = rank_attrs("nat")
    selected = [p for sq in nation_squads.values() for p in sq]
    prev = {id(p): (getattr(p, a_pen, None), getattr(p, a_fk, None)) for p in selected}
    for p in selected:
        setattr(p, a_pen, None)
        setattr(p, a_fk, None)
    nations = {n.nom: n for n in (nation_list or [])}
    for name, squad in nation_squads.items():
        squad = list(squad or [])
        if not squad:
            continue
        pen_top, fk_top = _assign_squad(squad, "nat", prev)
        if not nations or name in nations:
            TEAM_PEN_MOD[name] = _team_pen_mod(pen_top, "nat")
        out[name] = {"pen": [p.name for p in pen_top], "fk": [p.name for p in fk_top]}
    return out


def assign_u21(u21_squads):
    """v13.6.1 : même chose pour les sélections U21 (`u21_squads` : {« France U21 »: [joueurs]}, cf. captaincy.assign_u21_captains)."""
    out = {}
    a_pen, a_fk = rank_attrs("u21")
    selected = [p for sq in (u21_squads or {}).values() for p in sq]
    prev = {id(p): (getattr(p, a_pen, None), getattr(p, a_fk, None)) for p in selected}
    for p in selected:
        setattr(p, a_pen, None)
        setattr(p, a_fk, None)
    for team, squad in (u21_squads or {}).items():
        squad = list(squad or [])
        if not squad:
            continue
        pen_top, fk_top = _assign_squad(squad, "u21", prev)
        TEAM_PEN_MOD[team] = _team_pen_mod(pen_top, "u21")
        out[team] = {"pen": [p.name for p in pen_top], "fk": [p.name for p in fk_top]}
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Lecture (affichage)
# ---------------------------------------------------------------------------------------------------------------------
def career_stats(p, scope="club"):
    """v13.6.1 : (buts, matchs, passes décisives) de carrière lus par la hiérarchie du périmètre (affichage de l'onglet Relation)."""
    g, m, a = _stats(p, scope)
    return g, (getattr(p, _scope(scope)[3], 0) or 0), a


def hierarchy(players, attr, depth=DEPTH):
    """v13.6.1 : joueurs de `players` portant un rang `attr` (ex. « pen_rank », « captain_rank »), classés du n°1 au n°`depth`."""
    ranked = [p for p in players if getattr(p, attr, None) is not None]
    ranked.sort(key=lambda p: getattr(p, attr))
    return ranked[:depth]


# ---------------------------------------------------------------------------------------------------------------------
# Match par match
# ---------------------------------------------------------------------------------------------------------------------
def positions(squad, scope):
    """v13.6.1 : ({nom: place dans la hiérarchie du penalty}, {nom: place dans la hiérarchie du coup franc}) de TOUT l'effectif : le rang posé
    à l'intersaison d'abord, puis le niveau de tireur pour les joueurs sans rang (arrivés depuis) : un match a toujours un tireur.
    Les gardiens n'y figurent pas."""
    a_pen, a_fk = rank_attrs(scope)

    def order(attr, raw):
        cands = [(p, raw(p, scope)) for p in squad]
        cands = [(p, s) for p, s in cands if s is not None]
        cands.sort(key=lambda t: ((getattr(t[0], attr, None) if getattr(t[0], attr, None) is not None else 99), -t[1]))
        return {p.name: i for i, (p, _) in enumerate(cands)}
    return order(a_pen, pen_raw), order(a_fk, fk_raw)


def _spans(lineup):
    out = {}
    for n, e in (lineup or {}).items():
        a = 1 if e.get("titulaire") else e.get("entree")
        if a is None:
            continue
        b = e.get("sortie")
        out[n] = (a, 90 if b is None else min(b, 90))
    return out


def taker_at(pos, spans, t):
    """v13.6.1 : tireur à la minute t = le mieux classé (plus petite place de `pos`) des joueurs alors sur le terrain, ou None."""
    on = [n for n, (a, b) in spans.items() if a <= t <= b and n in pos]
    return min(on, key=lambda n: pos[n]) if on else None


def roll_match(scope, by_name, pos_pen, pos_fk, lineup, scorers, n_reg, rng):
    """v13.6.1 : tire les COUPS DE PIED ARRÊTÉS d'un match de l'équipe et les rattache aux buteurs.
    `scorers` : liste (modifiée sur place) des joueurs (ou fantômes) qui ont marqué ; ses `n_reg` premiers éléments sont les buts du temps
    réglementaire. `by_name` : {nom: joueur réel}. Renvoie {"v": 1, "pen": {...} | None, "fk": [noms], "noassist": [indices],
    "fk_order": [noms]} ou None si la composition est inconnue. Un penalty ou un coup franc direct marqué n'a pas de passeur."""
    spans = _spans(lineup)
    if not spans:
        return None
    sp = {"v": 1, "pen": None, "fk": [], "noassist": [], "fk_order": []}
    # v13.6.1 : PENALTYS. Un penalty marqué est un des buts DÉJÀ présents dans le score (aucun but créé) : chaque but du temps réglementaire a une
    #           petite chance d'être un penalty, tiré par le mieux classé présent (plus souvent s'il est bon tireur). Les penaltys RATÉS sont
    #           tirés à part (même dans un match sans but) : le taux de réussite observé redevient celui du niveau des tireurs.
    for i in range(n_reg):
        t = rng.randint(2, 88)
        name = taker_at(pos_pen, spans, t)
        p = by_name.get(name)
        if p is None or sp["pen"] is not None:
            continue
        conv = max(0.55, min(0.92, P_PENALTY_SCORED + pen_delta(p, scope)))
        if rng.random() < P_PEN_GOAL * conv / P_PENALTY_SCORED:
            scorers[i] = p
            sp["pen"] = {"name": name, "scored": True, "idx": i, "minute": t}
            sp["noassist"].append(i)
    if sp["pen"] is None:
        t = rng.randint(2, 88)
        name = taker_at(pos_pen, spans, t)
        p = by_name.get(name)
        if p is not None:
            conv = max(0.55, min(0.92, P_PENALTY_SCORED + pen_delta(p, scope)))
            if rng.random() < P_PENALTY_MISS * (1.0 - conv) / (1.0 - P_PENALTY_SCORED):
                sp["pen"] = {"name": name, "scored": False, "minute": t}
    # coups francs directs marqués
    taken = set(sp["noassist"])
    for i in range(n_reg):
        if i in taken:
            continue
        t = rng.randint(2, 88)
        name = taker_at(pos_fk, spans, t)
        p = by_name.get(name)
        if p is None:
            continue
        if rng.random() < P_FK_GOAL * fk_mult(p, scope):
            scorers[i] = p
            sp["fk"].append(name)
            sp["noassist"].append(i)
            taken.add(i)
    # ordre des tireurs de coup franc présents (sert aux tirs de coup franc du déroulé)
    present = [n for n in spans if n in pos_fk]
    sp["fk_order"] = sorted(present, key=lambda n: pos_fk[n])[:3]
    return sp
