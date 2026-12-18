# -*- coding: utf-8 -*-
# v12.2.0 : nouveau module -- potentiel max de valeur (« plafond ») des joueurs.
#
# Chaque joueur a un attribut `plafond` : la valeur marchande maximale (M€) qu'il
# pourra atteindre dans sa carrière, entre 1 et MAX_POTENTIAL (250).
#
#   * Joueur généré par le moteur (regen, jeune d'équipe B, complément...) :
#     tirage aléatoire de plus en plus rare à mesure que la valeur monte
#     (loi exponentielle tronquée) -> 250 est exceptionnel.
#   * Joueur déjà présent dans profootball.db (non créé par le moteur) :
#       - 30 ans ou plus : son plafond = sa valeur actuelle ;
#       - moins de 30 ans : plafond de départ = sa valeur actuelle, auquel s'ajoute
#         (30 - âge) x un facteur 1..10 (10 très rare) ; jamais > 250.
#   * Le plafond bride la croissance de la valeur (cf. match.Player.aging) et la
#     croissance elle-même suit le plafond : moins linéaire (stagnations, bonds).
#
# Les sauvegardes (checkpoints) créées avant la 12.2.0 n'ont pas d'attribut
# `plafond` : ensure() le calcule à la volée avec la règle des joueurs de la BD.

from random import random, randint, choices, uniform
from math import log, ceil
import formateur   # v12.4.0 : coach Formateur (multiplicateur de gain de valeur)
import academy   # v12.9.0 : centre de formation (échelle et plancher du tirage de plafond des jeunes)

MAX_POTENTIAL = 250          # v12.2.0 : plafond absolu
MIN_POTENTIAL = 10           # v12.2.0 : plancher du tirage « moteur » (avant ajustement)
GEN_SCALE = 28               # v12.2.0 : échelle de la loi exponentielle (↑ = potentiels élevés moins rares)
PEAK_AGE = 30                # v12.2.0 : âge de pic (joueurs de champ)
PEAK_AGE_GK = 35             # v12.2.0 : âge de pic (gardiens, cf. Player.aging)

# v12.2.0 : bascule d'ensemble. False = on revient à l'ancienne croissance linéaire
# (+1 à +5 par an avant 30 ans), le plafond ne servant alors que de borne.
GROWTH_USES_POTENTIAL = True

# v12.2.0 : poids du facteur 1..10 (joueurs de la BD) : ratio 0.6 entre deux paliers
# successifs -> 1 ≈ 40 %, 2 ≈ 24 %, ... 10 ≈ 0,4 % (très rare).
_MULT_VALUES = list(range(1, 11))
_MULT_WEIGHTS = [0.6 ** (m - 1) for m in _MULT_VALUES]


def draw_multiplier():
    """v12.2.0 : facteur entier 1..10, 10 étant très rare."""
    return choices(_MULT_VALUES, weights=_MULT_WEIGHTS, k=1)[0]


# v12.9.0 : + note (centre de formation du club formateur, 1-100) ; None = tirage historique (regens, joueurs sans centre)
def draw_generated(valeur=0, note=None):
    """v12.2.0 : plafond d'un joueur généré par le moteur. Plus la valeur est haute,
    plus elle est rare (exponentielle) ; jamais inférieur à la valeur de départ.
    v12.9.0 : avec `note`, un bon centre de formation élargit l'échelle de la loi (gros potentiels moins rares) et relève
    le plancher du tirage ; un mauvais centre fait l'inverse. À la note neutre (50) le tirage est inchangé."""
    u = random()
    # v12.9.0 : échelle et plancher modulés par la note du centre de formation
    echelle, decalage = GEN_SCALE, 0
    if note is not None:
        facteur, decalage = academy.plafond_params(note)
        echelle = GEN_SCALE * facteur
    tirage = max(1, MIN_POTENTIAL + decalage) - echelle * log(1 - u)
    # v12.2.0 : ceil() car la valeur peut être décimale (ex. 3.5) : le plafond ne doit jamais être < valeur
    return int(min(MAX_POTENTIAL, ceil(max(tirage, valeur or 0))))


