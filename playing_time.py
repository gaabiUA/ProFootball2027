# -*- coding: utf-8 -*-
"""
playing_time.py — Système de STATUTS et de TEMPS DE JEU (club + sélection).

Avant : tout joueur suivi jouait 100 % des matchs de son club (et, s'il était
sélectionné, 100 % de ceux de sa nation), seule une blessure l'en privait.

Maintenant : chaque joueur a un STATUT par équipe, recalculé à chaque
intersaison :

    4 = Titulaire indiscutable (~50 matchs ou plus sur la saison, toutes
        compétitions confondues, sauf blessure)
    3 = Titulaire                (~40-50 matchs)
    2 = Remplaçant                (~20-40 matchs)
    1 = Rotation                  (~5-20 matchs)
    0 = Réserve                   (~0-5 matchs)

Ces repères de nombre de matchs sont des CIBLES MOYENNES pour un effectif
jouant une saison complète bien remplie (championnat + coupe(s) + coupe
d'Europe) ; comme la répartition reste aléatoire (cf. simulate_appearances)
et que `n_matches` varie d'un club à l'autre, les statuts visent en réalité
une PART du nombre de matchs de la saison du club (cf. STATUS_WEIGHT) : ils
se traduisent donc automatiquement en davantage ou moins de matchs pour un
club qui joue plus ou moins de compétitions.

Le statut détermine (1) quels matchs le joueur dispute réellement, (2) donc
qui peut marquer / délivrer une passe sur chaque match, (3) ses stats de
comptage (clean sheets, passes clés, cartons) et (4) son éligibilité aux
trophées individuels (minimum de temps de jeu).

Ce module est VOLONTAIREMENT AUTONOME (aucun import de match/players, du
duck-typing sur Player/Coach) pour éviter tout import circulaire et rester
testable seul, comme captaincy.py.

Vue d'ensemble
--------------
1. selection_score()     score composite d'un joueur aux yeux de son coach :
                         note + valeur + âge/potentiel + préférence du coach
                         + continuité (statut de l'an passé) + petit bruit.
2. assign_*_statuses()   classe les joueurs POSTE PAR POSTE dans leur équipe.
                         Le nombre de places (POST_SLOTS) et le nombre de
                         concurrents au poste décident du statut visé :
                         seul à son poste -> indiscutable d'office ; 5
                         concurrents -> il faut s'imposer. Puis la règle
                         "un seul palier par saison" borne le changement.
3. simulate_appearances() distribue, PAR POSTE puis pour les rentrées,
                         des TOTAUX DE SAISON (pas un tirage match par
                         match) : pour chaque poste de la tactique,
                         slots × n_matches titularisations sont réparties
                         entre les joueurs du poste (pondéré statut +
                         score) ; puis un total de rentrées club (hors
                         gardien) est réparti en 2 étages -- par poste (au
                         prorata des slots), puis par joueur au sein du
                         poste (pondéré statut) -- en respectant pour
                         chaque joueur un plafond d'apparitions totales
                         (titularisations + rentrées) fixé par sa
                         disponibilité (blessure). Sert de base à la
                         répartition des buts/passes (players.py).
"""

from math import exp, ceil
# v11.3.2 : + sample, shuffle, choice (compositions match par match)
from random import uniform, gauss, choices, sample, shuffle, choice, random, randint, randrange   # v13.5.0 : + random ; v13.5.7 : + randint ; v13.7.1 : + randrange
import formateur   # v12.4.0 : coach Formateur (profil jeunes)
import calendar_load   # v13.5.8 : charge calendaire (congestion) -> rotation
import national_post   # v12.1.0 : poste / note de SÉLECTION (poste temporaire + malus de note), cf. national_post.py

# Interrupteur global : False = ancien comportement (tout le monde joue tout).
ENABLED = True

# ---------------------------------------------------------------------------
# Statuts
# ---------------------------------------------------------------------------
INDISCUTABLE, TITULAIRE, REMPLACANT, ROTATION, RESERVE = 4, 3, 2, 1, 0
STATUS_LABELS = {
    INDISCUTABLE: "Titulaire indiscutable",
    TITULAIRE: "Titulaire",
    REMPLACANT: "Remplaçant",
    ROTATION: "Rotation",
    RESERVE: "Réserve",
}
_INACTIVE_CLUBS = ("Suspendu", "Libre", "Retraite")


def status_label(status):
    """Libellé lisible d'un statut (None -> tiret, pour l'affichage)."""
    return STATUS_LABELS.get(status, "—")


def status_priority_key(status_attr="club_status"):
    """Fabrique une clé de tri pour départager, POSTE PAR POSTE, quel joueur
    occupe une place de titulaire dans le "onze type" affiché sur une fiche
    club/nation (cf. report_generator._tactic_block_html, table.build_lineup) :
    priorité au STATUT (indiscutable > titulaire > remplaçant > rotation >
    réserve, un statut inconnu passant en dernier), puis à la note, puis à la valeur
    marchande pour départager d'éventuels joueurs à égalité de statut (ex.
    plusieurs "M" dans un même effectif). `status_attr` : "club_status"
    (défaut) pour un club, "nat_status" pour une sélection nationale."""
    def _key(p):
        status = getattr(p, status_attr, None)
        if status is None:
            status = -1
        return (-status, -(getattr(p, "note", 0) or 0), -(getattr(p, "valeur", 0) or 0))
    return _key


# ---------------------------------------------------------------------------
# Réglages (tout ce qui se calibre est ici)
# ---------------------------------------------------------------------------

# Nombre de places de titulaire par poste dans le onze type (4-3-3, 11 joueurs).
# C'est ce qui donne son sens à "combien de joueurs au poste" : avec 1 place,
# un 2e joueur est déjà un concurrent ; avec 2 places (DC), il en faut 3.
POST_SLOTS = {"G": 1, "DD": 1, "DC": 2, "DG": 1, "MD": 1, "M": 1,
              "MO": 1, "AD": 1, "AG": 1, "BU": 1}

# --- Score de sélection (échelle ~0-100) ---
W_NOTE = 0.45            # note de la saison précédente (avant amputation blessure)
W_VALEUR = 0.55          # niveau lissé issu de la valeur marchande (stable)
YOUTH_BONUS_PER_YEAR = 0.9   # bonus "potentiel" par année sous 23 ans...
YOUTH_BONUS_CAP = 6.0        # ...plafonné (multiplié ensuite par le goût du coach)
# v13.6.3 : CONFIANCE ENVERS LES 16-17 ANS -- une bonne note ne suffit pas : tant que des joueurs confirmés sont devant eux, la plupart
# des coachs ne leur font pas confiance (le bonus « jeune » est réduit, et le joueur est placé derrière les confirmés proches de son niveau).
YOUNG_TRUST_MAX_AGE = 17         # v13.6.3 : âge maximal concerné (16 et 17 ans)
YOUNG_TRUST_BONUS_FACTOR = 0.35  # v13.6.3 : le bonus « jeune » d'un 16-17 ans est multiplié par ce facteur (au lieu de x1)
YOUNG_CONFIRMED_MIN_AGE = 21     # v13.6.3 : âge à partir duquel un joueur est « confirmé » aux yeux du coach
YOUNG_CONFIRMED_MARGIN = 8.0     # v13.6.3 : un confirmé à moins de ce score (coach neutre) sous le jeune lui reste préféré
YOUNG_CONFIRMED_MARGIN_MIN = 2.0 # v13.6.3 : marge plancher (coach très tourné vers les jeunes, ex. Formateur)
AGE_DECLINE_START = {"G": 35}    # âge où commence le malus (défaut : 31)
AGE_DECLINE_DEFAULT = 31
AGE_DECLINE_PER_YEAR = 1.0
# Bonus de continuité selon le statut de l'an passé (dans le MÊME club),
# multiplié par (0.5 + stabilité du coach) : un coach conservateur reconduit
# davantage son onze, un coach "turnover" beaucoup moins. Le résultat est
# ensuite BORNÉ (CONTINUITY_BONUS_CAP) : sans plafond, un titulaire en place
# regagne du bonus chaque saison pendant que ses concurrents en reperdent,
# et l'écart de score entre les deux se creuse tout seul saison après
# saison ("effet boule de neige") au lieu de refléter une vraie évolution de
# niveau — au bout de quelques saisons, un effectif dense (ex. un très gros
# club) finit polarisé en seulement Indiscutable / Réserve, plus aucun
# Titulaire/Rotation entre les deux, même avec des joueurs de bon niveau.
CONTINUITY_BONUS = {INDISCUTABLE: 6.0, TITULAIRE: 3.0, REMPLACANT: 1.5, ROTATION: 0.0, RESERVE: -1.5}
CONTINUITY_BONUS_CAP = 6.0
NOISE_BASE, NOISE_BAD_COACH = 0.8, 2.5   # bruit de perception : un mauvais coach se trompe plus

# --- Passage du rang au statut visé ---
INDISCUTABLE_GAP = 12.0      # un partant est "indiscutable" s'il devance le 1er non-partant d'au moins ça
REMPLACANT_MAX_DISTANCE = 20.0  # un non-partant est "remplaçant" (sinon rotation/réserve) s'il est à moins de ça du dernier titulaire
ROTATION_MAX_DISTANCE = 15.0    # un non-remplaçant est "rotation" (sinon réserve) s'il est à moins de ça du dernier remplaçant
# Nombre de places "remplaçant"/"rotation" derrière les titulaires, PAR POSTE.
# Une entrée explicite ici (ex. {"BU": 3}) force cette valeur ; sinon (cas par
# défaut) elle est calculée dynamiquement par _tier_depth() à partir du nombre
# de concurrents réellement en concurrence à ce poste (cf. sa docstring) :
# avec un défaut fixe trop petit, seul le 1er/2e non-titulaire pourrait
# espérer un statut intermédiaire ; le 4e, 5e choix d'un poste aussi disputé
# qu'un poste du PSG tomberait d'office en Réserve, quel que soit son niveau
# réel.
REMPLACANT_DEPTH = {}
REMPLACANT_DEPTH_FRACTION = 0.6   # part des non-titulaires du poste éligible à "Remplaçant" (calcul dynamique)
REMPLACANT_DEPTH_MAX = 5          # plafond du nombre de places "Remplaçant" par poste, même sur un effectif très dense
ROTATION_DEPTH = {}
ROTATION_DEPTH_FRACTION = 0.5     # part des non-remplaçants du poste éligible à "Rotation" (calcul dynamique)
ROTATION_DEPTH_MAX = 4            # plafond du nombre de places "Rotation" par poste, même sur un effectif très dense
MAX_STEP_PER_SEASON = 1       # ← la règle demandée : un seul palier par saison
FREEZE_INJURY_MONTHS = 6      # blessé de longue durée en début de saison : statut gelé, ne bloque personne

