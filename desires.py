# -*- coding: utf-8 -*-
"""
desires.py — Envies de joueurs (mercato, 10.3.0 "Envies des joueurs").

Avant : les départs en mercato ne venaient QUE d'un tirage aléatoire pur
(Player.transfert / Player.libre, cf. match.py::_scaled_transfert), sans
aucun lien avec le vécu du joueur pendant la saison écoulée : un titulaire
indiscutable d'un club moyen et un joueur qui ne joue jamais avaient
exactement la même probabilité de partir.

Maintenant : ce module AJOUTE (ne remplace pas) deux "envies" de départ,
qui naissent d'une frustration qui s'accumule saison après saison :

    - "temps_jeu"  : le joueur manque de temps de jeu dans son club actuel
                     (peu de matchs disputés la saison passée) -> il a envie
                     de rejoindre un club où il jouera davantage, quitte à
                     descendre de niveau.
    - "reputation" : le joueur est un titulaire régulier mais dans un club
                     bien en-dessous de ce que sa valeur marchande justifie
                     -> il a envie de rejoindre un club à sa hauteur.
    - "poste_absent" (10.3.9 "Avis des Joueurs") : la tactique du club
                     actuel ne prévoit AUCUNE place de titulaire au poste du
                     joueur -> il n'y jouera structurellement jamais, quel
                     que soit son temps de jeu effectif. Envie la plus
                     urgente de toutes (priorité absolue dans desired_move).

Ce module est VOLONTAIREMENT AUTONOME (aucun import de match/players, du
duck-typing sur l'objet joueur) pour éviter tout import circulaire et rester
testable seul, comme playing_time.py. Il ne fait AUCUN transfert lui-même :
il se contente de dire "ce joueur a envie de partir, et dans quelle
fourchette de clubs" ; c'est players.py qui appelle ensuite les fonctions de
transfert existantes (match.transfert / match._scaled_transfert).

Vue d'ensemble
--------------
1. confort_index(valeur, club_list)   Indice de club max "normal" pour un
                                       joueur de cette valeur (même échelle
                                       que match.VALUE_TO_MAX_CLUB_INDEX,
                                       dupliquée ici pour l'autonomie du
                                       module -- à retoucher EN MIROIR si
                                       cette dernière change).
2. update_frustration(...)            Met à jour les 2 compteurs de
                                       frustration d'un joueur à partir de
                                       sa saison écoulée (à appeler UNE FOIS
                                       par joueur et par saison, juste avant
                                       le reset des compteurs de temps de
                                       jeu -- cf. players.py).
3. desired_move(player, club_list)    Tire, à partir des compteurs de
                                       frustration actuels, si le joueur a
                                       une envie de départ ce mercato.
"""

from random import random

# ---------------------------------------------------------------------------
# Réglages (tout ce qui se calibre est ici)
# ---------------------------------------------------------------------------

# Seuil "manque de temps de jeu" : sous ce nombre de matchs CLUB sur la
# saison écoulée (_apps_club), le joueur est considéré comme frustré de son
# temps de jeu.
APPS_MANQUE_TEMPS_JEU = 15

# Seuil "titulaire régulier" : à partir de ce nombre de matchs CLUB sur la
# saison écoulée, le joueur est un candidat potentiel à l'envie de
# réputation (il joue déjà beaucoup, donc n'a pas de raison sportive de
# partir -- seule une réputation en décalage avec son club peut le pousser
# dehors).
APPS_TITULAIRE_REGULIER = 35

# Écart minimum (en indices de club_list) entre le club actuel du joueur et
# son "indice confort" (cf. confort_index) pour parler de décalage de
# réputation. Plus ce nombre est petit, plus l'envie de réputation se
# déclenche facilement (dès un léger décalage).
MISMATCH_REPUTATION = 15

# Marge de "descente" acceptable pour l'envie de temps de jeu : fourchette
# de clubs cible = [confort_index + MARGE_BASSE ; confort_index + MARGE_BASSE
# + MARGE_BONUS_PAR_SAISON * saisons de frustration (plafonné)]. Plus la
# frustration dure, plus le joueur est prêt à descendre bas pour jouer.
MARGE_TEMPS_JEU_BASSE = 10
MARGE_TEMPS_JEU_BONUS_PAR_SAISON = 8
MARGE_TEMPS_JEU_BONUS_SAISONS_MAX = 5   # au-delà, le bonus de marge n'augmente plus

