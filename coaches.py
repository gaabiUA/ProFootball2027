# -*- coding: utf-8 -*-
"""
coaches.py — Tout ce qui concerne les ENTRAÎNEURS (ProFootball2027 6.0, 10.9.0 : limogeages sur résultats + filière B -> A).

Ce module centralise :
  1. la migration douce des objets `Coach` chargés depuis un ancien
     checkpoint (nouveaux attributs ajoutés à la volée, cf. ensure_coach) ;
  2. le palmarès détaillé d'un coach (trophy_history : une entrée par titre,
     avec saison / compétition / équipe) ;
  3. le score composite de saison d'un coach (`coach_score`), calqué sur le
     score du Ballon d'Or (players.py::_bo_score) : blocs additifs, sans
     plafond global ;
  4. le trophée "Coach of the Year" (mondial) et le "Coach de la saison"
     de chaque championnat ;
  5. les sélectionneurs nationaux (même pool que les coachs de club) ;
  6. la collecte des mouvements d'entraîneurs de l'intersaison ;
  7. (10.9.0) limogeages sur résultats, promotion des coachs de B en A, copie
     du style/tactique de A à l'embauche d'un coach de B.

Aucun état n'est stocké durablement ici : `set_season_context()` est appelé
une fois par saison par run_simulation.py, et les registres de rangs sont
vidés à chaque nouvelle saison.
"""

from random import randint, random, shuffle


# ---------------------------------------------------------------------------
# Contexte de saison (évite de faire descendre `date`/`clist` à travers les
# ~54 appels par pays de domestic_engine.py)
# ---------------------------------------------------------------------------

_CTX = {"season": "", "clist": None}

# Journal des titres de la saison en cours (club ET sélection), rempli par
# credit_trophy() même quand aucun coach n'est trouvé en poste. Sert à dater
# le palmarès des JOUEURS (cf. player_history.record_titles) avec le même
# libellé de compétition que celui des coachs. Vidé à chaque saison.
TITLE_LOG = []


def set_season_context(season_label, clist=None):
    """Déclare la saison en cours (ex : \"2027/2028\") et la liste vivante des
    coachs. Réinitialise les registres de classement de la saison passée."""
    _CTX["season"] = season_label
    if clist is not None:
        _CTX["clist"] = clist
    TITLE_LOG.clear()
    _FINAL_RANKS.clear()
    _EXPECTED_RANKS.clear()
    _DIVISION_OF_CLUB.clear()
    _FINAL_POINTS.clear()
    _DIVISION_SIZE.clear()
    LEAGUE_COACHES.clear()
    _START_LEVELS.clear()
    _START_NATION_LEVELS.clear()


def current_season():
    return _CTX.get("season") or ""


def current_clist():
    return _CTX.get("clist") or []


def refresh_clist(clist):
    """Met à jour la liste vivante des coachs SANS toucher aux registres de la
    saison (LEAGUE_COACHES, rangs de classement...). À utiliser après
    coach_saison() (le mercato réordonne/complète la liste), une fois que le
    rapport de la saison qui vient de s'achever n'a pas encore été généré :
    set_season_context() viderait ces registres et ferait disparaître le
    Coach de la saison de chaque championnat des pages HTML."""
    _CTX["clist"] = clist


# ---------------------------------------------------------------------------
# 1. Migration / normalisation des objets Coach
# ---------------------------------------------------------------------------

# Nouveaux compteurs de titres, par "kind". Les 7 premiers existaient déjà
# sur la classe Coach ; les autres sont ajoutés par cette mise à jour.
CLUB_TROPHY_KINDS = ("ucl", "uel", "uecl", "sup_cupn", "champ", "cupn", "usc", "lcup")
NATION_TROPHY_KINDS = ("wc", "euro", "copa_america", "can", "coupe_asie",
                       "coupe_oceanie", "nation_league")
ALL_TROPHY_KINDS = CLUB_TROPHY_KINDS + NATION_TROPHY_KINDS

TROPHY_LABELS = {
    "ucl": "Ligue des Champions", "uel": "Ligue Europa",
    "uecl": "Ligue Europa Conférence", "sup_cupn": "Supercoupe d'Europe",
    "champ": "Championnat national", "cupn": "Coupe nationale",
    "usc": "Supercoupe nationale", "lcup": "Coupe de la Ligue",
    "wc": "Coupe du Monde", "euro": "Euro", "copa_america": "Copa América",
    "can": "Coupe d'Afrique des Nations", "coupe_asie": "Coupe d'Asie des Nations",
    "coupe_oceanie": "Coupe d'Océanie", "nation_league": "Ligue des Nations",
}

_COACH_DEFAULTS = {
    "lcup": 0,
    "wc": 0, "euro": 0, "copa_america": 0, "can": 0,
    "coupe_asie": 0, "coupe_oceanie": 0, "nation_league": 0,
    "csors": 0,          # nombre de "Coach de la saison" (championnats)
    "btrain": 0,         # nombre de "Coach of the Year" mondiaux
    "team_type": "club",  # "club" ou "selection"
}


def ensure_coach(c):
    """Ajoute à un objet Coach les attributs introduits par la 6.0 s'ils
    manquent (checkpoint enregistré avant cette mise à jour). Idempotent."""
    for attr, default in _COACH_DEFAULTS.items():
        if not hasattr(c, attr):
            setattr(c, attr, default)
    if not hasattr(c, "style"):
        # Checkpoint antérieur aux styles de coaching (9.2) : tirage pondéré
        # (import local : match.py ne doit pas dépendre de coaches au chargement).
        from match import style_for_existing_coach
        c.style = style_for_existing_coach(getattr(c, "name", None))
    if not hasattr(c, "tactic"):
        # Checkpoint antérieur aux tactiques de coaching (9.4) : tirage
        # pondéré DANS LE POOL du style ci-dessus (cf. tactic_for_existing_coach).
        from match import tactic_for_existing_coach
        c.tactic = tactic_for_existing_coach(getattr(c, "name", None), getattr(c, "style", None))
    if not hasattr(c, "trophy_history"):
        # Reconstruction "best effort" du palmarès détaillé à partir des
        # anciens compteurs : la saison et l'équipe exactes sont inconnues,
        # on les marque explicitement plutôt que d'inventer une donnée.
        history = []
        for kind in ("ucl", "uel", "uecl", "sup_cupn", "champ", "cupn", "usc"):
            for _ in range(int(getattr(c, kind, 0) or 0)):
                history.append({"saison": "—", "kind": kind,
                                "competition": TROPHY_LABELS[kind],
                                "equipe": None, "major": False})
        c.trophy_history = history
    if not hasattr(c, "award_history"):
        c.award_history = []
    if not hasattr(c, "season_history"):
        c.season_history = []
    if not hasattr(c, "pc") or not c.pc:
        c.pc = [getattr(c, "club", "Libre")]
    return c


def ensure_all(clist):
    for c in clist or []:
        ensure_coach(c)
    return clist


def is_selection_coach(c):
    return getattr(c, "team_type", "club") == "selection"


# ---------------------------------------------------------------------------
# 2. Palmarès : crédit d'un titre au coach EN POSTE
# ---------------------------------------------------------------------------

def credit_trophy(clist, team_name, kind, label=None, major=False, season=None):
    """Crédite d'un titre le coach actuellement en poste dans `team_name`
    (club OU sélection). Incrémente le compteur `kind` ET ajoute une entrée
    datée dans `trophy_history` (saison, compétition, équipe), ce qui permet
    d'afficher un vrai palmarès sur la fiche entraîneur et de savoir ce qu'un
    coach a gagné CETTE saison (utilisé par le score composite)."""
    if not team_name:
        return None
    TITLE_LOG.append({
        "saison": season or current_season(), "kind": kind,
        "competition": label or TROPHY_LABELS.get(kind, kind), "equipe": team_name,
    })
    for coach in clist or []:
        if getattr(coach, "club", None) == team_name:
            ensure_coach(coach)
            setattr(coach, kind, getattr(coach, kind, 0) + 1)
            coach.trophy_history.append({
                "saison": season or current_season(),
                "kind": kind,
                "competition": label or TROPHY_LABELS.get(kind, kind),
                "equipe": team_name,
                "major": bool(major),
            })
            return coach
    return None


def trophies_this_season(c, season=None):
    """Entrées de `trophy_history` correspondant à la saison en cours."""
    season = season or current_season()
    ensure_coach(c)
    return [t for t in c.trophy_history if t.get("saison") == season]


def total_trophies(c):
    ensure_coach(c)
    return sum(int(getattr(c, k, 0) or 0) for k in ALL_TROPHY_KINDS)


# ---------------------------------------------------------------------------
# 3. Score composite de saison
# ---------------------------------------------------------------------------

# Poids de la note (compétence) du coach : 40 pts maximum, comme le bloc
# "performance individuelle" du Ballon d'Or.
_NOTE_WEIGHT = 0.4

# Points par titre remporté CETTE saison (cumulables : un triplé cumule les
# trois lignes, aucun plafond).
_TROPHY_POINTS = {
    "ucl": 30, "uel": 15, "uecl": 8, "sup_cupn": 5,
    "champ": 12, "cupn": 5, "lcup": 3, "usc": 3,
    "wc": 30, "euro": 20, "copa_america": 20, "can": 12,
    "coupe_asie": 12, "coupe_oceanie": 6, "nation_league": 6,
}
# Bonus si le championnat remporté est un des 5 grands (PL, Liga, Serie A,
# Ligue 1, Bundesliga).
_MAJOR_LEAGUE_BONUS = 3
_MAJOR_LEAGUE_PREFIXES = ("pl", "liga", "sa", "l1", "bl")