# --- Distribution des matchs (par poste, en totaux de saison) ---
# Poids de chaque statut dans la répartition des titularisations d'un poste
# (slots × n_matches unités à distribuer entre les joueurs du poste, cf.
# _allocate_capped). Ce qui compte, c'est le RAPPORT entre concurrents : un
# indiscutable face à une doublure "rotation" rafle la quasi-totalité des
# titularisations, deux titulaires au coude-à-coude se les partagent ~50/50,
# etc. Ces poids sont calibrés pour que, sur une saison bien remplie (toutes
# compétitions), la PART de matchs joués par statut vise environ :
# indiscutable ~95 %, titulaire ~75-90 %, remplaçant ~40-70 %,
# rotation ~10-35 %, réserve ~0-10 % (cf. STATUS_MATCH_TARGETS ci-dessous,
# qui documente ces cibles en nombre de matchs pour une saison de référence
# de 52 matchs).
STATUS_WEIGHT = {INDISCUTABLE: 55.0, TITULAIRE: 12.0, REMPLACANT: 3.4, ROTATION: 0.9, RESERVE: 0.18}
# Repères (informatifs) en nombre de matchs sur une saison de référence de 52
# matchs (championnat + coupe(s) + Europe pour un club engagé partout) : sert
# de documentation/QA (cf. tests) pour STATUS_WEIGHT & consorts, pas de valeur
# utilisée en calcul (le système reste aléatoire et proportionnel à
# `n_matches`, cf. simulate_appearances).
STATUS_MATCH_TARGETS = {INDISCUTABLE: (50, None), TITULAIRE: (40, 50),
                         REMPLACANT: (20, 40), ROTATION: (5, 20), RESERVE: (0, 5)}
# Écart de score de sélection par rapport au meilleur du poste qui divise le poids
# par e (plus petit = le score départage davantage deux joueurs de même statut).
SCORE_TEMPERATURE = 15.0
# Trait "rotation" du coach : exposant appliqué aux poids = 1 + (0.5 - rotation) * ce
# réglage, soit 1.25 (coach au onze fixe : écart entre statuts accentué) à 0.75
# (coach qui fait tourner : écart aplati).
ROTATION_EXPONENT_SPAN = 0.5

# --- Rentrées (hors gardien) ---
# Total CLUB de rentrées de la saison, cumulé sur TOUS les matchs et TOUTE
# l'équipe : n_matches × ENTREE_POOL_PER_MATCH, où ENTREE_POOL_PER_MATCH = le
# nombre de remplacements autorisés par match (ex. 5). Pas de division ici :
# un match donne bien ENTREE_POOL_PER_MATCH rentrées cumulées pour l'ÉQUIPE
# entière (pas par poste ni par joueur) ; c'est la répartition en 2 étages
# ci-dessous qui ventile ensuite ce total jusqu'au joueur.
# --- v13.7.5 : FATIGUE / REPOS DES TITULAIRES ---
# Avant : un titulaire « indiscutable » (poids 55 contre ~1 pour une doublure) raflait ~95 % des titularisations quelle que soit la longueur de la saison : 36 % des
# titulaires jouaient TOUS les matchs (ou tous sauf un) même sur 34-39 matchs, et dans les clubs qui enchaînent 60 matchs et plus (championnat + coupes + Europe),
# des groupes entiers jouaient 60 à 66 matchs (jusqu'à 55 joueurs du top 5 à 55 matchs ou plus par saison). Dans la réalité personne ne joue 62 matchs : on économise
# ses cadres.
# Désormais chaque joueur d'un CLUB a un PLAFOND PERSONNEL de matchs sur la saison (titularisations + rentrées) :
#     plafond = min(n_matches, round(fatigue_cap(n_matches) x u))      avec u tiré dans REST_SHARE_RANGE (ce joueur-ci encaisse plus ou moins bien la charge)
#     fatigue_cap(n) = n jusqu'à FATIGUE_FREE_MATCHES matchs, puis FATIGUE_FREE_MATCHES + (n - FATIGUE_FREE_MATCHES) x FATIGUE_SLOPE
# Quand un cadre atteint son plafond, ses titularisations restantes vont à ses doublures (le tirage plafonné de _allocate_capped s'en charge déjà : c'est ainsi que
# le groupe « tourne »). Les sélections (portée « nat ») ne sont pas concernées : leurs saisons sont courtes (tournois sans repos).
FATIGUE_FREE_MATCHES = 34      # v13.7.5 : jusqu'à ce nombre de matchs, pas de réduction collective (championnat de 34 matchs seul)
FATIGUE_SLOPE = 0.80           # v13.7.5 : au-delà, chaque match supplémentaire n'ajoute que cette part de match au plafond (38 matchs : 37,2 ; 45 : 42,8 ; 60 : 54,8 ; 66 : 59,6)
REST_SHARE_RANGE = (0.90, 1.01)  # v13.7.5 : facteur u personnel du plafond (le haut de la fourchette = les quelques infatigables : jusqu'à tous les matchs ou presque d'une saison courte)
FATIGUE_HARD_MAX = 60           # v13.7.6 : plafond absolu de matchs de CLUB sur une saison, même pour un club qui en joue 70 (deux saisons record seulement dans la réalité)


# v13.7.6 : CHARGE TOTALE CLUB + SÉLECTION. Le plafond ci-dessus ne portait que sur le club : un joueur à 54 matchs en club y ajoutait 22 à 29 matchs de sélection
# (Japon, Iran, Corée... : qualifications + Coupe d'Asie) et finissait à 70-80 matchs. Les sélections sont simulées APRÈS tous les clubs (le total de matchs de club
# de chaque joueur, `_apps_club`, est donc connu) : un joueur de sélection a un plafond TOTAL personnel (TOTAL_LOAD_CAP x facteur tiré dans TOTAL_LOAD_RANGE) ; ses matchs de
# sélection sont plafonnés à ce qui reste après ses matchs de club, sans jamais descendre sous NAT_MIN_SHARE de la saison de sa sélection (on ne le met pas hors de
# l'équipe : il fait l'impasse sur une partie des matchs, comme les cadres qui saltent des qualifications ou des amicaux).
TOTAL_LOAD_CAP = 58            # v13.7.6 : matchs de la saison (club + sélection) qu'un cadre supporte en moyenne
TOTAL_LOAD_RANGE = (0.92, 1.05)  # v13.7.6 : facteur personnel du plafond total (53 à 61 matchs)
NAT_MIN_SHARE = 0.4            # v13.7.6 : part minimale des matchs de sa sélection qu'un joueur peut jouer, quelle que soit sa charge en club


# --- v13.7.8 : ROTATION PAR PÉRIODE (cf. calendar_load.pressure) ---
# Pendant une période chargée (matchs tous les 3-4 jours, barrages européens), les CADRES (titulaires d'au moins CADRE_START_SHARE des matchs de la saison) ont une
# probabilité de commencer le match réduite jusqu'à PERIOD_ROTATION_STRENGTH (à pression 1), et les doublures une probabilité accrue de PERIOD_BENCH_BOOST. Les totaux de la
# saison ne changent pas (quotas de titularisations) : le repos des cadres est simplement concentré sur ces périodes, au lieu d'être réparti au hasard sur toute la saison.
# L'effet est modulé par le trait « rotation » du coach (0,6 + 0,8 x rotation : un coach conservateur tourne moins, un adepte de la rotation davantage).
CADRE_START_SHARE = 0.55
PERIOD_ROTATION_STRENGTH = 0.95
PERIOD_BENCH_BOOST = 3.0


def fatigue_cap(n_matches):
    """v13.7.5 : nombre de matchs qu'un cadre peut raisonnablement jouer sur une saison de `n_matches` matchs (avant facteur personnel)."""
    if n_matches <= FATIGUE_FREE_MATCHES:
        return float(n_matches)
    return FATIGUE_FREE_MATCHES + (n_matches - FATIGUE_FREE_MATCHES) * FATIGUE_SLOPE


# v13.7.1 : 4,0 remplacements par match et par équipe en moyenne (5,0 avant : chaque match en comptait exactement 5, contre environ 4 dans le football réel,
#           où l'on n'utilise pas toujours les 5 changements autorisés)
ENTREE_POOL_PER_MATCH = 4.0
# v13.7.1 : répartition d'un match à l'autre du nombre de remplacements (hors gardien) : {nombre: poids}. Moyenne = 4,0 (cf. ENTREE_POOL_PER_MATCH) ; le total de la
#           saison reste celui du pool, seule sa répartition entre les matchs varie (cf. _subs_per_match).
SUBS_PER_MATCH_WEIGHTS = {2: 0.05, 3: 0.25, 4: 0.35, 5: 0.35}
# Étage 1 (répartition PAR POSTE, cf. simulate_appearances) : le total club
# est distribué entre les postes de champ au prorata de leur nombre de
# slots dans la tactique (_slots_for) — un poste à 2 places (ex. DC) "consomme"
# mécaniquement plus de rotations qu'un poste à 1 place — via le même tirage à
# plafond que les titularisations (_allocate_capped), le plafond d'un poste
# étant la capacité restante cumulée de ses joueurs (après leurs
# titularisations). Ainsi chaque poste reçoit un vrai sous-total dédié au lieu
# de se disputer un pool commun à tout l'effectif.
# Étage 2 (répartition PAR JOUEUR, au sein du poste) : le sous-total du poste
# est ensuite distribué entre SES seuls joueurs, pondéré par ENTREE_WEIGHT
# selon leur statut (un remplaçant/une rotation entre plus souvent en jeu
# qu'un indiscutable, qui termine presque toujours ses matchs, ou qu'une
# réserve, qui n'est presque jamais dans le groupe), avec le même mécanisme à
# plafond (_allocate_capped) que pour les titularisations.
ENTREE_WEIGHT = {INDISCUTABLE: 0.20, TITULAIRE: 0.30, REMPLACANT: 0.35, ROTATION: 0.28, RESERVE: 0.08}
SUB_MINUTES_FACTOR = 1.0      # 10.2.1 : une entrée en jeu compte désormais pour un match plein (100 %),
                               # à égalité avec une titularisation (buts, passes, stats, "Matchs joués").

