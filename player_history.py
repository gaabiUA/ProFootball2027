# -*- coding: utf-8 -*-
"""
player_history.py — Palmarès DATÉ et distinctions des JOUEURS.

Même principe que le palmarès des entraîneurs (coaches.py : trophy_history /
award_history), appliqué aux joueurs :

  * p.trophy_history : une entrée par titre collectif remporté
        {saison, kind, competition, equipe}
    `equipe` est le club (titre de club) ou la nation (titre de sélection)
    au moment du titre. Pour un titre de CLUB, `equipe` est ensuite mise à
    jour par apply_post_transfer_club() une fois le mercato de la saison
    joué : le mercato est considéré, côté fiction du jeu, comme s'étant
    déroulé avant le début de la saison, donc le club affiché sur la fiche
    est celui que le joueur vient de rejoindre, pas celui avec lequel il a
    disputé la compétition (les titres de SÉLECTION ne sont pas concernés,
    un transfert de club ne change pas la nation).
  * p.award_history : une entrée par distinction individuelle
        {saison, kind, label, equipe}     (Ballon d'Or, Golden Boy...)

Les compteurs carrière historiques du joueur (p.ucl, p.champ, p.bo...) restent
la source des TOTAUX ; les historiques ne servent qu'au détail daté. On ne
touche donc pas à la logique de simulation : on mesure, chaque saison, ce que
les compteurs ont gagné (delta avant/après) et on rattache ce delta au
libellé/à l'équipe du titre (coaches.TITLE_LOG pour les trophées).
"""

import coaches
import players

# Noms de compteurs Player qui portent un titre collectif.
CLUB_TITLE_ATTRS = ("ucl", "uel", "uecl", "usc", "champ", "cupn", "sup_cupn")
NATION_TITLE_ATTRS = ("wc", "euro", "copa_america", "can", "coupe_asie",
                      "coupe_oceanie", "nation_league")
ALL_TITLE_ATTRS = CLUB_TITLE_ATTRS + NATION_TITLE_ATTRS

# Attention : côté JOUEUR, "usc" = Supercoupe d'Europe et "sup_cupn" =
# supercoupes nationales, l'inverse des "kind" de coaches.py.
PLAYER_TROPHY_LABELS = {
    "ucl": "Ligue des Champions", "uel": "Ligue Europa",
    "uecl": "Ligue Europa Conférence", "usc": "Supercoupe d'Europe",
    "champ": "Championnat national", "cupn": "Coupe nationale",
    "sup_cupn": "Supercoupe nationale",
    "wc": "Coupe du Monde", "euro": "Euro", "copa_america": "Copa América",
    "can": "Coupe d'Afrique des Nations", "coupe_asie": "Coupe d'Asie des Nations",
    "coupe_oceanie": "Coupe d'Océanie", "nation_league": "Ligue des Nations",
}

# kind de coaches.credit_trophy -> compteur du joueur.
_PLAYER_ATTR_BY_COACH_KIND = {
    "ucl": "ucl", "uel": "uel", "uecl": "uecl",
    "sup_cupn": "usc",      # Supercoupe d'Europe
    "usc": "sup_cupn",      # Supercoupe nationale
    "champ": "champ", "cupn": "cupn", "lcup": "cupn",
    "wc": "wc", "euro": "euro", "copa_america": "copa_america", "can": "can",
    "coupe_asie": "coupe_asie", "coupe_oceanie": "coupe_oceanie",
    "nation_league": "nation_league",
}

# (compteur Player, libellé) des distinctions individuelles, dans l'ordre
# d'affichage. Yashin et Ballon d'Or Africain sont ajoutés tels quels : leur
# compteur reste à 0 pour un joueur non concerné.
AWARD_FIELDS = (
    ("bo", "Ballon d'Or"),
    ("gobo", "Golden Boy"),
    ("toty", "Équipe Type de l'Année (TOTY)"),
    ("uefam", "UEFA Man of the Year"),
    ("sdom", "Soulier d'Or Mondial"),
    ("pk", "Prix Puskás (plus beau but)"),
    ("yas", "Trophée Yashin (meilleur gardien)"),
    ("bocaf", "Ballon d'Or Africain"),
)
AWARD_ATTRS = tuple(k for k, _ in AWARD_FIELDS)
AWARD_LABELS = dict(AWARD_FIELDS)

# v12.6.3 : ---- DISTINCTIONS DES COMPÉTITIONS U21 ----
# (clé de compétition, suffixe de compteur, complément de libellé). Sélections U21 : clés de u21_nations.COMPETITIONS (copie
# volontaire : u21_nations importe players, qui importe ce module). Clubs U21 : Championnat U21 national, Youth League.
U21_SEL_COMPS = (
    ("euro", "u21_euro", "de l'Euro U21"),
    ("copa", "u21_copa", "de la Copa América U21"),
    ("can", "u21_can", "de la Coupe d'Afrique des Nations U21"),
    ("asie", "u21_asie", "de la Coupe d'Asie des Nations U21"),
    ("oceanie", "u21_oceanie", "de la Coupe d'Océanie U21"),
    ("jo", "u21_jo", "des Jeux Olympiques"),
    ("wc", "u21_wc", "de la Coupe du Monde U21"),
    ("arab", "u21_arab", "de la Coupe Arabe U21"),
    ("six", "u21_six", "du Six Nations Foot U21"),
    ("gold", "u21_gold", "de la Gold Cup U21"),
)
U21_CLUB_COMPS = (
    ("champ", "u21_champ", "du Championnat U21"),
    ("youth", "u21_youth", "de la Youth League"),
)
_U21_ALL = U21_SEL_COMPS + U21_CLUB_COMPS
U21_SCORER_AWARD_FIELDS = tuple(
    f for _k, suf, de in _U21_ALL
    for f in ((f"mb_{suf}", f"Meilleur buteur {de}"), (f"mp_{suf}", f"Meilleur passeur {de}")))
U21_MVP_AWARD_FIELDS = tuple((f"mvp_{suf}", f"Meilleur joueur {de}") for _k, suf, de in _U21_ALL)
U21_TOTC_AWARD_FIELDS = tuple((f"totc_{suf}", f"Équipe Type {de}") for _k, suf, de in _U21_ALL)
U21_SEL_SUFFIXES = tuple(suf for _k, suf, _d in U21_SEL_COMPS)
U21_ATTRS_BY_KEY = {("sel" if (k, suf, de) in U21_SEL_COMPS else "club", k): suf for k, suf, de in _U21_ALL}

