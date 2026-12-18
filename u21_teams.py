# -*- coding: utf-8 -*-
"""
u21_teams.py -- Équipes U21 (v12.5.0).

Les clubs QUI N'ONT PAS D'ÉQUIPE B reçoivent une équipe U21 : une réserve de jeunes joueurs.
Ce n'est PAS un club : pas de division, pas de promotion/relégation de division, pas de fiche club ni de
classement UEFA, pas de budget propre (elle partage le compte de son équipe première, comme une équipe B).
Elle n'apparaît que dans l'onglet « Autres équipes » du club.

Nom d'une U21 : "<club> U21". Le lien club -> U21 est DÉDUIT de la base à l'import (aucune table à migrer) :
tout club d'une ligue qui n'est ni une équipe B, ni le parent d'une équipe B.

Fonctionnement (identique aux équipes B, cf. reserve_teams.py -- c'est la même fonction run_pairs()) :
  1. PROMOTION U21 -> équipe première (mérite / trou à combler) ;
  2. RELÉGATION équipe première -> U21 (statut Réserve, ou jeune en Rotation sous la moyenne) ;
  3. GÉNÉRATION de jeunes : chaque été, l'U21 génère des joueurs jusqu'à U21_TARGET_SQUAD, SEULEMENT SI l'équipe
     première a au moins son effectif minimum.
Différences avec les équipes B :
  - des joueurs de PLUS DE 21 ANS peuvent descendre en U21 (cf. _relegate_overage) ;
  - une U21 qui aligne un onze complet (au moins un joueur par poste de sa tactique) joue un championnat U21 national
    et, pour les clubs européens, la Youth League (cf. u21_competitions.py) ;
  - les joueurs peuvent être vendus / prêtés directement dans une U21 (cf. u21_market.py), sans passer par l'équipe 1 ;
  - un coach U21 peut prendre la place du coach de l'équipe première (cf. coaches.promote_b_coaches).

Un joueur d'une U21 a simplement `p.club == "<club> U21"` : tout le moteur existant (statuts, capitanat, numéros,
effectif plafonné, stats...) le traite donc comme un joueur d'équipe B. L'objet match.Club qui sert à jouer ses matchs
est conservé dans `u21_clubs` (dict tenu par run_simulation.py, donc sauvegardé dans les checkpoints).
"""

import random
import sqlite3

import economy
import playing_time
import reserve_teams
import squad_cap
from match import (Club, Coach, club_tactic_slots, min_squad_depth, register_transfer_guard,
                   register_player_transfer_guard, post_list)

DB_PATH = "profootball.db"

# ---------------------------------------------------------------------------
# Réglages (v12.5.0) -- tous à ajuster
# ---------------------------------------------------------------------------
# v12.5.0
SUFFIX = " U21"
U21_TARGET_SQUAD = 22          # effectif cible de l'U21 (génération estivale)
U21_MAX_SQUAD = 30             # plafond de génération
U21_MAX_RECRUIT_AGE = 23       # âge max d'un joueur RECRUTÉ (vente / prêt / libre) par une U21
U21_RELEG_MAX_AGE = 21         # relégation « Rotation » d'un jeune (même règle que B)
U21_MAX_OVERAGE = 4            # nombre max de joueurs de PLUS de 21 ans dans une U21
U21_OVERAGE_AGE = 21           # « plus de 21 ans » = âge strictement supérieur
U21_OVERAGE_MAX_AGE = 31       # au-delà, un vétéran n'est pas renvoyé en U21
U21_OVERAGE_MARGIN = 4         # note < moyenne de l'équipe première à son poste - 4
LEVEL_RATIO = 0.60             # niveau initial d'une U21 = niveau du club parent x 0.60

MOTIF_OVERAGE = "plus de 21 ans en Rotation sous la moyenne"   # v12.5.0

# ---------------------------------------------------------------------------
# Paires club / U21 -- lues UNE FOIS à l'import
# ---------------------------------------------------------------------------

# v12.5.1 : {club: pays} pour tous les clubs de la base (rempli par _load)
_CLUB_COUNTRY = {}


