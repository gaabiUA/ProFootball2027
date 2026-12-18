"""
v13.8.0 : historique des MANDATS des entraîneurs et sélectionneurs (idée n°12).

Chaque Coach reçoit `tenure_history` : une liste de mandats, du plus ancien au plus récent. Un mandat = saisons consécutives
d'un même coach sur la même équipe (club ou sélection). Champs d'un mandat :
  equipe, type ("club" | "selection"), debut / derniere_saison (libellés "2026/2027"), saisons (nombre), fin (None tant que le
  mandat est en cours, sinon libellé de la dernière saison dirigée), bilan {j, v, n, d, bp, bc} (matchs de l'équipe sur la période
  du mandat, toutes compétitions ; None si l'équipe n'a pas de journal de matchs), classements [(saison, place en championnat)], titres [..],
  depart {"genre": "limogeage" | "changement_poste" | "sans_poste", "raison": texte, "vers": équipe suivante ou None}.

Différence avec coach_history.py (qui REDÉDUIT les mandats d'une équipe à l'affichage, sans raison de départ ni bilan) : ici
le mandat est enregistré saison après saison, avec sa raison de départ (limogeage : motif exact du moteur).

Aucun appel au générateur aléatoire. Une sauvegarde sans `tenure_history` est complétée au premier appel d'après `season_history`
(mandats reconstitués sans bilan V/N/D pour les saisons antérieures).
"""


def _blank():
    return {"j": 0, "v": 0, "n": 0, "d": 0, "bp": 0, "bc": 0}


def _record(bilan, matches):
    for m in matches or []:
        pf, pc = m.get("score_pour"), m.get("score_contre")
        if pf is None or pc is None:
            continue
        bilan["j"] += 1
        bilan["bp"] += pf
        bilan["bc"] += pc
        if pf > pc:
            bilan["v"] += 1
        elif pf < pc:
            bilan["d"] += 1
        else:
            bilan["n"] += 1


def _season_entry(coach, season_label):
    for h in reversed(getattr(coach, "season_history", None) or []):
        if h.get("saison") == season_label:
            return h
    return None


def _open_tenure(coach_tenures):
    return coach_tenures[-1] if coach_tenures and coach_tenures[-1].get("fin") is None else None


def _new_tenure(entry, bilan=None):
    t = {
        "equipe": entry.get("equipe"), "type": entry.get("type") or "club",
        "debut": entry.get("saison"), "derniere_saison": entry.get("saison"), "saisons": 1, "fin": None,
        "bilan": bilan,   # None = bilan non suivi (équipe absente des journaux de matchs : petite équipe, U21...)
        "classements": [], "titres": list(entry.get("titres") or []), "depart": None,
    }
    if entry.get("classement") is not None:
        t["classements"].append((entry.get("saison"), entry.get("classement")))
    return t


def _extend(t, entry):
    t["derniere_saison"] = entry.get("saison")
    t["saisons"] += 1
    t["titres"].extend(entry.get("titres") or [])
    if entry.get("classement") is not None:
        t["classements"].append((entry.get("saison"), entry.get("classement")))


def _close(t, genre, raison, vers=None):
    t["fin"] = t["derniere_saison"]
    t["depart"] = {"genre": genre, "raison": raison, "vers": vers}


def _backfill(coach, before_label):
    """Reconstitue les mandats d'un coach d'après ses lignes de saison antérieures à `before_label` (sans bilan)."""
    tenures = []
    for entry in getattr(coach, "season_history", None) or []:
        if entry.get("saison") == before_label:
            continue
        cur = tenures[-1] if tenures else None
        if cur and cur["fin"] is None and (cur["equipe"], cur["type"]) == (entry.get("equipe"), entry.get("type") or "club"):
            _extend(cur, entry)
        else:
            if cur and cur["fin"] is None:
                _close(cur, "changement_poste", "Changement de poste", entry.get("equipe"))
            t = _new_tenure(entry, bilan=None)
            tenures.append(t)
    return tenures


def update(coach_list, season_label, club_match_events, nation_match_events, sackings):
    """À appeler UNE fois par saison, en fin de saison (après record_season_history et les limogeages).
    Renvoie le nombre de mandats clos pendant cet appel."""
    sacked = {}
    for s in sackings or []:
        sacked[(s.get("name"), s.get("team"))] = s.get("reason") or "Limogé"
    closed = 0
    for c in coach_list or []:
        tenures = c.__dict__.get("tenure_history")
        if tenures is None:
            tenures = c.__dict__["tenure_history"] = _backfill(c, season_label)
        # Déjà traité pour cette saison (appel rejoué) : on ne double pas les bilans.
        if tenures and tenures[-1].get("derniere_saison") == season_label and tenures[-1].get("_counted") == season_label:
            continue
        entry = _season_entry(c, season_label)
        cur = _open_tenure(tenures)
        if entry:
            team, kind = entry.get("equipe"), entry.get("type") or "club"
            if cur and (cur["equipe"], cur["type"]) == (team, kind):
                _extend(cur, entry)
            else:
                if cur:
                    _close(cur, "changement_poste", "Changement de poste", team)
                    closed += 1
                cur = _new_tenure(entry)
                tenures.append(cur)
            source = nation_match_events if kind == "selection" else club_match_events
            matches = (source or {}).get(team)
            if matches:
                if cur["bilan"] is None:
                    cur["bilan"] = _blank()
                _record(cur["bilan"], matches)
            cur["_counted"] = season_label
            if (c.name, team) in sacked:
                _close(cur, "limogeage", sacked[(c.name, team)])
                closed += 1
        elif cur:
            reason = sacked.get((c.name, cur["equipe"]))
            if reason:
                _close(cur, "limogeage", reason)
            else:
                _close(cur, "sans_poste", "Sans poste")
            closed += 1
    return closed
