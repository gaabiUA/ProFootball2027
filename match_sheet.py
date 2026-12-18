# -*- coding: utf-8 -*-
# v13.5.0 : nouveau module (fiche de match)
"""
match_sheet.py -- v13.5.0 : Fiche de match.

Chaque match (club senior, club U21, sélection A, sélection U21) a désormais SA page : match/<match_id>.html, générée à la demande.

Le moteur ne garde pas d'objet « match » : un match existe en deux exemplaires (un par équipe) dans club_match_events /
nation_match_events / événements des sélections U21, reliés par le même `match_id`. Ce module les FUSIONNE en une fiche unique :
  - build_index(...)  : index {match_id -> vues des deux équipes} de la saison (construit une fois, très léger) ;
  - get(index, mid)   : fiche assemblée à la demande (domicile / extérieur, score, buteurs, passeurs, compositions, séance de tirs au but) ;
  - goal_minutes(...) : minutes des buts COHÉRENTES avec les compositions (un buteur ne marque que pendant qu'il est sur le terrain,
                        un passeur est sur le terrain à la minute du but) -- remplace les anciennes minutes « fantômes » tirées au hasard ;
  - render(...)       : HTML de la page (thème du rapport, injecté par report_generator via le dict `H` de fonctions d'aide).

Aucune donnée n'est inventée : tout ce que la page affiche vient des événements déjà simulés (score, buteurs, passeurs, compositions,
entrées / sorties, clean sheet, séances de tirs au but). Les minutes de but sont tirées de façon déterministe (graine = match_id).
"""
import html
import random
import match_stats   # v13.5.0 : statistiques de match (cf. match_stats.py)
import match_moments   # v13.5.6 : moments clés et dynamique de match (cf. match_moments.py)
import match_anim   # v13.5.9 : animations des moments clés dans le viewer (cf. match_anim.py)
import json   # v13.5.9

# v13.5.0 : fiche de match (nouveau)
_ROW_OF = {"G": 3, "DG": 2, "DC": 2, "DD": 2, "MD": 1, "M": 1, "MO": 1, "AG": 0, "BU": 0, "AD": 0}
# v13.5.0 : fiche de match (nouveau)
_COL_ORDER = {"DG": 0, "DC": 1, "DD": 2, "MD": 0, "M": 1, "MO": 2, "AG": 0, "BU": 1, "AD": 2, "G": 0}
# v13.5.0 : fiche de match (nouveau)
_TAKER_ORDER = {"BU": 0, "AD": 1, "AG": 1, "MO": 2, "M": 3, "MD": 4, "DD": 5, "DG": 5, "DC": 6, "G": 9}
# v13.5.0 : fiche de match (nouveau)
GHOST_LABEL = "joueur non suivi (effectif incomplet)"   # v13.5.2 : libellé plus clair


# ---------------------------------------------------------------------------------------------------------------
# Index des matchs de la saison
# ---------------------------------------------------------------------------------------------------------------
# v13.5.0 : fiche de match (nouveau)
def build_index(events_by_scope, shootouts=None, xg=None):   # v13.5.0 : + xg {mid: {équipe: xG}}
    """events_by_scope : {"club": club_match_events, "nation": nation_match_events, "u21": {«France U21»: [...]}}.
    -> {"raw": {mid: {"scope", "views": {équipe: événement}}}, "by_pair": {frozenset(équipes): [mid]}, "shootouts", "cache"}."""
    raw, by_pair = {}, {}
    for scope, events in (events_by_scope or {}).items():
        for team, matches in (events or {}).items():
            for ev in matches or []:
                mid = ev.get("match_id")
                if mid is None:
                    continue
                r = raw.get(mid)
                if r is None:
                    r = raw[mid] = {"scope": scope, "views": {}}
                    by_pair.setdefault(frozenset((team, ev.get("adversaire"))), []).append(mid)
                r["views"][team] = ev
    for mids in by_pair.values():
        mids.sort()
    return {"raw": raw, "by_pair": by_pair, "shootouts": dict(shootouts or {}), "xg": dict(xg or {}), "cache": {}}


# v13.5.0 : fiche de match (nouveau)
def has(index, mid):
    return bool(index) and mid in index["raw"]


# v13.5.0 : fiche de match (nouveau)
def match_href(mid, depth=1):
    """Lien relatif vers la fiche du match (dossier match/ de la saison)."""
    return f"{'../' * depth}match/{mid}.html"


# v13.5.0 : fiche de match (nouveau)
def _intervals(lineup, end=90):   # v13.5.7 : + end (120 pour un match allé en prolongation)
    """{nom: (première minute, dernière minute)} d'après les compositions ; None si la composition est inconnue."""
    if lineup is None:
        return None
    out = {}
    for name, e in lineup.items():
        if e.get("titulaire"):
            out[name] = (1, e.get("sortie") or end)
        else:
            out[name] = (e.get("entree") or 1, e.get("sortie") or end)   # v13.5.3 : remplaçant expulsé
    return out


# v13.5.0 : fiche de match (nouveau)
def _iv(ivs, name, end=90):   # v13.5.7 : + end
    if ivs is None or name is None:
        return (1, end)
    return ivs.get(name, (1, end))


# v13.5.14 : minute d'un but du temps réglementaire pondérée (avant : tirage uniforme, donc 1/90 de chance pour CHAQUE minute, y compris la 1re).
# Dans la réalité les buts sont rares dans les toutes premières minutes (mise en route, aucun enjeu tactique encore décidé) et deviennent
# plus fréquents au fil du match (fatigue, espaces), avec un petit pic juste avant la mi-temps et en fin de match (temps additionnel inclus).
# Poids relatif d'une minute m (1-90) : base qui monte de 0,85 à 1,15, atténuée sur les 4 premières minutes, renforcée aux minutes 43-45 et 87-90.
_EARLY_W = {1: 0.12, 2: 0.30, 3: 0.50, 4: 0.75}


# v13.5.14
def _minute_weight(m):
    w = 0.85 + 0.30 * (m / 90.0)
    w *= _EARLY_W.get(m, 1.0)
    if 43 <= m <= 45:
        w *= 1.2
    elif m >= 87:
        w *= 1.25
    return w


# v13.5.14
def _weighted_minute(rng, lo, hi):
    """Minute dans [lo, hi] tirée avec _minute_weight (même rng que le reste : reste déterministe pour un match donné)."""
    if lo >= hi:
        return lo
    mins = range(lo, hi + 1)
    return rng.choices(mins, weights=[_minute_weight(m) for m in mins])[0]


# v13.6.5 : un gardien ne marque que dans les DERNIERS INSTANTS (il est monté sur un corner) : 88e-90e minute (118e-120e en prolongation)
GK_GOAL_FROM = 88
GK_GOAL_FROM_ET = 118


