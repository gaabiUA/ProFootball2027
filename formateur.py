# -*- coding: utf-8 -*-
# v12.4.0 : NOUVEAU MODULE -- le COACH FORMATEUR (style de coaching « Formateur »).
# v12.11.0 : + NIVEAUX du Formateur : la progression dépend désormais de la NOTE du coach (cf. FORMATEUR_LEVELS, formateur_level, gain_multiplier).
"""
formateur.py — Coach « Formateur » (12.4.0).

Un coach au style « Formateur » (table coach_styles, colonne coach.style) :

  1. joue des tactiques OFFENSIVES (cf. FORMATEUR_TACTICS : elles sont ajoutées au
     style_pool de ces tactiques au chargement, aucune modif de la base requise) ;
  2. fait PROGRESSER ses joueurs plus vite : le gain de valeur de la saison (bonus de
     saison de Player.stats + croissance annuelle de Player.aging) est multiplié par
       - GAIN_MULT_STARTER (x1,20) pour un TITULAIRE INDISCUTABLE de son club,
       - GAIN_MULT_OTHER   (x1,05) pour tous les autres joueurs de l'effectif.
     Le plafond de potentiel (potential.py) reste la limite absolue. Les BAISSES de valeur
     ne sont jamais modifiées ;
  (v12.11.0 : ces multiplicateurs dépendent désormais du NIVEAU du Formateur, donc de la NOTE du coach : cf. FORMATEUR_LEVELS)
  3. fait plus jouer les JEUNES (cf. coach_profile_youth : profil « youth » élevé, et un
     bonus d'âge qui s'étend jusqu'à YOUTH_AGE_LIMIT ans) ;
  4. recrute MOINS de joueurs âgés (cf. FORMATEUR_MAX_RECRUIT_AGE) et fait confiance à son
     équipe B (cf. B_TRUST_PROB / B_PROMO_MARGIN) -- futur centre de formation : point
     d'extension unique = club_recruitment._academy_can_cover ;
  5. prête plus volontiers ses joueurs à un club dont le coach est lui aussi Formateur, ou
     du même style que le coach prêteur (cf. loan_affinity, utilisé par loans.py).

Module VOLONTAIREMENT AUTONOME (aucun import de match / players / loans...), comme
playing_time.py : du duck-typing sur Player / Coach, pour éviter tout import circulaire.
Le registre {club: style du coach en poste} est rempli par match.Club.maj_lvl() à chaque
intersaison (même principe que match._CLUB_TACTIC_SLOTS : indexé par NOM de club, car le
moteur recrée des Club « jetables » un peu partout).
"""

from random import uniform

# ---------------------------------------------------------------------------
# Réglages (tout ce qui se calibre est ici)
# ---------------------------------------------------------------------------

ENABLED = True                    # v12.4.0 : False = le style « Formateur » n'a plus aucun effet particulier

FORMATEUR_STYLE = "Formateur"     # v12.4.0 : nom du style dans coach_styles

# v12.4.0 : tactiques OFFENSIVES jouées par un Formateur (en plus de ce que dit déjà la base :
# le 3-5-2). Noms exacts de coach_tactics ; un nom absent de la base est simplement ignoré.
FORMATEUR_TACTICS = ("4-4-2 classique", "4-4-2 losange", "4-2-4", "3-4-3")

# v12.4.0 : ---- progression de valeur ----
# v12.11.0 : GAIN_MULT_STARTER / GAIN_MULT_OTHER ne servent plus (remplacés par FORMATEUR_LEVELS), gardés pour mémoire
GAIN_MULT_STARTER = 1.20          # v12.4.0 : +20 % de gain de valeur pour un titulaire indiscutable
GAIN_MULT_OTHER = 1.05            # v12.4.0 : +5 % pour les autres joueurs de l'effectif
STARTER_STATUS = 4                # v12.4.0 : playing_time.INDISCUTABLE (valeur recopiée : pas d'import)