# 9.8 : distinctions de "meilleur buteur" / "meilleur passeur", par
# compétition (championnat national — toutes ligues confondues, un seul
# titre par pays et par saison —, les 3 coupes d'Europe séparément, et les
# compétitions de sélection nationale séparément). Volontairement TENUES À
# L'ÉCART de AWARD_ATTRS/AWARD_FIELDS ci-dessus : ces dernières sont
# attribuées par le mécanisme générique snapshot_awards()/record_awards()
# (delta avant/après player_saison(), libellé générique AWARD_LABELS[attr]),
# alors que le libellé voulu ici doit rester spécifique à la compétition
# (ex : "Meilleur buteur de la Ligue des Champions"), pas juste au nom du
# compteur. Ces distinctions sont donc attribuées "à la main", juste après
# player_saison() (cf. run_simulation.py::_award_top_scorers_passers), qui
# incrémente directement le compteur ET ajoute l'entrée à p.award_history —
# même principe que coaches.coach_of_the_season(). Si elles étaient en plus
# listées dans AWARD_ATTRS, record_awards() détecterait le même delta et
# ajouterait une SECONDE entrée (générique) pour le même événement : à ne
# jamais faire.
#
# L'affichage sur la fiche joueur (report_generator.py::_player_awards_html)
# les traite néanmoins comme les distinctions "classiques" pour les badges
# de synthèse (en plus de AWARD_FIELDS) ; le tableau détaillé, lui, lit déjà
# p.award_history dans son ensemble et n'a besoin d'aucune adaptation.
SCORER_AWARD_FIELDS = (
    ("mb_champ", "Meilleur buteur du championnat"),
    ("mp_champ", "Meilleur passeur du championnat"),
    ("mb_ucl", "Meilleur buteur de la Ligue des Champions"),
    ("mp_ucl", "Meilleur passeur de la Ligue des Champions"),
    ("mb_uel", "Meilleur buteur de la Ligue Europa"),
    ("mp_uel", "Meilleur passeur de la Ligue Europa"),
    ("mb_uecl", "Meilleur buteur de la Ligue Europa Conférence"),
    ("mp_uecl", "Meilleur passeur de la Ligue Europa Conférence"),
    ("mb_wc", "Meilleur buteur de la Coupe du Monde"),
    ("mp_wc", "Meilleur passeur de la Coupe du Monde"),
    ("mb_euro", "Meilleur buteur de l'Euro"),
    ("mp_euro", "Meilleur passeur de l'Euro"),
    ("mb_copa", "Meilleur buteur de la Copa América"),
    ("mp_copa", "Meilleur passeur de la Copa América"),
    ("mb_can", "Meilleur buteur de la Coupe d'Afrique des Nations"),
    ("mp_can", "Meilleur passeur de la Coupe d'Afrique des Nations"),
    ("mb_asie", "Meilleur buteur de la Coupe d'Asie des Nations"),
    ("mp_asie", "Meilleur passeur de la Coupe d'Asie des Nations"),
    ("mb_oceanie", "Meilleur buteur de la Coupe d'Océanie"),
    ("mp_oceanie", "Meilleur passeur de la Coupe d'Océanie"),
    ("mb_lnations", "Meilleur buteur de la Ligue des Nations"),
    ("mp_lnations", "Meilleur passeur de la Ligue des Nations"),
) + U21_SCORER_AWARD_FIELDS   # v12.6.3 : + compétitions U21
SCORER_AWARD_ATTRS = tuple(k for k, _ in SCORER_AWARD_FIELDS)
SCORER_AWARD_LABELS = dict(SCORER_AWARD_FIELDS)

# kind -> (compteur buteur, compteur passeur, étiquette(s) `competition` des
# matchs de club.historique à retenir). Les 3 coupes d'Europe utilisent la
# MÊME étiquette du barrage jusqu'aux demies, et une étiquette légèrement
# différente pour la finale (cf. competition.py::europa_cup, qui ajoute
# " - Finale" uniquement sur ce dernier match) : on prend donc les deux.
EUROPE_COMPS = {
    "ucl": ("mb_ucl", "mp_ucl", {"Ligue des Champions", "Ligue des Champions - Finale"}),
    "uel": ("mb_uel", "mp_uel", {"Ligue Europa", "Ligue Europa - Finale"}),
    "uecl": ("mb_uecl", "mp_uecl", {"Ligue Europa Conférence", "Ligue Europa Conférence - Finale"}),
}

# kind -> (compteur buteur, compteur passeur, étiquette `competition` des
# matchs de nation_historique). Comparaison stricte (pas de préfixe) : les
# matchs de qualification sont étiquetés "<compétition> - Qualifications"
# et ne doivent PAS compter pour le titre de meilleur buteur du tournoi.
SELECTION_COMPS = {
    "wc": ("mb_wc", "mp_wc", "Coupe du Monde"),
    "euro": ("mb_euro", "mp_euro", "Euro"),
    "copa_america": ("mb_copa", "mp_copa", "Copa América"),
    "can": ("mb_can", "mp_can", "Coupe d'Afrique des Nations"),
    "coupe_asie": ("mb_asie", "mp_asie", "Coupe d'Asie des Nations"),
    "coupe_oceanie": ("mb_oceanie", "mp_oceanie", "Coupe d'Océanie"),
    "nation_league": ("mb_lnations", "mp_lnations", "UEFA Nations League"),
}

_NON_TEAM = {"Libre", "Retraite", "Suspendu", "Not_Selected", "Free", "Sans club", "", None}

# Statuts "sans club cette saison" : le joueur n'a disputé aucun match (ni en
# club, ni en sélection) et ne doit donc pas non plus hériter des titres
# remportés par son dernier club / sa nation pendant la saison de sa
# libération ou de sa suspension. "Retraite" est volontairement absent : un
# joueur qui prend sa retraite a bien joué sa dernière saison.
_NO_CLUB_STATUS = {"Libre", "Suspendu", "Free", "Sans club"}


def _reconstruct_trophies(p):
    """Palmarès \"best effort\" pour un joueur qui n'a pas encore d'historique
    daté (sauvegarde antérieure) : saison et équipe inconnues (\"—\")."""
    history = []
    for attr in ALL_TITLE_ATTRS:
        for _ in range(int(getattr(p, attr, 0) or 0)):
            history.append({"saison": "—", "kind": attr,
                            "competition": PLAYER_TROPHY_LABELS[attr], "equipe": None})
    return history


def _reconstruct_awards(p):
    history = []
    for attr in AWARD_ATTRS:
        for _ in range(int(getattr(p, attr, 0) or 0)):
            history.append({"saison": "—", "kind": attr,
                            "label": AWARD_LABELS[attr], "equipe": None})
    return history


def ensure_player_history(p):
    """Crée trophy_history / award_history sur un joueur qui n'en a pas
    (idempotent). À appeler AVANT que la saison ne fasse bouger les
    compteurs, sinon les titres de la saison seraient comptés deux fois."""
    if not hasattr(p, "trophy_history"):
        p.trophy_history = _reconstruct_trophies(p)
    if not hasattr(p, "award_history"):
        p.award_history = _reconstruct_awards(p)
    return p


def trophy_history_of(p):
    """Historique daté du joueur pour le rapport (sans muter l'objet)."""
    h = getattr(p, "trophy_history", None)
    return h if h is not None else _reconstruct_trophies(p)


def award_history_of(p):
    h = getattr(p, "award_history", None)
    return h if h is not None else _reconstruct_awards(p)


# ---------------------------------------------------------------------------
# Trophées collectifs : snapshot avant europe()/national(), enregistrement après
# ---------------------------------------------------------------------------

def snapshot_titles(plist):
    """Mémorise, pour chaque joueur, ses compteurs de titres AVANT les
    compétitions de la saison (europe() + national())."""
    for p in plist:
        ensure_player_history(p)
        p._title_base = {a: getattr(p, a, 0) for a in ALL_TITLE_ATTRS}


def record_titles(plist, season=None):
    """À appeler APRÈS europe()/national() et AVANT player_saison() (les
    transferts n'ont pas encore changé p.club). Rattache chaque titre du
    journal coaches.TITLE_LOG aux joueurs dont le compteur a réellement
    augmenté ET qui représentaient l'équipe titrée."""
    season = season or coaches.current_season()
    log = list(coaches.TITLE_LOG)
    if not log:
        return
    for p in plist:
        base = getattr(p, "_title_base", None)
        if base is None:
            continue
        remaining = {a: getattr(p, a, 0) - base.get(a, 0) for a in ALL_TITLE_ATTRS}
        if not any(v > 0 for v in remaining.values()):
            continue
        club = getattr(p, "club", None)
        nation = getattr(getattr(p, "nat", None), "nom", None)
        for entry in log:
            attr = _PLAYER_ATTR_BY_COACH_KIND.get(entry["kind"])
            if attr is None or remaining.get(attr, 0) <= 0:
                continue
            team = entry["equipe"]
            is_nation_title = attr in NATION_TITLE_ATTRS
            if team != (nation if is_nation_title else club):
                continue
            remaining[attr] -= 1
            p.trophy_history.append({
                "saison": entry.get("saison") or season, "kind": attr,
                "competition": entry["competition"], "equipe": team,
            })
        # Filet de sécurité : compteur en hausse sans entrée de journal
        # correspondante -> on garde quand même une ligne (libellé générique).
        for attr, left in remaining.items():
            for _ in range(max(0, left)):
                p.trophy_history.append({
                    "saison": season, "kind": attr,
                    "competition": PLAYER_TROPHY_LABELS[attr],
                    "equipe": nation if attr in NATION_TITLE_ATTRS else club,
                })


