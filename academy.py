# -*- coding: utf-8 -*-
# v12.9.0 : NOUVEAU MODULE -- le CENTRE DE FORMATION des clubs.
"""
academy.py — Centre de formation (12.9.0).

Chaque club (équipe première) a une NOTE DE CENTRE de formation, de 1 à 100 (50 = neutre). Elle influence les
jeunes que son équipe la plus basse génère chaque été (équipe B, C... ou U21) :

  * QUALITÉ  : la valeur de départ du jeune (cf. draw_value) -- un bon centre tire plus haut (et moins bas) ;
  * PLAFOND  : le potentiel max de valeur du jeune (cf. potential.draw_generated(note=...)) -- un bon centre produit
               plus souvent de gros potentiels (250 reste exceptionnel) ;
  * RECRUTEMENT : club_recruitment._academy_can_cover (point d'extension prévu en 12.4.0) fait plus confiance à
               l'équipe la plus basse d'un club dont le centre est bon (cf. cover_*).

La note est portée par l'ÉQUIPE PREMIÈRE de la famille (les équipes B / C / U21 lisent celle de leur club : cf.
root_club). Le moteur recrée sans arrêt des objets Club « jetables » : comme economy.py / formateur.py, la note est donc
suivie PAR NOM dans un registre {nom du club: {"note": int, "hist": [[saison, note], ...], "last": saison}} tenu par
run_simulation.py (variable globale `club_academy`, capturée par les checkpoints) et rattaché à chaque saison par
set_context().

Évolution annuelle (cf. evolve) : retour lent vers le niveau du club, aléa, bonus pour les clubs riches, malus pour les
plus pauvres, bonus pour un coach Formateur. Pas maximal par saison : MAX_STEP.

Module VOLONTAIREMENT léger : seul formateur (lui-même autonome) est importé au chargement ; reserve_teams, u21_teams et
economy sont importés À LA DEMANDE dans les fonctions, pour éviter tout import circulaire.
"""

import random

import formateur

# ---------------------------------------------------------------------------
# Réglages (tout ce qui se calibre est ici)
# ---------------------------------------------------------------------------

# v12.9.0 : False = plus aucun effet du centre de formation (note neutre partout, aucun changement de génération)
ENABLED = True

# v12.9.0 : ---- note ----
NOTE_MIN = 1
NOTE_MAX = 100
NOTE_NEUTRAL = 50                 # v12.9.0 : à 50 les jeunes sont générés exactement comme avant la 12.9.0

# v12.9.0 : ---- note de départ d'un club (cf. _initial_note) ----
# note = LEVEL_WEIGHT x (niveau du club ramené sur 0-100) + (1 - LEVEL_WEIGHT) x (tirage libre) + bruit.
# 1.0 = le centre suit strictement le niveau du club ; 0.0 = note 100 % aléatoire.
LEVEL_WEIGHT = 0.50
LEVEL_LOW = 10                    # v12.9.0 : (attaque + défense) / 2 d'un club considéré comme « bas » (score 0)
LEVEL_HIGH = 80                   # v12.9.0 : ... et « haut » (score 100)
FREE_DRAW_MIN, FREE_DRAW_MAX = 15, 85   # v12.9.0 : bornes du tirage libre
START_NOISE = 5.0                 # v12.9.0 : écart-type du bruit ajouté à la note de départ

# v12.9.0 : ---- évolution annuelle (cf. evolve) ----
DRIFT_TO_LEVEL = 0.03             # v12.9.0 : part de l'écart (niveau du club - note) comblée chaque saison
YEARLY_NOISE = 1.5                # v12.9.0 : écart-type de l'aléa annuel
RICH_BONUS = 1.0                  # v12.9.0 : + pour les 20 % de clubs les plus riches (fonds)...
POOR_MALUS = -1.0                 # v12.9.0 : ...et - pour les 20 % les plus pauvres
WEALTH_SHARE = 0.20
FORMATEUR_BONUS = 1.0             # v12.9.0 : + par saison si le coach en poste est Formateur
MAX_STEP = 4                      # v12.9.0 : variation maximale de la note en une saison

