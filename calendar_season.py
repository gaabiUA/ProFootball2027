# -*- coding: utf-8 -*-
"""
calendar_season.py -- v13.4.0 : Système de Calendrier.

Attribue une DATE réelle à chaque match de la saison (clubs seniors, clubs U21, sélections A et sélections U21) et
liste les PAUSES du calendrier (trêves internationales, pause hivernale, tournois de sélections).

Principe : le moteur joue les matchs dans l'ordre de ses algorithmes (match_id croissants) sans notion de date. Une fois la
saison simulée, ce module planifie a posteriori chaque match (aucun score ni résultat n'est modifié) :
  - championnats : chaque division est découpée en journées (méthode du cercle : chaque club joue une fois par journée,
    matchs aller dans la 1re moitié, retour dans la 2de), réparties sur les week-ends et les mercredis libres ;
  - coupes nationales : un tour par mercredi libre, finale un samedi de mai ; supercoupe en août ;
  - coupes d'Europe : qualifications l'été, phase de ligue le mardi/mercredi (Ligue des Champions) ou jeudi (Europa /
    Conférence), tours à élimination directe en aller-retour, finales en mai ;
  - sélections : matchs placés UNIQUEMENT pendant les trêves internationales (sept., oct., nov., mars, début juin) et les
    tournois d'été (juin-juillet) -- jamais un jour de championnat ;
  - un même club (ou une même sélection) ne joue jamais deux matchs le même jour (résolution de conflits).

API : build_calendar(year, club_events, nation_events, u21_nation_events) -> dict
      {"year", "dates": {match_id: "AAAA-MM-JJ"}, "breaks": [...], "conflicts": n}
      fmt_date(iso) -> "sam. 15 août 2026"
"""
from datetime import date, timedelta
from collections import defaultdict
import zlib

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


def fmt_date(iso, with_year=True):
    """'2026-08-15' -> 'sam. 15 août 2026'."""
    if not iso:
        return "—"
    d = date.fromisoformat(iso)
    s = f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"
    return f"{s} {d.year}" if with_year else s


def _on_or_after(d, weekday):
    return d + timedelta(days=(weekday - d.weekday()) % 7)


def _h(*parts):
    """Hachage stable (pas de hash() Python, aléatoire d'un lancement à l'autre)."""
    return zlib.crc32("|".join(str(p) for p in parts).encode("utf-8"))


# ---------------------------------------------------------------------------------------------------------------
# Classement des matchs
# ---------------------------------------------------------------------------------------------------------------
_EU_KEYS = (("Ligue Europa Conférence", "uecl"), ("Ligue Europa", "uel"), ("Ligue des Champions", "ucl"))
_KO_RANK = {"Play-off": 0, "Huitième de finale": 1, "Quart de finale": 2, "Demi-finale": 3, "Finale": 4}
_CUP_RANK = {"Soixante-quatrième de finale": 0, "Trente-deuxième de finale": 1, "Seizième de finale": 2,
             "Huitième de finale": 3, "Quart de finale": 4, "Demi-finale": 5}
_U21_KO = {"Tour préliminaire": 0, "Huitièmes de finale": 1, "Quarts de finale": 2, "Demi-finales": 3, "Finale": 4}


def _eu_key(c):
    for label, key in _EU_KEYS:
        if label in c:
            return key
    return None


def _club_kind(comp, tour):
    """-> (kind, subkey). kind : league, playoff, eu_q, eu_lp, eu_ko, usc_semi, usc, cup, lcup, u21league, u21ko, yl, ylko, other."""
    c = (comp or "").strip()
    if c.startswith("Championnat U21"):
        return ("u21ko", c.rsplit(" - ", 1)[1]) if " - " in c else ("u21league", None)
    if c.startswith("Youth League"):
        return ("ylko", c.rsplit(" - ", 1)[1]) if " - " in c else ("yl", None)
    if c == "Championnat":
        return "league", None
    if c.startswith("Barrage de promotion") or c == "Barrage":
        return "playoff", ("final" if c.endswith("Finale") else "leg")
    if "Supercoupe d'Europe" in c:
        return ("usc_semi" if c.startswith("Barrage") else "usc"), None
    ek = _eu_key(c)
    if ek:
        if c.startswith("Barrage"):
            return "eu_q", ek
        return ("eu_lp" if tour == "Phase de ligue" else "eu_ko"), ek
    if c == "Coupe de la Ligue":
        return "lcup", None
    if c in ("Coupe", "Coupe nationale"):
        return "cup", None
    return "other", None


def _nation_kind(comp, tour):
    """-> (kind, key) : friendly, qualif, nl_group, nl_ko, t_group, t_ko."""
    c = (comp or "").strip()
    t = tour or ""
    if "Amical" in c:
        return "friendly", None
    if "Qualifications" in c or t == "Qualifications":
        return "qualif", c
    if c.startswith("UEFA Nations League"):
        return ("nl_ko", c) if c == "UEFA Nations League" and "finale" in t.lower() else ("nl_group", c)
    if "finale" in t.lower() or "place" in t.lower() or "barrage" in t.lower() or "préliminaire" in t.lower():   # v13.5.19
        return "t_ko", c
    return "t_group", c


