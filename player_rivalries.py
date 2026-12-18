# -*- coding: utf-8 -*-
"""
player_rivalries.py — Système des "Rivalités entre joueurs" (v13.3.0).

# v13.3.0 : module entièrement nouveau.

Deux types de rival :

  - rivalité de POSTE (type 'poste') : deux joueurs de même poste (ou de poste voisin, cf. POSTE_GROUPES), tous deux
    titulaires et parmi les meilleurs mondiaux, dans deux clubs reliés par une rivalité de clubs active (cf. rivalries.py),
    pendant au moins A_MIN_SEASONS saisons consécutives ;
  - rivalité de GÉNÉRATION (type 'generation') : deux "gros" joueurs (top B_POOL mondial par valeur) nés à moins de
    B_AGE_GAP ans d'écart, dont la valeur reste proche (B_VALUE_BAND) pendant au moins B_MIN_SEASONS saisons consécutives.

Chaque rivalité garde un BILAN qui se remplit saison après saison : duels directs (matchs entre leurs clubs ou leurs
sélections auxquels les deux ont réellement pris part), trophées collectifs et distinctions individuelles de chacun PENDANT
la rivalité, et le vainqueur à la fin. Une rivalité se termine (motif : retraite, plus rivaux de poste, écart de niveau,
éteinte) : elle passe alors du bloc "Rivalité en cours" au bloc "Rivalité passée" de l'onglet « Relation » de la fiche joueur.
À la retraite d'un joueur, TOUTES ses rivalités sont donc clôturées et la fiche Retraité n'affiche plus que des rivalités passées.

Comme rivalries.py / football_groups.py, tout est indexé PAR NOM (jamais par objet Player) et l'état vit dans UN SEUL dict
mutable de run_simulation.py (player_rivalries_state), capturé/restauré par les checkpoints et réattaché à chaque saison
via set_context().

Ce module ne dépend que de rivalries.py : il n'importe ni match.py ni players.py (pas d'import circulaire).
"""

import rivalries

# v13.3.0
VERSION = "13.3.0"

# v13.3.0
TYPE_POSTE = "poste"
TYPE_GEN = "generation"
TYPE_LABELS = {TYPE_POSTE: "De poste", TYPE_GEN: "De génération"}

# v13.3.0 : motifs de fin
MOTIF_LABELS = {
    "retraite": "Retraite d'un des deux joueurs",
    "plus_rivaux": "Les deux joueurs ne se disputent plus le même poste",
    "ecart_niveau": "Écart de niveau devenu trop grand",
    "eteinte": "Rivalité éteinte (plus d'enjeu)",
}

# ---------------------------------------------------------------------------
# Réglages (tout est regroupé ici pour pouvoir équilibrer sans toucher au code)
# ---------------------------------------------------------------------------

# v13.3.0 : postes considérés comme "similaires" (abréviations de match.Post.abrv). Un latéral droit et un latéral gauche, par
# exemple, se disputent le même couloir ; un 9 ne rivalise pas avec un milieu.
POSTE_GROUPES = {
    "G": "G", "DC": "DC", "DD": "LAT", "DG": "LAT", "MD": "MD", "M": "MIL", "MO": "MIL",
    "AD": "AIL", "AG": "AIL", "BU": "BU",
}
# v13.3.0 : familles larges (bonus d'intensité pour deux rivaux de génération qui jouent dans la même famille)
POSTE_FAMILLES = {
    "G": "G", "DC": "DEF", "DD": "DEF", "DG": "DEF", "MD": "MIL", "M": "MIL", "MO": "MIL",
    "AD": "ATT", "AG": "ATT", "BU": "ATT",
}

# v13.3.0 --- Type A : rival de poste -----------------------------------------
A_ENABLED = True
A_MIN_SEASONS = 2            # saisons consécutives dans deux clubs rivaux avant l'attribution
A_POOL = 300                 # seuls les A_POOL meilleurs joueurs du monde (par valeur) peuvent être rivaux de poste
A_MAX_CLUB_RANG = 2          # rang maximal (1 = majeure, 2 = importante) de la rivalité de clubs requise
A_MIN_START_SHARE = 0.4      # part minimale de matchs de club débutés (si l'info existe)
A_START_INTENSITE = 45.0
A_END_GAP = 2                # saisons consécutives sans remplir les critères avant la fin de la rivalité
A_MAX_BIRTHS = 6             # plafond de naissances par saison

