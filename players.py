from match import *
from match import _scaled_transfert
from random import *
import random as _rng
import season_extras   # v13.9.0 : compléments de season_history (joueur du match, penaltys, par compétition, matchs manqués)
import set_pieces   # v13.6.1 : hiérarchie des tireurs de penalty / coup franc (effet en match)
from table import *
from all_infos import *
import playing_time
import match_detail   # v13.5.3 : détail de match persisté (cartons, suspensions, notes...)
import match_sheet   # v13.5.14 : minutes de but réelles de la fiche de match (Prix Puskas)
# v13.6.7 : profil réel du but (type d'animation + distance) pour le Prix Puskas, cf. far_goals.goal_profile / match_anim.shot_profile
import far_goals
# v13.6.7 : libellés des types de but (ANIM_TYPES / SPECTACULAR) et lecture des coups de pied arrêtés de la fiche (goal_flags_quick)
import match_anim
import match_moments
# v13.7.0 : classement UEFA des championnats (associations) -> coefficient des buts du Soulier d'Or
import uefa_coef
import time   # v13.7.4 : durée du vote du Puskas
import calendar_season   # v13.5.15 : calendrier réel (ordre des matchs de chaque équipe)
import match_negatif   # v13.5.15 : blessures / cartons rouges reliés aux matchs (onglet Négatif des joueurs)
import desires
import football_groups
import contracts
import shirt_numbers   # v11.7.0 : numéros dans les compositions de sélection
import national_post   # v12.1.0 : poste temporaire en sélection (malus de note)
import potential   # v12.3.0 : facteur de progression selon le temps de jeu
import long_injuries   # v12.10.0 : blessures de longue durée (malus de progression des jeunes)
import calendar_load   # v13.5.8 : charge calendaire des clubs (rotation, blessures)
import loans   # v12.3.0 : prêts (un joueur prêté ne change pas de club pendant son prêt)
# v12.12.0 : clause de rachat / pourcentage à la revente (décompte de la durée des clauses à chaque intersaison)
import buyback

def _post_ok_for_club(club_name, post_abrv, from_club=None, player=None):
	"""10.3.1 : un club dont la tactique du coach en poste ne prévoit AUCUNE
	place de titulaire à `post_abrv` (ex. une tactique sans MO) ne doit pas
	être proposé comme destination à un joueur qui part précisément par
	MANQUE DE TEMPS DE JEU à son poste -- ce serait pire que son club actuel.
	Pas de tactique enregistrée pour ce club (club_tactic_slots renvoie None :
	COACH_TACTICS_ENABLED=False, ou club/nation sans tactique tirée) -> aucun
	filtre, comme avant (comportement historique, schéma 4-3-3 implicite).

	10.7.0 : `from_club` (club actuel du joueur) permet d'écarter aussi les
	destinations interdites (équipe A <-> équipe B, cf. reserve_teams.py).
	10.8.0 : `player` permet d'écarter aussi les équipes B dont le plafond
	d'âge de recrutement est dépassé (cf. reserve_teams.B_MAX_RECRUIT_AGE)."""
	if from_club is not None and transfer_blocked(from_club, club_name, player):
		return False
	slots = club_tactic_slots(club_name)
	if not slots:
		return True
	return slots.get(post_abrv, 0) > 0

def _infer_last_real_club(p):
	"""Dernier vrai club (nom de club, jamais "Suspendu"/"Libre") occupé par un
	joueur juste avant sa retraite. Si le joueur est suspendu ou libre au
	moment de raccrocher, son `.club` actuel n'est pas un vrai club : on
	retombe alors sur son historique `.pc` (rempli à chaque transfert/passage
	en suspension/libre) pour retrouver le dernier club réel."""
	if p.club not in ("Suspendu", "Libre"):
		return p.club
	for c in reversed(p.pc):
		if c not in ("Suspendu", "Libre"):
			return c
	return p.club

def _ranking_entry(p, rank, extra=None):
	"""Représentation JSON-friendly (dict) d'un joueur classé dans un trophée,
	utilisée par le générateur de rapport HTML pour afficher le classement complet."""
	entry = {"rank": rank, "name": p.name, "post": p.post.nom, "nat": p.nat.gent, "club": p.club, "note": p.note}
	if extra:
		entry.update(extra)
	return entry

# Première saison réellement simulée : seule exception à la sécurité Regen
# ci-dessous, puisque TOUS les joueurs du pool initial en sont alors à leur
# "saison 0" (personne n'aurait été éligible à un trophée sinon).
FIRST_SIMULATED_SEASON = 2026

def _regen_safe(p, date):
	"""Sécurité Regen : un joueur tout juste généré en cours de simulation
	(remplaçant d'un retraité, complément de sélection nationale, etc.) et qui
	n'a donc encore jamais disputé le moindre match (p.seasons_played == 0)
	ne peut pas être nominé à un trophée individuel cette saison-là. Exception :
	la toute première saison simulée (FIRST_SIMULATED_SEASON), où tout le
	monde est logiquement à 0 saison jouée.
	`getattr(..., 1)` : filet de sécurité rétro-compatible pour d'éventuelles
	sauvegardes (pickle) antérieures à cet attribut - un joueur sans l'attribut
	est considéré comme déjà éligible plutôt qu'exclu à tort."""
	if date == FIRST_SIMULATED_SEASON:
		return True
	return getattr(p, "seasons_played", 1) > 0

def _award_eligible_clubs(result, scope="major"):
	"""Liste des clubs dont les joueurs sont éligibles à un trophée individuel
	cette saison. scope="ucl" : demi-finalistes de la Ligue des Champions
	uniquement. scope="major" (par défaut) : idem + vainqueur de la
	Supercoupe d'Europe + champions des 5 grands championnats (Angleterre,
	Espagne, Italie, France, Allemagne)."""
	clubs = [result[0][0].nom, result[0][1].nom, result[0][2].nom, result[0][3].nom]
	if scope == "major":
		clubs += [result[12][0].nom, result[1][0].nom, result[2][0].nom,
		          result[3][0].nom, result[4][0].nom, result[5][0].nom]
	return clubs

def _award_ranking(label, date, selected_player, winner_index, count, extra=None):
	"""Affiche 'Vainqueur du {label} {date} : ...' pour selected_player[winner_index],
	puis les `count` suivants numérotés à partir de 2, et construit la shortlist
	correspondante (utilisée par le rapport HTML). Retourne (vainqueur, shortlist).
	`extra`, si fourni, est un callable p -> dict de champs additionnels fusionnés
	dans chaque entrée de la shortlist (ex : points de score composite du Ballon
	d'Or, en plus de la note brute)."""
	winner = selected_player[winner_index]
	print(f"Vainqueur du {label} {date} : {winner.name}, le {winner.post.nom} {winner.nat.gent}({winner.club}) - {winner.note} / 100")
	for i in range(count):
		p = selected_player[winner_index + i + 1]
		print(f"{i+2} - {p.name}, le {p.post.nom} {p.nat.gent}({p.club}) - {p.note} / 100")
	shortlist = [_ranking_entry(winner, 1, extra(winner) if extra else None)] + [
		_ranking_entry(selected_player[winner_index + i + 1], i + 2, extra(selected_player[winner_index + i + 1]) if extra else None)
		for i in range(count)
	]
	return winner, shortlist

# Poids relatifs (buts / passes décisives) par poste — reflètent la
# tendance naturelle d'un poste à marquer ou à faire une passe décisive.
_GOAL_WEIGHT_BY_POST = {"BU": 10, "AD": 7, "AG": 7, "MO": 6, "M": 3, "MD": 2, "DD": 1, "DG": 1, "DC": 1, "G": 0.2}
_ASSIST_WEIGHT_BY_POST = {"BU": 3, "AD": 6, "AG": 6, "MO": 7, "M": 8, "MD": 4, "DD": 3, "DG": 3, "DC": 1, "G": 0.2}

# Effectif minimum en dessous duquel on complète avec des joueurs fantômes
# (voir _GhostTeammate) — sous ce seuil, la base de données ne fournit pas
# assez de joueurs réels pour répartir les buts de façon crédible (ex : un
# club à 1 seul joueur suivi qui absorberait tous les buts de la saison).
_MIN_SQUAD_FOR_STATS = 11
_NO_GHOST_MIN_SQUAD = 13   # v13.5.2 : à partir de cet effectif suivi, plus aucun fantôme dans la répartition des buts/passes
_GHOST_SQUAD_TEMPLATE = ["G", "DD", "DC", "DC", "DG", "MD", "M", "M", "MO", "AD", "BU", "AG", "DC", "M", "BU"]

# Postes offensifs pris en compte pour juger si un effectif réel est
# "complet" côté attaque. Un club dont l'effectif suivi compte STRICTEMENT
# MOINS de _MIN_ATTACKERS joueurs à ces postes (ex : 4 attaquants suivis sur
# tout l'effectif) passe en mode "fantômes dominants" : cf.
# _GHOST_DOMINANT_RATIO plus bas.
_ATTACK_POSTS = {"BU", "AG", "AD", "MO"}
_MIN_ATTACKERS = 5

# Part MINIMALE (en espérance) des buts/passes d'un club à effectif offensif
# incomplet qui doit revenir à des joueurs fantômes plutôt qu'à ses joueurs
# réels — fixé au-dessus des 85% demandés pour garder une marge de sécurité
# face à l'aléatoire de choices().
_GHOST_DOMINANT_RATIO = 0.85


def _squad_missing_post(players_for_team):
	"""True si l'effectif réel suivi (hors fantômes) compte STRICTEMENT moins
	de _MIN_ATTACKERS joueurs aux postes offensifs (_ATTACK_POSTS : BU, AG,
	AD, MO)."""
	n_attackers = sum(1 for p in players_for_team if p.post.abrv in _ATTACK_POSTS)
	return n_attackers < _MIN_ATTACKERS


def _scale_ghost_weights(pool, weights, real_names, ratio=_GHOST_DOMINANT_RATIO):
	"""Reçoit les poids déjà calculés pour `pool` (joueurs réels + fantômes,
	même ordre) et, si le pool contient des fantômes, les sur-pondère
	globalement pour que leur part totale du poids — donc, en espérance sur
	la saison, des buts/passes tirés par choices() — atteigne `ratio`.
	Ne modifie rien si le pool ne contient aucun fantôme."""
	ghost_idx = [i for i, p in enumerate(pool) if p.name not in real_names]
	if not ghost_idx:
		return weights
	real_total = sum(w for i, w in enumerate(weights) if i not in ghost_idx) or 1e-9
	ghost_total = sum(weights[i] for i in ghost_idx) or 1e-9
	target_ghost_total = (ratio / (1 - ratio)) * real_total
	scale = target_ghost_total / ghost_total
	return [w * scale if i in ghost_idx else w for i, w in enumerate(weights)]


class _GhostPost:
	__slots__ = ("abrv",)
	def __init__(self, abrv):
		self.abrv = abrv


class _GhostTeammate:
	"""Joueur fantôme temporaire : comble un effectif trop clairsemé (base
	de données incomplète, ex : un club retombé à 1-2 joueurs suivis après
	des vagues de retraites) pour que la répartition des buts reste
	crédible. N'apparaît JAMAIS dans les stats, le rapport, ni plist — ses
	buts/passes sont simplement retirés du calcul (voir _distribute_club_matches),
	comme s'ils étaient marqués par « le reste de l'effectif »."""
	__slots__ = ("name", "post", "note")
	def __init__(self, name, post_abrv, note):
		self.name = name
		self.post = _GhostPost(post_abrv)
		self.note = note


def _fill_ghost_squad(players_for_club, target_size=_MIN_SQUAD_FOR_STATS):
	"""Complète l'effectif réel par des fantômes dans 2 cas :
	  - effectif trop petit (< target_size), comme avant ;
	  - OU effectif avec moins de _MIN_ATTACKERS joueurs aux postes offensifs
	    (_ATTACK_POSTS : BU, AG, AD, MO), quelle que soit sa taille (un club à
	    20 joueurs mais seulement 3 attaquants suivis reste "incomplet").
	    Dans ce 2ᵉ cas on ajoute le gabarit fantôme complet (tous les
	    postes), pas juste de quoi atteindre target_size, pour que le pool
	    de fantômes soit assez fourni pour absorber la majorité des buts
	    (cf. _scale_ghost_weights / _GHOST_DOMINANT_RATIO dans
	    _distribute_matches)."""
	missing_post = _squad_missing_post(players_for_club)
	if not missing_post and len(players_for_club) >= target_size:
		return []
	avg_note = (sum(p.note for p in players_for_club) / len(players_for_club)) if players_for_club else 50
	if missing_post:
		return [_GhostTeammate(f"_ghost_{i}", post_abrv, avg_note)
				for i, post_abrv in enumerate(_GHOST_SQUAD_TEMPLATE)]
	ghosts = []
	i = 0
	while len(players_for_club) + len(ghosts) < target_size:
		post_abrv = _GHOST_SQUAD_TEMPLATE[i % len(_GHOST_SQUAD_TEMPLATE)]
		ghosts.append(_GhostTeammate(f"_ghost_{i}", post_abrv, avg_note))
		i += 1
	return ghosts


# v13.5.3 : journaux de la saison tenus par match.py (xG par match, conditions de match), lus ici sans les vider
# (run_simulation.py les vide et les range dans le contexte après player_saison)
def _match_xg_log():
	try:
		import match as _m
		return getattr(_m, "MATCH_XG", None) or {}
	except Exception:
		return {}


def _match_cond_log():
	try:
		import match as _m
		return getattr(_m, "MATCH_COND", None) or {}
	except Exception:
		return {}


# v11.3.3 : + lineups (compositions match par match, cf. playing_time.build_match_lineups)
def _distribute_club_matches(players_for_club, club, availability_by_name=None, lineups=None):
	"""Répartit les buts/passes décisives de la saison des joueurs de `club`
	DIRECTEMENT à partir de ses vrais matchs (club.historique), au lieu de
	tirer un total par joueur puis de le recaser après coup. Pour chaque
	match, on tire les buteurs (et leur passeur) un par un parmi l'effectif,
	pondéré par poste ET par note de saison — donc la somme des buts
	attribués sur un match donné est TOUJOURS exactement égale au score réel
	du club sur ce match (impossible d'avoir deux joueurs à 5 buts chacun sur
	un même match gagné 5-2).

	`availability_by_name` (cf. player_saison) réduit PROPORTIONNELLEMENT le
	poids de chaque joueur suivi dans ce tirage selon la part de la saison où
	il était disponible (blessure) : un joueur out toute la saison
	(disponibilité 0) a un poids nul et ne peut donc plus se voir attribuer
	de but/passe, même sur les matchs où le club a marqué. Sans ça, un joueur
	blessé toute l'année continuait de concourir pour les buts/passes de son
	club sur 100% de ses matchs, malgré une indisponibilité totale (audit
	demandé par l'utilisateur).

	Si l'effectif réel suivi est trop clairsemé (< _MIN_SQUAD_FOR_STATS), il
	est complété par des joueurs fantômes (_fill_ghost_squad) le temps du
	tirage, pour qu'un joueur seul dans son club n'absorbe pas tous les buts
	de la saison — leurs buts sont simplement perdus, pas ceux d'un joueur
	réel. Solution provisoire en attendant l'agrandissement de la base.

	Écrase player.but/player.dpas (remis à 0 puis reconstruits). sbut/sdpas
	(cumuls carrière) sont ajustés du même delta pour rester cohérents avec
	stats() qui les a déjà incrémentés avec l'ancien tirage.

	Renvoie {player.name: [liste d'événements par match]} pour l'affichage
	détaillé dans le rapport (un événement par match où le joueur a
	marqué et/ou délivré une passe ; matchs sans contribution omis).
	"""
	historique = getattr(club, "historique", None) if club is not None else None
	# v12.8.0 : + cleans_attr : les clean sheets du gardien sont désormais répartis match par match (score_contre == 0)
	return _distribute_matches(players_for_club, historique, but_attr="but", dpas_attr="dpas",
								availability_by_name=availability_by_name,
								team_name=getattr(club, "nom", None),
								lineups=lineups, cleans_attr="cleans",
								sp_scope="club")  # v11.3.3 ; v13.6.1 : + hiérarchie des tireurs


# v11.3.3 : + lineups (compositions match par match, cf. playing_time.build_match_lineups)
def _distribute_nation_matches(players_for_nation, nation_historique, availability_by_name=None, nation_name=None, lineups=None):
	"""Équivalent de _distribute_club_matches, mais pour les matchs joués EN
	SÉLECTION NATIONALE cette saison (nation_historique_par_nom, construit
	par nations.py::national() à partir des matchs internationaux réellement
	joués). Écrase but_nat/dpas_nat (buts/passes de la SAISON) et alimente
	sbut_nat/sdpas_nat (cumul carrière), jamais but/dpas (stats club), pour ne
	pas les mélanger. Même prise en compte de la disponibilité (blessure) que
	_distribute_club_matches.

	FIX cumul carrière en sélection : _distribute_matches retire d'abord de
	sbut/sdpas la valeur COURANTE de but/dpas avant de tout recalculer, ce qui
	est juste pour le club (stats() vient d'y ajouter un tirage provisoire de
	la MÊME saison, à annuler) mais faux pour la sélection : personne n'y
	ajoute de tirage provisoire, but_nat/dpas_nat contiennent donc encore les
	buts de la saison PRÉCÉDENTE, déjà cumulés. Résultat : sbut_nat/sdpas_nat
	perdaient chaque année les buts de l'an passé et ne valaient jamais que la
	saison en cours. On remet donc but_nat/dpas_nat à 0 avant l'appel : rien
	n'est retiré du cumul, la saison est simplement ajoutée."""
	for _p in players_for_nation:
		_p.but_nat = 0
		_p.dpas_nat = 0
		_p.cleans_nat = 0   # v12.8.0 : clean sheets en sélection, même principe que but_nat/dpas_nat
	# v12.8.0 : + cleans_attr / gk_post_fn : gardien = poste tenu EN SÉLECTION (poste temporaire compris, cf. national_post)
	return _distribute_matches(players_for_nation, nation_historique, but_attr="but_nat", dpas_attr="dpas_nat",
								availability_by_name=availability_by_name, team_name=nation_name,
								lineups=lineups, cleans_attr="cleans_nat",
								gk_post_fn=lambda _gp: national_post.post_of(_gp, "nat").abrv,
								sp_scope="nat")  # v11.3.3 ; v13.6.1 : + hiérarchie des tireurs


def repair_national_career_totals(plist):
	"""Reconstruit sbut_nat/sdpas_nat (cumul carrière en sélection) d'anciens
	joueurs/checkpoints touchés par le bug corrigé dans _distribute_nation_matches
	(le cumul était écrasé chaque saison par les seules stats de la saison).
	Chaque ligne de season_history garde les buts/passes en sélection de sa
	saison (buts_selection/passes_selection) ; on ne compte que les saisons où
	le joueur a réellement été retenu (matchs_joues_selection > 0), car les
	lignes des autres saisons pouvaient recopier des valeurs périmées (autre
	bug corrigé dans player_saison). N'augmente jamais un cumul existant à la
	baisse (max) : sans danger sur une sauvegarde déjà saine, ou dont
	l'historique est incomplet. Renvoie le nombre de joueurs corrigés."""
	corriges = 0
	for p in plist:
		historique = getattr(p, "season_history", None) or []
		buts = sum((h.get("buts_selection") or 0) for h in historique if (h.get("matchs_joues_selection") or 0) > 0)
		passes = sum((h.get("passes_selection") or 0) for h in historique if (h.get("matchs_joues_selection") or 0) > 0)
		change = False
		if buts > getattr(p, "sbut_nat", 0):
			p.sbut_nat = buts
			change = True
		if passes > getattr(p, "sdpas_nat", 0):
			p.sdpas_nat = passes
			change = True
		if change:
			corriges += 1
	return corriges


# Taille cible d'une sélection nationale (format Coupe du Monde, ~23 joueurs),
# répartie par poste. Utilisée par _select_national_squad pour que la fiche
# nation (report_generator.py::_nation_page_html) et le tirage des buts/passes
# en sélection (_distribute_nation_matches) s'appuient sur le MÊME effectif
# réaliste, plutôt que sur l'ensemble flou de "tous les joueurs de cette
# nationalité" utilisé auparavant.
_NATION_SQUAD_QUOTAS = [
	("G", 3), ("DC", 3), ("DG", 2), ("DD", 2),
	("MD", 2), ("M", 2), ("MO", 2),
	("AG", 2), ("AD", 2), ("BU", 3),
]
_NATION_SQUAD_TARGET_SIZE = sum(quota for _, quota in _NATION_SQUAD_QUOTAS)


def _national_squad_quotas_for_tactic(slots):
	"""Quotas d'appel {poste: nb de joueurs} adaptés à la TACTIQUE du
	sélectionneur (9.4, cf. match.coach_tactic_slots/coaches.
	national_coach_tactic_slots), pour que la sélection nationale appelle
	des joueurs cohérents avec la composition qu'elle va réellement jouer,
	au lieu du profil fixe (~4-3-3) de _NATION_SQUAD_QUOTAS.

	Règle : toujours 3 gardiens (une tactique ne joue jamais qu'UN gardien
	titulaire — slots_g == 1 dans coach_tactics — mais il faut quand même
	de la profondeur de banc à ce poste), et pour chaque AUTRE poste, 2
	joueurs appelés par titulaire que la tactique y prévoit. Un poste laissé
	à 0 titulaire par la tactique (ex. MO dans un 4-4-2 classique, DD/DG
	dans un 3-5-2) n'appelle personne : un sélectionneur qui ne joue jamais
	avec un meneur de jeu n'en convoque pas deux pour le banc. Comme chaque
	tactique de coach_tactics aligne exactement 10 titulaires de champ, le
	total appelé reste 23 (3 + 2×10) quelle que soit la tactique — seule la
	RÉPARTITION par poste change.

	`slots` est la carte renvoyée par coach_tactic_slots()/
	national_coach_tactic_slots() ; si elle est vide/None (pas de
	sélectionneur, pas de tactique saisie, ou COACH_TACTICS_ENABLED
	désactivé), renvoie None pour que l'appelant retombe sur les quotas
	fixes par défaut (_NATION_SQUAD_QUOTAS)."""
	if not slots:
		return None
	return [
		(post_abrv, 3 if post_abrv == "G" else 2 * int(slots.get(post_abrv, 0) or 0))
		for post_abrv, _default_quota in _NATION_SQUAD_QUOTAS
	]


def _select_national_squad(players_for_nation, quotas=_NATION_SQUAD_QUOTAS, target_size=_NATION_SQUAD_TARGET_SIZE, temp_posts=True):   # v12.10.4 : + temp_posts
	"""Construit une sélection nationale réaliste (≈23 joueurs, format Coupe
	du Monde) à partir des VRAIS joueurs suivis de cette nationalité, en
	visant `quotas` postes par poste (meilleure note d'abord).

	Contrairement à national_selection() (players.py, utilisée pour les
	compositions de finale), cette fonction ne fabrique JAMAIS de joueur
	fictif : si une sélection n'a pas assez de joueurs suivis à un poste
	donné (base de données trop clairsemée à ce poste pour ce pays), les
	places manquantes de ce poste sont simplement reportées sur le reste de
	l'effectif (meilleurs joueurs restants, tous postes confondus). Si le
	vivier réel total de la nation est plus petit que `target_size`, la
	sélection renvoyée est simplement plus courte — jamais complétée par un
	joueur inventé."""
	# v12.1.0 : on efface d'abord tout poste temporaire laissé par la sélection précédente
	# v12.10.4 : temp_posts=False pour les sélections U21 (mêmes règles de convocation, mais SANS poste temporaire : _nat_post /
	# _nat_malus sont des attributs de la sélection A, que la convocation U21 ne doit ni poser ni effacer)
	if temp_posts:
		national_post.reset_temp_post(players_for_nation)
	by_post = {}
	for p in players_for_nation:
		by_post.setdefault(p.post.abrv, []).append(p)
	for lst in by_post.values():
		lst.sort(key=lambda p: -p.note)

	selected = []
	selected_ids = set()
	leftover_quota = 0
	for post_abrv, quota in quotas:
		pool = by_post.get(post_abrv, [])
		take = pool[:quota]
		selected.extend(take)
		selected_ids.update(id(p) for p in take)
		leftover_quota += quota - len(take)

	# v12.1.0 : poste TEMPORAIRE -- un joueur non retenu à son poste peut être convoqué à un poste voisin avec un
	# malus de note (-5, sélection uniquement) s'il bat quand même un concurrent qui joue à son vrai poste
	# (cf. national_post.py). Se fait AVANT le repli « meilleurs restants » ci-dessous.
	_post_by_abrv = {po.abrv: po for po in post_list}
	if temp_posts:   # v12.10.4
		national_post.assign_temp_posts(players_for_nation, selected, quotas, _post_by_abrv)
	selected_ids = {id(p) for p in selected}
	leftover_quota = sum(quota for _, quota in quotas) - len(selected)

	if leftover_quota > 0:
		remaining = sorted(
			(p for p in players_for_nation if id(p) not in selected_ids),
			key=lambda p: -p.note,
		)
		selected.extend(remaining[:leftover_quota])

	# v12.1.1 : FIGE le poste tenu en sélection pour TOUS les retenus (pas seulement les postes temporaires). Sans ça, un
	# joueur reconverti par son club après la convocation (position_change.run, avant player_saison) changeait de poste
	# dans la sélection aussi (ex. Olise AD convoqué comme AD, devenu BU au Bayern -> 3 BU au lieu de 2).
	for _sel in (selected if temp_posts else ()):   # v12.10.4 : pas de poste figé pour une sélection U21
		if getattr(_sel, "_nat_post", None) is None:
			_sel._nat_post = _sel.post
			_sel._nat_malus = 0

	return selected


# Seuil (en mois d'indisponibilité restants au moment de la sélection, donc
# AVANT la résolution de la saison en cours puisque group_players_by_nation
# est appelé par nations.py::national() avant player_saison()) à partir
# duquel un joueur blessé est considéré indisponible pour toute la durée —
# ou l'essentiel — de la prochaine campagne internationale, et donc exclu
# des sélections nationales au même titre qu'un suspendu/libre/retraité.
_MIN_INJURY_MONTHS_EXCLUDE_NATIONAL = 6

# 9.15 : estimation de secours du nombre de matchs joués par un club sur une
# saison, utilisée uniquement quand le calendrier réel de la saison
# (club.historique) est vide/indisponible pour un club donné (cas rare :
# club fraîchement créé sans historique encore attaché). Sert à convertir un
# nombre de matchs manqués (blessure/suspension) en fraction de saison sans
# jamais diviser par zéro ni laisser l'indisponibilité sans effet.
_DEFAULT_SEASON_MATCHES = 38


# v11.7.0 : un joueur peut être appelé en sélection seulement s'il joue au moins un match cette saison
def _national_call_eligible(p):
	"""False pour un joueur libre / suspendu / retraité, ou qui n'a disputé AUCUN match avec son club cette
	saison (_apps_club == 0, posé par playing_time.apply_lineups). Les joueurs de complément (_national_filler,
	Libres par construction) sont exemptés. `_apps_club` à None (système de temps de jeu inactif, club sans
	match) : pas d'information, donc éligible."""
	if getattr(p, "_national_filler", False):
		return p.club != "Retraite"
	if p.club in ("Libre", "Suspendu", "Retraite"):
		return False
	apps = getattr(p, "_apps_club", None)
	return apps is None or apps > 0


def _call_up_filter(squad, players, temp_posts=True):
	"""v12.10.4 : extrait (à l'identique) du bloc de player_saison() qui retire de la liste d'une sélection les joueurs inéligibles
	(libre / suspendu / retraité, ou 0 match avec son club cette saison, cf. _national_call_eligible), puis les remplace par le
	meilleur joueur éligible restant de `players` (même poste d'abord). Les joueurs de complément (_national_filler) restent.
	Utilisé par les sélections A (temp_posts=True : poste de sélection temporaire compris) et U21 (temp_posts=False : poste naturel,
	aucun attribut _nat_post / _nat_malus touché). Renvoie la nouvelle liste."""
	_kept = [_sp for _sp in squad if _national_call_eligible(_sp)]
	_removed = [_sp for _sp in squad if not _national_call_eligible(_sp)]
	if _removed:
		_in_ids = {id(_sp) for _sp in _kept}
		_pool = sorted((_x for _x in players if id(_x) not in _in_ids and _national_call_eligible(_x)),
					   key=lambda _x: (bool(getattr(_x, "_national_filler", False)), -_x.note))
		for _gone in _removed:
			if getattr(_gone, "_national_filler", False):
				continue
			_want = national_post.nat_post_abrv(_gone) if temp_posts else _gone.post.abrv
			_rep = next((_x for _x in _pool if _x.post.abrv == _want), None) or (_pool[0] if _pool else None)
			if _rep is not None:
				_pool.remove(_rep)
				if temp_posts:
					_rep._nat_post, _rep._nat_malus = _rep.post, 0
				_kept.append(_rep)
	return _kept


