# -*- coding: utf-8 -*-
"""
rivalries.py — Système des "Rivalités entre clubs" (v13.2.0).

# v13.2.0 : module entièrement nouveau.

Principe : deux clubs peuvent être liés par une ou deux rivalités, lues en base
(table `rivalries`, cf. add_rivalries.py) pour SEEDER une partie neuve :

  - rivalité GÉOGRAPHIQUE (type 'geographique') : derby de ville ou de région.
    Elle ne change JAMAIS (ni son rang, ni son intensité) ;
  - rivalité SPORTIVE (type 'sportive') : nourrie par les confrontations
    (matchs serrés, coupes, finales) et les transferts "chauds". Elle ÉVOLUE à
    chaque intersaison : son intensité monte et descend, son rang change
    (1 = majeure, 2 = importante, 3 = mineure), elle peut s'éteindre, renaître,
    et de NOUVELLES rivalités sportives peuvent apparaître entre deux clubs
    qui se croisent souvent dans des matchs à enjeu.

Une même paire de clubs peut avoir les deux (ex. Real Madrid - Atlético :
derby géographique + duel sportif).

Comme football_groups.py et economy.py, tout est indexé PAR NOM DE CLUB (jamais
par objet Club, le moteur en recrée sans arrêt) et l'état vit dans UN SEUL dict
mutable de run_simulation.py (club_rivalries), capturé/restauré
automatiquement par les checkpoints (cf. season_state.py) et simplement
réattaché ici à chaque saison via set_context().

Si la base n'a pas encore été migrée (table absente), le module se désactive
silencieusement : plus aucune rivalité, plus aucun effet.

Effets branchés ailleurs dans le moteur :
  - match.py::Club.match()/cup_match()  -> derby_factor() : un derby resserre
    l'écart de niveau (petit effet : plus d'incertitude) ;
  - match.py::Club._record_match()      -> record_match() : alimente l'évolution ;
  - match.py::transfer_blocked()        -> transfer_blocked() : pas de transfert
    direct entre rivaux majeurs ;
  - match.py::transfert()               -> transfer_price_factor() (surcoût
    d'un transfert chez un rival) et on_transfer() (un transfert chez un rival
    attise la rivalité sportive) ;
  - run_simulation.py                   -> evolve_rivalries() une fois par saison ;
  - report_generator.py                 -> affichage (fiches de championnat et de club).
"""

import sqlite3

# v13.2.1 : passage en 13.2.1 (onglets « Rivalité » des fiches club et championnat, cf. report_generator.py)
VERSION = "13.2.1"

TYPE_GEO = "geographique"
TYPE_SPORT = "sportive"

RANG_LABELS = {1: "Majeure", 2: "Importante", 3: "Mineure"}
TYPE_LABELS = {TYPE_GEO: "Géographique", TYPE_SPORT: "Sportive"}

# ---------------------------------------------------------------------------
# Réglages (tout est regroupé ici pour pouvoir équilibrer sans toucher au code)
# ---------------------------------------------------------------------------

# --- Effet en match (cf. derby_factor) -------------------------------------
# Part de l'écart de niveau (atq domicile - défense visiteur) "effacée" dans un
# derby, à intensité 100 : par rang. À intensité 90 et rang 1 : ~9 % de l'écart
# effacé -- un petit effet, jamais un renversement systématique.
DERBY_GAP_COMPRESSION = {1: 0.10, 2: 0.06, 3: 0.03}
DERBY_EFFECT_ENABLED = True

# --- Effet sur les transferts ----------------------------------------------
# Transfert direct interdit entre deux rivaux dont le rang est <= BLOCK_RANG
# ET dont l'intensité est >= BLOCK_MIN_INTENSITE. BLOCK_RANG = 0 -> désactivé.
BLOCK_RANG = 1
BLOCK_MIN_INTENSITE = 70
# Surcoût d'un transfert payant d'un club vers son rival (prix officiel
# seulement, pas les enchères), par rang.
TRANSFER_PREMIUM = {1: 1.25, 2: 1.15, 3: 1.05}
# Points de rivalité sportive gagnés quand un joueur passe chez le rival
# (multipliés par un facteur de valeur du joueur, cf. on_transfer).
TRANSFER_HEAT = {1: 6.0, 2: 4.0, 3: 2.0}