# v13.3.0 --- Type B : rival de génération ------------------------------------
B_ENABLED = True
B_POOL = 40                  # "gros joueurs" : top B_POOL mondial par valeur
B_AGE_GAP = 3                # écart d'âge maximal (même génération)
B_VALUE_BAND = 0.15          # écart de valeur toléré pour naître : min/max >= 1 - B_VALUE_BAND
B_KEEP_BAND = 0.30           # écart toléré pour CONTINUER (hystérésis)
B_MIN_SEASONS = 4            # saisons consécutives "au même niveau" avant l'attribution (4 à 5 ans)
B_GRACE = 1                  # saisons ratées tolérées avant de remettre le compteur de naissance à zéro
B_START_INTENSITE = 50.0
B_SAME_FAMILY_BONUS = 10.0
B_END_GAP = 2
B_MAX_BIRTHS = 4

# v13.3.0 --- Évolution de l'intensité ----------------------------------------
INTENSITE_MAX = 100.0
END_BELOW = 10.0             # en dessous : rivalité éteinte
PTS_DUEL = 4.0               # chaque duel direct (les deux joueurs présents)
PTS_DUEL_CUP = 2.0           # bonus si le duel est un match à élimination (tour renseigné)
PTS_HONOUR_SHARE = 1.5       # par point de poids de trophée/distinction remporté par l'un des deux
COOLING = 3.0                # refroidissement annuel
MIN_AVAIL_DUEL = 0.5         # un duel ne compte que si chacun a disputé >= 50 % des matchs de son équipe

# v13.3.0 --- Bilan : poids des trophées/distinctions pour désigner le vainqueur
HONOUR_WEIGHTS = {
    "ucl": 4, "wc": 5, "euro": 3, "copa_america": 3, "can": 3, "coupe_asie": 2, "coupe_oceanie": 1,
    "uel": 2, "uecl": 1, "usc": 1, "champ": 3, "cupn": 1, "sup_cupn": 1, "nation_league": 1,
    "bo": 6, "bocaf": 3, "uefam": 3, "toty": 2, "sdom": 2, "pk": 2, "yas": 3, "gobo": 1,
}
HONOUR_DEFAULT_WEIGHT = 1
WINNER_TIE_MARGIN = 0.10     # écart relatif de score en dessous duquel on parle d'égalité

# v13.3.0 --- Effet en match : motivation de deux rivaux qui se retrouvent (cf. duel_effect, appelé par match.py) -----------
DUEL_EFFECT_ENABLED = True
# Bonus maximal (à intensité 100) sur la force utilisée par l'équipe dans la rencontre : +1,5 % -- un petit effet, jamais un
# renversement systématique. Le moteur ne compare que l'ATTAQUE de l'équipe à domicile et la DÉFENSE de l'équipe visiteuse :
# un rival offensif motive l'attaque de son équipe quand elle reçoit, un rival défensif motive la défense de son équipe quand
# elle se déplace (un rival offensif en déplacement ou un rival défensif à domicile n'ont donc aucun effet, sans biais global :
# le match retour inverse les rôles).
DUEL_MOTIVATION_MAX = 0.015
_DUEL_POSTES_ATQ = {"BU", "MO", "AD", "AG", "M"}
_DUEL_POSTES_DEF = {"DC", "MD", "DD", "DG", "G"}

LOG_MAX = 400

# ---------------------------------------------------------------------------
# État (un seul dict, capturé par les checkpoints)
# ---------------------------------------------------------------------------


# v13.3.0
def _new_state():
    return {
        "pairs": {},      # {(nom_a, nom_b, type): ligne} -- nom_a < nom_b
        "pending": {},    # {(nom_a, nom_b, type): {"streak", "first", "last", "miss"}} : rivalités naissantes
        "log": [],        # [{"season", "a", "b", "type", "event", "detail"}]
        "rev": 0,
    }


# v13.3.0
def initial_state():
    """Registre de départ (vide) -- à utiliser par run_simulation.py pour SEEDER player_rivalries_state."""
    return _new_state()


# v13.3.0
_CTX = {"state": None, "season": None}


# v13.3.0
def set_context(state, season_label=None):
    """À appeler une fois par saison (run_simulation.py) : `state` est le dict réel player_rivalries_state (capturé/restauré
    par les checkpoints). Complète un vieux registre (clés manquantes)."""
    if state is not None:
        for k, v in _new_state().items():
            state.setdefault(k, v)
    _CTX["state"] = state
    _CTX["season"] = season_label


# v13.3.0
def _state():
    if _CTX["state"] is None:
        _CTX["state"] = _new_state()   # filet de sécurité (script isolé, tests...)
    return _CTX["state"]