def group_players_by_nation(plist):
	"""Regroupe les joueurs par nationalité (nat.nom), en excluant les
	joueurs non-sélectionnables (Suspendu/Libre/Retraite, même convention
	que selection_post/_nation_players_this_season) — SAUF les joueurs de
	complément générés par _fill_national_pool_with_regens (marqués
	`_national_filler`), volontairement créés "Libre" mais bien
	sélectionnables pour combler un manque de profondeur à un poste.
	Exclut aussi les joueurs gravement blessés (cf.
	_MIN_INJURY_MONTHS_EXCLUDE_NATIONAL) : une longue indisponibilité rend un
	joueur tout aussi indisponible pour sa sélection que pour son club.
	Utilisée pour précalculer, en un seul point (cf. nations.py::national(),
	AVANT de jouer le moindre match international de la saison), le même
	effectif (_select_national_squad) qui servira à la fois :
	- aux \"compositions\" de finale affichées sur les fiches résumé des
	  compétitions de sélections (national_lineup_dict_from_squad) ;
	- à la fiche nation du rapport (report_generator.py) ;
	- à la répartition des buts/passes décisives en sélection
	  (player_saison() -> _distribute_nation_matches).
	Sans ce point de calcul unique, chacun de ces trois usages recalculait
	sa propre sélection à un moment différent (et avec un algorithme
	différent), d'où des compositions sans rapport les unes avec les
	autres."""
	by_nation = {}
	for p in plist:
		# Retraite/Suspendu excluent TOUJOURS, même un joueur de complément
		# (cf. _fill_national_pool_with_regens) : une fois retraité, il ne
		# doit plus compter dans le vivier, comme n'importe quel joueur.
		if p.club in ("Suspendu", "Retraite"):
			continue
		if p.club == "Libre" and not getattr(p, "_national_filler", False):
			continue
		if getattr(p, "injured_months", 0) >= _MIN_INJURY_MONTHS_EXCLUDE_NATIONAL:
			continue
		by_nation.setdefault(p.nat.nom, []).append(p)
	return by_nation


