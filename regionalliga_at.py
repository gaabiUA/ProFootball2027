# -*- coding: utf-8 -*-
"""
regionalliga_at.py — v12.16.0 : 3e division autrichienne (Regionalliga).

Format (cf. table league_format de profootball.db, ligue "Regionalliga") :

  * 63 clubs répartis en 4 groupes régionaux PARALLÈLES, selon la fédération
    régionale du club :
        Ost  = Wien + NÖ + Burgenland
        Süd  = Kärnten + Steiermark   (2 sous-groupes de 8)
        Nord = Oberösterreich + Salzburg
        West = Tirol + Vorarlberg
  * Ost / Nord / West : championnat aller-retour dans le groupe.
  * Süd (façon « play-offs » de la Primera RFEF / Segunda RFEF espagnole) :
        - automne : chaque sous-groupe (Kärnten, Steiermark) joue un aller-retour
          (14 journées pour 8 clubs) ;
        - printemps : les 4 premiers de chaque sous-groupe forment le play-off
          de promotion (8 clubs, aller-retour), les 4 derniers le play-off de
          maintien (8 clubs, aller-retour) ; les points d'automne sont DIVISÉS
          PAR 2 (arrondi à l'entier supérieur) ;
        - le vainqueur du play-off de promotion est le champion du groupe Süd.
  * Montée : les 4 champions de groupe se rencontrent en play-off aller-retour
    (Ost - Süd et West - Nord) ; les 2 vainqueurs montent en 2.Liga.
    Si un champion renonce à monter (licence), le vice-champion le remplace.
  * Descente de 2.Liga : les 2 derniers de 2.Liga descendent, placés dans le
    groupe de leur fédération régionale (tant que ce groupe n'est pas plein ;
    sinon dans le groupe le moins fourni).
  * Aucune relégation hors de la Regionalliga (les Landesligen ne sont pas dans
    la base : la division est fermée, comme la Promotion League suisse).

Le groupe d'un club n'est PAS déductible de sa position dans la liste (les
groupes n'ont pas la même taille et la composition évolue avec les montées /
descentes) : il est lu dans le registre `ba3_regions` {nom du club: (groupe,
sous-groupe)}, conservé dans l'état de la saison (checkpoints compris).
"""

import random
import sqlite3

import competition as _competition
from match import Club
from competition import classic_league
from table import table_league

# ---------------------------------------------------------------------------
# Constantes de format (modifiables ici)
# ---------------------------------------------------------------------------
OST, SUED, NORD, WEST = "Ost", "Süd", "Nord", "West"
GROUP_ORDER = (OST, SUED, NORD, WEST)          # ordre d'affichage / d'entrelacement
SUED_SUBS = ("Kärnten", "Steiermark")
SUED_TOP_N = 4                                  # qualifiés par sous-groupe pour le play-off de promotion
PROMOTION_PAIRS = ((OST, SUED), (WEST, NORD))   # play-offs de promotion (aller-retour)
LICENCE_REFUSAL_PROB = 0.05                     # chance qu'un champion renonce à monter (licence)
CUP_REGIONALLIGA_SLOTS = 24                     # clubs de Regionalliga admis en ÖFB Cup (meilleurs classés)

# Taille mini / maxi d'un groupe pour accueillir un relégué dans sa région.
# Ost / Nord / West = un groupe ; Süd = chaque sous-groupe.
_LIMITS_GROUP = (12, 18)
_LIMITS_SUED_SUB = (6, 10)

DEFAULT_REGION = (OST, "Wien/NÖ/Burgenland")