def revoke_season_titles(p, season=None):
    """Retire à `p` TOUS les titres collectifs (club ET sélection) gagnés
    pendant la saison en cours : compteurs carrière remis à leur valeur
    d'avant la saison (instantané `_title_base` de snapshot_titles()) et
    lignes datées de cette saison supprimées de trophy_history.

    Sert pour un joueur devenu Libre ou Suspendu cette saison : dans la
    fiction du jeu il n'a joué aucun match (cf. players.py::player_saison),
    il n'a donc pas pu être champion avec son dernier club ni avec sa nation.
    Renvoie le nombre de titres retirés."""
    base = getattr(p, "_title_base", None)
    if base is None:
        return 0
    season = season or coaches.current_season()
    history = getattr(p, "trophy_history", None)
    removed = 0
    for attr in ALL_TITLE_ATTRS:
        gained = int(getattr(p, attr, 0) or 0) - int(base.get(attr, 0) or 0)
        if gained <= 0:
            continue
        setattr(p, attr, int(base.get(attr, 0) or 0))
        removed += gained
        if history:
            left = gained
            for entry in [e for e in reversed(history)
                          if e.get("kind") == attr and e.get("saison") == season]:
                if left <= 0:
                    break
                history.remove(entry)
                left -= 1
    if removed:
        if hasattr(p, "get_trophies"):
            p.get_trophies()
        # La ligne de la saison en cours dans season_history a été écrite par
        # player_saison() AVANT cette révocation : on y remet le bon total.
        season_rows = getattr(p, "season_history", None)
        if season_rows and hasattr(p, "trophies"):
            season_rows[-1]["trophees_carriere_cumules"] = p.trophies
    return removed


def apply_post_transfer_club(plist, season=None):
    """À appeler APRÈS player_saison() (transferts effectués). Dans la
    fiction du jeu, le mercato est réputé s'être déroulé AVANT le début de
    la saison (cf. les stats \"buts\"/\"passes décisives\" de la saison, déjà
    comptées pour le nouveau club) : un joueur transféré cette saison a donc
    \"disputé\" toute la saison avec son nouveau club, pas avec l'ancien.

    record_titles() a forcément enregistré les titres de CLUB de cette
    saison avec l'ancien club (seul club connu à ce moment-là, avant le
    mercato de player_saison()). Pour un joueur réellement transféré vers un
    autre club, ce n'est donc pas qu'un simple problème d'étiquette : ces
    titres ne lui appartiennent plus (il n'a jamais porté le maillot de son
    ancien club cette saison, fictivement), et ce sont les titres
    éventuellement remportés par son NOUVEAU club cette même saison
    (coaches.TITLE_LOG) qui doivent lui être crédités à la place — y
    compris sur ses compteurs carrière (p.ucl, p.champ...), pas seulement
    dans le détail affiché.

    Un joueur RETRAITÉ garde son dernier club connu (`_club_pre_transfer`,
    posé par run_simulation.py juste avant record_titles) : il a joué sa
    dernière saison, ses titres restent inchangés. Un joueur devenu LIBRE ou
    SUSPENDU, lui, n'a joué aucun match cette saison : tous ses titres de la
    saison (club ET sélection) lui sont retirés (revoke_season_titles).
    Pour un simple transfert vers un autre club, les titres de SÉLECTION ne
    sont jamais touchés : un transfert de club ne change pas la nation."""
    season = season or coaches.current_season()
    log = [e for e in coaches.TITLE_LOG if e.get("kind") in _PLAYER_ATTR_BY_COACH_KIND]
    for p in plist:
        # Joueur devenu Libre / Suspendu cette saison : aucun match joué, donc
        # aucun titre de la saison (club comme sélection), cf. revoke_season_titles.
        if (getattr(p, "club", None) in _NO_CLUB_STATUS
                and not getattr(p, "_national_filler", False)):
            revoke_season_titles(p, season)
            continue
        history = getattr(p, "trophy_history", None)
        # 11.1.9 : BUGFIX -- `if not history: continue` ignorait tout joueur à
        # l'historique VIDE (un jeune de centre de formation qui n'a encore rien
        # gagné) : transféré cette saison, il ne recevait jamais les titres de son
        # NOUVEAU club. Seul un historique absent (None) est à écarter ; une liste
        # vide est un cas normal.
        if history is None:
            continue
        old_club = getattr(p, "_club_pre_transfer", None)
        new_club = getattr(p, "club", None)
        if new_club in _NON_TEAM or new_club == "Suspendu":
            # Joueur sans club actif après le mercato (retraite, libre,
            # suspendu) : pas de nouveau club vers lequel réattribuer les
            # titres, on se contente de figer l'affichage sur le dernier
            # club connu (comportement historique, aucun recrédit).
            fallback = old_club or new_club
            if not fallback:
                continue
            for entry in history:
                if entry.get("saison") == season and entry.get("kind") in CLUB_TITLE_ATTRS:
                    entry["equipe"] = fallback
            continue
        if not new_club or not old_club or new_club == old_club:
            continue  # pas de transfert réel cette saison : rien à corriger
        # Retire les titres gagnés cette saison avec l'ANCIEN club (le
        # joueur ne l'a fictivement jamais porté cette saison) et décrémente
        # le compteur carrière correspondant.
        for entry in [e for e in history if e.get("saison") == season
                      and e.get("kind") in CLUB_TITLE_ATTRS
                      and e.get("equipe") == old_club]:
            history.remove(entry)
            attr = entry["kind"]
            setattr(p, attr, max(0, int(getattr(p, attr, 0) or 0) - 1))
        # Crédite à la place ce que le NOUVEAU club a réellement gagné cette
        # saison (journal coaches.TITLE_LOG), y compris le compteur carrière.
        for entry in log:
            if entry.get("equipe") != new_club:
                continue
            attr = _PLAYER_ATTR_BY_COACH_KIND.get(entry["kind"])
            if attr is None or attr not in CLUB_TITLE_ATTRS:
                continue
            p.trophy_history.append({
                "saison": entry.get("saison") or season, "kind": attr,
                "competition": entry["competition"], "equipe": new_club,
            })
            setattr(p, attr, int(getattr(p, attr, 0) or 0) + 1)


# ---------------------------------------------------------------------------
# v12.5.4 : titres U21 (Championnat U21, Youth League) alignés sur le club RÉEL de la saison
# ---------------------------------------------------------------------------
U21_TITLE_KINDS = ("u21_champ", "youth_league")   # v12.5.4


def sync_u21_titles(plist, u21_history):
    """v12.5.4 : à appeler APRÈS player_saison() et apply_post_transfer_club(). Les titres U21 sont attribués par
    u21_competitions.play_season() AVANT le mercato, aux joueurs alors inscrits dans l'équipe titrée. Or, dans la fiction du
    jeu, le mercato est réputé avoir eu lieu avant la saison : les matchs (donc la finale) sont comptés pour le club
    d'ARRIVÉE (season_history). Un joueur descendu à l'U21 après la compétition (ex. Frimpong, Liverpool -> Liverpool U21) avait
    disputé la finale mais n'avait pas le titre ; un joueur monté en équipe première l'avait sans l'avoir joué.
    On aligne donc, pour CHAQUE saison U21 connue, le palmarès daté sur le club indiqué par la ligne season_history de la
    saison : titre ajouté si ce club est titré, retiré sinon (compteurs u21_champ / youth_league corrigés). Idempotent : sert
    aussi de réparation pour les sauvegardes existantes. Un joueur sans ligne season_history pour la saison n'est pas touché.
    Renvoie (titres ajoutés, titres retirés)."""
    added = removed = 0
    # {saison: {équipe: [(kind, libellé)]}}
    expected = {}
    for summ in u21_history or []:
        season = summ.get("season")
        if not season:
            continue
        teams = expected.setdefault(season, {})
        for nat in summ.get("national") or []:
            teams.setdefault(nat["champion"], []).append(("u21_champ", f"Championnat U21 ({nat['country']})"))
        yl = summ.get("youth_league")
        if yl and yl.get("champion"):
            teams.setdefault(yl["champion"], []).append(("youth_league", "Youth League"))
    if not expected:
        return 0, 0
    for p in plist:
        rows = getattr(p, "season_history", None)
        if not rows:
            continue
        by_season = {r.get("saison"): r.get("club") for r in rows}
        history = getattr(p, "trophy_history", None)
        for season, teams in expected.items():
            if season not in by_season:
                continue
            want = [(k, lbl, team) for team, lst in teams.items() if team == by_season[season] for (k, lbl) in lst]
            have = [e for e in (history or []) if e.get("saison") == season and e.get("kind") in U21_TITLE_KINDS]
            for e in have:
                if (e["kind"], e.get("competition"), e.get("equipe")) in [(k, l, t) for k, l, t in want]:
                    continue
                history.remove(e)
                setattr(p, e["kind"], max(0, int(getattr(p, e["kind"], 0) or 0) - 1))
                removed += 1
            for k, lbl, team in want:
                if any(e["kind"] == k and e.get("competition") == lbl and e.get("equipe") == team
                       for e in (history or []) if e.get("saison") == season):
                    continue
                if history is None:
                    history = p.trophy_history = []
                history.append({"saison": season, "kind": k, "competition": lbl, "equipe": team})
                setattr(p, k, int(getattr(p, k, 0) or 0) + 1)
                added += 1
    return added, removed


