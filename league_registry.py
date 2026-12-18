# -*- coding: utf-8 -*-
"""
league_registry.py -- Registre neutre (aucune dépendance) des championnats.

TOP_FLIGHT_ATTRS : nom de l'attribut `result.club_xxx` de la PREMIÈRE
division de chaque championnat géré. Les divisions inférieures suivent la
convention `club_xxx2`, `club_xxx3`, ... et les tuples de promus la
convention `promu_xxx` (D2 -> D1), `promu_xxx2` (D3 -> D2), ... (cf.
reserve_teams.resolve_divisions).

Extrait de run_simulation.py (où la liste vivait en local) pour être
partageable sans import circulaire.
"""

TOP_FLIGHT_ATTRS = [
    "club_pl", "club_sa", "club_bl", "club_l1", "club_liga", "club_jpl", "club_fl", "club_sl",
    "club_slg", "club_lp", "club_er", "club_plis", "club_sld", "club_en", "club_ek", "club_ps",
    "club_hnl", "club_az", "club_cssl", "club_nl", "club_ba", "club_otp", "club_plb", "club_ru",
    "club_plu", "club_slv", "club_fin", "club_cl", "club_slr", "club_kaz", "club_kos", "club_ilf",
    "club_boh", "club_arm", "club_bgl", "club_lux", "club_mol", "club_all", "club_vl", "club_bel",
    "club_and", "club_let", "club_pdi", "club_mal", "club_mcd", "club_sls", "club_mont", "club_geo",
    "club_irn", "club_lun", "club_cp", "club_sama", "club_nlg", "club_est",
]

# v11.8.0 : (clé, nom, pays) de chaque championnat, pour les fiches « Championnat » (cf. competition_history.py).
# Doit rester aligné avec run_simulation.LEAGUE_REGISTRY (même clés, mêmes noms, même ordre).
LEAGUE_INFO = [
    ("pl", "Premier League", "Angleterre"),
    ("liga", "LaLiga", "Espagne"),
    ("sa", "Serie A", "Italie"),
    ("bl", "Bundesliga", "Allemagne"),
    ("l1", "Ligue 1", "France"),
    ("er", "Eredivisie", "Pays-Bas"),
    ("lp", "Liga Portugal", "Portugal"),
    ("sl", "Trendyol Süper Lig", "Turquie"),
    ("jpl", "Jupiler Pro League", "Belgique"),
    ("fl", "Chance Liga", "Tchéquie"),
    ("slg", "Super League Greece", "Grèce"),
    ("en", "Eliteserien", "Norvège"),
    ("ek", "Ekstraklasa", "Pologne"),
    ("sld", "Superliga", "Danemark"),
    ("ba", "Bundesliga", "Autriche"),
    ("cssl", "Super League", "Suisse"),
    ("plis", "Ligat ha'Al", "Israël"),
    ("ps", "Premiership", "Écosse"),
    ("hnl", "HNL", "Croatie"),
    ("az", "Premyer Liqası", "Azerbaïdjan"),
    ("nl", "Niké Liga", "Slovaquie"),
    ("otp", "NB I", "Hongrie"),
    ("plb", "efbet Liga", "Bulgarie"),
    ("ru", "Premier-Liga", "Russie"),
    ("plu", "Premier-Liha", "Ukraine"),
    ("slv", "PrvaLiga", "Slovénie"),
    ("fin", "Veikkausliiga", "Finlande"),
    ("cl", "Protathlima A' Katigorias", "Chypre"),
    ("slr", "Superliga", "Roumanie"),
    ("kaz", "Kazakhstan Premier League", "Kazakhstan"),
    ("kos", "Superliga e Kosovës", "Kosovo"),
    ("ilf", "Betrideildin", "Îles Féroé"),
    ("boh", "Premijer Liga BiH", "Bosnie-Herzégovine"),
    ("arm", "Armenian Premier League", "Arménie"),
    ("bgl", "BGL Ligue", "Luxembourg"),
    ("lux", "Superliga", "Albanie"),
    ("mol", "Super Liga", "Moldavie"),
    ("all", "Allsvenskan", "Suède"),
    ("vl", "Besta deild karla", "Islande"),
    ("bel", "Vysheyshaya Liga", "Bélarus"),
    ("and", "Primera Divisió", "Andorre"),
    ("let", "Virsliga", "Lettonie"),
    ("pdi", "Premier Division", "République d'Irlande"),
    ("mal", "Premier League", "Malte"),
    ("mcd", "Prva Liga", "Macédoine du Nord"),
    ("sls", "SuperLiga", "Serbie"),
    ("mont", "Prva Liga", "Monténégro"),
    ("geo", "Erovnuli Liga", "Géorgie"),
    ("irn", "NIFL Premiership", "Irlande du Nord"),
    ("lun", "A Lyga", "Lituanie"),
    ("cp", "Cymru Premier", "Pays de Galles"),
    ("sama", "Campionato Sammarinese", "Saint-Marin"),
    ("nlg", "National League", "Gibraltar"),
    ("est", "Meistriliiga", "Estonie"),
]
