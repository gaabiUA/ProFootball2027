# -*- coding: utf-8 -*-
"""
football_groups.py — Système des "Football Groups" (10.4.0).

Principe : plusieurs clubs peuvent appartenir au même groupe multi-clubs
(ex. City Football Group, BlueCo, Red Bull...), défini dans la base (table
football_groups + colonnes clubs.groupe / clubs.groupe_rang -- cf. script
de migration add_football_groups.py). Comme pour les fonds (economy.py) et
les styles de coaching (match.py::_COACH_STYLES/_CLUB_STYLE_FX), tout est
indexé PAR NOM DE CLUB, jamais par référence d'objet Club (le moteur recrée
sans arrêt des objets Club "jetables").

Trois couches, toutes lues/écrites PAR NOM DE CLUB :
  - l'APPARTENANCE à un groupe (quel club est dans quel groupe) : ÉVOLUE en
    cours de partie depuis la 10.4.5 "Mouvements de Groupes" (entrées,
    sorties, fusions -- cf. evolve_groups()) ;
  - le RANG au sein du groupe (1 = flagship, 2/3/... = satellites) : ÉVOLUE
    en cours de partie depuis la 10.4.4 "Classement des Groupes" (cf.
    recompute_ranks()) ;
  - la RÉDUCTION de transfert par groupe (discount_pct) : reste figée, lue
    en base (cf. _DISCOUNT plus bas).

Comme les fonds des clubs (economy.py), l'appartenance et le rang sont donc
tenus dans deux dicts mutables QUI VIVENT DANS run_simulation.py
(football_group_membership, football_group_ranks -- capturés/restaurés
automatiquement par les checkpoints, cf. season_state.py) et simplement
réattachés ici à chaque saison via set_context(). _STATIC_GROUPS/_RANGS
(lus à l'import depuis profootball.db) ne servent plus qu'à ÉTABLIR l'état
de départ d'une partie NEUVE (cf. initial_groups()/initial_ranks()) et de
filet de sécurité si set_context() n'a jamais été appelé (usage hors
boucle de jeu, scripts, tests) -- jamais relus une fois la partie lancée.

Si la base n'a pas encore été migrée (table/colonnes absentes), le module se
désactive silencieusement (tous les clubs sont alors considérés hors de tout
groupe) plutôt que de faire planter le reste du moteur.

Effets branchés ailleurs dans le moteur :
  - match.py::transfert()      -> réduction de prix (cf. transfer_price) sur
                                   tout transfert payant entre deux clubs du
                                   même groupe.
  - club_recruitment.py        -> un club priorise un "espoir" (jeune, bien
                                   noté pour son âge) d'un club de son groupe
                                   avant le marché classique (cf.
                                   _pref_pool_groupe côté club_recruitment.py).
  - desires.py                 -> (à venir) un joueur du flagship frustré par
                                   son temps de jeu est plus susceptible de
                                   rejoindre un satellite de son groupe.
  - match.py::Club.rachat()      -> 10.4.6 "Groupes de Marque" : deux clubs
                                   rachetés par LA MÊME marque/sponsor
                                   forment (ou rejoignent) un groupe
                                   multi-clubs au nom de cette marque (cf.
                                   register_marque_buyout()).
  - run_simulation.py           -> evolve_groups(club_list) PUIS
                                   recompute_ranks(club_list) appelés une
                                   fois par saison (intersaison, club_list
                                   de la saison qui vient de s'achever).
"""

import sqlite3
from random import random, choice

import economy

# 10.4.0 "Football Group" : nombre de fois qu'un satellite/flagship DU MÊME
# GROUPE multi-clubs (cf. football_groups.py) qu'un candidat compte "en
# plus" dans le tirage au sort de la destination d'un joueur frustré par son
# temps de jeu (cf. players.py, envie "temps_jeu") -- un simple BOOST de
# probabilité, jamais une redirection systématique : les autres clubs
# compatibles restent des destinations possibles.
BOOST_TEMPS_JEU_GROUPE = 5

DEFAULT_DISCOUNT_PCT = 50.0

