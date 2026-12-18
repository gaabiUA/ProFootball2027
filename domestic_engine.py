# -*- coding: utf-8 -*-
"""
domestic_engine.py — Moteur partagé pour le traitement des championnats
domestiques dans saison.py::europe().

Objectif : remplacer le copier-coller répété ~54 fois (un bloc par pays)
pour les parties VRAIMENT identiques d'un pays à l'autre :
  - supercoupe nationale
  - coupe(s) nationale(s)
  - mercato / transferts par division
  - calcul + affichage du classement
  - attribution des trophées (champion + trophée spécifique au pays)
  - sélection de l'équipe-type ("teamofthcomp")

La logique de promotion/relégation reste volontairement EN DEHORS de ce
moteur : elle diffère réellement d'un pays à l'autre (directe / barrage /
multi-groupes, avec des seuils et des tailles de division différents), et
la fusionner de force dans un système générique serait aussi risqué que le
code actuel. Chaque pays garde donc une petite fonction de promotion dédiée
(voir promotion_relegation.py), mais qui manipule un objet LeagueContext
au lieu de dizaines de variables positionnelles.

Ce module ne change AUCUN comportement : chaque fonction reproduit très
exactement la séquence d'opérations et les impressions du code original,
juste factorisée.
"""

from dataclasses import dataclass, field
from typing import Callable, Optional
from all_infos import Club, TrophyCabinet


@dataclass
class DivisionCfg:
    name: str                      # ex: "pl", "pl2"
    n_teams: int
    league_call: Callable          # list[Club] -> list[Club] trié (classement final)
    display_name: str              # ex: "Premier League" (pour l'affichage)
    buyback: bool = True           # appelle club.rachat(plist) pendant le mercato
    # (division 1 de plusieurs pays n'appelle pas rachat() dans le code
    #  original ; les divisions inférieures si)


@dataclass
class CupCfg:
    var_name: str                  # ex: "pl_cup"
    label: str                     # ex: "la FA Cup"
    division_names: tuple          # ex: ("pl", "pl2", "pl3")


@dataclass
class LeagueCfg:
    country: str
    prefix: str
    divisions: list                # list[DivisionCfg]
    cups: list                     # list[CupCfg]
    has_super_cup: bool
    super_cup_label: Optional[str]
    trophy_attr: str
    featured_division: str         # division utilisée pour teamofthcomp


def _credit_coach(clist, club_name, attr, label=None, major=False):
    """Crédite le coach actuellement en poste à `club_name` d'un trophée
    (attribut `attr` sur Coach : champ/cupn/lcup/usc/ucl/uel/uecl/sup_cupn,
    ou titre international pour un sélectionneur).
    Contrairement au palmarès du club (TrophyCabinet, acquis pour toujours),
    ce compteur suit LA PERSONNE et ne compte que les titres gagnés pendant
    qu'elle était effectivement en poste.

    Depuis la 6.0, délègue à coaches.credit_trophy, qui tient en plus un
    palmarès DATÉ (saison / compétition / équipe) — c'est lui qui permet
    d'afficher un vrai palmarès sur la fiche entraîneur et de savoir ce que
    le coach a gagné CETTE saison pour le score composite."""
    from coaches import credit_trophy
    return credit_trophy(clist, club_name, attr, label=label, major=major)


def process_super_cup(cfg, division_clubs, cup_winner_club, winners, plist, domestic_supercups, clist=None):
    """Reproduit le bloc 'supercoppa = super_cup(...)' du code original."""
    if not cfg.has_super_cup:
        return winners, plist
    from competition import super_cup
    top_div = division_clubs[cfg.divisions[0].name]
    supercoppa = super_cup(top_div[0], top_div[1], cup_winner_club, cfg.super_cup_label, winners, plist)
    winners = supercoppa[0]
    plist = supercoppa[1]
    domestic_supercups[cfg.prefix] = (cfg.super_cup_label, supercoppa[2].nom)
    if clist is not None:
        _credit_coach(clist, supercoppa[2].nom, "usc", label=cfg.super_cup_label)
    print("↓↓↓")
    return winners, plist


