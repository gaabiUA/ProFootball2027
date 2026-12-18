# -*- coding: utf-8 -*-
# v12.3.0 : nouveau module -- les PRÊTS de joueurs.
# v12.4.0 : + COACH FORMATEUR : un club est plus enclin à prêter à un club dont le coach est Formateur ou du MÊME STYLE que le sien (cf. formateur.loan_affinity).
# v12.3.7 : tous les montants (M€) sont arrondis à 2 décimales (0.00) : valeurs stockées dans l'historique des prêts + affichages (cf. _m).
# v12.3.6 : + motif « écarté par le coach » (vétérans / joueurs de valeur en dernière année de contrat qui ne jouent plus) ;
#           + REFUS DU JOUEUR (il peut refuser un prêt qu'il juge dégradant, cf. _player_refuses) ;
#           + TEMPS DE JEU GARANTI (clause d'engagement de l'accueil, indemnité si non tenue, cf. _make_guarantee / _settle_guarantee) ;
#           + option d'achat « potentiel partiel » pour les jeunes prometteurs qui ne sont pas des espoirs stricts (cf. _make_clause).
# v12.3.5 : l'option d'achat n'est plus systématique : selon le motif, l'âge/potentiel du joueur et la taille du club propriétaire
#           (pas d'option / option standard / option au prix du POTENTIEL pour les petits clubs) -- cf. _make_clause.
# v12.3.4 : + GROUPES DE FOOTBALL : les prêts entre clubs d'un même groupe sont facilités (cf. football_groups.py).
# v12.3.2 : + CLAUSE D'ACHAT : au retour de prêt, le club d'accueil peut acheter définitivement le joueur (cf. _buy_decision).
# v12.3.1 : + motif « développement » (jeune à fort potentiel, peu de temps de jeu) + ligne de diagnostic à chaque mercato.
"""
loans.py -- Prêts de joueurs (12.3.0).

Un prêt envoie un joueur jouer une saison dans un autre club, en gardant son club
d'origine (« propriétaire »). Il est décidé À LA FIN du mercato (après le recrutement
des clubs et la complétion d'effectif), pour deux raisons :

  1. « temps_jeu » : un JEUNE (<= LOAN_MAX_AGE_YOUTH ans) qui n'a quasiment pas joué la
     saison précédente (part de minutes < LOW_SHARE) et qui n'est pas titulaire à son
     poste -> il est prêté dans un club où il aura sa chance.
  2. « surplus » : après toutes les étapes du mercato, un coach qui a trop de joueurs à
     un poste (plus de 2 x titulaires + SURPLUS_MARGIN) envoie en prêt les plus jeunes
     puis les moins bons (valeur) de ce poste.

Mécanique :
  - pendant le prêt, `player.club` = club d'accueil : tout le moteur existant (temps de
    jeu, statuts, compositions, stats, numéros, effectif plafonné...) fonctionne donc sans
    changement ; le club propriétaire est gardé dans `player.loan_parent` ;
  - le prêt dure UNE saison : au début du mercato suivant (recall_all) le joueur
    revient chez son propriétaire, AVANT tous les autres mouvements (changement de poste,
    équipes B, fin de contrat, recrutement) -> il redevient un joueur normal du club ;
  - un joueur prêté ne peut pas être transféré, libéré ni retraité pendant son prêt
    (garde de transfert + filtre dans players.player_saison) ;
  - le contrat (contracts.py) reste celui du club propriétaire : pas de frais de prêt ni
    de nouveau contrat (le prêt est gratuit dans cette version) ;
  - destination : un club de niveau inférieur ou égal, hors équipes B et hors famille du
    club d'origine, pas plein (squad_cap), où le joueur peut espérer jouer (son rang de
    valeur à ce poste le place parmi les titulaires, +1 remplaçant de marge) ;
  - un club ne prête pas plus de MAX_OUT_PER_CLUB joueurs ni n'en accueille plus de
    MAX_IN_PER_CLUB ; les capitaines, blessés longue durée, suspendus et joueurs arrivés
    pendant ce mercato ne sont jamais prêtés.

Chaque prêt est tracé dans `player.loan_history` et dans la liste globale
`loan_history` de run_simulation.py (même dict partagé, complété au retour avec le
bilan de la saison : matchs, buts, passes, évolution de valeur).
"""

import random
from collections import Counter

import formateur   # v12.4.0 : coach Formateur (affinité de prêt entre coachs)
import football_groups   # v12.3.4 : groupes multi-clubs (même groupe, rang, réduction de transfert)
import desires   # v12.3.2 : indice de confort (réputation) pour l'envie du joueur de rester
import economy   # v12.3.2 : fonds de l'acheteur
import match
import potential   # v12.3.1 : potentiel (plafond de valeur) pour le motif « développement »
import playing_time
import reserve_teams
import squad_cap

ENABLED = True

# ---- Paramètres ------------------------------------------------------------
LOAN_MAX_AGE_YOUTH = 23      # v12.3.0 : « jeune » (âge au mercato)
LOAN_MAX_AGE_SURPLUS = 29    # v12.3.0 : au-delà, un joueur en surplus n'est pas prêté (cf. libérations du recrutement)
LOW_SHARE = 0.30             # v12.3.0 : sous 30 % de minutes jouées, un jeune manque de temps de jeu
SURPLUS_MARGIN = 1           # v12.3.0 : effectif toléré à un poste = 2 x titulaires + 1
MAX_OUT_PER_CLUB = 4         # v12.3.0 : prêts sortants max par club et par mercato
MAX_IN_PER_CLUB = 3          # v12.3.0 : prêts entrants max par club et par mercato
LEVEL_TOLERANCE = 1.0        # v12.3.0 : niveau du club d'accueil <= niveau du propriétaire x ce coefficient
MIN_LEVEL_RATIO = 0.40       # v12.3.0 : ...et >= niveau du propriétaire x ce coefficient (pas de prêt dans un trop petit club)
RANK_SLACK = 1               # v12.3.0 : l'accueil doit offrir un rang < titulaires + RANK_SLACK à ce poste
LONG_INJURY_MONTHS = 6       # v12.3.0 : blessé au moins 6 mois -> jamais prêté

