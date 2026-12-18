# -*- coding: utf-8 -*-
"""
shirt_numbers.py -- Système de NUMÉROS DE MAILLOT (v11.7.0).

Chaque joueur porte un numéro en CLUB et, quand il est appelé, un numéro en
SÉLECTION. Les deux sont indépendants (comme le brassard, cf. captaincy.py).

1) NUMÉRO FAVORI (Player.fav_number, tiré une seule fois, à vie)
   - ~85 % des joueurs ont un numéro fétiche, les autres n'en ont pas ;
   - pour les postes offensifs, une bonne part des favoris sont l'un des
     numéros LÉGENDAIRES 9 / 10 / 11 / 7 (selon le poste : 9 -> avant-centre,
     10 -> meneur, 11 -> ailier gauche, 7 -> ailier droit) ;
   - sinon, un numéro « classique » du poste (gardien : 1, 12, 13...
     latéral droit : 2, 22... ; défenseur central : 4, 5, 6, 15... ), plus
     parfois un chiffre « un peu au hasard » (jamais pour un gardien).

2) NUMÉRO DE CLUB (1 à 99, unique dans l'effectif)
   - un joueur GARDE son numéro tant qu'il reste dans le club (continuité sur
     plusieurs saisons) ;
   - à l'arrivée : numéro fétiche s'il est libre, sinon son ancien numéro dans
     ce club (retour), sinon son dernier numéro porté, sinon un numéro
     cohérent avec son poste ;
   - ÉVOLUTION : quand le numéro fétiche d'un joueur se libère (départ,
     retraite...), il le récupère (probabilité UPGRADE_CHANCE par saison). Un
     jeune dans les numéros hauts (> 28) descend vers un numéro « de poste »
     dès qu'un se libère ;
   - numéros convoités (1 pour les gardiens, 7/9/10/11 pour les offensifs) :
     un joueur nettement meilleur que l'occupant (marge CLAIM_MARGIN) peut
     les lui prendre, avec la probabilité CLAIM_CHANCE ; le capitaine et celui
     pour qui c'est le numéro fétiche sont plus durs à déloger.

3) NUMÉRO DE SÉLECTION (1 à 26, unique dans la liste)
   - ré-attribué CHAQUE saison avec la nouvelle liste de la sélection ;
   - CONTINUITÉ : un joueur rappelé plusieurs saisons d'affilée garde son
     numéro (Player.nat_number_streak = nombre de rappels consécutifs) ;
   - nouveaux appelés : numéro fétiche, sinon numéro de club s'il tient dans
     1-26, sinon numéro de poste (gardien n°1, etc.) ;
   - mêmes règles de convoitise (1, 7, 9, 10, 11).

Tout se règle avec les constantes ci-dessous. Compatible avec les anciennes
sauvegardes (getattr partout : aucun attribut n'est requis à l'avance).
"""
from random import random, choice, choices

# v11.7.0
NON_CLUBS = ("Libre", "Retraite", "Suspendu")

# --- Réglages ---------------------------------------------------------------
# v11.7.0
HAS_FAVORITE_CHANCE = 0.85       # part des joueurs qui ont un numéro fétiche
RANDOM_FAVORITE_CHANCE = 0.12    # part des favoris « un peu au hasard » (hors gardiens)
UPGRADE_CHANCE = 0.80            # chance par saison de récupérer son favori libéré
YOUTH_DROP_CHANCE = 0.50         # chance par saison qu'un numéro haut (> YOUTH_NUMBER_FROM) descende
YOUTH_NUMBER_FROM = 28
YOUTH_MIN_AGE = 21
CLAIM_CHANCE = 0.35              # chance qu'un meilleur joueur prenne un numéro convoité occupé
CLAIM_MARGIN = 6.0               # écart de score minimal pour tenter de déloger l'occupant
CLAIM_MARGIN_FAVORITE = 10.0     # idem si c'est le numéro fétiche de l'occupant
CLAIM_MARGIN_CAPTAIN = 14.0      # idem si l'occupant est capitaine
CLUB_MAX_NUMBER = 99
NATION_MAX_NUMBER = 26
NATION_STREAK_PROTECT = 3        # un habitué (>= 3 rappels d'affilée) est plus dur à déloger
NATION_STREAK_MARGIN = 10.0

