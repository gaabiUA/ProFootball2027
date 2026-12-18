# v13.5.0 : statistiques de match (nouveau) -- tirs, cadrés, possession, corners, fautes, cartons, notes de joueurs.
# Tout est dérivé de façon DÉTERMINISTE (graine = match_id) du score, des buts attendus (xG), des compositions et de la note
# générale / du poste de chaque joueur : la fiche d'un match affiche toujours les mêmes chiffres, cohérents avec le score
# (tirs cadrés >= buts, cartons donnés à des joueurs réellement sur le terrain, minutes dans leur intervalle de jeu).
import random

# v13.5.0 : propension aux fautes / cartons par poste (milieux défensifs et défenseurs centraux en tête, gardien quasi jamais)
_FOUL_W = {"G": 0.15, "DC": 1.3, "DG": 1.0, "DD": 1.0, "MD": 1.5, "M": 1.2, "MO": 0.8, "AG": 0.8, "AD": 0.8, "BU": 0.9}


def _post(e):
    return e.get("role") or e.get("post") or ""


def _on_pitch(lineup):
    # v13.5.0 : {nom: (minute d'entrée, minute de sortie)}
    out = {}
    for n, e in (lineup or {}).items():
        # v13.5.7 : les cartons de repli tombent dans le temps réglementaire : un joueur entré en prolongation est exclu, une sortie en prolongation
        # est ramenée à la 90e
        if e.get("titulaire"):
            out[n] = (1, min(e.get("sortie") or 90, 90))
        elif e.get("entree") and e["entree"] <= 90:
            out[n] = (e["entree"], 90)
    return out


def _side_stats(rng, side, xg, opp_xg, note_of, won, conceded):
    lineup = side.get("lineup")
    goals = side["score"]
    shots = max(goals + 1, int(round(xg / 0.105 * rng.uniform(0.85, 1.2))))
    on_target = goals + sum(1 for _ in range(max(0, shots - goals)) if rng.random() < 0.30)
    fouls = max(5, int(round(rng.gauss(12.5, 3))))
    corners = max(0, int(round(shots * rng.uniform(0.3, 0.5))))
    res = {"xg": xg, "shots": shots, "on_target": on_target, "corners": corners, "fouls": fouls,
           "yellows": [], "reds": [], "ratings": {}}
    ivs = _on_pitch(lineup)
    if not ivs:
        return res
    # --- cartons : jaunes (~14 % des fautes), second jaune -> rouge, rouge direct rare ---
    names = list(ivs)
    w = [_FOUL_W.get(_post(lineup[n]), 1.0) * (1.4 - 0.01 * (note_of(n) - 50) if note_of(n) else 1.0) for n in names]
    carded = {}
    n_y = sum(1 for _ in range(fouls) if rng.random() < 0.14)
    for _ in range(n_y):
        p = rng.choices(names, weights=w)[0]
        lo, hi = ivs[p]
        minute = rng.randint(lo, max(lo, hi - 1)) if hi > lo else lo
        carded.setdefault(p, []).append(minute)
    for p, ms in carded.items():
        ms.sort()
        if len(ms) >= 2:   # second jaune = expulsion
            res["yellows"].append((p, ms[0], False))
            res["reds"].append((p, ms[1], "2e jaune"))
            ivs[p] = (ivs[p][0], ms[1])
        else:
            res["yellows"].append((p, ms[0], False))
    if rng.random() < 0.04:
        cand = [n for n in names if n not in {r[0] for r in res["reds"]} and _post(lineup[n]) != "G"]
        if cand:
            p = rng.choice(cand)
            lo, hi = ivs[p]
            minute = rng.randint(max(lo, 20), max(lo, hi)) if hi >= 20 else hi
            res["reds"].append((p, minute, "rouge direct"))
            ivs[p] = (ivs[p][0], min(hi, minute))
    # --- notes : base 6,0 + écart de niveau du joueur (note générale) + buts / passes / clean sheet + résultat + hasard ---
    sc = {s["name"]: s.get("buts", 0) for s in side.get("scorers") or []}
    ps = {s["name"]: s.get("passes", 0) for s in side.get("passers") or []}
    red_names = {r[0] for r in res["reds"]}
    for n, (lo, hi) in ivs.items():
        e = lineup[n]
        post = _post(e)
        nt = note_of(n) or 65
        r = 6.0 + (nt - 65) / 25.0 + rng.gauss(0, 0.45)
        r += 0.9 * sc.get(n, 0) + 0.6 * ps.get(n, 0)
        r += 0.35 if won is True else (-0.3 if won is False else 0)
        if conceded == 0 and post in ("G", "DC", "DG", "DD", "MD"):
            r += 0.5
        if post in ("G", "DC", "DG", "DD") and conceded >= 3:
            r -= 0.4
        if n in red_names:
            r -= 1.3
        played = max(1, hi - lo + (1 if lo > 1 else 0))
        if played < 30:
            r = 6.0 + (r - 6.0) * 0.5   # temps de jeu court : note resserrée sur 6
        res["ratings"][n] = round(max(3.0, min(10.0, r)), 1)
    return res


