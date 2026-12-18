# -*- coding: utf-8 -*-
"""
u21_nations.py -- SÉLECTIONS NATIONALES U21 et leurs compétitions (v12.6.0).

Chaque nation (les 211) a une sélection U21 : une « équipe B » de la sélection A, avec ses propres records
(book[nation]), mais qui utilise le MÊME niveau (coefficient) que la sélection senior : atq = déf = nv // 2 // 10, exactement
la formule des proxys de nation de nations._nation_club (LEVEL_RATIO = 1.0).

EFFECTIF : joueurs de la nation de 21 ans ou moins, NON retenus dans la liste de la sélection A de la saison
(nation_squads), 23 au plus. Une nation sans assez de joueurs suivis joue quand même (son niveau vient de la nation) : seuls les
joueurs suivis ont des statistiques.
v12.10.4 : TOUT ce qui concerne l'effectif suit désormais le modèle des sélections seniors, avec les MÊMES fonctions : convocation
(players._select_national_squad, quotas par poste adaptés à la tactique du sélectionneur U21, vivier éligible comme en A : ni libre,
ni suspendu, ni retraité, ni blessé plus de 6 mois ; joueurs sans match en club remplacés, players._call_up_filter), statuts
(playing_time.assign_u21_statuses), rotation et compositions match par match (playing_time.simulate_and_store / build_match_lineups,
portée « u21 »), buts / passes / clean sheets (players._distribute_matches), numéros avec continuité (shirt_numbers.assign_u21_numbers)
et brassard (captaincy.assign_u21_captains). La saison se déroule en trois temps : play_season (matchs), distribute_season
(appelé par players.player_saison, juste après les sélections A : disponibilités / blessures de la saison connues), finalize_season.

CALENDRIER (cycle du senior : next_world_cup / next_continental_cup AVANT leur décrément dans nations.national()) :
  * saison avant l'Euro senior (ncc == 1)  : Euro / Copa América / CAN / Coupe d'Asie / Coupe d'Océanie U21 ;
  * saison de l'Euro senior (ncc == 0)     : Jeux Olympiques (U21 + 3 joueurs de plus de 21 ans non retenus en A) ;
  * saison avant la Coupe du Monde (nwc == 1) : Coupe du Monde U21 ;
  * saison de la Coupe du Monde (nwc == 0) : Coupe Arabe U21 + Six Nations Foot U21 + Gold Cup U21.

FORMAT (COMPETITIONS ci-dessous, modifiable) : chaque compétition a des « pools » (continents ou liste de nations) avec un
nombre de places en phase finale. Si un pool a plus de 2x ses places, qualifications en poules (le vainqueur de poule se
qualifie) ; sinon les mieux classées par niveau sont retenues. Phase finale : poules de 4 (matchs simples), 2 premiers
qualifiés, élimination directe (tirs au but). Moins de 8 équipes (ou format "league") : un seul championnat.

Les titres vont dans `trophy_history` des joueurs de l'équipe titrée (kind "u21n_<clé>") ; compteurs `u21n_<clé>`.
Stats des joueurs U21 en sélection : p.u21n_matchs / u21n_buts / u21n_dpas (carrière) + p.u21n_log (détail par compétition).

v12.6.1 : chaque sélection U21 a son SÉLECTIONNEUR (coaches.assign_u21_selection_coaches : Coach de team_type "selection" dont
.club == « <nation> U21 »). Il reçoit les titres de sa sélection (trophy_history + compteur `u21n_<clé>`). Chaque entrée de
`book` garde aussi un journal des derniers matchs (`log`) pour la fiche de la sélection U21 (cf. u21_pages.py).
"""

import random

import u21_competitions as _u21c
from match import Club, coach_tactic_slots   # v12.10.3 : + coach_tactic_slots (formation du sélectionneur U21)
from players import _NATION_SQUAD_QUOTAS
import players as _players   # v12.10.4 : moteur des sélections seniors (effectif, éligibilité, répartition buts / passes)
import playing_time   # v12.10.4 : statuts, rotation, compositions match par match (portée « u21 »)
import shirt_numbers   # v12.10.4 : numéros avec continuité (mêmes règles que la sélection A)
import match_detail   # v13.5.19
import match_negatif   # v13.5.19
import captaincy   # v12.10.4 : brassard (même score de légitimité que la sélection A)
import set_pieces   # v13.6.1 : hiérarchie des tireurs de penalty / coup franc

# --- paramètres modifiables ------------------------------------------------------------------------------------------
U21_MAX_AGE = 21
OVERAGE_SLOTS = 3          # Jeux Olympiques : joueurs de plus de 21 ans autorisés
SQUAD_SIZE = sum(q for _, q in _NATION_SQUAD_QUOTAS)
LEVEL_RATIO = 1.0          # même coefficient que la sélection senior
MIN_FINAL_GROUPS_TEAMS = 8  # en dessous : un seul championnat

