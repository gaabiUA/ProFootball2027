# -*- coding: utf-8 -*-
"""
promotion_relegation.py — Logique de promotion/relégation par championnat.

Cette logique diffère réellement d'un pays à l'autre (voir diagnostic :
directe / barrage / multi-groupes, tailles et seuils différents), donc
chaque pays garde SA fonction, courte et nommée, plutôt qu'un faux moteur
générique qui masquerait des règles différentes derrière une façade commune.

Chaque fonction reproduit exactement la séquence d'opérations du code
original (mêmes index, mêmes appels).
"""

from all_infos import Club
from competition import last_match


# ---------------------------------------------------------------------
# Angleterre : promotion/relégation directe, 3 divisions
# ---------------------------------------------------------------------

def apply_promotion_pl(club_pl, club_pl2, club_pl3, promu_pl, promu_pl2):
    """Applique les mouvements de la saison précédente avant le mercato."""
    for i in range(len(club_pl2)):
        if club_pl2[i].nom == promu_pl[2].nom:
            club_pl2[i] = Club(club_pl[17].get_nom(), club_pl[17].get_atq(), club_pl[17].get_def())
            club_pl2[i].relegation()
    club_pl2[0] = Club(club_pl[18].get_nom(), club_pl[18].get_atq(), club_pl[18].get_def())
    club_pl2[0].relegation()
    club_pl2[1] = Club(club_pl[19].get_nom(), club_pl[19].get_atq(), club_pl[19].get_def())
    club_pl2[1].relegation()
    club_pl[17] = Club(promu_pl[2].get_nom(), promu_pl[2].get_atq(), promu_pl[2].get_def())
    club_pl[17].promotion()
    club_pl[18] = Club(promu_pl[1].get_nom(), promu_pl[1].get_atq(), promu_pl[1].get_def())
    club_pl[18].promotion()
    club_pl[19] = Club(promu_pl[0].get_nom(), promu_pl[0].get_atq(), promu_pl[0].get_def())
    club_pl[19].promotion()

    for i in range(len(club_pl3)):
        if club_pl3[i].nom == promu_pl2[2].nom:
            club_pl3[i] = Club(club_pl2[21].get_nom(), club_pl2[21].get_atq(), club_pl2[21].get_def())
            club_pl3[i].relegation()
    club_pl3[0] = Club(club_pl2[22].get_nom(), club_pl2[22].get_atq(), club_pl2[22].get_def())
    club_pl3[0].relegation()
    club_pl3[1] = Club(club_pl2[23].get_nom(), club_pl2[23].get_atq(), club_pl2[23].get_def())
    club_pl3[1].relegation()
    club_pl2[21] = Club(promu_pl2[2].get_nom(), promu_pl2[2].get_atq(), promu_pl2[2].get_def())
    club_pl2[21].promotion()
    club_pl2[22] = Club(promu_pl2[1].get_nom(), promu_pl2[1].get_atq(), promu_pl2[1].get_def())
    club_pl2[22].promotion()
    club_pl2[23] = Club(promu_pl2[0].get_nom(), promu_pl2[0].get_atq(), promu_pl2[0].get_def())
    club_pl2[23].promotion()
    return club_pl, club_pl2, club_pl3


def compute_next_promu_pl(club_pl, club_pl2, club_pl3, datea, dateb):
    """Calcule les promu_pl / promu_pl2 pour la saison suivante (après calcul des classements)."""
    promu1 = club_pl2[0]
    promu2 = club_pl2[1]
    promu3 = last_match(last_match(club_pl2[2], club_pl2[4]), last_match(club_pl2[3], club_pl2[5]))
    promu_pl = (promu1, promu2, promu3)
    print(f"Relégués Premier League {datea}/{dateb} : {club_pl[17].nom} - {club_pl[18].nom} - {club_pl[19].nom}")
    print(f"Promu Championship {datea}/{dateb} : {promu_pl[0].nom} - {promu_pl[1].nom} - {promu_pl[2].nom}")

    promu1 = club_pl3[0]
    promu2 = club_pl3[1]
    promu3 = last_match(last_match(club_pl3[2], club_pl3[4]), last_match(club_pl3[3], club_pl3[5]))
    promu_pl2 = (promu1, promu2, promu3)
    print(f"Relégués Championship {datea}/{dateb} : {club_pl2[21].nom} - {club_pl2[22].nom} - {club_pl2[23].nom}")
    print(f"Promu League One {datea}/{dateb} : {promu_pl2[0].nom} - {promu_pl2[1].nom} - {promu_pl2[2].nom}")

    return promu_pl, promu_pl2


# ---------------------------------------------------------------------
# Belgique : format 2026-27, 3 divisions
#
# Depuis la reforme de 2026-27 :
#  - Jupiler Pro League : 18 equipes, saison reguliere unique, plus de
#    play-offs. Les 2 derniers (indices 16 et 17) sont relegues directement.
#  - Challenger Pro League : 15 equipes. Le champion (indice 0) monte
#    directement. Les equipes classees 2e a 5e (indices 1 a 4) disputent un
#    barrage de promotion (demi-finales 2e-5e / 3e-4e, puis finale) pour la
#    seconde place montante. Plus de barrage croise avec la JPL.
#  - National Division 1 : 3e niveau, ajoute sur le meme principe que la
#    Primera RFEF espagnole (plusieurs groupes regionaux qui alimentent la
#    division du dessus), mais avec 2 groupes de tailles inegales (16 VV /
#    12 FFA) qui refletent le vrai partage linguistique belge, plutot que
#    des groupes egaux comme en Espagne. club_jpl3 est une LISTE UNIQUE de
#    28 clubs ou les positions 0-15 sont le groupe VV et 16-27 le groupe
#    FFA (decoupage par tranche fixe, cf. saison.py::europe() pour le calcul
#    des classements de chaque groupe). La CPL ne liberant que 2 places par
#    saison (contre 4 pour la Segunda espagnole), un seul groupe (FFA) a
#    besoin d'un barrage ; le champion VV monte directement.
# ---------------------------------------------------------------------

