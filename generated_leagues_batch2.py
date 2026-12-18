# -*- coding: utf-8 -*-
"""
generated_leagues_batch2.py — Lot 2 : 31 championnats restants (barrages,
multi-groupes, etc.) : Espagne, Italie, Allemagne, France, Pays-Bas,
Portugal, Tchéquie, Norvège, Suisse, Écosse, Slovaquie, Bulgarie, Russie,
Ukraine, Slovénie, Finlande, Roumanie, Kosovo, Arménie, Albanie, Suède,
Bélarus, Lettonie, République d'Irlande, Macédoine du Nord, Serbie,
Monténégro, Géorgie, Irlande du Nord, Lituanie, Estonie.

GÉNÉRÉ automatiquement (extraction verbatim) — voir generated_leagues_batch1.py
pour la méthode. Chaque fonction process_league_XX contient le code de
promotion/relégation + mercato + classement + trophée + calcul des promus
EXACTEMENT comme dans le saison.py d'origine (barrage compris, multi-groupes
compris) : rien n'a été réécrit, seulement déplacé dans une fonction.
"""

from competition import *
from table import *
from all_infos import *
from domestic_engine import DivisionCfg, CupCfg, LeagueCfg, _credit_coach

CFG_LIGA = LeagueCfg(
	country="Espagne", prefix="liga",
	divisions=[DivisionCfg("liga", 0, None, "Laliga")],
	cups=[CupCfg("liga_cup", "la Copa Del Rey", ('liga', 'liga2', 'liga3'))],
	has_super_cup=True, super_cup_label='la Supercopa de España',
	trophy_attr="liga", featured_division="liga",
)

CFG_SA = LeagueCfg(
	country="Italie", prefix="sa",
	divisions=[DivisionCfg("sa", 0, None, "Serie A")],
	cups=[CupCfg("sa_cup", "la Coppa Italia", ('sa', 'sa2', 'sa3'))],
	has_super_cup=True, super_cup_label='la Supercoppa Italia',
	trophy_attr="sa", featured_division="sa",
)

CFG_BL = LeagueCfg(
	country="Allemagne", prefix="bl",
	divisions=[DivisionCfg("bl", 0, None, "Bundesliga")],
	cups=[CupCfg("bl_cup", "la DFB-Pokal", ('bl', 'bl2', 'bl3'))],
	has_super_cup=True, super_cup_label='la DFL-Supercup',
	trophy_attr="bl", featured_division="bl",
)

CFG_L1 = LeagueCfg(
	country="France", prefix="l1",
	divisions=[DivisionCfg("l1", 0, None, "Ligue 1")],
	cups=[CupCfg("l1_cup", "la Coupe de France", ('l1', 'l12', 'l13'))],
	has_super_cup=True, super_cup_label='Trophée des Champions',
	trophy_attr="l1", featured_division="l1",
)

CFG_ER = LeagueCfg(
	country="Pays Bas", prefix="er",
	divisions=[DivisionCfg("er", 0, None, "Eredivisie")],
	cups=[CupCfg("er_cup", "KNVB Beker", ('er', 'er2'))],
	has_super_cup=True, super_cup_label='Johan Cruyff Shield',
	trophy_attr="er", featured_division="er",
)

CFG_LP = LeagueCfg(
	country="Portugal", prefix="lp",
	divisions=[DivisionCfg("lp", 0, None, "Liga Portugal")],
	# La Taça de Portugal est ouverte à toutes les divisions professionnelles
	# et semi-professionnelles, Liga 3 comprise (contrairement à la Taça da
	# Liga, réservée aux deux premières divisions dans la réalité comme dans
	# ce moteur).
	cups=[CupCfg("lp_cup", "la Taca de Portugal", ('lp', 'lp2', 'lp3')), CupCfg("lp_lcup", "la Taça da Liga", ('lp', 'lp2'))],
	has_super_cup=True, super_cup_label='la Supertaça Cândido de Oliveira',
	trophy_attr="lp", featured_division="lp",
)

CFG_FL = LeagueCfg(
	country="Tchéquie", prefix="fl",
	divisions=[DivisionCfg("fl", 0, None, "Chance Liga")],
	cups=[CupCfg("fl_cup", "la Coupe de Tchéquie", ('fl', 'fl2'))],
	has_super_cup=True, super_cup_label='la Super Coupe de Tchéquie',
	trophy_attr="fl", featured_division="fl",
)

CFG_EN = LeagueCfg(
	country="Norvège", prefix="en",
	divisions=[DivisionCfg("en", 0, None, "Eliteserien")],
	# v11.10.0 : + 'en3' (2. divisjon)
	cups=[CupCfg("en_cup", "la NM Cup", ('en', 'en2', 'en3'))],
	has_super_cup=True, super_cup_label='la OBOS SuperCup',
	trophy_attr="en", featured_division="en",
)

