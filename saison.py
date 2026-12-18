from types import SimpleNamespace
import economy
from europe_result import EuropeResult
from competition import *
from table import *
from random import *
from players import *
from match import *
from match import _BUYOUTS_LOG
from competition import _CUP_PARTICIPANTS_LOG
from all_infos import *
from domestic_engine import (
	DivisionCfg, CupCfg, LeagueCfg,
	process_super_cup, process_national_cups, process_mercato,
	process_league_table, process_champion_trophy, process_featured_team,
	_credit_coach,
)
from promotion_relegation import (
	apply_promotion_pl, compute_next_promu_pl,
	apply_promotion_jpl, compute_next_promu_jpl,
)
from generated_leagues_batch1 import *
from generated_leagues_batch2 import *
from reserve_teams import filter_europe
import uefa_coef   # v13.0.5 : le classement UEFA des championnats fixe les places européennes
import league_registry   # v13.0.5 : (clé, nom, pays) de chaque championnat
import regionalliga_at   # v12.16.0 : Regionalliga autrichienne (3e division)

# --- Configs de championnat (preuve de concept sur 3 pays : cf. domestic_engine.py) ---
CFG_PL = LeagueCfg(
	country="Angleterre", prefix="pl",
	divisions=[DivisionCfg("pl", 20, None, "Premier League", buyback=False),
			   DivisionCfg("pl2", 24, None, "Championship", buyback=True),
			   DivisionCfg("pl3", 24, None, "League One", buyback=True)],
	cups=[CupCfg("pl_cup", "la FA Cup", ("pl", "pl2", "pl3")),
		  CupCfg("pl_lcup", "la Carabao Cup", ("pl", "pl2", "pl3"))],
	has_super_cup=True, super_cup_label='Community Shield',
	trophy_attr="pl", featured_division="pl",
)
CFG_JPL = LeagueCfg(
	country="Belgique", prefix="jpl",
	divisions=[DivisionCfg("jpl", 18, None, "Jupiler Pro League", buyback=False),
			   DivisionCfg("jpl2", 15, None, "Challenger Pro League", buyback=True),
			   DivisionCfg("jpl3", 28, None, "National Division 1", buyback=True)],
	cups=[CupCfg("jpl_cup", "la Croky Cup", ("jpl", "jpl2", "jpl3"))],
	has_super_cup=True, super_cup_label='la Pro League SuperCup',
	trophy_attr="jpl", featured_division="jpl",
)
CFG_AND = LeagueCfg(
	country="Andorre", prefix="and",
	divisions=[DivisionCfg("and", 10, None, "Primera Divisió", buyback=False)],
	cups=[CupCfg("and_cup", "la Coupe Andorre", ("and",))],
	has_super_cup=True, super_cup_label='la Supercoupe Andorre',
	trophy_attr="ando", featured_division="and",
)

def _ensure_all_club_funds(state):
	"""10.1 "Économie des Clubs" — BUGFIX : sans cet appel, un club dont le
	tout premier contact avec economy.py cette saison est une prime (Coupe
	d'Europe, champion, top4...) plutôt que son propre mercato() voyait son
	solde démarrer directement à cette prime au lieu de ses fonds initiaux
	(ex : un club éliminé en barrages de Ligue des Champions repartait à
	5 M€ pile, le montant de la prime "playoffs", au lieu de ses fonds
	réels). En cause : economy.credit() ne connaît pas le niveau du club et
	initialise silencieusement son solde à 0 avant d'appliquer le montant si
	economy.ensure_club() n'a pas encore été appelé pour lui.
	Ici, economy.ensure_club() est appelé pour TOUS les clubs de TOUTES les
	divisions (state est un SimpleNamespace : on parcourt simplement toutes
	ses listes d'objets Club, quel que soit le championnat), AVANT la
	moindre compétition de la saison (Coupe d'Europe incluse) — donc avant
	tout premier crédit possible. Le mercato() de chaque club (plus tard
	dans la saison) retombe ensuite normalement sur le "no-op" de
	ensure_club (déjà vu), et se contente d'ajouter le revenu annuel."""
	for value in vars(state).values():
		if not isinstance(value, list):
			continue
		for item in value:
			if hasattr(item, "nom") and hasattr(item, "atq") and hasattr(item, "defense"):
				economy.ensure_club(item.nom, item.atq + item.defense)
	economy.merge_family_accounts()   # 11.0.3 : A a maintenant son compte, B peut y être fusionnée


# v13.0.12 : PROMOTION DU TENANT DU TITRE. Le vainqueur de la Ligue Europa joue la Ligue des Champions, celui de la Conférence joue la Ligue Europa.
# Avant, un tenant déjà qualifié par son championnat dans une coupe INFÉRIEURE (ex. 6e de Premier League = Ligue Europa) était jugé « déjà qualifié » :
# il restait dans sa coupe et un remplaçant de la banque d'équipes prenait la place de la coupe supérieure. Désormais il monte, et c'est sa place
# inférieure qui passe à un remplaçant de la banque (même règle de pioche que table.new_team_euro).
def _flat_names(items):
	"""v13.0.12 : noms de tous les clubs d'une structure qui peut contenir des listes imbriquées (ex. résultat d'elim_cup : [club, club, [perdants]])."""
	if hasattr(items, "nom"):
		return {items.nom}
	names = set()
	for _x in items or []:
		names |= _flat_names(_x)
	return names


def _collect_eu_lists(namespace):
	"""v13.0.12 : les listes club_xx_eu (clubs éligibles à l'Europe de chaque championnat) d'un espace de noms (locals() de europe)."""
	return [_v for _k, _v in namespace.items() if _k.startswith("club_") and _k.endswith("_eu") and isinstance(_v, list)]


def _promote_holder(holder, eu_lists, higher_names, all_teams, team_bank):
	"""v13.0.12 : renvoie (club à insérer, banque, remplaçant) si le tenant `holder` est qualifié par son championnat dans une coupe inférieure
	à celle qu'il doit jouer (sa place de ligue est alors libérée au profit d'un remplaçant de la banque) ; (None, banque, None) sinon :
	l'appelant garde le comportement habituel (new_team_euro). `higher_names` : noms des clubs déjà engagés dans la coupe visée ou au-dessus."""
	if holder.nom in higher_names or not team_bank or not any(c.nom == holder.nom for c in all_teams):
		return None, team_bank, None
	for lst in eu_lists:
		for i, c in enumerate(lst):
			if c.nom != holder.nom:
				continue
			idx = 0
			while idx < len(team_bank) - 1 and any(a.nom == team_bank[idx].nom for a in all_teams):
				idx += 1
			repl = team_bank[idx]
			lst[i] = repl   # le remplaçant prend la place de ligue libérée par le tenant
			all_teams.append(repl)
			return c, team_bank[:idx] + team_bank[idx + 1:], repl
	return None, team_bank, None