# v12.3.1 : motif « développement » = jeune À FORT POTENTIEL qui joue peu, prêté là où il sera titulaire pour progresser
DEV_MIN_POTENTIAL = 50       # v12.3.1 : potentiel (plafond de valeur, M€) minimum pour être « prometteur »
DEV_MIN_GROWTH = 1.5         # v12.3.1 : ...et plafond >= valeur actuelle x ce coefficient (marge de progression réelle)
DEV_LOW_SHARE = 0.50         # v12.3.1 : sous 50 % de minutes jouées (seuil plus large que LOW_SHARE : le joueur est prometteur)
# v12.3.1 : les effectifs de fin de mercato sont calés sur le minimum (2 x titulaires par poste) : sans tolérance, aucun
# prêt de jeune non-titulaire n'était possible. Le club peut descendre jusqu'à (minimum - DEPTH_SLACK) à ce poste.
DEPTH_SLACK = 1
# v12.3.1 : STANDING -- un joueur n'est prêté que dans un club de son niveau, jugé POSTE PAR POSTE sur l'effectif d'accueil :
#   - niveau de référence du poste d'accueil = valeur moyenne de ses titulaires à ce poste ;
#   - il doit valoir au moins STANDING_MIN_RATIO x la valeur du joueur (un joueur à 80 M€ ne part pas dans un club dont les
#     titulaires à son poste valent 2 M€) ;
#   - le joueur doit être meilleur (valeur) que au moins PLAY_MIN_PERCENTILE des joueurs de ce poste dans le club d'accueil
#     (il doit pouvoir y jouer) ;
#   - le poste doit exister dans la tactique du coach d'accueil (sinon il ne jouerait jamais).
STANDING_MIN_RATIO = 0.40
STANDING_MAX_RATIO = 1.50   # v12.3.1 : ...et pas plus de 1,5 x la valeur du joueur (sinon il resterait sur le banc)
PLAY_MIN_PERCENTILE = 0.50
# v12.3.2 : ---- CLAUSE D'ACHAT -------------------------------------------------------------------------------
# Chaque prêt porte une option d'achat au prix fixé au départ (valeur du joueur x CLAUSE_MULT). Au RETOUR de prêt (début du
# mercato suivant), le club d'accueil la lève si TOUTES les conditions sont réunies :
#   1. performances : au moins BUY_MIN_MATCHES matchs ET note >= BUY_MIN_NOTE (seuil abaissé à BUY_MIN_NOTE_IF_GAIN si la valeur a augmenté d'au moins 10 %) ;
#   2. envie du joueur pour ce club (tirage : base + régularité + note, divisé si le club est très en dessous de son niveau) ;
#   3. le club propriétaire n'a pas besoin de lui avec son NOUVEAU niveau : il ne serait pas titulaire à son poste chez lui,
#      et le poste reste au-dessus de l'effectif minimum (tolérance DEPTH_SLACK) ;
#   4. le club d'accueil peut l'accueillir : poste dans sa tactique, titulaire chez lui, effectif non plein, fonds suffisants,
#      transfert autorisé ; au plus BUY_MAX_PER_HOST achats par club et par mercato.
BUY_ENABLED = True
CLAUSE_MULT = 1.10           # v12.3.2 : prix de la clause = valeur au départ en prêt x 1,10
BUY_MIN_MATCHES = 20         # v12.3.2 : matchs minimum à l'accueil pour être jugé performant
BUY_MIN_NOTE = 40            # v12.3.2 : note minimum (0-100) de la saison de prêt
BUY_VALUE_GAIN = 1.10        # v12.3.2 : valeur au retour >= valeur au départ x 1,10 -> seuil de note abaissé
BUY_MIN_NOTE_IF_GAIN = 25    # v12.3.2 : note minimum si la valeur a augmenté
BUY_DESIRE_BASE = 0.30       # v12.3.2 : probabilité de base que le joueur veuille rester
BUY_DESIRE_REGULAR = 0.30    # v12.3.2 : + jusqu'à 0,30 selon la régularité (matchs / BUY_FULL_MATCHES)
BUY_FULL_MATCHES = 38
BUY_DESIRE_STAR = 0.20       # v12.3.2 : + 0,20 si la note atteint BUY_STAR_NOTE
BUY_STAR_NOTE = 70
BUY_DESIRE_MAX = 0.90
BUY_REPUTATION_FACTOR = 0.5  # v12.3.2 : x0,5 si le club d'accueil est très en dessous du standing du joueur (cf. desires.MISMATCH_REPUTATION)
BUY_MAX_PER_HOST = 2         # v12.3.2 : achats max par club d'accueil et par mercato
# v12.3.4 : ---- PRÊTS AU SEIN D'UN GROUPE DE FOOTBALL ------------------------------------------------------------
# Un club de groupe (cf. football_groups.py) peut « placer » ses jeunes chez ses clubs frères. Facilités :
#   - plus de départs : MAX_OUT_PER_CLUB + GROUP_EXTRA_OUT, et critères d'entrée assouplis (GROUP_LOW_SHARE, GROUP_DEV_MIN_POTENTIAL)
#     pour des prêts qui ne peuvent aller QUE chez un club du groupe (ils ne se feraient pas sur le marché libre) ;
#   - à l'accueil : fourchette de niveau ignorée, standing assoupli (GROUP_STANDING_*), une place d'accueil de plus ;
#     le joueur doit toujours pouvoir JOUER (poste dans la tactique, titulaire/remplaçant utile) ;
#   - choix du club : GROUP_PREFERENCE de chances de choisir un club du groupe quand l'un d'eux convient, et poids
#     football_groups.BOOST_TEMPS_JEU_GROUPE sinon ;
#   - clause d'achat : prix réduit du pourcentage du groupe (football_groups.transfer_price), envie de rester + GROUP_BUY_DESIRE_BONUS.
GROUP_EXTRA_OUT = 2
GROUP_LOW_SHARE = 0.55
GROUP_DEV_LOW_SHARE = 0.70
GROUP_DEV_MIN_POTENTIAL = 25
GROUP_EXTRA_IN = 1
GROUP_STANDING_MIN_RATIO = 0.15
GROUP_STANDING_MAX_RATIO = 2.50
GROUP_PREFERENCE = 0.70
GROUP_BUY_DESIRE_BONUS = 0.25
# v12.3.5 : ---- QUELS PRÊTS ONT UNE OPTION D'ACHAT, ET À QUEL PRIX ? ------------------------------------------------------
# Un club n'accorde pas une option sur n'importe qui :
#   - chance qu'un prêt comporte une option, selon le motif : on vend plus volontiers un surplus qu'un jeune à développer ;
#   - « ESPOIR » (jeune à développer : <= PROSPECT_MAX_AGE ans, potentiel >= PROSPECT_MIN_POTENTIAL et >= PROSPECT_MIN_GROWTH x
#     sa valeur) : un club qui n'est PAS petit le garde (jamais d'option) ; un PETIT club (niveau sous la médiane des clubs
#     avec effectif, SMALL_CLUB_PERCENTILE) ne le vend qu'au prix de son POTENTIEL (x POTENTIAL_CLAUSE_MULT) ;
#   - sinon option standard : valeur x CLAUSE_MULT.
#   Réduction de groupe (football_groups.transfer_price) appliquée au prix final si les deux clubs sont du même groupe.
OPTION_PROB = {"surplus": 0.85, "temps_jeu": 0.60, "developpement": 0.30, "ecarte": 0.80}   # v12.3.6 : + écarté
PROSPECT_MAX_AGE = 21
PROSPECT_MIN_POTENTIAL = 50
PROSPECT_MIN_GROWTH = 3.0
POTENTIAL_CLAUSE_MULT = 1.0
SMALL_CLUB_PERCENTILE = 0.65
DEV_MAX_AGE = 22             # v12.3.1 : âge maximum d'un prêt de développement

# v12.3.6 : ---- OPTION « POTENTIEL PARTIEL » -----------------------------------------------------------------------
# Avant : seul un « espoir » strict (<= 21 ans, potentiel >= 3 x valeur) avait une option au prix du potentiel ; un jeune à
# FORT potentiel mais déjà valorisé (ex. valeur 49 M€, potentiel 78 M€ : 78 < 3 x 49) retombait sur l'option STANDARD
# (valeur x 1,10 = 54 M€), très en dessous de ce qu'il vaudra. Désormais, un jeune « prometteur » (profil du motif
# développement : <= DEV_MAX_AGE ans, potentiel >= DEV_MIN_POTENTIAL et >= DEV_MIN_GROWTH x valeur) qui n'est pas un espoir strict
# a une option à mi-chemin entre le prix standard et son potentiel : standard + (potentiel - standard) x PROMISING_BLEND.
# Mettre PROMISING_BLEND = 0 pour retrouver exactement le comportement de la 12.3.5.
PROMISING_BLEND = 0.5