# Probabilités de déclenchement (par mercato), une fois la condition remplie
# cette saison : base = 1ère saison de frustration, plafond = jamais dépassé
# même avec une frustration très ancienne, pas = incrément par saison de
# frustration cumulée (au-delà de la 1ère).
PROBA_BASE_TEMPS_JEU = 0.20
PROBA_PLAFOND_TEMPS_JEU = 0.70
PROBA_PAS_TEMPS_JEU = 0.10

PROBA_BASE_REPUTATION = 0.12
PROBA_PLAFOND_REPUTATION = 0.55
PROBA_PAS_REPUTATION = 0.08

# Âge à partir duquel un joueur évoluant dans un club dont le pays du
# championnat diffère de sa nation (player.nat.nom) commence à vouloir
# rentrer terminer sa carrière au pays (10.3.4 "Retour au pays").
AGE_RETOUR_PAYS = 32

PROBA_BASE_RETOUR_PAYS = 0.10
PROBA_PLAFOND_RETOUR_PAYS = 0.50
PROBA_PAS_RETOUR_PAYS = 0.08

# Écart minimum de score de sélection (échelle ~0-100, cf. playing_time.
# selection_score) entre un joueur et le coéquipier le plus fort ET plus
# récemment arrivé au club (club_tenure_seasons strictement inférieur) au
# MÊME poste, pour parler de "concurrence de poste imminente" (10.3.5
# "Nouvelles Envies"). En-dessous, l'écart est jugé trop faible pour
# inquiéter le joueur (bruit de score normal entre deux joueurs proches).
SEUIL_ECART_CONCURRENCE = 8.0

PROBA_BASE_CONCURRENCE = 0.18
PROBA_PLAFOND_CONCURRENCE = 0.60
PROBA_PAS_CONCURRENCE = 0.12

# Ancienneté minimale (en saisons dans le club actuel) pour prétendre à
# l'envie de brassard (10.3.5 "Nouvelles Envies") : en-deçà, ne jamais avoir
# porté le brassard n'a rien d'anormal (rien à en tirer). Âge minimum aligné
# sur le bas de la fourchette de pic de légitimité de captaincy.py
# (_AGE_PEAK_LOW = 27) : en-dessous, le joueur est encore jeune et rien
# d'anormal à ne pas porter le brassard non plus.
ANCIENNETE_MIN_BRASSARD = 5
AGE_MIN_BRASSARD = 27

PROBA_BASE_BRASSARD = 0.15
PROBA_PLAFOND_BRASSARD = 0.55
PROBA_PAS_BRASSARD = 0.10

# Seuil de saisons sans le moindre titre majeur (cf. update_trophy_streaks(),
# basé sur match.TrophyCabinet.get_trophies() : championnat + coupe
# nationale + coupes d'Europe + supercoupes -- TOUJOURS cumulatif et
# persistant, jamais remis à zéro contrairement à club.historique) à partir
# duquel un club est considéré comme "un club qui ne gagne rien" pour
# l'envie d'ambition (10.3.6 "Nouvelles Envies (suite)").
SEUIL_SAISONS_SANS_TITRE = 6

# Valeur conventionnelle de "saisons sans titre" pour un club totalement
# absent du registre des trophées (`winners`) : n'importe quelle valeur >=
# SEUIL_SAISONS_SANS_TITRE aurait le même effet, mais une valeur large ancre
# bien l'idée qu'un tel club n'a JAMAIS gagné le moindre titre majeur de
# toute la partie (par opposition à un club qui en a gagné un, mais il y a
# longtemps) -- inutile d'attendre qu'il "atteigne" le seuil au fil des
# saisons, rien n'a jamais pu le faire descendre à 0.
STREAK_CLUB_JAMAIS_TITRE = 9999

PROBA_BASE_AMBITION = 0.14
PROBA_PLAFOND_AMBITION = 0.55
PROBA_PAS_AMBITION = 0.09