# v13.5.0 : fiche de match (nouveau)
# v13.5.7 : + et (match allé en prolongation) et et_goals = [{"scorer", "assist"}] des buts de CETTE équipe en prolongation (tirés par
# players._distribute_matches parmi les joueurs encore sur le terrain à la 90e) : ils tombent entre la 91e et la 120e minute ; les autres buts
# restent dans le temps réglementaire (1-90)
# v13.6.1 : + sp (detail["sp"] : {"pen": nom du buteur sur penalty ou None, "fk": [buteurs sur coup franc direct]}) -- ces buts sont repérés (clé "sp") et ne reçoivent pas de passeur
def goal_minutes(mid, team, score, scorers, passers, lineup, et=False, et_goals=None, sp=None):
    """Buts de `team` dans le match `mid` : [{"minute", "scorer", "assist"}] triés par minute.
    scorer / assist = nom du joueur suivi, ou None (but d'un joueur hors effectif suivi / but sans passeur suivi).
    Contraintes : le buteur est sur le terrain à la minute du but ; le passeur aussi ; deux buts d'une équipe ne tombent jamais
    à la même minute (sauf manque de place). Déterministe : graine (match_id, équipe)."""
    rng = random.Random(f"{mid}|{team}|goals")
    end = 120 if et else 90   # v13.5.7
    ivs = _intervals(lineup, end)

    # v13.6.4 : intervalle STRICT pour placer un but / une passe décisive. Avant : (entrée, sortie) inclusifs, donc un joueur remplacé à la 71e
    #           pouvait marquer à la 71e sur une passe de son remplaçant (entré à la 71e) -- les deux étaient « sur le terrain » à la même minute.
    #           Désormais : le sortant n'a plus d'action à partir de la minute de son remplacement (sortie - 1 au plus tard) et l'entrant n'en a
    #           qu'après sa minute d'entrée (entrée + 1 au plus tôt). Repli sur l'intervalle large si l'intervalle strict est vide (entrée à la 90e...).
    def _evi(name):
        lo_, hi_ = _iv(ivs, name, end)
        e_ = ((lineup or {}).get(name) or {}) if (ivs is not None and name is not None) else {}
        lo2 = lo_ + 1 if (not e_.get("titulaire") and e_.get("entree")) else lo_
        hi2 = hi_ - 1 if e_.get("sortie") else hi_
        return (lo2, hi2) if lo2 <= hi2 else (lo_, hi_)

    # v13.6.5 : un joueur est-il GARDIEN dans cette composition ? (même lecture du poste que le panneau d'animation : « role » sinon « post »)
    def _is_gk(name):
        e_ = ((lineup or {}).get(name) or {}) if name is not None else {}
        return (e_.get("role") or e_.get("post")) == "G"

    et_goals = list(et_goals or [])[:score]   # v13.5.7
    # v13.5.7 : buteurs et passeurs des buts de prolongation retirés des totaux : ils sont placés à part (minutes 91-120)
    sc_left = {x["name"]: int(x.get("buts") or 0) for x in scorers or []}
    pa_left = {x["name"]: int(x.get("passes") or 0) for x in passers or []}
    for g in et_goals:
        if sc_left.get(g.get("scorer"), 0) > 0:
            sc_left[g["scorer"]] -= 1
        if pa_left.get(g.get("assist"), 0) > 0:
            pa_left[g["assist"]] -= 1
    reg_score = score - len(et_goals)
    names = []
    for n_, c_ in sc_left.items():
        names += [n_] * c_
    names = names[:reg_score]
    names += [None] * max(0, reg_score - len(names))
    rng.shuffle(names)
    goals = [{"scorer": n, "assist": None, "minute": None, "approx": False} for n in names]
    # v13.6.1 : penalty / coups francs directs : le but porte sa nature (g["sp"] = "pen" / "fk"), lue par match_moments
    for _sn, _sk in ([(sp.get("pen"), "pen")] + [(_x, "fk") for _x in (sp.get("fk") or [])]) if sp else []:
        if _sn:
            for g in goals:
                if g["scorer"] == _sn and "sp" not in g:
                    g["sp"] = _sk
                    break
    credits = []
    for n_, c_ in pa_left.items():
        credits += [n_] * c_
    rng.shuffle(credits)
    for passer in credits:
        free = [g for g in goals if g["assist"] is None and g["scorer"] != passer and "sp" not in g]   # v13.6.1 : ni penalty ni coup franc direct
        # v13.6.5 : jamais un gardien passeur ET un gardien buteur sur le même but (relance du gardien -> finition d'un joueur de champ)
        if _is_gk(passer):
            free = [g for g in free if not _is_gk(g["scorer"])] or free
        if not free:
            free = [g for g in goals if g["assist"] is None and g["scorer"] != passer]   # v13.6.1 : repli (cohérence avec les passes du joueur)
        if not free:
            break
        pl, ph = _evi(passer)   # v13.6.4 : _evi au lieu de _iv (pas de but / passe à la minute d'un remplacement)
        ok = []
        for g in free:
            sl, sh = _evi(g["scorer"])   # v13.6.4
            if max(pl, sl) <= min(ph, sh):
                ok.append(g)
        if ok:
            rng.choice(ok)["assist"] = passer
        else:   # cas rare (buteur sorti avant l'entrée du passeur) : l'assist est conservé (cohérence avec les stats du joueur)
            g = rng.choice(free)
            g["assist"], g["approx"] = passer, True
    used = set()
    for g in goals:
        lo, hi = _evi(g["scorer"])   # v13.6.4 : _evi au lieu de _iv
        if g["assist"] is not None and not g["approx"]:
            pl, ph = _evi(g["assist"])   # v13.6.4
            lo, hi = max(lo, pl), min(hi, ph)
        hi = max(lo, min(hi, 90))   # v13.5.7 : un but du temps réglementaire tombe avant la 90e
        # v13.6.5 : BUT DE GARDIEN = derniers instants du temps réglementaire (88e-90e) : le gardien est monté sur un corner (score à rattraper, dernière minute).
        #           Si son intervalle (ou celui du passeur) ne permet pas ces minutes, on garde l'intervalle d'origine (cas rare).
        if _is_gk(g["scorer"]):
            g["gks"] = True
            if max(lo, GK_GOAL_FROM) <= hi:
                lo = max(lo, GK_GOAL_FROM)
        if _is_gk(g["assist"]):
            g["gka"] = True   # v13.6.5 : passeur gardien -> relance depuis son but (cf. match_anim.shot_profile)
        # v13.5.14 : tirage pondéré (1re minute rare) au lieu de rng.randint(lo, hi)
        minute = _weighted_minute(rng, lo, hi)
        for _ in range(12):
            if minute not in used:
                break
            minute = _weighted_minute(rng, lo, hi)
        used.add(minute)
        g["minute"] = minute
    # v13.5.7 : buts de la prolongation : 91e-120e minute, buteur et passeur sur le terrain
    for eg in et_goals:
        lo, hi = _evi(eg.get("scorer"))   # v13.6.4 : _evi au lieu de _iv
        if eg.get("assist") is not None:
            pl, ph = _evi(eg["assist"])   # v13.6.4
            lo, hi = max(lo, pl), min(hi, ph)
        lo, hi = max(lo, 91), min(hi, 120)
        if lo > hi:
            lo = hi = 91 if hi < 91 else hi
        # v13.6.5 : but de gardien en prolongation = derniers instants de la prolongation (118e-120e)
        _egk = _is_gk(eg.get("scorer"))
        if _egk and max(lo, GK_GOAL_FROM_ET) <= hi:
            lo = max(lo, GK_GOAL_FROM_ET)
        minute = rng.randint(lo, hi)
        for _ in range(12):
            if minute not in used:
                break
            minute = rng.randint(lo, hi)
        used.add(minute)
        goals.append({"scorer": eg.get("scorer"), "assist": eg.get("assist"), "minute": minute, "approx": False, "et": True,
                      "gks": _egk, "gka": _is_gk(eg.get("assist"))})   # v13.6.5 : drapeaux gardien buteur / gardien passeur
    goals.sort(key=lambda g: g["minute"])
    # v13.6.6 : poste du buteur (pp) et du passeur (ap) sur chaque but : ils orientent le TYPE de but (cf. match_anim._goal_weights)
    for g in goals:
        g["pp"] = ((lineup or {}).get(g["scorer"]) or {}).get("role") or ((lineup or {}).get(g["scorer"]) or {}).get("post") if g["scorer"] else None
        g["ap"] = ((lineup or {}).get(g["assist"]) or {}).get("role") or ((lineup or {}).get(g["assist"]) or {}).get("post") if g["assist"] else None
    return goals


# v13.5.0 : fiche de match (nouveau)
def _subs(lineup):
    """[(minute, sortant, entrant)] : chaque remplaçant remplace un titulaire à la même minute (cf. playing_time.build_match_lineups)."""
    if not lineup:
        return []
    outs = {}
    for n, e in lineup.items():
        # v13.5.7 : tout joueur remplacé (un remplaçant peut lui-même être remplacé en prolongation), pas seulement les titulaires
        if e.get("sortie") and not any(c["t"] == "R" for c in e.get("cards", [])):   # v13.5.3 : un expulsé n'est pas remplacé
            outs.setdefault(e["sortie"], []).append(n)
    out = []
    for n, e in lineup.items():
        if not e.get("titulaire") and e.get("entree"):
            lst = outs.get(e["entree"]) or []
            out.append((e["entree"], lst.pop(0) if lst else None, n))
    out.sort(key=lambda t: t[0])
    return out


# ---------------------------------------------------------------------------------------------------------------
# Assemblage d'une fiche
# ---------------------------------------------------------------------------------------------------------------
# v13.5.0 : fiche de match (nouveau)
def _side(name, ev):
    return {"name": name, "ev": ev, "lineup": (ev or {}).get("lineup"), "scorers": (ev or {}).get("scorers") or [],
            "passers": (ev or {}).get("passers") or [], "clean_sheet": (ev or {}).get("clean_sheet"), "goals": []}


# v13.5.0 : fiche de match (nouveau)
# v13.5.0 : buts attendus (xG) du match, (domicile, extérieur) ou None
def _xg_of(index, mid, home, away):
    d = (index.get("xg") or {}).get(mid)
    if not d or home not in d or away not in d:
        return None
    return (d[home], d[away])


def get(index, mid):
    """Fiche assemblée du match `mid` (None si inconnu). Mise en cache dans l'index."""
    if not index:
        return None
    m = index["cache"].get(mid)
    if m is not None:
        return m
    r = index["raw"].get(mid)
    if r is None:
        return None
    views = r["views"]
    teams = list(views)
    home = next((t for t in teams if views[t].get("terrain") == "domicile"), None)
    if home is None:
        away_only = next((t for t in teams if views[t].get("terrain") == "exterieur"), None)
        home = next((t for t in teams if t != away_only), teams[0])
    ev_h = views[home]
    away_name = ev_h.get("adversaire")
    ev_a = views.get(away_name)
    neutral = ev_h.get("terrain") == "neutre"
    h, a = _side(home, ev_h), _side(away_name, ev_a)
    hs, as_ = ev_h["score_pour"], ev_h["score_contre"]
    h["score"], a["score"] = hs, as_
    # v13.5.7 : prolongation (du point de vue du domicile) : score à 90' et buts de la prolongation ; vue extérieure en secours (vue domicile absente)
    et_info = None
    _pro_h, _pro_a = ev_h.get("prolongation"), (ev_a or {}).get("prolongation")
    if _pro_h:
        et_info = {"score90": tuple(_pro_h["score90"]), "et": tuple(_pro_h["et"])}
    elif _pro_a:
        et_info = {"score90": tuple(_pro_a["score90"][::-1]), "et": tuple(_pro_a["et"][::-1])}
    for _i_, s in enumerate((h, a)):
        # v13.5.7 : buts de prolongation de l'équipe (buteur / passeur persistés) ; sans détail (ancienne sauvegarde, vue manquante) : buts anonymes
        _n_et = et_info["et"][_i_] if et_info else 0
        _etg = list((s["ev"] or {}).get("et_goals") or [])
        _etg = (_etg + [{"scorer": None, "assist": None}] * _n_et)[:_n_et]
        s["et_goals"] = _etg
        s["goals"] = goal_minutes(mid, s["name"], s["score"], s["scorers"], s["passers"], s["lineup"], et=bool(et_info), et_goals=_etg,
                                  sp=((s["ev"] or {}).get("detail") or {}).get("sp"))   # v13.6.1
    # fil des buts des deux équipes, score cumulé et mi-temps
    feed = sorted(([g["minute"], i, g] for i, s in enumerate((h, a)) for g in s["goals"]), key=lambda t: (t[0], t[1]))
    sh = sa = ht_h = ht_a = 0
    for minute, i, g in feed:
        if i == 0:
            sh += 1
        else:
            sa += 1
        g["running"] = (sh, sa)
        if minute <= 45:
            ht_h, ht_a = sh, sa
    pen = None
    raw_pen = (index.get("shootouts") or {}).get(mid)
    if raw_pen:
        if raw_pen["a"] == home:
            pen = {"home": raw_pen["pa"], "away": raw_pen["pb"], "attempts": raw_pen["attempts"]}
        elif raw_pen["b"] == home:
            pen = {"home": raw_pen["pb"], "away": raw_pen["pa"], "attempts": raw_pen["attempts"]}
    m = {"id": mid, "scope": r["scope"], "competition": ev_h.get("competition") or "", "tour": ev_h.get("tour"),
         "neutral": neutral, "home": h, "away": a, "ht": (ht_h, ht_a), "shootout": pen, "mirror_only": ev_a is None,
         "xg": _xg_of(index, mid, home, away_name),   # v13.5.0
         "et": et_info}   # v13.5.7 : {"score90": (dom, ext), "et": (dom, ext)} ou None
    index["cache"][mid] = m
    return m


