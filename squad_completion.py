# -*- coding: utf-8 -*-
# v12.0.0 : NOUVEAU MODULE -- système de complétion d'effectif.
"""
squad_completion.py — Complétion d'effectif des gros clubs (12.0.0).

Principe : certains clubs (voir ci-dessous) complètent chaque été leur effectif
avec des jeunes sortis de leur centre de formation, exactement sur le modèle des
jeunes générés par les équipes B (cf. reserve_teams._generate_youth) :
  - joueurs de la NATIONALITÉ du club (pays de son championnat) ;
  - valeur marchande basse : 10 M€ maximum à la génération (YOUTH_MAX_VALUE,
    même plafond que les jeunes des équipes B depuis la 12.0.0) ;
  - chaque joueur généré est enregistré comme une « sortie du centre de
    formation » dans l'onglet Transferts de sa fiche (mouvement interne de
    type "jeune", cf. report_generator._TF_INTERNAL_LABELS).

Clubs concernés (CLUBS DE LA SAISON QUI VIENT DE S'ACHEVER = « saison précédente »
au moment du mercato) :
  1. tout club ayant atteint les QUARTS DE FINALE d'une compétition européenne
     (Ligue des Champions, Ligue Europa, Ligue Europa Conférence) ;
  2. les 5 premiers du classement final de chacun des 5 championnats ayant la
     meilleure moyenne UEFA. La « moyenne UEFA » d'un championnat est ici la
     moyenne du niveau UEFA (Club.nv) des clubs de sa première division.

Les équipes B (cf. reserve_teams) sont exclues : elles ont leur propre système.

Effectif cible : un joueur + une doublure à CHAQUE poste de la tactique réellement
jouée (match.min_squad_depth = 2 x places de titulaire, soit 22 joueurs pour un
onze à 11 postes). Si le club a déjà 13 joueurs, il en génère 9 pour atteindre 22 ;
s'il a déjà 22 joueurs ou plus, il n'en génère aucun. Les jeunes sont placés
en priorité aux postes dont le déficit (2 x titulaires - joueurs présents) est le
plus grand.
"""

import random

from match import Player, post_list, min_squad_depth, name_select
import squad_cap
import reserve_teams
import academy   # v12.9.0 : centre de formation (qualité et plafond des jeunes de complément)
import uefa_coef   # v13.0.0 : valeur UEFA des clubs (5 saisons) pour classer les championnats
from league_registry import TOP_FLIGHT_ATTRS, LEAGUE_INFO

# v12.0.0 : nombre de championnats (meilleure moyenne UEFA) et de clubs par championnat retenus.
TOP_LEAGUES_COUNT = 5
TOP_CLUBS_PER_LEAGUE = 5

# v12.0.0 : même plafond que les jeunes des équipes B (cf. reserve_teams.YOUTH_MAX_VALUE).
YOUTH_MAX_VALUE = reserve_teams.YOUTH_MAX_VALUE

MOTIF_COMPLEMENT = "Sortie du centre de formation (complément d'effectif)"
MOTIF_EUROPE = "quart de finale européen"
MOTIF_TOP = "top 5 d'un championnat à forte moyenne UEFA"

_LEAGUE_COUNTRY = {f"club_{key}": country for key, _name, country in LEAGUE_INFO}


# ---------------------------------------------------------------------------
# Sélection des clubs
# ---------------------------------------------------------------------------

def _names_of(entries):
    """Noms (str) des clubs d'une liste de Club / de str."""
    out = []
    for e in entries or []:
        n = e if isinstance(e, str) else getattr(e, "nom", None)
        if n:
            out.append(n)
    return out


def european_quarterfinalists(result):
    """{nom_club: nom_compétition} des clubs ayant atteint les quarts de finale
    (donc aussi demi-finalistes, finalistes et vainqueurs) de la saison achevée,
    en Ligue des Champions, Ligue Europa et Ligue Europa Conférence."""
    out = {}
    for attr, label in (("ucl_winner", "Ligue des Champions"), ("uel_winner", "Ligue Europa"),
                        ("uecl_winner", "Ligue Europa Conférence")):
        tup = getattr(result, attr, None)
        if not tup:
            continue
        # vainqueur, finaliste, 2 demi-finalistes : toujours au-delà des quarts
        for club in _names_of(tup[:4]):
            out.setdefault(club, label)
        detail = tup[4] if len(tup) > 4 and isinstance(tup[4], dict) else {}
        for e in detail.get("quarts") or []:
            for key in ("winner", "loser"):
                if e.get(key):
                    out.setdefault(e[key], label)
    return out


def top_uefa_leagues(result, count=TOP_LEAGUES_COUNT):
    """Attributs (ex. 'club_pl') des `count` championnats à meilleure moyenne UEFA
    (moyenne de Club.nv sur la première division), du meilleur au moins bon."""
    scored = []
    for attr in TOP_FLIGHT_ATTRS:
        clubs = list(getattr(result, attr, None) or [])
        # v13.0.7 : classement par VALEUR D'ASSOCIATION du championnat (le même classement UEFA des championnats que celui qui fixe les
        # places européennes, cf. uefa_coef.assoc_value) ; repli sur la moyenne de la valeur UEFA des clubs tant qu'aucune valeur
        # d'association n'existe (1re saison). v13.0.0 : valeur UEFA (registre uefa_coef) et non plus la note de niveau nv
        assoc = uefa_coef.assoc_value(_LEAGUE_COUNTRY.get(attr))
        levels = [uefa_coef.value(c.nom, getattr(c, "nv", 0)) for c in clubs if getattr(c, "nv", None) is not None]
        if assoc > 0 and levels:
            scored.append((assoc, attr))
        elif levels:
            scored.append((sum(levels) / len(levels) * 1e-6, attr))   # repli : toujours derrière les championnats qui ont une valeur d'association
    scored.sort(key=lambda t: -t[0])
    return [attr for _avg, attr in scored[:count]]