# Marge de rapprochement du "sommet" (indice 0 = club le plus prestigieux de
# club_list) pour l'envie d'ambition : fourchette cible = [0 ; confort_index
# - MARGE_AMBITION_HAUTE + MARGE_AMBITION_BONUS_PAR_SAISON * saisons de
# frustration (plafonné)], toujours strictement plus prestigieuse (indice
# plus bas) que le club actuel. Sens INVERSE de MARGE_TEMPS_JEU_* : plus la
# frustration dure, plus le joueur est prêt à se contenter d'un club "juste
# bon" (proche de son confort_index) plutôt que d'insister pour l'élite
# absolue.
MARGE_AMBITION_HAUTE = 10
MARGE_AMBITION_BONUS_PAR_SAISON = 3
MARGE_AMBITION_BONUS_SAISONS_MAX = 5

# Envie "poste absent de la tactique" (10.3.9 "Avis des Joueurs") : un joueur
# dont le poste n'a AUCUNE place de titulaire dans la tactique de son club
# actuel (0 slots, cf. match.club_tactic_slots / players._post_ok_for_club)
# n'a structurellement aucune chance d'y jouer un jour, quel que soit son
# temps de jeu effectif cette saison (ex: aligné exceptionnellement à un
# autre poste faute de mieux) -- contrairement à "temps_jeu" ci-dessus, qui
# ne se déclenche qu'après avoir CONSTATÉ un manque de matchs. C'est le motif
# de départ le plus fort qui soit (le club ne jouera JAMAIS son poste tant
# que la tactique reste ainsi) : priorité absolue dans desired_move(),
# devant "reputation". Calculé par l'appelant (players.py, via
# _post_ok_for_club) et transmis en paramètre `poste_absent` à
# update_frustration -- ce module ne peut pas importer match (autonomie,
# cf. en-tête du fichier).
PROBA_BASE_POSTE_ABSENT = 0.30
PROBA_PLAFOND_POSTE_ABSENT = 0.85
PROBA_PAS_POSTE_ABSENT = 0.15

# Même logique de fourchette/marge que MARGE_TEMPS_JEU_* (le joueur accepte
# de descendre de niveau pour un club qui joue vraiment son poste), dupliquée
# ici pour rester réglable indépendamment.
MARGE_POSTE_ABSENT_BASSE = 10
MARGE_POSTE_ABSENT_BONUS_PAR_SAISON = 8
MARGE_POSTE_ABSENT_BONUS_SAISONS_MAX = 5


# ---------------------------------------------------------------------------
# Échelle "valeur du joueur -> indice de club max normal", dupliquée de
# match.VALUE_TO_MAX_CLUB_INDEX (cf. match.py::_scaled_transfert) : ce
# module ne peut pas l'importer (autonomie, pas d'import de match), donc la
# table est recopiée ici à l'identique. À METTRE À JOUR EN MIROIR si la
# table de match.py est retouchée.
# ---------------------------------------------------------------------------
_VALUE_TO_MAX_CLUB_INDEX = (
	(170, 0),    # valeur > 170 : un seul club normal (l'index 0)
	(155, 2), (145, 3), (135, 4), (125, 5), (115, 6), (110, 7), (105, 8),
	(100, 10), (95, 12), (90, 13), (85, 15), (80, 18), (75, 20), (70, 22),
	(65, 25), (60, 28), (55, 30), (50, 35), (45, 40), (40, 45), (35, 50),
	(30, 60), (25, 80), (20, 120), (15, 200), (10, 300), (5, 400), (1, 500),
)


def confort_index(valeur, club_list):
	"""Indice de club max "normal" (le club le moins prestigieux qu'un
	transfert PAYANT tirerait normalement au sort) pour un joueur de cette
	`valeur`, d'après la même échelle que match._scaled_transfert. Sert de
	repère de "niveau" pour les deux envies : un joueur au-delà (en indice)
	de son confort_index est dans un club en-dessous de son niveau."""
	for threshold, max_index in _VALUE_TO_MAX_CLUB_INDEX:
		if valeur > threshold:
			return max_index
	return max(0, len(club_list) - 1)