# ---------------------------------------------------------------------------------------------------------------
# Planificateur
# ---------------------------------------------------------------------------------------------------------------
class _Planner:
    def __init__(self, year):
        self.Y = year
        self.busy = defaultdict(set)   # (domaine, équipe) -> {dates}
        self.dates = {}
        self.conflicts = 0
        self.fixed = {}   # v13.5.17 : {match_id: date} des matchs de club datés par le moteur
        Y = year
        D = date
        # -- trêves internationales : 3 jours (jeu., dim., mar.) -----------------------------------------------
        self.windows = []
        for label, d0 in (("septembre", D(Y, 9, 3)), ("octobre", D(Y, 10, 8)), ("novembre", D(Y, 11, 12)),
                          ("mars", D(Y + 1, 3, 25)), ("juin", D(Y + 1, 6, 4))):
            a = _on_or_after(d0, 3)
            self.windows.append({"label": label, "start": a, "end": a + timedelta(days=5),
                                 "days": [a, a + timedelta(days=3), a + timedelta(days=5)]})
        self.win_slots = [d for w in self.windows for d in w["days"]]
        self.winter = (D(Y, 12, 21), D(Y + 1, 1, 2))
        # -- semaines européennes (lundis) ----------------------------------------------------------------------
        mon = lambda m, d, yr=None: _on_or_after(D(yr or Y, m, d), 0)
        self.q_weeks = [mon(7, 6), mon(7, 13), mon(7, 27), mon(8, 3), mon(8, 10), mon(8, 17), mon(8, 24)]
        self.lp_weeks = [mon(9, 14), mon(9, 28), mon(10, 19), mon(11, 2), mon(11, 23), mon(12, 7)]
        Y1 = Y + 1
        self.ko_weeks = {0: (mon(2, 15, Y1), mon(2, 22, Y1)), 1: (mon(3, 8, Y1), mon(3, 15, Y1)),
                         2: (mon(4, 5, Y1), mon(4, 12, Y1)), 3: (mon(4, 26, Y1), mon(5, 3, Y1))}
        self.final_day = {"ucl": _on_or_after(D(Y1, 5, 30), 5), "uel": _on_or_after(D(Y1, 5, 20), 2),
                          "uecl": _on_or_after(D(Y1, 5, 27), 2)}
        self.usc_semi = _on_or_after(D(Y, 8, 11), 2)
        self.usc_final = self.usc_semi + timedelta(days=7)
        self.league_end = _on_or_after(D(Y1, 5, 16), 5)
        self.cup_final = _on_or_after(D(Y1, 5, 22), 5)
        self.lcup_final = _on_or_after(D(Y1, 3, 1), 6)
        euro_weeks = set(self.q_weeks + self.lp_weeks + [w for p in self.ko_weeks.values() for w in p])
        euro_weeks |= {self.usc_semi - timedelta(days=2), self.usc_final - timedelta(days=2)}
        for d in self.final_day.values():
            euro_weeks.add(d - timedelta(days=d.weekday()))
        self.euro_weeks = euro_weeks
        # -- mercredis libres (ni Europe, ni trêve, ni pause hivernale) ------------------------------------------
        self.free_wed = []
        d = _on_or_after(D(Y, 8, 5), 2)
        while d <= D(Y1, 5, 13):
            if self._is_free_midweek(d):
                self.free_wed.append(d)
            d += timedelta(days=7)
        # -- tournois de sélections / U21 ----------------------------------------------------------------------
        self.summer = D(Y1, 6, 11)

    def _is_free_midweek(self, d):
        monday = d - timedelta(days=d.weekday())
        if monday in self.euro_weeks:
            return False
        if self._in_break(d):
            return False
        return True

    def _in_break(self, d):
        if self.winter[0] <= d <= self.winter[1]:
            return True
        return any(w["start"] - timedelta(days=1) <= d <= w["end"] + timedelta(days=1) for w in self.windows)

    # -- placement avec résolution de conflits ---------------------------------------------------------------
    def _free(self, dom, m, d):
        return d not in self.busy[(dom, m["a"])] and d not in self.busy[(dom, m["b"])]

    def place(self, dom, m, candidates):
        fx = self.fixed.get((dom, m["id"]))   # v13.5.17 : date écrite par le moteur au moment du match (clubs, U21 clubs, sélections)
        if fx is not None:
            return self._take(dom, m, fx)
        for d in candidates:
            if self._free(dom, m, d):
                return self._take(dom, m, d)
        base = candidates[-1] if candidates else date(self.Y, 8, 15)
        for k in range(1, 40):
            for sign in (1, -1):
                d = base + timedelta(days=k * sign)
                if self._free(dom, m, d):
                    self.conflicts += 1
                    return self._take(dom, m, d)
        self.conflicts += 1
        return self._take(dom, m, base)

    def _take(self, dom, m, d):
        self.busy[(dom, m["a"])].add(d)
        self.busy[(dom, m["b"])].add(d)
        self.dates[m["id"]] = d
        return d


# ---------------------------------------------------------------------------------------------------------------
# Journées : méthode du cercle + vagues de dépendance
# ---------------------------------------------------------------------------------------------------------------
def _components(matches):
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for m in matches:
        parent[find(m["a"])] = find(m["b"])
    comps = defaultdict(list)
    for m in matches:
        comps[find(m["a"])].append(m)
    return sorted(comps.values(), key=lambda c: min(x["id"] for x in c))