# v11.7.0
LEGENDARY = (7, 9, 10, 11)

# Numéros « réservés » : (postes autorisés)
# v11.7.0
_RESERVED_POSTS = {
    1: ("G",),
    9: ("BU", "AG", "AD", "MO"),
    10: ("MO", "M", "AG", "AD", "BU"),
    11: ("AG", "AD", "BU", "MO"),
    7: ("AG", "AD", "MO", "BU", "M"),
}

# Numéro légendaire selon le poste : {poste: {numéro: poids}} + probabilité
# qu'un joueur de ce poste (ayant un favori) ait un légendaire pour favori.
# v11.7.0
LEGEND_FOR_POST = {
    "BU": {9: 7, 10: 1, 11: 1, 7: 1},
    "MO": {10: 7, 7: 1, 11: 1, 9: 1},
    "AG": {11: 6, 7: 2, 10: 1},
    "AD": {7: 6, 11: 2, 10: 1},
    "M": {10: 1, 7: 1},
}
LEGEND_FAV_CHANCE = {"BU": 0.45, "MO": 0.50, "AG": 0.40, "AD": 0.40, "M": 0.10}

# Numéros « classiques » d'un poste en CLUB : {poste: {numéro: poids}}
# v11.7.0
CLUB_POST_POOL = {
    "G":  {1: 30, 12: 10, 13: 8, 16: 6, 21: 5, 22: 5, 23: 5, 25: 4, 30: 5, 31: 3, 40: 3, 41: 2, 50: 2},
    "DD": {2: 30, 12: 6, 20: 6, 22: 8, 24: 5, 26: 4, 27: 4, 29: 3, 32: 2, 35: 2},
    "DG": {3: 30, 13: 6, 15: 6, 18: 5, 19: 5, 25: 5, 28: 4, 31: 3, 33: 3},
    "DC": {4: 16, 5: 18, 6: 12, 15: 10, 16: 6, 23: 8, 24: 6, 26: 5, 28: 4, 32: 3, 33: 3, 34: 2, 44: 2, 55: 2},
    "MD": {6: 16, 4: 8, 5: 4, 8: 10, 14: 8, 16: 8, 18: 6, 21: 5, 24: 4, 25: 3, 28: 3, 29: 2},
    "M":  {8: 16, 6: 8, 14: 10, 16: 8, 17: 8, 18: 8, 20: 8, 21: 8, 22: 5, 24: 4, 25: 4, 28: 3, 32: 2},
    "MO": {10: 12, 8: 8, 14: 6, 17: 8, 20: 8, 21: 8, 22: 6, 24: 6, 26: 4, 27: 3, 30: 3, 38: 2},
    "AG": {11: 14, 7: 6, 17: 7, 19: 8, 21: 7, 22: 6, 23: 5, 25: 5, 27: 4, 29: 3, 37: 2},
    "AD": {7: 14, 11: 5, 14: 6, 17: 7, 19: 7, 21: 6, 22: 6, 23: 5, 25: 5, 27: 4, 29: 3, 31: 2},
    "BU": {9: 16, 19: 9, 18: 8, 20: 8, 23: 6, 24: 5, 26: 4, 14: 5, 21: 5, 29: 3, 32: 3, 39: 2, 99: 1},
}

# Numéros classiques d'un poste en SÉLECTION (1-26), ordre de préférence
# v11.7.0
NATION_POST_POOL = {
    "G":  [1, 12, 13, 23, 22, 26, 25],
    "DD": [2, 12, 22, 14, 15, 20],
    "DG": [3, 13, 15, 25, 19, 24],
    "DC": [4, 5, 6, 15, 16, 20, 24, 21],
    "MD": [6, 4, 5, 8, 14, 16, 18],
    "M":  [8, 6, 14, 16, 17, 20, 21],
    "MO": [10, 8, 17, 20, 21, 24, 26, 14],
    "AG": [11, 7, 17, 19, 21, 22, 25],
    "AD": [7, 14, 17, 19, 21, 22, 25, 18],
    "BU": [9, 19, 18, 20, 21, 23, 24, 25],
}