def _index_du_club(nom_club, club_list):
	"""Indice de `nom_club` dans club_list, ou None si introuvable (joueur
	sans club réel : "Libre", "Retraite", "Suspendu"...)."""
	for i, c in enumerate(club_list):
		if getattr(c, "nom", None) == nom_club:
			return i
	return None


def update_trophy_streaks(winners, club_list):
	"""10.3.6 "Nouvelles Envies (suite)" : met à jour, sur chaque `TrophyCabinet`
	de `winners` (registre GLOBAL et PERSISTANT des titres majeurs par club --
	cf. match.TrophyCabinet, jamais remis à zéro contrairement à
	club.historique), un compteur `saisons_sans_titre` : incrémenté si le total
	`get_trophies()` du club (championnat + coupe nationale + coupes d'Europe +
	supercoupes) n'a pas bougé depuis le dernier appel, remis à 0 sinon. Ne fait
	AUCUNE hypothèse sur la fréquence d'appel autre que "une fois par saison,
	après que les trophées de la saison ont été crédités" (cf. run_simulation.py)
	-- appeler cette fonction plus souvent fausserait le compteur.

	Renvoie un dict {nom_club: saisons_sans_titre} couvrant TOUS les clubs de
	`club_list`, pas seulement ceux déjà présents dans `winners` : un club qui
	n'y a jamais figuré (jamais remporté le moindre titre majeur de toute la
	partie) est mappé à STREAK_CLUB_JAMAIS_TITRE plutôt qu'à 0, pour ne pas le
	traiter comme un club "qui vient de gagner quelque chose".

	Duck-typing pur (aucun import de match), comme le reste de ce module :
	`winners` doit juste être une liste d'objets avec `.nom` et
	`.get_trophies()`."""
	streak_map = {}
	for tc in winners or []:
		total = tc.get_trophies()
		dernier_total = getattr(tc, "_dernier_titre_total", 0)
		if total > dernier_total:
			tc._saisons_sans_titre = 0
			tc._dernier_titre_total = total
		else:
			tc._saisons_sans_titre = getattr(tc, "_saisons_sans_titre", 0) + 1
		streak_map[tc.nom] = tc._saisons_sans_titre
	for c in club_list or []:
		nom = getattr(c, "nom", None)
		if nom is not None and nom not in streak_map:
			streak_map[nom] = STREAK_CLUB_JAMAIS_TITRE
	return streak_map