# v12.3.6 : ---- JOUEURS ÉCARTÉS PAR LE COACH (vétérans, stars en fin de contrat) ---------------------------------------
# Motif « ecarte » : un joueur qui n'est pas titulaire à son poste ET qui ne joue (presque) plus est prêté, même au-delà de
# LOAN_MAX_AGE_SURPLUS. Deux profils :
#   - vétéran : VET_MIN_AGE à VET_MAX_AGE ans, moins de VET_LOW_SHARE de minutes ;
#   - joueur de valeur (>= VET_STAR_MIN_VALUE M€, 24 ans ou plus) en DERNIÈRE année de contrat (contrat_restant <= 1) qui joue
#     moins de VET_LAST_YEAR_SHARE : le club le place plutôt que de le voir partir libre.
VET_MIN_AGE = 30
VET_MAX_AGE = 35
VET_LOW_SHARE = 0.35
VET_STAR_MIN_VALUE = 25
VET_CONTRACT_LAST_YEAR = 1
VET_LAST_YEAR_SHARE = 0.55
VET_MAX_PER_CLUB = 1         # au plus 1 joueur « écarté » prêté par club et par mercato

# v12.3.6 : ---- REFUS DU JOUEUR ------------------------------------------------------------------------------------
# Une fois le club d'accueil trouvé, le joueur peut REFUSER le prêt (tirage). Probabilité de base selon le motif (un jeune
# qui veut jouer refuse rarement ; un joueur écarté ou en surplus plus souvent), + REFUSE_MISMATCH si le club d'accueil est
# très en dessous de son standing (même repère que l'option d'achat : desires.confort_index / MISMATCH_REPUTATION), puis :
#   x REFUSE_WANTS_TO_PLAY si le joueur joue presque jamais (il veut des minutes), x REFUSE_GROUP_FACTOR au sein d'un groupe
#   (le groupe le rassure), x REFUSE_GUARANTEE_FACTOR si l'accueil lui garantit du temps de jeu.
# Après un refus, le club cherche une autre destination (jusqu'à MAX_REFUSALS refus) ; sinon le joueur reste.
REFUSAL_ENABLED = True
REFUSE_BASE = {"developpement": 0.03, "temps_jeu": 0.08, "surplus": 0.20, "ecarte": 0.30}
REFUSE_MISMATCH = 0.35
REFUSE_WANTS_TO_PLAY_SHARE = 0.15
REFUSE_WANTS_TO_PLAY = 0.60
REFUSE_GROUP_FACTOR = 0.50
REFUSE_GUARANTEE_FACTOR = 0.50
REFUSE_MAX = 0.90
MAX_REFUSALS = 2

# v12.3.6 : ---- TEMPS DE JEU GARANTI -------------------------------------------------------------------------------
# Le club d'accueil peut s'engager à faire de lui un TITULAIRE. Il ne le promet que s'il le serait réellement (rang < titulaires à
# son poste). Engagement : au moins GUARANTEE_MIN_START_SHARE x (matchs du club) titularisations sur la saison.
#   - pendant le prêt : bonus de score de sélection (playing_time.selection_score) -> le coach le fait jouer ;
#   - au retour : promesse non tenue (et joueur pas blessé longtemps) -> l'accueil verse une indemnité au propriétaire
#     (GUARANTEE_PENALTY_PCT x valeur au départ, dans la limite de ses fonds) ; le joueur, déçu, a moins envie de rester
#     (GUARANTEE_BROKEN_DESIRE_FACTOR) ; promesse tenue -> envie de rester + GUARANTEE_BUY_DESIRE_BONUS.
# (Le moteur simule la saison d'un bloc : il n'y a pas de point de contrôle en cours de saison, donc pas de retour anticipé.)
GUARANTEE_ENABLED = True
GUARANTEE_PROB = {"developpement": 0.70, "temps_jeu": 0.50, "ecarte": 0.40, "surplus": 0.15}
GUARANTEE_GROUP_BONUS = 0.20
GUARANTEE_MIN_START_SHARE = 0.50
GUARANTEE_SELECTION_BONUS = 4.0
GUARANTEE_PENALTY_PCT = 0.10
GUARANTEE_INJURY_EXEMPT_MONTHS = 3
GUARANTEE_BUY_DESIRE_BONUS = 0.10
GUARANTEE_BROKEN_DESIRE_FACTOR = 0.50

MOTIFS = {
    "temps_jeu": "Manque de temps de jeu",
    "surplus": "Surplus à son poste",
    "developpement": "Développement (jeune à fort potentiel)",   # v12.3.1
    "ecarte": "Écarté par le coach",   # v12.3.6
}

_NON_CLUBS = ("Libre", "Retraite", "Suspendu")


# ---- Utilitaires -----------------------------------------------------------
# v12.3.7 : format d'affichage d'un montant en M€ : toujours 2 décimales (évite 20.400000000000002 ou 49.1)
def _m(x):
    try:
        return f"{float(x):.2f}"
    except (TypeError, ValueError):
        return str(x)


def is_on_loan(p):
    """v12.3.0 : True si le joueur est actuellement prêté."""
    return getattr(p, "loan_parent", None) is not None


def owner_club(p):
    """v12.3.0 : club propriétaire (le club d'origine si prêté, sinon le club actuel)."""
    return getattr(p, "loan_parent", None) or p.club


def _loan_guard(player, to_club):
    """v12.3.0 : garde de transfert -- un joueur prêté ne change pas de club tant que dure son prêt."""
    return is_on_loan(player)


match.register_player_transfer_guard(_loan_guard)


# v12.3.4 (correctif) : un joueur ACHETÉ par option d'achat ne peut plus être transféré avant le mercato suivant (pas de
# revente immédiate : l'achat se fait en tout premier, avant le recrutement des clubs, dont la règle « un seul transfert par
# joueur et par saison » ne le voyait pas). Le verrou tombe tout seul quand le libellé de saison change (début du mercato suivant).
def is_option_locked(p):
    """True si `p` a été acheté par option d'achat DANS CE MERCATO (cf. recall_all) : intransférable jusqu'au suivant."""
    lab = getattr(p, "_option_achat_saison", None)
    return lab is not None and lab == getattr(p, "_season_label", None)


def _option_lock_guard(player, to_club):
    """v12.3.4 (correctif) : garde de transfert central (filet de sécurité ; les modules de transfert filtrent aussi en amont)."""
    return is_option_locked(player)


match.register_player_transfer_guard(_option_lock_guard)


def _level(club):
    return (club.atq + club.defense) / 2


def _share(p):
    """v12.3.0 : part de temps de jeu CLUB de la saison écoulée (0-1) ; None si inconnue."""
    s = playing_time.minutes_share(p)
    if s is not None:
        return s
    apps, n = getattr(p, "_apps_club", None), getattr(p, "_n_matches_club", 0)
    if apps is None or not n or n <= 0:
        return None
    return min(1.0, apps / n)