# v13.5.0 : fiche de match (nouveau)
def view_scorers(index, mid, team):
    """Liste `scorers` de la vue de `team` au match `mid` dans l'index (None si absent). Sert à vérifier qu'une liste de buteurs affichée
    vient bien de la saison de l'index (identité de l'objet) avant d'utiliser les minutes de la fiche."""
    r = (index or {}).get("raw", {}).get(mid)
    ev = r["views"].get(team) if r else None
    return ev.get("scorers") if ev else None


# v13.5.0 : fiche de match (nouveau)
def goal_minutes_of(index, mid, team):
    """{joueur: [minutes]} des buts de `team` au match `mid` (pour l'affichage « Joueur 17' / 63' » des tableaux du rapport),
    ou None si le match n'est pas dans l'index."""
    m = get(index, mid)
    if m is None:
        return None
    side = m["home"] if m["home"]["name"] == team else m["away"] if m["away"]["name"] == team else None
    if side is None:
        return None
    out = {}
    for g in side["goals"]:
        if g["scorer"] is not None:
            out.setdefault(g["scorer"], []).append(g["minute"])
    return out


# ---------------------------------------------------------------------------------------------------------------
# Tirs au but (détail des tireurs : même principe que table.penalty_takers, mais à partir de la composition réelle du match)
# ---------------------------------------------------------------------------------------------------------------
# v13.5.0 : fiche de match (nouveau)
def shootout_kicks(m, side, score, attempts, note_of=None):   # v13.5.3 : + note_of (tireurs désignés selon leur note)
    """[{"name", "scored", "post"}] : tireurs dans l'ordre. Parmi les joueurs sur le terrain à la fin du match (meilleurs tireurs
    d'abord, gardien en dernier), `score` réussites sur `attempts` tirs réparties au hasard (graine = match_id)."""
    rng = random.Random(f"{m['id']}|{side['name']}|pens")
    lineup = side["lineup"] or {}
    # v13.5.7 : sur le terrain à la fin du match = ni sorti (remplacé, blessé, expulsé), y compris un remplaçant remplacé en prolongation
    on_pitch = [(n, e) for n, e in lineup.items() if (e.get("titulaire") or e.get("entree")) and not e.get("sortie")]
    def _nt(n):
        v = note_of(n) if note_of else None
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
    # v13.5.3 : tireurs désignés d'avance : les meilleurs d'abord (note générale), à note égale l'ordre par poste ; gardien en dernier
    on_pitch.sort(key=lambda t: ((t[1].get("role") or t[1].get("post") or "") == "G", -_nt(t[0]),
                                 _TAKER_ORDER.get(t[1].get("role") or t[1].get("post") or "", 7), t[0]))
    names = [(n, e.get("role") or e.get("post") or "") for n, e in on_pitch]
    # v13.5.0 : tireurs désignés d'avance (meilleurs d'abord, gardien en dernier) ; les ratés tombent plutôt sur les moins bons
    # (poids décroissant avec l'ordre de passage) -- l'issue globale (score, tentatives) reste celle du moteur
    order = min(attempts, max(1, len(names))) if names else attempts
    weights = [1.0 + 0.35 * min(i, len(names) - 1 if names else 0) for i in range(attempts)]
    miss = set()
    pool = list(range(attempts))
    for _ in range(attempts - score):
        pick = rng.choices(pool, weights=[weights[i] for i in pool])[0]
        miss.add(pick)
        pool.remove(pick)
    results = [i not in miss for i in range(attempts)]
    kicks = []
    for i in range(attempts):
        if names:
            n, post = names[i % len(names)]
        else:
            n, post = f"Tireur {i + 1}", ""
        kicks.append({"name": n, "scored": results[i], "post": post})
    return kicks


# ---------------------------------------------------------------------------------------------------------------
# Rendu HTML
# ---------------------------------------------------------------------------------------------------------------
# v13.5.0 : fiche de match (nouveau)
EXTRA_CSS = """
.ms-extras div{margin:6px 0;font-size:13px}
.ms-stat{display:grid;grid-template-columns:48px 1fr 48px;align-items:center;gap:10px;margin:8px 0}.ms-stat .v{font-weight:700;text-align:center}
.ms-stat .lab{text-align:center;font-size:12px;color:#9aa0ab;margin-bottom:3px}.ms-stat .bar{height:6px;background:#2a3040;border-radius:3px;overflow:hidden}.ms-stat .bar i{display:block;height:100%;background:#4C72B0}
.ms-cards{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:14px;font-size:13px}.ms-cards .away{text-align:right}
.ms-hero{background:linear-gradient(180deg,#1b2230,#151922);border-radius:14px;padding:20px 18px;margin-top:6px}
.ms-top{display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px;font-size:12px;color:#9aa0ab;text-transform:uppercase;letter-spacing:.05em}
.ms-top .comp{color:#e8b94c;font-weight:700}
.ms-line{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:14px;margin-top:16px}
.ms-team{display:flex;flex-direction:column;gap:4px}.ms-team.away{text-align:right;align-items:flex-end}
.ms-team .name{font-size:20px;font-weight:700}.ms-team .meta{font-size:12px;color:#9aa0ab}
.ms-score{text-align:center}.ms-score .big{font-size:44px;font-weight:800;letter-spacing:.04em;line-height:1}
.ms-score .sub{font-size:12px;color:#9aa0ab;margin-top:6px}
.ms-score .tab{margin-top:8px;display:inline-block;background:#24314a;color:#9dc0ff;padding:3px 12px;border-radius:999px;font-weight:700;font-size:14px}
.ms-scorers{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:16px;font-size:13px;border-top:1px solid #262a33;padding-top:12px}
.ms-scorers .away{text-align:right}.ms-scorers div div{margin-bottom:3px}
.ms-tabs{display:flex;gap:4px;flex-wrap:wrap;margin-top:18px;border-bottom:1px solid #262a33}
.ms-tabs a{padding:8px 14px;font-size:13px;color:#9aa0ab;border-bottom:2px solid transparent;text-decoration:none}
.ms-tabs a:hover{color:#fff;border-bottom-color:#4C72B0}
.ms-tl{position:relative;margin-top:12px}.ms-tl::before{content:"";position:absolute;left:50%;top:0;bottom:0;width:2px;background:#262a33}
.ms-ev{display:grid;grid-template-columns:1fr 54px 1fr;align-items:center;margin:8px 0;font-size:13px}
.ms-ev .min{text-align:center;font-weight:700;color:#cfd3db;background:#171a20;position:relative;z-index:1;padding:2px 0}
.ms-ev .l{text-align:right;padding-right:6px}.ms-ev .r{text-align:left;padding-left:6px}.ms-ev small{color:#9aa0ab}
.ms-period{text-align:center;position:relative;z-index:1;margin:14px auto;width:max-content;max-width:100%;background:#24314a;color:#9dc0ff;padding:3px 14px;border-radius:999px;font-size:12px;font-weight:700}
.sub-in{color:#7de3a5}.sub-out{color:#f0a1a1}
.ms-pitches{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.ms-pitch{position:relative;background:linear-gradient(#1f5c34,#164326);border:2px solid #2f7a48;border-radius:10px;padding:14px 6px;min-height:380px;display:flex;flex-direction:column;justify-content:space-between}
.ms-prow{display:flex;justify-content:space-around}
.ms-pp{text-align:center;color:#fff;font-size:11px;max-width:92px}
.ms-pp .dot{width:30px;height:30px;border-radius:50%;background:#fff;color:#123018;font-weight:800;font-size:12px;display:flex;align-items:center;justify-content:center;margin:0 auto 3px;box-shadow:0 2px 6px rgba(0,0,0,.35)}
.ms-pp.vacant{opacity:.55}.ms-pp.vacant .dot{background:transparent;border:2px dashed #d5ead9;color:#d5ead9}
.ms-pp .dot.out{background:#f0a1a1}.ms-pp .n{font-weight:700}.ms-pp .m{color:#d5ead9;font-size:10px}
.ms-pp a{color:#fff;text-decoration:none}
.ms-bench{margin-top:10px;font-size:12px;color:#cfd3db;line-height:1.6}.ms-bench b{color:#e8e8ec}
.ms-so{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.ms-kick{display:flex;align-items:center;gap:8px;padding:6px 8px;border-bottom:1px solid #262a33;font-size:13px}
.ms-kick .o{width:22px;height:22px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:800;flex:none}
.ms-kick .ok{background:#2e5c3b;color:#a4e8b5}.ms-kick .ko{background:#4a2e2e;color:#e8a4a4}
.ms-kick .k{color:#9aa0ab;width:18px;font-size:11px}.ms-kick small{color:#9aa0ab;margin-left:auto}
.ms-dots{display:flex;gap:6px;margin-top:6px;flex-wrap:wrap}.ms-dots i{width:14px;height:14px;border-radius:50%}
.ms-dots .ok{background:#2e8b57}.ms-dots .ko{background:#b24a4a}
.ms-win{background:#3a4a1f;color:#b8e37d}
.ms-team .name a{text-decoration:none}.ms-team .name a:hover{text-decoration:underline}
.ms-note{font-size:12px;color:#9aa0ab;margin-top:14px;line-height:1.5}
/* v13.5.6 : moments clés, courbe de dynamique, liste des tirs */
.ms-ev .big-ev{font-weight:600}.ms-ev .var{color:#e8b94c}
.ms-ev:target{background:#2a2f1c;box-shadow:0 0 0 1px #e8b94c;border-radius:6px}   /* v13.7.3 : but ciblé depuis le Prix Puskas */
/* v13.5.8 : badges « record » sous le score */
.ms-badges{display:flex;flex-wrap:wrap;justify-content:center;gap:8px;margin-top:14px}.ms-chip{background:#2a2410;border:1px solid #e8b94c;color:#f2d98d;border-radius:999px;padding:4px 12px;font-size:12.5px;font-weight:600}.ms-chip.old{background:#1b1f27;border-color:#3a4152;color:#9aa0ab}
.ms-mom{width:100%;height:auto;display:block;margin-top:8px}
.ms-mom-legend{display:flex;justify-content:space-between;font-size:12px;color:#9aa0ab;margin-top:4px}
.ms-shots{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:8px}.ms-shots th,.ms-shots td{padding:4px 6px;border-bottom:1px solid #262a33;text-align:left}
.ms-shots .g td{background:#1f2f24}.ms-shots .v td{background:#33290f}.ms-details summary{cursor:pointer;color:#9dc0ff;font-size:13px;margin-top:12px}
@media(max-width:700px){.ms-line{grid-template-columns:1fr}.ms-team,.ms-team.away{text-align:center;align-items:center}.ms-pitches,.ms-so{grid-template-columns:1fr}.ms-scorers{grid-template-columns:1fr}.ms-scorers .away{text-align:left}.ms-score .big{font-size:36px}}
"""


