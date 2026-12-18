from match import *
from table import *
import random

# Registre des clubs (avec leur historique de match à jour) ayant participé à
# une coupe nationale (any_cup) ou une coupe d'Europe (europa_cup) cette
# saison, y compris ceux éliminés dès le premier tour — pas seulement le
# vainqueur/finaliste/demi-finalistes que ces fonctions renvoient à leur
# appelant. Sans ce registre, tous les clubs éliminés avant la toute
# dernière étape voyaient leurs matchs de coupe (et donc les buts marqués
# par leurs joueurs) disparaître silencieusement, faute d'être référencés
# nulle part d'autre dans le résultat de la saison. Même principe que
# _BUYOUTS_LOG dans match.py : vidé au début de chaque europe(), lu à la fin
# (cf. saison.py) pour être exposé dans le rapport.
_CUP_PARTICIPANTS_LOG = []

# v11.6.4 : étapes des compétitions de SÉLECTIONS conservées pour le rapport (onglet « Sélections » : qualifications,
# phase de ligue de la Ligue des Nations) : [{"kind", "label", "note", "teams", "matches"}]. Vidé au début de nations.national().
# `_STAGE_NOTE` : libellé facultatif posé par l'appelant (ex. « Ligue A · Groupe B »).
STAGE_LOG = []
_STAGE_NOTE = None
_STAGE_DEPTH = 0


def _stage_label_wanted(label):
	return bool(label) and (label.endswith(" - Qualifications") or label.startswith("UEFA Nations League - Phase"))


def _staged(kind):
	"""v11.6.4 : décorateur des fonctions de mini-championnat / mini-tournoi (classic_league, group_1m, cup_4, cup_2 et la
	manche aller/retour de nations.py) : enregistre, pour les seules compétitions de sélections concernées, les équipes et
	TOUS les matchs joués pendant l'appel (via match._STAGE_TAPE). Le comportement et le résultat de la fonction sont inchangés."""
	def deco(fn):
		def wrapper(dico, *args, **kwargs):
			global _STAGE_DEPTH
			import match as _m
			if _STAGE_DEPTH > 0 or _m._STAGE_TAPE is not None:
				return fn(dico, *args, **kwargs)
			teams = [c for c in dico if c is not None]
			_STAGE_DEPTH += 1
			_m._STAGE_TAPE = []
			try:
				result = fn(dico, *args, **kwargs)
			finally:
				tape, _m._STAGE_TAPE = _m._STAGE_TAPE, None
				_STAGE_DEPTH -= 1
			label = kwargs.get("competition")
			if label is None and args and isinstance(args[0], str):
				label = args[0]
			if not label or label == "Championnat":
				label = next((getattr(c, "_competition_label", None) for c in teams if getattr(c, "_competition_label", None)), label)
			if tape and _stage_label_wanted(label):
				names = []
				for t in tape:
					for n in (t["home"], t["away"]):
						if n not in names:
							names.append(n)
				STAGE_LOG.append({"kind": kind, "label": label, "note": _STAGE_NOTE, "teams": names, "matches": tape})
			return result
		wrapper.__name__ = fn.__name__
		wrapper.__doc__ = fn.__doc__
		return wrapper
	return deco


# v12.7.0 : coupes d'Europe de clubs dont la phase de ligue / les poules portent le nom de la compétition elle-même
_EUROPE_CLUB_COMPETITIONS = ("Ligue des Champions", "Ligue Europa", "Ligue Europa Conférence")


def group_phase_tour(dico, competition):
	"""v12.7.0 : nom du « tour » des matchs d'un mini-championnat (phase de ligue / poule) selon la compétition :
	- coupes d'Europe de clubs -> « Phase de ligue » ;
	- qualifications de sélections -> « Qualifications » ;
	- tournois de sélections (Coupe du Monde, Euro, Ligue des Nations...) -> « Phase de groupes » ;
	- championnats nationaux de clubs -> None (pas de tour)."""
	if competition in _EUROPE_CLUB_COMPETITIONS:
		return "Phase de ligue"
	label = competition
	if not label or label == "Championnat":
		label = next((getattr(c, "_competition_label", None) for c in dico if c is not None and getattr(c, "_competition_label", None)), None)
	elif not any(getattr(c, "_competition_label", None) for c in dico if c is not None):
		return None   # compétition de clubs hors Europe : on ne pose rien
	if not label or label == "Championnat":
		return None
	if label in _EUROPE_CLUB_COMPETITIONS:
		return "Phase de ligue"
	if str(label).endswith(" - Qualifications"):
		return "Qualifications"
	# v12.7.0 : la Ligue des Nations a déjà « Phase de Ligue » dans son libellé de compétition
	return "Phase de ligue" if "Phase de Ligue" in str(label) else "Phase de groupes"


def tag_phase_tour(dico, starts, competition):
	"""v12.7.0 : pose group_phase_tour() sur les matchs ajoutés aux historiques depuis `starts` ({id(équipe): longueur avant})."""
	tour = group_phase_tour(dico, competition)
	if not tour:
		return
	for c in dico:
		if c is None:
			continue
		for h in c.historique[starts.get(id(c), 0):]:
			h.setdefault("tour", tour)


@_staged("league")  # v11.6.4
def classic_league(dico, competition="Championnat"):
	starts = {id(c): len(c.historique) for c in dico if c is not None}   # v12.7.0
	import match as _match_mod   # v13.5.17 : rondes du championnat (temps de saison des blessures)
	_match_mod.begin_round_robin(dico, competition)
	for k, a in _match_mod.rr_play_order(dico, competition):   # v13.5.19 : ordre du calendrier (ronde par ronde)
		dico[k].match(dico[a], competition=competition)
	tag_phase_tour(dico, starts, competition)   # v12.7.0 : « Phase de ligue » / « Phase de groupes » / « Qualifications »
	return dico

@_staged("league")  # v11.6.4
def group_1m(dico):
	import match as _match_mod   # v13.5.17 : rondes (temps de saison des blessures)
	_match_mod.begin_round_robin(dico, "Championnat", meetings=1)   # v13.5.17 : une seule rencontre
	for k, a in _match_mod.rr_play_order(dico, "Championnat", meetings=1, one_way=True):   # v13.5.19 : ordre du calendrier (ronde par ronde)
		dico[k].match(dico[a], domicile=False)  # phase de groupe : match unique, terrain neutre
	return dico

def league_phase(dico, competition="Championnat"):
	hats = []
	for k in range(4):
		hat = dico[0+k*9:9+k*9]
		random.shuffle(hat)
		hats.append(hat)
	new_dico = []
	for l in range(9):
		group = [hats[0][l], hats[1][l], hats[2][l], hats[3][l]]
		group = classic_league(group, competition=competition)
		for t in range(4):
			new_dico.append(group[t])
	return new_dico

# v12.7.0 : pose le VRAI nom du tour (« Huitième de finale », « Demi-finale », « Finale »...) sur les matchs qui viennent d'être
# joués (clés "tour" des historiques), pour que la colonne « Tour » des fiches club / nation / joueur soit juste.
# `match_ids` : matchs concernés (aller + retour pour une double confrontation) ; sans effet si `tour` est vide.
def tag_tour(teams, match_ids, tour):
	if not tour:
		return
	for t in teams:
		for h in t.historique[-3:]:
			if h.get("match_id") in match_ids:
				h["tour"] = tour