# Un joueur sous ce ratio (minutes-équivalent / matchs du club) n'est pas
# éligible aux trophées individuels (cf. players.py::_regen_safe).
AWARD_MIN_MINUTES_SHARE = 0.40

# Journal des changements de statut de la dernière intersaison (pour le
# rapport HTML, même principe que coaches.TITLE_LOG). Vidé à chaque appel de
# assign_club_statuses().
STATUS_MOVES_LOG = []


# ---------------------------------------------------------------------------
# Profil de coach (préférence coach)
# ---------------------------------------------------------------------------
_DEFAULT_PROFILE = {"youth": 0.0, "stability": 0.5, "rotation": 0.5, "note": 50}


def coach_profile(coach):
    """Style de jeu d'un coach, créé à la volée (et mémorisé sur l'objet, donc
    persisté par les checkpoints pickle) s'il n'existe pas encore :

      youth      -1 = fait confiance à l'expérience ... +1 = lance les jeunes
      stability  0 = change tout le temps ... 1 = reconduit son onze
      rotation   0 = onze type quasi fixe ... 1 = fait tourner l'effectif
      note       qualité du coach (0-100) : plus elle est basse, plus son
                 jugement sur les joueurs est bruité

    Sans coach (poste vacant, sélection sans sélectionneur) : profil neutre."""
    if coach is None:
        return _DEFAULT_PROFILE
    if not hasattr(coach, "style_youth"):
        coach.style_youth = uniform(-1.0, 1.0)
        coach.style_stability = uniform(0.0, 1.0)
        coach.style_rotation = uniform(0.0, 1.0)
    # v12.4.0 : un coach Formateur fait confiance aux jeunes : profil « youth » toujours >= formateur.MIN_YOUTH
    formateur.enforce_youth_profile(coach)
    return {"youth": coach.style_youth, "stability": coach.style_stability,
            "rotation": coach.style_rotation, "note": getattr(coach, "note", 50) or 50,
            # v12.4.0 : âge jusqu'auquel le coach valorise la jeunesse (23 ans pour tous, 24 pour un Formateur)
            "youth_age": formateur.YOUTH_AGE_LIMIT if formateur.is_formateur_coach(coach) else 23}


def coach_index(clist):
    """({nom_club: Coach}, {nom_nation: Coach}) à partir de la liste des coachs
    (un coach de sélection a .club = nom de la nation et team_type='selection',
    cf. coaches.py)."""
    clubs, nations = {}, {}
    for c in clist or []:
        team = getattr(c, "club", None)
        if team in (None, "Libre"):
            continue
        if getattr(c, "team_type", "club") == "selection":
            nations[team] = c
        else:
            clubs[team] = c
    return clubs, nations


# ---------------------------------------------------------------------------
# Score de sélection
# ---------------------------------------------------------------------------
def _level_from_valeur(valeur):
    """Valeur marchande -> échelle 0-100 (même courbe que match.py::player_search
    pour la note de départ, afin que note et valeur restent comparables)."""
    return min(100.0, 28 + max(0.1, valeur or 0.1) ** 0.4 * 9)


def _effective_note(p):
    """Note « de référence » du joueur pour son coach.

    - `_raw_note` (posée par Player.stats) = note tirée pour la saison AVANT
      l'amputation liée à une blessure : un joueur qui a manqué l'an dernier
      pour cause de blessure ne voit pas son niveau s'effondrer aux yeux du coach.
    - Un joueur qui n'a jamais joué (seasons_played == 0 : regen, complément de
      sélection, 1re saison simulée) a une note de départ sans signification
      (Player.__init__ tire 80-100 au hasard) : on la remplace par un proxy
      issu de sa valeur."""
    if getattr(p, "seasons_played", 1) == 0:
        return _level_from_valeur(p.valeur)
    raw = getattr(p, "_raw_note", None)
    return raw if raw is not None else p.note


def _age_term(p, profile):
    age = getattr(p, "age", 25) or 25
    term = 0.0
    # v12.4.0 : limite d'âge « jeune » propre au coach (24 ans pour un Formateur, 23 sinon)
    youth_age = profile.get("youth_age", 23)
    if age < youth_age:
        bonus = min(YOUTH_BONUS_CAP, (youth_age - age) * YOUTH_BONUS_PER_YEAR)
        # v13.6.3 : 16-17 ans -> bonus « jeune » bridé (le coach ne mise pas sur un gamin malgré une bonne note)
        if age <= YOUNG_TRUST_MAX_AGE:
            bonus *= YOUNG_TRUST_BONUS_FACTOR
        term += bonus * (1.0 + profile["youth"])           # x0 (coach vétérans) .. x2 (coach jeunes)
    start = AGE_DECLINE_START.get(p.post.abrv, AGE_DECLINE_DEFAULT)
    if age > start:
        malus = (age - start) * AGE_DECLINE_PER_YEAR
        term -= malus * max(0.4, 1.0 + 0.6 * profile["youth"])  # coach jeunes : vétérans sacrifiés plus vite
    return term


# v12.1.0 : + scope ("nation" -> le malus du poste temporaire s'applique à la note du joueur)
def selection_score(p, profile, prev_status=None, scope=None):
    """Score composite (≈0-100) du joueur `p` aux yeux d'un coach de profil
    `profile`. `prev_status` = statut de l'an passé DANS CETTE ÉQUIPE (None si
    nouvel arrivant / jamais classé) : ne sert qu'au bonus de continuité."""
    score = W_NOTE * _effective_note(p) + W_VALEUR * _level_from_valeur(p.valeur)
    # v12.1.0 : poste temporaire en sélection -> malus de note (W_NOTE x malus), uniquement pour la sélection
    if scope in ("nation", "nat"):
        score -= W_NOTE * (getattr(p, "_nat_malus", 0) or 0)
    score += _age_term(p, profile)
    if prev_status is not None:
        bonus = CONTINUITY_BONUS[prev_status] * (0.5 + profile["stability"])
        score += max(-CONTINUITY_BONUS_CAP, min(CONTINUITY_BONUS_CAP, bonus))
    quality = min(100.0, max(0.0, profile["note"])) / 100.0
    score += gauss(0.0, NOISE_BASE + NOISE_BAD_COACH * (1.0 - quality))
    # v12.3.6 : prêt avec TEMPS DE JEU GARANTI (cf. loans._make_guarantee) : le club d'accueil s'est engagé -> bonus de sélection
    score += getattr(p, "_loan_guarantee_bonus", 0.0) or 0.0
    return score


# ---------------------------------------------------------------------------
# Attribution des statuts
# ---------------------------------------------------------------------------
def _tier_depth(post, n, base, explicit_map, fraction, max_depth):
    """Nombre de places d'un palier intermédiaire (Remplaçant ou Rotation)
    derrière les `base` joueurs déjà casés dans un palier supérieur, à ce
    poste.

    Une entrée explicite dans `explicit_map` (ex. {"BU": 3}) force la valeur.
    Sinon, calcul DYNAMIQUE à partir du nombre réel de concurrents restants
    (n - base) : une fraction d'entre eux (`fraction`) reste éligible à ce
    palier plutôt que de tomber d'office dans le palier du dessous dès le
    3e/4e choix du poste, comme c'était le cas avec un défaut fixe trop petit
    — ce qui polarisait tout effectif dense (ex. un très gros club) en
    seulement les paliers extrêmes."""
    if post in explicit_map:
        return explicit_map[post]
    remaining = n - base
    if remaining <= 0:
        return 0
    return min(max_depth, max(1, ceil(remaining * fraction)))


