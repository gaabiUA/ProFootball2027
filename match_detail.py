# v13.5.3 : détail de match PERSISTÉ (nouveau) -- cartons et suspensions, statistiques d'équipe, notes de joueurs, joueur du match,
# penaltys, conditions de match. Contrairement à match_stats.py (dérivation à l'affichage, gardée en repli pour les anciens matchs),
# tout ce qui est tiré ici est inscrit dans les événements de match (donc dans la sauvegarde) et alimente les compteurs des joueurs.
#
# Ordre d'appel (players.player_saison, par équipe) :
#   1. lineups = playing_time.build_match_lineups(...)
#   2. extras  = match_detail.discipline(squad, lineups, scope, seed)     <- remplace les suspendus, tire les cartons (dans lineups)
#   3. playing_time.apply_lineups(...) puis _distribute_matches(...)      <- buts / passes à partir des compositions
#   4. match_detail.finalize(team, matches, squad, extras, xg_log, cond_log)  <- stats, notes, penaltys ; renvoie les totaux de cartons
#   5. match_detail.assign_motm(events_by_team, players_by_name)          <- joueur du match (les deux vues d'un match)
#
# v13.5.4 : COMPOSITION AVANT LE MATCH. Les suspensions ne sont plus tirées après coup (dans player_saison) : elles le sont PENDANT la
# saison, match après match, par un suivi par club (partie « live » en bas de ce fichier) que match.py interroge AVANT de tirer le score
# (qui est absent ? quel effet sur atq / déf ?) et APRÈS (cartons du match -> suspensions du match suivant). Les cartons et les absents
# ainsi tirés sont rangés par match_id ; player_saison() les relit (discipline(..., pre=...)) pour que les compositions et la fiche de
# match restent cohérentes avec le score réellement joué.
import random

import match_stats

TEAM_SLOTS = 14              # v13.5.15 : joueurs d'une équipe susceptibles de recevoir un carton (11 titulaires + 3 remplaçants entrés)
BAN_YELLOW_CUMUL = 5          # v13.5.3 : tous les 5 jaunes (saison) -> 1 match de suspension
FOULS_MEAN = 12.5             # v13.5.4 : fautes par équipe et par match (moyenne), sorti du code pour le calibrage
P_YELLOW_PER_FOUL = 0.14
YELLOW_REPEAT_DAMPING = 0.25  # v13.5.4 : un joueur déjà averti dans le match se retient : sa part des cartons suivants est divisée par 4 (calibrage des rouges)
P_DIRECT_RED = 0.035
P_PENALTY = 0.20              # v13.5.3 : probabilité qu'un penalty soit sifflé dans un match (par équipe bénéficiaire ~ 0,10)
P_PENALTY_SCORED = 0.78


def _post(p, e):
    return e.get("role") or getattr(getattr(p, "post", None), "abrv", "") or e.get("post") or ""


def _interval(e):
    if e.get("titulaire"):
        return 1, e.get("sortie") or 90
    return (e.get("entree") or 1), (e.get("sortie") or 90)


def _note(p):
    v = getattr(p, "note", None)
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 65


# v13.5.16 : pose le rôle tenu (et la perte de note associée) sur l'entrée d'un remplaçant qui n'est pas du poste à pourvoir
def _set_role(new, role, rep_post):
    if role and role != rep_post:
        import playing_time   # import local : match_detail ne dépend d'aucun module du moteur à l'import
        new["role"] = role
        _m = playing_time.off_post_malus(rep_post, role)
        new["malus"] = playing_time.OFF_POST_MAX if _m is None else _m   # remplaçant imposé (suspendu / blessé) sans poste voisin : perte maximale


def _replacement(squad, lineup, susp, post, rng):
    # v13.5.3 : remplaçant d'un suspendu : joueur du groupe absent du match, non suspendu, du même poste si possible
    cands = [p for p in squad if p.name not in lineup and p.name not in susp]
    if post == "G":
        cands = [p for p in cands if p.post.abrv == "G"]
    else:
        cands = [p for p in cands if p.post.abrv != "G"]
    if not cands:
        return None
    same = [p for p in cands if p.post.abrv == post]
    pool = same or cands
    pool.sort(key=lambda p: -_note(p))
    return pool[0]