def cup_tour(dico_second, minimum, maximum, match_number, type, dico, semi, events=None, competition="Championnat", participants=None, tour=None):  # v12.7.0 : + tour
	demi_finalist = []
	import match as _match_mod
	_match_mod._CUR_TOUR[0] = tour   # v13.5.17 : tour en cours (date exacte du match)
	_match_mod._CUR_KO = match_number   # v13.5.17 : nombre de confrontations du tour (repère du temps de saison des coupes d'Europe)
	for k in range(match_number):
		team_a = dico_second[minimum+1*k]
		team_b = dico_second[maximum-1*k]
		# On récupère les VRAIS scores renvoyés par les deux appels .match()
		# (aller/retour), ainsi que le match_id que _record_match vient
		# d'attribuer à chacun (partagé entre les deux clubs de la
		# confrontation) — au lieu de tirer un score décoratif après coup
		# pour l'affichage, qui ne correspondait à rien de réellement joué.
		sc_a1, sc_b1 = team_a.match(team_b, competition=competition, knockout=True)
		match_id_aller = team_a.historique[-1]["match_id"]
		# v13.5.7 : aggregate_before -> prolongation si le cumul est à égalité après le match retour
		sc_b2, sc_a2 = team_b.match(team_a, competition=competition, knockout=True, aggregate_before=(sc_b1, sc_a1))
		match_id_retour = team_b.historique[-1]["match_id"]
		score_text = f"{sc_a1}-{sc_b1}, {sc_b2}-{sc_a2}"
		match_ids = [match_id_aller, match_id_retour]
		# v12.7.0 : nom du tour posé sur l'aller et le retour (None pour les coupes d'Europe : pas de « tour » à partir des poules)
		tag_tour([team_a, team_b], match_ids, tour)
		if participants is not None:
			# Les deux équipes de la confrontation (y compris l'éliminée, dont
			# c'est ici le DERNIER match connu de cette coupe) sont
			# enregistrées avant que le perdant ne soit abandonné plus bas.
			participants[team_a.nom] = team_a
			participants[team_b.nom] = team_b
		# BUGFIX : le vainqueur d'une double confrontation aller-retour doit se
		# décider sur le score CUMULÉ des deux manches (agg_a vs agg_b), pas sur
		# le nombre de points de championnat (3 victoire / 1 nul / 0 défaite)
		# engrangés par .match() sur chaque manche prise isolément. Avec
		# l'ancienne comparaison ".point", un club qui gagne l'aller 4-2 puis
		# perd le retour 2-3 (6 buts marqués contre 5 sur l'ensemble du
		# double-match, donc qualifié dans les règles de l'UEFA) recevait 3
		# points pour chaque manche gagnée par chaque équipe (3 partout) : la
		# confrontation partait alors à une séance de tirs au but 100% aléatoire
		# au lieu de qualifier le club en tête au score cumulé — c'est
		# exactement le cas "PSG-Napoli" observé. Inversement, ".point" n'est
		# JAMAIS remis à zéro entre deux tours de cette même coupe (dico_recre()
		# n'est appelé qu'une fois tout au début, puis juste avant la finale) :
		# il pouvait donc contenir des points hérités d'un tour précédent, ce
		# qui pouvait aussi masquer un vrai nul agrégé (pas de tirs au but alors
		# qu'il aurait dû y en avoir) si ce reliquat suffisait à départager les
		# deux clubs sur ".point". Comparer directement agg_a/agg_b élimine les
		# deux problèmes d'un coup, sans dépendre de ".point".
		agg_a = sc_a1 + sc_a2
		agg_b = sc_b1 + sc_b2
		if agg_a > agg_b:
			demi_finalist.append(team_b)
			dico[maximum-1*k] = None
			if type == 1:
				print(f"{team_a.nom} élimine {team_b.nom}, {score_text}")
			if events is not None:
				events.append({
					"winner": team_a.nom,
					"loser": team_b.nom,
					"score": score_text,
					"penalties": False,
					"match_ids": match_ids,
				})
		elif agg_a < agg_b:
			demi_finalist.append(team_a)
			dico[minimum+1*k] = None
			if type == 1:
				print(f"{team_a.nom} est éliminé par {team_b.nom}, {score_text}")
			if events is not None:
				events.append({
					"winner": team_b.nom,
					"loser": team_a.nom,
					"score": score_text,
					"penalties": False,
					"match_ids": match_ids,
				})
		else:
			penalty, pen_b, pen_a, pen_attempts = team_b.penalty(team_a)
			if penalty == 1:
				# team_b l'emporte
				pen_win, pen_lose = pen_b, pen_a
				penalty_score_txt = f"{pen_win}-{pen_lose}"
				demi_finalist.append(team_a)
				dico[minimum+1*k] = None
				if type == 1:
					print(f"{team_a.nom} est éliminé par {team_b.nom}, {score_text} ({penalty_score_txt} aux tirs au but)")
				if events is not None:
					events.append({
						"winner": team_b.nom,
						"loser": team_a.nom,
						"score": score_text,
						"penalties": True,
						"penalty_score": penalty_score_txt,
						"penalty_winner_score": pen_win,
						"penalty_loser_score": pen_lose,
						"penalty_attempts": pen_attempts,
						"match_ids": match_ids,
					})
			else:
				# team_a l'emporte
				pen_win, pen_lose = pen_a, pen_b
				penalty_score_txt = f"{pen_win}-{pen_lose}"
				demi_finalist.append(team_b)
				dico[maximum-1*k] = None
				if type == 1:
					print(f"{team_a.nom} élimine {team_b.nom}, {score_text} ({penalty_score_txt} aux tirs au but)")
				if events is not None:
					events.append({
						"winner": team_a.nom,
						"loser": team_b.nom,
						"score": score_text,
						"penalties": True,
						"penalty_score": penalty_score_txt,
						"penalty_winner_score": pen_win,
						"penalty_loser_score": pen_lose,
						"penalty_attempts": pen_attempts,
						"match_ids": match_ids,
					})
	return dico_second, demi_finalist

def cup_tour_single(dico_second, minimum, maximum, match_number, type, dico, semi, events=None, competition="Championnat", participants=None, tour=None):  # v12.7.0 : + tour
	"""Version \"tournoi international\" de cup_tour() : chaque confrontation se
	joue EN UN SEUL MATCH (terrain neutre, tirs au but en cas d'égalité),
	comme un vrai tour à élimination directe de Coupe du Monde/Euro/Copa
	América/CAN/Coupe d'Asie/Ligue des Nations — par opposition à cup_tour()
	(deux manches aller-retour), pensée pour les coupes de club. Réutilisée
	par cup_32/cup_16/cup_8 (nations.py) une fois qu'elles ne servent plus
	qu'aux compétitions de sélections."""
	demi_finalist = []
	import match as _match_mod   # v13.5.17
	_match_mod._CUR_TOUR[0] = tour   # v13.5.17 : tour en cours (date exacte du match de sélection)
	for k in range(match_number):
		team_a = dico_second[minimum+1*k]
		team_b = dico_second[maximum-1*k]
		sc_a, sc_b = team_a.match(team_b, domicile=False, competition=competition, knockout=True)
		match_id = team_a.historique[-1]["match_id"]
		penalties = False
		# v12.7.0 : nom du tour posé sur le match (tournois de sélections)
		tag_tour([team_a, team_b], [match_id], tour)
		# Comparaison sur le score DE CE MATCH (sc_a/sc_b), pas sur .point :
		# .point est un compteur cumulatif utilisé pour les classements de
		# championnat, qui continue d'augmenter d'un tour à l'autre sur ces
		# mêmes objets (cf. _advance()) — l'utiliser ici aurait comparé le
		# total de points accumulés sur TOUT le parcours dans le tournoi
		# (tours précédents inclus) plutôt que le résultat du match en cours.
		if sc_a > sc_b:
			winner, loser = team_a, team_b
		elif sc_a < sc_b:
			winner, loser = team_b, team_a
		else:
			penalty, pen_b, pen_a, pen_attempts = team_b.penalty(team_a)
			# penalty==1 <=> le "self" de l'appel (team_b) l'emporte (cf.
			# penalty() dans match.py : winner=1 signifie self, ici team_b).
			winner, loser = (team_b, team_a) if penalty == 1 else (team_a, team_b)
			penalties = True
			pen_win, pen_lose = (pen_b, pen_a) if penalty == 1 else (pen_a, pen_b)
			penalty_score_txt = f"{pen_win}-{pen_lose}"
		score_text = f"{sc_a}-{sc_b}"
		if participants is not None:
			# Les deux équipes (y compris l'éliminée, dont c'est ici le
			# DERNIER match connu de cette compétition) sont enregistrées
			# avant que le perdant ne soit abandonné plus bas — même principe
			# que cup_tour(), qui alimente déjà _CUP_PARTICIPANTS_LOG pour
			# les coupes de club.
			participants[team_a.nom] = team_a
			participants[team_b.nom] = team_b
		if winner is team_a:
			demi_finalist.append(team_b)
			dico[maximum-1*k] = None
		else:
			demi_finalist.append(team_a)
			dico[minimum+1*k] = None
		if type == 1:
			suffix = f" ({penalty_score_txt} aux tirs au but)" if penalties else ""
			print(f"{winner.nom} élimine {loser.nom}, {score_text}{suffix}")
		if events is not None:
			event = {
				"winner": winner.nom,
				"loser": loser.nom,
				"score": score_text,
				"penalties": penalties,
				"match_ids": [match_id],
			}
			if penalties:
				event["penalty_score"] = penalty_score_txt
				event["penalty_winner_score"] = pen_win
				event["penalty_loser_score"] = pen_lose
				event["penalty_attempts"] = pen_attempts
			events.append(event)
	return dico_second, demi_finalist


