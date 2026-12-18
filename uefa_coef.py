# -*- coding: utf-8 -*-
# v13.5.13 : BARÈME ÉQUILIBRÉ -- les points tiennent compte du NIVEAU des adversaires affrontés (phase de ligue et phase finale), du poids
# de chaque tour (8es < quarts < demies < finale) et d'un BONUS DE TITRE / DE FINALISTE : un vainqueur de coupe d'Europe ne peut plus
# rapporter moins qu'un éliminé en 8es (cf. OPP_*, TOUR_WEIGHT, TITLE_BONUS, FINALIST_BONUS, season_points)
# v13.0.10 : CORRECTIF -- la phase de ligue (tour « Phase de ligue » posé depuis la 12.7.0) n'était plus comptée (victoires, nuls, bonus de classement) ;
# la moyenne d'un championnat inclut désormais les clubs engagés en Europe à 0 point (cf. engaged, record_season)
# v13.0.8 : relevé des clubs envoyés en Europe et de la voie d'accès de chaque place (record_europe, assoc_history["sent"])
# v13.0.7 : ÉTALONNAGE AUTOMATIQUE des échelles (clubs et championnats) : les valeurs ne s'effondrent plus d'une saison à l'autre
# (cf. calibrate) ; recalcul de tout l'historique (rebuild_history) ; valeur d'association figée au départ
# v13.0.6 : évolution du NOMBRE DE PLACES RÉEL en Europe de chaque championnat (record_places, assoc_history["places"])
# v13.0.5 : le classement UEFA des championnats (valeur d'association) fixe les places européennes (cf. assign_league_slots)
# v13.0.4 : barrages en cascade (C1 -> C3 -> C4) : seuls comptent ceux de la coupe où le club finit sa saison (cf. season_points)
# v13.0.2 : + parcours européen de chaque saison (hist[i]["euro"], cf. european_run)
# v13.0.1 : + attaque / défense par saison, historique de valeur des associations (cf. rating_history, assoc_history)
# v13.0.0 : NOUVEAU MODULE -- le CLASSEMENT UEFA des clubs, désormais DISTINCT de leur note de niveau.
"""
uefa_coef.py — Classement UEFA des clubs sur 5 saisons (13.0.0).

Avant la 13.0.0, le « niveau UEFA » d'un club était simplement sa note de niveau Club.nv = (attaque + défense) x 10 : le
classement UEFA et la force du club étaient une seule et même valeur. Désormais :

  * Club.nv    = NOTE DE NIVEAU du club (attaque + défense), inchangée : elle sert toujours à la force sportive ;
  * Club.uefa  = VALEUR UEFA du club, calculée ici sur une fenêtre de 5 saisons, à partir des RÉSULTATS EUROPÉENS.

Principe (identique à celui d'un coefficient UEFA réel, qui additionne les 5 dernières saisons) :

  * Au coup d'envoi de la simulation, chaque club reçoit une VALEUR ORIGINALE = sa note de niveau (attaque + défense) x 10.
  * À chaque saison terminée, on retire 1/5 de cette valeur originale (elle simule la « perte » du niveau d'avant la
    simulation) et on ajoute le COEFFICIENT de la saison qui vient de se jouer (cf. season_points).
  * Valeur UEFA après n saisons terminées :
        uefa = valeur_originale x max(0, 5 - n) / 5  +  somme des coefficients des (au plus) 5 dernières saisons x COEF_SCALE
    Exemple : pendant la saison 3 (n = 2 saisons terminées), le PSG a 3/5 de sa valeur originale + coef saison 1 + coef
    saison 2. À partir de la saison 6, il ne reste plus rien de la valeur originale : seuls comptent les 5 derniers coefs
    (la saison la plus ancienne sort de la fenêtre à chaque nouvelle saison).

Coefficient d'une saison (barème inspiré de celui de l'UEFA depuis 2024, simplifié -- tout se règle dans les constantes
ci-dessous) :
  * phase de ligue des 3 coupes d'Europe : victoire 2 pts, nul 1 pt ;
  * bonus de classement de la phase de ligue (Ligue des Champions : 12 pts pour le 1er, 6 pts à partir de la 25e place,
    Ligue Europa : 6 -> 0, Ligue Europa Conférence : 4 -> 0) ;
  * bonus de phase finale : 1,5 pt (C1) / 1 pt (C3) / 0,5 pt (C4) par tour atteint parmi 8es, quarts, demies, finale
    (les matchs de phase finale eux-mêmes ne rapportent pas de points, seuls les tours atteints comptent) ;
  * barrages ("Barrage - <coupe>") : demi-points (victoire 1 pt, nul 0,5 pt), comme les qualifications dans le coefficient
    d'association de l'UEFA.
Un club absent des coupes d'Europe marque 0 pt cette saison-là (sa valeur originale continue donc de fondre).

PLANCHER UEFA (comme dans le vrai coefficient de club) : la valeur d'un club ne descend jamais sous FLOOR_SHARE (20 %) de la
valeur de son ASSOCIATION (son pays). La valeur d'une association suit exactement le même principe que celle d'un club :
  * chaque saison, points de l'association = total des points de ses clubs engagés en Europe / nombre de ces clubs ;
  * valeur d'association = valeur originale x max(0, 5 - n) / 5 + somme des 5 derniers points x COEF_SCALE, où la valeur
    originale d'une association = moyenne des ASSOC_ORIG_TOP_CLUBS meilleures valeurs originales de ses clubs.
Le pays d'un club est relevé à chaque saison (cf. record_season(countries=...)) ; un club de pays inconnu n'a pas de plancher.

La valeur originale est à l'échelle d'une note de niveau (~ 600 à 1800) alors que les points UEFA sont petits : une ÉCHELLE
convertit les points à cette échelle pour que les deux se somment. Depuis la 13.0.7 elle est ÉTALONNÉE AUTOMATIQUEMENT (cf.
calibrate, AUTO_CALIBRATE) : un club (ou un championnat) engagé en Europe conserve en moyenne sa valeur de départ une fois la fenêtre
de 5 saisons remplie ; COEF_SCALE n'est plus que la valeur de repli.

Le moteur recrée sans arrêt des objets Club « jetables » : comme economy.py / academy.py, la valeur est donc suivie PAR
NOM dans un registre {nom du club: {"orig": float, "coefs": [{"season", "pts"}, ...], "last": saison, "country": pays, "hist": [...]}} tenu par
run_simulation.py (variable globale `club_uefa`, capturée par les checkpoints) et rattaché à chaque saison par set_context().

Module VOLONTAIREMENT autonome (aucun import du moteur) : importable partout sans risque de cycle.
"""