# Parcours européen sans titre (le vainqueur est déjà couvert ci-dessus).
_UCL_FINALIST = 20
_UCL_SEMIFINALIST = 10
_UEL_FINALIST = 6

# Sur/sous-performance : écart entre la place finale en championnat et la
# place ATTENDUE du club (rang de son niveau atq+défense au coup d'envoi).
# C'est le bloc qui permet à un coach d'un club moyen de battre celui d'un
# ogre qui a fait ce qu'on attendait de lui.
_OVERPERFORM_BONUS = 6
_UNDERPERFORM_MALUS = 4

# Coach sans équipe à l'heure du vote (viré ou démissionnaire).
_FREE_AGENT_MALUS = 15

# Points de départ d'une sélection : une sélection ne joue que quelques
# matchs par saison, on ne lui applique donc ni bloc championnat ni bloc
# sur-performance — uniquement note + titres internationaux.

_FINAL_RANKS = {}        # nom de club -> place finale dans sa division
_EXPECTED_RANKS = {}     # nom de club -> place attendue (par niveau)
_DIVISION_OF_CLUB = {}   # nom de club -> clé de division (ex : "pl")
_FINAL_POINTS = {}       # nom de club -> points finaux dans sa division
_DIVISION_SIZE = {}      # libellé de division -> nombre d'équipes

# Coach de la saison de chaque championnat, pour la saison en cours :
# plusieurs clés pointent vers le même enregistrement (nom de la division
# seul ET "Division (Pays)"), pour que le rapport le retrouve quelle que
# soit la forme de libellé dont il dispose (cf. build_domestic_leagues_context).
LEAGUE_COACHES = {}


def register_division_ranks(division_key, new_clubs, final_table):
    """Mémorise, pour une division, la place attendue de chaque club (rang de
    son niveau atq+défense AVANT la saison) et sa place finale réelle.
    Appelé par domestic_engine.process_league_table."""
    expected = sorted(new_clubs, key=lambda c: -(c.atq + c.defense))
    for i, club in enumerate(expected):
        _EXPECTED_RANKS[club.nom] = i + 1
        _DIVISION_OF_CLUB[club.nom] = division_key
    for i, club in enumerate(final_table):
        _FINAL_RANKS[club.nom] = i + 1
        _DIVISION_OF_CLUB[club.nom] = division_key
        _FINAL_POINTS[club.nom] = getattr(club, "point", None)
    _DIVISION_SIZE[division_key] = len(final_table)


def _performance_score(team_name):
    expected = _EXPECTED_RANKS.get(team_name)
    final = _FINAL_RANKS.get(team_name)
    if expected is None or final is None:
        return 0.0
    delta = expected - final          # > 0 = mieux que prévu
    if delta > 0:
        return delta * _OVERPERFORM_BONUS
    return delta * _UNDERPERFORM_MALUS  # delta négatif -> malus


def _europe_score(team_name, result):
    """Parcours européen sans titre, lu sur l'objet EuropeResult (mêmes
    champs nommés que players.py::_bo_club_score)."""
    score = 0
    ucl = getattr(result, "ucl_winner", None)
    if ucl:
        if team_name == ucl[1].nom:
            score += _UCL_FINALIST
        elif len(ucl) > 3 and team_name in (ucl[2].nom, ucl[3].nom):
            score += _UCL_SEMIFINALIST
    uel = getattr(result, "uel_winner", None)
    if uel and len(uel) > 1 and team_name == uel[1].nom:
        score += _UEL_FINALIST
    return score


def coach_score(c, result=None, scope="world", season=None):
    """Score composite de la saison d'un entraîneur.

    scope="world"  : tous les blocs (club + Europe + international).
    scope="league" : blocs domestiques seulement (utilisé pour désigner le
                     Coach de la saison d'un championnat, sinon le vainqueur
                     de la Ligue des Champions raflerait mécaniquement tous
                     les championnats).
    """
    ensure_coach(c)
    score = (c.note or 0) * _NOTE_WEIGHT

    domestic_only = {"champ", "cupn", "lcup", "usc"}
    for t in trophies_this_season(c, season):
        kind = t.get("kind")
        if scope == "league" and kind not in domestic_only:
            continue
        score += _TROPHY_POINTS.get(kind, 0)
        if kind == "champ" and t.get("major"):
            score += _MAJOR_LEAGUE_BONUS

    if scope == "world" and result is not None and not is_selection_coach(c):
        score += _europe_score(c.club, result)

    if not is_selection_coach(c):
        score += _performance_score(c.club)

    if getattr(c, "club", "Libre") in ("Libre", None, ""):
        score -= _FREE_AGENT_MALUS
    return score


# ---------------------------------------------------------------------------
# 3 bis. Historique détaillé saison par saison d'un coach
# ---------------------------------------------------------------------------

_EUROPE_COMPETITIONS = (
    ("ucl_winner", "Ligue des Champions"),
    ("uel_winner", "Ligue Europa"),
    ("uecl_winner", "Ligue Europa Conférence"),
)

# Libellé d'affichage des compétitions de sélections dont le nom interne
# diffère (cf. run_simulation.py::_INTL_KIND_BY_LABEL).
_INTL_DISPLAY_NAMES = {"UEFA Nations League": "Ligue des Nations"}

# Tours à élimination directe, du plus tardif au plus précoce : la place d'une
# équipe est le PREMIER de ces tours où elle figure comme perdante.
_KNOCKOUT_STAGES = (
    ("demi", "Demi-finaliste"),
    ("quarts", "Quarts de finale"),
    ("huitiemes", "Huitièmes de finale"),
    ("seizieme", "Seizièmes de finale"),
    ("playoffs", "Play-offs"),
)

# Registre des championnats (clé, nom, pays, mis_en_avant), posé par
# run_simulation.py (set_league_registry) : il donne le libellé de chaque
# championnat et permet de retrouver leurs tables finales dans `result`.
_LEAGUE_REGISTRY = []


def set_league_registry(registry):
    _LEAGUE_REGISTRY[:] = list(registry or [])


def _stage_label(stage, competition):
    """\"Quarts de finale\" + \"Copa América\" -> \"Quarts de finale de Copa
    América\" (élision : \"d'Euro\")."""
    competition = _INTL_DISPLAY_NAMES.get(competition, competition)
    particle = "d'" if competition[:1].lower() in "aeiouéèêh" else "de "
    return f"{stage} {particle}{competition}"


def _competition_stage(detail, team_name):
    """Parcours d'une équipe (club OU sélection) dans une compétition, lu sur son
    dict de détail (mêmes clés que celles du rapport : finale, demi, quarts,
    huitiemes, seizieme, playoffs, groups, league_phase). None si l'équipe n'y
    figure pas (ex : éliminée avant la phase de ligue, pas qualifiée)."""
    if not detail:
        return None
    finale = detail.get("finale") or {}
    if team_name in (finale.get("champion"), detail.get("champion")):
        return "Vainqueur"
    if team_name in (finale.get("finaliste"), detail.get("finaliste")):
        return "Finaliste"
    for key, label in _KNOCKOUT_STAGES:
        for event in detail.get(key) or []:
            if event.get("loser") == team_name:
                return label
    for group in detail.get("groups") or []:
        if any(r.get("name") == team_name for r in group.get("table") or []):
            return "Poule"
    if any(r.get("name") == team_name for r in detail.get("league_phase") or []):
        return "Phase de ligue"
    return None


def _europe_labels(team_name, result):
    """Parcours d'un club dans les trois coupes d'Europe de la saison."""
    out = []
    if result is None:
        return out
    for attr, label in _EUROPE_COMPETITIONS:
        tup = getattr(result, attr, None)
        detail = tup[4] if tup and len(tup) > 4 else None
        stage = _competition_stage(detail, team_name)
        if stage is None and tup:
            # Filet de sécurité (détail absent) : vainqueur / finaliste / demis.
            names = [getattr(x, "nom", None) for x in tup[:4]]
            if team_name in names[:1]:
                stage = "Vainqueur"
            elif team_name in names[1:2]:
                stage = "Finaliste"
            elif team_name in names[2:4]:
                stage = "Demi-finaliste"
        if stage:
            out.append(_stage_label(stage, label))
    return out


def _international_labels(team_name, international_comps):
    """Parcours d'une sélection dans les compétitions internationales jouées
    cette saison (Coupe du Monde, Euro, Copa América, CAN, Ligue des Nations...)."""
    out = []
    for comp in international_comps or []:
        stage = _competition_stage(comp, team_name)
        if stage:
            out.append(_stage_label(stage, comp.get("label") or "compétition"))
    return out


def _league_finishes(result):
    """{nom de club: (division, classement, nb d'équipes, points)} pour TOUTES les
    divisions de TOUS les championnats, lues sur les tables finales de `result`
    (club_<clé>, club_<clé>2, club_<clé>3). Le registre par division de
    register_division_ranks() ne couvre, lui, que les championnats passant par
    domestic_engine.process_league_table."""
    finishes = {}
    if result is None:
        return finishes
    for key, league_name, country, _featured in _LEAGUE_REGISTRY:
        for level, suffix in ((1, ""), (2, "2"), (3, "3")):
            table = getattr(result, f"club_{key}{suffix}", None)
            if not table:
                continue
            for i, club in enumerate(table):
                nom = getattr(club, "nom", None)
                if not nom or nom in finishes:
                    continue
                known = _DIVISION_OF_CLUB.get(nom)
                if known:
                    division = f"{known} ({country})"
                elif level == 1:
                    division = f"{league_name} ({country})"
                else:
                    division = f"{league_name} ({country}) — Division {level}"
                finishes[nom] = (division, i + 1, len(table), getattr(club, "point", None))
    return finishes