def europa_cup(dico, competition="Coupe d'Europe"):
	dico = dico[0:24]
	dico_second = dico_recre(dico)
	detail = {"playoffs": [], "huitiemes": [], "quarts": [], "demi": []}
	all_participants = {t.nom: t for t in dico_second}
	print("Play-Off :")
	dico_second, _ = cup_tour(dico_second, 8, 23, 8, 1, dico, 0, events=detail["playoffs"], competition=competition, participants=all_participants, tour="Play-off")  # v12.7.0 : tour affiché dans les onglets Matchs
	# On garde les objets qui viennent RÉELLEMENT de jouer (avec leur
	# historique à jour), au lieu de les recloner à vide depuis `dico` —
	# sinon les buts de ce tour disparaissent silencieusement, comme s'ils
	# n'avaient jamais existé pour aucun joueur. `dico` est une COPIE
	# séparée (pas un alias de dico_second), car cup_tour() a besoin des
	# deux listes indépendantes pour marquer les perdants correctement.
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Huitième de finale :")
	dico_second, _ = cup_tour(dico_second, 0, 15, 8, 1, dico, 0, events=detail["huitiemes"], competition=competition, participants=all_participants, tour="Huitième de finale")  # v12.7.0
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Quarts de finale :")
	dico_second, _ = cup_tour(dico_second, 0, 7, 4, 1, dico, 0, events=detail["quarts"], competition=competition, participants=all_participants, tour="Quart de finale")  # v12.7.0
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Demi finales :")
	dico_second, demi_finalist = cup_tour(dico_second, 0, 3, 2, 1, dico, 1, events=detail["demi"], competition=competition, participants=all_participants, tour="Demi-finale")  # v12.7.0
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Finale :")
	# BUGFIX : sans ce dico_recre, les deux finalistes arrivent en finale avec
	# le .point qu'ils avaient à l'issue de la demi-finale (aller-retour) au
	# lieu de repartir à 0. Le comparatif "dico[1].point > dico[0].point"
	# juste en dessous se fait alors sur un total contaminé par la demi, et
	# peut désigner un vainqueur différent du score réel de la finale (celui
	# affiché dans la fiche du club). dico_recre() réinitialise .point à 0
	# tout en conservant l'historique déjà joué cette saison.
	dico = dico_recre(dico)
	# La finale est un VRAI match (aller simple, terrain neutre), comme les
	# autres tours (cup_tour) — pas une simple séance de penalty sèche avec un
	# score décoratif inventé après coup. Sans ça, aucun but de finale n'était
	# jamais réellement marqué (ni comptabilisé pour aucun joueur).
	sc0, sc1 = dico[1].match(dico[0], domicile=False, competition=f"{competition} - Finale", knockout=True)
	# match_id de la finale (partagé entre les deux finalistes) : conservé
	# dans detail["finale"] plus bas pour que le rapport puisse retrouver les
	# vrais buteurs de ce match précis (cf. report_generator.py::
	# _teams_scorers_html), au lieu d'une finale sans aucun buteur affiché.
	finale_match_id = dico[1].historique[-1]["match_id"]
	tag_tour([dico[0], dico[1]], [finale_match_id], "Finale")   # v12.7.0
	all_participants[dico[0].nom] = dico[0]
	all_participants[dico[1].nom] = dico[1]
	_CUP_PARTICIPANTS_LOG.extend(all_participants.values())
	if dico[1].point > dico[0].point:
		winner, loser, score_txt, penalties = dico[1], dico[0], f"{sc0}-{sc1}", False
	elif dico[1].point < dico[0].point:
		winner, loser, score_txt, penalties = dico[0], dico[1], f"{sc1}-{sc0}", False
	else:
		penalty, pen0, pen1, pen_attempts = dico[0].penalty(dico[1])
		if penalty == 1:
			winner, loser = dico[0], dico[1]
			pen_win, pen_lose = pen0, pen1
		else:
			winner, loser = dico[1], dico[0]
			pen_win, pen_lose = pen1, pen0
		penalty_score_txt = f"{pen_win}-{pen_lose}"
		# Le vrai score du match nul (sc0-sc1, forcément à égalité ici
		# puisqu'on arrive dans cette branche) — plus de score inventé par
		# un second appel à score_null() qui écrasait le vrai résultat.
		score_txt, penalties = f"{sc0}-{sc1}", True
	if penalties:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt} ({penalty_score_txt} aux tirs au but)")
	else:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt}")
	print(f"{winner.nom} est le vainqueur")
	detail["finale"] = {"champion": winner.nom, "finaliste": loser.nom, "score": score_txt, "penalties": penalties,
						"match_ids": [finale_match_id]}
	if penalties:
		detail["finale"]["penalty_score"] = penalty_score_txt
		detail["finale"]["penalty_winner_score"] = pen_win
		detail["finale"]["penalty_loser_score"] = pen_lose
		detail["finale"]["penalty_attempts"] = pen_attempts
	return winner, loser, demi_finalist[0], demi_finalist[1], detail

def last_match(club1, club2, competition="Barrage", track=False, detail=None):
	# v11.6.2 : `detail` (dict, optionnel) est rempli comme detail["finale"] des coupes d'Europe (champion, finaliste, score,
	# tirs au but, match_ids) : sert à la fiche de la Supercoupe d'Europe. Sans `detail`, comportement inchangé.
	# track=True : enregistre les DEUX clubs dans _CUP_PARTICIPANTS_LOG. Les
	# clones créés ici sont jetables : sans ce suivi, seul le clone GAGNANT
	# (renvoyé, donc conservé par l'appelant) gardait le match dans son
	# historique — le perdant, lui, n'avait aucune trace du match sur sa
	# fiche club. Désactivé par défaut pour ne pas changer le comportement
	# des barrages de promotion/relégation nationaux (nombreux appelants).
	dico = [club1, club2]
	dico[0] = Club(dico[0].nom, dico[0].get_atq(), dico[0].get_def())
	dico[1] = Club(dico[1].nom, dico[1].get_atq(), dico[1].get_def())
	sc0, sc1 = dico[0].match(dico[1], domicile=False, competition=competition, knockout=True)  # decider : match unique, terrain neutre
	if track:
		_CUP_PARTICIPANTS_LOG.extend(dico)
	
	if dico[0].point > dico[1].point:
		winner = dico[0]
	elif dico[0].point < dico[1].point:
		winner = dico[1]
	else:
		# v11.6.2 : séance appelée sur dico[0] (comme dans europa_cup) : penalty == 1 <=> dico[0] gagne. Avant, elle était
		# appelée sur dico[1] alors que 1 désignait dico[0] : le vainqueur était l'équipe qui avait perdu la séance.
		penalty, pen0, pen1, pen_attempts = dico[0].penalty(dico[1])
		if penalty == 1:
			winner = dico[0]
		else:
			winner = dico[1]
		penalties_played = (pen0, pen1, pen_attempts)

	# v11.6.2 : détail du match (fiche Supercoupe d'Europe)
	if detail is not None:
		loser = dico[1] if winner is dico[0] else dico[0]
		win_goals, lose_goals = (sc0, sc1) if winner is dico[0] else (sc1, sc0)
		detail["champion"], detail["finaliste"] = winner.nom, loser.nom
		finale = {"champion": winner.nom, "finaliste": loser.nom, "score": f"{win_goals}-{lose_goals}", "penalties": False,
				  "match_ids": [dico[0].historique[-1]["match_id"]]}
		if dico[0].point == dico[1].point:
			pen_w, pen_l = (penalties_played[0], penalties_played[1]) if winner is dico[0] else (penalties_played[1], penalties_played[0])
			finale.update({"penalties": True, "penalty_score": f"{pen_w}-{pen_l}", "penalty_winner_score": pen_w,
						   "penalty_loser_score": pen_l, "penalty_attempts": penalties_played[2]})
		detail["finale"] = finale

	print(recit_match(dico[0].nom, dico[1].nom, sc0, sc1, contexte="ce barrage décisif"))
	return winner