# Région d'accueil des clubs de Bundesliga / 2.Liga (au cas où ils descendent
# jusqu'en Regionalliga). Surchargée par la table `league_group_home` de la base.
_HOME_REGIONS_DEFAULT = {
    # Admiral Bundesliga
    "RB Salzburg": (NORD, "Salzburg"), "SK Sturm Graz": (SUED, "Steiermark"),
    "LASK Linz": (NORD, "Oberösterreich"), "SK Rapid": (OST, "Wien/NÖ/Burgenland"),
    "FK Austria Wien": (OST, "Wien/NÖ/Burgenland"), "Wolfsberger AC": (SUED, "Kärnten"),
    "SC Rheindorf Altach": (WEST, "Vorarlberg"), "TSV Hartberg": (SUED, "Steiermark"),
    "WSG Tirol": (WEST, "Tirol"), "Grazer AK 1902": (SUED, "Steiermark"),
    "SV Ried": (NORD, "Oberösterreich"), "SC Austria Lustenau": (WEST, "Vorarlberg"),
    # Admiral 2.Liga
    "FC Wacker Innsbruck": (WEST, "Tirol"), "Blau-Weiss Linz": (NORD, "Oberösterreich"),
    "FC Admira Wacker Mödling": (OST, "Wien/NÖ/Burgenland"), "First Vienna FC 1894": (OST, "Wien/NÖ/Burgenland"),
    "Schwarz-Weiß Bregenz": (WEST, "Vorarlberg"), "SKN Sankt Pölten": (OST, "Wien/NÖ/Burgenland"),
    "SK Rapid Wien II": (OST, "Wien/NÖ/Burgenland"), "SKU Amstetten": (OST, "Wien/NÖ/Burgenland"),
    "KSV 1919": (SUED, "Steiermark"), "SK Sturm Graz II": (SUED, "Steiermark"),
    "FC Liefering": (NORD, "Salzburg"), "ASK Voitsberg": (SUED, "Steiermark"),
    "Floridsdorfer AC": (OST, "Wien/NÖ/Burgenland"), "FK Austria Wien II": (OST, "Wien/NÖ/Burgenland"),
    "SV Austria Salzburg": (NORD, "Salzburg"), "FC Hertha Wels": (NORD, "Oberösterreich"),
}


def _short_group(name):
    """'Regionalliga Süd' -> 'Süd' (la base stocke le nom long)."""
    name = str(name or "").strip()
    if name.startswith("Regionalliga "):
        name = name[len("Regionalliga "):]
    return name


def load_regions(db_path="profootball.db"):
    """{nom du club: (groupe, sous-groupe)} pour les 63 clubs de Regionalliga
    (table league_groups) + les clubs de Bundesliga / 2.Liga (table
    league_group_home, repli sur _HOME_REGIONS_DEFAULT)."""
    regions = dict(_HOME_REGIONS_DEFAULT)
    try:
        con = sqlite3.connect(db_path)
        try:
            for league, group, sub, club in con.execute(
                    "SELECT league_name, group_name, subgroup, club_name FROM league_groups "
                    "WHERE league_name = 'Regionalliga'"):
                regions[club] = (_short_group(group), sub)
            try:
                for club, group, sub in con.execute(
                        "SELECT club_name, group_name, subgroup FROM league_group_home"):
                    regions[club] = (_short_group(group), sub)
            except sqlite3.Error:
                pass  # table absente : on garde le repli
        finally:
            con.close()
    except sqlite3.Error:
        pass
    return regions


def slot_key(region):
    """Clé du « slot » de taille : un groupe, ou un sous-groupe pour Süd."""
    group, sub = region
    return f"{SUED}/{sub}" if group == SUED else group


def _limits(key):
    return _LIMITS_SUED_SUB if key.startswith(f"{SUED}/") else _LIMITS_GROUP


def initial_regionalliga(clubs, regions):
    """Liste de départ (entrelacée comme le classement fusionné : 1er de chaque
    groupe, 2e de chaque groupe...) et promus initiaux. `clubs` = clubs lus en
    base ; chaque groupe est trié par niveau d'attaque décroissant."""
    by_group = {g: [] for g in GROUP_ORDER}
    for c in clubs:
        group = regions.get(c.nom, DEFAULT_REGION)[0]
        by_group.setdefault(group, []).append(c)
    for g in by_group:
        by_group[g].sort(key=lambda c: (c.atq + c.defense, c.atq), reverse=True)
    merged = _interleave(by_group)
    # promus initiaux : le meilleur de chaque camp (Ost/Süd et West/Nord)
    promus = []
    for pair in PROMOTION_PAIRS:
        side = [c for g in pair for c in by_group.get(g, [])]
        if side:
            promus.append(max(side, key=lambda c: (c.atq + c.defense, c.atq)))
    return merged, promus