# v13.5.0 : fiche de match (nouveau)
def _e(x):
    return html.escape(str(x), quote=True)


# v13.5.0 : fiche de match (nouveau)
def _name_cell(H, name, depth):
    return H["player_link"](name, depth)


# v13.5.0 : fiche de match (nouveau)
def _goal_label(H, g, depth):
    who = _name_cell(H, g["scorer"], depth) if g["scorer"] else f'<span class="muted">{GHOST_LABEL}</span>'
    ass = f' <small>pass. {_name_cell(H, g["assist"], depth)}</small>' if g["assist"] else ""
    return f"⚽ <b>{who}</b>{ass}"


# v13.5.0 : fiche de match (nouveau)
def _scorers_block(H, side, depth):
    rows = []
    per = {}
    for g in side["goals"]:
        if g["scorer"] is not None:
            per.setdefault(g["scorer"], []).append(g["minute"])
    for n, mins in sorted(per.items(), key=lambda t: t[1][0]):
        rows.append(f'<div>⚽ {_name_cell(H, n, depth)} {" / ".join(str(x) + chr(39) for x in mins)}</div>')
    ghosts = [g["minute"] for g in side["goals"] if g["scorer"] is None]
    if ghosts:
        rows.append(f'<div class="muted">⚽ {GHOST_LABEL} {" / ".join(str(x) + chr(39) for x in ghosts)}</div>')
    return "".join(rows) or '<div class="muted">—</div>'


# v13.5.6 : déroulé du match (calculé à la demande, mis en cache dans m["moments"]) -- jamais d'exception vers la page
def _moments(H, m):
    try:
        match_stats.compute(m, H.get("note_of"))
    except Exception:
        pass
    return m.get("moments") or {"events": [], "goal_flags": {}, "momentum": [], "stats": None}


# v13.5.6 : libellés d'issue d'un tir / penalty
_PEN_OUT = {"saved": "arrêté par {gk}", "post": "sur le poteau", "off": "à côté"}


# v13.7.3 : CLIP D'UN BUT -- pour rejouer l'animation d'un but précis HORS de la fiche du match (page du Prix Puskas) : renvoie le descripteur d'animation EXACT de
# la timeline (même type de but, même distance, même passeur : match_anim.shot_profile est déterministe) et le contexte du match que le lecteur d'animation attend
# (identifiant, équipes, effectifs sur le terrain, durée). `scorer` = buteur ; `minute` = minute du but (None : premier but du joueur, hors penalty en priorité).
# Renvoie None si le but est introuvable. Reprend à l'identique la logique de _timeline_html (penalty / coup franc / VAR, score au moment du but).
def goal_clip(H, m, scorer, minute=None):
    h, a = m["home"], m["away"]
    mom = _moments(H, m)
    found = []
    for i, s in enumerate((h, a)):
        det = (s.get("ev") or {}).get("detail") or {}
        pen_scored = {p_["name"] for p_ in det.get("penalties", []) if p_.get("scored")}
        pen_done = set()
        for g in sorted(s["goals"], key=lambda x: x["minute"]):
            is_pen = g["scorer"] in pen_scored and g["scorer"] not in pen_done
            if g["scorer"] in pen_scored and g["scorer"] not in pen_done:
                pen_done.add(g["scorer"])
            if g["scorer"] != scorer or (minute is not None and g["minute"] != minute):
                continue
            fl = mom["goal_flags"].get((i, g["minute"])) or {}
            kind = "pen" if is_pen else ("fk" if fl.get("fk") else "goal")
            who = g["scorer"] or "un joueur"
            head = {"pen": "Penalty marqué", "fk": "Coup franc direct", "goal": "But"}[kind] + f" : {who}"
            pr = match_anim.shot_profile(m["id"], kind, g["minute"], i, who, g.get("assist"), gks=bool(g.get("gks")), gka=bool(g.get("gka")), pp=g.get("pp"), ap=g.get("ap"))
            ev = {"k": kind, "t": g["minute"], "s": i, "h": head, "sc": list(g["running"])}
            if who:
                ev["p"] = who
            if g.get("assist"):
                ev["a"] = g["assist"]
            ev.update(pr)
            found.append((kind == "pen", ev, i, g))
    if not found:
        return None
    found.sort(key=lambda t: (t[0], t[1]["t"]))   # hors penalty d'abord, puis le plus tôt
    _, ev, side, g = found[0]
    end_ = 120 if m.get("et") else 90
    xi_ = []
    for s_ in (h, a):
        iv_ = _intervals(s_["lineup"], end_) or {}
        xi_.append([[n_, (s_["lineup"][n_].get("role") or s_["lineup"][n_].get("post") or "M"), lo_, hi_] for n_, (lo_, hi_) in iv_.items()])
    return {
        "ev": ev,
        "ctx": {"mid": m["id"], "home": h["name"], "away": a["name"], "xi": xi_, "end": end_},
        "ht": f'{m["ht"][0]} – {m["ht"][1]}',
        "ft": f'{h["score"]} – {a["score"]}' + (" (a.p.)" if m.get("et") else ""),
        "side": side, "minute": g["minute"], "anchor": f"but-{side}-{g['minute']}",
        "home": h["name"], "away": a["name"], "score": [h["score"], a["score"]],
    }