# v13.3.0
def _key(a, b, type_):
    return (a, b, type_) if a <= b else (b, a, type_)


# v13.3.0
def _log(state, season, a, b, type_, event, detail=""):
    state["log"].append({"season": season, "a": a, "b": b, "type": type_, "event": event, "detail": detail})
    if len(state["log"]) > LOG_MAX:
        del state["log"][:len(state["log"]) - LOG_MAX]


# ---------------------------------------------------------------------------
# Lecture des joueurs (tout en getattr : tolère de vieux objets de sauvegarde)
# ---------------------------------------------------------------------------

# v13.3.0
def _snap(p):
    """Photo d'un joueur (club propriétaire, poste, nation, valeur, âge) -- gardée dans la rivalité pour l'affichage, même
    si le joueur prend sa retraite plus tard."""
    club = getattr(p, "loan_parent", None) or getattr(p, "club", None)
    post = getattr(p, "post", None)
    nat = getattr(p, "nat", None)
    return {
        "club": club if isinstance(club, str) else None,
        "abrv": getattr(post, "abrv", None),
        "post": getattr(post, "nom", None),
        "nat": getattr(nat, "nom", None) if nat is not None and not isinstance(nat, str) else nat,
        "valeur": round(float(getattr(p, "valeur", 0) or 0), 2),
        "age": getattr(p, "age", None),
    }


# v13.3.0
def _is_senior_club(club):
    """Club de l'équipe première (ni U21, ni équipe B/C, ni sans-club)."""
    if not isinstance(club, str) or not club.strip():
        return False
    if club.endswith(" U21"):
        return False
    try:
        return rivalries._root(club) == club
    except Exception:
        return True


# v13.3.0
def _last_history(p, season):
    h = getattr(p, "season_history", None) or []
    if h and h[-1].get("saison") == season:
        return h[-1]
    return None


# v13.3.0
def _played_club(p, season):
    """Club AVEC lequel le joueur a disputé la saison (le mercato a pu le changer depuis)."""
    h = _last_history(p, season)
    if h and isinstance(h.get("club"), str):
        return h["club"]
    return getattr(p, "club", None)


# v13.3.0
def _share(p, season, key, total):
    """Part (0..1) de matchs `key` (matchs_joues / titularisations / matchs_joues_selection) sur `total` matchs de l'équipe.
    None si l'info n'existe pas."""
    h = _last_history(p, season)
    if h is None or not total:
        return None
    v = h.get(key)
    if v is None:
        return None
    return min(1.0, float(v) / float(total))


# v13.3.0
def _honour_weight(kind):
    return HONOUR_WEIGHTS.get(kind, HONOUR_DEFAULT_WEIGHT)


# v13.3.0
def _season_honours(p, season):
    """Trophées collectifs et distinctions individuelles de la saison (cf. player_history.trophy_history / award_history)."""
    out = []
    for h in (getattr(p, "trophy_history", None) or []):
        if h.get("saison") == season:
            out.append({"saison": season, "kind": h.get("kind"), "label": h.get("competition") or h.get("kind"),
                        "collectif": True, "w": _honour_weight(h.get("kind"))})
    for h in (getattr(p, "award_history", None) or []):
        if h.get("saison") == season:
            out.append({"saison": season, "kind": h.get("kind"), "label": h.get("label") or h.get("kind"),
                        "collectif": False, "w": _honour_weight(h.get("kind"))})
    return out


# ---------------------------------------------------------------------------
# Création / fin d'une rivalité
# ---------------------------------------------------------------------------

# v13.3.0
def _new_row(a, b, type_, since, intensite, snap_a, snap_b):
    return {
        "a": a, "b": b, "type": type_, "since": since, "until": None, "actif": 1, "motif": None,
        "intensite": float(intensite), "delta": 0.0, "seasons": 0, "gap": 0,
        "duels": {"a": 0, "n": 0, "b": 0},   # victoires du CLUB/de la SÉLECTION de a, nuls, victoires de ceux de b
        "honours_a": [], "honours_b": [],
        "pts_a": 0, "pts_b": 0, "winner": None,
        "info_a": snap_a, "info_b": snap_b,
    }


# v13.3.0
def _active_count(state, name, type_):
    n = 0
    for key, row in state["pairs"].items():
        if key[2] == type_ and row.get("actif") and name in (key[0], key[1]):
            n += 1
    return n