def _interleave(tables_by_group):
    merged = []
    longest = max((len(t) for t in tables_by_group.values()), default=0)
    for rank in range(longest):
        for g in GROUP_ORDER:
            t = tables_by_group.get(g, [])
            if rank < len(t):
                merged.append(t[rank])
    return merged


# ---------------------------------------------------------------------------
# Descente de 2.Liga : choix du groupe d'accueil
# ---------------------------------------------------------------------------
def place_relegated(name, regions, members_by_slot):
    """Région (groupe, sous-groupe) où le club relégué de 2.Liga est placé.
    Sa région d'origine, sauf si ce groupe est plein ou si un autre groupe est
    sous son effectif minimum (alors le groupe le moins fourni). Met à jour
    `members_by_slot` et `regions`."""
    home = regions.get(name, DEFAULT_REGION)
    all_slots = {f"{SUED}/{s}": (SUED, s) for s in SUED_SUBS}
    all_slots.update({OST: (OST, "Wien/NÖ/Burgenland"), NORD: (NORD, "Oberösterreich"), WEST: (WEST, "Tirol")})
    sizes = {k: members_by_slot.get(k, 0) for k in all_slots}
    key = slot_key(home)
    lo, hi = _limits(key)
    smallest = min(sizes, key=lambda k: (sizes[k] - _limits(k)[0], sizes[k]))
    if sizes.get(key, 0) >= hi or (sizes[smallest] < _limits(smallest)[0] and smallest != key):
        # groupe d'origine plein, ou groupe sous-effectif à combler. Pour Süd,
        # on préfère d'abord l'autre sous-groupe de Süd s'il est dans les limites.
        if home[0] == SUED:
            other = [k for k in all_slots if k.startswith(f"{SUED}/") and k != key]
            if other and sizes[other[0]] < _limits(other[0])[1]:
                smallest = other[0]
        key = smallest
    region = home if slot_key(home) == key else all_slots[key]
    if slot_key(home) != key and key in (OST, NORD, WEST):
        # sous-groupe informatif (Wien/NÖ/..., OÖ/Salzburg, Tirol/Vorarlberg) : on garde un libellé cohérent
        region = (key, {OST: "Wien/NÖ/Burgenland", NORD: "Oberösterreich", WEST: "Tirol"}[key])
    regions[name] = region
    members_by_slot[key] = members_by_slot.get(key, 0) + 1
    return region


def members_by_slot(clubs, regions):
    out = {}
    for c in clubs:
        k = slot_key(regions.get(c.nom, DEFAULT_REGION))
        out[k] = out.get(k, 0) + 1
    return out


# ---------------------------------------------------------------------------
# Saison de Regionalliga
# ---------------------------------------------------------------------------
def _league(clubs):
    """Aller-retour dans le groupe ; table triée. Groupe de moins de 2 clubs :
    rien à jouer."""
    clubs = list(clubs)
    if len(clubs) < 2:
        return clubs
    return table_league(classic_league(clubs))


def play_regionalliga(new_clubs, regions):
    """Joue toute la saison de Regionalliga. Renvoie (classement fusionné,
    {groupe: classement du groupe}, détails du groupe Süd)."""
    by_slot = {}
    for c in new_clubs:
        by_slot.setdefault(slot_key(regions.get(c.nom, DEFAULT_REGION)), []).append(c)

    tables = {}
    for g in (OST, NORD, WEST):
        tables[g] = _league(by_slot.get(g, []))

    # Süd : automne par sous-groupe, puis play-off de promotion / de maintien
    # avec les points d'automne divisés par 2.
    sub_tables = {s: _league(by_slot.get(f"{SUED}/{s}", [])) for s in SUED_SUBS}
    promo, maintien = [], []
    for s in SUED_SUBS:
        promo.extend(sub_tables[s][:SUED_TOP_N])
        maintien.extend(sub_tables[s][SUED_TOP_N:])
    for c in promo + maintien:
        c.point = (c.point + 1) // 2
    promo_t = _league(promo)
    maintien_t = _league(maintien)
    tables[SUED] = promo_t + maintien_t
    sued_detail = {"sub_tables": sub_tables, "promotion": promo_t, "maintien": maintien_t}
    return _interleave(tables), tables, sued_detail