# --- Évolution de la rivalité sportive -------------------------------------
PTS_MEETING = 1.0          # chaque confrontation
PTS_CLOSE = 0.5            # bonus si l'écart final est <= 1 but
PTS_CUP = 2.0              # bonus pour une confrontation de coupe (à élimination)
PTS_SEMI = 3.0             # demi-finale
PTS_FINAL = 6.0            # finale
COOLING = 3.0              # refroidissement annuel : 2 confrontations de championnat (~2,75 pts) l'équilibrent à peu près ; il faut des coupes, des finales ou des transferts pour la faire monter, et sans match elle s'éteint peu à peu
INTENSITE_MAX = 100.0

# Seuils de rang (avec hystérésis pour éviter les va-et-vient).
RANG1_UP, RANG1_DOWN = 85.0, 75.0
RANG2_UP, RANG2_DOWN = 55.0, 45.0
EXTINCTION_BELOW = 12.0    # en dessous : rivalité éteinte (conservée pour l'historique)
REVIVAL_ABOVE = 30.0       # au dessus : une rivalité éteinte renaît

# Apparition de nouvelles rivalités sportives : score cumulé (avec oubli de 20 %
# par saison) de confrontations à enjeu, de matchs serrés et de transferts.
EMERGE_THRESHOLD = 20.0
# Seul l'ENJEU AU-DESSUS d'une saison de championnat ordinaire (2 confrontations, dont une serrée ~ 3 points) compte
# pour une naissance : deux voisins de championnat ne deviennent pas rivaux juste parce qu'ils se croisent deux fois par an.
# Il faut des coupes à élimination, des finales, des séries de matchs serrés ou des transferts "chauds".
EMERGE_BASELINE = 4.0
EMERGE_FORGET = 0.7
# Plafond de naissances par saison (les plus "chaudes" d'abord) : une naissance reste un événement rare.
MAX_BIRTHS_PER_SEASON = 10
EMERGE_START_INTENSITE = 40.0
PENDING_KEEP_MIN = 3.0     # on n'archive pas les scores cumulés plus faibles (le seuil de naissance est bien plus haut)

LOG_MAX = 400              # journal des évolutions (rangs, naissances, extinctions)

# ---------------------------------------------------------------------------
# Lecture en base (état de départ d'une partie NEUVE)
# ---------------------------------------------------------------------------
_STATIC_ROWS = []   # [(club_a, club_b, type, rang, intensite, nom, since, actif)]


def _n(name):
    """Nom normalisé (certains noms en base ont un espace final)."""
    return name.strip() if isinstance(name, str) else name


def _key(a, b, type_):
    a, b = _n(a), _n(b)
    return (a, b, type_) if a <= b else (b, a, type_)


def _load():
    global _STATIC_ROWS
    _STATIC_ROWS = []
    try:
        connexion = sqlite3.connect('profootball.db')
        cursor = connexion.cursor()
        rows = cursor.execute(
            "SELECT club_a, club_b, type, rang, intensite, nom, since_season, actif FROM rivalries"
        ).fetchall()
        connexion.close()
    except sqlite3.OperationalError:
        # Base pas encore migrée (add_rivalries.py pas encore lancé) :
        # le système reste désactivé, aucune rivalité.
        rows = []
    _STATIC_ROWS = rows


_load()


def _new_state():
    return {
        "pairs": {},      # {(club_a, club_b, type): ligne} -- club_a < club_b (noms normalisés)
        "stats": {},      # {(club_a, club_b): stats de LA SAISON EN COURS} -- vidé à chaque intersaison
        "pending": {},    # {(club_a, club_b): score cumulé de rivalité naissante}
        "log": [],        # évolutions : [{"season", "a", "b", "type", "event", "detail"}]
        "rev": 0,         # incrémenté quand l'ensemble des paires change (invalide l'index)
    }


def _row(nom, rang, intensite, since, actif):
    return {"nom": nom, "rang": int(rang), "intensite": float(intensite),
            "since": since, "actif": int(actif), "delta": 0.0}


def initial_rivalries():
    """Registre de départ (lu en base) -- à utiliser par run_simulation.py pour
    SEEDER club_rivalries au début d'une partie NEUVE. Un vieux checkpoint qui
    contient déjà la clé prime dès qu'il existe."""
    state = _new_state()
    for a, b, type_, rang, intensite, nom, since, actif in _STATIC_ROWS:
        state["pairs"][_key(a, b, type_)] = _row(nom, rang, intensite, since, actif)
    state["rev"] = 1
    return state


# ---------------------------------------------------------------------------
# Contexte courant (référence vers le registre de run_simulation.py)
# ---------------------------------------------------------------------------
_CTX = {"state": None, "season": None}
_CACHE = {"pairs_id": None, "rev": -1, "idx": {}}