# ---------------------------------------------------------------------------
# Réglages (tout ce qui se calibre est ici)
# ---------------------------------------------------------------------------

# v13.0.0 : False = ancien comportement (valeur UEFA = note de niveau nv, pas de suivi sur 5 saisons)
ENABLED = True

# v13.0.0 : nombre de saisons de la fenêtre (la valeur originale fond de 1/WINDOW_SEASONS par saison terminée)
WINDOW_SEASONS = 5

# v13.0.0 : plancher UEFA : part de la valeur de l'association (pays) sous laquelle la valeur d'un club ne peut pas descendre
FLOOR_SHARE = 0.20
# v13.0.0 : valeur originale d'une association = moyenne des N meilleures valeurs originales de ses clubs
ASSOC_ORIG_TOP_CLUBS = 10
# v13.0.5 : True = les places européennes de chaque championnat dépendent de son rang au classement UEFA des championnats ;
# False = ancienne répartition figée (Premier League 4 places en Ligue des Champions, etc.)
LEAGUE_RANKING_DRIVES_EUROPE = True
ASSOC_KEY = "__assoc__"   # clé réservée du registre : {pays: {"coefs": [{"season", "pts"}]}}

# v13.0.0 : conversion « points de coefficient UEFA » -> échelle de la note de niveau (cf. docstring)
COEF_SCALE = 35.0   # v13.0.7 : valeur de repli (13 -> 35 : les points de la simulation sont bien plus bas que les coefficients réels) ;
#                      l'échelle réellement utilisée est étalonnée automatiquement si AUTO_CALIBRATE
# v13.0.7 : True = après la 1re saison jouée, les deux échelles (clubs, championnats) sont étalonnées pour que les clubs (et
# championnats) engagés en Europe gardent EN MOYENNE leur valeur de départ : 5 x points moyens x échelle = valeur de départ moyenne.
# Elles sont ensuite figées (registre["__meta__"]). False = échelle fixe COEF_SCALE pour tout.
AUTO_CALIBRATE = True
META_KEY = "__meta__"   # clé réservée du registre : {"club_scale", "assoc_scale"}

# v13.0.0 : noms des 3 coupes d'Europe tels qu'écrits dans Club.historique[i]["competition"] (cf. saison.py)
UCL = "Ligue des Champions"
UEL = "Ligue Europa"
UECL = "Ligue Europa Conférence"
COMPETITIONS = (UCL, UEL, UECL)

# v13.0.0 : points de match en phase de ligue
WIN_POINTS = 2.0
DRAW_POINTS = 1.0
# v13.0.0 : points de match en barrage (demi-valeur)
QUALIF_WIN_POINTS = 1.0
QUALIF_DRAW_POINTS = 0.5
QUALIF_PREFIX = "Barrage - "
# v13.0.4 : un club éliminé d'un barrage retombe dans la coupe inférieure (C1 -> C3 -> C4) et y rejoue un barrage : sans règle, il
# cumulait les points de TOUS ses barrages sans jamais se qualifier. True = seuls comptent les points de barrage de la coupe où le
# club termine sa saison (celle dont il joue la phase de ligue ; à défaut, la plus basse des coupes où il a joué un barrage).
QUALIF_ONLY_FINAL_COMPETITION = True

# v13.0.0 : bonus de classement de la phase de ligue : (bonus du 1er, pas par place, plancher). La Conférence perd 0,25
# par place dans le top 8 puis 0,125 par place ensuite (cf. league_phase_bonus).
LEAGUE_PHASE_BONUS = {
    UCL: (12.0, 0.25, 6.0),
    UEL: (6.0, 0.25, 0.0),
    UECL: (4.0, None, 0.0),
}
# v13.0.0 : bonus par tour de phase finale atteint (8es, quarts, demies, finale)
KNOCKOUT_ROUND_BONUS = {UCL: 1.5, UEL: 1.0, UECL: 0.5}
# v13.0.10 : tour posé par competition.tag_phase_tour sur les matchs de phase de ligue des coupes d'Europe (depuis la 12.7.0)
LEAGUE_PHASE_TOUR = "Phase de ligue"
KNOCKOUT_TOURS = ("Huitième de finale", "Quart de finale", "Demi-finale", "Finale")   # noms posés par competition.tag_tour

# v13.5.13 : PONDÉRATION PAR LE NIVEAU DE L'ADVERSAIRE. Chaque match (phase de ligue) et chaque tour (phase finale) est multiplié par
# (valeur de l'adversaire / valeur moyenne des clubs engagés dans la coupe) ** OPP_EXPONENT, bornée à [OPP_MULT_MIN, OPP_MULT_MAX] :
# battre un gros d'Europe rapporte plus que battre un petit club, et un tirage facile rapporte moins qu'un tirage relevé.
OPP_WEIGHTING = True   # v13.5.13 : False = ancien barème (tous les adversaires valent pareil)
OPP_EXPONENT = 1.0
OPP_MULT_MIN = 0.6
OPP_MULT_MAX = 1.5
# v13.5.13 : poids du tour de phase finale (multiplie KNOCKOUT_ROUND_BONUS) : plus on avance, plus le tour rapporte
TOUR_WEIGHT = {"Huitième de finale": 1.0, "Quart de finale": 1.25, "Demi-finale": 1.5, "Finale": 2.0}
# v13.5.13 : bonus du VAINQUEUR et du FINALISTE de chaque coupe (avant : aucun, le titre ne rapportait que le bonus du tour « Finale »,
# ce qui pouvait placer un vainqueur sous un éliminé en 8es ayant fini haut en phase de ligue)
TITLE_BONUS = {UCL: 7.0, UEL: 5.0, UECL: 4.0}
FINALIST_BONUS = {UCL: 3.0, UEL: 2.0, UECL: 1.5}