def _moved_this_mercato(p, season_label):
    th = getattr(p, "transfer_history", None)
    return bool(th) and th[-1].get("saison") == season_label


def _can_be_loaned(p, season_label):
    if p.club in _NON_CLUBS or is_on_loan(p):
        return False
    if getattr(p, "_national_filler", False):
        return False
    if reserve_teams.is_reserve(p.club):
        return False
    if getattr(p, "captain_role", None) in ("C", "VC"):
        return False
    if getattr(p, "injured_months", 0) >= LONG_INJURY_MONTHS:
        return False
    if getattr(p, "suspension", 0) > 0:
        return False
    if _moved_this_mercato(p, season_label):
        return False
    return True


# ---- Retour de prêt (début de mercato) --------------------------------------
def has_option(entry):
    """v12.3.5 : le prêt comporte-t-il une option d'achat ? (`clause` = None -> aucune ; entrée SANS la clé `clause`, c.-à-d.
    prêt d'avant la 12.3.2, -> option standard calculée à la volée, comme avant)."""
    return "clause" not in entry or entry["clause"] is not None


def _clause_price(entry):
    """v12.3.2 : prix de l'option d'achat (M€) d'un prêt ; prêts d'avant la 12.3.2 : valeur au départ x CLAUSE_MULT.
    v12.3.5 : None si le prêt n'a PAS d'option (cf. has_option)."""
    if not has_option(entry):
        return None
    c = entry.get("clause")
    if c is None:
        c = round((entry.get("valeur") or 0) * CLAUSE_MULT, 2)
    return c


def _is_prospect(p, pot):
    """v12.3.5 : jeune à développer (cf. PROSPECT_*)."""
    return p.age <= PROSPECT_MAX_AGE and pot >= PROSPECT_MIN_POTENTIAL and pot >= p.valeur * PROSPECT_MIN_GROWTH


# v12.3.6 : jeune « prometteur » (profil du motif développement), pas forcément un espoir strict
def _is_promising(p, pot):
    return p.age <= DEV_MAX_AGE and pot >= DEV_MIN_POTENTIAL and pot >= p.valeur * DEV_MIN_GROWTH


def _make_clause(p, motif, parent, host, pot, small_cut, level):
    """v12.3.5 : (prix de l'option d'achat en M€ ou None, type) pour un prêt qui démarre. type : None (aucune option) /
    "standard" (valeur x CLAUSE_MULT) / "potentiel" (prix du potentiel : petit club qui prête un espoir)."""
    prospect = _is_prospect(p, pot)
    small = level.get(parent, 0) <= small_cut
    if prospect and not small:
        return None, None            # un club établi garde ses espoirs
    if random.random() >= OPTION_PROB.get(motif, 0.5):
        return None, None            # ce prêt n'a tout simplement pas d'option
    if prospect:                     # petit club : l'espoir se paie à son potentiel (jamais moins que le prix standard)
        price, kind = max(pot * POTENTIAL_CLAUSE_MULT, p.valeur * CLAUSE_MULT), "potentiel"
    elif PROMISING_BLEND > 0 and _is_promising(p, pot):
        # v12.3.6 : jeune prometteur qui n'est pas un espoir strict -> prix à mi-chemin entre le standard et le potentiel
        base = p.valeur * CLAUSE_MULT
        price, kind = base + max(pot - base, 0) * PROMISING_BLEND, "potentiel_partiel"
    else:
        price, kind = p.valeur * CLAUSE_MULT, "standard"
    return football_groups.transfer_price(host, parent, round(price, 2)), kind


def _buy_decision(p, entry, parent, host, club_list, club_idx, post_values, incoming_buys, why):
    """v12.3.2 : le club d'accueil `host` lève-t-il l'option d'achat de `p` (déjà revenu chez `parent`) ?
    Renvoie (prix, probabilité d'envie) si oui, sinon None (la raison est comptée dans `why`)."""
    post = p.post.abrv
    # v12.3.5 : pas d'option d'achat sur ce prêt -> rien à lever
    if not has_option(entry):
        why["sans option d'achat"] += 1
        return None
    # 1) performances de la saison de prêt
    matchs, note = entry.get("matchs"), entry.get("note")
    gain = (p.valeur >= (entry.get("valeur") or 0) * BUY_VALUE_GAIN)
    if matchs is None or matchs < BUY_MIN_MATCHES or (note or 0) < (BUY_MIN_NOTE_IF_GAIN if gain else BUY_MIN_NOTE):
        why["performances insuffisantes"] += 1
        return None
    # 3) le propriétaire n'a pas besoin de lui avec son nouveau niveau
    tit = match._post_titulaires(parent, post)
    if sum(1 for v in post_values.get((parent, post), ()) if v > p.valeur) < tit:
        why["propriétaire en a besoin"] += 1
        return None
    if len(post_values.get((parent, post), ())) - 1 < match.min_squad_depth(parent, post) - DEPTH_SLACK:
        why["effectif minimum du propriétaire"] += 1
        return None
    # 4) l'accueil peut l'accueillir
    if host not in club_idx or reserve_teams.is_reserve(host):
        why["accueil introuvable"] += 1
        return None
    if incoming_buys.get(host, 0) >= BUY_MAX_PER_HOST:
        why["quota d'achats de l'accueil"] += 1
        return None
    if not _host_uses_post(host, post):
        why["poste absent de la tactique"] += 1
        return None
    tit_h = match._post_titulaires(host, post)
    if sum(1 for v in post_values.get((host, post), ()) if v > p.valeur) >= tit_h:
        why["pas titulaire à l'accueil"] += 1
        return None
    if squad_cap.is_full(host) or match.transfer_blocked(parent, host, p):
        why["transfert impossible"] += 1
        return None
    prix = _clause_price(entry)
    # v12.3.5 : pas de commission d'agents entre clubs d'un même groupe (comme dans match.transfert) -> même calcul que le vrai transfert
    commission = 0 if football_groups.same_group(parent, host) else economy.commission_for(prix)
    if not economy.can_afford(host, prix + commission):
        why["fonds insuffisants"] += 1
        return None
    # 2) envie du joueur pour ce club
    prob = BUY_DESIRE_BASE + BUY_DESIRE_REGULAR * min(1.0, matchs / BUY_FULL_MATCHES)
    if (note or 0) >= BUY_STAR_NOTE:
        prob += BUY_DESIRE_STAR
    if football_groups.same_group(parent, host):   # v12.3.4 : au sein d'un groupe, il reste plus volontiers
        prob += GROUP_BUY_DESIRE_BONUS
    # v12.3.6 : promesse de temps de jeu tenue -> il reste plus volontiers ; non tenue -> beaucoup moins
    if entry.get("garantie"):
        if entry.get("garantie_respectee") is True:
            prob += GUARANTEE_BUY_DESIRE_BONUS
        elif entry.get("garantie_respectee") is False:
            prob *= GUARANTEE_BROKEN_DESIRE_FACTOR
    prob = min(prob, BUY_DESIRE_MAX)
    idx_host = club_idx[host]
    if idx_host > desires.confort_index(p.valeur, club_list) + desires.MISMATCH_REPUTATION:
        prob *= BUY_REPUTATION_FACTOR
    if random.random() >= prob:
        why["le joueur ne veut pas rester"] += 1
        return None
    return prix, round(prob, 2)