# v13.5.4 : tirage des fautes / cartons d'UN match, commun à la partie « live » (avant le score, cf. live_cards) et au repli de
# discipline() (équipes sans suivi). cands = {nom: (poste, note, minute d'entrée, minute de sortie)} ; `yellows` (cumul de jaunes de la
# saison) et `ban` (matchs de suspension restants) sont mis à jour sur place. Renvoie (fautes, {nom: [cartons]}, {nom: minute d'expulsion}).
def _draw_cards(rng, cands, yellows, ban):
    fouls = max(5, int(round(rng.gauss(FOULS_MEAN, 3))))
    names = list(cands)
    # v13.5.4 : la part de cartons d'un joueur est proportionnelle à son temps de jeu (un remplaçant entré à la 70e en prend ~4 fois moins)
    weights = [match_stats._FOUL_W.get(cands[n][0], 1.0) * max(0.2, 1.4 - 0.01 * (cands[n][1] - 50)) * max(1, cands[n][3] - cands[n][2] + 1) / 90.0
               for n in names]
    carded = {}
    # v13.5.15 : part de l'équipe réellement suivie (joueurs de `cands` / 14 = 11 titulaires + 3 remplaçants). Les clubs à effectif suivi minuscule
    # (3 joueurs en moyenne dans la composition) recevaient TOUS les cartons de l'équipe : 0,3 rouge par match et par équipe (contre 0,06 pour un
    # effectif complet), jusqu'à une dizaine de suspensions par saison pour un seul joueur. Les cartons d'un joueur suivi sont désormais
    # ramenés à sa part de l'équipe ; un effectif complet (14 joueurs ou plus) ne change pas.
    share = min(1.0, len(names) / TEAM_SLOTS)
    for _ in range(sum(1 for _f in range(fouls) if rng.random() < P_YELLOW_PER_FOUL * share)):
        if not names:
            break
        i = rng.choices(range(len(names)), weights=weights)[0]
        n = names[i]
        weights[i] *= YELLOW_REPEAT_DAMPING   # v13.5.4 : un second jaune dans le même match devient rare (cf. YELLOW_REPEAT_DAMPING)
        lo, hi = cands[n][2], cands[n][3]
        carded.setdefault(n, []).append(rng.randint(lo, max(lo, hi - 1)) if hi > lo else lo)
    out, reds = {}, {}
    for n, mins in carded.items():
        mins.sort()
        cards = [{"t": "J", "m": mins[0]}]
        yellows[n] = yellows.get(n, 0) + 1
        if len(mins) >= 2:                                   # second jaune : expulsion, 1 match
            cards.append({"t": "J", "m": mins[1]})
            cards.append({"t": "R", "m": mins[1], "why": "2e jaune"})
            yellows[n] += 1
            ban[n] = max(ban.get(n, 0), 1)
            reds[n] = mins[1]
        elif yellows[n] % BAN_YELLOW_CUMUL == 0:             # cumul de jaunes : suspendu au match suivant
            ban[n] = max(ban.get(n, 0), 1)
            cards[0]["cumul"] = True
        out[n] = cards
    if rng.random() < P_DIRECT_RED * share and names:   # v13.5.15 : * share
        cand = [n for n in names if n not in reds]
        if cand:
            n = rng.choice(cand)
            lo, hi = cands[n][2], cands[n][3]
            minute = rng.randint(max(lo, 15), max(lo, hi)) if hi >= 15 else hi
            r = rng.random()
            _len = 1 if r < 0.7 else 2 if r < 0.9 else 3
            # v13.5.15 : « ban » = nombre de matchs de suspension du rouge direct, conservé dans le carton (live_pre_for recalcule les
            # suspensions dans l'ordre du calendrier à partir des cartons)
            out.setdefault(n, []).append({"t": "R", "m": minute, "why": "rouge direct", "ban": _len})
            reds[n] = min(reds.get(n, 90), minute)
            ban[n] = max(ban.get(n, 0), _len)
    return fouls, out, reds


def discipline(squad, lineups, scope, seed, pre=None):
    """Modifie `lineups` sur place (suspendus remplacés, cartons posés dans chaque entrée sous la clé "cards") et renvoie, pour chaque
    match, {"absents": [(nom, raison)], "fouls": int}. Les matchs sont pris dans l'ordre de l'historique de l'équipe.
    v13.5.4 : `pre` (liste alignée sur `lineups`, cf. live_pre_for) = discipline DÉJÀ tirée avant le score par la partie « live » : pour ces
    matchs rien n'est retiré au sort ici, on applique seulement les absents et les cartons à la composition ; les autres matchs
    (sélections, équipes sans suivi) gardent le tirage d'origine."""
    rng = random.Random(f"{seed}|{scope}|discipline")
    by_name = {p.name: p for p in squad}
    yellows, ban = {}, {}
    extras = []
    # v13.5.7 : joueurs absents sur blessure à chaque match (fenêtres de blessure du moteur, cf. playing_time.LineupList) : jamais choisis comme
    # remplaçants, jamais « forcés » dans une composition, et listés parmi les absents du match avec le type de blessure s'il est connu
    inj_absent = getattr(lineups, "inj_absent", None)
    inj_info = getattr(lineups, "inj_info", None) or {}
    for i, lineup in enumerate(lineups):
        inj_i = inj_absent[i] if inj_absent and i < len(inj_absent) else set()   # v13.5.7
        live = pre[i] if pre is not None and i < len(pre) else None   # v13.5.4
        if live is not None:
            extras.append(_apply_live(by_name, squad, lineup, live, inj_i, inj_info))   # v13.5.7 : + blessés
            continue
        absents = []
        susp = {n for n, left in ban.items() if left > 0}
        # --- 1. suspendus : purgent un match ; remplacés dans la composition s'ils y figuraient ---
        for n in sorted(susp):
            ban[n] -= 1
            e = lineup.get(n)
            absents.append((n, "suspendu"))
            if e is None:
                continue
            p = by_name.get(n)
            rep = _replacement(squad, lineup, susp | inj_i, _post(p, e) if p else "", rng)   # v13.5.7 : hors blessés
            del lineup[n]
            if rep is not None:
                new = {"titulaire": e.get("titulaire"), "entree": e.get("entree"), "sortie": e.get("sortie")}
                _set_role(new, e.get("role") or (_post(p, e) if p else ""), rep.post.abrv)   # v13.5.16 : hors poste -> perte de note
                lineup[rep.name] = new
        # --- 2. fautes et cartons de ce match ---
        ivs = {n: _interval(e) for n, e in lineup.items()}
        # v13.5.4 : tirage factorisé dans _draw_cards (mêmes règles qu'avant, cf. constantes en tête de fichier)
        cands = {n: (_post(by_name.get(n), lineup[n]) if n in by_name else _post(None, lineup[n]),
                     _note(by_name[n]) if n in by_name else 65, ivs[n][0], ivs[n][1]) for n in ivs}
        fouls, cards_of, reds = _draw_cards(rng, cands, yellows, ban)
        for n, cards in cards_of.items():
            lineup[n]["cards"] = cards
        for n, minute in reds.items():
            lineup[n]["sortie"] = min(lineup[n].get("sortie") or 90, minute)
        absents += _injured_absents(inj_i, inj_info, susp)   # v13.5.7
        extras.append({"absents": absents, "fouls": fouls})
    return extras