# v13.3.0
def _score_and_winner(row):
    """Calcule pts_a / pts_b (somme des poids des trophées + distinctions) et le vainqueur ('a', 'b' ou 'egalite')."""
    row["pts_a"] = sum(h["w"] for h in row["honours_a"])
    row["pts_b"] = sum(h["w"] for h in row["honours_b"])
    pa, pb = row["pts_a"], row["pts_b"]
    if max(pa, pb) == 0 or abs(pa - pb) <= WINNER_TIE_MARGIN * max(pa, pb):
        # Départage éventuel aux duels directs (club/sélection), sinon égalité.
        da, db = row["duels"]["a"], row["duels"]["b"]
        if max(pa, pb) > 0 or da == db:
            return "egalite"
        return "a" if da > db else "b"
    return "a" if pa > pb else "b"


# v13.3.0
def _close(state, row, season, motif):
    """Clôture une rivalité : date de fin, motif, vainqueur. Elle passe dans le bloc « Rivalité passée »."""
    row["actif"] = 0
    row["until"] = season
    row["motif"] = motif
    row["winner"] = _score_and_winner(row)
    row["delta"] = 0.0
    state["rev"] = state.get("rev", 0) + 1
    _log(state, season, row["a"], row["b"], row["type"], "fin", motif)


# ---------------------------------------------------------------------------
# Duels directs
# ---------------------------------------------------------------------------

# v13.3.0
def _count_duels(row, pa, pb, season, clubs_by_name, nations_by_name):
    """Ajoute à `row` les duels directs de la saison : matchs entre le club (ou la sélection) de chacun, auxquels les deux ont
    réellement pris part (>= MIN_AVAIL_DUEL des matchs de leur équipe). Renvoie (nb_duels, nb_duels_a_elimination)."""
    n_duels = n_cup = 0
    scopes = (
        (clubs_by_name, _played_club(pa, season), _played_club(pb, season), "matchs_joues"),
        (nations_by_name, (_snap(pa).get("nat")), (_snap(pb).get("nat")), "matchs_joues_selection"),
    )
    for registry, ta, tb, key in scopes:
        if not registry or not ta or not tb or ta == tb:
            continue
        ca, cb = registry.get(ta), registry.get(tb)
        hist = getattr(ca, "historique", None) if ca is not None else None
        if not hist:
            continue
        total_a = len(hist)
        total_b = len(getattr(cb, "historique", None) or []) if cb is not None else 0
        sa, sb = _share(pa, season, key, total_a), _share(pb, season, key, total_b)
        if sa is None or sb is None or sa < MIN_AVAIL_DUEL or sb < MIN_AVAIL_DUEL:
            continue
        for m in hist:
            if m.get("adversaire") != tb:
                continue
            n_duels += 1
            if m.get("tour"):
                n_cup += 1
            res = m.get("resultat")
            if res == "victoire":
                row["duels"]["a"] += 1
            elif res == "defaite":
                row["duels"]["b"] += 1
            else:
                row["duels"]["n"] += 1
    return n_duels, n_cup


# v13.3.0 : copie légère des matchs de la saison. player_saison() VIDE l'historique des clubs en fin de saison : on le copie
# donc juste AVANT son appel (run_simulation.py) puis on le passe à evolve_player_rivalries().
class _HistoryView:
    __slots__ = ("historique",)

    def __init__(self, historique):
        self.historique = historique


# v13.3.0
def snapshot_histories(clubs_by_name=None, nation_histories=None):
    """Renvoie (clubs_by_name, nations_by_name) : {nom: _HistoryView} avec une COPIE des matchs de la saison.
    clubs_by_name   : {nom de club: Club} (matchs dans Club.historique) ;
    nation_histories: {nom de nation: liste de matchs} (cf. nation_historique_par_nom)."""
    clubs = {}
    for nom, c in (clubs_by_name or {}).items():
        clubs[nom] = _HistoryView(list(getattr(c, "historique", None) or []))
    nations = {}
    for nom, h in (nation_histories or {}).items():
        h = getattr(h, "historique", h)
        nations[nom] = _HistoryView(list(h or []) if isinstance(h, (list, tuple)) else [])
    return clubs, nations


# ---------------------------------------------------------------------------
# Évolution (une fois par saison)
# ---------------------------------------------------------------------------

# v13.3.0
def _eligible(plist):
    """{nom: (joueur, photo)} des joueurs actifs ayant un club de première équipe (ni U21, ni équipe B/C)."""
    out = {}
    for p in plist:
        snap = _snap(p)
        if not _is_senior_club(snap["club"]) or not snap["abrv"]:
            continue
        out[p.name] = (p, snap)
    return out