# ---------------------------------------------------------------------------
# Registre (rattaché à chaque saison par run_simulation.py)
# ---------------------------------------------------------------------------

_REGISTRY = {}
_SEASON = ""
_ASSOC_CACHE = {}   # {pays: valeur d'association} -- vidé à chaque modification du registre


def _clubs():
    """v13.0.0 : entrées de CLUBS du registre (hors clé réservée des associations)."""
    return {k: v for k, v in _REGISTRY.items() if not str(k).startswith("__")}   # v13.0.7 : saute aussi META_KEY


def set_context(registry, season_label):
    """v13.0.0 : rattache le registre de CETTE partie (persisté par les checkpoints). À rappeler à chaque saison (y compris
    après un retour en arrière), puisque ce module ne garde qu'une référence, jamais la donnée elle-même."""
    global _REGISTRY, _SEASON
    _REGISTRY = registry if registry is not None else {}
    _SEASON = season_label
    _ASSOC_CACHE.clear()
    calibrate()   # v13.0.7 : migration d'une partie déjà commencée (échelles absentes du registre)


def init_missing(club_list):
    """v13.0.0 : crée l'entrée de chaque club encore inconnu, avec pour VALEUR ORIGINALE sa note de niveau actuelle
    (attaque + défense) x 10. Sur une partie déjà commencée avant la 13.0.0, la valeur originale est donc celle de la
    première saison simulée avec ce module."""
    for c in club_list or []:
        if c.nom not in _REGISTRY:
            base = getattr(c, "nv", 0) or (getattr(c, "atq", 0) + getattr(c, "defense", 0)) * 10
            # v13.0.1 : + atq0 / def0 (attaque et défense au coup d'envoi, point « Départ » des courbes d'évolution du club)
            _REGISTRY[c.nom] = {"orig": float(base), "coefs": [], "last": None, "country": None, "hist": [],
                                "atq0": getattr(c, "atq", None), "def0": getattr(c, "defense", None)}
    _ASSOC_CACHE.clear()


# ---------------------------------------------------------------------------
# Valeur d'une association (pays) et d'un club
# ---------------------------------------------------------------------------

def _club_scale():
    """v13.0.7 : échelle points UEFA -> valeur pour les CLUBS (étalonnée, sinon COEF_SCALE)."""
    return (_REGISTRY.get(META_KEY, {}).get("club_scale") if AUTO_CALIBRATE else None) or COEF_SCALE


def _assoc_scale():
    """v13.0.7 : échelle points UEFA -> valeur pour les CHAMPIONNATS (étalonnée, sinon COEF_SCALE)."""
    return (_REGISTRY.get(META_KEY, {}).get("assoc_scale") if AUTO_CALIBRATE else None) or COEF_SCALE


def _value_from(orig, coefs, scale):
    n = len(coefs)
    share = max(0, WINDOW_SEASONS - n) / WINDOW_SEASONS
    return orig * share + sum(e["pts"] for e in coefs[-WINDOW_SEASONS:]) * scale


def _assoc_values():
    """v13.0.0 : {pays: valeur d'association}, mise en cache."""
    if _ASSOC_CACHE:
        return _ASSOC_CACHE
    origs = {}
    for e in _clubs().values():
        if e.get("country"):
            origs.setdefault(e["country"], []).append(e["orig"])
    assoc = _REGISTRY.get(ASSOC_KEY, {})
    for country, lst in origs.items():
        top = sorted(lst, reverse=True)[:ASSOC_ORIG_TOP_CLUBS]
        # v13.0.7 : valeur originale FIGÉE à la 1re saison enregistrée (assoc[pays]["orig"]) ; à défaut, moyenne des meilleurs clubs
        frozen = assoc.get(country, {}).get("orig")
        orig = frozen if frozen is not None else sum(top) / len(top)
        _ASSOC_CACHE[country] = _value_from(orig, assoc.get(country, {}).get("coefs", []), _assoc_scale())
    return _ASSOC_CACHE


def assoc_value(country):
    """v13.0.0 : valeur UEFA de l'association (pays) ; 0 si inconnue."""
    return round(_assoc_values().get(country, 0.0), 2)


def floor_of(entry):
    """v13.0.0 : plancher UEFA d'un club (FLOOR_SHARE x valeur de son association ; 0 si son pays est inconnu)."""
    country = entry.get("country")
    return FLOOR_SHARE * _assoc_values().get(country, 0.0) if country else 0.0


def _entry_value(entry):
    return max(_value_from(entry["orig"], entry["coefs"], _club_scale()), floor_of(entry))


def value(name, default=0.0):
    """v13.0.0 : valeur UEFA actuelle du club (`default` si le club est inconnu du registre, ou si le module est désactivé)."""
    if not ENABLED:
        return default
    entry = _REGISTRY.get(name)
    if entry is None or name == ASSOC_KEY:
        return default
    return round(_entry_value(entry), 2)


