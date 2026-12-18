# -*- coding: utf-8 -*-
# v13.5.6 : NOUVEAU MODULE -- moments clés et dynamique de match.
"""
match_moments.py -- v13.5.6 : fil du match minute par minute.

Jusqu'en 13.5.5, la fiche de match affichait des TOTAUX (tirs, tirs cadrés, corners, possession) dérivés du score et du xG, sans
déroulé. Ce module construit, pour un match assemblé par match_sheet.get(), le DÉROULÉ du match :

  - chaque tir (minute, tireur, issue : but / arrêté / hors cadre / contré / poteau), avec sa valeur xG ;
  - les arrêts du gardien adverse (le gardien est celui qui est réellement sur le terrain à la minute du tir) ;
  - les grosses occasions (xG >= BIG_XG) ;
  - les penaltys : ceux du moteur (détail persisté `detail["penalties"]`) -- marqués ou ratés (arrêté / poteau / à côté), éventuellement
    accordés après VAR ;
  - les buts refusés par la VAR (hors-jeu, main, faute) : tirs cadrés, mais jamais comptés au score ;
  - les coups francs directs (buts sans passeur, parmi les buts déjà simulés) ;
  - la DYNAMIQUE : le score et les cartons rouges changent la possession et la cadence de tirs du reste du match (l'équipe qui mène
    se replie, celle qui est menée pousse -- surtout en fin de match --, une équipe à 10 est dominée). Les statistiques finales
    (tirs, tirs cadrés, corners, possession, arrêts) sont les SOMMES du déroulé : elles sont donc cohérentes avec lui.

Rien n'est inventé en contradiction avec le moteur : les buts, buteurs, passeurs, minutes de but, cartons, penaltys et compositions
viennent des événements déjà simulés ; seuls les tirs sans conséquence au score sont tirés ici, de façon DÉTERMINISTE (graine =
match_id) -- une fiche affiche toujours le même déroulé. Aucun état persisté n'est ajouté : tout se calcule à l'affichage, les
sauvegardes existantes restent donc lisibles.

API : build(m, base, note_of=None) -> {"events", "stats", "goal_flags", "momentum"}   (mis en cache dans m["moments"])
"""
import random

# v13.5.6 : poids de tir par poste (qui tire ?) et par poste pour les coups francs directs
SHOOT_W = {"BU": 3.0, "AG": 1.9, "AD": 1.9, "MO": 1.7, "M": 0.9, "MD": 0.5, "DC": 0.45, "DG": 0.35, "DD": 0.35, "G": 0.0}
# v13.5.6
FK_W = {"MO": 2.0, "AG": 1.5, "AD": 1.5, "M": 1.2, "BU": 1.0, "MD": 0.6, "DG": 0.4, "DD": 0.4, "DC": 0.3, "G": 0.0}
# v13.5.6 : réglages (sortis du code pour le calibrage)
BIG_XG = 0.30            # seuil d'une « grosse occasion »
P_VAR_GOAL = 0.06        # probabilité, par équipe et par match, d'un but refusé par la VAR
P_VAR_PEN = 0.25         # part des penaltys accordés après consultation de la VAR
P_FK_GOAL = 0.20         # part des buts sans passeur (hors penalty) marqués sur coup franc direct
P_FK_SHOT = 0.06         # part des tirs sans conséquence tirés sur coup franc
P_POST = 0.05            # part des tirs non cadrés qui touchent le poteau / la barre
P_BLOCKED = 0.30         # part des tirs non cadrés contrés par un défenseur
POSS_PER_GOAL = 3.0      # points de possession gagnés par l'équipe menée, par but d'écart (écart plafonné à 2)
POSS_PER_RED = 6.0       # points de possession perdus par une équipe réduite à 10 (par carton rouge)
BLOCKS = 18              # nombre de tranches de 5 minutes de la courbe de dynamique
_VAR_REASONS = (("hors-jeu", 0.60), ("main", 0.15), ("faute en amont", 0.25))


# v13.5.6
def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


# v13.5.6
def _post(e):
    return (e or {}).get("role") or (e or {}).get("post") or ""


# v13.5.6 : même filtre que match_stats : seule une vraie note numérique compte
def _wrap_note(note_of):
    raw = note_of or (lambda n: None)

    def f(n):
        v = raw(n)
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    return f