# v13.5.0 : fiche de match (nouveau)
def _timeline_html(H, m, depth):
    h, a = m["home"], m["away"]
    mom = _moments(H, m)   # v13.5.6
    items = []   # (minute, ordre, côté, html [, descripteur d'animation])
    # v13.5.9 : descripteur d'animation d'un moment clé (JSON dans data-ev, cf. match_anim.py) ; score au moment de l'événement
    def _score_now(minute):
        sh_ = sum(1 for g_ in h["goals"] if g_["minute"] <= minute)
        sa_ = sum(1 for g_ in a["goals"] if g_["minute"] <= minute)
        return [sh_, sa_]

    def _ad(kind, minute, side, head, **kw):
        d = {"k": kind, "t": minute, "s": side, "h": head, "sc": kw.pop("sc", None) or _score_now(minute)}
        d.update({k: v for k, v in kw.items() if v is not None and v != ""})
        # v13.5.11 : tout tir (but, penalty, c.f., arrêt, poteau, à côté, but refusé) reçoit son TYPE D'ANIMATION (an) et sa DISTANCE en mètres (d)
        #            si l'appelant ne les a pas déjà calculés (cf. match_anim.shot_profile : déterministe)
        if kind in match_anim.SHOT_KINDS and "an" not in d:
            d.update(match_anim.shot_profile(m["id"], kind, minute, side, d.get("p"), d.get("a"), bool(d.get("fk"))))
        return d

    for i, s in enumerate((h, a)):
        det = (s.get("ev") or {}).get("detail") or {}
        pen_scored = {p_["name"] for p_ in det.get("penalties", []) if p_.get("scored")}
        pen_done = set()
        for g in sorted(s["goals"], key=lambda x: x["minute"]):
            lab = _goal_label(H, g, depth)
            _is_pen = g["scorer"] in pen_scored and g["scorer"] not in pen_done   # v13.5.9 : (pour l'animation)
            if g["scorer"] in pen_scored and g["scorer"] not in pen_done:   # v13.5.3 : but sur penalty
                pen_done.add(g["scorer"])
                lab += " <small>(pen.)</small>"
            _fl = mom["goal_flags"].get((i, g["minute"])) or {}   # v13.5.6 : coup franc direct / penalty accordé après VAR
            if _fl.get("fk"):
                lab += " <small>(c.f.)</small>"
            if _fl.get("var"):
                lab += ' <small class="var">📺 après VAR</small>'
            _who = g["scorer"] or "un joueur"
            _kind = "pen" if _is_pen else ("fk" if _fl.get("fk") else "goal")   # v13.5.9
            _head = {"pen": "Penalty marqué", "fk": "Coup franc direct", "goal": "But"}[_kind] + f" : {_who}"
            # v13.5.11 : type d'animation + distance du but (affichée dans la timeline, transmise au viewer ; base des futurs records de distance)
            _pr = match_anim.shot_profile(m["id"], _kind, g["minute"], i, _who, g.get("assist"), gks=bool(g.get("gks")), gka=bool(g.get("gka")), pp=g.get("pp"), ap=g.get("ap"))   # v13.6.5 : gardien buteur / passeur ; v13.6.6 : postes
            lab += f' <small class="ms-dist" title="{_e(match_anim.ANIM_TYPES.get(_pr["an"], ""))}">· {_pr["d"]} m</small>'
            items.append((g["minute"], 1, i, lab, g, _ad(_kind, g["minute"], i, _head, p=_who, a=g.get("assist"), sc=list(g["running"]), **_pr)))
        for p_ in det.get("penalties", []):   # v13.5.3 : penalty manqué
            if not p_.get("scored"):
                _pm = match_moments.pen_miss_info(mom, i, p_["name"])   # v13.5.6 : issue du penalty (arrêté / poteau / à côté), après VAR
                _out = ""
                if _pm:
                    _gk = _name_cell(H, _pm["gk"], depth) if _pm.get("gk") else "le gardien"
                    _out = f' <small>({_PEN_OUT[_pm["outcome"]].format(gk=_gk)})</small>' + (' <small class="var">📺 après VAR</small>' if _pm.get("var") else "")
                items.append((p_.get("minute", 50), 0, i, f'❌ Penalty manqué : {_name_cell(H, p_["name"], depth)}{_out}', None,
                              _ad("penmiss", p_.get("minute", 50), i, f'Penalty manqué : {p_["name"]}', p=p_["name"], o=(_pm or {}).get("outcome", "off"), g=(_pm or {}).get("gk"))))
        for n_, e_ in (s["lineup"] or {}).items():   # v13.5.3 : cartons
            for c_ in e_.get("cards", []):
                if c_["t"] == "J":
                    items.append((c_["m"], 0, i, f'🟨 {_name_cell(H, n_, depth)}' + (" <small>(cumul)</small>" if c_.get("cumul") else ""), None,
                                  _ad("yellow", c_["m"], i, f"Carton jaune : {n_}", p=n_, w="cumul" if c_.get("cumul") else None)))
                else:
                    items.append((c_["m"], 0, i, f'🟥 {_name_cell(H, n_, depth)} <small>({_e(c_.get("why", ""))})</small>', None,
                                  _ad("red", c_["m"], i, f"Expulsion : {n_}", p=n_, w=c_.get("why"))))
        # v13.5.7 : VRAIES blessures du moteur survenues dans ce match (type, zone, durée d'indisponibilité) -- plus de « blessure » tirée au sort
        for n_, e_ in (s["lineup"] or {}).items():
            if e_.get("raison") == "blessure" and e_.get("blessure") and e_.get("sortie"):
                b_ = e_["blessure"]
                dur_ = b_.get("duree")
                items.append((e_["sortie"], 0, i, f'🩹 <span class="big-ev">{_name_cell(H, n_, depth)} se blesse</span> <small>({_e(b_.get("type") or "blessure")}'
                              f'{" · " + _e(b_["zone"]) if b_.get("zone") else ""}{f" · indisponible {dur_} match" + ("s" if dur_ > 1 else "") if dur_ else ""})</small>', None,
                              _ad("injury", e_["sortie"], i, f"Blessure : {n_}", p=n_, ty=b_.get("type"))))
        for minute, out_n, in_n in _subs(s["lineup"]):
            txt = ""
            if out_n:
                _inj = ((s["lineup"] or {}).get(out_n) or {}).get("raison") == "blessure"   # v13.5.3 : sortie sur blessure (v13.5.7 : détail ci-dessus)
                txt += f'<span class="sub-out">{"🩹" if _inj else "↓"} {_name_cell(H, out_n, depth)}</span> '
            txt += f'<span class="sub-in">↑ {_name_cell(H, in_n, depth)}</span>'
            items.append((minute, 0, i, txt, None, _ad("sub", minute, i, "Remplacement", out=out_n, **{"in": in_n}) if out_n else None))   # v13.5.9
    # v13.5.6 : moments clés du déroulé -- buts refusés par la VAR et grosses occasions (arrêtées, manquées, poteau)
    for e_ in mom["events"]:
        who = _name_cell(H, e_["name"], depth) if e_.get("name") else "un joueur"
        if e_["kind"] == "var_goal":
            items.append((e_["t"], 0, e_["side"], f'<span class="var">📺 But refusé par la VAR</span> : {who} <small>({_e(e_["reason"])})</small>', None,
                          _ad("var", e_["t"], e_["side"], f'But refusé par la VAR : {e_.get("name") or "un joueur"}', p=e_.get("name") or "un joueur", r=e_["reason"])))
        elif e_.get("big") and e_["kind"] == "shot_saved":
            gk = ("de " + _name_cell(H, e_["gk"], depth)) if e_.get("gk") else "du gardien"   # v13.5.7 : « arrêt du gardien » sans nom
            items.append((e_["t"], 0, e_["side"], f'🧤 <span class="big-ev">Grosse occasion</span> : {who}{" (c.f.)" if e_.get("fk") else ""}, arrêt {gk}', None,
                          _ad("save", e_["t"], e_["side"], f'Grosse occasion : {e_.get("name") or "un joueur"}', p=e_.get("name") or "un joueur", g=e_.get("gk"), fk=1 if e_.get("fk") else None)))
        elif e_.get("big") and e_["kind"] == "shot_off":
            items.append((e_["t"], 0, e_["side"], f'🎯 <span class="big-ev">Grosse occasion manquée</span> : {who}', None,
                          _ad("miss", e_["t"], e_["side"], f'Grosse occasion manquée : {e_.get("name") or "un joueur"}', p=e_.get("name") or "un joueur")))
        elif e_.get("big") and e_["kind"] == "shot_post":
            items.append((e_["t"], 0, e_["side"], f'🥅 <span class="big-ev">Poteau / barre</span> : {who}', None,
                          _ad("post", e_["t"], e_["side"], f'Poteau / barre : {e_.get("name") or "un joueur"}', p=e_.get("name") or "un joueur")))
    items.sort(key=lambda t: (t[0], t[1], t[2]))
    rows = ['<div class="ms-ev"><div class="l"></div><div class="min">1\'</div><div class="r muted">Coup d\'envoi</div></div>']
    ht_done = False
    # v13.5.7 : prolongation -- repères « fin du temps réglementaire » (score à 90') et « mi-temps de la prolongation » (score à 105')
    et = m.get("et")
    reg_done = et_ht_done = not et
    def _score_at(limit):
        sh_ = sa_ = 0
        for g_ in sorted(h["goals"], key=lambda x: x["minute"]):
            if g_["minute"] <= limit:
                sh_ += 1
        for g_ in a["goals"]:
            if g_["minute"] <= limit:
                sa_ += 1
        return sh_, sa_
    for _it in items:
        minute, _o, side, txt, g = _it[:5]
        _ad_ = _it[5] if len(_it) > 5 else None   # v13.5.9 : descripteur d'animation
        if not ht_done and minute > 45:
            rows.append(f'<div class="ms-period">Mi-temps {m["ht"][0]} – {m["ht"][1]}</div>')
            ht_done = True
        if not reg_done and minute > 90:   # v13.5.7
            rows.append(f'<div class="ms-period">Fin du temps réglementaire {et["score90"][0]} – {et["score90"][1]} · prolongation</div>')
            reg_done = True
        if not et_ht_done and minute > 105:   # v13.5.7
            _s105 = _score_at(105)
            rows.append(f'<div class="ms-period">Mi-temps de la prolongation {_s105[0]} – {_s105[1]}</div>')
            et_ht_done = True
        score = f' <small>({g["running"][0]}–{g["running"][1]})</small>' if g else ""
        left, right = (txt + score, "") if side == 0 else ("", txt + score)
        # v13.5.9 : ligne cliquable (animation du moment clé) : descripteur JSON dans data-ev, focus clavier
        _attr = (f' data-ev="{_e(json.dumps(_ad_, ensure_ascii=False, separators=(",", ":")))}" tabindex="0" role="button"'
                 if _ad_ else "")
        # v13.7.3 : ancre « but-<côté>-<minute> » sur chaque ligne de but (lien direct vers le but depuis la page du Prix Puskas, cf. goal_clip)
        _anchor = f' id="but-{side}-{minute}"' if g else ""
        rows.append(f'<div class="ms-ev"{_anchor}{_attr}><div class="l">{left}</div><div class="min">{minute}\'</div><div class="r">{right}</div></div>')
    if not ht_done:
        rows.append(f'<div class="ms-period">Mi-temps {m["ht"][0]} – {m["ht"][1]}</div>')
    if not reg_done:   # v13.5.7 : aucun événement après la 90e : repères placés avant la fin
        rows.append(f'<div class="ms-period">Fin du temps réglementaire {et["score90"][0]} – {et["score90"][1]} · prolongation</div>')
    if not et_ht_done:
        _s105 = _score_at(105)
        rows.append(f'<div class="ms-period">Mi-temps de la prolongation {_s105[0]} – {_s105[1]}</div>')
    end = f'Fin du match {h["score"]} – {a["score"]}' + (" (après prolongation)" if et else "")   # v13.5.7'
    if m["shootout"]:
        end += f' · tirs au but {m["shootout"]["home"]} – {m["shootout"]["away"]}'
    rows.append(f'<div class="ms-period">{end}</div>')
    # v13.5.9 : panneau d'animation (une seule fois par fiche) au-dessus de la timeline
    # v13.5.10 : effectifs sur le terrain (nom, poste, première et dernière minute), séance de tirs au but et scores clés pour les animations
    end_ = 120 if m.get("et") else 90
    xi_ = []
    for s_ in (h, a):
        iv_ = _intervals(s_["lineup"], end_) or {}
        xi_.append([[n_, (s_["lineup"][n_].get("role") or s_["lineup"][n_].get("post") or "M"), lo_, hi_] for n_, (lo_, hi_) in iv_.items()])
    so_ = _shootout_descriptor(H, m)
    panel = (match_anim.panel_html(m["id"], h["name"], a["name"], xi=xi_, end=end_, so=so_, ht=f'{m["ht"][0]} – {m["ht"][1]}',
                                   ft=f'{h["score"]} – {a["score"]}' + (" (a.p.)" if m.get("et") else ""))
             if (any("data-ev=" in r_ for r_ in rows) or so_) else "")
    return f'<div class="card">{panel}<div class="ms-tl">{"".join(rows)}</div></div>'


# v13.5.1 : composition type d'une équipe (postes -> nombre de titulaires) pour compléter une composition partielle
_DEFAULT_TEMPLATE = {"G": 1, "DG": 1, "DC": 2, "DD": 1, "M": 2, "MO": 1, "AG": 1, "BU": 1, "AD": 1}


def _starter_counts(lineup):
    c = {}
    for e in (lineup or {}).values():
        if e.get("titulaire"):
            post = e.get("role") or e.get("post") or ""
            c[post] = c.get(post, 0) + 1
    return c


def _template(index, team):
    """v13.5.1 : onze type de `team` = sa composition la plus complète de la saison (au moins 11 titulaires), sinon le onze type
    par défaut (4-3-3). Mise en cache dans l'index."""
    cache = index["cache"].setdefault("_tpl", {})
    if team in cache:
        return cache[team]
    best, best_n = None, 0
    for r in index["raw"].values():
        ev = r["views"].get(team)
        if not ev or not ev.get("lineup"):
            continue
        c = _starter_counts(ev["lineup"])
        if sum(c.values()) > best_n:
            best, best_n = c, sum(c.values())
    if best_n < 11:
        best = None
    cache[team] = best or dict(_DEFAULT_TEMPLATE)
    return cache[team]