def set_context(state, season_label=None):
    """À appeler une fois par saison (run_simulation.py) : `state` est le dict
    réel club_rivalries (capturé/restauré par les checkpoints), `season_label`
    le "2026/2027" affiché. Complète un vieux registre (clés manquantes)."""
    if state is not None:
        for k, v in _new_state().items():
            state.setdefault(k, v)
    _CTX["state"] = state
    _CTX["season"] = season_label


def _state():
    if _CTX["state"] is None:
        # Aucune partie en cours (script isolé, tests...) : filet de sécurité.
        _CTX["state"] = initial_rivalries()
    return _CTX["state"]


def _index():
    state = _state()
    pairs = state["pairs"]
    if _CACHE["pairs_id"] is not pairs or _CACHE["rev"] != state.get("rev", 0):
        idx = {}
        for key in pairs:
            idx.setdefault((key[0], key[1]), []).append(key)
        _CACHE.update({"pairs_id": pairs, "rev": state.get("rev", 0), "idx": idx})
    return _CACHE["idx"]


def _is_active(row):
    return bool(row.get("actif", 1))


# ---------------------------------------------------------------------------
# Lecture : rivalité entre deux clubs
# ---------------------------------------------------------------------------
def between(club_a, club_b):
    """Rivalité ACTIVE la plus forte entre deux clubs (rang le plus haut, puis
    intensité la plus haute), sous forme de dict
    {"type", "rang", "intensite", "nom", "types": [...]} ; None s'il n'y en a pas."""
    a, b = _n(club_a), _n(club_b)
    if not a or not b or a == b:
        return None
    pairs = _state()["pairs"]
    best = None
    types = []
    for key in _index().get((a, b) if a <= b else (b, a), ()):
        row = pairs[key]
        if not _is_active(row):
            continue
        types.append(key[2])
        cand = (row["rang"], -row["intensite"])
        if best is None or cand < best[0]:
            best = (cand, key, row)
    if best is None:
        return None
    _, key, row = best
    return {"type": key[2], "rang": row["rang"], "intensite": row["intensite"],
            "nom": row.get("nom"), "types": types}


def is_rivals(club_a, club_b):
    return between(club_a, club_b) is not None


# ---------------------------------------------------------------------------
# Effet en match
# ---------------------------------------------------------------------------
def derby_factor(club_a, club_b):
    """Part (0 .. ~0.10) de l'écart de niveau effacée dans un derby : 0 si les
    deux clubs ne sont pas rivaux. Utilisé par match.py::Club.match()/cup_match()."""
    if not DERBY_EFFECT_ENABLED:
        return 0.0
    r = between(club_a, club_b)
    if r is None:
        return 0.0
    return DERBY_GAP_COMPRESSION.get(r["rang"], 0.0) * min(1.0, r["intensite"] / 100.0)


# ---------------------------------------------------------------------------
# Effet sur les transferts
# ---------------------------------------------------------------------------
def _root(club_name):
    """Équipe première d'une équipe B/C (cf. reserve_teams), sinon le club lui-même."""
    try:
        import reserve_teams
        return reserve_teams._root_of(club_name)
    except Exception:
        return club_name


def transfer_blocked(from_club, to_club):
    """True si un transfert direct from_club -> to_club est interdit : les
    rivaux majeurs (rang <= BLOCK_RANG, intensité >= BLOCK_MIN_INTENSITE) ne
    se vendent pas de joueurs. Une équipe B est traitée comme son équipe A."""
    if BLOCK_RANG <= 0 or not from_club or not to_club:
        return False
    r = between(_root(from_club), _root(to_club))
    return r is not None and r["rang"] <= BLOCK_RANG and r["intensite"] >= BLOCK_MIN_INTENSITE


def transfer_price_factor(buyer, seller):
    """Multiplicateur du prix officiel quand `buyer` achète à son rival `seller` (1.0 sinon)."""
    r = between(_root(buyer), _root(seller))
    if r is None:
        return 1.0
    return TRANSFER_PREMIUM.get(r["rang"], 1.0)


def on_transfer(seller, buyer, valeur=0, paid=False):
    """Appelé par match.py::transfert() après un transfert réussi : un joueur qui
    passe chez le rival attise la rivalité (points ajoutés aux stats de la saison,
    pris en compte à l'intersaison)."""
    r = between(_root(seller), _root(buyer))
    if r is None:
        return
    heat = TRANSFER_HEAT.get(r["rang"], 0.0)
    # Un gros transfert fait plus de bruit qu'un joueur de rotation.
    facteur = 0.5 + min(1.5, max(0.0, float(valeur or 0)) / 40.0)
    if not paid:
        facteur *= 1.25   # un départ libre vers le rival : la "trahison" pique davantage
    _stat(_n(seller), _n(buyer))["pts"] += heat * facteur