def record_season_history(clist, result=None, international_comps=None):
    """Ajoute à chaque coach UNE ligne de `season_history` pour la saison qui
    vient de se terminer : équipe dirigée, classement/points en championnat,
    parcours européen, titres, distinctions et niveau. À appeler dans
    coach_saison(), APRÈS le Coach of the Year (pour l'inclure) et AVANT les
    départs/embauches de l'intersaison (l'équipe est donc encore celle de la
    saison écoulée). Idempotent (une seule ligne par saison et par coach).
    Un coach sans équipe n'a de ligne \"Libre\" que s'il a déjà un passé : un
    joueur tout juste reconverti n'a pas été coach cette saison-là."""
    season = current_season()
    finishes = _league_finishes(result)
    for c in clist or []:
        ensure_coach(c)
        history = c.season_history
        if any(h.get("saison") == season for h in history):
            continue
        team = getattr(c, "club", None) or "Libre"
        if team == "Libre" and not history:
            continue
        is_sel = is_selection_coach(c) and team != "Libre"
        entry = {
            "saison": season, "equipe": team,
            "type": "selection" if is_sel else "club",
            "note": c.note,
            "division": None, "classement": None, "nb_equipes": None,
            "points": None, "europe": [],
            "titres": [t.get("competition", "") for t in trophies_this_season(c, season)],
            "distinctions": [a.get("label", "") for a in c.award_history if a.get("saison") == season],
        }
        if team != "Libre" and not is_sel:
            finish = finishes.get(team)
            if finish:
                entry["division"], entry["classement"], entry["nb_equipes"], entry["points"] = finish
            entry["europe"] = _europe_labels(team, result)
        elif is_sel:
            entry["europe"] = _international_labels(team, international_comps)
        history.append(entry)


# ---------------------------------------------------------------------------
# 4. Trophées : Coach of the Year (mondial) + Coach de la saison (championnat)
# ---------------------------------------------------------------------------

def _coach_award_entry(c, rank, score):
    return {
        "rank": rank, "name": c.name, "post": "Entraîneur",
        "nat": c.nat.gent, "club": c.club, "note": c.note,
        "coach_points": round(score, 1),
    }


def _coach_award_payload(c, score, shortlist, season):
    ensure_coach(c)
    titles = [t["competition"] for t in trophies_this_season(c, season)]
    return {
        "name": c.name, "post": "Entraîneur", "nat": c.nat.gent, "club": c.club,
        "note": round(score, 1),
        "score_label": "Points Coach of the Year", "score_suffix": "pts",
        "shortlist": shortlist,
        "is_coach": True,
        "custom_stats": [
            ("Niveau de l'entraîneur", f"{c.note} / 100"),
            ("Âge", c.age),
            ("Équipe", c.club),
            ("Titres cette saison", len(titles)),
            ("Titres en carrière (en poste)", total_trophies(c)),
            ("Entraîneur de l'année (carrière)", c.btrain),
            ("Coach de la saison d'un championnat (carrière)", c.csors),
        ],
        "trophies_this_season": titles,
    }


def coach_of_the_year(clist, result, date, top_n=10):
    """Élit l'entraîneur de l'année (score composite) et renvoie le dict
    d'award attendu par le rapport HTML, shortlist top 10 incluse."""
    season = current_season()
    # v12.6.1 : les sélectionneurs des sélections U21 ne concourent pas au Coach of the Year (trophée du football senior)
    candidates = [c for c in clist or [] if getattr(c, "club", "Libre") not in ("Libre", None, "")
                  and not is_u21_selection_team(getattr(c, "club", None))]
    if not candidates:
        return None
    scored = []
    for c in candidates:
        scored.append((coach_score(c, result, scope="world", season=season), c))
    scored.sort(key=lambda x: -x[0])
    top = scored[:top_n]

    winner_score, winner = top[0]
    ensure_coach(winner)
    winner.btrain += 1
    winner.award_history.append({
        "saison": season, "label": "Coach of the Year",
        "equipe": winner.club, "points": round(winner_score, 1),
    })
    print(f"Vainqueur du Coach of the Year {date} : {winner.name}, "
          f"l'entraîneur {winner.nat.gent} de {winner.club} — "
          f"{round(winner_score, 1)} pts ({winner.note} / 100)")
    for i, (sc, c) in enumerate(top[1:], start=2):
        print(f"{i} - {c.name}, l'entraîneur {c.nat.gent} de {c.club} — {round(sc, 1)} pts")

    shortlist = [_coach_award_entry(c, i + 1, sc) for i, (sc, c) in enumerate(top)]
    return _coach_award_payload(winner, winner_score, shortlist, season)


def coach_of_the_season(clist, final_table, competition_label, league_keys=None):
    """Désigne le Coach de la saison d'un championnat (division 1 du pays).
    Renvoie l'objet Coach primé, ou None."""
    if not final_table:
        return None
    season = current_season()
    names = {c.nom for c in final_table}
    candidates = [c for c in clist or [] if getattr(c, "club", None) in names]
    if not candidates:
        return None
    best, best_score = None, None
    for c in candidates:
        sc = coach_score(c, None, scope="league", season=season)
        if best_score is None or sc > best_score:
            best, best_score = c, sc
    ensure_coach(best)
    best.csors += 1
    best.award_history.append({
        "saison": season, "label": f"Coach de la saison — {competition_label}",
        "equipe": best.club, "points": round(best_score, 1),
    })
    print(f"Coach de la saison {competition_label} : {best.name} ({best.club}) "
          f"— {round(best_score, 1)} pts")
    record = {
        "name": best.name, "club": best.club, "nat": best.nat.gent,
        "note": best.note, "points": round(best_score, 1),
        "competition": competition_label,
    }
    for key in league_keys or [competition_label]:
        LEAGUE_COACHES[key] = record
    LEAGUE_COACHES[competition_label] = record
    return best


# ---------------------------------------------------------------------------
# 5. Sélectionneurs nationaux
# ---------------------------------------------------------------------------

# 10.9.0 : plus aucun départ aléatoire de sélectionneur. Le limogeage d'un
# sélectionneur dépend uniquement de son parcours dans les compétitions de
# sélections jouées CETTE saison (cf. section 7, selection_sackings).

def _coach_fit_for_nation(c, nation):
    """Score d'attractivité d'un coach libre pour une sélection : forte prime
    à la nationalité (les sélections recrutent massivement dans leur propre
    vivier) puis proximité entre le niveau du coach et celui de la nation."""
    fit = 0.0
    if getattr(c.nat, "nom", None) == nation.nom:
        fit += 40
    target = max(1, min(100, int(getattr(nation, "nv", 50))))
    fit -= abs((c.note or 0) - target) * 0.5
    fit += (c.note or 0) * 0.2
    return fit


def assign_national_coaches(clist, nation_list, coach_class, verbose_limit=8):
    """Donne un sélectionneur à chaque nation qui n'en a pas (toutes les
    nations sont concernées). Puise dans le MÊME pool que les clubs : un
    coach libre — y compris fraîchement limogé par un club — peut prendre une
    sélection, et inversement (cf. coach_saison). Ne crée un nouveau Coach
    qu'en dernier recours, si le pool de libres est épuisé."""
    moves = []
    ensure_all(clist)
    taken = {c.club for c in clist}
    printed = 0
    for nation in nation_list or []:
        if getattr(nation, "coach", None) and nation.coach in {c.name for c in clist if c.club == nation.nom}:
            continue
        if nation.nom in taken:
            # Un coach est déjà en poste : on resynchronise juste le champ.
            for c in clist:
                if c.club == nation.nom:
                    c.team_type = "selection"
                    nation.coach = c.name
            continue
        # v12.6.1 : poste de sélectionneur A vacant : le sélectionneur de la sélection U21 de la même nation est promu
        # en priorité s'il a un niveau suffisant (même principe que la filière équipe B -> équipe A des clubs)
        _u21_coach = u21_selection_coach(nation.nom, clist)
        if _u21_coach is not None and (_u21_coach.note or 0) >= U21_PROMOTION_MIN_NOTE:
            _u21_team = _u21_coach.club
            _u21_coach.club = nation.nom
            _u21_coach.team_type = "selection"
            _u21_coach.pc.append(nation.nom)
            nation.coach = _u21_coach.name
            taken.discard(_u21_team)
            taken.add(nation.nom)
            moves.append({
                "name": _u21_coach.name, "note": _u21_coach.note, "nat": _u21_coach.nat.gent,
                "from": _u21_team, "to": nation.nom, "type": "Promu de la sélection U21",
            })
            if printed < verbose_limit:
                print(f"{_u21_coach.name} est promu sélectionneur de {nation.nom} (depuis la sélection U21)")
                printed += 1
            continue
        free = [c for c in clist if c.club == "Libre"]
        if free:
            best = max(free, key=lambda c: _coach_fit_for_nation(c, nation))
            previous = best.pc[-1] if best.pc else "Libre"
            was_club_coach = not is_selection_coach(best)
            best.club = nation.nom
            best.team_type = "selection"
            best.pc.append(nation.nom)
            nation.coach = best.name
            taken.add(nation.nom)
            moves.append({
                "name": best.name, "note": best.note, "nat": best.nat.gent,
                "from": previous, "to": nation.nom,
                "type": "Prise de sélection" + (" (venu d'un club)" if was_club_coach else ""),
            })
            if printed < verbose_limit:
                print(f"{best.name} est nommé sélectionneur de {nation.nom}")
                printed += 1
        else:
            new_coach = coach_class(nation.nom)
            ensure_coach(new_coach)
            new_coach.team_type = "selection"
            clist.append(new_coach)
            nation.coach = new_coach.name
            taken.add(nation.nom)
    return clist, moves