def _completed_slots(index, side):
    """v13.5.1 : {poste: nombre de places vides} à afficher pour que le onze compte 11 joueurs."""
    have = _starter_counts(side["lineup"])
    tpl = _template(index, side["name"])
    total = sum(have.values())
    if total >= 11:
        return {}
    empty = {}
    for post, n in tpl.items():
        miss = max(0, n - have.get(post, 0))
        if miss:
            empty[post] = miss
    # onze place : on borne au nombre de places manquantes
    need = 11 - total
    out = {}
    for post in sorted(empty, key=lambda p: (_ROW_OF.get(p, 1), _COL_ORDER.get(p, 1))):
        if need <= 0:
            break
        k = min(empty[post], need)
        out[post] = k
        need -= k
    if need > 0:   # le onze type est lui-même incomplet : on comble avec le onze par défaut
        for post, n in _DEFAULT_TEMPLATE.items():
            miss = max(0, n - have.get(post, 0) - out.get(post, 0))
            k = min(miss, need)
            if k:
                out[post] = out.get(post, 0) + k
                need -= k
    return out


# v13.5.0 : fiche de match (nouveau)
def _formation_of(lineup, empty=None):
    rows = [0, 0, 0, 0]
    for e in lineup.values():
        if e.get("titulaire"):
            rows[_ROW_OF.get(e.get("role") or e.get("post") or "", 1)] += 1
    for post, k in (empty or {}).items():   # v13.5.1 : places vides comptées dans la formation affichée
        rows[_ROW_OF.get(post, 1)] += k
    return f"{rows[2]}-{rows[1]}-{rows[0]}" if sum(rows) else ""


# v13.5.0 : fiche de match (nouveau)
def _pitch_html(H, side, depth, empty=None):   # v13.5.1 : + empty (places vides à afficher)
    lineup = side["lineup"]
    if not lineup:
        return '<div class="muted">Composition non suivie pour cette équipe.</div>'
    goals, assists = {}, {}
    for g in side["goals"]:
        if g["scorer"]:
            goals[g["scorer"]] = goals.get(g["scorer"], 0) + 1
        if g["assist"]:
            assists[g["assist"]] = assists.get(g["assist"], 0) + 1
    caps = (side.get("ev") or {}).get("captain") or []   # v13.6.0 : porteur(s) du brassard (1er = au coup d'envoi, suivants = brassard repris)
    def _band(n):
        if n not in caps:
            return ""
        return (' <b title="Capitaine">©</b>' if n == caps[0] else ' <span title="Reprend le brassard">©</span>')
    rows = {0: [], 1: [], 2: [], 3: []}
    for n, e in lineup.items():
        if not e.get("titulaire"):
            continue
        post = e.get("role") or e.get("post") or ""
        rows[_ROW_OF.get(post, 1)].append((_COL_ORDER.get(post, 1), n, e, post))
    # v13.5.1 : places vides (joueur non suivi) pour que le onze soit complet ; elles passent après le joueur de même colonne
    _vac = 0
    for post, k in (empty or {}).items():
        for _ in range(k):
            _vac += 1
            rows[_ROW_OF.get(post, 1)].append((_COL_ORDER.get(post, 1), f"\uffff{_vac}", {"vacant": True}, post))
    out = []
    for r in (0, 1, 2, 3):
        cells = []
        for _c, n, e, post in sorted(rows[r], key=lambda t: (t[0], t[1])):
            if e.get("vacant"):   # v13.5.1 : place vide
                cells.append(f'<div class="ms-pp vacant"><div class="dot">?</div><div class="n">Non suivi</div><div class="m">{_e(post)}</div></div>')
                continue
            extra = ""
            if goals.get(n):
                extra += " ⚽" * goals[n]
            if assists.get(n):
                extra += " 🅰" * assists[n]
            for c_ in e.get("cards", []):   # v13.5.3 : cartons
                extra += " 🟨" if c_["t"] == "J" else " 🟥"
            extra += _band(n)   # v13.6.0
            sortie = f" ↓{e['sortie']}'" if e.get("sortie") else ""
            # v13.5.16 : joueur hors poste : poste tenu, perte de note en infobulle
            _off = (f' <span title="Joueur hors poste : -{e["malus"]} de note">⇄</span>' if e.get("malus") else "")
            num = e.get("number")
            cells.append(f'<div class="ms-pp"><div class="dot{" out" if e.get("sortie") else ""}">{_e(num) if num is not None else ""}</div>'
                         f'<div class="n">{_name_cell(H, n, depth)}{extra}</div><div class="m">{_e(post)}{_off}{sortie}</div></div>')   # v13.5.16 : + _off
        if cells:
            out.append(f'<div class="ms-prow">{"".join(cells)}</div>')
    entered = sorted(((e["entree"], n) for n, e in lineup.items() if not e.get("titulaire") and e.get("entree")))
    ent_txt = ", ".join(f"{_name_cell(H, n, depth)} ({mn}')" + (" ⚽" * goals.get(n, 0)) + (" 🅰" * assists.get(n, 0)) + _band(n) for mn, n in entered) or "aucun"
    cs = f' · <b>Clean sheet :</b> {_name_cell(H, side["clean_sheet"], depth)}' if side.get("clean_sheet") else ""
    return (f'<div class="ms-pitch">{"".join(out)}</div>'
            f'<div class="ms-bench"><b>Remplaçants entrés :</b> {ent_txt}{cs}</div>')


# v13.5.0 : fiche de match (nouveau)
# v13.5.3 : joueur du match, absents (suspendus), conditions de match -- relus dans le détail persisté
def _extras_html(H, m, depth):
    h, a = m["home"], m["away"]
    dh, da = (h.get("ev") or {}).get("detail") or {}, (a.get("ev") or {}).get("detail") or {}
    bits = []
    motm = dh.get("motm") or da.get("motm")
    if motm:
        rating = None
        for d in (dh, da):
            if d.get("ratings", {}).get(motm) is not None:
                rating = d["ratings"][motm]
        bits.append(f'<div>⭐ <b>Joueur du match</b> : {_name_cell(H, motm, depth)}' + (f' <span class="badge badge-semi">{rating:.1f}</span>' if rating else "") + "</div>")
    cond = dh.get("cond") or da.get("cond")
    if cond:
        bits.append(f'<div>🏟️ <b>Conditions</b> : affluence {cond["attendance"]:,} spectateurs'.replace(",", " ") + f' · météo : {_e(cond["weather"])}</div>')
    for side, d in ((h, dh), (a, da)):
        ab = d.get("absents") or []
        if ab:
            # v13.5.4 : composition avant le match -- l'absence de suspendus a pesé sur la force de l'équipe (facteurs atq / déf < 1)
            eff = d.get("abs_eff")
            eff_txt = ""
            if eff and (eff[0] < 1 or eff[1] < 1):
                eff_txt = f' <small class="muted">· effet des suspensions sur le match : attaque {100 * (eff[0] - 1):+.1f} %, défense {100 * (eff[1] - 1):+.1f} %</small>'
            # v13.5.7 : absents = suspendus + blessés (vraies blessures du moteur) ; au plus 10 noms affichés (« + N autres » au-delà)
            _shown = ab[:10]
            _more = f' <small class="muted">+ {len(ab) - 10} autre(s)</small>' if len(ab) > 10 else ""
            bits.append(f'<div>🚫 <b>Absents ({H["team_link"](side["name"], depth)})</b> : ' +
                        ", ".join(f'{_name_cell(H, n, depth)} <small>({_e(why)})</small>' for n, why in _shown) + _more + eff_txt + "</div>")
    if not bits:
        return ""
    return '<div class="card ms-extras">' + "".join(bits) + "</div>"


# v13.5.6 : courbe de dynamique du match (poids xG par tranche de 5 minutes ; domicile vers le haut, extérieur vers le bas)
def _momentum_html(H, m):
    mom = _moments(H, m)
    mm = mom.get("momentum") or []
    if not mm:
        return ""
    top = max(max(x) for x in mm) or 1.0
    w, hh, mid = BLOCKS_W / len(mm), 40, 40   # v13.5.7 : largeur de tranche selon le nombre de tranches (18 ou 24)
    bars = []
    for b, (vh, va) in enumerate(mm):
        x = b * w + 2
        ph, pa = 36 * vh / top, 36 * va / top
        bars.append(f'<rect x="{x}" y="{mid - ph:.1f}" width="{w - 4}" height="{ph:.1f}" fill="#4C72B0"><title>{b * 5 + 1}\'–{b * 5 + 5}\' · {_e(m["home"]["name"])} {vh:.2f} xG</title></rect>')
        bars.append(f'<rect x="{x}" y="{mid}" width="{w - 4}" height="{pa:.1f}" fill="#C44E52"><title>{b * 5 + 1}\'–{b * 5 + 5}\' · {_e(m["away"]["name"])} {va:.2f} xG</title></rect>')
    marks = []
    for e_ in mom["events"]:
        if e_["kind"] == "goal" or e_["kind"] == "var_goal":
            cx = (e_["t"] - 0.5) * w / 5
            cy = 6 if e_["side"] == 0 else 74
            marks.append(f'<circle cx="{cx:.1f}" cy="{cy}" r="3.2" fill="{"#e8e8ec" if e_["kind"] == "goal" else "#e8b94c"}"/>')
    return ('<h3 style="margin-top:16px">Dynamique du match</h3>'
            f'<svg class="ms-mom" viewBox="0 0 {BLOCKS_W} 80" role="img" aria-label="Dynamique du match par tranche de 5 minutes">'
            f'<line x1="0" y1="{mid}" x2="{BLOCKS_W}" y2="{mid}" stroke="#262a33"/>{"".join(f'<line x1="{BLOCKS_W * k / (len(mm) * 5):.1f}" y1="0" x2="{BLOCKS_W * k / (len(mm) * 5):.1f}" y2="80" stroke="#262a33" stroke-dasharray="3 3"/>' for k in ((45, 90) if len(mm) > 18 else (45,)))}'
            f'{"".join(bars)}{"".join(marks)}</svg>'
            f'<div class="ms-mom-legend"><span>{_e(m["home"]["name"])} ↑</span><span>0\' — mi-temps — {len(mm) * 5}\'</span><span>↓ {_e(m["away"]["name"])}</span></div>'
            '<div class="ms-note" style="margin-top:4px">Poids des occasions (xG) par tranche de 5 minutes · ● but · <span class="var">●</span> but refusé par la VAR.</div>')


