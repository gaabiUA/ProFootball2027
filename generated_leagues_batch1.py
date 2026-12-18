# -*- coding: utf-8 -*-
"""
generated_leagues_batch1.py — Lot 1 : 20 championnats à promotion/relégation
directe (Turquie, Grèce, Pologne, Danemark, Autriche, Israël, Croatie,
Azerbaïdjan, Hongrie, Chypre, Kazakhstan, Îles Féroé, Bosnie-Herzegovine,
Luxembourg, Moldavie, Islande, Malte, Pays de Galles, Saint-Marin, Gibraltar).

Ce fichier est GÉNÉRÉ automatiquement à partir du saison.py original par un
script d'extraction (voir chantier de refactoring). Le corps de chaque
fonction process_league_XX est repris VERBATIM du bloc pays d'origine (promotion/
relégation + mercato + classement + trophée + calcul des promus la saison
suivante) : seule la découpe en fonction change, la logique est identique.
Le mercato + supercoupe + coupe(s) + équipe-type restent gérés par le
moteur partagé (domestic_engine.py) pour éviter la duplication.
"""

from competition import *
from table import *
from all_infos import *
from domestic_engine import DivisionCfg, CupCfg, LeagueCfg, _credit_coach
import regionalliga_at   # v12.16.0 : Regionalliga autrichienne (3e division)

CFG_SL = LeagueCfg(
	country="Turquie", prefix="sl",
	divisions=[DivisionCfg("sl", 0, None, "Trendyol SüperLig")],
	cups=[CupCfg("sl_cup", "la Türk Kupasi", ('sl', 'sl2'))],
	has_super_cup=True, super_cup_label='la Supercoupe de Turquie',
	trophy_attr="sl", featured_division="sl",
)