# v13.5.7 : absents sur blessure d'un match : [(nom, "blessé" ou "blessé : <type>")] (hors suspendus déjà listés)
def _injured_absents(inj_i, inj_info, susp):
    out = []
    for n in sorted(inj_i):
        if n in susp:
            continue
        t = (inj_info.get(n) or {}).get("type")
        out.append((n, f"blessé : {t}" if t else "blessé"))
    return out


def _apply_live(by_name, squad, lineup, live, inj=None, inj_info=None):
    # v13.5.4 : applique à une composition la discipline tirée AVANT le match (cf. live_cards) : les suspendus sortent de la composition
    # (remplacés comme avant), chaque joueur averti / expulsé y est présent (au besoin il prend la place d'un coéquipier du même poste) et
    # ses cartons tombent dans son intervalle de jeu. Un joueur parti du club depuis (mercato) perd simplement ses cartons.
    susp = set(live.get("absents") or [])
    for n in sorted(susp):
        e = lineup.get(n)
        if e is None:
            continue
        p = by_name.get(n)
        rep = _replacement(squad, lineup, susp | (inj or set()), _post(p, e) if p else "", None)   # v13.5.7 : hors blessés
        del lineup[n]
        if rep is not None:
            new = {"titulaire": e.get("titulaire"), "entree": e.get("entree"), "sortie": e.get("sortie")}
            _set_role(new, e.get("role") or (_post(p, e) if p else ""), rep.post.abrv)   # v13.5.16 : hors poste -> perte de note
            lineup[rep.name] = new
    cards_of = {}
    for c in live.get("cards") or []:
        cards_of.setdefault(c["n"], []).append({k: v for k, v in c.items() if k != "n"})
    for n, cards in cards_of.items():
        p = by_name.get(n)
        if p is None or n in susp or (inj and n in inj):   # v13.5.7 : un joueur absent sur blessure ne peut pas recevoir de carton ce soir-là
            continue
        if n not in lineup:
            _force_in(lineup, p, susp)
        e = lineup.get(n)
        if e is None:
            continue
        lo, hi = _interval(e)
        for c in cards:
            c["m"] = max(lo, min(hi, c["m"]))
        e["cards"] = cards
        reds = [c["m"] for c in cards if c["t"] == "R"]
        if reds:
            e["sortie"] = min(e.get("sortie") or 90, min(reds))
    # v13.5.7 : + absents sur blessure
    return {"absents": [(n, "suspendu") for n in sorted(susp)] + _injured_absents(inj or set(), inj_info or {}, susp),
            "fouls": live.get("fouls", 12), "eff": live.get("eff"),
            "inj_live": sorted(live.get("inj_absent") or [])}   # v13.5.17 : blessés tels que le moteur de score les a comptés (contrôle d'intégrité)


def _force_in(lineup, p, susp):
    # v13.5.4 : fait entrer dans la composition un joueur que le moteur a averti / expulsé alors que la composition reconstruite après
    # coup ne le comptait pas : il prend la place d'un joueur du même poste (de préférence un titulaire sans carton), sinon d'un joueur
    # de champ ; un gardien ne prend que la place d'un gardien.
    post = p.post.abrv
    def _post_of(n):
        e = lineup[n]
        return e.get("role") or e.get("post") or ""
    free = [n for n in lineup if not lineup[n].get("cards") and n not in susp and lineup[n].get("raison") != "blessure"]   # v13.5.7 : pas le blessé du match
    if post == "G":
        pool = [n for n in free if _post_of(n) == "G"]
    else:
        pool = [n for n in free if _post_of(n) == post] or [n for n in free if _post_of(n) != "G"]
    if not pool:
        return
    pool.sort(key=lambda n: (not lineup[n].get("titulaire"), n))
    out_n = pool[0]
    out_post = _post_of(out_n)
    e = lineup.pop(out_n)
    new = {"titulaire": e.get("titulaire"), "entree": e.get("entree"), "sortie": e.get("sortie")}
    if out_post != post:
        _set_role(new, out_post, post)  # v13.5.16 : il tient le rôle du joueur remplacé, hors de son poste (avec la perte de note)
    lineup[p.name] = new