# ---------------------------------------------------------------------------
# Distinctions individuelles : snapshot avant player_saison, enregistrement après
# ---------------------------------------------------------------------------

def _dedupe_reconstructed_awards(p):
    """11.1.9 : répare les sauvegardes touchées par le doublon de distinction
    (ex. Golden Boy affiché une fois « — / sans club » et une fois avec saison et
    club). Quand une distinction a plus de lignes que son compteur carrière, on
    retire d'abord les lignes reconstruites (saison « — »)."""
    history = getattr(p, "award_history", None)
    if not history:
        return
    for attr in AWARD_ATTRS:
        entries = [e for e in history if e.get("kind") == attr]
        excess = len(entries) - int(getattr(p, attr, 0) or 0)
        if excess <= 0:
            continue
        for e in [e for e in entries if e.get("saison") == "—"][:excess]:
            history.remove(e)


def snapshot_awards(plist):
    for p in plist:
        ensure_player_history(p)
        _dedupe_reconstructed_awards(p)
        p._award_base = {a: getattr(p, a, 0) for a in AWARD_ATTRS}


def award_top_scorer(p, attr, season, equipe, label=None):
    """Crédite `p` d'une distinction de meilleur buteur/passeur (cf.
    SCORER_AWARD_FIELDS ci-dessus) : incrémente le compteur carrière et
    ajoute une ligne à p.award_history. `label` permet de préciser la
    compétition exacte (ex : nom du championnat) ; à défaut, on retombe sur
    le libellé générique de SCORER_AWARD_LABELS."""
    ensure_player_history(p)
    setattr(p, attr, int(getattr(p, attr, 0) or 0) + 1)
    p.award_history.append({
        "saison": season, "kind": attr,
        "label": label or SCORER_AWARD_LABELS.get(attr, attr),
        "equipe": equipe,
    })


def award_scorer_titles(plist, club_league_info, season=None):
    """Détermine et crédite, pour la saison qui vient d'être jouée, les
    distinctions de meilleur buteur / meilleur passeur :
      - un titre par CHAMPIONNAT national (regroupement des clubs fourni par
        `club_league_info`, cf. run_simulation.py — un dict club -> {"label":
        "Ligue 1 (France)", ...}), toutes divisions confondues au sein d'un
        même championnat n'étant PAS mélangées entre elles (chaque pays a son
        propre titre) ;
      - un titre par COUPE D'EUROPE (Ligue des Champions / Europa / Europa
        Conférence), toutes disputées par des clubs de pays différents ;
      - un titre par COMPÉTITION DE SÉLECTION disputée cette saison (Coupe du
        Monde, Euro, Copa América, CAN, Coupe d'Asie, Coupe d'Océanie, Ligue
        des Nations) — les qualifications ne comptent pas.

    À appeler APRÈS player_saison() (season_history[-1] doit déjà contenir
    les matchs de la saison, avec leur étiquette `competition`, cf.
    players.py::_distribute_matches / _distribute_nation_matches) et AVANT
    record_awards() — cf. le commentaire sur SCORER_AWARD_FIELDS plus haut :
    ces distinctions ne doivent PAS être (re)détectées par record_awards().

    Ne fait rien pour un joueur sans ligne season_history pour la saison en
    cours (garde-fou : joueur créé/retiré en cours de traitement)."""
    season = season or coaches.current_season()

    champ_best, champ_pass_best = {}, {}
    europe_best = {k: (0, None) for k in EUROPE_COMPS}
    europe_pass_best = {k: (0, None) for k in EUROPE_COMPS}
    selec_best = {k: (0, None) for k in SELECTION_COMPS}
    selec_pass_best = {k: (0, None) for k in SELECTION_COMPS}

    for p in plist or []:
        history = getattr(p, "season_history", None) or []
        if not history:
            continue
        entry = history[-1]
        if entry.get("saison") != season:
            continue

        info = (club_league_info or {}).get(entry.get("club"))
        if info:
            buts = passes = 0
            for m in (entry.get("matchs") or []):
                if m.get("competition") == "Championnat":
                    buts += m.get("buts", 0) or 0
                    passes += m.get("passes", 0) or 0
            label = info["label"]
            if buts and buts > champ_best.get(label, (0, None))[0]:
                champ_best[label] = (buts, p)
            if passes and passes > champ_pass_best.get(label, (0, None))[0]:
                champ_pass_best[label] = (passes, p)

        for kind, (_mb, _mp, tags) in EUROPE_COMPS.items():
            buts = passes = 0
            for m in (entry.get("matchs") or []):
                if m.get("competition") in tags:
                    buts += m.get("buts", 0) or 0
                    passes += m.get("passes", 0) or 0
            if buts and buts > europe_best[kind][0]:
                europe_best[kind] = (buts, p)
            if passes and passes > europe_pass_best[kind][0]:
                europe_pass_best[kind] = (passes, p)

        for kind, (_mb, _mp, comp_label) in SELECTION_COMPS.items():
            buts = passes = 0
            for m in (entry.get("matchs_selection") or []):
                if m.get("competition") == comp_label:
                    buts += m.get("buts", 0) or 0
                    passes += m.get("passes", 0) or 0
            if buts and buts > selec_best[kind][0]:
                selec_best[kind] = (buts, p)
            if passes and passes > selec_pass_best[kind][0]:
                selec_pass_best[kind] = (passes, p)

    for label, (buts, p) in champ_best.items():
        if p is not None:
            award_top_scorer(p, "mb_champ", season, p.club,
                              label=f"Meilleur buteur — {label} ({buts} buts)")
    for label, (passes, p) in champ_pass_best.items():
        if p is not None:
            award_top_scorer(p, "mp_champ", season, p.club,
                              label=f"Meilleur passeur — {label} ({passes} passes déc.)")

    for kind, (buts, p) in europe_best.items():
        if p is not None:
            mb_attr = EUROPE_COMPS[kind][0]
            award_top_scorer(p, mb_attr, season, p.club,
                              label=f"{SCORER_AWARD_LABELS[mb_attr]} ({buts} buts)")
    for kind, (passes, p) in europe_pass_best.items():
        if p is not None:
            mp_attr = EUROPE_COMPS[kind][1]
            award_top_scorer(p, mp_attr, season, p.club,
                              label=f"{SCORER_AWARD_LABELS[mp_attr]} ({passes} passes déc.)")

    for kind, (buts, p) in selec_best.items():
        if p is not None:
            mb_attr = SELECTION_COMPS[kind][0]
            award_top_scorer(p, mb_attr, season, getattr(p.nat, "nom", None),
                              label=f"{SCORER_AWARD_LABELS[mb_attr]} ({buts} buts)")
    for kind, (passes, p) in selec_pass_best.items():
        if p is not None:
            mp_attr = SELECTION_COMPS[kind][1]
            award_top_scorer(p, mp_attr, season, getattr(p.nat, "nom", None),
                              label=f"{SCORER_AWARD_LABELS[mp_attr]} ({passes} passes déc.)")