# ---- v12.3.6 : temps de jeu garanti, refus du joueur ------------------------------------------------------
def _make_guarantee(p, motif, parent, host, post_values):
    """v12.3.6 : le club d'accueil `host` garantit-il du temps de jeu à `p` ? Renvoie un dict (engagement) ou None.
    Il ne s'engage que s'il en ferait réellement un titulaire à son poste (rang < titulaires)."""
    if not GUARANTEE_ENABLED:
        return None
    post = p.post.abrv
    rank = sum(1 for v in post_values.get((host, post), ()) if v > p.valeur)
    if rank >= match._post_titulaires(host, post):
        return None
    prob = GUARANTEE_PROB.get(motif, 0.0) + (GUARANTEE_GROUP_BONUS if football_groups.same_group(parent, host) else 0.0)
    if random.random() >= prob:
        return None
    return {"titularisations_min": GUARANTEE_MIN_START_SHARE, "penalite_pct": GUARANTEE_PENALTY_PCT}


def _settle_guarantee(p, entry, host, parent):
    """v12.3.6 : au retour de prêt, vérifie la promesse de temps de jeu (titularisations / matchs du club). Non tenue (et joueur
    pas blessé longtemps) -> indemnité de l'accueil au propriétaire. Renseigne entry['garantie_respectee'] / ['indemnite']."""
    g = entry.get("garantie")
    if not g:
        return
    starts, n = entry.get("titularisations"), getattr(p, "_n_matches_club", 0)
    if starts is None or not n:
        return   # saison non évaluable : ni tenue ni rompue
    kept = starts >= g["titularisations_min"] * n or getattr(p, "injured_months", 0) >= GUARANTEE_INJURY_EXEMPT_MONTHS
    entry["garantie_respectee"] = bool(kept)
    if kept:
        return
    amount = round((entry.get("valeur") or 0) * g["penalite_pct"], 2)
    try:   # l'économie ne doit jamais bloquer le mercato : sans contexte financier, la promesse est rompue sans indemnité
        amount = round(min(amount, max(economy.get_balance(host), 0)), 2)
        economy.credit(host, -amount, "Indemnité de prêt (temps de jeu non garanti)", player=p.name)
        economy.credit(parent, amount, "Indemnité de prêt reçue (temps de jeu non garanti)", player=p.name)
    except Exception:
        amount = 0
    entry["indemnite"] = amount
    print(f"{host} n'a pas tenu sa promesse de temps de jeu envers {p.name} ({starts} titularisations en {n} matchs) : "
          f"indemnité de {_m(amount)} M€ à {parent}")   # v12.3.7


def _player_refuses(p, motif, parent, host, club_idx, club_list, guarantee):
    """v12.3.6 : le joueur refuse-t-il ce prêt ? Renvoie (refus, probabilité)."""
    if not REFUSAL_ENABLED:
        return False, 0.0
    prob = REFUSE_BASE.get(motif, 0.10)
    if club_idx.get(host, 0) > desires.confort_index(p.valeur, club_list) + desires.MISMATCH_REPUTATION:
        prob += REFUSE_MISMATCH   # club très en dessous de son standing : prêt jugé dégradant
    s = _share(p)
    if s is not None and s < REFUSE_WANTS_TO_PLAY_SHARE:
        prob *= REFUSE_WANTS_TO_PLAY   # il ne joue presque pas : il veut des minutes
    if football_groups.same_group(parent, host):
        prob *= REFUSE_GROUP_FACTOR
    if guarantee:
        prob *= REFUSE_GUARANTEE_FACTOR
    prob = min(prob, REFUSE_MAX)
    return random.random() < prob, prob


def recall_all(plist, season_label, history=None, club_list=None, best_transfert=None):
    """v12.3.0 : à appeler EN TOUT PREMIER dans le mercato : chaque joueur prêté revient
    chez son club propriétaire. Complète l'entrée d'historique avec le bilan de la
    saison de prêt. Renvoie le nombre de retours.
    v12.3.2 : si `club_list` est fourni, le club d'accueil peut ensuite LEVER L'OPTION D'ACHAT (cf. _buy_decision) :
    le joueur est alors vendu définitivement au club d'accueil (transfert payant, motif « option_achat »)."""
    n = 0
    returned = []   # v12.3.2 : (joueur, accueil, propriétaire, entrée) -- messages et achats traités après le retour de TOUS les prêts
    for p in plist:
        parent = getattr(p, "loan_parent", None)
        if parent is None:
            continue
        host = p.club
        entry = (getattr(p, "loan_history", None) or [None])[-1]
        # Bilan de la saison de prêt (dernière ligne de season_history si c'est bien l'accueil).
        if entry is not None and entry.get("retour") is None:
            last = p.season_history[-1] if getattr(p, "season_history", None) else None
            if last and last.get("club") == host:
                entry["matchs"] = last.get("matchs_joues")
                entry["buts"] = last.get("buts")
                entry["passes"] = last.get("passes_decisives")
                entry["note"] = last.get("note")
                entry["titularisations"] = last.get("titularisations")   # v12.3.6 : sert à vérifier le temps de jeu garanti
            entry["valeur_retour"] = round(p.valeur, 2)   # v12.3.7 : arrondi 0.00
            entry["retour"] = season_label
            _settle_guarantee(p, entry, host, parent)   # v12.3.6 : promesse de temps de jeu tenue ? sinon indemnité
        p._loan_guarantee_bonus = 0.0   # v12.3.6 : fin du bonus de sélection lié à la garantie
        p.loan_parent = None
        p.loan_returned = season_label
        if host in _NON_CLUBS:
            # Cas dégradé (ne devrait pas arriver) : le joueur n'est plus chez l'accueil -> rien à rapatrier.
            continue
        squad_cap.on_move(host, parent)
        p.club = parent
        n += 1
        returned.append((p, host, parent, entry))

    # v12.3.2 : option d'achat -- après le retour de tous les prêts (les effectifs des propriétaires sont alors à jour)
    bought, why, incoming_buys = [], Counter(), {}
    club_idx = {}
    if club_list is not None and BUY_ENABLED and returned:
        club_idx = {c.nom: i for i, c in enumerate(club_list)}
        post_values = {}
        for q in plist:
            if q is not None and q.club not in _NON_CLUBS:
                post_values.setdefault((q.club, q.post.abrv), []).append(q.valeur)
    for p, host, parent, entry in returned:
        decision = None
        # v12.5.0 : un prêt vers une équipe U21 n'a pas d'option d'achat (l'U21 n'est pas dans club_list)
        if club_idx and entry is not None and host in club_idx:
            decision = _buy_decision(p, entry, parent, host, club_list, club_idx, post_values, incoming_buys, why)
        if decision is not None:
            prix, prob = decision
            # v12.3.7 : montants affichés avec 2 décimales (0.00)
            print(f"{p.name} : {host} lève l'option d'achat ({_m(prix)} M€) après son prêt de {parent} "
                  f"({entry.get('matchs')} matchs, {entry.get('buts') or 0} buts, note {entry.get('note')}, envie de rester {round(prob * 100)} %)")
            match.transfert(p, club_idx[host], 3, club_list, motif="option_achat", prix_final=prix)
            if p.club == host:   # l'achat a bien eu lieu (sinon : fonds / blocage de dernière minute -> simple retour)
                p._option_achat_saison = getattr(p, "_season_label", None) or season_label   # v12.3.4 (correctif) : verrou anti-revente
                entry["achat"] = True
                entry["prix"] = prix
                entry["envie"] = prob
                incoming_buys[host] = incoming_buys.get(host, 0) + 1
                _vals = post_values.get((parent, p.post.abrv), [])   # le propriétaire perd ce joueur : effectif à jour pour les achats suivants
                if p.valeur in _vals:
                    _vals.remove(p.valeur)
                bought.append(entry)
                if best_transfert is not None and prix > 25:
                    best_transfert.append((prix, p.name, host, parent, "option_achat"))
                print("↓↓↓")
                continue
        if entry is not None and entry.get("matchs") is not None:
            print(f"{p.name} revient de prêt à {parent} ({host} : {entry['matchs']} matchs, "
                  f"{entry.get('buts', 0)} buts, valeur {_m(entry['valeur'])} -> {_m(p.valeur)} M€)")   # v12.3.1 : valeur arrondie (affichage) ; v12.3.7 : 0.00
        else:
            print(f"{p.name} revient de prêt à {parent} (prêté à {host})")
        print("↓↓↓")
    # v12.3.2 : ligne de diagnostic des options d'achat (à chaque mercato où des prêts se terminent)
    if returned:
        n_sans = why.pop("sans option d'achat", 0)   # v12.3.5 : comptés à part (pas une vraie « décision » de refus)
        raisons = ", ".join(f"{k} x{v}" for k, v in why.most_common()) or "—"
        print(f"[Options d'achat {season_label}] {len(returned)} prêts terminés ({n_sans} sans option d'achat) ; "
              f"achetés : {len(bought)} ({_m(sum(e['prix'] for e in bought))} M€) ; refusés : {raisons}")   # v12.3.7 : 0.00
    return n