def jpl_league(dico):
	title_run = []
	for i in range(6):
		title_run.append(Club(dico[i].nom, dico[i].get_atq(), dico[i].get_def()))
	relegation_run = []
	for l in range(4):
		relegation_run.append(Club(dico[l+12].nom, dico[l+12].get_atq(), dico[l+12].get_def()))
	title_run = table_league(classic_league(title_run))
	relegation_run = table_league(classic_league(relegation_run))
	new_dico = []
	for k in range(6):
		new_dico.append(title_run[k])
	for t in range(6):
		new_dico.append(dico[t+6])
	for z in range(4):
		new_dico.append(relegation_run[z])
	return new_dico

def ba_league(dico):
	title_run = []
	for i in range(6):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(6):
		relegation_run.append(dico[l+6])
	title_run = table_league(classic_league(title_run))
	relegation_run = table_league(classic_league(relegation_run))
	new_dico = []
	for k in range(6):
		new_dico.append(title_run[k])
	for z in range(6):
		new_dico.append(relegation_run[z])
	return new_dico

@_staged("cup")  # v11.6.4
def cup_4(dico, competition="Championnat", participants=None):
	dico = dico[0:4]
	dico_second = dico_recre(dico)
	print("Demi finales :")
	dico_second, demi_finalist = cup_tour(dico_second, 0, 3, 2, 1, dico, 1, competition=competition, participants=participants, tour="Demi-finale")  # v12.7.0
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Finale :")
	import match as _match_mod; _match_mod._CUR_TOUR[0] = "Finale"   # v13.5.18 : la finale héritait du tour précédent (même date que la demi-finale)
	sc0, sc1 = dico[1].match(dico[0], domicile=False, competition=competition, knockout=True)
	# v12.7.0 : tour « Finale » posé sur le match
	tag_tour([dico[0], dico[1]], [dico[1].historique[-1]["match_id"]], "Finale")
	if participants is not None:
		participants[dico[0].nom] = dico[0]
		participants[dico[1].nom] = dico[1]
	# Comparaison sur le score DE CE MATCH (sc0/sc1), pas sur .point : voir
	# la note équivalente dans cup_tour_single.
	if sc0 > sc1:
		winner, loser, score_txt, penalties = dico[1], dico[0], f"{sc0}-{sc1}", False
	elif sc0 < sc1:
		winner, loser, score_txt, penalties = dico[0], dico[1], f"{sc1}-{sc0}", False
	else:
		penalty, pen0, pen1, pen_attempts = dico[0].penalty(dico[1])
		winner, loser = (dico[0], dico[1]) if penalty == 1 else (dico[1], dico[0])
		pen_win, pen_lose = (pen0, pen1) if penalty == 1 else (pen1, pen0)
		score_txt, penalties = f"{sc0}-{sc1}", True
	if penalties:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt} ({pen_win}-{pen_lose} aux tirs au but)")
	else:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt}")
	return winner, loser, demi_finalist[0], demi_finalist[1]

@_staged("cup")  # v11.6.4
def cup_2(dico, competition="Championnat", participants=None):
	dico = dico[0:2]
	dico = dico_recre(dico)
	print("↓↓↓")
	print("Finale :")
	import match as _match_mod; _match_mod._CUR_TOUR[0] = "Finale"   # v13.5.18 : la finale héritait du tour précédent (même date que la demi-finale)
	sc0, sc1 = dico[1].match(dico[0], domicile=False, competition=competition, knockout=True)
	# v12.7.0 : tour « Finale » posé sur le match
	tag_tour([dico[0], dico[1]], [dico[1].historique[-1]["match_id"]], "Finale")
	if participants is not None:
		participants[dico[0].nom] = dico[0]
		participants[dico[1].nom] = dico[1]
	if sc0 > sc1:
		winner, loser, score_txt, penalties = dico[1], dico[0], f"{sc0}-{sc1}", False
	elif sc0 < sc1:
		winner, loser, score_txt, penalties = dico[0], dico[1], f"{sc1}-{sc0}", False
	else:
		penalty, pen0, pen1, pen_attempts = dico[0].penalty(dico[1])
		winner, loser = (dico[0], dico[1]) if penalty == 1 else (dico[1], dico[0])
		pen_win, pen_lose = (pen0, pen1) if penalty == 1 else (pen1, pen0)
		score_txt, penalties = f"{sc0}-{sc1}", True
	if penalties:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt} ({pen_win}-{pen_lose} aux tirs au but)")
	else:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt}")
	return winner, loser

def cup_32(dico, rounds=None, competition="Sélection nationale", participants=None):
	dico = dico[0:32]
	dico_second = dico_recre(dico)
	print("Seizième de finale :")
	seizieme_events = [] if rounds is not None else None
	dico_second, _ = cup_tour_single(dico_second, 0, 31, 16, 1, dico, 0, events=seizieme_events, competition=competition, participants=participants, tour="Seizième de finale")  # v12.7.0
	if rounds is not None:
		rounds["seizieme"] = seizieme_events
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Huitième de finale :")
	huitieme_events = [] if rounds is not None else None
	dico_second, _ = cup_tour_single(dico_second, 0, 15, 8, 1, dico, 0, events=huitieme_events, competition=competition, participants=participants, tour="Huitième de finale")  # v12.7.0
	if rounds is not None:
		rounds["huitiemes"] = huitieme_events
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Quarts de finale :")
	quarts_events = [] if rounds is not None else None
	dico_second, _ = cup_tour_single(dico_second, 0, 7, 4, 1, dico, 0, events=quarts_events, competition=competition, participants=participants, tour="Quart de finale")  # v12.7.0
	if rounds is not None:
		rounds["quarts"] = quarts_events
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Demi finales :")
	demi_events = [] if rounds is not None else None
	dico_second, demi_finalist = cup_tour_single(dico_second, 0, 3, 2, 1, dico, 1, events=demi_events, competition=competition, participants=participants, tour="Demi-finale")  # v12.7.0
	if rounds is not None:
		rounds["demi"] = demi_events
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Finale :")
	# La finale est un VRAI match (aller simple, terrain neutre), comme les
	# autres tours (cup_tour_single) — pas une simple séance de penalty sèche
	# avec un score décoratif inventé après coup. Sans ça, aucun but de
	# finale n'était jamais réellement marqué (ni comptabilisé pour aucun
	# joueur).
	import match as _match_mod; _match_mod._CUR_TOUR[0] = "Finale"   # v13.5.18 : la finale héritait du tour précédent (même date que la demi-finale)
	sc0, sc1 = dico[1].match(dico[0], domicile=False, competition=competition, knockout=True)
	# v12.7.0 : tour « Finale » posé sur le match
	tag_tour([dico[0], dico[1]], [dico[1].historique[-1]["match_id"]], "Finale")
	# match_id de la finale (cf. europa_cup ci-dessus pour la même logique) :
	# conservé dans rounds["finale"] plus bas pour afficher les vrais
	# buteurs de la finale dans le rapport.
	finale_match_id = dico[1].historique[-1]["match_id"]
	if participants is not None:
		participants[dico[0].nom] = dico[0]
		participants[dico[1].nom] = dico[1]
	# Comparaison sur le score DE CE MATCH (sc0/sc1), pas sur .point : voir
	# la note équivalente dans cup_tour_single ci-dessus.
	if sc0 > sc1:
		winner, loser, score_txt, penalties = dico[1], dico[0], f"{sc0}-{sc1}", False
	elif sc0 < sc1:
		winner, loser, score_txt, penalties = dico[0], dico[1], f"{sc1}-{sc0}", False
	else:
		penalty, pen0, pen1, pen_attempts = dico[0].penalty(dico[1])
		if penalty == 1:
			winner, loser = dico[0], dico[1]
			pen_win, pen_lose = pen0, pen1
		else:
			winner, loser = dico[1], dico[0]
			pen_win, pen_lose = pen1, pen0
		penalty_score_txt = f"{pen_win}-{pen_lose}"
		score_txt, penalties = f"{sc0}-{sc1}", True
	if penalties:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt} ({penalty_score_txt} aux tirs au but)")
	else:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt}")
	print(f"{winner.nom} est le vainqueur")
	if rounds is not None:
		rounds["finale"] = {"champion": winner.nom, "finaliste": loser.nom, "score": score_txt, "penalties": penalties,
							"match_ids": [finale_match_id]}
		if penalties:
			rounds["finale"]["penalty_score"] = penalty_score_txt
			rounds["finale"]["penalty_winner_score"] = pen_win
			rounds["finale"]["penalty_loser_score"] = pen_lose
			rounds["finale"]["penalty_attempts"] = pen_attempts
	return winner, loser, demi_finalist[0], demi_finalist[1]