def _ratings(rng, lineup, scorers, passers, won, conceded, note_of_name):
    sc = {s["name"]: s.get("buts", 0) for s in scorers or []}
    ps = {s["name"]: s.get("passes", 0) for s in passers or []}
    out = {}
    for n, e in (lineup or {}).items():
        lo, hi = _interval(e)
        post = e.get("role") or e.get("post") or ""
        nt = note_of_name(n)
        r = 6.0 + (nt - 65) / 25.0 + rng.gauss(0, 0.45)
        r += 0.9 * sc.get(n, 0) + 0.6 * ps.get(n, 0)
        r += 0.35 if won is True else (-0.3 if won is False else 0)
        if conceded == 0 and post in ("G", "DC", "DG", "DD", "MD"):
            r += 0.5
        if post in ("G", "DC", "DG", "DD") and conceded >= 3:
            r -= 0.4
        if any(c["t"] == "R" for c in e.get("cards", [])):
            r -= 1.3
        if hi - lo < 30:
            r = 6.0 + (r - 6.0) * 0.5
        out[n] = round(max(3.0, min(10.0, r)), 1)
    return out


def finalize(team, matches, squad, extras, xg_log=None, cond_log=None):
    """Pose `m["detail"]` sur chaque match de `matches` (liste renvoyée par _distribute_matches) et renvoie
    {nom: {"yellow": n, "red": n}} (totaux de cartons de la saison, pour les compteurs des joueurs)."""
    by_name = {p.name: p for p in squad}
    note_of_name = lambda n: _note(by_name[n]) if n in by_name else 65
    totals = {}
    for i, m in enumerate(matches):
        lineup = m.get("lineup")
        mid = m.get("match_id")
        rng = random.Random(f"{mid}|{team}|detail")
        ex = extras[i] if extras and i < len(extras) else {"absents": [], "fouls": 12}
        xgs = (xg_log or {}).get(mid) or {}
        xg = xgs.get(team)
        opp_xg = xgs.get(m["adversaire"])
        if xg is None:
            xg = round(m["score_pour"] * 0.8 + 0.6, 2)
        if opp_xg is None:
            opp_xg = round(m["score_contre"] * 0.8 + 0.6, 2)
        goals = m["score_pour"]
        shots = max(goals + 1, int(round(xg / 0.105 * rng.uniform(0.85, 1.2))))
        on_target = goals + sum(1 for _ in range(max(0, shots - goals)) if rng.random() < 0.30)
        corners = max(0, int(round(shots * rng.uniform(0.3, 0.5))))
        # possession : même tirage pour les deux vues du match (graine = match_id, équipe au nom le plus petit)
        share = xg / max(0.01, xg + opp_xg)
        r2 = random.Random(f"{mid}|possession")
        base = int(round(max(30, min(70, 50 + 38 * ((xg if team < m["adversaire"] else opp_xg) / max(0.01, xg + opp_xg) - 0.5)
                                      + r2.gauss(0, 3.5)))))
        possession = base if team < m["adversaire"] else 100 - base
        won = True if goals > m["score_contre"] else (False if goals < m["score_contre"] else None)
        ratings = _ratings(rng, lineup, m.get("scorers"), m.get("passers"), won, m["score_contre"], note_of_name)
        best = max(ratings.items(), key=lambda t: t[1]) if ratings else None
        # penaltys : un penalty converti est un des buts de l'équipe (buteur de la liste) ; un raté vient d'un joueur sur le terrain
        pens = []
        _sp = m.get("sp")   # v13.6.1 : coups de pied arrêtés déjà tirés par players._distribute_matches (hiérarchie des tireurs)
        if _sp is not None and lineup:
            # v13.6.1 : le penalty (réussi ou raté) est tiré par le mieux classé des tireurs présents ; un penalty marqué est un des buts de l'équipe
            _pn = _sp.get("pen")
            if _pn:
                pens.append({"name": _pn["name"], "scored": True} if _pn.get("scored")
                             else {"name": _pn["name"], "scored": False, "minute": _pn["minute"]})
        elif lineup and rng.random() < P_PENALTY:   # v13.6.1 : repli (matchs sans hiérarchie de tireurs) : tirage d'origine
            if rng.random() < P_PENALTY_SCORED and m.get("scorers"):
                pens.append({"name": m["scorers"][0]["name"], "scored": True})
            else:
                takers = [n for n, e in lineup.items() if (e.get("role") or e.get("post") or "") != "G"]
                if takers:
                    w = [3.0 if (lineup[n].get("role") or lineup[n].get("post")) in ("BU", "AG", "AD", "MO") else 1.0 for n in takers]
                    n = rng.choices(takers, weights=w)[0]
                    lo, hi = _interval(lineup[n])
                    pens.append({"name": n, "scored": False, "minute": rng.randint(lo, max(lo, hi))})
        detail = {"xg": xg, "shots": shots, "on_target": on_target, "corners": corners, "fouls": ex["fouls"],
                  "possession": possession, "ratings": ratings, "best": list(best) if best else None,
                  "absents": [list(a) for a in ex["absents"]], "penalties": pens,
                  "inj_live": ex.get("inj_live")}   # v13.5.17
        if cond_log and mid in cond_log:
            detail["cond"] = cond_log[mid]
        if ex.get("eff"):   # v13.5.4 : effet des suspendus sur la force de l'équipe ce soir-là (facteurs atq, déf < 1) -> fiche de match
            detail["abs_eff"] = [round(ex["eff"][0], 3), round(ex["eff"][1], 3)]
        if _sp is not None and lineup:   # v13.6.1 : penalty marqué + coups francs directs marqués + tireurs de coup franc présents (fiche / déroulé du match)
            detail["sp"] = {"v": 1, "pen": (_sp["pen"]["name"] if _sp.get("pen") and _sp["pen"].get("scored") else None),
                            "fk": list(_sp.get("fk") or []), "fk_order": list(_sp.get("fk_order") or [])}
        m["detail"] = detail
        for n, e in (lineup or {}).items():
            for c in e.get("cards", []):
                t = totals.setdefault(n, {"yellow": 0, "red": 0})
                t["yellow" if c["t"] == "J" else "red"] += 1
    return totals