# ---- Décision des prêts (fin de mercato) -------------------------------------
def _plan_club(club_name, squad, season_label, stats=None):
    """v12.3.0 : [(joueur, motif)] que `club_name` veut envoyer en prêt (max MAX_OUT_PER_CLUB).
    v12.3.1 : `stats` (Counter, optionnel) accumule les chiffres du diagnostic.
    v12.3.4 : renvoie [(joueur, motif, groupe_seul)] ; `groupe_seul` = prêt autorisé uniquement vers un club du même
    groupe de football (critères assouplis, cf. GROUP_*)."""
    if stats is None:
        stats = Counter()
    # v12.3.4 : le club appartient-il à un groupe avec au moins un autre club (hors équipes B) ?
    has_group = any(not reserve_teams.is_reserve(m) for m in football_groups.group_members(club_name))
    by_post = {}
    for p in squad:
        by_post.setdefault(p.post.abrv, []).append(p)
    out = []
    vets_n = 0   # v12.3.6 : joueurs « écartés » déjà retenus pour ce club
    for post, group in by_post.items():
        tit = match._post_titulaires(club_name, post)
        ranked = sorted(group, key=lambda x: x.valeur, reverse=True)
        rank_of = {id(p): i for i, p in enumerate(ranked)}
        remaining = len(group)
        chosen = []
        # 1) surplus : les plus jeunes d'abord, puis les moins bons
        surplus = len(group) - (2 * tit + SURPLUS_MARGIN)
        if surplus > 0:
            cands = [p for p in group
                     if rank_of[id(p)] >= tit and p.age <= LOAN_MAX_AGE_SURPLUS and _can_be_loaned(p, season_label)]
            cands.sort(key=lambda p: (0 if p.age <= LOAN_MAX_AGE_YOUTH else 1, p.valeur, p.age))
            for p in cands[:surplus]:
                chosen.append((p, "surplus", False))
                remaining -= 1
        # 2) jeunes sans temps de jeu (sans descendre sous l'effectif minimum du poste)
        taken = {id(c[0]) for c in chosen}
        for p in sorted(group, key=lambda x: x.valeur):
            if id(p) in taken or p.age > LOAN_MAX_AGE_YOUTH:
                continue
            s = _share(p)
            # v12.3.1 : « développement » = jeune prometteur (potentiel élevé ET marge de progression) qui joue peu
            pot = potential.ensure(p)
            is_dev = (p.age <= DEV_MAX_AGE and pot >= DEV_MIN_POTENTIAL and pot >= p.valeur * DEV_MIN_GROWTH
                      and s is not None and s < DEV_LOW_SHARE)
            is_low = s is not None and s < LOW_SHARE
            # v12.3.4 : critères assouplis pour un club de groupe -> prêt réservé aux clubs du groupe
            group_only = False
            if not (is_dev or is_low) and has_group and s is not None:
                if (p.age <= DEV_MAX_AGE and pot >= GROUP_DEV_MIN_POTENTIAL and s < GROUP_DEV_LOW_SHARE):
                    is_dev, group_only = True, True
                elif s < GROUP_LOW_SHARE:
                    is_low, group_only = True, True
            if not (is_dev or is_low):
                continue
            stats["jeunes_peu_joues"] += 1   # v12.3.1 : diagnostic
            if rank_of[id(p)] < tit:
                stats["ecartes_titulaire"] += 1
                continue
            if not _can_be_loaned(p, season_label):
                stats["ecartes_non_pretable"] += 1
                continue
            # v12.3.1 : tolérance DEPTH_SLACK sur l'effectif minimum du poste
            if remaining - 1 < match.min_squad_depth(club_name, post) - DEPTH_SLACK:
                stats["ecartes_effectif_min"] += 1
                continue
            chosen.append((p, "developpement" if is_dev else "temps_jeu", group_only))   # v12.3.1 : motif selon le profil
            remaining -= 1
        # v12.3.6 : 3) vétérans / joueurs de valeur en dernière année de contrat, écartés par le coach
        taken = {id(c[0]) for c in chosen}
        for p in sorted(group, key=lambda x: x.valeur, reverse=True):
            if vets_n >= VET_MAX_PER_CLUB:
                break
            if id(p) in taken or p.age <= LOAN_MAX_AGE_YOUTH or p.age > VET_MAX_AGE or rank_of[id(p)] < tit:
                continue
            s = _share(p)
            if s is None:
                continue
            contrat = getattr(p, "contrat_restant", None)
            veteran = p.age >= VET_MIN_AGE and s < VET_LOW_SHARE
            last_year = (contrat is not None and contrat <= VET_CONTRACT_LAST_YEAR
                         and p.valeur >= VET_STAR_MIN_VALUE and s < VET_LAST_YEAR_SHARE)
            if not (veteran or last_year):
                continue
            stats["ecartes_coach"] += 1
            if not _can_be_loaned(p, season_label):
                stats["ecartes_coach_non_pretable"] += 1
                continue
            if remaining - 1 < match.min_squad_depth(club_name, post) - DEPTH_SLACK:
                stats["ecartes_coach_effectif_min"] += 1
                continue
            chosen.append((p, "ecarte", False))
            remaining -= 1
            vets_n += 1
        out.extend(chosen)
    # priorité aux surplus, puis (v12.3.1) aux prêts de développement (meilleur potentiel d'abord), puis aux moins bons ; plafonné
    out.sort(key=lambda t: (0 if t[1] == "surplus" else 1 if t[1] == "developpement" else 2,
                            -potential.ensure(t[0]) if t[1] == "developpement" else t[0].valeur))
    max_out = MAX_OUT_PER_CLUB + (GROUP_EXTRA_OUT if has_group else 0)   # v12.3.4 : plus de départs pour un club de groupe
    stats["prevus_hors_plafond"] += max(0, len(out) - max_out)
    return out[:max_out]