def breakdown(name):
    """v13.0.0 : détail de la valeur d'un club, pour l'affichage : {"orig", "orig_share", "orig_part", "coefs", "coef_part",
    "floor", "country", "total", "seasons_done"} (None si inconnu). `coefs` = les (au plus) 5 derniers coefficients, du plus
    ancien au plus récent ; "total" tient compte du plancher."""
    entry = _REGISTRY.get(name)
    if entry is None or name == ASSOC_KEY:
        return None
    n = len(entry["coefs"])
    share = max(0, WINDOW_SEASONS - n) / WINDOW_SEASONS
    recent = entry["coefs"][-WINDOW_SEASONS:]
    coef_part = sum(e["pts"] for e in recent) * _club_scale()   # v13.0.7
    return {"orig": entry["orig"], "orig_share": share, "orig_part": round(entry["orig"] * share, 2),
            "coefs": [dict(e) for e in recent], "coef_part": round(coef_part, 2),
            "floor": round(floor_of(entry), 2), "country": entry.get("country"),
            "total": round(_entry_value(entry), 2), "seasons_done": n}


def history(name):
    """v13.0.0 : évolution saison par saison d'un club : [{"season", "pts", "value", "floor", "orig_part", "coef_part"}], du plus
    ancien au plus récent (la valeur est celle APRÈS la saison indiquée, donc celle de la saison suivante). [] si inconnu."""
    entry = _REGISTRY.get(name)
    return [dict(h) for h in entry.get("hist", [])] if entry and name != ASSOC_KEY else []


def start_value(name):
    """v13.0.0 : valeur originale (au coup d'envoi) d'un club, None si inconnu."""
    entry = _REGISTRY.get(name)
    return entry["orig"] if entry and name != ASSOC_KEY else None


def assign_league_slots(template, countries, sizes):
    """v13.0.5 : répartition des places européennes d'après le CLASSEMENT UEFA DES CHAMPIONNATS (valeur d'association).
    `template` = [(clé_de_slot, nb_clubs_nécessaires)] dans l'ordre des « slots » du barème de saison.py : le slot n°1 a les
    places du 1er championnat (4 en Ligue des Champions, etc.), le n°2 celles du 2e... ; `countries` = {clé_de_championnat: pays} ;
    `sizes` = {clé_de_championnat: nombre de clubs éligibles à l'Europe}. Les championnats sont triés par valeur d'association
    décroissante (égalité : ordre du barème) et reçoivent les slots dans cet ordre ; un championnat trop petit pour un slot
    (il faut atteindre le dernier rang qualificatif du slot) passe au suivant. Renvoie {clé_de_slot: clé_de_championnat}.
    Répartition inchangée (identité) si le module est désactivé, si aucune valeur n'existe encore (toute 1re saison) ou si
    l'attribution est impossible. Mémorise le rang d'attribution de chaque pays pour la saison en cours (fiche championnat)."""
    keys = [k for k, _need in template]
    identity = {k: k for k in keys}
    if not (ENABLED and LEAGUE_RANKING_DRIVES_EUROPE):
        return identity
    vals = {k: assoc_value(countries.get(k)) for k in keys}
    if not any(vals.values()):
        return identity
    idx = {k: i for i, k in enumerate(keys)}
    left = sorted(keys, key=lambda k: (-vals[k], idx[k]))
    mapping = {}
    for slot, need in template:
        pick = next((k for k in left if sizes.get(k, 0) >= need), None)
        if pick is None:
            return identity
        mapping[slot] = pick
        left.remove(pick)
    return mapping


def record_allocation(mapping, template_keys, countries):
    """v13.0.6 : note, pour la saison en cours, le rang d'attribution (n° du slot reçu) de chaque championnat :
    assoc[pays]["alloc"][saison] = rang. `mapping` = {slot: championnat} (cf. assign_league_slots, y compris l'identité de la
    1re saison). Sans effet si le module est désactivé."""
    if not ENABLED:
        return
    assoc = _REGISTRY.setdefault(ASSOC_KEY, {})
    for position, slot in enumerate(template_keys, 1):
        country = countries.get(mapping.get(slot))
        if not country:
            continue
        assoc.setdefault(country, {"coefs": []}).setdefault("alloc", {})[_SEASON] = position


ROUTES = ("direct", "barrage", "coupe", "coupe_ligue", "tenant", "remplaçant")   # v13.0.8 : voies d'accès comptées comme des places ("cédée" : place perdue)


def record_europe(entries, countries):
    """v13.0.8 : relevé COMPLET de la saison en cours, par championnat. `entries` = liste de {"comp", "club", "league", "route", "pos",
    "wanted"} (cf. saison.py) ; `countries` = {clé_de_championnat: pays}. Mémorise assoc[pays]["sent"][saison] = [[coupe, club, voie, rang
    final | None, club_prévu | None], ...] (la coupe est indexée dans COMPETITIONS) et assoc[pays]["places"][saison] = [Ligue des
    Champions, Ligue Europa, Conférence] (comptage des clubs engagés, voies de ROUTES : directes, barrages, coupe nationale, coupe de la
    Ligue, tenant du titre, remplaçants de la banque d'équipes). Une place « cédée » (vainqueur de coupe déjà qualifié) est notée dans
    "sent" mais n'est pas comptée : c'est le pays du remplaçant qui la compte. Un club n'est compté que dans la première coupe où il
    entre (cf. saison.py). Sans effet si le module est désactivé."""
    if not ENABLED:
        return
    assoc = _REGISTRY.setdefault(ASSOC_KEY, {})
    per_country, counts = {}, {}
    for e in entries:
        country = countries.get(e.get("league"))
        if not country or e["comp"] not in COMPETITIONS:
            continue
        ci = COMPETITIONS.index(e["comp"])
        per_country.setdefault(country, []).append([ci, e["club"], e["route"], e.get("pos"), e.get("wanted")])
        if e["route"] in ROUTES:
            counts.setdefault(country, [0, 0, 0])[ci] += 1
    for country in set(countries.values()):
        a = assoc.setdefault(country, {"coefs": []})
        a.setdefault("places", {})[_SEASON] = counts.get(country, [0, 0, 0])
        a.setdefault("sent", {})[_SEASON] = per_country.get(country, [])


