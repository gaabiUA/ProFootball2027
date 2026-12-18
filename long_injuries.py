# -*- coding: utf-8 -*-
# v12.10.0 : nouveau module -- BLESSURES DE LONGUE DURÉE et impact sur la progression (surtout des jeunes).
#
# Avant la 12.10.0, la seule blessure vraiment longue du catalogue (match.INJURY_TYPES) était la rupture des ligaments
# croisés (poids 2 sur ~164, soit ~1 % des blessures, elles-mêmes déjà rares) : pratiquement aucune blessure longue par
# saison. De plus, un joueur absent plus de 30 % de la saison échappait à toute pénalité de progression
# (potential.PT_MIN_AVAIL) : se blesser longtemps ne coûtait rien à un jeune en pleine croissance.
#
# Ce module apporte :
#   1. Un catalogue de blessures LONGUES (tendon d'Achille, fracture ouverte tibia-péroné, croisés compliqués,
#      cartilage du genou, pubalgie chronique, hernie discale) tirées par un jet DÉDIÉ (roll), indépendant du jet de
#      blessure ordinaire de Player.blessure().
#   2. Une définition commune : est « de longue durée » toute blessure d'au moins LONG_MATCHES matchs manqués
#      (~6 mois, cohérent avec les seuils de 6 mois de captaincy / loans / playing_time), y compris les croisés
#      du catalogue historique.
#   3. Un malus de PROGRESSION (growth_factor) bien plus lourd pour les jeunes, qui s'étale sur la saison de la
#      blessure puis sur 1 à 2 saisons de convalescence (retour progressif à la normale).
#   4. Pour les plus jeunes, un risque de séquelle sur le POTENTIEL (plafond) : un très grave blessé à 18 ans peut
#      ne jamais atteindre le niveau qu'on lui promettait.
#
# Tout est piloté par les constantes ci-dessous ; ENABLED = False restaure le comportement de la 12.9.x.

from random import random, randint, choices, uniform

ENABLED = True

# ---- définition ----
LONG_MATCHES = 26            # v12.10.0 : matchs manqués à partir desquels une blessure est « de longue durée » (~6 mois)
VERY_LONG_MATCHES = 45       # v12.10.0 : au-delà : convalescence plus longue (une saison de plus)

# ---- fréquence du jet dédié (par joueur et par saison) ----
LONG_BASE_CHANCE = 0.007     # v12.10.0 : 0,7 % par saison, avant modulation par l'âge / la fragilité / le coach
# v12.10.0 : (âge maximum exclu, multiplicateur). Les très jeunes sont moins exposés (moins de minutes, moins de charge),
# les vétérans davantage -- mais ce sont les jeunes qui paient le plus cher en progression (cf. AGE_PROGRESS_FACTOR).
_AGE_CHANCE_MULT = ((19, 0.6), (22, 0.8), (26, 1.0), (30, 1.2), (99, 1.5))

# ---- catalogue (mêmes clés que match.INJURY_TYPES, + durées en MATCHS manqués) ----
LONG_INJURY_TYPES = (
    {"nom": "Rupture du tendon d'Achille", "zone": "Cheville", "tier": "très grave",
     "duree": (30, 48), "cout_match": 2.0, "sequelle": (10, 22), "fragilite": 8, "poids": 3},
    {"nom": "Fracture ouverte du tibia-péroné", "zone": "Jambe", "tier": "très grave",
     "duree": (40, 62), "cout_match": 2.3, "sequelle": (15, 30), "fragilite": 10, "poids": 1},
    {"nom": "Rupture des ligaments croisés compliquée (ménisque)", "zone": "Genou", "tier": "très grave",
     "duree": (48, 75), "cout_match": 2.4, "sequelle": (20, 35), "fragilite": 12, "poids": 2},
    {"nom": "Lésion du cartilage du genou", "zone": "Genou", "tier": "grave",
     "duree": (28, 42), "cout_match": 2.0, "sequelle": (8, 18), "fragilite": 7, "poids": 3},
    {"nom": "Pubalgie chronique opérée", "zone": "Bassin / Aine", "tier": "grave",
     "duree": (26, 38), "cout_match": 1.8, "sequelle": (5, 12), "fragilite": 6, "poids": 3},
    {"nom": "Hernie discale", "zone": "Dos / Tronc", "tier": "grave",
     "duree": (26, 40), "cout_match": 1.8, "sequelle": (6, 15), "fragilite": 6, "poids": 2},
)

# ---- progression : facteur multiplicatif de la croissance (1.0 = aucune pénalité) ----
# v12.10.0 : (âge à la blessure maximum exclu, facteur de la saison de la blessure). Plus le joueur est jeune, plus la
# blessure freine sa croissance (il perd des mois de développement au moment où il progresse le plus). Après 30 ans la
# croissance est de toute façon nulle (cf. match.Player.aging) : aucune pénalité de progression, seulement la valeur.
AGE_PROGRESS_FACTOR = ((19, 0.20), (22, 0.30), (25, 0.45), (28, 0.70), (30, 0.90), (99, 1.00))
# v12.10.0 : convalescence = part de la pénalité encore appliquée à chaque saison suivante (1.0 = pénalité pleine)
_RECOVERY_STAGES = (1.0, 0.50, 0.25)