def _load():
    """({club: u21_name}, {u21_name: pays}) pour tous les clubs sans équipe B."""
    try:
        cx = sqlite3.connect(DB_PATH)
        rows = cx.execute("SELECT c.name, l.nation_name FROM clubs c JOIN leagues l ON l.name = c.league_name").fetchall()
        cx.close()
    except sqlite3.Error:
        return {}, {}
    all_names = {n for n, _ in rows}
    parent_of_u21, country = {}, {}
    # v12.5.1 : pays de TOUS les clubs de la base (pas seulement ceux qui ont une U21), pour club_country()
    _CLUB_COUNTRY.update({n: nat for n, nat in rows})
    for name, nation in rows:
        if reserve_teams.is_reserve(name) or reserve_teams.children_of(name):
            continue
        u21 = name + SUFFIX
        if u21 in all_names:
            continue
        parent_of_u21[u21] = name
        country[u21] = nation
    return parent_of_u21, country


_PARENT, _COUNTRY = _load()
_U21_OF = {club: u21 for u21, club in _PARENT.items()}
_PAIRS = [(club, u21) for club, u21 in _U21_OF.items()]


def is_u21(name):
    return name in _PARENT


def parent_of(u21_name):
    return _PARENT.get(u21_name)


def u21_of(club_name):
    """Nom de l'U21 du club, ou None s'il a une équipe B (ou s'il est lui-même une B / une U21)."""
    return _U21_OF.get(club_name)


def country_of(u21_name):
    return _COUNTRY.get(u21_name)


# v12.5.1 BUGFIX : u21_market.run() appelait u21_teams.club_country(), fonction inexistante (AttributeError au mercato)
def club_country(club_name):
    """Pays (nation de la ligue) d'un club quelconque : club normal, équipe B, ou U21 (pays de son parent). None si inconnu."""
    if club_name in _CLUB_COUNTRY:
        return _CLUB_COUNTRY[club_name]
    if club_name in _COUNTRY:                       # une U21
        return _COUNTRY[club_name]
    parent = _PARENT.get(club_name)
    if parent:
        return _CLUB_COUNTRY.get(parent)
    return None


def pairs():
    return list(_PAIRS)


def family_of(name):
    """[(équipe, lettre)] pour l'onglet « Autres équipes » : l'équipe première puis son U21 (lettre "U21")."""
    club = _PARENT.get(name, name)
    u21 = _U21_OF.get(club)
    return [(club, "A"), (u21, "U21")] if u21 else []


# --- garde-fous de transfert ------------------------------------------------
def _family_guard(club_1, club_2):
    """Pas de transfert payant du mercato classique entre un club et SON U21 (seuls les mouvements internes existent)."""
    return (_PARENT.get(club_1) == club_2) or (_PARENT.get(club_2) == club_1)


def too_old_for_u21(player, club_name):
    return club_name in _PARENT and getattr(player, "age", 0) > U21_MAX_RECRUIT_AGE


register_transfer_guard(_family_guard)
register_player_transfer_guard(too_old_for_u21)


# v12.5.0 : le budget d'une U21 est celui de son équipe première (comme une équipe B)
_old_resolver = economy._ACCOUNT_RESOLVER
economy.set_account_resolver(lambda n: _PARENT.get(n) or (_old_resolver(n) if _old_resolver else n))


# ---------------------------------------------------------------------------
# Objets Club (pour jouer les matchs) et coachs
# ---------------------------------------------------------------------------
def ensure_clubs(u21_clubs, player_list, club_list):
    """Crée l'objet match.Club de chaque U21 qui a au moins un joueur et n'en a pas encore.
    Niveau initial = niveau du club parent x LEVEL_RATIO. Renvoie les noms créés."""
    by_name = {c.nom: c for c in club_list}
    present = {p.club for p in player_list if p.club in _PARENT}
    created = []
    for name in sorted(present):
        if name in u21_clubs:
            continue
        parent = by_name.get(_PARENT[name])
        atq = round((parent.atq if parent else 40) * LEVEL_RATIO)
        dfn = round((parent.defense if parent else 40) * LEVEL_RATIO)
        u21_clubs[name] = Club(name, max(atq, 10), max(dfn, 10))
        created.append(name)
    return created