# v12.11.0 : ---- NIVEAUX du Formateur (selon la note du coach, 1-100) ----
# v12.11.0 : chaque ligne = (note minimale, nom du niveau, multiplicateur titulaire indiscutable, multiplicateur autres joueurs).
# v12.11.0 : le niveau retenu est le DERNIER dont la note minimale est <= note du coach. Le niveau 3 reprend exactement les
# v12.11.0 : valeurs historiques de la 12.4.0 (x1,20 / x1,05). Les BAISSES de valeur ne sont jamais modifiées.
FORMATEUR_LEVELS = (
    (0,  "Apprenti",  1.05, 1.00),   # v12.11.0 : niveau 1 : note < 55
    (55, "Confirmé",  1.12, 1.02),   # v12.11.0 : niveau 2 : 55-69
    (70, "Expert",    1.20, 1.05),   # v12.11.0 : niveau 3 : 70-77 (= comportement 12.4.0 -> 12.10.x)
    (78, "Maître",    1.30, 1.08),   # v12.11.0 : niveau 4 : 78-84
    (85, "Légende",   1.40, 1.12),   # v12.11.0 : niveau 5 : 85+
)
DEFAULT_COACH_NOTE = 70           # v12.11.0 : note supposée si elle est inconnue (ancien checkpoint) -> niveau 3, comme avant la 12.11.0

# v12.4.0 : ---- jeunes en priorité (lus par playing_time.coach_profile / _age_term) ----
MIN_YOUTH = 0.60                  # v12.4.0 : « youth » du profil tiré dans [MIN_YOUTH, 1.0] (autres coachs : [-1, 1])
YOUTH_AGE_LIMIT = 24              # v12.4.0 : le bonus « jeune » court jusqu'à 24 ans (23 pour les autres coachs)

# v12.4.0 : ---- recrutement (lu par club_recruitment.py) ----
FORMATEUR_MAX_RECRUIT_AGE = 28    # v12.4.0 : un Formateur ne recrute pas au-dessus de cet âge...
OLD_FALLBACK_PROB = 0.20          # v12.4.0 : ...sauf 1 fois sur 5 quand aucun jeune ne convient (« moins », pas « jamais »)
# v12.4.0 : probabilité qu'un besoin soit laissé à l'équipe B quand elle a un joueur capable de le combler,
# selon le palier du besoin (1 = nouvelle star, 2 = doublure d'avenir, 3 = succession).
B_TRUST_PROB = {1: 0.35, 2: 0.75, 3: 0.85}
B_COVER_MAX_AGE = 22              # v12.4.0 : joueur de B éligible : 22 ans ou moins...
B_COVER_NOTE_MARGIN = 8           # v12.4.0 : ...et note >= moyenne du poste en A - 8
B_PROMO_MARGIN = 0                # v12.4.0 : promotion B -> A : note > moyenne de A (au lieu de + PROMO_MARGIN=2) (reserve_teams.py)

# v12.4.0 : ---- prêts (lus par loans.py) ----
LOAN_FORMATEUR_HOST_BOOST = 3.0   # v12.4.0 : poids x3 d'un accueil dirigé par un Formateur (tout prêteur confondu : il fait progresser)
LOAN_SAME_STYLE_BOOST = 2.0       # v12.4.0 : poids x2 d'un accueil dont le coach a le MÊME style que celui du prêteur
LOAN_AFFINITY_PREFERENCE = 0.60   # v12.4.0 : un prêteur Formateur choisit d'abord (60 %) parmi les accueils « affines » qui conviennent

# ---------------------------------------------------------------------------
# Registre {nom de club: style du coach en poste}
# ---------------------------------------------------------------------------
_CLUB_COACH_STYLE = {}
# v12.11.0 : registre {nom de club: note du coach en poste} (même principe que _CLUB_COACH_STYLE ; rempli par match.Club.maj_lvl())
_CLUB_COACH_NOTE = {}


