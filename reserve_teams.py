# -*- coding: utf-8 -*-
"""
reserve_teams.py — Système des "Équipes 2" (10.5.0).

Principe : certains clubs ont une équipe 2/réserve, qui joue dans une
division inférieure DU MÊME PAYS (pas une équipe U20 : une vraie équipe
senior, avec son propre effectif, son propre classement, son propre
mercato -- exactement comme n'importe quel autre club du moteur). La SEULE
différence est le lien avec son équipe première, tenu dans la table
`reserve_teams` (cf. add_reserve_teams.py) : {club_b_name: club_a_name},
indexé PAR NOM DE CLUB comme football_groups.py/economy.py.

Contrairement à football_groups.py, ce lien est FIXE pour toute la partie
(pas de mouvements d'entrée/sortie en cours de jeu) : lu une seule fois à
l'import depuis profootball.db, jamais réévalué ensuite. Pas de contexte
mutable à réattacher par saison, donc pas de set_context()/checkpoint ici.

Trois effets, tous DÉCLENCHÉS UNE FOIS PAR SAISON, EN TOUT PREMIER DANS LE
MERCATO -- avant club_recruitment.run() (cf. run_simulation.py) -- donc sur
les notes/statuts de la saison qui vient de s'achever (avant que
players.player_saison() ne les recalcule pour la saison suivante) :

  1. PROMOTION (équipe B -> équipe A), à un poste demandé par la tactique de
     l'équipe A (cf. match.club_tactic_slots), pour DEUX motifs (10.5.10) :
       - MÉRITE : la note du joueur dépasse la moyenne de A à ce poste plus
         une marge (PROMO_MARGIN), pour qu'un joueur ne monte pas pour un
         gain minime ;
       - TROU À COMBLER : A est sous son propre effectif minimum à ce poste
         (match.min_squad_depth) -> le meilleur joueur de B à ce poste monte
         même sans dépasser la moyenne, jusqu'à combler le manque.
     Il n'y a plus de verrou d'effectif côté B, seulement un PLANCHER
     minimal : le joueur peut monter tant qu'il reste au moins B_MIN_POST
     joueur à son poste en B, OU au moins B_MIN_TOTAL joueurs en tout. Le
     remplissage de B (point 3) recomplète ensuite.
  2. RELÉGATION (équipe A -> équipe B), à un poste demandé par la tactique de
     l'équipe B, dans DEUX cas (10.5.10) : le joueur est en Réserve (règle
     d'origine) OU il a RELEG_MAX_AGE ans ou moins, est en Rotation, et sa
     note est sous la moyenne de A à son poste moins RELEG_MARGIN
     (playing_time plafonne les Remplaçants à 5 et les Rotation à 4 par
     poste : sur un petit effectif, plus personne n'est jamais en Réserve).
     Le verrou d'effectif minimum reste côté A (match.min_squad_depth).
  3. REMPLISSAGE DE B : chaque été, B génère assez de jeunes pour atteindre
     YOUTH_TARGET_SQUAD joueurs (postes les moins fournis d'abord, cf.
     _pick_post), plafonné à YOUTH_MAX_SQUAD, à condition que A ait au moins
     son effectif minimum. Les jeunes créés après les mouvements ne peuvent
     pas être promus immédiatement.

Quand plusieurs joueurs remplissent les critères, priorité à ceux qui
justifient le mieux le mouvement (meilleure note d'abord pour une promotion,
moins bonne note d'abord pour une relégation) : hypothèse de conception, à
ajuster si besoin.

Mouvement = simple changement de club (comme un transfert gratuit interne
au groupe sportif) : ni Player.transfert() (pas de flux financier, pas de
remise à zéro des envies/frustrations de désires.py, pas d'entrée dans
best_transfert/transfer_history), ni mercato classique. Seul p.club change
(+ p.pc, l'historique de carrière, comme le fait le code de retraite dans
players.py pour rester cohérent avec les fiches joueurs).

Profil d'âge (10.8.0) : une équipe B ne recrute que des joueurs de
B_MAX_RECRUIT_AGE ans ou moins (plafond dur, cf. too_old_for_reserve).

Transferts payants A <-> B (10.7.0) : interdits dans le mercato classique
(cf. same_family() et le garde enregistré dans match.transfert()) ; seul le
mouvement interne ci-dessus existe entre deux équipes d'un même club.

Règles de cohabitation de division : cf. resolve_divisions() en bas de
fichier (appelée juste après europe(), sur les `promu_*` déjà calculés par
chaque pays pour la saison suivante).
"""

import random
import sqlite3
import unicodedata

from match import (club_tactic_slots, min_squad_depth, Player, post_list, nations, name_select,
                   register_transfer_guard, register_player_transfer_guard)
import formateur   # v12.4.0 : coach Formateur (promotion B -> A facilitée)
import academy   # v12.9.0 : centre de formation (qualité et plafond des jeunes générés)
import playing_time
import squad_cap
import economy
from league_registry import TOP_FLIGHT_ATTRS

DB_PATH = "profootball.db"

# ---------------------------------------------------------------------------
# Paires club A / club B -- lues UNE SEULE FOIS à l'import, jamais relues
# ensuite (lien fixe, cf. doc du module).
# ---------------------------------------------------------------------------

def _load_pairs():
    """[(club_a_name, club_b_name), ...] lu depuis reserve_teams -- []
    (module inactif) si la table n'existe pas encore (base non migrée,
    cf. add_reserve_teams.py) plutôt que de faire planter le moteur."""
    try:
        connexion = sqlite3.connect(DB_PATH)
        rows = connexion.execute("SELECT club_a_name, club_b_name FROM reserve_teams").fetchall()
        connexion.close()
        return list(rows)
    except sqlite3.Error:
        return []