# --- Utilitaires --------------------------------------------------------------
# v11.7.0
def _score(p):
    """Poids sportif d'un joueur (note de la saison + un peu de valeur marchande)."""
    return (getattr(p, "note", 0) or 0) + min(getattr(p, "valeur", 0) or 0, 200) / 10.0


# v11.7.0
def _post(p):
    return getattr(getattr(p, "post", None), "abrv", None)


# v11.7.0
def _suitable(p, n):
    """Un numéro réservé (1, 7, 9, 10, 11) ne va qu'aux postes concernés."""
    allowed = _RESERVED_POSTS.get(n)
    return allowed is None or _post(p) in allowed


# v11.7.0
def _wheel(weights, exclude=()):
    items = [(n, w) for n, w in weights.items() if n not in exclude]
    if not items:
        return None
    return choices([n for n, _ in items], weights=[w for _, w in items])[0]


# --- Numéro favori ------------------------------------------------------------
# v11.7.0
def ensure_favorite(p):
    """Tire (une seule fois) le numéro fétiche du joueur. Retourne fav_number (ou None)."""
    if getattr(p, "_fav_done", False):
        return getattr(p, "fav_number", None)
    p._fav_done = True
    p.fav_number = None
    post = _post(p)
    if post not in CLUB_POST_POOL or random() >= HAS_FAVORITE_CHANCE:
        return None
    if post in LEGEND_FOR_POST and random() < LEGEND_FAV_CHANCE.get(post, 0):
        p.fav_number = _wheel(LEGEND_FOR_POST[post])
    elif post != "G" and random() < RANDOM_FAVORITE_CHANCE:
        # « un chiffre un peu au hasard » : numéro de squad courant, hors numéros réservés
        p.fav_number = choice([n for n in range(12, 40) if n not in _RESERVED_POSTS])
    else:
        p.fav_number = _wheel(CLUB_POST_POOL[post])
    return p.fav_number


# --- Moteur d'attribution commun club / sélection -------------------------------
# v11.7.0
class _Spec:
    def __init__(self, kind, num_attr, team_attr, cap, streak_attr="nat_number_streak", captain_attr="nat_captain_role"):
        self.kind = kind            # "club" | "nation"
        self.num_attr = num_attr
        self.team_attr = team_attr
        self.cap = cap
        # v12.10.4 : attributs de la série de rappels et du brassard, propres à chaque équipe (sélection A / sélection U21)
        self.streak_attr = streak_attr
        self.captain_attr = captain_attr


# v11.7.0
_CLUB = _Spec("club", "club_number", "_club_number_team", CLUB_MAX_NUMBER)
_NATION = _Spec("nation", "nat_number", "_nat_number_team", NATION_MAX_NUMBER)
# v12.10.4 : sélection U21 = mêmes règles que la sélection A (kind "nation"), mais numéro / série / brassard propres à la U21
_U21 = _Spec("nation", "u21n_number", "_u21n_number_team", NATION_MAX_NUMBER,
             streak_attr="u21n_number_streak", captain_attr="u21n_captain_role")


# v11.7.0
def _wants(p, n):
    """Le joueur convoite-t-il le numéro réservé `n` ?"""
    fav = getattr(p, "fav_number", None)
    if n == 1:
        return _post(p) == "G" and fav in (None, 1)
    return fav == n and _suitable(p, n)


# v11.7.0
def _protected_margin(holder, n, spec):
    margin = CLAIM_MARGIN
    if getattr(holder, "fav_number", None) == n:
        margin = max(margin, CLAIM_MARGIN_FAVORITE)
    if spec.kind == "club" and getattr(holder, "captain_role", None) == "C":
        margin = max(margin, CLAIM_MARGIN_CAPTAIN)
    if spec.kind == "nation":
        if getattr(holder, spec.captain_attr, None) == "C":   # v12.10.4 : attribut propre à l'équipe (A ou U21)
            margin = max(margin, CLAIM_MARGIN_CAPTAIN)
        if (getattr(holder, spec.streak_attr, 0) or 0) >= NATION_STREAK_PROTECT:
            margin = max(margin, NATION_STREAK_MARGIN)
    return margin