def _targets_for_post(scored, slots, post):
    """`scored` = [(score, joueur, statut_precedent)] trié par score décroissant.
    Renvoie le statut VISÉ de chacun (avant la règle du palier unique).

    `slots` = 0 est un cas normal depuis les tactiques (9.4) : un poste ABSENT
    du onze type du coach (ex. pas de MO en 4-2-4) n'a AUCUN titulaire ; seuls
    des paliers "Remplaçant"/"Rotation" éventuels subsistent, mesurés par
    rapport au meilleur du poste (il n'y a pas de "dernier titulaire" à cette
    aune)."""
    n = len(scored)
    if n == 0:
        return []
    if slots <= 0:
        remplacant_depth = _tier_depth(post, n, 0, REMPLACANT_DEPTH, REMPLACANT_DEPTH_FRACTION, REMPLACANT_DEPTH_MAX)
        rotation_depth = _tier_depth(post, n, remplacant_depth, ROTATION_DEPTH, ROTATION_DEPTH_FRACTION, ROTATION_DEPTH_MAX)
        reference = scored[0][0]
        targets = []
        for i, (score, _p, _prev) in enumerate(scored):
            if i < remplacant_depth and reference - score <= REMPLACANT_MAX_DISTANCE:
                targets.append(REMPLACANT)
            elif i < remplacant_depth + rotation_depth and reference - score <= ROTATION_MAX_DISTANCE:
                targets.append(ROTATION)
            else:
                targets.append(RESERVE)
        return targets
    challenger = scored[slots][0] if n > slots else None          # 1er non-partant
    last_starter = scored[min(slots, n) - 1][0]
    remplacant_depth = _tier_depth(post, n, slots, REMPLACANT_DEPTH, REMPLACANT_DEPTH_FRACTION, REMPLACANT_DEPTH_MAX)
    last_remplacant_i = slots + remplacant_depth - 1
    last_remplacant = scored[min(last_remplacant_i, n - 1)][0] if remplacant_depth > 0 else last_starter
    rotation_depth = _tier_depth(post, n, slots + remplacant_depth, ROTATION_DEPTH, ROTATION_DEPTH_FRACTION, ROTATION_DEPTH_MAX)
    targets = []
    for i, (score, _p, _prev) in enumerate(scored):
        if i < slots:
            # Personne derrière (ou nettement devant le concurrent) -> indiscutable.
            if challenger is None or score - challenger >= INDISCUTABLE_GAP:
                targets.append(INDISCUTABLE)
            else:
                targets.append(TITULAIRE)
        elif i < slots + remplacant_depth and last_starter - score <= REMPLACANT_MAX_DISTANCE:
            targets.append(REMPLACANT)
        elif i < slots + remplacant_depth + rotation_depth and last_remplacant - score <= ROTATION_MAX_DISTANCE:
            targets.append(ROTATION)
        else:
            targets.append(RESERVE)
    return targets


def _slots_for(post, post_slots):
    """Nombre de places de titulaire à ce poste : `post_slots` (carte fournie
    par la tactique du coach, cf. match.coach_tactic_slots) si elle existe
    -- une tactique explicite ne mentionnant pas le poste veut dire 0 place,
    pas 1 -- sinon le POST_SLOTS fixe (4-3-3) d'avant les tactiques."""
    if post_slots is None:
        return POST_SLOTS.get(post, 1)
    return post_slots.get(post, 0)


def _clamp_step(prev, target):
    """Règle « un seul palier par saison » (MAX_STEP_PER_SEASON)."""
    if prev is None:
        return target
    return max(prev - MAX_STEP_PER_SEASON, min(prev + MAX_STEP_PER_SEASON, target))


# v12.10.4 : attributs de statut par portée. Les sélections U21 ont leur PROPRE statut (u21_status), indépendant du statut en
# sélection A (nat_status) : un joueur U21 n'est jamais dans la liste A (les deux ensembles sont disjoints), mais ses statuts ne
# doivent pas écraser ceux qu'il aura la saison où il sera appelé en A (continuité du statut d'une même équipe).
_SCOPE_ATTRS = {
    "club": ("club_status", "_club_status_team", "_sel_score"),
    "nation": ("nat_status", "_nat_status_team", "_sel_score_nat"),
    "nat": ("nat_status", "_nat_status_team", "_sel_score_nat"),
    "u21": ("u21_status", "_u21_status_team", "_sel_score_u21"),   # v12.10.4
}


def _scope_attrs(scope):
    """v12.10.4 : (attribut de statut, attribut d'équipe, attribut de score) de la portée `scope`."""
    return _SCOPE_ATTRS.get(scope, _SCOPE_ATTRS["nation"])


# v13.6.3 : confiance envers les 16-17 ans (cf. YOUNG_TRUST_*)
def _apply_young_trust(scored, profile):
    """`scored` = [(score, joueur, statut_precedent)] d'UN poste. Un 16-17 ans est placé juste derrière les joueurs confirmés
    (>= YOUNG_CONFIRMED_MIN_AGE) dont le score est proche du sien (à moins de la marge du coach) ou supérieur. Marge : large pour
    un coach qui fait confiance à l'expérience, étroite pour un coach qui lance les jeunes (Formateur). Renvoie la liste ajustée."""
    margin = max(YOUNG_CONFIRMED_MARGIN_MIN, YOUNG_CONFIRMED_MARGIN * (1.0 - 0.5 * profile.get("youth", 0.0)))
    out = []
    for score, p, prev in scored:
        if (getattr(p, "age", 99) or 99) <= YOUNG_TRUST_MAX_AGE:
            ahead = [s2 for s2, q, _pv in scored
                     if q is not p and (getattr(q, "age", 0) or 0) >= YOUNG_CONFIRMED_MIN_AGE and s2 >= score - margin]
            if ahead:
                score = min(score, min(ahead) - 0.01)   # v13.6.3 : derrière le dernier confirmé « proche »
        out.append((score, p, prev))
    return out


def _assign_team(squad, profile, scope, team, season_label, post_slots=None):
    """Attribue les statuts de UNE équipe (club ou sélection). Renvoie les
    entrées de journal (une par joueur classé).

    `post_slots` (optionnel) : carte {poste: nb de titulaires} de la
    tactique du coach de cette équipe (cf. match.coach_tactic_slots), qui
    remplace le POST_SLOTS fixe (4-3-3) pour CETTE équipe seulement. None
    (pas de coach, pas de tactique, ou tactiques désactivées) -> comportement
    d'avant les tactiques (9.4)."""
    status_attr, team_attr, score_attr = _scope_attrs(scope)   # v12.10.4 : + portée « u21 »

    by_post, entries = {}, []
    for p in squad:
        prev = getattr(p, status_attr, None) if getattr(p, team_attr, None) == team else None
        score = selection_score(p, profile, prev, scope)   # v12.1.0 : + scope
        setattr(p, score_attr, score)
        # Blessé de longue durée déjà à l'arrivée de la saison : le coach ne le
        # rétrograde pas et il ne bloque pas la place d'un autre.
        frozen = (scope == "club" and prev is not None
                  and getattr(p, "_injured_at_season_start", 0) >= FREEZE_INJURY_MONTHS)
        if frozen:
            entries.append((p, prev, prev, None, None, score))
            continue
        by_post.setdefault(national_post.post_of(p, scope).abrv, []).append((score, p, prev))   # v12.1.0 : poste de sélection si scope nation

    for post, scored in by_post.items():
        scored = _apply_young_trust(scored, profile)   # v13.6.3 : 16-17 ans derrière les confirmés proches de leur niveau
        scored.sort(key=lambda t: -t[0])
        slots = _slots_for(post, post_slots)
        targets = _targets_for_post(scored, slots, post)
        for rank, ((score, p, prev), target) in enumerate(zip(scored, targets), start=1):
            entries.append((p, prev, _clamp_step(prev, target), rank, len(scored), score))

    for p, prev, new, rank, size, score in entries:
        setattr(p, status_attr, new)
        setattr(p, team_attr, team)
        if not hasattr(p, "status_history"):
            p.status_history = []
        p.status_history.append({
            "saison": season_label, "portee": scope, "equipe": team, "poste": national_post.post_of(p, scope).abrv,   # v12.1.0
            "statut": new, "precedent": prev, "rang": rank, "concurrents_poste": size,
            "score": round(score, 1),
        })
        if prev is not None and new != prev:
            STATUS_MOVES_LOG.append({
                "saison": season_label, "portee": scope, "equipe": team, "name": p.name,
                "poste": p.post.nom, "age": p.age, "valeur": p.valeur,
                "de": prev, "vers": new, "sens": "hausse" if new > prev else "baisse",
            })
    return entries


def assign_club_statuses(players, coach_by_club, season_label=None, post_slots_by_team=None):
    """Recalcule le statut CLUB de chaque joueur au club actif. À appeler une
    fois les transferts de la saison faits (le club de la saison est connu) et
    AVANT toute simulation de match. Les joueurs sans club actif (suspendu,
    libre, retraité) repartent sans statut. Renvoie le journal des changements.

    `post_slots_by_team` (optionnel) : {nom de club: carte de slots} (cf.
    match.coach_tactic_slots) -- une entrée absente ou None retombe sur le
    POST_SLOTS fixe (4-3-3) pour ce club, comme avant les tactiques (9.4)."""
    del STATUS_MOVES_LOG[:]
    by_club = {}
    for p in players:
        if getattr(p, "club", None) in _INACTIVE_CLUBS:
            p.club_status = None
            p._club_status_team = None
            continue
        by_club.setdefault(p.club, []).append(p)
    for club, squad in by_club.items():
        post_slots = (post_slots_by_team or {}).get(club)
        _assign_team(squad, coach_profile(coach_by_club.get(club)), "club", club, season_label,
                     post_slots=post_slots)
    return list(STATUS_MOVES_LOG)


def assign_national_statuses(nation_squads, coach_by_nation, season_label=None, all_players=None,
                              post_slots_by_team=None):
    """Statut EN SÉLECTION : mêmes règles, mais la concurrence se joue au sein
    des ~23 retenus (cf. players.py::_select_national_squad) et le coach est
    le sélectionneur. Les joueurs non retenus cette saison perdent leur statut
    national (et donc l'historique de continuité : un rappel = repartir de zéro).

    `post_slots_by_team` (optionnel) : {nom de nation: carte de slots}, même
    principe que pour assign_club_statuses."""
    selected = set()
    for nation, squad in nation_squads.items():
        squad = list(squad or [])
        selected.update(id(p) for p in squad)
        if squad:
            post_slots = (post_slots_by_team or {}).get(nation)
            _assign_team(squad, coach_profile(coach_by_nation.get(nation)), "nation", nation, season_label,
                         post_slots=post_slots)
    for p in all_players or []:
        if id(p) not in selected:
            p.nat_status = None
            p._nat_status_team = None
    return list(STATUS_MOVES_LOG)