def cup_16(dico, rounds=None, competition="Sélection nationale", participants=None):
	dico = dico[0:16]
	dico_second = dico_recre(dico)
	print("Huitième de finale :")
	huitieme_events = [] if rounds is not None else None
	dico_second, _ = cup_tour_single(dico_second, 0, 15, 8, 1, dico, 0, events=huitieme_events, competition=competition, participants=participants, tour="Huitième de finale")  # v12.7.0
	if rounds is not None:
		rounds["huitiemes"] = huitieme_events
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Quarts de finale :")
	quarts_events = [] if rounds is not None else None
	dico_second, _ = cup_tour_single(dico_second, 0, 7, 4, 1, dico, 0, events=quarts_events, competition=competition, participants=participants, tour="Quart de finale")  # v12.7.0
	if rounds is not None:
		rounds["quarts"] = quarts_events
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Demi finales :")
	demi_events = [] if rounds is not None else None
	dico_second, demi_finalist = cup_tour_single(dico_second, 0, 3, 2, 1, dico, 1, events=demi_events, competition=competition, participants=participants, tour="Demi-finale")  # v12.7.0
	if rounds is not None:
		rounds["demi"] = demi_events
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Finale :")
	# La finale est un VRAI match (aller simple, terrain neutre), comme les
	# autres tours (cup_tour_single) — pas une simple séance de penalty sèche
	# avec un score décoratif inventé après coup. Sans ça, aucun but de
	# finale n'était jamais réellement marqué (ni comptabilisé pour aucun
	# joueur).
	import match as _match_mod; _match_mod._CUR_TOUR[0] = "Finale"   # v13.5.18 : la finale héritait du tour précédent (même date que la demi-finale)
	sc0, sc1 = dico[1].match(dico[0], domicile=False, competition=competition, knockout=True)
	# v12.7.0 : tour « Finale » posé sur le match
	tag_tour([dico[0], dico[1]], [dico[1].historique[-1]["match_id"]], "Finale")
	# match_id de la finale (cf. europa_cup ci-dessus pour la même logique) :
	# conservé dans rounds["finale"] plus bas pour afficher les vrais
	# buteurs de la finale dans le rapport.
	finale_match_id = dico[1].historique[-1]["match_id"]
	if participants is not None:
		participants[dico[0].nom] = dico[0]
		participants[dico[1].nom] = dico[1]
	# Comparaison sur le score DE CE MATCH (sc0/sc1), pas sur .point : voir
	# la note équivalente dans cup_tour_single ci-dessus.
	if sc0 > sc1:
		winner, loser, score_txt, penalties = dico[1], dico[0], f"{sc0}-{sc1}", False
	elif sc0 < sc1:
		winner, loser, score_txt, penalties = dico[0], dico[1], f"{sc1}-{sc0}", False
	else:
		penalty, pen0, pen1, pen_attempts = dico[0].penalty(dico[1])
		if penalty == 1:
			winner, loser = dico[0], dico[1]
			pen_win, pen_lose = pen0, pen1
		else:
			winner, loser = dico[1], dico[0]
			pen_win, pen_lose = pen1, pen0
		penalty_score_txt = f"{pen_win}-{pen_lose}"
		score_txt, penalties = f"{sc0}-{sc1}", True
	if penalties:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt} ({penalty_score_txt} aux tirs au but)")
	else:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt}")
	print(f"{winner.nom} est le vainqueur")
	if rounds is not None:
		rounds["finale"] = {"champion": winner.nom, "finaliste": loser.nom, "score": score_txt, "penalties": penalties,
							"match_ids": [finale_match_id]}
		if penalties:
			rounds["finale"]["penalty_score"] = penalty_score_txt
			rounds["finale"]["penalty_winner_score"] = pen_win
			rounds["finale"]["penalty_loser_score"] = pen_lose
			rounds["finale"]["penalty_attempts"] = pen_attempts
	return winner, loser, demi_finalist[0], demi_finalist[1]

def cup_8(dico, rounds=None, competition="Sélection nationale", participants=None):
	dico = dico[0:8]
	dico_second = dico_recre(dico)
	print("Quarts de finale :")
	quarts_events = [] if rounds is not None else None
	dico_second, _ = cup_tour_single(dico_second, 0, 7, 4, 1, dico, 0, events=quarts_events, competition=competition, participants=participants, tour="Quart de finale")  # v12.7.0
	if rounds is not None:
		rounds["quarts"] = quarts_events
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Demi finales :")
	demi_events = [] if rounds is not None else None
	dico_second, demi_finalist = cup_tour_single(dico_second, 0, 3, 2, 1, dico, 1, events=demi_events, competition=competition, participants=participants, tour="Demi-finale")  # v12.7.0
	if rounds is not None:
		rounds["demi"] = demi_events
	dico_second = [dico_second[i] for i in range(len(dico)) if dico[i] is not None]
	dico = list(dico_second)
	print("↓↓↓")
	print("Finale :")
	# La finale est un VRAI match (aller simple, terrain neutre), comme les
	# autres tours (cup_tour_single) — pas une simple séance de penalty sèche
	# avec un score décoratif inventé après coup. Sans ça, aucun but de
	# finale n'était jamais réellement marqué (ni comptabilisé pour aucun
	# joueur).
	import match as _match_mod; _match_mod._CUR_TOUR[0] = "Finale"   # v13.5.18 : la finale héritait du tour précédent (même date que la demi-finale)
	sc0, sc1 = dico[1].match(dico[0], domicile=False, competition=competition, knockout=True)
	# v12.7.0 : tour « Finale » posé sur le match
	tag_tour([dico[0], dico[1]], [dico[1].historique[-1]["match_id"]], "Finale")
	# match_id de la finale (cf. europa_cup ci-dessus pour la même logique) :
	# conservé dans rounds["finale"] plus bas pour afficher les vrais
	# buteurs de la finale dans le rapport.
	finale_match_id = dico[1].historique[-1]["match_id"]
	if participants is not None:
		participants[dico[0].nom] = dico[0]
		participants[dico[1].nom] = dico[1]
	# Comparaison sur le score DE CE MATCH (sc0/sc1), pas sur .point : voir
	# la note équivalente dans cup_tour_single ci-dessus.
	if sc0 > sc1:
		winner, loser, score_txt, penalties = dico[1], dico[0], f"{sc0}-{sc1}", False
	elif sc0 < sc1:
		winner, loser, score_txt, penalties = dico[0], dico[1], f"{sc1}-{sc0}", False
	else:
		penalty, pen0, pen1, pen_attempts = dico[0].penalty(dico[1])
		if penalty == 1:
			winner, loser = dico[0], dico[1]
			pen_win, pen_lose = pen0, pen1
		else:
			winner, loser = dico[1], dico[0]
			pen_win, pen_lose = pen1, pen0
		penalty_score_txt = f"{pen_win}-{pen_lose}"
		score_txt, penalties = f"{sc0}-{sc1}", True
	if penalties:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt} ({penalty_score_txt} aux tirs au but)")
	else:
		print(f"{winner.nom} élimine {loser.nom}, {score_txt}")
	print(f"{winner.nom} est le vainqueur")
	if rounds is not None:
		rounds["finale"] = {"champion": winner.nom, "finaliste": loser.nom, "score": score_txt, "penalties": penalties,
							"match_ids": [finale_match_id]}
		if penalties:
			rounds["finale"]["penalty_score"] = penalty_score_txt
			rounds["finale"]["penalty_winner_score"] = pen_win
			rounds["finale"]["penalty_loser_score"] = pen_lose
			rounds["finale"]["penalty_attempts"] = pen_attempts
	return winner, loser, demi_finalist[0], demi_finalist[1]