ARAB_NATIONS = ["Algérie", "Maroc", "Tunisie", "Égypte", "Libye", "Mauritanie", "Soudan", "Somalie", "Djibouti", "Comores",
                "Arabie Saoudite", "Émirats Arabes Unis", "Qatar", "Koweït", "Bahreïn", "Oman", "Irak", "Syrie", "Jordanie",
                "Liban", "Palestine", "Yémen"]

EU, AF, AS, OC, NA, SA = "Europe", "Afrique", "Asie", "Océanie", "Amérique du Nord", "Amérique du Sud"

# clé -> libellé, pools [{"conts": [...] | "names": [...], "slots": n}], format ("groups" | "league")
COMPETITIONS = {
    "euro":    {"label": "Euro U21", "pools": [{"conts": [EU], "slots": 16}]},
    "copa":    {"label": "Copa América U21", "pools": [{"conts": [SA], "slots": 10}, {"conts": [NA], "slots": 6}]},
    "can":     {"label": "Coupe d'Afrique des Nations U21", "pools": [{"conts": [AF], "slots": 16}]},
    "asie":    {"label": "Coupe d'Asie des Nations U21", "pools": [{"conts": [AS], "slots": 16}]},
    "oceanie": {"label": "Coupe d'Océanie U21", "pools": [{"conts": [OC], "slots": 8}]},
    "jo":      {"label": "Jeux Olympiques", "overage": True,
                "pools": [{"conts": [EU], "slots": 5}, {"conts": [AF], "slots": 3}, {"conts": [AS], "slots": 3},
                          {"conts": [SA], "slots": 2}, {"conts": [NA], "slots": 2}, {"conts": [OC], "slots": 1}]},
    "wc":      {"label": "Coupe du Monde U21",
                "pools": [{"conts": [EU], "slots": 12}, {"conts": [AF], "slots": 6}, {"conts": [AS], "slots": 6},
                          {"conts": [SA], "slots": 4}, {"conts": [NA], "slots": 3}, {"conts": [OC], "slots": 1}]},
    "arab":    {"label": "Coupe Arabe U21", "pools": [{"names": ARAB_NATIONS, "slots": 16}]},
    "six":     {"label": "Six Nations Foot U21", "format": "league", "pools": [{"conts": [EU], "slots": 6}]},
    "gold":    {"label": "Gold Cup U21", "pools": [{"conts": [NA], "slots": 16}]},
}

# (compteur du calendrier, valeur AVANT décrément) -> compétitions de la saison
def competitions_of_season(nwc_pre, ncc_pre):
    keys = []
    if ncc_pre == 1:
        keys += ["euro", "copa", "can", "asie", "oceanie"]
    if ncc_pre == 0:
        keys += ["jo"]
    if nwc_pre == 1:
        keys += ["wc"]
    if nwc_pre == 0:
        keys += ["arab", "six", "gold"]
    return keys


def title_kind(key):
    return f"u21n_{key}"


def kind_labels():
    """{kind joueur: libellé} de tous les titres de sélection U21 (affichage du palmarès)."""
    return {title_kind(k): v["label"] for k, v in COMPETITIONS.items()}


# --- registre des records par nation --------------------------------------------------------------------------------
def _entry(book, nation):
    e = book.get(nation)
    if e is None:
        e = book[nation] = {"matches": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "best_win": None, "worst_loss": None,
                            "titles": {}, "finals": {}, "history": [], "scorers": {}, "caps": {}, "assists": {}}
    # v12.6.1 : journal des matchs (fiche de la sélection U21) ; absent des entrées créées en 12.6.0 -> setdefault
    e.setdefault("log", [])
    return e