def from_database(age, valeur):
    """v12.2.0 : plafond d'un joueur issu de la base (non créé par le moteur)."""
    valeur = max(1, valeur or 0)   # v12.2.0 : la valeur plancher du moteur est 1, donc plafond >= 1
    # v12.2.0 : ceil() car la valeur peut être décimale (ex. 3.5) : le plafond ne doit jamais être < valeur
    if age >= PEAK_AGE:
        return int(min(MAX_POTENTIAL, ceil(valeur)))
    # v12.2.0 : joueur de moins de 30 ans -> plafond de départ = sa valeur actuelle (comme à 30 ans et
    # plus), PUIS on y ajoute (30 - âge) x facteur 1..10
    plafond_depart = valeur
    base = PEAK_AGE - age
    return int(min(MAX_POTENTIAL, ceil(plafond_depart + base * draw_multiplier())))


def ensure(p):
    """v12.2.0 : garantit que le joueur a un plafond (anciennes sauvegardes)."""
    if getattr(p, "plafond", None) is None:
        p.plafond = from_database(getattr(p, "age", PEAK_AGE), getattr(p, "valeur", 0))
    return p.plafond


def clamp(p):
    """v12.2.0 : ramène la valeur au plafond si elle le dépasse (bonus de saison...)."""
    plafond = ensure(p)
    if p.valeur > plafond:
        p.valeur = plafond


# v12.3.0 : ---- progression liée au TEMPS DE JEU ----
# Un joueur qui ne joue pas progresse beaucoup moins : à 0 % de minutes il ne garde que PT_MIN_FACTOR de sa
# progression normale ; à partir de PT_FULL_SHARE (part de minutes jouées, cf. playing_time.relative_share) elle
# est complète. Entre les deux : courbe en puissance PT_CURVE (> 1 = pénalité plus sévère à faible temps de jeu).
# Ce facteur multiplie (a) le bonus de valeur de la saison tiré par Player.stats() (tiers « bon » et « très bon »,
# cf. Player.apply_pending_gain) et (b) la croissance annuelle de Player.aging() (growth). Il ne touche jamais
# aux baisses de valeur (mauvaise saison, déclin lié à l'âge). Les prévisions de l'onglet « Évolution »
# (expected_step / forecast) supposent un temps de jeu normal.
PT_ENABLED = True
PT_FULL_SHARE = 0.60         # v12.3.0 : au-dessus, progression complète
PT_MIN_FACTOR = 0.10         # v12.3.0 : progression restante à 0 % de temps de jeu (10 %)
PT_CURVE = 1.5               # v12.3.0 : exposant de la courbe (1 = linéaire)
PT_MIN_AVAIL = 0.70          # v12.3.0 : blessé/suspendu plus de 30 % de la saison -> pas de pénalité (même règle que players.LOW_PLAYTIME_MIN_AVAIL)


def playtime_factor(share, availability=1.0):
    """v12.3.0 : part (PT_MIN_FACTOR..1) de la progression normale conservée selon le temps de jeu.
    `share` : part de minutes jouées (0-1, None = inconnue -> 1.0)."""
    if not PT_ENABLED or share is None or availability < PT_MIN_AVAIL:
        return 1.0
    if share >= PT_FULL_SHARE:
        return 1.0
    ratio = max(0.0, share) / PT_FULL_SHARE
    return PT_MIN_FACTOR + (1.0 - PT_MIN_FACTOR) * (ratio ** PT_CURVE)


def scale_gain(p, gain):
    """v12.3.0 : gain de valeur `gain` (>= 0) réduit par le facteur de temps de jeu du joueur
    (attribut _pt_factor posé par players.player_saison juste avant aging())."""
    # v12.4.0 : coach Formateur -> x1,20 (titulaire indiscutable) / x1,05 (autres) sur le gain
    return _round_prob(gain * getattr(p, "_pt_factor", 1.0) * formateur.gain_multiplier(p))


def _round_prob(x):
    """Arrondi probabiliste : 0,3 -> 1 une fois sur 3, sinon 0 (évite que de petites
    marges de progression soient toujours arrondies à zéro)."""
    base = int(x)
    return base + (1 if random() < x - base else 0)