_PAIRS = _load_pairs()


def _load_b_countries():
    """{nom_équipe_B: pays de son championnat} lu depuis la base (clubs ->
    leagues.nation_name). Le pays d'un club ne change jamais, même quand il
    monte/descend de division : lu une fois pour toutes. {} si la lecture
    échoue (les jeunes ne seront alors simplement pas générés)."""
    try:
        connexion = sqlite3.connect(DB_PATH)
        rows = connexion.execute(
            "SELECT c.name, l.nation_name FROM clubs c JOIN leagues l ON l.name = c.league_name "
            "WHERE c.name IN (SELECT club_b_name FROM reserve_teams)"
        ).fetchall()
        connexion.close()
        return dict(rows)
    except sqlite3.Error:
        return {}


_B_COUNTRY = _load_b_countries()


def pairs():
    """Copie des paires (club_a_name, club_b_name) configurées."""
    return list(_PAIRS)


def parent_of(club_b_name):
    """Nom de l'équipe A du club `club_b_name`, ou None si ce club n'est
    l'équipe 2 de personne."""
    for a, b in _PAIRS:
        if b == club_b_name:
            return a
    return None


def children_of(club_a_name):
    """Noms des équipes 2 directes de `club_a_name` (liste vide si aucune)."""
    return [b for a, b in _PAIRS if a == club_a_name]


def family_of(club_name):
    """Toutes les équipes du même club que `club_name`, de l'équipe première
    aux équipes 2, 3... : [(nom, lettre), ...] avec lettre "A", "B", "C"
    (profondeur dans la chaîne). Liste vide si le club n'a ni équipe 2 ni
    équipe première (donc rien à afficher dans l'onglet "Autres équipes")."""
    root, vus = club_name, {club_name}
    while True:
        parent = parent_of(root)
        if parent is None or parent in vus:
            break
        vus.add(parent)
        root = parent
    if not children_of(root):
        return []
    famille, niveau, vus = [], [root], {root}
    lettre = 0
    while niveau:
        famille.extend((n, chr(ord("A") + lettre)) for n in niveau)
        suivant = []
        for n in niveau:
            for enfant in children_of(n):
                if enfant not in vus:
                    vus.add(enfant)
                    suivant.append(enfant)
        niveau, lettre = suivant, lettre + 1
    return famille


# ---------------------------------------------------------------------------
# Transferts entre équipes d'un même club (10.7.0)
# ---------------------------------------------------------------------------
# Les mouvements A <-> B sont gérés UNIQUEMENT par run() ci-dessous (gratuits,
# internes). Aucun transfert du mercato classique (recrutement des clubs,
# tirage aléatoire, envies des joueurs) ne doit donc les dupliquer avec une
# indemnité : le garde ci-dessous est branché sur match.transfert(), point de
# passage unique de tous ces transferts.

def _root_of(club_name):
    """Équipe première (racine de la chaîne A > B > C) de `club_name`."""
    root, vus = club_name, {club_name}
    while True:
        parent = parent_of(root)
        if parent is None or parent in vus:
            return root
        vus.add(parent)
        root = parent


_ROOT = {name: _root_of(name) for pair in _PAIRS for name in pair}


def root_of(club_name):
    """Équipe première de la famille de `club_name` (lui-même s'il n'a pas de famille)."""
    return _ROOT.get(club_name, club_name)


# 11.0.3 : une équipe 2 partage le budget de son équipe première (cf. economy.py).
economy.set_account_resolver(root_of)


def same_family(club_1, club_2):
    """True si les deux clubs sont deux équipes du même club (A/B/C...).
    Un club sans équipe 2 ni équipe première n'a pas de famille : False."""
    r1 = _ROOT.get(club_1)
    return r1 is not None and r1 == _ROOT.get(club_2) and club_1 != club_2


register_transfer_guard(same_family)


# ---------------------------------------------------------------------------
# Éligibilité des équipes B aux coupes (10.6.0)
# ---------------------------------------------------------------------------
# Dans la réalité, une équipe réserve est exclue de la coupe nationale (Espagne,
# Allemagne, Pays-Bas, Angleterre...) et ne peut pas se qualifier pour l'Europe.
# Par défaut, ici : une équipe B (= tout club présent comme club_b_name dans
# reserve_teams) NE JOUE AUCUNE coupe nationale (coupes de la ligue comprises)
# et n'est JAMAIS retenue pour une place européenne (le spot passe au club
# suivant du classement, cf. filter_europe).
#
# Pour autoriser les équipes B dans certaines coupes, ajouter des entrées à
# RESERVE_CUP_ALLOWED : "<prefixe pays>" (toutes les coupes du pays) ou
# "<prefixe pays>:<var_name de la coupe>" (une coupe précise). Les préfixes et
# noms de coupes sont ceux des LeagueCfg/CupCfg de saison.py.
# Exemples (commentés) :
#   "and"          -> équipes B admises dans toutes les coupes d'Andorre
#   "pl:pl_lcup"   -> équipes B admises seulement en Carabao Cup
RESERVE_CUP_ALLOWED = set()

# Les équipes B ont-elles le droit de prendre une place européenne ?
# (False = réaliste. Passer à True pour retirer la règle.)
RESERVE_ALLOWED_IN_EUROPE = False

_B_NAMES = frozenset(b for _, b in _PAIRS)