def _nation_level(nation):
    return max(1, round(nation.nv // 2 // 10 * LEVEL_RATIO))


# --- effectifs ------------------------------------------------------------------------------------------------------
def build_squads(nation_list, player_list, a_squads, coach_by_team=None, by_nation=None):
    """{nation: [joueurs]} : effectif U21 de chaque nation.
    v12.10.4 : MÊME logique de convocation que la sélection A (players._select_national_squad) : vivier = joueurs de 21 ans ou
    moins NON retenus dans la liste A de la saison, éligibles comme en A (players.group_players_by_nation : ni libre, ni suspendu,
    ni retraité, ni blessé plus de 6 mois), quotas par poste adaptés à la TACTIQUE du sélectionneur U21 (`coach_by_team` : {« X U21 »:
    Coach}, sinon quotas par défaut) ; sans poste temporaire. Les joueurs sans aucun match avec leur club sont ensuite remplacés
    (players._call_up_filter, appelé par distribute_season quand les compteurs de la saison sont connus).
    Renvoie (squads, vivier éligible par nation, ids des joueurs de la liste A par nation)."""
    if by_nation is None:
        by_nation = _players.group_players_by_nation(player_list)
    squads, a_ids = {}, {}
    for n in nation_list:
        in_a = {id(p) for p in (a_squads or {}).get(n.nom, [])}
        a_ids[n.nom] = in_a
        pool = [p for p in by_nation.get(n.nom, []) if id(p) not in in_a and p.age <= U21_MAX_AGE]
        slots = coach_tactic_slots((coach_by_team or {}).get(f"{n.nom} U21"))
        quotas = _players._national_squad_quotas_for_tactic(slots) or _NATION_SQUAD_QUOTAS
        squads[n.nom] = _players._select_national_squad(pool, quotas=quotas, temp_posts=False)
    return squads, by_nation, a_ids


# v12.6.8 : effectif minimum d'une sélection U21 (par poste) ; en dessous, des joueurs de complément sont générés
_U21_FILL_QUOTAS = [("G", 2), ("DC", 3), ("DG", 1), ("DD", 1), ("MD", 2), ("M", 2), ("MO", 1), ("AG", 1), ("AD", 1), ("BU", 2)]


def fill_pool_with_regens(player_list, nation_list, squads, nations):
    """v12.6.8 : génère de VRAIS joueurs de complément pour les sélections U21 qui n'ont pas assez de joueurs suivis (même principe que
    players.py::_fill_national_pool_with_regens pour les sélections A). Pour chaque nation de `nations` (noms), les postes sous
    leur quota (_U21_FILL_QUOTAS) sont comblés par des joueurs de 17 à 21 ans de la nationalité, créés « Libre » (agents libres,
    sans club professionnel), de faible niveau mis à l'échelle de la nation, marqués `_national_filler` (jamais recrutés par le
    marché) et `_u21_filler`. Ce sont de vrais Player (stats, distinctions, vieillissement, retraite). Renvoie le nombre créé."""
    from match import Player, post_list, name_select
    from random import randint
    nat_by_name = {n.nom: n for n in nation_list}
    posts = {po.abrv: po for po in post_list}
    added = 0
    for name in nations:
        nation = nat_by_name.get(name)
        if nation is None:
            continue
        have = {}
        for p in squads.get(name, []):
            have[p.post.abrv] = have.get(p.post.abrv, 0) + 1
        base_note = max(20, min(50, (nation.nv or 0) // 35))
        for abrv, quota in _U21_FILL_QUOTAS:
            post = posts.get(abrv)
            for _ in range(max(0, quota - have.get(abrv, 0)) if post else 0):
                p = Player("Libre", post)
                p.nat = nation
                p.name = name_select(nation)
                p.age = randint(17, U21_MAX_AGE)
                p.note = max(1, base_note + randint(-5, 5))
                p.valeur = randint(1, 4)
                p._national_filler = True
                p._u21_filler = True
                player_list.append(p)
                added += 1
    if added:
        print(f"{added} joueur(s) de complément (U21, agents libres, faible niveau) généré(s) pour les sélections U21.")
    return added


def _overage(nation, by_nation, a_ids, squad):
    taken = a_ids.get(nation, set()) | {id(p) for p in squad}
    pool = [p for p in by_nation.get(nation, []) if id(p) not in taken and p.age > U21_MAX_AGE]
    return sorted(pool, key=lambda p: -p.note)[:OVERAGE_SLOTS]


# --- moteur de compétition ------------------------------------------------------------------------------------------
def _team(teams, nation, comp):
    t = teams.get(nation.nom)
    if t is None:
        lvl = _nation_level(nation)
        t = teams[nation.nom] = Club(f"{nation.nom} U21", lvl, lvl)
        t._is_nation = True   # v13.5.19 : match de sélection (date exacte, blessés et suspendus du soir)
        t.nation_name = nation.nom
        t.level_nation = nation
    return t


def _pool_nations(pool, nation_list):
    if "names" in pool:
        wanted = set(pool["names"])
        return [n for n in nation_list if n.nom in wanted]
    return [n for n in nation_list if n.cont in pool["conts"]]


def _qualify(pool_nations, slots, teams, comp, label):
    """Renvoie les nations qualifiées pour la phase finale (poules de qualification si le pool est > 2x les places)."""
    ranked = sorted(pool_nations, key=lambda n: -n.nv)
    if len(ranked) <= slots:
        return ranked
    if len(ranked) <= 2 * slots:
        return ranked[:slots]
    groups = [[] for _ in range(slots)]
    for i, n in enumerate(ranked):               # tirage en serpentin par niveau
        row, col = divmod(i, slots)
        groups[col if row % 2 == 0 else slots - 1 - col].append(n)
    out = []
    for g in groups:
        clubs = [_team(teams, n, comp) for n in g]
        table = _u21c._round_robin(clubs, f"{label} - Qualifications")
        out.append(table[0].level_nation)
    return out


def _table_rows(table, competition):
    # v12.6.7 : + matchs de l'équipe dans la phase (infobulle au survol du nom, comme les compétitions seniors)
    return [{"rank": i, "name": c.nation_name, "points": c.point, "gd": _u21c._goal_diff(c, competition),
             "matches": [dict(m, adv=(m["adv"][:-4] if str(m["adv"]).endswith(" U21") else m["adv"]))
                         for m in _u21c.phase_matches_of(c, competition)]}
            for i, c in enumerate(table, start=1)]


def _finals(clubs, label, fmt):
    """Phase finale : championnat unique (format league / < 8 équipes) ou poules de 4 + élimination directe.
    Renvoie (champion, finaliste, groupes, tours)."""
    clubs = sorted(clubs, key=lambda c: -(c.atq + c.defense))
    if fmt == "league" or len(clubs) < MIN_FINAL_GROUPS_TEAMS:
        table = _u21c._round_robin(clubs, label)
        return table[0], (table[1] if len(table) > 1 else None), [{"name": "Classement", "table": _table_rows(table, label)}], []
    size = 1
    while size * 2 <= len(clubs) // 4 * 4 and size * 2 <= 32:
        size *= 2
    n = size                                   # nombre d'équipes en phase finale : 8, 16 ou 32
    clubs = clubs[:n]
    ngroups = n // 4
    hats = [clubs[i * ngroups:(i + 1) * ngroups] for i in range(4)]
    groups = [[] for _ in range(ngroups)]
    for hat in hats:
        random.shuffle(hat)
        for i, c in enumerate(hat):
            groups[i].append(c)
    tables, qualified, detail = [], [], []
    for i, g in enumerate(groups):
        t = _u21c._round_robin(g, f"{label} - Poule")
        tables.append(t)
        qualified.extend(t[:2])
        detail.append({"name": f"Groupe {chr(65 + i)}", "table": _table_rows(t, f"{label} - Poule")})
    champion, finalist, rounds = _u21c._knockout(qualified, label)
    return champion, finalist, detail, rounds


# --- statistiques des joueurs ---------------------------------------------------------------------------------------
# v12.10.4 : plus de poids de buts/passes ni de joueurs « fantômes » propres aux U21 : la répartition passe par players._distribute_matches


# v12.10.1 : suffixe d'étape d'un libellé de compétition U21 (cf. u21_competitions._knockout / _round_robin) -> libellé de « Tour »
# (mêmes libellés que report_generator._U21_STAGE_SUFFIXES). None si le libellé ne porte aucune étape (ex. « ... - Qualifications »,
# laissé tel quel : le rapport le traite à part).
_STAGE_SUFFIXES = ((" - Poule", "Phase de groupes"), (" - Huitièmes de finale", "Huitième de finale"),
                   (" - Quarts de finale", "Quart de finale"), (" - Demi-finales", "Demi-finale"),
                   (" - Finale", "Finale"), (" - Tour préliminaire", "Tour préliminaire"))


def stage_label(competition):
    """v12.10.1 : « Euro U21 - Quarts de finale » -> « Quart de finale » ; None si aucune étape reconnue."""
    comp = str(competition or "")
    for suffix, tour in _STAGE_SUFFIXES:
        if comp.endswith(suffix):
            return tour
    return None


def _reached(rounds, nation):
    """Meilleur tour atteint (phase finale) d'après les tours d'élimination directe."""
    best = "Phase de groupes"
    order = {"Huitièmes de finale": "Huitièmes de finale", "Quarts de finale": "Quarts de finale",
             "Demi-finales": "Demi-finaliste", "Finale": "Finaliste"}
    for lbl, results in rounds:
        for w, l, *_ in results:
            if nation in (w.nation_name, l.nation_name):
                best = order.get(lbl, best)
    return best


# --- saison ---------------------------------------------------------------------------------------------------------
# --- saison -----------------------------------------------------------------------------------------------------------
# v12.10.4 : la saison U21 se déroule en TROIS temps, comme les sélections seniors :
#   1. play_season()       (run_simulation, juste avant player_saison) : qualifications + phases finales = les MATCHS des équipes ;
#   2. distribute_season() (players.player_saison, juste après les sélections A) : effectif d'après la tactique du sélectionneur,
#                          éligibilité, statuts, rotation, compositions match par match, buts / passes / clean sheets, numéros,
#                          brassards -- avec les mêmes fonctions que les sélections A ;
#   3. finalize_season()   (run_simulation, après player_saison) : records des nations, statistiques et titres des joueurs,
#                          distinctions, résumé de la saison.
def _pick_squad(nat, team_name, by_nation, a_ids, slots_by_team, overage):
    """v13.5.19 : sélection d'un effectif U21 (même code avant les matchs, pour le suivi des absents, et après, pour les compositions)."""
    pool = [p for p in by_nation.get(nat, []) if id(p) not in a_ids.get(nat, ()) and p.age <= U21_MAX_AGE]
    quotas = _players._national_squad_quotas_for_tactic(slots_by_team.get(team_name)) or _NATION_SQUAD_QUOTAS
    sq = _players._select_national_squad(pool, quotas=quotas, temp_posts=False)
    return pool, sq


def play_season(book, nation_list, player_list, a_squads, season_label, nwc_pre, ncc_pre, coach_list=None):   # v12.6.1 : + coach_list
    """Temps 1 : joue les compétitions U21 de la saison (aucune statistique de joueur à ce stade). Renvoie (résumé, runs) : le
    résumé {\"season\", \"competitions\": []} est complété par finalize_season ; `runs` (une entrée par compétition : équipes,
    résultats, tours) est transmis à player_saison (distribute_season) puis à finalize_season."""
    keys = competitions_of_season(nwc_pre, ncc_pre)
    summary = {"season": season_label, "competitions": []}
    runs = []
    if not keys:
        return summary, runs
    _, coach_by_team = playing_time.coach_index(coach_list)
    squads, by_nation, a_ids = build_squads(nation_list, player_list, a_squads, coach_by_team)
    # v12.6.8 : toutes les sélections engagées cette saison (qualifications comprises) ont un effectif : joueurs de complément générés
    _engaged = {n.nom for k in keys for pool in COMPETITIONS[k]["pools"] for n in _pool_nations(pool, nation_list)}
    fill_pool_with_regens(player_list, nation_list, squads, sorted(_engaged))
    # v13.5.19 : AVANT le moindre match U21, effectifs suivis par le moteur (blessés du soir + suspendus), comme les sélections A
    # (nations.national -> match.register_nation_live) ; mêmes règles de convocation que distribute_season (jeu de joueurs de la saison)
    _by_nat = _players.group_players_by_nation(player_list)
    _slots_pre = {team: coach_tactic_slots(c) for team, c in coach_by_team.items() if str(team).endswith(" U21")}
    _a_ids = {nat: {id(p) for p in sq} for nat, sq in (a_squads or {}).items()}
    _jo = {n.nom for k in keys if COMPETITIONS[k].get("overage") for pool in COMPETITIONS[k]["pools"] for n in _pool_nations(pool, nation_list)}
    _live = {}
    for _nat in sorted(_engaged):
        _pool, _sq = _pick_squad(_nat, f"{_nat} U21", _by_nat, _a_ids, _slots_pre, False)
        if _nat in _jo:
            _sq = _sq + _overage(_nat, _by_nat, _a_ids, _sq)
        _live[f"{_nat} U21"] = _sq
    import match as _match_mod
    _match_mod.register_nation_live(_live)
    for key in keys:
        spec = COMPETITIONS[key]
        label = spec["label"]
        teams = {}
        finalists = []
        for pool in spec["pools"]:
            finalists.extend(_qualify(_pool_nations(pool, nation_list), pool["slots"], teams, key, label))
        # une nation ne peut pas être qualifiée deux fois (pools disjoints) ; sécurité
        seen, uniq = set(), []
        for n in finalists:
            if n.nom not in seen:
                seen.add(n.nom)
                uniq.append(n)
        if len(uniq) < 4:
            continue
        for t in teams.values():
            t.point = 0
        clubs = [_team(teams, n, key) for n in uniq]
        champion, finalist, groups, rounds = _finals(clubs, label, spec.get("format", "groups"))
        runs.append({"key": key, "spec": spec, "label": label, "teams": teams, "clubs": clubs, "champion": champion,
                     "finalist": finalist, "groups": groups, "rounds": rounds, "team_data": {}})
    return summary, runs


def _lineup_stats(events, finals_only_filter=None):
    """v12.10.4 : {nom: [matchs, buts, passes]} relus dans les événements de match (compositions + buteurs + passeurs)."""
    out = {}
    for ev in events:
        if finals_only_filter is not None and not finals_only_filter(ev):
            continue
        for name in ev["lineup"]:
            out.setdefault(name, [0, 0, 0])[0] += 1
        for sc in ev["scorers"]:
            out.setdefault(sc["name"], [0, 0, 0])[1] += sc["buts"]
        for pa in ev["passers"]:
            out.setdefault(pa["name"], [0, 0, 0])[2] += pa["passes"]
    return out


def distribute_season(runs, book, plist, a_squads, clist, season_label, injury_availability, season_bans=None):   # v13.7.9 : + season_bans
    """Temps 2 (appelé par players.player_saison, juste après les sélections A) : pour chaque équipe U21 engagée, dans l'ordre :
    effectif (même sélection que la A : quotas de la tactique du sélectionneur, vivier éligible, joueurs sans match en club
    remplacés) -> statuts -> temps de jeu / rotation -> compositions match par match -> buts, passes, clean sheets -> numéros et
    brassard. `a_squads` : listes A finales de la saison (leurs joueurs ne peuvent pas jouer en U21) ; `injury_availability` :
    {nom: part de saison disponible} (blessures). Les résultats sont rangés dans run[\"team_data\"][nation]."""
    _, coach_by_team = playing_time.coach_index(clist)
    slots_by_team = {team: coach_tactic_slots(c) for team, c in coach_by_team.items() if str(team).endswith(" U21")}
    by_nation = _players.group_players_by_nation(plist)
    a_ids = {nat: {id(p) for p in sq} for nat, sq in (a_squads or {}).items()}
    squads = {}                                   # nom de l'équipe -> effectif de la saison
    for run in runs:
        for t in run["teams"].values():
            nat = t.nation_name
            if t.nom in squads:
                continue
            pool, sq = _pick_squad(nat, t.nom, by_nation, a_ids, slots_by_team, False)   # v13.5.19 : code partagé avec play_season
            sq = _players._call_up_filter(sq, pool, temp_posts=False)   # inéligibles (0 match en club...) remplacés, comme en A
            if run["spec"].get("overage"):   # Jeux Olympiques : + joueurs de plus de 21 ans non retenus en A
                sq = sq + _overage(nat, by_nation, a_ids, sq)
            squads[t.nom] = sq
    if playing_time.ENABLED:
        playing_time.assign_u21_statuses(squads, coach_by_team, season_label, all_players=plist, post_slots_by_team=slots_by_team)
    _motifs = shirt_numbers.assign_u21_numbers(squads, season_label, player_list=plist)
    for _team_name, _mm in _motifs.items():          # motif d'attribution du numéro (continuité, fétiche, poste...) pour le journal
        for _p in squads[_team_name]:
            _p._u21n_number_motif = _mm.get(id(_p), "garde")
    captains = captaincy.assign_u21_captains(squads, season_label)
    set_pieces.assign_u21(squads)   # v13.6.1 : hiérarchie des tireurs de penalty / coup franc de chaque sélection U21
    for run in runs:
        for t in run["teams"].values():
            sq = squads[t.nom]
            n_matches = len(t.historique)
            slots = slots_by_team.get(t.nom)
            for p in sq:
                p._u21n_but = p._u21n_dpas = p._u21n_cleans = 0   # compteurs de la compétition (remis à zéro avant _distribute_matches)
            lineups = None
            if playing_time.ENABLED and n_matches > 0:
                avail = {p.name: injury_availability.get(p.name, 1.0) for p in sq}
                playing_time.simulate_and_store(sq, n_matches, "u21",
                                                rotation=playing_time.coach_profile(coach_by_team.get(t.nom))["rotation"],
                                                availability_by_name=avail, post_slots=slots)
                # v13.5.19 : comme les sélections A -- blessés (dates exactes des matchs U21) et suspendus du soir = ceux que le moteur a
                # utilisés pour le score (journal live) ; cartons posés dans les compositions
                _hist = t.historique
                _abs = match_detail.squad_absent_by_index(t.nom, _hist, sq)
                _inj = None
                if _abs is not None:
                    _names = {p.name for p in sq}
                    _inj = {n: {"carry": 0, "out": len(ix), "new": None, "n": n_matches, "club": t.nom, "abs": ix}
                            for n, ix in _abs.items() if n in _names}
                lineups = playing_time.build_match_lineups(sq, n_matches, "u21", post_slots=slots, injuries=_inj)
                _extras = match_detail.discipline(sq, lineups, "u21", f"{t.nom}|{random.random()}",
                                                  pre=match_detail.live_pre_for(t.nom, _hist))
                playing_time.apply_lineups(sq, lineups, "u21")
                import captaincy as _capt   # v13.6.0 : brassard match par match (hiérarchie C > VC > 3e...)
                _ucap_counts, _ucap_per = _capt.armband_matches(sq, lineups, "u21n_captain_rank")
                for _p in sq:
                    _p.matchs_capitanat_u21 = _ucap_counts.get(_p.name, 0)
                    _p.smatchs_capitanat_u21 = getattr(_p, "smatchs_capitanat_u21", 0) + _p.matchs_capitanat_u21
            else:
                avail = {}
                _extras = None
            _, events = _players._distribute_matches(sq, t.historique, "_u21n_but", "_u21n_dpas", availability_by_name=avail,
                                                     team_name=t.nation_name, lineups=lineups, cleans_attr="_u21n_cleans",
                                                     sp_scope="u21")   # v13.6.1 : hiérarchie des tireurs de penalty / coup franc U21
            if lineups is not None:   # v13.6.0 : porteur(s) du brassard de chaque match U21
                for _m, _ch in zip(events, _ucap_per):
                    _m["captain"] = _ch
            if lineups is not None and _extras is not None:   # v13.5.19 : détail de match + suspensions / cartons des U21
                match_detail.finalize(t.nom, events, sq, _extras, _players._match_xg_log(), _players._match_cond_log())
                match_negatif.record(t.nom, events, sq, {}, season_label, "nation", season_bans)   # v13.7.9 : + season_bans (suspensions de cartons des U21)
            run["team_data"][t.nation_name] = {"events": events, "squad": sq, "team": t,
                                               "captain": captains.get(t.nom)}


def _squad_logs_of(team_name, nation_name, label, season_label, squad, events, captain_pair):
    """v12.10.4 : entrées de u21n_squad_log (onglet Rôle & Position) d'une équipe pour UNE compétition : place dans l'effectif,
    numéro, statut (celui attribué par playing_time), brassard, temps de jeu (relu dans les compositions). Même format qu'avant."""
    n_matches = len(events)
    u = {}
    for ev in events:
        for name, e in ev["lineup"].items():
            row = u.setdefault(name, {"starts": 0, "entrees": 0, "minutes": 0})
            if e["titulaire"]:
                row["starts"] += 1
                row["minutes"] += e["sortie"] or 90
            else:
                row["entrees"] += 1
                row["minutes"] += max(1, 90 - (e["entree"] or 90))
    ranked = sorted(squad, key=lambda p: (-p.note, p.name))
    by_zone = {}
    for p in ranked:
        by_zone.setdefault(getattr(p.post, "zn", ""), []).append(p.name)
    out = {}
    for rank, p in enumerate(ranked, start=1):
        row = u.get(p.name) or {"starts": 0, "entrees": 0, "minutes": 0}
        zone = getattr(p.post, "zn", "")
        status = getattr(p, "u21_status", None)
        out[p.name] = {"saison": season_label, "competition": label, "equipe": team_name, "nation": nation_name,
                       "rang": rank, "taille": len(ranked), "poste": p.post.abrv,
                       "rang_poste": by_zone[zone].index(p.name) + 1, "taille_poste": len(by_zone[zone]),
                       "numero": getattr(p, "u21n_number", None),
                       "motif": (getattr(p, "_u21n_number_motif", None) or "garde"),
                       "statut": status if status is not None else playing_time.TITULAIRE,
                       "matchs": row["starts"] + row["entrees"], "matchs_equipe": n_matches,
                       "titularisations": row["starts"], "entrees": row["entrees"], "minutes": row["minutes"], "brassard": None}
    if captain_pair:
        for role, p in zip(("Capitaine", "Vice-capitaine"), captain_pair):
            if p is not None and p.name in out:
                out[p.name]["brassard"] = role
    return out


def finalize_season(runs, summary, book, coach_list, season_label):
    """Temps 3 (appelé par run_simulation après player_saison, avant record_awards) : records des nations, statistiques / journaux /
    titres des joueurs, titres des sélectionneurs, distinctions de chaque compétition ; complète `summary` (déjà dans l'historique).
    Même contenu qu'avant la 12.10.4 : seule la source des compositions et des buts a changé (distribute_season)."""
    import player_history
    for run in runs:
        key, label, clubs = run["key"], run["label"], run["clubs"]
        champion, finalist, groups, rounds = run["champion"], run["finalist"], run["groups"], run["rounds"]
        comp_scorers, comp_assisters, award_rows, match_events = {}, {}, [], {}
        comp_squads = {nat: td["squad"] for nat, td in run["team_data"].items()}
        finalist_names = {c.nation_name for c in clubs}
        for t in run["teams"].values():
            e = _entry(book, t.nation_name)
            for h in t.historique:
                e["matches"] += 1
                e["gf"] += h["score_pour"]
                e["ga"] += h["score_contre"]
                e[{"victoire": "w", "nul": "d", "defaite": "l"}[h["resultat"]]] += 1
                diff = h["score_pour"] - h["score_contre"]
                rec = {"saison": season_label, "competition": label, "adversaire": h["adversaire"].replace(" U21", ""),
                       "score": f"{h['score_pour']}-{h['score_contre']}"}
                # v12.6.1 : journal des matchs de la sélection U21 (500 derniers)
                e["log"].append(dict(rec, resultat=h["resultat"], match_id=h.get("match_id")))
                del e["log"][:-500]
                if diff > 0 and (e["best_win"] is None or diff > e["best_win"]["diff"]):
                    e["best_win"] = dict(rec, diff=diff)
                if diff < 0 and (e["worst_loss"] is None or -diff > e["worst_loss"]["diff"]):
                    e["worst_loss"] = dict(rec, diff=-diff)
            td = run["team_data"].get(t.nation_name)
            if td is None:
                continue
            squad, _ev = td["squad"], td["events"]
            _by_name = {p_.name: p_ for p_ in squad}
            _logs = _squad_logs_of(t.nom, t.nation_name, label, season_label, squad, _ev, td["captain"])
            _nums = {n: v["numero"] for n, v in _logs.items()}
            # événements de match : tour (v12.10.1), numéro / poste / nationalité (v12.10.2)
            match_events[t.nation_name] = [dict(x, phase=x["competition"],
                                                competition=(label if "Qualifications" not in str(x["competition"]) else x["competition"]),
                                                tour=(x.get("tour") or stage_label(x["competition"])))
                                           for x in _ev]
            for x in match_events[t.nation_name]:
                for n_, le in x["lineup"].items():
                    le["number"] = _nums.get(n_)
                    _pl = _by_name.get(n_)
                    if _pl is not None:
                        le["post"] = getattr(getattr(_pl, "post", None), "abrv", None)
                        le["nat"] = getattr(getattr(_pl, "nat", None), "gent", "")
            _all = _lineup_stats(_ev)
            _fin = _lineup_stats(_ev, lambda ev_: "Qualifications" not in str(ev_.get("competition")))
            for name, (m, b, d) in _fin.items():
                p = _by_name.get(name)
                if p is None:
                    continue
                if b:
                    comp_scorers[name] = [name, t.nation_name, comp_scorers.get(name, [0, 0, 0])[2] + b]
                if d:
                    comp_assisters[name] = [name, t.nation_name, comp_assisters.get(name, [0, 0, 0])[2] + d]
                award_rows.append((p, t.nation_name, m, b, d))
            for name, (m, b, d) in _all.items():
                p = _by_name.get(name)
                if p is None:
                    continue
                p.u21n_matchs = getattr(p, "u21n_matchs", 0) + m
                p.u21n_buts = getattr(p, "u21n_buts", 0) + b
                p.u21n_dpas = getattr(p, "u21n_dpas", 0) + d
                # v12.10.4 : clean sheets en sélection U21 (comme cleans_nat en A, v12.8.0)
                p.u21n_cleans = getattr(p, "u21n_cleans", 0) + (getattr(p, "_u21n_cleans", 0) or 0)
                if getattr(p, "u21n_log", None) is None:
                    p.u21n_log = []
                _f = _fin.get(name) or [0, 0, 0]
                p.u21n_log.append({"saison": season_label, "competition": label, "equipe": t.nom, "matchs": m, "buts": b, "dpas": d,
                                   "f_matchs": _f[0], "f_buts": _f[1], "f_dpas": _f[2],
                                   "cleans": getattr(p, "_u21n_cleans", 0) or 0})
                if getattr(p, "u21n_squad_log", None) is None:
                    p.u21n_squad_log = []
                p.u21n_squad_log.append(_logs[name])
                e["caps"][name] = e["caps"].get(name, 0) + m
                if b:
                    e["scorers"][name] = e["scorers"].get(name, 0) + b
                if d:
                    e["assists"][name] = e["assists"].get(name, 0) + d
            # joueurs retenus mais sans match : journal de l'effectif (statut, numéro) comme les autres
            for name, p in _by_name.items():
                if name not in _all:
                    if getattr(p, "u21n_squad_log", None) is None:
                        p.u21n_squad_log = []
                    p.u21n_squad_log.append(_logs[name])
        # --- historique par nation (phase finale) + titres
        for c in clubs:
            e = _entry(book, c.nation_name)
            if c is champion:
                res = "Vainqueur"
            elif c is finalist:
                res = "Finaliste"
            else:
                res = _reached(rounds, c.nation_name) if rounds else "Phase finale"
            e["history"].append({"saison": season_label, "competition": label, "key": key, "resultat": res})
        _entry(book, champion.nation_name)["titles"].setdefault(key, []).append(season_label)
        if finalist is not None:
            _entry(book, finalist.nation_name)["finals"].setdefault(key, []).append(season_label)
        # --- titres des joueurs de l'équipe championne
        for p in comp_squads.get(champion.nation_name, []):
            if getattr(p, "trophy_history", None) is None:
                p.trophy_history = []
            p.trophy_history.append({"saison": season_label, "kind": title_kind(key), "competition": label,
                                     "equipe": champion.nom})
            setattr(p, title_kind(key), getattr(p, title_kind(key), 0) + 1)
        # v12.6.1 : le sélectionneur de la sélection U21 championne reçoit le titre (palmarès de sa fiche entraîneur)
        for c in coach_list or []:
            if getattr(c, "club", None) == champion.nom and getattr(c, "team_type", "club") == "selection":
                if getattr(c, "trophy_history", None) is None:
                    c.trophy_history = []
                c.trophy_history.append({"saison": season_label, "kind": title_kind(key), "competition": label,
                                         "equipe": champion.nom, "major": False})
                setattr(c, title_kind(key), getattr(c, title_kind(key), 0) + 1)
                break
        # v12.6.3 : distinctions de la compétition (meilleur buteur / passeur, MVP, équipe type), créditées à « <nation> U21 »
        semis = [l.nation_name for lbl, res in rounds if "demi" in str(lbl).lower() for w, l, sc, mid in res]
        awards = player_history.award_u21_selection(key, season_label, award_rows, champion.nation_name,
                                                    finalist.nation_name if finalist else None, semis)
        # v12.6.4 : tireurs des séances de tirs au but (mêmes règles que table.penalty_takers pour les sélections seniors)
        penalty_shooters = {}
        for _lbl, _res in rounds:
            for w, l, sc, mid in _res:
                pen = _u21c.PENALTIES.get(mid)
                if pen:
                    pw, pl = (pen["pa"], pen["pb"]) if pen["a"] == w.nom else (pen["pb"], pen["pa"])
                    penalty_shooters[mid] = {
                        w.nation_name: _u21c.shooters_of(None, w.nation_name, pw, pen["attempts"], comp_squads),
                        l.nation_name: _u21c.shooters_of(None, l.nation_name, pl, pen["attempts"], comp_squads)}
        print(f"[U21 sélections {season_label}] {label} : {champion.nation_name} bat "
              f"{finalist.nation_name if finalist else '?'} (finale)" if rounds else
              f"[U21 sélections {season_label}] {label} : {champion.nation_name} champion")
        summary["competitions"].append({
            "key": key, "label": label, "champion": champion.nation_name,
            "finalist": finalist.nation_name if finalist else None,
            "participants": sorted(finalist_names), "groups": groups,
            "rounds": [(lbl, [(w.nation_name, l.nation_name, sc, mid) for w, l, sc, mid in res]) for lbl, res in rounds],
            "scorers": sorted(comp_scorers.values(), key=lambda r: (-r[2], r[0]))[:5],
            "assisters": sorted(comp_assisters.values(), key=lambda r: (-r[2], r[0]))[:5],
            "match_events": match_events, "penalty_shooters": penalty_shooters,
            "player_of_competition": (awards or {}).get("player_of_competition"),
            "team_of_competition": (awards or {}).get("team_of_competition"),
        })
    return summary