def assign_u21_statuses(u21_squads, coach_by_team, season_label=None, all_players=None, post_slots_by_team=None):
    """v12.10.4 : statut EN SÉLECTION U21 (Indiscutable / Titulaire / Rotation / Réserve) : exactement les mêmes règles que
    assign_national_statuses (profil du sélectionneur, score de sélection, continuité, concurrence au sein de l'effectif), mais
    stockés à part (u21_status). `u21_squads` : {nom de l'équipe (« France U21 »): [joueurs]} ; `coach_by_team` : {nom de
    l'équipe: Coach} (cf. coach_index). Les joueurs non retenus perdent leur statut U21 (un rappel = repartir de zéro)."""
    selected = set()
    for team, squad in u21_squads.items():
        squad = list(squad or [])
        selected.update(id(p) for p in squad)
        if squad:
            _assign_team(squad, coach_profile(coach_by_team.get(team)), "u21", team, season_label,
                         post_slots=(post_slots_by_team or {}).get(team))
    for p in all_players or []:
        if id(p) not in selected:
            p.u21_status = None
            p._u21_status_team = None


# ---------------------------------------------------------------------------
# Répartition à plafond (utilisée pour titularisations ET rentrées)
# ---------------------------------------------------------------------------
def _allocate_capped(total, weight_by_id, cap_by_id):
    """Distribue `total` unités entières une par une, par tirage aléatoire
    pondéré (`weight_by_id`) parmi les ids dont le plafond (`cap_by_id`) n'est
    pas encore atteint : à chaque unité, un id est tiré au sort (pondéré par
    son poids), reçoit +1, et sort du tirage dès qu'il a atteint son plafond.

    Garde une vraie variance d'un tirage à l'autre (contrairement à un calcul
    proportionnel figé), tout en garantissant : (1) la somme distribuée vaut
    exactement `total` (sauf si la somme des plafonds lui est inférieure,
    auquel cas tout le monde est plafonné et le reliquat est simplement perdu
    — poste sans assez de joueurs disponibles) et (2) aucun id ne dépasse son
    plafond. Renvoie {id: unités reçues} (0 pour les ids sans unité)."""
    alloc = {i: 0 for i in weight_by_id}
    remaining = {i: cap_by_id.get(i, 0) for i in weight_by_id}
    pool = [i for i in weight_by_id if remaining[i] > 0]
    for _ in range(total):
        if not pool:
            break
        weights = [weight_by_id[i] for i in pool]
        if sum(weights) <= 0:
            weights = [1.0] * len(pool)     # plus aucun poids positif : on répartit le reliquat uniformément
        pick = choices(pool, weights=weights)[0]
        alloc[pick] += 1
        remaining[pick] -= 1
        if remaining[pick] <= 0:
            pool.remove(pick)
    return alloc


def _status_weights(players, status_of, score_attr, exponent):
    """{id(joueur): poids} pour un groupe de joueurs EN CONCURRENCE (même
    poste) : STATUS_WEIGHT (affiné par le trait "rotation" du coach via
    `exponent`) départage l'écart ENTRE statuts ; le score de sélection ne
    sert qu'à différencier deux joueurs de MÊME statut (cf. SCORE_TEMPERATURE)
    -- le gap est donc mesuré par rapport au meilleur score DE SON PROPRE
    STATUT, jamais du poste entier. Sans ça, le score d'un indiscutable très
    au-dessus de ses remplaçants (le cas normal : c'est pour ça qu'il est
    indiscutable) vient s'ajouter au ratio de STATUS_WEIGHT déjà favorable et
    écrase quasi totalement le poids des autres statuts."""
    top_of_status = {}
    for p in players:
        st = status_of[id(p)]
        score = getattr(p, score_attr, 0.0) or 0.0
        if st not in top_of_status or score > top_of_status[st]:
            top_of_status[st] = score
    weight = {}
    for p in players:
        st = status_of[id(p)]
        gap = top_of_status[st] - (getattr(p, score_attr, 0.0) or 0.0)
        weight[id(p)] = (STATUS_WEIGHT[st] ** exponent) * exp(-gap / SCORE_TEMPERATURE)
    return weight


# ---------------------------------------------------------------------------
# Distribution des apparitions (totaux de saison, pas match par match)
# ---------------------------------------------------------------------------
def simulate_appearances(squad, n_matches, status_attr, score_attr, rotation=0.5,
                          availability_by_name=None, post_slots=None):
    """Distribue les apparitions de la saison en DEUX temps, sans jamais
    composer de onze match par match :

    1. Titularisations, POSTE PAR POSTE : le nombre total de places de
       titulaire de la saison à ce poste (slots × n_matches, cf. _slots_for)
       est réparti entre les joueurs du poste, au prorata de leur statut et
       de leur score de sélection (_status_weights), via un tirage à plafond
       (_allocate_capped) — le plafond de chacun étant son nombre de matchs
       jouables cette saison (n_matches × disponibilité, blessure incluse).
    2. Rentrées, hors gardien, en DEUX ÉTAGES à partir d'un total CLUB
       (n_matches × ENTREE_POOL_PER_MATCH, cf. ce réglage) :
         a. par poste, au prorata de ses slots dans la tactique (_slots_for) ;
         b. par joueur au sein du poste, pondéré par ENTREE_WEIGHT selon le
            statut.
       Les deux étages utilisent le même tirage à plafond (_allocate_capped),
       le plafond de chacun (poste puis joueur) étant le reliquat APRÈS
       titularisations : ainsi, pour tout joueur, titularisations + rentrées
       ne peut jamais dépasser son nombre de matchs jouables (a fortiori
       jamais n_matches).

    Renvoie (apps, starts) : {nom: nb de matchs joués / de titularisations}."""
    availability_by_name = availability_by_name or {}
    apps = {p.name: 0 for p in squad}
    starts = {p.name: 0 for p in squad}
    if n_matches <= 0 or not squad:
        return apps, starts

    exponent = 1.0 + (0.5 - rotation) * ROTATION_EXPONENT_SPAN
    _scope = "nat" if status_attr == "nat_status" else "club"   # v12.1.0
    status_of = {}
    by_post = {}
    remaining_capacity = {}
    for p in squad:
        st = getattr(p, status_attr, None)
        status_of[id(p)] = TITULAIRE if st is None else st      # joueur sans statut : traité en titulaire
        by_post.setdefault(national_post.post_of(p, _scope).abrv, []).append(p)   # v12.1.0 : poste de sélection si "nat"
        avail = availability_by_name.get(p.name, 1.0)
        remaining_capacity[id(p)] = max(0, min(n_matches, round(n_matches * avail)))
        if status_attr == "club_status":
            # v13.7.5 : plafond de fatigue personnel (cf. fatigue_cap / REST_SHARE_RANGE) : un cadre ne joue plus tous les matchs d'une saison chargée
            # (v13.7.6 : réservé aux CLUBS -- le test `_scope == "club"` incluait par erreur les sélections U21)
            remaining_capacity[id(p)] = min(remaining_capacity[id(p)], max(1, round(fatigue_cap(n_matches) * uniform(*REST_SHARE_RANGE))), FATIGUE_HARD_MAX)   # v13.7.6 : + FATIGUE_HARD_MAX
        elif status_attr == "nat_status" and getattr(p, "_apps_club", None):
            # v13.7.6 : sélection : plafond TOTAL (club + sélection) personnel, cf. TOTAL_LOAD_CAP ; plancher = NAT_MIN_SHARE des matchs de la sélection
            _room = round(TOTAL_LOAD_CAP * uniform(*TOTAL_LOAD_RANGE)) - p._apps_club
            remaining_capacity[id(p)] = min(remaining_capacity[id(p)], max(ceil(NAT_MIN_SHARE * n_matches), _room))

    # --- 1. Titularisations, poste par poste ---
    for post, players in by_post.items():
        slots = _slots_for(post, post_slots)
        if slots <= 0:
            continue
        weight = _status_weights(players, status_of, score_attr, exponent)
        caps = {id(p): remaining_capacity[id(p)] for p in players}
        alloc = _allocate_capped(slots * n_matches, weight, caps)
        for p in players:
            n_starts = alloc[id(p)]
            starts[p.name] = n_starts
            apps[p.name] += n_starts
            remaining_capacity[id(p)] -= n_starts

    # --- 2. Rentrées, hors gardien, en 2 étages (poste puis joueur) ---
    total_entrees = round(n_matches * ENTREE_POOL_PER_MATCH)
    outfield_by_post = {post: players for post, players in by_post.items()
                         if post != "G" and _slots_for(post, post_slots) > 0}
    if total_entrees > 0 and outfield_by_post:
        # Étage 1 : le total club est réparti ENTRE LES POSTES, au prorata de
        # leurs slots (poids), plafonné par la capacité restante cumulée de
        # chaque poste (sinon un poste sans joueur disponible pourrait se voir
        # attribuer des rentrées qu'aucun de ses joueurs ne peut absorber).
        post_weight = {post: _slots_for(post, post_slots) for post in outfield_by_post}
        post_caps = {post: sum(remaining_capacity[id(p)] for p in players)
                     for post, players in outfield_by_post.items()}
        post_alloc = _allocate_capped(total_entrees, post_weight, post_caps)

        # Étage 2 : le sous-total de chaque poste est réparti entre SES seuls
        # joueurs, pondéré par ENTREE_WEIGHT selon le statut.
        for post, post_total in post_alloc.items():
            if post_total <= 0:
                continue
            players = outfield_by_post[post]
            weight = {id(p): ENTREE_WEIGHT[status_of[id(p)]] for p in players}
            caps = {id(p): remaining_capacity[id(p)] for p in players}
            alloc = _allocate_capped(post_total, weight, caps)
            for p in players:
                n_entrees = alloc[id(p)]
                apps[p.name] += n_entrees
                remaining_capacity[id(p)] -= n_entrees

    return apps, starts