# v12.6.1 : ---- SÉLECTIONNEURS DES SÉLECTIONS U21 ----
# Chaque sélection U21 (cf. u21_nations.py) a son propre sélectionneur : un Coach de team_type "selection" dont .club est
# « <nation> U21 » (ex. « France U21 »). Il n'est jamais confondu avec le sélectionneur A : coach.club == nation.nom ne
# le trouve pas, et il n'est ni limogé sur les résultats de la sélection A ni recruté par un club tant qu'il est en poste.
U21_SUFFIX = " U21"
U21_PROMOTION_MIN_NOTE = 45      # v12.6.1 : note minimale du sélectionneur U21 pour être promu à la tête de la sélection A
U21_SAME_NATION_SHARE = 0.7      # v12.6.1 : part des sélectionneurs U21 créés qui ont la nationalité de la sélection


def u21_team_name(nation_name):
    """v12.6.1 : « France » -> « France U21 »."""
    return f"{nation_name}{U21_SUFFIX}"


def is_u21_selection_team(team_name):
    """v12.6.1 : True pour « France U21 » (nom d'une sélection U21), False pour un club ou une sélection A."""
    return bool(team_name) and str(team_name).endswith(U21_SUFFIX)


def u21_selection_coach(nation_name, clist=None):
    """v12.6.1 : Coach sélectionneur de la sélection U21 de `nation_name`, ou None."""
    team = u21_team_name(nation_name)
    for c in clist or current_clist():
        if getattr(c, "club", None) == team and is_selection_coach(c):
            return c
    return None


def assign_u21_selection_coaches(clist, nation_list, coach_class):
    """v12.6.1 : donne un sélectionneur à chaque sélection U21 qui n'en a pas (les 211 nations). Les sélectionneurs U21
    sont de NOUVEAUX coachs (le pool des libres reste réservé aux clubs et aux sélections A) ; avec la probabilité
    U21_SAME_NATION_SHARE ils ont la nationalité de la sélection. Ils reprennent style + tactique du sélectionneur A à
    l'embauche (comme un coach d'équipe B). Renvoie (clist, mouvements)."""
    moves = []
    ensure_all(clist)
    taken = {c.club for c in clist if is_selection_coach(c)}
    for nation in nation_list or []:
        team = u21_team_name(nation.nom)
        if team in taken:
            continue
        coach = coach_class(team)
        ensure_coach(coach)
        coach.team_type = "selection"
        if random() < U21_SAME_NATION_SHARE:
            try:
                import match as _m
                nat_obj = next((n for n in _m.nations if n.nom == nation.nom), None)
                if nat_obj is not None:
                    coach.nat = nat_obj
                    coach.name = _m.name_select(nat_obj)
            except Exception:
                pass   # nationalité aléatoire du tirage d'origine
        a_coach = next((c for c in clist if c.club == nation.nom and is_selection_coach(c)), None)
        if a_coach is not None and B_COPIES_A_ON_HIRE:
            ensure_coach(a_coach)
            coach.style = a_coach.style
            coach.tactic = a_coach.tactic
        clist.append(coach)
        taken.add(team)
        moves.append({"name": coach.name, "note": coach.note, "nat": coach.nat.gent,
                      "from": "Libre", "to": team, "type": "Arrivée en sélection U21"})
    return clist, moves


def national_coach_note(nation_name, clist=None):
    """Note du sélectionneur d'une nation (ou None). Utilisé par
    Nation.nouveaux_joueurs pour la légère influence du staff sur le niveau
    de la sélection."""
    for c in clist or current_clist():
        if getattr(c, "club", None) == nation_name and is_selection_coach(c):
            return c.note
    return None


def national_coach_style_fx(nation_name, clist=None):
    """Effets du style du sélectionneur d'une nation (dict) ou None (pas de
    sélectionneur, pas de style, ou COACH_STYLE_EFFECTS désactivé)."""
    from match import coach_style_fx
    for c in clist or current_clist():
        if getattr(c, "club", None) == nation_name and is_selection_coach(c):
            return coach_style_fx(c)
    return None


def national_coach_tactic_slots(nation_name, clist=None):
    """Carte {poste: nb de titulaires} de la tactique du sélectionneur d'une
    nation (ou None : pas de sélectionneur, pas de tactique, ou
    COACH_TACTICS_ENABLED désactivé). Même principe que national_coach_style_fx."""
    from match import coach_tactic_slots
    for c in clist or current_clist():
        if getattr(c, "club", None) == nation_name and is_selection_coach(c):
            return coach_tactic_slots(c)
    return None



# ---------------------------------------------------------------------------
# 7. Limogeages sur résultats + filière équipe B -> équipe A (10.9.0)
# ---------------------------------------------------------------------------
# Quatre règles :
#   1. LIMOGEAGE 100 % lié aux résultats (remplace le tirage aléatoire 1/20) :
#      la probabilité dépend de l'écart entre la place finale et la place
#      ATTENDUE du club (rang de son niveau atq+défense au coup d'envoi), plus
#      un bonus « zone rouge ». Un titre de champion protège totalement ; tout
#      autre titre divise la probabilité. Aucun départ au hasard : un coach
#      qui fait ce qu'on attend de lui n'est jamais viré.
#   2. Même principe pour les SÉLECTIONNEURS (cf. selection_sackings) : plus
#      aucun départ aléatoire, seulement le parcours en tournoi.
#   3. PROMOTION B -> A : quand l'équipe A n'a plus de coach, le meilleur
#      coach de ses équipes B (score composite : note + titres + sur/sous-
#      performance de B) prend la place, s'il atteint B_PROMOTION_MIN_SCORE.
#      Sa propre équipe B est alors vacante (et peut, en cascade, recruter
#      dans SES équipes 2 si elle en a).
#   4. COPIE À L'EMBAUCHE : un coach embauché par une équipe B reprend le style
#      ET la tactique du coach de A à cet instant, puis les GARDE (il ne suit
#      pas les changements ultérieurs de A). Un coach promu en A, lui, garde
#      les siens.

SACK_SLOPE = 1.0            # proba de limogeage = pente x (places perdues / (nb équipes - 1))
SACK_MAX = 0.9              # plafond de probabilité
SACK_BOTTOM_ZONE = 3        # nb de places « zone rouge » (approximation : dernières places)
SACK_BOTTOM_BONUS = 0.25    # ajouté si le club finit en zone rouge
SACK_MIN_DIVISION_SIZE = 10  # pas de bonus zone rouge dans une division plus petite
SACK_TROPHY_FACTOR = 0.5    # proba x 0.5 si un titre (hors championnat) cette saison ; champion = 0
B_PROMOTION_MIN_SCORE = 0.0  # score composite minimal d'un coach de B pour être promu en A
B_COPIES_A_ON_HIRE = True   # un coach embauché par une équipe B copie style + tactique de A

# Niveau (atq+défense) de chaque club au coup d'envoi de la saison : sert à
# calculer la place ATTENDUE des divisions que register_division_ranks() ne
# couvre pas (seules 6 divisions passent par process_league_table).
_START_LEVELS = {}
_START_NATION_LEVELS = {}   # nom de nation -> niveau (nv) au coup d'envoi


def snapshot_levels(club_list, nation_list=None):
    """À appeler UNE fois au début de chaque saison (run_simulation.py, juste
    après set_season_context). Les nations servent au limogeage des
    sélectionneurs (place attendue = rang de nv au coup d'envoi)."""
    _START_LEVELS.clear()
    _START_NATION_LEVELS.clear()
    for club in club_list or []:
        _START_LEVELS[club.nom] = club.atq + club.defense
    for nation in nation_list or []:
        _START_NATION_LEVELS[nation.nom] = getattr(nation, "nv", 0)


def _standings(result, league_names=None):
    """{nom de club: (place finale, nb d'équipes, place attendue)} pour toutes
    les divisions (club_<clé>, club_<clé>2, club_<clé>3) de `result`.

    11.1.21 : si `league_names` (dict) est fourni, il est rempli avec
    {nom de club: libellé de sa division} (ex : "Premier League", "Ligue 2 (D2)")
    pour pouvoir afficher la raison d'un limogeage."""
    out = {}
    if result is None:
        return out
    for key, _name, _country, _featured in _LEAGUE_REGISTRY:
        for suffix in ("", "2", "3"):
            table = getattr(result, f"club_{key}{suffix}", None)
            if not table:
                continue
            # 11.1.21 : libellé de la division (D1 = nom du championnat, sinon + " (D2)" / " (D3)")
            _division_label = _name if not suffix else f"{_name} (D{suffix})"
            ordered = sorted(table, key=lambda c: -_START_LEVELS.get(c.nom, c.atq + c.defense))
            fallback = {c.nom: i + 1 for i, c in enumerate(ordered)}
            for i, club in enumerate(table):
                if club.nom in out:
                    continue
                expected = _EXPECTED_RANKS.get(club.nom) or fallback[club.nom]
                out[club.nom] = (i + 1, len(table), expected)
                if league_names is not None:
                    league_names[club.nom] = _division_label
    return out


