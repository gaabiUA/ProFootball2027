"""
11.2.0 -- Historique et records des SÉLECTIONS NATIONALES (onglets Palmarès et
Record de la fiche nation, cf. report_generator.py::_nation_*_page_html).

Contrairement aux clubs (registre `club_records` alimenté saison après saison,
cf. match.py::RecordsClub), aucun registre supplémentaire n'est ajouté à la
sauvegarde : tout est DÉDUIT des contextes de saison déjà conservés
(`history` + contexte courant). Chaque contexte porte déjà, pour la saison
concernée :
  - nation_match_events[nation]  : les matchs réellement joués par la sélection
  - national_competitions        : les tournois de sélections de la saison
  - top_nations                  : le top 10 du classement des sélections
Les onglets fonctionnent donc aussi sur les sauvegardes existantes, sans
migration, et couvrent d'emblée toutes les saisons déjà simulées.
"""

from match import RecordsClub


def _matches_of(context, name, key="nation_match_events"):
    """Matchs de `name` dans ce contexte, dans l'ordre chronologique (match_id
    croissant quand il est connu, ordre de la liste sinon)."""
    matches = (context.get(key) or {}).get(name) or []
    return [m for _, m in sorted(
        enumerate(matches),
        key=lambda t: (t[1].get("match_id") if t[1].get("match_id") is not None else float("inf"), t[0]),
    )]


def season_summary(context, name, key="nation_match_events"):
    """Bilan de `name` sur la saison de ce contexte : matchs, V/N/D, buts
    pour/contre, et rang dans le top 10 du classement (None hors top 10).
    Renvoie None si la sélection n'a disputé aucun match cette saison-là."""
    matches = _matches_of(context, name, key)
    rank = None
    for e in context.get("top_nations") or []:
        if e.get("name") == name:
            rank = e.get("rank")
            break
    if not matches:
        return None if rank is None else {
            "played": 0, "wins": 0, "draws": 0, "losses": 0, "gf": 0, "ga": 0, "rank": rank}
    wins = sum(1 for m in matches if m["score_pour"] > m["score_contre"])
    draws = sum(1 for m in matches if m["score_pour"] == m["score_contre"])
    return {
        "played": len(matches), "wins": wins, "draws": draws, "losses": len(matches) - wins - draws,
        "gf": sum(m["score_pour"] for m in matches), "ga": sum(m["score_contre"] for m in matches),
        "rank": rank,
    }


def all_time_summary(contexts, name, key="nation_match_events"):
    """Bilan cumulé de `name` sur toutes les saisons suivies (même structure
    que season_summary, sans le rang) ; None si aucun match enregistré.

    11.2.1 : `key` permet de l'utiliser aussi pour un club (\"club_match_events\")."""
    total = {"played": 0, "wins": 0, "draws": 0, "losses": 0, "gf": 0, "ga": 0}
    for ctx in contexts or []:
        s = season_summary(ctx, name, key)
        if not s:
            continue
        for k in total:
            total[k] += s[k]
    return total if total["played"] else None


def match_records(contexts, name):
    """Records collectifs de `name` (plus large victoire/défaite, séries de
    victoires / d'invincibilité / de défaites / sans victoire) toutes
    compétitions confondues, sur toutes les saisons suivies.

    Réutilise match.RecordsClub (mêmes règles que l'onglet Record des clubs :
    égalité -> le premier à avoir atteint le record le garde, séries
    poursuivies d'une saison sur l'autre). Renvoie None si aucun match."""
    rec = RecordsClub(name)
    vu = False
    for ctx in contexts or []:
        saison = ctx.get("season_label") or "?"
        for m in _matches_of(ctx, name):
            rec.credit_match(m, saison)
            vu = True
    return rec if vu else None


def _best(rows, key, better, min_played=1):
    """Meilleure valeur de `key` parmi les saisons `rows` ([(label, summary)]),
    avec TOUTES les saisons à égalité ; None si aucune saison éligible."""
    elig = [(lab, s) for lab, s in rows if s["played"] >= min_played]
    if not elig:
        return None
    val = better(s[key] for _, s in elig)
    ex = [(lab, s) for lab, s in elig if s[key] == val]
    return {"value": val, "seasons": [lab for lab, _ in ex], "played": ex[0][1]["played"]}


def season_records(contexts, name):
    """Records de saison de `name` : plus de victoires, meilleure attaque,
    meilleure défense (saisons d'au moins 5 matchs, sinon une saison à 1 match
    sans but encaissé écraserait tout) et meilleur rang au classement des
    sélections (top 10 seulement, seul rang conservé dans les contextes)."""
    rows = []
    best_rank = None
    for ctx in contexts or []:
        label = ctx.get("season_label") or "?"
        s = season_summary(ctx, name)
        if not s:
            continue
        if s["played"]:
            rows.append((label, s))
        r = s.get("rank")
        if r is not None:
            if best_rank is None or r < best_rank["value"]:
                best_rank = {"value": r, "seasons": [label]}
            elif r == best_rank["value"]:
                best_rank["seasons"].append(label)
    return {
        "best_wins": _best(rows, "wins", max),
        "best_attack": _best(rows, "gf", max),
        "best_defense": _best(rows, "ga", min, min_played=5),
        "best_rank": best_rank,
    }


# 11.2.6 : Top 3 des adversaires (favoris / victimes préférées / bêtes noires).
def opponent_rankings(contexts, name, key="nation_match_events", top=3):
    """Classements d'adversaires de `name` sur toutes les saisons suivies,
    toutes compétitions confondues (mêmes matchs que le Bilan) :
      - "favoris"       : les plus AFFRONTÉS (à égalité : plus de victoires, puis ordre alphabétique) ;
      - "victimes"      : les plus VAINCUS (à égalité : meilleur % de victoires, puis meilleure
                          différence de buts) ;
      - "betes_noires"  : ceux qui ont le plus BATTU `name` (à égalité : plus mauvais % de
                          défaites, puis plus mauvaise différence de buts).
    Chaque entrée : {adversaire, played, wins, draws, losses, gf, ga} (point de vue de `name`).
    Un adversaire jamais battu ne figure pas dans « victimes », ni un adversaire
    jamais victorieux dans « bêtes noires ». Renvoie None si aucun match.
    `key` = "club_match_events" pour un club (cf. all_time_summary)."""
    opp = {}
    for ctx in contexts or []:
        for m in _matches_of(ctx, name, key):
            pour, contre, adv = m.get("score_pour"), m.get("score_contre"), m.get("adversaire")
            if pour is None or contre is None or not adv:
                continue
            o = opp.setdefault(adv, {"adversaire": adv, "played": 0, "wins": 0, "draws": 0,
                                     "losses": 0, "gf": 0, "ga": 0})
            o["played"] += 1
            o["gf"] += pour
            o["ga"] += contre
            if pour > contre:
                o["wins"] += 1
            elif pour == contre:
                o["draws"] += 1
            else:
                o["losses"] += 1
    if not opp:
        return None
    rows = list(opp.values())
    favoris = sorted(rows, key=lambda o: (-o["played"], -o["wins"], o["adversaire"]))[:top]
    victimes = sorted((o for o in rows if o["wins"] > 0),
                      key=lambda o: (-o["wins"], -o["wins"] / o["played"], -(o["gf"] - o["ga"]), o["adversaire"]))[:top]
    betes = sorted((o for o in rows if o["losses"] > 0),
                   key=lambda o: (-o["losses"], -o["losses"] / o["played"], o["gf"] - o["ga"], o["adversaire"]))[:top]
    return {"favoris": favoris, "victimes": victimes, "betes_noires": betes}