# v13.3.0
def _candidates_poste(elig, season, clubs_by_name):
    """Paires {clé: (nom_a, nom_b)} de rivaux de poste potentiels CETTE saison : le meilleur titulaire de chaque groupe de poste
    de deux clubs reliés par une rivalité active (rang <= A_MAX_CLUB_RANG)."""
    ranked = sorted(elig.values(), key=lambda t: -t[1]["valeur"])[:A_POOL]
    best = {}   # (club, groupe) -> nom du meilleur titulaire
    for p, snap in ranked:
        grp = POSTE_GROUPES.get(snap["abrv"])
        if not grp:
            continue
        club = snap["club"]
        hist = getattr(clubs_by_name.get(club), "historique", None) if clubs_by_name else None
        start = _share(p, season, "titularisations", len(hist) if hist else 0)
        if start is not None and start < A_MIN_START_SHARE:
            continue
        best.setdefault((club, grp), p.name)   # `ranked` est trié : le premier rencontré est le meilleur
    cands = {}
    for ckey, crow in rivalries._state()["pairs"].items():
        if not crow.get("actif", 1) or crow.get("rang", 9) > A_MAX_CLUB_RANG:
            continue
        ca, cb = ckey[0], ckey[1]
        for grp in set(POSTE_GROUPES.values()):
            na, nb = best.get((ca, grp)), best.get((cb, grp))
            if na and nb and na != nb:
                key = _key(na, nb, TYPE_POSTE)
                cands[key] = (key[0], key[1])
    return cands


# v13.3.0
def _gen_ok(sa, sb, band):
    """Critère de génération : écart d'âge, niveau proche, clubs différents."""
    if sa["age"] is None or sb["age"] is None:
        return False
    if abs(sa["age"] - sb["age"]) > B_AGE_GAP:
        return False
    hi, lo = max(sa["valeur"], sb["valeur"]), min(sa["valeur"], sb["valeur"])
    if hi <= 0 or lo / hi < 1.0 - band:
        return False
    return sa["club"] != sb["club"]


# v13.3.0
def _candidates_gen(elig):
    ranked = sorted(elig.items(), key=lambda kv: -kv[1][1]["valeur"])[:B_POOL]
    cands = {}
    for i in range(len(ranked)):
        for j in range(i + 1, len(ranked)):
            (na, (_pa, sa)), (nb, (_pb, sb)) = ranked[i], ranked[j]
            if _gen_ok(sa, sb, B_VALUE_BAND):
                key = _key(na, nb, TYPE_GEN)
                cands[key] = (key[0], key[1])
    return cands


# v13.3.0
def _update_active(state, season, elig, retired_objs, clubs_by_name, nations_by_name, cands_all, changes):
    """Met à jour les rivalités en cours : saisons, duels, trophées, intensité ; applique les motifs de fin."""
    for key, row in list(state["pairs"].items()):
        if not row.get("actif"):
            continue
        a, b = row["a"], row["b"]
        # 1) Retraite d'un des deux : on clôture (le bilan est celui de la dernière saison jouée).
        if a in retired_objs or b in retired_objs:
            # v13.3.0 : la DERNIÈRE saison du joueur qui prend sa retraite compte encore dans le bilan (duels + trophées)
            pa = (retired_objs.get(a) or (elig.get(a) or (None,))[0])
            pb = (retired_objs.get(b) or (elig.get(b) or (None,))[0])
            if pa is not None and pb is not None:
                _count_duels(row, pa, pb, season, clubs_by_name, nations_by_name)
                row["honours_a"].extend(_season_honours(pa, season))
                row["honours_b"].extend(_season_honours(pb, season))
                row["seasons"] += 1
                row["last_season"] = season
            _close(state, row, row.get("last_season") or season, "retraite")
            changes.append({"season": season, "a": a, "b": b, "type": row["type"], "event": "fin", "motif": "retraite"})
            continue
        if a not in elig or b not in elig:
            continue   # absent un an (U21 / sans club...) : on ne touche à rien
        (pa, sa), (pb, sb) = elig[a], elig[b]
        row["info_a"], row["info_b"] = sa, sb
        row["seasons"] += 1
        row["last_season"] = season
        # 2) Duels directs + trophées de la saison.
        n_duels, n_cup = _count_duels(row, pa, pb, season, clubs_by_name, nations_by_name)
        ha, hb = _season_honours(pa, season), _season_honours(pb, season)
        row["honours_a"].extend(ha)
        row["honours_b"].extend(hb)
        # 3) Intensité.
        pts = n_duels * PTS_DUEL + n_cup * PTS_DUEL_CUP + PTS_HONOUR_SHARE * sum(h["w"] for h in ha + hb)
        ancienne = row["intensite"]
        row["intensite"] = max(0.0, min(INTENSITE_MAX, ancienne + pts - COOLING))
        row["delta"] = round(row["intensite"] - ancienne, 1)
        # 4) Critères structurels : sinon le compteur d'écart monte, et la rivalité se termine.
        if key in cands_all or (key[2] == TYPE_GEN and _gen_ok(sa, sb, B_KEEP_BAND)):
            row["gap"] = 0
        else:
            row["gap"] += 1
        fin_gap = A_END_GAP if key[2] == TYPE_POSTE else B_END_GAP
        motif = None
        if row["gap"] >= fin_gap:
            motif = "plus_rivaux" if key[2] == TYPE_POSTE else "ecart_niveau"
        elif row["intensite"] < END_BELOW:
            motif = "eteinte"
        if motif:
            _close(state, row, season, motif)
            changes.append({"season": season, "a": a, "b": b, "type": row["type"], "event": "fin", "motif": motif})


