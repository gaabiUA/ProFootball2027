from match import *
from all_infos import *
import shirt_numbers   # v11.7.0 : numéros dans les compositions
import national_post   # v12.1.1 : poste figé / temporaire en sélection

def table_league(dico):
	new_dico = []
	for u in range(len(dico)):
		nbr = 0
		win = 0
		for h in range(len(dico)):
			clb = dico[h].point
			if clb > nbr:
				nbr = clb
				win = h
		new_dico.append(dico[win])
		del dico[win]
	return new_dico

def trophy_table(dico):
	new_dico = []
	for u in range(len(dico)):
		nbr = 0
		win = 0
		for h in range(len(dico)):
			clb = dico[h].ucl * 60 + dico[h].uel * 6 + dico[h].uecl * 3 + dico[h].get_uefa1_5() * 6 + dico[h].get_uefa6_15() * 3 + dico[h].get_uefa16_32() + dico[h].cupn + dico[h].usc
			if clb > nbr:
				nbr = clb
				win = h
		new_dico.append(dico[win])
		del dico[win]
	return new_dico

def table_special(obj_list, key):
	# Anciennement un tri par sélection écrit à la main en O(n^2), rejoué
	# plusieurs fois par saison sur toute la base de joueurs (Ballon d'Or,
	# Yashin, TOTY, Golden Boy...). Remplacé par le tri natif de Python
	# (O(n log n)), en gardant le même comportement : les objets dont la
	# valeur de `key` vaut exactement 0 sont exclus du résultat.
	for obj in obj_list:
		if getattr(obj, key, None) is None:
			raise AttributeError(f"L'objet {obj} ne possède pas l'attribut '{key}'.")
	filtered = [obj for obj in obj_list if getattr(obj, key) != 0]
	return sorted(filtered, key=lambda obj: getattr(obj, key), reverse=True)

def dico_recre(dico):
	dico_second = []
	for k in range(len(dico)):
		if dico[k] != None:
			new_club = Club(dico[k].get_nom(), dico[k].get_atq(), dico[k].get_def())
			# Conserve l'historique de la saison (matchs déjà joués lors des
			# tours/phases précédents de LA MÊME saison) : dico_recre() sert
			# uniquement à repartir avec un .point à 0 pour un nouveau tour de
			# coupe ou une nouvelle poule/phase — jamais à repartir d'une
			# saison sur l'autre (ce chemin passe par process_mercato, qui ne
			# copie pas l'historique, volontairement). Sans cette ligne,
			# chaque nouveau tour de coupe (any_cup) ou chaque nouvelle phase
			# de compétition européenne (europa_cup) effaçait silencieusement
			# tous les matchs déjà joués — et donc tous les buts déjà marqués
			# par les joueurs — même pour le vainqueur final.
			new_club.historique = list(getattr(dico[k], "historique", None) or [])
			# Reporte aussi l'étiquette de compétition posée par
			# nations.py (_nation_club/_advance/_enter_tournament :
			# "Coupe du Monde", "Euro - Qualifications"...) — utilisée en
			# fin de saison par nations.py::national() pour ré-étiqueter
			# correctement les matchs restés au générique "Championnat"/
			# "Finale". SANS ce report, tout objet recréé ICI (donc
			# TOUJOURS, puisque cup_4/cup_2/cup_32/cup_16/cup_8 passent
			# tous par dico_recre) perdait cette étiquette : ses matchs
			# d'un tour précédent retombaient sur le générique "Sélection
			# nationale" au lieu du vrai nom de la compétition, et
			# n'étaient alors plus reconnus comme LE MÊME match par la
			# déduplication de national() (qui compare aussi la
			# compétition) — d'où des matchs de phase de groupes qui
			# semblaient "dédoublés" (une copie bien étiquetée, une copie
			# retombée sur "Sélection nationale").
			if hasattr(dico[k], "_competition_label"):
				new_club._competition_label = dico[k]._competition_label
			if getattr(dico[k], "_is_nation", False):   # v13.5.17
				new_club._is_nation = True
			dico_second.append(new_club)
	return dico_second