# v13.5.8 : + congestion (indice de charge calendaire 0-1, cf. calendar_load) : un club qui enchaîne les matchs fait davantage tourner
def simulate_and_store(squad, n_matches, scope, rotation=0.5, availability_by_name=None, post_slots=None, congestion=0.0):
    """Enveloppe de simulate_appearances pour un club ("club") ou une sélection
    ("nat") : pose sur chaque joueur les compteurs de la saison
    (_apps_<scope>, _starts_<scope>, _min_<scope> = minutes-équivalent).

    `post_slots` (optionnel) : carte de slots de la tactique du coach de cette
    équipe (cf. match.coach_tactic_slots), passée telle quelle à
    simulate_appearances."""
    status_attr, _team_attr, score_attr = _scope_attrs(scope)   # v12.10.4 : + portée « u21 »
    rotation = min(1.0, rotation + calendar_load.rotation_bonus(congestion))   # v13.5.8
    apps, starts = simulate_appearances(
        squad, n_matches, status_attr, score_attr, rotation, availability_by_name, post_slots)
    for p in squad:
        subs = apps[p.name] - starts[p.name]
        setattr(p, f"_apps_{scope}", apps[p.name])
        setattr(p, f"_starts_{scope}", starts[p.name])
        setattr(p, f"_min_{scope}", starts[p.name] + SUB_MINUTES_FACTOR * subs)
        setattr(p, f"_n_matches_{scope}", n_matches)


def reset_season_counters(players):
    """Remet à None les compteurs de la saison (un joueur non tiré au sort cette
    saison ne doit pas garder ceux de l'année précédente)."""
    for p in players:
        for scope in ("club", "nat", "u21"):   # v12.10.4 : + « u21 »
            setattr(p, f"_apps_{scope}", None)
            setattr(p, f"_starts_{scope}", None)
            setattr(p, f"_min_{scope}", None)
            setattr(p, f"_n_matches_{scope}", 0)


def relative_share(p, availability=1.0):
    """Part du temps de jeu CLUB tenue par rapport à ce que la disponibilité
    permettait (1.0 = a joué tout ce qu'il pouvait, comme avant ce système).
    Sert à mettre à l'échelle clean sheets / passes clés / cartons."""
    minutes, n = getattr(p, "_min_club", None), getattr(p, "_n_matches_club", 0)
    if minutes is None or n <= 0 or availability <= 0:
        return 1.0      # rien à mettre à l'échelle (pas de match, ou déjà amputé par la blessure)
    return max(0.0, min(1.0, minutes / (n * availability)))


def minutes_share(p):
    """Minutes-équivalent CLUB / matchs du club (0-1) ; None si le système n'a
    pas tourné pour ce joueur."""
    minutes, n = getattr(p, "_min_club", None), getattr(p, "_n_matches_club", 0)
    if minutes is None or n <= 0:
        return None
    return minutes / n


def award_eligible(p, min_share=None):
    """Garde-fou trophées individuels : assez de temps de jeu cette saison ?
    Sans donnée (système inactif, joueur non simulé), on n'exclut personne.
    `min_share` remplace AWARD_MIN_MINUTES_SHARE pour un trophée particulier."""
    share = minutes_share(p)
    if share is None:
        return True
    return share >= (AWARD_MIN_MINUTES_SHARE if min_share is None else min_share)


# ---------------------------------------------------------------------------
# v11.3.2 : compositions MATCH PAR MATCH (onglet « Matchs » de la fiche joueur)
# ---------------------------------------------------------------------------
# v11.3.2 : simulate_appearances() ne produit que des TOTAUX de saison par joueur
# (apparitions / titularisations). Pour afficher la liste des matchs de chaque joueur
# -- et surtout pour que ces listes restent cohérentes ENTRE coéquipiers --, on
# « déplie » ces totaux en une vraie composition par match, sans jamais les modifier :
#   * chaque match aligne exactement les titulaires prévus par la tactique (slots par
#     poste, ex. 1 G + 4 défenseurs + ... = 11) ;
#   * chaque match compte au plus MAX_SUBS_PER_MATCH rentrées (hors gardien), chacune
#     remplaçant un titulaire (de préférence du même poste) à une minute précise ;
#   * un joueur ne peut pas être titulaire ET remplaçant du même match ;
#   * les apparitions / titularisations de chaque joueur collent à ses totaux de saison.
MAX_SUBS_PER_MATCH = 5
SUB_MINUTE_RANGE = (46, 88)     # v11.3.2 : fenêtre des minutes d'entrée en jeu


# v13.7.1 : nombre de remplacements (hors gardien) de CHAQUE match : tirés selon SUBS_PER_MATCH_WEIGHTS puis ajustés un par un au hasard pour que leur
# somme soit exactement `total` (le total de la saison, donc les apparitions de chaque joueur, ne change pas), sans jamais dépasser MAX_SUBS_PER_MATCH.
def _subs_per_match(n_matches, total):
    total = max(0, min(int(total), n_matches * MAX_SUBS_PER_MATCH))
    values, weights = list(SUBS_PER_MATCH_WEIGHTS), list(SUBS_PER_MATCH_WEIGHTS.values())
    ks = [min(MAX_SUBS_PER_MATCH, choices(values, weights=weights)[0]) for _ in range(n_matches)]
    diff = total - sum(ks)
    while diff != 0:
        m = randrange(n_matches)
        if diff > 0 and ks[m] < MAX_SUBS_PER_MATCH:
            ks[m] += 1
            diff -= 1
        elif diff < 0 and ks[m] > 0:
            ks[m] -= 1
            diff += 1
    return ks


def _sample_without_replacement(items, weights, k):
    """v11.3.2 : tire `k` éléments distincts de `items`, pondérés par `weights`."""
    items, weights = list(items), list(weights)
    out = []
    while items and len(out) < k:
        if sum(weights) <= 0:
            weights = [1.0] * len(items)
        i = choices(range(len(items)), weights=weights)[0]
        out.append(items.pop(i))
        weights.pop(i)
    return out


# v11.7.0 : joueur d'un poste voisin qui tient une place de titulaire sans joueur à son poste
# (cf. build_match_lineups, étape 1b) : {poste à pourvoir: postes voisins, par ordre de préférence}
# v13.5.16 : seuil abaissé de 13 à 11 (= effectif minimal des statistiques) : un club à effectif suivi plus restreint complète aussi un poste vide
FILL_MIN_SQUAD = 11
# v13.5.16 : JOUEUR HORS POSTE. Perte de note (points) d'un joueur qui tient le rôle d'un poste voisin : {(poste réel, poste tenu): perte}.
# Les paires non listées se déduisent par le chemin le moins coûteux (somme des pertes), plafonné à OFF_POST_MAX ; au-delà, ou pour un gardien
# (dans un sens comme dans l'autre), le joueur ne peut pas tenir le rôle (off_post_malus renvoie None).
OFF_POST_MAX = 9
_OFF_POST_EDGES = {
    ("DD", "DG"): 3, ("DG", "DD"): 3, ("DD", "DC"): 4, ("DG", "DC"): 4, ("DC", "DD"): 4, ("DC", "DG"): 4,
    ("DC", "MD"): 8, ("MD", "DC"): 6, ("DD", "MD"): 6, ("DG", "MD"): 6, ("MD", "DD"): 6, ("MD", "DG"): 6,
    ("MD", "M"): 3, ("M", "MD"): 3, ("M", "MO"): 3, ("MO", "M"): 3,
    ("MO", "AD"): 4, ("MO", "AG"): 4, ("MO", "BU"): 4, ("AD", "MO"): 4, ("AG", "MO"): 4, ("BU", "MO"): 4,
    ("AD", "AG"): 3, ("AG", "AD"): 3, ("AD", "BU"): 5, ("AG", "BU"): 5, ("BU", "AD"): 5, ("BU", "AG"): 5,
    ("DD", "AD"): 9, ("DG", "AG"): 9, ("AD", "DD"): 9, ("AG", "DG"): 9,
}


def _build_off_post_table():
    posts = {p for pair in _OFF_POST_EDGES for p in pair}
    table = {}
    for src in posts:
        dist = {src: 0}
        todo = [src]
        while todo:
            cur = todo.pop(0)
            for (a, b), c in _OFF_POST_EDGES.items():
                if a == cur and dist[cur] + c < dist.get(b, 10 ** 6):
                    dist[b] = dist[cur] + c
                    todo.append(b)
        for dst, d in dist.items():
            if dst != src and d <= OFF_POST_MAX:
                table[(src, dst)] = d
    return table


_OFF_POST_TABLE = _build_off_post_table()


def off_post_malus(actual, role):
    """v13.5.16 : perte de note d'un joueur de poste `actual` qui tient le rôle `role` : 0 au même poste, None si impossible (gardien, trop loin)."""
    if actual == role:
        return 0
    return _OFF_POST_TABLE.get((actual, role))
FILL_SLOT_ORDER = ("G", "MO", "AG", "AD", "BU", "M", "MD", "DG", "DD", "DC")
FILL_FROM = {
    "MO": ("M", "AG", "AD", "MD", "BU"),
    "M":  ("MD", "MO"),
    "MD": ("M", "DC"),
    "AG": ("AD", "MO", "BU"),
    "AD": ("AG", "MO", "BU"),
    "BU": ("AG", "AD", "MO"),
    "DG": ("DD", "DC"),
    "DD": ("DG", "DC"),
    "DC": ("MD", "DG", "DD"),
}


# v13.5.7 : liste de compositions portant, en plus, `inj_absent` : pour chaque match, l'ensemble des joueurs ABSENTS sur blessure (fenêtres de
# blessures du moteur) -- lu par match_detail.discipline (un blessé ne doit être ni remplaçant ni « forcé » dans une composition) et par la fiche
# de match (liste des absents). `inj_info` = {nom: {"type", "zone", "gravite", "duree"}} des joueurs concernés. Reste une list ordinaire.
class LineupList(list):
    inj_absent = None
    inj_info = None