def assign_motm(events_by_team, players_by_name=None):
    """Joueur du match : meilleure note des deux équipes (égalité : le vainqueur, puis ordre alphabétique). Pose `detail["motm"]` sur les
    deux vues du match et renvoie {nom: nombre de trophées}."""
    best = {}
    for team, matches in (events_by_team or {}).items():
        for m in matches or []:
            d = m.get("detail")
            mid = m.get("match_id")
            if not d or mid is None or not d.get("best"):
                continue
            name, rating = d["best"]
            win = 1 if m["score_pour"] > m["score_contre"] else 0
            key = (rating, win, name)
            if mid not in best or key > best[mid][0]:
                best[mid] = (key, name)
    counts = {}
    for team, matches in (events_by_team or {}).items():
        for m in matches or []:
            d = m.get("detail")
            mid = m.get("match_id")
            if d and mid in best:
                d["motm"] = best[mid][1]
    for mid, (_k, name) in best.items():
        counts[name] = counts.get(name, 0) + 1
    return counts


# ---------------------------------------------------------------------------
# v13.5.4 : COMPOSITION AVANT LE MATCH -- suivi « live » par club, interrogé par match.py pendant la saison.
#   live_register(players)                 <- run_simulation, avant les compétitions : effectif de chaque club (instantané)
#   susp = live_suspended(club)            <- match.py, AVANT le score : joueurs qui purgent leur suspension ce soir (décompte 1 match)
#   live_squad(club) / live_xi(...)        <- match.py : effectif et onze probable (pour mesurer l'effet des absents sur atq / déf)
#   live_cards(club, match_id, xi, susp)   <- match.py, APRÈS le score : fautes, cartons, nouvelles suspensions (-> matchs suivants)
#   live_pre_for(club, historique)         <- players.player_saison : relit ce qui a été tiré, match par match, pour discipline(pre=...)
# Les clubs dont l'effectif suivi est trop petit (< LIVE_MIN_SQUAD) ne sont pas suivis : leur discipline reste tirée après coup
# (discipline() sans `pre`), sans effet sur le score -- un effectif minuscule ne permet pas de remplacer un suspendu de façon crédible.
# ---------------------------------------------------------------------------
LIVE_MIN_SQUAD = 13
U21_SUFFIX = " U21"    # v13.5.4 : même suffixe que u21_teams.SUFFIX (non importé ici : match_detail ne dépend d'aucun module du moteur)
_NON_CLUBS = {"Suspendu", "Libre", "Retraite", "Not_Selected", "Free", "Sans club", "", None}
_STATUS_RANK = {4: 0, 3: 1, 2: 2, 1: 3, 0: 4}   # v13.5.4 : statut (playing_time) -> rang de titularisation (0 = indiscutable)


class _Snap:
    # v13.5.4 : instantané léger d'un joueur (les objets Player peuvent changer pendant la saison : mercato, blessures...)
    __slots__ = ("name", "post", "note", "valeur", "injured_months", "club_status")

    def __init__(self, p):
        self.name = p.name
        self.post = p.post
        self.note = getattr(p, "note", 0) or 0
        self.valeur = getattr(p, "valeur", 0) or 0
        self.injured_months = getattr(p, "injured_months", 0) or 0
        self.club_status = getattr(p, "club_status", None)


_LIVE = {}        # club -> {"squad": [_Snap], "yellows": {compétition: {nom: n}}, "ban": {compétition: {nom: matchs restants}}, "rng": Random}   # v13.5.19 : par compétition
_LIVE_LOG = {}    # match_id -> {club: {"absents": [...], "fouls": int, "cards": [{"n","t","m",...}], "eff": (f_atq, f_def)}}
_LIVE_STATS = {"team_matches": 0, "yellows": 0, "reds": 0, "absent_slots": 0, "matches_with_absent": 0, "bans": 0, "eff_kept": 0, "eff_dropped": 0}