def is_reserve(club_name):
    """True si `club_name` est l'équipe 2 (3, 4...) d'un autre club."""
    return club_name in _B_NAMES


# ---------------------------------------------------------------------------
# Profil d'âge des équipes B (10.8.0)
# ---------------------------------------------------------------------------
# Une équipe B ne RECRUTE que des jeunes : plafond DUR, un joueur de plus de
# B_MAX_RECRUIT_AGE ans (âge au moment du mercato, avant le +1 de fin de
# saison) ne peut jamais rejoindre une équipe B par un transfert -- payant ou
# libre, club_recruitment, tirage aléatoire, envie de joueur ou resignature
# (le garde est consulté par match.transfert() et par tous les filtres de
# destination, cf. match.transfer_blocked).
# Ne touche PAS aux joueurs déjà présents en B (ils vieillissent sur place)
# ni aux jeunes générés chaque été.
B_MAX_RECRUIT_AGE = 23
# Le plafond s'applique-t-il aussi aux RELÉGATIONS A -> B (mouvement interne,
# cf. run()) ? False = comportement 10.7.0 inchangé : le statut "Réserve" y
# reste le seul critère, sans limite d'âge.
B_AGE_CAP_ON_RELEGATION = False


def too_old_for_reserve(player, club_name):
    """True si `club_name` est une équipe B et que `player` dépasse le
    plafond d'âge de recrutement (B_MAX_RECRUIT_AGE)."""
    return club_name in _B_NAMES and getattr(player, "age", 0) > B_MAX_RECRUIT_AGE


register_player_transfer_guard(too_old_for_reserve)


def cup_eligible(club_name, prefix=None, cup_var=None):
    """Le club peut-il jouer cette coupe nationale ? Toujours True pour un
    club qui n'est pas une équipe B."""
    if club_name not in _B_NAMES:
        return True
    if prefix is not None and (prefix in RESERVE_CUP_ALLOWED
                               or (cup_var is not None
                                   and f"{prefix}:{cup_var}" in RESERVE_CUP_ALLOWED)):
        return True
    return False


def europe_eligible(club_name):
    """Le club peut-il prendre une place en coupe d'Europe ?"""
    return RESERVE_ALLOWED_IN_EUROPE or club_name not in _B_NAMES


def filter_cup_teams(clubs, prefix=None, cup_var=None):
    """Sous-liste (nouvelle liste, l'originale n'est pas modifiée) des clubs
    de `clubs` autorisés à jouer la coupe `cup_var` du pays `prefix`."""
    return [c for c in clubs if cup_eligible(c.nom, prefix, cup_var)]


def filter_europe(clubs):
    """Sous-liste des clubs de `clubs` (un classement de D1) éligibles à
    l'Europe, en gardant l'ordre du classement : si une équipe B se
    retrouvait dans une place européenne, la place revient au club suivant."""
    return [c for c in clubs if europe_eligible(c.nom)]


# ---------------------------------------------------------------------------
# Mouvements de joueurs (promotion / relégation)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Réglages promotion / relégation (10.5.10) -- tous à ajuster
# ---------------------------------------------------------------------------
PROMO_MARGIN = 2        # mérite : note > moyenne de A à ce poste + PROMO_MARGIN
B_MIN_POST = 1          # plancher B : au moins 1 joueur restant à son poste en B...
B_MIN_TOTAL = 14        # ...OU au moins 14 joueurs restants en tout en B
RELEG_MAX_AGE = 21      # relégation « Rotation » : 21 ans ou moins
RELEG_MARGIN = 2        # ...et note < moyenne de A à ce poste - RELEG_MARGIN

MOTIF_MERITE = "mérite"
MOTIF_TROU = "trou à combler"
MOTIF_RESERVE = "statut Réserve"
MOTIF_ROTATION = "jeune en Rotation sous la moyenne"


def _slot_ok(slots, post_abrv):
    """Même sémantique que club_recruitment._post_ok_for_club : pas de
    tactique enregistrée -> compatible par défaut ; tactique enregistrée ->
    il faut au moins 1 place de titulaire à ce poste."""
    if not slots:
        return True
    return slots.get(post_abrv, 0) > 0


def _avg_note(plist, indices):
    notes = [plist[k].note for k in indices if getattr(plist[k], "note", 0)]
    return sum(notes) / len(notes) if notes else 0


def _build_squad(plist, club_names):
    """{(nom_club, poste_abrv): [indices dans plist]} -- restreint aux
    clubs de `club_names` (les équipes A/B concernées), pas tout le
    moteur : inutile de reconstruire un index géant pour une poignée de
    paires."""
    idx = {}
    for k, p in enumerate(plist):
        if p.club in club_names:
            idx.setdefault((p.club, p.post.abrv), []).append(k)
    return idx


# ---------------------------------------------------------------------------
# Jeunes générés par les équipes 2 (10.5.0)
# ---------------------------------------------------------------------------
YOUTH_TARGET_SQUAD = 22  # effectif cible de B : chaque été B génère assez de jeunes pour l'atteindre
YOUTH_MAX_SQUAD = 33     # plafond de l'effectif de B : à 33 joueurs ou plus, plus aucune génération
# v12.9.0 : True = seule l'équipe la plus basse d'une chaîne A > B > C génère des jeunes (sans effet tant qu'aucune équipe C n'existe)
YOUTH_ONLY_LOWEST_TEAM = True
# v12.0.0 : valeur marchande (M€) maximale d'un jeune à sa génération (avant : Player() tirait 10-20 M€).
YOUTH_MAX_VALUE = 10
# (la condition « A a au moins son effectif minimum » = somme des
# match.min_squad_depth de A sur tous les postes, cf. _min_squad_total)