# v12.9.0 : ---- effet sur la QUALITÉ des jeunes (cf. draw_value) ----
# Autour de la note neutre : décalage s = (note - 50) / 50, de -1 à +1.
VALUE_HIGH_SPREAD = 4             # v12.9.0 : borne haute de la valeur de départ : base_max + s x 4 (10 -> 6 à 14)
VALUE_LOW_SPREAD = 2              # v12.9.0 : borne basse : 1 + s x 2 (1 à 3)

# v12.9.0 : ---- effet sur le PLAFOND des jeunes (lu par potential.draw_generated) ----
PLAFOND_SCALE_SPREAD = 0.50       # v12.9.0 : échelle de la loi exponentielle x (1 + s x 0,5) : 14 à 42 au lieu de 28
PLAFOND_MIN_SPREAD = 5            # v12.9.0 : plancher du tirage + s x 5 (MIN_POTENTIAL 10 -> 5 à 15)

# v12.9.0 : ---- recrutement : l'équipe la plus basse couvre un besoin (lu par club_recruitment._academy_can_cover) ----
COVER_AGE_SPREAD = 2              # v12.9.0 : âge max d'un jeune « couvrant » : B_COVER_MAX_AGE + s x 2 (22 -> 20 à 24)
COVER_MARGIN_SPREAD = 6           # v12.9.0 : marge de note tolérée : B_COVER_NOTE_MARGIN + s x 6 (8 -> 2 à 14)
COVER_TRUST_MULT_SPREAD = 0.60    # v12.9.0 : probabilité de confiance x (1 + s x 0,6) : x0,4 à x1,6
NON_FORMATEUR_TRUST = 0.35        # v12.9.0 : part de B_TRUST_PROB appliquée à un club SANS coach Formateur
NON_FORMATEUR_MIN_NOTE = 60       # v12.9.0 : un club sans coach Formateur ne fait confiance à son centre qu'à partir de cette note

# ---------------------------------------------------------------------------
# Registre {nom de club: {"note": n, "hist": [[saison, note]...], "last": saison}}
# ---------------------------------------------------------------------------
_CTX = {"reg": None, "season": None}


def set_context(registry, season_label):
    """v12.9.0 : à appeler une fois par saison (run_simulation.py), comme economy.set_context() : `registry` est le dict
    réel (capturé par les checkpoints), `season_label` le "2026/2027" courant."""
    _CTX["reg"] = registry
    _CTX["season"] = season_label


def _reg():
    if _CTX["reg"] is None:
        _CTX["reg"] = {}
    return _CTX["reg"]


def _clamp(x, lo=NOTE_MIN, hi=NOTE_MAX):
    return max(lo, min(hi, x))


# ---------------------------------------------------------------------------
# Famille de clubs : la note vit sur l'équipe première
# ---------------------------------------------------------------------------

def root_club(club_name):
    """v12.9.0 : équipe première dont dépend `club_name` (lui-même pour un club sans famille ; le club parent pour une
    équipe B/C ou une U21)."""
    import reserve_teams
    import u21_teams
    parent = u21_teams.parent_of(club_name)
    if parent:
        return parent
    return reserve_teams.root_of(club_name)


def lower_teams(club_name):
    """v12.9.0 : toutes les équipes SOUS l'équipe première `club_name` : équipes B, C... (toute la chaîne), puis l'U21 si le
    club n'a pas d'équipe B. Module désactivé : seulement les équipes B directes (comportement d'avant la 12.9.0)."""
    import reserve_teams
    import u21_teams
    if not ENABLED:
        return list(reserve_teams.children_of(club_name))
    sous, vus, front = [], {club_name}, [club_name]
    while front:
        suivant = []
        for c in front:
            for e in reserve_teams.children_of(c):
                if e not in vus:
                    vus.add(e)
                    sous.append(e)
                    suivant.append(e)
        front = suivant
    u21 = u21_teams.u21_of(club_name)
    if u21 and u21 not in vus:
        sous.append(u21)
    return sous


def lowest_team(club_name):
    """v12.9.0 : équipe la PLUS BASSE de la hiérarchie du club `club_name` (équipe première ou non) : au bout de la
    chaîne A > B > C, sinon l'U21 si le club n'a pas d'équipe B, sinon le club lui-même."""
    import reserve_teams
    import u21_teams
    root = root_club(club_name)
    courant, vus = root, {root}
    while True:
        enfants = [e for e in reserve_teams.children_of(courant) if e not in vus]
        if not enfants:
            break
        courant = enfants[0]
        vus.add(courant)
    if courant == root:
        return u21_teams.u21_of(root) or root
    return courant