# v13.3.0
def _grow_pending(state, season, cands, type_, grace, elig=None, clubs_by_name=None, nations_by_name=None):
    """Met à jour les compteurs de rivalités naissantes : +1 saison pour les paires qui remplissent les critères, remise à zéro
    (ou tolérance `grace`) pour les autres."""
    pending, pairs = state["pending"], state["pairs"]
    for key in cands:
        if key in pairs:
            continue   # déjà en cours, ou terminée (une rivalité terminée ne renaît pas : son historique est conservé)
        # v13.3.0 : le mini-bilan ("duels", "honours_a/b") des saisons d'attente est repris à la naissance de la rivalité
        pe = pending.setdefault(key, {"streak": 0, "first": season, "last": None, "miss": 0,
                                      "duels": {"a": 0, "n": 0, "b": 0}, "honours_a": [], "honours_b": []})
        if pe["last"] != season:
            pe["streak"] += 1
            pe["last"] = season
            pe["miss"] = 0
            if elig is not None and key[0] in elig and key[1] in elig:
                pa, pb = elig[key[0]][0], elig[key[1]][0]
                _count_duels(pe, pa, pb, season, clubs_by_name, nations_by_name)
                pe["honours_a"].extend(_season_honours(pa, season))
                pe["honours_b"].extend(_season_honours(pb, season))
    for key in [k for k in pending if k[2] == type_ and k not in cands]:
        pe = pending[key]
        pe["miss"] += 1
        if pe["miss"] > grace:
            del pending[key]


# v13.3.0
def _births(state, season, elig, type_, min_seasons, max_births, start_intensite, changes):
    pending, pairs = state["pending"], state["pairs"]
    ready = [k for k, pe in pending.items() if k[2] == type_ and pe["streak"] >= min_seasons and pe["last"] == season]
    # Les paires les plus "chaudes" d'abord (valeur cumulée), pour que le plafond de naissances garde les plus grosses.
    ready.sort(key=lambda k: -((elig[k[0]][1]["valeur"] if k[0] in elig else 0) + (elig[k[1]][1]["valeur"] if k[1] in elig else 0)))
    nes = 0
    for key in ready:
        if nes >= max_births:
            break
        a, b, _t = key
        if a not in elig or b not in elig:
            continue
        # Un seul rival EN COURS par type et par joueur.
        if _active_count(state, a, type_) or _active_count(state, b, type_):
            continue
        sa, sb = elig[a][1], elig[b][1]
        intensite = start_intensite
        if type_ == TYPE_GEN and POSTE_FAMILLES.get(sa["abrv"]) == POSTE_FAMILLES.get(sb["abrv"]):
            intensite += B_SAME_FAMILY_BONUS
        row = _new_row(a, b, type_, pending[key]["first"], intensite, sa, sb)
        # v13.3.0 : on reprend le bilan des saisons d'attente (la rivalité "date" du début de la série)
        row["seasons"] = pending[key]["streak"]
        row["last_season"] = season
        row["duels"] = dict(pending[key]["duels"])
        row["honours_a"] = list(pending[key]["honours_a"])
        row["honours_b"] = list(pending[key]["honours_b"])
        pairs[key] = row
        del pending[key]
        state["rev"] = state.get("rev", 0) + 1
        nes += 1
        changes.append({"season": season, "a": a, "b": b, "type": type_, "event": "nait", "motif": None})
        _log(state, season, a, b, type_, "nait", f"depuis {row['since']}")