def persha_liha(dico):
	all_groups = []
	for l in range(2):
		group = []
		for i in range(10):
			group.append(dico[i*2 + l])
		all_groups.append(group)
	group_a = table_league(classic_league(all_groups[0]))
	group_b = table_league(classic_league(all_groups[1]))
	title_run = []
	relegation_run = []
	for k in range(5):
		title_run.append(group_a[k])
		title_run.append(group_b[k])
	for o in range(5):
		relegation_run.append(group_a[o + 5])
		relegation_run.append(group_b[o + 5])
	title_run = table_league(group_1m(title_run))
	relegation_run = table_league(group_1m(relegation_run))
	new_dico = []
	for k in range(10):
		new_dico.append(title_run[k])
	for z in range(10):
		new_dico.append(relegation_run[z])
	return new_dico

def tch_league(dico):
	title_run = []
	for i in range(6):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(6):
		relegation_run.append(dico[l+10])
	title_run = table_league(group_1m(title_run))
	relegation_run = table_league(group_1m(relegation_run))
	new_dico = []
	for k in range(6):
		new_dico.append(title_run[k])
	for p in range(4):
		new_dico.append(dico[p+6])
	for z in range(6):
		new_dico.append(relegation_run[z])
	return new_dico

def super_league(dico):
	title_run = []
	for i in range(6):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(8):
		relegation_run.append(dico[l+6])
	title_run = table_league(classic_league(title_run))
	relegation_run = table_league(group_1m(relegation_run))
	new_dico = []
	for k in range(6):
		new_dico.append(title_run[k])
	for z in range(8):
		new_dico.append(relegation_run[z])
	return new_dico

def super_league2(dico):
	all_groups = []
	for l in range(2):
		group = []
		for i in range(10):
			group.append(dico[i*2 + l])
		all_groups.append(group)
	group_a = table_league(classic_league(all_groups[0]))
	group_b = table_league(classic_league(all_groups[1]))
	title_run_a = []
	relegation_run_a = []
	title_run_b = []
	relegation_run_b = []
	for k in range(5):
		title_run_a.append(Club(group_a[k].nom, group_a[k].atq, group_a[k].defense))
		title_run_b.append(Club(group_b[k].nom, group_b[k].atq, group_b[k].defense))
	for o in range(5):
		relegation_run_a.append(Club(group_a[o + 5].nom, group_a[o + 5].atq, group_a[o + 5].defense))
		relegation_run_b.append(Club(group_b[o + 5].nom, group_b[o + 5].atq, group_b[o + 5].defense))
	title_run_a = table_league(classic_league(title_run_a))
	relegation_run_a = table_league(classic_league(relegation_run_a))
	title_run_b = table_league(classic_league(title_run_b))
	relegation_run_b = table_league(classic_league(relegation_run_b))
	new_dico = []
	for k in range(5):
		new_dico.append(title_run_a[k])
		new_dico.append(title_run_b[k])
	for z in range(5):
		new_dico.append(relegation_run_a[z])
		new_dico.append(relegation_run_b[z])
	return new_dico

def leumit_league(dico):
	title_run = []
	for i in range(8):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(8):
		relegation_run.append(dico[l+8])
	title_run = table_league(group_1m(title_run))
	relegation_run = table_league(group_1m(relegation_run))
	new_dico = []
	for k in range(8):
		new_dico.append(title_run[k])
	for z in range(8):
		new_dico.append(relegation_run[z])
	return new_dico

def three_match_league(dico):
	return group_1m(classic_league(dico))

def four_match_league(dico):
	return classic_league(classic_league(dico))

def cssl_league(dico):
	title_run = []
	for i in range(6):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(6):
		relegation_run.append(dico[l+6])
	title_run = table_league(group_1m(title_run))
	relegation_run = table_league(group_1m(relegation_run))
	new_dico = []
	for k in range(6):
		new_dico.append(title_run[k])
	for z in range(6):
		new_dico.append(relegation_run[z])
	return new_dico

def otp_league(dico):
	title_run = []
	for i in range(4):
		title_run.append(dico[i])
	conference_run = []
	for t in range(4):
		conference_run.append(dico[t+4])
	relegation_run = []
	for l in range(8):
		relegation_run.append(dico[l+8])
	title_run = table_league(group_1m(title_run))
	conference_run = table_league(group_1m(conference_run))
	relegation_run = table_league(group_1m(relegation_run))
	new_dico = []
	for k in range(4):
		new_dico.append(title_run[k])
	for u in range(4):
		new_dico.append(conference_run[u])
	for z in range(8):
		new_dico.append(relegation_run[z])
	return new_dico

def fin_league(dico):
	title_run = []
	for i in range(6):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(8):
		relegation_run.append(dico[l+6])
	title_run = table_league(classic_league(title_run))
	relegation_run = table_league(classic_league(relegation_run))
	new_dico = []
	for k in range(6):
		new_dico.append(title_run[k])
	for z in range(8):
		new_dico.append(relegation_run[z])
	return new_dico

def fin2_league(dico):
	title_run = []
	for i in range(8):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(8):
		relegation_run.append(dico[l+8])
	title_run = table_league(classic_league(dico_recre(title_run)))
	relegation_run = table_league(classic_league(dico_recre(relegation_run)))
	new_dico = []
	for k in range(8):
		new_dico.append(title_run[k])
	for z in range(8):
		new_dico.append(relegation_run[z])
	return new_dico

def slr_league(dico):
	title_run = []
	for i in range(6):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(10):
		relegation_run.append(dico[l+6])
	title_run = table_league(classic_league(dico_recre(title_run)))
	relegation_run = table_league(group_1m(dico_recre(relegation_run)))
	new_dico = []
	for k in range(6):
		new_dico.append(title_run[k])
	for z in range(10):
		new_dico.append(relegation_run[z])
	return new_dico

def slr2_league(dico):
	title_run = []
	for i in range(6):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(14):
		relegation_run.append(dico[l+6])
	title_run = table_league(classic_league(dico_recre(title_run)))
	relegation_run_a = [relegation_run[0], relegation_run[2], relegation_run[4], relegation_run[6], relegation_run[8], relegation_run[10], relegation_run[12]]
	relegation_run_b = [relegation_run[1], relegation_run[3], relegation_run[5], relegation_run[7], relegation_run[9], relegation_run[11], relegation_run[13]]
	relegation_run_a = table_league(group_1m(dico_recre(relegation_run_a)))
	relegation_run_b = table_league(group_1m(dico_recre(relegation_run_b)))
	new_dico = []
	for k in range(6):
		new_dico.append(title_run[k])
	for z in range(7):
		new_dico.append(relegation_run_a[z])
		new_dico.append(relegation_run_b[z])
	return new_dico

def kos2_league(dico):
	a = []
	b = []
	for l in range(10):
		a.append(dico[l*2])
		b.append(dico[l*2+1])
	a = table_league(three_match_league(a))
	b = table_league(three_match_league(b))
	new_dico = []
	for k in range(10):
		new_dico.append(a[k])
		new_dico.append(b[k])
	return new_dico

def lux_league(dico):
	new_dico = []
	finalist = cup_4(dico)
	for k in range(4):
		new_dico.append(finalist[k])
	for i in range(len(dico)-4):
		new_dico.append(dico[i+4])
	return new_dico

def sls_league(dico):
	title_run = []
	for i in range(8):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(8):
		relegation_run.append(dico[l+8])
	title_run = table_league(group_1m(title_run))
	relegation_run = table_league(group_1m(relegation_run))
	new_dico = []
	for k in range(8):
		new_dico.append(title_run[k])
	for z in range(8):
		new_dico.append(relegation_run[z])
	return new_dico

def mal_league(dico):
	title_run = []
	for i in range(6):
		title_run.append(dico[i])
	relegation_run = []
	for l in range(6):
		relegation_run.append(dico[l+6])
	title_run = table_league(classic_league(title_run))
	relegation_run = table_league(classic_league(relegation_run))
	new_dico = []
	for k in range(6):
		new_dico.append(title_run[k])
	for z in range(6):
		new_dico.append(relegation_run[z])
	return new_dico