# ---------------------------------------------------------------------------
# Note : création, lecture, évolution
# ---------------------------------------------------------------------------

def _level_score(club):
    """v12.9.0 : niveau d'un objet Club (attaque + défense) / 2, ramené sur 0-100."""
    lvl = (getattr(club, "atq", 0) + getattr(club, "defense", 0)) / 2
    return _clamp((lvl - LEVEL_LOW) / (LEVEL_HIGH - LEVEL_LOW) * 100, 0, 100)


def _initial_note(level_score):
    """v12.9.0 : note de départ. Sans niveau connu (club hors liste), tirage centré sur la note neutre."""
    if level_score is None:
        return int(round(_clamp(random.gauss(NOTE_NEUTRAL, 15))))
    libre = random.uniform(FREE_DRAW_MIN, FREE_DRAW_MAX)
    brut = LEVEL_WEIGHT * level_score + (1 - LEVEL_WEIGHT) * libre + random.gauss(0, START_NOISE)
    return int(round(_clamp(brut)))


def ensure(club_name, level_score=None):
    """v12.9.0 : garantit une entrée de registre pour l'équipe première de `club_name` (anciennes sauvegardes, club
    jamais vu) et la renvoie."""
    root = root_club(club_name)
    reg = _reg()
    entry = reg.get(root)
    if entry is None:
        note = _initial_note(level_score)
        entry = {"note": note, "hist": [[_CTX["season"] or "?", note]], "last": _CTX["season"]}
        reg[root] = entry
    return entry


def note_of(club_name):
    """v12.9.0 : note de centre (1-100) du club de `club_name`. NOTE_NEUTRAL si le module est désactivé."""
    if not ENABLED:
        return NOTE_NEUTRAL
    return int(ensure(club_name)["note"])


def history_of(club_name):
    """v12.9.0 : [[saison, note], ...] du club de `club_name` (vide si inconnu ou module désactivé)."""
    if not ENABLED:
        return []
    return [list(h) for h in ensure(club_name)["hist"]]


def init_missing(club_list):
    """v12.9.0 : crée la note des équipes premières qui n'en ont pas encore, d'après le niveau de leur objet Club.
    À appeler une fois par saison, juste après set_context()."""
    if not ENABLED:
        return
    import reserve_teams
    import u21_teams
    for club in club_list:
        nom = getattr(club, "nom", None)
        if not nom or u21_teams.is_u21(nom) or reserve_teams.root_of(nom) != nom:
            continue   # équipe B / C / U21 : elle lit la note de son club
        if nom not in _reg():
            ensure(nom, _level_score(club))


def _wealth_bonus(club_names):
    """v12.9.0 : {club: bonus de richesse} -- +RICH_BONUS pour les WEALTH_SHARE les plus riches, POOR_MALUS pour les
    plus pauvres. Vide si les fonds sont indisponibles."""
    try:
        import economy
        soldes = {n: economy.get_balance(n) for n in club_names}
    except Exception:   # noqa: BLE001 -- l'économie absente ne doit jamais bloquer le centre
        return {}
    classes = sorted(soldes, key=lambda n: soldes[n])
    n = len(classes)
    k = int(n * WEALTH_SHARE)
    if k <= 0:
        return {}
    bonus = {c: POOR_MALUS for c in classes[:k]}
    bonus.update({c: RICH_BONUS for c in classes[-k:]})
    return bonus


def evolve(club_list, season_label):
    """v12.9.0 : évolution annuelle des notes (à appeler à l'intersaison, AVANT la génération des jeunes). Une note créée
    cette même saison n'évolue pas encore (elle vient d'être tirée)."""
    if not ENABLED:
        return
    niveaux = {}
    for club in club_list:
        nom = getattr(club, "nom", None)
        if nom:
            niveaux[nom] = _level_score(club)
    noms = [n for n in _reg() if n in niveaux]
    richesse = _wealth_bonus(noms)
    for nom in noms:
        entry = _reg()[nom]
        if entry.get("last") == season_label:
            continue
        delta = DRIFT_TO_LEVEL * (niveaux[nom] - entry["note"])
        delta += random.gauss(0, YEARLY_NOISE) + richesse.get(nom, 0.0)
        if formateur.is_formateur_club(nom):
            delta += FORMATEUR_BONUS
        delta = max(-MAX_STEP, min(MAX_STEP, int(round(delta))))
        entry["note"] = int(_clamp(entry["note"] + delta))
        entry["hist"].append([season_label, entry["note"]])
        entry["last"] = season_label