# v11.7.0
def _assign_team(squad, spec, team_name, season_label, moves):
    """Attribue / met à jour les numéros d'UNE équipe (club ou sélection).
    `moves` reçoit les événements notables ; retourne {id(p): motif}."""
    cap = spec.cap
    taken = {}            # numéro -> joueur
    motif = {}            # id(p) -> motif affiché sur la fiche
    squad = sorted(squad, key=_score, reverse=True)
    for p in squad:
        ensure_favorite(p)

    def number_of(p):
        return getattr(p, spec.num_attr, None)

    def put(p, n):
        old = number_of(p)
        if old is not None and taken.get(old) is p:
            del taken[old]
        taken[n] = p
        setattr(p, spec.num_attr, n)
        setattr(p, spec.team_attr, team_name)

    def release(p):
        old = number_of(p)
        if old is not None and taken.get(old) is p:
            del taken[old]
        setattr(p, spec.num_attr, None)

    def free(n):
        return 1 <= n <= cap and n not in taken

    def place(p):
        """Donne un numéro à un joueur qui n'en a pas (arrivée, appel, cession...)."""
        fav = getattr(p, "fav_number", None)
        if fav and free(fav) and (spec.kind == "club" or fav <= cap) and _suitable(p, fav):
            put(p, fav)
            motif.setdefault(id(p), "fav")
            return
        # ancien numéro dans cette équipe (retour)
        prev_here = (getattr(p, "club_numbers_by_team", None) or {}).get(team_name)
        if prev_here and free(prev_here) and _suitable(p, prev_here):
            put(p, prev_here)
            motif.setdefault(id(p), "retour")
            return
        # sélection : numéro de club s'il tient dans la liste
        if spec.kind == "nation":
            cn = getattr(p, "club_number", None)
            if cn and free(cn) and _suitable(p, cn):
                put(p, cn)
                motif.setdefault(id(p), "club")
                return
        else:
            last = getattr(p, "_last_club_number", None)
            if last and free(last) and _suitable(p, last):
                put(p, last)
                motif.setdefault(id(p), "dernier")
                return
        post = _post(p)
        if spec.kind == "nation":
            for n in NATION_POST_POOL.get(post, []):
                if free(n) and _suitable(p, n):
                    put(p, n)
                    motif.setdefault(id(p), "poste")
                    return
        else:
            pool = {n: w for n, w in CLUB_POST_POOL.get(post, {}).items() if free(n) and _suitable(p, n)}
            n = _wheel(pool)
            if n is not None:
                put(p, n)
                motif.setdefault(id(p), "poste")
                return
        # secours : plus petit numéro libre autorisé (en évitant les numéros convoités)
        for n in range(2, cap + 1):
            if free(n) and n not in _RESERVED_POSTS:
                put(p, n)
                motif.setdefault(id(p), "libre")
                return
        for n in range(1, cap + 1):
            if free(n) and _suitable(p, n):
                put(p, n)
                motif.setdefault(id(p), "libre")
                return
        for n in range(cap + 1, 100):     # sélection très fournie : au-delà de 26
            if n not in taken:
                put(p, n)
                motif.setdefault(id(p), "libre")
                return

    # 1) CONTINUITÉ : on garde le numéro de la saison passée (même équipe)
    pending = []
    for p in squad:
        n = number_of(p)
        same_team = getattr(p, spec.team_attr, None) == team_name
        if spec.kind == "nation":
            same_team = same_team and (getattr(p, spec.streak_attr, 0) or 0) >= 1   # v12.10.4 : attribut propre à l'équipe
        if n and same_team and n not in taken:
            taken[n] = p
            motif[id(p)] = "garde"
        else:
            setattr(p, spec.num_attr, None)
            pending.append(p)

    # 2) nouveaux arrivants / nouveaux appelés (les meilleurs servis en premier)
    for p in pending:
        place(p)

    # 3) NUMÉROS CONVOITÉS : un joueur nettement meilleur peut les reprendre
    for n in (10, 9, 11, 7, 1):
        claimants = [p for p in squad if _wants(p, n)]
        if not claimants:
            continue
        best = max(claimants, key=_score)      # squad déjà triée : en cas d'égalité, le premier
        holder = taken.get(n)
        if holder is best:
            continue
        if holder is None:
            if random() < UPGRADE_CHANCE or motif.get(id(best)) in ("fav",):
                old = number_of(best)
                put(best, n)
                motif[id(best)] = "libere"
                if old is not None:
                    moves.append(_move(best, spec, team_name, season_label, n, old, "libere"))
            continue
        margin = _protected_margin(holder, n, spec)
        if _score(best) - _score(holder) >= margin and random() < CLAIM_CHANCE:
            old_best = number_of(best)
            release(holder)
            put(best, n)
            motif[id(best)] = "reprend"
            moves.append(_move(best, spec, team_name, season_label, n, old_best, "reprend", ancien_titulaire=holder))
            if old_best is not None and free(old_best) and _suitable(holder, old_best) and random() < 0.5:
                put(holder, old_best)        # l'ancien titulaire récupère le numéro laissé libre
            else:
                place(holder)
            motif[id(holder)] = "cede"

    # 4) ÉVOLUTION : un numéro fétiche libéré est repris (le meilleur d'abord)
    for p in squad:
        fav = getattr(p, "fav_number", None)
        cur = number_of(p)
        if fav and cur != fav and free(fav) and fav not in (10, 9, 11, 7, 1) and _suitable(p, fav):
            if random() < UPGRADE_CHANCE:
                put(p, fav)
                motif[id(p)] = "libere"
                if cur is not None:
                    moves.append(_move(p, spec, team_name, season_label, fav, cur, "libere"))

    # 5) JEUNES : un numéro haut descend vers un numéro de poste quand il s'en libère un
    if spec.kind == "club":
        for p in squad:
            cur = number_of(p)
            if cur and cur > YOUTH_NUMBER_FROM and (getattr(p, "age", 0) or 0) >= YOUTH_MIN_AGE \
                    and getattr(p, "fav_number", None) != cur and random() < YOUTH_DROP_CHANCE:
                pool = {n: w for n, w in CLUB_POST_POOL.get(_post(p), {}).items()
                        if n <= YOUTH_NUMBER_FROM and free(n) and n not in _RESERVED_POSTS}
                n = _wheel(pool)
                if n is not None:
                    put(p, n)
                    motif[id(p)] = "descend"
    return motif