# ---------------------------------------------------------------------------
# 10.4.5 "Mouvements de Groupes" -- entrées/sorties/fusions en cours de
# partie (cf. evolve_groups() plus bas).
# ---------------------------------------------------------------------------

# "Petit club" (candidat à une entrée dans un groupe existant, ou cible
# d'une fusion) : niveau (atq+defense) sous ce seuil -- même échelle
# ~25-190 que economy.py.
SMALL_CLUB_NIVEAU_MAX = 90

# "Grand club" (candidat acquéreur pour la création d'un tout nouveau
# groupe) : niveau au-dessus de ce seuil.
BIG_CLUB_NIVEAU_MIN = 120

# Ratio niveau_membre / niveau_moyen_DES_AUTRES_membres du groupe : en
# dessous, le membre est "devenu plus stratégique" (dead weight, candidat à
# une sortie) ; au-dessus, il a "outgrown" la structure ("trop fort/rival",
# candidat à une sortie aussi -- que ce soit un satellite qui explose ou le
# flagship historique qui écrase désormais des satellites insignifiants).
# 10.4.7 : recalibrés d'après la distribution RÉELLE observée sur une partie
# (ratios allant de 0.42 à 2.39 sur les 7 groupes de la base) -- les anciens
# seuils (0.4/2.5) étaient si serrés qu'AUCUN membre ne les franchissait
# jamais, rendant les sorties structurellement impossibles en pratique
# (cf. diagnostic ajouté dans evolve_groups() plus bas). Avec 0.55/1.8,
# seuls les quelques membres réellement les plus extrêmes de chaque saison
# deviennent éligibles (pas un raz-de-marée), et la fourchette peut être
# franchie par un membre qui décroche vraiment.
EXIT_WEAK_RATIO = 0.55
EXIT_DOMINANT_RATIO = 1.8

# Probabilités PAR CLUB ÉLIGIBLE ET PAR SAISON (même esprit que match.py::
# Club.rachat(), 1/175) -- l'éligibilité (petit + en difficulté financière,
# ou position extrême au sein du groupe) filtre déjà fortement le nombre de
# candidats réels, donc ces probabilités individuelles suffisent à rester
# rares à l'échelle d'une partie.
ENTRY_PROBABILITY = 1 / 50        # rejoint un groupe déjà existant
EXIT_PROBABILITY = 1 / 40         # quitte son groupe
NEW_GROUP_PROBABILITY = 1 / 400   # fusion de deux clubs indépendants -> groupe neuf

# Rachat (entrée dans un groupe existant OU fusion) : remise à flot
# financière jusqu'à cette fraction des fonds de départ théoriques du club
# à son niveau (cf. economy.initial_funds) -- même logique que le seuil de
# "difficulté financière" ci-dessous (_en_difficulte()), pour que le
# rachat règle exactement le problème qui l'a déclenché.
# 10.4.7 : relevé de 0.2 à 1.0. À 0.2, ce seuil de "difficulté" était
# EXACTEMENT égal à ANNUAL_REVENUE_RATIO (economy.py) : un club touchant
# automatiquement, chaque saison, un revenu égal au seuil lui-même repasse
# forcément au-dessus dès la 1ère ou 2e saison de la partie et n'y
# retombe plus jamais (vérifié en pratique : sur une partie réelle, 0 club
# en difficulté sur 500+ candidats, saison après saison). À 1.0, un club
# doit être réellement descendu SOUS ses fonds de départ théoriques
# (mauvaise gestion, grosses dépenses...) pour être éligible : rare, mais
# à nouveau atteignable.
RESCUE_TARGET_BALANCE_RATIO = 1.0

_STATIC_GROUPS = {}   # {nom_club: nom_groupe} -- lu en base, sert à SEEDER une partie neuve
_RANGS = {}            # {nom_club: rang de départ lu en base} -- idem, cf. initial_ranks()
_DISCOUNT = {}         # {nom_groupe: pourcentage de réduction (0-100)} -- reste figé

# ---------------------------------------------------------------------------
# Contexte courant (référence vers les registres de run_simulation.py,
# football_group_membership et football_group_ranks), réattaché à chaque
# saison via set_context(), exactement comme economy.py::_CTX pour les
# fonds des clubs.
# ---------------------------------------------------------------------------
_CTX = {"membership": None, "ranks": None, "marque_pending": None, "marque_groups": None, "season": None}