def set_club_coach_style(club_name, style):
    """v12.4.0 : enregistre (ou retire, si style est None) le style du coach en poste dans ce club.
    Appelé par match.Club.maj_lvl() à chaque intersaison."""
    if style:
        _CLUB_COACH_STYLE[club_name] = style
    else:
        _CLUB_COACH_STYLE.pop(club_name, None)


# v12.11.0 : AJOUT -- registre des notes de coach et calcul du niveau du Formateur
def set_club_coach_note(club_name, note):
    """v12.11.0 : enregistre (ou retire, si note est None) la note du coach en poste dans ce club.
    Appelé par match.Club.maj_lvl() à chaque intersaison, juste après set_club_coach_style."""
    if note is None:
        _CLUB_COACH_NOTE.pop(club_name, None)
    else:
        _CLUB_COACH_NOTE[club_name] = note


# v12.11.0 : AJOUT
def club_coach_note(club_name):
    """v12.11.0 : note du coach en poste dans ce club (DEFAULT_COACH_NOTE si inconnue)."""
    return _CLUB_COACH_NOTE.get(club_name, DEFAULT_COACH_NOTE)


# v12.11.0 : AJOUT
def formateur_level(note):
    """v12.11.0 : (numéro de niveau 1..5, nom, mult. titulaire, mult. autres) d'un Formateur de cette note."""
    try:
        note = float(note)
    except (TypeError, ValueError):
        note = DEFAULT_COACH_NOTE
    idx = 0
    for k, (mini, _nom, _ms, _mo) in enumerate(FORMATEUR_LEVELS):
        if note >= mini:
            idx = k
    _mini, nom, m_starter, m_other = FORMATEUR_LEVELS[idx]
    return idx + 1, nom, m_starter, m_other


# v12.11.0 : AJOUT
def club_formateur_level(club_name):
    """v12.11.0 : niveau du Formateur en poste dans ce club, ou None si le coach n'est pas Formateur."""
    if not is_formateur_club(club_name):
        return None
    return formateur_level(club_coach_note(club_name))


# v12.11.0 : AJOUT
def club_level_label(club_name):
    """v12.11.0 : libellé court pour les rapports, ex. « Formateur Maître (niv. 4) » ; None si pas Formateur."""
    lvl = club_formateur_level(club_name)
    return None if lvl is None else f"Formateur {lvl[1]} (niv. {lvl[0]})"


def club_coach_style(club_name):
    """v12.4.0 : style du coach en poste dans ce club, ou None."""
    return _CLUB_COACH_STYLE.get(club_name)


def is_formateur_style(style):
    """v12.4.0 : ce nom de style est-il « Formateur » (insensible à la casse / aux espaces) ?"""
    return bool(style) and str(style).strip().casefold() == FORMATEUR_STYLE.casefold()


def is_formateur_coach(coach):
    """v12.4.0 : ce coach (objet Coach, duck-typing) est-il un Formateur ?"""
    return ENABLED and coach is not None and is_formateur_style(getattr(coach, "style", None))


def is_formateur_club(club_name):
    """v12.4.0 : le coach en poste dans ce club est-il un Formateur ?"""
    return ENABLED and is_formateur_style(_CLUB_COACH_STYLE.get(club_name))


# ---------------------------------------------------------------------------
# Tactiques offensives du Formateur
# ---------------------------------------------------------------------------

def patch_tactic_pools(tactics):
    """v12.4.0 : ajoute « Formateur » au style_pool des tactiques offensives FORMATEUR_TACTICS
    (dict `tactics` de match.tactics_search, modifié en place). Une tactique sans style_pool
    (None = ouverte à tous les styles) est laissée telle quelle. Idempotent."""
    for name in FORMATEUR_TACTICS:
        t = tactics.get(name)
        if t is None or t.get("style_pool") is None:
            continue
        t["style_pool"] = set(t["style_pool"]) | {FORMATEUR_STYLE}
    return tactics