def nlg_league(dico):
	title_run = []
	for i in range(6):
		title_run.append(dico[i])
	title_run = table_league(group_1m(title_run))
	new_dico = []
	for k in range(6):
		new_dico.append(title_run[k])
	for z in range(5):
		new_dico.append(dico[z+6])
	return new_dico

def cup_round_label(n_teams, round_index=1):
	"""11.1.4 : nom du tour d'une coupe à élimination directe d'après le nombre
	d'équipes encore en lice au DÉBUT du tour (tableau complété à la puissance de
	2 supérieure quand un tour comporte des exempts)."""
	size = 2
	while size < n_teams:
		size *= 2
	names = {2: "Finale", 4: "Demi-finale", 8: "Quart de finale", 16: "Huitième de finale",
			 32: "Seizième de finale", 64: "Trente-deuxième de finale", 128: "Soixante-quatrième de finale"}
	return names.get(size, f"Tour {round_index}")

# v12.7.0 : un barrage de coupe d'Europe ("Barrage - <compétition>") n'est PAS un tableau final : ses tours se nomment
# « Tour de barrage N » et jamais « Demi-finale » / « Quart de finale » (réservés aux vraies coupes à élimination directe).
def is_barrage_competition(competition):
	return str(competition or "").startswith("Barrage - ")

def barrage_round_label(round_index):
	return f"Tour de barrage {round_index}"

def play_round(teams, participants=None, competition="Coupe", tour=None):
	shuffle(teams)
	next_round = []
	for i in range(0, len(teams) - 1, 2):
		result = teams[i + 1].cup_match(teams[i], domicile=False, competition=competition, tour=tour)  # tour de coupe à élimination directe, tirage neutre
		if participants is not None:
			# Enregistre les DEUX équipes de la confrontation avant que la
			# perdante ne soit abandonnée (elle n'apparaît pas dans
			# next_round) : sinon son historique de ce tour (et des tours
			# précédents, conservés grâce à dico_recre) disparaît sans
			# laisser de trace, comme pour tout club éliminé avant la finale.
			participants[teams[i].nom] = teams[i]
			participants[teams[i + 1].nom] = teams[i + 1]
		if result == 1:
			next_round.append(teams[i + 1])
		else:
			next_round.append(teams[i])
	if len(teams) % 2 == 1:
		next_round.append(teams[-1])
	return next_round

def any_cup(teams, competition="Coupe"):
	# `competition` : étiquette posée sur les matchs (fiches club/joueur). "Coupe"
	# par défaut (coupes nationales) ; elim_cup() y passe "Barrage - <compétition>"
	# pour les tours de qualification des coupes d'Europe.
	current_round = teams[:]
	all_participants = {t.nom: t for t in current_round}
	_round_index = 0
	while len(current_round) > 2:
		_round_index += 1
		current_round = dico_recre(current_round)
		# v12.7.0 : barrage européen -> « Tour de barrage N » (plus de « Demi-finale » dans un barrage de Ligue des Champions)
		_tour_label = barrage_round_label(_round_index) if is_barrage_competition(competition) else cup_round_label(len(current_round), _round_index)
		current_round = play_round(current_round, participants=all_participants, competition=competition,
								   tour=_tour_label)
	# BUGFIX : la boucle s'arrête dès qu'il ne reste que les 2 finalistes, SANS
	# repasser par dico_recre(). Ils entrent donc dans cup_match() de la finale
	# avec le .point hérité de leur victoire en demi-finale (3, ou 1 s'ils sont
	# passés aux tirs au but) au lieu de 0. Or cup_point_return() (dans
	# match.py) décide du vainqueur en testant ".point == 3" juste après CE
	# match : si ce total de départ contamine le résultat, la fonction peut
	# désigner comme vainqueur de la coupe le club qui vient pourtant de
	# perdre la finale au score (visible dans son historique/sa fiche). D'où
	# l'incohérence entre le vainqueur affiché sur la fiche du club et celui
	# retenu pour le palmarès de la ligue. dico_recre() remet .point à 0 pour
	# les deux finalistes juste avant la finale, en conservant leur historique
	# de la saison (comme pour chaque tour précédent).
	current_round = dico_recre(current_round)
	finalist1, finalist2 = current_round[0], current_round[1]
	# v12.7.0 : dernier tour d'un barrage européen = « Tour de barrage N » (pas « Finale »)
	_final_tour = barrage_round_label(_round_index + 1) if is_barrage_competition(competition) else "Finale"
	winner_result = finalist2.cup_match(finalist1, domicile=False, competition=competition, tour=_final_tour)  # finale : terrain neutre
	score_finalist2, score_finalist1 = finalist2.historique[-1]["score_pour"], finalist2.historique[-1]["score_contre"]
	all_participants[finalist1.nom] = finalist1
	all_participants[finalist2.nom] = finalist2
	_CUP_PARTICIPANTS_LOG.extend(all_participants.values())
	if winner_result == 1:
		winner, loser = finalist2, finalist1
		score_winner, score_loser = score_finalist2, score_finalist1
	else:
	    winner, loser = finalist1, finalist2
	    score_winner, score_loser = score_finalist1, score_finalist2
	return winner, loser, score_winner, score_loser

def national_cup(all_leagues, winners, plist, nom, competition="Coupe nationale"):
	# 11.1.0 : `competition` étiquette les matchs de la coupe ("Coupe nationale" ou "Coupe de la Ligue") ;
	# avant, toutes les coupes domestiques partageaient l'étiquette "Coupe", ce qui empêchait de les
	# séparer sur l'onglet Matchs de la fiche club.
	wins_winner, wins_loser, score_winner, score_loser = any_cup(list_from_list(all_leagues), competition=competition)
	wins = [wins_winner, wins_loser]
	nbr = 0
	for i in range(len(winners)):
		if winners[i].nom == wins[0].nom:
			winners[i].cupn += 1
			nbr = 1
	if nbr == 0:
		winners.append(TrophyCabinet(wins[0].nom))
		for i in range(len(winners)):
			if winners[i].nom == wins[0].nom:
				winners[i].cupn += 1
	for l in range(len(plist)):
		if plist[l].club == wins[0].nom:
			plist[l].cupn += 1
	if score_winner == score_loser:
		print(f"{wins[0].nom} bat {wins[1].nom}, {score_winner}-{score_loser} après une séance de penalty")
	else:
		print(f"{wins[0].nom} bat {wins[1].nom}, {score_winner}-{score_loser}")
	print(f"{wins[0].nom} est le vainqueur de {nom}")
	print(recit_match(wins[0].nom, wins[1].nom, score_winner, score_loser, contexte=f"la finale de {nom}"))
	return winners, plist, wins