# v11.7.0
def _move(p, spec, team, season_label, new, old, kind, ancien_titulaire=None):
    return {
        "saison": season_label,
        "type": spec.kind,
        "joueur": getattr(p, "name", "?"),
        "equipe": team,
        "numero": new,
        "ancien_numero": old,
        "motif": kind,
        "ancien_titulaire": getattr(ancien_titulaire, "name", None),
    }


# v11.7.0
_MOTIF_LABELS = {
    "garde": "Numéro conservé",
    "fav": "Numéro fétiche",
    "libere": "Numéro fétiche libéré, il le récupère",
    "reprend": "Prend le numéro à l'ancien titulaire",
    "cede": "Cède son numéro à un joueur plus fort",
    "retour": "Retrouve son ancien numéro",
    "club": "Reprend son numéro de club",
    "dernier": "Garde son dernier numéro",
    "poste": "Numéro de son poste",
    "libre": "Numéro disponible",
    "descend": "Passe à un numéro de poste",
}


# v11.7.0
def motif_label(key):
    return _MOTIF_LABELS.get(key, "")


# v11.7.0
def _record(p, spec, team_name, season_label, motif_key):
    n = getattr(p, spec.num_attr, None)
    if n is None:
        return
    hist = getattr(p, "number_history", None)
    if hist is None:
        hist = p.number_history = []
    for h in hist:                       # idempotent si la saison est rejouée
        if h.get("saison") == season_label and h.get("type") == spec.kind:
            h.update({"equipe": team_name, "numero": n, "motif": motif_key})
            break
    else:
        hist.append({"saison": season_label, "type": spec.kind, "equipe": team_name,
                     "numero": n, "motif": motif_key})
    if spec.kind == "club":
        d = getattr(p, "club_numbers_by_team", None)
        if d is None:
            d = p.club_numbers_by_team = {}
        d[team_name] = n
        p._last_club_number = n