def team_print(team):
	print(f"#9 : {team[0].name}({team[0].club})")
	print(f"#7 : {team[2].name}({team[2].club})")
	print(f"#10 : {team[10].name}({team[10].club})")
	print(f"#11 : {team[4].name}({team[4].club})")
	print(f"#8 : {team[8].name}({team[8].club})")
	print(f"#6 : {team[6].name}({team[6].club})")
	print(f"#4 : {team[12].name}({team[12].club})")
	print(f"#2 : {team[16].name}({team[16].club})")
	print(f"#3 : {team[17].name}({team[17].club})")
	print(f"#5 : {team[14].name}({team[14].club})")
	print(f"#1 : {team[19].name}({team[19].club})")
	print(f"#12 : {team[1].name}({team[1].club})")
	print(f"#13 : {team[3].name}({team[3].club})")
	print(f"#14 : {team[11].name}({team[11].club})")
	print(f"#15 : {team[5].name}({team[5].club})")
	print(f"#16 : {team[9].name}({team[9].club})")
	print(f"#17 : {team[7].name}({team[7].club})")
	print(f"#18 : {team[13].name}({team[13].club})")
	print(f"#19 : {team[18].name}({team[18].club})")
	print(f"#20 : {team[15].name}({team[15].club})")
	print(f"#21 : {team[20].name}({team[20].club})")
	print(f"#22 : {team[21].name}({team[21].club})")

def team_print_eleven(team):
	print(f"#9 : {team[0].name}({team[0].nat.nom})")
	print(f"#7 : {team[2].name}({team[2].nat.nom})")
	print(f"#10 : {team[10].name}({team[10].nat.nom})")
	print(f"#11 : {team[4].name}({team[4].nat.nom})")
	print(f"#8 : {team[8].name}({team[8].nat.nom})")
	print(f"#6 : {team[6].name}({team[6].nat.nom})")
	print(f"#4 : {team[12].name}({team[12].nat.nom})")
	print(f"#2 : {team[16].name}({team[16].nat.nom})")
	print(f"#3 : {team[17].name}({team[17].nat.nom})")
	print(f"#5 : {team[14].name}({team[14].nat.nom})")
	print(f"#1 : {team[19].name}({team[19].nat.nom})")

def dico_recre_players(dico):
	dico_second = []
	for k in range(len(dico)):
		if dico[k] != None:
			dico_second.append(dico[k])
	return dico_second

def print_all_time(adresse, key, table):
	r = open(adresse)
	resultat = table_special(table, key)
	with open(adresse, "w", encoding="utf-8") as r:
		for l in range(len(resultat)):
			rtl = f"{l+1} : {resultat[l]} \n" 
			r.write(rtl) 
	return resultat

def into_tr(tr_list):
	new_list = []
	for k in range(len(tr_list)):
		new_list.append(Transfert(tr_list[k][0], tr_list[k][1], tr_list[k][2], tr_list[k][3]))
	return new_list

def renewable(dico):
	new_dico = []
	for k in range(len(dico)):
		new_dico.append(Club(dico[k].nom, dico[k].atq, dico[k].defense))
	return new_dico

def new_fifa_lvl(nlist, llist, wlist, type):
	for k in range(len(llist)):
		for i in range(len(nlist)):
			if nlist[i].nom == llist[k].nom:
				nlist[i].nv += -10 + 1*type
	for k in range(len(wlist)):
		for i in range(len(nlist)):
			if nlist[i].nom == wlist[k].nom:
				nlist[i].nv += 10 + 1*type
	return nlist