def update_frustration(player, apps_club_last_season, club_list, club_country_map=None, concurrence_gap=None,
                        club_streak=None, poste_absent=None):
	"""Met à jour les compteurs de frustration du joueur à partir de sa
	saison écoulée. `apps_club_last_season` : nombre de matchs CLUB disputés
	la saison passée (snapshot de `_apps_club` pris AVANT le reset des
	compteurs de temps de jeu, cf. players.py). Les compteurs sont remis à
	0 dès que la condition correspondante n'est plus vraie, ou dès qu'un
	changement de club est détecté depuis le dernier appel (un nouveau
	départ efface la frustration accumulée dans l'ancien club).
	`club_country_map` (10.3.4 "Retour au pays") : {nom_club: pays_du_championnat},
	optionnel -- sans lui (None), l'envie "retour_pays" reste toujours à 0,
	comme si le joueur n'était jamais éligible (comportement inchangé pour
	tout appelant qui ne fournit pas encore cette table).
	`concurrence_gap` (10.3.5 "Nouvelles Envies") : écart de score de
	sélection (challenger - joueur) avec le coéquipier le plus fort ET plus
	récemment arrivé au même poste, calculé par l'appelant (cf.
	players.py) sur les scores/anciennetés tels qu'ils valaient à la fin de
	la saison passée -- None si aucun coéquipier ne remplit la condition,
	auquel cas l'envie "concurrence_poste" reste toujours à 0 (comportement
	inchangé pour tout appelant qui ne fournit pas encore cette valeur).
	`club_streak` (10.3.6 "Nouvelles Envies (suite)") : {nom_club:
	saisons_sans_titre}, construit par update_trophy_streaks() -- optionnel,
	sans lui (None) l'envie "ambition" reste toujours à 0, comme les autres
	tables optionnelles ci-dessus.
	`poste_absent` (10.3.9 "Avis des Joueurs") : booléen calculé par
	l'appelant (players.py, via _post_ok_for_club(player.club,
	player.post.abrv)) -- True si la tactique du club actuel du joueur ne
	prévoit AUCUNE place de titulaire à son poste. INDÉPENDANT de
	apps_club_last_season (contrairement à "temps_jeu", pas besoin d'avoir
	déjà constaté un manque de matchs). Sans lui (None) ou à False, l'envie
	"poste_absent" reste toujours à 0, comme les autres tables/booléens
	optionnels ci-dessus."""
	dernier_club = getattr(player, "_desires_last_club", None)
	changement_de_club = dernier_club is not None and dernier_club != player.club
	player._desires_last_club = player.club

	# --- Envie "poste absent de la tactique" (10.3.9 "Avis des Joueurs") :
	# INDÉPENDANTE de apps_club_last_season, comme "retour au pays"/
	# "concurrence de poste"/"brassard" ci-dessous -- un poste à 0 slots dans
	# la tactique actuelle du club est en soi la preuve que le joueur n'y
	# jouera jamais, pas besoin d'attendre de constater le manque de matchs. ---
	if changement_de_club or not poste_absent:
		player._frustration_poste_absent = 0
	else:
		player._frustration_poste_absent = getattr(player, "_frustration_poste_absent", 0) + 1

	# --- Envie "retour au pays" : INDÉPENDANTE de apps_club_last_season (un
	# joueur en fin de carrière peut vouloir rentrer, qu'il ait joué ou non
	# la saison passée) -- traitée à part, avant le "return" anticipé ci-dessous. ---
	if club_country_map is not None:
		pays_club = club_country_map.get(player.club)
		eligible_retour = (player.age >= AGE_RETOUR_PAYS
		                    and pays_club is not None
		                    and pays_club != player.nat.nom)
		if changement_de_club or not eligible_retour:
			player._frustration_retour_pays = 0
		else:
			player._frustration_retour_pays = getattr(player, "_frustration_retour_pays", 0) + 1

	# --- Envie "concurrence de poste imminente" (10.3.5 "Nouvelles Envies") :
	# INDÉPENDANTE de apps_club_last_season (la menace porte sur le score d'un
	# coéquipier plus récent au même poste, pas sur le temps de jeu déjà
	# perdu -- cf. "temps_jeu" pour ça) -- traitée à part, comme "retour au
	# pays" ci-dessus. ---
	if changement_de_club or concurrence_gap is None or concurrence_gap < SEUIL_ECART_CONCURRENCE:
		player._frustration_concurrence = 0
	else:
		player._frustration_concurrence = getattr(player, "_frustration_concurrence", 0) + 1

	# --- Envie "de brassard" (10.3.5 "Nouvelles Envies") : le joueur est resté
	# ANCIENNETE_MIN_BRASSARD saisons ou plus dans son club actuel, a l'âge
	# minimum requis, et n'a JAMAIS porté le brassard (captain_role "C" ou
	# "VC") depuis qu'il y est. Persistée via _ever_captain_role (remise à
	# False à chaque changement de club) car captain_role lui-même est
	# réinitialisé à None pour TOUT LE MONDE à chaque intersaison par
	# captaincy.assign_captains(), avant d'être réattribué -- lire captain_role
	# ICI (juste avant que le club de la saison ne soit résolu) revient donc à
	# lire l'attribution de la saison passée, comme _sel_score/club_tenure_seasons
	# ailleurs dans ce module. INDÉPENDANTE de apps_club_last_season, comme
	# "retour au pays"/"concurrence de poste" ci-dessus. ---
	if changement_de_club:
		player._ever_captain_role = False
	else:
		player._ever_captain_role = getattr(player, "_ever_captain_role", False) or (
			getattr(player, "captain_role", None) in ("C", "VC"))
	eligible_brassard = (not changement_de_club
	                      and not player._ever_captain_role
	                      and player.age >= AGE_MIN_BRASSARD
	                      and getattr(player, "club_tenure_seasons", 0) >= ANCIENNETE_MIN_BRASSARD)
	if eligible_brassard:
		player._frustration_brassard = getattr(player, "_frustration_brassard", 0) + 1
	else:
		player._frustration_brassard = 0

	if changement_de_club or apps_club_last_season is None:
		player._frustration_temps_jeu = 0
		player._frustration_reputation = 0
		player._frustration_ambition = 0
		if apps_club_last_season is None:
			return

	# --- Envie "temps de jeu" ---
	manque_de_temps_de_jeu = apps_club_last_season < APPS_MANQUE_TEMPS_JEU
	if manque_de_temps_de_jeu:
		player._frustration_temps_jeu = getattr(player, "_frustration_temps_jeu", 0) + 1
	else:
		player._frustration_temps_jeu = 0

	# --- Envie "réputation" ---
	titulaire_regulier = apps_club_last_season >= APPS_TITULAIRE_REGULIER
	mismatch = False
	if titulaire_regulier:
		indice_actuel = _index_du_club(player.club, club_list)
		if indice_actuel is not None:
			mismatch = (indice_actuel - confort_index(player.valeur, club_list)) > MISMATCH_REPUTATION
	if titulaire_regulier and mismatch:
		player._frustration_reputation = getattr(player, "_frustration_reputation", 0) + 1
	else:
		player._frustration_reputation = 0

	# --- Envie "ambition / soif de trophées" (10.3.6 "Nouvelles Envies
	# (suite)") : même profil de joueur que "réputation" ci-dessus
	# (`titulaire_regulier` + `mismatch` de niveau, réutilisés tels quels) --
	# MAIS seulement si en plus son club traverse une disette de titres
	# majeurs d'au moins SEUIL_SAISONS_SANS_TITRE saisons (cf. `club_streak`,
	# construit par update_trophy_streaks() à partir de
	# match.TrophyCabinet.get_trophies()). Sans club_streak (None), reste
	# toujours à 0, comme club_country_map/concurrence_gap ci-dessus. ---
	if club_streak is not None:
		saisons_sans_titre = club_streak.get(player.club, 0)
		eligible_ambition = (titulaire_regulier and mismatch
		                      and saisons_sans_titre >= SEUIL_SAISONS_SANS_TITRE)
		if eligible_ambition:
			player._frustration_ambition = getattr(player, "_frustration_ambition", 0) + 1
		else:
			player._frustration_ambition = 0