# v13.5.6
def _intervals(lineup, reds, end=90):   # v13.5.7 : + end (120 si le match est allé en prolongation)
    """{nom: [première minute, dernière minute]} ; un expulsé (reds = [(nom, minute, motif)]) sort à la minute de son carton."""
    out = {}
    for n, e in (lineup or {}).items():
        if e.get("titulaire"):
            out[n] = [1, e.get("sortie") or end]
        elif e.get("entree"):
            out[n] = [e["entree"], e.get("sortie") or end]
    for n, mn, _why in reds or []:
        if n in out:
            out[n][1] = min(out[n][1], mn)
    return out


# v13.5.6
# v13.6.4 : « sur le terrain » STRICT autour d'un remplacement : le sortant n'agit plus à la minute de son remplacement (t < sortie) et le remplaçant
#           n'agit qu'après sa minute d'entrée (t > entrée) ; un titulaire (entrée = 1) agit dès la 1re minute, et un joueur encore là à la fin
#           (90 ou 120) agit jusqu'à la dernière minute. Evite un tir / une action du sortant et de son remplaçant à la même minute.
def _on_pitch(ivs, t):
    return [n for n, (lo, hi) in (ivs or {}).items() if (lo == 1 or t > lo) and lo <= t and (t < hi or hi in (90, 120))]


# v13.5.6
def _pick(rng, ivs, posts, t, weights, note_of):
    """Joueur tirant / frappant à la minute t (sur le terrain, pondéré par son poste et sa note), ou None si la composition est inconnue."""
    cands = _on_pitch(ivs, t)
    if not cands:
        return None
    w = []
    for n in cands:
        base = weights.get(posts.get(n, ""), 1.0)
        nt = note_of(n)
        w.append(base * (_clamp(1 + 0.012 * (nt - 65), 0.6, 1.6) if nt is not None else 1.0))
    if sum(w) <= 0:
        return None
    return rng.choices(cands, weights=w)[0]


# v13.5.6
def _gk(ivs, posts, t):
    g = [n for n in _on_pitch(ivs, t) if posts.get(n) == "G"]
    return g[0] if g else None


# v13.5.11 : ancien bloc « 1. buts déjà simulés » de build(), sorti à l'identique (mêmes tirages, dans le même ordre : la graine reste
#            f"{match_id}|moments" et ce sont les PREMIERS tirages du déroulé, donc indépendants des notes de joueurs / du reste du match)
def _goal_flags_events(sides, goals, rng):
    events, goal_flags = [], {}
    pens_all = [list((((s.get("ev") or {}).get("detail")) or {}).get("penalties") or []) for s in sides]
    for i, s in enumerate(sides):
        pen_scored = {p["name"] for p in pens_all[i] if p.get("scored")}
        pen_done = set()
        has_sp = bool(((((s.get("ev") or {}).get("detail")) or {}).get("sp")))   # v13.6.1 : buts de coups de pied arrêtés déjà posés par la fiche (hiérarchie des tireurs)
        for g in goals[i]:
            is_pen = g["scorer"] in pen_scored and g["scorer"] not in pen_done
            if has_sp:   # v13.6.1 : la nature du but vient de la hiérarchie des tireurs (le tirage d'origine est conservé pour ne pas décaler la suite)
                is_pen = g.get("sp") == "pen"
            if is_pen:
                pen_done.add(g["scorer"])
            fk = (not is_pen) and g["assist"] is None and g["scorer"] is not None and rng.random() < P_FK_GOAL
            if has_sp:
                fk = g.get("sp") == "fk"
            if g.get("gks"):
                fk = False   # v13.6.5 : un gardien ne tire jamais de coup franc direct (son but est une tête / reprise sur corner) ; le tirage ci-dessus est conservé
            var = is_pen and rng.random() < P_VAR_PEN
            goal_flags[(i, g["minute"])] = {"pen": is_pen, "fk": fk, "var": var}
            xg = 0.76 if is_pen else round(min(0.9, rng.betavariate(2.0, 4.5)), 2)
            events.append({"t": g["minute"], "side": i, "kind": "goal", "name": g["scorer"], "assist": g["assist"], "xg": xg,
                           "pen": is_pen, "fk": fk, "var": var, "on_target": True})
    return events, goal_flags


# v13.5.11 : nature de chaque but d'un match (penalty / coup franc direct / VAR) SANS construire tout le déroulé (rapide : on le
#            relit pour chaque but de la saison). Renvoie {(côté, minute): {"pen", "fk", "var"}} -- identique à m["moments"]["goal_flags"].
def goal_flags_quick(m):
    cached = (m.get("moments") or {}).get("goal_flags")
    if cached is not None:
        return cached
    sides = (m["home"], m["away"])
    return _goal_flags_events(sides, [s["goals"] for s in sides], random.Random(f"{m['id']}|moments"))[1]