def _host_uses_post(club_name, post):
    """v12.3.1 : True si la tactique du club d'accueil comporte au moins une place à ce poste
    (sans tactique enregistrée : schéma fixe 4-3-3, comme match._post_titulaires)."""
    slots = match.club_tactic_slots(club_name)
    if slots is None:
        return playing_time.POST_SLOTS.get(post, 1) > 0
    return slots.get(post, 0) > 0


def _find_destination(p, parent, real_clubs, level, incoming, post_values, why=None, need_starter=False, group_only=False, exclude=()):
    """v12.3.1 : `why` (Counter, optionnel) compte les clubs écartés par critère ; `need_starter` impose un
    club où le joueur serait titulaire (prêt de développement)."""
    if why is None:
        why = Counter()
    parent_lvl = level[parent]
    post = p.post.abrv
    cands, weights, in_group = [], [], []   # v12.3.4 : in_group = le candidat appartient au groupe du club propriétaire
    in_affine = []   # v12.4.0 : le coach d'accueil est Formateur ou du même style que celui du prêteur
    for c in real_clubs:
        n = c.nom
        if n == parent or n not in level or n in exclude:   # v12.3.6 : exclude = clubs déjà refusés par le joueur
            continue
        if reserve_teams.same_family(parent, n):
            why["même famille"] += 1
            continue
        # v12.3.4 : club frère (même groupe de football) -> conditions assouplies ci-dessous
        # v12.3.4 : les refus d'un club frère sont comptés à part (préfixe « groupe : ») pour le diagnostic
        sibling = football_groups.same_group(parent, n)
        if group_only and not sibling:
            continue
        if incoming.get(n, 0) >= MAX_IN_PER_CLUB + (GROUP_EXTRA_IN if sibling else 0) or squad_cap.is_full(n):
            why[("groupe : " if sibling else "") + "accueil plein"] += 1
            continue
        lvl = level[n]
        if not sibling and (lvl > parent_lvl * LEVEL_TOLERANCE or lvl < parent_lvl * MIN_LEVEL_RATIO):   # v12.3.4 : ignoré entre clubs frères
            why[("groupe : " if sibling else "") + "niveau hors fourchette"] += 1
            continue
        if match.transfer_blocked(parent, n, p):
            why[("groupe : " if sibling else "") + "transfert bloqué"] += 1
            continue
        # v12.3.1 : le poste doit exister dans la tactique du club d'accueil
        if not _host_uses_post(n, post):
            why[("groupe : " if sibling else "") + "poste absent de la tactique"] += 1
            continue
        tit = match._post_titulaires(n, post)
        vals = post_values.get((n, post), ())
        rank = sum(1 for v in vals if v > p.valeur)
        if rank >= tit + RANK_SLACK:
            why[("groupe : " if sibling else "") + "pas de temps de jeu"] += 1
            continue
        if need_starter and rank >= tit:   # v12.3.1 : développement -> titulaire assuré obligatoire
            why[("groupe : " if sibling else "") + "pas titulaire"] += 1
            continue
        # v12.3.1 : standing du poste d'accueil (valeur moyenne de ses titulaires) vs valeur du joueur
        ref = sum(sorted(vals, reverse=True)[:max(tit, 1)]) / max(min(tit, len(vals)), 1) if vals else 0
        # v12.3.4 : bornes de standing plus larges entre clubs frères
        if ref < p.valeur * (GROUP_STANDING_MIN_RATIO if sibling else STANDING_MIN_RATIO):
            why[("groupe : " if sibling else "") + "standing trop bas"] += 1
            continue
        if ref > p.valeur * (GROUP_STANDING_MAX_RATIO if sibling else STANDING_MAX_RATIO):
            why[("groupe : " if sibling else "") + "standing trop haut"] += 1
            continue
        # v12.3.1 : le joueur doit être meilleur que PLAY_MIN_PERCENTILE des joueurs du poste à l'accueil
        if vals and sum(1 for v in vals if v < p.valeur) < PLAY_MIN_PERCENTILE * len(vals):
            why[("groupe : " if sibling else "") + "pas assez bon pour ce poste"] += 1
            continue
        cands.append(c)
        in_group.append(sibling)
        # v12.4.0 : affinité entre coachs (accueil dirigé par un Formateur, ou coach du même style que le prêteur)
        affinity_mult, affine = formateur.loan_affinity(parent, n)
        in_affine.append(affine)
        # v12.3.1 : poids = standing du poste (carré : on privilégie nettement les clubs proches du niveau du joueur)
        ratio = min(max(ref / max(p.valeur, 1), 0.05), 1.5)
        # v12.3.4 : boost de groupe (même valeur que le boost « temps de jeu » de players.py)
        weights.append(ratio * ratio * (3 if rank < tit else 1) * (football_groups.BOOST_TEMPS_JEU_GROUPE if sibling else 1) * affinity_mult)   # v12.4.0 : x affinity_mult (coachs Formateur / même style)
    if not cands:
        return None
    # v12.3.4 : si un club frère convient, on le choisit en priorité (GROUP_PREFERENCE) ; sinon tirage pondéré sur tous
    if any(in_group) and random.random() < GROUP_PREFERENCE:
        idx = [i for i, g in enumerate(in_group) if g]
        return random.choices([cands[i] for i in idx], weights=[weights[i] for i in idx], k=1)[0]
    # v12.4.0 : un prêteur Formateur choisit d'abord parmi les accueils « affines » (coach Formateur / même style) qui conviennent
    if formateur.is_formateur_club(parent) and any(in_affine) and random.random() < formateur.LOAN_AFFINITY_PREFERENCE:
        idx = [i for i, a in enumerate(in_affine) if a]
        return random.choices([cands[i] for i in idx], weights=[weights[i] for i in idx], k=1)[0]
    return random.choices(cands, weights=weights, k=1)[0]