# --- API publique -------------------------------------------------------------
# v11.7.0
def assign_club_numbers(club_list, player_list, season_label=None):
    """À appeler à l'intersaison, juste après captaincy.assign_captains (le
    capitaine est ainsi protégé) et une fois l'effectif de la saison stabilisé.
    Retourne la liste des événements notables (changements de numéro)."""
    moves = []
    by_club = {}
    for p in player_list:
        if p is None:
            continue
        if getattr(p, "club", None) in NON_CLUBS:
            # sans club : plus de numéro de club (mémoire conservée pour un retour)
            if getattr(p, "club_number", None) is not None:
                p._last_club_number = p.club_number
            p.club_number = None
            p._club_number_team = None
            continue
        by_club.setdefault(p.club, []).append(p)
    for club_name, squad in by_club.items():
        motif = _assign_team(squad, _CLUB, club_name, season_label, moves)
        for p in squad:
            _record(p, _CLUB, club_name, season_label, motif.get(id(p), "garde"))
    return moves


# v11.7.0
def assign_national_numbers(nation_squads, season_label=None, player_list=None):
    """`nation_squads` : {nom_nation: [Player, ...]} (cf. players.py::player_saison,
    players[11]). Les numéros sont ré-attribués avec la liste de la saison, en
    gardant ceux des joueurs rappelés d'affilée. À appeler APRÈS
    assign_club_numbers (un nouvel appelé reprend volontiers son numéro de club)."""
    moves = []
    if player_list is not None:
        reset_unselected(player_list, nation_squads)   # pas de continuité à travers une saison sans appel
    for nation_name, squad in (nation_squads or {}).items():
        squad = [p for p in (squad or []) if p is not None]
        if not squad:
            continue
        team_label = f"Sélection {nation_name}"
        # la série de rappels consécutifs ne vaut que pour la MÊME nation
        for p in squad:
            if getattr(p, "_nat_number_team", None) != nation_name:
                p.nat_number = None
                p.nat_number_streak = 0
        motif = _assign_team_nation(squad, nation_name, team_label, season_label, moves)
        for p in squad:
            p.nat_number_streak = (getattr(p, "nat_number_streak", 0) or 0) + 1
            _record(p, _NATION, team_label, season_label, motif.get(id(p), "garde"))
    return moves


# v11.7.0
def _assign_team_nation(squad, nation_name, team_label, season_label, moves):
    # le « team_name » stocké sur le joueur est le nom de la nation (comparaison
    # de continuité), l'étiquette « Sélection X » ne sert qu'à l'historique
    return _assign_team(squad, _NATION, nation_name, season_label, moves)


