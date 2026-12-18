"""contracts.py -- Durée de contrat des joueurs (10.9.0).

Chaque joueur sous contrat porte un compteur `contrat_restant` (en saisons) :
  - à l'ARRIVÉE dans un club (transfert payant, libre, signature) : tirage
    selon l'âge -- moins de 20 ans : 5 à 8 ans ; 20 à 30 ans : 3 à 5 ans ;
    31 ans : 2 à 5 ans ; 32-34 ans : 1 à 3 ans ; 35 ans et + : 1 à 2 ans ;
  - -1 à chaque intersaison (tick_all, au début de player_saison), sauf pour
    un joueur qui vient de signer (drapeau _contrat_neuf).

Ce que le compteur pilote, au mercato :
  - restant >= 2 : joueur « tranquille » ; risque de vente un peu réduit
    quand il reste 3 ans ou plus ;
  - restant == 1 (DERNIÈRE ANNÉE) : le club peut prolonger (extension_probability,
    plus fréquente pour les jeunes et les joueurs de valeur) ; sinon le joueur
    a beaucoup plus de chances d'être VENDU (sale_chance) plutôt que de partir
    libre l'an prochain ;
  - restant <= 0 (contrat arrivé à terme) : le joueur part libre avec la
    probabilité leave_free_probability (Player.libre), sinon il est
    RENOUVELÉ (nouveau tirage de durée). Un joueur ne part plus libre en
    cours de contrat. Un club ne se sépare d'un joueur libre que si son poste
    garde assez de monde (verrou min_squad_depth de players.py) ; sinon le
    contrat est reconduit (end_of_season). Un joueur qui prend sa retraite
    est remplacé par un regen, qui signe un contrat neuf.
Tout se règle avec les constantes ci-dessous.
"""
from random import random, choices

NON_CLUBS = ("Libre", "Retraite", "Suspendu")

# --- Durée à la signature : (âge max inclus, {années: poids}) ---
LENGTH_WEIGHTS = [
    (19, {5: 35, 6: 30, 7: 20, 8: 15}),      # moins de 20 ans : 5 à 8 ans
    (24, {3: 30, 4: 40, 5: 30}),             # 20-24 ans : 3 à 5 ans (plutôt long)
    (30, {3: 50, 4: 35, 5: 15}),             # 25-30 ans : 3 à 5 ans (plutôt court)
    (31, {2: 40, 3: 40, 4: 15, 5: 5}),
    (34, {1: 30, 2: 45, 3: 25}),
    (999, {1: 60, 2: 40}),
]

# --- Dernière année : prolongation anticipée ---
EXTENSION_BY_AGE = [(24, 0.40), (29, 0.30), (33, 0.20), (999, 0.12)]
EXTENSION_HIGH_VALUE = 50        # valeur (M€) à partir de laquelle le club insiste...
EXTENSION_HIGH_VALUE_FACTOR = 1.5
EXTENSION_MAX = 0.70

# --- Dernière année : vente ---
SALE_BASE = 0.05                 # ~ risque de vente annuel d'avant la 10.9.0 (75 % x 1/15)
SALE_FACTOR_LONG = 0.7           # 3 ans ou plus restants
SALE_FACTOR_LAST_YEAR = 4.0      # dernière année, sans prolongation

# --- Fin de contrat : départ libre (sinon renouvellement) ---
LEAVE_FREE_LOW_VALUE = 0.12      # valeur <= 20 M€
LEAVE_FREE_HIGH_VALUE = 0.025    # valeur >= 150 M€ (jamais 0 : un cas Bosman reste possible)
LEAVE_YOUTH_AGE = 21
LEAVE_YOUTH_FACTOR = 0.6         # un club garde ses jeunes
LEAVE_OLD_AGE = 33
LEAVE_OLD_FACTOR = 1.3
UNSIGNED_SHARE = 0.10            # part des départs libres qui ne trouvent pas de club tout de suite


def draw_length(age):
    for age_max, weights in LENGTH_WEIGHTS:
        if age <= age_max:
            return choices(list(weights), weights=list(weights.values()))[0]
    return 1


def remaining(p):
    """Saisons de contrat restantes (0 si sans contrat / jamais initialisé)."""
    return getattr(p, "contrat_restant", None) or 0


def sign(p):
    """Nouveau contrat (arrivée dans un club, ou renouvellement)."""
    p.contrat_restant = draw_length(p.age)
    p._contrat_neuf = True


def clear(p):
    p.contrat_restant = 0
    p._contrat_neuf = False


def on_arrival(p):
    """À appeler après un changement de club (match.transfert)."""
    if p.club in NON_CLUBS:
        clear(p)
    else:
        sign(p)


def tick_all(plist):
    """-1 saison de contrat pour tout joueur sous contrat, une fois par
    intersaison. Un joueur jamais initialisé (partie chargée, base de départ)
    reçoit d'abord une durée « à mi-parcours » (1 à N ans) pour ne pas faire
    expirer toute la base en même temps. Un joueur qui vient de signer cette
    intersaison (_contrat_neuf) n'est pas décompté."""
    for p in plist:
        if p is None or p.club in NON_CLUBS:
            continue
        if getattr(p, "contrat_restant", None) is None:
            n = draw_length(p.age)
            p.contrat_restant = max(1, round(random() * n + 0.5))   # 1..n
            p._contrat_neuf = False
        if getattr(p, "_contrat_neuf", False):
            continue
        p.contrat_restant = max(0, p.contrat_restant - 1)


def end_of_season(plist):
    """Fin de player_saison : les signatures de la saison redeviennent décomptables."""
    for p in plist:
        if p is None:
            continue
        # Contrat échu mais joueur resté au club (mercato verrouillé, aucun
        # club d'accueil...) : le club le garde, on renouvelle.
        if p.club not in NON_CLUBS and remaining(p) <= 0:
            sign(p)
        p._contrat_neuf = False


def extension_probability(p):
    prob = next(v for age_max, v in EXTENSION_BY_AGE if p.age <= age_max)
    if p.valeur >= EXTENSION_HIGH_VALUE:
        prob *= EXTENSION_HIGH_VALUE_FACTOR
    return min(prob, EXTENSION_MAX)


def sale_chance(p):
    left = remaining(p)
    if left >= 3:
        return SALE_BASE * SALE_FACTOR_LONG
    if left == 1:
        return min(1.0, SALE_BASE * SALE_FACTOR_LAST_YEAR)
    return SALE_BASE


def leave_free_probability(p):
    if p.valeur <= 20:
        prob = LEAVE_FREE_LOW_VALUE
    elif p.valeur >= 150:
        prob = LEAVE_FREE_HIGH_VALUE
    else:
        prob = LEAVE_FREE_LOW_VALUE - (p.valeur - 20) * ((LEAVE_FREE_LOW_VALUE - LEAVE_FREE_HIGH_VALUE) / 130)
    if p.age <= LEAVE_YOUTH_AGE:
        prob *= LEAVE_YOUTH_FACTOR
    elif p.age >= LEAVE_OLD_AGE:
        prob *= LEAVE_OLD_FACTOR
    return min(prob, 1.0)