CFG_CSSL = LeagueCfg(
	country="Suisse", prefix="cssl",
	divisions=[DivisionCfg("cssl", 0, None, "Crédit Suisse Super League")],
	cups=[CupCfg("cssl_cup", "la Coupe de Suisse", ('cssl', 'cssl2', 'cssl3'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="cssl", featured_division="cssl",
)

CFG_PS = LeagueCfg(
	country="Écosse", prefix="ps",
	divisions=[DivisionCfg("ps", 0, None, "Scottish Premiership")],
	cups=[CupCfg("ps_cup", "la Scottish Cup", ('ps', 'ps2')), CupCfg("ps_lcup", "la Betfred Cup", ('ps', 'ps2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="ps", featured_division="ps",
)

CFG_NL = LeagueCfg(
	country="Slovaquie", prefix="nl",
	divisions=[DivisionCfg("nl", 0, None, "Nika Liga")],
	cups=[CupCfg("nl_cup", "la Slovnaft Cup", ('nl', 'nl2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="nl", featured_division="nl",
)

CFG_PLB = LeagueCfg(
	country="Bulgarie", prefix="plb",
	divisions=[DivisionCfg("plb", 0, None, "Parva Liga")],
	cups=[CupCfg("plb_cup", "la Coupe de Bulgarie", ('plb', 'plb2'))],
	has_super_cup=True, super_cup_label='la Super Coupe de Bulgarie',
	trophy_attr="plb", featured_division="plb",
)

CFG_RU = LeagueCfg(
	country="Russie", prefix="ru",
	divisions=[DivisionCfg("ru", 0, None, "Premier-Liga")],
	cups=[CupCfg("ru_cup", "la Coupe de Russie", ('ru', 'ru2')), CupCfg("ru_lcup", "la FNL Cup", ('ru', 'ru2'))],
	has_super_cup=True, super_cup_label='la Super Coupe de Russie',
	trophy_attr="ru", featured_division="ru",
)

CFG_PLU = LeagueCfg(
	country="Ukraine", prefix="plu",
	divisions=[DivisionCfg("plu", 0, None, "Premier-Liha")],
	cups=[CupCfg("plu_lcup", "la Koubok Ukraïny", ('plu', 'plu2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="plu", featured_division="plu",
)

CFG_SLV = LeagueCfg(
	country="Slovénie", prefix="slv",
	divisions=[DivisionCfg("slv", 0, None, "Prva Liga")],
	cups=[CupCfg("slv_cup", "la Pokal Pivovarna Union", ('slv', 'slv2'))],
	has_super_cup=True, super_cup_label='la Super Coupe de Slovénie',
	trophy_attr="slv", featured_division="slv",
)

CFG_FIN = LeagueCfg(
	country="Finlande", prefix="fin",
	divisions=[DivisionCfg("fin", 0, None, "Veikkausliiga")],
	cups=[CupCfg("fin_cup", "la Suomen Cup", ('fin', 'fin2')), CupCfg("fin_lcup", "la Liiga Cup", ('fin',))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="fin", featured_division="fin",
)

CFG_SLR = LeagueCfg(
	country="Roumanie", prefix="slr",
	divisions=[DivisionCfg("slr", 0, None, "Superliga")],
	cups=[CupCfg("slr_cup", "la Cupa României", ('slr', 'slr2'))],
	has_super_cup=True, super_cup_label='la Supercupa României',
	trophy_attr="slr", featured_division="slr",
)

CFG_KOS = LeagueCfg(
	country="Kosovo", prefix="kos",
	divisions=[DivisionCfg("kos", 0, None, "ALBI MALL Superliga")],
	cups=[CupCfg("kos_cup", "la Coupe du Kosovo", ('kos', 'kos2'))],
	has_super_cup=True, super_cup_label='la Supercoupe du Kosovo',
	trophy_attr="kos", featured_division="kos",
)

CFG_ARM = LeagueCfg(
	country="Arménie", prefix="arm",
	divisions=[DivisionCfg("arm", 0, None, "Fastex Premier League")],
	cups=[CupCfg("arm_cup", "la Coupe Arménie", ('arm', 'arm2'))],
	has_super_cup=True, super_cup_label='la Supercoupe Arménie',
	trophy_attr="arm", featured_division="arm",
)

CFG_LUX = LeagueCfg(
	country="Albanie", prefix="lux",
	divisions=[DivisionCfg("lux", 0, None, "Abissnet Superiore")],
	cups=[CupCfg("lux_cup", "la Coupe Albanie", ('lux', 'lux2'))],
	has_super_cup=True, super_cup_label='la Supercoupe Albanie',
	trophy_attr="lux", featured_division="lux",
)

CFG_ALL = LeagueCfg(
	country="Suède", prefix="all",
	divisions=[DivisionCfg("all", 0, None, "Allsvenskan")],
	cups=[CupCfg("all_cup", "la Coupe de Suède", ('all', 'all2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="all", featured_division="all",
)

CFG_BEL = LeagueCfg(
	country="Bélarus", prefix="bel",
	divisions=[DivisionCfg("bel", 0, None, "Vysshaya Liga")],
	cups=[CupCfg("bel_cup", "la Coupe du Bélarus", ('bel', 'bel2'))],
	has_super_cup=True, super_cup_label='la Supercoupe du Bélarus',
	trophy_attr="bel", featured_division="bel",
)

CFG_LET = LeagueCfg(
	country="Lettonie", prefix="let",
	divisions=[DivisionCfg("let", 0, None, "Virsliga")],
	cups=[CupCfg("let_cup", "la Coupe de Lettonie", ('let', 'let2'))],
	has_super_cup=True, super_cup_label='la Supercoupe de Lettonie',
	trophy_attr="let", featured_division="let",
)

CFG_PDI = LeagueCfg(
	country="République d'Irlande", prefix="pdi",
	divisions=[DivisionCfg("pdi", 0, None, "SSE Airtricity League")],
	cups=[CupCfg("pdi_cup", "la FAI Cup", ('pdi', 'pdi2'))],
	has_super_cup=True, super_cup_label='la FAI Super Cup',
	trophy_attr="pdi", featured_division="pdi",
)

CFG_MCD = LeagueCfg(
	country="Macédoine du Nord", prefix="mcd",
	divisions=[DivisionCfg("mcd", 0, None, "1. MFL")],
	cups=[CupCfg("mcd_cup", "la Coupe de Macédoine du Nord", ('mcd', 'mcd2'))],
	has_super_cup=True, super_cup_label='la SuperCoupe de Macédoine du Nord',
	trophy_attr="mcd", featured_division="mcd",
)

CFG_SLS = LeagueCfg(
	country="Serbie", prefix="sls",
	divisions=[DivisionCfg("sls", 0, None, "Mozzart Super Liga")],
	cups=[CupCfg("sls_cup", "la Coupe de Serbie", ('sls', 'sls2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="sls", featured_division="sls",
)

CFG_MONT = LeagueCfg(
	country="Monténégro", prefix="mont",
	divisions=[DivisionCfg("mont", 0, None, "Prva Crnogorska Liga")],
	cups=[CupCfg("mont_cup", "la Coupe du Monténégro", ('mont', 'mont2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="mont", featured_division="mont",
)

CFG_GEO = LeagueCfg(
	country="Géorgie", prefix="geo",
	divisions=[DivisionCfg("geo", 0, None, "Crystalbet Erovnuli Liga")],
	cups=[CupCfg("geo_cup", "la Coupe de Géorgie", ('geo', 'geo2'))],
	has_super_cup=True, super_cup_label='la SuperCoupe de Géorgie',
	trophy_attr="geo", featured_division="geo",
)

CFG_IRN = LeagueCfg(
	country="Irlande du Nord", prefix="irn",
	divisions=[DivisionCfg("irn", 0, None, "NIFL ¨Premiership")],
	cups=[CupCfg("irn_cup", "la Irish Cup", ('irn', 'irn2'))],
	has_super_cup=True, super_cup_label='Charity Shield',
	trophy_attr="irn", featured_division="irn",
)

CFG_LUN = LeagueCfg(
	country="Lituanie", prefix="lun",
	divisions=[DivisionCfg("lun", 0, None, "A Lyga")],
	cups=[CupCfg("lun_cup", "la Coupe de Lituanie", ('lun', 'lun2'))],
	has_super_cup=True, super_cup_label='la SuperCoupe de Lituanie',
	trophy_attr="lun", featured_division="lun",
)

CFG_EST = LeagueCfg(
	country="Estonie", prefix="est",
	divisions=[DivisionCfg("est", 0, None, "Meistriliiga")],
	cups=[CupCfg("est_cup", "la Estonia Cup", ('est', 'est2'))],
	has_super_cup=True, super_cup_label='la Estonia SuperCup',
	trophy_attr="est", featured_division="est",
)

def process_league_liga(club_liga, club_liga2, club_liga3, promu_liga, promu_liga2, winners, plist, clist, datea, dateb):
	for i in range(len(club_liga2)):
		if club_liga2[i].nom == promu_liga[2].nom:
			club_liga2[i] = Club(club_liga[17].get_nom(), club_liga[17].get_atq(), club_liga[17].get_def())
			club_liga2[i].historique = list(getattr(club_liga[17], "historique", None) or [])
			club_liga2[i].relegation()
	club_liga2[0] = Club(club_liga[18].get_nom(), club_liga[18].get_atq(), club_liga[18].get_def())
	club_liga2[0].historique = list(getattr(club_liga[18], "historique", None) or [])
	club_liga2[0].relegation()
	club_liga2[1] = Club(club_liga[19].get_nom(), club_liga[19].get_atq(), club_liga[19].get_def())
	club_liga2[1].historique = list(getattr(club_liga[19], "historique", None) or [])
	club_liga2[1].relegation()
	club_liga[17] = Club(promu_liga[2].get_nom(), promu_liga[2].get_atq(), promu_liga[2].get_def())
	club_liga[17].historique = list(getattr(promu_liga[2], "historique", None) or [])
	club_liga[17].promotion()
	club_liga[18] = Club(promu_liga[1].get_nom(), promu_liga[1].get_atq(), promu_liga[1].get_def())
	club_liga[18].historique = list(getattr(promu_liga[1], "historique", None) or [])
	club_liga[18].promotion()
	club_liga[19] = Club(promu_liga[0].get_nom(), promu_liga[0].get_atq(), promu_liga[0].get_def())
	club_liga[19].historique = list(getattr(promu_liga[0], "historique", None) or [])
	club_liga[19].promotion()
	for i in range(len(club_liga3)):
		if club_liga3[i].nom == promu_liga2[2].nom:
			club_liga3[i] = Club(club_liga2[19].get_nom(), club_liga2[19].get_atq(), club_liga2[19].get_def())
			club_liga3[i].historique = list(getattr(club_liga2[19], "historique", None) or [])
			club_liga3[i].relegation()
		if club_liga3[i].nom == promu_liga2[3].nom:
			club_liga3[i] = Club(club_liga2[18].get_nom(), club_liga2[18].get_atq(), club_liga2[18].get_def())
			club_liga3[i].historique = list(getattr(club_liga2[18], "historique", None) or [])
			club_liga3[i].relegation()
	club_liga3[0] = Club(club_liga2[21].get_nom(), club_liga2[21].get_atq(), club_liga2[21].get_def())
	club_liga3[0].historique = list(getattr(club_liga2[21], "historique", None) or [])
	club_liga3[0].relegation()
	club_liga3[1] = Club(club_liga2[20].get_nom(), club_liga2[20].get_atq(), club_liga2[20].get_def())
	club_liga3[1].historique = list(getattr(club_liga2[20], "historique", None) or [])
	club_liga3[1].relegation()
	club_liga2[18] = Club(promu_liga2[3].get_nom(), promu_liga2[3].get_atq(), promu_liga2[3].get_def())
	club_liga2[18].historique = list(getattr(promu_liga2[3], "historique", None) or [])
	club_liga2[18].promotion()
	club_liga2[19] = Club(promu_liga2[2].get_nom(), promu_liga2[2].get_atq(), promu_liga2[2].get_def())
	club_liga2[19].historique = list(getattr(promu_liga2[2], "historique", None) or [])
	club_liga2[19].promotion()
	club_liga2[20] = Club(promu_liga2[1].get_nom(), promu_liga2[1].get_atq(), promu_liga2[1].get_def())
	club_liga2[20].historique = list(getattr(promu_liga2[1], "historique", None) or [])
	club_liga2[20].promotion()
	club_liga2[21] = Club(promu_liga2[0].get_nom(), promu_liga2[0].get_atq(), promu_liga2[0].get_def())
	club_liga2[21].historique = list(getattr(promu_liga2[0], "historique", None) or [])
	club_liga2[21].promotion()
	new_club_liga = []
	for i in range(20):
		club = Club(club_liga[i].get_nom(), club_liga[i].get_atq(), club_liga[i].get_def())
		club.historique = list(getattr(club_liga[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_liga.append(club)
	new_club_liga2 = []
	for i in range(22):
		club = Club(club_liga2[i].get_nom(), club_liga2[i].get_atq(), club_liga2[i].get_def())
		club.historique = list(getattr(club_liga2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_liga2.append(club)
	new_club_liga3 = []
	for i in range(40):
		club = Club(club_liga3[i].get_nom(), club_liga3[i].get_atq(), club_liga3[i].get_def())
		club.historique = list(getattr(club_liga3[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_liga3.append(club)
	print("↓↓↓")
	club_liga = table_league(classic_league(new_club_liga))
	print(f"Vainqueur Laliga {datea}/{dateb} : {club_liga[0].nom} avec {club_liga[0].point}")
	for table_liga in range(len(club_liga)-1):
			print(f"{table_liga+2} - {club_liga[table_liga+1].nom} ({club_liga[table_liga+1].atq}, {club_liga[table_liga+1].defense}) avec {club_liga[table_liga+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_liga[0].nom:
			winners[i].champ += 1
			winners[i].liga += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_liga[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_liga[0].nom:
				winners[i].champ += 1
				winners[i].liga += 1
	for l in range(len(plist)):
		if plist[l].club == club_liga[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_liga[0].nom, "champ", label="Laliga", major=True)
	club_liga2 = table_league(classic_league(new_club_liga2))
	print(f"Vainqueur Laliga Hypermotion {datea}/{dateb} : {club_liga2[0].nom} avec {club_liga2[0].point}")
	for table_liga2 in range(len(club_liga2)-1):
			print(f"{table_liga2+2} - {club_liga2[table_liga2+1].nom} ({club_liga2[table_liga2+1].atq}, {club_liga2[table_liga2+1].defense}) avec {club_liga2[table_liga2+1].point}")
	print("↓↓↓")
	club_liga3 = multi_group_classic_league(new_club_liga3, 2)
	print(f"Vainqueur Primera RFEF {datea}/{dateb} : {club_liga3[0].nom} avec {club_liga3[0].point}")
	for table_liga3 in range(len(club_liga3)-1):
			print(f"{table_liga3+2} - {club_liga3[table_liga3+1].nom} ({club_liga3[table_liga3+1].atq}, {club_liga3[table_liga3+1].defense}) avec {club_liga3[table_liga3+1].point}")
	print("↓↓↓")
	promu1 = club_liga2[0]
	promu2 = club_liga2[1]
	promu3 = last_match(last_match(club_liga2[2],club_liga2[4]),last_match(club_liga2[3],club_liga2[5]))
	promu_liga = (promu1, promu2, promu3)
	relegated_text_fin = f"Relégués Laliga {datea}/{dateb} : {club_liga[19].nom} - {club_liga[18].nom} - {club_liga[17].nom}"
	promotion_text_fin = f"Promu Laliga Hypermotion {datea}/{dateb} : {promu_liga[0].nom} - {promu_liga[1].nom} - {promu_liga[2].nom}"
	print(relegated_text_fin)
	print(promotion_text_fin)
	promu1 = club_liga3[0]
	promu2 = club_liga3[1]
	promu3 = last_match(last_match(club_liga3[2],club_liga3[4]),last_match(club_liga3[3],club_liga3[5]))
	promu4 = last_match(last_match(club_liga3[6],club_liga3[8]),last_match(club_liga3[7],club_liga3[9]))
	promu_liga2 = (promu1, promu2, promu3, promu4)
	relegated_text_fin = f"Relégués Laliga Hypermotion {datea}/{dateb} : {club_liga2[21].nom} - {club_liga2[20].nom} - {club_liga2[19].nom} - {club_liga2[18].nom}"
	promotion_text_fin = f"Promu Primera RFEF {datea}/{dateb} : {promu_liga2[0].nom} - {promu_liga2[1].nom} - {promu_liga2[2].nom} - {promu_liga2[3].nom}"
	print(relegated_text_fin)
	print(promotion_text_fin)
	return club_liga, club_liga2, club_liga3, promu_liga, promu_liga2, winners, plist

def process_league_sa(club_sa, club_sa2, club_sa3, promu_sa, promu_sa2, winners, plist, clist, datea, dateb):
	for i in range(len(club_sa2)):
		if club_sa2[i].nom == promu_sa[2].nom:
			club_sa2[i] = Club(club_sa[17].get_nom(), club_sa[17].get_atq(), club_sa[17].get_def())
			club_sa2[i].historique = list(getattr(club_sa[17], "historique", None) or [])
			club_sa2[i].relegation()
	club_sa2[0] = Club(club_sa[18].get_nom(), club_sa[18].get_atq(), club_sa[18].get_def())
	club_sa2[0].historique = list(getattr(club_sa[18], "historique", None) or [])
	club_sa2[0].relegation()
	club_sa2[1] = Club(club_sa[19].get_nom(), club_sa[19].get_atq(), club_sa[19].get_def())
	club_sa2[1].historique = list(getattr(club_sa[19], "historique", None) or [])
	club_sa2[1].relegation()
	club_sa[17] = Club(promu_sa[2].get_nom(), promu_sa[2].get_atq(), promu_sa[2].get_def())
	club_sa[17].historique = list(getattr(promu_sa[2], "historique", None) or [])
	club_sa[17].promotion()
	club_sa[18] = Club(promu_sa[1].get_nom(), promu_sa[1].get_atq(), promu_sa[1].get_def())
	club_sa[18].historique = list(getattr(promu_sa[1], "historique", None) or [])
	club_sa[18].promotion()
	club_sa[19] = Club(promu_sa[0].get_nom(), promu_sa[0].get_atq(), promu_sa[0].get_def())
	club_sa[19].historique = list(getattr(promu_sa[0], "historique", None) or [])
	club_sa[19].promotion()
	for i in range(len(club_sa3)):
		if club_sa3[i].nom == promu_sa2[3].nom:
			club_sa3[i] = Club(club_sa2[16].get_nom(), club_sa2[16].get_atq(), club_sa2[16].get_def())
			club_sa3[i].historique = list(getattr(club_sa2[16], "historique", None) or [])
			club_sa3[i].relegation()
	club_sa3[0] = Club(club_sa2[17].get_nom(), club_sa2[17].get_atq(), club_sa2[17].get_def())
	club_sa3[0].historique = list(getattr(club_sa2[17], "historique", None) or [])
	club_sa3[0].relegation()
	club_sa3[1] = Club(club_sa2[18].get_nom(), club_sa2[18].get_atq(), club_sa2[18].get_def())
	club_sa3[1].historique = list(getattr(club_sa2[18], "historique", None) or [])
	club_sa3[1].relegation()
	club_sa3[2] = Club(club_sa2[19].get_nom(), club_sa2[19].get_atq(), club_sa2[19].get_def())
	club_sa3[2].historique = list(getattr(club_sa2[19], "historique", None) or [])
	club_sa3[2].relegation()
	club_sa2[16] = Club(promu_sa2[3].get_nom(), promu_sa2[3].get_atq(), promu_sa2[3].get_def())
	club_sa2[16].historique = list(getattr(promu_sa2[3], "historique", None) or [])
	club_sa2[16].promotion()
	club_sa2[17] = Club(promu_sa2[2].get_nom(), promu_sa2[2].get_atq(), promu_sa2[2].get_def())
	club_sa2[17].historique = list(getattr(promu_sa2[2], "historique", None) or [])
	club_sa2[17].promotion()
	club_sa2[18] = Club(promu_sa2[1].get_nom(), promu_sa2[1].get_atq(), promu_sa2[1].get_def())
	club_sa2[18].historique = list(getattr(promu_sa2[1], "historique", None) or [])
	club_sa2[18].promotion()
	club_sa2[19] = Club(promu_sa2[0].get_nom(), promu_sa2[0].get_atq(), promu_sa2[0].get_def())
	club_sa2[19].historique = list(getattr(promu_sa2[0], "historique", None) or [])
	club_sa2[19].promotion()
	new_club_sa = []
	for i in range(20):
		club = Club(club_sa[i].get_nom(), club_sa[i].get_atq(), club_sa[i].get_def())
		club.historique = list(getattr(club_sa[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_sa.append(club)
	new_club_sa2 = []
	for i in range(20):
		club = Club(club_sa2[i].get_nom(), club_sa2[i].get_atq(), club_sa2[i].get_def())
		club.historique = list(getattr(club_sa2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_sa2.append(club)
	new_club_sa3 = []
	for i in range(60):
		club = Club(club_sa3[i].get_nom(), club_sa3[i].get_atq(), club_sa3[i].get_def())
		club.historique = list(getattr(club_sa3[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_sa3.append(club)
	print("↓↓↓")
	club_sa = table_league(classic_league(new_club_sa))
	print(f"Vainqueur Serie A {datea}/{dateb} : {club_sa[0].nom} avec {club_sa[0].point}")
	for table_sa in range(len(club_sa)-1):
			print(f"{table_sa+2} - {club_sa[table_sa+1].nom} ({club_sa[table_sa+1].atq}, {club_sa[table_sa+1].defense}) avec {club_sa[table_sa+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_sa[0].nom:
			winners[i].champ += 1
			winners[i].sa += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_sa[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_sa[0].nom:
				winners[i].champ += 1
				winners[i].sa += 1
	for l in range(len(plist)):
		if plist[l].club == club_sa[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_sa[0].nom, "champ", label="Serie A", major=True)
	club_sa2 = table_league(classic_league(new_club_sa2))
	print(f"Vainqueur Serie B {datea}/{dateb} : {club_sa2[0].nom} avec {club_sa2[0].point}")
	for table_sa2 in range(len(club_sa2)-1):
			print(f"{table_sa2+2} - {club_sa2[table_sa2+1].nom} ({club_sa2[table_sa2+1].atq}, {club_sa2[table_sa2+1].defense}) avec {club_sa2[table_sa2+1].point}")
	print("↓↓↓")
	club_sa3 = multi_group_classic_league(new_club_sa3, 3)
	print(f"Vainqueur Serie C {datea}/{dateb} : {club_sa3[0].nom} avec {club_sa3[0].point}")
	for table_sa3 in range(len(club_sa3)-1):
			print(f"{table_sa3+2} - {club_sa3[table_sa3+1].nom} ({club_sa3[table_sa3+1].atq}, {club_sa3[table_sa3+1].defense}) avec {club_sa3[table_sa3+1].point}")
	print("↓↓↓")
	promu1 = club_sa2[0]
	promu2 = club_sa2[1]
	promu3 = last_match(last_match(club_sa2[2],last_match(club_sa2[4],club_sa2[6])),last_match(club_sa2[3],last_match(club_sa2[5],club_sa2[7])))
	promu_sa = (promu1, promu2, promu3)
	print(f"Relégués Serie A {datea}/{dateb} : {club_sa[17].nom} - {club_sa[18].nom} - {club_sa[19].nom}")
	print(f"Promu Serie B {datea}/{dateb} : {promu_sa[0].nom} - {promu_sa[1].nom} - {promu_sa[2].nom}")
	promu1 = club_sa3[0]
	promu2 = club_sa3[1]
	promu3 = club_sa3[2]
	promu4 = last_match(last_match(last_match(club_sa3[3],last_match(club_sa3[8],last_match(last_match(club_sa3[33],club_sa3[32]),last_match(club_sa3[31],club_sa3[30])))),last_match(club_sa3[4],last_match(last_match(club_sa3[9],last_match(club_sa3[29],club_sa3[28])),last_match(club_sa3[10],last_match(club_sa3[27],club_sa3[26]))))),last_match(last_match(club_sa3[5],last_match(last_match(club_sa3[11],last_match(club_sa3[25],club_sa3[24])),last_match(last_match(club_sa3[23],club_sa3[22]),last_match(club_sa3[21],club_sa3[20])))),last_match(last_match(club_sa3[6],last_match(last_match(club_sa3[19],club_sa3[18]),last_match(club_sa3[17],club_sa3[16]))),last_match(club_sa3[7],last_match(last_match(club_sa3[15],club_sa3[14]),last_match(club_sa3[13],club_sa3[12]))))))
	promu_sa2 = (promu1, promu2, promu3, promu4)
	print(f"Relégués Serie B {datea}/{dateb} : {club_sa3[16].nom} - {club_sa3[17].nom} - {club_sa3[18].nom} - {club_sa3[19].nom}")
	print(f"Promu Serie C {datea}/{dateb} : {promu_sa2[0].nom} - {promu_sa2[1].nom} - {promu_sa2[2].nom} - {promu_sa2[3].nom}")
	return club_sa, club_sa2, club_sa3, promu_sa, promu_sa2, winners, plist

def process_league_bl(club_bl, club_bl2, club_bl3, promu_bl, promu_bl2, winners, plist, clist, datea, dateb):
	if promu_bl[2].nom != club_bl[15].nom:
		for i in range(len(club_bl2)):
			if club_bl2[i].nom == promu_bl[2].nom:
				club_bl2[i] = Club(club_bl[15].get_nom(), club_bl[15].get_atq(), club_bl[15].get_def())
				club_bl2[i].historique = list(getattr(club_bl[15], "historique", None) or [])
				club_bl2[i].relegation()
		club_bl[15] = Club(promu_bl[2].get_nom(), promu_bl[2].get_atq(), promu_bl[2].get_def())
		club_bl[15].historique = list(getattr(promu_bl[2], "historique", None) or [])
		club_bl[15].promotion()
	club_bl2[0] = Club(club_bl[16].get_nom(), club_bl[16].get_atq(), club_bl[16].get_def())
	club_bl2[0].historique = list(getattr(club_bl[16], "historique", None) or [])
	club_bl2[0].relegation()
	club_bl2[1] = Club(club_bl[17].get_nom(), club_bl[17].get_atq(), club_bl[17].get_def())
	club_bl2[1].historique = list(getattr(club_bl[17], "historique", None) or [])
	club_bl2[1].relegation()
	club_bl[16] = Club(promu_bl[1].get_nom(), promu_bl[1].get_atq(), promu_bl[1].get_def())
	club_bl[16].historique = list(getattr(promu_bl[1], "historique", None) or [])
	club_bl[16].promotion()
	club_bl[17] = Club(promu_bl[0].get_nom(), promu_bl[0].get_atq(), promu_bl[0].get_def())
	club_bl[17].historique = list(getattr(promu_bl[0], "historique", None) or [])
	club_bl[17].promotion()
	if promu_bl2[2].nom != club_bl2[15].nom:
		for i in range(len(club_bl3)):
			if club_bl3[i].nom == promu_bl2[2].nom:
				club_bl3[i] = Club(club_bl2[15].get_nom(), club_bl2[15].get_atq(), club_bl2[15].get_def())
				club_bl3[i].historique = list(getattr(club_bl2[15], "historique", None) or [])
				club_bl3[i].relegation()
		club_bl2[15] = Club(promu_bl2[2].get_nom(), promu_bl2[2].get_atq(), promu_bl2[2].get_def())
		club_bl2[15].historique = list(getattr(promu_bl2[2], "historique", None) or [])
		club_bl2[15].promotion()
	club_bl3[0] = Club(club_bl2[16].get_nom(), club_bl2[16].get_atq(), club_bl2[16].get_def())
	club_bl3[0].historique = list(getattr(club_bl2[16], "historique", None) or [])
	club_bl3[0].relegation()
	club_bl3[1] = Club(club_bl2[17].get_nom(), club_bl2[17].get_atq(), club_bl2[17].get_def())
	club_bl3[1].historique = list(getattr(club_bl2[17], "historique", None) or [])
	club_bl3[1].relegation()
	club_bl2[16] = Club(promu_bl2[1].get_nom(), promu_bl2[1].get_atq(), promu_bl2[1].get_def())
	club_bl2[16].historique = list(getattr(promu_bl2[1], "historique", None) or [])
	club_bl2[16].promotion()
	club_bl2[17] = Club(promu_bl2[0].get_nom(), promu_bl2[0].get_atq(), promu_bl2[0].get_def())
	club_bl2[17].historique = list(getattr(promu_bl2[0], "historique", None) or [])
	club_bl2[17].promotion()
	new_club_bl = []
	for i in range(18):
		club = Club(club_bl[i].get_nom(), club_bl[i].get_atq(), club_bl[i].get_def())
		club.historique = list(getattr(club_bl[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_bl.append(club)
	new_club_bl2 = []
	for i in range(18):
		club = Club(club_bl2[i].get_nom(), club_bl2[i].get_atq(), club_bl2[i].get_def())
		club.historique = list(getattr(club_bl2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_bl2.append(club)
	new_club_bl3 = []
	for i in range(20):
		club = Club(club_bl3[i].get_nom(), club_bl3[i].get_atq(), club_bl3[i].get_def())
		club.historique = list(getattr(club_bl3[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_bl3.append(club)
	print("↓↓↓")
	club_bl = table_league(classic_league(new_club_bl))
	print(f"Vainqueur Bundesliga {datea}/{dateb} : {club_bl[0].nom} avec {club_bl[0].point}")
	for table_bl in range(len(club_bl)-1):
			print(f"{table_bl+2} - {club_bl[table_bl+1].nom} ({club_bl[table_bl+1].atq}, {club_bl[table_bl+1].defense}) avec {club_bl[table_bl+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_bl[0].nom:
			winners[i].champ += 1
			winners[i].bl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_bl[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_bl[0].nom:
				winners[i].champ += 1
				winners[i].bl += 1
	for l in range(len(plist)):
		if plist[l].club == club_bl[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_bl[0].nom, "champ", label="Bundesliga", major=True)
	club_bl2 = table_league(classic_league(new_club_bl2))
	print(f"Vainqueur 2.Bundesliga {datea}/{dateb} : {club_bl2[0].nom} avec {club_bl2[0].point}")
	for table_bl2 in range(len(club_bl2)-1):
			print(f"{table_bl2+2} - {club_bl2[table_bl2+1].nom} ({club_bl2[table_bl2+1].atq}, {club_bl2[table_bl2+1].defense}) avec {club_bl2[table_bl2+1].point}")
	print("↓↓↓")
	club_bl3 = table_league(classic_league(new_club_bl3))
	print(f"Vainqueur 3.Liga {datea}/{dateb} : {club_bl3[0].nom} avec {club_bl3[0].point}")
	for table_bl3 in range(len(club_bl3)-1):
			print(f"{table_bl3+2} - {club_bl3[table_bl3+1].nom} ({club_bl3[table_bl3+1].atq}, {club_bl3[table_bl3+1].defense}) avec {club_bl3[table_bl3+1].point}")
	print("↓↓↓")
	promu1 = club_bl2[0]
	promu2 = club_bl2[1]
	promu3 = last_match(club_bl2[2], club_bl[15])
	promu_bl = (promu1, promu2, promu3)
	if promu_bl[2].nom != club_bl[15].nom:
		print(f"Relégués Bundesliga {datea}/{dateb} : {club_bl[15].nom} - {club_bl[16].nom} - {club_bl[17].nom}")
		print(f"Promu 2.Bundesliga {datea}/{dateb} : {promu_bl[0].nom} - {promu_bl[1].nom} - {promu_bl[2].nom}")
	else:
		print(f"Relégués Bundesliga {datea}/{dateb} : {club_bl[16].nom} - {club_bl[17].nom}")
		print(f"Promu 2.Bundesliga {datea}/{dateb} : {promu_bl[0].nom} - {promu_bl[1].nom}")
	promu1 = club_bl3[0]
	promu2 = club_bl3[1]
	promu3 = last_match(club_bl3[2], club_bl2[15])
	promu_bl2 = (promu1, promu2, promu3)
	if promu_bl2[2].nom != club_bl2[15].nom:
		print(f"Relégués 2.Bundesliga {datea}/{dateb} : {club_bl2[15].nom} - {club_bl2[16].nom} - {club_bl2[17].nom}")
		print(f"Promu 3.Liga {datea}/{dateb} : {promu_bl2[0].nom} - {promu_bl2[1].nom} - {promu_bl2[2].nom}")
	else:
		print(f"Relégués 2.Bundesliga {datea}/{dateb} : {club_bl2[16].nom} - {club_bl2[17].nom}")
		print(f"Promu 3.Liga {datea}/{dateb} : {promu_bl2[0].nom} - {promu_bl2[1].nom}")
	return club_bl, club_bl2, club_bl3, promu_bl, promu_bl2, winners, plist

def process_league_l1(club_l1, club_l12, club_l13, promu_l1, promu_l12, winners, plist, clist, datea, dateb):
	if promu_l1[2].nom != club_l1[15].nom:
		for i in range(len(club_l12)):
			if club_l12[i].nom == promu_l1[2].nom:
				club_l12[i] = Club(club_l1[15].get_nom(), club_l1[15].get_atq(), club_l1[15].get_def())
				club_l12[i].historique = list(getattr(club_l1[15], "historique", None) or [])
				club_l12[i].relegation()
		club_l1[15] = Club(promu_l1[2].get_nom(), promu_l1[2].get_atq(), promu_l1[2].get_def())
		club_l1[15].historique = list(getattr(promu_l1[2], "historique", None) or [])
		club_l1[15].promotion()
	club_l12[0] = Club(club_l1[16].get_nom(), club_l1[16].get_atq(), club_l1[16].get_def())
	club_l12[0].historique = list(getattr(club_l1[16], "historique", None) or [])
	club_l12[0].relegation()
	club_l12[1] = Club(club_l1[17].get_nom(), club_l1[17].get_atq(), club_l1[17].get_def())
	club_l12[1].historique = list(getattr(club_l1[17], "historique", None) or [])
	club_l12[1].relegation()
	club_l1[16] = Club(promu_l1[1].get_nom(), promu_l1[1].get_atq(), promu_l1[1].get_def())
	club_l1[16].historique = list(getattr(promu_l1[1], "historique", None) or [])
	club_l1[16].promotion()
	club_l1[17] = Club(promu_l1[0].get_nom(), promu_l1[0].get_atq(), promu_l1[0].get_def())
	club_l1[17].historique = list(getattr(promu_l1[0], "historique", None) or [])
	club_l1[17].promotion()
	if promu_l12[2].nom != club_l12[15].nom:
		club_l13[2] = Club(club_l12[15].get_nom(), club_l12[15].get_atq(), club_l12[15].get_def())
		club_l13[2].historique = list(getattr(club_l12[15], "historique", None) or [])
		club_l13[2].relegation()
		club_l12[15] = Club(promu_l12[2].get_nom(), promu_l12[2].get_atq(), promu_l12[2].get_def())
		club_l12[15].historique = list(getattr(promu_l12[2], "historique", None) or [])
		club_l12[15].promotion()
	club_l13[0] = Club(club_l12[16].get_nom(), club_l12[16].get_atq(), club_l12[16].get_def())
	club_l13[0].historique = list(getattr(club_l12[16], "historique", None) or [])
	club_l13[0].relegation()
	club_l13[1] = Club(club_l12[17].get_nom(), club_l12[17].get_atq(), club_l12[17].get_def())
	club_l13[1].historique = list(getattr(club_l12[17], "historique", None) or [])
	club_l13[1].relegation()
	club_l12[16] = Club(promu_l12[1].get_nom(), promu_l12[1].get_atq(), promu_l12[1].get_def())
	club_l12[16].historique = list(getattr(promu_l12[1], "historique", None) or [])
	club_l12[16].promotion()
	club_l12[17] = Club(promu_l12[0].get_nom(), promu_l12[0].get_atq(), promu_l12[0].get_def())
	club_l12[17].historique = list(getattr(promu_l12[0], "historique", None) or [])
	club_l12[17].promotion()
	new_club_l1 = []
	for i in range(18):
		club = Club(club_l1[i].get_nom(), club_l1[i].get_atq(), club_l1[i].get_def())
		club.historique = list(getattr(club_l1[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_l1.append(club)
	new_club_l12 = []
	for i in range(18):
		club = Club(club_l12[i].get_nom(), club_l12[i].get_atq(), club_l12[i].get_def())
		club.historique = list(getattr(club_l12[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_l12.append(club)
	new_club_l13 = []
	for i in range(17):
		club = Club(club_l13[i].get_nom(), club_l13[i].get_atq(), club_l13[i].get_def())
		club.historique = list(getattr(club_l13[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_l13.append(club)
	print("↓↓↓")
	club_l1 = table_league(classic_league(new_club_l1))
	print(f"Vainqueur Ligue 1 {datea}/{dateb} : {club_l1[0].nom} avec {club_l1[0].point}")
	for table_l1 in range(len(club_l1)-1):
			print(f"{table_l1+2} - {club_l1[table_l1+1].nom} ({club_l1[table_l1+1].atq}, {club_l1[table_l1+1].defense}) avec {club_l1[table_l1+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_l1[0].nom:
			winners[i].champ += 1
			winners[i].l1 += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_l1[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_l1[0].nom:
				winners[i].champ += 1
				winners[i].l1 += 1
	for l in range(len(plist)):
		if plist[l].club == club_l1[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_l1[0].nom, "champ", label="Ligue 1", major=True)
	club_l12 = table_league(classic_league(new_club_l12))
	print(f"Vainqueur Ligue 2 {datea}/{dateb} : {club_l12[0].nom} avec {club_l12[0].point}")
	for table_l12 in range(len(club_l12)-1):
			print(f"{table_l12+2} - {club_l12[table_l12+1].nom} ({club_l12[table_l12+1].atq}, {club_l12[table_l12+1].defense}) avec {club_l12[table_l12+1].point}")
	print("↓↓↓")
	club_l13 = table_league(classic_league(new_club_l13))
	print(f"Vainqueur National {datea}/{dateb} : {club_l13[0].nom} avec {club_l13[0].point}")
	for table_l13 in range(len(club_l13)-1):
			print(f"{table_l13+2} - {club_l13[table_l13+1].nom} ({club_l13[table_l13+1].atq}, {club_l13[table_l13+1].defense}) avec {club_l13[table_l13+1].point}")
	print("↓↓↓")
	promu1 = club_l12[0]
	promu2 = club_l12[1]
	promu3 = last_match(last_match(club_l12[3], club_l12[4]),club_l12[2])
	promu3 = last_match(promu3, club_l1[15])
	promu_l1 = (promu1, promu2, promu3)
	if promu_l1[2].nom != club_l1[15].nom:
		print(f"Relégués Ligue 1 {datea}/{dateb} : {club_l1[15].nom} - {club_l1[16].nom} - {club_l1[17].nom}")
		print(f"Promu Ligue 2 {datea}/{dateb} : {promu_l1[0].nom} - {promu_l1[1].nom} - {promu_l1[2].nom}")
	else:
		print(f"Relégués Ligue 1 {datea}/{dateb} : {club_l1[16].nom} - {club_l1[17].nom}")
		print(f"Promu Ligue 2 {datea}/{dateb} : {promu_l1[0].nom} - {promu_l1[1].nom}")
	promu1 = club_l13[0]
	promu2 = club_l13[1]
	promu3 = last_match(club_l13[2], club_l12[15])
	promu_l12 = (promu1, promu2, promu3)
	if promu_l12[2].nom != club_l12[15].nom:
		print(f"Relégués Ligue 1 {datea}/{dateb} : {club_l12[15].nom} - {club_l12[16].nom} - {club_l12[17].nom}")
		print(f"Promu Ligue 2 {datea}/{dateb} : {promu_l12[0].nom} - {promu_l12[1].nom} - {promu_l12[2].nom}")
	else:
		print(f"Relégués Ligue 2 {datea}/{dateb} : {club_l12[16].nom} - {club_l12[17].nom}")
		print(f"Promu National {datea}/{dateb} : {promu_l12[0].nom} - {promu_l12[1].nom}")
	return club_l1, club_l12, club_l13, promu_l1, promu_l12, winners, plist

def process_league_er(club_er, club_er2, promu_er, winners, plist, clist, datea, dateb):
	if promu_er[2].nom != club_er[15].nom:
		for i in range(len(club_er2)):
			if club_er2[i].nom == promu_er[2].nom:
				club_er2[i] = Club(club_er[15].get_nom(), club_er[15].get_atq(), club_er[15].get_def())
				club_er2[i].historique = list(getattr(club_er[15], "historique", None) or [])
				club_er2[i].relegation()
		club_er[15] = Club(promu_er[2].get_nom(), promu_er[2].get_atq(), promu_er[2].get_def())
		club_er[15].historique = list(getattr(promu_er[2], "historique", None) or [])
		club_er[15].promotion()
	club_er2[0] = Club(club_er[16].get_nom(), club_er[16].get_atq(), club_er[16].get_def())
	club_er2[0].historique = list(getattr(club_er[16], "historique", None) or [])
	club_er2[0].relegation()
	club_er2[1] = Club(club_er[17].get_nom(), club_er[17].get_atq(), club_er[17].get_def())
	club_er2[1].historique = list(getattr(club_er[17], "historique", None) or [])
	club_er2[1].relegation()
	club_er[16] = Club(promu_er[1].get_nom(), promu_er[1].get_atq(), promu_er[1].get_def())
	club_er[16].historique = list(getattr(promu_er[1], "historique", None) or [])
	club_er[16].promotion()
	club_er[17] = Club(promu_er[0].get_nom(), promu_er[0].get_atq(), promu_er[0].get_def())
	club_er[17].historique = list(getattr(promu_er[0], "historique", None) or [])
	club_er[17].promotion()
	new_club_er = []
	for i in range(18):
		club = Club(club_er[i].get_nom(), club_er[i].get_atq(), club_er[i].get_def())
		club.historique = list(getattr(club_er[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_er.append(club)
	new_club_er2 = []
	for i in range(20):
		club = Club(club_er2[i].get_nom(), club_er2[i].get_atq(), club_er2[i].get_def())
		club.historique = list(getattr(club_er2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_er2.append(club)
	print("↓↓↓")
	club_er = table_league(classic_league(new_club_er))
	print(f"Vainqueur Eredivisie {datea}/{dateb} : {club_er[0].nom} avec {club_er[0].point}")
	for table_er in range(len(club_er)-1):
			print(f"{table_er+2} - {club_er[table_er+1].nom} ({club_er[table_er+1].atq}, {club_er[table_er+1].defense}) avec {club_er[table_er+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_er[0].nom:
			winners[i].champ += 1
			winners[i].er += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_er[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_er[0].nom:
				winners[i].champ += 1
				winners[i].er += 1
	for l in range(len(plist)):
		if plist[l].club == club_er[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_er[0].nom, "champ", label="Eredivisie", major=False)
	club_er2 = table_league(classic_league(new_club_er2))
	print(f"Vainqueur Eerste Divisie {datea}/{dateb} : {club_er2[0].nom} avec {club_er2[0].point}")
	for table_er2 in range(len(club_er2)-1):
			print(f"{table_er2+2} - {club_er2[table_er2+1].nom} ({club_er2[table_er2+1].atq}, {club_er2[table_er2+1].defense}) avec {club_er2[table_er2+1].point}")
	print("↓↓↓")
	promu1 = club_er2[0]
	promu2 = club_er2[1]
	promu3 = last_match(
		last_match(
			club_er[15],
			last_match(club_er2[2],club_er2[5])),
		last_match(
			last_match(club_er2[3],club_er2[6]),
			last_match(club_er2[4],club_er2[7])))
	promu_er = (promu1, promu2, promu3)
	if promu_er[2].nom != club_er[15].nom:
		print(f"Relégués Eredivisie {datea}/{dateb} : {club_er[15].nom} - {club_er[16].nom} - {club_er[17].nom}")
		print(f"Promu Eerste Divisie {datea}/{dateb} : {promu_er[0].nom} - {promu_er[1].nom} - {promu_er[2].nom}")
	else:
		print(f"Relégués Eredivisie {datea}/{dateb} : {club_er[16].nom} - {club_er[17].nom}")
		print(f"Promu Eerste Divisie {datea}/{dateb} : {promu_er[0].nom} - {promu_er[1].nom}")
	return club_er, club_er2, promu_er, winners, plist

def process_league_lp(club_lp, club_lp2, club_lp3, promu_lp, promu_lp2, winners, plist, clist, datea, dateb):
	if promu_lp[2].nom != club_lp[15].nom:
		for i in range(len(club_lp2)):
			if club_lp2[i].nom == promu_lp[2].nom:
				club_lp2[i] = Club(club_lp[15].get_nom(), club_lp[15].get_atq(), club_lp[15].get_def())
				club_lp2[i].historique = list(getattr(club_lp[15], "historique", None) or [])
				club_lp2[i].relegation()
		club_lp[15] = Club(promu_lp[2].get_nom(), promu_lp[2].get_atq(), promu_lp[2].get_def())
		club_lp[15].historique = list(getattr(promu_lp[2], "historique", None) or [])
		club_lp[15].promotion()
	club_lp2[0] = Club(club_lp[16].get_nom(), club_lp[16].get_atq(), club_lp[16].get_def())
	club_lp2[0].historique = list(getattr(club_lp[16], "historique", None) or [])
	club_lp2[0].relegation()
	club_lp2[1] = Club(club_lp[17].get_nom(), club_lp[17].get_atq(), club_lp[17].get_def())
	club_lp2[1].historique = list(getattr(club_lp[17], "historique", None) or [])
	club_lp2[1].relegation()
	club_lp[16] = Club(promu_lp[1].get_nom(), promu_lp[1].get_atq(), promu_lp[1].get_def())
	club_lp[16].historique = list(getattr(promu_lp[1], "historique", None) or [])
	club_lp[16].promotion()
	club_lp[17] = Club(promu_lp[0].get_nom(), promu_lp[0].get_atq(), promu_lp[0].get_def())
	club_lp[17].historique = list(getattr(promu_lp[0], "historique", None) or [])
	club_lp[17].promotion()
	# Liga Portugal 2 <-> Liga 3 : sur le même principe que Laliga Hypermotion
	# <-> Primera RFEF côté Espagne (échange direct, sans barrage de maintien) :
	# les 3 derniers de Liga Portugal 2 (indices 15 à 17) descendent, les 3
	# promus de Liga 3 (2 champions de groupe + 1 issu des barrages de
	# promotion) montent à leur place.
	for i in range(len(club_lp3)):
		if club_lp3[i].nom == promu_lp2[2].nom:
			club_lp3[i] = Club(club_lp2[15].get_nom(), club_lp2[15].get_atq(), club_lp2[15].get_def())
			club_lp3[i].historique = list(getattr(club_lp2[15], "historique", None) or [])
			club_lp3[i].relegation()
	club_lp3[0] = Club(club_lp2[17].get_nom(), club_lp2[17].get_atq(), club_lp2[17].get_def())
	club_lp3[0].historique = list(getattr(club_lp2[17], "historique", None) or [])
	club_lp3[0].relegation()
	club_lp3[1] = Club(club_lp2[16].get_nom(), club_lp2[16].get_atq(), club_lp2[16].get_def())
	club_lp3[1].historique = list(getattr(club_lp2[16], "historique", None) or [])
	club_lp3[1].relegation()
	club_lp2[15] = Club(promu_lp2[2].get_nom(), promu_lp2[2].get_atq(), promu_lp2[2].get_def())
	club_lp2[15].historique = list(getattr(promu_lp2[2], "historique", None) or [])
	club_lp2[15].promotion()
	club_lp2[16] = Club(promu_lp2[1].get_nom(), promu_lp2[1].get_atq(), promu_lp2[1].get_def())
	club_lp2[16].historique = list(getattr(promu_lp2[1], "historique", None) or [])
	club_lp2[16].promotion()
	club_lp2[17] = Club(promu_lp2[0].get_nom(), promu_lp2[0].get_atq(), promu_lp2[0].get_def())
	club_lp2[17].historique = list(getattr(promu_lp2[0], "historique", None) or [])
	club_lp2[17].promotion()
	new_club_lp = []
	for i in range(18):
		club = Club(club_lp[i].get_nom(), club_lp[i].get_atq(), club_lp[i].get_def())
		club.historique = list(getattr(club_lp[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_lp.append(club)
	new_club_lp2 = []
	for i in range(18):
		club = Club(club_lp2[i].get_nom(), club_lp2[i].get_atq(), club_lp2[i].get_def())
		club.historique = list(getattr(club_lp2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_lp2.append(club)
	new_club_lp3 = []
	for i in range(20):
		club = Club(club_lp3[i].get_nom(), club_lp3[i].get_atq(), club_lp3[i].get_def())
		club.historique = list(getattr(club_lp3[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_lp3.append(club)
	print("↓↓↓")
	club_lp = table_league(classic_league(new_club_lp))
	print(f"Vainqueur Liga Portugal {datea}/{dateb} : {club_lp[0].nom} avec {club_lp[0].point}")
	for table_lp in range(len(club_lp)-1):
			print(f"{table_lp+2} - {club_lp[table_lp+1].nom} ({club_lp[table_lp+1].atq}, {club_lp[table_lp+1].defense}) avec {club_lp[table_lp+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_lp[0].nom:
			winners[i].champ += 1
			winners[i].lp += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_lp[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_lp[0].nom:
				winners[i].champ += 1
				winners[i].lp += 1
	for l in range(len(plist)):
		if plist[l].club == club_lp[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_lp[0].nom, "champ", label="Liga Portugal", major=False)
	club_lp2 = table_league(classic_league(new_club_lp2))
	print(f"Vainqueur Liga Portugal 2 {datea}/{dateb} : {club_lp2[0].nom} avec {club_lp2[0].point}")
	for table_lp2 in range(len(club_lp2)-1):
			print(f"{table_lp2+2} - {club_lp2[table_lp2+1].nom} ({club_lp2[table_lp2+1].atq}, {club_lp2[table_lp2+1].defense}) avec {club_lp2[table_lp2+1].point}")
	print("↓↓↓")
	# Liga 3 : 20 clubs répartis en 2 groupes de 10 (même principe que la
	# Primera RFEF espagnole), classement final fusionné par multi_group_classic_league.
	club_lp3 = multi_group_classic_league(new_club_lp3, 2)
	print(f"Vainqueur Liga 3 {datea}/{dateb} : {club_lp3[0].nom} avec {club_lp3[0].point}")
	for table_lp3 in range(len(club_lp3)-1):
			print(f"{table_lp3+2} - {club_lp3[table_lp3+1].nom} ({club_lp3[table_lp3+1].atq}, {club_lp3[table_lp3+1].defense}) avec {club_lp3[table_lp3+1].point}")
	print("↓↓↓")
	promu1 = club_lp2[0]
	promu2 = club_lp2[1]
	promu3 = last_match(club_lp2[2], club_lp[15])
	promu_lp = (promu1, promu2, promu3)
	if promu_lp[2].nom != club_lp[15].nom:
		print(f"Relégués Liga Portugal {datea}/{dateb} : {club_lp[15].nom} - {club_lp[16].nom} - {club_lp[17].nom}")
		print(f"Promu Liga Portugal 2 {datea}/{dateb} : {promu_lp[0].nom} - {promu_lp[1].nom} - {promu_lp[2].nom}")
	else:
		print(f"Relégués Liga Portugal {datea}/{dateb} : {club_lp[16].nom} - {club_lp[17].nom}")
		print(f"Promu Liga Portugal 2 {datea}/{dateb} : {promu_lp[0].nom} - {promu_lp[1].nom}")
	# Promotion Liga 3 -> Liga Portugal 2 : les 2 vainqueurs de groupe montent
	# directement, la 3e place se joue en barrage entre les 2e et 3e de
	# chaque groupe (même schéma que promu_liga2 côté Primera RFEF, réduit à
	# une seule place de barrage vu la taille de la division).
	promu1_lp3 = club_lp3[0]
	promu2_lp3 = club_lp3[1]
	promu3_lp3 = last_match(last_match(club_lp3[2], club_lp3[4]), last_match(club_lp3[3], club_lp3[5]))
	promu_lp2 = (promu1_lp3, promu2_lp3, promu3_lp3)
	print(f"Relégués Liga Portugal 2 {datea}/{dateb} : {club_lp2[17].nom} - {club_lp2[16].nom} - {club_lp2[15].nom}")
	print(f"Promu Liga 3 {datea}/{dateb} : {promu_lp2[0].nom} - {promu_lp2[1].nom} - {promu_lp2[2].nom}")
	return club_lp, club_lp2, club_lp3, promu_lp, promu_lp2, winners, plist

def process_league_fl(club_fl, club_fl2, promu_fl, winners, plist, clist, datea, dateb):
	if promu_fl[1].nom != club_fl[14].nom:
		for i in range(len(club_fl2)):
			if club_fl2[i].nom == promu_fl[1].nom:
				club_fl2[i] = Club(club_fl[14].get_nom(), club_fl[14].get_atq(), club_fl[14].get_def())
				club_fl2[i].historique = list(getattr(club_fl[14], "historique", None) or [])
				club_fl2[i].relegation()
		club_fl[14] = Club(promu_fl[1].get_nom(), promu_fl[1].get_atq(), promu_fl[1].get_def())
		club_fl[14].historique = list(getattr(promu_fl[1], "historique", None) or [])
		club_fl[14].promotion()
	if promu_fl[2].nom != club_fl[13].nom:
		for i in range(len(club_fl2)):
			if club_fl2[i].nom == promu_fl[2].nom:
				club_fl2[i] = Club(club_fl[13].get_nom(), club_fl[13].get_atq(), club_fl[13].get_def())
				club_fl2[i].historique = list(getattr(club_fl[13], "historique", None) or [])
				club_fl2[i].relegation()
		club_fl[13] = Club(promu_fl[2].get_nom(), promu_fl[2].get_atq(), promu_fl[2].get_def())
		club_fl[13].historique = list(getattr(promu_fl[2], "historique", None) or [])
		club_fl[13].promotion()
	club_fl2[0] = Club(club_fl[15].get_nom(), club_fl[15].get_atq(), club_fl[15].get_def())
	club_fl2[0].historique = list(getattr(club_fl[15], "historique", None) or [])
	club_fl2[0].relegation()
	club_fl[15] = Club(promu_fl[0].get_nom(), promu_fl[0].get_atq(), promu_fl[0].get_def())
	club_fl[15].historique = list(getattr(promu_fl[0], "historique", None) or [])
	club_fl[15].promotion()
	new_club_fl = []
	for i in range(16):
		club = Club(club_fl[i].get_nom(), club_fl[i].get_atq(), club_fl[i].get_def())
		club.historique = list(getattr(club_fl[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_fl.append(club)
	new_club_fl2 = []
	for i in range(16):
		club = Club(club_fl2[i].get_nom(), club_fl2[i].get_atq(), club_fl2[i].get_def())
		club.historique = list(getattr(club_fl2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_fl2.append(club)
	print("↓↓↓")
	club_fl = tch_league(table_league(classic_league(new_club_fl)))
	print(f"Vainqueur Chance Liga {datea}/{dateb} : {club_fl[0].nom} avec {club_fl[0].point}")
	for table_fl in range(len(club_fl)-1):
			print(f"{table_fl+2} - {club_fl[table_fl+1].nom} ({club_fl[table_fl+1].atq}, {club_fl[table_fl+1].defense}) avec {club_fl[table_fl+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_fl[0].nom:
			winners[i].champ += 1
			winners[i].fl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_fl[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_fl[0].nom:
				winners[i].champ += 1
				winners[i].fl += 1
	for l in range(len(plist)):
		if plist[l].club == club_fl[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_fl[0].nom, "champ", label="Chance Liga", major=False)
	club_fl2 = table_league(classic_league(new_club_fl2))
	print(f"Vainqueur Chance Narodni Liga {datea}/{dateb} : {club_fl2[0].nom} avec {club_fl2[0].point}")
	for table_fl2 in range(len(club_fl2)-1):
			print(f"{table_fl2+2} - {club_fl2[table_fl2+1].nom} ({club_fl2[table_fl2+1].atq}, {club_fl2[table_fl2+1].defense}) avec {club_fl2[table_fl2+1].point}")
	print("↓↓↓")
	promu1 = club_fl2[0]
	promu2 = last_match(club_fl2[2], club_fl[14])
	promu3 = last_match(club_fl2[3], club_fl[13])
	promu_fl = (promu1, promu2, promu3)
	relegated_text_fl = f"Relégués Chance Liga {datea}/{dateb} : {club_fl[15].nom}"
	promotion_text_fl = f"Promu Chance Narodni Liga {datea}/{dateb} : {club_fl2[0].nom}"
	if promu_fl[1].nom != club_fl[14].nom:
		relegated_text_fl += f" - {club_fl[14].nom}"
		promotion_text_fl += f" - {promu_fl[1].nom}"
	if promu_fl[2].nom != club_fl[13].nom:
		relegated_text_fl += f" - {club_fl[13].nom}"
		promotion_text_fl += f" - {promu_fl[2].nom}"
	print(relegated_text_fl)
	print(promotion_text_fl)
	return club_fl, club_fl2, promu_fl, winners, plist

# v11.10.0 : + club_en3 (2. divisjon, 3e division norvégienne : 28 clubs, 2 groupes de 14) et promu_en2 (promus de 2. divisjon en
# OBOS-ligaen : vainqueur du groupe 1, vainqueur du groupe 2, vainqueur du barrage contre le 14e d'OBOS-ligaen).
def process_league_en(club_en, club_en2, club_en3, promu_en, promu_en2, winners, plist, clist, datea, dateb):
	if promu_en[2].nom != club_en[13].nom:
		for i in range(len(club_en2)):
			if club_en2[i].nom == promu_en[2].nom:
				club_en2[i] = Club(club_en[13].get_nom(), club_en[13].get_atq(), club_en[13].get_def())
				club_en2[i].historique = list(getattr(club_en[13], "historique", None) or [])
				club_en2[i].relegation()
		club_en[13] = Club(promu_en[2].get_nom(), promu_en[2].get_atq(), promu_en[2].get_def())
		club_en[13].historique = list(getattr(promu_en[2], "historique", None) or [])
		club_en[13].promotion()
	club_en2[0] = Club(club_en[15].get_nom(), club_en[15].get_atq(), club_en[15].get_def())
	club_en2[0].historique = list(getattr(club_en[15], "historique", None) or [])
	club_en2[0].relegation()
	club_en[15] = Club(promu_en[0].get_nom(), promu_en[0].get_atq(), promu_en[0].get_def())
	club_en[15].historique = list(getattr(promu_en[0], "historique", None) or [])
	club_en[15].promotion()
	club_en2[1] = Club(club_en[14].get_nom(), club_en[14].get_atq(), club_en[14].get_def())
	club_en2[1].historique = list(getattr(club_en[14], "historique", None) or [])
	club_en2[1].relegation()
	club_en[14] = Club(promu_en[1].get_nom(), promu_en[1].get_atq(), promu_en[1].get_def())
	club_en[14].historique = list(getattr(promu_en[1], "historique", None) or [])
	club_en[14].promotion()
	# v11.10.0 : 2. divisjon <-> OBOS-ligaen. Les 15e et 16e d'OBOS-ligaen descendent directement ; le 14e descend aussi s'il a perdu
	# son barrage aller-retour contre le vainqueur du barrage des deux 2e de groupe de 2. divisjon (promu_en2[2], calculé la saison
	# précédente). Les clubs sont retrouvés par leur NOM dans club_en3 : un promu est remplacé, DANS LA MÊME CASE, par le relégué
	# qui le remplace, donc chaque groupe (groupe = index % 2, cf. multi_group_league_tables) garde 14 clubs. Les indices 13, 14 et 15
	# de club_en2 n'ont pas été touchés par l'échange avec l'Eliteserien ci-dessus (qui ne remplace que les indices 0, 1 et 2 à 5).
	def _slot_en3(nom, defaut):
		for i in range(len(club_en3)):
			if club_en3[i].nom == nom:
				return i
		return defaut
	if promu_en2[2].nom != club_en2[13].nom:
		slot = _slot_en3(promu_en2[2].nom, None)
		if slot is not None:
			club_en3[slot] = Club(club_en2[13].get_nom(), club_en2[13].get_atq(), club_en2[13].get_def())
			club_en3[slot].historique = list(getattr(club_en2[13], "historique", None) or [])
			club_en3[slot].relegation()
		club_en2[13] = Club(promu_en2[2].get_nom(), promu_en2[2].get_atq(), promu_en2[2].get_def())
		club_en2[13].historique = list(getattr(promu_en2[2], "historique", None) or [])
		club_en2[13].promotion()
	slot0 = _slot_en3(promu_en2[0].nom, 0)
	slot1 = _slot_en3(promu_en2[1].nom, 1)
	club_en3[slot0] = Club(club_en2[15].get_nom(), club_en2[15].get_atq(), club_en2[15].get_def())
	club_en3[slot0].historique = list(getattr(club_en2[15], "historique", None) or [])
	club_en3[slot0].relegation()
	club_en2[15] = Club(promu_en2[0].get_nom(), promu_en2[0].get_atq(), promu_en2[0].get_def())
	club_en2[15].historique = list(getattr(promu_en2[0], "historique", None) or [])
	club_en2[15].promotion()
	club_en3[slot1] = Club(club_en2[14].get_nom(), club_en2[14].get_atq(), club_en2[14].get_def())
	club_en3[slot1].historique = list(getattr(club_en2[14], "historique", None) or [])
	club_en3[slot1].relegation()
	club_en2[14] = Club(promu_en2[1].get_nom(), promu_en2[1].get_atq(), promu_en2[1].get_def())
	club_en2[14].historique = list(getattr(promu_en2[1], "historique", None) or [])
	club_en2[14].promotion()
	new_club_en = []
	for i in range(16):
		club = Club(club_en[i].get_nom(), club_en[i].get_atq(), club_en[i].get_def())
		club.historique = list(getattr(club_en[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_en.append(club)
	new_club_en2 = []
	for i in range(16):
		club = Club(club_en2[i].get_nom(), club_en2[i].get_atq(), club_en2[i].get_def())
		club.historique = list(getattr(club_en2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_en2.append(club)
	# v11.10.0 : mercato de la 2. divisjon (28 clubs)
	new_club_en3 = []
	for i in range(len(club_en3)):
		club = Club(club_en3[i].get_nom(), club_en3[i].get_atq(), club_en3[i].get_def())
		club.historique = list(getattr(club_en3[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_en3.append(club)
	print("↓↓↓")
	club_en = table_league(classic_league(new_club_en))
	print(f"Vainqueur Eliteserien {datea}/{dateb} : {club_en[0].nom} avec {club_en[0].point}")
	for table_en in range(len(club_en)-1):
			print(f"{table_en+2} - {club_en[table_en+1].nom} ({club_en[table_en+1].atq}, {club_en[table_en+1].defense}) avec {club_en[table_en+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_en[0].nom:
			winners[i].champ += 1
			winners[i].en += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_en[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_en[0].nom:
				winners[i].champ += 1
				winners[i].en += 1
	for l in range(len(plist)):
		if plist[l].club == club_en[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_en[0].nom, "champ", label="Eliteserien", major=False)
	club_en2 = table_league(classic_league(new_club_en2))
	print(f"Vainqueur OBOS-ligaen {datea}/{dateb} : {club_en2[0].nom} avec {club_en2[0].point}")
	for table_en2 in range(len(club_en2)-1):
			print(f"{table_en2+2} - {club_en2[table_en2+1].nom} ({club_en2[table_en2+1].atq}, {club_en2[table_en2+1].defense}) avec {club_en2[table_en2+1].point}")
	print("↓↓↓")
	# v11.10.0 : 2. divisjon, 2 groupes de 14 (Avdeling 1 = index pairs de la liste, Avdeling 2 = index impairs), 26 matchs par club
	# (double confrontation dans le groupe). Classement fusionné entrelacé : [0] = 1er du groupe 1, [1] = 1er du groupe 2,
	# [2] = 2e du groupe 1, [3] = 2e du groupe 2...
	club_en3, groups_en3 = multi_group_league_tables(new_club_en3, 2)
	for g_en3, nom_g_en3 in enumerate(("Avdeling 1", "Avdeling 2")):
		print(f"Vainqueur 2. divisjon {nom_g_en3} {datea}/{dateb} : {groups_en3[g_en3][0].nom} avec {groups_en3[g_en3][0].point}")
		for table_en3 in range(len(groups_en3[g_en3])-1):
			print(f"{table_en3+2} - {groups_en3[g_en3][table_en3+1].nom} ({groups_en3[g_en3][table_en3+1].atq}, {groups_en3[g_en3][table_en3+1].defense}) avec {groups_en3[g_en3][table_en3+1].point}")
		print("↓↓↓")
	promu1 = club_en2[0]
	promu2 = club_en2[1]
	promu3 = last_match(last_match(last_match(club_en2[2], club_en2[5]), last_match(club_en2[3], club_en2[4])), club_en[13])
	promu_en = (promu1, promu2, promu3)
	# v11.10.0 : promotion 2. divisjon -> OBOS-ligaen : le 1er de chaque groupe monte directement ; les deux 2e de groupe jouent un
	# barrage entre eux (match unique, terrain neutre) ; son vainqueur affronte le 14e d'OBOS-ligaen en barrage aller-retour
	# (2. divisjon à l'aller, OBOS-ligaen au retour).
	promu1_en2 = club_en3[0]
	promu2_en2 = club_en3[1]
	barrage_2e_en3 = last_match(club_en3[2], club_en3[3])
	promu3_en2 = two_leg_tie(barrage_2e_en3, club_en2[13])
	promu_en2 = (promu1_en2, promu2_en2, promu3_en2)
	relegated_text_en = f"Relégués Eliteserien {datea}/{dateb} : {club_en[15].nom} - {club_en[14].nom}"
	promotion_text_en = f"Promu OBOS-ligaen {datea}/{dateb} : {club_en2[0].nom} - {club_en2[1].nom}"
	if promu_en[2].nom != club_en[13].nom:
		relegated_text_en += f" - {club_en[13].nom}"
		promotion_text_en += f" - {promu_en[2].nom}"
	print(relegated_text_en)
	print(promotion_text_en)
	# v11.10.0 : relégation d'OBOS-ligaen / promotion de 2. divisjon (15e et 16e + le 14e s'il perd son barrage)
	relegated_text_en2 = f"Relégués OBOS-ligaen {datea}/{dateb} : {club_en2[15].nom} - {club_en2[14].nom}"
	promotion_text_en2 = f"Promu 2. divisjon {datea}/{dateb} : {promu_en2[0].nom} - {promu_en2[1].nom}"
	if promu_en2[2].nom != club_en2[13].nom:
		relegated_text_en2 += f" - {club_en2[13].nom}"
		promotion_text_en2 += f" - {promu_en2[2].nom}"
	print(relegated_text_en2)
	print(promotion_text_en2)
	return club_en, club_en2, club_en3, promu_en, promu_en2, winners, plist

def process_league_cssl(club_cssl, club_cssl2, club_cssl3, promu_cssl, promu_cssl2, winners, plist, clist, datea, dateb):
	if promu_cssl[1].nom != club_cssl[10].nom:
		club_cssl2[1] = Club(club_cssl[10].get_nom(), club_cssl[10].get_atq(), club_cssl[10].get_def())
		club_cssl2[1].historique = list(getattr(club_cssl[10], "historique", None) or [])
		club_cssl2[1].relegation()
		club_cssl[10] = Club(promu_cssl[1].get_nom(), promu_cssl[1].get_atq(), promu_cssl[1].get_def())
		club_cssl[10].historique = list(getattr(promu_cssl[1], "historique", None) or [])
		club_cssl[10].promotion()
	club_cssl2[0] = Club(club_cssl[11].get_nom(), club_cssl[11].get_atq(), club_cssl[11].get_def())
	club_cssl2[0].historique = list(getattr(club_cssl[11], "historique", None) or [])
	club_cssl2[0].relegation()
	club_cssl[11] = Club(promu_cssl[0].get_nom(), promu_cssl[0].get_atq(), promu_cssl[0].get_def())
	club_cssl[11].historique = list(getattr(promu_cssl[0], "historique", None) or [])
	club_cssl[11].promotion()
	# Challenge League <-> Promotion League (3e division, 18 clubs) : échange
	# direct, sans barrage. Le DERNIER de Challenge League descend, le
	# champion de Promotion League (promu_cssl2[0], calculé la saison
	# précédente) monte. Le promu est retrouvé par son NOM dans club_cssl3 :
	# une correction externe (équipes B, reserve_teams.resolve_divisions) a pu
	# changer son identité ou sa position depuis le calcul des promus.
	# Les indices 0 et 1 de club_cssl2 viennent d'être remplacés par les
	# relégués de Super League : le dernier (indice -1) n'est pas touché.
	relegue_cssl2 = club_cssl2[-1]
	for i in range(len(club_cssl3)):
		if club_cssl3[i].nom == promu_cssl2[0].nom:
			club_cssl3[i] = Club(relegue_cssl2.get_nom(), relegue_cssl2.get_atq(), relegue_cssl2.get_def())
			club_cssl3[i].historique = list(getattr(relegue_cssl2, "historique", None) or [])
			club_cssl3[i].relegation()
			break
	club_cssl2[-1] = Club(promu_cssl2[0].get_nom(), promu_cssl2[0].get_atq(), promu_cssl2[0].get_def())
	club_cssl2[-1].historique = list(getattr(promu_cssl2[0], "historique", None) or [])
	club_cssl2[-1].promotion()
	new_club_cssl = []
	for i in range(12):
		club = Club(club_cssl[i].get_nom(), club_cssl[i].get_atq(), club_cssl[i].get_def())
		club.historique = list(getattr(club_cssl[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_cssl.append(club)
	new_club_cssl2 = []
	for i in range(10):
		club = Club(club_cssl2[i].get_nom(), club_cssl2[i].get_atq(), club_cssl2[i].get_def())
		club.historique = list(getattr(club_cssl2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_cssl2.append(club)
	new_club_cssl3 = []
	for i in range(len(club_cssl3)):
		club = Club(club_cssl3[i].get_nom(), club_cssl3[i].get_atq(), club_cssl3[i].get_def())
		club.historique = list(getattr(club_cssl3[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_cssl3.append(club)
	print("↓↓↓")
	club_cssl = cssl_league(table_league(three_match_league(new_club_cssl)))
	print(f"Vainqueur Crédit Suisse Super League {datea}/{dateb} : {club_cssl[0].nom} avec {club_cssl[0].point}")
	for table_cssl in range(len(club_cssl)-1):
			print(f"{table_cssl+2} - {club_cssl[table_cssl+1].nom} ({club_cssl[table_cssl+1].atq}, {club_cssl[table_cssl+1].defense}) avec {club_cssl[table_cssl+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_cssl[0].nom:
			winners[i].champ += 1
			winners[i].cssl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_cssl[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_cssl[0].nom:
				winners[i].champ += 1
				winners[i].cssl += 1
	for l in range(len(plist)):
		if plist[l].club == club_cssl[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_cssl[0].nom, "champ", label="Crédit Suisse Super League", major=False)
	club_cssl2 = table_league(four_match_league(new_club_cssl2))
	print(f"Vainqueur Challenge League {datea}/{dateb} : {club_cssl2[0].nom} avec {club_cssl2[0].point}")
	for table_cssl2 in range(len(club_cssl2)-1):
			print(f"{table_cssl2+2} - {club_cssl2[table_cssl2+1].nom} ({club_cssl2[table_cssl2+1].atq}, {club_cssl2[table_cssl2+1].defense}) avec {club_cssl2[table_cssl2+1].point}")
	print("↓↓↓")
	# Promotion League : 18 clubs, championnat aller-retour (34 journées).
	club_cssl3 = table_league(classic_league(new_club_cssl3))
	print(f"Vainqueur Promotion League {datea}/{dateb} : {club_cssl3[0].nom} avec {club_cssl3[0].point}")
	for table_cssl3 in range(len(club_cssl3)-1):
			print(f"{table_cssl3+2} - {club_cssl3[table_cssl3+1].nom} ({club_cssl3[table_cssl3+1].atq}, {club_cssl3[table_cssl3+1].defense}) avec {club_cssl3[table_cssl3+1].point}")
	print("↓↓↓")
	promu1 = club_cssl2[0]
	promu2 = last_match(club_cssl2[1], club_cssl[10])
	promu_cssl = (promu1, promu2)
	relegated_text_cssl = f"Relégués Crédit Suisse Super League {datea}/{dateb} : {club_cssl[11].nom}"
	promotion_text_cssl = f"Promu Challenge League {datea}/{dateb} : {club_cssl2[0].nom}"
	if promu_cssl[1].nom != club_cssl[10].nom:
		relegated_text_cssl += f" - {club_cssl[10].nom}"
		promotion_text_cssl += f" - {promu_cssl[1].nom}"
	print(relegated_text_cssl)
	print(promotion_text_cssl)
	# Promotion League -> Challenge League : le champion monte directement,
	# le dernier de Challenge League descend.
	promu_cssl2 = [club_cssl3[0]]
	print(f"Relégué Challenge League {datea}/{dateb} : {club_cssl2[-1].nom}")
	print(f"Promu Promotion League {datea}/{dateb} : {promu_cssl2[0].nom}")
	return club_cssl, club_cssl2, club_cssl3, promu_cssl, promu_cssl2, winners, plist

def process_league_ps(club_ps, club_ps2, promu_ps, winners, plist, clist, datea, dateb):
	if promu_ps[1].nom != club_ps[10].nom:
		for i in range(len(club_ps2)):
			if club_ps2[i].nom == promu_ps[1].nom:
				club_ps2[i] = Club(club_ps[10].get_nom(), club_ps[10].get_atq(), club_ps[10].get_def())
				club_ps2[i].historique = list(getattr(club_ps[10], "historique", None) or [])
				club_ps2[i].relegation()
		club_ps[10] = Club(promu_ps[1].get_nom(), promu_ps[1].get_atq(), promu_ps[1].get_def())
		club_ps[10].historique = list(getattr(promu_ps[1], "historique", None) or [])
		club_ps[10].promotion()
	club_ps2[0] = Club(club_ps[11].get_nom(), club_ps[11].get_atq(), club_ps[11].get_def())
	club_ps2[0].historique = list(getattr(club_ps[11], "historique", None) or [])
	club_ps2[0].relegation()
	club_ps[11] = Club(promu_ps[0].get_nom(), promu_ps[0].get_atq(), promu_ps[0].get_def())
	club_ps[11].historique = list(getattr(promu_ps[0], "historique", None) or [])
	club_ps[11].promotion()
	new_club_ps = []
	for i in range(12):
		club = Club(club_ps[i].get_nom(), club_ps[i].get_atq(), club_ps[i].get_def())
		club.historique = list(getattr(club_ps[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_ps.append(club)
	new_club_ps2 = []
	for i in range(10):
		club = Club(club_ps2[i].get_nom(), club_ps2[i].get_atq(), club_ps2[i].get_def())
		club.historique = list(getattr(club_ps2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_ps2.append(club)
	print("↓↓↓")
	club_ps = ba_league(table_league(classic_league(new_club_ps)))
	print(f"Vainqueur Scottish Premiership {datea}/{dateb} : {club_ps[0].nom} avec {club_ps[0].point}")
	for table_ps in range(len(club_ps)-1):
			print(f"{table_ps+2} - {club_ps[table_ps+1].nom} ({club_ps[table_ps+1].atq}, {club_ps[table_ps+1].defense}) avec {club_ps[table_ps+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_ps[0].nom:
			winners[i].champ += 1
			winners[i].ps += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_ps[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_ps[0].nom:
				winners[i].champ += 1
				winners[i].ps += 1
	for l in range(len(plist)):
		if plist[l].club == club_ps[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_ps[0].nom, "champ", label="Scottish Premiership", major=False)
	club_ps2 = table_league(classic_league(new_club_ps2))
	print(f"Vainqueur Scottish Championship {datea}/{dateb} : {club_ps2[0].nom} avec {club_ps2[0].point}")
	for table_ps2 in range(len(club_ps2)-1):
			print(f"{table_ps2+2} - {club_ps2[table_ps2+1].nom} ({club_ps2[table_ps2+1].atq}, {club_ps2[table_ps2+1].defense}) avec {club_ps2[table_ps2+1].point}")
	print("↓↓↓")
	promu1 = club_ps2[0]
	promu2 = last_match(last_match(club_ps2[1], club_ps2[2]),club_ps2[3])
	promu2 = last_match(promu2, club_ps[10])
	promu_ps = (promu1, promu2)
	if promu_ps[1].nom != club_ps[10].nom:
		print(f"Relégués Scottish Premiership {datea}/{dateb} : {club_ps[10].nom} - {club_ps[11].nom}")
		print(f"Promu Scottish Championship {datea}/{dateb} : {promu_ps[0].nom} - {promu_ps[1].nom}")
	else:
		print(f"Relégués Scottish Premiership {datea}/{dateb} : {club_ps[11].nom}")
		print(f"Promu Scottish Championship {datea}/{dateb} : {promu_ps[0].nom}")
	return club_ps, club_ps2, promu_ps, winners, plist

def process_league_nl(club_nl, club_nl2, promu_nl, winners, plist, clist, datea, dateb):
	if promu_nl[1].nom != club_nl[10].nom:
		club_nl2[1] = Club(club_nl[10].get_nom(), club_nl[10].get_atq(), club_nl[10].get_def())
		club_nl2[1].historique = list(getattr(club_nl[10], "historique", None) or [])
		club_nl2[1].relegation()
		club_nl[10] = Club(promu_nl[1].get_nom(), promu_nl[1].get_atq(), promu_nl[1].get_def())
		club_nl[10].historique = list(getattr(promu_nl[1], "historique", None) or [])
		club_nl[10].promotion()
	club_nl2[0] = Club(club_nl[11].get_nom(), club_nl[11].get_atq(), club_nl[11].get_def())
	club_nl2[0].historique = list(getattr(club_nl[11], "historique", None) or [])
	club_nl2[0].relegation()
	club_nl[11] = Club(promu_nl[0].get_nom(), promu_nl[0].get_atq(), promu_nl[0].get_def())
	club_nl[11].historique = list(getattr(promu_nl[0], "historique", None) or [])
	club_nl[11].promotion()
	new_club_nl = []
	for i in range(12):
		club = Club(club_nl[i].get_nom(), club_nl[i].get_atq(), club_nl[i].get_def())
		club.historique = list(getattr(club_nl[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_nl.append(club)
	new_club_nl2 = []
	for i in range(14):
		club = Club(club_nl2[i].get_nom(), club_nl2[i].get_atq(), club_nl2[i].get_def())
		club.historique = list(getattr(club_nl2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_nl2.append(club)
	print("↓↓↓")
	club_nl = cssl_league(table_league(classic_league(new_club_nl)))
	print(f"Vainqueur Nike Liga {datea}/{dateb} : {club_nl[0].nom} avec {club_nl[0].point}")
	for table_nl in range(len(club_nl)-1):
			print(f"{table_nl+2} - {club_nl[table_nl+1].nom} ({club_nl[table_nl+1].atq}, {club_nl[table_nl+1].defense}) avec {club_nl[table_nl+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_nl[0].nom:
			winners[i].champ += 1
			winners[i].nl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_nl[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_nl[0].nom:
				winners[i].champ += 1
				winners[i].nl += 1
	for l in range(len(plist)):
		if plist[l].club == club_nl[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_nl[0].nom, "champ", label="Nike Liga", major=False)
	club_nl2 = table_league(classic_league(new_club_nl2))
	print(f"Vainqueur MONACObet liga {datea}/{dateb} : {club_nl2[0].nom} avec {club_nl2[0].point}")
	for table_nl2 in range(len(club_nl2)-1):
			print(f"{table_nl2+2} - {club_nl2[table_nl2+1].nom} ({club_nl2[table_nl2+1].atq}, {club_nl2[table_nl2+1].defense}) avec {club_nl2[table_nl2+1].point}")
	print("↓↓↓")
	promu1 = club_nl2[0]
	promu2 = last_match(club_nl2[1], club_nl[10])
	promu_nl = (promu1, promu2)
	relegated_text_nl = f"Relégués Nike Liga {datea}/{dateb} : {club_nl[11].nom}"
	promotion_text_nl = f"Promu MONACObet liga {datea}/{dateb} : {club_nl2[0].nom}"
	if promu_nl[1].nom != club_nl[10].nom:
		relegated_text_nl += f" - {club_nl[10].nom}"
		promotion_text_nl += f" - {promu_nl[1].nom}"
	print(relegated_text_nl)
	print(promotion_text_nl)
	return club_nl, club_nl2, promu_nl, winners, plist

def process_league_plb(club_plb, club_plb2, promu_plb, winners, plist, clist, datea, dateb):
	if promu_plb[2].nom != club_plb[13].nom:
		club_plb2[2] = Club(club_plb[13].get_nom(), club_plb[13].get_atq(), club_plb[13].get_def())
		club_plb2[2].historique = list(getattr(club_plb[13], "historique", None) or [])
		club_plb2[2].relegation()
		club_plb[13] = Club(promu_plb[2].get_nom(), promu_plb[2].get_atq(), promu_plb[2].get_def())
		club_plb[13].historique = list(getattr(promu_plb[2], "historique", None) or [])
		club_plb[13].promotion()
	if promu_plb[3].nom != club_plb[12].nom:
		club_plb2[3] = Club(club_plb[12].get_nom(), club_plb[12].get_atq(), club_plb[12].get_def())
		club_plb2[3].historique = list(getattr(club_plb[12], "historique", None) or [])
		club_plb2[3].relegation()
		club_plb[12] = Club(promu_plb[3].get_nom(), promu_plb[3].get_atq(), promu_plb[3].get_def())
		club_plb[12].historique = list(getattr(promu_plb[3], "historique", None) or [])
		club_plb[12].promotion()
	club_plb2[0] = Club(club_plb[15].get_nom(), club_plb[15].get_atq(), club_plb[15].get_def())
	club_plb2[0].historique = list(getattr(club_plb[15], "historique", None) or [])
	club_plb2[0].relegation()
	club_plb[15] = Club(promu_plb[0].get_nom(), promu_plb[0].get_atq(), promu_plb[0].get_def())
	club_plb[15].historique = list(getattr(promu_plb[0], "historique", None) or [])
	club_plb[15].promotion()
	club_plb2[1] = Club(club_plb[14].get_nom(), club_plb[14].get_atq(), club_plb[14].get_def())
	club_plb2[1].historique = list(getattr(club_plb[14], "historique", None) or [])
	club_plb2[1].relegation()
	club_plb[14] = Club(promu_plb[1].get_nom(), promu_plb[1].get_atq(), promu_plb[1].get_def())
	club_plb[14].historique = list(getattr(promu_plb[1], "historique", None) or [])
	club_plb[14].promotion()
	new_club_plb = []
	for i in range(16):
		club = Club(club_plb[i].get_nom(), club_plb[i].get_atq(), club_plb[i].get_def())
		club.historique = list(getattr(club_plb[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_plb.append(club)
	new_club_plb2 = []
	for i in range(20):
		club = Club(club_plb2[i].get_nom(), club_plb2[i].get_atq(), club_plb2[i].get_def())
		club.historique = list(getattr(club_plb2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_plb2.append(club)
	print("↓↓↓")
	club_plb = otp_league(table_league(classic_league(new_club_plb)))
	print(f"Vainqueur Parva Liga {datea}/{dateb} : {club_plb[0].nom} avec {club_plb[0].point}")
	for table_plb in range(len(club_plb)-1):
			print(f"{table_plb+2} - {club_plb[table_plb+1].nom} ({club_plb[table_plb+1].atq}, {club_plb[table_plb+1].defense}) avec {club_plb[table_plb+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_plb[0].nom:
			winners[i].champ += 1
			winners[i].plb += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_plb[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_plb[0].nom:
				winners[i].champ += 1
				winners[i].plb += 1
	for l in range(len(plist)):
		if plist[l].club == club_plb[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_plb[0].nom, "champ", label="Parva Liga", major=False)
	club_plb2 = table_league(classic_league(new_club_plb2))
	print(f"Vainqueur Vtora Liga {datea}/{dateb} : {club_plb2[0].nom} avec {club_plb2[0].point}")
	for table_plb2 in range(len(club_plb2)-1):
			print(f"{table_plb2+2} - {club_plb2[table_plb2+1].nom} ({club_plb2[table_plb2+1].atq}, {club_plb2[table_plb2+1].defense}) avec {club_plb2[table_plb2+1].point}")
	print("↓↓↓")
	promu1 = club_plb2[0]
	promu2 = club_plb2[1]
	promu3 = last_match(club_plb[13], club_plb2[2])
	promu4 = last_match(club_plb2[3], club_plb[12])
	promu_plb = (promu1, promu2, promu3, promu4)
	relegated_text_plb = f"Relégués Parva Liga {datea}/{dateb} : {club_plb[15].nom} - {club_plb[14].nom}"
	promotion_text_plb = f"Promu Vtora Liga {datea}/{dateb} : {club_plb2[0].nom} - {club_plb2[1].nom}"
	if promu_plb[2].nom != club_plb[13].nom:
		relegated_text_plb += f" - {club_plb[13].nom}"
		promotion_text_plb += f" - {promu_plb[2].nom}"
	if promu_plb[3].nom != club_plb[12].nom:
		relegated_text_plb += f" - {club_plb[12].nom}"
		promotion_text_plb += f" - {promu_plb[3].nom}"
	print(relegated_text_plb)
	print(promotion_text_plb)
	return club_plb, club_plb2, promu_plb, winners, plist

def process_league_ru(club_ru, club_ru2, promu_ru, winners, plist, clist, datea, dateb):
	if promu_ru[2].nom != club_ru[13].nom:
		club_ru2[2] = Club(club_ru[13].get_nom(), club_ru[13].get_atq(), club_ru[13].get_def())
		club_ru2[2].historique = list(getattr(club_ru[13], "historique", None) or [])
		club_ru2[2].relegation()
		club_ru[13] = Club(promu_ru[2].get_nom(), promu_ru[2].get_atq(), promu_ru[2].get_def())
		club_ru[13].historique = list(getattr(promu_ru[2], "historique", None) or [])
		club_ru[13].promotion()
	if promu_ru[3].nom != club_ru[12].nom:
		club_ru2[3] = Club(club_ru[12].get_nom(), club_ru[12].get_atq(), club_ru[12].get_def())
		club_ru2[3].historique = list(getattr(club_ru[12], "historique", None) or [])
		club_ru2[3].relegation()
		club_ru[12] = Club(promu_ru[3].get_nom(), promu_ru[3].get_atq(), promu_ru[3].get_def())
		club_ru[12].historique = list(getattr(promu_ru[3], "historique", None) or [])
		club_ru[12].promotion()
	club_ru2[0] = Club(club_ru[15].get_nom(), club_ru[15].get_atq(), club_ru[15].get_def())
	club_ru2[0].historique = list(getattr(club_ru[15], "historique", None) or [])
	club_ru2[0].relegation()
	club_ru[15] = Club(promu_ru[0].get_nom(), promu_ru[0].get_atq(), promu_ru[0].get_def())
	club_ru[15].historique = list(getattr(promu_ru[0], "historique", None) or [])
	club_ru[15].promotion()
	club_ru2[1] = Club(club_ru[14].get_nom(), club_ru[14].get_atq(), club_ru[14].get_def())
	club_ru2[1].historique = list(getattr(club_ru[14], "historique", None) or [])
	club_ru2[1].relegation()
	club_ru[14] = Club(promu_ru[1].get_nom(), promu_ru[1].get_atq(), promu_ru[1].get_def())
	club_ru[14].historique = list(getattr(promu_ru[1], "historique", None) or [])
	club_ru[14].promotion()
	new_club_ru = []
	for i in range(16):
		club = Club(club_ru[i].get_nom(), club_ru[i].get_atq(), club_ru[i].get_def())
		club.historique = list(getattr(club_ru[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_ru.append(club)
	new_club_ru2 = []
	for i in range(18):
		club = Club(club_ru2[i].get_nom(), club_ru2[i].get_atq(), club_ru2[i].get_def())
		club.historique = list(getattr(club_ru2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_ru2.append(club)
	print("↓↓↓")
	club_ru = table_league(classic_league(new_club_ru))
	print(f"Vainqueur Premier-Liga {datea}/{dateb} : {club_ru[0].nom} avec {club_ru[0].point}")
	for table_ru in range(len(club_ru)-1):
			print(f"{table_ru+2} - {club_ru[table_ru+1].nom} ({club_ru[table_ru+1].atq}, {club_ru[table_ru+1].defense}) avec {club_ru[table_ru+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_ru[0].nom:
			winners[i].champ += 1
			winners[i].ru += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_ru[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_ru[0].nom:
				winners[i].champ += 1
				winners[i].ru += 1
	for l in range(len(plist)):
		if plist[l].club == club_ru[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_ru[0].nom, "champ", label="Premier-Liga", major=False)
	club_ru2 = table_league(classic_league(new_club_ru2))
	print(f"Vainqueur Pervaïa Liga {datea}/{dateb} : {club_ru2[0].nom} avec {club_ru2[0].point}")
	for table_ru2 in range(len(club_ru2)-1):
			print(f"{table_ru2+2} - {club_ru2[table_ru2+1].nom} ({club_ru2[table_ru2+1].atq}, {club_ru2[table_ru2+1].defense}) avec {club_ru2[table_ru2+1].point}")
	print("↓↓↓")
	promu1 = club_ru2[0]
	promu2 = club_ru2[1]
	promu3 = last_match(club_ru[13], club_ru2[2])
	promu4 = last_match(club_ru2[3], club_ru[12])
	promu_ru = (promu1, promu2, promu3, promu4)
	relegated_text_ru = f"Relégués Premier-Liga {datea}/{dateb} : {club_ru[15].nom} - {club_ru[14].nom}"
	promotion_text_ru = f"Promu Pervaïa Liga {datea}/{dateb} : {club_ru2[0].nom} - {club_ru2[1].nom}"
	if promu_ru[2].nom != club_ru[13].nom:
		relegated_text_ru += f" - {club_ru[13].nom}"
		promotion_text_ru += f" - {promu_ru[2].nom}"
	if promu_ru[3].nom != club_ru[12].nom:
		relegated_text_ru += f" - {club_ru[12].nom}"
		promotion_text_ru += f" - {promu_ru[3].nom}"
	print(relegated_text_ru)
	print(promotion_text_ru)
	return club_ru, club_ru2, promu_ru, winners, plist

def process_league_plu(club_plu, club_plu2, promu_plu, winners, plist, clist, datea, dateb):
	if promu_plu[2].nom != club_plu[13].nom:
		for i in range(len(club_plu2)):
			if club_plu2[i].nom == promu_plu[2].nom:
				club_plu2[i] = Club(club_plu[13].get_nom(), club_plu[13].get_atq(), club_plu[13].get_def())
				club_plu2[i].historique = list(getattr(club_plu[13], "historique", None) or [])
				club_plu2[i].relegation()
		club_plu[13] = Club(promu_plu[2].get_nom(), promu_plu[2].get_atq(), promu_plu[2].get_def())
		club_plu[13].historique = list(getattr(promu_plu[2], "historique", None) or [])
		club_plu[13].promotion()
	if promu_plu[3].nom != club_plu[12].nom:
		for i in range(len(club_plu2)):
			if club_plu2[i].nom == promu_plu[3].nom:
				club_plu2[i] = Club(club_plu[12].get_nom(), club_plu[12].get_atq(), club_plu[12].get_def())
				club_plu2[i].historique = list(getattr(club_plu[12], "historique", None) or [])
				club_plu2[i].relegation()
		club_plu[12] = Club(promu_plu[3].get_nom(), promu_plu[3].get_atq(), promu_plu[3].get_def())
		club_plu[12].historique = list(getattr(promu_plu[3], "historique", None) or [])
		club_plu[12].promotion()
	club_plu2[0] = Club(club_plu[15].get_nom(), club_plu[15].get_atq(), club_plu[15].get_def())
	club_plu2[0].historique = list(getattr(club_plu[15], "historique", None) or [])
	club_plu2[0].relegation()
	club_plu[15] = Club(promu_plu[0].get_nom(), promu_plu[0].get_atq(), promu_plu[0].get_def())
	club_plu[15].historique = list(getattr(promu_plu[0], "historique", None) or [])
	club_plu[15].promotion()
	club_plu2[1] = Club(club_plu[14].get_nom(), club_plu[14].get_atq(), club_plu[14].get_def())
	club_plu2[1].historique = list(getattr(club_plu[14], "historique", None) or [])
	club_plu2[1].relegation()
	club_plu[14] = Club(promu_plu[1].get_nom(), promu_plu[1].get_atq(), promu_plu[1].get_def())
	club_plu[14].historique = list(getattr(promu_plu[1], "historique", None) or [])
	club_plu[14].promotion()
	new_club_plu = []
	for i in range(16):
		club = Club(club_plu[i].get_nom(), club_plu[i].get_atq(), club_plu[i].get_def())
		club.historique = list(getattr(club_plu[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_plu.append(club)
	new_club_plu2 = []
	for i in range(20):
		club = Club(club_plu2[i].get_nom(), club_plu2[i].get_atq(), club_plu2[i].get_def())
		club.historique = list(getattr(club_plu2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_plu2.append(club)
	print("↓↓↓")
	club_plu = table_league(classic_league(new_club_plu))
	print(f"Vainqueur Premier-Liha {datea}/{dateb} : {club_plu[0].nom} avec {club_plu[0].point}")
	for table_plu in range(len(club_plu)-1):
			print(f"{table_plu+2} - {club_plu[table_plu+1].nom} ({club_plu[table_plu+1].atq}, {club_plu[table_plu+1].defense}) avec {club_plu[table_plu+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_plu[0].nom:
			winners[i].champ += 1
			winners[i].plu += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_plu[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_plu[0].nom:
				winners[i].champ += 1
				winners[i].plu += 1
	for l in range(len(plist)):
		if plist[l].club == club_plu[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_plu[0].nom, "champ", label="Premier-Liha", major=False)
	club_plu2 = persha_liha(new_club_plu2)
	print(f"Vainqueur Persha Liha {datea}/{dateb} : {club_plu2[0].nom} avec {club_plu2[0].point}")
	for table_plu2 in range(len(club_plu2)-1):
			print(f"{table_plu2+2} - {club_plu2[table_plu2+1].nom} ({club_plu2[table_plu2+1].atq}, {club_plu2[table_plu2+1].defense}) avec {club_plu2[table_plu2+1].point}")
	print("↓↓↓")
	promu1 = club_plu2[0]
	promu2 = club_plu2[1]
	promu3 = last_match(club_plu2[2], club_plu[13])
	promu4 = last_match(club_plu2[3], club_plu[12])
	promu_plu = (promu1, promu2, promu3, promu4)
	relegated_text_plu = f"Relégués Premier-Liha {datea}/{dateb} : {club_plu[15].nom} - {club_plu[14].nom}"
	promotion_text_plu = f"Promu Persha Liha {datea}/{dateb} : {promu_plu[1].nom}"
	if promu_plu[2].nom != club_plu[13].nom:
		relegated_text_plu += f" - {club_plu[13].nom}"
		promotion_text_plu += f" - {promu_plu[2].nom}"
	if promu_plu[3].nom != club_plu[12].nom:
		relegated_text_plu += f" - {club_plu[12].nom}"
		promotion_text_plu += f" - {promu_plu[3].nom}"
	print(relegated_text_plu)
	print(promotion_text_plu)
	return club_plu, club_plu2, promu_plu, winners, plist

def process_league_slv(club_slv, club_slv2, promu_slv, winners, plist, clist, datea, dateb):
	if promu_slv[1].nom != club_slv[8].nom:
		club_slv2[1] = Club(club_slv[8].get_nom(), club_slv[8].get_atq(), club_slv[8].get_def())
		club_slv2[1].historique = list(getattr(club_slv[8], "historique", None) or [])
		club_slv2[1].relegation()
		club_slv[8] = Club(promu_slv[1].get_nom(), promu_slv[1].get_atq(), promu_slv[1].get_def())
		club_slv[8].historique = list(getattr(promu_slv[1], "historique", None) or [])
		club_slv[8].promotion()
	club_slv2[0] = Club(club_slv[9].get_nom(), club_slv[9].get_atq(), club_slv[9].get_def())
	club_slv2[0].historique = list(getattr(club_slv[9], "historique", None) or [])
	club_slv2[0].relegation()
	club_slv[9] = Club(promu_slv[0].get_nom(), promu_slv[0].get_atq(), promu_slv[0].get_def())
	club_slv[9].historique = list(getattr(promu_slv[0], "historique", None) or [])
	club_slv[9].promotion()
	new_club_slv = []
	for i in range(10):
		club = Club(club_slv[i].get_nom(), club_slv[i].get_atq(), club_slv[i].get_def())
		club.historique = list(getattr(club_slv[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_slv.append(club)
	new_club_slv2 = []
	for i in range(16):
		club = Club(club_slv2[i].get_nom(), club_slv2[i].get_atq(), club_slv2[i].get_def())
		club.historique = list(getattr(club_slv2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_slv2.append(club)
	print("↓↓↓")
	club_slv = table_league(four_match_league(new_club_slv))
	print(f"Vainqueur Prva Liga {datea}/{dateb} : {club_slv[0].nom} avec {club_slv[0].point}")
	for table_slv in range(len(club_slv)-1):
			print(f"{table_slv+2} - {club_slv[table_slv+1].nom} ({club_slv[table_slv+1].atq}, {club_slv[table_slv+1].defense}) avec {club_slv[table_slv+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_slv[0].nom:
			winners[i].champ += 1
			winners[i].slv += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_slv[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_slv[0].nom:
				winners[i].champ += 1
				winners[i].slv += 1
	for l in range(len(plist)):
		if plist[l].club == club_slv[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_slv[0].nom, "champ", label="Prva Liga", major=False)
	club_slv2 = table_league(classic_league(new_club_slv2))
	print(f"Vainqueur 2. SNL {datea}/{dateb} : {club_slv2[0].nom} avec {club_slv2[0].point}")
	for table_slv2 in range(len(club_slv2)-1):
			print(f"{table_slv2+2} - {club_slv2[table_slv2+1].nom} ({club_slv2[table_slv2+1].atq}, {club_slv2[table_slv2+1].defense}) avec {club_slv2[table_slv2+1].point}")
	print("↓↓↓")
	promu1 = club_slv2[0]
	promu2 = last_match(club_slv[8], club_slv2[1])
	promu_slv = (promu1, promu2)
	relegated_text_slv = f"Relégués Prva Liga {datea}/{dateb} : {club_slv[9].nom}"
	promotion_text_slv = f"Promu 2. SNL {datea}/{dateb} : {club_slv2[0].nom}"
	if promu_slv[1].nom != club_slv[8].nom:
		relegated_text_slv += f" - {club_slv[8].nom}"
		promotion_text_slv += f" - {promu_slv[1].nom}"
	print(relegated_text_slv)
	print(promotion_text_slv)
	return club_slv, club_slv2, promu_slv, winners, plist

def process_league_fin(club_fin, club_fin2, promu_fin, winners, plist, clist, datea, dateb):
	if promu_fin[1].nom != club_fin[10].nom:
		club_fin2[1] = Club(club_fin[10].get_nom(), club_fin[10].get_atq(), club_fin[10].get_def())
		club_fin2[1].historique = list(getattr(club_fin[10], "historique", None) or [])
		club_fin2[1].relegation()
		club_fin[10] = Club(promu_fin[1].get_nom(), promu_fin[1].get_atq(), promu_fin[1].get_def())
		club_fin[10].historique = list(getattr(promu_fin[1], "historique", None) or [])
		club_fin[10].promotion()
	club_fin2[0] = Club(club_fin[11].get_nom(), club_fin[11].get_atq(), club_fin[11].get_def())
	club_fin2[0].historique = list(getattr(club_fin[11], "historique", None) or [])
	club_fin2[0].relegation()
	club_fin[11] = Club(promu_fin[0].get_nom(), promu_fin[0].get_atq(), promu_fin[0].get_def())
	club_fin[11].historique = list(getattr(promu_fin[0], "historique", None) or [])
	club_fin[11].promotion()
	new_club_fin = []
	for i in range(12):
		club = Club(club_fin[i].get_nom(), club_fin[i].get_atq(), club_fin[i].get_def())
		club.historique = list(getattr(club_fin[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_fin.append(club)
	new_club_fin2 = []
	for i in range(10):
		club = Club(club_fin2[i].get_nom(), club_fin2[i].get_atq(), club_fin2[i].get_def())
		club.historique = list(getattr(club_fin2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_fin2.append(club)
	print("↓↓↓")
	club_fin = cssl_league(table_league(classic_league(new_club_fin)))
	print(f"Vainqueur Veikkausliiga {datea}/{dateb} : {club_fin[0].nom} avec {club_fin[0].point}")
	for table_fin in range(len(club_fin)-1):
			print(f"{table_fin+2} - {club_fin[table_fin+1].nom} ({club_fin[table_fin+1].atq}, {club_fin[table_fin+1].defense}) avec {club_fin[table_fin+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_fin[0].nom:
			winners[i].champ += 1
			winners[i].fin += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_fin[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_fin[0].nom:
				winners[i].champ += 1
				winners[i].fin += 1
	for l in range(len(plist)):
		if plist[l].club == club_fin[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_fin[0].nom, "champ", label="Veikkausliiga", major=False)
	club_fin2 = table_league(three_match_league(new_club_fin2))
	print(f"Vainqueur Ykkosliiga {datea}/{dateb} : {club_fin2[0].nom} avec {club_fin2[0].point}")
	for table_fin2 in range(len(club_fin2)-1):
			print(f"{table_fin2+2} - {club_fin2[table_fin2+1].nom} ({club_fin2[table_fin2+1].atq}, {club_fin2[table_fin2+1].defense}) avec {club_fin2[table_fin2+1].point}")
	print("↓↓↓")
	promu1 = club_fin2[0]
	promu2 = last_match(club_fin[10], club_fin2[1])
	promu_fin = (promu1, promu2)
	relegated_text_fin = f"Relégués Veikkausliiga {datea}/{dateb} : {club_fin[11].nom}"
	promotion_text_fin = f"Promu Ykkosliiga {datea}/{dateb} : {club_fin2[0].nom}"
	if promu_fin[1].nom != club_fin[10].nom:
		relegated_text_fin += f" - {club_fin[10].nom}"
		promotion_text_fin += f" - {promu_fin[1].nom}"
	print(relegated_text_fin)
	print(promotion_text_fin)
	return club_fin, club_fin2, promu_fin, winners, plist

def process_league_slr(club_slr, club_slr2, promu_slr, winners, plist, clist, datea, dateb):
	if promu_slr[2].nom != club_slr[13].nom:
		club_slr2[2] = Club(club_slr[13].get_nom(), club_slr[13].get_atq(), club_slr[13].get_def())
		club_slr2[2].historique = list(getattr(club_slr[13], "historique", None) or [])
		club_slr2[2].relegation()
		club_slr[13] = Club(promu_slr[2].get_nom(), promu_slr[2].get_atq(), promu_slr[2].get_def())
		club_slr[13].historique = list(getattr(promu_slr[2], "historique", None) or [])
		club_slr[13].promotion()
	if promu_slr[3].nom != club_slr[12].nom:
		club_slr2[3] = Club(club_slr[12].get_nom(), club_slr[12].get_atq(), club_slr[12].get_def())
		club_slr2[3].historique = list(getattr(club_slr[12], "historique", None) or [])
		club_slr2[3].relegation()
		club_slr[12] = Club(promu_slr[3].get_nom(), promu_slr[3].get_atq(), promu_slr[3].get_def())
		club_slr[12].historique = list(getattr(promu_slr[3], "historique", None) or [])
		club_slr[12].promotion()
	club_slr2[0] = Club(club_slr[14].get_nom(), club_slr[14].get_atq(), club_slr[14].get_def())
	club_slr2[0].historique = list(getattr(club_slr[14], "historique", None) or [])
	club_slr2[0].relegation()
	club_slr[14] = Club(promu_slr[0].get_nom(), promu_slr[0].get_atq(), promu_slr[0].get_def())
	club_slr[14].historique = list(getattr(promu_slr[0], "historique", None) or [])
	club_slr[14].promotion()
	club_slr2[1] = Club(club_slr[15].get_nom(), club_slr[15].get_atq(), club_slr[15].get_def())
	club_slr2[1].historique = list(getattr(club_slr[15], "historique", None) or [])
	club_slr2[1].relegation()
	club_slr[15] = Club(promu_slr[1].get_nom(), promu_slr[1].get_atq(), promu_slr[1].get_def())
	club_slr[15].historique = list(getattr(promu_slr[1], "historique", None) or [])
	club_slr[15].promotion()
	new_club_slr = []
	for i in range(16):
		club = Club(club_slr[i].get_nom(), club_slr[i].get_atq(), club_slr[i].get_def())
		club.historique = list(getattr(club_slr[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_slr.append(club)
	new_club_slr2 = []
	for i in range(20):
		club = Club(club_slr2[i].get_nom(), club_slr2[i].get_atq(), club_slr2[i].get_def())
		club.historique = list(getattr(club_slr2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_slr2.append(club)
	print("↓↓↓")
	club_slr = slr_league(table_league(classic_league(new_club_slr)))
	print(f"Vainqueur Superliga {datea}/{dateb} : {club_slr[0].nom} avec {club_slr[0].point}")
	for table_slr in range(len(club_slr)-1):
			print(f"{table_slr+2} - {club_slr[table_slr+1].nom} ({club_slr[table_slr+1].atq}, {club_slr[table_slr+1].defense}) avec {club_slr[table_slr+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_slr[0].nom:
			winners[i].champ += 1
			winners[i].slr += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_slr[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_slr[0].nom:
				winners[i].champ += 1
				winners[i].slr += 1
	for l in range(len(plist)):
		if plist[l].club == club_slr[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_slr[0].nom, "champ", label="Superliga", major=False)
	club_slr2 = slr2_league(table_league(group_1m(new_club_slr2)))
	print(f"Vainqueur Liga 2 {datea}/{dateb} : {club_slr2[0].nom} avec {club_slr2[0].point}")
	for table_slr2 in range(len(club_slr2)-1):
			print(f"{table_slr2+2} - {club_slr2[table_slr2+1].nom} ({club_slr2[table_slr2+1].atq}, {club_slr2[table_slr2+1].defense}) avec {club_slr2[table_slr2+1].point}")
	print("↓↓↓")
	promu1 = club_slr2[0]
	promu2 = club_slr2[1]
	promu3 = last_match(club_slr[13], club_slr2[2])
	promu4 = last_match(club_slr2[3], club_slr[12])
	promu_slr = (promu1, promu2, promu3, promu4)
	relegated_text_slr = f"Relégués Superliga {datea}/{dateb} : {club_slr[15].nom} - {club_slr[14].nom}"
	promotion_text_slr = f"Promu Liga 2 {datea}/{dateb} : {club_slr2[0].nom} - {club_slr2[1].nom}"
	if promu_slr[2].nom != club_slr[13].nom:
		relegated_text_slr += f" - {club_slr[13].nom}"
		promotion_text_slr += f" - {promu_slr[2].nom}"
	if promu_slr[3].nom != club_slr[12].nom:
		relegated_text_slr += f" - {club_slr[12].nom}"
		promotion_text_slr += f" - {promu_slr[3].nom}"
	print(relegated_text_slr)
	print(promotion_text_slr)
	return club_slr, club_slr2, promu_slr, winners, plist

def process_league_kos(club_kos, club_kos2, promu_kos, winners, plist, clist, datea, dateb):
	if promu_kos[2].nom != club_kos[7].nom:
		if club_kos2[2].nom == promu_kos[2].nom:   # v13.5.18 : comparait un nom (str) à un Club -> toujours faux -> le 3e promu restait aussi en D2 (doublon Liria Prizren)
			club_kos2[2] = Club(club_kos[7].get_nom(), club_kos[7].get_atq(), club_kos[7].get_def())
			club_kos2[2].historique = list(getattr(club_kos[7], "historique", None) or [])
			club_kos2[2].relegation()
		else:
			club_kos2[3] = Club(club_kos[7].get_nom(), club_kos[7].get_atq(), club_kos[7].get_def())
			club_kos2[3].historique = list(getattr(club_kos[7], "historique", None) or [])
			club_kos2[3].relegation()
		club_kos[7] = Club(promu_kos[2].get_nom(), promu_kos[2].get_atq(), promu_kos[2].get_def())
		club_kos[7].historique = list(getattr(promu_kos[2], "historique", None) or [])
		club_kos[7].promotion()
	club_kos2[0] = Club(club_kos[8].get_nom(), club_kos[8].get_atq(), club_kos[8].get_def())
	club_kos2[0].historique = list(getattr(club_kos[8], "historique", None) or [])
	club_kos2[0].relegation()
	club_kos[8] = Club(promu_kos[0].get_nom(), promu_kos[0].get_atq(), promu_kos[0].get_def())
	club_kos[8].historique = list(getattr(promu_kos[0], "historique", None) or [])
	club_kos[8].promotion()
	club_kos2[1] = Club(club_kos[9].get_nom(), club_kos[9].get_atq(), club_kos[9].get_def())
	club_kos2[1].historique = list(getattr(club_kos[9], "historique", None) or [])
	club_kos2[1].relegation()
	club_kos[9] = Club(promu_kos[1].get_nom(), promu_kos[1].get_atq(), promu_kos[1].get_def())
	club_kos[9].historique = list(getattr(promu_kos[1], "historique", None) or [])
	club_kos[9].promotion()
	new_club_kos = []
	for i in range(10):
		club = Club(club_kos[i].get_nom(), club_kos[i].get_atq(), club_kos[i].get_def())
		club.historique = list(getattr(club_kos[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_kos.append(club)
	new_club_kos2 = []
	for i in range(20):
		club = Club(club_kos2[i].get_nom(), club_kos2[i].get_atq(), club_kos2[i].get_def())
		club.historique = list(getattr(club_kos2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_kos2.append(club)
	print("↓↓↓")
	club_kos = table_league(four_match_league(new_club_kos))
	print(f"Vainqueur ALBI MALL Superliga {datea}/{dateb} : {club_kos[0].nom} avec {club_kos[0].point}")
	for table_kos in range(len(club_kos)-1):
			print(f"{table_kos+2} - {club_kos[table_kos+1].nom} ({club_kos[table_kos+1].atq}, {club_kos[table_kos+1].defense}) avec {club_kos[table_kos+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_kos[0].nom:
			winners[i].champ += 1
			winners[i].kos += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_kos[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_kos[0].nom:
				winners[i].champ += 1
				winners[i].kos += 1
	for l in range(len(plist)):
		if plist[l].club == club_kos[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_kos[0].nom, "champ", label="ALBI MALL Superliga", major=False)
	club_kos2 = kos2_league(table_league(group_1m(new_club_kos2)))
	print(f"Vainqueur Liga e Pare {datea}/{dateb} : {club_kos2[0].nom} avec {club_kos2[0].point}")
	for table_kos2 in range(len(club_kos2)-1):
			print(f"{table_kos2+2} - {club_kos2[table_kos2+1].nom} ({club_kos2[table_kos2+1].atq}, {club_kos2[table_kos2+1].defense}) avec {club_kos2[table_kos2+1].point}")
	print("↓↓↓")
	promu1 = club_kos2[0]
	promu2 = club_kos2[1]
	promu3 = last_match(last_match(club_kos2[3], club_kos2[2]), club_kos[7])
	promu_kos = (promu1, promu2, promu3)
	relegated_text_kos = f"Relégués ALBI MALL Superliga {datea}/{dateb} : {club_kos[9].nom} - {club_kos[8].nom}"
	promotion_text_kos = f"Promu Liga e Pare {datea}/{dateb} : {club_kos2[0].nom} - {club_kos2[1].nom}"
	if promu_kos[2].nom != club_kos[7].nom:
		relegated_text_kos += f" - {club_kos[7].nom}"
		promotion_text_kos += f" - {promu_kos[2].nom}"
	print(relegated_text_kos)
	print(promotion_text_kos)
	return club_kos, club_kos2, promu_kos, winners, plist

def process_league_arm(club_arm, club_arm2, promu_arm, winners, plist, clist, datea, dateb):
	if promu_arm[1].nom != club_arm[9].nom:
		club_arm2[1] = Club(club_arm[9].get_nom(), club_arm[9].get_atq(), club_arm[9].get_def())
		club_arm2[1].historique = list(getattr(club_arm[9], "historique", None) or [])
		club_arm2[1].relegation()
		club_arm[9] = Club(promu_arm[1].get_nom(), promu_arm[1].get_atq(), promu_arm[1].get_def())
		club_arm[9].historique = list(getattr(promu_arm[1], "historique", None) or [])
		club_arm[9].promotion()
	print(club_arm)
	club_arm2[0] = Club(club_arm[10].get_nom(), club_arm[10].get_atq(), club_arm[10].get_def())
	club_arm2[0].historique = list(getattr(club_arm[10], "historique", None) or [])
	club_arm2[0].relegation()
	club_arm[10] = Club(promu_arm[0].get_nom(), promu_arm[0].get_atq(), promu_arm[0].get_def())
	club_arm[10].historique = list(getattr(promu_arm[0], "historique", None) or [])
	club_arm[10].promotion()
	print(club_arm)
	new_club_arm = []
	for i in range(11):
		club = Club(club_arm[i].get_nom(), club_arm[i].get_atq(), club_arm[i].get_def())
		club.historique = list(getattr(club_arm[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_arm.append(club)
	print(new_club_arm)
	new_club_arm2 = []
	for i in range(13):
		club = Club(club_arm2[i].get_nom(), club_arm2[i].get_atq(), club_arm2[i].get_def())
		club.historique = list(getattr(club_arm2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_arm2.append(club)
	print("↓↓↓")
	club_arm = table_league(three_match_league(new_club_arm))
	print(club_arm)
	print(f"Vainqueur Fastex Premier League {datea}/{dateb} : {club_arm[0].nom} avec {club_arm[0].point}")
	for table_arm in range(len(club_arm)-1):
			print(f"{table_arm+2} - {club_arm[table_arm+1].nom} ({club_arm[table_arm+1].atq}, {club_arm[table_arm+1].defense}) avec {club_arm[table_arm+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_arm[0].nom:
			winners[i].champ += 1
			winners[i].arm += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_arm[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_arm[0].nom:
				winners[i].champ += 1
				winners[i].arm += 1
	for l in range(len(plist)):
		if plist[l].club == club_arm[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_arm[0].nom, "champ", label="Fastex Premier League", major=False)
	club_arm2 = table_league(classic_league(new_club_arm2))
	print(f"Vainqueur First League {datea}/{dateb} : {club_arm2[0].nom} avec {club_arm2[0].point}")
	for table_arm2 in range(len(club_arm2)-1):
			print(f"{table_arm2+2} - {club_arm2[table_arm2+1].nom} ({club_arm2[table_arm2+1].atq}, {club_arm2[table_arm2+1].defense}) avec {club_arm2[table_arm2+1].point}")
	print("↓↓↓")
	promu1 = club_arm2[0]
	promu2 = last_match(club_arm[9], club_arm2[1])
	promu_arm = (promu1, promu2)
	relegated_text_arm = f"Relégués Fastex Premier League {datea}/{dateb} : {club_arm[10].nom}"
	promotion_text_arm = f"Promu First League {datea}/{dateb} : {club_arm2[0].nom}"
	if promu_arm[1].nom != club_arm[9].nom:
		relegated_text_arm += f" - {club_arm[9].nom}"
		promotion_text_arm += f" - {promu_arm[1].nom}"
	print(relegated_text_arm)
	print(promotion_text_arm)
	return club_arm, club_arm2, promu_arm, winners, plist

def process_league_lux(club_lux, club_lux2, promu_lux, winners, plist, clist, datea, dateb):
	if promu_lux[2].nom != club_lux[7].nom:
		for i in range(len(club_lux2)):
			if club_lux2[i].nom == promu_lux[2].nom:
				club_lux2[i] = Club(club_lux[7].get_nom(), club_lux[7].get_atq(), club_lux[7].get_def())
				club_lux2[i].historique = list(getattr(club_lux[7], "historique", None) or [])
				club_lux2[i].relegation()
		club_lux[7] = Club(promu_lux[2].get_nom(), promu_lux[2].get_atq(), promu_lux[2].get_def())
		club_lux[7].historique = list(getattr(promu_lux[2], "historique", None) or [])
		club_lux[7].promotion()
	club_lux2[0] = Club(club_lux[8].get_nom(), club_lux[8].get_atq(), club_lux[8].get_def())
	club_lux2[0].historique = list(getattr(club_lux[8], "historique", None) or [])
	club_lux2[0].relegation()
	club_lux[8] = Club(promu_lux[0].get_nom(), promu_lux[0].get_atq(), promu_lux[0].get_def())
	club_lux[8].historique = list(getattr(promu_lux[0], "historique", None) or [])
	club_lux[8].promotion()
	club_lux2[1] = Club(club_lux[9].get_nom(), club_lux[9].get_atq(), club_lux[9].get_def())
	club_lux2[1].historique = list(getattr(club_lux[9], "historique", None) or [])
	club_lux2[1].relegation()
	club_lux[9] = Club(promu_lux[1].get_nom(), promu_lux[1].get_atq(), promu_lux[1].get_def())
	club_lux[9].historique = list(getattr(promu_lux[1], "historique", None) or [])
	club_lux[9].promotion()
	new_club_lux = []
	for i in range(10):
		club = Club(club_lux[i].get_nom(), club_lux[i].get_atq(), club_lux[i].get_def())
		club.historique = list(getattr(club_lux[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_lux.append(club)
	new_club_lux2 = []
	for i in range(12):
		club = Club(club_lux2[i].get_nom(), club_lux2[i].get_atq(), club_lux2[i].get_def())
		club.historique = list(getattr(club_lux2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_lux2.append(club)
	print("↓↓↓")
	club_lux = lux_league(table_league(four_match_league(new_club_lux)))
	print(f"Vainqueur Abissnet Superiore {datea}/{dateb} : {club_lux[0].nom} avec {club_lux[0].point}")
	for table_lux in range(len(club_lux)-1):
			print(f"{table_lux+2} - {club_lux[table_lux+1].nom} ({club_lux[table_lux+1].atq}, {club_lux[table_lux+1].defense}) avec {club_lux[table_lux+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_lux[0].nom:
			winners[i].champ += 1
			winners[i].lux += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_lux[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_lux[0].nom:
				winners[i].champ += 1
				winners[i].lux += 1
	for l in range(len(plist)):
		if plist[l].club == club_lux[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_lux[0].nom, "champ", label="Abissnet Superiore", major=False)
	club_lux2 = table_league(three_match_league(new_club_lux2))
	print(f"Vainqueur Kategoria e Parë {datea}/{dateb} : {club_lux2[0].nom} avec {club_lux2[0].point}")
	for table_lux2 in range(len(club_lux2)-1):
			print(f"{table_lux2+2} - {club_lux2[table_lux2+1].nom} ({club_lux2[table_lux2+1].atq}, {club_lux2[table_lux2+1].defense}) avec {club_lux2[table_lux2+1].point}")
	print("↓↓↓")
	promu1 = club_lux2[0]
	promu2 = club_lux2[1]
	promu3 = last_match(last_match(last_match(club_lux2[5], club_lux2[2]), last_match(club_lux2[3], club_lux2[4])), club_lux[7])
	promu_lux = (promu1, promu2, promu3)
	relegated_text_lux = f"Relégués Abissnet Superiore {datea}/{dateb} : {club_lux[9].nom} - {club_lux[8].nom}"
	promotion_text_lux = f"Promu Kategoria e Parë {datea}/{dateb} : {club_lux2[0].nom} - {club_lux2[1].nom}"
	if promu_lux[2].nom != club_lux[7].nom:
		relegated_text_lux += f" - {club_lux[7].nom}"
		promotion_text_lux += f" - {promu_lux[2].nom}"
	print(relegated_text_lux)
	print(promotion_text_lux)
	return club_lux, club_lux2, promu_lux, winners, plist

def process_league_all(club_all, club_all2, promu_all, winners, plist, clist, datea, dateb):
	if promu_all[2].nom != club_all[13].nom:
		club_all2[2] = Club(club_all[13].get_nom(), club_all[13].get_atq(), club_all[13].get_def())
		club_all2[2].historique = list(getattr(club_all[13], "historique", None) or [])
		club_all2[2].relegation()
		club_all[13] = Club(promu_all[2].get_nom(), promu_all[2].get_atq(), promu_all[2].get_def())
		club_all[13].historique = list(getattr(promu_all[2], "historique", None) or [])
		club_all[13].promotion()
	club_all2[0] = Club(club_all[14].get_nom(), club_all[14].get_atq(), club_all[14].get_def())
	club_all2[0].historique = list(getattr(club_all[14], "historique", None) or [])
	club_all2[0].relegation()
	club_all[14] = Club(promu_all[0].get_nom(), promu_all[0].get_atq(), promu_all[0].get_def())
	club_all[14].historique = list(getattr(promu_all[0], "historique", None) or [])
	club_all[14].promotion()
	club_all2[1] = Club(club_all[15].get_nom(), club_all[15].get_atq(), club_all[15].get_def())
	club_all2[1].historique = list(getattr(club_all[15], "historique", None) or [])
	club_all2[1].relegation()
	club_all[15] = Club(promu_all[1].get_nom(), promu_all[1].get_atq(), promu_all[1].get_def())
	club_all[15].historique = list(getattr(promu_all[1], "historique", None) or [])
	club_all[15].promotion()
	new_club_all = []
	for i in range(16):
		club = Club(club_all[i].get_nom(), club_all[i].get_atq(), club_all[i].get_def())
		club.historique = list(getattr(club_all[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_all.append(club)
	new_club_all2 = []
	for i in range(16):
		club = Club(club_all2[i].get_nom(), club_all2[i].get_atq(), club_all2[i].get_def())
		club.historique = list(getattr(club_all2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_all2.append(club)
	print("↓↓↓")
	club_all = table_league(classic_league(new_club_all))
	print(f"Vainqueur Allsvenskan {datea}/{dateb} : {club_all[0].nom} avec {club_all[0].point}")
	for table_all in range(len(club_all)-1):
			print(f"{table_all+2} - {club_all[table_all+1].nom} ({club_all[table_all+1].atq}, {club_all[table_all+1].defense}) avec {club_all[table_all+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_all[0].nom:
			winners[i].champ += 1
			winners[i].alls += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_all[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_all[0].nom:
				winners[i].champ += 1
				winners[i].alls += 1
	for l in range(len(plist)):
		if plist[l].club == club_all[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_all[0].nom, "champ", label="Allsvenskan", major=False)
	club_all2 = table_league(classic_league(new_club_all2))
	print(f"Vainqueur Superettan {datea}/{dateb} : {club_all2[0].nom} avec {club_all2[0].point}")
	for table_all2 in range(len(club_all2)-1):
			print(f"{table_all2+2} - {club_all2[table_all2+1].nom} ({club_all2[table_all2+1].atq}, {club_all2[table_all2+1].defense}) avec {club_all2[table_all2+1].point}")
	print("↓↓↓")
	promu1 = club_all2[0]
	promu2 = club_all2[1]
	promu3 = last_match(club_all[13], club_all2[2])
	promu_all = (promu1, promu2, promu3)
	relegated_text_all = f"Relégués Allsvenskan {datea}/{dateb} : {club_all[15].nom} - {club_all[14].nom}"
	promotion_text_all = f"Promu Superettan {datea}/{dateb} : {club_all2[0].nom} - {club_all2[1].nom}"
	if promu_all[2].nom != club_all[13].nom:
		relegated_text_all += f" - {club_all[13].nom}"
		promotion_text_all += f" - {promu_all[2].nom}"
	print(relegated_text_all)
	print(promotion_text_all)
	return club_all, club_all2, promu_all, winners, plist

def process_league_bel(club_bel, club_bel2, promu_bel, winners, plist, clist, datea, dateb):
	if promu_bel[2].nom != club_bel[13].nom:
		club_bel2[2] = Club(club_bel[13].get_nom(), club_bel[13].get_atq(), club_bel[13].get_def())
		club_bel2[2].historique = list(getattr(club_bel[13], "historique", None) or [])
		club_bel2[2].relegation()
		club_bel[13] = Club(promu_bel[2].get_nom(), promu_bel[2].get_atq(), promu_bel[2].get_def())
		club_bel[13].historique = list(getattr(promu_bel[2], "historique", None) or [])
		club_bel[13].promotion()
	club_bel2[0] = Club(club_bel[14].get_nom(), club_bel[14].get_atq(), club_bel[14].get_def())
	club_bel2[0].historique = list(getattr(club_bel[14], "historique", None) or [])
	club_bel2[0].relegation()
	club_bel[14] = Club(promu_bel[0].get_nom(), promu_bel[0].get_atq(), promu_bel[0].get_def())
	club_bel[14].historique = list(getattr(promu_bel[0], "historique", None) or [])
	club_bel[14].promotion()
	club_bel2[1] = Club(club_bel[15].get_nom(), club_bel[15].get_atq(), club_bel[15].get_def())
	club_bel2[1].historique = list(getattr(club_bel[15], "historique", None) or [])
	club_bel2[1].relegation()
	club_bel[15] = Club(promu_bel[1].get_nom(), promu_bel[1].get_atq(), promu_bel[1].get_def())
	club_bel[15].historique = list(getattr(promu_bel[1], "historique", None) or [])
	club_bel[15].promotion()
	new_club_bel = []
	for i in range(16):
		club = Club(club_bel[i].get_nom(), club_bel[i].get_atq(), club_bel[i].get_def())
		club.historique = list(getattr(club_bel[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_bel.append(club)
	new_club_bel2 = []
	for i in range(18):
		club = Club(club_bel2[i].get_nom(), club_bel2[i].get_atq(), club_bel2[i].get_def())
		club.historique = list(getattr(club_bel2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_bel2.append(club)
	print("↓↓↓")
	club_bel = table_league(classic_league(new_club_bel))
	print(f"Vainqueur Vysshaya Liga {datea}/{dateb} : {club_bel[0].nom} avec {club_bel[0].point}")
	for table_bel in range(len(club_bel)-1):
			print(f"{table_bel+2} - {club_bel[table_bel+1].nom} ({club_bel[table_bel+1].atq}, {club_bel[table_bel+1].defense}) avec {club_bel[table_bel+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_bel[0].nom:
			winners[i].champ += 1
			winners[i].bel += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_bel[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_bel[0].nom:
				winners[i].champ += 1
				winners[i].bel += 1
	for l in range(len(plist)):
		if plist[l].club == club_bel[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_bel[0].nom, "champ", label="Vysshaya Liga", major=False)
	club_bel2 = table_league(classic_league(new_club_bel2))
	print(f"Vainqueur Pershaya Liga {datea}/{dateb} : {club_bel2[0].nom} avec {club_bel2[0].point}")
	for table_bel2 in range(len(club_bel2)-1):
			print(f"{table_bel2+2} - {club_bel2[table_bel2+1].nom} ({club_bel2[table_bel2+1].atq}, {club_bel2[table_bel2+1].defense}) avec {club_bel2[table_bel2+1].point}")
	print("↓↓↓")
	promu1 = club_bel2[0]
	promu2 = club_bel2[1]
	promu3 = last_match(club_bel[13], club_bel2[2])
	promu_bel = (promu1, promu2, promu3)
	relegated_text_bel = f"Relégués Vysshaya Liga {datea}/{dateb} : {club_bel[15].nom} - {club_bel[14].nom}"
	promotion_text_bel = f"Promu Pershaya Liga {datea}/{dateb} : {club_bel2[0].nom} - {club_bel2[1].nom}"
	if promu_bel[2].nom != club_bel[13].nom:
		relegated_text_bel += f" - {club_bel[13].nom}"
		promotion_text_bel += f" - {promu_bel[2].nom}"
	print(relegated_text_bel)
	print(promotion_text_bel)
	return club_bel, club_bel2, promu_bel, winners, plist

def process_league_let(club_let, club_let2, promu_let, winners, plist, clist, datea, dateb):
	if promu_let[1].nom != club_let[8].nom:
		club_let2[1] = Club(club_let[8].get_nom(), club_let[8].get_atq(), club_let[8].get_def())
		club_let2[1].historique = list(getattr(club_let[8], "historique", None) or [])
		club_let2[1].relegation()
		club_let[8] = Club(promu_let[1].get_nom(), promu_let[1].get_atq(), promu_let[1].get_def())
		club_let[8].historique = list(getattr(promu_let[1], "historique", None) or [])
		club_let[8].promotion()
	club_let2[0] = Club(club_let[9].get_nom(), club_let[9].get_atq(), club_let[9].get_def())
	club_let2[0].historique = list(getattr(club_let[9], "historique", None) or [])
	club_let2[0].relegation()
	club_let[9] = Club(promu_let[0].get_nom(), promu_let[0].get_atq(), promu_let[0].get_def())
	club_let[9].historique = list(getattr(promu_let[0], "historique", None) or [])
	club_let[9].promotion()
	new_club_let = []
	for i in range(10):
		club = Club(club_let[i].get_nom(), club_let[i].get_atq(), club_let[i].get_def())
		club.historique = list(getattr(club_let[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_let.append(club)
	new_club_let2 = []
	for i in range(14):
		club = Club(club_let2[i].get_nom(), club_let2[i].get_atq(), club_let2[i].get_def())
		club.historique = list(getattr(club_let2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_let2.append(club)
	print("↓↓↓")
	club_let = table_league(four_match_league(new_club_let))
	print(f"Vainqueur Virsliga {datea}/{dateb} : {club_let[0].nom} avec {club_let[0].point}")
	for table_let in range(len(club_let)-1):
			print(f"{table_let+2} - {club_let[table_let+1].nom} ({club_let[table_let+1].atq}, {club_let[table_let+1].defense}) avec {club_let[table_let+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_let[0].nom:
			winners[i].champ += 1
			winners[i].let += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_let[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_let[0].nom:
				winners[i].champ += 1
				winners[i].let += 1
	for l in range(len(plist)):
		if plist[l].club == club_let[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_let[0].nom, "champ", label="Virsliga", major=False)
	club_let2 = table_league(classic_league(new_club_let2))
	print(f"Vainqueur Nakotnes liga {datea}/{dateb} : {club_let2[0].nom} avec {club_let2[0].point}")
	for table_let2 in range(len(club_let2)-1):
			print(f"{table_let2+2} - {club_let2[table_let2+1].nom} ({club_let2[table_let2+1].atq}, {club_let2[table_let2+1].defense}) avec {club_let2[table_let2+1].point}")
	print("↓↓↓")
	promu1 = club_let2[0]
	promu2 = last_match(club_let[8], club_let2[1])
	promu_let = (promu1, promu2)
	relegated_text_let = f"Relégués Virsliga {datea}/{dateb} : {club_let[9].nom}"
	promotion_text_let = f"Promu Nakotnes liga {datea}/{dateb} : {club_let2[0].nom}"
	if promu_let[1].nom != club_let[8].nom:
		relegated_text_let += f" - {club_let[8].nom}"
		promotion_text_let += f" - {promu_let[1].nom}"
	print(relegated_text_let)
	print(promotion_text_let)
	return club_let, club_let2, promu_let, winners, plist

def process_league_pdi(club_pdi, club_pdi2, promu_pdi, winners, plist, clist, datea, dateb):
	if promu_pdi[1].nom != club_pdi[8].nom:
		club_pdi2[1] = Club(club_pdi[8].get_nom(), club_pdi[8].get_atq(), club_pdi[8].get_def())
		club_pdi2[1].historique = list(getattr(club_pdi[8], "historique", None) or [])
		club_pdi2[1].relegation()
		club_pdi[8] = Club(promu_pdi[1].get_nom(), promu_pdi[1].get_atq(), promu_pdi[1].get_def())
		club_pdi[8].historique = list(getattr(promu_pdi[1], "historique", None) or [])
		club_pdi[8].promotion()
	club_pdi2[0] = Club(club_pdi[9].get_nom(), club_pdi[9].get_atq(), club_pdi[9].get_def())
	club_pdi2[0].historique = list(getattr(club_pdi[9], "historique", None) or [])
	club_pdi2[0].relegation()
	club_pdi[9] = Club(promu_pdi[0].get_nom(), promu_pdi[0].get_atq(), promu_pdi[0].get_def())
	club_pdi[9].historique = list(getattr(promu_pdi[0], "historique", None) or [])
	club_pdi[9].promotion()
	new_club_pdi = []
	for i in range(10):
		club = Club(club_pdi[i].get_nom(), club_pdi[i].get_atq(), club_pdi[i].get_def())
		club.historique = list(getattr(club_pdi[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_pdi.append(club)
	new_club_pdi2 = []
	for i in range(10):
		club = Club(club_pdi2[i].get_nom(), club_pdi2[i].get_atq(), club_pdi2[i].get_def())
		club.historique = list(getattr(club_pdi2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_pdi2.append(club)
	print("↓↓↓")
	club_pdi = table_league(four_match_league(new_club_pdi))
	print(f"Vainqueur SSE Airtricity League {datea}/{dateb} : {club_pdi[0].nom} avec {club_pdi[0].point}")
	for table_pdi in range(len(club_pdi)-1):
			print(f"{table_pdi+2} - {club_pdi[table_pdi+1].nom} ({club_pdi[table_pdi+1].atq}, {club_pdi[table_pdi+1].defense}) avec {club_pdi[table_pdi+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_pdi[0].nom:
			winners[i].champ += 1
			winners[i].pdi += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_pdi[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_pdi[0].nom:
				winners[i].champ += 1
				winners[i].pdi += 1
	for l in range(len(plist)):
		if plist[l].club == club_pdi[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_pdi[0].nom, "champ", label="SSE Airtricity League", major=False)
	club_pdi2 = lux_league(table_league(four_match_league(new_club_pdi2)))
	print(f"Vainqueur First Division {datea}/{dateb} : {club_pdi2[0].nom} avec {club_pdi2[0].point}")
	for table_pdi2 in range(len(club_pdi2)-1):
			print(f"{table_pdi2+2} - {club_pdi2[table_pdi2+1].nom} ({club_pdi2[table_pdi2+1].atq}, {club_pdi2[table_pdi2+1].defense}) avec {club_pdi2[table_pdi2+1].point}")
	print("↓↓↓")
	promu1 = club_pdi2[0]
	promu2 = last_match(club_pdi[8], club_pdi2[1])
	promu_pdi = (promu1, promu2)
	relegated_text_pdi = f"Relégués SSE Airtricity League {datea}/{dateb} : {club_pdi[9].nom}"
	promotion_text_pdi = f"Promu First Division {datea}/{dateb} : {club_pdi2[0].nom}"
	if promu_pdi[1].nom != club_pdi[8].nom:
		relegated_text_pdi += f" - {club_pdi[8].nom}"
		promotion_text_pdi += f" - {promu_pdi[1].nom}"
	print(relegated_text_pdi)
	print(promotion_text_pdi)
	return club_pdi, club_pdi2, promu_pdi, winners, plist

def process_league_mcd(club_mcd, club_mcd2, promu_mcd, winners, plist, clist, datea, dateb):
	if promu_mcd[2].nom != club_mcd[9].nom:
		club_mcd2[2] = Club(club_mcd[9].get_nom(), club_mcd[9].get_atq(), club_mcd[9].get_def())
		club_mcd2[2].historique = list(getattr(club_mcd[9], "historique", None) or [])
		club_mcd2[2].relegation()
		club_mcd[9] = Club(promu_mcd[2].get_nom(), promu_mcd[2].get_atq(), promu_mcd[2].get_def())
		club_mcd[9].historique = list(getattr(promu_mcd[2], "historique", None) or [])
		club_mcd[9].promotion()
	club_mcd2[0] = Club(club_mcd[10].get_nom(), club_mcd[10].get_atq(), club_mcd[10].get_def())
	club_mcd2[0].historique = list(getattr(club_mcd[10], "historique", None) or [])
	club_mcd2[0].relegation()
	club_mcd[10] = Club(promu_mcd[0].get_nom(), promu_mcd[0].get_atq(), promu_mcd[0].get_def())
	club_mcd[10].historique = list(getattr(promu_mcd[0], "historique", None) or [])
	club_mcd[10].promotion()
	club_mcd2[1] = Club(club_mcd[11].get_nom(), club_mcd[11].get_atq(), club_mcd[11].get_def())
	club_mcd2[1].historique = list(getattr(club_mcd[11], "historique", None) or [])
	club_mcd2[1].relegation()
	club_mcd[11] = Club(promu_mcd[1].get_nom(), promu_mcd[1].get_atq(), promu_mcd[1].get_def())
	club_mcd[11].historique = list(getattr(promu_mcd[1], "historique", None) or [])
	club_mcd[11].promotion()
	new_club_mcd = []
	for i in range(12):
		club = Club(club_mcd[i].get_nom(), club_mcd[i].get_atq(), club_mcd[i].get_def())
		club.historique = list(getattr(club_mcd[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_mcd.append(club)
	new_club_mcd2 = []
	for i in range(16):
		club = Club(club_mcd2[i].get_nom(), club_mcd2[i].get_atq(), club_mcd2[i].get_def())
		club.historique = list(getattr(club_mcd2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_mcd2.append(club)
	print("↓↓↓")
	club_mcd = table_league(three_match_league(new_club_mcd))
	print(f"Vainqueur 1. MFL {datea}/{dateb} : {club_mcd[0].nom} avec {club_mcd[0].point}")
	for table_mcd in range(len(club_mcd)-1):
			print(f"{table_mcd+2} - {club_mcd[table_mcd+1].nom} ({club_mcd[table_mcd+1].atq}, {club_mcd[table_mcd+1].defense}) avec {club_mcd[table_mcd+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_mcd[0].nom:
			winners[i].champ += 1
			winners[i].mcd += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_mcd[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_mcd[0].nom:
				winners[i].champ += 1
				winners[i].mcd += 1
	for l in range(len(plist)):
		if plist[l].club == club_mcd[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_mcd[0].nom, "champ", label="1. MFL", major=False)
	club_mcd2 = table_league(classic_league(new_club_mcd2))
	print(f"Vainqueur 2. MFL {datea}/{dateb} : {club_mcd2[0].nom} avec {club_mcd2[0].point}")
	for table_mcd2 in range(len(club_mcd2)-1):
			print(f"{table_mcd2+2} - {club_mcd2[table_mcd2+1].nom} ({club_mcd2[table_mcd2+1].atq}, {club_mcd2[table_mcd2+1].defense}) avec {club_mcd2[table_mcd2+1].point}")
	print("↓↓↓")
	promu1 = club_mcd2[0]
	promu2 = club_mcd2[1]
	promu3 = last_match(club_mcd[9], club_mcd2[2])
	promu_mcd = (promu1, promu2, promu3)
	relegated_text_mcd = f"Relégués 1. MFL {datea}/{dateb} : {club_mcd[11].nom} - {club_mcd[10].nom}"
	promotion_text_mcd = f"Promu 2. MFL {datea}/{dateb} : {club_mcd2[0].nom} - {club_mcd2[1].nom}"
	if promu_mcd[2].nom != club_mcd[9].nom:
		relegated_text_mcd += f" - {club_mcd[9].nom}"
		promotion_text_mcd += f" - {promu_mcd[2].nom}"
	print(relegated_text_mcd)
	print(promotion_text_mcd)
	return club_mcd, club_mcd2, promu_mcd, winners, plist

def process_league_sls(club_sls, club_sls2, promu_sls, winners, plist, clist, datea, dateb):
	if promu_sls[3].nom != club_sls[12].nom:
		club_sls2[3] = Club(club_sls[12].get_nom(), club_sls[12].get_atq(), club_sls[12].get_def())
		club_sls2[3].historique = list(getattr(club_sls[12], "historique", None) or [])
		club_sls2[3].relegation()
		club_sls[12] = Club(promu_sls[3].get_nom(), promu_sls[3].get_atq(), promu_sls[3].get_def())
		club_sls[12].historique = list(getattr(promu_sls[3], "historique", None) or [])
		club_sls[12].promotion()
	if promu_sls[2].nom != club_sls[13].nom:
		club_sls2[2] = Club(club_sls[13].get_nom(), club_sls[13].get_atq(), club_sls[13].get_def())
		club_sls2[2].historique = list(getattr(club_sls[13], "historique", None) or [])
		club_sls2[2].relegation()
		club_sls[13] = Club(promu_sls[2].get_nom(), promu_sls[2].get_atq(), promu_sls[2].get_def())
		club_sls[13].historique = list(getattr(promu_sls[2], "historique", None) or [])
		club_sls[13].promotion()
	club_sls2[0] = Club(club_sls[14].get_nom(), club_sls[14].get_atq(), club_sls[14].get_def())
	club_sls2[0].historique = list(getattr(club_sls[14], "historique", None) or [])
	club_sls2[0].relegation()
	club_sls[14] = Club(promu_sls[0].get_nom(), promu_sls[0].get_atq(), promu_sls[0].get_def())
	club_sls[14].historique = list(getattr(promu_sls[0], "historique", None) or [])
	club_sls[14].promotion()
	club_sls2[1] = Club(club_sls[15].get_nom(), club_sls[15].get_atq(), club_sls[15].get_def())
	club_sls2[1].historique = list(getattr(club_sls[15], "historique", None) or [])
	club_sls2[1].relegation()
	club_sls[15] = Club(promu_sls[1].get_nom(), promu_sls[1].get_atq(), promu_sls[1].get_def())
	club_sls[15].historique = list(getattr(promu_sls[1], "historique", None) or [])
	club_sls[15].promotion()
	new_club_sls = []
	for i in range(16):
		club = Club(club_sls[i].get_nom(), club_sls[i].get_atq(), club_sls[i].get_def())
		club.historique = list(getattr(club_sls[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_sls.append(club)
	new_club_sls2 = []
	for i in range(16):
		club = Club(club_sls2[i].get_nom(), club_sls2[i].get_atq(), club_sls2[i].get_def())
		club.historique = list(getattr(club_sls2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_sls2.append(club)
	print("↓↓↓")
	club_sls = sls_league(table_league(classic_league(new_club_sls)))
	print(f"Vainqueur Mozzart Super Liga {datea}/{dateb} : {club_sls[0].nom} avec {club_sls[0].point}")
	for table_sls in range(len(club_sls)-1):
			print(f"{table_sls+2} - {club_sls[table_sls+1].nom} ({club_sls[table_sls+1].atq}, {club_sls[table_sls+1].defense}) avec {club_sls[table_sls+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_sls[0].nom:
			winners[i].champ += 1
			winners[i].sls += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_sls[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_sls[0].nom:
				winners[i].champ += 1
				winners[i].sls += 1
	for l in range(len(plist)):
		if plist[l].club == club_sls[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_sls[0].nom, "champ", label="Mozzart Super Liga", major=False)
	club_sls2 = sls_league(table_league(classic_league(new_club_sls2)))
	print(f"Vainqueur Mozzart Prva Liga {datea}/{dateb} : {club_sls2[0].nom} avec {club_sls2[0].point}")
	for table_sls2 in range(len(club_sls2)-1):
			print(f"{table_sls2+2} - {club_sls2[table_sls2+1].nom} ({club_sls2[table_sls2+1].atq}, {club_sls2[table_sls2+1].defense}) avec {club_sls2[table_sls2+1].point}")
	print("↓↓↓")
	promu1 = club_sls2[0]
	promu2 = club_sls2[1]
	promu3 = last_match(club_sls[13], club_sls2[2])
	promu4 = last_match(club_sls[12], club_sls2[3])
	promu_sls = (promu1, promu2, promu3, promu4)
	relegated_text_sls = f"Relégués Mozzart Super Liga {datea}/{dateb} : {club_sls[15].nom} - {club_sls[14].nom}"
	promotion_text_sls = f"Promu Mozzart Prva Liga {datea}/{dateb} : {club_sls2[0].nom} - {club_sls2[1].nom}"
	if promu_sls[2].nom != club_sls[13].nom:
		relegated_text_sls += f" - {club_sls[13].nom}"
		promotion_text_sls += f" - {promu_sls[2].nom}"
	if promu_sls[3].nom != club_sls[12].nom:
		relegated_text_sls += f" - {club_sls[12].nom}"
		promotion_text_sls += f" - {promu_sls[3].nom}"
	print(relegated_text_sls)
	print(promotion_text_sls)
	return club_sls, club_sls2, promu_sls, winners, plist

def process_league_mont(club_mont, club_mont2, promu_mont, winners, plist, clist, datea, dateb):
	if promu_mont[1].nom != club_mont[8].nom:
		club_mont2[1] = Club(club_mont[8].get_nom(), club_mont[8].get_atq(), club_mont[8].get_def())
		club_mont2[1].historique = list(getattr(club_mont[8], "historique", None) or [])
		club_mont2[1].relegation()
		club_mont[8] = Club(promu_mont[1].get_nom(), promu_mont[1].get_atq(), promu_mont[1].get_def())
		club_mont[8].historique = list(getattr(promu_mont[1], "historique", None) or [])
		club_mont[8].promotion()
	if promu_mont[2].nom != club_mont[7].nom:
		club_mont2[2] = Club(club_mont[7].get_nom(), club_mont[7].get_atq(), club_mont[7].get_def())
		club_mont2[2].historique = list(getattr(club_mont[7], "historique", None) or [])
		club_mont2[2].relegation()
		club_mont[7] = Club(promu_mont[2].get_nom(), promu_mont[2].get_atq(), promu_mont[2].get_def())
		club_mont[7].historique = list(getattr(promu_mont[2], "historique", None) or [])
		club_mont[7].promotion()
	club_mont2[0] = Club(club_mont[9].get_nom(), club_mont[9].get_atq(), club_mont[9].get_def())
	club_mont2[0].historique = list(getattr(club_mont[9], "historique", None) or [])
	club_mont2[0].relegation()
	club_mont[9] = Club(promu_mont[0].get_nom(), promu_mont[0].get_atq(), promu_mont[0].get_def())
	club_mont[9].historique = list(getattr(promu_mont[0], "historique", None) or [])
	club_mont[9].promotion()
	new_club_mont = []
	for i in range(10):
		club = Club(club_mont[i].get_nom(), club_mont[i].get_atq(), club_mont[i].get_def())
		club.historique = list(getattr(club_mont[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_mont.append(club)
	new_club_mont2 = []
	for i in range(9):
		club = Club(club_mont2[i].get_nom(), club_mont2[i].get_atq(), club_mont2[i].get_def())
		club.historique = list(getattr(club_mont2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_mont2.append(club)
	print("↓↓↓")
	club_mont = table_league(four_match_league(new_club_mont))
	print(f"Vainqueur Prva Crnogorska Liga {datea}/{dateb} : {club_mont[0].nom} avec {club_mont[0].point}")
	for table_mont in range(len(club_mont)-1):
			print(f"{table_mont+2} - {club_mont[table_mont+1].nom} ({club_mont[table_mont+1].atq}, {club_mont[table_mont+1].defense}) avec {club_mont[table_mont+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_mont[0].nom:
			winners[i].champ += 1
			winners[i].mont += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_mont[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_mont[0].nom:
				winners[i].champ += 1
				winners[i].mont += 1
	for l in range(len(plist)):
		if plist[l].club == club_mont[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_mont[0].nom, "champ", label="Prva Crnogorska Liga", major=False)
	club_mont2 = table_league(four_match_league(new_club_mont2))
	print(f"Vainqueur Druga Liga {datea}/{dateb} : {club_mont2[0].nom} avec {club_mont2[0].point}")
	for table_mont2 in range(len(club_mont2)-1):
			print(f"{table_mont2+2} - {club_mont2[table_mont2+1].nom} ({club_mont2[table_mont2+1].atq}, {club_mont2[table_mont2+1].defense}) avec {club_mont2[table_mont2+1].point}")
	print("↓↓↓")
	promu1 = club_mont2[0]
	promu2 = last_match(club_mont[8], club_mont2[1])
	promu3 = last_match(club_mont[7], club_mont2[2])
	promu_mont = (promu1, promu2, promu3)
	relegated_text_mont = f"Relégués Prva Crnogorska Liga {datea}/{dateb} : {club_mont[9].nom}"
	promotion_text_mont = f"Promu Druga Liga {datea}/{dateb} : {club_mont2[0].nom}"
	if promu_mont[2].nom != club_mont[7].nom:
		relegated_text_mont += f" - {club_mont[7].nom}"
		promotion_text_mont += f" - {promu_mont[2].nom}"
	if promu_mont[1].nom != club_mont[8].nom:
		relegated_text_mont += f" - {club_mont[8].nom}"
		promotion_text_mont += f" - {promu_mont[1].nom}"
	print(relegated_text_mont)
	print(promotion_text_mont)
	return club_mont, club_mont2, promu_mont, winners, plist

def process_league_geo(club_geo, club_geo2, promu_geo, winners, plist, clist, datea, dateb):
	if promu_geo[1].nom != club_geo[8].nom:
		club_geo2[1] = Club(club_geo[8].get_nom(), club_geo[8].get_atq(), club_geo[8].get_def())
		club_geo2[1].historique = list(getattr(club_geo[8], "historique", None) or [])
		club_geo2[1].relegation()
		club_geo[8] = Club(promu_geo[1].get_nom(), promu_geo[1].get_atq(), promu_geo[1].get_def())
		club_geo[8].historique = list(getattr(promu_geo[1], "historique", None) or [])
		club_geo[8].promotion()
	if promu_geo[2].nom != club_geo[7].nom:
		club_geo2[2] = Club(club_geo[7].get_nom(), club_geo[7].get_atq(), club_geo[7].get_def())
		club_geo2[2].historique = list(getattr(club_geo[7], "historique", None) or [])
		club_geo2[2].relegation()
		club_geo[7] = Club(promu_geo[2].get_nom(), promu_geo[2].get_atq(), promu_geo[2].get_def())
		club_geo[7].promotion()
	club_geo2[0] = Club(club_geo[9].get_nom(), club_geo[9].get_atq(), club_geo[9].get_def())
	club_geo2[0].historique = list(getattr(club_geo[9], "historique", None) or [])
	club_geo2[0].relegation()
	club_geo[9] = Club(promu_geo[0].get_nom(), promu_geo[0].get_atq(), promu_geo[0].get_def())
	club_geo[9].historique = list(getattr(promu_geo[0], "historique", None) or [])
	club_geo[9].promotion()
	new_club_geo = []
	for i in range(10):
		club = Club(club_geo[i].get_nom(), club_geo[i].get_atq(), club_geo[i].get_def())
		club.historique = list(getattr(club_geo[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_geo.append(club)
	new_club_geo2 = []
	for i in range(10):
		club = Club(club_geo2[i].get_nom(), club_geo2[i].get_atq(), club_geo2[i].get_def())
		club.historique = list(getattr(club_geo2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_geo2.append(club)
	print("↓↓↓")
	club_geo = table_league(four_match_league(new_club_geo))
	print(f"Vainqueur Crystalbet Erovnuli Liga {datea}/{dateb} : {club_geo[0].nom} avec {club_geo[0].point}")
	for table_geo in range(len(club_geo)-1):
			print(f"{table_geo+2} - {club_geo[table_geo+1].nom} ({club_geo[table_geo+1].atq}, {club_geo[table_geo+1].defense}) avec {club_geo[table_geo+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_geo[0].nom:
			winners[i].champ += 1
			winners[i].geo += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_geo[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_geo[0].nom:
				winners[i].champ += 1
				winners[i].geo += 1
	for l in range(len(plist)):
		if plist[l].club == club_geo[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_geo[0].nom, "champ", label="Crystalbet Erovnuli Liga", major=False)
	club_geo2 = table_league(four_match_league(new_club_geo2))
	print(f"Vainqueur Crystalbet Erovnuli Liga 2 {datea}/{dateb} : {club_geo2[0].nom} avec {club_geo2[0].point}")
	for table_geo2 in range(len(club_geo2)-1):
			print(f"{table_geo2+2} - {club_geo2[table_geo2+1].nom} ({club_geo2[table_geo2+1].atq}, {club_geo2[table_geo2+1].defense}) avec {club_geo2[table_geo2+1].point}")
	print("↓↓↓")
	promu1 = club_geo2[0]
	promu2 = last_match(club_geo[8], club_geo2[1])
	promu3 = last_match(club_geo[7], club_geo2[2])
	promu_geo = (promu1, promu2, promu3)
	relegated_text_geo = f"Relégués Crystalbet Erovnuli Liga {datea}/{dateb} : {club_geo[9].nom}"
	promotion_text_geo = f"Promu Crystalbet Erovnuli Liga 2 {datea}/{dateb} : {club_geo2[0].nom}"
	if promu_geo[2].nom != club_geo[7].nom:
		relegated_text_geo += f" - {club_geo[7].nom}"
		promotion_text_geo += f" - {promu_geo[2].nom}"
	if promu_geo[1].nom != club_geo[8].nom:
		relegated_text_geo += f" - {club_geo[8].nom}"
		promotion_text_geo += f" - {promu_geo[1].nom}"
	print(relegated_text_geo)
	print(promotion_text_geo)
	return club_geo, club_geo2, promu_geo, winners, plist

def process_league_irn(club_irn, club_irn2, promu_irn, winners, plist, clist, datea, dateb):
	if promu_irn[1].nom != club_irn[10].nom:
		club_irn2[1] = Club(club_irn[10].get_nom(), club_irn[10].get_atq(), club_irn[10].get_def())
		club_irn2[1].historique = list(getattr(club_irn[10], "historique", None) or [])
		club_irn2[1].relegation()
		club_irn[10] = Club(promu_irn[1].get_nom(), promu_irn[1].get_atq(), promu_irn[1].get_def())
		club_irn[10].historique = list(getattr(promu_irn[1], "historique", None) or [])
		club_irn[10].promotion()
	club_irn2[0] = Club(club_irn[11].get_nom(), club_irn[11].get_atq(), club_irn[11].get_def())
	club_irn2[0].historique = list(getattr(club_irn[11], "historique", None) or [])
	club_irn2[0].relegation()
	club_irn[11] = Club(promu_irn[0].get_nom(), promu_irn[0].get_atq(), promu_irn[0].get_def())
	club_irn[11].historique = list(getattr(promu_irn[0], "historique", None) or [])
	club_irn[11].promotion()
	new_club_irn = []
	for i in range(12):
		club = Club(club_irn[i].get_nom(), club_irn[i].get_atq(), club_irn[i].get_def())
		club.historique = list(getattr(club_irn[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_irn.append(club)
	new_club_irn2 = []
	for i in range(12):
		club = Club(club_irn2[i].get_nom(), club_irn2[i].get_atq(), club_irn2[i].get_def())
		club.historique = list(getattr(club_irn2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_irn2.append(club)
	print("↓↓↓")
	club_irn = cssl_league(table_league(three_match_league(new_club_irn)))
	print(f"Vainqueur NIFL Premiership {datea}/{dateb} : {club_irn[0].nom} avec {club_irn[0].point}")
	for table_irn in range(len(club_irn)-1):
			print(f"{table_irn+2} - {club_irn[table_irn+1].nom} ({club_irn[table_irn+1].atq}, {club_irn[table_irn+1].defense}) avec {club_irn[table_irn+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_irn[0].nom:
			winners[i].champ += 1
			winners[i].irn += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_irn[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_irn[0].nom:
				winners[i].champ += 1
				winners[i].irn += 1
	for l in range(len(plist)):
		if plist[l].club == club_irn[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_irn[0].nom, "champ", label="NIFL Premiership", major=False)
	club_irn2 = cssl_league(table_league(three_match_league(new_club_irn2)))
	print(f"Vainqueur NIFL Championship {datea}/{dateb} : {club_irn2[0].nom} avec {club_irn2[0].point}")
	for table_irn2 in range(len(club_irn2)-1):
			print(f"{table_irn2+2} - {club_irn2[table_irn2+1].nom} ({club_irn2[table_irn2+1].atq}, {club_irn2[table_irn2+1].defense}) avec {club_irn2[table_irn2+1].point}")
	print("↓↓↓")
	promu1 = club_irn2[0]
	promu2 = last_match(club_irn[10], club_irn2[1])
	promu_irn = (promu1, promu2)
	relegated_text_irn = f"Relégués NIFL Premiership {datea}/{dateb} : {club_irn[11].nom}"
	promotion_text_irn = f"Promu NIFL Championship {datea}/{dateb} : {club_irn2[0].nom}"
	if promu_irn[1].nom != club_irn[10].nom:
		relegated_text_irn += f" - {club_irn[10].nom}"
		promotion_text_irn += f" - {promu_irn[1].nom}"
	print(relegated_text_irn)
	print(promotion_text_irn)
	return club_irn, club_irn2, promu_irn, winners, plist

def process_league_lun(club_lun, club_lun2, promu_lun, winners, plist, clist, datea, dateb):
	if promu_lun[1].nom != club_lun[8].nom:
		club_lun2[1] = Club(club_lun[8].get_nom(), club_lun[8].get_atq(), club_lun[8].get_def())
		club_lun2[1].historique = list(getattr(club_lun[8], "historique", None) or [])
		club_lun2[1].relegation()
		club_lun[8] = Club(promu_lun[1].get_nom(), promu_lun[1].get_atq(), promu_lun[1].get_def())
		club_lun[8].historique = list(getattr(promu_lun[1], "historique", None) or [])
		club_lun[8].promotion()
	club_lun2[0] = Club(club_lun[9].get_nom(), club_lun[9].get_atq(), club_lun[9].get_def())
	club_lun2[0].historique = list(getattr(club_lun[9], "historique", None) or [])
	club_lun2[0].relegation()
	club_lun[9] = Club(promu_lun[0].get_nom(), promu_lun[0].get_atq(), promu_lun[0].get_def())
	club_lun[9].historique = list(getattr(promu_lun[0], "historique", None) or [])
	club_lun[9].promotion()
	new_club_lun = []
	for i in range(10):
		club = Club(club_lun[i].get_nom(), club_lun[i].get_atq(), club_lun[i].get_def())
		club.historique = list(getattr(club_lun[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_lun.append(club)
	new_club_lun2 = []
	for i in range(16):
		club = Club(club_lun2[i].get_nom(), club_lun2[i].get_atq(), club_lun2[i].get_def())
		club.historique = list(getattr(club_lun2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_lun2.append(club)
	print("↓↓↓")
	club_lun = table_league(four_match_league(new_club_lun))
	print(f"Vainqueur A Lyga {datea}/{dateb} : {club_lun[0].nom} avec {club_lun[0].point}")
	for table_lun in range(len(club_lun)-1):
			print(f"{table_lun+2} - {club_lun[table_lun+1].nom} ({club_lun[table_lun+1].atq}, {club_lun[table_lun+1].defense}) avec {club_lun[table_lun+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_lun[0].nom:
			winners[i].champ += 1
			winners[i].lun += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_lun[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_lun[0].nom:
				winners[i].champ += 1
				winners[i].lun += 1
	for l in range(len(plist)):
		if plist[l].club == club_lun[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_lun[0].nom, "champ", label="A Lyga", major=False)
	club_lun2 = table_league(classic_league(new_club_lun2))
	print(f"Vainqueur I Lyga {datea}/{dateb} : {club_lun2[0].nom} avec {club_lun2[0].point}")
	for table_lun2 in range(len(club_lun2)-1):
			print(f"{table_lun2+2} - {club_lun2[table_lun2+1].nom} ({club_lun2[table_lun2+1].atq}, {club_lun2[table_lun2+1].defense}) avec {club_lun2[table_lun2+1].point}")
	print("↓↓↓")
	promu1 = club_lun2[0]
	promu2 = last_match(club_lun[8], club_lun2[1])
	promu_lun = (promu1, promu2)
	relegated_text_lun = f"Relégués A Lyga {datea}/{dateb} : {club_lun[9].nom}"
	promotion_text_lun = f"Promu I Lyga {datea}/{dateb} : {club_lun2[0].nom}"
	if promu_lun[1].nom != club_lun[8].nom:
		relegated_text_lun += f" - {club_lun[8].nom}"
		promotion_text_lun += f" - {promu_lun[1].nom}"
	print(relegated_text_lun)
	print(promotion_text_lun)
	return club_lun, club_lun2, promu_lun, winners, plist

def process_league_est(club_est, club_est2, promu_est, winners, plist, clist, datea, dateb):
	if promu_est[1].nom != club_est[8].nom:
		club_est2[1] = Club(club_est[8].get_nom(), club_est[8].get_atq(), club_est[8].get_def())
		club_est2[1].historique = list(getattr(club_est[8], "historique", None) or [])
		club_est2[1].relegation()
		club_est[8] = Club(promu_est[1].get_nom(), promu_est[1].get_atq(), promu_est[1].get_def())
		club_est[8].historique = list(getattr(promu_est[1], "historique", None) or [])
		club_est[8].promotion()
	club_est2[0] = Club(club_est[9].get_nom(), club_est[9].get_atq(), club_est[9].get_def())
	club_est2[0].historique = list(getattr(club_est[9], "historique", None) or [])
	club_est2[0].relegation()
	club_est[9] = Club(promu_est[0].get_nom(), promu_est[0].get_atq(), promu_est[0].get_def())
	club_est[9].historique = list(getattr(promu_est[0], "historique", None) or [])
	club_est[9].promotion()
	new_club_est = []
	for i in range(10):
		club = Club(club_est[i].get_nom(), club_est[i].get_atq(), club_est[i].get_def())
		club.historique = list(getattr(club_est[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_est.append(club)
	new_club_est2 = []
	for i in range(10):
		club = Club(club_est2[i].get_nom(), club_est2[i].get_atq(), club_est2[i].get_def())
		club.historique = list(getattr(club_est2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_est2.append(club)
	print("↓↓↓")
	club_est = table_league(four_match_league(new_club_est))
	print(f"Vainqueur Meistriliiga {datea}/{dateb} : {club_est[0].nom} avec {club_est[0].point}")
	for table_est in range(len(club_est)-1):
			print(f"{table_est+2} - {club_est[table_est+1].nom} ({club_est[table_est+1].atq}, {club_est[table_est+1].defense}) avec {club_est[table_est+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_est[0].nom:
			winners[i].champ += 1
			winners[i].est += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_est[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_est[0].nom:
				winners[i].champ += 1
				winners[i].est += 1
	for l in range(len(plist)):
		if plist[l].club == club_est[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_est[0].nom, "champ", label="Meistriliiga", major=False)
	club_est2 = table_league(four_match_league(new_club_est2))
	print(f"Vainqueur Esiliiga {datea}/{dateb} : {club_est2[0].nom} avec {club_est2[0].point}")
	for table_est2 in range(len(club_est2)-1):
			print(f"{table_est2+2} - {club_est2[table_est2+1].nom} ({club_est2[table_est2+1].atq}, {club_est2[table_est2+1].defense}) avec {club_est2[table_est2+1].point}")
	print("↓↓↓")
	promu1 = club_est2[0]
	promu2 = last_match(club_est[8], club_est2[1])
	promu_est = (promu1, promu2)
	relegated_text_est = f"Relégués Meistriliiga {datea}/{dateb} : {club_est[9].nom}"
	promotion_text_est = f"Promu Esiliiga {datea}/{dateb} : {club_est2[0].nom}"
	if promu_est[1].nom != club_est[8].nom:
		relegated_text_est += f" - {club_est[8].nom}"
		promotion_text_est += f" - {promu_est[1].nom}"
	print(relegated_text_est)
	print(promotion_text_est)
	return club_est, club_est2, promu_est, winners, plist