# v12.10.4
def assign_u21_numbers(u21_squads, season_label=None, player_list=None):
    """Numéros de la sélection U21 (1 à 26, uniques dans la liste) : EXACTEMENT les règles de assign_national_numbers (continuité
    d'un rappel à l'autre, numéro fétiche, numéro de club, numéro de poste, numéros convoités 1/7/9/10/11), sur des attributs
    séparés (u21n_number / u21n_number_streak) : un joueur peut porter un numéro en U21 et un autre en A. `u21_squads` :
    {nom de l'équipe (« France U21 »): [joueurs]}. Renvoie {nom de l'équipe: {id(joueur): motif}} (motif de l'attribution)."""
    motifs = {}
    selected = {id(p) for sq in (u21_squads or {}).values() for p in (sq or []) if p is not None}
    for p in player_list or []:
        if p is not None and id(p) not in selected and getattr(p, "u21n_number", None) is not None:
            p.u21n_number = None            # pas de continuité à travers une saison sans appel
            p._u21n_number_team = None
            p.u21n_number_streak = 0
    for team_name, squad in (u21_squads or {}).items():
        squad = [p for p in (squad or []) if p is not None]
        if not squad:
            continue
        for p in squad:                      # la série de rappels ne vaut que pour la MÊME équipe
            if getattr(p, "_u21n_number_team", None) != team_name:
                p.u21n_number = None
                p.u21n_number_streak = 0
        motifs[team_name] = _assign_team(squad, _U21, team_name, season_label, [])
        for p in squad:
            p.u21n_number_streak = (getattr(p, "u21n_number_streak", 0) or 0) + 1
    return motifs


# v11.7.0
def reset_unselected(player_list, nation_squads):
    """Remet à zéro le numéro / la série des joueurs absents de toute sélection
    cette saison (pas de continuité à travers une saison sans appel)."""
    selected = {id(p) for squad in (nation_squads or {}).values() for p in (squad or [])}
    for p in player_list:
        if p is not None and id(p) not in selected and getattr(p, "nat_number", None) is not None:
            p.nat_number = None
            p._nat_number_team = None
            p.nat_number_streak = 0


# v11.7.0 : numéro à afficher dans une composition (terrain / banc) ; None = pas de numéro -> initiales
def number_for(p, kind="club"):
    """Numéro actuel du joueur pour une composition : `kind` = "club" ou "nation"."""
    if kind == "nation":
        return getattr(p, "nat_number", None)
    if getattr(p, "club", None) in NON_CLUBS:
        return None
    return getattr(p, "club_number", None)


# v11.7.0
def history_of(p, kind=None):
    h = list(getattr(p, "number_history", None) or [])
    return [e for e in h if kind is None or e.get("type") == kind]


# v11.7.0
def current_numbers(p):
    """(numéro de club, numéro de sélection) actuels (None si absent)."""
    return getattr(p, "club_number", None), getattr(p, "nat_number", None)


# v11.7.0
def seasons_with_current_club_number(p):
    """Nombre de saisons consécutives avec le numéro de club actuel."""
    cur = getattr(p, "club_number", None)
    if cur is None:
        return 0
    n = 0
    for e in reversed(history_of(p, "club")):
        if e.get("numero") == cur and e.get("equipe") == getattr(p, "club", None):
            n += 1
        else:
            break
    return n


# v11.7.0 : compositions RÉELLES des matchs (finales) -- on recopie poste / nationalité / numéro dans chaque
# entrée {nom: {"titulaire", "entree", "sortie"}} de club_match_events / nation_match_events, pour que le rapport
# affiche les vrais titulaires d'une finale (mêmes que sur la fiche joueur) avec leur numéro de la saison.
def annotate_match_lineups(club_match_events, nation_match_events, player_list, nation_squads):
    """À appeler APRÈS assign_club_numbers / assign_national_numbers (numéros de la saison)."""
    by_club = {}
    for p in player_list:
        if p is not None and getattr(p, "club", None) not in NON_CLUBS:
            by_club.setdefault(p.club, {})[p.name] = p

    def _fill(events_by_team, squad_of, kind):
        for team, matches in (events_by_team or {}).items():
            squad = squad_of(team)
            if not squad:
                continue
            for m in matches or []:
                for name, entry in ((m.get("lineup") or {}).items()):
                    p = squad.get(name)
                    if p is None:
                        continue
                    entry["post"] = _post(p)
                    entry["nat"] = getattr(getattr(p, "nat", None), "gent", "")
                    entry["number"] = getattr(p, "nat_number" if kind == "nation" else "club_number", None)

    _fill(club_match_events, lambda t: by_club.get(t), "club")
    _fill(nation_match_events,
          lambda t: {p.name: p for p in (nation_squads or {}).get(t, [])}, "nation")