def apply_promotion_jpl(club_jpl, club_jpl2, club_jpl3, promu_jpl, promu_jpl2):
	"""promu_jpl = (champion_cpl, vainqueur_barrage_cpl) et
	promu_jpl2 = (champion_groupe_VV, vainqueur_barrage_groupe_FFA),
	calcules la saison precedente par compute_next_promu_jpl.
	Les 2 derniers de JPL descendent en CPL, les 2 promus de CPL montent
	en JPL ; les 2 derniers de CPL descendent en National Division 1 (un
	par groupe), les 2 promus de National Division 1 montent en CPL."""
	# CORRECTIF : les deux promus de CPL (champion + vainqueur du barrage) sont
	# retrouvés par leur NOM. Avant, on écrasait les index 0 et 1 : le vainqueur
	# du barrage (classé 2e a 5e) n'est qu'1 fois sur 4 a l'index 1 -> sinon il
	# restait en CPL ET montait en JPL (doublon) et le club a l'index 1 disparaissait.
	for promu, releg in ((promu_jpl[0], club_jpl[16]), (promu_jpl[1], club_jpl[17])):
		for i in range(len(club_jpl2)):
			if club_jpl2[i].nom == promu.nom:
				club_jpl2[i] = Club(releg.get_nom(), releg.get_atq(), releg.get_def())
				club_jpl2[i].relegation()
				break
	club_jpl[16] = Club(promu_jpl[1].get_nom(), promu_jpl[1].get_atq(), promu_jpl[1].get_def())
	club_jpl[16].promotion()
	club_jpl[17] = Club(promu_jpl[0].get_nom(), promu_jpl[0].get_atq(), promu_jpl[0].get_def())
	club_jpl[17].promotion()

	# CPL <-> National Division 1. Le champion du groupe VV occupe toujours
	# la position 0 (fixe, comme un champion de groupe espagnol) : on peut
	# remplacer directement sa place. Le vainqueur du barrage FFA peut en
	# revanche venir de n'importe laquelle des 4 premieres places de son
	# groupe (positions 16 a 19) : on retrouve sa place par son nom, exactement
	# comme process_league_liga le fait pour les barrages espagnols.
	for i in range(0, 16):
		if club_jpl3[i].nom == promu_jpl2[0].nom:
			club_jpl3[i] = Club(club_jpl2[13].get_nom(), club_jpl2[13].get_atq(), club_jpl2[13].get_def())
			club_jpl3[i].relegation()
			break
	for i in range(16, 28):
		if club_jpl3[i].nom == promu_jpl2[1].nom:
			club_jpl3[i] = Club(club_jpl2[14].get_nom(), club_jpl2[14].get_atq(), club_jpl2[14].get_def())
			club_jpl3[i].relegation()
	club_jpl2[13] = Club(promu_jpl2[0].get_nom(), promu_jpl2[0].get_atq(), promu_jpl2[0].get_def())
	club_jpl2[13].promotion()
	club_jpl2[14] = Club(promu_jpl2[1].get_nom(), promu_jpl2[1].get_atq(), promu_jpl2[1].get_def())
	club_jpl2[14].promotion()
	return club_jpl, club_jpl2, club_jpl3


def compute_next_promu_jpl(club_jpl, club_jpl2, club_vv, club_ffa, datea, dateb):
	promu1 = club_jpl2[0]  # Champion CPL : promotion directe
	# Barrage de promotion entre les equipes classees 2e a 5e de la CPL.
	demi1 = last_match(club_jpl2[1], club_jpl2[4], competition="Barrage de promotion")
	demi2 = last_match(club_jpl2[2], club_jpl2[3], competition="Barrage de promotion")
	promu2 = last_match(demi1, demi2, competition="Barrage de promotion - Finale")
	promu_jpl = (promu1, promu2)
	print(f"Releg\u00e9s Jupiler Pro League {datea}/{dateb} : {club_jpl[16].nom} - {club_jpl[17].nom}")
	print(f"Promus Challenger Pro League {datea}/{dateb} : {promu_jpl[0].nom} (champion) - {promu_jpl[1].nom} (barrage)")

	# National Division 1 -> Challenger Pro League : champion du groupe VV
	# promu directement, 2e place montante decidee par un barrage entre les
	# 4 premiers du groupe FFA (demi-finales 1-4 / 2-3 puis finale).
	demi1_ffa = last_match(club_ffa[0], club_ffa[3], competition="Barrage de promotion FFA")
	demi2_ffa = last_match(club_ffa[1], club_ffa[2], competition="Barrage de promotion FFA")
	barrage_ffa = last_match(demi1_ffa, demi2_ffa, competition="Barrage de promotion FFA - Finale")
	promu_jpl2 = (club_vv[0], barrage_ffa)
	print(f"Releg\u00e9s Challenger Pro League {datea}/{dateb} : {club_jpl2[14].nom} - {club_jpl2[13].nom}")
	print(f"Promus National Division 1 {datea}/{dateb} : {promu_jpl2[0].nom} (champion groupe VV) - {promu_jpl2[1].nom} (barrage groupe FFA)")

	return promu_jpl, promu_jpl2


# ---------------------------------------------------------------------
# Andorre : une seule division, pas de promotion/relégation.
# (aucune fonction nécessaire)
# ---------------------------------------------------------------------