# ---------------------------------------------------------------------------
# Effets de la note (lus par reserve_teams, squad_completion, potential, club_recruitment)
# ---------------------------------------------------------------------------

def shift(note):
    """v12.9.0 : décalage normalisé de la note autour du neutre : -1 (note 0) ... 0 (note 50) ... +1 (note 100)."""
    return (note - NOTE_NEUTRAL) / NOTE_NEUTRAL


def draw_value(note, base_max):
    """v12.9.0 : valeur de départ (M€) d'un jeune. À la note neutre : tirage 1..base_max (comme avant la 12.9.0) ;
    un bon centre relève les deux bornes, un mauvais centre les abaisse."""
    s = shift(note)
    haut = max(2, int(round(base_max + s * VALUE_HIGH_SPREAD)))
    bas = max(1, min(haut, int(round(1 + s * VALUE_LOW_SPREAD))))
    return random.randint(bas, haut)


def plafond_params(note):
    """v12.9.0 : (facteur d'échelle, décalage du plancher) du tirage de plafond pour cette note (cf.
    potential.draw_generated)."""
    s = shift(note)
    return 1 + s * PLAFOND_SCALE_SPREAD, s * PLAFOND_MIN_SPREAD


def form_youth(jeune, club_name, base_max, season_label=None):
    """v12.9.0 : applique le centre de formation de `club_name` à un jeune tout juste généré : valeur de départ, plafond
    de potentiel, et trace de sa formation (jeune.formation, lue par la fiche joueur, onglet Évolution). Renvoie la
    note utilisée. Désactivé : tirage historique (1..base_max), plafond inchangé, aucune trace."""
    if not ENABLED:
        jeune.valeur = random.randint(1, base_max)
        return NOTE_NEUTRAL
    import potential
    note = note_of(club_name)
    jeune.valeur = draw_value(note, base_max)
    jeune.plafond = potential.draw_generated(jeune.valeur, note=note)
    jeune.formation = {"club": root_club(club_name), "note": note,
                       "saison": season_label or _CTX["season"] or "?"}
    return note


# v12.9.0 : ---- recrutement (lu par club_recruitment._academy_can_cover) ----
def cover_max_age(base_age, note):
    """v12.9.0 : âge maximal d'un jeune de l'équipe la plus basse pouvant « couvrir » un besoin."""
    return base_age + int(round(shift(note) * COVER_AGE_SPREAD))


def cover_margin(base_margin, note):
    """v12.9.0 : marge de note tolérée sous la moyenne du poste de l'équipe première."""
    return base_margin + int(round(shift(note) * COVER_MARGIN_SPREAD))


def cover_trust(base_prob, note, is_formateur):
    """v12.9.0 : probabilité qu'un besoin soit laissé à l'équipe la plus basse. Un club sans coach Formateur n'a
    confiance qu'à partir de NON_FORMATEUR_MIN_NOTE, et à NON_FORMATEUR_TRUST de la probabilité d'un Formateur."""
    if not ENABLED:
        return base_prob if is_formateur else 0.0   # v12.9.0 : désactivé = comportement d'avant (seul un Formateur fait confiance)
    if not is_formateur:
        if note < NON_FORMATEUR_MIN_NOTE:
            return 0.0
        base_prob *= NON_FORMATEUR_TRUST
    return max(0.0, min(1.0, base_prob * (1 + shift(note) * COVER_TRUST_MULT_SPREAD)))


def label_of(note):
    """v12.9.0 : appréciation en clair d'une note (affichage)."""
    if note >= 80:
        return "Élite"
    if note >= 65:
        return "Très bon"
    if note >= 45:
        return "Correct"
    if note >= 30:
        return "Modeste"
    return "Faible"