def ensure_coaches(coach_list, player_list, u21_clubs, free_pool_share=0.5):
    """Chaque U21 qui a des joueurs doit avoir un coach (coach.club == nom de l'U21). Les coachs libres restants
    sont recrutés en priorité (probabilité free_pool_share), sinon un nouveau coach est créé. Il copie le style
    et la tactique du coach de l'équipe première (comme une équipe B). Renvoie les mouvements."""
    import coaches
    moves = []
    with_coach = {c.club for c in coach_list}
    present = {p.club for p in player_list if p.club in _PARENT}
    for name in sorted(present):
        if name in with_coach:
            continue
        free = [c for c in coach_list if c.club == "Libre" and not coaches.is_selection_coach(c)]
        if free and random.random() < free_pool_share:
            coach = max(free, key=lambda c: c.note)
            previous = coach.pc[-1] if coach.pc else "Libre"
            coach.club = name
            coach.team_type = "club"
            coach.pc.append(name)
        else:
            coach = Coach(name)
            coach_list.append(coach)
            previous = "Libre"
        _copy_parent_profile(coach, name, coach_list)
        if name in u21_clubs:
            u21_clubs[name].coach = coach.name
        moves.append({"name": coach.name, "note": coach.note, "nat": coach.nat.gent,
                      "from": previous, "to": name, "type": "Arrivée en U21"})
    for name, club in u21_clubs.items():
        if club.coach is None:
            club.coach = next((c.name for c in coach_list if c.club == name), None)
    return moves


def _copy_parent_profile(coach, u21_name, coach_list):
    """v12.5.0 : à l'embauche, le coach U21 reprend style + tactique du coach de l'équipe première."""
    if not coaches_copy_enabled():
        return False
    parent = _PARENT.get(u21_name)
    import coaches
    a_coach = next((c for c in coach_list if c.club == parent and not coaches.is_selection_coach(c)), None)
    if a_coach is None:
        return False
    coaches.ensure_coach(a_coach)
    coach.style = a_coach.style
    coach.tactic = a_coach.tactic
    return True


def coaches_copy_enabled():
    import coaches
    return getattr(coaches, "B_COPIES_A_ON_HIRE", True)


def update_levels(u21_clubs, player_list, coach_list):
    """Recalcule atq/defense de chaque U21 d'après ses joueurs et son coach (Club.maj_lvl) -- ce qui enregistre aussi
    sa tactique (club_tactic_slots) et le style de son coach. À appeler avant de jouer les compétitions U21."""
    for name, club in u21_clubs.items():
        club.maj_lvl(player_list, coach_list)


# ---------------------------------------------------------------------------
# Éligibilité aux compétitions : un onze complet
# ---------------------------------------------------------------------------
def can_field_eleven(u21_name, player_list=None, squad_by_team=None):
    """True si l'U21 a au moins un joueur par poste de sa tactique, en nombre de titulaires de ce poste
    (donc de quoi aligner les 11 postes de la tactique). Joueurs blessés comptés absents."""
    if squad_by_team is not None:
        squad = squad_by_team.get(u21_name, [])
    else:
        squad = [p for p in player_list if p.club == u21_name]
    slots = club_tactic_slots(u21_name) or playing_time.POST_SLOTS
    count = {}
    for p in squad:
        if getattr(p, "injured_months", 0) > 0:
            continue
        count[p.post.abrv] = count.get(p.post.abrv, 0) + 1
    return all(count.get(post, 0) >= n for post, n in slots.items() if n > 0)


# ---------------------------------------------------------------------------
# Mercato : promotion / relégation / jeunes (+ plus de 21 ans)
# ---------------------------------------------------------------------------
def _active_pairs(plist):
    """Paires dont l'équipe première OU l'U21 a des joueurs (inutile de traiter les 1 600 clubs sans effectif)."""
    sizes = {}
    for p in plist:
        sizes[p.club] = sizes.get(p.club, 0) + 1
    return [(a, u) for a, u in _PAIRS if sizes.get(a, 0) > 0 or sizes.get(u, 0) > 0]