# ---------------------------------------------------------------------------
# Enregistrement des confrontations (alimente l'évolution)
# ---------------------------------------------------------------------------
def _stat(a, b):
    key = (a, b) if a <= b else (b, a)
    stats = _state()["stats"]
    s = stats.get(key)
    if s is None:
        s = stats[key] = {"m": 0, "pts": 0.0}
    return s


def record_match(club_a, club_b, buts_a, buts_b, competition=None, tour=None):
    """Appelé par match.py::Club._record_match() après chaque match joué."""
    a, b = _n(club_a), _n(club_b)
    if not a or not b or a == b:
        return
    s = _stat(a, b)
    s["m"] += 1
    pts = PTS_MEETING
    if abs(int(buts_a) - int(buts_b)) <= 1:
        pts += PTS_CLOSE
    if tour:
        t = str(tour).lower()
        if "finale" in t and "demi" not in t and "quart" not in t:
            pts += PTS_FINAL
        elif "demi" in t:
            pts += PTS_SEMI
        else:
            pts += PTS_CUP
    s["pts"] += pts


# ---------------------------------------------------------------------------
# Évolution à l'intersaison
# ---------------------------------------------------------------------------
def _rang_pour(intensite, rang_actuel):
    """Rang cible d'une rivalité sportive d'après son intensité (avec hystérésis)."""
    if rang_actuel == 1:
        if intensite >= RANG1_DOWN:
            return 1
        return 2 if intensite >= RANG2_DOWN else 3
    if rang_actuel == 2:
        if intensite >= RANG1_UP:
            return 1
        return 2 if intensite >= RANG2_DOWN else 3
    if intensite >= RANG1_UP:
        return 1
    return 2 if intensite >= RANG2_UP else 3


def _log(state, season, a, b, type_, event, detail=""):
    state["log"].append({"season": season, "a": a, "b": b, "type": type_, "event": event, "detail": detail})
    if len(state["log"]) > LOG_MAX:
        del state["log"][:len(state["log"]) - LOG_MAX]


def evolve_rivalries(club_list=None, season_label=None):
    """Fait évoluer les rivalités SPORTIVES d'après la saison qui vient de s'achever
    (confrontations + transferts) : intensité, rang, extinction, renaissance, et
    apparition de nouvelles rivalités. Les rivalités géographiques ne changent
    jamais. Renvoie la liste des changements (pour le rapport), vide si rien.
    À appeler UNE FOIS par saison (run_simulation.py, intersaison)."""
    state = _state()
    season = season_label or _CTX["season"]
    pairs, stats, pending = state["pairs"], state["stats"], state["pending"]
    changes = []

    # 1) Rivalités sportives existantes : mise à jour de l'intensité.
    for key, row in pairs.items():
        if key[2] != TYPE_SPORT:
            row["delta"] = 0.0
            continue
        s = stats.get((key[0], key[1]))
        pts = s["pts"] if s else 0.0
        delta = pts - COOLING
        ancienne_intensite, ancien_rang, etait_actif = row["intensite"], row["rang"], _is_active(row)
        row["intensite"] = max(0.0, min(INTENSITE_MAX, row["intensite"] + delta))
        row["delta"] = round(row["intensite"] - ancienne_intensite, 1)
        if etait_actif:
            if row["intensite"] < EXTINCTION_BELOW:
                row["actif"] = 0
                changes.append({"season": season, "a": key[0], "b": key[1], "type": key[2],
                                "event": "eteinte", "from": ancien_rang, "to": None})
                _log(state, season, key[0], key[1], key[2], "eteinte")
                continue
            nouveau_rang = _rang_pour(row["intensite"], ancien_rang)
            if nouveau_rang != ancien_rang:
                row["rang"] = nouveau_rang
                ev = "monte" if nouveau_rang < ancien_rang else "descend"
                changes.append({"season": season, "a": key[0], "b": key[1], "type": key[2],
                                "event": ev, "from": ancien_rang, "to": nouveau_rang})
                _log(state, season, key[0], key[1], key[2], ev, f"rang {ancien_rang} -> {nouveau_rang}")
        elif row["intensite"] >= REVIVAL_ABOVE:
            row["actif"] = 1
            row["rang"] = _rang_pour(row["intensite"], 3)
            changes.append({"season": season, "a": key[0], "b": key[1], "type": key[2],
                            "event": "renait", "from": None, "to": row["rang"]})
            _log(state, season, key[0], key[1], key[2], "renait", f"rang {row['rang']}")

    # 2) Rivalités naissantes : cumul (avec oubli) des paires SANS rivalité sportive.
    for pk in list(pending):
        pending[pk] *= EMERGE_FORGET
        if pending[pk] < PENDING_KEEP_MIN:
            del pending[pk]
    # Seuls des clubs "seniors" de la saison peuvent faire naître une rivalité (ni équipes B/C, ni U21...).
    valides = {_n(c.nom) for c in club_list} if club_list else None
    for (a, b), s in stats.items():
        if (a, b, TYPE_SPORT) in pairs:
            continue
        if valides is not None and (a not in valides or b not in valides):
            continue
        if _root(a) != a or _root(b) != b:
            continue
        extra = s["pts"] - EMERGE_BASELINE
        if extra > 0:
            pending[(a, b)] = pending.get((a, b), 0.0) + extra
    candidats = sorted((pk for pk in pending if pending[pk] >= EMERGE_THRESHOLD), key=lambda pk: -pending[pk])
    for pk in candidats[:MAX_BIRTHS_PER_SEASON]:
        a, b = pk
        intensite = EMERGE_START_INTENSITE
        pairs[(a, b, TYPE_SPORT)] = _row("Nouvelle rivalité", _rang_pour(intensite, 3), intensite, season, 1)
        del pending[pk]
        state["rev"] = state.get("rev", 0) + 1
        changes.append({"season": season, "a": a, "b": b, "type": TYPE_SPORT,
                        "event": "nait", "from": None, "to": 3})
        _log(state, season, a, b, TYPE_SPORT, "nait", "rang 3")

    # 3) Nouvelle saison : les stats repartent de zéro.
    state["stats"] = {}
    return changes