def record_places(places_by_country):
    """v13.0.6 : note le NOMBRE DE PLACES RÉEL de chaque championnat pour la saison en cours : assoc[pays]["places"][saison] =
    [Ligue des Champions, Ligue Europa, Conférence], compté sur les clubs qui ont réellement participé à chaque coupe (une place
    = un club qui entre dans cette coupe ; un club n'est compté que dans la première coupe où il entre : le perdant d'un barrage
    qui retombe dans la coupe inférieure ne compte pas deux fois). Le tenant du titre, les places reversées quand un club en a
    deux et les remplaçants tirés de la banque d'équipes sont donc comptés, pour le pays du club qui joue réellement."""
    if not ENABLED:
        return
    assoc = _REGISTRY.setdefault(ASSOC_KEY, {})
    for country, counts in places_by_country.items():
        if country:
            assoc.setdefault(country, {"coefs": []}).setdefault("places", {})[_SEASON] = [int(n) for n in counts]


def league_order(countries):
    """v13.0.5 : [(clé_de_championnat, valeur d'association)] du meilleur au moins bon (pour l'affichage console)."""
    vals = {k: assoc_value(c) for k, c in countries.items()}
    return sorted(vals.items(), key=lambda t: -t[1])


def rating_history(name):
    """v13.0.1 : attaque et défense d'un club saison par saison : {"start": (atq, déf) | None, "seasons": [{"season", "atq", "def"}]}
    (les saisons enregistrées avant la 13.0.1 n'ont pas de note : elles sont simplement absentes)."""
    entry = _REGISTRY.get(name)
    if entry is None or name == ASSOC_KEY:
        return {"start": None, "seasons": []}
    start = (entry.get("atq0"), entry.get("def0")) if entry.get("atq0") is not None else None
    return {"start": start, "seasons": [{"season": h["season"], "atq": h["atq"], "def": h["def"]}
                                         for h in entry.get("hist", []) if h.get("atq") is not None]}


def start_rank(name):
    """v13.0.1 : rang UEFA au coup d'envoi (d'après la valeur originale), None si inconnu."""
    rows = sorted(((n, e["orig"]) for n, e in _clubs().items()), key=lambda t: (-t[1], t[0]))
    return next((i + 1 for i, (n, _v) in enumerate(rows) if n == name), None)


def assoc_history(country):
    """v13.0.1 : évolution de l'association (championnat) d'un pays : {"orig": float | None, "hist": [{"season", "pts", "value"}]}.
    `pts` = points de la saison (moyenne par club engagé en Europe), `value` = valeur UEFA de l'association après la saison."""
    a = _REGISTRY.get(ASSOC_KEY, {}).get(country)
    if not a:
        return {"orig": None, "hist": []}
    # v13.0.5 : + "alloc" = {saison: rang d'attribution des places européennes cette saison-là}
    return {"orig": a.get("orig"), "hist": [dict(h) for h in a.get("hist", [])], "alloc": dict(a.get("alloc", {})),
            "places": {s: list(p) for s, p in a.get("places", {}).items()},   # v13.0.6 : {saison: [ldc, le, conf]}
            "sent": {s: [list(r) for r in rows] for s, rows in a.get("sent", {}).items()}}   # v13.0.8 : {saison: [[coupe, club, voie, rang, prévu]]}


def assoc_rank_history():
    """v13.0.1 : ({saison: {pays: rang}}, {pays: rang au coup d'envoi}) -- classement des associations par valeur UEFA."""
    assoc = _REGISTRY.get(ASSOC_KEY, {})
    by_season, start = {}, []
    for country, a in assoc.items():
        for h in a.get("hist", []):
            by_season.setdefault(h["season"], []).append((country, h["value"]))
        if a.get("orig") is not None:
            start.append((country, a["orig"]))
    rank = lambda rows: {n: i + 1 for i, (n, _v) in enumerate(sorted(rows, key=lambda t: (-t[1], t[0])))}
    return {s: rank(rows) for s, rows in by_season.items()}, rank(start)


def rank_history():
    """v13.0.0 : {saison: {nom_club: rang UEFA après cette saison}} pour tous les clubs (rang 1 = meilleure valeur)."""
    by_season = {}
    for name, e in _clubs().items():
        for h in e.get("hist", []):
            by_season.setdefault(h["season"], []).append((name, h["value"]))
    return {season: {n: i + 1 for i, (n, _v) in enumerate(sorted(rows, key=lambda t: (-t[1], t[0])))}
            for season, rows in by_season.items()}


def ranking(clubs):
    """v13.0.0 : `clubs` triés par valeur UEFA décroissante (égalité : note de niveau, puis nom -> ordre stable)."""
    return sorted(clubs, key=lambda c: (-value(c.nom, getattr(c, "nv", 0)), -getattr(c, "nv", 0), c.nom))


# ---------------------------------------------------------------------------
# Coefficient d'une saison
# ---------------------------------------------------------------------------

def league_phase_bonus(comp, rank):
    """v13.0.0 : bonus de classement en phase de ligue (0 si `rank` inconnu)."""
    if not rank:
        return 0.0
    top, step, floor = LEAGUE_PHASE_BONUS[comp]
    if step is None:   # Ligue Europa Conférence : 4 pts pour le 1er, -0,25 par place jusqu'à la 8e, puis -0,125 par place
        if rank <= 8:
            bonus = top - 0.25 * (rank - 1)
        else:
            bonus = top - 0.25 * 7 - 0.125 * (rank - 8)
        return max(floor, bonus) if rank <= 24 else floor
    return max(floor, top - step * (rank - 1))


def opp_mult(opp_strength, ref_strength):
    """v13.5.13 : multiplicateur de points selon le niveau de l'adversaire (1.0 si inconnu ou si la pondération est désactivée)."""
    if not OPP_WEIGHTING or not opp_strength or not ref_strength:
        return 1.0
    return max(OPP_MULT_MIN, min(OPP_MULT_MAX, (opp_strength / ref_strength) ** OPP_EXPONENT))