def set_context(membership, ranks, marque_pending=None, marque_groups=None, season_label=None):
    """À appeler une fois par saison (run_simulation.py) : `membership` est
    le dict réel {nom_club: nom_groupe} capturé/restauré par les
    checkpoints (football_group_membership), `ranks` le dict réel
    {nom_club: rang} (football_group_ranks), `marque_pending`/`marque_groups`
    les deux dicts réels de register_marque_buyout() (football_group_
    marque_pending/football_group_marque_groups), `season_label` le
    \"2026/2027\" affiché."""
    _CTX["membership"] = membership
    _CTX["ranks"] = ranks
    _CTX["marque_pending"] = marque_pending
    _CTX["marque_groups"] = marque_groups
    _CTX["season"] = season_label


def _membership_ctx():
    if _CTX["membership"] is None:
        # Aucune partie en cours (script isolé, tests...) : filet de
        # sécurité sur l'appartenance lue en base à l'import, jamais mise à
        # jour ensuite.
        _CTX["membership"] = dict(_STATIC_GROUPS)
    return _CTX["membership"]


def _ranks_ctx():
    if _CTX["ranks"] is None:
        _CTX["ranks"] = dict(_RANGS)
    return _CTX["ranks"]


def _marque_pending_ctx():
    if _CTX["marque_pending"] is None:
        _CTX["marque_pending"] = {}
    return _CTX["marque_pending"]


def _marque_groups_ctx():
    if _CTX["marque_groups"] is None:
        _CTX["marque_groups"] = {}
    return _CTX["marque_groups"]


def initial_groups():
    """Copie de l'appartenance aux groupes lue dans profootball.db à
    l'import de ce module -- à utiliser par run_simulation.py pour SEEDER
    football_group_membership au tout début d'une partie NEUVE (avant le
    premier set_context()/evolve_groups()). N'a aucun effet sur une partie
    déjà lancée : le dict checkpointé prime dès qu'il existe."""
    return dict(_STATIC_GROUPS)


def initial_ranks():
    """Copie des rangs lus dans profootball.db à l'import de ce module --
    même principe que initial_groups(), pour football_group_ranks."""
    return dict(_RANGS)


def _load():
    global _STATIC_GROUPS, _RANGS, _DISCOUNT
    _STATIC_GROUPS, _RANGS, _DISCOUNT = {}, {}, {}
    rows = []
    try:
        connexion = sqlite3.connect('profootball.db')
        cursor = connexion.cursor()
        for name, pct in cursor.execute("SELECT name, discount_pct FROM football_groups"):
            _DISCOUNT[name] = pct
        rows = cursor.execute(
            "SELECT name, groupe, groupe_rang FROM clubs WHERE groupe IS NOT NULL"
        ).fetchall()
    except sqlite3.OperationalError:
        # Base pas encore migrée (add_football_groups.py pas encore lancé) :
        # le système reste désactivé, aucun club n'est dans un groupe.
        rows = []
    for name, groupe, rang in rows:
        _STATIC_GROUPS[name] = groupe
        _RANGS[name] = rang if rang is not None else 999


_load()


def _reserve_root(club_name):
    """10.9.0 : équipe première de `club_name` si c'est une équipe B/C (chaîne
    A > B > C de reserve_teams), sinon `club_name` lui-même."""
    import reserve_teams
    return reserve_teams._root_of(club_name)


def _reserve_teams_of(club_name):
    """10.9.0 : équipes B/C/... d'un club (liste vide s'il n'en a pas)."""
    import reserve_teams
    return [n for n, _lettre in reserve_teams.family_of(club_name) if n != club_name]


def group_of(club_name):
    """Nom du groupe multi-clubs ACTUEL de `club_name`, ou None s'il n'en
    fait partie d'aucun (cf. evolve_groups(), peut changer en cours de
    partie).

    10.9.0 : une équipe B (ou C...) fait partie du groupe de son équipe
    première, sans être elle-même inscrite dans football_group_membership :
    elle entre, sort et change de groupe avec son équipe A, automatiquement.
    Elle n'a donc pas de rang propre et ne compte pas dans les entrées, sorties
    et sauvetages de evolve_groups()."""
    membership = _membership_ctx()
    groupe = membership.get(club_name)
    if groupe is not None:
        return groupe
    root = _reserve_root(club_name)
    if root != club_name:
        return membership.get(root)
    return None