# ---- potentiel (plafond) : séquelle sur le plafond des jeunes très gravement blessés ----
CEILING_MAX_AGE = 23         # v12.10.0 : au-delà, le plafond n'est jamais touché
CEILING_HIT_CHANCE = {"très grave": 0.40, "grave": 0.15}   # v12.10.0 : probabilité par blessure, selon la gravité
CEILING_LOSS_PCT = (0.03, 0.10)                            # v12.10.0 : fraction du plafond perdue (3 à 10 %)


def _lookup(table, age):
    """v12.10.0 : valeur du premier palier dont la borne (exclue) dépasse l'âge."""
    for borne, val in table:
        if age < borne:
            return val
    return table[-1][1]


def is_long(duree_matchs):
    """v12.10.0 : True si une blessure de `duree_matchs` matchs est « de longue durée »."""
    return ENABLED and (duree_matchs or 0) >= LONG_MATCHES


def roll(p, inj_total=0):
    """v12.10.0 : jet DÉDIÉ de blessure longue (en plus du jet ordinaire de Player.blessure).
    `inj_total` = style du coach (injury_mod, %) + fragilité accumulée, comme pour le jet ordinaire.
    Pas de nouveau jet si le joueur est déjà en longue indisponibilité (pas d'empilement)."""
    if not ENABLED:
        return False
    if getattr(p, "injury_matches_out", 0) >= LONG_MATCHES:
        return False
    chance = LONG_BASE_CHANCE * _lookup(_AGE_CHANCE_MULT, getattr(p, "age", 25))
    chance *= max(0.05, 1 + inj_total / 100)
    return random() < chance


def draw_type():
    """v12.10.0 : tire un type de blessure longue, pondéré par 'poids'."""
    return choices(LONG_INJURY_TYPES, weights=[t["poids"] for t in LONG_INJURY_TYPES], k=1)[0]


def register(p, injury_type, duree_matchs):
    """v12.10.0 : appelé par Player.blessure() juste après le tirage d'une blessure. Si elle est de longue durée :
    pose l'état de convalescence (p.long_injury) et, pour un jeune, tente une séquelle sur le plafond.
    Renvoie un dict (à fusionner dans l'entrée d'historique) ou {} si la blessure n'est pas de longue durée."""
    if not is_long(duree_matchs):
        return {}
    age = getattr(p, "age", 25)
    base = _lookup(AGE_PROGRESS_FACTOR, age)
    # v12.10.0 : durée très longue -> une saison de convalescence supplémentaire
    stages = len(_RECOVERY_STAGES) if duree_matchs >= VERY_LONG_MATCHES else len(_RECOVERY_STAGES) - 1
    ancien = getattr(p, "long_injury", None)
    if ancien and ancien.get("base", 1.0) < base:
        base = ancien["base"]            # la pire pénalité en cours est conservée
    p.long_injury = {"base": base, "age": age, "stage": 0, "stages": max(stages, (ancien or {}).get("stages", 0) - (ancien or {}).get("stage", 0))}

    plafond_perdu = 0
    if age <= CEILING_MAX_AGE:
        chance = CEILING_HIT_CHANCE.get(injury_type.get("tier"), 0.0)
        if random() < chance:
            plafond_perdu = _hit_ceiling(p)
    return {"longue_duree": True, "plafond_perdu": plafond_perdu}


def _hit_ceiling(p):
    """v12.10.0 : retire 3 à 10 % du plafond (jamais sous la valeur actuelle ni sous 1). Renvoie les points perdus."""
    import potential   # import local : potential importe academy/formateur, on évite tout cycle à l'import
    plafond = potential.ensure(p)
    perte = int(round(plafond * uniform(*CEILING_LOSS_PCT)))
    nouveau = max(1, int(round(p.valeur)), plafond - perte)
    nouveau = min(nouveau, plafond)
    p.plafond = nouveau
    return plafond - nouveau


def growth_factor(p):
    """v12.10.0 : facteur (0..1) multiplié à la progression de la saison (gain de valeur de stats() et croissance
    d'aging()) d'un joueur en blessure longue / convalescence. 1.0 si aucun état."""
    if not ENABLED:
        return 1.0
    etat = getattr(p, "long_injury", None)
    if not etat:
        return 1.0
    base = etat.get("base", 1.0)
    stage = min(etat.get("stage", 0), len(_RECOVERY_STAGES) - 1)
    # v12.10.0 : la pénalité (1 - base) s'estompe au fil des saisons de convalescence
    return max(0.0, min(1.0, 1.0 - (1.0 - base) * _RECOVERY_STAGES[stage]))


def end_of_season(p):
    """v12.10.0 : à appeler une fois par joueur et par saison, APRÈS aging() : avance d'un cran la convalescence
    (ou efface l'état quand elle est terminée)."""
    etat = getattr(p, "long_injury", None)
    if not etat:
        return
    etat["stage"] = etat.get("stage", 0) + 1
    # v12.10.0 : « stages » = nombre total de saisons pénalisées (saison de la blessure comprise)
    if etat["stage"] >= etat.get("stages", 1):
        p.long_injury = None


def status_label(p):
    """v12.10.0 : libellé court pour les rapports (None si le joueur n'est pas concerné)."""
    etat = getattr(p, "long_injury", None)
    if not etat:
        return None
    return "Blessure de longue durée" if etat.get("stage", 0) == 0 else "Convalescence (progression freinée)"