def season_points(name, historique, ranks_by_comp=None, strengths=None, refs=None, finals=None):   # v13.5.13 : + strengths, refs, finals
    """v13.0.0 : coefficient UEFA du club `name` pour UNE saison, d'après son Club.historique de la saison (matchs fusionnés de
    tous les objets Club du même nom) et les rangs de phase de ligue {coupe: {nom_club: rang}}. Les matchs de championnat et de
    coupe nationale sont ignorés.
    v13.5.13 : `strengths` = {nom_club: valeur}, `refs` = {coupe: valeur moyenne des clubs engagés} (pondération par le niveau des
    adversaires) ; `finals` = {coupe: {"champion", "finaliste"}} (bonus de titre / de finaliste). Sans ces données : ancien barème."""
    pts = 0.0
    played_league_phase = set()
    qualif_pts = {}   # v13.0.4 : {coupe: points de barrage}
    reached = {}   # {coupe: {tour: [adversaires affrontés à ce tour]}}   # v13.5.13 : liste d'adversaires (au lieu d'un simple ensemble de tours)
    strengths = strengths or {}
    refs = refs or {}
    for h in historique or []:
        comp = h.get("competition") or ""
        res = h.get("resultat")
        if comp.startswith(QUALIF_PREFIX):
            qcomp = comp[len(QUALIF_PREFIX):]
            if qcomp in COMPETITIONS:
                qualif_pts[qcomp] = qualif_pts.get(qcomp, 0.0) + (
                    QUALIF_WIN_POINTS if res == "victoire" else QUALIF_DRAW_POINTS if res == "nul" else 0.0)
            continue
        key = comp[:-len(" - Finale")] if comp.endswith(" - Finale") else comp
        if key not in COMPETITIONS:
            continue
        tour = h.get("tour")
        # v13.0.10 : la phase de ligue porte le tour « Phase de ligue » (et non plus None) : sans cela, ses points n'étaient jamais comptés
        if tour is None or tour == LEAGUE_PHASE_TOUR:   # phase de ligue (cup_tour pose toujours un "tour" aux matchs de phase finale)
            played_league_phase.add(key)
            # v13.5.13 : le match est pondéré par le niveau de l'adversaire affronté
            mult = opp_mult(strengths.get(h.get("adversaire")), refs.get(key))
            pts += (WIN_POINTS if res == "victoire" else DRAW_POINTS if res == "nul" else 0.0) * mult
        elif tour in KNOCKOUT_TOURS:
            # v13.5.13 : on garde les adversaires de chaque tour (pondération par leur niveau)
            reached.setdefault(key, {}).setdefault(tour, []).append(h.get("adversaire"))
    # v13.0.4 : points de barrage (cf. QUALIF_ONLY_FINAL_COMPETITION)
    if QUALIF_ONLY_FINAL_COMPETITION and qualif_pts:
        counted = [c for c in qualif_pts if c in played_league_phase]
        if not played_league_phase:   # jamais qualifié en phase de ligue : seul le DERNIER barrage (coupe la plus basse) compte
            counted = [max(qualif_pts, key=COMPETITIONS.index)]
        pts += sum(qualif_pts[c] for c in counted)
    else:
        pts += sum(qualif_pts.values())
    for comp in played_league_phase:
        pts += league_phase_bonus(comp, (ranks_by_comp or {}).get(comp, {}).get(name))
    for comp, tours in reached.items():
        for tour, opps in tours.items():
            # v13.5.13 : bonus du tour = base x poids du tour x niveau moyen des adversaires affrontés à ce tour
            mults = [opp_mult(strengths.get(o), refs.get(comp)) for o in opps if o]
            mult = sum(mults) / len(mults) if mults else 1.0
            pts += KNOCKOUT_ROUND_BONUS[comp] * TOUR_WEIGHT.get(tour, 1.0) * mult
        # v13.5.13 : bonus de titre / de finaliste (cf. TITLE_BONUS, FINALIST_BONUS)
        fin = (finals or {}).get(comp) or {}
        if fin.get("champion") == name:
            pts += TITLE_BONUS.get(comp, 0.0)
        elif fin.get("finaliste") == name:
            pts += FINALIST_BONUS.get(comp, 0.0)
    return round(pts, 3)


def engaged(historique):
    """v13.0.10 : True si le club a joué au moins un match de coupe d'Europe cette saison (barrage, phase de ligue ou phase finale),
    même sans marquer un seul point. Sert à la moyenne du championnat : un club engagé à 0 point fait baisser la moyenne."""
    for h in historique or []:
        comp = h.get("competition") or ""
        if comp.startswith(QUALIF_PREFIX):
            comp = comp[len(QUALIF_PREFIX):]
        elif comp.endswith(" - Finale"):
            comp = comp[:-len(" - Finale")]
        if comp in COMPETITIONS:
            return True
    return False


# v13.0.2 : tours de phase finale, du plus avancé au moins avancé (noms posés par competition.tag_tour ; « Play-off » = barrage de phase de ligue)
_RUN_TOURS = ("Finale", "Demi-finale", "Quart de finale", "Huitième de finale", "Play-off")