# v13.3.0
def evolve_player_rivalries(plist, season_label=None, retired_list=None, clubs_by_name=None, nations_by_name=None):
    """À appeler UNE FOIS par saison (run_simulation.py), APRÈS player_saison() et player_history.record_awards() :
    met à jour les rivalités en cours (duels, trophées, intensité, fin), puis attribue les nouvelles.

    plist          : joueurs ACTIFS (player_list) ;
    retired_list   : joueurs qui prennent leur retraite CETTE saison (leurs rivalités sont clôturées) ;
    clubs_by_name  : {nom de club: objet avec .historique} -- cf. snapshot_histories() ;
    nations_by_name: idem pour les sélections (duels en équipe nationale).
    Renvoie la liste des changements (naissances / fins) pour le rapport, vide si rien."""
    state = _state()
    season = season_label or _CTX["season"]
    changes = []
    elig = _eligible(plist)
    retired_objs = {getattr(r, "name", None): r for r in (retired_list or [])}
    retired_objs.pop(None, None)
    clubs_by_name = clubs_by_name or {}
    nations_by_name = nations_by_name or {}

    cands_poste = _candidates_poste(elig, season, clubs_by_name) if A_ENABLED else {}
    cands_gen = _candidates_gen(elig) if B_ENABLED else {}
    cands_all = {**cands_poste, **cands_gen}

    # 1) rivalités en cours
    _update_active(state, season, elig, retired_objs, clubs_by_name, nations_by_name, cands_all, changes)
    # 2) naissances : compteurs puis attribution
    if A_ENABLED:
        _grow_pending(state, season, cands_poste, TYPE_POSTE, 0, elig, clubs_by_name, nations_by_name)
        _births(state, season, elig, TYPE_POSTE, A_MIN_SEASONS, A_MAX_BIRTHS, A_START_INTENSITE, changes)
    if B_ENABLED:
        _grow_pending(state, season, cands_gen, TYPE_GEN, B_GRACE, elig, clubs_by_name, nations_by_name)
        _births(state, season, elig, TYPE_GEN, B_MIN_SEASONS, B_MAX_BIRTHS, B_START_INTENSITE, changes)
    return changes


# ---------------------------------------------------------------------------
# Effet en match (v13.3.0)
# ---------------------------------------------------------------------------
# v13.3.0 : {(club_domicile, club_visiteur): (mult_attaque_domicile, mult_defense_visiteur)} -- reconstruit à chaque saison par
# refresh_duel_index() (rien à sauvegarder : il se déduit du registre des rivalités et des clubs actuels des joueurs)
_DUEL = {"fx": {}}


# v13.3.0
def refresh_duel_index(plist):
    """À appeler au DÉBUT de chaque saison (run_simulation.py, après set_context) : repère, pour chaque rivalité EN COURS dont les
    deux joueurs sont en forme et dans deux clubs différents, le bonus de motivation de leurs clubs lors de leurs confrontations."""
    fx = {}
    if DUEL_EFFECT_ENABLED:
        by_name = {p.name: p for p in plist}
        for row in _state()["pairs"].values():
            if not row.get("actif"):
                continue
            pa, pb = by_name.get(row["a"]), by_name.get(row["b"])
            if pa is None or pb is None:
                continue
            if any(getattr(p, "injured_months", 0) > 0 or getattr(p, "long_injury", None) for p in (pa, pb)):
                continue   # un rival blessé ne motive personne
            ca, cb = getattr(pa, "club", None), getattr(pb, "club", None)
            if not isinstance(ca, str) or not isinstance(cb, str) or ca == cb:
                continue
            bonus = DUEL_MOTIVATION_MAX * max(0.0, min(1.0, row["intensite"] / INTENSITE_MAX))
            for home_p, away_p in ((pa, pb), (pb, pa)):
                hm = 1.0 + bonus if getattr(getattr(home_p, "post", None), "abrv", None) in _DUEL_POSTES_ATQ else 1.0
                am = 1.0 + bonus if getattr(getattr(away_p, "post", None), "abrv", None) in _DUEL_POSTES_DEF else 1.0
                if hm == 1.0 and am == 1.0:
                    continue
                key = (home_p.club, away_p.club)
                cur = fx.get(key, (1.0, 1.0))
                fx[key] = (max(cur[0], hm), max(cur[1], am))   # plusieurs rivalités entre deux clubs : pas de cumul
    _DUEL["fx"] = fx
    return len(fx)