def ensure_style(styles):
    """v12.4.0 : filet de sécurité pour une base non migrée : si coach_styles ne contient pas
    « Formateur » (mais contient d'autres styles), on l'ajoute, sans effet de match (les effets
    de progression sont dans ce module, pas dans la base). `styles` = match._COACH_STYLES."""
    if styles and FORMATEUR_STYLE not in {s for s in styles}:
        styles[FORMATEUR_STYLE] = {
            "description": "Fait confiance aux jeunes et les fait progresser.", "weight": 8,
            "atq_mod": 0, "def_mod": 0, "cup_mod": 0, "big_match_mod": 0,
            "injury_mod": 0, "captain_mod": 0, "pen_mod": 0,
        }
    return styles


# ---------------------------------------------------------------------------
# Progression de valeur
# ---------------------------------------------------------------------------

# v12.11.0 : MODIFIÉ -- le multiplicateur dépend maintenant du NIVEAU du Formateur (note du coach) au lieu de valeurs fixes
def gain_multiplier(player):
    """v12.4.0 : multiplicateur (>= 1) du GAIN de valeur de la saison d'un joueur selon le coach de
    son club. v12.11.0 : si le coach est Formateur, le multiplicateur dépend de son NIVEAU (cf. FORMATEUR_LEVELS,
    donc de sa note) : valeur « titulaire indiscutable » du niveau si le joueur est titulaire indiscutable de son club,
    valeur « autres » du niveau sinon (de x1,05/x1,00 au niveau 1 à x1,40/x1,12 au niveau 5). x1,00 sans coach Formateur.
    Un joueur en prêt compte pour son club d'ACCUEIL (player.club), qui est celui qui le fait jouer."""
    if not ENABLED:
        return 1.0
    club = getattr(player, "club", None)
    if not is_formateur_club(club):
        return 1.0
    # v12.11.0 : niveau du Formateur en poste (note du coach)
    _num, _nom, m_starter, m_other = formateur_level(club_coach_note(club))
    if getattr(player, "club_status", None) == STARTER_STATUS:
        return m_starter   # v12.11.0 : était GAIN_MULT_STARTER fixe
    return m_other         # v12.11.0 : était GAIN_MULT_OTHER fixe


# ---------------------------------------------------------------------------
# Profil du coach (jeunes)
# ---------------------------------------------------------------------------

def enforce_youth_profile(coach):
    """v12.4.0 : un Formateur a toujours un profil « youth » >= MIN_YOUTH (même pour un coach dont
    le profil a déjà été tiré avant la 12.4.0). Appelé par playing_time.coach_profile."""
    if is_formateur_coach(coach) and getattr(coach, "style_youth", 0.0) < MIN_YOUTH:
        coach.style_youth = uniform(MIN_YOUTH, 1.0)
    return coach


# ---------------------------------------------------------------------------
# Prêts
# ---------------------------------------------------------------------------

def loan_affinity(owner_club, host_club):
    """v12.4.0 : multiplicateur de poids d'un club d'accueil pour un prêt, d'après les coachs.
    Plus fort entre deux coachs de même style ; un accueil Formateur est de toute façon
    recherché (il fait progresser). 1.0 si aucun coach n'est connu. Renvoie (poids, affine)
    où `affine` dit si l'accueil fait partie des destinations préférées du prêteur."""
    if not ENABLED:
        return 1.0, False
    host_style = _CLUB_COACH_STYLE.get(host_club)
    if not host_style:
        return 1.0, False
    owner_style = _CLUB_COACH_STYLE.get(owner_club)
    mult, affine = 1.0, False
    if is_formateur_style(host_style):
        mult *= LOAN_FORMATEUR_HOST_BOOST
        affine = True
    if owner_style and str(owner_style).strip().casefold() == str(host_style).strip().casefold():
        # même style (y compris Formateur -> Formateur, qui cumule les deux bonus)
        mult *= LOAN_SAME_STYLE_BOOST
        affine = True
    return mult, affine