def multi_league(dico, nb_grp, rendu):
	all_groups = []
	for l in range(nb_grp):
		groups = []
		for i in range(len(dico)//nb_grp):
			groups.append(dico[i*nb_grp + l])
		all_groups.append(groups)
	return all_groups[rendu-1]

def group_fusion(dico_list):
	full_group = []
	for k in range(len(dico_list[0])):
		for i in range(len(dico_list)):
			full_group.append(dico_list[i][k])
	return full_group

def qualif_uefa(num, winner, qualif, team_list, both_team_list, k):
	if both_team_list[k].nom == winner.nom:
		team_list[num] = qualif[2][0]
		del qualif[2][0]
	return qualif, team_list

def team_selection(club_list, plist):
	specific_plist = []
	for k in range(len(plist)):
		for i in range(len(club_list)):
			if plist[k].club == club_list[i].nom:
				specific_plist.append(plist[k])
	return specific_plist

def final_team(plist, club):
	team = []
	club_players = []
	bu = 0
	ag = 0
	ad = 0
	mo = 0
	md = 0
	m = 0
	dc = 0
	dg = 0
	dd = 0
	g = 0
	for k in range(len(plist)):
		if plist[k].club == club.nom:
			club_players.append(plist[k])
	club_players = table_special(club_players, "valeur")
	for k in range(22):
		team.append(Player(club.nom, plist[0].post))
	for k in range(len(club_players)):
		if club_players[k].post.abrv == "BU" and bu == 1:
			team[1] = club_players[k]
		elif club_players[k].post.abrv == "BU" and bu == 0:
			bu += 1
			team[0] = club_players[k]
		if club_players[k].post.abrv == "AG" and ag == 1:
			team[3] = club_players[k]
		elif club_players[k].post.abrv == "AG" and ag == 0:
			ag += 1
			team[2] = club_players[k]
		if club_players[k].post.abrv == "AD" and ad == 1:
			team[5] = club_players[k]
		elif club_players[k].post.abrv == "AD" and ad == 0:
			ad += 1
			team[4] = club_players[k]
		if club_players[k].post.abrv == "MO" and mo == 1:
			team[11] = club_players[k]
		elif club_players[k].post.abrv == "MO" and mo == 0:
			mo += 1
			team[10] = club_players[k]
		if club_players[k].post.abrv == "M" and m == 1:
			team[9] = club_players[k]
		elif club_players[k].post.abrv == "M" and m == 0:
			m += 1
			team[8] = club_players[k]
		if club_players[k].post.abrv == "MD" and md == 1:
			team[7] = club_players[k]
		elif club_players[k].post.abrv == "MD" and md == 0:
			md += 1
			team[6] = club_players[k]
		if club_players[k].post.abrv == "DC" and dc == 2:
			team[18] = club_players[k]
		if club_players[k].post.abrv == "DC" and dc == 1:
			dc += 1
			team[17] = club_players[k]
		elif club_players[k].post.abrv == "DC" and dc == 0:
			dc += 1
			team[16] = club_players[k]
		if club_players[k].post.abrv == "G" and g == 2:
			team[21] = club_players[k]
		if club_players[k].post.abrv == "G" and g == 1:
			g += 1
			team[20] = club_players[k]
		elif club_players[k].post.abrv == "G" and g == 0:
			g += 1
			team[19] = club_players[k]
		if club_players[k].post.abrv == "DG" and dg == 1:
			team[13] = club_players[k]
		elif club_players[k].post.abrv == "DG" and dg == 0:
			dg += 1
			team[12] = club_players[k]
		if club_players[k].post.abrv == "DD" and dd == 1:
			team[15] = club_players[k]
		elif club_players[k].post.abrv == "DD" and dd == 0:
			dd += 1
			team[14] = club_players[k]
	for k in range(len(team)):
		if team[k] == 0:
			i = 0
			for t in range(len(club_players)):
				for l in range(len(team)):
					if team[l] != 0 and team[l].name == club_players[t].name:
						i += 1
				if i == 0:
					team[k] = club_players[t]
					i += 1
	return team

# v11.7.0 : + number_kind ("club" | "nation") : numéro affiché dans le rond / le banc
def build_lineup(club_players, slots=None, sort_key=None, number_kind="club"):
	"""Compose un onze type + banc à partir de l'effectif d'UNE équipe (déjà
	filtré : `club_players` = joueurs de ce club/cette nation) et d'une carte
	de slots {poste: nb de titulaires} (cf. match.coach_tactic_slots) -- le
	4-3-3 par défaut (playing_time.POST_SLOTS) si `slots` est None (pas de
	tactique connue pour cette équipe, ou tactiques désactivées).

	Généralise l'ancien lineup_dict, qui codait en dur un 4-3-3 : remplace ce
	onze figé par la VRAIE tactique du coach de l'équipe (9.4).

	`sort_key` (optionnel) : fonction de tri utilisée pour départager, POSTE
	PAR POSTE, plusieurs joueurs concurrents au même poste (le premier de la
	liste triée obtient la place de titulaire). Par défaut (None), classement
	par valeur marchande décroissante, comme avant (9.4/9.5) -- utilisé pour
	les compositions de finale. Pour le "onze type" de la saison d'un club/
	d'une nation (9.6), passer plutôt playing_time.status_priority_key(...)
	pour classer d'abord par STATUT (indiscutable/titulaire/rotation/réserve),
	seul le statut reflétant qui est réellement le titulaire de la saison.

	Renvoie {"starting": [...], "bench": [...]} : chaque titulaire porte un
	`slot` unique (ex. "DC1"/"DC2" si le poste a plusieurs places, sinon le
	poste seul) ET son `post` (abrv brute), pour que l'affichage (mini
	terrain) puisse regrouper par ligne (gardien/défense/milieu/attaque)
	quelle que soit la tactique."""
	if slots is None:
		from playing_time import POST_SLOTS
		slots = POST_SLOTS
	if sort_key is None:
		sort_key = lambda p: -(p.valeur or 0)
	by_post = {}
	for p in club_players:
		# v12.1.1 : pour une sélection, poste tenu en sélection (figé à la convocation / poste temporaire)
		by_post.setdefault((national_post.nat_post_abrv(p) if number_kind == "nation" else p.post.abrv), []).append(p)
	for lst in by_post.values():
		lst.sort(key=sort_key)

	# Nation "de secours" pour un éventuel nom d'appoint (cf. _placeholder
	# ci-dessous) : celle du joueur suivi le plus cher du club, pour rester
	# cohérente avec le reste de la composition plutôt que d'en piocher une
	# au hasard. None si le club n'a AUCUN joueur suivi (effectif fantôme
	# complet) : les postes non pourvus restent alors simplement absents,
	# comme avant.
	_fallback_nat = max(club_players, key=lambda p: (p.valeur or 0)).nat if club_players else None

	def _placeholder(post, slot_label):
		"""Nom d'appoint PUREMENT cosmétique pour un poste sans (assez de)
		joueur suivi disponible dans l'effectif de ce club -- même principe
		que players.national_lineup_dict_from_squad (9.4) pour les
		sélections, généralisé ici aux clubs : sans ce filet, un club dont
		l'effectif suivi ne couvre pas exactement tous les postes requis par
		la tactique de son coach se retrouvait avec MOINS de 11 titulaires
		sur les fiches de finale (ex. un 4-3-3 à 10 joueurs faute d'un
		second `M` suivi). Jamais écrit ailleurs (pas de stats, pas de
		trophées, jamais réutilisé) : uniquement pour ne pas laisser de trou
		sur la composition affichée."""
		if _fallback_nat is None:
			return None
		return {"name": name_select(_fallback_nat), "slot": slot_label, "post": post,
				"nat": _fallback_nat.gent, "note": None, "placeholder": True}

	starting, starting_ids = [], set()
	for post, n in slots.items():
		pool = by_post.get(post, [])
		for i in range(n):
			slot_label = f"{post}{i + 1}" if n > 1 else post
			if i < len(pool):
				p = pool[i]
				starting.append({"name": p.name, "slot": slot_label, "post": post,
								  "nat": p.nat.gent, "note": p.note,
								  "number": shirt_numbers.number_for(p, number_kind)})   # v11.7.0
				starting_ids.add(id(p))
			else:
				placeholder = _placeholder(post, slot_label)
				if placeholder is not None:
					starting.append(placeholder)

	bench = [
		{"name": p.name, "post": p.post.abrv, "nat": p.nat.gent, "note": p.note,
		 "number": shirt_numbers.number_for(p, number_kind)}   # v11.7.0
		for p in club_players if id(p) not in starting_ids
	]
	post_order = {"G": 0, "DG": 1, "DC": 2, "DD": 3, "MD": 4, "M": 5, "MO": 6, "AG": 7, "BU": 8, "AD": 9}
	bench.sort(key=lambda p: post_order.get(p["post"], 99))
	return {"starting": starting, "bench": bench}


def lineup_dict(plist, club, clist=None):
	"""Composition d'un club pour une finale : onze type + banc, selon la
	TACTIQUE du coach en poste (cf. match.coach_tactic_slots) si `clist`
	(liste des coachs) est fourni et qu'un coach est identifié pour ce club
	-- sinon le 4-3-3 par défaut, comme avant les tactiques (9.4)."""
	club_players = [p for p in plist if p.club == club.nom]
	slots = None
	if clist is not None:
		from match import coach_tactic_slots
		coach = next((c for c in clist if getattr(c, "club", None) == club.nom), None)
		slots = coach_tactic_slots(coach)
	return build_lineup(club_players, slots)

def penalty_takers(plist, club_name, score, attempts, squads=None):
	"""Retourne la liste ORDONNEE des `attempts` tireurs (reussi/rate) d'une
	equipe lors d'une seance de tirs au but, en piochant parmi les VRAIS
	joueurs suivis du club (plist) quand c'est possible, plutot que de ne
	montrer qu'un score sec sans dire qui a tire. `score` tirs sur `attempts`
	sont marques reussis (le reste rate) ; l'ordre des tireurs privilegie les
	postes offensifs (les habituels tireurs de penalty), gardien en dernier
	recours -- et si la seance depasse les 5 tireurs de champ suivis (mort
	subite), on les fait retirer dans le meme ordre, comme en vrai. Si
	aucun joueur suivi n'est trouve pour ce club (effectif fantome), on
	repli sur des libelles generiques ('Tireur 1', ...) pour ne jamais
	planter ni laisser un nom vide dans le rapport."""
	# `squads` (optionnel) : dict {nom_equipe: [Player, ...]} utilise pour les
	# SELECTIONS NATIONALES (cf. nations.py::national -> nation_squads). Une
	# selection n'a pas de `club` au sens d'un club : ses tireurs sont pris
	# dans l'effectif reel de la saison. Sans `squads` (coupes de clubs),
	# comportement inchange : joueurs de plist dont p.club == club_name.
	if squads is not None:
		club_players = list(squads.get(club_name) or [])
	else:
		club_players = [p for p in plist if p.club == club_name]
	_TAKER_ORDER = {"BU": 0, "AD": 1, "AG": 1, "MO": 2, "M": 3, "MD": 4, "DD": 5, "DG": 5, "DC": 6, "G": 9}
	# v13.6.1 : l'ordre des tireurs suit d'abord la HIÉRARCHIE du penalty (set_pieces : club / sélection A / sélection U21), puis l'ordre d'origine
	import set_pieces
	_scope = ("u21" if str(club_name).endswith(" U21") else "nat") if squads is not None else "club"
	_a_pen = set_pieces.rank_attrs(_scope)[0]
	def _taker_key(p):
		r = getattr(p, _a_pen, None)
		return (0, r, 0) if r is not None else (1, _TAKER_ORDER.get(p.post.abrv, 7), -p.note)
	club_players = sorted(club_players, key=_taker_key)
	n = len(club_players)
	if n > 0:
		names = [club_players[i % n].name for i in range(attempts)]
	else:
		names = [f"Tireur {i+1}" for i in range(attempts)]
	# On repartit les reussites/echecs au hasard sur les tireurs (le nombre
	# exact de reussites/echecs affiche reste toujours celui du vrai score
	# de la seance) plutot que de grouper tous les rates a la fin, pour ne
	# pas donner l'impression trompeuse que ce sont toujours les derniers
	# tireurs qui ratent.
	results = [True] * score + [False] * (attempts - score)
	shuffle(results)
	return [{"name": name, "scored": made} for name, made in zip(names, results)]

def attach_penalty_shooters(detail, plist, squads=None):
	"""Parcourt tous les tours + la finale d'un `detail` de coupe d'Europe
	(tel que renvoye par europa_cup()) et, pour chaque confrontation qui
	s'est jouee aux tirs au but, ajoute event['penalty_shooters'] =
	{'winner': [...], 'loser': [...]} (cf. penalty_takers ci-dessus) avec
	les VRAIS tireurs (quand l'effectif suivi le permet), pour que le
	rapport puisse afficher qui a marque et qui a rate. Ne fait rien sur
	un `detail` qui ne contient pas encore penalty_attempts (compatibilite
	avec d'anciens checkpoints/exports geres ailleurs).

	Pour une competition de SELECTIONS (Coupe du Monde, Euro, Copa America,
	CAN, Coupe d'Asie, Ligue des Nations), passer `squads=nation_squads` :
	les tireurs sont alors choisis dans l'effectif de chaque nation."""
	round_events = []
	for key in ("playoffs", "seizieme", "huitiemes", "quarts", "demi"):
		round_events.extend(detail.get(key) or [])
	for e in round_events:
		if e.get("penalties") and e.get("penalty_attempts"):
			e["penalty_shooters"] = {
				"winner": penalty_takers(plist, e["winner"], e["penalty_winner_score"], e["penalty_attempts"], squads=squads),
				"loser": penalty_takers(plist, e["loser"], e["penalty_loser_score"], e["penalty_attempts"], squads=squads),
			}
	finale = detail.get("finale")
	if finale and finale.get("penalties") and finale.get("penalty_attempts"):
		finale["penalty_shooters"] = {
			"winner": penalty_takers(plist, finale["champion"], finale["penalty_winner_score"], finale["penalty_attempts"], squads=squads),
			"loser": penalty_takers(plist, finale["finaliste"], finale["penalty_loser_score"], finale["penalty_attempts"], squads=squads),
		}

def new_team_euro(allT, bank, team, clubs):
	isInallT = 0
	for k in range(len(allT)):
		if allT[k].nom == team.nom:
			isInallT = 1
	if isInallT == 0:
		clubs.append(team)
		inserted = team
		other_bank = bank[:]
	else:
		# Le candidat est déjà qualifié ailleurs : on pioche un remplaçant
		# dans la réserve. On saute les clubs de la réserve elle-même déjà
		# utilisés ailleurs (ex : un club à la fois vainqueur d'une coupe
		# nationale ET présent dans la réserve via son classement) — sans
		# ce contrôle, ce même club peut ressurgir en double plus tard.
		idx = 0
		while idx < len(bank) - 1 and any(a.nom == bank[idx].nom for a in allT):
			idx += 1
		inserted = bank[idx]
		clubs.append(inserted)
		other_bank = bank[:idx] + bank[idx + 1:]
	return clubs, other_bank, inserted