def _from_detail(m, dh, da):
    # v13.5.3 : statistiques relues dans le détail persisté des deux vues du match
    out = {}
    for key, det, side in (("home", dh, m["home"]), ("away", da, m["away"])):
        yel, red = [], []
        for n, e in (side.get("lineup") or {}).items():
            for c in e.get("cards", []):
                if c["t"] == "J":
                    yel.append((n, c["m"], bool(c.get("cumul"))))
                else:
                    red.append((n, c["m"], c.get("why", "")))
        out[key] = {"xg": det["xg"], "shots": det["shots"], "on_target": det["on_target"], "corners": det["corners"],
                    "fouls": det["fouls"], "yellows": yel, "reds": red, "ratings": det.get("ratings", {})}
    out["possession"] = (dh["possession"], 100 - dh["possession"])
    return out


# v13.5.6 : l'ancienne compute() devient _compute_base() (totaux de départ) ; compute() superpose le déroulé de match_moments
def _compute_base(m, note_of=None):
    """Statistiques du match assemblé `m` (cf. match_sheet.get). Renvoie {"home": {...}, "away": {...}, "possession": (h, a)}."""
    # v13.5.3 : si les deux équipes ont un détail persisté (cf. match_detail.py), c'est lui qui fait foi
    _dh = (m["home"].get("ev") or {}).get("detail")
    _da = (m["away"].get("ev") or {}).get("detail")
    if _dh and _da:
        return _from_detail(m, _dh, _da)
    _raw = note_of or (lambda n: None)

    def note_of(n):   # v13.5.0 : seulement une vraie note numérique
        v = _raw(n)
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    rng = random.Random(f"{m['id']}|stats")
    h, a = m["home"], m["away"]
    xg = m.get("xg") or (round(h["score"] * 0.8 + 0.6, 2), round(a["score"] * 0.8 + 0.6, 2))
    sh, sa = h["score"], a["score"]
    out = {"home": _side_stats(rng, h, xg[0], xg[1], note_of, (sh > sa) if sh != sa else None, sa),
           "away": _side_stats(rng, a, xg[1], xg[0], note_of, (sa > sh) if sh != sa else None, sh)}
    share = xg[0] / max(0.01, xg[0] + xg[1])
    ph = int(round(max(30, min(70, 50 + 38 * (share - 0.5) + rng.gauss(0, 3.5)))))
    out["possession"] = (ph, 100 - ph)
    return out


# v13.5.6 : statistiques = totaux de départ (_compute_base) + déroulé minute par minute (match_moments) : tirs, tirs cadrés, corners,
# possession, arrêts et grosses occasions deviennent les SOMMES du déroulé (la dynamique du match -- score, cartons rouges -- les modifie).
def compute(m, note_of=None):
    """Statistiques du match assemblé `m` (cf. match_sheet.get). Renvoie {"home": {...}, "away": {...}, "possession": (h, a)} ;
    chaque côté porte en plus "saves", "big_chances", "big_scored", "woodwork", "var_disallowed". Le déroulé est dans m["moments"]."""
    base = _compute_base(m, note_of)
    try:
        import match_moments
        mom = match_moments.build(m, base, note_of)
    except Exception:   # v13.5.6 : en cas d'échec du déroulé, la fiche garde les totaux de départ (jamais de page cassée)
        return base
    for key in ("home", "away"):
        base[key].update(mom["stats"][key])
    base["possession"] = mom["stats"]["possession"]
    return base