def same_group(club_a, club_b):
    """True si `club_a` et `club_b` appartiennent au même groupe multi-clubs
    (jamais True si l'un des deux n'est dans aucun groupe)."""
    groupe = group_of(club_a)
    return groupe is not None and groupe == group_of(club_b)


def reserve_parent_in_group(club_name):
    """10.9.0 : si `club_name` est une équipe B/C qui appartient à un groupe
    PAR SON ÉQUIPE PREMIÈRE, renvoie le nom de cette équipe première ; sinon None."""
    if club_name in _membership_ctx():
        return None
    root = _reserve_root(club_name)
    return root if root != club_name and root in _membership_ctx() else None


def rank_of(club_name):
    """1 = flagship du groupe, 2/3/... = satellites dans l'ordre de la
    hiérarchie ACTUELLE (cf. recompute_ranks(), peut évoluer saison après
    saison). None si `club_name` n'est dans aucun groupe."""
    if group_of(club_name) is None:
        return None
    if club_name not in _membership_ctx():
        # 10.9.0 : équipe B/C -- pas de rang propre (cf. group_of()) ;
        # elle se classe juste derrière son équipe première.
        return _ranks_ctx().get(_reserve_root(club_name), 999)
    return _ranks_ctx().get(club_name, 999)


def is_flagship(club_name):
    # 10.9.0 : une équipe B n'est jamais le flagship, même si son équipe A l'est.
    return club_name in _membership_ctx() and rank_of(club_name) == 1


def flagship_of(club_name):
    """Nom du club flagship ACTUEL du groupe de `club_name` (peut être
    `club_name` lui-même s'il est déjà le flagship). None si aucun groupe."""
    membres = group_members(club_name, exclude_self=False)
    return membres[0] if membres else None


def _members_with_reserves(groupe):
    """10.9.0 : membres d'un groupe -- clubs inscrits PUIS leurs équipes
    B/C --, triés par rang ACTUEL de l'équipe première, chaque équipe B juste
    derrière son équipe A."""
    membership = _membership_ctx()
    membres = [nom for nom, g in membership.items() if g == groupe]
    membres.sort(key=lambda nom: _ranks_ctx().get(nom, 999))
    tries = []
    for nom in membres:
        tries.append(nom)
        tries.extend(n for n in _reserve_teams_of(nom) if n not in membership)
    return tries


def group_members(club_name, exclude_self=True):
    """Clubs du même groupe ACTUEL que `club_name`, triés par rang ACTUEL
    (flagship en tête -- cf. recompute_ranks()). Liste vide si `club_name`
    n'est dans aucun groupe."""
    groupe = group_of(club_name)
    if groupe is None:
        return []
    membres = _members_with_reserves(groupe)
    if exclude_self:
        return [m for m in membres if m != club_name]
    return membres


def satellites_of(flagship_name):
    """Clubs de rang > 1 du groupe, si `flagship_name` en est bien le
    flagship (liste vide sinon, ou si aucun groupe)."""
    if not is_flagship(flagship_name):
        return []
    membership = _membership_ctx()
    return [m for m in group_members(flagship_name) if m in membership]   # 10.9.0 : sans les équipes B


def all_groups():
    """Liste de tous les groupes multi-clubs ACTUELS (cf. evolve_groups(),
    peut évoluer saison après saison), sous forme de dicts :
      {"name": nom_groupe,
       "members": [clubs triés par rang ACTUEL, flagship en tête],
       "discount_pct": réduction appliquée aux transferts entre membres}
    Triée par nombre de membres décroissant puis nom de groupe. Un groupe
    qui n'a plus qu'un seul membre (les autres étant partis) reste inclus
    tant qu'il figure encore dans football_group_membership. Liste vide si
    le système est désactivé (base non migrée) ou si aucun groupe n'existe
    encore cette saison."""
    membership = _membership_ctx()
    par_groupe = {}
    for club, groupe in membership.items():
        par_groupe.setdefault(groupe, []).append(club)
    result = []
    for nom, membres in par_groupe.items():
        membres_tries = _members_with_reserves(nom)   # 10.9.0 : équipes B incluses
        result.append({
            "name": nom,
            "members": membres_tries,
            "discount_pct": _DISCOUNT.get(nom, DEFAULT_DISCOUNT_PCT),
        })
    result.sort(key=lambda g: (-len(g["members"]), g["name"]))
    return result