def _fill_national_pool_with_regens(plist, nlist):
	"""Garantit, pour CHAQUE nation, un vivier minimum de VRAIS joueurs
	suivis (au moins de quoi couvrir _NATION_SQUAD_QUOTAS à chaque poste)
	AVANT le calcul de la sélection nationale de la saison (cf.
	nations.py::national(), juste avant _select_national_squad).

	Corrige à la racine le manque de profondeur de certaines petites
	sélections (aucun joueur suivi à un poste donné), plutôt que de se
	reposer uniquement sur un nom d'appoint purement cosmétique au moment
	de l'affichage (cf. national_lineup_dict_from_squad, qui reste un
	filet de sécurité pour le cas résiduel où même ceci ne suffirait pas) :
	ces joueurs de complément sont de VRAIS Player, ajoutés à plist, avec
	une carrière normale ensuite (stats, vieillissement, retraite, et même
	un éventuel recrutement par un club via la réinsertion normale des
	joueurs Libres — cf. player_saison()).

	Créés "Libre" (agents libres, pas rattachés à un club professionnel :
	il ne s'agit pas de vrais titulaires, juste de quoi ne jamais laisser
	un poste totalement vide) avec une note et une valeur volontairement
	faibles, grossièrement mises à l'échelle du niveau (nv) de la nation —
	un joueur de complément d'une sélection modeste reste modeste, pas un
	crack. Marqués `_national_filler = True` pour rester sélectionnables
	malgré le statut Libre (cf. group_players_by_nation)."""
	# 9.4 : le vivier minimum garanti doit couvrir les quotas de la tactique
	# du sélectionneur (cf. _national_squad_quotas_for_tactic), pas le profil
	# fixe par défaut — sinon un sélectionneur en 3-5-2 (besoin de 6 DC, 0
	# DD/DG) pouvait manquer de vrais DC alors que ce module comblait DD/DG,
	# des postes qu'il ne joue jamais.
	from coaches import national_coach_tactic_slots
	by_nation = group_players_by_nation(plist)
	added = 0
	for nation in nlist:
		by_post_count = {}
		for p in by_nation.get(nation.nom, []):
			by_post_count[p.post.abrv] = by_post_count.get(p.post.abrv, 0) + 1
		# Échelle volontairement approximative et toujours modeste (jamais
		# un niveau de titulaire sérieux), juste assez pour varier un peu
		# selon la force globale de la nation.
		base_note = max(20, min(50, (nation.nv or 0) // 35))
		quotas = _national_squad_quotas_for_tactic(national_coach_tactic_slots(nation.nom)) or _NATION_SQUAD_QUOTAS
		for post_abrv, quota in quotas:
			missing = quota - by_post_count.get(post_abrv, 0)
			if missing <= 0:
				continue
			post_obj = next((post for post in post_list if post.abrv == post_abrv), None)
			if post_obj is None:
				continue
			for _ in range(missing):
				p = Player("Libre", post_obj)
				p.nat = nation
				p.name = name_select(nation)
				p.note = max(1, base_note + randint(-5, 5))
				p.valeur = randint(1, 4)
				p._national_filler = True
				plist.append(p)
				added += 1
	if added:
		print(f"{added} joueur(s) de complément (agents libres, faible niveau) généré(s) pour combler la profondeur de certaines sélections nationales.")
	return plist


def national_lineup_dict_from_squad(squad, nation=None, slots=None):
	"""Équivalent de national_lineup_dict(), mais à partir de l'effectif réel
	retenu pour la saison (cf. _select_national_squad) au lieu d'un tirage
	indépendant (l'ancienne national_selection(), qui pouvait en plus
	inventer un joueur fictif) : garantit que la composition affichée sur
	les fiches résumé des compétitions de sélections correspond exactement
	à l'effectif affiché sur la fiche nation.

	`slots` (optionnel) : carte {poste: nb de titulaires} de la tactique du
	sélectionneur (cf. match.coach_tactic_slots / club_tactic_slots) -- le
	4-3-3 par défaut (playing_time.POST_SLOTS) si absente (pas de
	sélectionneur identifié, tactiques désactivées...).

	Si un poste du onze type n'a AUCUN joueur réel disponible (petite
	sélection dont la base ne suit pas assez de joueurs à ce poste), un nom
	d'appoint plausible est généré pour ce poste (cf. match.py::name_select,
	même mécanisme que le joueur "de complément" déjà utilisé ailleurs pour
	le Onze Type de la compétition) plutôt que de laisser un slot vide sur
	la composition. C'est PUREMENT cosmétique : ce nom n'est écrit nulle
	part ailleurs (pas de stats, pas de trophées, jamais réutilisé),
	contrairement à l'ancienne national_selection() qui injectait un vrai
	Player fictif dans plist."""
	if slots is None:
		from playing_time import POST_SLOTS
		slots = POST_SLOTS
	# v12.1.0 : poste et note de SÉLECTION (poste temporaire + malus éventuels, cf. national_post.py)
	by_post = {}
	for p in squad:
		by_post.setdefault(national_post.nat_post_abrv(p), []).append(p)
	for lst in by_post.values():
		lst.sort(key=lambda p: -national_post.nat_note(p))

	used_ids = set()

	def _placeholder(post, slot_label):
		if nation is None:
			return None
		return {"name": name_select(nation), "nat": nation.gent, "note": None,
				"slot": slot_label, "post": post, "placeholder": True}

	starting = []
	for post, n in slots.items():
		pool = by_post.get(post, [])
		for i in range(n):
			slot_label = f"{post}{i + 1}" if n > 1 else post
			if i < len(pool):
				p = pool[i]
				used_ids.add(id(p))
				# v12.1.0 : "note" = note de sélection (malus compris), "temp_post" = poste réel si poste temporaire
				starting.append({"name": p.name, "nat": p.nat.gent, "note": national_post.nat_note(p), "slot": slot_label, "post": post,
				                 "temp_post": p.post.abrv if national_post.has_temp_post(p) else None,
				                 "number": shirt_numbers.number_for(p, "nation")})   # v11.7.0
			else:
				placeholder = _placeholder(post, slot_label)
				if placeholder is not None:
					starting.append(placeholder)

	bench = [
		# v12.1.0 : poste / note de sélection (poste temporaire + malus compris)
		{"name": p.name, "post": national_post.nat_post_abrv(p), "nat": p.nat.gent, "note": national_post.nat_note(p),
		 "temp_post": p.post.abrv if national_post.has_temp_post(p) else None,
		 "number": shirt_numbers.number_for(p, "nation")}   # v11.7.0
		for p in squad if id(p) not in used_ids
	]
	post_order = {"G": 0, "DG": 1, "DC": 2, "DD": 3, "MD": 4, "M": 5, "MO": 6, "AG": 7, "BU": 8, "AD": 9}
	bench.sort(key=lambda p: post_order.get(p["post"], 99))
	return {"starting": starting, "bench": bench}


# v11.3.3 : + lineups. Si fournies (une composition par match de `historique`, cf.
# playing_time.build_match_lineups), seuls les joueurs réellement sur le terrain
# lors d'un match peuvent marquer / délivrer une passe sur ce match, et chaque
# match de team_matches embarque sa composition ("lineup") : c'est ce qui alimente
# l'onglet « Matchs » de la fiche joueur, identique pour tous les coéquipiers.
# v12.8.0 : + cleans_attr (compteur de clean sheets de la saison : "cleans" club / "cleans_nat" sélection ; None = pas de
# comptage) et gk_post_fn (poste -> abréviation, pour reconnaître le gardien ; défaut : poste du joueur)
# v13.6.1 : + sp_scope ("club" / "nat" / "u21" : périmètre de la hiérarchie des tireurs, cf. set_pieces.py ; None = pas de coups de pied arrêtés)
def _distribute_matches(players_for_team, historique, but_attr, dpas_attr, availability_by_name=None, team_name=None,
							 lineups=None, cleans_attr=None, gk_post_fn=None, sp_scope=None):
	"""Renvoie (match_log_by_player, team_matches).

	team_matches est la liste ORDONNÉE (même ordre que `historique`, donc
	chronologique) de TOUS les matchs de l'équipe cette saison — y compris
	les matchs sans but marqué par cette équipe (0-0, défaites 0-x) — avec
	pour chacun le score réel et la liste des VRAIS buteurs/passeurs
	(joueurs suivis uniquement ; les fantômes n'apparaissent jamais). Sert
	à afficher, sur la fiche club, tous les matchs de la saison avec leurs
	vrais résultats et buteurs, au lieu du seul résumé de classement.

	`team_name` (nom du club ou de la nation) est recopié, avec le
	`match_id`, sur chaque événement de match_log_by_player : cela permet de
	retrouver plus tard (cf. players.py::puskas) la liste EXACTE des buteurs
	de ce match précis dans club_match_events/nation_match_events, pour
	calculer la même minute \"fantôme\" que celle affichée sur la fiche
	club/nation (cf. report_generator._ghost_minutes_for_scorers) plutôt
	qu'une minute indépendante et donc incohérente avec le reste du rapport.
	"""
	sbut_attr, sdpas_attr = f"s{but_attr}", f"s{dpas_attr}"
	match_log_by_player = {p.name: [] for p in players_for_team}
	team_matches = []
	for p in players_for_team:
		delta = getattr(p, but_attr, 0)
		setattr(p, sbut_attr, max(0, getattr(p, sbut_attr, 0) - delta))
		delta_d = getattr(p, dpas_attr, 0)
		setattr(p, sdpas_attr, max(0, getattr(p, sdpas_attr, 0) - delta_d))
		setattr(p, but_attr, 0)
		setattr(p, dpas_attr, 0)
		# v12.8.0 : même remise à zéro pour les clean sheets (le tirage provisoire de stats() est retiré du cumul carrière)
		if cleans_attr:
			setattr(p, f"s{cleans_attr}", max(0, getattr(p, f"s{cleans_attr}", 0) - getattr(p, cleans_attr, 0)))
			setattr(p, cleans_attr, 0)

	if not historique or not players_for_team:
		return match_log_by_player, team_matches

	_availability_by_name = availability_by_name or {}

	def _weight(p, table):
		base = table.get(p.post.abrv, 1)
		# Quadratique plutôt que linéaire : un joueur à 90/100 pèse ~3x plus
		# qu'un joueur à 50/100 (contre 1,8x en linéaire), pour que les
		# meilleures notes concentrent vraiment plus de buts/passes.
		note_factor = max(0.05, p.note / 50) ** 2
		# La `note` seule était 100% du poids : une seule saison "moyenne"
		# (tier 3, note ~50) suffisait à faire disparaître un attaquant
		# habituellement décisif du partage des buts, même si son niveau
		# général (valeur marchande) reste très élevé. On mixe donc un
		# facteur `valeur`, mais en poids MINORITAIRE (25%) : poste et note
		# restent largement dominants (75%) dans le partage, la valeur ne
		# sert qu'à stabiliser/amortir les creux ponctuels d'un titulaire
		# confirmé plutôt qu'à les effacer.
		valeur = max(0.05, getattr(p, "valeur", 20) / 60) ** 0.8
		# Disponibilité de la saison (blessure, cf. player_saison) :
		# réduction PROPORTIONNELLE et directe du poids — un joueur absent
		# la moitié de la saison voit son poids divisé par 2, un joueur out
		# toute la saison (0.0) a un poids nul et ne peut donc plus se voir
		# attribuer de but/passe (audit demandé par l'utilisateur). Poids par
		# défaut 1.0 (fantômes, joueurs sans entrée connue) : comportement
		# inchangé pour tout ce qui n'est pas concerné par une blessure.
		# v11.3.3 : avec des compositions, la disponibilité (blessure) et le temps de
		# jeu sont déjà reflétés par les matchs réellement joués : on ne les applique
		# pas une 2e fois ici.
		availability = 1.0 if lineups else _availability_by_name.get(p.name, 1.0)
		return base * (note_factor ** 0.75) * (valeur ** 0.25) * availability

	# Effectif offensif "incomplet" (moins de _MIN_ATTACKERS joueurs suivis
	# aux postes BU/AG/AD/MO) : dans ce cas seulement, on sur-pondère les
	# fantômes (_scale_ghost_weights) pour que la majorité des buts/passes du
	# club leur revienne, plutôt qu'à quelques attaquants réels qui se
	# répartiraient sinon tous les buts de façon peu crédible (ex : un seul
	# attaquant suivi qui finirait à 100 buts sur la saison). Un effectif
	# offensif complet (au moins 6 joueurs à ces postes) n'est PAS concerné :
	# les fantômes éventuels (ajoutés seulement pour la taille, cf.
	# _fill_ghost_squad) gardent alors un poids neutre, comme avant.
	# v13.5.2 : un effectif suivi assez fourni (>= _NO_GHOST_MIN_SQUAD joueurs) n'a plus de « joueur hors effectif suivi » : ses buts
	# et passes vont tous à ses joueurs réels sur le terrain (avant, moins de _MIN_ATTACKERS attaquants suivis suffisait à confier ~85 %
	# des buts à des fantômes, d'où des 6-0 sans buteur identifié). Les petits effectifs gardent les fantômes.
	if len(players_for_team) >= _NO_GHOST_MIN_SQUAD:
		missing_post = False
		ghosts = []
	else:
		missing_post = _squad_missing_post(players_for_team)
		ghosts = _fill_ghost_squad(players_for_team)
	pool = players_for_team + ghosts
	real_names = {p.name for p in players_for_team}
	# v13.6.1 : hiérarchie des tireurs de penalty / coup franc de l'équipe (places de TOUT l'effectif, cf. set_pieces.positions)
	_sp_pos = set_pieces.positions(players_for_team, sp_scope) if (sp_scope and lineups) else None
	_sp_real = {p.name: p for p in players_for_team}
	goal_weights = [_weight(p, _GOAL_WEIGHT_BY_POST) for p in pool]
	if missing_post:
		goal_weights = _scale_ghost_weights(pool, goal_weights, real_names)

	# v11.3.3 : masque « est sur le terrain » : les joueurs réels hors composition
	# ont un poids nul sur ce match (les fantômes restent toujours éligibles).
	def _on_pitch_weights(cands, weights, lineup):
		masked = [w if (c.name not in real_names or c.name in lineup) else 0.0 for c, w in zip(cands, weights)]
		return masked if sum(masked) > 0 else weights   # garde-fou : jamais tout à 0

	# v13.5.7 : prolongation -- les buts marqués après la 90e (score_pour = score APRÈS prolongation) sont attribués à des joueurs encore sur le
	# terrain à la fin du temps réglementaire (ni remplacés, ni expulsés) ; les fantômes restent toujours éligibles
	def _on_pitch_et_weights(cands, weights, lineup):
		masked = [w if (c.name not in real_names or (c.name in lineup and lineup[c.name].get("sortie") is None)) else 0.0 for c, w in zip(cands, weights)]
		return masked if sum(masked) > 0 else weights

	for _mi, m in enumerate(historique):  # v11.3.3 : + index du match
		_lineup = lineups[_mi] if lineups and _mi < len(lineups) else None  # v11.3.3
		n_goals = m["score_pour"]
		contrib = {}
		_sp = None   # v13.6.1 : coups de pied arrêtés du match (penalty / coups francs directs) ou None
		_sp_noass = set()
		# v13.5.7 : nombre de buts de CETTE équipe en prolongation, et buts de prolongation (buteur / passeur) pour la fiche de match
		n_et = min(n_goals, ((m.get("prolongation") or {}).get("et") or [0, 0])[0])
		et_goals = []
		# v13.5.7 : composition « temps réglementaire » : un joueur entré en prolongation (après la 90e) ne peut pas marquer / passer avant
		_lu_reg = ({_n: _e for _n, _e in _lineup.items() if (_e.get("entree") or 0) <= 90}
				   if (_lineup is not None and m.get("prolongation")) else _lineup)
		if n_goals > 0:
			# v11.3.3 : buteurs tirés parmi les joueurs présents sur le terrain
			_gw = _on_pitch_weights(pool, goal_weights, _lu_reg) if _lineup is not None else goal_weights   # v13.5.7 : _lu_reg
			scorers = choices(pool, weights=_gw, k=n_goals - n_et)   # v13.5.7 : k = buts du temps réglementaire
			if n_et:   # v13.5.7 : buts de la prolongation : parmi les joueurs encore sur le terrain à la 90e
				_gw_et = _on_pitch_et_weights(pool, goal_weights, _lineup) if _lineup is not None else goal_weights
				scorers = scorers + choices(pool, weights=_gw_et, k=n_et)
			# v13.6.1 : penalty / coups francs directs : le but est attribué au meilleur tireur de la hiérarchie présent sur le terrain
			# (set_pieces.roll_match modifie `scorers` sur place) ; un tel but n'a pas de passeur
			if _sp_pos is not None and _lineup is not None:
				_sp = set_pieces.roll_match(sp_scope, _sp_real, _sp_pos[0], _sp_pos[1], _lineup, scorers, n_goals - n_et,
											_rng.Random(f"{m.get('match_id')}|{team_name}|sp"))
				_sp_noass = set(_sp["noassist"]) if _sp else set()
			for _gi, scorer in enumerate(scorers):   # v13.5.7 : + index (les n_et derniers buts sont ceux de la prolongation)
				_is_et, _passer_name = _gi >= n_goals - n_et, None   # v13.5.7
				is_real_scorer = scorer.name in real_names
				if is_real_scorer:
					setattr(scorer, but_attr, getattr(scorer, but_attr) + 1)
					contrib.setdefault(scorer.name, {"buts": 0, "passes": 0})["buts"] += 1
				# ~70% des buts ont un passeur (un coéquipier différent du buteur,
				# fantôme ou réel — seul un passeur réel est crédité/affiché).
				if len(pool) > 1 and _gi not in _sp_noass and random() < 0.7:   # v13.6.1 : pas de passeur sur un penalty / coup franc direct
					candidates = [p for p in pool if p is not scorer]
					assist_weights = [_weight(p, _ASSIST_WEIGHT_BY_POST) for p in candidates]
					if missing_post:
						assist_weights = _scale_ghost_weights(candidates, assist_weights, real_names)
					# v11.3.3 : passeur lui aussi parmi les joueurs présents sur le terrain
					if _lineup is not None:
						# v13.5.7 : passeur d'un but de prolongation : lui aussi encore sur le terrain à la 90e
						assist_weights = (_on_pitch_et_weights(candidates, assist_weights, _lineup) if _is_et
										  else _on_pitch_weights(candidates, assist_weights, _lu_reg))
					passer = choices(candidates, weights=assist_weights, k=1)[0]
					if passer.name in real_names:
						setattr(passer, dpas_attr, getattr(passer, dpas_attr) + 1)
						contrib.setdefault(passer.name, {"buts": 0, "passes": 0})["passes"] += 1
						_passer_name = passer.name   # v13.5.7
				if _is_et:   # v13.5.7 : buts de prolongation, conservés tels quels pour que la fiche de match place buteur et passeur sans les retirer au sort
					et_goals.append({"scorer": scorer.name if is_real_scorer else None, "assist": _passer_name})
		# v13.6.1 : match sans but marqué : un penalty peut quand même être sifflé (et raté) -- même tirage que ci-dessus avec 0 but
		if _sp is None and _sp_pos is not None and _lineup is not None and n_goals <= 0:
			_sp = set_pieces.roll_match(sp_scope, _sp_real, _sp_pos[0], _sp_pos[1], _lineup, [], 0,
										_rng.Random(f"{m.get('match_id')}|{team_name}|sp"))
		# v12.8.0 : CLEAN SHEET RÉEL -- l'équipe n'a encaissé aucun but : le gardien titulaire de CE match (les gardiens ne sont
		# jamais remplacés, cf. playing_time.build_match_lineups) se voit créditer un clean sheet. Sans composition (repli),
		# un gardien réel est tiré selon sa note/valeur/disponibilité. Pas de gardien réel (effectif clairsemé, fantôme) :
		# le clean sheet est simplement perdu, comme les buts d'un fantôme.
		clean_gk = None
		if cleans_attr and m.get("score_contre") == 0:
			_gk_post = gk_post_fn or (lambda _gp: _gp.post.abrv)
			_gks = [p for p in players_for_team if _gk_post(p) == "G"]
			if _lineup is not None:
				_gks = [p for p in _gks if p.name in _lineup and _lineup[p.name].get("titulaire")]
				clean_gk = _gks[0] if _gks else None
			else:
				_gk_w = [_weight(p, {"G": 1.0}) for p in _gks]
				if _gks and sum(_gk_w) > 0:
					clean_gk = choices(_gks, weights=_gk_w, k=1)[0]
			if clean_gk is not None:
				setattr(clean_gk, cleans_attr, getattr(clean_gk, cleans_attr, 0) + 1)
		team_matches.append({
			"match_id": m.get("match_id"),
			"clean_sheet": clean_gk.name if clean_gk is not None else None,   # v12.8.0 : gardien crédité (None = pas de clean sheet)
			"adversaire": m["adversaire"], "score_pour": m["score_pour"], "score_contre": m["score_contre"],
			"competition": m["competition"], "terrain": m["terrain"], "resultat": m["resultat"],
			"tour": m.get("tour"),
			"tau": m.get("tau"),   # v13.5.17 : temps de saison du match (blessés du soir)
			"date": m.get("date"), "rg": m.get("rg"),   # v13.5.17 : date exacte du match (calendrier-modèle) et ronde globale de championnat
			# v13.5.7 : prolongation ({"score90": [pour, contre], "et": [pour, contre]} ou None) et buts de la prolongation (buteur / passeur)
			"prolongation": m.get("prolongation"),
			"et_goals": et_goals,
			"sp": _sp,   # v13.6.1 : penalty / coups francs directs du match (cf. set_pieces.roll_match ; None = non tiré : anciens matchs, sans composition)
			# v11.3.3 : composition du match {nom: {"titulaire", "entree", "sortie"}} (None si absente)
			"lineup": _lineup,
			"scorers": sorted(
				({"name": n, "buts": s["buts"]} for n, s in contrib.items() if s["buts"] > 0),
				key=lambda x: -x["buts"]),
			"passers": sorted(
				({"name": n, "passes": s["passes"]} for n, s in contrib.items() if s["passes"] > 0),
				key=lambda x: -x["passes"]),
		})
		for name, stat in contrib.items():
			match_log_by_player[name].append({
				"adversaire": m["adversaire"], "score_pour": m["score_pour"], "score_contre": m["score_contre"],
				"competition": m["competition"], "terrain": m["terrain"], "resultat": m["resultat"],
				"buts": stat["buts"], "passes": stat["passes"],
				"match_id": m.get("match_id"), "team": team_name,
			})

	for p in players_for_team:
		setattr(p, sbut_attr, getattr(p, sbut_attr, 0) + getattr(p, but_attr))
		setattr(p, sdpas_attr, getattr(p, sdpas_attr, 0) + getattr(p, dpas_attr))
		# v12.8.0 : cumul carrière des clean sheets réels de la saison
		if cleans_attr:
			setattr(p, f"s{cleans_attr}", getattr(p, f"s{cleans_attr}", 0) + getattr(p, cleans_attr, 0))

	return match_log_by_player, team_matches


# NOTE : les anciens seuils _BO_EXCEPTIONAL_NOTE / _BO_MIN_NOTE_WITH_PRESTIGE
# et _pick_bo_winner_index ont été retirés : ce garde-fou (fallback sur la
# note brute si personne ne coche les cases) est remplacé par le score
# composite _bo_score, qui intègre nativement classement domestique,
# parcours européen réel et sélection nationale (voir plus bas).


# --- Score composite Ballon d'Or v2 (refonte, demande utilisateur 2026) --
# Quatre blocs additifs, chacun basé sur des faits vérifiables de la saison,
# SANS plafond global (une saison historique sur tous les tableaux doit
# pouvoir dépasser toute valeur de référence, plutôt que d'être écrasée par
# un plafond arbitraire comme dans l'ancienne version).
_BO_NOTE_WEIGHT = 0.5     # poids de la `note` de saison (sur 100 -> 50 pts max)
_BO_GOAL_BONUS = 0.6      # points par but marqué cette saison (club, toutes compétitions)
_BO_ASSIST_BONUS = 0.3    # points par passe décisive cette saison

# Bloc "poste offensif" (9.12) : plus un poste est reculé sur le terrain,
# moins il rapporte de points bonus. Reflète le fait que le Ballon d'Or
# récompense en pratique les joueurs offensifs (les buts et passes ne
# suffisent pas : un milieu ou un défenseur au sommet de son art reste
# désavantagé). Un poste absent de la table rapporte 0. Mettre toutes les
# valeurs à 0 désactive le bloc. Ne concerne QUE le Ballon d'Or (_bo_score),
# pas les prix annexes (_AWARD_PROFILES).
_BO_POST_BONUS = {
	"BU": 12,
	"AG": 10, "AD": 10,
	"MO": 8,
	"M": 5,
	"MD": 2,
	"DG": 2, "DD": 2,
	"DC": 1,
	"G": 0,
}

# Bloc "réussite collective club" : chaque ligne est indépendante et
# s'additionne aux autres (un club qui réussit le triplé cumule Ligue des
# Champions + championnat + coupe nationale, il n'est pas plafonné au seul
# meilleur trophée).
_BO_UCL_WINNER = 30
_BO_UCL_FINALIST = 20
_BO_UCL_SEMIFINALIST = 10       # demi-finaliste Ligue des Champions
_BO_UEL_WINNER = 10             # vainqueur Europa League
_BO_LEAGUE_CHAMPION = 10        # vainqueur d'un des 5 grands championnats
_BO_LEAGUE_RUNNERUP = 5         # 2e d'un des 5 grands championnats
_BO_DOMESTIC_CUP_WINNER = 5     # vainqueur de la coupe nationale (5 grands championnats)
_BO_MAJOR_LEAGUES = ("club_pl", "club_liga", "club_sa", "club_l1", "club_bl")
_BO_MAJOR_CUPS = ("pl_cup", "liga_cup", "sa_cup", "l1_cup", "bl_cup")

# Bloc "sélection nationale" : barème par compétition internationale et par
# statut atteint CETTE saison. Une compétition absente de ce dict (Coupe
# d'Océanie, Nations League...) ne rapporte volontairement rien au Ballon
# d'Or. Une compétition qui n'a tout simplement pas lieu cette saison (cycle
# de 4 ans, cf. nations.py::national) contribue 0 pour tout le monde.
_BO_INTL_TIERS = {
	"Coupe du Monde": {"champion": 30, "finaliste": 20, "demi": 10},
	"Euro": {"champion": 20, "finaliste": 10},
	"Copa América": {"champion": 20, "finaliste": 10},
	"Coupe d'Afrique des Nations": {"champion": 10},
	"Coupe d'Asie des Nations": {"champion": 10},
}
_BO_NO_SELECTION_MALUS = 10   # aucun match joué en sélection nationale cette saison

# Bloc "classement domestique" : malus progressif et SANS plafond au-delà de
# la 4e place (5e = -5, 6e = -10, 7e = -15, ...).
_BO_RANK_MALUS_START = 4
_BO_RANK_MALUS_PER_PLACE = 5

# Seuil minimum de note de saison pour être éligible au Ballon d'Or : quels
# que soient ses points de club/sélection, un joueur sous cette note brute
# n'est plus décompté (une saison collective/statistique exceptionnelle ne
# doit pas suffire à elle seule sans une vraie performance individuelle).
_BO_MIN_NOTE = 88

# Malus de diversité : simule le fait que les votes réels du Ballon d'Or se
# concentrent rarement sur plusieurs joueurs d'un même club — un joueur
# prend -3 pour chaque coéquipier déjà classé devant lui (cumulatif).
_BO_DIVERSITY_MALUS = 5

def _club_final_rank(club_name, all_clubs_list):
	"""Place finale en championnat du club `club_name`, ou None si le club
	n'est pas retrouvé (championnats mineurs non modélisés en détail, etc.)."""
	for c in all_clubs_list:
		if c.nom == club_name:
			return getattr(c, "place", None)
	return None

# --- Score composite PAR SCOPE (v1 : championnat, 9.9) -------------------
# Même principe additif que _bo_score, mais restreint au SEUL scope
# concerné au lieu de tout mélanger : bloc individuel = note + buts/passes
# DE CE scope uniquement (fournis déjà filtrés par l'appelant), bloc
# collectif = classement/titre/coupe DE CE scope uniquement (pas mélangé
# avec l'Europe ou la sélection comme dans le Ballon d'Or). Contrairement à
# _BO_MAJOR_LEAGUES (5 grands championnats seulement), fonctionne pour
# N'IMPORTE QUEL championnat du registre (`key` = clé LEAGUE_REGISTRY, ex.
# "pl", "kaz"...) : un vainqueur de championnat mineur peut être désigné
# meilleur joueur DE CE championnat au même titre qu'un vainqueur de
# Premier League. D'autres scopes (coupes d'Europe, sélections) suivront le
# même principe (bloc collectif propre à la compétition), cf.
# player_history.py.
_CHAMP_NOTE_WEIGHT = 0.5
_CHAMP_GOAL_BONUS = 0.6
_CHAMP_ASSIST_BONUS = 0.3
_CHAMP_TITLE_BONUS = 10        # vainqueur du championnat (ce pays)
_CHAMP_RUNNERUP_BONUS = 5      # 2e du championnat (ce pays)
_CHAMP_CUP_BONUS = 5           # vainqueur de la coupe nationale (ce pays)
_CHAMP_RANK_MALUS_START = 4
_CHAMP_RANK_MALUS_PER_PLACE = 5

def champ_score(p, buts, passes, result, key, all_clubs_list):
	"""Score composite du meilleur joueur / de l'équipe type DU CHAMPIONNAT
	(scope="champ"). `buts`/`passes` sont déjà filtrés par l'appelant aux
	seuls matchs étiquetés "Championnat" (cf.
	player_history.award_mvp_and_team_champ) ; `key` est la clé
	LEAGUE_REGISTRY du championnat de p.club (ex. "pl"), qui donne accès à
	result.club_{key} (classement) et result.{key}_cup (coupe nationale)."""
	score = p.note * _CHAMP_NOTE_WEIGHT
	score += buts * _CHAMP_GOAL_BONUS
	score += passes * _CHAMP_ASSIST_BONUS
	league = getattr(result, f"club_{key}", None)
	if league:
		if p.club == league[0].nom:
			score += _CHAMP_TITLE_BONUS
		elif len(league) > 1 and p.club == league[1].nom:
			score += _CHAMP_RUNNERUP_BONUS
	cup_winner = getattr(result, f"{key}_cup", None)
	if cup_winner is not None and p.club == cup_winner.nom:
		score += _CHAMP_CUP_BONUS
	place = _club_final_rank(p.club, all_clubs_list)
	if place is not None and place > _CHAMP_RANK_MALUS_START:
		score -= (place - _CHAMP_RANK_MALUS_START) * _CHAMP_RANK_MALUS_PER_PLACE
	return score

# --- Score composite PAR SCOPE (v2 : coupes d'Europe / sélections, 9.10) --
# Même principe additif que champ_score (note + buts/passes DE CE scope
# uniquement, déjà filtrés par l'appelant), mais SANS bloc collectif propre
# (pas de classement continu ni de coupe nationale dans un tournoi à
# élimination directe) : le bonus collectif (vainqueur / finaliste / demi-
# finaliste DE CETTE compétition) est résolu par l'appelant (comparaison de
# club pour les coupes d'Europe, cf. player_history.award_mvp_and_team_europe ;
# comparaison de nom de joueur retenu en sélection pour la finale, cf.
# award_mvp_and_team_selection) et simplement passé ici en paramètre.
_SCOPE_NOTE_WEIGHT = 0.5
_SCOPE_GOAL_BONUS = 0.6
_SCOPE_ASSIST_BONUS = 0.3
_SCOPE_WINNER_BONUS = 10
_SCOPE_FINALIST_BONUS = 5
_SCOPE_SEMIFINALIST_BONUS = 2

def scope_score(p, buts, passes, collective_bonus=0):
	"""Score composite du meilleur joueur / de l'équipe type d'une coupe
	d'Europe ou d'une compétition de sélection (scope="ucl"/"wc"/...).
	`buts`/`passes` déjà filtrés par l'appelant aux seuls matchs de CETTE
	compétition ; `collective_bonus` déjà résolu par l'appelant (cf.
	_SCOPE_WINNER_BONUS/_SCOPE_FINALIST_BONUS/_SCOPE_SEMIFINALIST_BONUS)."""
	return p.note * _SCOPE_NOTE_WEIGHT + buts * _SCOPE_GOAL_BONUS + passes * _SCOPE_ASSIST_BONUS + collective_bonus

def team_of_scope(candidates, score_attr):
	"""Onze type générique, poste par poste, à partir d'un score composite
	DÉJÀ CALCULÉ sur chaque candidat (`score_attr`, ex. "_champ_score") —
	remplace totc_post/toty_post (indices positionnels fragiles, triés sur
	la seule note brute) par une seule fonction réutilisable pour toutes
	les compétitions (championnat, coupes d'Europe, sélections...). Le
	meilleur joueur de la compétition (MVP) = max(candidates, key=score) ;
	comme il est nécessairement aussi le meilleur candidat à SON poste, il
	sort naturellement de cette même liste, cohérent avec l'équipe type.
	Retourne une liste de (slot, Player) ; un poste sans candidat éligible
	restant est silencieusement absent (pas de joueur fabriqué de toutes
	pièces, contrairement à l'ancien filet de sécurité de totc_post)."""
	slots = [
		("BU", post_list[0]), ("AG", post_list[2]), ("AD", post_list[1]),
		("MD", post_list[5]), ("M", post_list[4]), ("MO", post_list[3]),
		("DG", post_list[8]), ("DD", post_list[7]),
		("DC1", post_list[6]), ("DC2", post_list[6]), ("G", post_list[9]),
	]
	excluded = set()
	eleven = []
	for slot, post in slots:
		pool = [p for p in candidates if p.post.abrv == post.abrv and p.name not in excluded]
		if not pool:
			continue
		best = max(pool, key=lambda p: getattr(p, score_attr))
		eleven.append((slot, best))
		excluded.add(best.name)
	return eleven

def _bo_club_score(club_name, result):
	"""Bloc 2 : réussite collective club cette saison. Utilise les champs
	nommés d'EuropeResult (result.ucl_winner, result.club_pl, ...) plutôt que
	des index positionnels, pour rester lisible et fiable."""
	score = 0
	ucl = getattr(result, "ucl_winner", None)
	if ucl:
		if club_name == ucl[0].nom:
			score += _BO_UCL_WINNER
		elif club_name == ucl[1].nom:
			score += _BO_UCL_FINALIST
		elif club_name in (ucl[2].nom, ucl[3].nom):
			score += _BO_UCL_SEMIFINALIST
	uel = getattr(result, "uel_winner", None)
	if uel and club_name == uel[0].nom:
		score += _BO_UEL_WINNER
	for league_attr in _BO_MAJOR_LEAGUES:
		league = getattr(result, league_attr, None)
		if not league:
			continue
		if club_name == league[0].nom:
			score += _BO_LEAGUE_CHAMPION
			break
		elif club_name == league[1].nom:
			score += _BO_LEAGUE_RUNNERUP
			break
	for cup_attr in _BO_MAJOR_CUPS:
		cup_winner = getattr(result, cup_attr, None)
		if cup_winner is not None and club_name == cup_winner.nom:
			score += _BO_DOMESTIC_CUP_WINNER
			break
	return score

def _bo_international_score(player_name, international_comps, tiers_table=None):
	"""Bloc 3 : additionne, pour chaque compétition internationale disputée
	CETTE saison, le meilleur statut atteint par le joueur avec sa
	sélection (champion > finaliste > demi-finaliste, un seul par
	compétition puisque ces listes sont disjointes). `tiers_table` : barème
	alternatif (ex : Ballon d'Or Africain), _BO_INTL_TIERS par défaut."""
	tiers_table = _BO_INTL_TIERS if tiers_table is None else tiers_table
	score = 0
	for comp in international_comps or []:
		tiers = tiers_table.get(comp.get("label"))
		if not tiers:
			continue
		if "champion" in tiers and player_name in comp.get("champion_names", ()):
			score += tiers["champion"]
		elif "finaliste" in tiers and player_name in comp.get("finaliste_names", ()):
			score += tiers["finaliste"]
		elif "demi" in tiers and player_name in comp.get("demi_names", ()):
			score += tiers["demi"]
	return score

def _bo_score(p, all_clubs_list, result, international_comps, selected_for_nation):
	"""Score composite du Ballon d'Or v2 : performance individuelle (note +
	stats), bonus de poste offensif (_BO_POST_BONUS), réussite collective en
	club, résultats en sélection nationale cette saison, et classement
	domestique. Pas de plafond global."""
	score = p.note * _BO_NOTE_WEIGHT
	score += p.but * _BO_GOAL_BONUS
	score += p.dpas * _BO_ASSIST_BONUS
	score += _BO_POST_BONUS.get(p.post.abrv, 0)
	score += _bo_club_score(p.club, result)
	score += _bo_international_score(p.name, international_comps)
	if not selected_for_nation:
		score -= _BO_NO_SELECTION_MALUS

	place = _club_final_rank(p.club, all_clubs_list)
	if place is not None and place > _BO_RANK_MALUS_START:
		score -= (place - _BO_RANK_MALUS_START) * _BO_RANK_MALUS_PER_PLACE
	return score

def _bo_candidate_pool(plist, result, international_comps, date):
	"""Élargit l'ancien filtre par seul `top_clubs` : est candidat tout
	joueur dont le club rapporte des points de réussite collective cette
	saison (bloc 2), OU qui figure dans le carré final d'une compétition
	internationale marquante cette saison (bloc 3) — sinon un vainqueur de
	Coupe du Monde évoluant hors des 5 grands championnats serait écarté
	avant même d'être noté. Sécurité Regen (_regen_safe) appliquée en sortie."""
	club_eligible = set(_award_eligible_clubs(result))
	for league_attr in _BO_MAJOR_LEAGUES:
		league = getattr(result, league_attr, None)
		if league:
			club_eligible.add(league[0].nom)
			club_eligible.add(league[1].nom)
	for cup_attr in _BO_MAJOR_CUPS:
		cup_winner = getattr(result, cup_attr, None)
		if cup_winner is not None:
			club_eligible.add(cup_winner.nom)
	uel = getattr(result, "uel_winner", None)
	if uel:
		club_eligible.add(uel[0].nom)

	intl_eligible = set()
	for comp in international_comps or []:
		if comp.get("label") in _BO_INTL_TIERS:
			intl_eligible.update(comp.get("champion_names", ()))
			intl_eligible.update(comp.get("finaliste_names", ()))
			intl_eligible.update(comp.get("demi_names", ()))

	return [p for p in plist if (p.club in club_eligible or p.name in intl_eligible) and _regen_safe(p, date)]

def _apply_diversity_malus(selected_player, score_attr, malus, forced_first=None):
	"""Reconstruit le classement en appliquant le malus de diversité : chaque
	joueur perd `malus` points par coéquipier de club déjà classé devant lui,
	et ce malus s'additionne (2e joueur du même club : -malus, 3e : -2x malus,
	etc.). Comme le malus d'un joueur dépend de l'ordre final (pas seulement
	du score brut), le classement est reconstruit pas à pas, glouton, plutôt
	que via un tri direct : à chaque étape on choisit le meilleur des joueurs
	restants en tenant compte du malus déjà encouru avec les clubs déjà
	classés. `score_attr` : attribut du score (modifié en place pour inclure
	le malus). `forced_first` : joueur placé d'office 1er (vainqueur du
	Ballon d'Or éligible à un prix annexe) ; il compte dans le malus des
	coéquipiers, son score n'est pas modifié."""
	remaining = [p for p in selected_player if forced_first is None or p.name != forced_first.name]
	ranked = []
	club_count = {}
	if forced_first is not None:
		ranked.append(forced_first)
		club_count[forced_first.club] = 1
	while remaining:
		best = max(remaining, key=lambda p: getattr(p, score_attr) - malus * club_count.get(p.club, 0))
		setattr(best, score_attr, getattr(best, score_attr) - malus * club_count.get(best.club, 0))
		ranked.append(best)
		remaining.remove(best)
		club_count[best.club] = club_count.get(best.club, 0) + 1
	return ranked

def _bo_apply_diversity_malus(selected_player):
	"""Malus de diversité du Ballon d'Or (_BO_DIVERSITY_MALUS par coéquipier
	déjà classé devant) : cf. _apply_diversity_malus."""
	return _apply_diversity_malus(selected_player, "_bo_score", _BO_DIVERSITY_MALUS)

def balon_dor(plist, result, date, all_clubs_list, nation_match_log_by_player=None, international_comps=None):
	selected_player = _bo_candidate_pool(plist, result, international_comps, date)
	nation_log = nation_match_log_by_player or {}
	for p in selected_player:
		p._bo_score = _bo_score(
			p, all_clubs_list, result, international_comps,
			selected_for_nation=p.name in nation_log,
		)
	# Seuil minimum de note (_BO_MIN_NOTE) : filtre les candidats sous la
	# barre, quels que soient leurs points de club/sélection/stats. Filet de
	# sécurité : si personne n'atteint ce seuil cette saison (cas rare), on
	# ne filtre pas — il faut toujours pouvoir désigner un vainqueur.
	eligible = [p for p in selected_player if p.note >= _BO_MIN_NOTE]
	if eligible:
		selected_player = eligible
	# Tri par score composite décroissant, PUIS malus de diversité club par
	# club (cf. _bo_apply_diversity_malus) : le classement final tient
	# compte des deux, ce qui remplace le simple tri par score.
	selected_player.sort(key=lambda p: -p._bo_score)
	selected_player = _bo_apply_diversity_malus(selected_player)
	# La shortlist affiche jusqu'à 30 noms, mais peut en compter moins si le
	# seuil de note en laisse moins de 30 éligibles cette saison.
	shortlist_count = min(29, len(selected_player) - 1)
	# extra= : affiche les points du score composite (et non la note brute)
	# dans la shortlist du rapport, cf. report_generator.py::_award_ranking_rows.
	_, shortlist = _award_ranking(
		"Balon d'Or", date, selected_player, 0, shortlist_count,
		extra=lambda p: {"bo_points": round(p._bo_score, 1)},
	)
	for t in range(len(plist)):
		if plist[t].name == selected_player[0].name:
			plist[t].bo += 1
			plist[t].toty += 1
			plist[t].tr += 8
			if plist[t].post.zn == "Gardien":
				plist[t].yas += 1
				plist[t].tr += 3
			if plist[t].nat.cont == "Afrique":
				plist[t].bocaf += 1
				plist[t].tr += 2
			if plist[t].age <=21:
				plist[t].gobo += 1
				plist[t].tr += 2
			return plist[t], plist, shortlist

# =====================================================================
# Refonte des prix annexes (9.12) : Golden Boy, Trophée Yashin, Ballon
# d'Or Africain, UEFA Man of the Year et Team of the Year.
#
# Même philosophie que le Ballon d'Or v2 (_bo_score) : un score composite
# ADDITIF (note + buts/passes + réussite collective du club + résultats en
# sélection + malus de classement domestique), un seuil minimum de note,
# et un malus de diversité de club. Chaque prix a son PROFIL de poids
# (_AWARD_PROFILES ci-dessous) : c'est le seul endroit à modifier pour
# rééquilibrer un prix, la mécanique est commune (_award_score,
# _composite_award).
#
# Règle historique conservée : le vainqueur du Ballon d'Or qui remplit les
# critères d'un prix (gardien -> Yashin, africain -> Ballon d'Or Africain,
# <= 21 ans -> Golden Boy) le remporte aussi. Il est déjà crédité dans
# balon_dor() ; ici il est simplement placé 1er du classement (ses points
# sont calculés avec le barème du prix concerné, pour l'affichage).
# =====================================================================
_AWARD_SCORE_ATTR = "_award_score"

# Ballon d'Or Africain : la CAN pèse lourd (finaliste / demi-finaliste
# comptent aussi, contrairement au Ballon d'Or mondial où seul le titre
# rapporte) ; la Coupe du Monde garde le barème du Ballon d'Or.
_BOCAF_INTL_TIERS = {
	"Coupe d'Afrique des Nations": {"champion": 30, "finaliste": 15, "demi": 8},
	"Coupe du Monde": _BO_INTL_TIERS["Coupe du Monde"],
}

# UEFA Man of the Year : parcours du club dans les 3 coupes d'Europe
# (vainqueur, finaliste, demi-finaliste) + petit bonus de champion national.
_UEFA_CUP_TIERS = (
	("ucl_winner", (30, 20, 10)),
	("uel_winner", (12, 8, 4)),
	("uecl_winner", (6, 4, 2)),
)
_UEFA_DOMESTIC_CHAMPION_BONUS = 5
# Étiquettes `competition` des matchs de coupe d'Europe (cf.
# player_history.EUROPE_COMPS) : seuls buts/passes de ces matchs comptent.
_UEFA_CLUB_COMPS = {
	"Ligue des Champions", "Ligue des Champions - Finale",
	"Ligue Europa", "Ligue Europa - Finale",
	"Ligue Europa Conférence", "Ligue Europa Conférence - Finale",
}

# Profils : note_w/goal_w/assist_w = poids individuels ; clean_w = points par
# clean sheet (gardiens uniquement) ; club_fn = barème collectif ("bo" =
# _bo_club_score, "uefa" = _uefa_club_score) x club_scale ; intl_scale x
# intl_tiers (None = _BO_INTL_TIERS) = sélection nationale ; no_sel_malus =
# malus si aucun match en sélection ; rank_start/rank_malus = malus de
# classement domestique (rank_malus 0 = désactivé) ; min_note = seuil de
# note (comblé par les meilleures notes restantes s'il y a trop peu
# d'éligibles) ; diversity = malus par coéquipier déjà classé devant ;
# def_w (Yashin uniquement) = points par but/match encaissé EN MOINS que la
# moyenne de tous les clubs (cf. _club_defense_bonus).
_AWARD_PROFILES = {
	"golden_boy": dict(
		note_w=0.5, goal_w=0.6, assist_w=0.3, clean_w=0,
		club_fn="bo", club_scale=0.6, intl_scale=0.6, intl_tiers=None,
		no_sel_malus=5, rank_start=4, rank_malus=3, min_note=65, diversity=3,
	),
	"yashin": dict(
		note_w=0.5, goal_w=0, assist_w=0, clean_w=0.6, def_w=10,
		club_fn="bo", club_scale=0.8, intl_scale=0.8, intl_tiers=None,
		no_sel_malus=5, rank_start=4, rank_malus=4, min_note=70, diversity=3,
	),
	"bocaf": dict(
		note_w=0.5, goal_w=0.6, assist_w=0.3, clean_w=0.3,
		club_fn="bo", club_scale=0.6, intl_scale=1.0, intl_tiers=_BOCAF_INTL_TIERS,
		no_sel_malus=10, rank_start=4, rank_malus=3, min_note=75, diversity=3,
	),
	"uefam": dict(
		note_w=0.5, goal_w=0.8, assist_w=0.4, clean_w=0.15,
		club_fn="uefa", club_scale=1.0, intl_scale=0, intl_tiers=None,
		no_sel_malus=0, rank_start=4, rank_malus=0, min_note=75, diversity=3,
	),
	"toty": dict(
		note_w=0.5, goal_w=0.6, assist_w=0.3, clean_w=0,
		club_fn="bo", club_scale=0.4, intl_scale=0.4, intl_tiers=None,
		no_sel_malus=0, rank_start=4, rank_malus=2, min_note=75, diversity=4,
	),
}

def _uefa_club_score(club_name, result):
	"""Barème collectif de l'UEFA Man of the Year : parcours du club dans
	chacune des 3 coupes d'Europe (_UEFA_CUP_TIERS) + bonus si champion
	d'un des 5 grands championnats. Les coupes nationales et la position
	en championnat ne comptent pas (prix centré sur les compétitions UEFA)."""
	score = 0
	for attr, (win, final, semi) in _UEFA_CUP_TIERS:
		w = getattr(result, attr, None)
		if not w:
			continue
		w = list(w)
		if club_name == w[0].nom:
			score += win
		elif club_name == w[1].nom:
			score += final
		elif club_name in (w[2].nom, w[3].nom):
			score += semi
	for league_attr in _BO_MAJOR_LEAGUES:
		league = getattr(result, league_attr, None)
		if league and club_name == league[0].nom:
			score += _UEFA_DOMESTIC_CHAMPION_BONUS
			break
	return score

def _uefa_stats(name, match_log_by_player):
	"""(buts, passes décisives) d'un joueur dans les seules coupes d'Europe
	cette saison, d'après le journal de matchs de player_saison()."""
	buts = passes = 0
	for m in (match_log_by_player or {}).get(name, ()):
		if m.get("competition") in _UEFA_CLUB_COMPS:
			buts += m.get("buts", 0) or 0
			passes += m.get("passes", 0) or 0
	return buts, passes

def _award_score(p, prof, all_clubs_list, result, international_comps, selected_for_nation, goals=None, assists=None, extra=0):
	"""Score composite générique d'un prix annexe, selon son profil
	(_AWARD_PROFILES). `goals`/`assists` : par défaut les stats de club de
	la saison (p.but / p.dpas) ; l'UEFA Man of the Year passe ses stats de
	coupe d'Europe. `extra` : points additionnels déjà calculés par
	l'appelant (bonus défensif du Yashin). Pas de plafond global, comme le
	Ballon d'Or."""
	goals = p.but if goals is None else goals
	assists = p.dpas if assists is None else assists
	score = p.note * prof["note_w"] + goals * prof["goal_w"] + assists * prof["assist_w"] + extra
	if prof["clean_w"] and p.post.abrv == "G":
		score += getattr(p, "cleans", 0) * prof["clean_w"]
	club_fn = _uefa_club_score if prof["club_fn"] == "uefa" else _bo_club_score
	score += prof["club_scale"] * club_fn(p.club, result)
	if prof["intl_scale"]:
		score += prof["intl_scale"] * _bo_international_score(p.name, international_comps, prof["intl_tiers"])
	if prof["no_sel_malus"] and not selected_for_nation:
		score -= prof["no_sel_malus"]
	if prof["rank_malus"]:
		place = _club_final_rank(p.club, all_clubs_list)
		if place is not None and place > prof["rank_start"]:
			score -= (place - prof["rank_start"]) * prof["rank_malus"]
	return score

def _apply_min_note(pool, min_note, needed):
	"""Garde les candidats dont la note atteint `min_note`. S'il y en a
	moins que `needed` (vainqueur + shortlist), on complète avec les
	meilleures notes restantes plutôt que de laisser un classement vide."""
	eligible = [p for p in pool if p.note >= min_note]
	if len(eligible) < needed:
		rest = sorted((p for p in pool if p.note < min_note), key=lambda p: -p.note)
		eligible += rest[:needed - len(eligible)]
	return eligible

def _pool_with_fallback(primary, plist, pred, date):
	"""`primary` si non vide ; sinon élargit à tous les joueurs de `plist`
	qui vérifient `pred` (puis, en dernier recours, à tout le monde)."""
	if primary:
		return primary
	wide = [p for p in plist if pred(p) and _regen_safe(p, date)]
	return wide or [p for p in plist if pred(p)] or list(plist)

def _composite_award(label, prof_key, pool, score_fn, count, date, forced=None):
	"""Mécanique commune : score de chaque candidat, seuil de note, tri,
	malus de diversité, puis affichage/shortlist. `forced` (vainqueur du
	Ballon d'Or éligible) est placé 1er sans être re-crédité. Retourne
	(vainqueur, shortlist, forced_utilisé) ; chaque entrée de la shortlist
	porte "points" (score du barème de ce prix)."""
	prof = _AWARD_PROFILES[prof_key]
	attr = _AWARD_SCORE_ATTR
	if forced is not None:
		pool = [p for p in pool if p.name != forced.name]
		setattr(forced, attr, score_fn(forced))
	for p in pool:
		setattr(p, attr, score_fn(p))
	needed = count + (0 if forced is not None else 1)
	pool = _apply_min_note(pool, prof["min_note"], needed)
	pool.sort(key=lambda p: -getattr(p, attr))
	ranked = _apply_diversity_malus(pool, attr, prof["diversity"], forced)
	count = max(0, min(count, len(ranked) - 1))
	winner, shortlist = _award_ranking(
		label, date, ranked, 0, count,
		extra=lambda p: {"points": round(getattr(p, attr), 1)},
	)
	return winner, shortlist, forced is not None

def golden_boy(plist, result, date, bo, all_clubs_list, nation_match_log_by_player=None, international_comps=None):
	"""Golden Boy v2 : meilleur joueur de 21 ans ou moins, au score
	composite (profil "golden_boy"). Candidats = même vivier que le Ballon
	d'Or (_bo_candidate_pool), restreint aux <= 21 ans."""
	prof = _AWARD_PROFILES["golden_boy"]
	nation_log = nation_match_log_by_player or {}
	is_young = lambda p: p.age <= 21
	pool = _pool_with_fallback(
		[p for p in _bo_candidate_pool(plist, result, international_comps, date) if is_young(p)],
		plist, is_young, date)
	forced = bo if is_young(bo) else None
	winner, shortlist, forced_used = _composite_award(
		"Golden Boy", "golden_boy", pool,
		lambda p: _award_score(p, prof, all_clubs_list, result, international_comps, p.name in nation_log),
		9, date, forced)
	if not forced_used:
		winner.gobo += 1
		winner.tr += 2
	return winner, plist, shortlist

_DEFENSE_MIN_MATCHES = 10   # en dessous, pas assez de matchs pour juger la défense

def _club_defense_table(club_match_events):
	"""{club: buts encaissés par match} d'après les VRAIS scores de la
	saison (club_match_events : {club: [{"score_contre": ...}, ...]}, cf.
	player_saison). Les clubs avec moins de _DEFENSE_MIN_MATCHES matchs sont
	ignorés. Toutes compétitions confondues, ramené au match pour que les
	clubs engagés en coupes d'Europe ne soient pas pénalisés."""
	table = {}
	for club, matches in (club_match_events or {}).items():
		if matches and len(matches) >= _DEFENSE_MIN_MATCHES:
			table[club] = sum(m.get("score_contre", 0) or 0 for m in matches) / len(matches)
	return table

def yashin(plist, result, date, bo, all_clubs_list, nation_match_log_by_player=None, international_comps=None, club_match_events=None):
	"""Trophée Yashin v2 : meilleur gardien, au score composite (profil
	"yashin" : note + clean sheets + réussite du club + sélection + bonus
	défensif). Bonus défensif = def_w x (moyenne de buts encaissés par match
	de TOUS les clubs - buts encaissés par match du club du gardien) : positif
	pour une défense meilleure que la moyenne, négatif sinon, 0 si le club
	n'a pas de matchs suivis. Les clean sheets du gardien sont un tirage par
	niveau de saison, alors que ce bonus vient des vrais scores."""
	prof = _AWARD_PROFILES["yashin"]
	nation_log = nation_match_log_by_player or {}
	defense = _club_defense_table(club_match_events)
	league_avg = sum(defense.values()) / len(defense) if defense else None
	def defense_bonus(p):
		if league_avg is None or p.club not in defense:
			return 0
		return prof["def_w"] * (league_avg - defense[p.club])
	is_gk = lambda p: p.post.abrv == "G"
	pool = _pool_with_fallback(
		[p for p in _bo_candidate_pool(plist, result, international_comps, date) if is_gk(p)],
		plist, is_gk, date)
	forced = bo if is_gk(bo) else None
	winner, shortlist, forced_used = _composite_award(
		"Trophée Yashin", "yashin", pool,
		lambda p: _award_score(p, prof, all_clubs_list, result, international_comps, p.name in nation_log,
							   extra=defense_bonus(p)),
		4, date, forced)
	if not forced_used:
		winner.yas += 1
		winner.toty += 1
		winner.tr += 3
	return winner, plist, shortlist

def bo_afriquain(plist, result, date, bo, all_clubs_list, nation_match_log_by_player=None, international_comps=None):
	"""Ballon d'Or Africain v2 : meilleur joueur de nationalité africaine
	(où qu'il joue), au score composite (profil "bocaf" : la CAN pèse
	lourd, cf. _BOCAF_INTL_TIERS)."""
	prof = _AWARD_PROFILES["bocaf"]
	nation_log = nation_match_log_by_player or {}
	is_african = lambda p: p.nat.cont == "Afrique"
	pool = _pool_with_fallback(
		[p for p in plist if is_african(p) and _regen_safe(p, date)],
		plist, is_african, date)
	forced = bo if is_african(bo) else None
	winner, shortlist, forced_used = _composite_award(
		"Ballon d'Or Africain", "bocaf", pool,
		lambda p: _award_score(p, prof, all_clubs_list, result, international_comps, p.name in nation_log),
		2, date, forced)
	if not forced_used:
		winner.bocaf += 1
		winner.tr += 2
	return winner, plist, shortlist

def _uefa_candidate_pool(plist, result, date, match_log_by_player):
	"""Joueurs des 12 demi-finalistes des 3 coupes d'Europe, plus tout
	joueur ayant marqué / délivré une passe décisive en coupe d'Europe cette
	saison (un buteur d'un club éliminé plus tôt reste candidat)."""
	clubs = set()
	for attr, _tiers in _UEFA_CUP_TIERS:
		w = getattr(result, attr, None)
		if w:
			clubs.update(c.nom for c in list(w)[:4])
	pool = []
	for p in plist:
		if not _regen_safe(p, date):
			continue
		if p.club in clubs or any(_uefa_stats(p.name, match_log_by_player)):
			pool.append(p)
	return pool

def uefa_man(plist, result, date, all_clubs_list, match_log_by_player=None, nation_match_log_by_player=None, international_comps=None):
	"""UEFA Man of the Year v2 : meilleur joueur des compétitions UEFA de
	club, au score composite (profil "uefam" : note + buts/passes EN COUPE
	D'EUROPE + parcours européen du club)."""
	prof = _AWARD_PROFILES["uefam"]
	pool = _pool_with_fallback(
		_uefa_candidate_pool(plist, result, date, match_log_by_player),
		plist, lambda p: True, date)
	def score_fn(p):
		buts, passes = _uefa_stats(p.name, match_log_by_player)
		return _award_score(p, prof, all_clubs_list, result, international_comps, True, goals=buts, assists=passes)
	winner, shortlist, _ = _composite_award("UEFA Man of the Year", "uefam", pool, score_fn, 9, date)
	winner.uefam += 1
	winner.tr += 2
	return winner, plist, shortlist

# v13.7.0 : SOULIER D'OR -- classement au COEFFICIENT DU CHAMPIONNAT, comme le vrai Soulier d'Or européen : seuls comptent les buts marqués en
# CHAMPIONNAT DE 1re DIVISION (ni coupes, ni sélection, ni divisions inférieures), multipliés par le coefficient du championnat selon le rang de son
# association au classement UEFA des championnats (cf. uefa_coef) : 5 meilleurs championnats x2, 6e au 21e x1,5, tous les autres x1.
_GOLDEN_SHOE_COEF_TIERS = ((5, 2.0), (21, 1.5))   # (rang maximum, coefficient) ; au-delà : _GOLDEN_SHOE_COEF_DEFAULT
_GOLDEN_SHOE_COEF_DEFAULT = 1.0


# v13.7.0 : coefficient d'un championnat d'après le rang de son association (None / rang inconnu = coefficient minimal)
def _golden_shoe_coef(rank):
	if rank is None:
		return _GOLDEN_SHOE_COEF_DEFAULT
	for max_rank, coef in _GOLDEN_SHOE_COEF_TIERS:
		if rank <= max_rank:
			return coef
	return _GOLDEN_SHOE_COEF_DEFAULT


# v13.7.0 : {pays: rang} du classement UEFA des championnats AVANT la saison jouée (dernier classement enregistré strictement avant `date`/`date+1`,
# sinon classement de départ) : le coefficient d'une saison ne dépend pas de ce que les championnats ont fait pendant cette même saison.
def _golden_shoe_country_ranks(date):
	try:
		by_season, start = uefa_coef.assoc_rank_history()
	except Exception:
		return {}
	current = f"{date}/{date + 1}"
	earlier = [s for s in by_season if s < current]
	if earlier:
		return by_season[max(earlier)]
	return start or {}


# v13.7.0 : (buts de championnat, passes de championnat, points, pays) d'un joueur : seuls les matchs « Championnat » d'un club de 1re division comptent
# (l'équipe du match est lue dans le journal : un joueur transféré en cours de saison garde le coefficient du championnat où il a marqué chaque but).
def _golden_shoe_stats(name, match_log_by_player, top_flight, country_of, ranks):
	goals = assists = 0
	points = 0.0
	countries = {}
	for entry in (match_log_by_player or {}).get(name, ()):
		if entry.get("competition") != "Championnat":
			continue
		team = entry.get("team")
		if team not in top_flight:
			continue
		g = entry.get("buts", 0) or 0
		assists += entry.get("passes", 0) or 0
		if g <= 0:
			continue
		country = country_of.get(team)
		goals += g
		points += g * _golden_shoe_coef(ranks.get(country))
		countries[country] = countries.get(country, 0) + g
	main_country = max(countries, key=countries.get) if countries else None
	return goals, assists, points, main_country


def soulier_dor(plist, date, match_log_by_player=None, club_league_map=None, club_country_map=None):
	# v13.7.0 : nouvelle version -- points = buts de championnat de 1re division x coefficient du championnat. Départage : passes décisives de championnat,
	#           puis buts de championnat. Sans journal de matchs exploitable (saison de test...) : ancien classement par buts / passes de la saison.
	top_flight = set((club_league_map or {}).keys())
	country_of = club_country_map or {}
	ranks = _golden_shoe_country_ranks(date)
	scored = []
	if match_log_by_player and top_flight:
		for p in plist:
			if p.club == "Retraite":
				continue
			goals, assists, points, country = _golden_shoe_stats(p.name, match_log_by_player, top_flight, country_of, ranks)
			if goals > 0:
				scored.append((p, goals, assists, points, country))
		scored.sort(key=lambda t: (-t[3], -t[2], -t[1], -t[0].note))
	if not scored:
		# v13.7.0 : repli = ancien comportement (buts toutes compétitions confondues, sans coefficient)
		selected_player = []
		for k in range(len(plist)):
			if plist[k].club != "Retraite":
				selected_player.append(plist[k])
		# v13.7.0 : un seul tri (buts puis passes) : l'ancien double table_special écartait d'abord tous les joueurs à 0 passe décisive
		selected_player.sort(key=lambda q: (-q.but, -q.dpas))
		print(f"Vainqueur du Soulier d'Or Mondiale {date} : {selected_player[0].name}, le {selected_player[0].post.nom} {selected_player[0].nat.gent}({selected_player[0].club}) avec {selected_player[0].but} et {selected_player[0].dpas}")
		shortlist = [_ranking_entry(p, i + 1, {"buts": p.but, "passes": p.dpas, "points": float(p.but)}) for i, p in enumerate(selected_player[0:10])]
		return selected_player[0], shortlist
	w = scored[0]
	print(f"Vainqueur du Soulier d'Or Mondiale {date} : {w[0].name}, le {w[0].post.nom} {w[0].nat.gent}({w[0].club}) avec {w[1]} buts de championnat (x{_golden_shoe_coef(ranks.get(w[4])):g}) = {w[3]:g} pts")
	for k, (p, goals, assists, points, country) in enumerate(scored[1:10], start=2):
		print(f"{k} : {p.name}, le {p.post.nom} {p.nat.gent}({p.club}) avec {goals} buts de championnat (x{_golden_shoe_coef(ranks.get(country)):g}) = {points:g} pts")
	shortlist = [_ranking_entry(p, i + 1, {"buts": goals, "passes": assists, "points": round(points, 1),
										   "coef": _golden_shoe_coef(ranks.get(country)), "pays": country})
				 for i, (p, goals, assists, points, country) in enumerate(scored[0:10])]
	return w[0], shortlist

_PUSKAS_GESTES = {
	"Attaque": [
		"d'une reprise de volée acrobatique après un centre venu de la gauche",
		"d'un contrôle orienté suivi d'une frappe surpuissante en pleine lucarne",
		"d'un enchaînement crochet intérieur puis piqué au-dessus du gardien sorti à sa rencontre",
		"d'une talonnade combinée à un une-deux, conclue par une frappe croisée du gauche",
		"d'un slalom entre trois défenseurs terminé par un tir précis du gauche",
		"d'une tête plongeante sur un centre au cordeau, à bout portant",
		"d'un ballon piqué façon Panenka sur une occasion à haute pression",
	],
	"Milieux": [
		"d'une frappe enroulée depuis l'entrée de la surface, imparable pour le gardien",
		"d'un coup franc direct posé dans la lucarne, à plus de 20 mètres",
		"d'un une-deux rapide conclu par une frappe du droit à ras de terre",
		"d'un tir surprise depuis 25 mètres qui a surpris tout le stade",
		"d'un enchaînement contrôle-frappe en une seule touche de balle à l'entrée de la surface",
	],
	"Défense": [
		"d'une tête rageuse sur corner, à la conclusion d'un marquage relâché",
		"d'une remontée de balle solitaire depuis sa propre moitié de terrain, ponctuée d'une frappe limpide",
		"d'une reprise de volée sur un ballon repoussé par la défense adverse",
		"d'un coup franc surprise frappé depuis l'entrée de la surface adverse",
	],
}

# Poids de base par compétition, utilisés pour estimer l'IMPORTANCE d'un vrai
# but marqué cette saison (cf. _puskas_competition_weight) : plus la
# compétition est prestigieuse, plus un but qui y est inscrit pèse dans le
# choix du Prix Puskas. Libellés alignés sur ceux réellement produits par le
# moteur (nations.py / competition.py / saison.py), suffixes " - Finale" /
# " - Qualifications" / "Barrage - " gérés séparément.
_PUSKAS_BASE_WEIGHTS = {
	"Coupe du Monde": 95,
	"Euro": 78,
	"Copa América": 72,
	"Ligue des Champions": 82,
	"Coupe d'Afrique des Nations": 66,
	"Coupe d'Asie des Nations": 60,
	"UEFA Nations League": 40,
	"Ligue Europa Conférence": 45,
	"Ligue Europa": 55,
	"Supercoupe d'Europe (UEFA Super Cup)": 50,
	"Coupe d'Océanie": 35,
	"Championnat": 50,
	"Supercoupe nationale": 35,
	"Coupe de la Ligue": 35,
	"Coupe nationale": 42,
}
_PUSKAS_DEFAULT_WEIGHT = 30


def _puskas_competition_weight(competition):
	"""Pondère l'importance d'une compétition pour le Prix Puskas : plus la
	compétition est prestigieuse (Coupe du Monde > Ligue des Champions >
	championnat > coupe nationale > amical/qualifications...), plus le poids
	est élevé. Les suffixes " - Finale" (bonus), " - Qualifications" et
	"Barrage - " (malus) modulent ensuite ce poids de base."""
	comp = (competition or "").strip()
	multiplier = 1.0
	if comp.startswith("Barrage - "):
		comp = comp[len("Barrage - "):]
		multiplier *= 0.55
	elif comp == "Barrage":
		multiplier *= 0.5
	if comp.endswith(" - Finale"):
		comp = comp[:-len(" - Finale")]
		multiplier *= 1.35
	elif comp.endswith(" - Qualifications"):
		comp = comp[:-len(" - Qualifications")]
		multiplier *= 0.35
	base = _PUSKAS_BASE_WEIGHTS.get(comp, _PUSKAS_DEFAULT_WEIGHT)
	return max(5, base * multiplier)


def _puskas_context_factor(resultat, score_pour, score_contre):
	"""Un but pèse davantage s'il intervient dans un match disputé (victoire
	courte, match nul arraché) que lors d'une démonstration ou d'une défaite
	large : faute de minute exacte de chaque but dans le moteur, c'est le
	meilleur indice disponible de son caractère décisif."""
	diff = abs((score_pour or 0) - (score_contre or 0))
	if resultat == "victoire":
		if diff <= 1:
			return 1.3
		if diff == 2:
			return 1.0
		return 0.75
	if resultat == "nul":
		return 1.15
	if resultat == "defaite":
		return 0.7 if diff <= 1 else 0.45
	return 1.0


def _puskas_goal_importance(entry):
	"""Score d'importance d'un but réellement marqué cette saison, à partir
	de son contexte de match (compétition, enjeu, marge au score, doublé
	éventuel)."""
	weight = _puskas_competition_weight(entry.get("competition"))
	factor = _puskas_context_factor(entry.get("resultat"), entry.get("score_pour"), entry.get("score_contre"))
	# Un doublé/triplé dans un grand match augmente légèrement les chances
	# que l'un de ces buts soit LE geste primé, sans écraser le reste.
	buts_bonus = 1 + min(0.15, 0.05 * (entry.get("buts", 1) - 1))
	return round(weight * factor * buts_bonus, 1)


def _puskas_best_goal(name, match_log_by_player, nation_match_log_by_player):
	"""Renvoie (meilleur_événement, importance, is_nation) pour un joueur : le
	plus important de TOUS ses matchs avec but marqué cette saison, en club
	comme en sélection nationale. (None, -1, False) si le joueur n'a inscrit
	aucun but suivi cette saison."""
	best_entry, best_importance, best_is_nation = None, -1, False
	for log, is_nation in ((match_log_by_player, False), (nation_match_log_by_player, True)):
		for entry in (log or {}).get(name, ()):
			if entry.get("buts", 0) <= 0:
				continue
			importance = _puskas_goal_importance(entry)
			if importance > best_importance:
				best_entry, best_importance, best_is_nation = entry, importance, is_nation
	return best_entry, best_importance, best_is_nation


def _match_scorers_for(match_events_by_team, team_name, match_id):
	"""Retrouve la liste des buteurs (`scorers`, cf. _distribute_matches) du
	match `match_id` dans club_match_events/nation_match_events de
	`team_name` — exactement la donnée utilisée par report_generator pour
	afficher la fiche club/nation, afin d'en tirer la même minute."""
	if not team_name or match_id is None:
		return None
	for m in (match_events_by_team or {}).get(team_name, ()):
		if m.get("match_id") == match_id:
			return m.get("scorers") or []
	return None


# v13.5.14 : NOUVELLE VERSION -- renvoie la VRAIE minute du but, celle de la fiche de match (match_sheet.goal_minutes : compositions, passeurs,
# prolongation, tirage pondéré), au lieu de la minute « fantôme » uniforme de l'ancienne version. `events_by_team` = club_match_events ou
# nation_match_events (les deux vues du match y figurent, comme pour la fiche). Renvoie None si le match / le buteur est introuvable
# (repli sur _puskas_minute).
def _match_real_minute(events_by_team, match_id, team_name, player_name):
	"""Minute (int) d'un but de `player_name` au match `match_id`, identique à celle affichée sur la fiche du match."""
	if not events_by_team or match_id is None or not team_name:
		return None
	try:
		index = match_sheet.build_index({"club": events_by_team})
		mins = (match_sheet.goal_minutes_of(index, match_id, team_name) or {}).get(player_name)
	except Exception:
		return None
	return choice(mins) if mins else None


def _puskas_minute():
	"""Tire une minute réaliste sur l'ensemble du match, temps additionnel compris
	(1re à 45+X, ou 46e à 90+10)."""
	roll = random()
	if roll < 0.06:
		return f"45+{randint(1, 5)}"
	if roll < 0.14:
		return f"90+{randint(1, 10)}"
	# v13.5.14 : minute pondérée (1re minute rare) comme sur les fiches de match, au lieu de randint(1, 90)
	return str(match_sheet._weighted_minute(_rng, 1, 90))


# v13.7.3 : libellés du geste par type de but -> puskas_text.py (partagé avec report_generator)
import puskas_text


# v13.7.4 : BEAUTÉ d'un but pour le Prix Puskas (remplace la « valeur Puskas » de la 13.6.7) -- note par TYPE DE BUT (clés = match_anim.ANIM_TYPES) : retournée,
# corner direct, enroulé, percée en solo (dribbles), frappe de loin, volée, lob... passent devant les buts « ordinaires » (centre, corner, action collective).
# Sert à choisir le plus beau but d'un joueur dans un match, puis à favoriser les beaux buts dans le vote du Puskas (cf. PUSKAS_STYLE_POWER).
_PUSKAS_BEAUTY = {
	"bicycle": 16.0, "olympico": 15.0, "volley": 10.0, "curler": 9.0, "lob": 9.0, "bomb": 8.0, "long": 7.5, "solo": 7.0, "fk": 6.0,
	"counter": 3.0, "gkcorner": 3.0, "fkshort": 2.0, "triangle": 2.0, "onetwo": 2.0, "through": 2.0, "build": 1.5,
	"cutback": 1.0, "fkhead": 1.0, "gkclear": 1.0, "rebound": 1.0, "cross": 0.5, "corner": 0.5,
}
# (réglage calculé sur les effectifs d'une vraie saison : ~600 percées en solo et ~350 frappes de loin contre ~20 retournées et ~20 corners directs parmi les buteurs ;
#  avec ces notes et PUSKAS_STYLE_POWER = 2.5, le vainqueur est une retournée ~7 %, un corner direct ~7 %, une percée en solo ~28 %, un tir de loin ~44 %, une
#  volée / un lob ~6 %, un but ordinaire ~6 % des fois, à importance de match égale)
_PUSKAS_LONG_TYPES = ("long", "fk", "bomb", "curler", "olympico", "fkshort")   # la distance ajoute à la beauté (jusqu'à +2)
PUSKAS_STYLE_POWER = 2.5      # v13.7.4 : poids de la beauté dans le vote : poids = importance² x (1 + beauté)^PUSKAS_STYLE_POWER (0 = ancien vote, importance seule)
PUSKAS_MATCHES_PER_PLAYER = 4  # v13.7.4 : nombre de matchs (les plus importants) où l'on cherche le plus beau but d'un joueur


def _puskas_style_score(profile):
	an = profile.get("an")
	if profile.get("kind") == "pen" or an == "pen":
		return -100.0   # un penalty n'est jamais un but de Puskas
	score = _PUSKAS_BEAUTY.get(an, 1.0)
	d = profile.get("d", 0)
	if an in _PUSKAS_LONG_TYPES:
		score += min(2.0, max(0.0, (d - 20) * 0.15))
	elif an in ("solo", "counter", "build"):
		score += min(1.0, max(0.0, (d - 10) * 0.1))   # longue course : un peu plus beau
	if profile.get("gks"):
		score += 3.0   # gardien buteur : très rare
	return score


# v13.7.4 : les `k` matchs les plus importants d'un joueur où il a marqué : [(événement, importance, is_nation)] (club et sélection confondus)
def _puskas_top_goal_matches(name, match_log_by_player, nation_match_log_by_player, k):
	found = []
	for log, is_nation in ((match_log_by_player, False), (nation_match_log_by_player, True)):
		for entry in (log or {}).get(name, ()):
			if entry.get("buts", 0) > 0:
				found.append((entry, _puskas_goal_importance(entry), is_nation))
	found.sort(key=lambda t: -t[1])
	return found[:k]


# v13.6.7 : VRAI BUT du Prix Puskas -- retrouve, dans la fiche du match primé, le but du joueur et son profil (type d'animation, distance, passeur, minute),
# EXACTEMENT ceux de la timeline / de l'animation (match_anim.shot_profile est déterministe). Si le joueur a marqué plusieurs fois dans le match, on retient
# le but de plus beau style (cf. _puskas_style_score). Renvoie None si le match / le buteur est introuvable (repli sur l'ancien geste tiré au hasard).
def _puskas_real_goal(events_by_team, match_id, team_name, player_name, _cache=None):
	if not events_by_team or match_id is None or not team_name:
		return None
	try:
		# v13.7.3 : `_cache` = {id(events_by_team): index} : l'index des fiches n'est construit qu'une fois pour tout le podium du Prix Puskas (3 buts), pas à chaque but
		index = _cache.get(id(events_by_team)) if _cache is not None else None
		if index is None:
			index = match_sheet.build_index({"club": events_by_team})
			if _cache is not None:
				_cache[id(events_by_team)] = index
		sheet = match_sheet.get(index, match_id)
		if sheet is None:
			return None
		side_idx = 0 if sheet["home"]["name"] == team_name else (1 if sheet["away"]["name"] == team_name else None)
		if side_idx is None:
			return None
		flags = match_moments.goal_flags_quick(sheet)
		best, best_score = None, None
		for g in sheet[("home", "away")[side_idx]]["goals"]:
			if g.get("scorer") != player_name:
				continue
			pr = far_goals.goal_profile(sheet, flags, side_idx, g)
			if pr is None:
				continue
			sc = _puskas_style_score(pr)
			if best is None or sc > best_score:
				best_score = sc
				best = {"minute": g["minute"], "an": pr["an"], "d": pr["d"], "kind": pr["kind"], "hd": bool(pr.get("hd")), "beauty": sc,   # v13.7.4 : + beauty
						"gks": bool(pr.get("gks")), "assist": g.get("assist"), "et": bool(g.get("et"))}
		return best
	except Exception:
		return None


_PUSKAS_LIEU_TXT = {"domicile": "à domicile", "exterieur": "à l'extérieur", "neutre": "en terrain neutre"}
_PUSKAS_LIEU_LABEL = {"domicile": "Domicile", "exterieur": "Extérieur", "neutre": "Terrain neutre"}


def _generate_puskas_goal(p, goal_context, season_label):
	"""Construit la description du but primé par le Prix Puskas à partir d'un
	VRAI événement de la saison (adversaire, compétition, score et résultat
	réellement produits par la simulation, cf. puskas()/_puskas_best_goal).
	Seuls le geste technique précis et la minute exacte restent inventés,
	faute de données de match assez détaillées à ce niveau de la simulation."""
	if not p or not goal_context:
		return None
	zone = p.post.zn if getattr(p, "post", None) else "Attaque"
	# v13.6.7 : geste = TYPE DE BUT réel défini dans l'animation (match_anim.shot_profile) ; repli sur l'ancien geste au hasard si le but n'a pas été retrouvé
	style = goal_context.get("style")
	if style:
		# v13.7.3 : phrase complète (geste + passeur) fournie par puskas_text.geste ; le passeur est l'auteur de la dernière passe (cf. match_sheet.goal_minutes)
		geste = puskas_text.geste(style["an"], style["d"], style.get("hd"), style.get("assist"), f"{goal_context.get('match_id')}|{style['minute']}|{p.name}")
	else:
		geste = choice(_PUSKAS_GESTES.get(zone, _PUSKAS_GESTES["Attaque"]))

	competition = goal_context.get("competition") or "match officiel"
	adversaire = goal_context.get("adversaire") or "un adversaire de prestige"
	terrain = goal_context.get("terrain")
	lieu_txt = _PUSKAS_LIEU_TXT.get(terrain, "sur ce match")
	resultat = goal_context.get("resultat")
	score_pour = goal_context.get("score_pour")
	score_contre = goal_context.get("score_contre")
	is_nation = bool(goal_context.get("is_nation"))
	is_final = "Finale" in competition
	score_txt = f"{score_pour}-{score_contre}" if score_pour is not None and score_contre is not None else None

	if is_final:
		ambiance = "lors d'une finale qui restera dans les mémoires du club"
	elif resultat == "victoire" and score_pour is not None and abs(score_pour - score_contre) <= 1:
		ambiance = f"dans un money-time décisif pour la victoire {score_txt}" if score_txt else "dans un money-time décisif"
	elif resultat == "nul":
		ambiance = f"pour arracher le match nul {score_txt}, dans une rencontre très disputée" if score_txt else "pour arracher le match nul dans une rencontre très disputée"
	elif resultat == "defaite":
		ambiance = f"en but d'honneur malgré la défaite {score_txt}" if score_txt else "en but d'honneur malgré la défaite"
	elif score_txt:
		ambiance = f"lors d'une large victoire {score_txt}"
	else:
		ambiance = "lors d'une rencontre à sens unique"

	contexte_txt = "avec sa sélection nationale" if is_nation else "avec son club"
	minute_txt = goal_context.get("minute")
	if minute_txt is None:
		# Repli : match/buteurs introuvables dans les événements (données
		# incomplètes) -> minute inventée, comme avant.
		minute_txt = _puskas_minute()
	description = (
		f"À la {minute_txt}e minute, {lieu_txt} face à {adversaire} {contexte_txt}, en {competition} ({season_label}), "
		f"{p.name} inscrit un but resté dans les mémoires {geste}, {ambiance}."
	)
	return {
		"adversaire": adversaire,
		"minute": minute_txt,
		"competition": competition[0].upper() + competition[1:] if competition else competition,
		"lieu": _PUSKAS_LIEU_LABEL.get(terrain, terrain),
		"geste": geste,
		# v13.6.7 : type de but (libellé de l'animation), distance de tir et passeur du but primé (None si le but n'a pas été retrouvé)
		"type": match_anim.ANIM_TYPES.get(style["an"]) if style else None,
		"type_cle": style["an"] if style else None,
		"distance": style["d"] if style else None,
		"passeur": style.get("assist") if style else None,
		"match_id": goal_context.get("match_id"),
		# v13.7.3 : équipe du buteur et but en sélection (retrouver la fiche du match et le but pour l'animation, cf. match_sheet.goal_clip)
		"equipe": goal_context.get("team"),
		"is_nation": is_nation,
		"score": score_txt,
		"importance": goal_context.get("importance"),
		"description": description,
	}


# ---------------------------------------------------------------------------
# 10.9.0 : baisse de valeur des joueurs qui jouent peu
# ---------------------------------------------------------------------------
LOW_PLAYTIME_SHARE = 0.40        # sous cette part des matchs du club, la valeur baisse
LOW_PLAYTIME_MAX_LOSS = 0.15     # baisse maximale (à 0 match joué) : -15 % de valeur
LOW_PLAYTIME_MIN_AVAIL = 0.70    # blessé/suspendu plus de 30 % de la saison : pas de baisse
                                 # (la blessure pénalise déjà la valeur, cf. Player.stats)
LOW_PLAYTIME_YOUTH_AGE = 20      # jusqu'à cet âge (inclus), la baisse est réduite...
LOW_PLAYTIME_YOUTH_FACTOR = 0.5  # ...de moitié : un jeune en développement se dévalue moins


def low_playtime_value_loss(player, apps, club_matches, availability=1.0):
	"""Part (0-1) de sa valeur qu'un joueur perd pour avoir peu joué : nulle à
	partir de LOW_PLAYTIME_SHARE des matchs de son club, puis linéaire jusqu'à
	LOW_PLAYTIME_MAX_LOSS à 0 match. 0 si le joueur n'a pas été simulé en club
	(apps None), si le club n'a pas joué, ou s'il a surtout été absent."""
	if apps is None or not club_matches:
		return 0.0
	if availability < LOW_PLAYTIME_MIN_AVAIL:
		return 0.0
	share = min(1.0, apps / club_matches)
	if share >= LOW_PLAYTIME_SHARE:
		return 0.0
	loss = LOW_PLAYTIME_MAX_LOSS * (1 - share / LOW_PLAYTIME_SHARE)
	if player.age <= LOW_PLAYTIME_YOUTH_AGE:
		loss *= LOW_PLAYTIME_YOUTH_FACTOR
	return loss


def pre_season_bans(plist, date, season_bans=None):
	"""9.15 : DÉSACTIVÉE — les suspensions sont désormais tirées dans
	player_saison(), au même moment que les blessures (cf. Player.ban), et
	amputent la disponibilité du joueur au prorata des matchs manqués au lieu
	de le retirer de son club ("Suspendu") avant même le début de la saison
	(cf. 8.17, l'ancien comportement, conservé ci-dessous en commentaire pour
	mémoire). Stub conservé (même signature, renvoie toujours 0) uniquement
	pour ne pas casser l'appel existant dans run_simulation.py."""
	return 0


def contract_expiry_phase(plist, season_label, best_free_transfert=None):
	"""10.11.0 (Pre-LookUpdate) -- Phase "fin de contrat" du mercato, extraite de
	player_saison() pour tourner AVANT club_recruitment.run().

	Avant : Player.libre() était appelé dans la boucle de player_saison(), donc
	APRÈS le recrutement des clubs -- un joueur libéré en fin de contrat ne
	pouvait jamais être ciblé selon les besoins d'un club : il atterrissait
	dans un club tiré au hasard (_scaled_transfert) ou restait libre un an.

	Maintenant : on décompte les contrats (contracts.tick_all, ce qui n'est donc
	plus fait dans player_saison), puis pour chaque joueur dont le contrat est
	à terme on rejoue EXACTEMENT les mêmes règles qu'avant (verrou
	min_squad_depth, contracts.leave_free_probability, sinon renouvellement)
	sauf que le partant passe simplement au statut "Libre" -- il rejoint le
	vivier que club_recruitment.run() consulte ensuite. Les libres que
	aucun club n'a pris passent par reinsertion() dans player_saison (tirage
	par valeur, comme tout joueur Libre), sauf les UNSIGNED_SHARE % qui restent
	sans club toute la saison.

	Marqueurs posés sur le joueur (comparés au libellé de saison, donc sans
	besoin de les remettre à zéro) :
	  _fin_contrat_saison / _fin_contrat_de : libéré cette saison, de ce club --
	      match.transfert() le traite alors comme un "Transfert libre" X -> Y
	      (et non comme une "Signature libre après une période sans club") ;
	  _libre_sans_club : ne sera PAS réinséré au hasard cette saison ;
	  _fin_contrat_enregistre : départ sans club déjà tracé dans l'historique.
	"""
	if best_free_transfert is None:
		best_free_transfert = []
	contracts.tick_all(plist)
	# v12.12.0 : -1 saison de durée pour chaque clause de rachat (expiration au-delà de BUYBACK_YEARS)
	buyback.tick_all(plist)
	counts = {}
	for p in plist:
		if p is not None and p.club not in contracts.NON_CLUBS:
			key = (p.club, p.post.abrv)
			counts[key] = counts.get(key, 0) + 1
	n_liberes = 0
	for p in plist:
		if p is None or p.club in contracts.NON_CLUBS or contracts.remaining(p) > 0:
			continue
		# Même garde-fou que la boucle de player_saison : déjà déplacé cette
		# saison (ex. mouvement équipe A/B, reserve_teams) -> on n'y touche pas.
		if getattr(p, "_desires_last_club", None) not in (None, p.club):
			continue
		club_avant = p.club
		key = (club_avant, p.post.abrv)
		if counts.get(key, 0) <= min_squad_depth(club_avant, p.post.abrv):
			contracts.sign(p)   # verrou d'effectif : le club le garde
			continue
		if random() >= contracts.leave_free_probability(p):
			contracts.sign(p)   # renouvellement
			continue
		# Contrat non renouvelé : le joueur rejoint le vivier des libres.
		counts[key] -= 1
		p._fin_contrat_saison = season_label
		p._fin_contrat_de = club_avant
		p._fin_contrat_enregistre = False
		p._libre_sans_club = season_label if random() < contracts.UNSIGNED_SHARE else None
		p.club = "Libre"
		contracts.clear(p)
		n_liberes += 1
	print(f"Fin de contrat : {n_liberes} joueurs libérés, disponibles pour le recrutement des clubs")
	return n_liberes

def _record_free_agent_departure(p, season_label, best_free_transfert):
	"""Trace (une seule fois) le départ sans club d'un joueur libéré en fin de
	contrat et resté Libre à ce stade de player_saison()."""
	if (getattr(p, "_fin_contrat_saison", None) != season_label or p.club != "Libre"
			or getattr(p, "_fin_contrat_enregistre", False)):
		return
	p._fin_contrat_enregistre = True
	ancien = getattr(p, "_fin_contrat_de", None) or "?"
	print(f"{p.name} quitte {ancien} libre mais ne trouve pas de club")
	print("↓↓↓")
	if best_free_transfert is not None:
		best_free_transfert.append((p.valeur, p.name, "Libre", ancien, None))
	p.transfer_history.append({
		"saison": season_label, "de": ancien, "vers": "Libre", "montant": 0,
		"type": "Départ libre (sans club)", "age": p.age, "motif": "fin_contrat",
	})
	p.pc.append("Libre")

# v13.5.15 : calendrier provisoire de la saison, bâti AVANT les compositions avec les mêmes équipes que celui de run_simulation (clubs
# ayant des joueurs suivis + sélections ayant des joueurs suivis) : les dates des clubs et des sélections A ne dépendent pas des
# sélections U21 (planifiées après, cf. calendar_season.build_calendar). Renvoie None si le calendrier ne peut pas être construit
# (les matchs restent alors dans l'ordre du moteur, comme avant la 13.5.15).
def _provisional_calendar(season_label, club_par_nom, club_players, nation_hist, nation_players):
	try:
		year = int(str(season_label).split("/")[0])
		club_events = {c: list(getattr(club_par_nom.get(c), "historique", None) or []) for c in club_players}
		nation_events = {n: list(nation_hist.get(n) or []) for n in nation_players}
		return calendar_season.build_calendar(year, club_events, nation_events, {})
	except Exception as err:   # le calendrier ne doit jamais bloquer une saison
		print(f"[calendrier provisoire] non calculé : {err}")
		return None


# v13.5.15 : trie EN PLACE chaque liste de matchs par date du calendrier (tri stable : à date égale, ordre du moteur conservé)
def _sort_by_calendar(histories, cal):
	if not cal:
		return
	for h in histories:
		if h:
			h.sort(key=lambda m: calendar_season.sort_key(cal, m.get("match_id")))


def player_saison(plist, result, date, rlist, clist, club_list, best_transfert, season_injuries=None, season_bans=None,
				   club_league_map=None, international_comps=None, historique_map=None, nation_historique_map=None,
				   best_free_transfert=None, nation_squads_map=None, club_country_map=None, trophy_winners=None,
				   u21_nation_runs=None, u21_nation_book=None):   # v12.10.4 : sélections U21 (cf. u21_nations.distribute_season)
	if season_injuries is None:
		season_injuries = []
	if season_bans is None:
		season_bans = []
	if best_free_transfert is None:
		best_free_transfert = []
	season_label = f"{date}/{date + 1}"
	# 10.3.0 "Envies des joueurs" : snapshot du nombre de matchs CLUB de la
	# saison qui vient de s'écouler (_apps_club), pris ICI car ce compteur
	# est remis à None juste en-dessous par reset_season_counters(). Sert de
	# base à desires.update_frustration() dans la PASSE 1 (plus bas) --
	# indexé par position k pour rester valable même si plist s'allonge en
	# cours de boucle (retraites).
	_apps_club_saison_precedente = {k: getattr(plist[k], "_apps_club", None) for k in range(len(plist))}
	# Compteurs de temps de jeu (statuts) remis à zéro à chaque saison : un
	# joueur non simulé cette année (pas de match club/nation) ne doit pas
	# garder les compteurs de l'an dernier (cf. playing_time.py).
	if playing_time.ENABLED:
		playing_time.reset_season_counters(plist)
	# 10.11.0 : le décompte des contrats (contracts.tick_all) et les départs
	# libres de fin de contrat se font désormais AVANT le recrutement des clubs,
	# dans contract_expiry_phase() (appelée par run_simulation.py).
	# Table "source de vérité" pour l'historique de la saison : si l'appelant
	# fournit historique_map (construit à partir des vrais objets Club, mutés
	# en place pendant europe(), donc avec leur .historique de la saison
	# intact), on l'utilise ; sinon on retombe sur club_list, qui est une
	# copie recréée chaque saison (list_from_list()) et dont .historique est
	# donc toujours vide (compat. ascendante, même filet de sécurité qu'avant).
	_club_par_nom = historique_map if historique_map is not None else {
		c.nom: c for c in club_list if hasattr(c, "historique")
	}
	# v13.5.8 : indice de charge calendaire de chaque club cette saison (matchs hors championnat, cf. calendar_load) : majore le risque de
	# blessure de ses joueurs et son trait de rotation
	_club_load = {_n: calendar_load.index_of(getattr(_c, "historique", None)) for _n, _c in _club_par_nom.items()}
	_club_players_this_season = {}
	_nation_players_this_season = {}
	# Longueur figée AVANT toute résolution de statut (transferts/retraites) :
	# un joueur qui prend sa retraite cette saison peut faire naître un
	# remplaçant (plist.append(...)) — ce remplaçant, tout comme avant ce
	# correctif, ne joue sa 1ère vraie saison (stats/buts) que l'année
	# suivante, pas celle-ci.
	_n = len(plist)
	# Disponibilité (fraction de la saison jouable, cf. blessures reportées)
	# calculée une fois en passe 1, réutilisée en passe 2 pour stats().
	_availability = {}
	# v13.5.7 : plan de blessures de la saison par joueur : {nom: {"carry", "out", "new", "n", "club"}} -- les VRAIES blessures du moteur
	# (Player.blessure) deviennent des événements de match (sortie sur blessure, absences les matchs suivants), cf. playing_time._injury_windows
	_injury_plan = {}

	# --- PASSE 1 : résolution du club de la saison — LE TRANSFERT D'ABORD ---
	# Transfert, suspension (ban) et retraite sont traités ICI, en tout
	# premier, avant le moindre calcul de stats/buts (passe 2 juste après).
	# Ainsi, quand un joueur est groupé pour ses buts et que ses stats
	# générales sont calculées, c'est déjà pour le club qu'il vient de
	# rejoindre cette saison — jamais celui qu'il vient de quitter.
	# Club occupé AVANT résolution du statut de cette saison (transfert,
	# suspension, retraite...), indexé par position k : sert juste après à
	# faire évoluer club_tenure_seasons (7.0 "Captain Update" — ancienneté au
	# club, critère du score de légitimité du capitanat, cf. captaincy.py).
	_club_before_by_k = {k: plist[k].club for k in range(_n)}

	# 10.0 : effectif par (club, poste) au tout début de la saison, avant le
	# moindre transfert -- sert à verrouiller les départs qui feraient
	# descendre un poste à son effectif minimum ou en-dessous (cf.
	# match.min_squad_depth). Décompté (et recrédité côté club d'arrivée) au
	# fil de la boucle à chaque départ EFFECTIF, pour rester exact même si
	# plusieurs joueurs du même poste partent au cours de la même saison.
	_squad_post_counts = {}
	for k in range(_n):
		_c = _club_before_by_k[k]
		if _c not in ("Retraite", "Libre", "Suspendu"):
			_key = (_c, plist[k].post.abrv)
			_squad_post_counts[_key] = _squad_post_counts.get(_key, 0) + 1

	# 10.3.5 "Nouvelles Envies" : écart de score de sélection (challenger - soi)
	# avec le coéquipier le plus fort ET plus récemment arrivé au club
	# (club_tenure_seasons strictement inférieur) au MÊME poste -- source de
	# l'envie "concurrence_poste" (cf. desires.py). Calculé ICI, sur les
	# attributs `_sel_score`/`club_tenure_seasons` tels qu'ils valent encore de
	# la saison passée (posés par playing_time.assign_club_statuses lors du
	# PRÉCÉDENT appel à player_saison(), pas encore retouchés cette saison à ce
	# stade) : même principe que _apps_club_saison_precedente plus haut. None
	# pour un joueur sans coéquipier plus récent et mieux noté à son poste (ou
	# jamais encore noté lui-même).
	_squad_by_club_post = {}
	for k in range(_n):
		_c = _club_before_by_k[k]
		if _c not in ("Retraite", "Libre", "Suspendu"):
			_squad_by_club_post.setdefault((_c, plist[k].post.abrv), []).append(k)
	_concurrence_gap = {}
	for _ks in _squad_by_club_post.values():
		for k in _ks:
			_own_score = getattr(plist[k], "_sel_score", None)
			if _own_score is None:
				continue
			_own_tenure = getattr(plist[k], "club_tenure_seasons", 0)
			_best_gap = None
			for k2 in _ks:
				if k2 == k:
					continue
				_ch_score = getattr(plist[k2], "_sel_score", None)
				if _ch_score is None:
					continue
				if getattr(plist[k2], "club_tenure_seasons", 0) >= _own_tenure:
					continue
				_gap = _ch_score - _own_score
				if _best_gap is None or _gap > _best_gap:
					_best_gap = _gap
			if _best_gap is not None:
				_concurrence_gap[k] = _best_gap

	# 10.3.6 "Nouvelles Envies (suite)" : {nom_club: saisons_sans_titre},
	# source de l'envie "ambition" (cf. desires.py). trophy_winners est le
	# registre GLOBAL et PERSISTANT des trophées majeurs par club (liste de
	# match.TrophyCabinet, cf. run_simulation.py::winners) -- contrairement à
	# club.historique, il n'est jamais vidé en fin de saison, donc il garde
	# la mémoire d'une disette sur PLUSIEURS saisons. À appeler ICI, une
	# seule fois par saison (le compteur de update_trophy_streaks() serait
	# faussé par un appel plus fréquent), APRÈS que les trophées de la
	# saison qui vient de s'achever ont été crédités (cf. europe()/
	# domestic_engine.py, déjà joué à ce stade dans run_simulation.py).
	_club_trophy_streak = desires.update_trophy_streaks(trophy_winners, club_list)

	for k in range(_n):
		plist[k]._season_label = season_label

		if plist[k].club == "Suspendu":
			# 9.15 : ce bloc ne concerne plus QUE d'éventuelles parties
			# sauvegardées avant ce changement (un joueur encore au statut
			# "Suspendu" hérité de l'ancien système) — les nouvelles
			# suspensions (cf. Player.ban) n'y placent plus jamais personne,
			# le joueur restant à son vrai club avec une disponibilité
			# amputée, comme pour une blessure. Laissé en l'état pour purger
			# proprement ces suspensions historiques jusqu'à leur terme.
			plist[k].note = 1
			# FIX (8.17) : un joueur suspendu CETTE saison a été banni AVANT les
			# compétitions (cf. pre_season_bans). Sa suspension vient d'être
			# prononcée : pas de décompte ni d'usure de valeur ni de réinsertion
			# cette année (sinon une suspension de 1 an serait annulée dans la
			# saison même où elle est prononcée). Le décompte reprend l'an prochain.
			_fresh_ban = getattr(plist[k], "_banned_this_season", False)
			plist[k]._banned_this_season = False
			if not _fresh_ban:
				plist[k].suspension += -1
				# Une suspension longue n'est pas qu'une case vide dans l'effectif :
				# l'inactivité prolongée (pas de match, pas d'entraînement collectif)
				# use progressivement la valeur marchande du joueur, comme le ferait
				# une vraie coupure de plusieurs mois/années (audit §3).
				# 10.3.9 : plancher relatif (5% de la valeur, min 0.1) plutôt
				# qu'un plancher fixe à 1 -- l'ancien "max(1, ...)" faisait
				# s'agglutiner en fin de carrière énormément de joueurs de
				# clubs différents à EXACTEMENT la même valeur (1 M€), ce qui
				# se voyait nettement dans les tableaux de transferts payants
				# du rapport de mercato (vente à "1" en rafale).
				plist[k].valeur = max(round(plist[k].valeur * 0.05, 2),
				                       plist[k].valeur - randint(1, 5))
				if plist[k].suspension - 1 == 0:
					best_free_transfert = plist[k].reinsertion(result, club_list, best_free_transfert)
			if plist[k].age > randint(34, 42):
				print(f"{plist[k].name}({plist[k].club}) prend sa retraite officielle à {plist[k].age}")
				plist[k].last_club = _infer_last_real_club(plist[k])
				a = randint(1, 3)
				plist[k].became_coach = (a == 1)
				if a == 1:
					print(f"{plist[k].name} devient coach")
					clist.append(Coach("Libre"))
					clist[len(clist)-1].name = plist[k].name
					clist[len(clist)-1].age = plist[k].age
					clist[len(clist)-1].nat = plist[k].nat
				plist[k].club = "Retraite"
				plist[k].pc.append("Retraite")
				print("↓↓↓")
		elif plist[k].club == "Libre":
			# 10.3.9 "Fin de contrat réaliste" : un joueur de complément de
			# sélection nationale (_national_filler, cf. _fill_national_pool
			# _with_regens -- valeur volontairement plancher randint(1,4),
			# généré UNIQUEMENT pour ne pas laisser un poste vide en équipe
			# nationale) ne doit jamais être réinséré dans un club PRO : ce
			# n'est pas un vrai joueur de club, juste un figurant. Avant ce
			# correctif, il repassait chaque saison par reinsertion() comme
			# n'importe quel agent libre, d'où la marée de "transferts
			# libres" à exactement 4 M€ vus dans les rapports de mercato
			# (des figurants recrutés par erreur par de vrais clubs pros).
			if not getattr(plist[k], "_national_filler", False):
				plist[k].note = 1
				# 10.11.0 : un joueur libéré en fin de contrat cette saison et tiré
				# "sans club" (contracts.UNSIGNED_SHARE) reste libre jusqu'à l'an
				# prochain ; les autres, si aucun club ne les a recrutés, passent
				# par la réinsertion habituelle.
				if getattr(plist[k], "_libre_sans_club", None) != season_label:
					best_free_transfert = plist[k].reinsertion(result, club_list, best_free_transfert)
				_record_free_agent_departure(plist[k], season_label, best_free_transfert)
			if plist[k].age > randint(34, 42):
				print(f"{plist[k].name}({plist[k].club}) prend sa retraite officielle à {plist[k].age}")
				plist[k].last_club = _infer_last_real_club(plist[k])
				a = randint(1, 3)
				plist[k].became_coach = (a == 1)
				if a == 1:
					print(f"{plist[k].name} devient coach")
					clist.append(Coach("Libre"))
					clist[len(clist)-1].name = plist[k].name
					clist[len(clist)-1].age = plist[k].age
					clist[len(clist)-1].nat = plist[k].nat
				plist[k].club = "Retraite"
				plist[k].pc.append("Retraite")
				print("↓↓↓")
		# v12.3.0 : un joueur PRÊTÉ saute ce bloc (ni transfert, ni envie de départ, ni départ libre pendant son prêt)
		# v12.3.4 (correctif) : + un joueur acheté par option d'achat dans ce mercato saute aussi ce bloc (pas de revente immédiate)
		elif plist[k].club != "Retraite" and not loans.is_on_loan(plist[k]) and not loans.is_option_locked(plist[k]):
			# 10.0 : verrou transferts -- un joueur ne peut même être soumis au
			# tirage d'un départ (payant ou libre) que si son poste compte,
			# dans SON club actuel, STRICTEMENT PLUS que l'effectif minimum
			# (cf. match.min_squad_depth). En-dessous, il reste, point final.
			_post_abrv = plist[k].post.abrv
			_club_avant_transfert = plist[k].club
			_key = (_club_avant_transfert, _post_abrv)
			_effectif_poste = _squad_post_counts.get(_key, 0)
			if _effectif_poste > min_squad_depth(_club_avant_transfert, _post_abrv):
				# 10.3.8 "Sécurité des Transferts" : un joueur déjà déplacé
				# PLUS TÔT cette même saison par le recrutement piloté par
				# les clubs (cf. club_recruitment.py, qui s'exécute AVANT
				# player_saison(), 10.3.7) ne doit pas pouvoir être touché
				# UNE SECONDE FOIS par le tirage aléatoire pur ci-dessous --
				# sans quoi un joueur pouvait enchaîner deux transferts
				# d'affilée dans le même mercato (une fois recruté par un
				# club, une fois par le tirage classique). `_desires_last_club`
				# (posé par desires.update_frustration à la fin du mercato de
				# CHAQUE saison) vaut encore l'ancien club à ce stade -- s'il
				# diffère du club actuel, le joueur a déjà changé de club
				# plus tôt dans cette même passe. Les envies (juste
				# en-dessous) n'ont pas besoin du même garde-fou : un
				# changement de club remet déjà leur frustration à 0 (cf.
				# desires.update_frustration), donc aucune envie ne peut de
				# toute façon se déclencher pour ce joueur cette saison.
				_deja_bouge_cette_saison = (getattr(plist[k], "_desires_last_club", None)
				                             not in (None, plist[k].club))
				# 10.3.0 "Envies des joueurs" : AVANT le tirage aléatoire
				# classique, on regarde si le joueur a une envie de départ
				# née de son vécu de la saison passée (manque de temps de
				# jeu, ou réputation en décalage avec son club actuel). Ces
				# envies COMPLÈTENT le tirage aléatoire existant : si l'une
				# d'elles se déclenche, elle remplace le tirage classique
				# cette saison pour ce joueur (pas de double départ) ;
				# sinon, comportement inchangé.
				# 10.3.9 "Avis des Joueurs" : le club actuel du joueur (avant
				# tout transfert cette saison, cf. _club_avant_transfert) ne
				# joue-t-il structurellement pas son poste dans sa tactique ?
				# (même filtre que _post_ok_for_club utilisé plus bas pour
				# filtrer les destinations -- cf. desires.update_frustration).
				_poste_absent = not _post_ok_for_club(_club_avant_transfert, _post_abrv)
				desires.update_frustration(
					plist[k], _apps_club_saison_precedente.get(k), club_list,
					club_country_map=club_country_map, concurrence_gap=_concurrence_gap.get(k),
					club_streak=_club_trophy_streak, poste_absent=_poste_absent)
				envie = desires.desired_move(plist[k], club_list, club_country_map=club_country_map)
				if isinstance(envie, tuple) and envie[0] == "poste_absent":
					# 10.3.9 "Avis des Joueurs" : envie la plus urgente (cf.
					# desires.desired_move) -- même logique de fourchette/
					# filtre poste que "temps_jeu"/"concurrence_poste"/
					# "brassard" ci-dessous.
					_low, _high = envie[1]
					_candidats = [i for i in range(_low, _high + 1)
					              if _post_ok_for_club(club_list[i].nom, _post_abrv, _club_avant_transfert, plist[k])]
					if _candidats:
						transfert(plist[k], choice(_candidats), 3, club_list)
					if plist[k].club != _club_avant_transfert:
						print(f"{plist[k].name} constate que {_club_avant_transfert} ne joue plus du tout son poste et rejoint {plist[k].club}")
						print("↓↓↓")
						if plist[k].transfer_history:
							plist[k].transfer_history[-1]["type"] = "Départ volontaire (poste absent de la tactique)"
						if plist[k].valeur > 25 and plist[k].pc[len(plist[k].pc)-1] != plist[k].pc[len(plist[k].pc)-2]:
							best_transfert.append((plist[k].valeur, plist[k].name,
							                        plist[k].pc[len(plist[k].pc)-1], plist[k].pc[len(plist[k].pc)-2],
							                        "poste_absent"))
				elif envie == "reputation":
					_scaled_transfert(plist[k], 3, club_list)
					if plist[k].club != _club_avant_transfert:
						print(f"{plist[k].name} s'estime trop bon pour {_club_avant_transfert} et rejoint {plist[k].club}")
						print("↓↓↓")
						if plist[k].transfer_history:
							plist[k].transfer_history[-1]["type"] = "Départ volontaire (réputation)"
						if plist[k].valeur > 25 and plist[k].pc[len(plist[k].pc)-1] != plist[k].pc[len(plist[k].pc)-2]:
							best_transfert.append((plist[k].valeur, plist[k].name,
							                        plist[k].pc[len(plist[k].pc)-1], plist[k].pc[len(plist[k].pc)-2],
							                        "reputation"))
				elif isinstance(envie, tuple) and envie[0] == "ambition":
					# 10.3.6 "Nouvelles Envies (suite)" : soif de trophées --
					# club en disette prolongée malgré un joueur au niveau --
					# même logique de fourchette/filtre poste que
					# "temps_jeu"/"concurrence_poste"/"brassard" ci-dessous
					# (cf. desires.desired_move), mais VERS LE HAUT (indices
					# plus prestigieux) au lieu de vers le bas.
					_low, _high = envie[1]
					_candidats = [i for i in range(_low, _high + 1)
					              if _post_ok_for_club(club_list[i].nom, _post_abrv, _club_avant_transfert, plist[k])]
					if _candidats:
						transfert(plist[k], choice(_candidats), 3, club_list)
					if plist[k].club != _club_avant_transfert:
						print(f"{plist[k].name} rêve de trophées et rejoint {plist[k].club} pour viser plus haut")
						print("↓↓↓")
						if plist[k].transfer_history:
							plist[k].transfer_history[-1]["type"] = "Départ volontaire (ambition)"
						if plist[k].valeur > 25 and plist[k].pc[len(plist[k].pc)-1] != plist[k].pc[len(plist[k].pc)-2]:
							best_transfert.append((plist[k].valeur, plist[k].name,
							                        plist[k].pc[len(plist[k].pc)-1], plist[k].pc[len(plist[k].pc)-2],
							                        "ambition"))
				elif isinstance(envie, tuple) and envie[0] == "concurrence_poste":
					# 10.3.5 "Nouvelles Envies" : un coéquipier plus fort et plus
					# récemment arrivé au même poste menace sa place -- même
					# logique de fourchette/filtre poste que "temps_jeu" (cf.
					# desires.desired_move), juste un déclencheur différent.
					_low, _high = envie[1]
					_candidats = [i for i in range(_low, _high + 1)
					              if _post_ok_for_club(club_list[i].nom, _post_abrv, _club_avant_transfert, plist[k])]
					if _candidats:
						transfert(plist[k], choice(_candidats), 3, club_list)
					if plist[k].club != _club_avant_transfert:
						print(f"{plist[k].name} sent la concurrence arriver à son poste et rejoint {plist[k].club}")
						print("↓↓↓")
						if plist[k].transfer_history:
							plist[k].transfer_history[-1]["type"] = "Départ volontaire (concurrence de poste)"
						if plist[k].valeur > 25 and plist[k].pc[len(plist[k].pc)-1] != plist[k].pc[len(plist[k].pc)-2]:
							best_transfert.append((plist[k].valeur, plist[k].name,
							                        plist[k].pc[len(plist[k].pc)-1], plist[k].pc[len(plist[k].pc)-2],
							                        "concurrence_poste"))
				elif isinstance(envie, tuple) and envie[0] == "brassard":
					# 10.3.5 "Nouvelles Envies" : jamais porté le brassard malgré
					# une bonne ancienneté -- même logique de fourchette/filtre
					# poste que "temps_jeu"/"concurrence_poste" ci-dessus (cf.
					# desires.desired_move), juste un déclencheur différent.
					_low, _high = envie[1]
					_candidats = [i for i in range(_low, _high + 1)
					              if _post_ok_for_club(club_list[i].nom, _post_abrv, _club_avant_transfert, plist[k])]
					if _candidats:
						transfert(plist[k], choice(_candidats), 3, club_list)
					if plist[k].club != _club_avant_transfert:
						print(f"{plist[k].name} veut enfin porter le brassard et rejoint {plist[k].club}")
						print("↓↓↓")
						if plist[k].transfer_history:
							plist[k].transfer_history[-1]["type"] = "Départ volontaire (brassard)"
						if plist[k].valeur > 25 and plist[k].pc[len(plist[k].pc)-1] != plist[k].pc[len(plist[k].pc)-2]:
							best_transfert.append((plist[k].valeur, plist[k].name,
							                        plist[k].pc[len(plist[k].pc)-1], plist[k].pc[len(plist[k].pc)-2],
							                        "brassard"))
				elif isinstance(envie, tuple) and envie[0] == "temps_jeu":
					_low, _high = envie[1]
					# 10.3.1 : parmi la fourchette de clubs cible, on ne garde que
					# ceux dont la tactique du coach en poste joue réellement le
					# poste du joueur (cf. _post_ok_for_club) -- sinon un joueur
					# qui manque de temps de jeu en MO pourrait "rejoindre" un
					# club qui ne joue tout simplement AUCUN MO, ce qui n'a pas
					# de sens. Si aucun club compatible dans la fourchette cette
					# saison, l'envie n'aboutit pas (elle retentera l'an prochain,
					# la frustration -- et donc la fourchette -- s'étant élargie).
					_candidats = [i for i in range(_low, _high + 1)
					              if _post_ok_for_club(club_list[i].nom, _post_abrv, _club_avant_transfert, plist[k])]
					print(f"DEBUG_ENVIE post={_post_abrv} fourchette=({_low},{_high}) candidats={len(_candidats)}/{_high-_low+1} slots_exemple={club_tactic_slots(club_list[_low].nom)}")
					# 10.4.0 "Football Group" : un candidat du même groupe
					# multi-clubs (flagship ou satellite, cf. football_groups.py)
					# que le club actuel du joueur compte plusieurs fois dans le
					# tirage -- simple BOOST de probabilité (cf.
					# football_groups.BOOST_TEMPS_JEU_GROUPE), pas une
					# redirection systématique : les clubs déjà présents dans
					# _candidats restent tous des destinations possibles.
					_candidats_pond = list(_candidats)
					for _i in _candidats:
						if football_groups.same_group(_club_avant_transfert, club_list[_i].nom):
							_candidats_pond.extend([_i] * (football_groups.BOOST_TEMPS_JEU_GROUPE - 1))
					if _candidats_pond:
						transfert(plist[k], choice(_candidats_pond), 3, club_list)
					if plist[k].club != _club_avant_transfert:
						print(f"{plist[k].name} ne se sent plus utilisé à son poste et rejoint {plist[k].club} pour du temps de jeu")
						print("↓↓↓")
						if plist[k].transfer_history:
							plist[k].transfer_history[-1]["type"] = "Départ volontaire (temps de jeu)"
						if plist[k].valeur > 25 and plist[k].pc[len(plist[k].pc)-1] != plist[k].pc[len(plist[k].pc)-2]:
							best_transfert.append((plist[k].valeur, plist[k].name,
							                        plist[k].pc[len(plist[k].pc)-1], plist[k].pc[len(plist[k].pc)-2],
							                        "temps_jeu"))
				elif envie == "retour_pays":
					# 10.3.4 "Retour au pays" : uniquement des clubs du pays natal
					# du joueur (club_country_map), et parmi eux seulement ceux dont
					# la tactique joue vraiment son poste (même filtre que
					# temps_jeu). Sans club_country_map (None) ou sans club éligible
					# cette saison, l'envie n'aboutit pas (retentera l'an prochain).
					_pays = plist[k].nat.nom
					_candidats = [i for i, c in enumerate(club_list)
					              if (club_country_map or {}).get(c.nom) == _pays
					              and _post_ok_for_club(c.nom, _post_abrv, _club_avant_transfert, plist[k])]
					if _candidats:
						transfert(plist[k], choice(_candidats), 3, club_list)
					if plist[k].club != _club_avant_transfert:
						print(f"{plist[k].name} veut rentrer terminer sa carrière au pays et rejoint {plist[k].club}")
						print("↓↓↓")
						if plist[k].transfer_history:
							plist[k].transfer_history[-1]["type"] = "Départ volontaire (retour au pays)"
						if plist[k].valeur > 25 and plist[k].pc[len(plist[k].pc)-1] != plist[k].pc[len(plist[k].pc)-2]:
							best_transfert.append((plist[k].valeur, plist[k].name,
							                        plist[k].pc[len(plist[k].pc)-1], plist[k].pc[len(plist[k].pc)-2],
							                        "retour_pays"))
				else:
					if not _deja_bouge_cette_saison:
						# 10.9.0 "Durée de contrat" (cf. contracts.py) : le départ
						# dépend du contrat restant, plus du seul tirage 3/4 - 1/4.
						_restant = contracts.remaining(plist[k])
						if _restant <= 0:
							# Contrat arrivé à terme : départ libre (Player.libre) ou
							# renouvellement.
							best_free_transfert = plist[k].libre(result, club_list, best_free_transfert)
							if plist[k].club == _club_avant_transfert:
								contracts.sign(plist[k])
						else:
							if _restant == 1 and random() < contracts.extension_probability(plist[k]):
								# Dernière année : prolongation anticipée.
								contracts.sign(plist[k])
								if plist[k].valeur > 25:
									print(f"{plist[k].name} prolonge son contrat à {plist[k].club}")
									print("↓↓↓")
							else:
								best_transfert = plist[k].transfert(result, club_list, best_transfert,
								                                     chance=contracts.sale_chance(plist[k]))
								if plist[k].club != _club_avant_transfert and plist[k].transfer_history:
									plist[k].transfer_history[-1]["motif"] = "vente_dernier_an" if _restant == 1 else "vente_mercato"
				if plist[k].club != _club_avant_transfert:
					# Départ effectif : le poste perd un joueur chez l'ancien
					# club, et en regagne un chez le nouveau s'il rejoint un
					# club tout de suite (pas s'il passe "Libre" sans signer).
					_squad_post_counts[_key] = _effectif_poste - 1
					if plist[k].club != "Libre":
						_new_key = (plist[k].club, _post_abrv)
						_squad_post_counts[_new_key] = _squad_post_counts.get(_new_key, 0) + 1
			# Le tirage du bannissement se fait désormais AVANT les compétitions
			# (pre_season_bans) ; ici on ne garde que le suivi du record de valeur.
			plist[k].record_value()
			if plist[k].age > randint(34, 42):
				print(f"{plist[k].name}({plist[k].club}) prend sa retraite officielle à {plist[k].age}")
				plist[k].last_club = _infer_last_real_club(plist[k])
				plist.append(Player(plist[k].club, plist[k].post))
				plist[len(plist)-1].nat = plist[k].nat
				#print(plist[len(plist)-1].nat)
				plist[len(plist)-1].name = name_select(plist[k].nat)
				contracts.sign(plist[len(plist)-1])   # 10.9.0 : le regen signe un contrat neuf selon son âge
				a = randint(1, 3)
				plist[k].became_coach = (a == 1)
				if a == 1:
					print(f"{plist[k].name} devient coach")
					clist.append(Coach("Libre"))
					clist[len(clist)-1].name = plist[k].name
					clist[len(clist)-1].age = plist[k].age
					clist[len(clist)-1].nat = plist[k].nat
				plist[k].club = "Retraite"
				plist[k].pc.append("Retraite")
				print("↓↓↓")
		else:
			plist[k].note = 1

		# 9.15 : la blessure ET la suspension de la saison sont désormais
		# tirées ICI — juste après la résolution du statut club de cette
		# saison, mais AVANT le calcul de la disponibilité ci-dessous — au
		# lieu d'être tirées en fin de passe 2 (après les stats) pour la
		# blessure, ou avant les compétitions (pre_season_bans) pour la
		# suspension. Un joueur out plusieurs matchs voit donc directement
		# ses stats/matchs affichés de la saison N amputés en proportion.
		# Seuls les joueurs encore rattachés à un club actif cette saison (ni
		# suspendus -- legacy --, ni libres, ni retraités) sont concernés.
		_carry0, _inj_new_k = 0, None   # v13.5.7
		if plist[k].club not in ("Suspendu", "Libre", "Retraite"):
			# v13.5.7 : reliquat de blessure AVANT le tirage de la saison + blessure éventuellement tirée (dernière entrée de l'historique de blessures)
			_carry0 = plist[k].injury_matches_out
			_hist_n0 = len(plist[k].injury_history)
			plist[k].blessure(season_injuries, load_pct=calendar_load.injury_pct(_club_load.get(plist[k].club, 0.0)),
							  pre=getattr(plist[k], "_pre_injury", None))   # v13.5.8 : + charge calendaire ; v13.5.17 : tirage de début de saison (cf. match.register_live_squads)
			plist[k]._pre_injury = None
			if len(plist[k].injury_history) > _hist_n0:
				_inj_new_k = plist[k].injury_history[-1]
			plist[k].ban(plist, season_bans)

		# Suivi des blessures/suspensions en cours, indépendant du statut club
		# (suspendu -- legacy --, libre, actif) : une indisponibilité
		# contractée en cours de saison N pèse désormais directement sur la
		# saison N (cf. tirages juste au-dessus), et le reliquat éventuel
		# continue de peser sur la saison N+1 (audit §3).
		# 9.15 : `availability` = fraction des matchs RÉELS du club cette
		# saison que le joueur a pu jouer, calculée à partir du nombre de
		# matchs manqués (blessure + suspension confondues) et du calendrier
		# effectif de son club (et non plus une fraction fixe 1/12e par mois,
		# qui traitait un petit calendrier et un gros calendrier — Ligue des
		# Champions comprise — exactement de la même façon).
		_club_obj_k = _club_par_nom.get(plist[k].club)
		_n_matches_club_k = len(getattr(_club_obj_k, "historique", None) or [])
		if _n_matches_club_k <= 0:
			_n_matches_club_k = _DEFAULT_SEASON_MATCHES
		_total_out_k = plist[k].injury_matches_out + plist[k].suspension_matches_out
		matches_out_this_season = min(_total_out_k, _n_matches_club_k)
		# Répartit les matchs manqués cette saison entre blessure et
		# suspension au prorata de leurs reliquats respectifs, pour qu'aucun
		# des deux compteurs ne soit purgé plus vite que l'autre.
		_inj_share_k = (plist[k].injury_matches_out / _total_out_k) if _total_out_k > 0 else 0
		_inj_out_k = round(matches_out_this_season * _inj_share_k)
		_susp_out_k = matches_out_this_season - _inj_out_k
		plist[k].injury_matches_out = max(0, plist[k].injury_matches_out - _inj_out_k)
		plist[k].suspension_matches_out = max(0, plist[k].suspension_matches_out - _susp_out_k)
		_availability[k] = 1 - matches_out_this_season / _n_matches_club_k
		# v13.5.7 : plan de blessures de ce joueur pour la saison (matchs manqués sur blessure, dont le reliquat de la saison précédente)
		if _inj_out_k > 0 or _inj_new_k is not None:
			_injury_plan[plist[k].name] = {"carry": min(_carry0, _inj_out_k), "out": _inj_out_k, "new": _inj_new_k,
										   "n": _n_matches_club_k, "club": plist[k].club}

		# injured_months (approximation en mois, cf. match.py::blessure)
		# continue d'être décrémenté à l'ancienne (jusqu'à 12 par saison) :
		# seuls captaincy.py et l'exclusion de sélection nationale le lisent,
		# et un simple seuil en mois leur suffit très bien.
		plist[k].injured_months = max(0, plist[k].injured_months - 12)

	# Disponibilité indexée par NOM (en plus de _availability, indexée par
	# position k) : sert à faire pénétrer la disponibilité de la saison
	# jusque dans la répartition des buts/passes (_distribute_matches, plus
	# bas), qui elle ne connaît les joueurs que par leur objet/nom, pas par
	# leur position k dans plist. Rempli uniquement pour les joueurs qui
	# jouent réellement cette saison (club actif) ; un joueur absent de ce
	# dict (fantôme, joueur de complément, etc.) est traité comme pleinement
	# disponible (valeur par défaut 1.0) par _distribute_matches.
	_availability_by_name = {}

	# --- PASSE 2 : stats/buts/passes — APRÈS que chaque joueur a rejoint son
	# club de la saison (transfert déjà appliqué en passe 1 ci-dessus). Seuls
	# les joueurs encore rattachés à un club réel (ni suspendus, ni libres, ni
	# retraités — y compris ceux qui viennent de le devenir en passe 1) sont
	# groupés pour la répartition des buts/passes.
	for k in range(_n):
		if plist[k].club not in ("Suspendu", "Libre", "Retraite"):
			# 7.0 "Captain Update" : ancienneté au club actuel. Incrémentée
			# tant que le joueur reste au même club d'une saison sur l'autre,
			# remise à 1 s'il vient d'arriver (transfert, signature libre,
			# retour de suspension...) cette saison même.
			if plist[k].club == _club_before_by_k.get(k, plist[k].club):
				plist[k].club_tenure_seasons = getattr(plist[k], "club_tenure_seasons", 0) + 1
			else:
				plist[k].club_tenure_seasons = 1
			# Niveau du club (moyenne atq/defense) tel qu'il valait EN DÉBUT
			# de cette saison (avant la mise à jour de fin de saison faite
			# par maj_lvl un peu plus tard dans le cycle) : sert à moduler
			# modérément le tirage de la saison du joueur (cf.
			# _season_tier_weights / _CLUB_INFLUENCE dans match.py). None si
			# le club n'est pas retrouvé (sécurité, comportement inchangé).
			_club = _club_par_nom.get(plist[k].club)
			_club_level = (_club.atq + _club.defense) / 2 if _club is not None else None
			# v12.3.0 : le gain de valeur de la saison est mis de côté (defer_gain) : il sera appliqué plus bas, après les compositions,
			# pondéré par le temps de jeu réel du joueur (cf. Player.apply_pending_gain)
			plist[k].stats(_availability[k], _club_level, defer_gain=True)
			# Sécurité Regen (cf. _regen_safe) : ce joueur vient de disputer une
			# vraie saison (matchs/stats), il ne compte donc plus comme "tout
			# juste généré, jamais joué" pour les nominations aux trophées
			# individuels de la saison prochaine.
			plist[k].seasons_played += 1
			_club_players_this_season.setdefault(plist[k].club, []).append(plist[k])
			_nation_players_this_season.setdefault(plist[k].nat.nom, []).append(plist[k])
			_availability_by_name[plist[k].name] = _availability[k]
		else:
			# FIX AUDIT (demande utilisateur) : un joueur suspendu, libre ou
			# retraité cette saison ne doit conserver AUCUNE statistique de
			# saison affichée — sans quoi ses compteurs (but/dpas/note/...)
			# restent figés sur ceux de sa toute dernière saison active, et
			# se retrouvent recopiés tels quels, saison après saison, dans
			# son Historique des saisons (fiche joueur) et dans sa fiche
			# "Statistiques de la saison en cours". On les remet donc
			# explicitement à zéro ici (stats() n'est jamais appelée pour ces
			# 3 statuts, cf. condition ci-dessus). Les cumuls carrière
			# (sbut, sdpas, ...) ne sont pas touchés : ils ne sont de toute
			# façon incrémentés que par stats(), donc déjà inchangés.
			plist[k].club_tenure_seasons = 0
			plist[k].but = 0
			plist[k].dpas = 0
			plist[k].cleans = 0
			plist[k].tacler = 0
			plist[k].passc = 0
			plist[k].yelcard = 0
			plist[k].redcard = 0
			plist[k].note = 0

	# --- Statuts (Indiscutable / Titulaire / Rotation / Réserve) ---
	# Recalculés une fois pour toute la saison, club de la saison déjà connu
	# (passe 1 ci-dessus), AVANT toute simulation de match (cf. playing_time.py).
	_coach_by_club, _coach_by_nation = playing_time.coach_index(clist)
	# 9.4 : tactique du coach en poste, par club (remplace le POST_SLOTS fixe
	# de playing_time.py pour ce club -- cf. match.coach_tactic_slots).
	_club_tactic_slots = {club: coach_tactic_slots(coach) for club, coach in _coach_by_club.items()}
	if playing_time.ENABLED:
		playing_time.assign_club_statuses(plist, _coach_by_club, season_label,
										   post_slots_by_team=_club_tactic_slots)

	# Répartition buts/passes à partir des vrais matchs du club (remplace
	# l'ancien tirage par joueur + recalage a posteriori) : doit précéder
	# table_special/balon_dor/soulier_dor, qui lisent .but/.dpas.
	_match_log_by_player = {}
	# v11.7.0 : disponibilité RÉELLE (blessures) de chaque joueur, copiée AVANT la boucle des clubs : celle-ci
	# remplace ensuite _availability_by_name par la part de temps de jeu EN CLUB (minutes_share). Cette part ne doit
	# pas servir de plafond à la sélection : un joueur à 0 match en club (son club ne joue pas son poste, ex. un MD
	# à Séville) restait à 0 match avec sa sélection alors qu'il y est appelé.
	_injury_availability_by_name = dict(_availability_by_name)
	# Tous les matchs de la saison de chaque club, avec leurs vrais
	# score/buteurs (cf. _distribute_matches) — exposé sur la fiche club du
	# rapport (report_generator.py::_club_all_matches_html).
	_nation_historique_map_early = nation_historique_map or {}   # v13.5.15
	_club_match_events = {}
	# v13.5.15 : les matchs de chaque club (et de chaque sélection, cf. plus bas) sont remis dans l'ordre du CALENDRIER avant de bâtir les
	# compositions : « le match suivant » (suspension, reliquat de blessure) est donc bien le prochain match daté du calendrier, et non le
	# suivant dans l'ordre de simulation du moteur (qui jouait par ex. tous les matchs à domicile du championnat avant ceux à l'extérieur).
	# Le calendrier est celui que run_simulation reconstruira en fin de saison : mêmes équipes, donc mêmes dates (cf. calendar_season).
	_prov_cal = _provisional_calendar(season_label, _club_par_nom, _club_players_this_season,
									  _nation_historique_map_early, _nation_players_this_season)
	_sort_by_calendar((getattr(_club_par_nom.get(_c), "historique", None) for _c in _club_players_this_season), _prov_cal)
	_sort_by_calendar((_nation_historique_map_early.get(_n) for _n in _nation_players_this_season), _prov_cal)
	for _club_nom, _players in _club_players_this_season.items():
		_club_obj = _club_par_nom.get(_club_nom)
		_n_matches = len(getattr(_club_obj, "historique", None) or [])
		_club_lineups = None  # v11.3.3
		_club_extras = None   # v13.5.3
		if playing_time.ENABLED and _n_matches > 0:
			# Simule qui joue réellement chaque match (statut + score de
			# sélection + rotation du coach) ; le temps de jeu réel obtenu
			# (minutes_share) REMPLACE ensuite, pour la répartition des
			# buts/passes ci-dessous, la simple disponibilité "blessure" :
			# un joueur en Réserve derrière 4 concurrents ne doit plus
			# concourir pour les buts sur 100 % des matchs de son club sous
			# prétexte qu'il n'est pas blessé.
			_avail_sub = {p.name: _availability_by_name.get(p.name, 1.0) for p in _players}
			playing_time.simulate_and_store(_players, _n_matches, "club",
											 rotation=playing_time.coach_profile(_coach_by_club.get(_club_nom))["rotation"],
											 availability_by_name=_avail_sub,
											 post_slots=_club_tactic_slots.get(_club_nom),
											 congestion=_club_load.get(_club_nom, 0.0))   # v13.5.8
			# v11.3.3 : « déplie » les totaux en compositions match par match (même
			# effectif pour tous les coéquipiers) puis relit apparitions / titularisations /
			# temps de jeu dans ces compositions : la liste de matchs de la fiche joueur
			# et ses compteurs ne peuvent plus diverger.
			# v13.5.7 : + injuries (vraies blessures du moteur de CE club cette saison) et extra_time (matchs allés en prolongation)
			_club_injuries = {_p.name: _injury_plan[_p.name] for _p in _players
							  if _p.name in _injury_plan and _injury_plan[_p.name]["club"] == _club_nom and _injury_plan[_p.name]["n"] == _n_matches}
			# v13.5.17 : clubs suivis -> les absences sur blessure sont celles que le moteur a utilisées pour les scores (journal live)
			_live_abs = match_detail.live_inj_absent_by_index(_club_nom, getattr(_club_obj, "historique", None))
			if _live_abs is not None:
				_names_club = {_p.name for _p in _players}
				for _n, _idx in _live_abs.items():
					if _n not in _names_club:
						continue
					_pl = dict(_club_injuries.get(_n) or {"carry": 0, "out": len(_idx), "new": None, "n": _n_matches, "club": _club_nom})
					_pl["abs"] = _idx
					_club_injuries[_n] = _pl
				for _n, (_ix, _mn) in (match_detail.live_inj_exit_by_index(_club_nom, getattr(_club_obj, "historique", None)) or {}).items():   # v13.5.19
					if _n in _names_club:
						_pl = dict(_club_injuries.get(_n) or {"carry": 0, "out": 0, "new": None, "n": _n_matches, "club": _club_nom})
						_pl.setdefault("abs", [])
						_pl["exit"] = (_ix, _mn)   # sortie blessée jouée par le moteur : indice du match et minute
						_club_injuries[_n] = _pl
				for _n, _pl in list(_club_injuries.items()):
					if "abs" not in _pl and _pl.get("new") is not None:
						_club_injuries[_n] = dict(_pl, abs=[])   # blessé sans absence à venir (blessure en toute fin de saison)
			# v13.7.8 : pression calendaire de chaque match (matchs tous les 3-4 jours, barrages européens) : les cadres tournent surtout pendant ces périodes
			_club_pressure = calendar_load.pressure(getattr(_club_obj, "historique", None), (lambda _mid: calendar_season.date_of(_prov_cal, _mid)) if _prov_cal else None)
			_club_lineups = playing_time.build_match_lineups(_players, _n_matches, "club",
															  post_slots=_club_tactic_slots.get(_club_nom),
															  injuries=_club_injuries,
															  extra_time=[bool(_h.get("prolongation")) for _h in (getattr(_club_obj, "historique", None) or [])],
															  pressure=_club_pressure,
															  rotation=min(1.0, playing_time.coach_profile(_coach_by_club.get(_club_nom))["rotation"] + calendar_load.rotation_bonus(_club_load.get(_club_nom, 0.0))))
			# v13.5.3 : cartons et suspensions (les suspendus sont remplacés AVANT le relevé des apparitions)
			# v13.5.4 : composition AVANT le match -- cartons et suspensions ont déjà été tirés pendant la saison (match_detail.live_*), avant
			# le score ; discipline() les applique aux compositions au lieu de les retirer au sort après coup
			_club_extras = match_detail.discipline(_players, _club_lineups, "club", f"{_club_nom}|{random()}",
												   pre=match_detail.live_pre_for(_club_nom, getattr(_club_obj, "historique", None)))
			playing_time.apply_lineups(_players, _club_lineups, "club")
			# v13.6.0 : brassard match par match d'après les compositions réelles (hiérarchie C > VC > 3e... ; porteur sorti -> suivant)
			import captaincy as _capt
			_cap_counts, _cap_per_match = _capt.armband_matches(_players, _club_lineups, "captain_rank")
			for p in _players:
				p._cap_apps_club = _cap_counts.get(p.name, 0)
			for p in _players:
				_share = playing_time.minutes_share(p)
				if _share is not None:
					_availability_by_name[p.name] = _share
		_log, _matches = _distribute_club_matches(_players, _club_obj,
												   availability_by_name=_availability_by_name,
												   lineups=_club_lineups)  # v11.3.3
		_match_log_by_player.update(_log)
		_club_match_events[_club_nom] = _matches
		if _club_lineups is not None:   # v13.6.0 : porteur(s) du brassard de chaque match (fiche de match)
			for _m, _ch in zip(_matches, _cap_per_match):
				_m["captain"] = _ch
		# v13.5.3 : détail persisté de chaque match (stats d'équipe, notes, penaltys, absents) + cartons -> compteurs des joueurs
		if _club_lineups is not None:
			_card_totals = match_detail.finalize(_club_nom, _matches, _players, _club_extras, _match_xg_log(), _match_cond_log())
			for _p in _players:
				_t = _card_totals.get(_p.name, {"yellow": 0, "red": 0})
				_p.syelcard = max(0, getattr(_p, "syelcard", 0) - getattr(_p, "yelcard", 0)) + _t["yellow"]
				_p.sredcard = max(0, getattr(_p, "sredcard", 0) - getattr(_p, "redcard", 0)) + _t["red"]
				_p.yelcard, _p.redcard = _t["yellow"], _t["red"]
			# v13.5.15 : blessures en match, cartons rouges et matchs manqués -> historiques du joueur (onglet Négatif), reliés aux matchs
			match_negatif.record(_club_nom, _matches, _players, _injury_plan, season_label, "club", season_bans)   # v13.7.9 : + season_bans (suspensions de cartons)

	# v13.5.3 : joueur du match (meilleure note des deux équipes) -> compteurs saison / carrière
	_by_name_all = {_p.name: _p for _p in plist}
	for _p in plist:
		_p.smotm = max(0, getattr(_p, "smotm", 0) - getattr(_p, "motm", 0))
		_p.motm = 0
	for _n, _c in match_detail.assign_motm(_club_match_events).items():
		if _n in _by_name_all:
			_by_name_all[_n].motm = _c
			_by_name_all[_n].smotm = getattr(_by_name_all[_n], "smotm", 0) + _c
	# Idem pour les matchs joués EN SÉLECTION NATIONALE cette saison
	# (but_nat/dpas_nat, distincts des stats club).
	_nation_historique_map = nation_historique_map or {}
	# but_nat/dpas_nat sont des compteurs de SAISON (cf. matchs_nat, recalculé
	# chaque année) : seuls les joueurs retenus en sélection sont réécrits par
	# _distribute_nation_matches. Un joueur non retenu cette saison gardait
	# donc les buts/passes de sa dernière sélection, recrédités chaque année
	# au Top 5 de sa nation (run_simulation.py) et recopiés dans son
	# season_history. On remet tout le monde à 0 avant la répartition.
	for _p in plist:
		_p.but_nat = 0
		_p.dpas_nat = 0
		_p.cleans_nat = 0   # v12.8.0 : idem pour les clean sheets en sélection (compteur de saison)
	_nation_match_log_by_player = {}
	# Comme _club_match_events, mais pour les matchs internationaux (Coupe du
	# Monde, Euro...) — exposé dans le rapport pour calculer le meilleur
	# buteur/passeur des compétitions de sélections (cf. report_generator.py).
	_nation_match_events = {}
	# Sélection réaliste (≈23 joueurs, cf. _select_national_squad) de chaque
	# nation ayant disputé au moins un match cette saison : SEULS ces joueurs
	# se partagent les buts/passes de la sélection (au lieu de "tout joueur
	# de cette nationalité" comme auparavant), et cette même liste est
	# exposée (par nom) pour que la fiche nation du rapport affiche le vrai
	# effectif retenu (cf. report_generator.py::_nation_squad_html).
	#
	# Si nations.py::national() a déjà précalculé cet effectif (cas normal,
	# cf. nation_squads_map) — AVANT même de jouer le moindre match
	# international de la saison, pour que ce soit aussi CET effectif qui
	# détermine les compositions de finale affichées sur les fiches résumé
	# des compétitions (national_lineup_dict_from_squad) — on le réutilise
	# tel quel plutôt que d'en recalculer un second, différent, à partir des
	# notes de fin de saison : sans ça, la fiche nation et les compositions
	# de finale ne montraient jamais le même effectif.
	_nation_squads_map = nation_squads_map or {}
	# 9.4 : tactique du sélectionneur en poste, par nation (même principe que
	# _club_tactic_slots ci-dessus) — calculé ici (avant la boucle) car le
	# filet de sécurité juste dessous (nation absente de nation_squads_map)
	# en a lui aussi besoin pour rappeler un effectif cohérent avec la
	# tactique plutôt que le profil fixe par défaut.
	_nation_tactic_slots = {nation: coach_tactic_slots(coach) for nation, coach in _coach_by_nation.items()}
	_nation_squads = {}
	for _nation_nom, _players in _nation_players_this_season.items():
		_squad = _nation_squads_map.get(_nation_nom) or _select_national_squad(
			_players,
			quotas=_national_squad_quotas_for_tactic(_nation_tactic_slots.get(_nation_nom)) or _NATION_SQUAD_QUOTAS,
		)
		# FIX (8.17) : l'effectif précalculé par nations.py::national() date
		# d'AVANT la passe 1 de cette fonction (mercato / bannissements). Un
		# joueur devenu Libre ou Suspendu cette saison y figurait donc encore,
		# et se voyait attribuer des matchs, buts et passes en sélection alors
		# qu'il n'a aucun club et ne joue aucun match. On le retire ici. Les
		# joueurs de complément (_national_filler) restent, ils sont Libres par
		# construction (cf. group_players_by_nation).
		# v11.7.0 : un joueur sans AUCUN match cette saison (libre / suspendu / retraité, ou 0 apparition avec son club
		# -- son club ne joue pas son poste, par ex.) ne peut pas être appelé : on le retire de la liste, puis on le
		# remplace par le meilleur joueur éligible restant (même poste d'abord). Les joueurs de complément
		# (_national_filler) restent exemptés : ils n'existent que pour combler un poste vide.
		# v12.10.4 : bloc déplacé à l'identique dans _call_up_filter (partagé avec les sélections U21)
		_squad = _call_up_filter(_squad, _players)
		_nation_squads[_nation_nom] = list(_squad)

	# Statuts EN SÉLECTION : mêmes règles, mais la concurrence se joue au
	# sein des ~23 retenus (cf. playing_time.assign_national_statuses).
	# Appelé une fois sur TOUTES les sélections d'un coup (et pas nation par
	# nation dans la boucle ci-dessous) car il doit aussi remettre à None le
	# statut national des joueurs non retenus cette saison.
	if playing_time.ENABLED:
		playing_time.assign_national_statuses(_nation_squads, _coach_by_nation, season_label, all_players=plist,
											   post_slots_by_team=_nation_tactic_slots)

	for _nation_nom, _squad in _nation_squads.items():
		_n_nat_matches = len(_nation_historique_map.get(_nation_nom) or [])
		_nat_availability_by_name = dict(_availability_by_name)
		_nat_lineups = None  # v11.3.3
		_nat_extras = None   # v13.5.3
		if playing_time.ENABLED and _n_nat_matches > 0:
			# v11.7.0 : disponibilité réelle (blessures), pas le temps de jeu en club (cf. _injury_availability_by_name)
			_avail_sub = {p.name: _injury_availability_by_name.get(p.name, 1.0) for p in _squad}
			playing_time.simulate_and_store(_squad, _n_nat_matches, "nat",
											 rotation=playing_time.coach_profile(_coach_by_nation.get(_nation_nom))["rotation"],
											 availability_by_name=_avail_sub,
											 post_slots=_nation_tactic_slots.get(_nation_nom))
			# v11.3.3 : idem club -- compositions de la sélection match par match
			# v13.5.17 : sélection suivie -> blessés (d'après les dates des matchs de sélection) et suspendus du soir = ceux que le moteur a
			# utilisés pour le score (journal live), comme pour un club
			_nat_hist = _nation_historique_map.get(_nation_nom)
			_nat_injuries = None
			_nat_abs = match_detail.squad_absent_by_index(_nation_nom, _nat_hist, _squad)   # v13.5.19 : + joueurs hors effectif suivi
			if _nat_abs is not None:
				_names_nat = {_p.name for _p in _squad}
				_nat_injuries = {_n: {"carry": 0, "out": len(_idx), "new": None, "n": _n_nat_matches, "club": _nation_nom, "abs": _idx}
								 for _n, _idx in _nat_abs.items() if _n in _names_nat}
			_nat_lineups = playing_time.build_match_lineups(_squad, _n_nat_matches, "nat",
															 post_slots=_nation_tactic_slots.get(_nation_nom),
															 injuries=_nat_injuries,   # v13.5.17
															 extra_time=[bool(_h.get("prolongation")) for _h in (_nation_historique_map.get(_nation_nom) or [])])   # v13.5.7
			_nat_extras = match_detail.discipline(_squad, _nat_lineups, "nat", f"{_nation_nom}|{random()}",
												  pre=match_detail.live_pre_for(_nation_nom, _nat_hist))   # v13.5.3 / v13.5.17 : + suspendus du moteur
			playing_time.apply_lineups(_squad, _nat_lineups, "nat")
			import captaincy as _capt
			_ncap_counts, _ncap_per = _capt.armband_matches(_squad, _nat_lineups, "nat_captain_rank")   # v13.6.0
			for p in _squad:
				p._cap_apps_nat = _ncap_counts.get(p.name, 0)
			for p in _squad:
				_share = playing_time.minutes_share(p)
				if _share is not None:
					_nat_availability_by_name[p.name] = _share
		_nlog, _nmatches = _distribute_nation_matches(_squad, _nation_historique_map.get(_nation_nom),
													   availability_by_name=_nat_availability_by_name,
													   nation_name=_nation_nom,
													   lineups=_nat_lineups)  # v11.3.3
		_nation_match_log_by_player.update(_nlog)
		_nation_match_events[_nation_nom] = _nmatches
		if _nat_lineups is not None:   # v13.6.0
			for _m, _ch in zip(_nmatches, _ncap_per):
				_m["captain"] = _ch
		if _nat_lineups is not None:   # v13.5.3 : détail persisté des matchs de sélection (les cartons de sélection ne touchent pas les compteurs club)
			match_detail.finalize(_nation_nom, _nmatches, _squad, _nat_extras, _match_xg_log(), _match_cond_log())
			# v13.5.15 : cartons rouges / cumul de jaunes en sélection -> suspension_history du joueur (reliés aux matchs de sélection)
			match_negatif.record(_nation_nom, _nmatches, _squad, {}, season_label, "nation", season_bans)   # v13.7.9 : + season_bans

	# v12.10.4 : SÉLECTIONS U21 -- même chaîne que les sélections A ci-dessus (effectif d'après la tactique du sélectionneur, joueurs
	# inéligibles remplacés, statuts, rotation, compositions match par match, buts / passes / clean sheets), à partir des matchs
	# des équipes U21 déjà joués (u21_nations.play_season). Avant la 12.10.4, u21_nations avait sa propre mécanique simplifiée.
	if u21_nation_runs:
		import u21_nations
		u21_nations.distribute_season(u21_nation_runs, u21_nation_book, plist, _nation_squads, clist, season_label,
									  _injury_availability_by_name, season_bans)   # v13.7.9 : + season_bans

	# Noms des joueurs réellement retenus dans une sélection nationale cette
	# saison (cf. _nation_squads ci-dessus) : sert plus bas à ne compter des
	# "matchs de sélection" que pour ces joueurs-là, exactement comme
	# but_nat/dpas_nat ne sont eux aussi répartis qu'au sein de cet effectif
	# (cf. _distribute_nation_matches). Un joueur non retenu cette saison a
	# donc 0 match de sélection, même si sa nation a disputé des matchs.
	_selected_nation_names = set()
	for _squad in _nation_squads.values():
		for _sp in _squad:
			_selected_nation_names.add(_sp.name)

	# FIX : table_special(plist, "note") ci-dessous exclut tout joueur dont la note
	# vaut 0, ce qui est le cas des joueurs qui viennent de prendre leur retraite
	# (cf. la remise à zéro des compteurs de saison plus haut). Sans cette capture
	# préalable, ils disparaissaient de `plist` AVANT la purge des retraités en fin
	# de fonction : `newly_retired`/`rlist` restaient vides, d'où plus aucun "Départs
	# à la retraite" sur le rapport et aucun carton "Passé de joueur" pour les
	# joueurs reconvertis entraîneurs.
	_retired_before_filter = [p for p in plist if p.club == "Retraite"]
	plist = dico_recre_players(plist)
	# FIX (8.17) : idem pour les joueurs Libre / Suspendu (note remise à 0 plus haut) :
	# table_special() les écarte aussi, et ils sortaient définitivement de la
	# simulation (plus de fiche, plus de vieillissement, plus de réinsertion).
	# On mémorise ici tous les joueurs NON retraités ; ceux que le filtre / les
	# fonctions de trophées ci-dessous auront écartés sont réinjectés juste
	# avant la boucle de fin de saison (historique, vieillissement...).
	_active_before_filter = [p for p in plist if p.club != "Retraite"]
	plist = table_special(plist, "note")
	print("---")
	plist = balon_dor(plist, result, date, club_list, _nation_match_log_by_player, international_comps)
	bo = plist[0]
	bo_shortlist = plist[2]
	print("---")
	plist = yashin(plist[1], result, date, bo, club_list, _nation_match_log_by_player, international_comps, _club_match_events)
	yas = plist[0]
	yas_shortlist = plist[2]
	print("---")
	toty_result = teamoftheyear(plist[1], result, date, bo, yas, club_list, _nation_match_log_by_player, international_comps)
	plist = toty_result[0]
	toty_eleven = toty_result[1]
	print("---")
	golden_boy_result = golden_boy(plist, result, date, bo, club_list, _nation_match_log_by_player, international_comps)
	golden_boy_winner = golden_boy_result[0]
	plist = golden_boy_result[1]
	golden_boy_shortlist = golden_boy_result[2]
	print("---")
	puskas_result = puskas(plist, result, date, club_list, _match_log_by_player, _nation_match_log_by_player,
						   _club_match_events, _nation_match_events)
	puskas_winner = puskas_result[0]
	plist = puskas_result[1]
	puskas_goal_context = puskas_result[2]
	print("---")
	# v13.7.0 : buts de championnat de 1re division x coefficient du championnat (journal de matchs, clubs de 1re division, pays des clubs)
	so_mondiale, so_mondiale_shortlist = soulier_dor(plist, date, _match_log_by_player, club_league_map, club_country_map)
	for i in range(len(plist)):
		if plist[i].name == so_mondiale.name:
			plist[i].sdom += 1
			plist[i].tr += 2
	print("---")
	bo_afr_result = bo_afriquain(plist, result, date, bo, club_list, _nation_match_log_by_player, international_comps)
	bo_afriquain_winner = bo_afr_result[0]
	plist = bo_afr_result[1]
	bo_afriquain_shortlist = bo_afr_result[2]
	print("---")
	uefa_man_result = uefa_man(plist, result, date, club_list, _match_log_by_player, _nation_match_log_by_player, international_comps)
	uefa_man_winner = uefa_man_result[0]
	plist = uefa_man_result[1]
	uefa_man_shortlist = uefa_man_result[2]
	print("---")

	def _award(p, shortlist=None, goal=None, score_value=None, score_label=None, score_suffix=None, top3=None):   # v13.7.3 : + top3 (podium du Prix Puskas)
		# score_value/score_label/score_suffix : permet d'afficher, sur la
		# carte du vainqueur, un score différent de la note brute (ex : les
		# points du score composite du Ballon d'Or plutôt que `note` / 100).
		data = {
			"name": p.name, "post": p.post.nom, "nat": p.nat.gent, "club": p.club,
			"note": score_value if score_value is not None else p.note,
			"score_label": score_label or "Note",
			"score_suffix": score_suffix if score_suffix is not None else "/ 100",
			"shortlist": shortlist or [],
			"season_stats": {
				"buts": p.but, "passes_decisives": p.dpas, "clean_sheets": p.cleans,
				"cartons_jaunes": p.yelcard, "cartons_rouges": p.redcard, "joueur_du_match": getattr(p, "motm", 0),   # v13.5.3
				"valeur": p.valeur, "age": p.age, "trophees_carriere": p.get_trophies(),
			},
			# Rempli ensuite par run_simulation.py avec les compétitions (club/sélection)
			# réellement remportées cette saison par ce joueur.
			"trophies_this_season": [],
		}
		if goal:
			data["goal"] = goal
		if top3:
			data["top3"] = top3   # v13.7.3
		return data

	def _points_kw(shortlist, label):
		# 9.12 : la carte du lauréat affiche les points du score composite
		# (1re entrée de la shortlist) plutôt que la note brute, comme le
		# Ballon d'Or.
		return {"score_value": shortlist[0]["points"], "score_label": label, "score_suffix": "pts"}

	season_awards = {
		"balon_dor": _award(
			bo, bo_shortlist,
			score_value=round(bo._bo_score, 1), score_label="Points Ballon d'Or", score_suffix="pts",
		),
		"yashin": _award(yas, yas_shortlist, **_points_kw(yas_shortlist, "Points Trophée Yashin")),
		"golden_boy": _award(golden_boy_winner, golden_boy_shortlist, **_points_kw(golden_boy_shortlist, "Points Golden Boy")),
		# v13.7.0 : la carte du lauréat affiche ses points (buts x coefficient du championnat)
		"soulier_dor_mondial": _award(so_mondiale, so_mondiale_shortlist, **_points_kw(so_mondiale_shortlist, "Points Soulier d'Or")),
		"ballon_dor_africain": _award(bo_afriquain_winner, bo_afriquain_shortlist, **_points_kw(bo_afriquain_shortlist, "Points Ballon d'Or Africain")),
		"uefa_man_of_the_year": _award(uefa_man_winner, uefa_man_shortlist, **_points_kw(uefa_man_shortlist, "Points UEFA Man of the Year")),
		"puskas": _award(
			puskas_winner,
			goal=_generate_puskas_goal(puskas_winner, puskas_goal_context, f"{date}/{date + 1}"),
			# v13.7.3 : top 3 du Prix Puskas : pour chaque but, le joueur, sa description et de quoi retrouver le match / rejouer l'animation du but
			top3=[dict(_generate_puskas_goal(_pp, _pc, f"{date}/{date + 1}"), rang=_k, name=_pp.name, post=_pp.post.nom, nat=_pp.nat.gent, club=_pp.club,
						   saison=f"{date}/{date + 1}")
				  for _k, (_pp, _pc) in enumerate((puskas_goal_context or {}).get("podium") or [], start=1)],
			**({"score_value": puskas_goal_context["importance"], "score_label": "Indice d'importance", "score_suffix": "pts"}
			   if puskas_goal_context and puskas_goal_context.get("importance") is not None else {}),
		),
	}
	# _club_par_nom (table nom -> club, pour rattacher buts/passes à des
	# matchs précis, cf. _repartir_buts_passes) a déjà été construite plus
	# haut, avant la boucle de saison, pour pouvoir aussi servir au
	# plafonnage buts/passes par club.

	# FIX (8.17) : réinjection des joueurs Libre / Suspendu (note 0) écartés par
	# table_special() au début du calcul des trophées. Ils repassent ainsi dans la
	# boucle ci-dessous (season_history, vieillissement, palmarès) et restent dans
	# la liste rendue à run_simulation.py. Les retraités n'y reviennent pas : ils
	# sont traités via _retired_before_filter, comme avant.
	_kept_ids = {id(p) for p in plist}
	plist = plist + [p for p in _active_before_filter if id(p) not in _kept_ids]

	# v11.3.11 : titularisations et minutes jouées de la saison, relues dans les compositions match par
	# match (club_match_events / nation_match_events, cf. playing_time.build_match_lineups) et recopiées dans
	# season_history pour l'onglet « Rôle & Position » de la fiche joueur (historique du temps de jeu).
	def _usage_from_events(_events_by_team):
		_usage = {}
		for _matches_of_team in (_events_by_team or {}).values():
			for _m in _matches_of_team or []:
				for _n, _e in (_m.get("lineup") or {}).items():
					_u = _usage.setdefault(_n, {"starts": 0, "minutes": 0})
					_u["starts"] += 1 if _e.get("titulaire") else 0
					_u["minutes"] += playing_time.lineup_minutes(_e)
		return _usage
	_usage_club = _usage_from_events(_club_match_events)  # v11.3.11
	# v13.9.0 : joueur du match des sélections A (même règle que les clubs : meilleure note des deux équipes, posé sur la fiche du match),
	# puis compléments de season_history (joueur du match, penaltys, stats par compétition, matchs manqués), cf. season_extras.py
	match_detail.assign_motm(_nation_match_events)
	_extras_club = season_extras.build(_club_match_events)
	_extras_nat = season_extras.build(_nation_match_events)
	_usage_nat = _usage_from_events(_nation_match_events)  # v11.3.11

	for k in range(len(plist)):
		if plist[k].name == "Etienne Cathala" or plist[k].name == "Maxime Gibeaud":
			print("-------------------------------------------------------")
			print(f"{plist[k].name}")
			print(f"Buts : {plist[k].sbut}")
			print(f"Passe décisive : {plist[k].sdpas}")
			print(f"Valeur : {plist[k].valeur}")
			print(f"Club : {plist[k].club}")
			print(f"Carton Rouge : {plist[k].sredcard}")
			print(f"Carton Jaune : {plist[k].syelcard}")
			print("-------------------------------------------------------")

		if plist[k] != None:
			# Nombre de matchs disputés par le CLUB du joueur cette saison
			# (toutes compétitions confondues : championnat + coupes + Europe).
			# Le moteur ne simule pas de compositions d'équipe joueur par
			# joueur (cf. _distribute_matches), donc il n'existe pas de vrai
			# compteur d'apparitions individuel : on retient ici le nombre de
			# matchs de l'effectif, cohérent avec la façon dont buts/passes
			# sont eux-mêmes répartis.
			_club_obj = _club_par_nom.get(plist[k].club)
			# Réduit le nombre de matchs affichés au prorata de la
			# disponibilité de la saison (blessure, cf. _availability plus
			# haut) : sans ça, un joueur out plusieurs mois affichait quand
			# même le nombre TOTAL de matchs du club sur "Matchs joués",
			# alors que ses buts/passes/note étaient déjà, eux, amputés par
			# stats() (audit demandé par l'utilisateur). Défaut 1.0 pour un
			# joueur sans entrée dans _availability_by_name (ex : remplaçant
			# tout juste créé cette saison même, cf. _n figé avant transferts,
			# ou joueur suspendu/libre/retraité cette saison).
			# FIX AUDIT (demande utilisateur) : on va chercher la disponibilité
			# par NOM (_availability_by_name) et non par position `k`
			# (_availability). `plist` a été réordonné/filtré entre-temps par
			# `table_special(plist, "note")` un peu plus haut dans la fonction
			# (tri par note + exclusion des notes à 0) : la position `k` d'un
			# joueur dans ce `plist`-là ne correspond donc plus du tout à sa
			# position d'origine dans `_availability`, ce qui faisait
			# récupérer la disponibilité d'un tout autre joueur (souvent
			# 1.0) et affichait par exemple 51 matchs pour un joueur out
			# 12 mois. `_availability_by_name` est, lui, indexé par nom et
			# reste donc valide quel que soit l'ordre de `plist`.
			_avail_k = _availability_by_name.get(plist[k].name, 1.0)
			_nb_matchs = round(len(_club_obj.historique) * _avail_k) if _club_obj is not None else 0
			# v11.3.3 : si le joueur a une composition match par match cette saison, ses
			# matchs joués = ses apparitions réelles (= les lignes de l'onglet « Matchs »).
			if playing_time.ENABLED and getattr(plist[k], "_apps_club", None) is not None and _club_obj is not None \
					and getattr(plist[k], "_n_matches_club", 0) == len(_club_obj.historique):
				_nb_matchs = plist[k]._apps_club
			# Même chose côté sélection nationale, mais seulement si le joueur
			# a réellement été retenu dans l'effectif de sa nation cette
			# saison (_selected_nation_names, cf. plus haut) : un joueur non
			# sélectionné a 0 match de sélection cette saison-là, même si sa
			# nation a disputé des matchs.
			_nb_matchs_nat = 0
			if plist[k].name in _selected_nation_names:
				_nat_hist = _nation_historique_map.get(getattr(plist[k].nat, "nom", None), [])
				_nb_matchs_nat = round(len(_nat_hist) * _avail_k)
				# v11.3.3 : idem club -- apparitions réelles en sélection
				if playing_time.ENABLED and getattr(plist[k], "_apps_nat", None) is not None \
						and getattr(plist[k], "_n_matches_nat", 0) == len(_nat_hist):
					_nb_matchs_nat = plist[k]._apps_nat
			# Exposés comme simples compteurs sur le joueur (remis à 0/
			# recalculés chaque saison, jamais cumulés ici) pour que
			# run_simulation.py puisse créditer le Top 5 Matchs all-time
			# (match.py::TopMatchs/credit_matchs), exactement comme .but/
			# .but_nat le sont déjà pour le Top 5 Buteurs (cf. plus bas dans
			# run_simulation.py, juste après l'appel à player_saison()).
			plist[k].matchs = _nb_matchs
			plist[k].matchs_nat = _nb_matchs_nat
			# Matchs joués "en tant que capitaine" (demande utilisateur) :
			# le brassard (captain_role/nat_captain_role, cf. captaincy.py)
			# ne change pas match par match, il est fixé pour toute la saison
			# à l'intersaison précédente — pas de vrai décompte match par
			# match possible, donc même logique d'estimation que pour
			# matchs_joues lui-même (proratisé, pas un vrai compteur
			# d'apparitions). On retient donc, pour le CAPITAINE, la
			# TOTALITÉ de ses matchs de la saison (poids 1), et pour le
			# VICE-CAPITAINE un TIERS de ses matchs (poids 1/3, arrondi) —
			# le capitaine porte le brassard sur tous les matchs, le
			# vice-capitaine ne le récupère que par intermittence (absence
			# du titulaire). `captain_role`/`nat_captain_role` lus ICI, dans
			# player_saison(), reflètent bien le rôle tenu PENDANT la saison
			# qu'on vient de simuler : run_simulation.py n'appelle
			# assign_captains()/assign_national_captains() (qui réattribuent
			# le brassard pour la saison SUIVANTE) qu'après cet appel à
			# player_saison(), cf. run_simulation.py.
			_CAPTAIN_WEIGHT, _VICE_CAPTAIN_WEIGHT = 1.0, 1 / 3
			_role_club = getattr(plist[k], "captain_role", None)
			_poids_club = _CAPTAIN_WEIGHT if _role_club == "C" else (_VICE_CAPTAIN_WEIGHT if _role_club == "VC" else 0)
			_nb_matchs_capitanat = round(_nb_matchs * _poids_club)
			# v13.6.0 : VRAIS matchs joués en capitaine (brassard match par match, cf. captaincy.armband_matches) quand les compositions existent ;
			# l'estimation ci-dessus (capitaine = tous ses matchs, vice = 1/3) ne sert plus que de repli sans composition
			if getattr(plist[k], "_cap_apps_club", None) is not None:
				_nb_matchs_capitanat = min(plist[k]._cap_apps_club, _nb_matchs)
			plist[k]._cap_apps_club = None
			_role_nat = getattr(plist[k], "nat_captain_role", None)
			_poids_nat = _CAPTAIN_WEIGHT if _role_nat == "C" else (_VICE_CAPTAIN_WEIGHT if _role_nat == "VC" else 0)
			_nb_matchs_capitanat_nat = round(_nb_matchs_nat * _poids_nat)
			if getattr(plist[k], "_cap_apps_nat", None) is not None:   # v13.6.0 : vrais matchs en capitaine (sélection A)
				_nb_matchs_capitanat_nat = min(plist[k]._cap_apps_nat, _nb_matchs_nat)
			plist[k]._cap_apps_nat = None
			plist[k].matchs_capitanat = _nb_matchs_capitanat
			plist[k].matchs_capitanat_nat = _nb_matchs_capitanat_nat
			# Cumul carrière (jamais réinitialisé, cf. match.py::Player.smatchs/
			# smatchs_nat) — même principe que sbut/sdpas, accumulés ici plutôt
			# que dans _distribute_matches car _nb_matchs/_nb_matchs_nat ne sont
			# calculés qu'à ce stade (proratisés par la disponibilité de la
			# saison). getattr(..., 0) : compat. ascendante avec un joueur/une
			# sauvegarde antérieure à l'ajout de ce compteur.
			plist[k].smatchs = getattr(plist[k], "smatchs", 0) + _nb_matchs
			plist[k].smatchs_nat = getattr(plist[k], "smatchs_nat", 0) + _nb_matchs_nat
			# Idem pour les matchs de capitanat (cf. match.py::Player.smatchs_capitanat/
			# smatchs_capitanat_nat).
			plist[k].smatchs_capitanat = getattr(plist[k], "smatchs_capitanat", 0) + _nb_matchs_capitanat
			plist[k].smatchs_capitanat_nat = getattr(plist[k], "smatchs_capitanat_nat", 0) + _nb_matchs_capitanat_nat
			# v12.3.0 : temps de jeu -> progression. Part de minutes jouées (corrigée de l'indisponibilité RÉELLE, pas de la part de
			# minutes qui a remplacé `_availability_by_name` plus haut) -> facteur appliqué (a) au gain de valeur de la saison mis de
			# côté par stats(), (b) à la croissance d'aging() (attribut _pt_factor, remis à 1.0 juste après).
			_inj_avail_k = _injury_availability_by_name.get(plist[k].name, 1.0)
			_pt_factor = 1.0
			if playing_time.ENABLED:
				_pt_factor = potential.playtime_factor(playing_time.relative_share(plist[k], _inj_avail_k), _inj_avail_k)
			# v12.10.0 : blessure de longue durée / convalescence -> progression freinée (bien plus pour les jeunes). Appliqué APRÈS
			# playtime_factor : celui-ci est neutre (1.0) dès que la disponibilité < 70 %, donc un long blessé n'était jamais pénalisé.
			_pt_factor *= long_injuries.growth_factor(plist[k])
			# v13.3.2 : un joueur LIBRE (aucun club, donc aucun match joué cette saison) ne progresse plus : facteur 0 -> ni gain de saison
			# (apply_pending_gain), ni croissance annuelle d'aging() (potential.growth / scale_gain). Seules les baisses (âge) restent possibles.
			if plist[k].club == "Libre":  # v13.3.2
				_pt_factor = 0.0  # v13.3.2
				plist[k]._pending_gain = 0  # v13.3.2
			plist[k].apply_pending_gain(_pt_factor)
			plist[k]._pt_factor = _pt_factor
			plist[k].season_history.append({
				"saison": season_label,
				"club": plist[k].club,
				"age": plist[k].age,
				"poste": plist[k].post.nom,
				"note": plist[k].note,
				"valeur": plist[k].valeur,
				"buts": plist[k].but,
				"passes_decisives": plist[k].dpas,
				"matchs_joues": _nb_matchs,
				"matchs_capitanat": _nb_matchs_capitanat,
				"clean_sheets": plist[k].cleans if plist[k].post.zn == "Gardien" else None,
				# v12.8.0 : clean sheets EN SÉLECTION de la saison (gardien uniquement, comme "clean_sheets")
				"clean_sheets_selection": getattr(plist[k], "cleans_nat", 0) if plist[k].post.zn == "Gardien" else None,
				"pct_tacles": plist[k].tacler if plist[k].post.abrv in ("MD", "DC", "DD", "DG") else None,
				"passes_cles": plist[k].passc if plist[k].post.abrv == "M" else None,
				"cartons_jaunes": plist[k].yelcard,
				"cartons_rouges": plist[k].redcard,
				"trophees_carriere_cumules": plist[k].get_trophies(),
				# Détail match par match des buts/passes de la saison (liste vide
				# si le club n'a pas d'historique exploitable cette saison-là),
				# précalculé conjointement pour tout l'effectif du club afin que
				# la somme par match ne dépasse jamais le score réel.
				"matchs": _match_log_by_player.get(plist[k].name, []),
				"buts_selection": plist[k].but_nat,
				"passes_selection": plist[k].dpas_nat,
				"matchs_selection": _nation_match_log_by_player.get(plist[k].name, []),
				"matchs_joues_selection": _nb_matchs_nat,
				"matchs_capitanat_selection": _nb_matchs_capitanat_nat,
				# v11.3.11 : titularisations / minutes de la saison (None = pas de composition ce coup-ci)
				"titularisations": (_usage_club[plist[k].name]["starts"] if plist[k].name in _usage_club else None),
				"minutes_jouees": (_usage_club[plist[k].name]["minutes"] if plist[k].name in _usage_club else None),
				"titularisations_selection": (_usage_nat[plist[k].name]["starts"] if plist[k].name in _usage_nat else None),
				"minutes_selection": (_usage_nat[plist[k].name]["minutes"] if plist[k].name in _usage_nat else None),
				# v11.3.12 : statut de la saison (club / sélection), posé par assign_club_statuses AVANT la simulation
				# de la saison (donc valable pour toute la saison) -- historique de statut de l'onglet « Rôle & Position »
				"statut_club": getattr(plist[k], "club_status", None),  # v11.3.12
				"statut_selection": (getattr(plist[k], "nat_status", None) if plist[k].name in _selected_nation_names else None),  # v11.3.12
				# v13.9.0 : joueur du match, penaltys, buts / passes / matchs par compétition, matchs manqués (club puis sélection A)
				**season_extras.row_fields(_extras_club, plist[k].club, plist[k].name),
				**season_extras.row_fields(_extras_nat, (getattr(plist[k].nat, "nom", None) if plist[k].name in _selected_nation_names else None),
										   plist[k].name, "_selection"),
			})
			# 10.9.0 : peu de matchs joués cette saison -> baisse de valeur (avant
			# aging(), pour que pval/pclub restent cohérents avec la valeur finale).
			# v12.3.0 : on passe la disponibilité RÉELLE (blessures) -- avant : _avail_k, devenu la part de minutes, donc < 0.70 dès qu'il
			# y avait peu de temps de jeu -> le malus 10.9.0 ne se déclenchait jamais
			_loss = low_playtime_value_loss(plist[k], getattr(plist[k], "_apps_club", None),
			                                len(_club_obj.historique) if _club_obj is not None else 0,
			                                _inj_avail_k)
			if _loss > 0 and plist[k].valeur > 1:
				plist[k].valeur = max(1, round(plist[k].valeur * (1 - _loss), 2))
			plist[k].aging()
			# v12.10.0 : fait avancer d'un cran la convalescence d'une blessure longue (APRÈS aging(), qui lit _pt_factor)
			long_injuries.end_of_season(plist[k])
			# v12.3.0 : le facteur de temps de jeu ne vaut que pour la saison qui vient d'être jouée
			plist[k]._pt_factor = 1.0
			plist[k].get_trophies()

	contracts.end_of_season(plist)   # 10.9.0 : les signatures de la saison redeviennent décomptables
	# Fin de saison : on vide l'historique de chaque club maintenant qu'il a
	# été exploité ci-dessus, pour que la saison suivante reparte propre (et
	# que .historique ne grossisse pas indéfiniment sur toute une carrière
	# de simulation).
	for _c in _club_par_nom.values():
		_c.historique = []

	# Purge intelligente des retraités (audit §2.2) : `rlist` existait déjà comme
	# paramètre/retour de cette fonction (et est même déjà réinjecté dans
	# `player_list` à l'export final par run_simulation.py::export_final_records
	# et persisté aux checkpoints), mais rien ne l'alimentait jamais - `plist`
	# grossissait donc indéfiniment d'une saison à l'autre. On déplace ici tout
	# joueur retraité (fraîchement retraité cette saison, ou resté dans `plist`
	# depuis une sauvegarde antérieure à ce correctif) vers `rlist`.
	# Rien n'est perdu : season_history/get_trophies()/pval de chaque joueur
	# viennent d'être mis à jour ci-dessus, sa fiche carrière reste donc
	# complète et consultable (page joueur, futur Hall of Fame) - seul le pool
	# actif, celui trié à chaque calcul de trophée, cesse de grossir sans fin.
	newly_retired = [p for p in plist if p.club == "Retraite"]
	_seen_retired = {id(p) for p in newly_retired}
	newly_retired += [p for p in _retired_before_filter if id(p) not in _seen_retired]
	if newly_retired:
		plist = [p for p in plist if p.club != "Retraite"]
		rlist = rlist + newly_retired
	return plist, rlist, clist, best_transfert, season_awards, toty_eleven, season_injuries, season_bans, _club_match_events, _nation_match_events, best_free_transfert, _nation_squads, newly_retired

def selection_post(plist, result, nation, post, all_clubs_list, nbr):
	i = 0
	for k in range(len(plist)):
		if plist[k].nat.nom == nation.nom and plist[k].post.abrv == post.abrv and plist[k].club != "Suspendu" and plist[k].club != "Retraite" and plist[k].club != "Libre":
			if i == nbr:
				return plist[k], plist
			i += 1
	plist.append(Player(all_clubs_list[randint(1, 50)].nom, post))
	plist[len(plist)-1].nat = nation
	plist[len(plist)-1].name = name_select(nation)
	return plist[len(plist)-1], plist

def national_selection(plist, nation, result, club_list):
	national_team = []

	stricker = selection_post(plist, result, nation, post_list[0], club_list, 0)
	national_team.append(stricker[0])
	stricker_remp = selection_post(stricker[1], result, nation, post_list[0], club_list, 1)
	national_team.append(stricker_remp[0])

	left_wing = selection_post(stricker_remp[1], result, nation, post_list[2], club_list, 0)
	national_team.append(left_wing[0])
	left_wing_remp = selection_post(left_wing[1], result, nation, post_list[2], club_list, 1)
	national_team.append(left_wing_remp[0])

	right_wing = selection_post(left_wing_remp[1], result, nation, post_list[1], club_list, 0)
	national_team.append(right_wing[0])
	right_wing_remp = selection_post(right_wing[1], result, nation, post_list[1], club_list, 1)
	national_team.append(right_wing_remp[0])

	midfielder_1 = selection_post(right_wing_remp[1], result, nation, post_list[5], club_list, 0)
	national_team.append(midfielder_1[0])
	midfielder_1_remp = selection_post(midfielder_1[1], result, nation, post_list[5], club_list, 1)
	national_team.append(midfielder_1_remp[0])

	midfielder_2 = selection_post(midfielder_1_remp[1], result, nation, post_list[4], club_list, 0)
	national_team.append(midfielder_2[0])
	midfielder_2_remp = selection_post(midfielder_2[1], result, nation, post_list[4], club_list, 1)
	national_team.append(midfielder_2_remp[0])

	midfielder_3 = selection_post(midfielder_2_remp[1], result, nation, post_list[3], club_list, 0)
	national_team.append(midfielder_3[0])
	midfielder_3_remp = selection_post(midfielder_3[1], result, nation, post_list[3], club_list, 1)
	national_team.append(midfielder_3_remp[0])

	left_back = selection_post(midfielder_3_remp[1], result, nation, post_list[8], club_list, 0)
	national_team.append(left_back[0])
	left_back_remp = selection_post(left_back[1], result, nation, post_list[8], club_list, 1)
	national_team.append(left_back_remp[0])

	right_back = selection_post(left_back_remp[1], result, nation, post_list[7], club_list, 0)
	national_team.append(right_back[0])
	right_back_remp = selection_post(right_back[1], result, nation, post_list[7], club_list, 1)
	national_team.append(right_back_remp[0])

	central_back_1 = selection_post(right_back_remp[1], result, nation, post_list[6], club_list, 0)
	national_team.append(central_back_1[0])
	central_back_2 = selection_post(central_back_1[1], result, nation, post_list[6], club_list, 1)
	national_team.append(central_back_2[0])
	central_back_remp = selection_post(central_back_2[1], result, nation, post_list[6], club_list, 2)
	national_team.append(central_back_remp[0])

	goal = selection_post(central_back_remp[1], result, nation, post_list[9], club_list, 0)
	national_team.append(goal[0])
	goal_remp = selection_post(goal[1], result, nation, post_list[9], club_list, 1)
	national_team.append(goal_remp[0])
	goal_third = selection_post(goal_remp[1], result, nation, post_list[9], club_list, 2)
	national_team.append(goal_third[0])
	for selected in national_team:
		selected.csors += 1
	return national_team, goal_third[1]

def national_lineup_dict(national_team):
	"""Construit la composition d'une sélection nationale pour une finale : 11 titulaires
	(par poste) + le reste de la liste (le \"banc\"), au même format que lineup_dict
	(compositions de club) afin d'être exploitable par le générateur de rapport HTML."""
	starting_slots = {
		"BU": national_team[0], "AG": national_team[2], "AD": national_team[4],
		"MD": national_team[6], "M": national_team[8], "MO": national_team[10],
		"DG": national_team[12], "DD": national_team[14],
		"DC1": national_team[16], "DC2": national_team[17], "G": national_team[19],
	}
	starting_names = {p.name for p in starting_slots.values()}
	starting = [
		{"name": p.name, "nat": p.nat.gent, "note": p.note, "slot": slot,
		 "number": shirt_numbers.number_for(p, "nation")}   # v11.7.0
		for slot, p in starting_slots.items()
	]
	bench = [
		{"name": p.name, "post": p.post.abrv, "nat": p.nat.gent, "note": p.note,
		 "number": shirt_numbers.number_for(p, "nation")}   # v11.7.0
		for p in national_team if p.name not in starting_names
	]
	post_order = {"G": 0, "DG": 1, "DC": 2, "DD": 3, "MD": 4, "M": 5, "MO": 6, "AG": 7, "BU": 8, "AD": 9}
	bench.sort(key=lambda p: post_order.get(p["post"], 99))
	return {"starting": starting, "bench": bench}

def totc_post(plist, post, second, winner):
	plist = table_special(plist, "note")
	nbr = 0
	b = True
	i = 0
	while nbr == 0 and b == True:
		if i == len(plist):
			b = False
		elif plist[i].post.abrv == post.abrv and plist[i].name != second:
			return plist[i], plist
		i += 1
	# Filet de sécurité ultime (pour les sélections, ne devrait presque
	# plus jamais se produire depuis
	# nations.py::_fill_national_pool_with_regens, qui garantit déjà un
	# vivier minimum à chaque poste pour chaque nation) : `winner` peut
	# être un Club (compétitions de club, ex. domestic_engine.py) ou une
	# Nation (compétitions de sélections, ex. nations.py) — cette fonction
	# est PARTAGÉE entre les deux. `Player(winner.nom, post)` seul
	# fabriquait un joueur avec une nationalité TIRÉE AU HASARD
	# (Player.__init__ appelle nation_select()) et, pour une sélection,
	# `.club` réglé sur le NOM DE LA NATION elle-même (pas un vrai club) —
	# incohérent avec le `winner` qu'il est censé représenter.
	if isinstance(winner, Nation):
		filler = Player("Libre", post)
		filler.nat = winner
		filler.name = name_select(winner)
	else:
		filler = Player(winner.nom, post)
	return filler, plist

def team_of_competition_dict(plist, winner):
	"""Version structurée de teamofthcomp : retourne (onze_type_dict, joueur_de_la_competition_dict)
	exploitables par le générateur de rapport HTML."""
	stricker = totc_post(plist, post_list[0], "None", winner)
	left_wing = totc_post(plist, post_list[2], "None", winner)
	right_wing = totc_post(plist, post_list[1], "None", winner)
	midfielder_1 = totc_post(plist, post_list[5], "None", winner)
	midfielder_2 = totc_post(plist, post_list[4], "None", winner)
	midfielder_3 = totc_post(plist, post_list[3], "None", winner)
	left_back = totc_post(plist, post_list[8], "None", winner)
	right_back = totc_post(plist, post_list[7], "None", winner)
	central_back_1 = totc_post(plist, post_list[6], "None", winner)
	central_back_2 = totc_post(plist, post_list[6], central_back_1[0].name, winner)
	goal_keeper = totc_post(plist, post_list[9], "None", winner)

	plist_sorted = table_special(plist, "note")
	if plist_sorted:
		player_of_comp = plist_sorted[0]
	else:
		# Aucun joueur individuel connu pour les clubs de la compétition (cas des
		# clubs de petites ligues, non détaillés en base) : on retombe sur
		# l'attaquant de l'onze type, déjà garanti non vide par totc_post.
		player_of_comp = stricker[0]

	def _entry(slot, p):
		return {"slot": slot, "name": p.name, "club": p.club, "nat": p.nat.gent, "note": p.note}

	eleven = [
		_entry("BU", stricker[0]), _entry("AG", left_wing[0]), _entry("AD", right_wing[0]),
		_entry("MD", midfielder_1[0]), _entry("M", midfielder_2[0]), _entry("MO", midfielder_3[0]),
		_entry("DG", left_back[0]), _entry("DC1", central_back_1[0]), _entry("DC2", central_back_2[0]),
		_entry("DD", right_back[0]), _entry("G", goal_keeper[0]),
	]
	player_of_comp_dict = {
		"name": player_of_comp.name, "club": player_of_comp.club,
		"post": player_of_comp.post.nom, "nat": player_of_comp.nat.gent, "note": player_of_comp.note,
	}
	return eleven, player_of_comp_dict

def teamofthcomp(plist, comp_name, winner):
	stricker = totc_post(plist, post_list[0], "None", winner)
	left_wing = totc_post(plist, post_list[2], "None", winner)
	right_wing = totc_post(plist, post_list[1], "None", winner)
	midfielder_1 = totc_post(plist, post_list[5], "None", winner)
	midfielder_2 = totc_post(plist, post_list[4], "None", winner)
	midfielder_3 = totc_post(plist, post_list[3], "None", winner)
	left_back = totc_post(plist, post_list[8], "None", winner)
	right_back = totc_post(plist, post_list[7], "None", winner)
	central_back_1 = totc_post(plist, post_list[6], "None", winner)
	central_back_2 = totc_post(plist, post_list[6], central_back_1[0].name, winner)
	goal_keeper = totc_post(plist, post_list[9], "None", winner)
	print(f"Team Of {comp_name}:")
	print(f"{left_wing[0].name} ({left_wing[0].nat.nom}/{left_wing[0].club}) - {left_wing[0].note} / 100, {stricker[0].name} ({stricker[0].nat.nom}/{stricker[0].club}) - {stricker[0].note} / 100, {right_wing[0].name} ({right_wing[0].nat.nom}/{right_wing[0].club}) - {right_wing[0].note} / 100")
	print(f"{midfielder_1[0].name} ({midfielder_1[0].nat.nom}/{midfielder_1[0].club}) - {midfielder_1[0].note} / 100, {midfielder_2[0].name} ({midfielder_2[0].nat.nom}/{midfielder_2[0].club}) - {midfielder_2[0].note} / 100, {midfielder_3[0].name} ({midfielder_3[0].nat.nom}/{midfielder_3[0].club}) - {midfielder_3[0].note} / 100")
	print(f"{left_back[0].name} ({left_back[0].nat.nom}/{left_back[0].club}) - {left_back[0].note} / 100, {central_back_1[0].name} ({central_back_1[0].nat.nom}/{central_back_1[0].club}) - {central_back_1[0].note} / 100, {central_back_2[0].name} ({central_back_2[0].nat.nom}/{central_back_2[0].club}) - {central_back_2[0].note} / 100, {right_back[0].name} ({right_back[0].nat.nom}/{right_back[0].club}) - {right_back[0].note} / 100")
	print(f"{goal_keeper[0].name} ({goal_keeper[0].nat.nom}/{goal_keeper[0].club}) - {goal_keeper[0].note} / 100")

# v12.6.2 : + u21_clubs / u21_summary / u21_nation_summary / u21_nation_book (départs des coachs U21)
def coach_saison(clist, result, date, club_list, nation_list=None, international_comps=None,
				 u21_clubs=None, u21_summary=None, u21_nation_summary=None, u21_nation_book=None):
	"""Intersaison des entraîneurs (refonte 6.0).

	Déroulé, dans cet ordre (l'ordre compte) :
	  1. élection du Coach of the Year SUR LA SAISON QUI VIENT DE S'ACHEVER,
	     donc AVANT tout mouvement — l'ancienne version (best_coach) élisait
	     le lauréat après le mercato, et AU HASARD parmi les 2 meilleurs
	     clubs européens ;
	  2. départs (clubs et sélections) ;
	  3. embauches par les clubs puis par les sélections, dans le MÊME pool
	     de coachs libres : un coach peut donc passer club -> sélection et
	     inversement au fil des saisons ;
	  4. consolidation des mouvements pour le rapport (top 10 par niveau).

	Retourne (clist, club_list, coach_award, coach_moves, coach_sackings).

	11.1.21 : 5e élément `coach_sackings` = tous les limogeages de la saison
	(clubs puis sélections) avec leur raison, classés par niveau de l'équipe
	quittée -- affichés dans l'onglet « Négatif » de l'accueil.
	"""
	from coaches import (ensure_all, coach_of_the_year, assign_national_coaches,
						 selection_sackings, consolidate_moves, is_selection_coach,
						 record_season_history, coaches_to_sack, promote_b_coaches,
						 hire_order, copy_parent_profile)
	ensure_all(clist)
	for i in range(len(club_list)):
		if club_list[i].coach == None:
			for k in range(len(clist)):
				if clist[k].club == club_list[i].nom:
					club_list[i].coach = clist[k].name

	# --- 1. Trophée d'entraîneur de l'année (avant les mouvements) ---
	coach_award = coach_of_the_year(clist, result, date)
	print("---")
	# Historique détaillé saison par saison de chaque coach (fiche entraîneur).
	record_season_history(clist, result, international_comps)
	# v12.11.1 : la note de chaque coach évolue selon sa saison (sur-performance : hausse, sous-performance : baisse, objectif rempli : inchangée)
	import coaches as _coaches_note
	_coaches_note.evolve_coach_notes(clist, result, nation_list=nation_list, international_comps=international_comps)

	# --- 2. Départs (10.9.0 : limogeages 100 % liés aux résultats) ---
	moves = []
	# 11.1.21 : on collecte aussi la raison de chaque limogeage (clubs + sélections)
	coach_sackings = []
	for c in coaches_to_sack(clist, result, sackings=coach_sackings):
		previous = c.club
		c.transfert(club_list, 0, sacked=True)
		if c.club != previous:
			moves.append({"name": c.name, "note": c.note,
						  "nat": c.nat.gent, "from": previous, "to": "Libre",
						  "type": "Limogé"})
	for c in clist:
		c.age += 1
	moves.extend(selection_sackings(clist, nation_list, international_comps, sackings=coach_sackings))
	# v12.6.2 : les coachs U21 (U21 de club + sélections U21) peuvent maintenant être limogés sur résultats OU démissionner
	import coaches as _coaches_u21_exit
	moves.extend(_coaches_u21_exit.u21_coach_departures(
		clist, u21_clubs=u21_clubs, u21_summary=u21_summary, u21_nation_summary=u21_nation_summary,
		u21_nation_book=u21_nation_book, nation_list=nation_list, sackings=coach_sackings))
	shuffle(clist)

	# --- 2 bis. Promotion B -> A : les équipes sans coach recrutent d'abord
	# parmi les coachs de leurs équipes B (score composite) ---
	promote_b_coaches(clist, club_list, result, moves)

	# --- 3. Embauches : clubs d'abord, puis sélections (même pool) ---
	# 10.9.0 : équipe première avant équipe B (hire_order), pour qu'un coach
	# embauché par B copie style + tactique du coach de A (à l'embauche seulement).
	_order = hire_order(club_list)
	for i in _order:
		if club_list[i].coach == None:
			b = 0
			for t in range(len(clist)):
				if clist[t].club == "Libre" and b == 0:
					previous = clist[t].pc[-1] if clist[t].pc else "Libre"
					_was_selection = is_selection_coach(clist[t])
					club_list[i].coach = clist[t].name
					clist[t].club = club_list[i].nom
					clist[t].team_type = "club"
					clist[t].pc.append(club_list[i].nom)
					copy_parent_profile(clist[t], club_list[i].nom, clist, club_list)
					moves.append({"name": clist[t].name, "note": clist[t].note,
								  "nat": clist[t].nat.gent, "from": previous,
								  "to": club_list[i].nom,
								  "type": "Arrivée en club" + (" (venu d'une sélection)" if _was_selection else "")})
					if t < 50:
						print(f"{clist[t].name} est embauché par {club_list[i].nom}")
						print("↓↓↓")
					b = 1
	for i in _order:
		if club_list[i].coach == None:
			new_coach = Coach(club_list[i].nom)
			clist.append(new_coach)
			club_list[i].coach = new_coach.name
			copy_parent_profile(new_coach, club_list[i].nom, clist, club_list)

	if nation_list:
		clist, selection_moves = assign_national_coaches(clist, nation_list, Coach)
		moves.extend(selection_moves)
		# v12.6.1 : un sélectionneur par sélection U21 (les arrivées ne sont pas ajoutées aux mouvements du rapport)
		import coaches as _coaches_u21
		clist, _u21_selection_moves = _coaches_u21.assign_u21_selection_coaches(clist, nation_list, Coach)

	# --- 4. Top 10 des mouvements pour le rapport ---
	# 11.1.9 : classement par niveau de l'équipe rejointe (club ou sélection).
	_level_of = {c.nom: c.nv for c in club_list}
	if nation_list:
		_level_of.update({n.nom: n.nv for n in nation_list})
	coach_moves = consolidate_moves(moves, top_n=10, level_of=_level_of)
	# 11.1.21 : niveau de l'équipe quittée, puis tri : équipes les plus fortes d'abord
	# (limogeage le plus marquant), niveau du coach pour départager.
	for s in coach_sackings:
		s["level"] = _level_of.get(s["team"])
	coach_sackings.sort(key=lambda s: (-(s["level"] if s["level"] is not None else -1), -(s.get("note") or 0)))
	print("---")
	return clist, club_list, coach_award, coach_moves, coach_sackings

# Onze de l'année (9.12) : ordre de remplissage des postes (attaque -> défense),
# puis ordre d'affichage historique du dict "eleven" (G, DG, DC1, DC2, DD, MD,
# M, MO, AG, BU, AD). Chaque entrée : (slot, abréviation de poste, libellé).
_TOTY_SLOTS = (
	("BU", "BU", "Buteur"), ("AG", "AG", "Ailier Gauche"), ("AD", "AD", "Ailier Droit"),
	("MD", "MD", "Milieu Défensif"), ("M", "M", "Milieu"), ("MO", "MO", "Milieu Offensif"),
	("DG", "DG", "Défenseur Gauche"), ("DD", "DD", "Défenseur Droit"),
	("DC1", "DC", "Défenseur Central"), ("DC2", "DC", "Défenseur Central"),
	("G", "G", "Gardien"),
)
_TOTY_OUTPUT_ORDER = ("G", "DG", "DC1", "DC2", "DD", "MD", "M", "MO", "AG", "BU", "AD")

def teamoftheyear(plist, result, date, bo, yas, all_clubs_list, nation_match_log_by_player=None, international_comps=None):
	"""Team of the Year v2 : meilleur joueur de chaque poste au score
	composite (profil "toty"), avec seuil de note par poste et malus de
	diversité de club (un onze ne doit pas être 11 joueurs du même club).
	Règles conservées : le Ballon d'Or occupe d'office son poste (DC1 pour
	un défenseur central), le Trophée Yashin est d'office le gardien.
	Le vainqueur du Ballon d'Or et celui du Yashin sont déjà crédités
	(toty) dans balon_dor()/yashin() : seuls les 9 autres le sont ici."""
	prof = _AWARD_PROFILES["toty"]
	nation_log = nation_match_log_by_player or {}
	pool = _bo_candidate_pool(plist, result, international_comps, date)
	scores = {}
	def score_of(p):
		if p.name not in scores:
			scores[p.name] = _award_score(p, prof, all_clubs_list, result, international_comps, p.name in nation_log)
		return scores[p.name]

	picked = {"G": yas}
	used = {yas.name}
	club_count = {yas.club: 1}
	if bo.name not in used:
		bo_slot = next(slot for slot, abrv, _ in _TOTY_SLOTS if abrv == bo.post.abrv)
		picked[bo_slot] = bo
		used.add(bo.name)
		club_count[bo.club] = club_count.get(bo.club, 0) + 1

	for slot, abrv, _label in _TOTY_SLOTS:
		if slot in picked:
			continue
		cands = [p for p in pool if p.post.abrv == abrv and p.name not in used]
		if not cands:
			# Poste absent du vivier : on élargit à tout l'effectif suivi.
			cands = [p for p in plist if p.post.abrv == abrv and p.name not in used and _regen_safe(p, date)]
		if not cands:
			continue
		elig = [p for p in cands if p.note >= prof["min_note"]]
		if not elig:
			elig = sorted(cands, key=lambda p: -p.note)[:3]
		best = max(elig, key=lambda p: score_of(p) - prof["diversity"] * club_count.get(p.club, 0))
		best.toty += 1
		best.tr += 1
		picked[slot] = best
		used.add(best.name)
		club_count[best.club] = club_count.get(best.club, 0) + 1

	def fmt(slot):
		p = picked.get(slot)
		return f"{p.name}({p.club}) - {p.note} / 100" if p else "-"
	print(f"Team Of The Year {date}:")
	print(f"{fmt('AG')}, {fmt('BU')}, {fmt('AD')}")
	print(f"{fmt('MD')}, {fmt('M')}, {fmt('MO')}")
	print(f"{fmt('DG')}, {fmt('DC1')}, {fmt('DC2')}, {fmt('DD')}")
	print(f"{fmt('G')}")
	label_of = {slot: label for slot, _abrv, label in _TOTY_SLOTS}
	eleven = [
		{"poste": label_of[slot], "slot": slot, "name": picked[slot].name, "club": picked[slot].club,
		 "nat": picked[slot].nat.nom, "note": picked[slot].note}
		for slot in _TOTY_OUTPUT_ORDER if slot in picked
	]
	return plist, eleven

def puskas(plist, result, date, all_clubs_list, match_log_by_player=None, nation_match_log_by_player=None,
		   club_match_events=None, nation_match_events=None):
	"""Vainqueur du Prix Puskas à partir des VRAIS buts marqués cette saison
	(club + sélection nationale, cf. _match_log_by_player /
	_nation_match_log_by_player construits dans player_saison) : chaque
	buteur suivi est noté sur l'IMPORTANCE de son match le plus marquant
	(compétition, enjeu, marge au score — cf. _puskas_goal_importance).
	Le vainqueur est tiré par vote pondéré par cette importance parmi TOUS
	les buteurs éligibles (le but le plus important reste largement favori,
	avec une petite marge d'aléa de jury, comme les autres trophées) — sans
	classement affiché, seul le vainqueur est retenu.

	`club_match_events`/`nation_match_events` (les mêmes dicts que ceux
	exposés au rapport, cf. player_saison) permettent de retrouver la VRAIE
	minute déjà affichée sur la fiche club/nation pour ce but précis (cf.
	_match_real_minute), plutôt qu'une minute indépendante et donc
	incohérente avec le reste du rapport.

	Renvoie (winner, plist, goal_context) où goal_context est l'événement
	réel (vrai adversaire, vrai score, vraie compétition, vraie minute...)
	du but primé, à transmettre à _generate_puskas_goal pour la description."""
	candidates = []
	for p in plist:
		if p.club in ("Not_Selected", "Retraite", "Libre", "Suspendu"):
			continue
		if getattr(p, "post", None) and p.post.zn == "Gardien":
			continue
		if not _regen_safe(p, date):
			continue
		entry, importance, is_nation = _puskas_best_goal(p.name, match_log_by_player, nation_match_log_by_player)
		if entry is None:
			continue
		candidates.append((p, entry, importance, is_nation))

	if not candidates:
		# Filet de sécurité : aucun but suivi exploitable cette saison (base
		# de joueurs trop clairsemée, saison de test...) -> ancien tirage au
		# sort par club, pour ne jamais faire planter le calcul des trophées.
		club_puskas = all_clubs_list[randint(0, 50)]
		fallback_pool = [p for p in plist if p.club == club_puskas.nom and p.post.zn != "Gardien" and _regen_safe(p, date)]
		if fallback_pool:
			winner = fallback_pool[0]
		else:
			winner = Player(club_puskas.nom, post_list[randint(0, len(post_list) - 1)])
			plist.append(winner)
		winner.pk += 1
		winner.tr += 1
		print(f"Vainqueur du Prix Puskas {date} : {winner.name}, le {winner.post.nom} {winner.nat.gent}({winner.club}) - {winner.note} / 100")
		return winner, plist, None

	# v13.7.3 : PODIUM du Prix Puskas -- 3 buts de 3 joueurs différents, tirés successivement par vote pondéré. Chaque but doit être RETROUVÉ sur la fiche de son
	#           match (type d'animation, distance, minute) et ne pas être un penalty : sans fiche, il ne pourrait pas être rejoué dans le viewer ; un penalty n'est pas
	#           un but de Puskas. Le 1er est le vainqueur.
	# v13.7.4 : PLUS DE BEAUX BUTS -- pour chaque buteur, on cherche son plus beau but (cf. _puskas_style_score : retournée, corner direct, enroulé, percée en solo,
	#           frappe de loin, volée, lob...) parmi ses PUSKAS_MATCHES_PER_PLAYER matchs les plus importants (et non plus seulement le plus important), et le vote est
	#           pondéré par importance² x (1 + beauté)^PUSKAS_STYLE_POWER : le geste compte autant que l'enjeu du match, sans que le moteur de buts ne change.
	_t_start = time.time()
	_idx_cache = {}
	scored = []   # [(candidat, vrai but)]
	for cand in candidates:
		best = None
		for entry_k, importance_k, is_nation_k in _puskas_top_goal_matches(cand[0].name, match_log_by_player, nation_match_log_by_player, PUSKAS_MATCHES_PER_PLAYER):
			rg = _puskas_real_goal(nation_match_events if is_nation_k else club_match_events, entry_k.get("match_id"), entry_k.get("team"), cand[0].name, _cache=_idx_cache)
			if rg is None or rg.get("kind") == "pen":
				continue
			if best is None or (rg["beauty"], importance_k) > (best[1]["beauty"], best[0][2]):
				best = ((cand[0], entry_k, importance_k, is_nation_k), rg)
		if best:
			scored.append(best)
	podium = []   # [(candidat, vrai but)]
	pool = list(scored)
	while pool and len(podium) < 3:
		pick_, rg_ = choices(pool, weights=[(c[0][2] ** 2) * (1 + max(0.0, c[1]["beauty"])) ** PUSKAS_STYLE_POWER for c in pool], k=1)[0]
		pool = [c for c in pool if c[0][0] is not pick_[0]]
		podium.append((pick_, rg_))
	print(f"  (Puskas : {len(scored)} buteurs évalués sur {len(candidates)} en {time.time() - _t_start:.1f} s)")
	# v13.7.4 : répartition des buts évalués par type (les plus beaux d'abord) : permet de vérifier que le vote voit bien des retournées / percées / frappes de loin
	_types = {}
	for _c, _r in scored:
		_types[_r["an"]] = _types.get(_r["an"], 0) + 1
	print("  (buts évalués : " + ", ".join(f"{match_anim.ANIM_TYPES.get(k_, k_)} {n_}" for k_, n_ in sorted(_types.items(), key=lambda kv: -_PUSKAS_BEAUTY.get(kv[0], 1))[:8]) + ")")
	if not podium:
		# aucun but rejouable (fiches de match absentes) : ancien comportement, un seul vainqueur sans vrai but
		podium = [(choices(candidates, weights=[c[2] ** 2 for c in candidates], k=1)[0], None)]

	def _ctx_of(pick, rg):
		p_, entry_, importance_, is_nation_ = pick
		events_k = nation_match_events if is_nation_ else club_match_events
		ctx = dict(entry_)
		ctx["is_nation"] = is_nation_
		ctx["importance"] = importance_
		# v13.5.14 : minute réelle de la fiche de match (plus de minute fantôme)
		ctx["minute"] = _match_real_minute(events_k, entry_.get("match_id"), entry_.get("team"), p_.name)
		# v13.6.7 : VRAI BUT -- type de but (animation), distance, passeur et minute exacts du but retenu sur la fiche du match (cf. _puskas_real_goal) ;
		#           la minute du vrai but remplace la minute tirée au hasard parmi les buts du joueur dans ce match (cohérence avec la timeline).
		if rg:
			ctx["style"] = rg
			ctx["minute"] = rg["minute"]
		return ctx

	(winner_p, winner_entry, winner_importance, winner_is_nation), winner_goal = podium[0]
	winner_p.pk += 1
	winner_p.tr += 1
	print(
		f"Vainqueur du Prix Puskas {date} : {winner_p.name}, le {winner_p.post.nom} {winner_p.nat.gent}"
		f"({winner_p.club}) - but {'en sélection' if winner_is_nation else 'en club'} face à "
		f"{winner_entry.get('adversaire')} ({winner_entry.get('competition')}) - importance {winner_importance}"
	)
	goal_context = _ctx_of(*podium[0])
	if winner_goal:
		print(f"  -> but primé : {match_anim.ANIM_TYPES.get(winner_goal['an'], winner_goal['an'])} à {winner_goal['d']} m ({winner_goal['minute']}e)")
	# v13.7.3 : podium complet [(joueur, contexte du but)] -- rang 1 = vainqueur ; lu par player_saison pour construire le top 3 du trophée
	goal_context["podium"] = [(pick[0], _ctx_of(pick, rg)) for pick, rg in podium]
	for rank_k, (pick, rg) in enumerate(podium[1:], start=2):
		print(f"  {rank_k}e : {pick[0].name} ({pick[0].club}) - {match_anim.ANIM_TYPES.get(rg['an'], rg['an']) if rg else 'but'}" + (f" à {rg['d']} m" if rg else ""))
	return winner_p, plist, goal_context