def sacking_probability(c, standing):
    """Probabilité (0-1) qu'un coach de club soit limogé, d'après les résultats
    de son équipe : standing = (place finale, nb d'équipes, place attendue)."""
    if not standing:
        return 0.0
    final, size, expected = standing
    if size < 2:
        return 0.0
    titles = trophies_this_season(c)
    if any(t.get("kind") == "champ" for t in titles):
        return 0.0
    p = SACK_SLOPE * max(0, final - expected) / (size - 1)
    if size >= SACK_MIN_DIVISION_SIZE and final > size - SACK_BOTTOM_ZONE:
        p += SACK_BOTTOM_BONUS
    if titles:
        p *= SACK_TROPHY_FACTOR
    return min(p, SACK_MAX)


# 11.1.21 : raison affichée d'un limogeage (onglet « Négatif » de l'accueil).
def _ordinal_fr(n):
    """1 -> "1er", 12 -> "12e"."""
    return "1er" if n == 1 else f"{n}e"


def sacking_reason(c, standing, league_label=None):
    """11.1.21 : texte expliquant POURQUOI le coach de club `c` est limogé,
    d'après les mêmes éléments que sacking_probability (place finale, place
    attendue, zone rouge, titre éventuel qui n'a pas suffi)."""
    final, size, expected = standing
    in_red_zone = size >= SACK_MIN_DIVISION_SIZE and final > size - SACK_BOTTOM_ZONE
    below_target = final > expected
    where = f"{_ordinal_fr(final)} sur {size}" + (f" en {league_label}" if league_label else "")
    if in_red_zone and below_target:
        reason = f"Zone rouge : {where}, objectif {_ordinal_fr(expected)}"
    elif in_red_zone:
        reason = f"Zone rouge : {where}"
    else:
        reason = f"Sous-performance : {where}, objectif {_ordinal_fr(expected)}"
    if trophies_this_season(c):
        reason += " (malgré un trophée, insuffisant)"
    return reason


def coaches_to_sack(clist, result, sackings=None):
    """Coachs de club limogés cette intersaison (tirage selon
    sacking_probability). Ne touche ni aux sélectionneurs ni aux libres.

    11.1.21 : si `sackings` (liste) est fourni, on y ajoute pour chaque coach
    limogé {"name", "nat", "note", "team", "kind": "club", "reason"}."""
    league_names = {}
    standings = _standings(result, league_names)
    sacked = []
    for c in clist or []:
        ensure_coach(c)
        if is_selection_coach(c) or getattr(c, "club", "Libre") in ("Libre", None, ""):
            continue
        standing = standings.get(c.club)
        p = sacking_probability(c, standing)
        if p > 0 and random() < p:
            sacked.append(c)
            if sackings is not None:
                sackings.append({
                    "name": c.name, "nat": c.nat.gent, "note": c.note,
                    "team": c.club, "kind": "club",
                    "reason": sacking_reason(c, standing, league_names.get(c.club)),
                })
    return sacked


def _depth(club_name):
    """0 = équipe première (ou club sans équipe 2), 1 = équipe B, 2 = équipe C..."""
    import reserve_teams
    depth, seen, cur = 0, {club_name}, club_name
    while True:
        parent = reserve_teams.parent_of(cur)
        if parent is None or parent in seen:
            return depth
        seen.add(parent)
        cur = parent
        depth += 1


def hire_order(club_list):
    """Indices de club_list triés équipe première d'abord (tri stable) : le
    coach de A est connu avant l'embauche du coach de B qui doit le copier."""
    return sorted(range(len(club_list)), key=lambda i: _depth(club_list[i].nom))


def copy_parent_profile(coach, club_name, clist, club_list):
    """Si `club_name` est une équipe B et que A a un coach, `coach` (qui vient
    d'y être embauché) reprend style + tactique de ce coach. True si copié."""
    if not B_COPIES_A_ON_HIRE:
        return False
    import reserve_teams
    parent = reserve_teams.parent_of(club_name)
    if parent is None:
        return False
    a_coach = next((c for c in clist if c.club == parent and not is_selection_coach(c)), None)
    if a_coach is None:
        return False
    ensure_coach(a_coach)
    coach.style = a_coach.style
    coach.tactic = a_coach.tactic
    return True


def _b_candidate_score(c, standings):
    """Score composite d'un coach de B : coach_score (note + titres nationaux
    + sur/sous-performance quand la division est enregistrée) complété, pour
    les divisions non enregistrées, par la même sur/sous-performance calculée
    sur les tables de `result`."""
    score = coach_score(c, None, scope="league")
    if c.club not in _EXPECTED_RANKS:
        st = standings.get(c.club)
        if st:
            delta = st[2] - st[0]
            score += delta * (_OVERPERFORM_BONUS if delta > 0 else _UNDERPERFORM_MALUS)
    return score


def promote_b_coaches(clist, club_list, result, moves):
    """Les équipes sans coach ayant une ou plusieurs équipes B recrutent
    d'abord parmi les coachs de ces équipes B (meilleur score composite, seuil
    B_PROMOTION_MIN_SCORE). Traitement en cascade, équipe première d'abord.
    Ajoute les mouvements à `moves`. Renvoie le nombre de promotions."""
    import reserve_teams
    standings = _standings(result)
    by_club = {c.club: c for c in clist
               if not is_selection_coach(c) and c.club not in ("Libre", None, "")}
    club_by_name = {cl.nom: cl for cl in club_list}
    # v12.5.0 : l'U21 d'un club (cf. u21_teams.py) compte comme une équipe B pour la promotion du coach
    import u21_teams
    def _youth(name):
        u = u21_teams.u21_of(name)
        return list(reserve_teams.children_of(name)) + ([u] if u else [])
    queue = [cl for cl in club_list if cl.coach is None and _youth(cl.nom)]
    promoted = 0
    while queue:
        queue.sort(key=lambda cl: _depth(cl.nom))
        club = queue.pop(0)
        scored = [(_b_candidate_score(by_club[b], standings), by_club[b])
                  for b in _youth(club.nom) if b in by_club]   # v12.5.0 : équipes B + U21
        scored = [(sc, c) for sc, c in scored if sc >= B_PROMOTION_MIN_SCORE]
        if not scored:
            continue
        score, best = max(scored, key=lambda x: x[0])
        b_name = best.club
        best.club = club.nom
        best.team_type = "club"
        best.pc.append(club.nom)
        club.coach = best.name
        by_club.pop(b_name, None)
        by_club[club.nom] = best
        b_club = club_by_name.get(b_name)
        if b_club is not None:
            b_club.coach = None
            if reserve_teams.children_of(b_name):
                queue.append(b_club)
        moves.append({"name": best.name, "note": best.note, "nat": best.nat.gent,
                      "from": b_name, "to": club.nom,
                      "type": "Promu de l'U21" if u21_teams.is_u21(b_name) else "Promu de l'équipe B"})   # v12.5.0
        print(f"{best.name} (coach de {b_name}) est promu à la tête de {club.nom} "
              f"— score {round(score, 1)}")
        promoted += 1
    return promoted


# --- Limogeage des sélectionneurs (10.9.0) ---------------------------------
# Pour chaque compétition de sélections jouée cette saison : place ATTENDUE =
# rang de la nation (niveau nv au coup d'envoi) parmi les nations éligibles ;
# place FINALE = 1 + nombre de nations ayant fait mieux (les ex æquo se
# partagent la meilleure place ; une nation éligible mais non qualifiée est
# derrière toutes les qualifiées). Écart normalisé par le nombre de
# participants. On retient la PIRE compétition de la saison.
SACK_NATION_SLOPE = 1.0

# Continents éligibles par compétition (None = toutes les nations).
_NATION_COMP_POOLS = {
    "Coupe du Monde": None,
    "Euro": {"Europe"},
    "UEFA Nations League": {"Europe"},
    "Copa América": {"Amérique du Nord", "Amérique du Sud"},
    "Coupe d'Afrique des Nations": {"Afrique"},
    "Coupe d'Asie des Nations": {"Asie"},
    "Coupe d'Océanie": {"Océanie"},
}
_STAGE_DEPTH = {
    "Vainqueur": 8, "Finaliste": 7, "Demi-finaliste": 6, "Quarts de finale": 5,
    "Huitièmes de finale": 4, "Seizièmes de finale": 3,
    "Play-offs": 1, "Poule": 1, "Phase de ligue": 1,
}
_NATION_COMP_KINDS = {
    "Coupe du Monde": "wc", "Euro": "euro", "Copa América": "copa_america",
    "Coupe d'Afrique des Nations": "can", "Coupe d'Asie des Nations": "coupe_asie",
    "Coupe d'Océanie": "coupe_oceanie", "UEFA Nations League": "nation_league",
}


def _nation_shortfalls(nation_list, international_comps, detail=None):
    """{nom de nation: pire écart normalisé (0-1) sur les compétitions jouées}.

    11.1.21 : si `detail` (dict) est fourni, il est rempli avec
    {nom de nation: (compétition, parcours ou None, place finale, place
    attendue, nb de participants)} pour la compétition la plus décevante."""
    worst = {}
    for comp in international_comps or []:
        label = comp.get("label")
        if label not in _NATION_COMP_POOLS:
            continue
        continents = _NATION_COMP_POOLS[label]
        pool = [n for n in nation_list or [] if continents is None or n.cont in continents]
        if len(pool) < 2:
            continue
        depth, played = {}, 0
        stage_of = {}   # 11.1.21 : parcours de chaque nation (pour la raison du limogeage)
        for n in pool:
            stage = _competition_stage(comp, n.nom)
            stage_of[n.nom] = stage
            depth[n.nom] = _STAGE_DEPTH.get(stage, 1) if stage else 0
            played += 1 if stage else 0
        if played < 2:
            continue
        by_level = sorted(pool, key=lambda n: -_START_NATION_LEVELS.get(n.nom, getattr(n, "nv", 0)))
        for expected, n in enumerate(by_level, start=1):
            final = 1 + sum(1 for d in depth.values() if d > depth[n.nom])
            gap = min(1.0, max(0, final - expected) / played)
            if gap > worst.get(n.nom, -1):
                worst[n.nom] = gap
                if detail is not None:
                    detail[n.nom] = (label, stage_of.get(n.nom), final, expected, played)
    return worst