def european_run(name, historique, europe_details=None):
    """v13.0.2 : parcours européen du club cette saison, en texte court (ce qui explique son coefficient), d'après son Club.historique
    et les détails de coupe : « Ligue des Champions : Quart de finale (phase de ligue 5e) », « Ligue Europa : Vainqueur »,
    « Ligue Europa Conférence : Barrage »... ; plusieurs coupes sont séparées par « · » ; « Pas de coupe d'Europe » sinon."""
    played, qualif = {}, set()
    for h in historique or []:
        comp = h.get("competition") or ""
        if comp.startswith(QUALIF_PREFIX):
            if comp[len(QUALIF_PREFIX):] in COMPETITIONS:
                qualif.add(comp[len(QUALIF_PREFIX):])
            continue
        key = comp[:-len(" - Finale")] if comp.endswith(" - Finale") else comp
        if key in COMPETITIONS:
            played.setdefault(key, set())
            if h.get("tour") in _RUN_TOURS:
                played[key].add(h["tour"])
    ranks = ranks_from_details(europe_details)
    parts = []
    for comp in COMPETITIONS:
        if comp in played:
            tours = played[comp]
            rank = ranks.get(comp, {}).get(name)
            lp = f"phase de ligue {rank}e" if rank else "phase de ligue"
            stage = next((t for t in _RUN_TOURS if t in tours), None)
            if stage == "Finale":
                fin = ((europe_details or {}).get(comp) or {}).get("finale") or {}
                stage = "Vainqueur" if fin.get("champion") == name else "Finaliste" if fin.get("finaliste") == name else "Finale"
            parts.append(f"{comp} : {stage} ({lp})" if stage else f"{comp} : {lp[0].upper() + lp[1:]}")
        elif comp in qualif:
            parts.append(f"{comp} : Barrage")
    return " · ".join(parts) if parts else "Pas de coupe d'Europe"


def ranks_from_details(europe_details):
    """v13.0.0 : {coupe: {nom_club: rang en phase de ligue}} à partir des détails de coupe d'Europe de la saison
    ({coupe: detail}, detail["league_phase"] = [{"rank", "name", ...}], cf. saison.py)."""
    out = {}
    for comp, detail in (europe_details or {}).items():
        out[comp] = {row["name"]: row["rank"] for row in (detail or {}).get("league_phase", []) or []}
    return out


def calibrate():
    """v13.0.7 : étalonne UNE fois (puis fige dans registre["__meta__"]) les deux échelles points UEFA -> valeur, d'après les
    saisons déjà enregistrées. Principe : sur une saison, les clubs engagés en Europe ont un coefficient moyen p et une valeur de départ
    moyenne o ; avec échelle = o / (5 x p), un club moyen engagé conserve sa valeur de départ une fois la fenêtre de 5 saisons remplie
    (au lieu de s'effondrer parce que les points de la simulation sont plus bas que les coefficients réels). Même chose, séparément,
    pour les championnats (valeur d'association de départ vs points moyens par club engagé). Moyenne des ratios de toutes les saisons
    enregistrées. Renvoie True si l'étalonnage vient d'être fait (l'historique est alors recalculé : cf. rebuild_history)."""
    if not (ENABLED and AUTO_CALIBRATE):
        return False
    meta = _REGISTRY.get(META_KEY, {})
    if meta.get("club_scale") and meta.get("assoc_scale"):
        return False
    club_rows = {}
    for e in _clubs().values():
        for c in e.get("coefs", []):
            club_rows.setdefault(c["season"], []).append((e["orig"], c["pts"]))
    club_ratios = []
    for rows in club_rows.values():
        eng = [(o, p) for o, p in rows if p > 0]
        if eng:
            club_ratios.append((sum(o for o, _ in eng) / len(eng)) / (WINDOW_SEASONS * (sum(p for _, p in eng) / len(eng))))
    assoc_rows = {}
    for a in _REGISTRY.get(ASSOC_KEY, {}).values():
        if a.get("orig") is None:
            continue
        for c in a.get("coefs", []):
            assoc_rows.setdefault(c["season"], []).append((a["orig"], c["pts"]))
    assoc_ratios = []
    for rows in assoc_rows.values():
        eng = [(o, p) for o, p in rows if p > 0]
        if eng:
            assoc_ratios.append((sum(o for o, _ in eng) / len(eng)) / (WINDOW_SEASONS * (sum(p for _, p in eng) / len(eng))))
    if not club_ratios or not assoc_ratios:
        return False
    _REGISTRY[META_KEY] = {"club_scale": round(sum(club_ratios) / len(club_ratios), 3),
                           "assoc_scale": round(sum(assoc_ratios) / len(assoc_ratios), 3)}
    rebuild_history()
    return True


def scales():
    """v13.0.7 : (échelle clubs, échelle championnats) actuellement utilisées."""
    return _club_scale(), _assoc_scale()


def rebuild_history():
    """v13.0.7 : recalcule TOUTES les valeurs de l'historique (clubs et championnats : value, floor, orig_part, coef_part) à partir
    des données brutes (valeur de départ, coefficients de chaque saison) et des échelles actuelles : l'historique d'une partie
    commencée avec une ancienne échelle redevient cohérent avec les valeurs affichées ailleurs."""
    cs, asc = _club_scale(), _assoc_scale()
    assoc_val = {}
    for country, a in _REGISTRY.get(ASSOC_KEY, {}).items():
        orig, coefs = a.get("orig"), a.get("coefs", [])
        if orig is None:
            continue
        vals = {c["season"]: _value_from(orig, coefs[:j + 1], asc) for j, c in enumerate(coefs)}
        assoc_val[country] = vals
        for h in a.get("hist", []):
            if h["season"] in vals:
                h["value"] = round(vals[h["season"]], 2)
    for e in _clubs().values():
        coefs = e.get("coefs", [])
        idx = {c["season"]: j for j, c in enumerate(coefs)}
        for h in e.get("hist", []):
            j = idx.get(h["season"])
            if j is None:
                continue
            n = j + 1
            share = max(0, WINDOW_SEASONS - n) / WINDOW_SEASONS
            floor = FLOOR_SHARE * assoc_val.get(e.get("country"), {}).get(h["season"], 0.0) if e.get("country") else 0.0
            own = _value_from(e["orig"], coefs[:n], cs)
            h["value"], h["floor"] = round(max(own, floor), 2), round(floor, 2)
            h["orig_part"] = round(e["orig"] * share, 2)
            h["coef_part"] = round(sum(c["pts"] for c in coefs[max(0, n - WINDOW_SEASONS):n]) * cs, 2)
    _ASSOC_CACHE.clear()