CFG_SLG = LeagueCfg(
	country="Grèce", prefix="slg",
	divisions=[DivisionCfg("slg", 0, None, "Super League")],
	cups=[CupCfg("slg_cup", "la Coupe de Grèce", ('slg', 'slg2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="slg", featured_division="slg",
)

CFG_EK = LeagueCfg(
	country="Pologne", prefix="ek",
	divisions=[DivisionCfg("ek", 0, None, "Ekstraklasa")],
	cups=[CupCfg("ek_cup", "la Puchar Polski", ('ek', 'ek2'))],
	has_super_cup=True, super_cup_label='la Superpuchar Polski',
	trophy_attr="ek", featured_division="ek",
)

CFG_SLD = LeagueCfg(
	country="Danemark", prefix="sld",
	divisions=[DivisionCfg("sld", 0, None, "3F Superliga")],
	cups=[CupCfg("sld_cup", "la DBU Pokalen", ('sld', 'sld2', 'sld3'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="sld", featured_division="sld",
)

CFG_BA = LeagueCfg(
	country="Autriche", prefix="ba",
	divisions=[DivisionCfg("ba", 0, None, "Admiral Bundesliga")],
	# v12.16.0 : + 'ba3' (Regionalliga) : seuls les CUP_REGIONALLIGA_SLOTS premiers de la Regionalliga entrent (cf. saison.py)
	cups=[CupCfg("ba_cup", "la OFB Cup", ('ba', 'ba2', 'ba3'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="ba", featured_division="ba",
)

CFG_PLIS = LeagueCfg(
	country="Israël", prefix="plis",
	divisions=[DivisionCfg("plis", 0, None, "Ligat Haal")],
	cups=[CupCfg("plis_cup", "la State Cup", ('plis', 'plis2')), CupCfg("plis_lcup", "la Toto Cuo", ('plis',))],
	has_super_cup=True, super_cup_label='la Supercoupe Israël',
	trophy_attr="plis", featured_division="plis",
)

CFG_HNL = LeagueCfg(
	country="Croatie", prefix="hnl",
	divisions=[DivisionCfg("hnl", 0, None, "HNL")],
	cups=[CupCfg("hnl_cup", "la Coupe de Croatie", ('hnl', 'hnl2', 'hnl3'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="hnl", featured_division="hnl",
)

CFG_AZ = LeagueCfg(
	country="Azerbaïdjan", prefix="az",
	divisions=[DivisionCfg("az", 0, None, "Premyer Liqası")],
	cups=[CupCfg("az_cup", "la Coupe d'Azerbaïdjan", ('az', 'az2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="az", featured_division="az",
)

CFG_OTP = LeagueCfg(
	country="Hongrie", prefix="otp",
	divisions=[DivisionCfg("otp", 0, None, "OTP Bank Liga")],
	cups=[CupCfg("otp_cup", "la Mol Hagyar Kupa", ('otp', 'otp2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="otp", featured_division="otp",
)

CFG_CL = LeagueCfg(
	country="Chypre", prefix="cl",
	divisions=[DivisionCfg("cl", 0, None, "Cyprus League")],
	cups=[CupCfg("cl_cup", "la Coupe de Chypre", ('cl', 'cl2'))],
	has_super_cup=True, super_cup_label='la Super Coupe de Chypre',
	trophy_attr="cl", featured_division="cl",
)

CFG_KAZ = LeagueCfg(
	country="Kazakhstan", prefix="kaz",
	divisions=[DivisionCfg("kaz", 0, None, "Premer Ligasy")],
	cups=[CupCfg("kaz_cup", "la Coupe du Kazakhstan", ('kaz', 'kaz2'))],
	has_super_cup=True, super_cup_label='la Supercoupe du Kazakhstan',
	trophy_attr="kaz", featured_division="kaz",
)

CFG_ILF = LeagueCfg(
	country="Îles Féroé", prefix="ilf",
	divisions=[DivisionCfg("ilf", 0, None, "Betrideildin")],
	cups=[CupCfg("ilf_cup", "la Coupe des Îles Féroé", ('ilf', 'ilf2'))],
	has_super_cup=True, super_cup_label='la Supercoupe des Îles Féroé',
	trophy_attr="ilf", featured_division="ilf",
)

CFG_BOH = LeagueCfg(
	country="Bosnie-Herzegovine", prefix="boh",
	divisions=[DivisionCfg("boh", 0, None, "WWIN Liga BiH")],
	cups=[CupCfg("boh_cup", "la Coupe de Bosnie-Herzégovine", ('boh', 'boh2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="boh", featured_division="boh",
)

CFG_BGL = LeagueCfg(
	country="Luxembourg", prefix="bgl",
	divisions=[DivisionCfg("bgl", 0, None, "BGL Ligue")],
	cups=[CupCfg("bgl_cup", "la Coupe du Luxembourg", ('bgl',))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="bgl", featured_division="bgl",
)

CFG_MOL = LeagueCfg(
	country="Moldavie", prefix="mol",
	divisions=[DivisionCfg("mol", 0, None, "FMF Superliga")],
	cups=[CupCfg("mol_cup", "la Coupe de Moldavie", ('mol', 'mol2'))],
	has_super_cup=True, super_cup_label='la Supercoupe de Moldavie',
	trophy_attr="mol", featured_division="mol",
)

CFG_VL = LeagueCfg(
	country="Islande", prefix="vl",
	divisions=[DivisionCfg("vl", 0, None, "Besta deild karla")],
	cups=[CupCfg("vl_cup", "la Fotbolti.net Cup", ('vl', 'vl2'))],
	has_super_cup=True, super_cup_label='la Supercoupe Islande',
	trophy_attr="vl", featured_division="vl",
)

CFG_MAL = LeagueCfg(
	country="Malte", prefix="mal",
	divisions=[DivisionCfg("mal", 0, None, "Malta Premier League")],
	cups=[CupCfg("mal_cup", "la BOV Challenge Cup", ('mal', 'mal2'))],
	has_super_cup=True, super_cup_label='la SuperCoupe de Malte',
	trophy_attr="mal", featured_division="mal",
)

CFG_CP = LeagueCfg(
	country="Pays de Galles", prefix="cp",
	divisions=[DivisionCfg("cp", 0, None, "Cymru Premier")],
	cups=[CupCfg("cp_cup", "la FAW Welsh Cup", ('cp', 'cp2'))],
	has_super_cup=False, super_cup_label=None,
	trophy_attr="cp", featured_division="cp",
)

CFG_SAMA = LeagueCfg(
	country="Saint-Marin", prefix="sama",
	divisions=[DivisionCfg("sama", 0, None, "Campionato Sammarinese")],
	cups=[CupCfg("sama_cup", "la Coppa Titano", ('sama',))],
	has_super_cup=True, super_cup_label='la SuperCoupe de Saint-Marin',
	trophy_attr="sama", featured_division="sama",
)

CFG_NLG = LeagueCfg(
	country="Gibraltar", prefix="nlg",
	divisions=[DivisionCfg("nlg", 0, None, "National Cup")],
	cups=[CupCfg("nlg_cup", "la Gibraltar Cup", ('nlg',))],
	has_super_cup=True, super_cup_label='la Gibraltar SuperCup',
	trophy_attr="nlg", featured_division="nlg",
)

def process_league_sl(club_sl, club_sl2, promu_sl, winners, plist, clist, datea, dateb):
	for i in range(len(club_sl2)):
		if club_sl2[i].nom == promu_sl[3].nom:
			club_sl2[i] = Club(club_sl[15].get_nom(), club_sl[15].get_atq(), club_sl[15].get_def())
			club_sl2[i].historique = list(getattr(club_sl[15], "historique", None) or [])
			club_sl2[i].relegation()
	club_sl[15] = Club(promu_sl[3].get_nom(), promu_sl[3].get_atq(), promu_sl[3].get_def())
	club_sl[15].historique = list(getattr(promu_sl[3], "historique", None) or [])
	club_sl[15].promotion()
	club_sl2[2] = Club(club_sl[18].get_nom(), club_sl[18].get_atq(), club_sl[18].get_def())
	club_sl2[2].historique = list(getattr(club_sl[18], "historique", None) or [])
	club_sl2[2].relegation()
	club_sl[18] = Club(promu_sl[2].get_nom(), promu_sl[2].get_atq(), promu_sl[2].get_def())
	club_sl[18].historique = list(getattr(promu_sl[2], "historique", None) or [])
	club_sl[18].promotion()
	club_sl2[1] = Club(club_sl[17].get_nom(), club_sl[17].get_atq(), club_sl[17].get_def())
	club_sl2[1].historique = list(getattr(club_sl[17], "historique", None) or [])
	club_sl2[1].relegation()
	club_sl[17] = Club(promu_sl[1].get_nom(), promu_sl[1].get_atq(), promu_sl[1].get_def())
	club_sl[17].historique = list(getattr(promu_sl[1], "historique", None) or [])
	club_sl[17].promotion()
	club_sl2[0] = Club(club_sl[16].get_nom(), club_sl[16].get_atq(), club_sl[16].get_def())
	club_sl2[0].historique = list(getattr(club_sl[16], "historique", None) or [])
	club_sl2[0].relegation()
	club_sl[16] = Club(promu_sl[0].get_nom(), promu_sl[0].get_atq(), promu_sl[0].get_def())
	club_sl[16].historique = list(getattr(promu_sl[0], "historique", None) or [])
	club_sl[16].promotion()
	new_club_sl = []
	for i in range(19):
		club = Club(club_sl[i].get_nom(), club_sl[i].get_atq(), club_sl[i].get_def())
		club.historique = list(getattr(club_sl[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_sl.append(club)
	new_club_sl2 = []
	for i in range(20):
		club = Club(club_sl2[i].get_nom(), club_sl2[i].get_atq(), club_sl2[i].get_def())
		club.historique = list(getattr(club_sl2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_sl2.append(club)
	print("↓↓↓")
	club_sl = table_league(classic_league(new_club_sl))
	print(f"Vainqueur Trendyol SüperLig {datea}/{dateb} : {club_sl[0].nom} avec {club_sl[0].point}")
	for table_sl in range(len(club_sl)-1):
			print(f"{table_sl+2} - {club_sl[table_sl+1].nom} ({club_sl[table_sl+1].atq}, {club_sl[table_sl+1].defense}) avec {club_sl[table_sl+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_sl[0].nom:
			winners[i].champ += 1
			winners[i].sl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_sl[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_sl[0].nom:
				winners[i].champ += 1
				winners[i].sl += 1
	for l in range(len(plist)):
		if plist[l].club == club_sl[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_sl[0].nom, "champ", label="Trendyol SüperLig", major=False)
	club_sl2 = table_league(classic_league(new_club_sl2))
	print(f"Vainqueur Trendyol 1.Lig {datea}/{dateb} : {club_sl2[0].nom} avec {club_sl2[0].point}")
	for table_sl2 in range(len(club_sl2)-1):
			print(f"{table_sl2+2} - {club_sl2[table_sl2+1].nom} ({club_sl2[table_sl2+1].atq}, {club_sl2[table_sl2+1].defense}) avec {club_sl2[table_sl2+1].point}")
	print("↓↓↓")
	promu1 = club_sl2[0]
	promu2 = club_sl2[1]
	promu3 = club_sl2[2]
	promu4 = last_match(last_match(club_sl2[3],club_sl2[5]),last_match(club_sl2[4],club_sl2[6]))
	promu_sl = (promu1, promu2, promu3, promu4)
	print(f"Relégués Trendyol SüperLig {datea}/{dateb} : {club_sl[15].nom} - {club_sl[16].nom} - {club_sl[17].nom} - {club_sl[18].nom}")
	print(f"Promu Trendyol 1.Lig {datea}/{dateb} : {promu_sl[0].nom} - {promu_sl[1].nom} - {promu_sl[2].nom} - {promu_sl[3].nom}")
	return club_sl, club_sl2, promu_sl, winners, plist

def process_league_slg(club_slg, club_slg2, promu_slg, winners, plist, clist, datea, dateb):
	club_slg2[0] = Club(club_slg[13].get_nom(), club_slg[13].get_atq(), club_slg[13].get_def())
	club_slg2[0].historique = list(getattr(club_slg[13], "historique", None) or [])
	club_slg2[0].relegation()
	club_slg[13] = Club(promu_slg[0].get_nom(), promu_slg[0].get_atq(), promu_slg[0].get_def())
	club_slg[13].historique = list(getattr(promu_slg[0], "historique", None) or [])
	club_slg[13].promotion()
	club_slg2[1] = Club(club_slg[12].get_nom(), club_slg[12].get_atq(), club_slg[12].get_def())
	club_slg2[1].historique = list(getattr(club_slg[12], "historique", None) or [])
	club_slg2[1].relegation()
	club_slg[12] = Club(promu_slg[1].get_nom(), promu_slg[1].get_atq(), promu_slg[1].get_def())
	club_slg[12].historique = list(getattr(promu_slg[1], "historique", None) or [])
	club_slg[12].promotion()
	new_club_slg = []
	for i in range(14):
		club = Club(club_slg[i].get_nom(), club_slg[i].get_atq(), club_slg[i].get_def())
		club.historique = list(getattr(club_slg[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_slg.append(club)
	new_club_slg2 = []
	for i in range(20):
		club = Club(club_slg2[i].get_nom(), club_slg2[i].get_atq(), club_slg2[i].get_def())
		club.historique = list(getattr(club_slg2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_slg2.append(club)
	print("↓↓↓")
	club_slg = super_league(table_league(classic_league(new_club_slg)))
	print(f"Vainqueur Super League {datea}/{dateb} : {club_slg[0].nom} avec {club_slg[0].point}")
	for table_slg in range(len(club_slg)-1):
			print(f"{table_slg+2} - {club_slg[table_slg+1].nom} ({club_slg[table_slg+1].atq}, {club_slg[table_slg+1].defense}) avec {club_slg[table_slg+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_slg[0].nom:
			winners[i].champ += 1
			winners[i].slg += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_slg[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_slg[0].nom:
				winners[i].champ += 1
				winners[i].slg += 1
	for l in range(len(plist)):
		if plist[l].club == club_slg[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_slg[0].nom, "champ", label="Super League", major=False)
	club_slg2 = super_league2(new_club_slg2)
	print(f"Vainqueur Super League 2 {datea}/{dateb} : {club_slg2[0].nom} avec {club_slg2[0].point}")
	for table_slg2 in range(len(club_slg2)-1):
			print(f"{table_slg2+2} - {club_slg2[table_slg2+1].nom} ({club_slg2[table_slg2+1].atq}, {club_slg2[table_slg2+1].defense}) avec {club_slg2[table_slg2+1].point}")
	print("↓↓↓")
	promu1 = club_slg2[0]
	promu2 = club_slg2[1]
	promu_slg = (promu1, promu2)
	print(f"Relégués Super League {datea}/{dateb} : {club_slg[13].nom} - {club_slg[12].nom}")
	print(f"Promu Super League 2 {datea}/{dateb} : {promu_slg[0].nom} - {promu_slg[1].nom}")
	return club_slg, club_slg2, promu_slg, winners, plist

def process_league_ek(club_ek, club_ek2, promu_ek, winners, plist, clist, datea, dateb):
	for i in range(len(club_ek2)):
		if club_ek2[i].nom == promu_ek[2].nom:
			club_ek2[i] = Club(club_ek[15].get_nom(), club_ek[15].get_atq(), club_ek[15].get_def())
			club_ek2[i].historique = list(getattr(club_ek[15], "historique", None) or [])
			club_ek2[i].relegation()
	club_ek[15] = Club(promu_ek[2].get_nom(), promu_ek[2].get_atq(), promu_ek[2].get_def())
	club_ek[15].historique = list(getattr(promu_ek[2], "historique", None) or [])
	club_ek[15].promotion()
	club_ek2[0] = Club(club_ek[17].get_nom(), club_ek[17].get_atq(), club_ek[17].get_def())
	club_ek2[0].historique = list(getattr(club_ek[17], "historique", None) or [])
	club_ek2[0].relegation()
	club_ek[17] = Club(promu_ek[0].get_nom(), promu_ek[0].get_atq(), promu_ek[0].get_def())
	club_ek[17].historique = list(getattr(promu_ek[0], "historique", None) or [])
	club_ek[17].promotion()
	club_ek2[1] = Club(club_ek[16].get_nom(), club_ek[16].get_atq(), club_ek[16].get_def())
	club_ek2[1].historique = list(getattr(club_ek[16], "historique", None) or [])
	club_ek2[1].relegation()
	club_ek[16] = Club(promu_ek[1].get_nom(), promu_ek[1].get_atq(), promu_ek[1].get_def())
	club_ek[16].historique = list(getattr(promu_ek[1], "historique", None) or [])
	club_ek[16].promotion()
	new_club_ek = []
	for i in range(18):
		club = Club(club_ek[i].get_nom(), club_ek[i].get_atq(), club_ek[i].get_def())
		club.historique = list(getattr(club_ek[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_ek.append(club)
	new_club_ek2 = []
	for i in range(18):
		club = Club(club_ek2[i].get_nom(), club_ek2[i].get_atq(), club_ek2[i].get_def())
		club.historique = list(getattr(club_ek2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_ek2.append(club)
	print("↓↓↓")
	club_ek = table_league(classic_league(new_club_ek))
	print(f"Vainqueur Ekstraklasa {datea}/{dateb} : {club_ek[0].nom} avec {club_ek[0].point}")
	for table_ek in range(len(club_ek)-1):
			print(f"{table_ek+2} - {club_ek[table_ek+1].nom} ({club_ek[table_ek+1].atq}, {club_ek[table_ek+1].defense}) avec {club_ek[table_ek+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_ek[0].nom:
			winners[i].champ += 1
			winners[i].ek += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_ek[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_ek[0].nom:
				winners[i].champ += 1
				winners[i].ek += 1
	for l in range(len(plist)):
		if plist[l].club == club_ek[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_ek[0].nom, "champ", label="Ekstraklasa", major=False)
	club_ek2 = table_league(classic_league(new_club_ek2))
	print(f"Vainqueur I liga {datea}/{dateb} : {club_ek2[0].nom} avec {club_ek2[0].point}")
	for table_ek2 in range(len(club_ek2)-1):
			print(f"{table_ek2+2} - {club_ek2[table_ek2+1].nom} ({club_ek2[table_ek2+1].atq}, {club_ek2[table_ek2+1].defense}) avec {club_ek2[table_ek2+1].point}")
	print("↓↓↓")
	promu1 = club_ek2[0]
	promu2 = club_ek2[1]
	promu3 = last_match(last_match(club_ek2[2], club_ek2[5]), last_match(club_ek2[3], club_ek2[4]))
	promu_ek = (promu1, promu2, promu3)
	relegated_text_ek = f"Relégués Ekstraklasa {datea}/{dateb} : {club_ek[17].nom} - {club_ek[16].nom} - {club_ek[15].nom}"
	promotion_text_ek = f"Promu I liga {datea}/{dateb} : {club_ek2[0].nom} - {club_ek2[1].nom} - {promu_ek[2].nom}"
	print(relegated_text_ek)
	print(promotion_text_ek)
	return club_ek, club_ek2, promu_ek, winners, plist

def process_league_sld(club_sld, club_sld2, club_sld3, promu_sld, promu_sld2, winners, plist, clist, datea, dateb):
	# 3F Superliga <-> Betinia Liga : 2 relégués / 2 promus (échange direct).
	# Relégués D2 -> D3 mémorisés AVANT toute modification : ce sont les 2 derniers de Betinia Liga (indices 10 et 11), qui ne sont
	# pas touchés par l'échange avec la Superliga (qui ne remplace que les indices 0 et 1 de club_sld2).
	relegues_sld2 = [club_sld2[11], club_sld2[10]]
	club_sld2[0] = Club(club_sld[11].get_nom(), club_sld[11].get_atq(), club_sld[11].get_def())
	club_sld2[0].historique = list(getattr(club_sld[11], "historique", None) or [])
	club_sld2[0].relegation()
	club_sld[11] = Club(promu_sld[0].get_nom(), promu_sld[0].get_atq(), promu_sld[0].get_def())
	club_sld[11].historique = list(getattr(promu_sld[0], "historique", None) or [])
	club_sld[11].promotion()
	club_sld2[1] = Club(club_sld[10].get_nom(), club_sld[10].get_atq(), club_sld[10].get_def())
	club_sld2[1].historique = list(getattr(club_sld[10], "historique", None) or [])
	club_sld2[1].relegation()
	club_sld[10] = Club(promu_sld[1].get_nom(), promu_sld[1].get_atq(), promu_sld[1].get_def())
	club_sld[10].historique = list(getattr(promu_sld[1], "historique", None) or [])
	club_sld[10].promotion()
	# Betinia Liga <-> CampoBet 2. Division : 2 relégués (les 2 derniers de Betinia Liga) échangés contre les 2 promus de la 2. Division
	# (les 2 premiers de la poule de promotion). Chaque promu est retrouvé par son NOM dans club_sld3 : sa case est reprise par le
	# relégué correspondant (même correctif que process_league_hnl / en / jpl).
	for k in range(len(promu_sld2)):
		for i in range(len(club_sld3)):
			if club_sld3[i].nom == promu_sld2[k].nom:
				club_sld3[i] = Club(relegues_sld2[k].get_nom(), relegues_sld2[k].get_atq(), relegues_sld2[k].get_def())
				club_sld3[i].historique = list(getattr(relegues_sld2[k], "historique", None) or [])
				club_sld3[i].relegation()
				break
		club_sld2[11 - k] = Club(promu_sld2[k].get_nom(), promu_sld2[k].get_atq(), promu_sld2[k].get_def())
		club_sld2[11 - k].historique = list(getattr(promu_sld2[k], "historique", None) or [])
		club_sld2[11 - k].promotion()
	new_club_sld = []
	for i in range(12):
		club = Club(club_sld[i].get_nom(), club_sld[i].get_atq(), club_sld[i].get_def())
		club.historique = list(getattr(club_sld[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_sld.append(club)
	new_club_sld2 = []
	for i in range(12):
		club = Club(club_sld2[i].get_nom(), club_sld2[i].get_atq(), club_sld2[i].get_def())
		club.historique = list(getattr(club_sld2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_sld2.append(club)
	new_club_sld3 = []
	for i in range(len(club_sld3)):
		club = Club(club_sld3[i].get_nom(), club_sld3[i].get_atq(), club_sld3[i].get_def())
		club.historique = list(getattr(club_sld3[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_sld3.append(club)
	print("↓↓↓")
	club_sld = ba_league(table_league(classic_league(new_club_sld)))
	print(f"Vainqueur 3F Superliga {datea}/{dateb} : {club_sld[0].nom} avec {club_sld[0].point}")
	for table_sld in range(len(club_sld)-1):
			print(f"{table_sld+2} - {club_sld[table_sld+1].nom} ({club_sld[table_sld+1].atq}, {club_sld[table_sld+1].defense}) avec {club_sld[table_sld+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_sld[0].nom:
			winners[i].champ += 1
			winners[i].sld += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_sld[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_sld[0].nom:
				winners[i].champ += 1
				winners[i].sld += 1
	for l in range(len(plist)):
		if plist[l].club == club_sld[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_sld[0].nom, "champ", label="3F Superliga", major=False)
	club_sld2 = ba_league(table_league(classic_league(new_club_sld2)))
	print(f"Vainqueur Betinia Liga {datea}/{dateb} : {club_sld2[0].nom} avec {club_sld2[0].point}")
	for table_sld2 in range(len(club_sld2)-1):
			print(f"{table_sld2+2} - {club_sld2[table_sld2+1].nom} ({club_sld2[table_sld2+1].atq}, {club_sld2[table_sld2+1].defense}) avec {club_sld2[table_sld2+1].point}")
	print("↓↓↓")
	# CampoBet 2. Division : même format que la Superliga et la Betinia Liga (22 journées, puis poule de promotion / poule de relégation).
	club_sld3 = ba_league(table_league(classic_league(new_club_sld3)))
	print(f"Vainqueur CampoBet 2. Division {datea}/{dateb} : {club_sld3[0].nom} avec {club_sld3[0].point}")
	for table_sld3 in range(len(club_sld3)-1):
			print(f"{table_sld3+2} - {club_sld3[table_sld3+1].nom} ({club_sld3[table_sld3+1].atq}, {club_sld3[table_sld3+1].defense}) avec {club_sld3[table_sld3+1].point}")
	print("↓↓↓")
	promu1 = club_sld2[0]
	promu2 = club_sld2[1]
	promu_sld = (promu1, promu2)
	print(f"Relégués 3F Superliga {datea}/{dateb} : {club_sld[11].nom} - {club_sld[10].nom}")
	print(f"Promu Betinia Liga {datea}/{dateb} : {promu_sld[0].nom} - {promu_sld[1].nom}")
	# Promotion CampoBet 2. Division -> Betinia Liga : les 2 premiers de la poule de promotion montent directement.
	promu_sld2 = (club_sld3[0], club_sld3[1])
	print(f"Relégués Betinia Liga {datea}/{dateb} : {club_sld2[11].nom} - {club_sld2[10].nom}")
	print(f"Promu CampoBet 2. Division {datea}/{dateb} : {promu_sld2[0].nom} - {promu_sld2[1].nom}")
	return club_sld, club_sld2, club_sld3, promu_sld, promu_sld2, winners, plist

# v12.16.0 : process_league_ba gère maintenant la Regionalliga (club_ba3, promu_ba2, registre des groupes ba3_regions)
def process_league_ba(club_ba, club_ba2, club_ba3, promu_ba, promu_ba2, ba3_regions, winners, plist, clist, datea, dateb):
	# v12.16.0 : 2.Liga <-> Regionalliga, calculé AVANT l'échange avec la Bundesliga (qui ne touche que l'indice 0 de club_ba2) :
	# les 2 derniers de 2.Liga descendent en Regionalliga, dans le groupe de leur fédération régionale ; les 2 promus du
	# play-off de promotion (promu_ba2, calculés la saison précédente) montent. Les promus sont retrouvés par leur NOM dans
	# club_ba3 : une correction externe (équipes B, reserve_teams.resolve_divisions) a pu changer leur position depuis.
	_releg_ba2 = [club_ba2[-1], club_ba2[-2]]
	_slots_ba3 = regionalliga_at.members_by_slot(
		[c for c in club_ba3 if c.nom not in {p.nom for p in promu_ba2}], ba3_regions)
	for _k, _promu in enumerate(promu_ba2):
		_rel = _releg_ba2[_k]
		_idx = next((i for i in range(len(club_ba3)) if club_ba3[i].nom == _promu.nom), None)
		regionalliga_at.place_relegated(_rel.nom, ba3_regions, _slots_ba3)
		_new3 = Club(_rel.get_nom(), _rel.get_atq(), _rel.get_def())
		_new3.historique = list(getattr(_rel, "historique", None) or [])
		_new3.relegation()
		if _idx is None:
			club_ba3.append(_new3)
		else:
			club_ba3[_idx] = _new3
		_new2 = Club(_promu.get_nom(), _promu.get_atq(), _promu.get_def())
		_new2.historique = list(getattr(_promu, "historique", None) or [])
		_new2.promotion()
		club_ba2[-1 - _k] = _new2
	club_ba2[0] = Club(club_ba[11].get_nom(), club_ba[11].get_atq(), club_ba[11].get_def())
	club_ba2[0].historique = list(getattr(club_ba[11], "historique", None) or [])
	club_ba2[0].relegation()
	club_ba[11] = Club(promu_ba[0].get_nom(), promu_ba[0].get_atq(), promu_ba[0].get_def())
	club_ba[11].historique = list(getattr(promu_ba[0], "historique", None) or [])
	club_ba[11].promotion()
	new_club_ba = []
	for i in range(12):
		club = Club(club_ba[i].get_nom(), club_ba[i].get_atq(), club_ba[i].get_def())
		club.historique = list(getattr(club_ba[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_ba.append(club)
	new_club_ba2 = []
	for i in range(16):
		club = Club(club_ba2[i].get_nom(), club_ba2[i].get_atq(), club_ba2[i].get_def())
		club.historique = list(getattr(club_ba2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_ba2.append(club)
	# v12.16.0 : mercato de la Regionalliga (63 clubs)
	new_club_ba3 = []
	for i in range(len(club_ba3)):
		club = Club(club_ba3[i].get_nom(), club_ba3[i].get_atq(), club_ba3[i].get_def())
		club.historique = list(getattr(club_ba3[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_ba3.append(club)
	print("↓↓↓")
	club_ba = ba_league(table_league(classic_league(new_club_ba)))
	print(f"Vainqueur Admiral Bundesliga {datea}/{dateb} : {club_ba[0].nom} avec {club_ba[0].point}")
	for table_ba in range(len(club_ba)-1):
			print(f"{table_ba+2} - {club_ba[table_ba+1].nom} ({club_ba[table_ba+1].atq}, {club_ba[table_ba+1].defense}) avec {club_ba[table_ba+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_ba[0].nom:
			winners[i].champ += 1
			winners[i].ba += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_ba[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_ba[0].nom:
				winners[i].champ += 1
				winners[i].ba += 1
	for l in range(len(plist)):
		if plist[l].club == club_ba[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_ba[0].nom, "champ", label="Admiral Bundesliga", major=False)
	club_ba2 = table_league(classic_league(new_club_ba2))
	print(f"Vainqueur Admiral 2.Liga {datea}/{dateb} : {club_ba2[0].nom} avec {club_ba2[0].point}")
	for table_ba2 in range(len(club_ba2)-1):
			print(f"{table_ba2+2} - {club_ba2[table_ba2+1].nom} ({club_ba2[table_ba2+1].atq}, {club_ba2[table_ba2+1].defense}) avec {club_ba2[table_ba2+1].point}")
	print("↓↓↓")
	# v12.16.0 : Regionalliga (3e division) : 4 groupes régionaux (Ost / Süd / Nord / West), Süd avec play-offs de
	# promotion et de maintien (points d'automne divisés par 2) ; cf. regionalliga_at.py. Classement fusionné entrelacé
	# (1er de chaque groupe, 2e de chaque groupe...), comme les autres divisions multi-groupes.
	club_ba3, _tables_ba3, _sued_ba3 = regionalliga_at.play_regionalliga(new_club_ba3, ba3_regions)
	regionalliga_at.print_regionalliga(_tables_ba3, _sued_ba3, datea, dateb)
	promu1 = club_ba2[0]
	promu_ba = (promu1,)
	print(f"Relégués Admiral Bundesliga {datea}/{dateb} : {club_ba[11].nom}")
	print(f"Promu Admiral 2.Liga {datea}/{dateb} : {club_ba2[0].nom}")
	# v12.16.0 : play-off de promotion Regionalliga -> 2.Liga (les 4 champions de groupe : Ost - Süd et West - Nord, aller-retour)
	promu_ba2, _champions_ba3 = regionalliga_at.promotion_playoffs(_tables_ba3, club_ba3)
	print(f"Relégués Admiral 2.Liga {datea}/{dateb} : {club_ba2[15].nom} - {club_ba2[14].nom}")
	print(f"Promu Regionalliga {datea}/{dateb} : {promu_ba2[0].nom} - {promu_ba2[1].nom}")
	return club_ba, club_ba2, club_ba3, promu_ba, promu_ba2, ba3_regions, winners, plist

def process_league_plis(club_plis, club_plis2, promu_plis, winners, plist, clist, datea, dateb):
	club_plis2[0] = Club(club_plis[13].get_nom(), club_plis[13].get_atq(), club_plis[13].get_def())
	club_plis2[0].historique = list(getattr(club_plis[13], "historique", None) or [])
	club_plis2[0].relegation()
	club_plis[13] = Club(promu_plis[0].get_nom(), promu_plis[0].get_atq(), promu_plis[0].get_def())
	club_plis[13].historique = list(getattr(promu_plis[0], "historique", None) or [])
	club_plis[13].promotion()
	club_plis2[1] = Club(club_plis[12].get_nom(), club_plis[12].get_atq(), club_plis[12].get_def())
	club_plis2[1].historique = list(getattr(club_plis[12], "historique", None) or [])
	club_plis2[1].relegation()
	club_plis[12] = Club(promu_plis[1].get_nom(), promu_plis[1].get_atq(), promu_plis[1].get_def())
	club_plis[12].historique = list(getattr(promu_plis[1], "historique", None) or [])
	club_plis[12].promotion()
	new_club_plis = []
	for i in range(14):
		club = Club(club_plis[i].get_nom(), club_plis[i].get_atq(), club_plis[i].get_def())
		club.historique = list(getattr(club_plis[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_plis.append(club)
	new_club_plis2 = []
	for i in range(16):
		club = Club(club_plis2[i].get_nom(), club_plis2[i].get_atq(), club_plis2[i].get_def())
		club.historique = list(getattr(club_plis2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_plis2.append(club)
	print("↓↓↓")
	club_plis = super_league(table_league(classic_league(new_club_plis)))
	print(f"Vainqueur Ligat Haal {datea}/{dateb} : {club_plis[0].nom} avec {club_plis[0].point}")
	for table_plis in range(len(club_plis)-1):
			print(f"{table_plis+2} - {club_plis[table_plis+1].nom} ({club_plis[table_plis+1].atq}, {club_plis[table_plis+1].defense}) avec {club_plis[table_plis+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_plis[0].nom:
			winners[i].champ += 1
			winners[i].plis += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_plis[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_plis[0].nom:
				winners[i].champ += 1
				winners[i].plis += 1
	for l in range(len(plist)):
		if plist[l].club == club_plis[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_plis[0].nom, "champ", label="Ligat Haal", major=False)
	club_plis2 = leumit_league(table_league(classic_league(new_club_plis2)))
	print(f"Vainqueur Leumit League {datea}/{dateb} : {club_plis2[0].nom} avec {club_plis2[0].point}")
	for table_plis2 in range(len(club_plis2)-1):
			print(f"{table_plis2+2} - {club_plis2[table_plis2+1].nom} ({club_plis2[table_plis2+1].atq}, {club_plis2[table_plis2+1].defense}) avec {club_plis2[table_plis2+1].point}")
	print("↓↓↓")
	promu1 = club_plis2[0]
	promu2 = club_plis2[1]
	promu_plis = (promu1, promu2)
	print(f"Relégués Ligat Haal {datea}/{dateb} : {club_plis[13].nom} - {club_plis[12].nom}")
	print(f"Promu Leumit League {datea}/{dateb} : {promu_plis[0].nom} - {promu_plis[1].nom}")
	return club_plis, club_plis2, promu_plis, winners, plist

def process_league_hnl(club_hnl, club_hnl2, club_hnl3, promu_hnl, promu_hnl2, winners, plist, clist, datea, dateb):
	# HNL <-> Prva NL : 1 relégué (le dernier de HNL), 1 promu (le champion de
	# Prva NL). Le promu est retrouvé par son NOM (et non plus par l'index 0 en
	# dur) pour rester correct si une correction externe (équipes B) a modifié
	# promu_hnl entre-temps ; repli sur l'index 0 si jamais il est introuvable.
	idx_promu_hnl = next((i for i in range(len(club_hnl2)) if club_hnl2[i].nom == promu_hnl[0].nom), 0)
	# Prva NL <-> Druga NL : 4 relégués (les 4 derniers de Prva NL) échangés
	# contre les 4 promus de Druga NL (échange direct, sans barrage). Les
	# relégués sont mémorisés AVANT toute modification de club_hnl2.
	nb_mvt_hnl2 = len(promu_hnl2)
	debut_releg_hnl2 = len(club_hnl2) - nb_mvt_hnl2
	relegues_hnl2 = [club_hnl2[debut_releg_hnl2 + k] for k in range(nb_mvt_hnl2)]
	club_hnl2[idx_promu_hnl] = Club(club_hnl[9].get_nom(), club_hnl[9].get_atq(), club_hnl[9].get_def())
	club_hnl2[idx_promu_hnl].historique = list(getattr(club_hnl[9], "historique", None) or [])
	club_hnl2[idx_promu_hnl].relegation()
	club_hnl[9] = Club(promu_hnl[0].get_nom(), promu_hnl[0].get_atq(), promu_hnl[0].get_def())
	club_hnl[9].historique = list(getattr(promu_hnl[0], "historique", None) or [])
	club_hnl[9].promotion()
	# Prva NL <-> Druga NL. Chaque promu de Druga NL est retrouvé par son NOM
	# (même correctif que process_league_jpl / liga) : sa place dans le
	# classement précédent n'est pas garantie si un promu a été remplacé.
	for k in range(nb_mvt_hnl2):
		for i in range(len(club_hnl3)):
			if club_hnl3[i].nom == promu_hnl2[k].nom:
				club_hnl3[i] = Club(relegues_hnl2[k].get_nom(), relegues_hnl2[k].get_atq(), relegues_hnl2[k].get_def())
				club_hnl3[i].historique = list(getattr(relegues_hnl2[k], "historique", None) or [])
				club_hnl3[i].relegation()
				break
		club_hnl2[debut_releg_hnl2 + k] = Club(promu_hnl2[k].get_nom(), promu_hnl2[k].get_atq(), promu_hnl2[k].get_def())
		club_hnl2[debut_releg_hnl2 + k].historique = list(getattr(promu_hnl2[k], "historique", None) or [])
		club_hnl2[debut_releg_hnl2 + k].promotion()
	new_club_hnl = []
	for i in range(10):
		club = Club(club_hnl[i].get_nom(), club_hnl[i].get_atq(), club_hnl[i].get_def())
		club.historique = list(getattr(club_hnl[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_hnl.append(club)
	new_club_hnl2 = []
	for i in range(12):
		club = Club(club_hnl2[i].get_nom(), club_hnl2[i].get_atq(), club_hnl2[i].get_def())
		club.historique = list(getattr(club_hnl2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_hnl2.append(club)
	new_club_hnl3 = []
	for i in range(len(club_hnl3)):
		club = Club(club_hnl3[i].get_nom(), club_hnl3[i].get_atq(), club_hnl3[i].get_def())
		club.historique = list(getattr(club_hnl3[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_hnl3.append(club)
	print("↓↓↓")
	club_hnl = table_league(four_match_league(new_club_hnl))
	print(f"Vainqueur HNL {datea}/{dateb} : {club_hnl[0].nom} avec {club_hnl[0].point}")
	for table_hnl in range(len(club_hnl)-1):
			print(f"{table_hnl+2} - {club_hnl[table_hnl+1].nom} ({club_hnl[table_hnl+1].atq}, {club_hnl[table_hnl+1].defense}) avec {club_hnl[table_hnl+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_hnl[0].nom:
			winners[i].champ += 1
			winners[i].hnl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_hnl[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_hnl[0].nom:
				winners[i].champ += 1
				winners[i].hnl += 1
	for l in range(len(plist)):
		if plist[l].club == club_hnl[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_hnl[0].nom, "champ", label="HNL", major=False)
	club_hnl2 = table_league(three_match_league(new_club_hnl2))
	print(f"Vainqueur Prva NL {datea}/{dateb} : {club_hnl2[0].nom} avec {club_hnl2[0].point}")
	for table_hnl2 in range(len(club_hnl2)-1):
			print(f"{table_hnl2+2} - {club_hnl2[table_hnl2+1].nom} ({club_hnl2[table_hnl2+1].atq}, {club_hnl2[table_hnl2+1].defense}) avec {club_hnl2[table_hnl2+1].point}")
	print("↓↓↓")
	# Druga NL : division unique, aller-retour (classement final direct).
	club_hnl3 = table_league(classic_league(new_club_hnl3))
	print(f"Vainqueur Druga NL {datea}/{dateb} : {club_hnl3[0].nom} avec {club_hnl3[0].point}")
	for table_hnl3 in range(len(club_hnl3)-1):
			print(f"{table_hnl3+2} - {club_hnl3[table_hnl3+1].nom} ({club_hnl3[table_hnl3+1].atq}, {club_hnl3[table_hnl3+1].defense}) avec {club_hnl3[table_hnl3+1].point}")
	print("↓↓↓")
	promu1 = club_hnl2[0]
	promu_hnl = [promu1]
	relegated_text_hnl = f"Relégués HNL {datea}/{dateb} : {club_hnl[9].nom}"
	promotion_text_hnl = f"Promu Prva NL {datea}/{dateb} : {club_hnl2[0].nom}"
	print(relegated_text_hnl)
	print(promotion_text_hnl)
	# Promotion Druga NL -> Prva NL : les 4 premiers montent directement.
	promu_hnl2 = [club_hnl3[0], club_hnl3[1], club_hnl3[2], club_hnl3[3]]
	n_releg_hnl2 = len(promu_hnl2)
	relegues_txt = " - ".join(c.nom for c in club_hnl2[-n_releg_hnl2:])
	print(f"Relégués Prva NL {datea}/{dateb} : {relegues_txt}")
	print(f"Promu Druga NL {datea}/{dateb} : {promu_hnl2[0].nom} - {promu_hnl2[1].nom} - {promu_hnl2[2].nom} - {promu_hnl2[3].nom}")
	return club_hnl, club_hnl2, club_hnl3, promu_hnl, promu_hnl2, winners, plist

def process_league_az(club_az, club_az2, promu_az, winners, plist, clist, datea, dateb):
	club_az2[0] = Club(club_az[9].get_nom(), club_az[9].get_atq(), club_az[9].get_def())
	club_az2[0].historique = list(getattr(club_az[9], "historique", None) or [])
	club_az2[0].relegation()
	club_az[9] = Club(promu_az[0].get_nom(), promu_az[0].get_atq(), promu_az[0].get_def())
	club_az[9].historique = list(getattr(promu_az[0], "historique", None) or [])
	club_az[9].promotion()
	new_club_az = []
	for i in range(10):
		club = Club(club_az[i].get_nom(), club_az[i].get_atq(), club_az[i].get_def())
		club.historique = list(getattr(club_az[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_az.append(club)
	new_club_az2 = []
	for i in range(10):
		club = Club(club_az2[i].get_nom(), club_az2[i].get_atq(), club_az2[i].get_def())
		club.historique = list(getattr(club_az2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_az2.append(club)
	print("↓↓↓")
	club_az = table_league(four_match_league(new_club_az))
	print(f"Vainqueur Premyer Liqası {datea}/{dateb} : {club_az[0].nom} avec {club_az[0].point}")
	for table_az in range(len(club_az)-1):
			print(f"{table_az+2} - {club_az[table_az+1].nom} ({club_az[table_az+1].atq}, {club_az[table_az+1].defense}) avec {club_az[table_az+1].point}")
	print("↓↓↓")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_az[0].nom:
			winners[i].champ += 1
			winners[i].az += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_az[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_az[0].nom:
				winners[i].champ += 1
				winners[i].az += 1
	for l in range(len(plist)):
		if plist[l].club == club_az[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_az[0].nom, "champ", label="Premyer Liqası", major=False)
	club_az2 = table_league(three_match_league(new_club_az2))
	print(f"Vainqueur I Liqa {datea}/{dateb} : {club_az2[0].nom} avec {club_az2[0].point}")
	for table_az2 in range(len(club_az2)-1):
			print(f"{table_az2+2} - {club_az2[table_az2+1].nom} ({club_az2[table_az2+1].atq}, {club_az2[table_az2+1].defense}) avec {club_az2[table_az2+1].point}")
	print("↓↓↓")
	promu1 = club_az2[0]
	promu_az = (promu1,)
	relegated_text_az = f"Relégués Premyer Liqası {datea}/{dateb} : {club_az[9].nom}"
	promotion_text_az = f"Promu I Liqa {datea}/{dateb} : {club_az2[0].nom}"
	print(relegated_text_az)
	print(promotion_text_az)
	return club_az, club_az2, promu_az, winners, plist

def process_league_otp(club_otp, club_otp2, promu_otp, winners, plist, clist, datea, dateb):
	club_otp2[0] = Club(club_otp[11].get_nom(), club_otp[11].get_atq(), club_otp[11].get_def())
	club_otp2[0].historique = list(getattr(club_otp[11], "historique", None) or [])
	club_otp2[0].relegation()
	club_otp[11] = Club(promu_otp[0].get_nom(), promu_otp[0].get_atq(), promu_otp[0].get_def())
	club_otp[11].historique = list(getattr(promu_otp[0], "historique", None) or [])
	club_otp[11].promotion()
	club_otp2[1] = Club(club_otp[10].get_nom(), club_otp[10].get_atq(), club_otp[10].get_def())
	club_otp2[1].historique = list(getattr(club_otp[10], "historique", None) or [])
	club_otp2[1].relegation()
	club_otp[10] = Club(promu_otp[1].get_nom(), promu_otp[1].get_atq(), promu_otp[1].get_def())
	club_otp[10].historique = list(getattr(promu_otp[1], "historique", None) or [])
	club_otp[10].promotion()
	new_club_otp = []
	for i in range(12):
		club = Club(club_otp[i].get_nom(), club_otp[i].get_atq(), club_otp[i].get_def())
		club.historique = list(getattr(club_otp[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_otp.append(club)
	new_club_otp2 = []
	for i in range(16):
		club = Club(club_otp2[i].get_nom(), club_otp2[i].get_atq(), club_otp2[i].get_def())
		club.historique = list(getattr(club_otp2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_otp2.append(club)
	print("↓↓↓")
	club_otp = table_league(three_match_league(new_club_otp))
	print(f"Vainqueur OTP Bank Liga {datea}/{dateb} : {club_otp[0].nom} avec {club_otp[0].point}")
	for table_otp in range(len(club_otp)-1):
			print(f"{table_otp+2} - {club_otp[table_otp+1].nom} ({club_otp[table_otp+1].atq}, {club_otp[table_otp+1].defense}) avec {club_otp[table_otp+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_otp[0].nom:
			winners[i].champ += 1
			winners[i].otp += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_otp[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_otp[0].nom:
				winners[i].champ += 1
				winners[i].otp += 1
	for l in range(len(plist)):
		if plist[l].club == club_otp[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_otp[0].nom, "champ", label="OTP Bank Liga", major=False)
	club_otp2 = table_league(classic_league(new_club_otp2))
	print(f"Vainqueur Merkantil Bank Liga {datea}/{dateb} : {club_otp2[0].nom} avec {club_otp2[0].point}")
	for table_otp2 in range(len(club_otp2)-1):
			print(f"{table_otp2+2} - {club_otp2[table_otp2+1].nom} ({club_otp2[table_otp2+1].atq}, {club_otp2[table_otp2+1].defense}) avec {club_otp2[table_otp2+1].point}")
	print("↓↓↓")
	promu1 = club_otp2[0]
	promu2 = club_otp2[1]
	promu_otp = (promu1, promu2)
	relegated_text_otp = f"Relégués OTP Bank Liga {datea}/{dateb} : {club_otp[11].nom} - {club_otp[10].nom}"
	promotion_text_otp = f"Promu Merkantil Bank Liga {datea}/{dateb} : {club_otp2[0].nom} - {club_otp2[1].nom}"
	print(relegated_text_otp)
	print(promotion_text_otp)
	return club_otp, club_otp2, promu_otp, winners, plist

def process_league_cl(club_cl, club_cl2, promu_cl, winners, plist, clist, datea, dateb):
	club_cl2[0] = Club(club_cl[13].get_nom(), club_cl[13].get_atq(), club_cl[13].get_def())
	club_cl2[0].historique = list(getattr(club_cl[13], "historique", None) or [])
	club_cl2[0].relegation()
	club_cl[13] = Club(promu_cl[0].get_nom(), promu_cl[0].get_atq(), promu_cl[0].get_def())
	club_cl[13].historique = list(getattr(promu_cl[0], "historique", None) or [])
	club_cl[13].promotion()
	club_cl2[1] = Club(club_cl[12].get_nom(), club_cl[12].get_atq(), club_cl[12].get_def())
	club_cl2[1].historique = list(getattr(club_cl[12], "historique", None) or [])
	club_cl2[1].relegation()
	club_cl[12] = Club(promu_cl[1].get_nom(), promu_cl[1].get_atq(), promu_cl[1].get_def())
	club_cl[12].historique = list(getattr(promu_cl[1], "historique", None) or [])
	club_cl[12].promotion()
	club_cl2[2] = Club(club_cl[11].get_nom(), club_cl[11].get_atq(), club_cl[11].get_def())
	club_cl2[2].historique = list(getattr(club_cl[11], "historique", None) or [])
	club_cl2[2].relegation()
	club_cl[11] = Club(promu_cl[2].get_nom(), promu_cl[2].get_atq(), promu_cl[2].get_def())
	club_cl[11].historique = list(getattr(promu_cl[2], "historique", None) or [])
	club_cl[11].promotion()
	new_club_cl = []
	for i in range(14):
		club = Club(club_cl[i].get_nom(), club_cl[i].get_atq(), club_cl[i].get_def())
		club.historique = list(getattr(club_cl[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_cl.append(club)
	new_club_cl2 = []
	for i in range(16):
		club = Club(club_cl2[i].get_nom(), club_cl2[i].get_atq(), club_cl2[i].get_def())
		club.historique = list(getattr(club_cl2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_cl2.append(club)
	print("↓↓↓")
	club_cl = fin_league(table_league(classic_league(new_club_cl)))
	print(f"Vainqueur Cyprus League {datea}/{dateb} : {club_cl[0].nom} avec {club_cl[0].point}")
	for table_cl in range(len(club_cl)-1):
			print(f"{table_cl+2} - {club_cl[table_cl+1].nom} ({club_cl[table_cl+1].atq}, {club_cl[table_cl+1].defense}) avec {club_cl[table_cl+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_cl[0].nom:
			winners[i].champ += 1
			winners[i].cl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_cl[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_cl[0].nom:
				winners[i].champ += 1
				winners[i].cl += 1
	for l in range(len(plist)):
		if plist[l].club == club_cl[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_cl[0].nom, "champ", label="Cyprus League", major=False)
	club_cl2 = fin2_league(table_league(group_1m(new_club_cl2)))
	print(f"Vainqueur Défteri Katigoría {datea}/{dateb} : {club_cl2[0].nom} avec {club_cl2[0].point}")
	for table_cl2 in range(len(club_cl2)-1):
			print(f"{table_cl2+2} - {club_cl2[table_cl2+1].nom} ({club_cl2[table_cl2+1].atq}, {club_cl2[table_cl2+1].defense}) avec {club_cl2[table_cl2+1].point}")
	print("↓↓↓")
	promu1 = club_cl2[0]
	promu2 = club_cl2[1]
	promu3 = club_cl2[2]
	promu_cl = (promu1, promu2, promu3)
	relegated_text_cl = f"Relégués Cyprus League {datea}/{dateb} : {club_cl[13].nom} - {club_cl[12].nom} - {club_cl[11].nom}"
	promotion_text_cl = f"Promu Défteri Katigoría {datea}/{dateb} : {club_cl2[0].nom} - {club_cl2[1].nom} - {club_cl2[2].nom}"
	print(relegated_text_cl)
	print(promotion_text_cl)
	return club_cl, club_cl2, promu_cl, winners, plist

def process_league_kaz(club_kaz, club_kaz2, promu_kaz, winners, plist, clist, datea, dateb):
	club_kaz2[0] = Club(club_kaz[13].get_nom(), club_kaz[13].get_atq(), club_kaz[13].get_def())
	club_kaz2[0].historique = list(getattr(club_kaz[13], "historique", None) or [])
	club_kaz2[0].relegation()
	club_kaz[13] = Club(promu_kaz[0].get_nom(), promu_kaz[0].get_atq(), promu_kaz[0].get_def())
	club_kaz[13].historique = list(getattr(promu_kaz[0], "historique", None) or [])
	club_kaz[13].promotion()
	club_kaz2[1] = Club(club_kaz[12].get_nom(), club_kaz[12].get_atq(), club_kaz[12].get_def())
	club_kaz2[1].historique = list(getattr(club_kaz[12], "historique", None) or [])
	club_kaz2[1].relegation()
	club_kaz[12] = Club(promu_kaz[1].get_nom(), promu_kaz[1].get_atq(), promu_kaz[1].get_def())
	club_kaz[12].historique = list(getattr(promu_kaz[1], "historique", None) or [])
	club_kaz[12].promotion()
	club_kaz2[2] = Club(club_kaz[11].get_nom(), club_kaz[11].get_atq(), club_kaz[11].get_def())
	club_kaz2[2].historique = list(getattr(club_kaz[11], "historique", None) or [])
	club_kaz2[2].relegation()
	club_kaz[11] = Club(promu_kaz[2].get_nom(), promu_kaz[2].get_atq(), promu_kaz[2].get_def())
	club_kaz[11].historique = list(getattr(promu_kaz[2], "historique", None) or [])
	club_kaz[11].promotion()
	new_club_kaz = []
	for i in range(14):
		club = Club(club_kaz[i].get_nom(), club_kaz[i].get_atq(), club_kaz[i].get_def())
		club.historique = list(getattr(club_kaz[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_kaz.append(club)
	new_club_kaz2 = []
	for i in range(14):
		club = Club(club_kaz2[i].get_nom(), club_kaz2[i].get_atq(), club_kaz2[i].get_def())
		club.historique = list(getattr(club_kaz2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_kaz2.append(club)
	print("↓↓↓")
	club_kaz = table_league(classic_league(new_club_kaz))
	print(f"Vainqueur Premer Ligasy {datea}/{dateb} : {club_kaz[0].nom} avec {club_kaz[0].point}")
	for table_kaz in range(len(club_kaz)-1):
			print(f"{table_kaz+2} - {club_kaz[table_kaz+1].nom} ({club_kaz[table_kaz+1].atq}, {club_kaz[table_kaz+1].defense}) avec {club_kaz[table_kaz+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_kaz[0].nom:
			winners[i].champ += 1
			winners[i].kaz += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_kaz[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_kaz[0].nom:
				winners[i].champ += 1
				winners[i].kaz += 1
	for l in range(len(plist)):
		if plist[l].club == club_kaz[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_kaz[0].nom, "champ", label="Premer Ligasy", major=False)
	club_kaz2 = table_league(classic_league(new_club_kaz2))
	print(f"Vainqueur Birinchi Liga {datea}/{dateb} : {club_kaz2[0].nom} avec {club_kaz2[0].point}")
	for table_kaz2 in range(len(club_kaz2)-1):
			print(f"{table_kaz2+2} - {club_kaz2[table_kaz2+1].nom} ({club_kaz2[table_kaz2+1].atq}, {club_kaz2[table_kaz2+1].defense}) avec {club_kaz2[table_kaz2+1].point}")
	print("↓↓↓")
	promu1 = club_kaz2[0]
	promu2 = club_kaz2[1]
	promu3 = club_kaz2[2]
	promu_kaz = (promu1, promu2, promu3)
	relegated_text_kaz = f"Relégués Premer Ligasy {datea}/{dateb} : {club_kaz[13].nom} - {club_kaz[12].nom} - {club_kaz[11].nom}"
	promotion_text_kaz = f"Promu Birinchi Liga {datea}/{dateb} : {club_kaz2[0].nom} - {club_kaz2[1].nom} - {club_kaz2[2].nom}"
	print(relegated_text_kaz)
	print(promotion_text_kaz)
	return club_kaz, club_kaz2, promu_kaz, winners, plist

def process_league_ilf(club_ilf, club_ilf2, promu_ilf, winners, plist, clist, datea, dateb):
	club_ilf2[0] = Club(club_ilf[8].get_nom(), club_ilf[8].get_atq(), club_ilf[8].get_def())
	club_ilf2[0].historique = list(getattr(club_ilf[8], "historique", None) or [])
	club_ilf2[0].relegation()
	club_ilf[8] = Club(promu_ilf[0].get_nom(), promu_ilf[0].get_atq(), promu_ilf[0].get_def())
	club_ilf[8].historique = list(getattr(promu_ilf[0], "historique", None) or [])
	club_ilf[8].promotion()
	club_ilf2[1] = Club(club_ilf[9].get_nom(), club_ilf[9].get_atq(), club_ilf[9].get_def())
	club_ilf2[1].historique = list(getattr(club_ilf[9], "historique", None) or [])
	club_ilf2[1].relegation()
	club_ilf[9] = Club(promu_ilf[1].get_nom(), promu_ilf[1].get_atq(), promu_ilf[1].get_def())
	club_ilf[9].historique = list(getattr(promu_ilf[1], "historique", None) or [])
	club_ilf[9].promotion()
	new_club_ilf = []
	for i in range(10):
		club = Club(club_ilf[i].get_nom(), club_ilf[i].get_atq(), club_ilf[i].get_def())
		club.historique = list(getattr(club_ilf[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_ilf.append(club)
	new_club_ilf2 = []
	for i in range(10):
		club = Club(club_ilf2[i].get_nom(), club_ilf2[i].get_atq(), club_ilf2[i].get_def())
		club.historique = list(getattr(club_ilf2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_ilf2.append(club)
	print("↓↓↓")
	club_ilf = table_league(three_match_league(new_club_ilf))
	print(f"Vainqueur Betrideildin {datea}/{dateb} : {club_ilf[0].nom} avec {club_ilf[0].point}")
	for table_ilf in range(len(club_ilf)-1):
			print(f"{table_ilf+2} - {club_ilf[table_ilf+1].nom} ({club_ilf[table_ilf+1].atq}, {club_ilf[table_ilf+1].defense}) avec {club_ilf[table_ilf+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_ilf[0].nom:
			winners[i].champ += 1
			winners[i].ilf += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_ilf[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_ilf[0].nom:
				winners[i].champ += 1
				winners[i].ilf += 1
	for l in range(len(plist)):
		if plist[l].club == club_ilf[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_ilf[0].nom, "champ", label="Betrideildin", major=False)
	club_ilf2 = table_league(three_match_league(new_club_ilf2))
	print(f"Vainqueur 1. Deild {datea}/{dateb} : {club_ilf2[0].nom} avec {club_ilf2[0].point}")
	for table_ilf2 in range(len(club_ilf2)-1):
			print(f"{table_ilf2+2} - {club_ilf2[table_ilf2+1].nom} ({club_ilf2[table_ilf2+1].atq}, {club_ilf2[table_ilf2+1].defense}) avec {club_ilf2[table_ilf2+1].point}")
	print("↓↓↓")
	promu1 = club_ilf2[0]
	promu2 = club_ilf2[1]
	promu_ilf = (promu1, promu2)
	relegated_text_ilf = f"Relégués Betrideildin {datea}/{dateb} : {club_ilf[9].nom} - {club_ilf[8].nom}"
	promotion_text_ilf = f"Promu 1. Deild {datea}/{dateb} : {club_ilf2[0].nom} - {club_ilf2[1].nom}"
	print(relegated_text_ilf)
	print(promotion_text_ilf)
	return club_ilf, club_ilf2, promu_ilf, winners, plist

def process_league_boh(club_boh, club_boh2, promu_boh, winners, plist, clist, datea, dateb):
	club_boh2[0] = Club(club_boh[10].get_nom(), club_boh[10].get_atq(), club_boh[10].get_def())
	club_boh2[0].historique = list(getattr(club_boh[10], "historique", None) or [])
	club_boh2[0].relegation()
	club_boh[10] = Club(promu_boh[0].get_nom(), promu_boh[0].get_atq(), promu_boh[0].get_def())
	club_boh[10].historique = list(getattr(promu_boh[0], "historique", None) or [])
	club_boh[10].promotion()
	club_boh2[1] = Club(club_boh[11].get_nom(), club_boh[11].get_atq(), club_boh[11].get_def())
	club_boh2[1].historique = list(getattr(club_boh[11], "historique", None) or [])
	club_boh2[1].relegation()
	club_boh[11] = Club(promu_boh[1].get_nom(), promu_boh[1].get_atq(), promu_boh[1].get_def())
	club_boh[11].historique = list(getattr(promu_boh[1], "historique", None) or [])
	club_boh[11].promotion()
	new_club_boh = []
	for i in range(12):
		club = Club(club_boh[i].get_nom(), club_boh[i].get_atq(), club_boh[i].get_def())
		club.historique = list(getattr(club_boh[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_boh.append(club)
	new_club_boh2 = []
	for i in range(32):
		club = Club(club_boh2[i].get_nom(), club_boh2[i].get_atq(), club_boh2[i].get_def())
		club.historique = list(getattr(club_boh2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_boh2.append(club)
	print("↓↓↓")
	club_boh = table_league(three_match_league(new_club_boh))
	print(f"Vainqueur WWIN Liga BiH {datea}/{dateb} : {club_boh[0].nom} avec {club_boh[0].point}")
	for table_boh in range(len(club_boh)-1):
			print(f"{table_boh+2} - {club_boh[table_boh+1].nom} ({club_boh[table_boh+1].atq}, {club_boh[table_boh+1].defense}) avec {club_boh[table_boh+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_boh[0].nom:
			winners[i].champ += 1
			winners[i].boh += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_boh[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_boh[0].nom:
				winners[i].champ += 1
				winners[i].boh += 1
	for l in range(len(plist)):
		if plist[l].club == club_boh[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_boh[0].nom, "champ", label="WWIN Liga BiH", major=False)
	club_boh2 = group_fusion([table_league(classic_league(multi_league(new_club_boh2, 2, 1))), table_league(classic_league(multi_league(new_club_boh2, 2, 2)))])
	print(f"Vainqueur Prva Liga RS/FBiH {datea}/{dateb} : {club_boh2[0].nom} avec {club_boh2[0].point}")
	for table_boh2 in range(len(club_boh2)-1):
			print(f"{table_boh2+2} - {club_boh2[table_boh2+1].nom} ({club_boh2[table_boh2+1].atq}, {club_boh2[table_boh2+1].defense}) avec {club_boh2[table_boh2+1].point}")
	print("↓↓↓")
	promu1 = club_boh2[0]
	promu2 = club_boh2[1]
	promu_boh = (promu1, promu2)
	relegated_text_boh = f"Relégués WWIN Liga BiH {datea}/{dateb} : {club_boh[11].nom} - {club_boh[10].nom}"
	promotion_text_boh = f"Promu Prva Liga RS/FBiH {datea}/{dateb} : {club_boh2[0].nom} - {club_boh2[1].nom}"
	print(relegated_text_boh)
	print(promotion_text_boh)
	return club_boh, club_boh2, promu_boh, winners, plist

def process_league_bgl(club_bgl, winners, plist, clist, datea, dateb):
	new_club_bgl = []
	for i in range(16):
		club = Club(club_bgl[i].get_nom(), club_bgl[i].get_atq(), club_bgl[i].get_def())
		club.historique = list(getattr(club_bgl[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_bgl.append(club)
	print("↓↓↓")
	club_bgl = table_league(classic_league(new_club_bgl))
	print(f"Vainqueur BGL Ligue {datea}/{dateb} : {club_bgl[0].nom} avec {club_bgl[0].point}")
	for table_bgl in range(len(club_bgl)-1):
			print(f"{table_bgl+2} - {club_bgl[table_bgl+1].nom} ({club_bgl[table_bgl+1].atq}, {club_bgl[table_bgl+1].defense}) avec {club_bgl[table_bgl+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_bgl[0].nom:
			winners[i].champ += 1
			winners[i].bgl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_bgl[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_bgl[0].nom:
				winners[i].champ += 1
				winners[i].bgl += 1
	for l in range(len(plist)):
		if plist[l].club == club_bgl[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_bgl[0].nom, "champ", label="BGL Ligue", major=False)
	return club_bgl, winners, plist

def process_league_mol(club_mol, club_mol2, promu_mol, winners, plist, clist, datea, dateb):
	club_mol2[0] = Club(club_mol[6].get_nom(), club_mol[6].get_atq(), club_mol[6].get_def())
	club_mol2[0].historique = list(getattr(club_mol[6], "historique", None) or [])
	club_mol2[0].relegation()
	club_mol[6] = Club(promu_mol[0].get_nom(), promu_mol[0].get_atq(), promu_mol[0].get_def())
	club_mol[6].historique = list(getattr(promu_mol[0], "historique", None) or [])
	club_mol[6].promotion()
	club_mol2[1] = Club(club_mol[7].get_nom(), club_mol[7].get_atq(), club_mol[7].get_def())
	club_mol2[1].historique = list(getattr(club_mol[7], "historique", None) or [])
	club_mol2[1].relegation()
	club_mol[7] = Club(promu_mol[1].get_nom(), promu_mol[1].get_atq(), promu_mol[1].get_def())
	club_mol[7].historique = list(getattr(promu_mol[1], "historique", None) or [])
	club_mol[7].promotion()
	new_club_mol = []
	for i in range(8):
		club = Club(club_mol[i].get_nom(), club_mol[i].get_atq(), club_mol[i].get_def())
		club.historique = list(getattr(club_mol[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_mol.append(club)
	new_club_mol2 = []
	for i in range(12):
		club = Club(club_mol2[i].get_nom(), club_mol2[i].get_atq(), club_mol2[i].get_def())
		club.historique = list(getattr(club_mol2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_mol2.append(club)
	print("↓↓↓")
	club_mol = table_league(four_match_league(new_club_mol))
	print(f"Vainqueur FMF SuperLiga {datea}/{dateb} : {club_mol[0].nom} avec {club_mol[0].point}")
	for table_mol in range(len(club_mol)-1):
			print(f"{table_mol+2} - {club_mol[table_mol+1].nom} ({club_mol[table_mol+1].atq}, {club_mol[table_mol+1].defense}) avec {club_mol[table_mol+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_mol[0].nom:
			winners[i].champ += 1
			winners[i].mol += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_mol[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_mol[0].nom:
				winners[i].champ += 1
				winners[i].mol += 1
	for l in range(len(plist)):
		if plist[l].club == club_mol[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_mol[0].nom, "champ", label="FMF SuperLiga", major=False)
	club_mol2 = table_league(classic_league(new_club_mol2))
	print(f"Vainqueur Liga 1 {datea}/{dateb} : {club_mol2[0].nom} avec {club_mol2[0].point}")
	for table_mol2 in range(len(club_mol2)-1):
			print(f"{table_mol2+2} - {club_mol2[table_mol2+1].nom} ({club_mol2[table_mol2+1].atq}, {club_mol2[table_mol2+1].defense}) avec {club_mol2[table_mol2+1].point}")
	print("↓↓↓")
	promu1 = club_mol2[0]
	promu2 = club_mol2[1]
	promu_mol = (promu1, promu2)
	relegated_text_mol = f"Relégués FMF SuperLiga {datea}/{dateb} : {club_mol[7].nom} - {club_mol[6].nom}"
	promotion_text_mol = f"Promu Liga 1 {datea}/{dateb} : {club_mol2[0].nom} - {club_mol2[1].nom}"
	print(relegated_text_mol)
	print(promotion_text_mol)
	return club_mol, club_mol2, promu_mol, winners, plist

def process_league_vl(club_vl, club_vl2, promu_vl, winners, plist, clist, datea, dateb):
	for i in range(len(club_vl2)):
		if club_vl2[i].nom == promu_vl[1].nom:
			club_vl2[i] = Club(club_vl[10].get_nom(), club_vl[10].get_atq(), club_vl[10].get_def())
			club_vl2[i].historique = list(getattr(club_vl[10], "historique", None) or [])
			club_vl2[i].relegation()
	club_vl[10] = Club(promu_vl[1].get_nom(), promu_vl[1].get_atq(), promu_vl[1].get_def())
	club_vl[10].historique = list(getattr(promu_vl[1], "historique", None) or [])
	club_vl[10].promotion()
	club_vl2[0] = Club(club_vl[11].get_nom(), club_vl[11].get_atq(), club_vl[11].get_def())
	club_vl2[0].historique = list(getattr(club_vl[11], "historique", None) or [])
	club_vl2[0].relegation()
	club_vl[11] = Club(promu_vl[0].get_nom(), promu_vl[0].get_atq(), promu_vl[0].get_def())
	club_vl[11].historique = list(getattr(promu_vl[0], "historique", None) or [])
	club_vl[11].promotion()
	new_club_vl = []
	for i in range(12):
		club = Club(club_vl[i].get_nom(), club_vl[i].get_atq(), club_vl[i].get_def())
		club.historique = list(getattr(club_vl[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_vl.append(club)
	new_club_vl2 = []
	for i in range(12):
		club = Club(club_vl2[i].get_nom(), club_vl2[i].get_atq(), club_vl2[i].get_def())
		club.historique = list(getattr(club_vl2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_vl2.append(club)
	print("↓↓↓")
	club_vl = cssl_league(table_league(classic_league(new_club_vl)))
	print(f"Vainqueur Besta deild karla {datea}/{dateb} : {club_vl[0].nom} avec {club_vl[0].point}")
	for table_vl in range(len(club_vl)-1):
			print(f"{table_vl+2} - {club_vl[table_vl+1].nom} ({club_vl[table_vl+1].atq}, {club_vl[table_vl+1].defense}) avec {club_vl[table_vl+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_vl[0].nom:
			winners[i].champ += 1
			winners[i].vl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_vl[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_vl[0].nom:
				winners[i].champ += 1
				winners[i].vl += 1
	for l in range(len(plist)):
		if plist[l].club == club_vl[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_vl[0].nom, "champ", label="Besta deild karla", major=False)
	club_vl2 = table_league(classic_league(new_club_vl2))
	print(f"Vainqueur 1 Deild karla {datea}/{dateb} : {club_vl2[0].nom} avec {club_vl2[0].point}")
	for table_vl2 in range(len(club_vl2)-1):
			print(f"{table_vl2+2} - {club_vl2[table_vl2+1].nom} ({club_vl2[table_vl2+1].atq}, {club_vl2[table_vl2+1].defense}) avec {club_vl2[table_vl2+1].point}")
	print("↓↓↓")
	promu1 = club_vl2[0]
	promu2 = last_match(last_match(club_vl2[1], club_vl2[4]), last_match(club_vl2[2], club_vl2[3]))
	promu_vl = (promu1, promu2)
	relegated_text_vl = f"Relégués Besta deild karla {datea}/{dateb} : {club_vl[11].nom} - {club_vl[10].nom}"
	promotion_text_vl = f"Promu 1 Deild karla {datea}/{dateb} : {promu_vl[0].nom} - {promu_vl[1].nom}"
	print(relegated_text_vl)
	print(promotion_text_vl)
	return club_vl, club_vl2, promu_vl, winners, plist

def process_league_mal(club_mal, club_mal2, promu_mal, winners, plist, clist, datea, dateb):
	club_mal2[0] = Club(club_mal[10].get_nom(), club_mal[10].get_atq(), club_mal[10].get_def())
	club_mal2[0].historique = list(getattr(club_mal[10], "historique", None) or [])
	club_mal2[0].relegation()
	club_mal[10] = Club(promu_mal[0].get_nom(), promu_mal[0].get_atq(), promu_mal[0].get_def())
	club_mal[10].historique = list(getattr(promu_mal[0], "historique", None) or [])
	club_mal[10].promotion()
	club_mal2[1] = Club(club_mal[11].get_nom(), club_mal[11].get_atq(), club_mal[11].get_def())
	club_mal2[1].historique = list(getattr(club_mal[11], "historique", None) or [])
	club_mal2[1].relegation()
	club_mal[11] = Club(promu_mal[1].get_nom(), promu_mal[1].get_atq(), promu_mal[1].get_def())
	club_mal[11].historique = list(getattr(promu_mal[1], "historique", None) or [])
	club_mal[11].promotion()
	new_club_mal = []
	for i in range(12):
		club = Club(club_mal[i].get_nom(), club_mal[i].get_atq(), club_mal[i].get_def())
		club.historique = list(getattr(club_mal[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_mal.append(club)
	new_club_mal2 = []
	for i in range(16):
		club = Club(club_mal2[i].get_nom(), club_mal2[i].get_atq(), club_mal2[i].get_def())
		club.historique = list(getattr(club_mal2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_mal2.append(club)
	print("↓↓↓")
	club_mal = table_league(three_match_league(new_club_mal))
	print(f"Vainqueur Malta Premier League {datea}/{dateb} : {club_mal[0].nom} avec {club_mal[0].point}")
	for table_mal in range(len(club_mal)-1):
			print(f"{table_mal+2} - {club_mal[table_mal+1].nom} ({club_mal[table_mal+1].atq}, {club_mal[table_mal+1].defense}) avec {club_mal[table_mal+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_mal[0].nom:
			winners[i].champ += 1
			winners[i].mal += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_mal[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_mal[0].nom:
				winners[i].champ += 1
				winners[i].mal += 1
	for l in range(len(plist)):
		if plist[l].club == club_mal[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_mal[0].nom, "champ", label="Malta Premier League", major=False)
	club_mal2 = table_league(classic_league(new_club_mal2))
	print(f"Vainqueur BOV Challenge League {datea}/{dateb} : {club_mal2[0].nom} avec {club_mal2[0].point}")
	for table_mal2 in range(len(club_mal2)-1):
			print(f"{table_mal2+2} - {club_mal2[table_mal2+1].nom} ({club_mal2[table_mal2+1].atq}, {club_mal2[table_mal2+1].defense}) avec {club_mal2[table_mal2+1].point}")
	print("↓↓↓")
	promu1 = club_mal2[0]
	promu2 = club_mal2[1]
	promu_mal = (promu1, promu2)
	relegated_text_mal = f"Relégués Malta Premier League {datea}/{dateb} : {club_mal[11].nom} - {club_mal[10].nom}"
	promotion_text_mal = f"Promu BOV Challenge League {datea}/{dateb} : {club_mal2[0].nom} - {club_mal2[1].nom}"
	print(relegated_text_mal)
	print(promotion_text_mal)
	return club_mal, club_mal2, promu_mal, winners, plist

def process_league_cp(club_cp, club_cp2, promu_cp, winners, plist, clist, datea, dateb):
	club_cp2[0] = Club(club_cp[10].get_nom(), club_cp[10].get_atq(), club_cp[10].get_def())
	club_cp2[0].historique = list(getattr(club_cp[10], "historique", None) or [])
	club_cp2[0].relegation()
	club_cp[10] = Club(promu_cp[0].get_nom(), promu_cp[0].get_atq(), promu_cp[0].get_def())
	club_cp[10].historique = list(getattr(promu_cp[0], "historique", None) or [])
	club_cp[10].promotion()
	club_cp2[1] = Club(club_cp[11].get_nom(), club_cp[11].get_atq(), club_cp[11].get_def())
	club_cp2[1].historique = list(getattr(club_cp[11], "historique", None) or [])
	club_cp2[1].relegation()
	club_cp[11] = Club(promu_cp[1].get_nom(), promu_cp[1].get_atq(), promu_cp[1].get_def())
	club_cp[11].historique = list(getattr(promu_cp[1], "historique", None) or [])
	club_cp[11].promotion()
	new_club_cp = []
	for i in range(12):
		club = Club(club_cp[i].get_nom(), club_cp[i].get_atq(), club_cp[i].get_def())
		club.historique = list(getattr(club_cp[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_cp.append(club)
	new_club_cp2 = []
	for i in range(32):
		club = Club(club_cp2[i].get_nom(), club_cp2[i].get_atq(), club_cp2[i].get_def())
		club.historique = list(getattr(club_cp2[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		plist = club.rachat(plist)
		new_club_cp2.append(club)
	print("↓↓↓")
	club_cp = mal_league(table_league(classic_league(new_club_cp)))
	print(f"Vainqueur Cymru Premier {datea}/{dateb} : {club_cp[0].nom} avec {club_cp[0].point}")
	for table_cp in range(len(club_cp)-1):
			print(f"{table_cp+2} - {club_cp[table_cp+1].nom} ({club_cp[table_cp+1].atq}, {club_cp[table_cp+1].defense}) avec {club_cp[table_cp+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_cp[0].nom:
			winners[i].champ += 1
			winners[i].cp += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_cp[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_cp[0].nom:
				winners[i].champ += 1
				winners[i].cp += 1
	for l in range(len(plist)):
		if plist[l].club == club_cp[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_cp[0].nom, "champ", label="Cymru Premier", major=False)
	club_cp2 = group_fusion([table_league(classic_league(multi_league(new_club_cp2, 2, 1))), table_league(classic_league(multi_league(new_club_cp2, 2, 2)))])
	print(f"Vainqueur Cymru South/North {datea}/{dateb} : {club_cp2[0].nom} avec {club_cp2[0].point}")
	for table_cp2 in range(len(club_cp2)-1):
			print(f"{table_cp2+2} - {club_cp2[table_cp2+1].nom} ({club_cp2[table_cp2+1].atq}, {club_cp2[table_cp2+1].defense}) avec {club_cp2[table_cp2+1].point}")
	print("↓↓↓")
	promu1 = club_cp2[0]
	promu2 = club_cp2[1]
	promu_cp = (promu1, promu2)
	relegated_text_cp = f"Relégués Cymru Premier {datea}/{dateb} : {club_cp[11].nom} - {club_cp[10].nom}"
	promotion_text_cp = f"Promu Cymru South/North {datea}/{dateb} : {club_cp2[0].nom} - {club_cp2[1].nom}"
	print(relegated_text_cp)
	print(promotion_text_cp)
	return club_cp, club_cp2, promu_cp, winners, plist

def process_league_sama(club_sama, winners, plist, clist, datea, dateb):
	new_club_sama = []
	for i in range(16):
		club = Club(club_sama[i].get_nom(), club_sama[i].get_atq(), club_sama[i].get_def())
		club.historique = list(getattr(club_sama[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_sama.append(club)
	print("↓↓↓")
	club_sama = table_league(classic_league(new_club_sama))
	print(f"Vainqueur Campionato Sammarinese {datea}/{dateb} : {club_sama[0].nom} avec {club_sama[0].point}")
	for table_sama in range(len(club_sama)-1):
			print(f"{table_sama+2} - {club_sama[table_sama+1].nom} ({club_sama[table_sama+1].atq}, {club_sama[table_sama+1].defense}) avec {club_sama[table_sama+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_sama[0].nom:
			winners[i].champ += 1
			winners[i].sama += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_sama[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_sama[0].nom:
				winners[i].champ += 1
				winners[i].sama += 1
	for l in range(len(plist)):
		if plist[l].club == club_sama[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_sama[0].nom, "champ", label="Campionato Sammarinese", major=False)
	return club_sama, winners, plist

def process_league_nlg(club_nlg, winners, plist, clist, datea, dateb):
	new_club_nlg = []
	for i in range(11):
		club = Club(club_nlg[i].get_nom(), club_nlg[i].get_atq(), club_nlg[i].get_def())
		club.historique = list(getattr(club_nlg[i], "historique", None) or [])
		club.mercato()
		club.mauvaise_gestion()
		club.maj_lvl(plist, clist)
		new_club_nlg.append(club)
	print("↓↓↓")
	club_nlg = nlg_league(table_league(classic_league(new_club_nlg)))
	print(f"Vainqueur National Cup {datea}/{dateb} : {club_nlg[0].nom} avec {club_nlg[0].point}")
	for table_nlg in range(len(club_nlg)-1):
			print(f"{table_nlg+2} - {club_nlg[table_nlg+1].nom} ({club_nlg[table_nlg+1].atq}, {club_nlg[table_nlg+1].defense}) avec {club_nlg[table_nlg+1].point}")
	print("↓↓↓")	
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == club_nlg[0].nom:
			winners[i].champ += 1
			winners[i].nlg += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(club_nlg[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == club_nlg[0].nom:
				winners[i].champ += 1
				winners[i].nlg += 1
	for l in range(len(plist)):
		if plist[l].club == club_nlg[0].nom:
			plist[l].champ += 1
	_credit_coach(clist, club_nlg[0].nom, "champ", label="National Cup", major=False)
	return club_nlg, winners, plist