def selection_sacking_probability(c, shortfall):
    """Probabilité de limogeage d'un sélectionneur : écart de parcours, annulé
    par un titre de sélection cette saison (divisé par 2 pour la seule Ligue
    des Nations). Nation absente de toute compétition -> 0."""
    if not shortfall:
        return 0.0
    titles = trophies_this_season(c)
    kinds = {t.get("kind") for t in titles}
    if kinds - {"nation_league"}:
        return 0.0
    p = SACK_NATION_SLOPE * shortfall
    if kinds:
        p *= SACK_TROPHY_FACTOR
    return min(p, SACK_MAX)


def _selection_sacking_reason(detail, shortfall):
    """11.1.21 : texte expliquant le limogeage d'un sélectionneur."""
    if not detail:
        return "Parcours jugé insuffisant"
    label, stage, final, expected, played = detail
    shown = _INTL_DISPLAY_NAMES.get(label, label)
    if not stage:
        return f"Non qualifié pour {shown} (objectif : {_ordinal_fr(expected)})"
    return (f"Parcours insuffisant : {_stage_label(stage, label)}, "
            f"{_ordinal_fr(final)} sur {played} (objectif {_ordinal_fr(expected)})")


def selection_sackings(clist, nation_list, international_comps, sackings=None):
    """Limoge des sélectionneurs d'après leur parcours (aucun aléa hors du
    tirage pondéré par ce parcours). Ils rejoignent le pool des libres, où
    clubs ET sélections pourront les recruter. Renvoie les mouvements.

    11.1.21 : si `sackings` (liste) est fourni, on y ajoute pour chaque
    sélectionneur limogé {"name", "nat", "note", "team", "kind": "selection",
    "reason"} (même format que coaches_to_sack)."""
    moves = []
    shortfall_detail = {}
    shortfalls = _nation_shortfalls(nation_list, international_comps, shortfall_detail)
    for c in clist or []:
        if not is_selection_coach(c) or c.club == "Libre":
            continue
        p = selection_sacking_probability(c, shortfalls.get(c.club))
        if p > 0 and random() < p:
            previous = c.club
            c.club = "Libre"
            c.team_type = "club"   # redevient recrutable par un club
            c.pc.append("Libre")
            moves.append({
                "name": c.name, "note": c.note, "nat": c.nat.gent,
                "from": previous, "to": "Libre",
                "type": "Limogé (sélection)",
            })
            print(f"{c.name} est limogé de la sélection de {previous}")
            if sackings is not None:
                sackings.append({
                    "name": c.name, "nat": c.nat.gent, "note": c.note,
                    "team": previous, "kind": "selection",
                    "reason": _selection_sacking_reason(shortfall_detail.get(previous), shortfalls.get(previous)),
                })
    return moves


# ---------------------------------------------------------------------------
# v12.11.1 : ÉVOLUTION ANNUELLE DE LA NOTE DES COACHS
# ---------------------------------------------------------------------------
# v12.11.1 : bilan de fin de saison d'un coach (club ou sélectionneur) par rapport à l'ATTENTE posée sur son équipe :
# v12.11.1 :   - sur-performance  -> la note monte ;  sous-performance -> la note baisse ;  objectif rempli -> la note ne bouge pas.
# v12.11.1 : Club : écart (place attendue - place finale) / (nb d'équipes - 1), la place attendue étant la MÊME que celle
# v12.11.1 : utilisée pour les limogeages (cf. _standings). Dans la zone neutre, aucun changement.
NOTE_EVOLUTION_ENABLED = True      # v12.11.1 : False = les notes ne bougent plus (comportement d'avant la 12.11.1)
NOTE_NEUTRAL_ZONE = 0.10           # v12.11.1 : écart normalisé toléré (~2 places sur 20) : en dessous, la note ne bouge pas
NOTE_SLOPE = 10.0                  # v12.11.1 : points de note par unité d'écart normalisé AU-DELÀ de la zone neutre
NOTE_MAX_UP = 3                    # v12.11.1 : hausse maximale de la note en une saison (hors titres)
NOTE_MAX_DOWN = 3                  # v12.11.1 : baisse maximale de la note en une saison
NOTE_TITLE_BONUS = 1               # v12.11.1 : +1 pour un titre « surprise » (coupe nationale / Europa / Conférence pour un non-favori, Ligue des Champions pour tous)
NOTE_FAVORITE_RANK = 3             # v12.11.1 : un club attendu dans les 3 premiers est « favori » : les coupes secondaires ne comptent pas pour lui
NOTE_MIN, NOTE_MAX = 1, 100        # v12.11.1 : bornes de la note
# v12.11.1 : plus la note est haute, plus il est difficile de la faire monter (et inversement pour la baisse d'un coach faible)
NOTE_UP_FULL_BELOW = 60            # v12.11.1 : en dessous de cette note, la hausse est pleine (x1)
NOTE_UP_MIN_FACTOR = 0.25          # v12.11.1 : facteur plancher de la hausse (coach proche de 100)
NOTE_DOWN_FULL_ABOVE = 60          # v12.11.1 : au-dessus de cette note, la baisse est pleine (x1)
NOTE_DOWN_MIN_FACTOR = 0.5         # v12.11.1 : facteur plancher de la baisse (coach très faible)
# v12.11.1 : sélectionneurs : écart de parcours (cf. _nation_shortfalls) et titres internationaux
NOTE_SEL_SHORTFALL_MILD = 0.25     # v12.11.1 : parcours décevant -> -1
NOTE_SEL_SHORTFALL_HARD = 0.50     # v12.11.1 : parcours très décevant -> -2
NOTE_SEL_BIG_TITLES = {"wc": 2, "euro": 2, "copa_america": 2, "can": 1, "coupe_asie": 1, "coupe_oceanie": 1, "nation_league": 1}  # v12.11.1 : hausse par titre de sélection


# v12.11.1 : AJOUT
def _note_up_factor(note):
    """v12.11.1 : facteur (0.25..1) appliqué à une HAUSSE de note : un coach déjà très haut progresse moins."""
    return max(NOTE_UP_MIN_FACTOR, min(1.0, (100 - note) / (100 - NOTE_UP_FULL_BELOW)))


# v12.11.1 : AJOUT
def _note_down_factor(note):
    """v12.11.1 : facteur (0.5..1) appliqué à une BAISSE de note : un coach déjà très bas chute moins."""
    return max(NOTE_DOWN_MIN_FACTOR, min(1.0, note / NOTE_DOWN_FULL_ABOVE))


# v12.11.1 : AJOUT
# v12.11.2 : MODIF : paramètre `detail` (dict optionnel, rempli avec les ingrédients du calcul pour justifier la variation
# v12.11.2 : dans la fiche coach, onglet « Évolution ») ; le résultat (entier) est strictement inchangé.
def club_note_delta(c, standing, detail=None):
    """v12.11.1 : variation (entier, + ou -) de la note d'un coach de CLUB pour la saison écoulée.
    standing = (place finale, nb d'équipes, place attendue), comme pour sacking_probability. 0 si pas de classement."""
    if not standing:
        # v12.11.2 : pas de classement : on le trace quand même pour la justification
        if detail is not None:
            detail.update({"type": "club", "classement": False})
        return 0
    final, size, expected = standing
    if size < 2:
        if detail is not None:
            detail.update({"type": "club", "classement": False})
        return 0
    note = c.note or 0
    gap = (expected - final) / (size - 1)           # > 0 = mieux que prévu
    delta = 0.0
    # v12.11.2 : ingrédients du calcul conservés pour la justification
    zone, base, factor = "neutre", 0.0, 1.0
    if gap > NOTE_NEUTRAL_ZONE:
        zone, base, factor = "hausse", min(NOTE_MAX_UP, (gap - NOTE_NEUTRAL_ZONE) * NOTE_SLOPE), _note_up_factor(note)
        delta = base * factor
    elif gap < -NOTE_NEUTRAL_ZONE:
        zone, base, factor = "baisse", min(NOTE_MAX_DOWN, (-gap - NOTE_NEUTRAL_ZONE) * NOTE_SLOPE), _note_down_factor(note)
        delta = -base * factor
    # v12.11.1 : titres « surprise » (un seul bonus par saison, même avec plusieurs coupes)
    kinds = {t.get("kind") for t in trophies_this_season(c)}
    title_bonus, title_names = 0.0, []
    if "ucl" in kinds or (kinds & {"cupn", "uel", "uecl"} and expected > NOTE_FAVORITE_RANK):
        title_bonus = NOTE_TITLE_BONUS * _note_up_factor(note)
        delta += title_bonus
        # v12.11.2 : noms des titres qui ont déclenché le bonus
        title_names = [t.get("competition", "") for t in trophies_this_season(c)
                       if t.get("kind") == "ucl" or (t.get("kind") in {"cupn", "uel", "uecl"} and expected > NOTE_FAVORITE_RANK)]
    # v12.11.2 : trace du calcul
    if detail is not None:
        detail.update({"type": "club", "classement": True, "final": final, "taille": size, "attendu": expected,
                       "ecart": round(gap, 3), "zone": zone, "base": round(base, 2), "facteur": round(factor, 2),
                       "bonus_titre": round(title_bonus, 2), "titres": title_names, "brut": round(delta, 2)})
    return int(round(delta))