def record_season(club_histories, europe_details, season_label, countries=None, ratings=None):   # v13.0.1 : + ratings
    """v13.0.0 : à appeler UNE fois par saison, une fois les coupes d'Europe jouées. Ajoute à CHAQUE club du registre le
    coefficient de la saison (0 s'il n'a pas joué en Europe), ce qui fait fondre d'1/5 la valeur originale, met à jour la valeur
    de chaque association (pays) puis note, pour chaque club, sa nouvelle valeur (plancher UEFA compris) dans son historique.
    `club_histories` = {nom_club: Club.historique fusionné de la saison} ; `countries` = {nom_club: pays} (cf.
    squad_completion.club_countries) ; `ratings` = {nom_club: (attaque, défense)} de la saison (v13.0.1, courbes d'évolution). Sans effet si le module est désactivé ; une saison déjà enregistrée pour un club est
    ignorée (filet de sécurité contre un double appel). Renvoie {nom_club: points} pour les clubs qui en ont."""
    scored = {}
    if not ENABLED:
        return scored
    ranks = ranks_from_details(europe_details)
    # v13.5.13 : niveau de chaque club (valeur UEFA avant cette saison, à défaut note de niveau atq+déf x 10) et niveau moyen des clubs engagés par coupe
    strengths = {}
    for _n in set(club_histories) | set(_clubs()):
        _r = (ratings or {}).get(_n)
        strengths[_n] = value(_n, 0.0) or ((_r[0] + _r[1]) * 10 if _r else 0.0)
    refs = {}
    for _comp in COMPETITIONS:
        _vals = [strengths[_n] for _n, _hist in club_histories.items() if strengths.get(_n) and any(
            ((h.get("competition") or "")[:-len(" - Finale")] if (h.get("competition") or "").endswith(" - Finale") else (h.get("competition") or "")) == _comp
            for h in _hist or [])]
        refs[_comp] = (sum(_vals) / len(_vals)) if _vals else 0.0
    finals = {_c: ((europe_details or {}).get(_c) or {}).get("finale") or {} for _c in COMPETITIONS}
    new_clubs = []
    for name, entry in _clubs().items():
        entry.setdefault("hist", [])
        entry.setdefault("country", None)
        if countries and countries.get(name):
            entry["country"] = countries[name]
        if entry.get("last") == season_label:
            continue
        # v13.5.13 : + niveau des adversaires (strengths, refs) et titres / finales (finals)
        pts = season_points(name, club_histories.get(name, []), ranks, strengths, refs, finals)
        entry["coefs"].append({"season": season_label, "pts": pts})
        entry["last"] = season_label
        entry["_run"] = european_run(name, club_histories.get(name, []), europe_details)   # v13.0.2 : consommé par hist plus bas
        new_clubs.append(name)
        if pts:
            scored[name] = pts
    # association : points de la saison = total des points de ses clubs engagés en Europe / nombre de ces clubs
    assoc = _REGISTRY.setdefault(ASSOC_KEY, {})
    per_country = {}
    for name in new_clubs:
        country = _REGISTRY[name].get("country")
        if country:
            # v13.0.10 : on ne garde que les clubs ENGAGÉS en Europe, mais ceux à 0 point comptent (ils font baisser la moyenne)
            if engaged(club_histories.get(name, [])) or scored.get(name, 0.0) > 0:
                per_country.setdefault(country, []).append(scored.get(name, 0.0))
            else:
                per_country.setdefault(country, [])
    for country, pts_list in per_country.items():
        coefs = assoc.setdefault(country, {"coefs": []})["coefs"]
        if not any(e["season"] == season_label for e in coefs):
            coefs.append({"season": season_label, "pts": round(sum(pts_list) / len(pts_list), 3) if pts_list else 0.0})
    _ASSOC_CACHE.clear()
    # v13.0.1 : valeur de chaque association après la saison (courbe d'évolution de la fiche championnat) ; la valeur originale
    # (point « Départ ») est celle d'avant la première saison enregistrée : on la fige à ce moment-là
    for country, a in assoc.items():
        if a.get("orig") is None:
            origs = sorted((e["orig"] for e in _clubs().values() if e.get("country") == country), reverse=True)[:ASSOC_ORIG_TOP_CLUBS]
            a["orig"] = (sum(origs) / len(origs)) if origs else 0.0
    _ASSOC_CACHE.clear()
    calibrate()   # v13.0.7 : étalonne les échelles sur les données de la 1re saison (et recalcule l'historique) si ce n'est pas déjà fait
    for country, a in assoc.items():
        a.setdefault("hist", [])
        if not any(h["season"] == season_label for h in a["hist"]):
            pts = next((e["pts"] for e in a["coefs"] if e["season"] == season_label), 0.0)
            a["hist"].append({"season": season_label, "pts": pts, "value": round(_assoc_values().get(country, 0.0), 2)})
    for name in new_clubs:
        entry = _REGISTRY[name]
        n = len(entry["coefs"])
        share = max(0, WINDOW_SEASONS - n) / WINDOW_SEASONS
        entry["hist"].append({
            "season": season_label, "pts": entry["coefs"][-1]["pts"], "value": round(_entry_value(entry), 2),
            "floor": round(floor_of(entry), 2), "orig_part": round(entry["orig"] * share, 2),
            "coef_part": round(sum(e["pts"] for e in entry["coefs"][-WINDOW_SEASONS:]) * _club_scale(), 2),   # v13.0.7
            # v13.0.1 : attaque / défense du club cette saison (None si inconnues)
            "euro": entry.pop("_run", None),   # v13.0.2 : parcours européen de la saison
            "atq": round(ratings[name][0], 1) if ratings and name in ratings else None,
            "def": round(ratings[name][1], 1) if ratings and name in ratings else None})
    return scored