def _rounds(comp):
    """{match_id: round_index}, nombre de rondes. Chaque équipe joue au plus une fois par ronde."""
    comp = sorted(comp, key=lambda m: m["id"])
    teams = sorted({t for m in comp for t in (m["a"], m["b"])})
    arr = list(teams) + ([None] if len(teams) % 2 else [])
    n = len(arr)
    R = max(n - 1, 1)
    pair_round = {}
    for r in range(R):
        for i in range(n // 2):
            a, b = arr[i], arr[n - 1 - i]
            if a is not None and b is not None:
                pair_round[frozenset((a, b))] = r
        arr = [arr[0]] + [arr[-1]] + arr[1:-1]
    seen = defaultdict(int)
    out = {}
    for m in comp:
        key = frozenset((m["a"], m["b"]))
        k = seen[key]
        seen[key] += 1
        out[m["id"]] = pair_round.get(key, 0) + k * R
    return out, (max(out.values()) + 1 if out else 0)


def _spread(slots, total, i):
    """i-ème des `total` rondes réparti régulièrement sur `slots` (liste de dates, étendue par semaines au besoin)."""
    if total <= 1:
        return slots[0]
    if total <= len(slots):
        return slots[round(i * (len(slots) - 1) / (total - 1))]
    return slots[i] if i < len(slots) else slots[-1] + timedelta(days=7 * (i - len(slots) + 1))


def _waves(matches):
    """Découpe un ensemble de matchs en composantes, puis en vagues (une équipe ne rejoue qu'après sa composante précédente).
    -> [(vague, composante, {id: ronde}, nb_rondes)]"""
    last = {}
    out = []
    for comp in _components(matches):
        rmap, T = _rounds(comp)
        teams = {t for m in comp for t in (m["a"], m["b"])}
        w = 1 + max([last.get(t, 0) for t in teams] or [0])
        for t in teams:
            last[t] = w
        out.append((w, comp, rmap, T))
    return out


def _wave_dates(matches, slots):
    """{match_id: date_prévue} : chaque vague occupe les créneaux qui suivent ceux de la vague précédente. Si les rondes
    cumulées dépassent les créneaux disponibles, elles sont compressées dans les créneaux (jamais en dehors des trêves)."""
    res = {}
    ws = _waves(matches)
    length = defaultdict(int)
    for w, _, _, T in ws:
        length[w] = max(length[w], T)
    start, cum = {}, 0
    for w in sorted(length):
        start[w] = cum
        cum += length[w]
    for w, comp, rmap, T in ws:
        for m in comp:
            i = start[w] + rmap[m["id"]]
            if cum > len(slots):
                i = round(i * (len(slots) - 1) / max(cum - 1, 1))
            res[m["id"]] = slots[min(i, len(slots) - 1)]
    return res


# ---------------------------------------------------------------------------------------------------------------
# Construction du calendrier
# ---------------------------------------------------------------------------------------------------------------
def _collect(events, domain, strip_u21=False):
    seen, out = {}, []
    for team, ms in (events or {}).items():
        for m in ms or []:
            mid = m.get("match_id")
            if mid is None or mid in seen:
                continue
            a, b = team, m.get("adversaire") or ""
            if strip_u21:
                a, b = a.replace(" U21", ""), b.replace(" U21", "")
            seen[mid] = 1
            out.append({"id": mid, "a": a, "b": b, "comp": m.get("competition") or "", "tour": m.get("tour"), "dom": domain})
    out.sort(key=lambda x: x["id"])
    return out


def _day_pair(pl, m, tue_wed=True):
    """Mardi ou mercredi (stable par couple d'équipes : aller et retour le même jour de semaine)."""
    return 0 if _h(*sorted((m["a"], m["b"]))) % 2 == 0 else 1


def build_calendar(year, club_events, nation_events, u21_nation_events=None):
    """Planifie tous les matchs. `year` = année de début de saison (2026 pour 2026/2027)."""
    pl = _Planner(year)
    Y, Y1 = year, year + 1
    for _dom, _evs in (("club", club_events), ("nation", nation_events), ("u21n", u21_nation_events)):   # v13.5.17 : dates posées par le moteur
        for _t, _ms in (_evs or {}).items():
            for _m in _ms or []:
                if _m.get("date") and _m.get("match_id") is not None:
                    _d = date.fromisoformat(_m["date"])
                    pl.fixed[(_dom, _m["match_id"])] = _d
                    if _dom == "club":
                        pl.fixed[("u21c", _m["match_id"])] = _d
    clubs = _collect(club_events, "club")
    nations = _collect(nation_events, "nation")
    u21n = _collect(u21_nation_events, "u21n", strip_u21=True)
    D = date
    delta = timedelta

    by = defaultdict(list)
    for m in clubs:
        kind, sub = _club_kind(m["comp"], m["tour"])
        m["u21c"] = kind in ("u21league", "u21ko", "yl", "ylko")
        if m["u21c"]:
            m["dom"] = "u21c"
        by[(kind, sub)].append(m)

    # ================= CLUBS : événements à date fixe, du plus contraint au moins contraint ======================
    # Supercoupe d'Europe
    for m in by.get(("usc_semi", None), []):
        pl.place("club", m, [pl.usc_semi])
    for m in by.get(("usc", None), []):
        pl.place("club", m, [pl.usc_final])
    # Qualifications européennes : « Tour de barrage N »
    for (kind, ek), ms in sorted(by.items(), key=lambda kv: str(kv[0])):
        if kind != "eu_q":
            continue
        for m in ms:
            try:
                n = int(str(m["tour"]).rsplit(" ", 1)[1])
            except (ValueError, IndexError, AttributeError):
                n = 1
            wk = pl.q_weeks[n - 1] if n - 1 < len(pl.q_weeks) else pl.q_weeks[-1] + delta(days=7 * (n - len(pl.q_weeks)))
            off = (1 + _day_pair(pl, m)) if ek == "ucl" else 3
            pl.place("club", m, [wk + delta(days=off), wk + delta(days=off + (1 if ek == "ucl" else -1))])
    # Phases de ligue européennes (6 rondes) puis tours à élimination directe
    for (kind, ek), ms in sorted(by.items(), key=lambda kv: str(kv[0])):
        if kind == "eu_lp":
            for comp in _components(ms):
                rmap, _ = _rounds(comp)
                for m in comp:
                    r = min(rmap[m["id"]], len(pl.lp_weeks) - 1)
                    off = (1 + _day_pair(pl, m)) if ek == "ucl" else 3
                    pl.place("club", m, [pl.lp_weeks[r] + delta(days=off), pl.lp_weeks[r] + delta(days=off + 1)])
        elif kind == "eu_ko":
            for m in sorted(ms, key=lambda x: x["id"]):
                rank = _KO_RANK.get(m["tour"], 1)
                if rank == 4:
                    pl.place("club", m, [pl.final_day[ek]])
                    continue
                weeks = pl.ko_weeks[min(rank, 3)]
                # aller / retour : le 2e match du même couple dans le même tour part à la semaine suivante
                leg = sum(1 for x in ms if x["id"] < m["id"] and x["tour"] == m["tour"]
                          and frozenset((x["a"], x["b"])) == frozenset((m["a"], m["b"])))
                off = (1 + _day_pair(pl, m)) if ek == "ucl" else 3
                wk = weeks[min(leg, 1)]
                pl.place("club", m, [wk + delta(days=off), wk + delta(days=off + (1 if ek == "ucl" else -1))])
    # Barrages de promotion / maintien : après la dernière journée
    po_leg = [pl.league_end + delta(days=5), pl.league_end + delta(days=8), pl.league_end + delta(days=11)]
    for m in sorted(by.get(("playoff", "leg"), []), key=lambda x: x["id"]):
        leg = sum(1 for x in by[("playoff", "leg")] if x["id"] < m["id"] and x["comp"] == m["comp"]
                  and frozenset((x["a"], x["b"])) == frozenset((m["a"], m["b"])))
        pl.place("club", m, [po_leg[min(leg, 2)]])
    for m in by.get(("playoff", "final"), []):
        pl.place("club", m, [pl.final_day["ucl"]])
    # Coupes nationales / coupe de la Ligue
    cup_targets = [D(Y, 8, 19), D(Y, 9, 23), D(Y, 10, 28), D(Y, 12, 2), D(Y1, 1, 20), D(Y1, 2, 3)]

    def cup_dates(rank, offset_days):
        t = cup_targets[min(rank, len(cup_targets) - 1)] + delta(days=offset_days)
        free = [d for d in pl.free_wed if d >= t][:4] or [pl.free_wed[-1]]
        out = []
        for d in free:
            out += [d, d - delta(days=1)]
        return out

    for kind, offset, final in (("cup", 0, pl.cup_final), ("lcup", 7, pl.lcup_final)):
        for m in sorted(by.get((kind, None), []), key=lambda x: x["id"]):
            tour = m["tour"] or ""
            if tour == "Finale":
                pl.place("club", m, [final])
                continue
            if tour in _CUP_RANK:
                rank = _CUP_RANK[tour]
            else:
                try:
                    rank = int(tour.rsplit(" ", 1)[1]) - 1
                except (ValueError, IndexError):
                    rank = 3
            pl.place("club", m, cup_dates(rank, offset))
    # Supercoupes nationales et matchs non classés : dimanches d'août
    sundays = [_on_or_after(D(Y, 8, 2), 6) + delta(days=7 * i) for i in range(4)]
    for m in by.get(("other", None), []):
        pl.place("club", m, sundays)

    # Championnats : journées réparties sur samedis + mercredis libres
    taken_wed = set()
    for kind in ("cup", "lcup"):
        for m in by.get((kind, None), []):
            d = pl.dates.get(m["id"])
            if d is not None:
                taken_wed.add(d)
    sats, d = [], _on_or_after(D(Y, 8, 8), 5)
    while d <= pl.league_end:
        if not pl._in_break(d):
            sats.append(d)
        d += delta(days=7)
    weds = [w for w in pl.free_wed if w not in taken_wed and w > D(Y, 8, 12) and w < pl.league_end - delta(days=2)]
    slots = sorted(set(sats + weds))
    tues = [w - delta(days=1) for w in weds]
    league = by.get(("league", None), [])
    comps = _components(league)
    biggest = max((_rounds(c)[1] for c in comps), default=0)
    if biggest > len(slots):
        slots = sorted(set(slots + tues))
    if biggest > len(slots):
        slots = sorted(set(slots + [s - delta(days=1) for s in sats]))

    def league_candidates(d, m):
        h = _h(m["a"], m["b"], d.isoformat()) % 20
        if d.weekday() == 5:
            offs = [0, 1, -1] if h < 13 else ([1, 0, -1] if h < 19 else [-1, 0, 1])
        else:
            offs = [0, 1]
        return [d + delta(days=o) for o in offs]

    for comp in comps:
        rmap, T = _rounds(comp)
        for m in comp:
            base = _spread(slots, T, rmap[m["id"]])
            pl.place("club", m, league_candidates(base, m))

    # Équipes U21 de clubs : championnats le dimanche, Youth League le mercredi
    u21_slots = [s + delta(days=1) if s.weekday() == 5 else s + delta(days=1) for s in slots]
    for m_list_key in ("u21league", "yl"):
        for comp in _components(by.get((m_list_key, None), [])):
            rmap, T = _rounds(comp)
            for m in comp:
                if m_list_key == "u21league":
                    d0 = _spread(u21_slots, T, rmap[m["id"]])
                else:
                    r = min(rmap[m["id"]], len(pl.lp_weeks) - 1)
                    d0 = pl.lp_weeks[r] + delta(days=2)
                pl.place("u21c", m, [d0, d0 + delta(days=1), d0 - delta(days=1)])
    u21_ko_dates = [D(Y1, 5, 20), D(Y1, 5, 24), D(Y1, 5, 27), D(Y1, 5, 31), D(Y1, 6, 7)]
    yl_ko_dates = [D(Y1, 2, 11), D(Y1, 3, 4), D(Y1, 4, 8), D(Y1, 4, 22), D(Y1, 4, 26)]
    for (kind, sub), ms in by.items():
        if kind in ("u21ko", "ylko"):
            table = u21_ko_dates if kind == "u21ko" else yl_ko_dates
            for m in ms:
                d0 = table[_U21_KO.get(sub, 1)]
                pl.place("u21c", m, [d0, d0 + delta(days=1), d0 + delta(days=2)])

    # ================= SÉLECTIONS (A et U21) : trêves + tournois d'été =========================================
    def plan_nations(matches, dom, shift):
        shift = delta(days=shift)
        win = [s + shift for s in pl.win_slots]
        by_k = defaultdict(list)
        for m in matches:
            kind, key = _nation_kind(m["comp"], m["tour"])
            by_k[(kind, key)].append(m)
        # tournois : phase de groupes (rondes de 3 jours) puis tours à élimination directe (4 jours)
        tourn = defaultdict(dict)
        for (kind, key), ms in by_k.items():
            if kind in ("t_group", "t_ko"):
                tourn[key][kind] = ms
        for key, parts in tourn.items():
            u21 = key.endswith("U21") or key == "Jeux Olympiques"
            if key == "Jeux Olympiques":
                start = D(Y1, 7, 22)
            elif "Coupe du Monde" in key:
                start = D(Y1, 6, 3) if u21 else D(Y1, 6, 11)
            else:
                start = D(Y1, 6, 4) if u21 else D(Y1, 6, 12)
            group_end = start
            for comp in _components(parts.get("t_group", [])):
                rmap, T = _rounds(comp)
                group_end = max(group_end, start + delta(days=3 * (T - 1)))
                for m in comp:
                    d0 = start + delta(days=3 * rmap[m["id"]])
                    pl.place(dom, m, [d0, d0 + delta(days=1), d0 + delta(days=2)])
            ko = parts.get("t_ko", [])
            order = sorted({m["tour"] for m in ko}, key=lambda t: _KO_ORDER.get(t, 2))
            for m in ko:
                k = order.index(m["tour"])
                d0 = group_end + delta(days=4 * (k + 1))
                pl.place(dom, m, [d0, d0 + delta(days=1), d0 + delta(days=2)])
        # Ligue des Nations : finales début juin
        for (kind, key), ms in by_k.items():
            if kind == "nl_ko":
                order = sorted({m["tour"] for m in ms}, key=lambda t: _KO_ORDER.get(t, 2))
                for m in ms:
                    d0 = D(Y1, 6, 1) + shift + delta(days=3 * order.index(m["tour"]))
                    pl.place(dom, m, [d0, d0 + delta(days=1)])
        # Ligue des Nations (groupes) : trêves d'automne ; qualifications : toutes les trêves
        for (kind, key), ms in by_k.items():
            if kind == "nl_group":
                dd = _wave_dates(ms, win[:9])
            elif kind == "qualif":
                dd = _wave_dates(ms, win)
            else:
                continue
            for m in sorted(ms, key=lambda x: x["id"]):
                d0 = dd[m["id"]]
                idx = win.index(d0) if d0 in win else len(win) - 1
                pl.place(dom, m, [d0] + win[idx + 1:] + win[:idx][::-1])
        # Matchs amicaux : trêves de mars, octobre, novembre, septembre
        friendly = by_k.get(("friendly", None), [])
        order_w = [w for lbl in ("mars", "octobre", "novembre", "septembre", "juin")
                   for w in pl.windows if w["label"] == lbl]
        cands = [s + shift for w in order_w for s in w["days"]]
        for m in friendly:
            pl.place(dom, m, cands)

    plan_nations(nations, "nation", 0)
    plan_nations(u21n, "u21n", 1)

    return _finish(pl, nations, u21n, clubs)


_KO_ORDER = {"Tour préliminaire": 0, "Seizième de finale": 1, "Huitième de finale": 2, "Quart de finale": 3, "Demi-finale": 4,
             "Match pour la 3e place": 5, "Finale": 6}


# v13.5.17 : DATE UNIQUE DES MATCHS DE CLUB. Le moteur (match.py) demande ici la date de chaque match AU MOMENT où il le joue (les blessés
# du soir en dépendent) et l'écrit dans l'événement ("date") ; build_calendar() relit simplement cette date. Les fonctions de cette classe
# ne dépendent donc que de la STRUCTURE de la compétition (ronde, tour, manche), jamais d'un résultat ni d'un autre match.
class Template:
    def __init__(self, year):
        self.pl = pl = _Planner(year)
        Y, Y1, D, delta = year, year + 1, date, timedelta
        self.Y = Y
        self.cup_targets = [D(Y, 8, 19), D(Y, 9, 23), D(Y, 10, 28), D(Y, 12, 2), D(Y1, 1, 20), D(Y1, 2, 3)]
        # un tour de coupe = UNE semaine libre (mercredi : coupe nationale ; mardi : Coupe de la Ligue), jamais la même pour deux tours
        # successifs d'une même coupe : un club ne peut pas jouer deux tours le même jour
        self._cup = {}
        taken_wed = set()
        for off in (0, 7):
            used = set()
            for rank, tgt in enumerate(self.cup_targets):
                t = tgt + delta(days=off)
                free = [w for w in pl.free_wed if w >= t and w not in used]
                w = free[0] if free else None
                if w is None:
                    w = max(used) + delta(days=7) if used else pl.free_wed[-1]
                used.add(w)
                taken_wed.add(w)
                self._cup[(off, rank)] = w if off == 0 else w - delta(days=1)
        sats, d = [], _on_or_after(D(Y, 8, 8), 5)
        while d <= pl.league_end:
            if not pl._in_break(d):
                sats.append(d)
            d += delta(days=7)
        weds = [w for w in pl.free_wed if w not in taken_wed and w > D(Y, 8, 12) and w < pl.league_end - delta(days=2)]
        self.slots = sorted(set(sats + weds))
        # créneaux étendus (championnats de plus de len(slots) rondes) : + les dimanches ; puis, en dernier recours, tous les jours libres
        self.slots_ext = sorted(set(self.slots + [s_ + delta(days=1) for s_ in sats]))
        self._slot_set = set(self.slots_ext)
        self.slots_all = []
        d = _on_or_after(D(Y, 8, 8), 5)
        while d <= pl.league_end:
            if not pl._in_break(d):
                self.slots_all.append(d)
            d += delta(days=1)
        self.sundays = [_on_or_after(D(Y, 8, 2), 6) + delta(days=7 * i) for i in range(4)]
        self.sundays_pre = [x for x in self.sundays if x < self.slots[0]] or self.sundays[:1]   # supercoupes : AVANT la 1re journée
        po = [pl.league_end + delta(days=5), pl.league_end + delta(days=8), pl.league_end + delta(days=11)]
        self.po_leg = po
        self.yl_wed = []
        d = _on_or_after(D(Y, 9, 16), 2)
        while d <= D(Y, 12, 16):
            if not pl._in_break(d):
                self.yl_wed.append(d)
            d += delta(days=7)
        self.u21_reserved = {D(Y1, 2, 11), D(Y1, 3, 4), D(Y1, 4, 8), D(Y1, 4, 22), D(Y1, 4, 26), D(Y1, 5, 20), D(Y1, 5, 24), D(Y1, 5, 27),
                             D(Y1, 5, 31), D(Y1, 6, 7)} | set(self.yl_wed)
        # dates réservées (finales, supercoupes, barrages) : un match de championnat ne s'y joue jamais
        self.reserved = {pl.cup_final, pl.lcup_final, pl.usc_semi, pl.usc_final, *pl.final_day.values(), *po}

    # -- utilitaires -------------------------------------------------------------------------------------------------
    @staticmethod
    def _ds(*names):
        return sorted(names)

    def _league_slots(self, T):
        return self.slots if T <= len(self.slots) else (self.slots_ext if T <= len(self.slots_ext) else self.slots_all)

    def league(self, a, b, g, T, u21=False):
        # garde-fou : jamais après le 10 juin (format de championnat jamais vu ; indice de league_formats.py trop faible)
        return min(self._league(a, b, g, T, u21), date(self.Y + 1, 6, 10))

    def _league(self, a, b, g, T, u21=False):
        """Championnat : ronde globale g (0..) d'un championnat de T rondes ; a, b = noms des clubs."""
        slots = self._league_slots(T)
        d = _spread(slots, T, g) if g < T else _spread(slots, T, T - 1) + timedelta(days=7 * (g - T + 1))   # rondes au-delà de T : semaines suivantes
        a, b = self._ds(a, b)
        if u21:
            for o in (1, 2, 0):
                c = d + timedelta(days=o)
                if c not in self.u21_reserved:
                    return c
            return d + timedelta(days=1)
        if slots is not self.slots:   # créneaux étendus (samedis + dimanches, puis tous les jours) : la date du créneau, sans décalage
            if d in self.reserved:   # finale / supercoupe ce jour-là : le lendemain (ou la veille) hors créneaux
                for o in (1, -1, 2, -2):
                    c = d + timedelta(days=o)
                    if c not in self.reserved and c not in self._slot_set:
                        return c
            return d
        if d.weekday() == 5:
            h = _h(a, b, d.isoformat()) % 20
            offs = [0, 1, -1] if h < 13 else ([1, 0, -1] if h < 19 else [-1, 0, 1])
        else:
            offs = [0, 1]
        for o in offs:
            c = d + timedelta(days=o)
            if c not in self.reserved:
                return c
        return d + timedelta(days=offs[0])

    def cup(self, lcup, tour):
        pl = self.pl
        tour = tour or ""
        if tour == "Finale":
            return pl.lcup_final if lcup else pl.cup_final
        if tour in _CUP_RANK:
            rank = _CUP_RANK[tour]
        else:
            try:
                rank = int(tour.rsplit(" ", 1)[1]) - 1
            except (ValueError, IndexError):
                rank = 3
        return self._cup[(7 if lcup else 0, min(rank, len(self.cup_targets) - 1))]

    def eu_q(self, ek, n, a, b, leg=0):
        # tour de barrage n, manche `leg` : deux semaines par tour (la manche retour la semaine suivante). Un club peut jouer plusieurs
        # compétitions à la fois (les éliminés de la Ligue des Champions descendent en Ligue Europa, puis en Conférence) : une compétition =
        # un jour de la semaine (LDC mardi, Ligue Europa mercredi, Conférence jeudi), donc jamais deux matchs le même jour.
        pl = self.pl
        i = 2 * (max(n, 1) - 1) + min(leg, 1)
        wk = pl.q_weeks[i] if i < len(pl.q_weeks) else pl.q_weeks[-1] + timedelta(days=7 * (i - len(pl.q_weeks) + 1))
        return wk + timedelta(days=({"ucl": 1, "uel": 2}.get(ek, 3)))

    def eu_lp(self, ek, r, a, b):
        pl = self.pl
        a, b = self._ds(a, b)
        off = (1 + (0 if _h(a, b) % 2 == 0 else 1)) if ek == "ucl" else 3
        return pl.lp_weeks[min(r, len(pl.lp_weeks) - 1)] + timedelta(days=off)

    def eu_ko(self, ek, tour, leg, a, b):
        pl = self.pl
        rank = _KO_RANK.get(tour, 1)
        if rank == 4:
            return pl.final_day[ek]
        a, b = self._ds(a, b)
        off = (1 + (0 if _h(a, b) % 2 == 0 else 1)) if ek == "ucl" else 3
        return pl.ko_weeks[min(rank, 3)][min(leg, 1)] + timedelta(days=off)

    def usc(self, semi):
        return self.pl.usc_semi if semi else self.pl.usc_final

    def playoff(self, leg, final=False):
        return self.pl.final_day["ucl"] if final else self.po_leg[min(leg, 2)]

    def other(self, comp=""):
        return self.sundays_pre[_h(comp) % len(self.sundays_pre)]   # supercoupes nationales : un dimanche d'août par compétition

    # -- sélections : trêves internationales + tournois d'été ------------------------------------------------------------
    def nation_slot(self, idx, u21=False):
        """idx-ième créneau d'une sélection hors tournoi : les 15 jours des trêves (sept., oct., nov., mars, juin), puis les mêmes jours une
        puis deux semaines plus tard (une sélection d'une confédération à qualifications multiples joue jusqu'à 22 matchs dans la saison)."""
        # v13.5.18 : créneaux limités avant le 10 juin (le tournoi d'été démarre le 11-12) ; blocs +7 j, +14 j, +21 j, ... si besoin
        cache = self.__dict__.setdefault("_nat_cands", {})
        cands = cache.get(u21)
        if cands is None:
            # v13.5.19 : les tournois U21 démarrent plus tôt (3-4 juin) : leurs qualifications s'arrêtent le 1er juin (créneaux décalés d'un jour)
            lim = date(self.Y + 1, 5, 31) if u21 else date(self.Y + 1, 6, 10)
            cands = []
            for j in range(0, 8):
                cands += [d + timedelta(days=7 * j) for d in self.pl.win_slots if d + timedelta(days=7 * j) <= lim]
            cache[u21] = cands
        d = cands[min(idx, len(cands) - 1)]
        return d + timedelta(days=1 if u21 else 0)

    def nation_tournament_start(self, label):
        Y1 = self.Y + 1
        u21 = label.endswith("U21") or label == "Jeux Olympiques"
        if label == "Jeux Olympiques":
            return date(Y1, 7, 22)
        if "Coupe du Monde" in label:
            return date(Y1, 6, 3) if u21 else date(Y1, 6, 11)
        return date(Y1, 6, 4) if u21 else date(Y1, 6, 12)

    def nation_group(self, label, g, T, a, b):
        start = self.nation_tournament_start(label)
        return start + timedelta(days=3 * g + _h(*self._ds(a, b)) % 3)

    def nation_group_end(self, label, T):
        return self.nation_tournament_start(label) + timedelta(days=3 * max(T - 1, 0))

    def nation_ko(self, label, tour, group_end, a, b):
        k = sorted(_KO_ORDER, key=_KO_ORDER.get).index(tour) if tour in _KO_ORDER else 2
        d0 = group_end + timedelta(days=4 * (k + 1))
        return d0 + timedelta(days=_h(*self._ds(a, b)) % 3)

    def nation_nl_ko(self, tour, u21=False):
        k = _KO_ORDER.get(tour, 2)
        return date(self.Y + 1, 6, 1) + timedelta(days=3 * k + (1 if u21 else 0))

    def yl(self, g, T=6):
        # Youth League, phase de poules : un mercredi par ronde, de la mi-septembre à la mi-décembre (hors trêves)
        return _spread(self.yl_wed, T, g) if g < T else self.yl_wed[-1] + timedelta(days=7 * (g - T + 1))

    def yl_ko(self, sub):
        Y1 = self.Y + 1
        return [date(Y1, 2, 11), date(Y1, 3, 4), date(Y1, 4, 8), date(Y1, 4, 22), date(Y1, 4, 26)][_U21_KO.get(sub, 1)]

    def u21_ko(self, sub):
        Y1 = self.Y + 1
        return [date(Y1, 5, 20), date(Y1, 5, 24), date(Y1, 5, 27), date(Y1, 5, 31), date(Y1, 6, 7)][_U21_KO.get(sub, 1)]


def _finish(pl, nations, u21n, clubs):
    iso = {mid: d.isoformat() for mid, d in pl.dates.items()}
    # Pauses : trêves ayant effectivement des matchs de sélection, pause hivernale, tournois d'été
    nat_ids = {m["id"]: m for m in nations + u21n}
    breaks = []
    for w in pl.windows:
        if w["label"] == "juin":   # la fenêtre de juin est couverte par les « Pause estivale » ci-dessous
            continue
        comps = sorted({_short_comp(nat_ids[i]["comp"]) for i, d in pl.dates.items()
                        if i in nat_ids and w["start"] <= d <= w["end"] + timedelta(days=1)})
        if comps:
            breaks.append({"start": w["start"].isoformat(), "end": (w["end"] + timedelta(days=1)).isoformat(), "kind": "intl",
                           "label": "Trêve internationale d'" + w["label"] if w["label"][0] in "ao" else "Trêve internationale de " + w["label"], "detail": " · ".join(comps)})
    breaks.append({"start": pl.winter[0].isoformat(), "end": pl.winter[1].isoformat(), "kind": "winter",
                   "label": "Pause hivernale", "detail": "Aucun match de championnat ni de coupe"})
    tour_dates = defaultdict(list)
    for i, m in nat_ids.items():
        if pl.dates.get(i) and pl.dates[i] >= date(pl.Y + 1, 6, 1) and "Qualifications" not in m["comp"] and "Amical" not in m["comp"]:
            tour_dates[_short_comp(m["comp"])].append(pl.dates[i])
    for name, ds in sorted(tour_dates.items(), key=lambda kv: min(kv[1])):
        breaks.append({"start": min(ds).isoformat(), "end": max(ds).isoformat(), "kind": "tournoi",
                       "label": f"Pause estivale — {name}", "detail": "Compétition de sélections"})
    breaks.sort(key=lambda b: b["start"])
    return {"year": pl.Y, "dates": iso, "breaks": breaks, "conflicts": pl.conflicts, "n_matches": len(iso)}


def _short_comp(c):
    c = (c or "").replace(" - Qualifications", " (qualifications)")
    return c.split(" - ")[0]


# ---------------------------------------------------------------------------------------------------------------
# Aides pour les pages
# ---------------------------------------------------------------------------------------------------------------
def date_of(cal, match_id):
    return ((cal or {}).get("dates") or {}).get(match_id)


def sort_key(cal, match_id):
    """Clé de tri chronologique (date, match_id) ; sans date, le match passe après les autres dans l'ordre du moteur."""
    d = date_of(cal, match_id)
    return (d or "9999-12-31", match_id if match_id is not None else 0)


def breaks_between(cal, first_iso, last_iso):
    return [b for b in (cal or {}).get("breaks", []) if b["end"] >= first_iso and b["start"] <= last_iso]


def validate(cal, club_events, nation_events, u21_nation_events=None):
    """Diagnostic : [(équipe, date, nb)] des équipes ayant plusieurs matchs le même jour."""
    bad = []
    for ev in (club_events, nation_events, u21_nation_events):
        for team, ms in (ev or {}).items():
            c = defaultdict(int)
            for m in ms or []:
                d = (cal["dates"]).get(m.get("match_id"))
                if d:
                    c[d] += 1
            bad += [(team, d, n) for d, n in c.items() if n > 1]
    return bad