def _fold(text):
    """Minuscules sans accents, pour comparer "Bélarus" (ligues) à "Belarus"
    (table des nations) sans dépendre de l'orthographe exacte."""
    return "".join(ch for ch in unicodedata.normalize("NFD", text.lower())
                   if unicodedata.category(ch) != "Mn")


def _nation_of_country(country_name):
    """Objet Nation (match.nations) correspondant au pays du championnat, ou
    None s'il est introuvable."""
    cible = _fold(country_name)
    return next((n for n in nations if _fold(n.nom) == cible), None)


def _pick_post(squad, club_b, slots):
    """Poste où l'équipe B a le MOINS de joueurs, parmi les postes que sa
    tactique demande (slot > 0 ; tous les postes si aucune tactique
    enregistrée). Égalité : le poste avec le plus de places de titulaire,
    puis tirage au sort."""
    candidats = [po for po in post_list if not slots or slots.get(po.abrv, 0) > 0]
    if not candidats:
        candidats = list(post_list)
    return min(
        candidats,
        key=lambda po: (len(squad.get((club_b, po.abrv), [])),
                        -(slots.get(po.abrv, 0) if slots else 0),
                        random.random()),
    )


def _squad_size(squad, club):
    return sum(len(v) for (c, _), v in squad.items() if c == club)


def _min_squad_total(club):
    """Effectif minimum global d'un club : somme, sur tous les postes, de
    match.min_squad_depth (2 joueurs par place de titulaire de sa tactique,
    ou du 4-3-3 par défaut)."""
    return sum(min_squad_depth(club, po.abrv) for po in post_list)


# v12.5.0 : _generate_youth paramétrable (pays, effectif cible/max) pour être réutilisé par les équipes U21 (u21_teams.py)
def _generate_youth(plist, squad, club_a, club_b, countries=None, target=None, maxi=None, season_label=None):   # v12.9.0 : + season_label
    """Génère les jeunes de l'équipe B `club_b` (nationalité = pays de sa
    ligue), placés en priorité aux postes les moins fournis, jusqu'à ce que
    B atteigne YOUTH_TARGET_SQUAD joueurs (jamais au-delà de
    YOUTH_MAX_SQUAD). Condition : l'effectif de l'équipe A `club_a` est d'au
    moins son effectif minimum (_min_squad_total). Renvoie la liste des
    mouvements créés."""
    if _squad_size(squad, club_a) < _min_squad_total(club_a):
        return []
    taille = _squad_size(squad, club_b)
    # v12.5.0 : effectif cible / plafond et pays fournis par l'appelant (équipes U21), sinon valeurs des équipes B
    a_creer = min(target or YOUTH_TARGET_SQUAD, maxi or YOUTH_MAX_SQUAD) - taille
    if a_creer <= 0:
        return []
    nation = _nation_of_country((countries if countries is not None else _B_COUNTRY).get(club_b, ""))
    if nation is None:
        return []
    slots = club_tactic_slots(club_b) or playing_time.POST_SLOTS
    mouvements = []
    for _ in range(a_creer):
        post = _pick_post(squad, club_b, slots)
        jeune = Player(club_b, post)
        jeune.nat = nation
        jeune.name = name_select(nation)
        # v12.0.0 : jeune de l'équipe B plafonné à YOUTH_MAX_VALUE M€ (tirage 1-10 au lieu de 10-20)
        # v12.9.0 : valeur de départ ET plafond de potentiel dépendent de la note du centre de formation du club (academy.form_youth)
        note_centre = academy.form_youth(jeune, club_a, YOUTH_MAX_VALUE, season_label)
        plist.append(jeune)
        squad.setdefault((club_b, post.abrv), []).append(len(plist) - 1)
        mouvements.append({"type": "jeune", "joueur": jeune.name, "de": None,
                           "vers": club_b, "poste": post.abrv, "note_centre": note_centre})   # v12.9.0 : + note_centre
    return mouvements


# v12.5.0 : run() délègue à run_pairs() (réutilisée par u21_teams.py)
def run(plist, season_label=None):
    # v12.5.0 : la logique vit désormais dans run_pairs() (réutilisée par u21_teams.py) ; comportement des équipes B inchangé
    return run_pairs(plist, _PAIRS, season_label)