def discount_pct(club_a, club_b):
    """Pourcentage de réduction applicable à un transfert entre `club_a` et
    `club_b` : 0 s'ils ne sont pas dans le même groupe. Un groupe créé en
    cours de partie (cf. evolve_groups(), absent de la base) utilise la
    réduction par défaut."""
    if not same_group(club_a, club_b):
        return 0.0
    return _DISCOUNT.get(group_of(club_a), DEFAULT_DISCOUNT_PCT)


def recompute_ranks(club_list, season_label=None):
    """10.4.4 "Classement des Groupes" : à appeler UNE FOIS par saison
    (intersaison, run_simulation.py), après set_context() ET après
    evolve_groups() -- recalcule, au sein de CHAQUE groupe multi-clubs
    ACTUEL, le rang de ses membres d'après leur niveau sportif ACTUEL
    (club.atq + club.defense sur `club_list`, la liste de la saison qui
    vient de s'achever) : le membre le plus fort devient (ou reste) rang 1
    -- le flagship peut donc changer de club si un satellite dépasse le
    flagship historique.

    Un club du groupe absent de `club_list` (nom introuvable -- club
    disparu/renommé, ou checkpoint partiel) garde sa position relative
    précédente et est classé après tous les membres retrouvés cette saison,
    faute de niveau à comparer.

    Renvoie la liste des changements de flagship de la saison, sous la
    forme [(nom_du_groupe, ancien_flagship, nouveau_flagship), ...] -- vide
    si aucun groupe n'a changé de flagship -- pour que run_simulation.py
    puisse les journaliser/afficher si besoin."""
    ranks = _ranks_ctx()
    membership = _membership_ctx()
    niveau_par_nom = {c.nom: (c.atq + c.defense) for c in club_list}
    groupes_membres = {}
    for nom, groupe in membership.items():
        groupes_membres.setdefault(groupe, []).append(nom)
    changements = []
    for groupe, membres in groupes_membres.items():
        if len(membres) < 2:
            continue
        ancien_flagship = min(membres, key=lambda m: ranks.get(m, 999))
        connus = [m for m in membres if m in niveau_par_nom]
        inconnus = [m for m in membres if m not in niveau_par_nom]
        connus.sort(key=lambda m: -niveau_par_nom[m])
        inconnus.sort(key=lambda m: ranks.get(m, 999))
        for rang, nom in enumerate(connus + inconnus, start=1):
            ranks[nom] = rang
        nouveau_flagship = (connus + inconnus)[0]
        if nouveau_flagship != ancien_flagship:
            changements.append((groupe, ancien_flagship, nouveau_flagship))
    return changements


def _en_difficulte(name, niveau):
    """True si `name` est en difficulté financière : solde inférieur à
    RESCUE_TARGET_BALANCE_RATIO des fonds de départ théoriques de son
    niveau (cf. economy.initial_funds) -- couvre aussi bien un solde
    négatif qu'un simple sous-financement chronique."""
    seuil = economy.initial_funds(niveau) * RESCUE_TARGET_BALANCE_RATIO
    return economy.get_balance(name) < seuil


def _rescue(name, niveau, label):
    """Rachat/sauvetage d'un club en difficulté (entrée dans un groupe ou
    fusion, cf. evolve_groups()) : remise à flot financière jusqu'à
    RESCUE_TARGET_BALANCE_RATIO des fonds de départ théoriques de son
    niveau -- règle exactement le problème détecté par _en_difficulte(),
    aucun effet si le club n'était finalement plus sous ce seuil."""
    economy.ensure_club(name, niveau)
    seuil = economy.initial_funds(niveau) * RESCUE_TARGET_BALANCE_RATIO
    solde = economy.get_balance(name)
    if solde < seuil:
        economy.credit(name, round(seuil - solde, 2), label)