def super_cup(league_winner, league_second, cup_winner, nom, winners, plist):
	if league_winner.nom == cup_winner.nom:
		result = cup_winner.cup_match(league_second, domicile=False, competition=nom)  # supercoupe : terrain neutre
		sc_v, sc_p = cup_winner.historique[-1]["score_pour"], cup_winner.historique[-1]["score_contre"]
		# cup_winner et league_second sont ici les objets qui ont RÉELLEMENT
		# joué la supercoupe (avec le but de ce match désormais dans leur
		# .historique) — mais ce sont souvent des objets voués à être
		# remplacés par un clone plus loin dans europe() (mercato, nouvelle
		# saison de coupe...), donc jamais revisités par _collect_real_clubs()
		# à la fin de la saison. On les enregistre dans le même registre
		# global que national_cup()/europa_cup(), pour que ce match ne
		# disparaisse pas silencieusement des fiches club.
		_CUP_PARTICIPANTS_LOG.extend([cup_winner, league_second])
		if result == 1:
			nbr = 0
			for i in range(len(winners)):
				if winners[i].nom == cup_winner.nom:
					winners[i].sup_cupn += 1
					nbr = 1
			if nbr == 0:
				winners.append(TrophyCabinet(cup_winner.nom))
				for i in range(len(winners)):
					if winners[i].nom == cup_winner.nom:
						winners[i].sup_cupn += 1
			for l in range(len(plist)):
				if plist[l].club == cup_winner.nom:
					plist[l].sup_cupn += 1
			sc_winner = cup_winner
			if sc_v == sc_p:
				print(f"{cup_winner.nom} bat {league_second.nom}, {sc_v}-{sc_p} après une séance de penalty")
			else:
				print(f"{cup_winner.nom} bat {league_second.nom}, {sc_v}-{sc_p}")
			print(f"{cup_winner.nom} est le vainqueur de {nom}")
			print(recit_match(cup_winner.nom, league_second.nom, sc_v, sc_p, contexte=f"la {nom}"))
		else:
			nbr = 0
			for i in range(len(winners)):
				if winners[i].nom == league_second.nom:
					winners[i].sup_cupn += 1
					nbr = 1
			if nbr == 0:
				winners.append(TrophyCabinet(league_second.nom))
				for i in range(len(winners)):
					if winners[i].nom == league_second.nom:
						winners[i].sup_cupn += 1
			for l in range(len(plist)):
				if plist[l].club == league_second.nom:
					plist[l].sup_cupn += 1
			sc_winner = league_second
			if sc_v == sc_p:
				print(f"{league_second.nom} bat {cup_winner.nom}, {sc_p}-{sc_v} après une séance de penalty")
			else:
				print(f"{league_second.nom} bat {cup_winner.nom}, {sc_p}-{sc_v}")
			print(f"{league_second.nom} est le vainqueur de {nom}")
			print(recit_match(league_second.nom, cup_winner.nom, sc_p, sc_v, contexte=f"la {nom}"))
	else:
		result = cup_winner.cup_match(league_winner, domicile=False, competition=nom)  # supercoupe : terrain neutre
		sc_v, sc_p = cup_winner.historique[-1]["score_pour"], cup_winner.historique[-1]["score_contre"]
		# Même raison que dans la branche ci-dessus.
		_CUP_PARTICIPANTS_LOG.extend([cup_winner, league_winner])
		if result == 1:
			nbr = 0
			for i in range(len(winners)):
				if winners[i].nom == cup_winner.nom:
					winners[i].sup_cupn += 1
					nbr = 1
			if nbr == 0:
				winners.append(TrophyCabinet(cup_winner.nom))
				for i in range(len(winners)):
					if winners[i].nom == cup_winner.nom:
						winners[i].sup_cupn += 1
			for l in range(len(plist)):
				if plist[l].club == cup_winner.nom:
					plist[l].sup_cupn += 1
			sc_winner = cup_winner
			if sc_v == sc_p:
				print(f"{cup_winner.nom} bat {league_winner.nom}, {sc_v}-{sc_p} après une séance de penalty")
			else:
				print(f"{cup_winner.nom} bat {league_winner.nom}, {sc_v}-{sc_p}")
			print(f"{cup_winner.nom} est le vainqueur de {nom}")
			print(recit_match(cup_winner.nom, league_winner.nom, sc_v, sc_p, contexte=f"la {nom}"))
		else:
			nbr = 0
			for i in range(len(winners)):
				if winners[i].nom == league_winner.nom:
					winners[i].sup_cupn += 1
					nbr = 1
			if nbr == 0:
				winners.append(TrophyCabinet(league_winner.nom))
				for i in range(len(winners)):
					if winners[i].nom == league_winner.nom:
						winners[i].sup_cupn += 1
			for l in range(len(plist)):
				if plist[l].club == league_winner.nom:
					plist[l].sup_cupn += 1
			sc_winner = league_winner
			if sc_v == sc_p:
				print(f"{league_winner.nom} bat {cup_winner.nom}, {sc_p}-{sc_v} après une séance de penalty")
			else:
				print(f"{league_winner.nom} bat {league_winner.nom}, {sc_p}-{sc_v}")
			print(f"{league_winner.nom} est le vainqueur de {nom}")
			print(recit_match(league_winner.nom, cup_winner.nom, sc_p, sc_v, contexte=f"la {nom}"))
	return winners, plist, sc_winner

# 11.1.20 : CORRECTIF -- un club pouvait se qualifier à la fois pour la Ligue des Champions
# ET pour la Ligue Europa (ex : Villarreal, finaliste battu 3-0 par la Roma au barrage de
# C1, qualifié en phase de ligue de C1 puis aussi en C3 en gagnant le barrage d'Europa).
# Cause : any_cup() renvoie des OBJETS Club (vainqueur, finaliste, scores) alors que
# l'ancien code comparait `.nom` à ces objets : jamais égal, donc `a` restait à 0 et ce
# sont les deux PREMIERS clubs de la liste (indices 0 et 1) qui étaient retirés à la place
# des deux qualifiés. Les deux qualifiés restaient donc dans la liste des « éliminés »
# renvoyée (`team_list`) et repartaient dans le barrage de la compétition suivante
# (C1 -> C3, C3 -> C4). On compare maintenant les noms et on ne supprime que les
# deux clubs réellement qualifiés.
def elim_cup(team_list, competition="Coupe"):
	wins = any_cup(team_list, competition=competition)
	qualified_names = {wins[0].nom, wins[1].nom}
	# 11.1.20 : nouvelle liste (l'originale n'est plus modifiée en place) sans les 2 qualifiés
	team_list = [t for t in team_list if t.nom not in qualified_names]
	return wins[0], wins[1], team_list

def multi_group_classic_league(team_list, group_nbr):
	new_team = []
	a = len(team_list)//group_nbr
	groups = []
	for k in range(group_nbr):
		group = []
		for i in range(a):
			group.append(team_list[i*group_nbr+k])
		group = table_league(classic_league(group))
		groups.append(group)
	for t in range(a):
		for h in range(group_nbr):
			new_team.append(groups[h][t])
	return new_team

# v11.10.0 : variante de multi_group_classic_league qui renvoie AUSSI les classements de chaque groupe (pour pouvoir les
# afficher séparément : 2. divisjon norvégienne, 2 groupes de 14). Mêmes règles que multi_group_classic_league : groupe k =
# les clubs d'index k, k+group_nbr, k+2*group_nbr... de `team_list` ; double confrontation (aller + retour) dans le groupe,
# donc 2*(taille du groupe - 1) matchs par club (26 pour 14 clubs) ; classement fusionné entrelacé (1er du groupe 1, 1er du
# groupe 2, 2e du groupe 1, 2e du groupe 2...), identique à celui de multi_group_classic_league.
def multi_group_league_tables(team_list, group_nbr):
	a = len(team_list)//group_nbr
	groups = []
	for k in range(group_nbr):
		group = []
		for i in range(a):
			group.append(team_list[i*group_nbr+k])
		group = table_league(classic_league(group))
		groups.append(group)
	merged = []
	for t in range(a):
		for h in range(group_nbr):
			merged.append(groups[h][t])
	return merged, groups


# v11.10.0 : barrage en DOUBLE confrontation aller-retour (barrage de la 2. divisjon norvégienne contre le 14e d'OBOS-ligaen).
# club1 reçoit le match aller, club2 le match retour ; le vainqueur est désigné au score cumulé, puis aux tirs au but en cas
# d'égalité. Renvoie le vainqueur (un CLONE, comme last_match : les clubs d'origine ne sont pas modifiés).
def two_leg_tie(club1, club2, competition="Barrage"):
	c1 = Club(club1.nom, club1.get_atq(), club1.get_def())
	c2 = Club(club2.nom, club2.get_atq(), club2.get_def())
	sc1_aller, sc2_aller = c1.match(c2, competition=competition, knockout=True)   # aller : chez c1
	# v13.5.7 : aggregate_before -> prolongation si le cumul est à égalité après le match retour
	sc2_retour, sc1_retour = c2.match(c1, competition=competition, knockout=True, aggregate_before=(sc2_aller, sc1_aller))  # retour : chez c2
	agg1 = sc1_aller + sc1_retour
	agg2 = sc2_aller + sc2_retour
	score_text = f"{sc1_aller}-{sc2_aller}, {sc2_retour}-{sc1_retour}"
	if agg1 > agg2:
		winner, loser, penalties_text = c1, c2, ""
	elif agg1 < agg2:
		winner, loser, penalties_text = c2, c1, ""
	else:
		penalty, pen1, pen2, pen_attempts = c1.penalty(c2)
		if penalty == 1:
			winner, loser, penalties_text = c1, c2, f" ({pen1}-{pen2} aux tirs au but)"
		else:
			winner, loser, penalties_text = c2, c1, f" ({pen2}-{pen1} aux tirs au but)"
	print(f"{winner.nom} élimine {loser.nom} en barrage aller-retour, {score_text}{penalties_text}")
	return winner