def live_register(players, u21=None):
    """Instantané des effectifs de la saison (appelé avant les compétitions). Remet à zéro cartons, suspensions et journal : le cumul de
    jaunes et les suspensions ne passent pas d'une saison à l'autre.
    `u21` : None = tous les clubs ; False = tout sauf les équipes « <club> U21 » (premier appel, avant les compétitions seniors) ; True = SEULEMENT
    les équipes U21, sans rien remettre à zéro (second appel, juste avant leurs compétitions, jouées après le mercato : leur effectif a changé)."""
    if u21 is not True:
        _LIVE.clear()
        _LIVE_LOG.clear()
        for k in _LIVE_STATS:
            _LIVE_STATS[k] = 0
    by = {}
    for p in players or []:
        club = getattr(p, "club", None)
        if club in _NON_CLUBS or getattr(p, "post", None) is None:
            continue
        if u21 is not None and club.endswith(U21_SUFFIX) != u21:
            continue
        by.setdefault(club, []).append(_Snap(p))
    for club, squad in by.items():
        if len(squad) >= LIVE_MIN_SQUAD:
            _LIVE[club] = {"squad": squad, "yellows": {}, "ban": {}, "rng": random.Random(random.random()), "inj": {}}   # v13.5.17 : + "inj"


def live_register_team(name, players):
    """v13.5.17 : suit une SÉLECTION (effectif connu au moment de l'appel, après l'enregistrement des clubs). Ne remet rien à zéro.
    Renvoie False si le nom est déjà suivi (club homonyme) ou si l'effectif est trop court."""
    if name in _LIVE:
        return False
    squad = [_Snap(p) for p in players or [] if getattr(p, "post", None) is not None]
    if len(squad) < LIVE_MIN_SQUAD:
        return False
    _LIVE[name] = {"squad": squad, "yellows": {}, "ban": {}, "rng": random.Random(random.random()), "inj": {}, "nation": True}   # v13.5.19 : sélection
    return True


def live_clear():
    # v13.5.4 : libère le journal une fois la saison traitée par player_saison (le détail utile est déjà dans m["detail"])
    _LIVE.clear()
    _LIVE_LOG.clear()


def live_active(club):
    return club in _LIVE


def live_squad(club):
    st = _LIVE.get(club)
    return st["squad"] if st else []


def live_filler(snap, drop=12):
    """Remplaçant de fortune d'un suspendu (même poste, note - `drop`, valeur marchande réduite) pour mesurer l'effet d'une absence
    quand le poste n'a pas de doublure."""
    f = _Snap.__new__(_Snap)
    for a in _Snap.__slots__:
        setattr(f, a, getattr(snap, a))
    f.name = "_remplacant_" + snap.name
    f.note = max(1, snap.note - drop)
    f.valeur = snap.valeur * 0.4
    f.club_status = None
    return f


# v13.5.17 : blessures de la saison connues AVANT les matchs. Chaque blessé a un ou plusieurs intervalles (a, b] de « temps de saison » (0 = août,
# 1 = mai ; a = -1 pour le reliquat d'une blessure de la saison précédente) pendant lesquels il est absent.
def live_add_injury(club, name, a, b):
    st = _LIVE.get(club)
    if st is not None:
        st.setdefault("inj", {}).setdefault(name, []).append((a, b))


def live_injured(club, tau):
    """Joueurs de `club` absents sur blessure au temps de saison `tau`."""
    st = _LIVE.get(club)
    if st is None:
        return []
    return sorted(n for n, iv in (st.get("inj") or {}).items() if any(a < tau <= b for a, b in iv))


def live_is_nation(club):
    st = _LIVE.get(club)
    return bool(st and st.get("nation"))


def live_suspended(club, grp="L"):
    """Joueurs qui purgent leur suspension lors du match qui va se jouer (leur compteur baisse de 1).
    v13.5.19 : suspensions PAR COMPÉTITION (`grp` : L championnat, C coupe, K coupe de la Ligue, E Europe, N sélection...) : un carton compte pour
    les matchs de la même compétition, comme dans la réalité -- et c'est l'ordre de jeu de la compétition (= celui du calendrier) qui décide."""
    st = _LIVE.get(club)
    if st is None:
        return []
    ban = st["ban"].setdefault(grp, {})
    susp = sorted(n for n, left in ban.items() if left > 0)
    for n in susp:
        ban[n] -= 1
    return susp


def live_xi(club, susp, slots_of):
    """Onze probable de `club` hors suspendus : à chaque poste, les `slots_of(poste)` premiers (statut de la saison passée, puis note)
    parmi les joueurs non blessés. Renvoie [(nom, poste, note)]."""
    st = _LIVE.get(club)
    if st is None:
        return []
    by_post = {}
    for p in st["squad"]:
        if p.name in susp or p.injured_months > 0:
            continue
        by_post.setdefault(p.post.abrv, []).append(p)
    xi = []
    for post, group in by_post.items():
        group.sort(key=lambda q: (_STATUS_RANK.get(q.club_status, 2.5), -q.note, -q.valeur))
        for q in group[:slots_of(post)]:
            xi.append((q.name, post, q.note))
    return xi


LIVE_SUBS_USED = 3     # v13.5.4 : remplaçants (hors gardien) supposés entrés en jeu, pour répartir les cartons au-delà du seul onze de départ


def live_bench(club, susp, xi, k=LIVE_SUBS_USED):
    """Remplaçants entrés ce soir-là : `k` joueurs de champ, non blessés, non suspendus, hors du onze `xi`. Renvoie [(nom, poste, note, minute d'entrée)]."""
    st = _LIVE.get(club)
    if st is None:
        return []
    in_xi = {n for n, _p, _n in xi}
    pool = [p for p in st["squad"] if p.name not in in_xi and p.name not in susp and p.injured_months == 0 and p.post.abrv != "G"]
    rng = st["rng"]
    picks = rng.sample(pool, min(k, len(pool)))
    return [(p.name, p.post.abrv, p.note, rng.randint(55, 85)) for p in picks]