# v12.11.1 : AJOUT
# v12.11.2 : MODIF : paramètre `detail` (dict optionnel) pour la justification dans la fiche coach ; résultat inchangé.
def selection_note_delta(c, shortfall, detail=None):
    """v12.11.1 : variation de la note d'un SÉLECTIONNEUR : titres internationaux (hausse), parcours décevant (baisse),
    sinon 0. `shortfall` = écart normalisé 0-1 de _nation_shortfalls (None / 0 si l'équipe a fait ce qu'on attendait)."""
    note = c.note or 0
    # v12.11.2 : titres internationaux de la saison (nom + points de hausse) pour la justification
    won = [(t.get("competition", ""), NOTE_SEL_BIG_TITLES.get(t.get("kind"), 0)) for t in trophies_this_season(c)
           if NOTE_SEL_BIG_TITLES.get(t.get("kind"), 0)]
    up = sum(NOTE_SEL_BIG_TITLES.get(t.get("kind"), 0) for t in trophies_this_season(c))
    if detail is not None:
        detail.update({"type": "selection", "titres": [w[0] for w in won], "points_titres": up,
                       "ecart": round(shortfall or 0, 3)})
    if up:
        # v12.11.2 : facteur et résultat tracés
        if detail is not None:
            detail.update({"zone": "hausse", "base": min(NOTE_MAX_UP, up), "facteur": round(_note_up_factor(note), 2)})
        return int(round(min(NOTE_MAX_UP, up) * _note_up_factor(note)))
    if shortfall is None:
        if detail is not None:
            detail.update({"zone": "neutre", "base": 0, "facteur": 1.0})
        return 0
    if shortfall >= NOTE_SEL_SHORTFALL_HARD:
        # v12.11.2 : trace de la baisse (très décevant : base 2)
        if detail is not None:
            detail.update({"zone": "baisse", "base": 2, "facteur": round(_note_down_factor(note), 2)})
        return -int(round(2 * _note_down_factor(note)))
    if shortfall >= NOTE_SEL_SHORTFALL_MILD:
        # v12.11.2 : trace de la baisse (décevant : base 1)
        if detail is not None:
            detail.update({"zone": "baisse", "base": 1, "facteur": round(_note_down_factor(note), 2)})
        return -int(round(1 * _note_down_factor(note)))
    if detail is not None:
        detail.update({"zone": "neutre", "base": 0, "facteur": 1.0})
    return 0


# v12.11.1 : AJOUT
def evolve_coach_notes(clist, result, nation_list=None, international_comps=None):
    """v12.11.1 : fait évoluer la note de chaque coach EN POSTE (club ou sélection) d'après sa saison. À appeler dans
    players.coach_saison() juste après record_season_history (la fiche garde ainsi la note de la saison jouée) et AVANT
    les limogeages. Les coachs libres et les coachs U21 ne bougent pas. Complète la dernière ligne de `season_history`
    ("note_delta", "note_apres"). Renvoie la liste des variations non nulles
    [{"name", "team", "avant", "apres", "delta"}], de la plus forte hausse à la plus forte baisse."""
    if not NOTE_EVOLUTION_ENABLED:
        return []
    # v12.11.2 : on récupère aussi le libellé de division (clubs) et le détail du parcours (sélections) pour la justification
    league_names, nation_detail = {}, {}
    standings = _standings(result, league_names)
    shortfalls = _nation_shortfalls(nation_list, international_comps, nation_detail) if nation_list else {}
    season = current_season()
    changes = []
    for c in clist or []:
        ensure_coach(c)
        team = getattr(c, "club", "Libre")
        if team in ("Libre", None, ""):
            continue
        # v12.11.1 : les coachs U21 (équipes U21 de club et sélections U21) gardent leur note
        if is_u21_coach(c):
            continue
        detail = {}   # v12.11.2 : ingrédients du calcul (justification dans l'onglet « Évolution » de la fiche coach)
        if is_selection_coach(c):
            delta = selection_note_delta(c, shortfalls.get(team), detail)   # v12.11.2 : + detail
            # v12.11.2 : compétition la plus décevante (cf. _nation_shortfalls) : libellé, parcours, place finale / attendue
            if team in nation_detail:
                detail["parcours"] = list(nation_detail[team])
        else:
            delta = club_note_delta(c, standings.get(team), detail)   # v12.11.2 : + detail
            detail["division"] = league_names.get(team)               # v12.11.2 : libellé de la division
        before = c.note or 0
        after = max(NOTE_MIN, min(NOTE_MAX, before + delta))
        c.note = after
        # v12.11.2 : la borne 1-100 a-t-elle écrêté la variation ?
        detail["borne"] = (after - before) != delta
        # v12.11.1 : trace dans la fiche de la saison écoulée
        for h in c.season_history:
            if h.get("saison") == season:
                h["note_delta"] = after - before
                h["note_apres"] = after
                h["note_detail"] = detail   # v12.11.2 : justification de la variation
        if after != before:
            changes.append({"name": c.name, "team": team, "avant": before, "apres": after, "delta": after - before})
    changes.sort(key=lambda x: -x["delta"])
    return changes


# ---------------------------------------------------------------------------
# 6. Mouvements d'entraîneurs de l'intersaison
# ---------------------------------------------------------------------------

def consolidate_moves(moves, top_n=10, level_of=None):
    """Fusionne les mouvements d'un même entraîneur (un coach limogé PUIS
    réembauché ailleurs produit deux événements bruts : on n'en garde qu'une
    seule ligne \"Club A -> Club B\"), puis renvoie le top `top_n` classé par
    niveau d'entraîneur décroissant.

    11.1.9 : si `level_of` (dict {nom d'équipe: niveau}) est fourni, le
    classement se fait par NIVEAU DE L'ÉQUIPE REJOINTE (club ou sélection)
    décroissant, le niveau du coach ne servant plus qu'à départager ; un
    coach resté \"Libre\" passe après tous ceux qui ont retrouvé un poste.
    Chaque ligne reçoit alors la clé \"level\" (niveau de l'équipe rejointe)."""
    by_name = {}
    order = []
    for m in moves or []:
        name = m["name"]
        if name not in by_name:
            by_name[name] = dict(m)
            order.append(name)
        else:
            prev = by_name[name]
            prev["to"] = m["to"]
            prev["note"] = m["note"]
            # Le type retenu est celui de l'arrivée si le coach a retrouvé un
            # poste, sinon on garde la raison du départ.
            if m["to"] != "Libre":
                prev["type"] = m["type"]
    consolidated = [by_name[n] for n in order if by_name[n]["from"] != by_name[n]["to"]]
    if level_of:
        for m in consolidated:
            m["level"] = level_of.get(m["to"]) if m["to"] != "Libre" else None
        consolidated.sort(key=lambda m: (-(m["level"] if m["level"] is not None else -1),
                                         -(m.get("note") or 0)))
    else:
        consolidated.sort(key=lambda m: -(m.get("note") or 0))
    top = consolidated[:top_n]
    for i, m in enumerate(top, start=1):
        m["rank"] = i
    return top


# ---------------------------------------------------------------------------
# v12.6.2 : DÉPARTS DES COACHS U21 (limogeage sur résultats + démission volontaire)
# ---------------------------------------------------------------------------
# Avant la 12.6.2, un coach U21 (équipe U21 d'un club OU sélection U21) ne partait jamais : coaches_to_sack() ignore les
# sélectionneurs et ne connaît que les clubs des tables de division (une U21 n'y figure pas), et selection_sackings() ne
# juge que les sélections A. Un coach U21 n'avait donc AUCUN moyen de quitter son poste. Deux issues existent maintenant :
#   1. LIMOGEAGE sur résultats (même principe que les clubs / sélections A) :
#        - U21 de club  : place finale au championnat U21 national vs place attendue (rang du niveau atq+déf dans sa poule),
#                         zone rouge, titre = protection (champion = jamais limogé, vainqueur de Youth League = proba / 2) ;
#        - sélection U21 : parcours dans les compétitions de sélections U21 de la saison vs place attendue (rang de niveau
#                         de la nation parmi les nations ayant joué cette compétition), titre = protection.
#   2. DÉMISSION volontaire : tirage annuel pour tout coach U21 non limogé (plus probable pour un coach ambitieux dont le
#      niveau dépasse celui de l'U21, ou un coach âgé). Un titre U21 cette saison divise la probabilité par 2.
# Dans les deux cas le coach devient « Libre » (recrutable par un club ou une sélection A, comme tout coach libre) et son
# poste est repourvu par ensure_coaches() (U21 de club) / assign_u21_selection_coaches() (sélection U21).
U21_QUIT_BASE = 0.04               # v12.6.2 : probabilité de base de démission d'un coach U21 chaque intersaison
U21_QUIT_AMBITION_NOTE = 55        # v12.6.2 : au-dessus de cette note le coach juge l'U21 trop petite pour lui
U21_QUIT_AMBITION_BONUS = 0.06     # v12.6.2 : bonus de démission d'un coach ambitieux
U21_QUIT_AGE = 60                  # v12.6.2 : à partir de cet âge, lassitude / retraite anticipée
U21_QUIT_AGE_BONUS = 0.05          # v12.6.2 : bonus de démission d'un coach âgé
U21_QUIT_MAX = 0.20                # v12.6.2 : plafond de la probabilité de démission
U21_QUIT_TROPHY_FACTOR = 0.5       # v12.6.2 : proba x 0.5 si un titre U21 cette saison
U21_SACK_SELECTION_SLOPE = 1.0     # v12.6.2 : pente du limogeage d'un sélectionneur U21