# 9.9 : MVP + équipe type PAR SCOPE (v1 : championnat), basés sur le score
# composite players.champ_score() (note + buts/passes DE CE championnat +
# réussite collective DANS ce championnat) plutôt que la seule note brute
# (ancien totc_post/toty_post) ou le score Ballon d'Or mondial (_bo_score,
# qui mélange tout). Même regroupement "un par pays" que SCORER_AWARD_FIELDS
# ci-dessus (label club_league_info), et même principe d'attribution "à la
# main" via award_top_scorer (compteur générique réutilisé, cf. son
# docstring) : volontairement TENUS À L'ÉCART de AWARD_ATTRS, pour la même
# raison que SCORER_AWARD_FIELDS (record_awards() ne doit pas les redétecter).
MVP_AWARD_FIELDS = (
	("mvp_champ", "Meilleur joueur du championnat"),
	# 9.10 : idem, par coupe d'Europe (players.scope_score(), cf.
	# award_mvp_and_team_europe ci-dessous).
	("mvp_ucl", "Meilleur joueur de la Ligue des Champions"),
	("mvp_uel", "Meilleur joueur de la Ligue Europa"),
	("mvp_uecl", "Meilleur joueur de la Ligue Europa Conférence"),
	# 9.10 : idem, par compétition de sélection nationale (cf.
	# award_mvp_and_team_selection ci-dessous).
	("mvp_wc", "Meilleur joueur de la Coupe du Monde"),
	("mvp_euro", "Meilleur joueur de l'Euro"),
	("mvp_copa", "Meilleur joueur de la Copa América"),
	("mvp_can", "Meilleur joueur de la Coupe d'Afrique des Nations"),
	("mvp_asie", "Meilleur joueur de la Coupe d'Asie des Nations"),
	("mvp_oceanie", "Meilleur joueur de la Coupe d'Océanie"),
	("mvp_lnations", "Meilleur joueur de la Ligue des Nations"),
) + U21_MVP_AWARD_FIELDS   # v12.6.3 : + compétitions U21
MVP_AWARD_ATTRS = tuple(k for k, _ in MVP_AWARD_FIELDS)
MVP_AWARD_LABELS = dict(MVP_AWARD_FIELDS)

TOTC_AWARD_FIELDS = (
	("totc_champ", "Équipe Type du championnat"),
	("totc_ucl", "Équipe Type de la Ligue des Champions"),
	("totc_uel", "Équipe Type de la Ligue Europa"),
	("totc_uecl", "Équipe Type de la Ligue Europa Conférence"),
	("totc_wc", "Équipe Type de la Coupe du Monde"),
	("totc_euro", "Équipe Type de l'Euro"),
	("totc_copa", "Équipe Type de la Copa América"),
	("totc_can", "Équipe Type de la Coupe d'Afrique des Nations"),
	("totc_asie", "Équipe Type de la Coupe d'Asie des Nations"),
	("totc_oceanie", "Équipe Type de la Coupe d'Océanie"),
	("totc_lnations", "Équipe Type de la Ligue des Nations"),
) + U21_TOTC_AWARD_FIELDS   # v12.6.3 : + compétitions U21
TOTC_AWARD_ATTRS = tuple(k for k, _ in TOTC_AWARD_FIELDS)
TOTC_AWARD_LABELS = dict(TOTC_AWARD_FIELDS)

# v12.14.0 : « Jeune de l'année » PAR CHAMPIONNAT (pendant, par ligue, du Golden Boy). Même circuit que mvp_champ : attribué "à la
# main" par award_mvp_and_team_champ (compteur + entrée p.award_history), donc volontairement HORS AWARD_ATTRS pour que
# record_awards() ne le redétecte pas. Même plafond d'âge que le Golden Boy (players.golden_boy : <= 21 ans).
YOUNG_AWARD_MAX_AGE = 21
YOUNG_AWARD_FIELDS = (
	("jeune_champ", "Jeune de l'année du championnat"),
)
YOUNG_AWARD_ATTRS = tuple(k for k, _ in YOUNG_AWARD_FIELDS)
YOUNG_AWARD_LABELS = dict(YOUNG_AWARD_FIELDS)

# Toutes les distinctions individuelles d'un joueur, tous types confondus :
# AWARD_ATTRS (Ballon d'Or, Golden Boy, TOTY...), SCORER_AWARD_ATTRS (meilleur
# buteur/passeur par compétition), MVP_AWARD_ATTRS (meilleur joueur de la
# compétition) et TOTC_AWARD_ATTRS (équipe type de la compétition). Utilisé
# pour tout total affiché de "nombre de distinctions" d'un joueur : ne PAS
# recalculer cette somme à la main ailleurs (cf. bug 9.11 où MVP/TOTC étaient
# oubliés de plusieurs totaux affichés).
ALL_INDIVIDUAL_AWARD_ATTRS = (
    AWARD_ATTRS + SCORER_AWARD_ATTRS + MVP_AWARD_ATTRS + TOTC_AWARD_ATTRS
    + YOUNG_AWARD_ATTRS   # v12.14.0 : + Jeune de l'année du championnat
)


def total_individual_awards(p):
    """Nombre total de distinctions individuelles de `p`, toutes catégories
    confondues (cf. ALL_INDIVIDUAL_AWARD_ATTRS)."""
    return sum(getattr(p, attr, 0) or 0 for attr in ALL_INDIVIDUAL_AWARD_ATTRS)


# kind (EUROPE_COMPS) -> attr mvp_*/totc_* : les 3 coupes d'Europe suivent
# directement le nom du kind (mvp_ucl, mvp_uel, mvp_uecl), pas besoin de
# table de correspondance séparée.

# kind (SELECTION_COMPS) -> attr mvp_*/totc_*. Suit la même abréviation que
# SCORER_AWARD_FIELDS ci-dessus (mb_copa/mb_asie/mb_oceanie/mb_lnations, pas
# mb_copa_america/mb_coupe_asie/...).
SELECTION_MVP_ATTR = {
	"wc": "mvp_wc", "euro": "mvp_euro", "copa_america": "mvp_copa",
	"can": "mvp_can", "coupe_asie": "mvp_asie", "coupe_oceanie": "mvp_oceanie",
	"nation_league": "mvp_lnations",
}
SELECTION_TOTC_ATTR = {
	"wc": "totc_wc", "euro": "totc_euro", "copa_america": "totc_copa",
	"can": "totc_can", "coupe_asie": "totc_asie", "coupe_oceanie": "totc_oceanie",
	"nation_league": "totc_lnations",
}