def _unique_group_name(base_name, membership):
    """Nom de groupe distinct de tous les groupes déjà connus (ceux de la
    base + ceux créés en cours de partie), sur le modèle 'X Group',
    'X Group (2)'..."""
    existants = set(membership.values()) | set(_DISCOUNT.keys())
    nom = f"{base_name} Group"
    if nom not in existants:
        return nom
    i = 2
    while f"{nom} ({i})" in existants:
        i += 1
    return f"{nom} ({i})"


def register_marque_buyout(club_name, marque_name):
    """10.4.6 "Groupes de Marque" : à appeler par match.py::Club.rachat() à
    CHAQUE rachat par une marque/sponsor (indépendamment de evolve_groups(),
    appelé lui à l'intersaison) -- si cette même marque a déjà racheté un
    autre club encore libre de tout groupe, les deux sont réunis dans un
    nouveau groupe multi-clubs au nom de la marque (le premier racheté en
    flagship, cf. _unique_group_name()). Si la marque possède déjà un tel
    groupe (racheté un troisième club, un quatrième...), `club_name` le
    rejoint directement comme nouveau satellite.

    Ne fait rien (renvoie None) si `club_name` appartient déjà à un groupe
    -- un rachat par une marque ne déplace jamais un club hors d'un groupe
    existant. Renvoie le nom du groupe (nouveau ou déjà existant) sinon."""
    if group_of(club_name) is not None:
        return None
    membership = _membership_ctx()
    ranks = _ranks_ctx()
    marque_groups = _marque_groups_ctx()
    marque_pending = _marque_pending_ctx()

    groupe = marque_groups.get(marque_name)
    if groupe is not None:
        membres_groupe = [m for m, g in membership.items() if g == groupe]
        rang_max = max((ranks.get(m, 0) for m in membres_groupe), default=0)
        membership[club_name] = groupe
        ranks[club_name] = rang_max + 1
        print(f"{club_name} rejoint le groupe {groupe} (un autre club racheté par {marque_name}).")
        return groupe

    premier = marque_pending.get(marque_name)
    if premier is not None and premier != club_name and group_of(premier) is None:
        groupe = _unique_group_name(marque_name, membership)
        membership[premier] = groupe
        membership[club_name] = groupe
        ranks[premier] = 1
        ranks[club_name] = 2
        marque_groups[marque_name] = groupe
        marque_pending.pop(marque_name, None)
        print(f"{premier} et {club_name}, tous deux rachetés par {marque_name} : naissance du groupe {groupe}.")
        return groupe

    # Premier club racheté par cette marque (ou l'ancien candidat en
    # attente a depuis rejoint un autre groupe entre-temps) : on retient
    # `club_name` comme flagship en attente pour le prochain rachat de la
    # même marque.
    marque_pending[marque_name] = club_name
    return None