def top_clubs_of_best_leagues(result):
    """{nom_club: attr du championnat} : les TOP_CLUBS_PER_LEAGUE premiers du
    classement final de chacun des TOP_LEAGUES_COUNT meilleurs championnats UEFA
    (result.club_xxx est trié par classement final, cf. run_simulation)."""
    out = {}
    for attr in top_uefa_leagues(result):
        names = [n for n in _names_of(getattr(result, attr, None)) if not reserve_teams.is_reserve(n)]
        for n in names[:TOP_CLUBS_PER_LEAGUE]:
            out.setdefault(n, attr)
    return out


def club_countries(result):
    """{nom_club: pays} pour tous les clubs de toutes les divisions de `result`
    (pays du championnat : league_registry.LEAGUE_INFO)."""
    out = {}
    for top_attr in TOP_FLIGHT_ATTRS:
        if not hasattr(result, top_attr):
            continue
        country = _LEAGUE_COUNTRY.get(top_attr)
        if not country:
            continue
        chain, _ = reserve_teams._tier_chain(result, top_attr)
        for div_attr in chain:
            for n in _names_of(getattr(result, div_attr, None)):
                out.setdefault(n, country)
    return out


def eligible_clubs(result):
    """{nom_club: motif} des clubs qui complètent leur effectif cette intersaison."""
    eligible = {}
    for club, comp in european_quarterfinalists(result).items():
        eligible[club] = f"{MOTIF_EUROPE} ({comp})"
    for club in top_clubs_of_best_leagues(result):
        eligible.setdefault(club, MOTIF_TOP)
    return {c: m for c, m in eligible.items() if not reserve_teams.is_reserve(c)}


# ---------------------------------------------------------------------------
# Génération
# ---------------------------------------------------------------------------

def _target_squad(club):
    """Effectif cible : un joueur + une doublure à chaque poste de la tactique (22)."""
    return sum(min_squad_depth(club, po.abrv) for po in post_list)


def _pick_post(counts, club):
    """Poste au plus grand déficit (2 x titulaires - présents) ; égalité : tirage au sort."""
    return max(post_list, key=lambda po: (min_squad_depth(club, po.abrv) - counts.get(po.abrv, 0),
                                          random.random()))


def run(plist, result, season_label=None):
    """À appeler une fois par intersaison (cf. run_simulation.py). Ajoute à `plist`
    les jeunes nécessaires ; renvoie la liste des mouvements (dicts de type "jeune",
    de=None) à ajouter à reserve_team_history pour l'onglet Transferts."""
    clubs = eligible_clubs(result)
    if not clubs:
        return []
    countries = club_countries(result)

    per_club = {}
    for k, p in enumerate(plist):
        if p.club in clubs:
            per_club.setdefault(p.club, []).append(k)

    mouvements = []
    nation_warned = set()
    for club, motif in sorted(clubs.items()):
        cible = _target_squad(club)
        effectif = per_club.get(club, [])
        a_creer = min(cible, squad_cap.SQUAD_MAX) - len(effectif)
        if a_creer <= 0:
            continue
        nation = reserve_teams._nation_of_country(countries.get(club, ""))
        if nation is None:
            if club not in nation_warned:
                nation_warned.add(club)
                print(f"[Complétion v12.0.0] Nationalité introuvable pour {club} : aucun jeune généré.")
            continue
        counts = {}
        for k in effectif:
            counts[plist[k].post.abrv] = counts.get(plist[k].post.abrv, 0) + 1
        for _ in range(a_creer):
            post = _pick_post(counts, club)
            jeune = Player(club, post)
            jeune.nat = nation
            jeune.name = name_select(nation)
            # v12.0.0 : valeur plafonnée à 10 M€ à la génération
            # v12.9.0 : valeur de départ ET plafond de potentiel dépendent de la note du centre de formation du club
            note_centre = academy.form_youth(jeune, club, YOUTH_MAX_VALUE, season_label)
            if season_label:
                jeune._season_label = season_label
            plist.append(jeune)
            counts[post.abrv] = counts.get(post.abrv, 0) + 1
            mouvements.append({"type": "jeune", "joueur": jeune.name, "de": None,
                               "vers": club, "poste": post.abrv,
                               "motif": MOTIF_COMPLEMENT, "raison_club": motif, "note_centre": note_centre})   # v12.9.0 : + note_centre
        print(f"[Complétion{f' {season_label}' if season_label else ''}] {club} : "
              f"{a_creer} jeune(s) sorti(s) du centre de formation ({motif}), "
              f"effectif {len(effectif)} -> {len(effectif) + a_creer}.")
    return mouvements