def growth(p):
    """v12.2.0 : progression annuelle de valeur d'un joueur encore en phase de
    croissance (appelée par Player.aging, âge déjà incrémenté). Pace la montée
    pour viser le plafond à l'âge de pic, avec du hasard : ~15 % de stagnation,
    ~10 % de bond (x1,8 à x2,8), sinon x0,6 à x1,4 de la progression moyenne."""
    plafond = ensure(p)
    ecart = plafond - p.valeur
    if ecart <= 0:
        return 0
    pic = PEAK_AGE_GK if p.post.abrv == "G" else PEAK_AGE
    annees_restantes = max(1, pic - p.age)
    moyenne = ecart / annees_restantes
    r = random()
    if r < 0.15:
        facteur = 0.0
    elif r < 0.25:
        facteur = uniform(1.8, 2.8)
    else:
        facteur = uniform(0.6, 1.4)
    # v12.3.0 : sans temps de jeu, la croissance annuelle est fortement réduite (cf. playtime_factor)
    # v12.4.0 : coach Formateur -> x1,20 (titulaire indiscutable) / x1,05 (autres) ; l'écart au plafond reste la limite (min ci-dessous)
    gain = _round_prob(moyenne * facteur * getattr(p, "_pt_factor", 1.0) * formateur.gain_multiplier(p))
    return max(0, min(ecart, gain))


# v12.2.0 : ---- trajectoire théorique et prévisions (affichées dans l'onglet « Évolution ») ----
# Version « moyenne » de Player.aging : on remplace chaque tirage aléatoire par son espérance
# (croissance = écart au plafond / années restantes avant le pic ; déclin = milieu des fourchettes de
# match.Player.aging). Les aléas réels (blessures, bonus de saison, transferts...) s'en écartent.
RETIREMENT_AGE_MEAN = 38     # v12.2.0 : âge moyen de retraite (le moteur tire randint(34, 42))
LAST_FORECAST_AGE = 41       # v12.2.0 : on ne prévoit pas au-delà (Player.aging n'agit plus à 42 ans)


def expected_step(valeur, age, is_gk, plafond):
    """v12.2.0 : valeur attendue à `age` pour un joueur qui avait `valeur` à age - 1."""
    if is_gk:
        pic = PEAK_AGE_GK
        if age < pic:
            gain = max(0, plafond - valeur) / max(1, pic - age)
            return round(min(plafond, valeur + gain), 1) if plafond > valeur else valeur
        if age < 40:
            return max(1, round(valeur - 3, 1))
        if age < 42:
            return max(1, round(valeur - 17.5, 1))
        return valeur
    pic = PEAK_AGE
    if age < pic:
        gain = max(0, plafond - valeur) / max(1, pic - age)
        return round(min(plafond, valeur + gain), 1) if plafond > valeur else valeur
    if age < 35:
        return max(1, round(valeur - 5.5, 1))
    if age < 42:
        return max(1, round(valeur - 20, 1))
    return valeur


def theoretical_path(start_age, start_valeur, is_gk, plafond, to_age):
    """v12.2.0 : {age: valeur théorique} de start_age à to_age, à partir de la valeur de départ."""
    path = {start_age: start_valeur}
    v = start_valeur
    for a in range(start_age + 1, to_age + 1):
        v = expected_step(v, a, is_gk, plafond)
        path[a] = v
    return path


def forecast(p):
    """v12.2.0 : [(age, valeur prévue)] des saisons à venir, depuis l'état actuel du joueur
    jusqu'à l'âge de retraite moyen (au moins la saison suivante, max LAST_FORECAST_AGE)."""
    plafond = ensure(p)
    is_gk = p.post.abrv == "G"
    end_age = min(LAST_FORECAST_AGE, max(RETIREMENT_AGE_MEAN, p.age + 1))
    out, v = [], p.valeur
    for a in range(p.age + 1, end_age + 1):
        v = expected_step(v, a, is_gk, plafond)
        out.append((a, v))
    return out