# v13.3.0
def duel_effect(club_home, club_away):
    """(multiplicateur de l'attaque du club à domicile, multiplicateur de la défense du club visiteur) : (1.0, 1.0) sans duel de
    rivaux entre ces deux clubs. Appelé par match.py::Club.match()/cup_match() -- simple lecture de dictionnaire."""
    return _DUEL["fx"].get((club_home, club_away), (1.0, 1.0))


# ---------------------------------------------------------------------------
# Lecture pour l'affichage (onglet « Relation » de la fiche joueur)
# ---------------------------------------------------------------------------

# v13.3.0
def describe(view):
    """Résumé en une phrase d'une rivalité (vue du point de vue d'un joueur, cf. _view)."""
    fin = view["until"] if view["until"] else "aujourd'hui"
    d = view["duels"]
    txt = (f"Rivalité {view['type_label'].lower()} avec {view['rival']} de {view['since']} à {fin} ({view['seasons']} saison(s)). "
           f"{d['total']} duel(s) direct(s) : {d['win']} V - {d['draw']} N - {d['loss']} D. "
           f"Palmarès pendant la rivalité : {view['my_pts']} pt(s) contre {view['their_pts']}.")
    if not view["actif"]:
        txt += {"moi": f" Vainqueur : {view['me']}.", "rival": f" Vainqueur : {view['rival']}.",
                "egalite": " Aucun vainqueur (égalité)."}.get(view["winner"], "")
    return txt


# v13.3.0
def _view(row, name):
    """Rivalité vue depuis le joueur `name` ("moi" = name, "rival" = l'autre)."""
    is_a = (row["a"] == name)
    me, other = ("a", "b") if is_a else ("b", "a")
    duels = row["duels"]
    mine = row["honours_" + me]
    theirs = row["honours_" + other]
    winner = row.get("winner")
    if winner in ("a", "b"):
        winner = "moi" if winner == me else "rival"
    view = {
        "me": row[me], "rival": row[other], "type": row["type"], "type_label": TYPE_LABELS.get(row["type"], row["type"]),
        "since": row["since"], "until": row["until"], "actif": bool(row["actif"]),
        "motif": row["motif"], "motif_label": MOTIF_LABELS.get(row["motif"]),
        "seasons": row["seasons"], "intensite": round(row["intensite"], 1), "delta": row.get("delta", 0.0),
        "duels": {"win": duels[me], "draw": duels["n"], "loss": duels[other], "total": duels["a"] + duels["n"] + duels["b"]},
        "mine": list(mine), "theirs": list(theirs),
        "my_pts": sum(h["w"] for h in mine), "their_pts": sum(h["w"] for h in theirs),
        "winner": winner,
        "my_info": row["info_" + me], "rival_info": row["info_" + other],
    }
    view["summary"] = describe(view)
    return view


# v13.3.0
def all_of(name):
    """Toutes les rivalités (en cours puis passées, les plus récentes d'abord) du joueur `name`."""
    rows = [r for k, r in _state()["pairs"].items() if name in (k[0], k[1])]
    en_cours = [r for r in rows if r["actif"]]
    passees = sorted((r for r in rows if not r["actif"]), key=lambda r: (str(r["until"]), str(r["since"])), reverse=True)
    return [_view(r, name) for r in en_cours + passees]


# v13.3.0
def current_of(name):
    """Rivalités EN COURS du joueur (bloc « Rivalité en cours »)."""
    return [v for v in all_of(name) if v["actif"]]


# v13.3.0
def past_of(name):
    """Rivalités TERMINÉES du joueur, avec bilan (bloc « Rivalité passée »). Pour un retraité : toutes ses rivalités."""
    return [v for v in all_of(name) if not v["actif"]]


# v13.3.0
def has_any(name):
    return any(name in (k[0], k[1]) for k in _state()["pairs"])


# v13.3.0
def recent_changes(limit=30):
    return list(reversed(_state()["log"][-limit:]))


# v13.3.0
def between_players(name_a, name_b):
    """Rivalités (en cours d'abord, puis passées) qui lient DEUX joueurs, vues depuis `name_a`. Sert aux pages de distinctions
    (Ballon d'Or...) : « le lauréat et son dauphin sont rivaux »."""
    if not name_a or not name_b or name_a == name_b:
        return []
    return [v for v in all_of(name_a) if v["rival"] == name_b]