# ---------------------------------------------------------------------------
# Lecture pour l'affichage (rapport HTML)
# ---------------------------------------------------------------------------
def _tendance(row):
    d = row.get("delta", 0.0)
    if d >= 1.5:
        return "↑"
    if d <= -1.5:
        return "↓"
    return "="


def rivalries_of(club_name, only_active=True):
    """Rivalités d'un club : liste de dicts triée (rang, intensité décroissante)
    {"adversaire", "type", "type_label", "rang", "rang_label", "intensite", "nom",
     "tendance", "since", "actif"}."""
    name = _n(club_name)
    pairs = _state()["pairs"]
    out = []
    for key, row in pairs.items():
        if name not in (key[0], key[1]):
            continue
        if only_active and not _is_active(row):
            continue
        out.append(_view(key, row, key[1] if key[0] == name else key[0]))
    out.sort(key=lambda r: (not r["actif"], r["rang"], -r["intensite"], r["adversaire"]))
    return out


def rivalries_among(club_names, only_active=True):
    """Rivalités dont les DEUX clubs font partie de `club_names` (ex. un
    championnat). Liste de dicts {"club_a", "club_b", ...} triée (rang, intensité)."""
    names = {_n(n) for n in club_names}
    pairs = _state()["pairs"]
    out = []
    for key, row in pairs.items():
        if key[0] in names and key[1] in names:
            if only_active and not _is_active(row):
                continue
            v = _view(key, row, key[1])
            v["club_a"], v["club_b"] = key[0], key[1]
            out.append(v)
    out.sort(key=lambda r: (r["rang"], r["type"] != TYPE_GEO, -r["intensite"], r["club_a"]))
    return out


def _view(key, row, adversaire):
    return {"adversaire": adversaire, "type": key[2], "type_label": TYPE_LABELS.get(key[2], key[2]),
            "rang": row["rang"], "rang_label": RANG_LABELS.get(row["rang"], str(row["rang"])),
            "intensite": round(row["intensite"]), "nom": row.get("nom"),
            "tendance": ("=" if key[2] == TYPE_GEO else _tendance(row)),
            "since": row.get("since", 0), "actif": _is_active(row)}


def history_of(club_name, limit=20):
    """Évolutions récentes (naissances, changements de rang, extinctions) touchant un club."""
    name = _n(club_name)
    ev = [e for e in _state()["log"] if name in (e["a"], e["b"])]
    return ev[-limit:][::-1]


def recent_changes(limit=30):
    """Évolutions les plus récentes de tout le monde, la plus récente d'abord."""
    return _state()["log"][-limit:][::-1]