# v12.5.0 : nouvelle fonction générique (paires, libellé de journal, pays, effectifs et seuils de relégation paramétrables)
def run_pairs(plist, pairs, season_label=None, label="Équipes 2", countries=None, target=None, maxi=None,
              releg_max_age=None, releg_margin=None):
    """À appeler une fois par saison, avant club_recruitment.run() (cf.
    run_simulation.py). Modifie `plist` en place (p.club/p.pc) ; renvoie
    la liste des mouvements, sous la forme de dicts {"type": "promotion"/
    "relegation", "joueur": ..., "de": ..., "vers": ..., "poste": ...} (type "jeune" pour un jeune généré, de=None),
    pour un éventuel journal/affichage côté run_simulation.py."""
    if not pairs:
        return []

    club_names = set()
    for a, b in pairs:
        club_names.add(a)
        club_names.add(b)
    squad = _build_squad(plist, club_names)
    mouvements = []
    # CORRECTIF : indices des joueurs déjà déplacés PAR CE TOUR. Un joueur promu
    # garde le club_status qu'il avait en B (souvent "Réserve") : sans cette
    # exclusion, la passe de relégation qui suit le renvoyait aussitôt en B
    # (aller-retour A->B->A dans la même saison, deux lignes de journal).
    deja_deplaces = set()

    for club_a, club_b in pairs:
        slots_a = club_tactic_slots(club_a)
        slots_b = club_tactic_slots(club_b)

        # --- PROMOTION équipe B -> équipe A (10.5.10 : mérite OU trou à combler) ---
        postes_b = {post for (club, post) in squad if club == club_b}
        for post in postes_b:
            if not _slot_ok(slots_a, post):
                continue
            if not squad.get((club_b, post)):
                continue
            # Moyenne de A à ce poste AVANT toute promotion à ce poste.
            avg_a = _avg_note(plist, squad.get((club_a, post), []))
            depth_min_a = min_squad_depth(club_a, post)
            # v12.4.0 : un coach Formateur fait confiance à son équipe B : marge de promotion réduite (formateur.B_PROMO_MARGIN)
            promo_margin = formateur.B_PROMO_MARGIN if formateur.is_formateur_club(club_a) else PROMO_MARGIN
            # Meilleurs joueurs de B d'abord : le mérite passe avant le comblement.
            for k in sorted(squad[(club_b, post)], key=lambda i: getattr(plist[i], "note", 0),
                            reverse=True):
                note = getattr(plist[k], "note", 0)
                if note > avg_a + promo_margin:   # v12.4.0 : promo_margin (PROMO_MARGIN, ou marge réduite d'un Formateur)
                    motif = MOTIF_MERITE
                elif len(squad.get((club_a, post), [])) < depth_min_a:
                    motif = MOTIF_TROU
                else:
                    break  # trié par note décroissante : les suivants ne passent pas non plus
                # Plancher minimal de B (remplace l'ancien verrou min_squad_depth).
                reste_poste = len(squad[(club_b, post)]) - 1
                reste_total = _squad_size(squad, club_b) - 1
                if reste_poste < B_MIN_POST and reste_total < B_MIN_TOTAL:
                    break
                if squad_cap.is_full(club_a):
                    break  # 11.0.2 : équipe A pleine, pas de promotion
                p = plist[k]
                p.club = club_a
                p.pc.append(club_a)
                squad_cap.on_move(club_b, club_a)
                deja_deplaces.add(k)
                squad[(club_b, post)].remove(k)
                squad.setdefault((club_a, post), []).append(k)
                mouvements.append({
                    "type": "promotion", "joueur": p.name,
                    "de": club_b, "vers": club_a, "poste": post, "motif": motif,
                })
                detail = (f"note {p.note} > moyenne {avg_a:.1f} + {promo_margin}"
                          if motif == MOTIF_MERITE else "effectif de A sous son minimum à ce poste")
                print(f"[{label}{f' {season_label}' if season_label else ''}] "
                      f"{p.name} ({post}) promu de {club_b} en {club_a} "
                      f"({motif} : {detail}).")

        # --- RELÉGATION équipe A -> équipe B (10.5.10 : Réserve OU jeune en Rotation) ---
        postes_a = {post for (club, post) in squad if club == club_a}
        for post in postes_a:
            if not _slot_ok(slots_b, post):
                continue
            indices_a = squad.get((club_a, post), [])
            if not indices_a:
                continue
            depth_min_a = min_squad_depth(club_a, post)
            # Moyenne de A à ce poste, hors joueurs tout juste promus de B.
            avg_a = _avg_note(plist, [k for k in indices_a if k not in deja_deplaces])
            candidats = []
            for k in indices_a:
                if k in deja_deplaces:
                    continue
                q = plist[k]
                if B_AGE_CAP_ON_RELEGATION and too_old_for_reserve(q, club_b):
                    continue
                statut = getattr(q, "club_status", None)
                if statut == playing_time.RESERVE:
                    candidats.append((k, MOTIF_RESERVE))
                elif (statut == playing_time.ROTATION
                      # v12.5.0 : U21 -> plafond d'âge et marge propres (releg_max_age / releg_margin), sinon valeurs des équipes B
                      and getattr(q, "age", 99) <= (RELEG_MAX_AGE if releg_max_age is None else releg_max_age)
                      and getattr(q, "note", 0) < avg_a - (RELEG_MARGIN if releg_margin is None else releg_margin)):
                    candidats.append((k, MOTIF_ROTATION))
            candidats.sort(key=lambda km: plist[km[0]].note)  # moins bonne note d'abord
            restants = list(indices_a)
            for k, motif in candidats:
                if len(restants) <= depth_min_a:
                    break
                if squad_cap.is_full(club_b):
                    break  # 11.0.2 : équipe B pleine, pas de relégation
                p = plist[k]
                p.club = club_b
                p.pc.append(club_b)
                squad_cap.on_move(club_a, club_b)
                restants.remove(k)
                squad.setdefault((club_b, post), []).append(k)
                mouvements.append({
                    "type": "relegation", "joueur": p.name,
                    "de": club_a, "vers": club_b, "poste": post, "motif": motif,
                })
                print(f"[{label}{f' {season_label}' if season_label else ''}] "
                      f"{p.name} ({post}) relégué de {club_a} en {club_b} "
                      f"({motif}).")
            squad[(club_a, post)] = restants

    # --- JEUNES générés par chaque équipe B (APRÈS les promotions/relégations
    # ci-dessus : un jeune fraîchement créé ne peut donc pas être promu
    # immédiatement, il doit d'abord disputer une saison) --------------------
    for club_a, club_b in pairs:
        # v12.9.0 : les jeunes du centre de formation rejoignent l'équipe la PLUS BASSE de la hiérarchie du club (B, C... ou U21) :
        # une équipe qui a elle-même une équipe en dessous n'en génère plus (cf. YOUTH_ONLY_LOWEST_TEAM)
        if YOUTH_ONLY_LOWEST_TEAM and children_of(club_b):
            continue
        for m in _generate_youth(plist, squad, club_a, club_b, countries, target, maxi, season_label):
            mouvements.append(m)
            print(f"[{label}{f' {season_label}' if season_label else ''}] "
                  f"Jeune {m['joueur']} ({m['poste']}) intègre {club_b}.")

    return mouvements