def desired_move(player, club_list, club_country_map=None):
	"""Renvoie None (pas d'envie ce mercato), "reputation", "retour_pays", ou
	un couple ("temps_jeu", (low, high)), ("concurrence_poste", (low, high))
	ou ("brassard", (low, high)) où (low, high) est la fourchette d'indices de
	club_list (bornes incluses) dans laquelle tirer le nouveau club --
	toujours strictement plus faible (indice strictement supérieur, donc un
	club de niveau inférieur) que le club actuel du joueur -- SAUF pour
	"ambition" (10.3.6 "Nouvelles Envies (suite)"), seule envie qui vise au
	contraire un club plus PRESTIGIEUX (indice strictement inférieur).
	Priorité en cas de plusieurs envies déclenchables la même saison :
	poste absent de la tactique (10.3.9, la plus urgente des 7 -- le club ne
	jouera JAMAIS son poste tant que la tactique reste ainsi) > réputation >
	ambition > concurrence de poste > temps de jeu > brassard > retour au
	pays (la moins urgente, purement personnelle/symbolique en fin de
	carrière -- cf. AGE_RETOUR_PAYS)."""
	frustration_poste_absent = getattr(player, "_frustration_poste_absent", 0)
	if frustration_poste_absent > 0:
		proba = min(PROBA_PLAFOND_POSTE_ABSENT,
		            PROBA_BASE_POSTE_ABSENT + (frustration_poste_absent - 1) * PROBA_PAS_POSTE_ABSENT)
		if random() < proba:
			indice_actuel = _index_du_club(player.club, club_list)
			if indice_actuel is None or indice_actuel >= len(club_list) - 1:
				return None   # déjà au club le plus faible (ou club introuvable) : rien de plus faible à proposer
			bonus_saisons = min(frustration_poste_absent, MARGE_POSTE_ABSENT_BONUS_SAISONS_MAX)
			base = confort_index(player.valeur, club_list)
			low = max(indice_actuel + 1, base + MARGE_POSTE_ABSENT_BASSE)
			high = base + MARGE_POSTE_ABSENT_BASSE + bonus_saisons * MARGE_POSTE_ABSENT_BONUS_PAR_SAISON
			high = max(high, low)
			if low > len(club_list) - 1:
				return None
			low = min(low, len(club_list) - 1)
			high = min(high, len(club_list) - 1)
			return ("poste_absent", (low, high))

	frustration_reputation = getattr(player, "_frustration_reputation", 0)
	if frustration_reputation > 0:
		proba = min(PROBA_PLAFOND_REPUTATION,
		            PROBA_BASE_REPUTATION + (frustration_reputation - 1) * PROBA_PAS_REPUTATION)
		if random() < proba:
			return "reputation"

	frustration_ambition = getattr(player, "_frustration_ambition", 0)
	if frustration_ambition > 0:
		proba = min(PROBA_PLAFOND_AMBITION,
		            PROBA_BASE_AMBITION + (frustration_ambition - 1) * PROBA_PAS_AMBITION)
		if random() < proba:
			indice_actuel = _index_du_club(player.club, club_list)
			if indice_actuel is None or indice_actuel <= 0:
				return None   # déjà au club le plus prestigieux (ou club introuvable) : rien de mieux à proposer
			bonus_saisons = min(frustration_ambition, MARGE_AMBITION_BONUS_SAISONS_MAX)
			base = confort_index(player.valeur, club_list)
			high = max(0, base - MARGE_AMBITION_HAUTE + bonus_saisons * MARGE_AMBITION_BONUS_PAR_SAISON)
			high = min(high, indice_actuel - 1)
			low = 0
			if high < low:
				return None
			return ("ambition", (low, high))

	frustration_concurrence = getattr(player, "_frustration_concurrence", 0)
	if frustration_concurrence > 0:
		proba = min(PROBA_PLAFOND_CONCURRENCE,
		            PROBA_BASE_CONCURRENCE + (frustration_concurrence - 1) * PROBA_PAS_CONCURRENCE)
		if random() < proba:
			indice_actuel = _index_du_club(player.club, club_list)
			if indice_actuel is None or indice_actuel >= len(club_list) - 1:
				return None   # déjà au club le plus faible (ou club introuvable) : rien de plus faible à proposer
			bonus_saisons = min(frustration_concurrence, MARGE_TEMPS_JEU_BONUS_SAISONS_MAX)
			base = confort_index(player.valeur, club_list)
			low = max(indice_actuel + 1, base + MARGE_TEMPS_JEU_BASSE)
			high = base + MARGE_TEMPS_JEU_BASSE + bonus_saisons * MARGE_TEMPS_JEU_BONUS_PAR_SAISON
			high = max(high, low)
			if low > len(club_list) - 1:
				return None
			low = min(low, len(club_list) - 1)
			high = min(high, len(club_list) - 1)
			return ("concurrence_poste", (low, high))

	frustration_temps_jeu = getattr(player, "_frustration_temps_jeu", 0)
	if frustration_temps_jeu > 0:
		proba = min(PROBA_PLAFOND_TEMPS_JEU,
		            PROBA_BASE_TEMPS_JEU + (frustration_temps_jeu - 1) * PROBA_PAS_TEMPS_JEU)
		if random() < proba:
			indice_actuel = _index_du_club(player.club, club_list)
			if indice_actuel is None or indice_actuel >= len(club_list) - 1:
				return None   # déjà au club le plus faible (ou club introuvable) : rien de plus faible à proposer
			bonus_saisons = min(frustration_temps_jeu, MARGE_TEMPS_JEU_BONUS_SAISONS_MAX)
			base = confort_index(player.valeur, club_list)
			low = max(indice_actuel + 1, base + MARGE_TEMPS_JEU_BASSE)
			high = base + MARGE_TEMPS_JEU_BASSE + bonus_saisons * MARGE_TEMPS_JEU_BONUS_PAR_SAISON
			high = max(high, low)
			# Bornage final à la taille réelle de club_list : si même le bas de
			# la fourchette dépasse le dernier indice valide, le joueur n'a
			# nulle part où descendre plus bas cette saison -> pas d'envie.
			if low > len(club_list) - 1:
				return None
			low = min(low, len(club_list) - 1)
			high = min(high, len(club_list) - 1)
			return ("temps_jeu", (low, high))

	frustration_brassard = getattr(player, "_frustration_brassard", 0)
	if frustration_brassard > 0:
		proba = min(PROBA_PLAFOND_BRASSARD,
		            PROBA_BASE_BRASSARD + (frustration_brassard - 1) * PROBA_PAS_BRASSARD)
		if random() < proba:
			indice_actuel = _index_du_club(player.club, club_list)
			if indice_actuel is None or indice_actuel >= len(club_list) - 1:
				return None   # déjà au club le plus faible (ou club introuvable) : rien de plus faible à proposer
			bonus_saisons = min(frustration_brassard, MARGE_TEMPS_JEU_BONUS_SAISONS_MAX)
			base = confort_index(player.valeur, club_list)
			low = max(indice_actuel + 1, base + MARGE_TEMPS_JEU_BASSE)
			high = base + MARGE_TEMPS_JEU_BASSE + bonus_saisons * MARGE_TEMPS_JEU_BONUS_PAR_SAISON
			high = max(high, low)
			if low > len(club_list) - 1:
				return None
			low = min(low, len(club_list) - 1)
			high = min(high, len(club_list) - 1)
			return ("brassard", (low, high))

	frustration_retour_pays = getattr(player, "_frustration_retour_pays", 0)
	if frustration_retour_pays > 0:
		proba = min(PROBA_PLAFOND_RETOUR_PAYS,
		            PROBA_BASE_RETOUR_PAYS + (frustration_retour_pays - 1) * PROBA_PAS_RETOUR_PAYS)
		if random() < proba:
			return "retour_pays"
	return None