INJ_EXIT_WINDOW = 5.0 / 304.0   # v13.5.19 : une blessure qui commence dans les ~5 jours suivant un match de son club survient DANS ce match


def live_draw(club, tau, xi, susp, bench=None, inj=(), grp="L"):
    """v13.5.19 : tire AVANT le score les fautes, cartons et blessés sortis en cours de match de `club` (rouges et blessures pèsent sur le score :
    cf. match._live_pre). Met à jour jaunes cumulés et suspensions (valables dès le match suivant) et renvoie la fiche du match, à ranger dans le
    journal avec live_commit() une fois le match enregistré. Une blessure du moteur dont le début tombe juste après ce match est ramenée à ce
    match (le joueur sort blessé à la minute tirée, absent dès le suivant)."""
    st = _LIVE.get(club)
    if st is None:
        return None
    cands = {n: (post, note, 1, 90) for n, post, note in xi}
    for n, post, note, entree in bench or []:   # remplaçants entrés : cartons possibles entre leur entrée et la 90e
        cands[n] = (post, note, entree, 90)
    _ban = st["ban"].setdefault(grp, {})
    ban_before = {n: v for n, v in _ban.items()}
    fouls, cards_of, _reds = _draw_cards(st["rng"], cands, st["yellows"].setdefault(grp, {}), _ban)
    cards = []
    for n, cs in cards_of.items():
        for c in cs:
            cards.append(dict(c, n=n))
    # blessés sortis en cours de match : titulaires non expulsés dont une blessure commence juste après ce match
    exits = {}
    if tau is not None and not st.get("nation"):   # sélection : les blessures sont celles du CLUB du joueur, jamais déplacées par un match de sélection
        reds_min = {c["n"]: c["m"] for c in cards if c["t"] == "R"}
        for n, _post, _note in xi:
            iv = (st.get("inj") or {}).get(n) or []
            for k, (a, b) in enumerate(iv):
                if tau <= a < tau + INJ_EXIT_WINDOW and b > a:
                    minute = max(4, min(88, int(round(st["rng"].gauss(48, 22)))))
                    if n in reds_min and reds_min[n] <= minute:
                        break                      # expulsé avant de se blesser : la blessure tombe à l'entraînement
                    exits[n] = minute
                    iv[k] = (tau, b)               # l'absence commence juste après CE match
                    break
    return {"absents": list(susp), "fouls": fouls, "cards": cards, "inj_absent": list(inj or ()), "inj_out": exits, "grp": grp,
            "_bans": sum(1 for n, v in _ban.items() if v > ban_before.get(n, 0))}


def live_commit(club, match_id, rec, eff=None):
    """v13.5.19 : range dans le journal la fiche tirée par live_draw (`eff` : facteurs (attaque, défense) réellement appliqués au score)."""
    if rec is None:
        return
    bans = rec.pop("_bans", 0)
    rec["eff"] = tuple(eff) if eff else None
    _LIVE_LOG.setdefault(match_id, {})[club] = rec
    _LIVE_STATS["team_matches"] += 1
    _LIVE_STATS["yellows"] += sum(1 for c in rec["cards"] if c["t"] == "J")
    _LIVE_STATS["reds"] += sum(1 for c in rec["cards"] if c["t"] == "R")
    _LIVE_STATS["absent_slots"] += len(rec["absents"])
    _LIVE_STATS["matches_with_absent"] += 1 if rec["absents"] else 0
    _LIVE_STATS["bans"] += bans
    _LIVE_STATS["inj_out"] = _LIVE_STATS.get("inj_out", 0) + len(rec.get("inj_out") or {})


def live_cards(club, match_id, xi, susp, eff=None, bench=None, inj=()):
    """Tire fautes et cartons du match de `club` (joueurs du onze `xi`, 1'-90'), met à jour jaunes cumulés et suspensions (valables dès le
    match suivant de ce club) et range le tout dans le journal sous `match_id`. (v13.5.19 : conservé pour compatibilité ; le moteur utilise
    live_draw + live_commit, le tirage ayant lieu AVANT le score.)"""
    live_commit(club, match_id, live_draw(club, None, xi, susp, bench, inj), eff)