def _relegate_overage(plist, pairs_, promoted_names, season_label):
    """v12.5.0 : des joueurs de PLUS de 21 ans (jusqu'à U21_OVERAGE_MAX_AGE) peuvent descendre en U21 : statut Réserve
    ou Rotation, nettement sous la moyenne de l'équipe première à leur poste. Plafond U21_MAX_OVERAGE par U21."""
    moves = []
    by_club = {}
    for k, p in enumerate(plist):
        by_club.setdefault(p.club, []).append(k)
    for club_a, u21 in pairs_:
        a_idx, u_idx = by_club.get(club_a, []), by_club.get(u21, [])
        if not a_idx or squad_cap.is_full(u21):
            continue
        n_over = sum(1 for k in u_idx if plist[k].age > U21_OVERAGE_AGE)
        slots_u = club_tactic_slots(u21)
        for k in sorted(a_idx, key=lambda i: plist[i].note):
            if n_over >= U21_MAX_OVERAGE or squad_cap.is_full(u21):
                break
            p = plist[k]
            if p.club != club_a or p.name in promoted_names or getattr(p, "loan_parent", None):
                continue
            if not (U21_OVERAGE_AGE < p.age <= U21_OVERAGE_MAX_AGE):
                continue
            if getattr(p, "captain_role", None):
                continue
            statut = getattr(p, "club_status", None)
            if statut not in (playing_time.RESERVE, playing_time.ROTATION):
                continue
            if slots_u and slots_u.get(p.post.abrv, 0) <= 0:
                continue
            same_post = [i for i in a_idx if plist[i].club == club_a and plist[i].post.abrv == p.post.abrv]
            if len(same_post) <= min_squad_depth(club_a, p.post.abrv):
                continue
            avg = reserve_teams._avg_note(plist, same_post)
            if statut == playing_time.ROTATION and not p.note < avg - U21_OVERAGE_MARGIN:
                continue
            p.club = u21
            p.pc.append(u21)
            squad_cap.on_move(club_a, u21)
            n_over += 1
            moves.append({"type": "relegation", "joueur": p.name, "de": club_a, "vers": u21,
                          "poste": p.post.abrv, "motif": MOTIF_OVERAGE if statut == playing_time.ROTATION
                          else reserve_teams.MOTIF_RESERVE + " (plus de 21 ans)"})
            print(f"[U21{f' {season_label}' if season_label else ''}] {p.name} ({p.post.abrv}, {p.age} ans) "
                  f"descend de {club_a} en {u21} ({moves[-1]['motif']}).")
    return moves


def run(plist, season_label=None):
    """À appeler une fois par saison, juste après reserve_teams.run() (cf. run_simulation.py). Renvoie la liste des
    mouvements (mêmes dicts que reserve_teams.run : promotion / relegation / jeune)."""
    active = _active_pairs(plist)
    if not active:
        return []
    moves = reserve_teams.run_pairs(
        plist, active, season_label, label="U21", countries=_COUNTRY,
        target=U21_TARGET_SQUAD, maxi=U21_MAX_SQUAD, releg_max_age=U21_RELEG_MAX_AGE)
    promoted = {m["joueur"] for m in moves if m["type"] == "promotion"}
    moves.extend(_relegate_overage(plist, active, promoted, season_label))
    return moves


# v12.5.2 : AMORÇAGE de la toute première saison U21. Les jeunes des U21 sont générés pendant le mercato (run() ci-dessus), donc APRÈS les
# compétitions U21 de la saison : sur une simulation neuve (ou une sauvegarde d'avant la 12.5.0), aucune U21 n'avait de joueurs la première
# saison -> aucun onze complet -> ni championnat U21 ni Youth League. Cette fonction génère UNIQUEMENT les effectifs de jeunes (aucune
# promotion / relégation) quand aucune U21 n'a encore de joueur ; à appeler juste avant u21_competitions.play_season().
def bootstrap(plist, season_label=None):
    if any(p.club in _PARENT for p in plist):
        return []
    active = _active_pairs(plist)
    if not active:
        return []
    club_names = set()
    for club_a, club_b in active:
        club_names.add(club_a)
        club_names.add(club_b)
    squad = reserve_teams._build_squad(plist, club_names)
    moves = []
    for club_a, club_b in active:
        # v12.9.0 : + season_label (trace de formation du jeune)
        for m in reserve_teams._generate_youth(plist, squad, club_a, club_b, _COUNTRY, U21_TARGET_SQUAD, U21_MAX_SQUAD, season_label):
            moves.append(m)
            print(f"[U21{f' {season_label}' if season_label else ''}] Jeune {m['joueur']} ({m['poste']}) intègre {club_b}.")
    return moves