# ---------------------------------------------------------------------------
# Cohabitation de division (équipe A / équipe B) -- 10.5.0, partie 3
# ---------------------------------------------------------------------------
#
# La promo/relégation est câblée à la main pays par pays (cf.
# promotion_relegation.py) : on ne touche à AUCUNE de ces fonctions. À la
# place, une passe générique, une fois par saison, juste après europe() :
# elle repère (par convention de noms, cf. league_registry.py) les divisions
# de chaque pays et les tuples `promu_*` déjà calculés pour la saison
# suivante, puis corrige ceux qui concernent une paire A/B. Elle ne fait
# jamais apparaître un club de nulle part : le remplaçant est soit l'équipe
# A elle-même (règle 4), soit le mieux classé de la division de B qui n'est
# pas déjà promu (règles 3 et 5 -- pour un pays à barrages, ça revient à
# prendre le prochain classé, sans rejouer de barrage).
#
# Convention de noms (vérifiée sur saison.py) : club_xxx, club_xxx2,
# club_xxx3... = divisions 1, 2, 3... ; promu_xxx = promus D2 -> D1,
# promu_xxx2 = promus D3 -> D2, etc. Un tuple promu_* a autant d'entrées
# que la division du dessus a de relégués (chaque division garde sa taille).

def _tier_chain(result, top_attr):
    """(chain, boundaries) pour le championnat dont la D1 est `top_attr` :
    chain = noms d'attributs des divisions [D1, D2, ...] ; boundaries[i] =
    nom de l'attribut promu_* qui alimente chain[i] depuis chain[i+1]."""
    root = top_attr[len("club_"):]
    chain = [top_attr]
    n = 2
    while hasattr(result, f"{top_attr}{n}"):
        chain.append(f"{top_attr}{n}")
        n += 1
    boundaries = [f"promu_{root}" if i == 0 else f"promu_{root}{i + 1}"
                  for i in range(len(chain) - 1)]
    return chain, boundaries


def _locate(result, club_name):
    """(top_attr, chain, boundaries, idx_division) de la division où joue
    `club_name` cette saison, ou None."""
    for top_attr in TOP_FLIGHT_ATTRS:
        if not hasattr(result, top_attr):
            continue
        chain, boundaries = _tier_chain(result, top_attr)
        for i, club_attr in enumerate(chain):
            if any(c.nom == club_name for c in getattr(result, club_attr)):
                return top_attr, chain, boundaries, i
    return None


def _set_result_attr(result, name, value):
    """Met à jour un attribut d'EuropeResult en gardant cohérents l'accès
    nommé ET positionnel (result[i], encore utilisé par match.py/
    players.py) -- cf. europe_result.py."""
    idx = result._index.get(name)
    if idx is not None:
        result._values[idx] = value
    else:
        setattr(result, name, value)


def _swap_positions(club_list, name_1, name_2):
    """Échange les positions de deux clubs dans une liste de division.
    Nécessaire car certaines apply_promotion_* écrasent par INDEX FIXE la
    place du promu (ex. club_pl2[0]) plutôt que par nom : sans ça, le club
    remplaçant resterait dans sa division ET monterait, et le club annulé
    disparaîtrait. Le classement de la saison est déjà joué : seul l'ordre
    dans la liste change."""
    i = next((k for k, c in enumerate(club_list) if c.nom == name_1), None)
    j = next((k for k, c in enumerate(club_list) if c.nom == name_2), None)
    if i is not None and j is not None:
        club_list[i], club_list[j] = club_list[j], club_list[i]


# Divisions MULTI-GROUPES : le groupe d'un club n'est pas stocké, il se déduit
# de sa POSITION dans la liste de la division (cf. competition.
# multi_group_classic_league : groupe = index % nb_groupes ; et
# saison.py::europe pour la Belgique : tranches fixes 0-15 (VV) / 16-27 (FFA)).
# Toute correction qui échange deux clubs dans la liste doit donc rester DANS
# le même groupe, sinon l'équipe B change de groupe à la saison suivante.
MULTI_GROUP_LAYOUTS = {
    "club_liga3": ("mod", 2),                    # Primera RFEF
    "club_sa3":   ("mod", 3),                    # Serie C
    "club_lp3":   ("mod", 2),                    # Liga 3 (Portugal)
    "club_en3":   ("mod", 2),                    # v11.10.0 : 2. divisjon (Norvège)
    "club_jpl3":  ("slices", ((0, 16), (16, 28))),  # National Division 1 (VV / FFA)
}


def _group_of(attr, index):
    """Groupe (entier) de la position `index` dans la division `attr`, ou
    None si la division n'a pas de groupes."""
    layout = MULTI_GROUP_LAYOUTS.get(attr)
    if layout is None:
        return None
    kind, param = layout
    if kind == "mod":
        return index % param
    for g, (lo, hi) in enumerate(param):
        if lo <= index < hi:
            return g
    return None


def _index_of(club_list, name):
    return next((k for k, c in enumerate(club_list) if c.nom == name), None)