def libre_temps_jeu_range(player, club_list):
	"""10.3.3 "Envie des joueurs libres" : fourchette de clubs pour un joueur
	actuellement "Libre" dont la frustration de temps de jeu (_frustration_
	temps_jeu, accumulée AVANT qu'il ne devienne libre -- cf. update_frustration
	-- et jamais réinitialisée tant qu'il reste libre, puisqu'il ne repasse par
	update_frustration qu'une fois resigné) était strictement positive au
	moment de son départ. Même calcul que la branche "temps_jeu" de
	desired_move() ci-dessus, MOINS la contrainte `indice_actuel + 1` (un
	joueur libre n'a pas de club actuel à comparer). Renvoie None si le joueur
	n'a pas cette frustration (-> reinsertion() retombe sur le tirage
	classique par valeur, comportement inchangé), ou si même le bas de la
	fourchette dépasse le dernier indice valide de club_list.

	NOTE : l'envie "reputation" n'a pas d'équivalent ici -- elle utilise déjà
	la même échelle valeur/club (VALUE_TO_MAX_CLUB_INDEX) que reinsertion(),
	donc un libre reprend de fait une destination cohérente avec sa valeur
	sans traitement particulier."""
	frustration_temps_jeu = getattr(player, "_frustration_temps_jeu", 0)
	if frustration_temps_jeu <= 0:
		return None
	bonus_saisons = min(frustration_temps_jeu, MARGE_TEMPS_JEU_BONUS_SAISONS_MAX)
	base = confort_index(player.valeur, club_list)
	low = base + MARGE_TEMPS_JEU_BASSE
	high = base + MARGE_TEMPS_JEU_BASSE + bonus_saisons * MARGE_TEMPS_JEU_BONUS_PAR_SAISON
	high = max(high, low)
	if low > len(club_list) - 1:
		return None
	low = min(low, len(club_list) - 1)
	high = min(high, len(club_list) - 1)
	return (low, high)