# v13.5.6
def build(m, base, note_of=None):
    """Déroulé du match `m` (cf. match_sheet.get). `base` = statistiques de match_stats (totaux de départ : tirs, tirs cadrés, fautes,
    possession, cartons) -- ce sont des cibles de cadence, les totaux affichés sont ceux du déroulé. Mis en cache dans m["moments"]."""
    cached = m.get("moments")
    if cached is not None:
        return cached
    rng = random.Random(f"{m['id']}|moments")
    nof = _wrap_note(note_of)
    sides = (m["home"], m["away"])
    keys = ("home", "away")
    lineups = [s.get("lineup") for s in sides]
    end = 120 if m.get("et") else 90   # v13.5.7 : minute de fin du match (prolongation comprise)
    ivs = [_intervals(lineups[i], base[keys[i]].get("reds"), end) if lineups[i] else None for i in (0, 1)]
    posts = [{n: _post(e) for n, e in (lineups[i] or {}).items()} for i in (0, 1)]
    goals = [s["goals"] for s in sides]
    reds = [[mn for _n, mn, _w in base[keys[i]].get("reds", [])] for i in (0, 1)]
    poss_base = float(base["possession"][0])
    events, goal_flags = [], {}

    # --- 1. buts déjà simulés : penalty / coup franc direct / valeur xG -----------------------------------------------------------
    # v13.5.11 : ce bloc vit désormais dans _goal_flags_events (même code, même ordre de tirage du hasard) pour être partagé avec
    #            goal_flags_quick (distance des buts : records « but le plus lointain », cf. far_goals.py)
    events, goal_flags = _goal_flags_events(sides, goals, rng)
    # v13.5.11 : `pens_all` sert encore aux sections 2 et suivantes (penaltys manqués...)
    pens_all = [list((((s.get("ev") or {}).get("detail")) or {}).get("penalties") or []) for s in sides]

    # --- 2. penaltys manqués (issue : arrêté / poteau / à côté) -------------------------------------------------------------------
    for i, s in enumerate(sides):
        for p in pens_all[i]:
            if p.get("scored"):
                continue
            t = _clamp(int(p.get("minute") or 50), 1, 90)
            r = rng.random()
            outcome = "saved" if r < 0.55 else ("post" if r < 0.70 else "off")
            events.append({"t": t, "side": i, "kind": "pen_miss", "name": p["name"], "outcome": outcome,
                           "gk": _gk(ivs[1 - i], posts[1 - i], t) if outcome == "saved" else None, "xg": 0.76,
                           "var": rng.random() < P_VAR_PEN, "on_target": outcome == "saved"})

    # --- 3. buts refusés par la VAR ------------------------------------------------------------------------------------------------
    for i, s in enumerate(sides):
        if rng.random() < P_VAR_GOAL:
            t = rng.randint(5, 90)
            who = _pick(rng, ivs[i], posts[i], t, SHOOT_W, nof)
            if who is None and ivs[i]:
                continue
            reason = rng.choices([r for r, _ in _VAR_REASONS], weights=[w for _, w in _VAR_REASONS])[0]
            events.append({"t": t, "side": i, "kind": "var_goal", "name": who, "reason": reason, "xg": 0.30, "on_target": True})

    # --- 4. tirs sans conséquence au score, minute par minute, selon la dynamique -----------------------------------------------
    n_goals = [len(goals[0]), len(goals[1])]
    target = [max(2, int(base[keys[i]].get("shots", 10)) - n_goals[i]) for i in (0, 1)]
    q = []
    for i in (0, 1):
        sh, ot = int(base[keys[i]].get("shots", 10)), int(base[keys[i]].get("on_target", 4))
        q.append(_clamp((ot - n_goals[i]) / max(1, sh - n_goals[i]), 0.2, 0.5))
    poss_t = []
    for t in range(1, end + 1):   # v13.5.7 : jusqu'à la 120e en cas de prolongation
        gh = sum(1 for g in goals[0] if g["minute"] < t)
        ga = sum(1 for g in goals[1] if g["minute"] < t)
        rh = sum(1 for x in reds[0] if x < t)
        ra = sum(1 for x in reds[1] if x < t)
        ph = _clamp(poss_base + POSS_PER_GOAL * _clamp(ga - gh, -2, 2) - POSS_PER_RED * rh + POSS_PER_RED * ra, 25, 75)
        poss_t.append(ph)
        for i in (0, 1):
            d = (gh - ga) if i == 0 else (ga - gh)          # écart de buts du point de vue de l'équipe i
            own_r, opp_r = (rh, ra) if i == 0 else (ra, rh)
            p_i = ph if i == 0 else 100 - ph
            b_i = poss_base if i == 0 else 100 - poss_base
            mod = 1.0
            if t > 15:   # l'équipe menée pousse (davantage après la 75e), celle qui mène se replie
                mod *= 1 + 0.10 * _clamp(-d, -2, 2) * (1.4 if (t >= 75 and d < 0) else 1.0)
            mod *= max(0.5, 0.75 ** own_r) * (1.18 ** opp_r)
            mod *= (p_i / max(1.0, b_i)) ** 0.7
            if rng.random() >= target[i] / float(end) * mod * (0.9 if t > 90 else 1.0):   # v13.5.7 : cadence rapportée à la durée réelle ; prolongation un peu moins intense
                continue
            fk = rng.random() < P_FK_SHOT
            who = _pick(rng, ivs[i], posts[i], t, FK_W if fk else SHOOT_W, nof)
            if fk:   # v13.6.1 : coup franc tiré par le mieux classé de la hiérarchie des tireurs présent sur le terrain (4 fois sur 5)
                _fko = (((((sides[i].get("ev") or {}).get("detail")) or {}).get("sp")) or {}).get("fk_order") or []
                _on = _on_pitch(ivs[i], t)
                _fkw = next((n for n in _fko if n in _on), None)
                if _fkw is not None and rng.random() < 0.8:
                    who = _fkw
            xg = round(min(0.85, rng.betavariate(0.8, 7.0)), 2)
            if rng.random() < q[i]:
                kind, gk = "shot_saved", _gk(ivs[1 - i], posts[1 - i], t)
                ot_ = True
            else:
                gk, ot_ = None, False
                r = rng.random()
                kind = "shot_blocked" if r < P_BLOCKED else ("shot_post" if r < P_BLOCKED + (1 - P_BLOCKED) * P_POST else "shot_off")
            events.append({"t": t, "side": i, "kind": kind, "name": who, "gk": gk, "xg": xg, "fk": fk,
                           "big": xg >= BIG_XG, "on_target": ot_})

    events.sort(key=lambda e: (e["t"], e["side"], e["kind"]))

    # --- 5. totaux = sommes du déroulé ---------------------------------------------------------------------------------------------
    stats = {}
    for i, key in enumerate(keys):
        mine = [e for e in events if e["side"] == i]
        theirs = [e for e in events if e["side"] != i]
        shots = len(mine)
        saves = sum(1 for e in theirs if e["kind"] in ("shot_saved", "pen_miss") and e.get("on_target"))
        big = [e for e in mine if e["xg"] >= BIG_XG and e["kind"] != "var_goal"]
        stats[key] = {
            "shots": shots,
            "on_target": sum(1 for e in mine if e["on_target"]),
            "corners": max(0, int(round(shots * rng.uniform(0.3, 0.5)))),
            "saves": saves,
            "big_chances": len(big),
            "big_scored": sum(1 for e in big if e["kind"] == "goal"),
            "woodwork": sum(1 for e in mine if e["kind"] in ("shot_post",) or (e["kind"] == "pen_miss" and e.get("outcome") == "post")),
            "var_disallowed": sum(1 for e in mine if e["kind"] == "var_goal"),
        }
    ph = int(round(sum(poss_t) / len(poss_t)))
    stats["possession"] = (ph, 100 - ph)

    # --- 6. courbe de dynamique : poids xG de chaque tranche de 5 minutes ------------------------------------------------------
    n_blocks = end // 5   # v13.5.7 : 18 tranches (90') ou 24 (120')
    momentum = [[0.0, 0.0] for _ in range(n_blocks)]
    for e in events:
        b = min(n_blocks - 1, (e["t"] - 1) // 5)
        momentum[b][e["side"]] += e["xg"]
    m["moments"] = {"events": events, "stats": stats, "goal_flags": goal_flags, "momentum": [tuple(x) for x in momentum]}
    return m["moments"]


# v13.5.6 : issue d'un penalty manqué, pour la fiche -> {"outcome", "gk", "var"} ou None
def pen_miss_info(mom, side, name):
    for e in (mom or {}).get("events", []):
        if e["kind"] == "pen_miss" and e["side"] == side and e["name"] == name:
            return e
    return None