def _best_non_promoted(club_list, deja, attr, group, exclude=()):
    """Mieux classé de la division qui n'est pas déjà promu, restreint au
    groupe `group` pour une division multi-groupes (None = pas de restriction)."""
    for i, c in enumerate(club_list):
        if c.nom in deja or c.nom in exclude:
            continue
        if group is not None and _group_of(attr, i) != group:
            continue
        return c
    return None


def _relegues(result, chain, boundaries, idx):
    """Noms (dans l'ordre du classement) des clubs de la division chain[idx]
    qui DESCENDENT à la fin de la saison. [] pour la dernière division.

    = les `n` derniers de la liste (n = taille du tuple promu_* qui alimente
    cette division depuis celle du dessous, cf. doc du module), SAUF les
    « sauvés » : un club de la division présent dans ce tuple a gagné son
    barrage de maintien (ex. Bundesliga : promu_bl[2] == 16e). Les divisions
    multi-groupes ne sont pas gérées (la zone de relégation y est par groupe,
    pas en queue de liste) : aucune règle de relégation forcée n'y est posée."""
    if idx >= len(boundaries) or chain[idx] in MULTI_GROUP_LAYOUTS:
        return []
    promu_bas = getattr(result, boundaries[idx], None)
    if not promu_bas:
        return []
    liste = getattr(result, chain[idx])
    n = len(promu_bas)
    noms = {c.nom for c in liste}
    sauves = {c.nom for c in promu_bas if c.nom in noms}
    return [c.nom for c in liste[-n:] if c.nom not in sauves]


def _force_b_relegation(result, label, annulees):
    """Règle 6 (11.0.4) : A descend dans la division de B -> B descend aussi.

    Pour chaque paire (A, B) où B joue directement sous A, A est relégué et B
    n'est ni relégué ni promu (et sa promotion n'a pas été annulée par la
    règle 5), B est relégué à la place du MIEUX CLASSÉ des relégués naturels
    de sa division, qui est repêché. Concrètement on échange leurs positions
    dans la liste : les apply_promotion_* / process_league_* relèguent par
    POSITION (les n derniers), comme pour _swap_positions. Le nombre de
    montants/descendants de chaque division ne change donc pas.

    Sans division en dessous de B (ou division multi-groupes), rien n'est
    fait : A et B cohabitent, la règle 4 les protège ensuite à la montée.

    Boucle jusqu'à stabilité : forcer B en division N+1 peut le mettre face à
    SA propre équipe 2 (paire B -> C), qui doit alors descendre aussi.
    Renvoie la liste des corrections (dicts) pour le journal."""
    corrections = []
    forcees = set()
    label_txt = label
    for _ in range(10):  # garde-fou : la chaîne A -> B -> C -> ... est courte
        changed = False
        for club_a, club_b in _PAIRS:
            loc_a = _locate(result, club_a)
            loc_b = _locate(result, club_b)
            if not loc_a or not loc_b:
                continue
            top_a, chain, boundaries, idx_a = loc_a
            top_b, _, _, idx_b = loc_b
            if top_a != top_b or idx_b != idx_a + 1:
                continue                      # B n'est pas juste sous A
            if idx_b >= len(boundaries):
                continue                      # pas de division sous B
            if club_a not in _relegues(result, chain, boundaries, idx_a):
                continue                      # A ne descend pas
            releg_b = _relegues(result, chain, boundaries, idx_b)
            if club_b in releg_b or club_b in forcees:
                continue                      # B descend déjà
            if club_b in annulees:
                continue                      # promotion annulée (règle 5) : cas laissé tel quel
            if any(c.nom == club_b for c in getattr(result, boundaries[idx_a], ())):
                continue                      # B monte : A et B se croisent, pas de cohabitation
            candidats = [nom for nom in releg_b if nom not in forcees]
            if not candidats:
                print(f"[Équipes 2{label_txt}] Impossible de reléguer {club_b} "
                      f"(règle 6) : aucun relégué à repêcher dans sa division.")
                continue
            repeche = candidats[0]            # le mieux classé des relégués naturels
            _swap_positions(getattr(result, chain[idx_b]), club_b, repeche)
            forcees.add(club_b)
            changed = True
            regle = "règle 6 : A descend dans la division de B, B est relégué de force"
            corrections.append({"pays": top_a, "club_a": club_a, "club_b": club_b,
                                "remplacant": repeche, "regle": regle,
                                "action": "relegation_forcee"})
            print(f"[Équipes 2{label_txt}] {club_a} descend en division de {club_b} : "
                  f"{club_b} est relégué de force ({regle}), {repeche} est repêché. "
                  f"(Ignorer le message « Relégués ... » juste au-dessus, "
                  f"calculé avant correction.)")
        if not changed:
            break
    return corrections