# v13.5.6 : largeur du dessin de la courbe de dynamique (18 tranches de 20 unités)
BLOCKS_W = 360


# v13.5.6 : liste complète des tirs du déroulé (repliée par défaut)
_SHOT_LAB = {"goal": "But", "shot_saved": "Arrêté", "shot_off": "Hors cadre", "shot_blocked": "Contré", "shot_post": "Poteau / barre",
             "pen_miss": "Penalty manqué", "var_goal": "But refusé (VAR)"}


def _shots_html(H, m, depth):
    mom = _moments(H, m)
    evs = mom.get("events") or []
    if not evs:
        return ""
    rows = []
    for e_ in evs:
        who = _name_cell(H, e_["name"], depth) if e_.get("name") else '<span class="muted">—</span>'
        team = m["home"]["name"] if e_["side"] == 0 else m["away"]["name"]
        lab = _SHOT_LAB[e_["kind"]] + (" (pen.)" if e_.get("pen") else "") + (" (c.f.)" if e_.get("fk") else "")
        if e_["kind"] == "var_goal":
            lab += f' — {_e(e_["reason"])}'
        cls = ' class="g"' if e_["kind"] == "goal" else (' class="v"' if e_["kind"] == "var_goal" else "")
        rows.append(f'<tr{cls}><td>{e_["t"]}\'</td><td>{_e(team)}</td><td>{who}</td><td>{lab}</td><td>{e_["xg"]:.2f}</td></tr>')
    return ('<details class="ms-details"><summary>Tous les tirs (' + str(len(evs)) + ')</summary>'
            '<table class="ms-shots"><tr><th>Min.</th><th>Équipe</th><th>Tireur</th><th>Issue</th><th>xG</th></tr>' + "".join(rows) + '</table></details>')


# v13.5.0 : statistiques de match (nouveau)
def _stats_html(H, m, depth):
    st = match_stats.compute(m, H.get("note_of"))
    sh, sa = st["home"], st["away"]
    h, a = m["home"], m["away"]

    def bar(label, vh, va, fmt="{}"):
        tot = (vh + va) or 1
        return (f'<div class="ms-stat"><span class="v">{fmt.format(vh)}</span><div class="mid"><div class="lab">{label}</div>'
                f'<div class="bar"><i style="width:{100 * vh / tot:.0f}%"></i></div></div><span class="v">{fmt.format(va)}</span></div>')

    rows = "".join([bar("Possession", st["possession"][0], st["possession"][1], "{}%"),
                    bar("Buts attendus (xG)", sh["xg"], sa["xg"], "{:.2f}"),
                    bar("Tirs", sh["shots"], sa["shots"]), bar("Tirs cadrés", sh["on_target"], sa["on_target"]),
                    bar("Corners", sh["corners"], sa["corners"]), bar("Fautes", sh["fouls"], sa["fouls"]),
                    # v13.5.6 : arrêts, grosses occasions et buts refusés par la VAR (sommes du déroulé, cf. match_moments)
                    *([bar("Arrêts du gardien", sh["saves"], sa["saves"]), bar("Grosses occasions", sh["big_chances"], sa["big_chances"])]
                      + ([bar("Buts refusés (VAR)", sh["var_disallowed"], sa["var_disallowed"])] if (sh["var_disallowed"] + sa["var_disallowed"]) else [])
                      if "saves" in sh else []),
                    bar("Cartons jaunes", len(sh["yellows"]), len(sa["yellows"])),
                    bar("Cartons rouges", len(sh["reds"]), len(sa["reds"]))])

    def cards(side_st, side):
        items = [(mn, "🟨", n, "") for n, mn, _ in side_st["yellows"]] + [(mn, "🟥", n, f" ({why})") for n, mn, why in side_st["reds"]]
        if not items:
            return '<div class="muted">Aucun carton</div>'
        return "".join(f'<div>{mn}\' {ic} {_name_cell(H, n, depth)}{_e(why)}</div>' for mn, ic, n, why in sorted(items))

    def ratings(side_st):
        top = sorted(side_st["ratings"].items(), key=lambda t: -t[1])[:6]
        if not top:
            return ""
        return "<div class=\"ms-note\">Meilleures notes : " + " · ".join(f"{_name_cell(H, n, depth)} <b>{r:.1f}</b>" for n, r in top) + "</div>"

    return (f'<h2 id="stats">Statistiques</h2><div class="card"><div class="ms-stats">{rows}</div>'
            f'<div class="ms-cards"><div>{cards(sh, h)}</div><div class="away">{cards(sa, a)}</div></div>'
            f'{ratings(sh)}{ratings(sa)}'
            f'{_momentum_html(H, m)}{_shots_html(H, m, depth)}'   # v13.5.6 : dynamique du match et liste des tirs
            f'<div class="ms-note">Statistiques dérivées du score, des buts attendus, des compositions et du niveau de chaque joueur '
            f'(la note d\'un joueur dépend de sa note générale, de son poste et de son match). '
            f'Tirs, arrêts et possession suivent le déroulé : le score et les cartons rouges modifient le rythme du reste du match.</div></div>')   # v13.5.6


# v13.5.10 : séance de tirs au but pour l'animation : tireurs dans l'ordre réel (domicile, extérieur, domicile...), réussite de chacun
def _shootout_descriptor(H, m):
    p = m.get("shootout")
    if not p:
        return None
    kh = shootout_kicks(m, m["home"], p["home"], p["attempts"], H.get("note_of"))
    ka = shootout_kicks(m, m["away"], p["away"], p["attempts"], H.get("note_of"))
    kicks = []
    for i in range(p["attempts"]):
        kicks.append({"s": 0, "n": kh[i]["name"], "ok": 1 if kh[i]["scored"] else 0})
        kicks.append({"s": 1, "n": ka[i]["name"], "ok": 1 if ka[i]["scored"] else 0})
    return {"kicks": kicks}


def _shootout_html(H, m, depth):
    p = m["shootout"]
    if not p:
        return ""
    h, a = m["home"], m["away"]
    kh = shootout_kicks(m, h, p["home"], p["attempts"], H.get("note_of"))
    ka = shootout_kicks(m, a, p["away"], p["attempts"], H.get("note_of"))

    def col(kicks):
        dots = "".join(f'<i class="{"ok" if k["scored"] else "ko"}"></i>' for k in kicks)
        rows = "".join(
            f'<div class="ms-kick"><span class="k">{i}</span><span class="o {"ok" if k["scored"] else "ko"}">{"✓" if k["scored"] else "✗"}</span>'
            f'{_name_cell(H, k["name"], depth) if not k["name"].startswith("Tireur ") else _e(k["name"])}<small>{_e(k["post"])}</small></div>'
            for i, k in enumerate(kicks, 1))
        return f'<div><div class="ms-dots">{dots}</div>{rows}</div>'

    winner = h["name"] if p["home"] > p["away"] else a["name"]
    two_legs = h["score"] != a["score"]
    note = ("Cette séance départage la confrontation aller-retour à l'issue de ce match. " if two_legs else "") + \
        "Tireurs pris parmi les joueurs sur le terrain à la fin du match (meilleures notes d'abord, gardien en dernier)."
    return (f'<h2 id="tab">Séance de tirs au but</h2><div class="card">'
            f'<div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px"><div><b>{H["team_link"](h["name"], depth)}</b> '
            f'<span class="badge badge-semi">{p["home"]} / {p["attempts"]}</span></div>'
            f'<div><b>{H["team_link"](a["name"], depth)}</b> <span class="badge badge-semi">{p["away"]} / {p["attempts"]}</span></div></div>'
            f'<div class="ms-so">{col(kh)}{col(ka)}</div>'
            f'<div style="text-align:center;margin-top:12px"><span class="badge ms-win">🏆 {_e(winner)} gagne aux tirs au but</span> '
            f'<button type="button" class="ms-a-btn" id="ms-a-so">▶ Animer la séance</button></div>'
            f'<div class="ms-note">{note}</div></div>')


# v13.5.0 : fiche de match (nouveau)
def _context_html(H, index, m, depth):
    h, a = m["home"]["name"], m["away"]["name"]
    parts = []
    riv = H.get("rivalry_html")
    if riv:
        try:
            r = riv(h, a)
        except Exception:
            r = ""
        if r:
            parts.append(r)
    others = [x for x in index["by_pair"].get(frozenset((h, a)), []) if x != m["id"]]
    if others:
        rows = []
        for x in others:
            o = get(index, x)
            iso = H["date_of"](x)
            rows.append(f'<tr><td>{_e(H["fmt_date"](iso))}</td><td>{_e(H["comp_label"](o))}</td>'
                        f'<td><a href="{match_href(x, depth)}">{_e(o["home"]["name"])} {o["home"]["score"]} – {o["away"]["score"]} {_e(o["away"]["name"])}</a></td></tr>')
        parts.append('<h3 style="margin-top:14px">Autres confrontations cette saison</h3>'
                     f'<table><tr><th>Date</th><th>Compétition</th><th>Match</th></tr>{"".join(rows)}</table>')
    if not parts:
        return ""
    return '<h2 id="contexte">Contexte</h2><div class="card">' + "".join(parts) + "</div>"