# v13.5.7 : fenêtres de blessure d'un joueur sur une saison de `n_matches` matchs, d'après le PLAN tiré par le moteur (Player.blessure, cf.
# players.player_saison) : {"carry": matchs encore manqués au début de la saison (blessure de la saison précédente), "out": total de matchs
# manqués cette saison sur blessure, "new": blessure de CETTE saison (type, zone, gravité, durée) ou None}. Renvoie (matchs absents, match de
# la blessure ou None, infos de la blessure ou None). Une blessure dont la durée dépasse la fin de saison tombe en toute fin de saison (le reliquat
# est reporté sur la saison suivante par le moteur) ; sinon elle tombe à un match tiré au sort laissant la place à toute la durée d'absence.
def _injury_windows(plan, n_matches):
    # v13.5.17 : plan["abs"] = matchs d'absence DÉJÀ connus (ceux que le moteur de score a utilisés, journal live) : on les reprend tels quels ;
    # le match de la blessure est celui qui précède la première absence
    if plan.get("abs") is not None:
        absent = {i for i in plan["abs"] if 0 <= i < n_matches}
        new = plan.get("new")
        if not new:
            return absent, None, None
        dur = int(new.get("duree_matchs") or 0)
        k = (min(absent) - 1) if absent else n_matches - 1
        if k < 0 or k in absent:
            k = None
        info = {"type": new.get("type"), "zone": new.get("zone"), "gravite": new.get("gravite"), "duree": dur}
        return absent, k, info
    out = max(0, int(plan.get("out") or 0))
    new = plan.get("new")
    dur = int((new or {}).get("duree_matchs") or 0)
    carry = max(0, min(int(plan.get("carry") or 0), out, n_matches))
    if not new:
        return set(range(min(out, n_matches))), None, None
    new_abs = max(0, min(out - carry, dur))
    absent = set(range(carry))
    if dur <= 0:
        return absent, None, None
    if new_abs < dur or new_abs == 0:
        k = max(carry, n_matches - 1 - new_abs)
    else:
        k = randint(carry, max(carry, n_matches - 1 - new_abs))
    absent |= set(range(k + 1, min(n_matches, k + 1 + new_abs)))
    if k in absent or k >= n_matches:
        k = None
    info = {"type": new.get("type"), "zone": new.get("zone"), "gravite": new.get("gravite"), "duree": dur}
    return absent, k, info


# v13.5.7 : + injuries = {nom: plan de blessure du moteur} (cf. _injury_windows) ; + extra_time = liste de booléens alignée sur les matchs (True =
# match allé en prolongation : un changement supplémentaire est ajouté). Les « blessures » de la 13.5.0 (12 % des changements tirés au sort, sans
# lien avec le moteur) sont supprimées : un changement est tactique, sauf s'il vient d'une VRAIE blessure du moteur.
def build_match_lineups(squad, n_matches, scope, post_slots=None, injuries=None, extra_time=None, pressure=None, rotation=0.5):   # v13.7.8 : + pressure, rotation
    """v11.3.2 : renvoie une liste de `n_matches` dicts (un par match, dans l'ordre
    chronologique de l'historique de l'équipe) :
        {nom: {"titulaire": bool, "entree": minute|None, "sortie": minute|None}}
    ne contenant QUE les joueurs ayant pris part au match.

    Les totaux visés sont ceux posés par simulate_and_store() sur chaque joueur
    (`_apps_<scope>`, `_starts_<scope>`) ; ils sont respectés sauf cas dégénéré
    (reliquat de rentrées impossible à caser sous la limite de rentrées par match),
    auquel cas c'est la composition qui fait foi : l'appelant doit relire les totaux
    avec lineup_totals() plutôt que de se fier aux compteurs d'origine."""
    if n_matches <= 0 or not squad:
        return []
    apps_attr, starts_attr = f"_apps_{scope}", f"_starts_{scope}"
    starts_need, entries_need, post_of = {}, {}, {}
    for p in squad:
        apps = getattr(p, apps_attr, None) or 0
        starts = min(getattr(p, starts_attr, None) or 0, n_matches)
        starts_need[p.name] = starts
        _post = national_post.post_of(p, scope).abrv   # v12.1.0 : poste de sélection (poste temporaire) si scope "nat"
        entries_need[p.name] = 0 if _post == "G" else max(0, min(apps - starts, n_matches - starts))
        post_of[p.name] = _post

    # v13.5.7 : blessures du moteur -> matchs d'absence, match de la blessure et infos ; les quotas sont plafonnés au nombre de matchs disponibles
    absent_of, inj_k, inj_info, inj_min = {}, {}, {}, {}   # v13.5.19 : + inj_min (minute de sortie du moteur)
    for _n, _plan in (injuries or {}).items():
        if _n not in post_of:
            continue
        _ab, _k, _inf = _injury_windows(_plan, n_matches)
        _ex = _plan.get("exit")   # v13.5.19 : sortie blessée telle que le moteur l'a jouée (indice du match, minute) : fait foi
        if _ex is not None and _inf is not None and 0 <= _ex[0] < n_matches and _ex[0] not in _ab:
            _k = _ex[0]
            inj_min[_n] = _ex[1]
        if not _ab and _k is None:
            continue
        absent_of[_n] = _ab
        _avail = n_matches - len(_ab)
        starts_need[_n] = min(starts_need[_n], _avail)
        entries_need[_n] = min(entries_need[_n], max(0, _avail - starts_need[_n]))
        if _k is not None and _inf is not None and (starts_need[_n] > 0 or entries_need[_n] > 0):
            # un gardien ne se blesse en match que si un autre gardien disponible peut le remplacer
            if post_of[_n] != "G" or any(post_of[x] == "G" and x != _n and _k not in absent_of.get(x, ()) for x in post_of):
                inj_k[_n] = _k
                inj_info[_n] = _inf
    # v13.5.7 : matchs restants DISPONIBLES à partir du match m, pour les joueurs concernés (les autres : n_matches - m)
    suffix = {}
    for _n, _ab in absent_of.items():
        _suf = [0] * (n_matches + 1)
        for _m in range(n_matches - 1, -1, -1):
            _suf[_m] = _suf[_m + 1] + (0 if _m in _ab else 1)
        suffix[_n] = _suf

    def _ok(n, m):          # v13.5.7 : joueur disponible (non blessé) au match m
        return m not in absent_of.get(n, ())

    def _left(n, m):        # v13.5.7 : matchs disponibles restants à partir de m
        return suffix[n][m] if n in suffix else n_matches - m

    started = [dict() for _ in range(n_matches)]      # match -> {nom: poste}
    # --- 1. Titulaires, poste par poste : `slots` titulaires par match ---
    by_post = {}
    for p in squad:
        by_post.setdefault(post_of[p.name], []).append(p.name)   # v12.1.0 : = poste de sélection si scope "nat"
    for post, names in by_post.items():
        slots = _slots_for(post, post_slots)
        if slots <= 0:
            continue
        rem = {n: starts_need[n] for n in names}
        for m in range(n_matches):
            names_m = [n for n in names if _ok(n, m)]                 # v13.5.7 : hors blessés
            # v13.5.7 : joueur blessé CE match-là : il est titulaire (même si son quota est épuisé : la blessure est un événement du moteur)
            musts = [n for n in names_m if inj_k.get(n) == m and starts_need[n] > 0]
            forced = [n for n in names_m if n not in musts and rem[n] >= _left(n, m)]   # doivent jouer tous les matchs restants (disponibles)
            free = [n for n in names_m if n not in musts and 0 < rem[n] < _left(n, m)]
            left = n_matches - m
            picks = (musts + forced)[:slots]
            if len(picks) < slots and free:
                weights = [rem[n] / _left(n, m) for n in free]   # v13.5.7 : _left
                if pressure and pressure[m] > 0:
                    # v13.7.8 : période chargée -> les cadres se reposent davantage, les doublures jouent davantage (totaux de saison inchangés : quotas)
                    _k = PERIOD_ROTATION_STRENGTH * (0.6 + 0.8 * rotation)
                    weights = [w * ((max(0.03, 1.0 - _k * pressure[m]) if starts_need[n] >= CADRE_START_SHARE * n_matches else 1.0 + PERIOD_BENCH_BOOST * pressure[m]))
                               for n, w in zip(free, weights)]
                picks += _sample_without_replacement(free, weights, slots - len(picks))
            for n in picks:
                rem[n] -= 1
                started[m][n] = post

    # --- 1b. v11.7.0 : place sans joueur à ce poste -> un joueur d'un poste voisin la tient (hors de son
    # poste), pour que la composition compte 11 titulaires (ex. tactique avec un MO mais aucun MO suivi :
    # un M, un ailier ou un MD joue en MO) au lieu de laisser le poste vide. Seulement quand l'effectif
    # est assez fourni (FILL_MIN_SQUAD) : sur un effectif minuscule, le vide vient de la taille de
    # l'effectif et pas d'un poste manquant (les fantômes tiennent alors les places restantes).
    if len(squad) >= FILL_MIN_SQUAD:
        # v12.1.0 : note de sélection (malus du poste temporaire compris) pour une sélection
        note_of = {p.name: ((national_post.nat_note(p) if scope == "nat" else getattr(p, "note", 0)) or 0) for p in squad}
        for m in range(n_matches):
            used = {}
            for n, role in started[m].items():
                used[role] = used.get(role, 0) + 1
            for post in FILL_SLOT_ORDER:
                missing = _slots_for(post, post_slots) - used.get(post, 0)
                if missing <= 0:
                    continue
                # v13.5.16 : le joueur disponible (hors titulaires du match, hors blessés) qui perd le MOINS de note à ce poste : d'abord un joueur du
                # même poste (perte 0, ex. un MD dont le quota de titularisations est à 0 mais que la tactique réclame), puis le voisin le plus
                # proche (cf. off_post_malus), à perte égale le mieux noté. Le banc complète ainsi les postes vides.
                cands = sorted(((off_post_malus(post_of[n], post), -note_of[n], n) for n in post_of
                                if n not in started[m] and _ok(n, m) and off_post_malus(post_of[n], post) is not None))
                for _mal, _neg, n in cands[:missing]:
                    started[m][n] = post          # rôle tenu dans ce match
                    used[post] = used.get(post, 0) + 1
                    missing -= 1

    # --- 2. Rentrées (hors gardien) : au plus MAX_SUBS_PER_MATCH par match ---
    non_start_left = {}      # nom -> nb de matchs restants (à partir de m) où il n'est pas titulaire
    for p in squad:
        non_start_left[p.name] = sum(1 for m in range(n_matches) if p.name not in started[m] and _ok(p.name, m))   # v13.5.7 : matchs disponibles
    total_entries = sum(entries_need.values())
    # v13.7.1 : nombre de remplacements variable d'un match à l'autre (moyenne = total / matchs, cf. _subs_per_match) au lieu de k_base (+1) identique partout
    k_of = _subs_per_match(n_matches, total_entries)
    subs_of = [[] for _ in range(n_matches)]
    for m in range(n_matches):
        k = k_of[m]
        cands = [n for n in entries_need if (entries_need[n] > 0 or inj_k.get(n) == m) and n not in started[m] and _ok(n, m)]   # v13.5.7 : hors blessés, + le blessé du match
        musts = [n for n in cands if inj_k.get(n) == m]   # v13.5.7 : remplaçant blessé CE match-là : il entre bien en jeu
        forced = [n for n in cands if n not in musts and entries_need[n] >= non_start_left[n]]
        picks = (musts + forced)[:MAX_SUBS_PER_MATCH]
        rest = [n for n in cands if n not in picks]
        if len(picks) < k and rest:
            picks += _sample_without_replacement(rest, [entries_need[n] / non_start_left[n] for n in rest],
                                                 k - len(picks))
        for n in picks:
            entries_need[n] -= 1
            subs_of[m].append(n)
        for n in non_start_left:                # ce match est consommé pour tous ceux qui n'y étaient pas titulaires
            if n not in started[m] and _ok(n, m):   # v13.5.7 : seuls les matchs disponibles comptent
                non_start_left[n] -= 1

    # --- 3. Minutes : chaque rentrant remplace un titulaire (même poste si possible) ---
    lineups = LineupList()   # v13.5.7
    inj_absent = [set(n for n, ab in absent_of.items() if m in ab) for m in range(n_matches)]   # v13.5.7
    lineups.inj_absent = inj_absent
    lineups.inj_info = dict(inj_info)
    for m in range(n_matches):
        lineup = {n: {"titulaire": True, "entree": None, "sortie": None} for n in started[m]}
        for n, role in started[m].items():             # v11.7.0 : rôle tenu quand il diffère du poste du joueur
            if role != post_of[n]:
                lineup[n]["role"] = role
                lineup[n]["malus"] = off_post_malus(post_of[n], role) or 0   # v13.5.16 : perte de note du joueur hors poste (cf. off_post_malus)
        replaceable = [n for n in started[m] if post_of[n] != "G"]
        subs = list(subs_of[m])
        shuffle(subs)
        # v13.5.7 : VRAIE blessure du moteur survenue dans ce match : le joueur sort blessé (raison « blessure », type et durée conservés) ;
        # un remplaçant blessé sort peu après son entrée ; un titulaire est remplacé à la minute de sa blessure (un gardien, par un autre gardien)
        inj_here = [n for n in inj_k if inj_k[n] == m and (n in started[m] or n in subs)]
        inj_in = {}   # joueur sortant blessé -> minute (le remplaçant entre à cette minute)
        for n in inj_here:
            if n in started[m]:
                inj_in[n] = inj_min.get(n) or max(4, min(88, int(round(gauss(48, 22)))))   # v13.5.19 : minute du moteur si connue
        lo, hi = SUB_MINUTE_RANGE
        # v13.5.0 : minutes de changement logiques (vagues autour de 60'-75', rarement avant 46' ou après 85')
        _minutes = set()
        for _ in range(len(subs)):
            for _try in range(30):
                _m = int(round(gauss(66, 11)))
                _m = max(lo, min(hi, _m))
                if _m not in _minutes:
                    _minutes.add(_m)
                    break
            else:
                _free = [x for x in range(lo, hi + 1) if x not in _minutes]
                if _free:
                    _minutes.add(choice(_free))
        minutes = sorted(_minutes)
        shuffle(minutes)
        # v13.5.7 : un titulaire blessé est remplacé par un remplaçant à la minute de sa blessure (même poste si possible) ; le gardien par un gardien
        subs_left = list(subs)
        pairs = []   # (remplaçant, minute, sortant imposé ou None)
        for n, minute_inj in inj_in.items():
            replaceable = [x for x in replaceable if x != n]
            pool_ = [x for x in subs_left if (post_of[x] == "G") == (post_of[n] == "G")]
            same_ = [x for x in pool_ if post_of[x] == post_of[n]]
            sub_n = (same_ or pool_ or [None])[0]
            if sub_n is None:
                # personne sur le banc pour le remplacer : un joueur disponible, non utilisé dans ce match, entre (jamais un blessé en absence)
                cands_ = [x for x in post_of if x not in started[m] and x not in subs_of[m] and _ok(x, m)
                          and (post_of[x] == "G") == (post_of[n] == "G")]
                same2_ = [x for x in cands_ if post_of[x] == post_of[n]]
                sub_n = (same2_ or cands_ or [None])[0]
            if sub_n is not None:
                if sub_n in subs_left:
                    subs_left.remove(sub_n)
                pairs.append((sub_n, minute_inj, n))
            lineup[n]["sortie"] = minute_inj
        # v13.5.7 : minutes restantes pour les changements ordinaires (celles déjà prises par les blessures sont retirées du tirage)
        minutes_left = [x for x in minutes if x not in {mi for _s, mi, _o in pairs}]
        for n, minute in zip(subs_left, minutes_left):
            pairs.append((n, minute, None))
        for n, minute, forced_out in pairs:
            if forced_out is not None:
                lineup[n] = {"titulaire": False, "entree": minute, "sortie": None}
                continue
            same = [s for s in replaceable if post_of[s] == post_of[n]]
            pool = same or replaceable
            if pool:
                out_n = choice(pool)
                replaceable.remove(out_n)
                lineup[out_n]["sortie"] = minute
                lineup[out_n]["raison"] = "tactique"   # v13.5.7 : plus de « blessure » tirée au sort (cf. plus haut : vraies blessures du moteur)
            lineup[n] = {"titulaire": False, "entree": minute, "sortie": None}
        # v13.5.7 : remplaçant blessé dans le match (entré en jeu) : il ressort peu après son entrée, sans autre changement
        for n in inj_here:
            if n not in inj_in and n in lineup and lineup[n].get("entree"):
                lineup[n]["sortie"] = min(89, lineup[n]["entree"] + randint(3, 25))
        for n in inj_here:
            if n in lineup:
                lineup[n]["raison"] = "blessure"
                lineup[n]["blessure"] = dict(inj_info[n])
        # v13.5.7 : prolongation -- changement supplémentaire (un joueur disponible, non utilisé, remplace un joueur de champ encore sur le terrain)
        if extra_time and m < len(extra_time) and extra_time[m]:
            on_ = [n for n, e in lineup.items() if e.get("sortie") is None and post_of.get(n) != "G" and (e["titulaire"] or e.get("entree"))]
            bench_ = [x for x in post_of if x not in lineup and _ok(x, m) and post_of[x] != "G"]
            if on_ and bench_:
                new_n = choice(bench_)
                same_ = [x for x in on_ if post_of[x] == post_of[new_n]]
                out_n = choice(same_ or on_)
                minute = max(91, min(110, int(round(gauss(98, 5)))))
                lineup[out_n]["sortie"] = minute
                lineup[out_n]["raison"] = "tactique"
                lineup[new_n] = {"titulaire": False, "entree": minute, "sortie": None}
        lineups.append(lineup)
    return lineups