# v12.6.2 : is_u21_coach
def is_u21_coach(c):
    """v12.6.2 : True si `c` dirige une équipe U21 (U21 d'un club ou sélection U21), False pour un club / une sélection A / un libre."""
    club = getattr(c, "club", None)
    if not club or club == "Libre":
        return False
    # v12.6.2 : is_u21_selection_team() est vrai pour TOUT nom en « U21 » (club ou sélection) : on utilise donc team_type
    if is_selection_coach(c):
        return is_u21_selection_team(club)
    import u21_teams
    return u21_teams.is_u21(club)


# v12.6.2 : _u21_titles_this_season
def _u21_titles_this_season(c):
    """v12.6.2 : titres U21 (championnat U21 national, Youth League, compétition de sélections U21) remportés cette saison
    par le coach. trophies_this_season() ne connaît que les clés ALL_TROPHY_KINDS : on lit trophy_history directement."""
    season = current_season()
    return [t for t in (getattr(c, "trophy_history", None) or [])
            if t.get("saison") == season and (str(t.get("kind", "")).startswith("u21") or t.get("kind") == "youth_league")]


# v12.6.2 : _u21_club_standings
def _u21_club_standings(u21_summary, u21_clubs):
    """v12.6.2 : {nom d'U21: (place finale, nb d'équipes de la poule, place attendue, champion?, pays)} d'après le résumé du
    championnat U21 national de la saison. La place attendue est le rang du niveau (atq + défense) de l'U21 dans sa poule.
    Un pays scindé en poules a un classement qui repart à 1 : on redécoupe les poules à chaque retour au rang 1."""
    out = {}
    for entry in (u21_summary or {}).get("national") or []:
        pools, cur = [], []
        for row in entry.get("table") or []:
            if row["rank"] == 1 and cur:
                pools.append(cur)
                cur = []
            cur.append(row)
        if cur:
            pools.append(cur)
        for pool in pools:
            level = lambda r: (lambda cl: (cl.atq + cl.defense) if cl is not None else 0)((u21_clubs or {}).get(r["name"]))
            by_level = sorted(pool, key=lambda r: -level(r))
            expected = {r["name"]: i + 1 for i, r in enumerate(by_level)}
            for row in pool:
                out[row["name"]] = (row["rank"], len(pool), expected[row["name"]], row["name"] == entry.get("champion"),
                                    entry.get("country"))
    return out


# v12.6.2 : _u21_selection_shortfalls
def _u21_selection_shortfalls(u21_nation_summary, u21_nation_book, nation_list):
    """v12.6.2 : {nom de sélection U21 (« France U21 »): (écart normalisé 0-1, détail)} d'après les compétitions de sélections
    U21 de la saison. Même principe que _nation_shortfalls (sélections A) : profondeur atteinte (vainqueur 8, finaliste 7,
    demi 6... éliminé en poule 1, non qualifié 0), place finale = 1 + nb de nations ayant fait mieux, place attendue = rang du
    niveau de la nation parmi celles qui ont joué la compétition. On retient la PIRE compétition. détail = (libellé, parcours,
    place finale, place attendue, nb de nations)."""
    season = (u21_nation_summary or {}).get("season")
    levels = {n.nom: _START_NATION_LEVELS.get(n.nom, getattr(n, "nv", 0)) for n in nation_list or []}
    worst = {}
    for comp in (u21_nation_summary or {}).get("competitions") or []:
        label = comp.get("label")
        participants = list(comp.get("participants") or [])
        rounds = comp.get("rounds") or []
        depth, stage = {}, {}
        for nat in participants:
            depth[nat], stage[nat] = 1, "Phase finale"
        n_rounds = len(rounds)
        for idx, (rlabel, results) in enumerate(rounds):
            for winner, loser, _score, _mid in results:
                d = 7 - (n_rounds - 1 - idx)    # perdant du dernier tour = finaliste (7), de l'avant-dernier = demi (6)...
                depth[loser] = max(depth.get(loser, 1), max(d, 1))
                stage[loser] = f"Éliminée ({rlabel})"
        if comp.get("champion"):
            depth[comp["champion"]], stage[comp["champion"]] = 8, "Vainqueur"
        if comp.get("finalist"):
            depth[comp["finalist"]], stage[comp["finalist"]] = 7, "Finaliste"
        # nations ayant joué la compétition (qualifications) sans atteindre la phase finale : profondeur 0
        for nat, entry in (u21_nation_book or {}).items():
            if nat in depth:
                continue
            if any(m.get("saison") == season and str(m.get("competition", "")).split(" - ")[0] == label
                   for m in (entry.get("log") or [])[-60:]):
                depth[nat], stage[nat] = 0, "Éliminée en qualifications"
        if len(depth) < 4:
            continue
        by_level = sorted(depth, key=lambda n: -levels.get(n, 0))
        played = len(depth)
        for expected, nat in enumerate(by_level, start=1):
            final = 1 + sum(1 for d in depth.values() if d > depth[nat])
            gap = min(1.0, max(0, final - expected) / played)
            team = u21_team_name(nat)
            if gap > worst.get(team, (-1, None))[0]:
                worst[team] = (gap, (label, stage.get(nat), final, expected, played))
    return worst


# v12.6.2 : u21_coach_departures
def u21_coach_departures(clist, u21_clubs=None, u21_summary=None, u21_nation_summary=None, u21_nation_book=None,
                         nation_list=None, sackings=None):
    """v12.6.2 : limogeages ET démissions des coachs U21 (cf. bloc de commentaires ci-dessus). Les coachs partants passent
    « Libre » (team_type « club » : recrutables par un club ou une sélection A). Renvoie les mouvements ; si `sackings` est
    fourni, y ajoute les limogeages (même format que coaches_to_sack, kind « club » ou « selection »)."""
    moves = []
    club_standings = _u21_club_standings(u21_summary, u21_clubs)
    youth_champion = ((u21_summary or {}).get("youth_league") or {}).get("champion")
    sel_shortfalls = _u21_selection_shortfalls(u21_nation_summary, u21_nation_book, nation_list)
    for c in list(clist or []):
        ensure_coach(c)
        if not is_u21_coach(c):
            continue
        team = c.club
        is_sel = is_selection_coach(c)   # v12.6.2 : sélection U21 (team_type « selection ») et non U21 de club
        titles = _u21_titles_this_season(c)
        # --- 1. limogeage sur résultats ---
        p_sack, reason = 0.0, None
        if is_sel:
            gap, detail = sel_shortfalls.get(team, (0.0, None))
            if gap and not titles:
                p_sack = min(U21_SACK_SELECTION_SLOPE * gap, SACK_MAX)
                if detail:
                    label, stage, final, expected, played = detail
                    reason = (f"Non qualifié pour {label} (objectif : {_ordinal_fr(expected)})" if stage == "Éliminée en qualifications"
                              else f"Parcours insuffisant en {label} : {stage}, {_ordinal_fr(final)} sur {played} (objectif {_ordinal_fr(expected)})")
        else:
            st = club_standings.get(team)
            if st and not st[3]:       # le champion U21 n'est jamais limogé
                final, size, expected, _champ, country = st
                p_sack = sacking_probability(c, (final, size, expected))
                if team == youth_champion or titles:
                    p_sack *= SACK_TROPHY_FACTOR
                if p_sack > 0:
                    in_red = size >= SACK_MIN_DIVISION_SIZE and final > size - SACK_BOTTOM_ZONE
                    where = f"{_ordinal_fr(final)} sur {size} au championnat U21" + (f" ({country})" if country else "")
                    reason = (f"Zone rouge : {where}, objectif {_ordinal_fr(expected)}" if in_red
                              else f"Sous-performance : {where}, objectif {_ordinal_fr(expected)}")
        # --- 2. démission volontaire (si pas limogé) ---
        sacked = p_sack > 0 and random() < p_sack
        quit_ = False
        if not sacked:
            p_quit = U21_QUIT_BASE
            if (c.note or 0) >= U21_QUIT_AMBITION_NOTE:
                p_quit += U21_QUIT_AMBITION_BONUS
            if (c.age or 0) >= U21_QUIT_AGE:
                p_quit += U21_QUIT_AGE_BONUS
            if titles:
                p_quit *= U21_QUIT_TROPHY_FACTOR
            quit_ = random() < min(p_quit, U21_QUIT_MAX)
        if not (sacked or quit_):
            continue
        c.club = "Libre"
        c.team_type = "club"        # redevient recrutable par un club
        c.pc.append("Libre")
        if not is_sel and u21_clubs and team in u21_clubs:
            u21_clubs[team].coach = None     # ensure_coaches() repourvoit le poste
        if sacked:
            print(f"{c.name} est viré de {team}, il est donc libre")
            moves.append({"name": c.name, "note": c.note, "nat": c.nat.gent, "from": team, "to": "Libre",
                          "type": "Limogé (sélection U21)" if is_sel else "Limogé (U21)"})
            if sackings is not None:
                sackings.append({"name": c.name, "nat": c.nat.gent, "note": c.note, "team": team,
                                 "kind": "selection" if is_sel else "club", "reason": reason or "Résultats jugés insuffisants"})
        else:
            print(f"{c.name} quitte son poste à {team}, il est donc libre")
            moves.append({"name": c.name, "note": c.note, "nat": c.nat.gent, "from": team, "to": "Libre",
                          "type": "Démission (sélection U21)" if is_sel else "Démission (U21)"})
    return moves