# v13.5.0 : fiche de match (nouveau)
def render(H, index, mid, season_label, back_href, depth=1):
    """HTML de la fiche du match `mid`. H : dict de fonctions d'aide fournies par report_generator :
    css, team_link(nom, depth), player_link(nom, depth), date_of(mid) -> iso, fmt_date(iso), comp_label(fiche), team_meta(nom) -> html,
    rivalry_html(a, b) -> html (facultatif)."""
    m = get(index, mid)
    if m is None:
        return None
    h, a = m["home"], m["away"]
    iso = H["date_of"](mid)
    where = "Terrain neutre" if m["neutral"] else f'Domicile : {h["name"]}'
    pen = m["shootout"]
    sub = f'Mi-temps : {m["ht"][0]} – {m["ht"][1]}'
    if m.get("et"):   # v13.5.7 : prolongation -- score à 90' et buts de la prolongation
        sub += f' · 90\' : {m["et"]["score90"][0]} – {m["et"]["score90"][1]}'
    if m.get("xg"):   # v13.5.0 : buts attendus
        sub += f' · xG {m["xg"][0]:.2f} – {m["xg"][1]:.2f}'
    tab = f'<div class="tab">Tirs au but : {pen["home"]} – {pen["away"]}</div>' if pen else ""
    if m.get("et"):   # v13.5.7
        tab = f'<div class="tab">Après prolongation ({m["et"]["et"][0]} – {m["et"]["et"][1]} en prolongation)</div>' + tab
    emp_h = _completed_slots(index, h) if h["lineup"] else {}   # v13.5.1
    emp_a = _completed_slots(index, a) if a["lineup"] else {}
    form_h, form_a = _formation_of(h["lineup"] or {}, emp_h), _formation_of(a["lineup"] or {}, emp_a)

    def meta(s, form):
        bits = []
        if form:
            bits.append(f"Composition : {form}")
        try:
            tm = H["team_meta"](s["name"])
        except Exception:
            tm = ""
        if tm:
            bits.append(tm)
        return " · ".join(bits)

    win_badge = ""
    if pen:
        winner = h["name"] if pen["home"] > pen["away"] else a["name"]
        win_badge = f'<div style="text-align:center;margin-top:14px"><span class="badge ms-win">🏆 Vainqueur : {_e(winner)} (aux tirs au but{" après prolongation" if m.get("et") else ""})</span></div>'
    comp = H["comp_label"](m)
    title = f'{h["name"]} {h["score"]}-{a["score"]}{" a.p." if m.get("et") else ""} {a["name"]} — {comp} — Saison {season_label}'
    has_ctx = bool(_context_html(H, index, m, depth))
    tabs = ('<a href="#resume">Résumé</a><a href="#stats">Statistiques</a><a href="#compos">Compositions</a>'
            + ('<a href="#tab">Tirs au but</a>' if pen else "") + ('<a href="#contexte">Contexte</a>' if has_ctx else ""))
    mirror_note = ('<div class="ms-note">Cette équipe adverse n\'a pas d\'effectif suivi cette saison : ses compositions et ses buteurs ne sont pas connus.</div>'
                   if m["mirror_only"] else "")
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{_e(title)}</title>
<style>{H["css"]}{EXTRA_CSS}{match_anim.CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="javascript:history.back()">&larr; Retour</a> &nbsp; <a class="back-link" href="{_e(back_href)}">Rapport de la saison {_e(season_label)}</a>
  <div class="ms-hero">
    <div class="ms-top"><span class="comp">{_e(comp)}</span><span>{_e(H["fmt_date"](iso))} · {_e(where)}</span></div>
    <div class="ms-line">
      <div class="ms-team"><span class="name">{H["team_link"](h["name"], depth)}</span><div class="meta">{meta(h, form_h)}</div></div>
      <div class="ms-score"><div class="big">{h["score"]} – {a["score"]}</div><div class="sub">{sub}</div>{tab}</div>
      <div class="ms-team away"><span class="name">{H["team_link"](a["name"], depth)}</span><div class="meta">{meta(a, form_a)}</div></div>
    </div>
    <div class="ms-scorers"><div>{_scorers_block(H, h, depth)}</div><div class="away">{_scorers_block(H, a, depth)}</div></div>
    {win_badge}
    {_badges_html(H, m)}
  </div>
  <div class="ms-tabs">{tabs}</div>
  <h2 id="resume">Fil du match</h2>
  {_timeline_html(H, m, depth)}
  {_stats_html(H, m, depth)}
  {_extras_html(H, m, depth)}
  <h2 id="compos">Compositions</h2>
  <div class="ms-pitches"><div class="card"><h3>{H["team_link"](h["name"], depth)} — {form_h or "composition inconnue"}</h3>{_pitch_html(H, h, depth, emp_h)}</div>
  <div class="card"><h3>{H["team_link"](a["name"], depth)} — {form_a or "composition inconnue"}</h3>{_pitch_html(H, a, depth, emp_a)}</div></div>
  {mirror_note}
  {_shootout_html(H, m, depth)}
  {_context_html(H, index, m, depth)}
  <footer>ProFootball2027 — fiche de match</footer>
</div>
</body>
</html>
"""


# v13.5.8 : badges « record » du match (cf. match_records.py), fournis par H["match_badges"] ; jamais d'exception vers la page
def _badges_html(H, m):
    fn = H.get("match_badges")
    if not fn:
        return ""
    try:
        bs = fn(m) or []
    except Exception:
        return ""
    if not bs:
        return ""
    chips = []
    for b in bs:
        live = b.get("live")
        chips.append(f'<span class="ms-chip{"" if live else " old"}" title="{"Record en vigueur" if live else "Record battu depuis"}">'
                     f'{b["icon"]} {_e(b["text"])}{"" if live else " <small>(battu depuis)</small>"}</span>')
    return '<div class="ms-badges">' + "".join(chips) + "</div>"


# v13.5.0 : contrôle de cohérence des fiches de match (étape 6)
def verify(index, mids=None, limit=50):
    """Renvoie la liste des anomalies trouvées (texte). Vérifie, pour chaque match : buteurs <= score (et = si la composition est suivie
    sur toute l'équipe), minutes de but dans l'intervalle de jeu du buteur, cartons/notes cohérents, tirs cadrés >= buts,
    vainqueur des tirs au but cohérent avec le score."""
    problems = []
    for mid in (mids if mids is not None else list(index.get("raw", {}))):
        m = get(index, mid)
        if m is None:
            continue
        for side in (m["home"], m["away"]):
            tot = sum(s.get("buts", 0) for s in side["scorers"])
            if tot > side["score"]:
                problems.append(f"match {mid} : {side['name']} a {tot} buts attribués pour un score de {side['score']}")
            ivs = _intervals(side["lineup"], 120 if m.get("et") else 90)   # v13.5.7 : 120 en cas de prolongation
            if ivs:
                for g in side["goals"]:
                    if g["scorer"] in ivs and not (ivs[g["scorer"]][0] <= g["minute"] <= max(ivs[g["scorer"]][1], 90)):
                        problems.append(f"match {mid} : but de {g['scorer']} à {g['minute']}' hors de son temps de jeu")
                    # v13.5.7 : un but de prolongation tombe après la 90e, un but du temps réglementaire avant
                    if bool(g.get("et")) != (g["minute"] > 90):
                        problems.append(f"match {mid} : but à {g['minute']}' mal classé (prolongation : {bool(g.get('et'))})")
            # v13.5.7 : cohérence de la prolongation : score à 90' + buts de la prolongation = score final ; nul à 90' ; pas de prolongation sans égalité
            if m.get("et"):
                _s90, _etg = m["et"]["score90"], m["et"]["et"]
                _i_ = 0 if side is m["home"] else 1
                if _s90[_i_] + _etg[_i_] != side["score"]:
                    problems.append(f"match {mid} : prolongation incohérente pour {side['name']} (90' {_s90[_i_]} + prolongation {_etg[_i_]} != {side['score']})")
                if sum(1 for g in side["goals"] if g.get("et")) != _etg[_i_]:
                    problems.append(f"match {mid} : {side['name']} : buts de prolongation affichés != buts de prolongation joués")
            # v13.5.7 : une sortie sur blessure porte toujours le détail de la blessure du moteur
            for _n_, _e_ in (side["lineup"] or {}).items():
                if _e_.get("raison") == "blessure" and not (_e_.get("blessure") and _e_.get("sortie")):
                    problems.append(f"match {mid} : {_n_} sort « sur blessure » sans blessure du moteur associée")
                if (_e_.get("sortie") or 0) > 120:
                    problems.append(f"match {mid} : {_n_} sort à {_e_['sortie']}'")
        if m["shootout"] and m["shootout"]["home"] == m["shootout"]["away"]:
            problems.append(f"match {mid} : séance de tirs au but sans vainqueur")
        st = match_stats.compute(m)
        for key, side in (("home", m["home"]), ("away", m["away"])):
            if st[key]["on_target"] < side["score"]:
                problems.append(f"match {mid} : tirs cadrés < buts ({side['name']})")
            ivs = _intervals(side["lineup"]) or {}
            for n, mn, _ in st[key]["yellows"]:
                if n in ivs and not (ivs[n][0] <= mn <= 90):
                    problems.append(f"match {mid} : carton de {n} à {mn}' hors de son temps de jeu")
        # v13.5.6 : cohérence du déroulé (moments clés) -- tirs cadrés >= buts + arrêts adverses, tireurs sur le terrain, minutes valides
        try:
            mom = match_moments.build(m, match_stats._compute_base(m))
        except Exception as ex_:
            problems.append(f"match {mid} : déroulé impossible à construire ({ex_!r})")
            mom = None
        if mom:
            for i, side in enumerate((m["home"], m["away"])):
                st_ = mom["stats"][("home", "away")[i]]
                opp = mom["stats"][("away", "home")[i]]
                if st_["on_target"] < side["score"] + opp["saves"]:
                    problems.append(f"match {mid} : tirs cadrés < buts + arrêts adverses ({side['name']})")
                ivs_ = _intervals(side["lineup"], 120 if m.get("et") else 90)   # v13.5.7
                for e_ in mom["events"]:
                    if e_["side"] != i:
                        continue
                    if not (1 <= e_["t"] <= (120 if m.get("et") else 90)):   # v13.5.7
                        problems.append(f"match {mid} : événement {e_['kind']} à la minute {e_['t']}")
                    if e_.get("name") and ivs_ and e_["name"] in ivs_ and e_["kind"] != "goal" and not (ivs_[e_["name"]][0] <= e_["t"] <= max(ivs_[e_["name"]][1], 90 if e_["kind"] == "pen_miss" else 0)):
                        problems.append(f"match {mid} : {e_['kind']} de {e_['name']} à {e_['t']}' hors de son temps de jeu")
        if len(problems) >= limit:
            break
    return problems