def lineup_minutes(entry):
    """v11.3.2 : minutes réellement jouées dans un match, d'après une entrée de
    build_match_lineups() (titulaire : jusqu'à sa sortie ou 90' ; remplaçant : 90' - minute d'entrée)."""
    if entry["titulaire"]:
        return entry["sortie"] or 90
    # v13.5.3 : un remplaçant expulsé (« sortie » posée par match_detail.discipline) joue jusqu'à son expulsion
    return max(1, (entry.get("sortie") or 90) - (entry["entree"] or 90))


def lineup_totals(lineups):
    """v11.3.2 : ({nom: apparitions}, {nom: titularisations}) relus dans les compositions
    -- la composition étant la vérité, ce sont ces totaux (et non les compteurs d'origine)
    qui doivent alimenter _apps_/_starts_/_min_ une fois les compositions construites."""
    apps, starts = {}, {}
    for lineup in lineups:
        for name, e in lineup.items():
            apps[name] = apps.get(name, 0) + 1
            if e["titulaire"]:
                starts[name] = starts.get(name, 0) + 1
    return apps, starts


# v11.3.3 : ---------------------------------------------------------------
# v11.3.3 : applique les compositions match par match aux compteurs du joueur
# ---------------------------------------------------------------------------
def apply_lineups(squad, lineups, scope):
    """v11.3.3 : réécrit _apps_/_starts_/_min_<scope> de chaque joueur de `squad`
    d'après les compositions construites par build_match_lineups() : la
    composition fait foi (cf. docstring de build_match_lineups), donc la liste
    de matchs affichée sur la fiche joueur, ses « Matchs joués » et son temps de
    jeu restent identiques -- et cohérents avec ceux de ses coéquipiers.
    `_min_<scope>` garde l'unité de simulate_and_store() (titularisations +
    SUB_MINUTES_FACTOR x rentrées) : minutes_share(), les trophées et les
    clean sheets ne sont donc pas décalés. Un joueur absent de toutes les
    compositions repasse à 0 apparition."""
    apps, starts = lineup_totals(lineups)
    for p in squad:
        a, s = apps.get(p.name, 0), starts.get(p.name, 0)
        setattr(p, f"_apps_{scope}", a)
        setattr(p, f"_starts_{scope}", s)
        setattr(p, f"_min_{scope}", s + SUB_MINUTES_FACTOR * (a - s))