def process_national_cups(cfg, division_clubs, winners, plist, clist=None):
    """Reproduit les blocs 'xx_cup = national_cup(...)' (1 ou 2 coupes)."""
    from competition import national_cup
    from reserve_teams import filter_cup_teams
    cup_results = {}
    for cup in cfg.cups:
        # 10.6.0 : les équipes B ne jouent pas les coupes nationales (cf.
        # reserve_teams.RESERVE_CUP_ALLOWED pour les exceptions). Le filtre
        # crée de nouvelles listes : les divisions d'origine ne sont pas
        # modifiées (les équipes B restent dans leur championnat).
        divs = tuple(filter_cup_teams(division_clubs[d], cfg.prefix, cup.var_name)
                     for d in cup.division_names)
        _comp_label = "Coupe de la Ligue" if cup.var_name.endswith("_lcup") else "Coupe nationale"
        result = national_cup(divs, winners, plist, cup.label, competition=_comp_label)
        winners = result[0]
        plist = result[1]
        cup_results[cup.var_name] = result[2][0]
        if clist is not None:
            # var_name se termine par "_lcup" pour les coupes de la ligue
            # (Carabao Cup, Taça da Liga...) : elles étaient jusqu'ici
            # créditées comme de simples coupes nationales dans le palmarès
            # du coach, elles ont désormais leur propre compteur.
            kind = "lcup" if cup.var_name.endswith("_lcup") else "cupn"
            _credit_coach(clist, result[2][0].nom, kind, label=cup.label)
        print("↓↓↓")
    return winners, plist, cup_results


def process_mercato(clubs, n_teams, plist, clist, buyback):
    """Reproduit la boucle 'new_club_xx = []; for i in range(n): ...'."""
    new_clubs = []
    for i in range(n_teams):
        club = Club(clubs[i].get_nom(), clubs[i].get_atq(), clubs[i].get_def())
        # NB : fonds initiaux + revenu automatique de la saison (10.1
        # "Économie des Clubs") sont gérés dans Club.mercato() (match.py),
        # pas ici -- une bonne partie des championnats (generated_leagues_
        # batch*.py) réimplémente cette boucle sans passer par
        # process_mercato(), le hook doit donc vivre dans la méthode
        # partagée par TOUS les appels, générés ou non.
        club.mercato()
        club.mauvaise_gestion()
        club.maj_lvl(plist, clist)
        if buyback:
            plist = club.rachat(plist)
        new_clubs.append(club)
    return new_clubs, plist


def process_league_table(new_clubs, league_call, display_name, datea, dateb):
    """Reproduit 'club_xx = table_league(classic_league(new_club_xx))' + les prints."""
    table = league_call(new_clubs)
    # 6.0 : mémorise place ATTENDUE (rang du niveau atq+def avant la saison)
    # et place FINALE de chaque club, pour le bloc sur/sous-performance du
    # score composite des entraîneurs (cf. coaches.coach_score).
    from coaches import register_division_ranks
    register_division_ranks(display_name, new_clubs, table)
    print(f"Vainqueur {display_name} {datea}/{dateb} : {table[0].nom} avec {table[0].point}")
    for i in range(len(table) - 1):
        print(f"{i + 2} - {table[i + 1].nom} ({table[i + 1].atq}, {table[i + 1].defense}) avec {table[i + 1].point}")
    print("↓↓↓")
    return table


def process_champion_trophy(champion_club, winners, plist, trophy_attr, clist=None, label=None):
    """Reproduit le bloc 'nbr = 0; for i ...; winners[i].champ += 1; winners[i].xx += 1'."""
    nbr = 0
    for i in range(len(winners)):
        if winners[i].nom == champion_club.nom:
            winners[i].champ += 1
            setattr(winners[i], trophy_attr, getattr(winners[i], trophy_attr) + 1)
            nbr = 1
    if nbr == 0:
        winners.append(TrophyCabinet(champion_club.nom))
        for i in range(len(winners)):
            if winners[i].nom == champion_club.nom:
                winners[i].champ += 1
                setattr(winners[i], trophy_attr, getattr(winners[i], trophy_attr) + 1)
    for l in range(len(plist)):
        if plist[l].club == champion_club.nom:
            plist[l].champ += 1
    if clist is not None:
        _credit_coach(clist, champion_club.nom, "champ",
                      label=label or "Championnat national",
                      major=trophy_attr in ("pl", "liga", "sa", "l1", "bl"))
    return winners, plist


def process_featured_team(cfg, division_tables, plist, clist=None):
    """Reproduit 'teamofthcomp(team_selection(club_xx[0:6], plist), "Nom", club_xx[0])'."""
    from players import teamofthcomp
    from table import team_selection
    featured = cfg.featured_division
    table = division_tables[featured]
    disp = next(d.display_name for d in cfg.divisions if d.name == featured)
    print("---")
    teamofthcomp(team_selection(table[0:6], plist), disp, table[0])
    # 6.0 : chaque championnat décerne aussi son Coach de la saison, sur le
    # même score composite que le Coach of the Year mondial mais RESTREINT
    # aux blocs domestiques (sinon le vainqueur de la Ligue des Champions
    # raflerait mécaniquement le titre dans son propre championnat).
    from coaches import coach_of_the_season, current_clist
    _clist = clist if clist is not None else current_clist()
    coach_of_the_season(_clist, table, f"{disp} ({cfg.country})",
                        league_keys=(disp, cfg.prefix, f"{disp} ({cfg.country})"))
    print("---")
