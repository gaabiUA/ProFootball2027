"""
v13.8.0 : fiche bilan de chaque club pour une saison (idée n°7), stockée dans le contexte de saison sous "club_season_summary".

Pour chaque club : classement et points en championnat, bilan toutes compétitions (V/N/D, buts pour/contre), bilan par lieu
(domicile / extérieur / terrain neutre) et par compétition, meilleur buteur et meilleur passeur, âge moyen, taille et valeur
de l'effectif.

Tout est calculé à partir de données déjà présentes en fin de saison (club_match_events, domestic_leagues, joueurs) :
aucun appel au générateur aléatoire, la simulation n'est donc pas modifiée. Les anciens checkpoints, sans cette clé, restent lisibles.
Remarque : l'effectif (âge moyen, valeur, buteur) est celui de FIN de saison, après mouvements éventuels de joueurs.
"""


def _blank():
    return {"j": 0, "v": 0, "n": 0, "d": 0, "bp": 0, "bc": 0}


def _add(rec, pf, pc):
    rec["j"] += 1
    rec["bp"] += pf
    rec["bc"] += pc
    if pf > pc:
        rec["v"] += 1
    elif pf < pc:
        rec["d"] += 1
    else:
        rec["n"] += 1


def _league_positions(domestic_leagues):
    """{club: {"championnat": libellé, "division": 1|2, "rang": int, "points": int, "promu": bool, "relegue": bool, "champion": bool}}"""
    out = {}
    for key, lg in (domestic_leagues or {}).items():
        if not isinstance(lg, dict):
            continue
        label = lg.get("label") or key
        for division, block in ((1, lg), (2, lg.get("lower_division"))):
            if not isinstance(block, dict):
                continue
            promoted = set(block.get("promoted") or [])
            relegated = set(block.get("relegated") or [])
            champion = block.get("champion")
            for row in block.get("table") or []:
                name = row.get("name")
                if not name:
                    continue
                out[name] = {
                    "championnat": label if division == 1 else f"{label} (D2)",
                    "division": division,
                    "rang": row.get("rank"),
                    "points": row.get("points"),
                    "promu": name in promoted,
                    "relegue": name in relegated,
                    "champion": name == champion,
                }
    return out


def build(club_match_events, domestic_leagues, player_list, season_label=None):
    """Renvoie {nom du club: fiche bilan}."""
    league_pos = _league_positions(domestic_leagues)
    summary = {}

    for club, matches in (club_match_events or {}).items():
        total = _blank()
        by_site = {"domicile": _blank(), "exterieur": _blank(), "neutre": _blank()}
        by_comp = {}
        for m in matches or []:
            pf, pc = m.get("score_pour"), m.get("score_contre")
            if pf is None or pc is None:
                continue
            _add(total, pf, pc)
            _add(by_site.setdefault(m.get("terrain") or "neutre", _blank()), pf, pc)
            _add(by_comp.setdefault(m.get("competition") or "?", _blank()), pf, pc)
        fiche = {"saison": season_label, "total": total, "lieu": by_site, "competitions": by_comp}
        fiche.update(league_pos.get(club, {}))
        champ = by_comp.get("Championnat")
        if champ:
            # points réellement gagnés sur les matchs de championnat (3 par victoire, 1 par nul) ; peut différer de "points"
            # (points du tableau) quand le format du championnat modifie le décompte (ex. phases finales de la Superliga roumaine)
            fiche["points_matchs_championnat"] = champ["v"] * 3 + champ["n"]
        summary[club] = fiche

    # Effectif de fin de saison : âge moyen, valeur, meilleur buteur / passeur (buts et passes de la saison en cours)
    squads = {}
    for p in player_list or []:
        club = getattr(p, "club", None)
        if isinstance(club, str) and club:
            squads.setdefault(club, []).append(p)
    for club, squad in squads.items():
        fiche = summary.setdefault(club, {"saison": season_label, "total": _blank(), "lieu": {}, "competitions": {}})
        ages = [p.age for p in squad if isinstance(getattr(p, "age", None), (int, float))]
        fiche["effectif"] = len(squad)
        fiche["age_moyen"] = round(sum(ages) / len(ages), 1) if ages else None
        fiche["valeur_effectif"] = round(sum(float(getattr(p, "valeur", 0) or 0) for p in squad), 2)
        scorers = [p for p in squad if (getattr(p, "sbut", 0) or 0) > 0]
        if scorers:
            b = max(scorers, key=lambda p: (p.sbut, getattr(p, "pval", 0) or 0))
            fiche["meilleur_buteur"] = {"name": b.name, "uid": getattr(b, "uid", None), "buts": b.sbut}
        passers = [p for p in squad if (getattr(p, "sdpas", 0) or 0) > 0]
        if passers:
            a = max(passers, key=lambda p: (p.sdpas, getattr(p, "pval", 0) or 0))
            fiche["meilleur_passeur"] = {"name": a.name, "uid": getattr(a, "uid", None), "passes": a.sdpas}
    return summary