def _tie(c1, c2):
    """Barrage aller-retour (c1 reçoit l'aller). Vainqueur au score cumulé puis
    aux tirs au but. Contrairement à competition.two_leg_tie, les DEUX clones
    sont enregistrés dans le registre des participants (leurs matchs
    apparaissent sur les fiches club) et le NOM du vainqueur est renvoyé."""
    x = Club(c1.nom, c1.get_atq(), c1.get_def())
    y = Club(c2.nom, c2.get_atq(), c2.get_def())
    sx_a, sy_a = x.match(y, competition="Barrage", knockout=True)    # aller chez x
    # v13.5.7 : aggregate_before -> prolongation si le cumul est à égalité après le match retour
    sy_r, sx_r = y.match(x, competition="Barrage", knockout=True, aggregate_before=(sy_a, sx_a))    # retour chez y
    _competition._CUP_PARTICIPANTS_LOG.extend([x, y])
    ax, ay = sx_a + sx_r, sy_a + sy_r
    txt = f"{sx_a}-{sy_a}, {sy_r}-{sx_r}"
    if ax > ay:
        win, lose, pens = x, y, ""
    elif ax < ay:
        win, lose, pens = y, x, ""
    else:
        pen, p1, p2, _ = x.penalty(y)
        if pen == 1:
            win, lose, pens = x, y, f" ({p1}-{p2} aux tirs au but)"
        else:
            win, lose, pens = y, x, f" ({p2}-{p1} aux tirs au but)"
    print(f"{win.nom} élimine {lose.nom} en play-off de promotion aller-retour, {txt}{pens}")
    return win.nom


def promotion_playoffs(tables, merged):
    """Désigne les 2 clubs promus en 2.Liga. Renvoie (promus = tuple de 2
    VRAIS clubs du classement, champions {groupe: club})."""
    real = {c.nom: c for c in merged}
    champions = {}
    for g in GROUP_ORDER:
        t = tables.get(g, [])
        if not t:
            continue
        champ = t[0]
        # renonciation (licence) : le vice-champion prend la place
        if len(t) > 1 and random.random() < LICENCE_REFUSAL_PROB:
            print(f"{champ.nom}, champion de la Regionalliga {g}, renonce à monter en 2.Liga (licence) : "
                  f"{t[1].nom} le remplace")
            champ = t[1]
        champions[g] = champ
    promus = []
    for ga, gb in PROMOTION_PAIRS:
        ca, cb = champions.get(ga), champions.get(gb)
        if ca is None or cb is None:
            promus.append(real[(ca or cb).nom])
            continue
        if random.random() < 0.5:
            ca, cb = cb, ca
        promus.append(real[_tie(ca, cb)])
    return tuple(promus), champions


def print_regionalliga(tables, sued_detail, datea, dateb):
    """Affichage des classements, dans le style des autres championnats."""
    for g in (OST, NORD, WEST):
        t = tables.get(g, [])
        if not t:
            continue
        print(f"Vainqueur Regionalliga {g} {datea}/{dateb} : {t[0].nom} avec {t[0].point}")
        for i in range(1, len(t)):
            print(f"{i + 1} - {t[i].nom} ({t[i].atq}, {t[i].defense}) avec {t[i].point}")
        print("↓↓↓")
    promo, maint = sued_detail["promotion"], sued_detail["maintien"]
    if promo:
        print(f"Vainqueur Regionalliga Süd (play-off de promotion) {datea}/{dateb} : {promo[0].nom} avec {promo[0].point}")
        for i in range(1, len(promo)):
            print(f"{i + 1} - {promo[i].nom} ({promo[i].atq}, {promo[i].defense}) avec {promo[i].point}")
        print("↓↓↓")
    if maint:
        print(f"Play-off de maintien Regionalliga Süd {datea}/{dateb} :")
        for i in range(len(maint)):
            print(f"{len(promo) + i + 1} - {maint[i].nom} ({maint[i].atq}, {maint[i].defense}) avec {maint[i].point}")
        print("↓↓↓")


def cup_entrants(club_ba3, n=CUP_REGIONALLIGA_SLOTS):
    """Clubs de Regionalliga admis en ÖFB Cup : les `n` premiers du classement
    fusionné de la saison précédente (champions de groupe d'abord)."""
    return list(club_ba3[:n])