def award_mvp_and_team_champ(plist, result, club_league_info, all_clubs_list, season=None):
	"""Détermine et crédite, pour la saison qui vient d'être jouée, le
	meilleur joueur (mvp_champ) et l'équipe type (totc_champ) de CHAQUE
	championnat national (même regroupement "un par pays" que
	award_scorer_titles ci-dessus : un par LABEL de club_league_info, donc
	tous les championnats du registre, pas seulement les 5 grands), au sens
	du score composite players.champ_score() plutôt que de la seule note
	brute.

	Retourne un dict {label: {"player_of_competition": {...},
	"team_of_competition": [...]}}, au MÊME format que
	players.team_of_competition_dict() (cf. run_simulation.py::
	_league_level_detail), pour que la fiche de compétition affiche
	exactement l'équipe/le joueur réellement crédités ci-dessus — et non un
	onze recalculé séparément (et donc potentiellement différent, cf.
	l'ancien totc_post basé sur la seule note) sur la page de la
	compétition.

	À appeler comme award_scorer_titles : APRÈS player_saison()
	(season_history[-1] doit déjà contenir les matchs de la saison) et
	AVANT record_awards() — cf. le commentaire sur MVP_AWARD_FIELDS/
	TOTC_AWARD_FIELDS plus haut : ces distinctions ne doivent pas être
	(re)détectées par record_awards().

	Ne fait rien pour un joueur sans ligne season_history pour la saison en
	cours, ni pour un joueur dont le club n'est retrouvé dans aucun
	championnat du registre (garde-fou identique à award_scorer_titles)."""
	season = season or coaches.current_season()

	pools = {}  # label -> {"key": key, "players": [Player, ...]}
	for p in plist or []:
		history = getattr(p, "season_history", None) or []
		if not history:
			continue
		entry = history[-1]
		if entry.get("saison") != season:
			continue
		info = (club_league_info or {}).get(entry.get("club"))
		if not info:
			continue
		buts = passes = 0
		for m in (entry.get("matchs") or []):
			if m.get("competition") == "Championnat":
				buts += m.get("buts", 0) or 0
				passes += m.get("passes", 0) or 0
		p._champ_score = players.champ_score(p, buts, passes, result, info["key"], all_clubs_list)
		# v12.14.0 : âge PENDANT la saison (season_history[-1]["age"], relevé avant aging()), comme le Golden Boy
		p._champ_age = entry.get("age", p.age)
		pools.setdefault(info["label"], {"key": info["key"], "players": []})["players"].append(p)

	champ_awards = {}
	for label, pool in pools.items():
		candidates = pool["players"]
		if not candidates:
			continue
		mvp = max(candidates, key=lambda p: p._champ_score)
		award_top_scorer(mvp, "mvp_champ", season, mvp.club,
						  label=f"{MVP_AWARD_LABELS['mvp_champ']} — {label}")
		eleven = players.team_of_scope(candidates, "_champ_score")
		team_of_competition = []
		for slot, p in eleven:
			award_top_scorer(p, "totc_champ", season, p.club,
							  label=f"{TOTC_AWARD_LABELS['totc_champ']} — {label} ({slot})")
			team_of_competition.append({
				"slot": slot, "name": p.name, "club": p.club,
				"nat": p.nat.gent, "note": p.note,
			})
		# v12.14.0 : Jeune de l'année du championnat = meilleur score composite (champ_score) parmi les joueurs <= 21 ans du
		# championnat. Comme pour le Golden Boy, le MVP peut aussi être le Jeune de l'année. Aucun jeune -> pas de distinction.
		young = None
		young_candidates = [p for p in candidates if p._champ_age <= YOUNG_AWARD_MAX_AGE]
		if young_candidates:
			young = max(young_candidates, key=lambda p: p._champ_score)
			award_top_scorer(young, "jeune_champ", season, young.club,
							  label=f"{YOUNG_AWARD_LABELS['jeune_champ']} — {label}")
		champ_awards[label] = {
			"team_of_competition": team_of_competition,
			"player_of_competition": {
				"name": mvp.name, "club": mvp.club, "post": mvp.post.nom,
				"nat": mvp.nat.gent, "note": mvp.note,
			},
			# v12.14.0 : même format que player_of_competition (+ âge)
			"young_player_of_competition": ({
				"name": young.name, "club": young.club, "post": young.post.nom,
				"nat": young.nat.gent, "note": young.note, "age": young._champ_age,
			} if young is not None else None),
		}
	return champ_awards


# 9.10 : même principe qu'award_mvp_and_team_champ ci-dessus, étendu aux
# coupes d'Europe et aux compétitions de sélection nationale — c'est le
# chantier demandé pour compléter le système de "joueur"/"équipe type de la
# compétition" déjà en place pour les championnats.
def award_mvp_and_team_europe(plist, europe_result, season=None):
	"""Détermine et crédite, pour la saison qui vient d'être jouée, le
	meilleur joueur (mvp_ucl/mvp_uel/mvp_uecl) et l'équipe type
	(totc_ucl/totc_uel/totc_uecl) de CHAQUE coupe d'Europe, au sens du score
	composite players.scope_score() (note + buts/passes DE CETTE coupe,
	déjà filtrés par EUROPE_COMPS ci-dessus, + bonus collectif = progression
	DANS CETTE coupe : vainqueur / finaliste / demi-finaliste, résolus ici
	par comparaison de club à `europe_result.{kind}_winner`, le 4-tuple de
	clubs posé par saison.py::europa_cup).

	Pool de candidats = effectif ACTUEL des 4 clubs demi-finalistes (comme
	l'ancien team_selection(europe_winner[:4], plist)/team_of_competition_dict,
	garantit la présence des gardiens et défenseurs même sans but/passe) UNION
	tout joueur ayant marqué/passé décisif dans cette coupe cette saison, quel
	que soit son club (comme award_scorer_titles ci-dessus, pour ne pas
	exclure un buteur d'un club déjà éliminé plus tôt dans la coupe). Un
	joueur du seul premier groupe sans entrée de match dans cette coupe est
	crédité de 0 but/0 passe (score composite reposant alors sur sa seule
	note + le bonus collectif éventuel).

	`europe_result` : l'objet EuropeResult retourné par saison.py::europe()
	(donne accès à .ucl_winner/.uel_winner/.uecl_winner).

	Retourne un dict {kind: {"player_of_competition": {...},
	"team_of_competition": [...]}}, au même format que
	players.team_of_competition_dict(), pour que la fiche de la compétition
	(ucl_winner[4], côté appelant) affiche exactement l'équipe/le joueur
	réellement crédités ci-dessus.

	À appeler comme award_mvp_and_team_champ : APRÈS player_saison() et
	AVANT record_awards() (mvp_*/totc_* sont hors AWARD_ATTRS, donc jamais
	redétectés par record_awards()).

	Ne fait rien pour un joueur sans ligne season_history pour la saison en
	cours."""
	season = season or coaches.current_season()

	result = {}
	for kind, (_mb, _mp, tags) in EUROPE_COMPS.items():
		winner4 = getattr(europe_result, f"{kind}_winner", None) if europe_result is not None else None
		winner_name = winner4[0].nom if winner4 else None
		finalist_name = winner4[1].nom if winner4 and len(winner4) > 1 else None
		semifinalist_names = {winner4[2].nom, winner4[3].nom} if winner4 and len(winner4) > 3 else set()
		final_four_clubs = {n for n in (winner_name, finalist_name) if n} | semifinalist_names

		candidates = []
		for p in plist or []:
			history = getattr(p, "season_history", None) or []
			if not history:
				continue
			entry = history[-1]
			if entry.get("saison") != season:
				continue
			matches_here = [m for m in (entry.get("matchs") or []) if m.get("competition") in tags]
			# Effectif des 4 demi-finalistes (garantit gardiens/défenseurs
			# sans but/passe) OU buteur/passeur de la compétition, quel que
			# soit son club (cf. docstring).
			if p.club not in final_four_clubs and not matches_here:
				continue
			buts = sum(m.get("buts", 0) or 0 for m in matches_here)
			passes = sum(m.get("passes", 0) or 0 for m in matches_here)
			if winner_name and p.club == winner_name:
				bonus = players._SCOPE_WINNER_BONUS
			elif finalist_name and p.club == finalist_name:
				bonus = players._SCOPE_FINALIST_BONUS
			elif p.club in semifinalist_names:
				bonus = players._SCOPE_SEMIFINALIST_BONUS
			else:
				bonus = 0
			p._scope_score = players.scope_score(p, buts, passes, bonus)
			candidates.append(p)
		if not candidates:
			continue

		mvp_attr, totc_attr = f"mvp_{kind}", f"totc_{kind}"
		mvp = max(candidates, key=lambda p: p._scope_score)
		award_top_scorer(mvp, mvp_attr, season, mvp.club, label=MVP_AWARD_LABELS[mvp_attr])
		eleven = players.team_of_scope(candidates, "_scope_score")
		team_of_competition = []
		for slot, p in eleven:
			award_top_scorer(p, totc_attr, season, p.club,
							  label=f"{TOTC_AWARD_LABELS[totc_attr]} ({slot})")
			team_of_competition.append({
				"slot": slot, "name": p.name, "club": p.club,
				"nat": p.nat.gent, "note": p.note,
			})
		result[kind] = {
			"team_of_competition": team_of_competition,
			"player_of_competition": {
				"name": mvp.name, "club": mvp.club, "post": mvp.post.nom,
				"nat": mvp.nat.gent, "note": mvp.note,
			},
		}
	return result