def run(plist, club_list, season_label, history=None):
    """v12.3.0 : décide et applique les prêts de fin de mercato. Renvoie la liste des
    nouvelles entrées d'historique (dicts, aussi ajoutées à `history` si fournie)."""
    if not ENABLED:
        return []
    real_clubs = [c for c in club_list if not reserve_teams.is_reserve(c.nom)]
    level = {c.nom: _level(c) for c in real_clubs}
    by_club = {}
    for p in plist:
        if p is not None and p.club not in _NON_CLUBS and p.club in level:
            by_club.setdefault(p.club, []).append(p)
    post_values = {}
    for cname, squad in by_club.items():
        for p in squad:
            post_values.setdefault((cname, p.post.abrv), []).append(p.valeur)

    # v12.3.5 : niveau en dessous duquel un club est « petit » (médiane des clubs qui ont un effectif)
    _lv = sorted(level[c] for c in by_club)
    small_cut = _lv[int(len(_lv) * SMALL_CLUB_PERCENTILE)] if _lv else 0
    # Ordre aléatoire entre clubs pour ne pas favoriser les premiers de la liste pour les places d'accueil.
    club_names = list(by_club.keys())
    random.shuffle(club_names)
    club_idx = {c.nom: i for i, c in enumerate(club_list)}   # v12.3.6 : rang des clubs (refus du joueur)
    incoming = {}
    made = []
    # v12.3.1 : compteurs du diagnostic
    stats, no_dest, planned = Counter(), Counter(), Counter()
    for cname in club_names:
        for p, motif, group_only in _plan_club(cname, by_club[cname], season_label, stats):
            planned[motif] += 1
            if group_only:
                stats["prevus_groupe_seul"] += 1   # v12.3.4 : diagnostic
            why = Counter()
            # v12.3.6 : recherche d'un accueil, garantie éventuelle de temps de jeu, puis REFUS possible du joueur (autre accueil ensuite)
            excluded, garantie, dest = set(), None, None
            for _try in range(1 + MAX_REFUSALS):
                dest = _find_destination(p, cname, real_clubs, level, incoming, post_values, why,
                                         need_starter=(motif == "developpement"), group_only=group_only, exclude=excluded)
                if dest is None:
                    break
                garantie = _make_guarantee(p, motif, cname, dest.nom, post_values)
                refuse, prob_refus = _player_refuses(p, motif, cname, dest.nom, club_idx, club_list, garantie)
                if not refuse:
                    break
                excluded.add(dest.nom)
                stats["refus_joueur"] += 1
                if not hasattr(p, "loan_refusals") or p.loan_refusals is None:
                    p.loan_refusals = []
                p.loan_refusals.append({"saison": season_label, "de": cname, "vers": dest.nom, "motif": motif})
                # v12.3.7 : montants affichés avec 2 décimales (0.00)
                print(f"{p.name} ({p.age} ans, {_m(p.valeur)} M€) refuse un prêt de {cname} à {dest.nom} "
                      f"({MOTIFS.get(motif, motif)}, refus {round(prob_refus * 100)} %)")
                print("↓↓↓")
                dest, garantie = None, None
            if dest is None:
                if excluded:
                    stats["refus_sans_accueil"] += 1   # v12.3.6 : le joueur a refusé tous les accueils proposés -> il reste
                else:
                    no_dest[motif] += 1   # v12.3.1
                if why:
                    stats["raison:" + why.most_common(1)[0][0]] += 1
                continue
            pot = potential.ensure(p)
            clause, clause_type = _make_clause(p, motif, cname, dest.nom, pot, small_cut, level)   # v12.3.5
            stats["option_" + (clause_type or "aucune")] += 1
            entry = {
                "saison": season_label, "joueur": p.name, "de": cname, "vers": dest.nom,
                "motif": motif, "age": p.age, "poste": p.post.nom, "valeur": round(p.valeur, 2),   # v12.3.7 : arrondi 0.00
                "potentiel": round(potential.ensure(p), 2),   # v12.3.1 ; v12.3.7 : arrondi 0.00
                # v12.3.2 : prix de l'option d'achat (M€), fixé au départ en prêt
                # v12.3.4 : réduit du pourcentage du groupe si le club d'accueil est dans le même groupe de football
                # v12.3.5 : None = pas d'option d'achat sur ce prêt ; clause_type : standard / potentiel / None
                "clause": clause, "clause_type": clause_type,
                "groupe": football_groups.group_of(cname) if football_groups.same_group(cname, dest.nom) else None,
                "retour": None, "matchs": None, "buts": None, "passes": None, "note": None,
                "valeur_retour": None,
                # v12.3.6 : temps de jeu garanti (None = pas de garantie) ; titularisations / respect / indemnité complétés au retour
                "garantie": garantie, "titularisations": None, "garantie_respectee": None, "indemnite": None,
            }
            if not hasattr(p, "loan_history") or p.loan_history is None:
                p.loan_history = []
            p.loan_history.append(entry)
            p.loan_parent = cname
            p.loan_since = season_label
            p._loan_guarantee_bonus = GUARANTEE_SELECTION_BONUS if garantie else 0.0   # v12.3.6 : lu par playing_time.selection_score
            if garantie:
                stats["garanties"] += 1
            squad_cap.on_move(cname, dest.nom)
            p.club = dest.nom
            incoming[dest.nom] = incoming.get(dest.nom, 0) + 1
            post_values.setdefault((dest.nom, p.post.abrv), []).append(p.valeur)
            made.append(entry)
            if entry["groupe"]:
                stats["crees_groupe"] += 1   # v12.3.4 : diagnostic
            if history is not None:
                history.append(entry)
            # v12.3.7 : montants affichés avec 2 décimales (0.00)
            print(f"{p.name} ({p.age} ans, {p.post.abrv}, {_m(p.valeur)} M€) est prêté par {cname} à {dest.nom} "
                  f"pour la saison ({MOTIFS.get(motif, motif)})"
                  + (f" [groupe {entry['groupe']}]" if entry["groupe"] else "")   # v12.3.4
                  + (" [temps de jeu garanti]" if garantie else ""))   # v12.3.6
            print("↓↓↓")
    if made:
        print(f"[Prêts {season_label}] {len(made)} prêts "
              f"({sum(1 for e in made if e['motif'] == 'temps_jeu')} manque de temps de jeu, "
              f"{sum(1 for e in made if e['motif'] == 'developpement')} développement, "   # v12.3.1
              f"{sum(1 for e in made if e['motif'] == 'surplus')} surplus de poste, "
              f"{sum(1 for e in made if e['motif'] == 'ecarte')} écartés par le coach) ; "   # v12.3.6
              f"{stats['garanties']} avec temps de jeu garanti, {stats['refus_joueur']} refus de joueur ; options d'achat : "
              f"{stats['option_standard']} standard, {stats['option_potentiel_partiel']} potentiel partiel, {stats['option_potentiel']} au prix du potentiel, "
              f"{stats['option_aucune']} sans option")   # v12.3.5
    # v12.3.1 : ligne de diagnostic, affichée à CHAQUE mercato (même sans prêt) pour comprendre ce qui limite les prêts
    raisons = ", ".join(f"{k[7:]} x{v}" for k, v in stats.most_common() if k.startswith("raison:")) or "—"
    print(f"[Prêts diagnostic {season_label}] {sum(len(v) for v in by_club.values())} joueurs dans {len(by_club)} clubs ; "
          f"jeunes peu utilisés : {stats['jeunes_peu_joues']} (écartés : {stats['ecartes_titulaire']} titulaires, "
          f"{stats['ecartes_non_pretable']} non prêtables, {stats['ecartes_effectif_min']} effectif minimum) ; "
          f"prévus : {sum(planned.values())} (surplus {planned['surplus']}, développement {planned['developpement']}, "
          f"temps de jeu {planned['temps_jeu']}, écartés {planned['ecarte']}) ; refus de joueur : {stats['refus_joueur']} "
          f"(sans accueil après refus : {stats['refus_sans_accueil']}) ; sans club d'accueil : {sum(no_dest.values())} (raisons : {raisons}) ; "
          f"créés : {len(made)} dont {stats['crees_groupe']} au sein d'un groupe (prêts réservés au groupe prévus : {stats['prevus_groupe_seul']})")   # v12.3.4
    return made