def evolve_groups(club_list, season_label=None):
    """10.4.5 "Mouvements de Groupes" : à appeler UNE FOIS par saison
    (intersaison, run_simulation.py), APRÈS set_context() et AVANT
    recompute_ranks() -- fait bouger l'APPARTENANCE aux groupes multi-clubs
    (contrairement au rang, qui bouge lui à l'intérieur d'un groupe fixe,
    cf. recompute_ranks()) :

      - SORTIE : un membre devenu extrême par rapport au reste de son
        groupe (trop faible -> plus stratégique, ou trop dominant -> a
        outgrown la structure, cf. EXIT_WEAK_RATIO/EXIT_DOMINANT_RATIO) peut
        quitter son groupe. Si le groupe tombe alors à moins de 2 membres,
        il est intégralement dissous (plus de groupe multi-clubs à un seul
        membre).
      - ENTRÉE : un petit club en difficulté financière (hors de tout
        groupe) peut être racheté par un groupe multi-clubs déjà existant,
        comme nouveau satellite (dernier rang), avec un sauvetage financier
        (cf. _rescue()).
      - FUSION : à défaut, ce même petit club en difficulté peut être
        racheté par un grand club lui aussi indépendant, formant alors un
        TOUT NOUVEAU groupe à deux (le grand club en flagship).

    Renvoie les mouvements de la saison, sous la forme de dicts
    {\"type\": \"sortie\"/\"entree\"/\"fusion\", \"club\": ..., \"groupe\": ...,
    \"dissous\": bool}, pour que run_simulation.py puisse les journaliser/
    afficher si besoin."""
    membership = _membership_ctx()
    ranks = _ranks_ctx()
    niveau_par_nom = {c.nom: (c.atq + c.defense) for c in club_list}
    mouvements = []

    groupes_membres = {}
    for nom, groupe in membership.items():
        groupes_membres.setdefault(groupe, []).append(nom)

    # --- Diagnostic (10.4.7) : recense les candidats ÉLIGIBLES à chaque
    # type de mouvement AVANT tout tirage au sort (donc sans consommer le
    # random() ni changer quoi que ce soit au déroulement de la saison) --
    # sert uniquement à distinguer, quand rien ne bouge sur plusieurs
    # saisons, "personne n'était éligible" (seuils/économie à revoir) de
    # "c'était éligible mais le dé n'est pas tombé du bon côté" (fréquences
    # volontairement rares, cf. ENTRY_PROBABILITY/EXIT_PROBABILITY/
    # NEW_GROUP_PROBABILITY plus haut). Imprimé en fin de fonction, une fois
    # les mouvements réels connus.
    _diag_exit_candidates = []
    for _groupe, _membres in groupes_membres.items():
        if len(_membres) < 2:
            continue
        for _nom in _membres:
            if _nom not in niveau_par_nom:
                continue
            _autres = [m for m in _membres if m != _nom and m in niveau_par_nom]
            if not _autres:
                continue
            _moyenne_autres = sum(niveau_par_nom[m] for m in _autres) / len(_autres)
            if _moyenne_autres <= 0:
                continue
            _ratio = niveau_par_nom[_nom] / _moyenne_autres
            if _ratio < EXIT_WEAK_RATIO or _ratio > EXIT_DOMINANT_RATIO:
                _diag_exit_candidates.append((_nom, _groupe, round(_ratio, 2)))
    _diag_hors_groupe = [c.nom for c in club_list if c.nom not in membership and _reserve_root(c.nom) == c.nom]   # 10.9.0 : les équipes B suivent leur équipe A, elles ne changent jamais de groupe seules
    _diag_petits = [n for n in _diag_hors_groupe if niveau_par_nom.get(n, 0) <= SMALL_CLUB_NIVEAU_MAX]
    _diag_en_difficulte = [
        (n, round(economy.get_balance(n), 2),
         round(economy.initial_funds(niveau_par_nom.get(n, 0)) * RESCUE_TARGET_BALANCE_RATIO, 2))
        for n in _diag_petits if _en_difficulte(n, niveau_par_nom.get(n, 0))
    ]
    _diag_grands = [n for n in _diag_hors_groupe if niveau_par_nom.get(n, 0) >= BIG_CLUB_NIVEAU_MIN]

    # --- SORTIES -------------------------------------------------------
    for groupe, membres in groupes_membres.items():
        if len(membres) < 2:
            continue
        for nom in list(membres):
            if nom not in niveau_par_nom:
                continue
            autres = [m for m in membres if m != nom and m in niveau_par_nom]
            if not autres:
                continue
            moyenne_autres = sum(niveau_par_nom[m] for m in autres) / len(autres)
            if moyenne_autres <= 0:
                continue
            ratio = niveau_par_nom[nom] / moyenne_autres
            extreme = ratio < EXIT_WEAK_RATIO or ratio > EXIT_DOMINANT_RATIO
            if not (extreme and random() < EXIT_PROBABILITY):
                continue
            membership.pop(nom, None)
            ranks.pop(nom, None)
            membres.remove(nom)
            restants = list(membres)
            dissous = len(restants) < 2
            if dissous:
                for m in restants:
                    membership.pop(m, None)
                    ranks.pop(m, None)
                membres.clear()
            print(f"{nom} quitte le groupe {groupe}" + (" (le groupe est dissous)" if dissous else "") + ".")
            mouvements.append({"type": "sortie", "club": nom, "groupe": groupe, "dissous": dissous})
            if dissous:
                break

    # --- ENTRÉES & FUSIONS ---------------------------------------------
    groupes_existants = sorted(set(membership.values()))
    hors_groupe = [c.nom for c in club_list if c.nom not in membership and _reserve_root(c.nom) == c.nom]   # 10.9.0 : idem
    grands_clubs = [n for n in hors_groupe if niveau_par_nom.get(n, 0) >= BIG_CLUB_NIVEAU_MIN]
    for nom in hors_groupe:
        niveau = niveau_par_nom.get(nom)
        if niveau is None or niveau > SMALL_CLUB_NIVEAU_MAX:
            continue
        if not _en_difficulte(nom, niveau):
            continue
        if groupes_existants and random() < ENTRY_PROBABILITY:
            groupe = choice(groupes_existants)
            membres_groupe = [m for m, g in membership.items() if g == groupe]
            rang_max = max((ranks.get(m, 0) for m in membres_groupe), default=0)
            membership[nom] = groupe
            ranks[nom] = rang_max + 1
            _rescue(nom, niveau, f"Rachat par le groupe {groupe}")
            print(f"{nom} rejoint le groupe {groupe} comme nouveau satellite.")
            mouvements.append({"type": "entree", "club": nom, "groupe": groupe, "dissous": False})
            continue
        candidats_acquereurs = [g for g in grands_clubs if g != nom]
        if candidats_acquereurs and random() < NEW_GROUP_PROBABILITY:
            acquereur = choice(candidats_acquereurs)
            groupe = _unique_group_name(acquereur, membership)
            membership[acquereur] = groupe
            membership[nom] = groupe
            ranks[acquereur] = 1
            ranks[nom] = 2
            _rescue(nom, niveau, f"Rachat par {acquereur} (création du groupe {groupe})")
            grands_clubs.remove(acquereur)
            groupes_existants.append(groupe)
            print(f"{acquereur} rachète {nom} : naissance du groupe {groupe}.")
            mouvements.append({"type": "fusion", "club": nom, "groupe": groupe, "dissous": False})

    # --- Diagnostic (10.4.7), suite : résumé imprimé quel que soit le
    # nombre de mouvements réels ci-dessus (y compris zéro) -- cf. le
    # recensement fait en tout début de fonction.
    _saison_txt = f" {season_label}" if season_label else ""
    print(
        f"[Groupes{_saison_txt}] {len(_diag_exit_candidates)} membre(s) en position extrême "
        f"(sortie possible) ; {len(_diag_petits)} petit(s) club(s) hors groupe, dont "
        f"{len(_diag_en_difficulte)} en difficulté financière (seul cas éligible à une "
        f"entrée/fusion) ; {len(_diag_grands)} grand(s) club(s) indépendant(s) disponible(s) "
        f"comme acquéreur potentiel. Mouvements réels cette saison : {len(mouvements)}."
    )
    if _diag_exit_candidates:
        print(
            "  Candidats sortie (ratio niveau/moyenne du groupe, hors seuils "
            f"{EXIT_WEAK_RATIO}-{EXIT_DOMINANT_RATIO}) : " +
            ", ".join(f"{n} [{g}] ratio={r}" for n, g, r in _diag_exit_candidates)
        )
    if _diag_en_difficulte:
        print(
            "  Candidats entrée/fusion (solde actuel vs seuil de difficulté) : " +
            ", ".join(f"{n} (solde={s} / seuil={t})" for n, s, t in _diag_en_difficulte)
        )

    return mouvements


def transfer_price(buyer_name, seller_name, base_value):
    """Prix effectivement facturé pour un transfert `seller_name` ->
    `buyer_name` d'un joueur dont la valeur marchande de base est
    `base_value` -- réduit du pourcentage du groupe si les deux clubs en
    partagent un, inchangé sinon."""
    pct = discount_pct(buyer_name, seller_name)
    if not pct:
        return base_value
    return round(base_value * (1 - pct / 100), 2)