def award_mvp_and_team_selection(plist, international_winners, season=None):
	"""Détermine et crédite, pour la saison qui vient d'être jouée, le
	meilleur joueur et l'équipe type de CHAQUE compétition de sélection
	disputée cette saison (Coupe du Monde, Euro, Copa América, CAN, Coupe
	d'Asie, Coupe d'Océanie, Ligue des Nations) — même principe
	qu'award_mvp_and_team_europe, mais buts/passes filtrés par
	SELECTION_COMPS (entry["matchs_selection"]) et bonus collectif résolu
	par appartenance à la sélection retenue pour la finale (nom du JOUEUR,
	pas de la nation : un international non convoqué pour le dernier carré
	ne doit pas hériter du sacre de ses compatriotes), à partir des listes
	"champion_names"/"finaliste_names"/"demi_names" que nations.py pose déjà
	dans chaque dict de compétition (mêmes listes que celles utilisées par
	le score composite du Ballon d'Or, cf. players.py::_bo_score).

	Pool de candidats = les 4 effectifs (~23 joueurs chacun, cf.
	nations.py::_squads_for_top4/players._select_national_squad) des nations
	demi-finalistes — champion_names/finaliste_names/demi_names ÉTANT DÉJÀ
	des effectifs complets (gardiens compris), pas seulement les buteurs —
	UNION tout joueur ayant marqué/passé décisif dans cette compétition,
	quelle que soit sa nation (comme award_scorer_titles).

	`international_winners` : la liste de dicts retournée par
	nations.py::national() (un dict par compétition disputée cette saison,
	identifié par son "label", cf. SELECTION_COMPS).

	Retourne un dict {kind: {"player_of_competition": {...},
	"team_of_competition": [...]}}.

	Mêmes règles d'appel qu'award_mvp_and_team_europe (après player_saison(),
	avant record_awards())."""
	season = season or coaches.current_season()

	label_to_kind = {comp_label: kind for kind, (_mb, _mp, comp_label) in SELECTION_COMPS.items()}
	by_kind = {}
	for comp in international_winners or []:
		kind = label_to_kind.get((comp or {}).get("label"))
		if kind:
			by_kind[kind] = comp

	result = {}
	for kind, (_mb, _mp, comp_label) in SELECTION_COMPS.items():
		info = by_kind.get(kind) or {}
		champion_names = set(info.get("champion_names") or [])
		finaliste_names = set(info.get("finaliste_names") or [])
		demi_names = set(info.get("demi_names") or [])
		final_four_names = champion_names | finaliste_names | demi_names

		candidates = []
		for p in plist or []:
			history = getattr(p, "season_history", None) or []
			if not history:
				continue
			entry = history[-1]
			if entry.get("saison") != season:
				continue
			matches_here = [m for m in (entry.get("matchs_selection") or []) if m.get("competition") == comp_label]
			# Effectif des 4 demi-finalistes (garantit gardiens/défenseurs
			# sans but/passe) OU buteur/passeur de la compétition, quelle
			# que soit sa nation (cf. docstring).
			if p.name not in final_four_names and not matches_here:
				continue
			buts = sum(m.get("buts", 0) or 0 for m in matches_here)
			passes = sum(m.get("passes", 0) or 0 for m in matches_here)
			if p.name in champion_names:
				bonus = players._SCOPE_WINNER_BONUS
			elif p.name in finaliste_names:
				bonus = players._SCOPE_FINALIST_BONUS
			elif p.name in demi_names:
				bonus = players._SCOPE_SEMIFINALIST_BONUS
			else:
				bonus = 0
			p._scope_score = players.scope_score(p, buts, passes, bonus)
			candidates.append(p)
		if not candidates:
			continue

		mvp_attr, totc_attr = SELECTION_MVP_ATTR[kind], SELECTION_TOTC_ATTR[kind]
		mvp = max(candidates, key=lambda p: p._scope_score)
		award_top_scorer(mvp, mvp_attr, season, getattr(mvp.nat, "nom", None),
						  label=MVP_AWARD_LABELS[mvp_attr])
		eleven = players.team_of_scope(candidates, "_scope_score")
		team_of_competition = []
		for slot, p in eleven:
			award_top_scorer(p, totc_attr, season, getattr(p.nat, "nom", None),
							  label=f"{TOTC_AWARD_LABELS[totc_attr]} ({slot})")
			team_of_competition.append({
				"slot": slot, "name": p.name, "club": p.club,
				# 9.10 : "nation" (nom, ex. "Brésil") en plus de "nat" (gentilé,
				# ex. "Brésilien" -- inchangé, déjà utilisé tel quel ailleurs) :
				# report_generator.py l'affiche sous le nom sur le onze type
				# (plusieurs sélections différentes s'y mélangent, contrairement
				# à une composition de finale), au lieu du club comme pour les
				# autres compétitions.
				"nat": p.nat.gent, "nation": getattr(p.nat, "nom", None), "note": p.note,
			})
		result[kind] = {
			"team_of_competition": team_of_competition,
			"player_of_competition": {
				"name": mvp.name, "club": mvp.club, "post": mvp.post.nom,
				"nat": mvp.nat.gent, "nation": getattr(mvp.nat, "nom", None), "note": mvp.note,
			},
		}
	return result


# v12.6.3 : ---- ATTRIBUTION DES DISTINCTIONS DES COMPÉTITIONS U21 ----
def _u21_award_scope(rows, suffix, season, bonus_of, equipe_of, scorer_label=None, nation_scope=False):
    """Crédite meilleur buteur / meilleur passeur / MVP / équipe type d'UNE compétition U21.
    rows : [{"p": Player, "buts": int, "passes": int, "team": str}] (candidats : joueurs ayant joué / contribué) ;
    bonus_of(team) -> bonus collectif ; equipe_of(row) -> équipe inscrite sur la distinction ;
    scorer_label : si fourni (championnats U21), libellé « Meilleur buteur — <label> (n buts) » comme le championnat senior.
    Renvoie {"player_of_competition", "team_of_competition", "top_scorers", "top_passers"} ou None."""
    if not rows:
        return None
    mb, mp, mvp_a, totc_a = f"mb_{suffix}", f"mp_{suffix}", f"mvp_{suffix}", f"totc_{suffix}"
    plural = lambda n, w: f"{n} {w}{'s' if n > 1 else ''}"

    def _lab(attr, n, word):
        if scorer_label:
            who = "Meilleur buteur" if word == "but" else "Meilleur passeur"
            return f"{who} — {scorer_label} ({plural(n, word) if word == 'but' else str(n) + ' passe' + ('s' if n > 1 else '') + ' déc.'})"
        return f"{SCORER_AWARD_LABELS[attr]} ({plural(n, word) if word == 'but' else str(n) + ' passe' + ('s' if n > 1 else '') + ' déc.'})"

    best_s = max((r for r in rows if r["buts"] > 0), key=lambda r: (r["buts"], r["passes"], r["p"].note), default=None)
    if best_s:
        award_top_scorer(best_s["p"], mb, season, equipe_of(best_s), label=_lab(mb, best_s["buts"], "but"))
    best_p = max((r for r in rows if r["passes"] > 0), key=lambda r: (r["passes"], r["buts"], r["p"].note), default=None)
    if best_p:
        award_top_scorer(best_p["p"], mp, season, equipe_of(best_p), label=_lab(mp, best_p["passes"], "passe"))
    for r in rows:
        r["p"]._scope_score = players.scope_score(r["p"], r["buts"], r["passes"], bonus_of(r["team"]))
    cands = [r["p"] for r in rows]
    by_name = {r["p"].name: r for r in rows}
    mvp = max(cands, key=lambda q: q._scope_score)
    # championnats U21 : « Meilleur joueur — Championnat U21 (France) » (comme le championnat senior), sans répéter le nom
    mvp_lbl = f"Meilleur joueur — {scorer_label}" if scorer_label else MVP_AWARD_LABELS[mvp_a]
    totc_lbl = f"Équipe Type — {scorer_label}" if scorer_label else TOTC_AWARD_LABELS[totc_a]
    award_top_scorer(mvp, mvp_a, season, equipe_of(by_name[mvp.name]), label=mvp_lbl)
    eleven = []
    for slot, q in players.team_of_scope(cands, "_scope_score"):
        award_top_scorer(q, totc_a, season, equipe_of(by_name[q.name]), label=f"{totc_lbl} ({slot})")
        d = {"slot": slot, "name": q.name, "club": q.club, "nat": q.nat.gent, "note": q.note}
        if nation_scope:
            d["nation"] = by_name[q.name]["team"]
        eleven.append(d)
    pc = {"name": mvp.name, "club": mvp.club, "post": mvp.post.nom, "nat": mvp.nat.gent, "note": mvp.note}
    if nation_scope:
        pc["nation"] = by_name[mvp.name]["team"]
    top = lambda key: [[r["p"].name, r["team"], r[key]] for r in sorted(
        (x for x in rows if x[key] > 0), key=lambda x: (-x[key], x["p"].name))[:10]]
    return {"player_of_competition": pc, "team_of_competition": eleven,
            "top_scorers": top("buts"), "top_passers": top("passes")}