def resolve_divisions(result, season_label=None):
    """À appeler une fois par saison, juste après `result = europe(...)`
    (cf. run_simulation.py), AVANT que les promu_* de `result` soient
    recopiés dans l'état de la saison suivante. Corrige en place les
    tuples promu_* touchés par une paire A/B :

      Règle 3 : B est promu dans la division où joue déjà A -> annulé, le
                mieux classé de la division de B non promu monte à la place.
      Règle 4 : A et B jouent dans la MÊME division et B est promu -> A
                monte à la place de B, B reste.
      Règle 5 : A descend dans la division de B alors que B monte dans celle
                de A -> même correction que la règle 3 (B ne monte pas).
                Limite assumée : A descend quand même (la relégation lit
                directement le classement de chaque pays, on n'y touche
                pas pour ne pas pénaliser un autre club) ; A et B se
                retrouvent donc dans la même division, et la règle 4 les
                protège dès que B retentera de monter.
      Règle 6 (11.0.4) : A descend dans la division où joue B (B directement
                en dessous de A) et B n'est ni relégué ni promu -> B est
                relégué de force, s'il existe une division en dessous. Le
                mieux classé des relégués « naturels » de la division de B est
                repêché à sa place (B prend sa position dans la liste). Passe
                séparée, jouée APRÈS les règles 3-5 (cf. _force_b_relegation).
                Exceptions voulues : si la montée de B a été annulée par la
                règle 5 (croisement), B reste dans sa division avec A ; ce
                n'est pas une descente forcée. Dès que B retente de monter,
                la règle 4 fait monter A à sa place et B reste.
                Sans division sous B : A et B cohabitent (idem).

    Ne fait rien si A et B ne sont pas dans la même pyramide nationale.
    Renvoie la liste des corrections appliquées (dicts), pour journal."""
    if not _PAIRS:
        return []
    label = f" {season_label}" if season_label else ""
    corrections = []
    # CORRECTIF : équipes B dont la promotion a déjà été annulée pendant cette
    # passe. Sans ça, la paire suivante pouvait les reprendre comme
    # « mieux classé non promu » et les faire monter quand même (ex. Dortmund II
    # annulée par la règle 5, puis choisie comme remplaçante de Stuttgart II).
    annulees = set()

    for club_a, club_b in _PAIRS:
        loc_a = _locate(result, club_a)
        loc_b = _locate(result, club_b)
        if not loc_a or not loc_b:
            continue
        top_a, chain, boundaries, idx_a = loc_a
        top_b, _, _, idx_b = loc_b
        if top_a != top_b or idx_b == 0:
            continue

        boundary = boundaries[idx_b - 1]
        if not hasattr(result, boundary):
            continue
        promu = list(getattr(result, boundary))
        slot = next((i for i, c in enumerate(promu) if c.nom == club_b), None)
        if slot is None:
            continue  # B ne monte pas cette saison : rien à corriger

        a_list = getattr(result, chain[idx_a])
        b_list = getattr(result, chain[idx_b])
        b_attr = chain[idx_b]
        pos_b = _index_of(b_list, club_b)
        groupe_b = _group_of(b_attr, pos_b) if pos_b is not None else None
        deja = {c.nom for c in promu}

        if idx_a == idx_b:
            # Nombre de relégués de cette division = taille du tuple promu_*
            # qui la quitte vers le bas (0 pour la dernière division).
            nb_rel = len(getattr(result, boundaries[idx_a])) if idx_a < len(boundaries) else 0
            pos_a = _index_of(a_list, club_a)
            a_relegable = (pos_a is not None and nb_rel > 0
                           and pos_a >= len(a_list) - nb_rel)
            groupe_a = _group_of(b_attr, pos_a) if pos_a is not None else None
            if club_a in deja:
                # A monte déjà de son propre chef : B est simplement remplacé
                # par le mieux classé non promu (du même groupe).
                regle = "règle 4 : A monte déjà, B est remplacé par le mieux classé non promu"
                remplacant = _best_non_promoted(b_list, deja, b_attr, groupe_b, annulees)
            elif a_relegable:
                # CORRECTIF : A est en zone de relégation. Le promouvoir à la
                # place de B faisait aussi descendre B (l'échange de positions
                # lui donnait la place de relégué d'A) : A promu ET champion B
                # relégué. On annule seulement la promotion de B.
                regle = "règle 4 : A relégable, B remplacé par le mieux classé non promu"
                remplacant = _best_non_promoted(b_list, deja, b_attr, groupe_b, annulees)
            elif groupe_a != groupe_b:
                # CORRECTIF : A et B dans deux groupes différents d'une division
                # multi-groupes : l'échange ferait changer B de groupe.
                regle = "règle 4 : A dans un autre groupe, B remplacé par le mieux classé non promu de son groupe"
                remplacant = _best_non_promoted(b_list, deja, b_attr, groupe_b, annulees)
            else:
                regle = "règle 4 : A et B dans la même division, A monte à la place de B"
                remplacant = next((c for c in a_list if c.nom == club_a), None)
        elif idx_a == idx_b - 1:
            regle = "règle 3 : A joue déjà dans la division visée"
            n = len(promu)
            if any(c.nom == club_a for c in a_list[-n:]):
                regle = "règle 5 : A et B se croisent (A descend, B monte)"
            remplacant = _best_non_promoted(b_list, deja, b_attr, groupe_b, annulees)
        else:
            continue  # A est trop haut (ou plus bas que B) : rien à corriger ici

        if remplacant is None:
            print(f"[Équipes 2{label}] Impossible de corriger la promotion de "
                  f"{club_b} ({regle}) : aucun remplaçant disponible.")
            continue

        annulees.add(club_b)
        _swap_positions(b_list, club_b, remplacant.nom)
        promu[slot] = remplacant
        _set_result_attr(result, boundary, tuple(promu))
        corrections.append({"pays": top_a, "club_a": club_a, "club_b": club_b,
                            "remplacant": remplacant.nom, "regle": regle})
        print(f"[Équipes 2{label}] Promotion de {club_b} annulée ({regle}) : "
              f"{remplacant.nom} monte à sa place. (Ignorer le message "
              f"« Promu ... » juste au-dessus, calculé avant correction.)")

    # Règle 6 : passe séparée, une fois les promotions définitivement corrigées.
    corrections.extend(_force_b_relegation(result, label, annulees))
    return corrections