def live_pre_for(club, historique):
    """Liste alignée sur `historique` (matchs du club, dans l'ordre) : discipline tirée avant le score, ou None (match non suivi).
    v13.5.15 : `historique` est dans l'ordre du CALENDRIER (cf. players._sort_by_calendar) alors que les cartons ont été tirés dans l'ordre
    de simulation du moteur : les CARTONS restent sur leur match (même joueur, même minute), mais le cumul de jaunes et les suspensions sont
    recalculés ici dans l'ordre du calendrier -- un suspendu manque donc les prochains matchs DATÉS du club. Un carton « tiré » par un joueur
    qui, dans cet ordre, purge sa suspension ce soir-là tombe (il ne joue pas). L'effet des absents sur le score (`eff`, appliqué au
    moment du match) n'est conservé que si les absents du match sont les mêmes dans les deux ordres."""
    if club not in _LIVE:
        return None
    logs = [(_LIVE_LOG.get(h.get("match_id")) or {}).get(club) for h in historique or []]
    if not any(lg is not None for lg in logs):
        return None
    ys, ls = {}, {}   # v13.5.19 : par compétition -- nom -> jaunes cumulés / matchs de suspension restants (ordre du calendrier)
    out = []
    for lg in logs:
        if lg is None:
            out.append(None)
            continue
        yellows, left = ys.setdefault(lg.get("grp", "L"), {}), ls.setdefault(lg.get("grp", "L"), {})
        susp = sorted(n for n, v in left.items() if v > 0)
        for n in susp:
            left[n] -= 1
        by_n = {}
        for c in lg["cards"]:
            if c["n"] not in susp:
                by_n.setdefault(c["n"], []).append(dict(c))
        cards = []
        for n, cs in by_n.items():
            for c in cs:
                c.pop("cumul", None)
            n_j = sum(1 for c in cs if c["t"] == "J")
            yellows[n] = yellows.get(n, 0) + n_j
            reds = [c for c in cs if c["t"] == "R"]
            length = 0
            if any((c.get("why") or "").startswith("2e") for c in reds):
                length = 1
            elif n_j and yellows[n] % BAN_YELLOW_CUMUL == 0:
                next(c for c in cs if c["t"] == "J")["cumul"] = True
                length = 1
            for c in reds:
                if not (c.get("why") or "").startswith("2e"):
                    length = max(length, int(c.get("ban") or 1))
            if length:
                left[n] = max(left.get(n, 0), length)
            cards += cs
        same = set(susp) == set(lg["absents"])
        if lg.get("eff") is not None:   # v13.5.19 : mesure du résidu « absents différents entre l'ordre du moteur et celui du calendrier »
            _LIVE_STATS["eff_kept" if same else "eff_dropped"] += 1
        out.append({"absents": susp, "fouls": lg["fouls"], "cards": cards, "eff": lg.get("eff") if same else None,
                    "inj_absent": list(lg.get("inj_absent") or []), "inj_out": dict(lg.get("inj_out") or {})})   # v13.5.17 / v13.5.19
    return out


def live_inj_absent_by_index(club, historique):
    """v13.5.17 : {nom: [indices de match dans `historique`]} des matchs ratés sur blessure d'après ce que le moteur a utilisé AVANT le score
    (journal live) -- les compositions et la fiche de match reprennent donc exactement les absents qui ont pesé sur le résultat.
    None si le club n'est pas suivi."""
    if club not in _LIVE:
        return None
    out = {}
    seen = False
    for i, h in enumerate(historique or []):
        lg = (_LIVE_LOG.get(h.get("match_id")) or {}).get(club)
        if lg is None:
            continue
        seen = True
        for n in lg.get("inj_absent") or []:
            out.setdefault(n, []).append(i)
    return out if seen else None


def live_inj_exit_by_index(club, historique):
    """v13.5.19 : {nom: (indice du match dans `historique`, minute)} des joueurs sortis blessés EN COURS de match, tels que le moteur les a utilisés
    pour le score (journal live). None si le club n'est pas suivi."""
    if club not in _LIVE:
        return None
    out = {}
    for i, h in enumerate(historique or []):
        lg = (_LIVE_LOG.get(h.get("match_id")) or {}).get(club)
        for n, minute in ((lg or {}).get("inj_out") or {}).items():
            out[n] = (i, minute)
    return out


def squad_absent_by_index(club, historique, squad):
    """v13.5.19 : comme live_inj_absent_by_index, mais couvre aussi les joueurs de `squad` qui n'étaient pas dans l'effectif suivi par le moteur
    (effectif précalculé avant la saison, effectif final différent) : leurs intervalles d'absence (`_pre_iv`) sont appliqués aux dates exactes
    (`tau`) des matchs. None si le club n'est pas suivi."""
    base = live_inj_absent_by_index(club, historique)
    if base is None:
        return None
    out = {n: list(v) for n, v in base.items()}
    tracked = {s.name for s in _LIVE.get(club, {}).get("squad", [])}
    for p in squad or []:
        if p.name in tracked:
            continue
        iv = getattr(p, "_pre_iv", None) or []
        if not iv:
            continue
        idx = [i for i, h in enumerate(historique or [])
               if h.get("tau") is not None and any(a < h["tau"] <= b for a, b in iv)]
        if idx:
            out[p.name] = idx
    return out


def live_summary():
    """Ligne de contrôle pour le journal de saison : moyennes par équipe et par match (jaunes, rouges), part des matchs avec absent."""
    s = _LIVE_STATS
    n = max(1, s["team_matches"])
    return (f"[Discipline v13.5.4] {s['team_matches']} matchs-équipes suivis : {s['yellows'] / n:.2f} jaunes et {s['reds'] / n:.3f} rouges par "
            f"équipe et par match ; {s['bans']} suspensions ; {100 * s['matches_with_absent'] / n:.1f} % des matchs avec au moins un suspendu "
            f"({s['absent_slots'] / n:.3f} absent par match). Effet sur le score conservé : {s['eff_kept']} matchs, écarté (absents "
            f"différents dans l'ordre du calendrier) : {s['eff_dropped']}.")