def europe(state):
	_ensure_all_club_funds(state)
	_BUYOUTS_LOG.clear()
	_CUP_PARTICIPANTS_LOG.clear()
	ucl_winner = state.ucl_winner
	club_pl = state.club_pl
	club_liga = state.club_liga
	club_sa = state.club_sa
	club_l1 = state.club_l1
	club_bl = state.club_bl
	club_lp = state.club_lp
	club_er = state.club_er
	club_sl = state.club_sl
	club_jpl = state.club_jpl
	club_ba = state.club_ba
	club_ps = state.club_ps
	uel_winner = state.uel_winner
	club_plu = state.club_plu
	club_sls = state.club_sls
	club_fl = state.club_fl
	club_cssl = state.club_cssl
	club_hnl = state.club_hnl
	club_sld = state.club_sld
	club_en = state.club_en
	club_slg = state.club_slg
	club_vl = state.club_vl
	club_cl = state.club_cl
	club_all = state.club_all
	club_ek = state.club_ek
	club_otp = state.club_otp
	club_az = state.club_az
	club_slr = state.club_slr
	club_bgl = state.club_bgl
	club_plb = state.club_plb
	club_nl = state.club_nl
	club_pdi = state.club_pdi
	club_cp = state.club_cp
	club_nlg = state.club_nlg
	uecl_winner = state.uecl_winner
	club_plis = state.club_plis
	club_lux = state.club_lux
	club_ru = state.club_ru
	club_slv = state.club_slv
	club_fin = state.club_fin
	club_kaz = state.club_kaz
	club_kos = state.club_kos
	club_ilf = state.club_ilf
	club_boh = state.club_boh
	club_arm = state.club_arm
	club_bel = state.club_bel
	club_mol = state.club_mol
	club_and = state.club_and
	club_let = state.club_let
	club_mal = state.club_mal
	club_mcd = state.club_mcd
	club_mont = state.club_mont
	club_geo = state.club_geo
	club_irn = state.club_irn
	club_pl2 = state.club_pl2
	promu_pl = state.promu_pl
	club_liga2 = state.club_liga2
	promu_liga = state.promu_liga
	club_sa2 = state.club_sa2
	promu_sa = state.promu_sa
	club_l12 = state.club_l12
	promu_l1 = state.promu_l1
	club_bl2 = state.club_bl2
	promu_bl = state.promu_bl
	club_lp2 = state.club_lp2
	promu_lp = state.promu_lp
	club_lp3 = state.club_lp3
	promu_lp2 = state.promu_lp2
	club_er2 = state.club_er2
	promu_er = state.promu_er
	club_sl2 = state.club_sl2
	promu_sl = state.promu_sl
	club_jpl2 = state.club_jpl2
	promu_jpl = state.promu_jpl
	club_ba2 = state.club_ba2
	promu_ba = state.promu_ba
	# v12.16.0 : Regionalliga (3e division autrichienne) + registre des groupes régionaux
	club_ba3 = state.club_ba3
	promu_ba2 = state.promu_ba2
	ba3_regions = state.ba3_regions
	club_ps2 = state.club_ps2
	promu_ps = state.promu_ps
	club_plu2 = state.club_plu2
	promu_plu = state.promu_plu
	club_sls2 = state.club_sls2
	promu_sls = state.promu_sls
	datea = state.datea
	dateb = state.dateb
	winners = state.winners
	plist = state.plist
	club_lun = state.club_lun
	sa_cup = state.sa_cup
	club_sama = state.club_sama
	club_est = state.club_est
	club_fl2 = state.club_fl2
	promu_fl = state.promu_fl
	club_slg2 = state.club_slg2
	promu_slg = state.promu_slg
	club_plis2 = state.club_plis2
	promu_plis = state.promu_plis
	club_sld2 = state.club_sld2
	promu_sld = state.promu_sld
	# 3e division danoise (CampoBet 2. Division) et ses promus en Betinia Liga
	club_sld3 = state.club_sld3
	promu_sld2 = state.promu_sld2
	club_en2 = state.club_en2
	promu_en = state.promu_en
	# v11.10.0 : 2. divisjon (3e division norvégienne) et ses promus en OBOS-ligaen
	club_en3 = state.club_en3
	promu_en2 = state.promu_en2
	club_ek2 = state.club_ek2
	promu_ek = state.promu_ek
	club_hnl2 = state.club_hnl2
	promu_hnl = state.promu_hnl
	club_hnl3 = state.club_hnl3
	promu_hnl2 = state.promu_hnl2
	club_az2 = state.club_az2
	promu_az = state.promu_az
	club_cssl2 = state.club_cssl2
	promu_cssl = state.promu_cssl
	club_cssl3 = state.club_cssl3
	promu_cssl2 = state.promu_cssl2
	club_nl2 = state.club_nl2
	promu_nl = state.promu_nl
	club_otp2 = state.club_otp2
	promu_otp = state.promu_otp
	club_plb2 = state.club_plb2
	promu_plb = state.promu_plb
	club_ru2 = state.club_ru2
	promu_ru = state.promu_ru
	club_slv2 = state.club_slv2
	promu_slv = state.promu_slv
	club_fin2 = state.club_fin2
	promu_fin = state.promu_fin
	club_cl2 = state.club_cl2
	promu_cl = state.promu_cl
	club_slr2 = state.club_slr2
	promu_slr = state.promu_slr
	club_kaz2 = state.club_kaz2
	promu_kaz = state.promu_kaz
	club_kos2 = state.club_kos2
	promu_kos = state.promu_kos
	club_ilf2 = state.club_ilf2
	promu_ilf = state.promu_ilf
	club_boh2 = state.club_boh2
	promu_boh = state.promu_boh
	club_arm2 = state.club_arm2
	promu_arm = state.promu_arm
	club_lux2 = state.club_lux2
	promu_lux = state.promu_lux
	club_mol2 = state.club_mol2
	promu_mol = state.promu_mol
	club_all2 = state.club_all2
	promu_all = state.promu_all
	club_vl2 = state.club_vl2
	promu_vl = state.promu_vl
	club_bel2 = state.club_bel2
	promu_bel = state.promu_bel
	club_let2 = state.club_let2
	promu_let = state.promu_let
	club_pdi2 = state.club_pdi2
	promu_pdi = state.promu_pdi
	club_mal2 = state.club_mal2
	promu_mal = state.promu_mal
	club_mcd2 = state.club_mcd2
	promu_mcd = state.promu_mcd
	club_mont2 = state.club_mont2
	promu_mont = state.promu_mont
	club_geo2 = state.club_geo2
	promu_geo = state.promu_geo
	club_irn2 = state.club_irn2
	promu_irn = state.promu_irn
	club_lun2 = state.club_lun2
	promu_lun = state.promu_lun
	club_cp2 = state.club_cp2
	promu_cp = state.promu_cp
	club_est2 = state.club_est2
	promu_est = state.promu_est
	bl_cup = state.bl_cup
	pl_cup = state.pl_cup
	pl_lcup = state.pl_lcup
	l1_cup = state.l1_cup
	liga_cup = state.liga_cup
	jpl_cup = state.jpl_cup
	fl_cup = state.fl_cup
	sl_cup = state.sl_cup
	slg_cup = state.slg_cup
	lp_cup = state.lp_cup
	er_cup = state.er_cup
	plis_cup = state.plis_cup
	sld_cup = state.sld_cup
	lp_lcup = state.lp_lcup
	plis_lcup = state.plis_lcup
	en_cup = state.en_cup
	ek_cup = state.ek_cup
	ps_cup = state.ps_cup
	ps_lcup = state.ps_lcup
	hnl_cup = state.hnl_cup
	az_cup = state.az_cup
	cssl_cup = state.cssl_cup
	nl_cup = state.nl_cup
	ba_cup = state.ba_cup
	otp_cup = state.otp_cup
	plb_cup = state.plb_cup
	ru_cup = state.ru_cup
	ru_lcup = state.ru_lcup
	plu_cup = state.plu_cup
	slv_cup = state.slv_cup
	fin_cup = state.fin_cup
	fin_lcup = state.fin_lcup
	cl_cup = state.cl_cup
	slr_cup = state.slr_cup
	kaz_cup = state.kaz_cup
	kos_cup = state.kos_cup
	ilf_cup = state.ilf_cup
	boh_cup = state.boh_cup
	arm_cup = state.arm_cup
	bgl_cup = state.bgl_cup
	lux_cup = state.lux_cup
	mol_cup = state.mol_cup
	all_cup = state.all_cup
	vl_cup = state.vl_cup
	bel_cup = state.bel_cup
	and_cup = state.and_cup
	let_cup = state.let_cup
	pdi_cup = state.pdi_cup
	mal_cup = state.mal_cup
	mcd_cup = state.mcd_cup
	sls_cup = state.sls_cup
	mont_cup = state.mont_cup
	geo_cup = state.geo_cup
	irn_cup = state.irn_cup
	lun_cup = state.lun_cup
	cp_cup = state.cp_cup
	sama_cup = state.sama_cup
	nlg_cup = state.nlg_cup
	est_cup = state.est_cup
	clist = state.clist
	club_sa3 = state.club_sa3
	promu_sa2 = state.promu_sa2
	club_bl3 = state.club_bl3
	promu_bl2 = state.promu_bl2
	club_pl3 = state.club_pl3
	promu_pl2 = state.promu_pl2
	club_l13 = state.club_l13
	promu_l12 = state.promu_l12
	club_liga3 = state.club_liga3
	promu_liga2 = state.promu_liga2
	club_jpl3 = state.club_jpl3
	promu_jpl2 = state.promu_jpl2
	#Player nv
	# FIX (8.17) : table_special() écartait les joueurs dont la note vaut 0
	# (Libre / Suspendu, cf. player_saison), et cette liste filtrée est celle
	# que europe() renvoie à run_simulation.py : ces joueurs sortaient donc de
	# la simulation au début de la saison suivante. Même tri par note
	# décroissante, mais sans rien exclure.
	plist = sorted(plist, key=lambda _p: getattr(_p, "note", 0) or 0, reverse=True)
	#Super Coupe d'Europe
	# v11.6.2 : détail du barrage (UEL vs UECL) et de la finale, pour la fiche Supercoupe d'Europe
	usc_barrage_detail, usc_detail = {}, {}
	usc_finalist = last_match(uel_winner[0], uecl_winner[0], competition="Barrage - Supercoupe d'Europe", track=True, detail=usc_barrage_detail)
	usc_winner = last_match(ucl_winner[0], usc_finalist, competition="Supercoupe d'Europe (UEFA Super Cup)", track=True, detail=usc_detail)
	# v11.6.2 : le PERDANT de la finale (usc_finalist est le vainqueur du barrage, qui peut aussi être le vainqueur final)
	usc_loser = usc_finalist if usc_winner.nom != usc_finalist.nom else ucl_winner[0]
	usc_detail["barrage"] = usc_barrage_detail.get("finale")
	usc_detail["demi_finalistes"] = [uel_winner[0].nom, uecl_winner[0].nom]
	usc_detail["champion_lineup"] = lineup_dict(plist, usc_winner, clist=clist)
	usc_detail["finaliste_lineup"] = lineup_dict(plist, usc_loser, clist=clist)
	attach_penalty_shooters(usc_detail, plist)
	if usc_winner.nom == usc_finalist.nom:
		print(f"Vainqueur UEFA SuperCup {datea}/{dateb} : {usc_finalist.nom} face à {ucl_winner[0].nom}")
	else:
		print(f"Vainqueur UEFA SuperCup {datea}/{dateb} : {usc_winner.nom} face à {usc_finalist.nom}")
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == usc_winner.nom:
			winners[i].usc += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(usc_winner.nom))
		for i in range(len(winners)):
			if winners[i].nom == usc_winner.nom:
				winners[i].usc += 1
	for l in range(len(plist)):
		if plist[l].club == usc_winner.nom:
			plist[l].usc += 1
	_credit_coach(clist, usc_winner.nom, "sup_cupn", label="Supercoupe d'Europe")
	print("---")
	domestic_supercups = {}
	# 10.6.0 : vues des classements de D1 SANS les équipes B pour toute la qualification
	# européenne (all_teams, team_bank, barrages, phases de ligue) : une équipe B ne prend
	# jamais une place européenne, la place revient au club suivant. Les listes d'origine
	# (club_xx) restent intactes pour la suite (promotions, mercato, trophées).
	# v13.0.5 : RÉPARTITION DES PLACES EUROPÉENNES d'après le classement UEFA des championnats (valeur d'association, cf. uefa_coef.py).
	# Le barème ci-dessous reste exprimé en « slots » (le slot "pl" = les places du 1er championnat : 4 en Ligue des Champions...,
	# le slot "sa" = celles du 2e, etc.) ; chaque slot est attribué au championnat qui occupe ce rang au classement UEFA.
	# Première saison (aucune valeur d'association encore) : identité = ancienne répartition.
	_lg = {"pl": club_pl, "sa": club_sa, "liga": club_liga, "bl": club_bl, "l1": club_l1, "er": club_er, "lp": club_lp, "jpl": club_jpl, "sl": club_sl, "fl": club_fl, "slg": club_slg, "en": club_en, "ek": club_ek, "sld": club_sld, "ba": club_ba, "cssl": club_cssl, "plis": club_plis, "ps": club_ps, "hnl": club_hnl, "az": club_az, "nl": club_nl, "otp": club_otp, "plb": club_plb, "ru": club_ru, "plu": club_plu, "slv": club_slv, "fin": club_fin, "cl": club_cl, "slr": club_slr, "kaz": club_kaz, "kos": club_kos, "ilf": club_ilf, "boh": club_boh, "arm": club_arm, "bgl": club_bgl, "lux": club_lux, "mol": club_mol, "all": club_all, "vl": club_vl, "bel": club_bel, "and": club_and, "let": club_let, "pdi": club_pdi, "mal": club_mal, "mcd": club_mcd, "sls": club_sls, "mont": club_mont, "geo": club_geo, "irn": club_irn, "lun": club_lun, "cp": club_cp, "sama": club_sama, "nlg": club_nlg, "est": club_est}
	_cupd = {"pl": pl_cup, "sa": sa_cup, "liga": liga_cup, "bl": bl_cup, "l1": l1_cup, "er": er_cup, "lp": lp_cup, "jpl": jpl_cup, "sl": sl_cup, "fl": fl_cup, "slg": slg_cup, "en": en_cup, "ek": ek_cup, "sld": sld_cup, "ba": ba_cup, "cssl": cssl_cup, "plis": plis_cup, "ps": ps_cup, "hnl": hnl_cup, "az": az_cup, "nl": nl_cup, "otp": otp_cup, "plb": plb_cup, "ru": ru_cup, "plu": plu_cup, "slv": slv_cup, "fin": fin_cup, "cl": cl_cup, "slr": slr_cup, "kaz": kaz_cup, "kos": kos_cup, "ilf": ilf_cup, "boh": boh_cup, "arm": arm_cup, "bgl": bgl_cup, "lux": lux_cup, "mol": mol_cup, "all": all_cup, "vl": vl_cup, "bel": bel_cup, "and": and_cup, "let": let_cup, "pdi": pdi_cup, "mal": mal_cup, "mcd": mcd_cup, "sls": sls_cup, "mont": mont_cup, "geo": geo_cup, "irn": irn_cup, "lun": lun_cup, "cp": cp_cup, "sama": sama_cup, "nlg": nlg_cup, "est": est_cup}
	_slot_need = [("pl", 11), ("sa", 11), ("liga", 11), ("bl", 11), ("l1", 11), ("er", 8), ("lp", 8), ("jpl", 8), ("sl", 8), ("fl", 8), ("slg", 8), ("en", 8), ("ek", 8), ("sld", 8), ("ba", 8), ("cssl", 8), ("plis", 8), ("ps", 8), ("hnl", 8), ("az", 8), ("nl", 8), ("otp", 6), ("plb", 6), ("ru", 6), ("plu", 6), ("slv", 6), ("fin", 6), ("cl", 6), ("slr", 6), ("kaz", 5), ("kos", 5), ("ilf", 5), ("boh", 5), ("arm", 5), ("bgl", 5), ("lux", 5), ("mol", 5), ("all", 5), ("vl", 5), ("bel", 5), ("and", 5), ("let", 5), ("pdi", 5), ("mal", 5), ("mcd", 5), ("sls", 5), ("mont", 5), ("geo", 5), ("irn", 5), ("lun", 5), ("cp", 5), ("sama", 5), ("nlg", 5), ("est", 5)]
	_league_country = {k: c for k, _n, c in league_registry.LEAGUE_INFO}
	_slot = uefa_coef.assign_league_slots(_slot_need, _league_country, {k: len(filter_europe(_lg[k])) for k in _lg})
	# v13.0.6 : rang d'attribution de chaque championnat ; le NOMBRE DE PLACES RÉEL est relevé plus bas (uefa_coef.record_places), une fois
	# les participants connus : tenant du titre, places reversées entre coupes et remplaçants de la banque d'équipes compris
	uefa_coef.record_allocation(_slot, [_k for _k, _n in _slot_need], _league_country)
	_euro_log = []   # v13.0.8 : (coupe, motif, club prévu, club réellement inséré, clé du championnat de la coupe de la Ligue) de chaque place hors barème
	_club_league = {}   # v13.0.6 : {nom du club: clé de son championnat}, pour attribuer chaque participant à son championnat
	for _k, _lst in _lg.items():
		for _c in _lst:
			_club_league[_c.nom] = _k
	for _k, _c in _cupd.items():
		if getattr(_c, "nom", None):
			_club_league.setdefault(_c.nom, _k)
	if any(_k != _v for _k, _v in _slot.items()):
		_names = {k: n for k, n, _c in league_registry.LEAGUE_INFO}
		print("Places européennes selon le classement UEFA des championnats : " + ", ".join(
			f"{_i + 1}. {_names[_slot[_k]]}" for _i, (_k, _need) in enumerate(_slot_need[:12])))
	club_pl_eu = filter_europe(_lg[_slot["pl"]])   # v13.0.5
	club_sa_eu = filter_europe(_lg[_slot["sa"]])   # v13.0.5
	club_bl_eu = filter_europe(_lg[_slot["bl"]])   # v13.0.5
	club_l1_eu = filter_europe(_lg[_slot["l1"]])   # v13.0.5
	club_liga_eu = filter_europe(_lg[_slot["liga"]])   # v13.0.5
	club_jpl_eu = filter_europe(_lg[_slot["jpl"]])   # v13.0.5
	club_fl_eu = filter_europe(_lg[_slot["fl"]])   # v13.0.5
	club_sl_eu = filter_europe(_lg[_slot["sl"]])   # v13.0.5
	club_slg_eu = filter_europe(_lg[_slot["slg"]])   # v13.0.5
	club_lp_eu = filter_europe(_lg[_slot["lp"]])   # v13.0.5
	club_er_eu = filter_europe(_lg[_slot["er"]])   # v13.0.5
	club_plis_eu = filter_europe(_lg[_slot["plis"]])   # v13.0.5
	club_sld_eu = filter_europe(_lg[_slot["sld"]])   # v13.0.5
	club_en_eu = filter_europe(_lg[_slot["en"]])   # v13.0.5
	club_ek_eu = filter_europe(_lg[_slot["ek"]])   # v13.0.5
	club_ps_eu = filter_europe(_lg[_slot["ps"]])   # v13.0.5
	club_hnl_eu = filter_europe(_lg[_slot["hnl"]])   # v13.0.5
	club_az_eu = filter_europe(_lg[_slot["az"]])   # v13.0.5
	club_cssl_eu = filter_europe(_lg[_slot["cssl"]])   # v13.0.5
	club_nl_eu = filter_europe(_lg[_slot["nl"]])   # v13.0.5
	club_ba_eu = filter_europe(_lg[_slot["ba"]])   # v13.0.5
	club_otp_eu = filter_europe(_lg[_slot["otp"]])   # v13.0.5
	club_plb_eu = filter_europe(_lg[_slot["plb"]])   # v13.0.5
	club_ru_eu = filter_europe(_lg[_slot["ru"]])   # v13.0.5
	club_plu_eu = filter_europe(_lg[_slot["plu"]])   # v13.0.5
	club_slv_eu = filter_europe(_lg[_slot["slv"]])   # v13.0.5
	club_fin_eu = filter_europe(_lg[_slot["fin"]])   # v13.0.5
	club_cl_eu = filter_europe(_lg[_slot["cl"]])   # v13.0.5
	club_slr_eu = filter_europe(_lg[_slot["slr"]])   # v13.0.5
	club_kaz_eu = filter_europe(_lg[_slot["kaz"]])   # v13.0.5
	club_kos_eu = filter_europe(_lg[_slot["kos"]])   # v13.0.5
	club_ilf_eu = filter_europe(_lg[_slot["ilf"]])   # v13.0.5
	club_boh_eu = filter_europe(_lg[_slot["boh"]])   # v13.0.5
	club_arm_eu = filter_europe(_lg[_slot["arm"]])   # v13.0.5
	club_bgl_eu = filter_europe(_lg[_slot["bgl"]])   # v13.0.5
	club_lux_eu = filter_europe(_lg[_slot["lux"]])   # v13.0.5
	club_mol_eu = filter_europe(_lg[_slot["mol"]])   # v13.0.5
	club_all_eu = filter_europe(_lg[_slot["all"]])   # v13.0.5
	club_vl_eu = filter_europe(_lg[_slot["vl"]])   # v13.0.5
	club_bel_eu = filter_europe(_lg[_slot["bel"]])   # v13.0.5
	club_and_eu = filter_europe(_lg[_slot["and"]])   # v13.0.5
	club_let_eu = filter_europe(_lg[_slot["let"]])   # v13.0.5
	club_pdi_eu = filter_europe(_lg[_slot["pdi"]])   # v13.0.5
	club_mal_eu = filter_europe(_lg[_slot["mal"]])   # v13.0.5
	club_mcd_eu = filter_europe(_lg[_slot["mcd"]])   # v13.0.5
	club_sls_eu = filter_europe(_lg[_slot["sls"]])   # v13.0.5
	club_mont_eu = filter_europe(_lg[_slot["mont"]])   # v13.0.5
	club_geo_eu = filter_europe(_lg[_slot["geo"]])   # v13.0.5
	club_irn_eu = filter_europe(_lg[_slot["irn"]])   # v13.0.5
	club_lun_eu = filter_europe(_lg[_slot["lun"]])   # v13.0.5
	club_cp_eu = filter_europe(_lg[_slot["cp"]])   # v13.0.5
	club_sama_eu = filter_europe(_lg[_slot["sama"]])   # v13.0.5
	club_nlg_eu = filter_europe(_lg[_slot["nlg"]])   # v13.0.5
	club_est_eu = filter_europe(_lg[_slot["est"]])   # v13.0.5
	all_teams = [club_pl_eu[0], club_pl_eu[1], club_pl_eu[2], club_pl_eu[3], club_pl_eu[4], club_pl_eu[5], club_sa_eu[0], club_sa_eu[1], club_sa_eu[2], club_sa_eu[3], club_sa_eu[4], club_sa_eu[5], club_sa_eu[6], club_liga_eu[0], club_liga_eu[1], 
				club_liga_eu[2], club_liga_eu[3], club_liga_eu[4], club_liga_eu[5], club_liga_eu[6], club_bl_eu[0], club_bl_eu[1], club_bl_eu[2], club_bl_eu[3], club_bl_eu[4], club_bl_eu[5], club_bl_eu[6], club_l1_eu[0], club_l1_eu[1], club_l1_eu[2], 
				club_l1_eu[3], club_l1_eu[4], club_l1_eu[5], club_l1_eu[6], club_er_eu[0], club_er_eu[1], club_er_eu[2], club_er_eu[3], club_lp_eu[0], club_lp_eu[1], club_lp_eu[2], club_jpl_eu[0], club_jpl_eu[1], club_jpl_eu[2], club_jpl_eu[3], club_sl_eu[0], 
				club_sl_eu[1], club_sl_eu[2], club_sl_eu[3], club_fl_eu[0], club_fl_eu[1], club_fl_eu[2], club_fl_eu[3], club_slg_eu[0], club_slg_eu[1], club_slg_eu[2], club_slg_eu[3], club_en_eu[0], club_en_eu[1], club_en_eu[2], club_en_eu[3], club_ek_eu[0], 
				club_ek_eu[1], club_ek_eu[2], club_ek_eu[3], club_sld_eu[0], club_sld_eu[1], club_sld_eu[2], club_sld_eu[3], club_ba_eu[0], club_ba_eu[1], club_ba_eu[2], club_ba_eu[3], club_cssl_eu[0], club_cssl_eu[1], club_cssl_eu[2], club_cssl_eu[3], 
				club_plis_eu[0], club_plis_eu[1], club_plis_eu[2], club_ps_eu[0], club_ps_eu[1], club_ps_eu[2], club_hnl_eu[0], club_hnl_eu[1], club_hnl_eu[2], club_hnl_eu[3], club_az_eu[0], club_az_eu[1], club_az_eu[2], club_az_eu[3], club_nl_eu[0], 
				club_nl_eu[1], club_nl_eu[2], club_nl_eu[3], club_otp_eu[0], club_otp_eu[1], club_plb_eu[0], club_plb_eu[1], club_ru_eu[0], club_ru_eu[1], club_plu_eu[0], club_plu_eu[1], club_slv_eu[0], club_slv_eu[1], club_fin_eu[0], club_fin_eu[1], 
				club_cl_eu[0], club_cl_eu[1], club_slr_eu[0], club_slr_eu[1], club_kaz_eu[0], club_kaz_eu[1], club_kos_eu[0], club_kos_eu[1], club_ilf_eu[0], club_ilf_eu[1], club_boh_eu[0], club_boh_eu[1], club_arm_eu[0], club_arm_eu[1], club_bgl_eu[0], 
				club_bgl_eu[1], club_lux_eu[0], club_lux_eu[1], club_mol_eu[0], club_mol_eu[1], club_all_eu[0], club_all_eu[1], club_vl_eu[0], club_vl_eu[1], club_bel_eu[0], club_bel_eu[1], club_and_eu[0], club_and_eu[1], club_let_eu[0], club_let_eu[1], 
				club_pdi_eu[0], club_pdi_eu[1], club_mal_eu[0], club_mal_eu[1], club_mcd_eu[0], club_mcd_eu[1], club_sls_eu[0], club_sls_eu[1], club_mont_eu[0], club_mont_eu[1], club_geo_eu[0], club_geo_eu[1], club_irn_eu[0], club_irn_eu[1], club_lun_eu[0], 
				club_lun_eu[1], club_cp_eu[0], club_cp_eu[1], club_sama_eu[0], club_sama_eu[1], club_nlg_eu[0], club_nlg_eu[1], club_est_eu[0], club_est_eu[1]]
	team_bank = [club_pl_eu[6], club_pl_eu[7], club_pl_eu[8], club_pl_eu[9], club_pl_eu[10], club_sa_eu[7], club_sa_eu[8], club_sa_eu[9], club_sa_eu[10], club_liga_eu[7], club_liga_eu[8], club_liga_eu[9], club_liga_eu[10], club_bl_eu[7], club_bl_eu[8], 
				club_bl_eu[9], club_bl_eu[10], club_l1_eu[7], club_l1_eu[8], club_l1_eu[9], club_l1_eu[10], club_er_eu[4], club_er_eu[5], club_er_eu[6], club_er_eu[7], club_lp_eu[3], club_lp_eu[4], club_lp_eu[5], club_lp_eu[6], club_lp_eu[7], club_jpl_eu[4], 
				club_jpl_eu[5], club_jpl_eu[6], club_jpl_eu[7], club_sl_eu[4], club_sl_eu[5], club_sl_eu[6], club_sl_eu[7], club_fl_eu[4], club_fl_eu[5], club_fl_eu[6], club_fl_eu[7], club_slg_eu[4], club_slg_eu[5], club_slg_eu[6], club_slg_eu[7], club_en_eu[4], 
				club_en_eu[5], club_en_eu[6], club_en_eu[7], club_ek_eu[4], club_ek_eu[5], club_ek_eu[6], club_ek_eu[7], club_sld_eu[4], club_sld_eu[5], club_sld_eu[6], club_sld_eu[7], club_ba_eu[4], club_ba_eu[5], club_ba_eu[6], club_ba_eu[7], club_cssl_eu[4], 
				club_cssl_eu[5], club_cssl_eu[6], club_cssl_eu[7], club_plis_eu[3], club_plis_eu[4], club_plis_eu[5], club_plis_eu[6], club_plis_eu[7], club_ps_eu[3], club_ps_eu[4], club_ps_eu[5], club_ps_eu[6], club_ps_eu[7], club_hnl_eu[4], club_hnl_eu[5], 
				club_hnl_eu[6], club_hnl_eu[7], club_az_eu[4], club_az_eu[5], club_az_eu[6], club_az_eu[7], club_nl_eu[4], club_nl_eu[5], club_nl_eu[6], club_nl_eu[7], club_otp_eu[2], club_otp_eu[3], club_otp_eu[4], club_otp_eu[5], club_plb_eu[2], 
				club_plb_eu[3], club_plb_eu[4], club_plb_eu[5], club_ru_eu[2], club_ru_eu[3], club_ru_eu[4], club_ru_eu[5], club_plu_eu[2], club_plu_eu[3], club_plu_eu[4], club_plu_eu[5], club_slv_eu[2], club_slv_eu[3], club_slv_eu[4], club_slv_eu[5], 
				club_fin_eu[2], club_fin_eu[3], club_fin_eu[4], club_fin_eu[5], club_cl_eu[2], club_cl_eu[3], club_cl_eu[4], club_cl_eu[5], club_slr_eu[2], club_slr_eu[3], club_slr_eu[4], club_slr_eu[5], club_kaz_eu[2], club_kaz_eu[3], club_kaz_eu[4], 
				club_kos_eu[2], club_kos_eu[3], club_kos_eu[4], club_ilf_eu[2], club_ilf_eu[3], club_ilf_eu[4], club_boh_eu[2], club_boh_eu[3], club_boh_eu[4], club_arm_eu[2], club_arm_eu[3], club_arm_eu[4], club_bgl_eu[2], club_bgl_eu[3], club_bgl_eu[4], 
				club_lux_eu[2], club_lux_eu[3], club_lux_eu[4], club_mol_eu[2], club_mol_eu[3], club_mol_eu[4], club_all_eu[2], club_all_eu[3], club_all_eu[4], club_vl_eu[2], club_vl_eu[3], club_vl_eu[4], club_bel_eu[2], club_bel_eu[3], club_bel_eu[4], 
				club_and_eu[2], club_and_eu[3], club_and_eu[4], club_let_eu[2], club_let_eu[3], club_let_eu[4], club_pdi_eu[2], club_pdi_eu[3], club_pdi_eu[4], club_mal_eu[2], club_mal_eu[3], club_mal_eu[4], club_mcd_eu[2], club_mcd_eu[3], club_mcd_eu[4], 
				club_sls_eu[2], club_sls_eu[3], club_sls_eu[4], club_mont_eu[2], club_mont_eu[3], club_mont_eu[4], club_geo_eu[2], club_geo_eu[3], club_geo_eu[4], club_irn_eu[2], club_irn_eu[3], club_irn_eu[4], club_lun_eu[2], club_lun_eu[3], club_lun_eu[4], 
				club_cp_eu[2], club_cp_eu[3], club_cp_eu[4], club_sama_eu[2], club_sama_eu[3], club_sama_eu[4], club_nlg_eu[2], club_nlg_eu[3], club_nlg_eu[4], club_est_eu[2], club_est_eu[3], club_est_eu[4]]
	team_bank = table_special(team_bank, "atq")
	#Champions League
	_ucl_barrage_in = [club_pl_eu[4], club_sa_eu[4], club_liga_eu[4], club_bl_eu[4], club_l1_eu[4], club_er_eu[2], club_lp_eu[2], club_jpl_eu[2], club_sl_eu[2], club_fl_eu[1], club_slg_eu[1], club_en_eu[1], club_ek_eu[1], club_sld_eu[0], 
		                        club_ba_eu[0], club_cssl_eu[0], club_plis_eu[0], club_ps_eu[0], club_hnl_eu[0], club_az_eu[0], club_nl_eu[0], club_otp_eu[0], club_plb_eu[0], club_ru_eu[0], club_plu_eu[0], club_slv_eu[0], club_fin_eu[0], club_cl_eu[0], 
		                        club_slr_eu[0], club_kaz_eu[0], club_kos_eu[0], club_ilf_eu[0], club_boh_eu[0], club_arm_eu[0], club_bgl_eu[0], club_lux_eu[0], club_mol_eu[0], club_all_eu[0], club_vl_eu[0], club_bel_eu[0], club_and_eu[0], club_let_eu[0], 
		                        club_pdi_eu[0], club_mal_eu[0], club_mcd_eu[0], club_sls_eu[0], club_mont_eu[0], club_geo_eu[0], club_irn_eu[0], club_lun_eu[0], club_cp_eu[0], club_sama_eu[0], club_nlg_eu[0], club_est_eu[0]]
	club_qualif_ucl = elim_cup(_ucl_barrage_in, competition="Barrage - Ligue des Champions")
	club_ucl_league_phase = [club_qualif_ucl[0], club_qualif_ucl[1], club_pl_eu[0], club_pl_eu[1], club_pl_eu[2], club_pl_eu[3], club_sa_eu[0], club_sa_eu[1], club_sa_eu[2], club_sa_eu[3], club_liga_eu[0], club_liga_eu[1], club_liga_eu[2], 
							club_liga_eu[3], club_bl_eu[0], club_bl_eu[1], club_bl_eu[2], club_bl_eu[3], club_l1_eu[0], club_l1_eu[1], club_l1_eu[2], club_l1_eu[3], club_er_eu[0], club_er_eu[1], club_lp_eu[0], club_lp_eu[1], club_jpl_eu[0], club_jpl_eu[1], 
							club_sl_eu[0], club_sl_eu[1], club_fl_eu[0], club_slg_eu[0], club_en_eu[0], club_ek_eu[0]]
	club_ucl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, ucl_winner[0], club_ucl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue des Champions', 'tenant', ucl_winner[0].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	# v13.0.12 : le vainqueur de la Ligue Europa MONTE en Ligue des Champions même s'il était qualifié en Ligue Europa / Conférence par son championnat
	_vacated = []   # v13.0.12 : (tenant promu, remplaçant qui prend sa place de ligue) -> relevé des places, voir plus bas
	_promoted, team_bank, _repl = _promote_holder(
		uel_winner[0], _collect_eu_lists(locals()), _flat_names(_ucl_barrage_in) | _flat_names(club_ucl_league_phase), all_teams, team_bank)
	if _promoted is not None:
		club_ucl_league_phase.append(_promoted)
		_euro_log.append(('Ligue des Champions', 'tenant', uel_winner[0].nom, _promoted.nom, None))
		_vacated.append((uel_winner[0].nom, _repl.nom))
	else:
		club_ucl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, uel_winner[0], club_ucl_league_phase)
		all_teams.append(_inserted)
		_euro_log.append(('Ligue des Champions', 'tenant', uel_winner[0].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	# v11.7.5 : repère d'historique avant la phase de ligue (matchs de chaque club affichés au survol du classement)
	# v13.0.6 : participants de la Ligue des Champions (barrage + phase de ligue, tenants du titre et remplaçants compris)
	_ucl_names = {_c.nom for _c in _ucl_barrage_in} | {_c.nom for _c in club_ucl_league_phase}
	_lp_ucl_teams = dico_recre(club_ucl_league_phase)
	_lp_ucl_mark = phase_mark(_lp_ucl_teams)
	club_ucl_league_phase = table_league(league_phase(_lp_ucl_teams, competition="Ligue des Champions"))
	club_ucl_second_phase = []
	ucl_league_phase_data = [
		# v11.7.5 : + "matches"
		{"rank": i + 1, "name": club_ucl_league_phase[i].nom, "points": club_ucl_league_phase[i].point, "matches": phase_matches(club_ucl_league_phase[i], _lp_ucl_mark)}
		for i in range(len(club_ucl_league_phase))
	]
	#36
	print("UEFA Champions League - Phase de Ligue :")
	for ucl_league in range(len(club_ucl_league_phase)):
		print(f"{ucl_league + 1} - {club_ucl_league_phase[ucl_league].nom} : {club_ucl_league_phase[ucl_league].point}")
	a = 0
	for i in range(36):
		club = Club(club_ucl_league_phase[i].get_nom(), club_ucl_league_phase[i].get_atq(), club_ucl_league_phase[i].get_def())
		# Sans ceci, les 8 matchs de phase de ligue de CHAQUE club (y compris
		# ceux qui ne se qualifient pas pour la phase à élimination directe)
		# disparaissaient : ce nouvel objet Club, utilisé pour la suite de la
		# compétition, repartait avec un historique vide.
		club.historique = list(club_ucl_league_phase[i].historique)
		club_ucl_second_phase.append(club)
	# Les clubs non qualifiés pour la phase à élimination directe (37e et
	# au-delà n'existent pas ici, mais les moins bien classés du top 36 qui ne
	# passent pas le cut de europa_cup()) ne sont autrement JAMAIS renvoyés
	# nulle part : on les enregistre ici pour que leurs 8 matchs de phase de
	# ligue restent visibles sur leur fiche club.
	_CUP_PARTICIPANTS_LOG.extend(club_ucl_second_phase)
	print("---")
	print("UEFA Champions League - Phase éliminatoire :")
	ucl_winner = europa_cup(club_ucl_second_phase, competition="Ligue des Champions")
	economy.award_europe_cup_detail("Ligue des Champions", ucl_winner[4])
	ucl_winner[4]["league_phase"] = ucl_league_phase_data
	attach_penalty_shooters(ucl_winner[4], plist)
	ucl_winner[4]["champion_lineup"] = lineup_dict(plist, ucl_winner[0], clist=clist)
	ucl_winner[4]["finaliste_lineup"] = lineup_dict(plist, ucl_winner[1], clist=clist)
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == ucl_winner[0].nom:
			winners[i].ucl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(ucl_winner[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == ucl_winner[0].nom:
				winners[i].ucl += 1
	for l in range(len(plist)):
		if plist[l].club == ucl_winner[0].nom:
			plist[l].ucl += 1
	_credit_coach(clist, ucl_winner[0].nom, "ucl", label="Ligue des Champions")
	print("---")
	print(f"Onze de {ucl_winner[0].nom}: ")
	team_print_eleven(final_team(plist, ucl_winner[0]))
	print("---")
	print(f"Onze de {ucl_winner[1].nom}: ")
	team_print_eleven(final_team(plist, ucl_winner[1]))
	print("---")
	teamofthcomp(team_selection(ucl_winner[:4], plist), "the Champions League", ucl_winner[0])
	ucl_winner[4]["team_of_competition"], ucl_winner[4]["player_of_competition"] = team_of_competition_dict(
		team_selection(ucl_winner[:4], plist), ucl_winner[0]
	)
	print("---")
			
	#Europa League
	club_qualif_uel = list_from_list([club_qualif_ucl[2]])
	club_qualif_uel.append(club_sld_eu[2])
	club_qualif_uel.append(club_ba_eu[2])
	club_qualif_uel.append(club_cssl_eu[2])
	club_qualif_uel.append(club_plis_eu[2])
	club_qualif_uel.append(club_ps_eu[2])
	club_qualif_uel.append(club_hnl_eu[2])
	club_qualif_uel.append(club_az_eu[2])
	club_qualif_uel.append(club_nl_eu[2])
	_uel_barrage_in = list(club_qualif_uel)   # v13.0.6
	club_qualif_uel = elim_cup(club_qualif_uel, competition="Barrage - Ligue Europa")
	club_uel_league_phase = [club_qualif_uel[0], club_qualif_uel[1], club_pl_eu[5], club_sa_eu[5], club_liga_eu[5], club_bl_eu[5], club_l1_eu[5], club_fl_eu[2], club_slg_eu[2], club_en_eu[2], club_ek_eu[2], club_sld_eu[1], club_ba_eu[1], 
							club_cssl_eu[1]]
	# v13.0.12 : le vainqueur de la Conférence MONTE en Ligue Europa même s'il était qualifié en Conférence par son championnat
	_promoted, team_bank, _repl = _promote_holder(
		uecl_winner[0], _collect_eu_lists(locals()),
		_ucl_names | _flat_names(_uel_barrage_in) | _flat_names(club_qualif_uel) | _flat_names(club_uel_league_phase), all_teams, team_bank)   # v13.0.12 : _flat_names (club_qualif_uel contient une liste imbriquée)
	if _promoted is not None:
		club_uel_league_phase.append(_promoted)
		_euro_log.append(('Ligue Europa', 'tenant', uecl_winner[0].nom, _promoted.nom, None))
		_vacated.append((uecl_winner[0].nom, _repl.nom))
	else:
		club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, uecl_winner[0], club_uel_league_phase)
		all_teams.append(_inserted)
		_euro_log.append(('Ligue Europa', 'tenant', uecl_winner[0].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["pl"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["pl"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["sa"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["sa"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["liga"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["liga"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["bl"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["bl"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["l1"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["l1"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["er"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["er"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["lp"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["lp"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["jpl"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["jpl"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["sl"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["sl"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["fl"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["fl"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["slg"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["slg"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["en"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["en"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["ek"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["ek"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["sld"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["sld"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["ba"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["ba"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["cssl"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["cssl"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["plis"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["plis"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["ps"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["ps"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["hnl"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["hnl"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["az"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["az"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uel_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["nl"]], club_uel_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa', 'coupe', _cupd[_slot["nl"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	# v11.7.5 : repère d'historique avant la phase de ligue (matchs de chaque club affichés au survol du classement)
	# v13.0.6 : participants de la Ligue Europa, hors clubs déjà comptés en Ligue des Champions (le perdant du barrage retombe ici)
	_uel_names = ({_c.nom for _c in _uel_barrage_in} | {_c.nom for _c in club_uel_league_phase}) - _ucl_names
	_lp_uel_teams = dico_recre(club_uel_league_phase)
	_lp_uel_mark = phase_mark(_lp_uel_teams)
	club_uel_league_phase = table_league(league_phase(_lp_uel_teams, competition="Ligue Europa"))
	club_uel_second_phase = []
	uel_league_phase_data = [
		# v11.7.5 : + "matches"
		{"rank": i + 1, "name": club_uel_league_phase[i].nom, "points": club_uel_league_phase[i].point, "matches": phase_matches(club_uel_league_phase[i], _lp_uel_mark)}
		for i in range(len(club_uel_league_phase))
	]
	#36
	print("UEFA Europa League - Phase de Ligue :")
	for uel_league in range(len(club_uel_league_phase)):
		print(f"{uel_league + 1} - {club_uel_league_phase[uel_league].nom} : {club_uel_league_phase[uel_league].point}")
	a = 0
	for i in range(36):
		club = Club(club_uel_league_phase[i].get_nom(), club_uel_league_phase[i].get_atq(), club_uel_league_phase[i].get_def())
		club.historique = list(club_uel_league_phase[i].historique)
		club_uel_second_phase.append(club)
	_CUP_PARTICIPANTS_LOG.extend(club_uel_second_phase)
	print("---")
	print("UEFA Europa League - Phase éliminatoire :")
	uel_winner = europa_cup(club_uel_second_phase, competition="Ligue Europa")
	economy.award_europe_cup_detail("Ligue Europa", uel_winner[4])
	uel_winner[4]["league_phase"] = uel_league_phase_data
	attach_penalty_shooters(uel_winner[4], plist)
	uel_winner[4]["champion_lineup"] = lineup_dict(plist, uel_winner[0], clist=clist)
	uel_winner[4]["finaliste_lineup"] = lineup_dict(plist, uel_winner[1], clist=clist)
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == uel_winner[0].nom:
			winners[i].uel += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(uel_winner[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == uel_winner[0].nom:
				winners[i].uel += 1
	for l in range(len(plist)):
		if plist[l].club == uel_winner[0].nom:
			plist[l].uel += 1
	_credit_coach(clist, uel_winner[0].nom, "uel", label="Ligue Europa")
	print("---")
	print(f"Onze de {uel_winner[0].nom}: ")
	team_print_eleven(final_team(plist, uel_winner[0]))
	print("---")
	print(f"Onze de {uel_winner[1].nom}: ")
	team_print_eleven(final_team(plist, uel_winner[1]))
	print("---")
	teamofthcomp(team_selection(uel_winner[:4], plist), "the Europa League", uel_winner[0])
	uel_winner[4]["team_of_competition"], uel_winner[4]["player_of_competition"] = team_of_competition_dict(
		team_selection(uel_winner[:4], plist), uel_winner[0]
	)
	print("---")
			
	#Conference League
	club_qualif_uecl = list_from_list([club_qualif_uel[2]])
	club_qualif_uecl.append(club_otp_eu[1])
	club_qualif_uecl.append(club_plb_eu[1])
	club_qualif_uecl.append(club_ru_eu[1])
	club_qualif_uecl.append(club_plu_eu[1])
	club_qualif_uecl.append(club_slv_eu[1])
	club_qualif_uecl.append(club_fin_eu[1])
	club_qualif_uecl.append(club_cl_eu[1])
	club_qualif_uecl.append(club_slr_eu[1])
	club_qualif_uecl.append(club_kaz_eu[1])
	club_qualif_uecl.append(club_kos_eu[1])
	club_qualif_uecl.append(club_ilf_eu[1])
	club_qualif_uecl.append(club_boh_eu[1])
	club_qualif_uecl.append(club_arm_eu[1])
	club_qualif_uecl.append(club_bgl_eu[1])
	club_qualif_uecl.append(club_lux_eu[1])
	club_qualif_uecl.append(club_mol_eu[1])
	club_qualif_uecl.append(club_all_eu[1])
	club_qualif_uecl.append(club_vl_eu[1])
	club_qualif_uecl.append(club_bel_eu[1])
	club_qualif_uecl.append(club_and_eu[1])
	club_qualif_uecl.append(club_let_eu[1])
	club_qualif_uecl.append(club_pdi_eu[1])
	club_qualif_uecl.append(club_mal_eu[1])
	club_qualif_uecl.append(club_mcd_eu[1])
	club_qualif_uecl.append(club_sls_eu[1])
	club_qualif_uecl.append(club_mont_eu[1])
	club_qualif_uecl.append(club_geo_eu[1])
	club_qualif_uecl.append(club_irn_eu[1])
	club_qualif_uecl.append(club_lun_eu[1])
	club_qualif_uecl.append(club_cp_eu[1])
	club_qualif_uecl.append(club_sama_eu[1])
	club_qualif_uecl.append(club_nlg_eu[1])
	club_qualif_uecl.append(club_est_eu[1])
	_uecl_barrage_in = list(club_qualif_uecl)   # v13.0.6
	club_qualif_uecl = elim_cup(club_qualif_uecl, competition="Barrage - Ligue Europa Conférence")
	club_uecl_league_phase = [club_qualif_uecl[0], club_qualif_uecl[1], club_sa_eu[6], club_liga_eu[6], club_bl_eu[6], club_l1_eu[6], club_er_eu[3], club_jpl_eu[3], club_sl_eu[3], club_fl_eu[3], club_slg_eu[3], club_en_eu[3], club_ek_eu[3], 
	                        club_sld_eu[3], club_ba_eu[3], club_cssl_eu[3], club_plis_eu[2], club_ps_eu[2], club_hnl_eu[2], club_hnl_eu[3], club_az_eu[2], club_az_eu[3], club_nl_eu[2], club_nl_eu[3]]
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, pl_lcup, club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe_ligue', pl_lcup.nom, _inserted.nom, 'pl'))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, lp_lcup, club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe_ligue', lp_lcup.nom, _inserted.nom, 'lp'))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, plis_lcup, club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe_ligue', plis_lcup.nom, _inserted.nom, 'plis'))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, ps_lcup, club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe_ligue', ps_lcup.nom, _inserted.nom, 'ps'))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["otp"]], club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe', _cupd[_slot["otp"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["plb"]], club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe', _cupd[_slot["plb"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["ru"]], club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe', _cupd[_slot["ru"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["plu"]], club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe', _cupd[_slot["plu"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["slv"]], club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe', _cupd[_slot["slv"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["fin"]], club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe', _cupd[_slot["fin"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["cl"]], club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe', _cupd[_slot["cl"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	club_uecl_league_phase, team_bank, _inserted = new_team_euro(all_teams, team_bank, _cupd[_slot["slr"]], club_uecl_league_phase)
	all_teams.append(_inserted)
	_euro_log.append(('Ligue Europa Conférence', 'coupe', _cupd[_slot["slr"]].nom, _inserted.nom, None))   # v13.0.8 : journal des places (voir plus bas)
	# v11.7.5 : repère d'historique avant la phase de ligue (matchs de chaque club affichés au survol du classement)
	# v13.0.6 : participants de la Conférence, hors clubs déjà comptés plus haut ; PLACES RÉELLES de chaque championnat
	_uecl_names = ({_c.nom for _c in _uecl_barrage_in} | {_c.nom for _c in club_uecl_league_phase}) - _ucl_names - _uel_names
	# v13.0.8 : relevé COMPLET des places de la saison : pour chaque club engagé, sa coupe, sa voie d'accès (direct avec son rang final, barrage,
	# vainqueur de coupe nationale, vainqueur de coupe de la Ligue, tenant du titre, remplaçant tiré de la banque d'équipes) ; places de coupe
	# cédées (vainqueur déjà qualifié) à part. Remplace le simple comptage de la 13.0.6 (uefa_coef.record_europe compte aussi les places).
	# v13.0.12 : place de ligue libérée par un tenant promu : le remplaçant de la banque est relevé dans la coupe où il joue, « à la place de » ce tenant
	for _hn, _rn in _vacated:
		for _cp, _names_c in (("Ligue des Champions", _ucl_names), ("Ligue Europa", _uel_names), ("Ligue Europa Conférence", _uecl_names)):
			if _rn in _names_c:
				_euro_log.append((_cp, 'tenant', _hn, _rn, None))
				break
	_ins = {(_cp, _ni): (_rs, _wn, _lk) for _cp, _rs, _wn, _ni, _lk in _euro_log}
	for _cp, _rs, _wn, _ni, _lk in _euro_log:
		if _lk:
			_club_league.setdefault(_wn, _lk)
	_entries = []
	for _cp, _names_c, _barr_c in (("Ligue des Champions", _ucl_names, _ucl_barrage_in), ("Ligue Europa", _uel_names, _uel_barrage_in),
	                               ("Ligue Europa Conférence", _uecl_names, _uecl_barrage_in)):
		_barr_names = {_c.nom for _c in _barr_c}
		for _n in sorted(_names_c):
			_lgk = _club_league.get(_n)
			_wanted = None
			if (_cp, _n) in _ins:
				_rs, _wn, _lk = _ins[(_cp, _n)]
				if _wn != _n:
					_route, _wanted = "remplaçant", _wn
				elif _rs == "tenant":
					_route = "tenant"
				else:
					_route = "coupe_ligue" if _rs == "coupe_ligue" else "coupe"
			elif _n in _barr_names:
				_route = "barrage"
			else:
				_route = "direct"
			_pos = None
			if _route == "direct" and _lgk and _lgk in _lg:
				_pos = next((_i + 1 for _i, _c in enumerate(_lg[_lgk]) if _c.nom == _n), None)
			_entries.append({"comp": _cp, "club": _n, "league": _lgk, "route": _route, "pos": _pos, "wanted": _wanted})
	for _cp, _rs, _wn, _ni, _lk in _euro_log:
		if _rs in ("coupe", "coupe_ligue") and _wn != _ni:   # vainqueur déjà qualifié : sa place est cédée au remplaçant
			_entries.append({"comp": _cp, "club": _wn, "league": _club_league.get(_wn), "route": "cédée", "pos": None, "wanted": _ni})
	uefa_coef.record_europe(_entries, _league_country)
	_lp_uecl_teams = dico_recre(club_uecl_league_phase)
	_lp_uecl_mark = phase_mark(_lp_uecl_teams)
	club_uecl_league_phase = table_league(league_phase(_lp_uecl_teams, competition="Ligue Europa Conférence"))
	club_uecl_second_phase = []
	uecl_league_phase_data = [
		# v11.7.5 : + "matches"
		{"rank": i + 1, "name": club_uecl_league_phase[i].nom, "points": club_uecl_league_phase[i].point, "matches": phase_matches(club_uecl_league_phase[i], _lp_uecl_mark)}
		for i in range(len(club_uecl_league_phase))
	]
	#36
	print("UEFA Europa Conférence League - Phase de Ligue :")
	for uecl_league in range(len(club_uecl_league_phase)):
		print(f"{uecl_league + 1} - {club_uecl_league_phase[uecl_league].nom} : {club_uecl_league_phase[uecl_league].point}")
	a = 0
	for i in range(36):
		club = Club(club_uecl_league_phase[i].get_nom(), club_uecl_league_phase[i].get_atq(), club_uecl_league_phase[i].get_def())
		club.historique = list(club_uecl_league_phase[i].historique)
		club_uecl_second_phase.append(club)
	_CUP_PARTICIPANTS_LOG.extend(club_uecl_second_phase)
	print("---")
	print("UEFA Europa Conférence League - Phase éliminatoire :")
	uecl_winner = europa_cup(club_uecl_second_phase, competition="Ligue Europa Conférence")
	economy.award_europe_cup_detail("Ligue Europa Conférence", uecl_winner[4])
	uecl_winner[4]["league_phase"] = uecl_league_phase_data
	attach_penalty_shooters(uecl_winner[4], plist)
	uecl_winner[4]["champion_lineup"] = lineup_dict(plist, uecl_winner[0], clist=clist)
	uecl_winner[4]["finaliste_lineup"] = lineup_dict(plist, uecl_winner[1], clist=clist)
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == uecl_winner[0].nom:
			winners[i].uecl += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(uecl_winner[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == uecl_winner[0].nom:
				winners[i].uecl += 1
	for l in range(len(plist)):
		if plist[l].club == uecl_winner[0].nom:
			plist[l].uecl += 1
	_credit_coach(clist, uecl_winner[0].nom, "uecl", label="Ligue Europa Conférence")
	print("---")
	print(f"Onze de {uecl_winner[0].nom}: ")
	team_print_eleven(final_team(plist, uecl_winner[0]))
	print("---")
	print(f"Onze de {uecl_winner[1].nom}: ")
	team_print_eleven(final_team(plist, uecl_winner[1]))
	print("---")
	teamofthcomp(team_selection(uecl_winner[:4], plist), "the Conférence League", uecl_winner[0])
	uecl_winner[4]["team_of_competition"], uecl_winner[4]["player_of_competition"] = team_of_competition_dict(
		team_selection(uecl_winner[:4], plist), uecl_winner[0]
	)
	print("---")

	#Angleterre
	winners, plist = process_super_cup(CFG_PL, {"pl": club_pl}, pl_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_PL, {"pl": club_pl, "pl2": club_pl2, "pl3": club_pl3}, winners, plist, clist)
	pl_cup, pl_lcup = _cups["pl_cup"], _cups["pl_lcup"]
	club_pl, club_pl2, club_pl3 = apply_promotion_pl(club_pl, club_pl2, club_pl3, promu_pl, promu_pl2)
	new_club_pl, plist = process_mercato(club_pl, 20, plist, clist, buyback=False)
	new_club_pl2, plist = process_mercato(club_pl2, 24, plist, clist, buyback=True)
	new_club_pl3, plist = process_mercato(club_pl3, 24, plist, clist, buyback=True)
	print("↓↓↓")
	club_pl = process_league_table(new_club_pl, lambda c: table_league(classic_league(c)), "Premier League", datea, dateb)
	winners, plist = process_champion_trophy(club_pl[0], winners, plist, "pl", clist, label="Premier League")
	club_pl2 = process_league_table(new_club_pl2, lambda c: table_league(classic_league(c)), "Championship", datea, dateb)
	club_pl3 = process_league_table(new_club_pl3, lambda c: table_league(classic_league(c)), "League One", datea, dateb)
	promu_pl, promu_pl2 = compute_next_promu_pl(club_pl, club_pl2, club_pl3, datea, dateb)
	process_featured_team(CFG_PL, {"pl": club_pl}, plist, clist)
	
	#Espagne
	winners, plist = process_super_cup(CFG_LIGA, {"liga": club_liga}, liga_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_LIGA, {"liga": club_liga, "liga2": club_liga2, "liga3": club_liga3}, winners, plist, clist)
	liga_cup = _cups["liga_cup"]
	club_liga, club_liga2, club_liga3, promu_liga, promu_liga2, winners, plist = process_league_liga(club_liga, club_liga2, club_liga3, promu_liga, promu_liga2, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_LIGA, {"liga": club_liga}, plist, clist)

	#Italie
	winners, plist = process_super_cup(CFG_SA, {"sa": club_sa}, sa_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_SA, {"sa": club_sa, "sa2": club_sa2, "sa3": club_sa3}, winners, plist, clist)
	sa_cup = _cups["sa_cup"]
	club_sa, club_sa2, club_sa3, promu_sa, promu_sa2, winners, plist = process_league_sa(club_sa, club_sa2, club_sa3, promu_sa, promu_sa2, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_SA, {"sa": club_sa}, plist, clist)

	#Allemagne
	winners, plist = process_super_cup(CFG_BL, {"bl": club_bl}, bl_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_BL, {"bl": club_bl, "bl2": club_bl2, "bl3": club_bl3}, winners, plist, clist)
	bl_cup = _cups["bl_cup"]
	club_bl, club_bl2, club_bl3, promu_bl, promu_bl2, winners, plist = process_league_bl(club_bl, club_bl2, club_bl3, promu_bl, promu_bl2, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_BL, {"bl": club_bl}, plist, clist)

	#France
	winners, plist = process_super_cup(CFG_L1, {"l1": club_l1}, l1_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_L1, {"l1": club_l1, "l12": club_l12, "l13": club_l13}, winners, plist, clist)
	l1_cup = _cups["l1_cup"]
	club_l1, club_l12, club_l13, promu_l1, promu_l12, winners, plist = process_league_l1(club_l1, club_l12, club_l13, promu_l1, promu_l12, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_L1, {"l1": club_l1}, plist, clist)

	#Pays Bas
	winners, plist = process_super_cup(CFG_ER, {"er": club_er}, er_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_ER, {"er": club_er, "er2": club_er2}, winners, plist, clist)
	er_cup = _cups["er_cup"]
	club_er, club_er2, promu_er, winners, plist = process_league_er(club_er, club_er2, promu_er, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_ER, {"er": club_er}, plist, clist)

	#Portugal
	winners, plist = process_super_cup(CFG_LP, {"lp": club_lp}, lp_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_LP, {"lp": club_lp, "lp2": club_lp2, "lp3": club_lp3}, winners, plist, clist)
	lp_cup = _cups["lp_cup"]
	lp_lcup = _cups["lp_lcup"]
	club_lp, club_lp2, club_lp3, promu_lp, promu_lp2, winners, plist = process_league_lp(club_lp, club_lp2, club_lp3, promu_lp, promu_lp2, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_LP, {"lp": club_lp}, plist, clist)

	#Turquie
	winners, plist = process_super_cup(CFG_SL, {"sl": club_sl}, sl_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_SL, {"sl": club_sl, "sl2": club_sl2}, winners, plist, clist)
	sl_cup = _cups["sl_cup"]
	club_sl, club_sl2, promu_sl, winners, plist = process_league_sl(club_sl, club_sl2, promu_sl, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_SL, {"sl": club_sl}, plist, clist)

	#Belgique
	winners, plist = process_super_cup(CFG_JPL, {"jpl": club_jpl}, jpl_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_JPL, {"jpl": club_jpl, "jpl2": club_jpl2, "jpl3": club_jpl3}, winners, plist, clist)
	jpl_cup = _cups["jpl_cup"]
	club_jpl, club_jpl2, club_jpl3 = apply_promotion_jpl(club_jpl, club_jpl2, club_jpl3, promu_jpl, promu_jpl2)
	new_club_jpl, plist = process_mercato(club_jpl, 18, plist, clist, buyback=False)
	new_club_jpl2, plist = process_mercato(club_jpl2, 15, plist, clist, buyback=True)
	new_club_jpl3, plist = process_mercato(club_jpl3, 28, plist, clist, buyback=True)
	print("↓↓↓")
	# Depuis 2026-27 : la Jupiler Pro League se joue à 18 équipes en une
	# seule phase (saison régulière), sans plus aucun play-off de titre ni
	# de maintien — d'où la suppression de jpl_league() ici.
	club_jpl = process_league_table(new_club_jpl, lambda c: table_league(classic_league(c)), "Jupiler Pro League", datea, dateb)
	winners, plist = process_champion_trophy(club_jpl[0], winners, plist, "jpl", clist, label="Jupiler Pro League")
	club_jpl2 = process_league_table(new_club_jpl2, lambda c: table_league(classic_league(c)), "Challenger Pro League", datea, dateb)
	# National Division 1 : 2 groupes fixes de taille inégale (16 VV / 12 FFA,
	# reflet du vrai partage linguistique belge), sur le principe des
	# championnats multi-groupes façon Espagne (cf. Primera RFEF) — un simple
	# découpage par tranche suffit ici (pas besoin de la fonction générique
	# multi_group_classic_league, prévue pour des groupes de taille égale).
	club_vv = table_league(classic_league(new_club_jpl3[0:16]))
	club_ffa = table_league(classic_league(new_club_jpl3[16:28]))
	print(f"Vainqueur National Division 1 (VV) {datea}/{dateb} : {club_vv[0].nom} avec {club_vv[0].point}")
	for i in range(len(club_vv) - 1):
			print(f"{i + 2} - {club_vv[i + 1].nom} ({club_vv[i + 1].atq}, {club_vv[i + 1].defense}) avec {club_vv[i + 1].point}")
	print("↓↓↓")
	print(f"Vainqueur National Division 1 (FFA) {datea}/{dateb} : {club_ffa[0].nom} avec {club_ffa[0].point}")
	for i in range(len(club_ffa) - 1):
			print(f"{i + 2} - {club_ffa[i + 1].nom} ({club_ffa[i + 1].atq}, {club_ffa[i + 1].defense}) avec {club_ffa[i + 1].point}")
	print("↓↓↓")
	club_jpl3 = club_vv + club_ffa
	promu_jpl, promu_jpl2 = compute_next_promu_jpl(club_jpl, club_jpl2, club_vv, club_ffa, datea, dateb)
	process_featured_team(CFG_JPL, {"jpl": club_jpl}, plist, clist)

	#Tchéquie
	winners, plist = process_super_cup(CFG_FL, {"fl": club_fl}, fl_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_FL, {"fl": club_fl, "fl2": club_fl2}, winners, plist, clist)
	fl_cup = _cups["fl_cup"]
	club_fl, club_fl2, promu_fl, winners, plist = process_league_fl(club_fl, club_fl2, promu_fl, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_FL, {"fl": club_fl}, plist, clist)

	#Grèce
	winners, plist, _cups = process_national_cups(CFG_SLG, {"slg": club_slg, "slg2": club_slg2}, winners, plist, clist)
	slg_cup = _cups["slg_cup"]
	club_slg, club_slg2, promu_slg, winners, plist = process_league_slg(club_slg, club_slg2, promu_slg, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_SLG, {"slg": club_slg}, plist, clist)

	#Norvège
	winners, plist = process_super_cup(CFG_EN, {"en": club_en}, en_cup, winners, plist, domestic_supercups, clist)
	# v11.10.0 : la NM Cup accueille aussi les clubs de 2. divisjon (en3)
	winners, plist, _cups = process_national_cups(CFG_EN, {"en": club_en, "en2": club_en2, "en3": club_en3}, winners, plist, clist)
	en_cup = _cups["en_cup"]
	# v11.10.0 : process_league_en gère maintenant la 2. divisjon (club_en3, promu_en2)
	club_en, club_en2, club_en3, promu_en, promu_en2, winners, plist = process_league_en(club_en, club_en2, club_en3, promu_en, promu_en2, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_EN, {"en": club_en}, plist, clist)

	#Pologne
	winners, plist = process_super_cup(CFG_EK, {"ek": club_ek}, ek_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_EK, {"ek": club_ek, "ek2": club_ek2}, winners, plist, clist)
	ek_cup = _cups["ek_cup"]
	club_ek, club_ek2, promu_ek, winners, plist = process_league_ek(club_ek, club_ek2, promu_ek, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_EK, {"ek": club_ek}, plist, clist)

	#Danemark
	winners, plist, _cups = process_national_cups(CFG_SLD, {"sld": club_sld, "sld2": club_sld2, "sld3": club_sld3}, winners, plist, clist)
	sld_cup = _cups["sld_cup"]
	club_sld, club_sld2, club_sld3, promu_sld, promu_sld2, winners, plist = process_league_sld(club_sld, club_sld2, club_sld3, promu_sld, promu_sld2, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_SLD, {"sld": club_sld}, plist, clist)

	#Autriche
	# v12.16.0 : la OFB Cup accueille aussi les meilleurs clubs de Regionalliga (ba3), cf. regionalliga_at.CUP_REGIONALLIGA_SLOTS
	winners, plist, _cups = process_national_cups(CFG_BA, {"ba": club_ba, "ba2": club_ba2, "ba3": regionalliga_at.cup_entrants(club_ba3)}, winners, plist, clist)
	ba_cup = _cups["ba_cup"]
	# v12.16.0 : process_league_ba gère maintenant la Regionalliga (club_ba3, promu_ba2, ba3_regions)
	club_ba, club_ba2, club_ba3, promu_ba, promu_ba2, ba3_regions, winners, plist = process_league_ba(club_ba, club_ba2, club_ba3, promu_ba, promu_ba2, ba3_regions, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_BA, {"ba": club_ba}, plist, clist)

	#Suisse
	winners, plist, _cups = process_national_cups(CFG_CSSL, {"cssl": club_cssl, "cssl2": club_cssl2, "cssl3": club_cssl3}, winners, plist, clist)
	cssl_cup = _cups["cssl_cup"]
	club_cssl, club_cssl2, club_cssl3, promu_cssl, promu_cssl2, winners, plist = process_league_cssl(club_cssl, club_cssl2, club_cssl3, promu_cssl, promu_cssl2, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_CSSL, {"cssl": club_cssl}, plist, clist)

	#Israël
	winners, plist = process_super_cup(CFG_PLIS, {"plis": club_plis}, plis_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_PLIS, {"plis": club_plis, "plis2": club_plis2}, winners, plist, clist)
	plis_cup = _cups["plis_cup"]
	plis_lcup = _cups["plis_lcup"]
	club_plis, club_plis2, promu_plis, winners, plist = process_league_plis(club_plis, club_plis2, promu_plis, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_PLIS, {"plis": club_plis}, plist, clist)

	#Écosse
	winners, plist, _cups = process_national_cups(CFG_PS, {"ps": club_ps, "ps2": club_ps2}, winners, plist, clist)
	ps_cup = _cups["ps_cup"]
	ps_lcup = _cups["ps_lcup"]
	club_ps, club_ps2, promu_ps, winners, plist = process_league_ps(club_ps, club_ps2, promu_ps, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_PS, {"ps": club_ps}, plist, clist)

	#Croatie
	winners, plist, _cups = process_national_cups(CFG_HNL, {"hnl": club_hnl, "hnl2": club_hnl2, "hnl3": club_hnl3}, winners, plist, clist)
	hnl_cup = _cups["hnl_cup"]
	club_hnl, club_hnl2, club_hnl3, promu_hnl, promu_hnl2, winners, plist = process_league_hnl(club_hnl, club_hnl2, club_hnl3, promu_hnl, promu_hnl2, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_HNL, {"hnl": club_hnl}, plist, clist)

	#Azerbaïdjan
	winners, plist, _cups = process_national_cups(CFG_AZ, {"az": club_az, "az2": club_az2}, winners, plist, clist)
	az_cup = _cups["az_cup"]
	club_az, club_az2, promu_az, winners, plist = process_league_az(club_az, club_az2, promu_az, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_AZ, {"az": club_az}, plist, clist)

	#Slovaquie
	winners, plist, _cups = process_national_cups(CFG_NL, {"nl": club_nl, "nl2": club_nl2}, winners, plist, clist)
	nl_cup = _cups["nl_cup"]
	club_nl, club_nl2, promu_nl, winners, plist = process_league_nl(club_nl, club_nl2, promu_nl, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_NL, {"nl": club_nl}, plist, clist)

	#Hongrie
	winners, plist, _cups = process_national_cups(CFG_OTP, {"otp": club_otp, "otp2": club_otp2}, winners, plist, clist)
	otp_cup = _cups["otp_cup"]
	club_otp, club_otp2, promu_otp, winners, plist = process_league_otp(club_otp, club_otp2, promu_otp, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_OTP, {"otp": club_otp}, plist, clist)

	#Bulgarie
	winners, plist = process_super_cup(CFG_PLB, {"plb": club_plb}, plb_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_PLB, {"plb": club_plb, "plb2": club_plb2}, winners, plist, clist)
	plb_cup = _cups["plb_cup"]
	club_plb, club_plb2, promu_plb, winners, plist = process_league_plb(club_plb, club_plb2, promu_plb, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_PLB, {"plb": club_plb}, plist, clist)

	#Russie
	winners, plist = process_super_cup(CFG_RU, {"ru": club_ru}, ru_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_RU, {"ru": club_ru, "ru2": club_ru2}, winners, plist, clist)
	ru_cup = _cups["ru_cup"]
	ru_lcup = _cups["ru_lcup"]
	club_ru, club_ru2, promu_ru, winners, plist = process_league_ru(club_ru, club_ru2, promu_ru, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_RU, {"ru": club_ru}, plist, clist)

	#Ukraine
	winners, plist, _cups = process_national_cups(CFG_PLU, {"plu": club_plu, "plu2": club_plu2}, winners, plist, clist)
	plu_lcup = _cups["plu_lcup"]
	plu_cup = plu_lcup  # correctif : plu_cup (utilisé pour la qualif. Conference League) était
	                    # une impasse — jamais mis à jour avec le vainqueur réel de la coupe.
	club_plu, club_plu2, promu_plu, winners, plist = process_league_plu(club_plu, club_plu2, promu_plu, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_PLU, {"plu": club_plu}, plist, clist)

	#Slovénie
	winners, plist = process_super_cup(CFG_SLV, {"slv": club_slv}, slv_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_SLV, {"slv": club_slv, "slv2": club_slv2}, winners, plist, clist)
	slv_cup = _cups["slv_cup"]
	club_slv, club_slv2, promu_slv, winners, plist = process_league_slv(club_slv, club_slv2, promu_slv, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_SLV, {"slv": club_slv}, plist, clist)

	#Finlande
	winners, plist, _cups = process_national_cups(CFG_FIN, {"fin": club_fin, "fin2": club_fin2}, winners, plist, clist)
	fin_cup = _cups["fin_cup"]
	fin_lcup = _cups["fin_lcup"]
	club_fin, club_fin2, promu_fin, winners, plist = process_league_fin(club_fin, club_fin2, promu_fin, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_FIN, {"fin": club_fin}, plist, clist)

	#Chypre
	winners, plist = process_super_cup(CFG_CL, {"cl": club_cl}, cl_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_CL, {"cl": club_cl, "cl2": club_cl2}, winners, plist, clist)
	cl_cup = _cups["cl_cup"]
	club_cl, club_cl2, promu_cl, winners, plist = process_league_cl(club_cl, club_cl2, promu_cl, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_CL, {"cl": club_cl}, plist, clist)

	#Roumanie
	winners, plist = process_super_cup(CFG_SLR, {"slr": club_slr}, slr_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_SLR, {"slr": club_slr, "slr2": club_slr2}, winners, plist, clist)
	slr_cup = _cups["slr_cup"]
	club_slr, club_slr2, promu_slr, winners, plist = process_league_slr(club_slr, club_slr2, promu_slr, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_SLR, {"slr": club_slr}, plist, clist)

	#Kazakhstan
	winners, plist = process_super_cup(CFG_KAZ, {"kaz": club_kaz}, kaz_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_KAZ, {"kaz": club_kaz, "kaz2": club_kaz2}, winners, plist, clist)
	kaz_cup = _cups["kaz_cup"]
	club_kaz, club_kaz2, promu_kaz, winners, plist = process_league_kaz(club_kaz, club_kaz2, promu_kaz, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_KAZ, {"kaz": club_kaz}, plist, clist)

	#Kosovo
	winners, plist = process_super_cup(CFG_KOS, {"kos": club_kos}, kos_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_KOS, {"kos": club_kos, "kos2": club_kos2}, winners, plist, clist)
	kos_cup = _cups["kos_cup"]
	club_kos, club_kos2, promu_kos, winners, plist = process_league_kos(club_kos, club_kos2, promu_kos, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_KOS, {"kos": club_kos}, plist, clist)

	#Îles Féroé
	winners, plist = process_super_cup(CFG_ILF, {"ilf": club_ilf}, ilf_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_ILF, {"ilf": club_ilf, "ilf2": club_ilf2}, winners, plist, clist)
	ilf_cup = _cups["ilf_cup"]
	club_ilf, club_ilf2, promu_ilf, winners, plist = process_league_ilf(club_ilf, club_ilf2, promu_ilf, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_ILF, {"ilf": club_ilf}, plist, clist)

	#Bosnie-Herzegovine
	winners, plist, _cups = process_national_cups(CFG_BOH, {"boh": club_boh, "boh2": club_boh2}, winners, plist, clist)
	boh_cup = _cups["boh_cup"]
	club_boh, club_boh2, promu_boh, winners, plist = process_league_boh(club_boh, club_boh2, promu_boh, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_BOH, {"boh": club_boh}, plist, clist)

	#Arménie
	winners, plist = process_super_cup(CFG_ARM, {"arm": club_arm}, arm_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_ARM, {"arm": club_arm, "arm2": club_arm2}, winners, plist, clist)
	arm_cup = _cups["arm_cup"]
	club_arm, club_arm2, promu_arm, winners, plist = process_league_arm(club_arm, club_arm2, promu_arm, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_ARM, {"arm": club_arm}, plist, clist)

	#Luxembourg
	winners, plist, _cups = process_national_cups(CFG_BGL, {"bgl": club_bgl}, winners, plist, clist)
	bgl_cup = _cups["bgl_cup"]
	club_bgl, winners, plist = process_league_bgl(club_bgl, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_BGL, {"bgl": club_bgl}, plist, clist)

	#Albanie
	winners, plist = process_super_cup(CFG_LUX, {"lux": club_lux}, lux_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_LUX, {"lux": club_lux, "lux2": club_lux2}, winners, plist, clist)
	lux_cup = _cups["lux_cup"]
	club_lux, club_lux2, promu_lux, winners, plist = process_league_lux(club_lux, club_lux2, promu_lux, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_LUX, {"lux": club_lux}, plist, clist)

	#Moldavie
	winners, plist = process_super_cup(CFG_MOL, {"mol": club_mol}, mol_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_MOL, {"mol": club_mol, "mol2": club_mol2}, winners, plist, clist)
	mol_cup = _cups["mol_cup"]
	club_mol, club_mol2, promu_mol, winners, plist = process_league_mol(club_mol, club_mol2, promu_mol, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_MOL, {"mol": club_mol}, plist, clist)

	#Suède
	winners, plist, _cups = process_national_cups(CFG_ALL, {"all": club_all, "all2": club_all2}, winners, plist, clist)
	all_cup = _cups["all_cup"]
	club_all, club_all2, promu_all, winners, plist = process_league_all(club_all, club_all2, promu_all, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_ALL, {"all": club_all}, plist, clist)

	#Islande
	winners, plist = process_super_cup(CFG_VL, {"vl": club_vl}, vl_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_VL, {"vl": club_vl, "vl2": club_vl2}, winners, plist, clist)
	vl_cup = _cups["vl_cup"]
	club_vl, club_vl2, promu_vl, winners, plist = process_league_vl(club_vl, club_vl2, promu_vl, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_VL, {"vl": club_vl}, plist, clist)

	#Bélarus
	winners, plist = process_super_cup(CFG_BEL, {"bel": club_bel}, bel_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_BEL, {"bel": club_bel, "bel2": club_bel2}, winners, plist, clist)
	bel_cup = _cups["bel_cup"]
	club_bel, club_bel2, promu_bel, winners, plist = process_league_bel(club_bel, club_bel2, promu_bel, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_BEL, {"bel": club_bel}, plist, clist)

	#Andorre
	winners, plist = process_super_cup(CFG_AND, {"and": club_and}, and_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_AND, {"and": club_and}, winners, plist, clist)
	and_cup = _cups["and_cup"]
	new_club_and, plist = process_mercato(club_and, 10, plist, clist, buyback=False)
	print("↓↓↓")
	club_and = process_league_table(new_club_and, lambda c: table_league(three_match_league(c)), "Primera Divisió", datea, dateb)
	winners, plist = process_champion_trophy(club_and[0], winners, plist, "ando", clist, label="Primera Divisió")
	process_featured_team(CFG_AND, {"and": club_and}, plist, clist)

	#Lettonie
	winners, plist = process_super_cup(CFG_LET, {"let": club_let}, let_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_LET, {"let": club_let, "let2": club_let2}, winners, plist, clist)
	let_cup = _cups["let_cup"]
	club_let, club_let2, promu_let, winners, plist = process_league_let(club_let, club_let2, promu_let, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_LET, {"let": club_let}, plist, clist)

	#République d'Irlande
	winners, plist = process_super_cup(CFG_PDI, {"pdi": club_pdi}, pdi_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_PDI, {"pdi": club_pdi, "pdi2": club_pdi2}, winners, plist, clist)
	pdi_cup = _cups["pdi_cup"]
	club_pdi, club_pdi2, promu_pdi, winners, plist = process_league_pdi(club_pdi, club_pdi2, promu_pdi, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_PDI, {"pdi": club_pdi}, plist, clist)

	#Malte
	winners, plist = process_super_cup(CFG_MAL, {"mal": club_mal}, mal_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_MAL, {"mal": club_mal, "mal2": club_mal2}, winners, plist, clist)
	mal_cup = _cups["mal_cup"]
	club_mal, club_mal2, promu_mal, winners, plist = process_league_mal(club_mal, club_mal2, promu_mal, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_MAL, {"mal": club_mal}, plist, clist)

	#Macédoine du Nord
	winners, plist = process_super_cup(CFG_MCD, {"mcd": club_mcd}, mcd_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_MCD, {"mcd": club_mcd, "mcd2": club_mcd2}, winners, plist, clist)
	mcd_cup = _cups["mcd_cup"]
	club_mcd, club_mcd2, promu_mcd, winners, plist = process_league_mcd(club_mcd, club_mcd2, promu_mcd, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_MCD, {"mcd": club_mcd}, plist, clist)

	#Serbie
	winners, plist, _cups = process_national_cups(CFG_SLS, {"sls": club_sls, "sls2": club_sls2}, winners, plist, clist)
	sls_cup = _cups["sls_cup"]
	club_sls, club_sls2, promu_sls, winners, plist = process_league_sls(club_sls, club_sls2, promu_sls, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_SLS, {"sls": club_sls}, plist, clist)

	#Monténégro
	winners, plist, _cups = process_national_cups(CFG_MONT, {"mont": club_mont, "mont2": club_mont2}, winners, plist, clist)
	mont_cup = _cups["mont_cup"]
	club_mont, club_mont2, promu_mont, winners, plist = process_league_mont(club_mont, club_mont2, promu_mont, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_MONT, {"mont": club_mont}, plist, clist)

	#Géorgie
	winners, plist = process_super_cup(CFG_GEO, {"geo": club_geo}, geo_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_GEO, {"geo": club_geo, "geo2": club_geo2}, winners, plist, clist)
	geo_cup = _cups["geo_cup"]
	club_geo, club_geo2, promu_geo, winners, plist = process_league_geo(club_geo, club_geo2, promu_geo, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_GEO, {"geo": club_geo}, plist, clist)

	#Irlande du Nord
	winners, plist = process_super_cup(CFG_IRN, {"irn": club_irn}, irn_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_IRN, {"irn": club_irn, "irn2": club_irn2}, winners, plist, clist)
	irn_cup = _cups["irn_cup"]
	club_irn, club_irn2, promu_irn, winners, plist = process_league_irn(club_irn, club_irn2, promu_irn, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_IRN, {"irn": club_irn}, plist, clist)

	#Lituanie
	winners, plist = process_super_cup(CFG_LUN, {"lun": club_lun}, lun_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_LUN, {"lun": club_lun, "lun2": club_lun2}, winners, plist, clist)
	lun_cup = _cups["lun_cup"]
	club_lun, club_lun2, promu_lun, winners, plist = process_league_lun(club_lun, club_lun2, promu_lun, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_LUN, {"lun": club_lun}, plist, clist)

	#Pays de Galles
	winners, plist, _cups = process_national_cups(CFG_CP, {"cp": club_cp, "cp2": club_cp2}, winners, plist, clist)
	cp_cup = _cups["cp_cup"]
	club_cp, club_cp2, promu_cp, winners, plist = process_league_cp(club_cp, club_cp2, promu_cp, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_CP, {"cp": club_cp}, plist, clist)

	#Saint-Marin
	winners, plist = process_super_cup(CFG_SAMA, {"sama": club_sama}, sama_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_SAMA, {"sama": club_sama}, winners, plist, clist)
	sama_cup = _cups["sama_cup"]
	club_sama, winners, plist = process_league_sama(club_sama, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_SAMA, {"sama": club_sama}, plist, clist)

	#Gibraltar
	winners, plist = process_super_cup(CFG_NLG, {"nlg": club_nlg}, nlg_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_NLG, {"nlg": club_nlg}, winners, plist, clist)
	nlg_cup = _cups["nlg_cup"]
	club_nlg, winners, plist = process_league_nlg(club_nlg, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_NLG, {"nlg": club_nlg}, plist, clist)

	#Estonie
	winners, plist = process_super_cup(CFG_EST, {"est": club_est}, est_cup, winners, plist, domestic_supercups, clist)
	winners, plist, _cups = process_national_cups(CFG_EST, {"est": club_est, "est2": club_est2}, winners, plist, clist)
	est_cup = _cups["est_cup"]
	club_est, club_est2, promu_est, winners, plist = process_league_est(club_est, club_est2, promu_est, winners, plist, clist, datea, dateb)
	process_featured_team(CFG_EST, {"est": club_est}, plist, clist)

	return EuropeResult(
		ucl_winner=ucl_winner,
		club_pl=club_pl,
		club_liga=club_liga,
		club_sa=club_sa,
		club_l1=club_l1,
		club_bl=club_bl,
		club_lp=club_lp,
		club_er=club_er,
		club_sl=club_sl,
		club_jpl=club_jpl,
		club_ba=club_ba,
		club_ps=club_ps,
		uel_winner=uel_winner,
		club_plu=club_plu,
		club_sls=club_sls,
		club_fl=club_fl,
		club_cssl=club_cssl,
		club_hnl=club_hnl,
		club_sld=club_sld,
		club_en=club_en,
		club_slg=club_slg,
		club_vl=club_vl,
		club_cl=club_cl,
		club_all=club_all,
		club_ek=club_ek,
		club_otp=club_otp,
		club_az=club_az,
		club_slr=club_slr,
		club_bgl=club_bgl,
		club_plb=club_plb,
		club_nl=club_nl,
		club_pdi=club_pdi,
		club_cp=club_cp,
		club_nlg=club_nlg,
		uecl_winner=uecl_winner,
		club_plis=club_plis,
		club_lux=club_lux,
		club_ru=club_ru,
		club_slv=club_slv,
		club_fin=club_fin,
		club_kaz=club_kaz,
		club_kos=club_kos,
		club_ilf=club_ilf,
		club_boh=club_boh,
		club_arm=club_arm,
		club_bel=club_bel,
		club_mol=club_mol,
		club_and=club_and,
		club_let=club_let,
		club_mal=club_mal,
		club_mcd=club_mcd,
		club_mont=club_mont,
		club_geo=club_geo,
		club_irn=club_irn,
		usc_winner=usc_winner,
		club_pl2=club_pl2,
		promu_pl=promu_pl,
		club_liga2=club_liga2,
		promu_liga=promu_liga,
		club_sa2=club_sa2,
		promu_sa=promu_sa,
		club_l12=club_l12,
		promu_l1=promu_l1,
		club_bl2=club_bl2,
		promu_bl=promu_bl,
		club_lp2=club_lp2,
		promu_lp=promu_lp,
		club_er2=club_er2,
		promu_er=promu_er,
		club_sl2=club_sl2,
		promu_sl=promu_sl,
		club_jpl2=club_jpl2,
		promu_jpl=promu_jpl,
		club_ba2=club_ba2,
		promu_ba=promu_ba,
		club_ps2=club_ps2,
		promu_ps=promu_ps,
		club_plu2=club_plu2,
		promu_plu=promu_plu,
		club_sls2=club_sls2,
		promu_sls=promu_sls,
		plist=plist,
		club_lun=club_lun,
		sa_cup=sa_cup,
		club_sama=club_sama,
		club_est=club_est,
		club_fl2=club_fl2,
		promu_fl=promu_fl,
		club_slg2=club_slg2,
		promu_slg=promu_slg,
		club_plis2=club_plis2,
		promu_plis=promu_plis,
		club_sld2=club_sld2,
		promu_sld=promu_sld,
		club_en2=club_en2,
		promu_en=promu_en,
		club_ek2=club_ek2,
		promu_ek=promu_ek,
		club_hnl2=club_hnl2,
		promu_hnl=promu_hnl,
		club_az2=club_az2,
		promu_az=promu_az,
		club_cssl2=club_cssl2,
		promu_cssl=promu_cssl,
		club_nl2=club_nl2,
		promu_nl=promu_nl,
		club_otp2=club_otp2,
		promu_otp=promu_otp,
		club_plb2=club_plb2,
		promu_plb=promu_plb,
		club_ru2=club_ru2,
		promu_ru=promu_ru,
		club_slv2=club_slv2,
		promu_slv=promu_slv,
		club_fin2=club_fin2,
		promu_fin=promu_fin,
		club_cl2=club_cl2,
		promu_cl=promu_cl,
		club_slr2=club_slr2,
		promu_slr=promu_slr,
		club_kaz2=club_kaz2,
		promu_kaz=promu_kaz,
		club_kos2=club_kos2,
		promu_kos=promu_kos,
		club_ilf2=club_ilf2,
		promu_ilf=promu_ilf,
		club_boh2=club_boh2,
		promu_boh=promu_boh,
		club_arm2=club_arm2,
		promu_arm=promu_arm,
		club_lux2=club_lux2,
		promu_lux=promu_lux,
		club_mol2=club_mol2,
		promu_mol=promu_mol,
		club_all2=club_all2,
		promu_all=promu_all,
		club_vl2=club_vl2,
		promu_vl=promu_vl,
		club_bel2=club_bel2,
		promu_bel=promu_bel,
		club_let2=club_let2,
		promu_let=promu_let,
		club_pdi2=club_pdi2,
		promu_pdi=promu_pdi,
		club_mal2=club_mal2,
		promu_mal=promu_mal,
		club_mcd2=club_mcd2,
		promu_mcd=promu_mcd,
		club_mont2=club_mont2,
		promu_mont=promu_mont,
		club_geo2=club_geo2,
		promu_geo=promu_geo,
		club_irn2=club_irn2,
		promu_irn=promu_irn,
		club_lun2=club_lun2,
		promu_lun=promu_lun,
		club_cp2=club_cp2,
		promu_cp=promu_cp,
		club_est2=club_est2,
		promu_est=promu_est,
		bl_cup=bl_cup,
		pl_cup=pl_cup,
		pl_lcup=pl_lcup,
		l1_cup=l1_cup,
		liga_cup=liga_cup,
		jpl_cup=jpl_cup,
		fl_cup=fl_cup,
		sl_cup=sl_cup,
		slg_cup=slg_cup,
		lp_cup=lp_cup,
		er_cup=er_cup,
		plis_cup=plis_cup,
		sld_cup=sld_cup,
		lp_lcup=lp_lcup,
		plis_lcup=plis_lcup,
		en_cup=en_cup,
		ek_cup=ek_cup,
		ps_cup=ps_cup,
		ps_lcup=ps_lcup,
		hnl_cup=hnl_cup,
		az_cup=az_cup,
		cssl_cup=cssl_cup,
		nl_cup=nl_cup,
		ba_cup=ba_cup,
		otp_cup=otp_cup,
		plb_cup=plb_cup,
		ru_cup=ru_cup,
		ru_lcup=ru_lcup,
		plu_cup=plu_cup,
		slv_cup=slv_cup,
		fin_cup=fin_cup,
		fin_lcup=fin_lcup,
		cl_cup=cl_cup,
		slr_cup=slr_cup,
		kaz_cup=kaz_cup,
		kos_cup=kos_cup,
		ilf_cup=ilf_cup,
		boh_cup=boh_cup,
		arm_cup=arm_cup,
		bgl_cup=bgl_cup,
		lux_cup=lux_cup,
		mol_cup=mol_cup,
		all_cup=all_cup,
		vl_cup=vl_cup,
		bel_cup=bel_cup,
		and_cup=and_cup,
		let_cup=let_cup,
		pdi_cup=pdi_cup,
		mal_cup=mal_cup,
		mcd_cup=mcd_cup,
		sls_cup=sls_cup,
		mont_cup=mont_cup,
		geo_cup=geo_cup,
		irn_cup=irn_cup,
		lun_cup=lun_cup,
		cp_cup=cp_cup,
		sama_cup=sama_cup,
		nlg_cup=nlg_cup,
		est_cup=est_cup,
		clist=clist,
		club_sa3=club_sa3,
		promu_sa2=promu_sa2,
		club_bl3=club_bl3,
		promu_bl2=promu_bl2,
		club_pl3=club_pl3,
		promu_pl2=promu_pl2,
		club_l13=club_l13,
		promu_l12=promu_l12,
		club_liga3=club_liga3,
		promu_liga2=promu_liga2,
		usc_finalist=usc_loser,  # v11.6.2 : le vrai perdant de la finale (cf. plus haut)
		domestic_supercups=domestic_supercups,
		club_buyouts=list(_BUYOUTS_LOG),
		cup_participants=list(_CUP_PARTICIPANTS_LOG),
		club_jpl3=club_jpl3,
		promu_jpl2=promu_jpl2,
		club_lp3=club_lp3,
		promu_lp2=promu_lp2,
		club_hnl3=club_hnl3,
		promu_hnl2=promu_hnl2,
		club_cssl3=club_cssl3,
		promu_cssl2=promu_cssl2,
		usc_detail=usc_detail,  # v11.6.2 : ajouté EN FIN d'objet (les accès positionnels restent valides)
		# v11.10.0 : ajoutés EN FIN d'objet (les accès positionnels existants restent valides)
		club_en3=club_en3,
		promu_en2=promu_en2,
		# CampoBet 2. Division (3e division danoise) : ajoutés EN FIN d'objet (les accès positionnels existants restent valides)
		club_sld3=club_sld3,
		promu_sld2=promu_sld2,
		# v12.16.0 : Regionalliga autrichienne (3e division) : ajoutés EN FIN d'objet (les accès positionnels existants restent valides)
		club_ba3=club_ba3,
		promu_ba2=promu_ba2,
		ba3_regions=ba3_regions,
	)