def award_u21_selection(key, season, rows, champion, finalist, semis):
    """Distinctions d'une compétition de sélections U21 (appelé par u21_nations.play_season, avant player_saison).
    rows : [(joueur, nation, matchs, buts, passes)] ; champion / finalist / semis : noms de nations.
    Candidats : joueurs des 4 derniers carrés + tout buteur / passeur (comme les sélections seniors)."""
    suffix = U21_ATTRS_BY_KEY[("sel", key)]
    four = {champion, finalist} | set(semis or [])
    cand = [{"p": p, "buts": b, "passes": d, "team": nat} for p, nat, m, b, d in rows
            if m > 0 and (nat in four or b > 0 or d > 0)]

    def bonus(team):
        if team == champion:
            return players._SCOPE_WINNER_BONUS
        if team == finalist:
            return players._SCOPE_FINALIST_BONUS
        return players._SCOPE_SEMIFINALIST_BONUS if team in (semis or []) else 0
    return _u21_award_scope(cand, suffix, season, bonus, lambda r: f"{r['team']} U21", nation_scope=True)


def _u21_club_rows(plist, season, match_label_of, club_label_of):
    """Regroupe, par compétition, les joueurs ayant disputé / contribué (season_history[-1].matchs) ou appartenant à une
    équipe retenue (club_label_of(club) -> clé). Renvoie {clé: {joueur: {"p","buts","passes","team"}}}."""
    out = {}
    for p in plist or []:
        hist = getattr(p, "season_history", None) or []
        if not hist or hist[-1].get("saison") != season:
            continue
        entry = hist[-1]
        club = entry.get("club")
        mine = {}
        for m in entry.get("matchs") or []:
            k = match_label_of(m.get("competition") or "")
            if k:
                r = mine.setdefault(k, {"p": p, "buts": 0, "passes": 0, "team": club})
                r["buts"] += m.get("buts", 0) or 0
                r["passes"] += m.get("passes", 0) or 0
        k = club_label_of(club)
        if k and k not in mine:
            mine[k] = {"p": p, "buts": 0, "passes": 0, "team": club}
        for k, r in mine.items():
            out.setdefault(k, {})[p.name] = r
    return out


def award_u21_clubs(plist, u21_summary, season=None):
    """Distinctions des compétitions U21 de CLUBS (Championnat U21 de chaque pays + Youth League) de la saison.
    À appeler APRÈS player_saison() et AVANT record_awards() (comme award_mvp_and_team_champ). Complète `u21_summary`
    (résumé de u21_competitions.play_season) avec "player_of_competition", "team_of_competition", "top_scorers",
    "top_passers" pour chaque championnat et pour la Youth League. Ne fait rien si le résumé est vide."""
    import re
    season = season or coaches.current_season()
    if not u21_summary:
        return u21_summary
    nat_pat = re.compile(r"^(Championnat U21 \([^)]*\))")
    # classement -> bonus collectif de chaque équipe, par championnat
    bonus_by_label, top_clubs, club_to_label = {}, {}, {}
    for e in u21_summary.get("national") or []:
        label = f"Championnat U21 ({e.get('country')})"
        table = e.get("table") or []
        single = sum(1 for r in table if r.get("rank") == 1) <= 1
        b = {}
        for r in table:
            club_to_label[r["name"]] = label
            if r["name"] == e.get("champion"):
                b[r["name"]] = players._SCOPE_WINNER_BONUS
            elif r["rank"] == 1:
                b[r["name"]] = players._SCOPE_FINALIST_BONUS
            elif r["rank"] == 2:
                b[r["name"]] = players._SCOPE_FINALIST_BONUS if single else players._SCOPE_SEMIFINALIST_BONUS
            elif r["rank"] == 3 and single:
                b[r["name"]] = players._SCOPE_SEMIFINALIST_BONUS
        bonus_by_label[label] = b
        top_clubs[label] = set(b)
    yl = u21_summary.get("youth_league")
    yl_bonus = {}
    if yl:
        yl_bonus[yl["champion"]] = players._SCOPE_WINNER_BONUS
        if yl.get("finalist"):
            yl_bonus[yl["finalist"]] = players._SCOPE_FINALIST_BONUS
        for lbl, res in yl.get("rounds") or []:
            if "demi" in str(lbl).lower():
                for r in res:
                    yl_bonus.setdefault(r[1], players._SCOPE_SEMIFINALIST_BONUS)

    def match_label(c):
        m = nat_pat.match(c)
        if m:
            return m.group(1)
        return "YL" if c.startswith("Youth League") else None

    def club_label(club):
        if club in yl_bonus:
            return "YL"
        lbl = club_to_label.get(club)
        return lbl if lbl and club in top_clubs.get(lbl, ()) else None

    grouped = _u21_club_rows(plist, season, match_label, club_label)
    for e in u21_summary.get("national") or []:
        label = f"Championnat U21 ({e.get('country')})"
        rows = [dict(r) for r in (grouped.get(label) or {}).values()]
        res = _u21_award_scope(rows, "u21_champ", season, lambda t, b=bonus_by_label[label]: b.get(t, 0),
                               lambda r: r["team"], scorer_label=label)
        if res:
            e.update(res)
    if yl:
        rows = [dict(r) for r in (grouped.get("YL") or {}).values()]
        res = _u21_award_scope(rows, "u21_youth", season, lambda t: yl_bonus.get(t, 0), lambda r: r["team"])
        if res:
            yl.update(res)
    return u21_summary


def record_awards(plist, season=None):
    """À appeler APRÈS player_saison() (c'est lui qui attribue Ballon d'Or,
    Golden Boy, TOTY, Puskás...). Un joueur créé pendant player_saison n'a pas
    d'instantané : sa base est 0."""
    season = season or coaches.current_season()
    for p in plist:
        base = getattr(p, "_award_base", None)
        if base is None:
            # Joueur créé pendant player_saison() : tous ses compteurs
            # viennent de cette saison, on part d'un historique vide (et non
            # d'une reconstruction, qui compterait ces distinctions deux fois).
            base = {}
            if not hasattr(p, "award_history"):
                p.award_history = []
            if not hasattr(p, "trophy_history"):
                p.trophy_history = []
            # 11.1.9 : BUGFIX -- si ensure_player_history() est passé AVANT sur ce
            # joueur (ex. award_top_scorer() quand il a décroché une distinction
            # d'équipe/MVP), il a déjà reconstruit depuis les compteurs une ligne
            # « — / sans club » pour chaque distinction de la saison. On les
            # supprime ici : record_awards() va les réécrire avec la saison et le
            # club, sinon la distinction (ex. Golden Boy) apparaît en double.
            p.award_history = [
                e for e in p.award_history
                if not (e.get("saison") == "—" and e.get("kind") in AWARD_ATTRS)
            ]
        club = getattr(p, "club", None)
        if club in _NON_TEAM or club == "Suspendu":
            club = getattr(p, "last_club", None)
        for attr in AWARD_ATTRS:
            gained = getattr(p, attr, 0) - base.get(attr, 0)
            if gained <= 0:
                continue
            # Garde-fou anti-doublon : on ne réécrit pas une distinction déjà
            # datée de cette saison (appel répété de record_awards, etc.).
            already = sum(1 for e in (getattr(p, "award_history", None) or [])
                          if e.get("kind") == attr and e.get("saison") == season)
            gained -= already
            if gained <= 0:
                continue
            for _ in range(gained):
                p.award_history.append({
                    "saison": season, "kind": attr,
                    "label": AWARD_LABELS[attr], "equipe": club,
                })
        p._award_base = {a: getattr(p, a, 0) for a in AWARD_ATTRS}