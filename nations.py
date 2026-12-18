from competition import *
from table import *
from random import *
from players import *
from players import _select_national_squad, _fill_national_pool_with_regens, _national_squad_quotas_for_tactic, _NATION_SQUAD_QUOTAS
from match import *
from all_infos import *
import competition as _comp_mod   # v11.6.4 : STAGE_LOG / _STAGE_NOTE (étapes de qualifications et de Ligue des Nations)

# Registre de tous les objets Club "proxy nation" créés cette saison pour
# simuler les matchs internationaux (Coupe du Monde, Euro, Ligue des
# Nations...). Ces objets sont normalement créés puis jetés dans chaque
# fonction de compétition — on les garde ici le temps de la saison pour
# pouvoir récupérer leur historique de matchs après coup (cf. national()
# et run_simulation.py), sans avoir à modifier chacune des 8 fonctions
# individuellement pour qu'elles remontent explicitement leurs résultats.
_NATION_PROXY_REGISTRY = []


def _nation_club(nation, competition="Sélection nationale"):
	"""Crée le proxy Club utilisé pour simuler les matchs d'une nation, et
	l'enregistre dans _NATION_PROXY_REGISTRY pour qu'on puisse récupérer son
	historique de matchs à la fin de la saison (cf. national()). `competition`
	étiquette précisément la compétition (Coupe du Monde, Euro...) puisque
	Club.match()/cup_match() utilisent par défaut le label générique
	"Championnat", partagé avec les championnats de club."""
	proxy = Club(nation.nom, nation.nv // 2 // 10, nation.nv // 2 // 10)
	proxy._competition_label = competition
	proxy._is_nation = True   # v13.5.17 : match de sélection (date, blessés et suspendus du soir)
	# 9.3 : style du sélectionneur (cf. coach_styles). Enregistré par nom d'équipe pour
	# match()/cup_match()/penalty() (les clones _advance/_enter_tournament gardent le
	# même nom), et atq_mod / def_mod appliqués UNE fois ici, sur le proxy (jetable :
	# rien ne se cumule d'une saison à l'autre sur nation.nv).
	from coaches import national_coach_style_fx, national_coach_tactic_slots
	_fx = national_coach_style_fx(nation.nom)
	set_club_style_fx(nation.nom, _fx)
	if _fx:
		proxy.atq = round(proxy.atq * (1 + _fx["atq_mod"] / 100))
		proxy.defense = round(proxy.defense * (1 + _fx["def_mod"] / 100))
	# 9.4 : tactique du sélectionneur (cf. coach_tactics) — registre lu par
	# playing_time.py (statuts en sélection) et players.py (composition de
	# finale des compétitions de sélections).
	set_club_tactic_slots(nation.nom, national_coach_tactic_slots(nation.nom))
	_NATION_PROXY_REGISTRY.append(proxy)
	return proxy


def _advance(team, competition_label=None):
	"""Fait \"avancer\" une équipe (nation) au tour suivant d'une compétition
	de sélections, en conservant (et en enregistrant) son historique de
	matchs déjà joués cette compétition — même principe que le passage
	phase de ligue -> phase à élimination directe pour les clubs (cf.
	saison.py::europe(), qui fait `club.historique = list(...)` avant
	d'attaquer la phase à élimination directe de la Ligue des Champions).

	SANS CE REPORT, chaque nouveau Club(...) créé à un tour repart avec un
	historique vide (cf. Club.__init__) : les buts/passes des tours
	précédents disparaissaient purement et simplement — et notamment ceux
	du TOURNOI FINAL lui-même (phase de groupes, huitièmes, quarts...),
	puisque chaque tour y crée aussi un nouvel objet. Résultat : la fiche
	nation et le classement des buteurs/passeurs de la compétition ne
	voyaient jamais que les tout premiers matchs de qualification.

	Enregistrer systématiquement le nouvel objet dans
	_NATION_PROXY_REGISTRY (comme _nation_club le fait pour le tout premier)
	garantit que national() retrouvera bien l'historique cumulé de CHAQUE
	équipe encore en lice à la fin du tournoi ; la déduplication déjà en
	place dans national() empêche tout doublon entre les différents
	\"instantanés\" successifs d'une même équipe."""
	new = Club(team.nom, team.atq, team.defense)
	new.historique = list(getattr(team, "historique", []))
	new._competition_label = competition_label or getattr(team, "_competition_label", "Sélection nationale")
	new._is_nation = getattr(team, "_is_nation", False)   # v13.5.17
	_NATION_PROXY_REGISTRY.append(new)
	return new


def _enter_tournament(team, label):
	"""Fait entrer une équipe QUALIFIÉE dans le tournoi final proprement dit
	(phase de groupes, puis élimination directe), avec un historique et une
	étiquette de compétition REMIS À ZÉRO — par opposition à _advance(), qui
	prolonge la MÊME étiquette/historique d'un tour sur l'autre À L'INTÉRIEUR
	d'une même phase (qualifications, ou tournoi final).

	Remplace l'ancien `renewable()` (qui, lui, perdait purement et
	simplement `_competition_label` : c'est ce qui faisait apparaître les
	matchs de la phase de groupes du tournoi final comme \"Sélection
	nationale\" au lieu de, par exemple, \"Coupe du Monde\") :
	- `label` est le nom DU TOURNOI FINAL (\"Coupe du Monde\", \"Euro\"...),
	  DIFFÉRENT de celui des qualifications (\"Coupe du Monde -
	  Qualifications\"...) posé par _nation_club en tout début de fonction :
	  cela permet de distinguer clairement les deux phases sur la fiche
	  nation, et d'exclure les buts de qualification du classement des
	  buteurs/passeurs du tournoi final (cf. report_generator.py,
	  competition_prefixes en correspondance EXACTE désormais).
	- L'historique repart de zéro : les qualifications sont déjà capturées
	  séparément (chaque proxy de qualification a été enregistré au fil des
	  tours par _nation_club/_advance) ; nul besoin de les reporter ici.
	- Le nouvel objet est enregistré IMMÉDIATEMENT dans
	  _NATION_PROXY_REGISTRY (comme _nation_club le fait pour les
	  qualifications) : ainsi, MÊME UNE ÉQUIPE ÉLIMINÉE DÈS LA PHASE DE
	  GROUPES (y compris la 4e et dernière place, qui n'est jamais
	  \"avancée\" nulle part ensuite) voit ses matchs de groupe capturés,
	  sans avoir besoin d'un appel _advance() supplémentaire réservé aux
	  équipes qualifiées pour la suite."""
	new = Club(team.nom, team.atq, team.defense)
	new._competition_label = label
	new._is_nation = True   # v13.5.17
	_NATION_PROXY_REGISTRY.append(new)
	return new


def _register_all(participants):
	"""Enregistre dans _NATION_PROXY_REGISTRY toutes les équipes d'un dict
	`participants` rempli par cup_tour_single (cf. competition.py) lors
	d'une phase à élimination directe — y compris les équipes éliminées,
	qui ne sont sinon JAMAIS renvoyées nulle part par cup_32/cup_16/cup_8
	(seuls les 4 demi-finalistes le sont). Même principe que
	_CUP_PARTICIPANTS_LOG pour les coupes de club (competition.py)."""
	for team in (participants or {}).values():
		_NATION_PROXY_REGISTRY.append(team)


def _squads_for_top4(nation_squads, top4_nations, trophy_attr):
	"""Remplace le bloc (national_selection() appelée 4 fois, une par
	demi-finaliste) auparavant dupliqué dans chacune des 7 fonctions de
	compétition : récupère l'effectif RÉEL déjà précalculé pour la saison
	(cf. national(), players.py::_select_national_squad) pour chacune des 4
	meilleures nations (champion, finaliste, 2 autres demi-finalistes),
	incrémente le compteur de trophée carrière (`trophy_attr`, ex.
	\"wc\"/\"euro\"/\"nation_league\"...) de chaque joueur champion, et
	incrémente le compteur de sélections (\"csors\") de tous les joueurs des
	4 effectifs — comme le faisait l'ancienne national_selection() pour
	chaque équipe qu'elle traitait.

	Utiliser le MÊME effectif précalculé ici et sur la fiche nation (au lieu
	d'un second tirage indépendant, recalculé à un autre moment avec
	d'autres notes) garantit que la composition de finale affichée sur la
	fiche résumé de la compétition correspond enfin à l'effectif affiché sur
	la fiche nation."""
	squads = [list(nation_squads.get(n.nom, []) or []) for n in top4_nations]
	for p in squads[0]:
		setattr(p, trophy_attr, getattr(p, trophy_attr, 0) + 1)
	for squad in squads:
		for p in squad:
			p.csors += 1
	return squads


def _print_squad(squad):
	"""Remplace table.py::team_print() pour l'affichage console d'un effectif
	de sélection : team_print() indexait le joueur à des positions FIXES
	(team[0]..team[21]), une convention héritée de l'ancienne
	national_selection() qui garantissait toujours exactement 22 joueurs
	dans un ordre précis. L'effectif réaliste (cf. _select_national_squad)
	peut être plus court (petite sélection avec peu de joueurs suivis dans
	la base) voire vide : indexer directement à team[21] y provoquait une
	IndexError qui interrompait toute la simulation dès qu'une telle
	sélection atteignait une finale. Ici, on se contente d'afficher ce qui
	existe réellement, sans aucune hypothèse de taille ou d'ordre."""
	if not squad:
		print("(aucun joueur suivi pour cette sélection)")
		return
	for p in squad:
		print(f"{p.post.abrv} : {p.name} ({p.club})")

def _find_nation(nlist, name):
	"""Retrouve l'objet Nation courant (niveau à jour CETTE saison) à partir
	d'un nom persisté d'une saison sur l'autre dans qualif_state (cf.
	_rebuild_from_names ci-dessous)."""
	for nation in nlist:
		if nation.nom == name:
			return nation
	return None


def _rebuild_from_names(nlist, names, label):
	"""Reconstruit, à partir d'une liste de NOMS de nations (persistée d'une
	saison à l'autre dans qualif_state, cf. les fonctions _*_qualif_phase1
	ci-dessous), des proxys Club \"frais\" — nouvel historique, niveau
	atq/défense recalculé sur CETTE saison — dans le MÊME ORDRE que la liste
	d'origine : l'ordre importe pour tous les découpages en tranches (ex.
	l'entrelacement des groupes AFC, les indices négatifs des \"byes\" OFC...).

	Contrairement à _advance(), on NE reporte PAS l'historique : les matchs
	de la 1ère moitié des qualifications ont déjà été joués (et comptabilisés
	sur la fiche nation) la saison de Ligue des Nations précédente ; il ne
	reste plus qu'à repartir des forces ACTUELLES de chaque nation pour la
	suite des qualifications, exactement comme le ferait un _nation_club()
	tout neuf en début de saison."""
	return [_nation_club(_find_nation(nlist, name), label) for name in names]


@_comp_mod._staged("leg")  # v11.6.4
def _classic_league_leg(dico, leg, competition="Championnat"):
	"""Joue UNE SEULE manche (aller ou retour) d'un mini-championnat qui,
	joué en un seul appel à classic_league(), dispute déjà les deux manches
	(dico[k] reçoit dico[a] ET dico[a] reçoit dico[k], pour tout couple).
	Utilisé pour étaler sur deux saisons les qualifications qui ne comptent
	qu'un seul \"tour\" au sens compétition (CONMEBOL pour la Coupe du Monde,
	Coupe d'Asie des Nations) : la manche aller se joue pendant la Ligue des
	Nations qui précède, la manche retour l'année de la compétition (cf.
	_apply_carried_points, qui rajoute ensuite les points de la manche aller
	sur les proxys frais de la manche retour).

	`leg=\"aller\"` : dico[k] reçoit dico[a] à domicile pour tout k < a.
	`leg=\"retour\"` : le symétrique, pour tout k > a. Les deux manches mises
	côte à côte couvrent exactement les mêmes rencontres qu'un
	classic_league(), une fois chacune — à condition que `dico` soit dans le
	MÊME ORDRE aux deux manches (cf. _rebuild_from_names)."""
	starts = {id(c): len(c.historique) for c in dico if c is not None}   # v12.7.0
	for k in range(len(dico)):
		for a in range(len(dico)):
			if dico[k] == dico[a]:
				continue
			if leg == "aller" and k < a:
				dico[k].match(dico[a], competition=competition)
			elif leg == "retour" and k > a:
				dico[k].match(dico[a], competition=competition)
	_comp_mod.tag_phase_tour(dico, starts, competition)   # v12.7.0 : tour « Qualifications » / « Phase de groupes » sur la manche jouée
	return dico


def _apply_carried_points(dico, points_by_name):
	"""Ajoute au `.point` de chaque proxy fraîchement recréé pour la manche
	retour (cf. _rebuild_from_names) les points déjà engrangés à la manche
	aller (`points_by_name`, {nom: points}, cf. _classic_league_leg) — pour
	obtenir, une fois la manche retour jouée, un classement identique à celui
	d'un classic_league() joué en une seule fois sur les deux manches."""
	for team in dico:
		team.point += points_by_name.get(team.nom, 0)
	return dico


def _count_international_matches(nlist):
	"""Compte, pour chaque nation, le nombre de matchs internationaux déjà
	joués cette saison — en additionnant l'historique de tous ses proxys
	déjà enregistrés dans _NATION_PROXY_REGISTRY (un proxy par tour de
	compétition, cf. _nation_club/_advance/_enter_tournament). Une nation
	n'ayant encore joué aucun match cette saison (ex. éliminée dès les
	qualifications d'une compétition à laquelle elle n'était même pas
	inscrite, ou simplement pas de tournoi cette année-là) obtient 0."""
	counts = {n.nom: 0 for n in nlist}
	for proxy in _NATION_PROXY_REGISTRY:
		counts[proxy.nom] = counts.get(proxy.nom, 0) + len(proxy.historique)
	return counts


def _friendlies(nlist, min_matches=2, label="Match Amical"):
	"""Complète, pour chaque nation n'ayant pas atteint `min_matches`
	matchs internationaux cette saison (Coupe du Monde, Euro, Ligue des
	Nations, qualifications... déjà joués plus haut dans national()), un
	ou plusieurs matchs amicaux — jusqu'à ce que toutes les nations aient
	atteint le quota.

	Appariement par NIVEAU proche (`nv`), indépendamment du continent : à
	chaque tour, on prend la nation la plus \"en manque\" de matchs (triée
	par `nv` avec les autres nations en manque pour rester réaliste), et on
	lui trouve l'adversaire de niveau le plus proche parmi les nations qui
	ont, elles aussi, encore besoin de matchs — ou, s'il n'en reste
	qu'une, parmi TOUTES les nations (peu importe qu'elles aient déjà leur
	quota : mieux vaut leur faire jouer un match amical de plus que de
	laisser une nation sous le quota).

	Ces matchs passent par le même `_nation_club` + `Club.match()` que
	n'importe quel autre match international (Coupe du Monde, Euro...) :
	ils sont donc enregistrés dans _NATION_PROXY_REGISTRY exactement comme
	les autres, et se retrouveront fusionnés dans `nation_historique_par_nom`
	par `national()`, avec les mêmes conséquences pour la fiche nation, les
	statistiques des joueurs sélectionnés (buts/passes) et le classement
	Top Matchs — seule l'étiquette de compétition (\"Match Amical\") change."""
	counts = _count_international_matches(nlist)
	# Filet de sécurité anti-boucle infinie : le nombre d'itérations est
	# borné par le déficit total à combler, qui décroît strictement à
	# chaque tour (cf. boucle ci-dessous) — cette limite ne devrait donc
	# jamais être atteinte en pratique.
	max_iterations = len(nlist) * max(min_matches, 1) + 10
	for _ in range(max_iterations):
		needy = [n for n in nlist if counts.get(n.nom, 0) < min_matches]
		if not needy:
			break
		needy.sort(key=lambda n: n.nv)
		home = needy[0]
		pool = [n for n in needy[1:] if n.nom != home.nom]
		if not pool:
			pool = [n for n in nlist if n.nom != home.nom]
		if not pool:
			break
		opp = min(pool, key=lambda n: abs(n.nv - home.nv))
		home_team = _nation_club(home, label)
		opp_team = _nation_club(opp, label)
		home_team.match(opp_team, competition=label)
		counts[home.nom] = counts.get(home.nom, 0) + 1
		counts[opp.nom] = counts.get(opp.nom, 0) + 1
	return nlist


def _world_cup_qualif_phase1(nlist, b):
	"""Joue, pendant la saison de Ligue des Nations qui précède la Coupe du
	Monde `b`, la PREMIÈRE MOITIÉ des qualifications des confédérations NON
	européennes — dans la vraie vie, ces campagnes démarrent bien avant
	l'année du Mondial, contrairement à l'UEFA qui joue le plus gros de ses
	qualifications l'année même (l'UEFA n'est donc PAS concernée ici, et
	reste inchangée dans world_cup()).

	Ne renvoie AUCUN objet Club : seulement des NOMS, à charge pour
	world_cup() de reconstruire des proxys frais l'année du Mondial (cf.
	_rebuild_from_names) — l'historique de CETTE saison (Ligue des Nations)
	est déjà capturé/flushé par national() normalement, comme n'importe quel
	autre match international joué cette année-là."""
	label = "Coupe du Monde - Qualifications"
	phase1 = {}

	#OFC : seul le 1er tour (cup_4 des 4 moins bien classés) est avancé —
	# les autres nations ont un \"bye\" jusqu'au 2nd tour, qu'elles jouent
	# encore fraîches l'année du Mondial.
	ofc_names = [n.nom for n in nlist if n.cont == "Océanie"]
	ofc_teams = [_nation_club(n, label) for n in nlist if n.cont == "Océanie"]
	print(f"Coupe du Monde {b} : Qualification Océanie - 1er Tour (Ligue des Nations) :")
	ofc_participants = {}
	ofc_1st_turn_winner = cup_4([ofc_teams[-1], ofc_teams[-2], ofc_teams[-3], ofc_teams[-4]], competition=label, participants=ofc_participants)
	_register_all(ofc_participants)
	phase1["ofc_names"] = ofc_names
	phase1["ofc_r1_winner"] = ofc_1st_turn_winner[0].nom
	print("---")

	#CONMEBOL : manche aller du mini-championnat (la manche retour se joue
	# l'année du Mondial, cf. world_cup()).
	conmebol_names = [n.nom for n in nlist if n.cont == "Amérique du Sud"]
	conmebol_teams = [_nation_club(n, label) for n in nlist if n.cont == "Amérique du Sud"]
	print(f"Coupe du Monde {b} : Qualification Amérique du Sud - Manche Aller (Ligue des Nations) :")
	conmebol_teams = _classic_league_leg(conmebol_teams, "aller", competition=label)
	phase1["conmebol_names"] = conmebol_names
	phase1["conmebol_points_aller"] = {t.nom: t.point for t in conmebol_teams}
	print("---")

	#CAF : seul le 1er tour (9 groupes de 6) est avancé — les vainqueurs de
	# groupe sont déjà, dans les faits, qualifiés pour le Mondial.
	caf_teams = [_nation_club(n, label) for n in nlist if n.cont == "Afrique"]
	print(f"Coupe du Monde {b} : Qualification Afrique - 1er Tour (Ligue des Nations) :")
	caf_group_winners, caf_group_runnersup = [], []
	for l in range(9):
		groups = [caf_teams[i*9 + l] for i in range(6)]
		groups = table_league(classic_league(groups, competition=label))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		caf_group_winners.append(groups[0].nom)
		caf_group_runnersup.append(groups[1].nom)
	print(f"{', '.join(caf_group_winners)} seront au Mondiale {b} !")
	phase1["caf_group_winners"] = caf_group_winners
	phase1["caf_group_runnersup"] = caf_group_runnersup
	print("---")

	#CONCACAF : seul le 1er tour (7 groupes de 5) est avancé.
	concacaf_teams = [_nation_club(n, label) for n in nlist if n.cont == "Amérique du Nord"]
	print(f"Coupe du Monde {b} : Qualification Amérique du Nord - 1er Tour (Ligue des Nations) :")
	concacaf_group_top1, concacaf_group_top2 = [], []
	for l in range(7):
		groups = [concacaf_teams[i*7 + l] for i in range(5)]
		groups = table_league(group_1m(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		concacaf_group_top1.append(groups[0].nom)
		concacaf_group_top2.append(groups[1].nom)
	phase1["concacaf_group_top1"] = concacaf_group_top1
	phase1["concacaf_group_top2"] = concacaf_group_top2
	print("---")

	#AFC : 1er ET 2nd tour (sur les 5 que compte la zone) sont avancés —
	# c'est le tour où se jouent les barrages préliminaires + le 1er tour de
	# groupes, très en amont dans le vrai calendrier AFC.
	afc_names = [n.nom for n in nlist if n.cont == "Asie"]
	afc_teams = [_nation_club(n, label) for n in nlist if n.cont == "Asie"]
	print(f"Coupe du Monde {b} : Qualification Asie - 1er Tour (Ligue des Nations) :")
	afc_2nd_turn_teams = []
	afc_participants = {}
	for l in range(11):
		turn = cup_2([afc_teams[len(afc_teams)-1 - 2*l], afc_teams[len(afc_teams)-2 - 2*l]], competition=label, participants=afc_participants)
		afc_2nd_turn_teams.append(turn[0])
	for loop in range(25):
		afc_2nd_turn_teams.append(afc_teams[loop])
	_register_all(afc_participants)
	print(f"Coupe du Monde {b} : Qualification Asie - 2nd Tour (Ligue des Nations) :")
	afc_r2_survivors = []
	for l in range(9):
		groups = [afc_2nd_turn_teams[i*9 + l] for i in range(4)]
		groups = table_league(classic_league(groups, competition=label))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		afc_r2_survivors.append(groups[0].nom)
		afc_r2_survivors.append(groups[1].nom)
	phase1["afc_r2_survivors"] = afc_r2_survivors
	print("---")

	return phase1


def _can_qualif_phase1(nlist, b):
	"""Joue, pendant la Ligue des Nations qui précède la CAN `b`, le 1er tour
	(9 groupes de 6) des qualifications africaines. Le 2nd tour (repêchage
	des 3èmes de groupe) et le tournoi final restent joués l'année de la CAN
	(cf. can())."""
	label = "Coupe d'Afrique des Nations - Qualifications"
	caf_teams = [_nation_club(n, label) for n in nlist if n.cont == "Afrique"]
	print(f"CAN {b} : Qualification - 1er Tour (Ligue des Nations) :")
	top1, top2, third = [], [], []
	for l in range(9):
		groups = [caf_teams[i*9 + l] for i in range(6)]
		groups = table_league(classic_league(groups, competition=label))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		top1.append(groups[0].nom)
		top2.append(groups[1].nom)
		third.append(groups[2].nom)
	print(f"{', '.join(top1 + top2)} seront à la CAN {b} !")
	print("---")
	return {"top1": top1, "top2": top2, "third": third}


def _copa_qualif_phase1(nlist, b):
	"""Joue, pendant la Ligue des Nations qui précède la Copa América `b`, le
	1er tour (9 groupes de 5, CONCACAF + CONMEBOL) des qualifications. Le 2nd
	tour (repêchage des 3èmes de groupe) et le tournoi final restent joués
	l'année de la Copa América (cf. copa_america())."""
	label = "Copa América - Qualifications"
	teams = [_nation_club(n, label) for n in nlist if n.cont == "Amérique du Nord"]
	teams += [_nation_club(n, label) for n in nlist if n.cont == "Amérique du Sud"]
	print(f"Copa América {b} : Qualification - 1er Tour (Ligue des Nations) :")
	top1, top2, third = [], [], []
	for l in range(9):
		groups = [teams[i*9 + l] for i in range(5)]
		groups = table_league(classic_league(groups, competition=label))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		top1.append(groups[0].nom)
		top2.append(groups[1].nom)
		third.append(groups[2].nom)
	print(f"{', '.join(top1 + top2)} seront à la Copa América {b} !")
	print("---")
	return {"top1": top1, "top2": top2, "third": third}


# v13.7.7 : REFORME DES POULES DE QUALIFICATION DE LA COUPE D'ASIE. Avant : 2 groupes de 23 nations en aller-retour (44 matchs, soit 22 par nation et par saison),
# puis 7 matchs de phase finale : jusqu'à 29 matchs de sélection par an (le Japon, l'Iran ou la Corée du Sud dépassaient les 60 matchs avec leur club), contre 12 à 15 dans la
# réalité. Désormais : AFC_QUALIF_GROUPS poules de 5 ou 6 nations (46 nations = 6 poules de 6 et 2 poules de 5), tirées en SERPENTIN d'après le classement des nations
# (chaque poule reçoit une nation de chaque chapeau : poules équilibrées), en aller-retour étalé sur deux saisons comme avant : 4 à 5 matchs de qualification par nation
# et par saison (8 ou 10 au total). Les AFC_QUALIF_SLOTS_PER_GROUP premiers de chaque poule se qualifient (8 x 3 = 24 équipes, comme avant).
AFC_QUALIF_GROUPS = 8
AFC_QUALIF_SLOTS_PER_GROUP = 3


# v13.7.7 : tirage en serpentin de `teams` (classées de la plus forte à la plus faible) en `n_groups` poules : chapeau 1 = les `n_groups` meilleures, etc. ; le sens du tirage
# s'inverse à chaque chapeau, donc les poules incomplètes (46 nations / 8 poules : 2 poules de 5) sont celles des têtes de série.
def _snake_groups(teams, n_groups):
	groups = [[] for _ in range(n_groups)]
	for i, t in enumerate(teams):
		pot, pos = divmod(i, n_groups)
		groups[pos if pot % 2 == 0 else n_groups - 1 - pos].append(t)
	return groups


def _coupe_asie_qualif_phase1(nlist, b):
	"""Joue, pendant la Ligue des Nations qui précède la Coupe d'Asie `b`, la
	manche ALLER des poules de qualification (v13.7.7 : AFC_QUALIF_GROUPS poules
	de 5 ou 6 nations tirées en serpentin) — la manche retour se joue l'année de
	la Coupe d'Asie (cf. coupe_asie()), les deux manches mises ensemble équivalant
	au mini-championnat aller-retour unique de chaque poule."""
	label = "Coupe d'Asie des Nations - Qualifications"
	asia_teams = [_nation_club(n, label) for n in nlist if n.cont == "Asie"]
	print(f"Coupe d'Asie {b} : Qualification - Manche Aller (Ligue des Nations) :")
	groups_names, groups_points = [], []
	# v13.7.7 : poules de 5-6 nations (tirage en serpentin) au lieu de 2 groupes de 23
	for l, groups in enumerate(_snake_groups(asia_teams, AFC_QUALIF_GROUPS)):
		groups = _classic_league_leg(groups, "aller", competition=label)
		print(f"Groupe {chr(65+l)} :")
		groups_names.append([t.nom for t in groups])
		groups_points.append({t.nom: t.point for t in groups})
	print("---")
	# "format" = 2 : poules réformées en v13.7.7 (un état de qualification sauvegardé avant la réforme, sans cette clé, est joué selon l'ancien format, cf. coupe_asie)
	return {"format": 2, "groups_names": groups_names, "groups_points": groups_points}


def world_cup(nlist, plist, b, result, club_list, nation_squads, phase1=None):
	# Dict partagé par tous les mini-tournois cup_4/cup_2 des qualifications
	# (OFC, CAF, AFC) : capture aussi les équipes éliminées à ces tours (cf.
	# cup_4/cup_2, participants), sans quoi seules celles qui passaient au
	# tour suivant via _advance() voyaient leurs matchs de qualification
	# conservés.
	wc_qualif_participants = {}
	phase1 = phase1 or _world_cup_qualif_phase1(nlist, b)

	#OFC Qualifiers (1er tour joué la saison de Ligue des Nations précédente, cf. _world_cup_qualif_phase1) :
	ofc_teams = _rebuild_from_names(nlist, phase1["ofc_names"], "Coupe du Monde - Qualifications")
	ofc_r1_winner = _nation_club(_find_nation(nlist, phase1["ofc_r1_winner"]), "Coupe du Monde - Qualifications")
	print("Coupe du Monde : Qualification Océanie - 2nd Tour :")
	ofc_2nd_turn_group_a = [ofc_r1_winner, ofc_teams[len(ofc_teams)-6], ofc_teams[len(ofc_teams)-8], ofc_teams[len(ofc_teams)-10]]
	print("Groupe A :")
	ofc_2nd_turn_group_a = table_league(classic_league(ofc_2nd_turn_group_a))
	for l in range(len(ofc_2nd_turn_group_a)):
		print(f"{l+1} - {ofc_2nd_turn_group_a[l].nom} : {ofc_2nd_turn_group_a[l].point}")
	ofc_2nd_turn_group_b = [ofc_teams[len(ofc_teams)-5], ofc_teams[len(ofc_teams)-7], ofc_teams[len(ofc_teams)-9], ofc_teams[len(ofc_teams)-11]]
	print("Groupe B :")
	ofc_2nd_turn_group_b = table_league(classic_league(ofc_2nd_turn_group_b))
	for l in range(len(ofc_2nd_turn_group_b)):
		print(f"{l+1} - {ofc_2nd_turn_group_b[l].nom} : {ofc_2nd_turn_group_b[l].point}")
	print("Coupe du Monde : Qualification Océanie - 3eme Tour :")
	ofc_3rd_turn_winner = cup_4([_advance(ofc_2nd_turn_group_b[0]), _advance(ofc_2nd_turn_group_a[0]), _advance(ofc_2nd_turn_group_b[1]), _advance(ofc_2nd_turn_group_a[1])], competition="Coupe du Monde - Qualifications", participants=wc_qualif_participants)
	print(f"{ofc_3rd_turn_winner[0].nom} sera au Mondiale {b} !")
	print("---")

	#CONMEBOL Qualifiers (manche aller jouée la saison de Ligue des Nations précédente, cf. _world_cup_qualif_phase1) :
	conmebol_teams = _rebuild_from_names(nlist, phase1["conmebol_names"], "Coupe du Monde - Qualifications")
	print("Coupe du Monde : Qualification Amérique du Sud - Manche Retour :")
	conmebol_teams = _classic_league_leg(conmebol_teams, "retour", competition="Coupe du Monde - Qualifications")
	conmebol_teams = _apply_carried_points(conmebol_teams, phase1["conmebol_points_aller"])
	conmebol_league = table_league(conmebol_teams)
	for l in range(len(conmebol_league)):
		print(f"{l+1} - {conmebol_league[l].nom} : {conmebol_league[l].point}")
	print(f"{conmebol_league[0].nom}, {conmebol_league[1].nom}, {conmebol_league[2].nom}, {conmebol_league[3].nom}, {conmebol_league[4].nom}, {conmebol_league[5].nom} seront au Mondiale {b} !")
	print("---")

	#CAF Qualifiers (1er tour joué la saison de Ligue des Nations précédente, cf. _world_cup_qualif_phase1) :
	caf_1st_turn_winner = []
	for l in range(9):
		caf_1st_turn_winner.append([
			_nation_club(_find_nation(nlist, phase1["caf_group_winners"][l]), "Coupe du Monde - Qualifications"),
			_nation_club(_find_nation(nlist, phase1["caf_group_runnersup"][l]), "Coupe du Monde - Qualifications"),
		])
	print("Coupe du Monde : Qualification Afrique - 2nd Tour :")
	caf_2nd_turn_table = []
	for new_lvl in range(9):
		caf_2nd_turn_table.append(caf_1st_turn_winner[new_lvl][1])
	caf_2nd_turn_table = table_league(caf_2nd_turn_table)
	caf_2nd_turn_winner = cup_4([_advance(caf_2nd_turn_table[0]), _advance(caf_2nd_turn_table[1]), _advance(caf_2nd_turn_table[2]), _advance(caf_2nd_turn_table[3])], competition="Coupe du Monde - Qualifications", participants=wc_qualif_participants)
	print("---")

	#CONCACAF Qualifiers (1er tour joué la saison de Ligue des Nations précédente, cf. _world_cup_qualif_phase1) :
	concacaf_2nd_turn_winner = []
	for l in range(7):
		concacaf_2nd_turn_winner.append([
			_nation_club(_find_nation(nlist, phase1["concacaf_group_top1"][l]), "Coupe du Monde - Qualifications"),
			_nation_club(_find_nation(nlist, phase1["concacaf_group_top2"][l]), "Coupe du Monde - Qualifications"),
		])
	print("Coupe du Monde : Qualification Amérique du Nord - 2nd Tour :")
	concacaf_3rd_turn_teams = []
	for new_lvl in range(7):
		concacaf_3rd_turn_teams.append(_advance(concacaf_2nd_turn_winner[new_lvl][0]))
		concacaf_3rd_turn_teams.append(_advance(concacaf_2nd_turn_winner[new_lvl][1]))
	concacaf_3rd_turn_winner = [] 
	for l in range(2):
		groups = []
		for i in range(7):
			groups.append(concacaf_3rd_turn_teams[i*2 + l])
		groups = table_league(classic_league(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		concacaf_3rd_turn_winner.append(groups)
	print(f"{concacaf_3rd_turn_winner[0][0].nom}, {concacaf_3rd_turn_winner[0][1].nom}, {concacaf_3rd_turn_winner[0][2].nom}, {concacaf_3rd_turn_winner[1][0].nom}, {concacaf_3rd_turn_winner[1][1].nom}, {concacaf_3rd_turn_winner[1][2].nom}, seront au Mondiale {b} !")
	print("---")

	#AFC Qualifiers (1er et 2nd tour joués la saison de Ligue des Nations précédente, cf. _world_cup_qualif_phase1) :
	afc_3rd_turn_teams = _rebuild_from_names(nlist, phase1["afc_r2_survivors"], "Coupe du Monde - Qualifications")
	print("Coupe du Monde : Qualification Asie - 3eme Tour :")
	afc_3rd_turn_winner = []
	afc_4th_turn_teams = []
	for l in range(3):
		groups = []
		for i in range(6):
			groups.append(afc_3rd_turn_teams[i*3 + l])
		groups = table_league(classic_league(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		afc_3rd_turn_winner.append(groups)
		afc_4th_turn_teams.append(_advance(groups[2]))
		afc_4th_turn_teams.append(_advance(groups[3]))
	print(f"{afc_3rd_turn_winner[0][0].nom}, {afc_3rd_turn_winner[0][1].nom}, {afc_3rd_turn_winner[1][0].nom}, {afc_3rd_turn_winner[1][1].nom}, {afc_3rd_turn_winner[2][0].nom}, {afc_3rd_turn_winner[2][1].nom}, seront au Mondiale {b} !")
	print("Coupe du Monde : Qualification Asie - 4eme Tour :")
	afc_4th_turn_winner = []
	afc_5th_turn_teams = []
	for l in range(2):
		groups = []
		for i in range(3):
			groups.append(afc_4th_turn_teams[i*2 + l])
		groups = table_league(classic_league(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		afc_4th_turn_winner.append(groups)
		afc_5th_turn_teams.append(_advance(groups[1]))
	print(f"{afc_4th_turn_winner[0][0].nom}, {afc_4th_turn_winner[1][0].nom}, seront au Mondiale {b} !")
	print("Coupe du Monde : Qualification Asie - 5eme Tour :")
	afc_5th_turn_winner = cup_2([afc_5th_turn_teams[0], afc_5th_turn_teams[1]], competition="Coupe du Monde - Qualifications", participants=wc_qualif_participants)
	print("---")

	#UEFA Qualifiers:
	uefa_teams = []
	for k in range(len(nlist)):
		if nlist[k].cont == "Europe":
			uefa_teams.append(_nation_club(nlist[k], "Coupe du Monde - Qualifications"))
	print("Coupe du Monde : Qualification Europe - 1er Tour :")
	uefa_1st_turn_winner = []
	uefa_2nd_turn_teams = []
	for l in range(11):
		groups = []
		for i in range(5):
			groups.append(uefa_teams[i*11 + l])
		groups = table_league(classic_league(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		uefa_1st_turn_winner.append(groups)
		uefa_2nd_turn_teams.append(_advance(groups[1]))
	print(f"{uefa_1st_turn_winner[0][0].nom}, {uefa_1st_turn_winner[1][0].nom}, {uefa_1st_turn_winner[2][0].nom}, {uefa_1st_turn_winner[3][0].nom}, {uefa_1st_turn_winner[4][0].nom}, {uefa_1st_turn_winner[5][0].nom}, {uefa_1st_turn_winner[6][0].nom}, {uefa_1st_turn_winner[7][0].nom}, {uefa_1st_turn_winner[8][0].nom}, {uefa_1st_turn_winner[9][0].nom}, {uefa_1st_turn_winner[10][0].nom}, seront au Mondiale {b} !")
	print("Coupe du Monde : Qualification Europe - 2nd Tour :")
	uefa_2nd_turn_winner = table_league(group_1m(uefa_2nd_turn_teams))
	for t in range(len(uefa_2nd_turn_winner)):
		print(f"{t+1} - {uefa_2nd_turn_winner[t].nom} : {uefa_2nd_turn_winner[t].point}")
	print(f"{uefa_2nd_turn_winner[0].nom}, {uefa_2nd_turn_winner[1].nom}, {uefa_2nd_turn_winner[2].nom}, {uefa_2nd_turn_winner[3].nom}, {uefa_2nd_turn_winner[4].nom}, seront au Mondiale {b} !")
	print("---")

	#Barrages Intercontinentaux
	print("Coupe du Monde : Barrages Intercontinentaux :")
	barrage_teams = [_advance(ofc_3rd_turn_winner[1]), _advance(conmebol_league[6]), _advance(caf_2nd_turn_winner[0]), _advance(concacaf_3rd_turn_winner[0][3]), _advance(concacaf_3rd_turn_winner[1][3]), _advance(afc_5th_turn_winner[0])]
	barrage_winners = table_league(group_1m(barrage_teams))
	for t in range(len(barrage_winners)):
		print(f"{t+1} - {barrage_winners[t].nom} : {barrage_winners[t].point}")
	print(f"{barrage_winners[0].nom}, {barrage_winners[1].nom} seront au Mondiale {b} !")
	print("---")
	_register_all(wc_qualif_participants)

	#Coupe du Monde
	world_cup_teams = [barrage_winners[0], barrage_winners[1], uefa_2nd_turn_winner[0], uefa_2nd_turn_winner[1], uefa_2nd_turn_winner[2], uefa_2nd_turn_winner[3], uefa_2nd_turn_winner[4], uefa_1st_turn_winner[0][0], uefa_1st_turn_winner[1][0], uefa_1st_turn_winner[2][0], uefa_1st_turn_winner[3][0], uefa_1st_turn_winner[4][0], uefa_1st_turn_winner[5][0], uefa_1st_turn_winner[6][0], uefa_1st_turn_winner[7][0], uefa_1st_turn_winner[8][0], uefa_1st_turn_winner[9][0], uefa_1st_turn_winner[10][0], afc_3rd_turn_winner[0][0], afc_3rd_turn_winner[0][1], afc_3rd_turn_winner[1][0], afc_3rd_turn_winner[1][1], afc_3rd_turn_winner[2][0], afc_3rd_turn_winner[2][1], afc_4th_turn_winner[0][0], afc_4th_turn_winner[1][0], concacaf_3rd_turn_winner[0][0], concacaf_3rd_turn_winner[0][1], concacaf_3rd_turn_winner[0][2], concacaf_3rd_turn_winner[1][0], concacaf_3rd_turn_winner[1][1], concacaf_3rd_turn_winner[1][2], caf_1st_turn_winner[0][0], caf_1st_turn_winner[1][0], caf_1st_turn_winner[2][0], caf_1st_turn_winner[3][0], caf_1st_turn_winner[4][0], caf_1st_turn_winner[5][0], caf_1st_turn_winner[6][0], caf_1st_turn_winner[7][0], caf_1st_turn_winner[8][0], conmebol_league[0], conmebol_league[1], conmebol_league[2], conmebol_league[3], conmebol_league[4], conmebol_league[5], ofc_3rd_turn_winner[0]]
	world_cup_teams = table_special(world_cup_teams, "atq") 
	world_cup_teams = [_enter_tournament(t, "Coupe du Monde") for t in world_cup_teams]
	print("Coupe du Monde : Phase de Groupe :")
	r16th_teams = []
	best_third = []
	groups_detail = []
	for l in range(12):
		groups = []
		for i in range(4):
			groups.append(world_cup_teams[i*12 + l])
		# v11.7.5 : repère d'historique avant la phase de groupes (matchs de chaque équipe affichés au survol)
		_mk = phase_mark(groups)
		groups = table_league(group_1m(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		groups_detail.append({
			"name": f"Groupe {chr(65+l)}",
			# v11.7.5 : + "matches" (adversaires affrontés et scores, pour l'infobulle du classement)
			"table": [{"rank": t + 1, "name": groups[t].nom, "points": groups[t].point, "matches": phase_matches(groups[t], _mk)} for t in range(len(groups))],
		})
		r16th_teams.append(_advance(groups[0]))
		r16th_teams.append(_advance(groups[1]))
		best_third.append(_advance(groups[2]))
	best_third = table_league(best_third)
	for t in range(8):
		r16th_teams.append(_advance(best_third[t]))
	print("---")
	print("Coupe du Monde - Phase éliminatoire :")
	rounds_detail = {}
	wc_participants = {}
	wc_winner = cup_32(r16th_teams, rounds=rounds_detail, competition="Coupe du Monde", participants=wc_participants)
	attach_penalty_shooters(rounds_detail, plist, squads=nation_squads)
	_register_all(wc_participants)
	for i in range(len(nlist)):
		if nlist[i].nom == wc_winner[0].nom:
			nlist[i].wc += 1
	wc_winner_nation = []
	for k in range(len(nlist)):
		if nlist[k].nom == wc_winner[0].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == wc_winner[1].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == wc_winner[2].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == wc_winner[3].nom:
			wc_winner_nation.append(nlist[k])
	print("---")
	national_team_winner, national_team_finalist, national_team_third, national_team_fourth = _squads_for_top4(
		nation_squads, wc_winner_nation, "wc"
	)
	print(f"L'équipe de {wc_winner[0].nom} :")
	_print_squad(national_team_winner)
	print("---")
	print(f"Face à l'équipe de {wc_winner[1].nom} :")
	_print_squad(national_team_finalist)
	team_comp = []
	for k in range(len(national_team_winner)):
		team_comp.append(national_team_winner[k])
	for k in range(len(national_team_finalist)):
		team_comp.append(national_team_finalist[k])
	for k in range(len(national_team_third)):
		team_comp.append(national_team_third[k])
	for k in range(len(national_team_fourth)):
		team_comp.append(national_team_fourth[k])
	print("---")
	teamofthcomp(team_comp, "the World Cup", wc_winner_nation[0])
	totc_eleven, potc_dict = team_of_competition_dict(team_comp, wc_winner_nation[0])
	print("---")
	# Niveau FIFA : le vainqueur et les 3 autres demi-finalistes progressent
	# (aucune pénalité pour les autres nations — cf. discussion refactoring).
	nlist = new_fifa_lvl(nlist, [], [wc_winner_nation[0]], 10)
	nlist = new_fifa_lvl(nlist, [], wc_winner_nation[1:4], 4)
	return nlist, plist, {
		"label": "Coupe du Monde", "champion": wc_winner[0].nom, "finaliste": wc_winner[1].nom, "annee": b,
		"champion_lineup": national_lineup_dict_from_squad(national_team_winner, wc_winner_nation[0], slots=club_tactic_slots(wc_winner_nation[0].nom)), "finaliste_lineup": national_lineup_dict_from_squad(national_team_finalist, wc_winner_nation[1], slots=club_tactic_slots(wc_winner_nation[1].nom)),
		# Noms à plat des joueurs des 4 demi-finalistes, exploités par le score
		# composite du Ballon d'Or (cf. players.py::_bo_score) pour distinguer
		# vainqueur / finaliste / demi-finaliste d'une compétition internationale.
		"champion_names": [p.name for p in national_team_winner], "finaliste_names": [p.name for p in national_team_finalist],
		"demi_names": [p.name for p in national_team_third] + [p.name for p in national_team_fourth],
		"groups": groups_detail, "seizieme": rounds_detail.get("seizieme"), "huitiemes": rounds_detail.get("huitiemes"),
		"quarts": rounds_detail.get("quarts"), "demi": rounds_detail.get("demi"), "finale": rounds_detail.get("finale"),
		"team_of_competition": totc_eleven, "player_of_competition": potc_dict,
	}

def euro(nlist, plist, b, result, club_list, nation_squads):
	#Qualifiers:
	uefa_teams = []
	for k in range(len(nlist)):
		if nlist[k].cont == "Europe":
			uefa_teams.append(_nation_club(nlist[k], "Euro - Qualifications"))
	print(f"Euro {b} : Qualification - 1er Tour :")
	uefa_1st_turn_winner = []
	uefa_2nd_turn_teams = []
	for l in range(11):
		groups = []
		for i in range(5):
			groups.append(uefa_teams[i*11 + l])
		groups = table_league(classic_league(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		uefa_1st_turn_winner.append(groups)
		uefa_2nd_turn_teams.append(_advance(groups[2]))
	print(f"{uefa_1st_turn_winner[0][0].nom}, {uefa_1st_turn_winner[1][0].nom}, {uefa_1st_turn_winner[2][0].nom}, {uefa_1st_turn_winner[3][0].nom}, {uefa_1st_turn_winner[4][0].nom}, {uefa_1st_turn_winner[5][0].nom}, {uefa_1st_turn_winner[6][0].nom}, {uefa_1st_turn_winner[7][0].nom}, {uefa_1st_turn_winner[8][0].nom}, {uefa_1st_turn_winner[9][0].nom}, {uefa_1st_turn_winner[10][0].nom}, {uefa_1st_turn_winner[0][1].nom}, {uefa_1st_turn_winner[1][1].nom}, {uefa_1st_turn_winner[2][1].nom}, {uefa_1st_turn_winner[3][1].nom}, {uefa_1st_turn_winner[4][1].nom}, {uefa_1st_turn_winner[5][1].nom}, {uefa_1st_turn_winner[6][1].nom}, {uefa_1st_turn_winner[7][1].nom}, {uefa_1st_turn_winner[8][1].nom}, {uefa_1st_turn_winner[9][1].nom}, {uefa_1st_turn_winner[10][1].nom} seront à l'Euro {b} !")
	print(f"Euro {b} : Qualification - 2nd Tour :")
	uefa_2nd_turn_winner = table_league(group_1m(uefa_2nd_turn_teams))
	for t in range(len(uefa_2nd_turn_winner)):
		print(f"{t+1} - {uefa_2nd_turn_winner[t].nom} : {uefa_2nd_turn_winner[t].point}")
	print(f"{uefa_2nd_turn_winner[0].nom} et {uefa_2nd_turn_winner[1].nom} seront à l'Euro {b} !")
	print("---")

	#Euro
	euro_teams = [uefa_1st_turn_winner[0][0], uefa_1st_turn_winner[1][0], uefa_1st_turn_winner[2][0], uefa_1st_turn_winner[3][0], uefa_1st_turn_winner[4][0], uefa_1st_turn_winner[5][0], uefa_1st_turn_winner[6][0], uefa_1st_turn_winner[7][0], uefa_1st_turn_winner[8][0], uefa_1st_turn_winner[9][0], uefa_1st_turn_winner[10][0], uefa_1st_turn_winner[0][1], uefa_1st_turn_winner[1][1], uefa_1st_turn_winner[2][1], uefa_1st_turn_winner[3][1], uefa_1st_turn_winner[4][1], uefa_1st_turn_winner[5][1], uefa_1st_turn_winner[6][1], uefa_1st_turn_winner[7][1], uefa_1st_turn_winner[8][1], uefa_1st_turn_winner[9][1], uefa_1st_turn_winner[10][1], uefa_2nd_turn_winner[0], uefa_2nd_turn_winner[1]]
	euro_teams = table_special(euro_teams, "atq") 
	euro_teams = [_enter_tournament(t, "Euro") for t in euro_teams]
	print(f"Euro {b} : Phase de Groupe :")
	r8th_teams = []
	best_third = []
	groups_detail = []
	for l in range(6):
		groups = []
		for i in range(4):
			groups.append(euro_teams[i*6 + l])
		# v11.7.5 : repère d'historique avant la phase de groupes (matchs de chaque équipe affichés au survol)
		_mk = phase_mark(groups)
		groups = table_league(group_1m(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		groups_detail.append({
			"name": f"Groupe {chr(65+l)}",
			# v11.7.5 : + "matches" (adversaires affrontés et scores, pour l'infobulle du classement)
			"table": [{"rank": t + 1, "name": groups[t].nom, "points": groups[t].point, "matches": phase_matches(groups[t], _mk)} for t in range(len(groups))],
		})
		r8th_teams.append(_advance(groups[0]))
		r8th_teams.append(_advance(groups[1]))
		best_third.append(_advance(groups[2]))
	best_third = table_league(best_third)
	for t in range(4):
		r8th_teams.append(_advance(best_third[t]))
	print("---")
	print(f"Euro {b} - Phase éliminatoire :")
	rounds_detail = {}
	euro_participants = {}
	euro_winner = cup_16(r8th_teams, rounds=rounds_detail, competition="Euro", participants=euro_participants)
	attach_penalty_shooters(rounds_detail, plist, squads=nation_squads)
	_register_all(euro_participants)
	for i in range(len(nlist)):
		if nlist[i].nom == euro_winner[0].nom:
			nlist[i].euro += 1
	wc_winner_nation = []
	for k in range(len(nlist)):
		if nlist[k].nom == euro_winner[0].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == euro_winner[1].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == euro_winner[2].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == euro_winner[3].nom:
			wc_winner_nation.append(nlist[k])
	print("---")
	national_team_winner, national_team_finalist, national_team_third, national_team_fourth = _squads_for_top4(
		nation_squads, wc_winner_nation, "euro"
	)
	print(f"L'équipe de {euro_winner[0].nom} :")
	_print_squad(national_team_winner)
	print("---")
	print(f"Face à l'équipe de {euro_winner[1].nom} :")
	_print_squad(national_team_finalist)
	team_comp = []
	for k in range(len(national_team_winner)):
		team_comp.append(national_team_winner[k])
	for k in range(len(national_team_finalist)):
		team_comp.append(national_team_finalist[k])
	for k in range(len(national_team_third)):
		team_comp.append(national_team_third[k])
	for k in range(len(national_team_fourth)):
		team_comp.append(national_team_fourth[k])
	print("---")
	teamofthcomp(team_comp, f"Euro {b}", wc_winner_nation[0])
	totc_eleven, potc_dict = team_of_competition_dict(team_comp, wc_winner_nation[0])
	print("---")
	# Niveau FIFA : le vainqueur et les 3 autres demi-finalistes progressent
	# (aucune pénalité pour les autres nations — cf. discussion refactoring).
	nlist = new_fifa_lvl(nlist, [], [wc_winner_nation[0]], 7)
	nlist = new_fifa_lvl(nlist, [], wc_winner_nation[1:4], 3)
	return nlist, plist, {
		"label": "Euro", "champion": euro_winner[0].nom, "finaliste": euro_winner[1].nom, "annee": b,
		"champion_lineup": national_lineup_dict_from_squad(national_team_winner, wc_winner_nation[0], slots=club_tactic_slots(wc_winner_nation[0].nom)), "finaliste_lineup": national_lineup_dict_from_squad(national_team_finalist, wc_winner_nation[1], slots=club_tactic_slots(wc_winner_nation[1].nom)),
		"champion_names": [p.name for p in national_team_winner], "finaliste_names": [p.name for p in national_team_finalist],
		"demi_names": [p.name for p in national_team_third] + [p.name for p in national_team_fourth],
		"groups": groups_detail, "huitiemes": rounds_detail.get("huitiemes"),
		"quarts": rounds_detail.get("quarts"), "demi": rounds_detail.get("demi"), "finale": rounds_detail.get("finale"),
		"team_of_competition": totc_eleven, "player_of_competition": potc_dict,
	}

def copa_america(nlist, plist, b, result, club_list, nation_squads, phase1=None):
	#Qualifiers (1er tour joué la saison de Ligue des Nations précédente, cf. _copa_qualif_phase1) :
	phase1 = phase1 or _copa_qualif_phase1(nlist, b)
	uefa_1st_turn_winner = []
	for l in range(9):
		uefa_1st_turn_winner.append([
			_nation_club(_find_nation(nlist, phase1["top1"][l]), "Copa América - Qualifications"),
			_nation_club(_find_nation(nlist, phase1["top2"][l]), "Copa América - Qualifications"),
		])
	uefa_2nd_turn_teams = [_nation_club(_find_nation(nlist, phase1["third"][l]), "Copa América - Qualifications") for l in range(9)]
	print(f"Copa América {b} : Qualification - 2nd Tour :")
	uefa_2nd_turn_winner = table_league(group_1m(uefa_2nd_turn_teams))
	for t in range(len(uefa_2nd_turn_winner)):
		print(f"{t+1} - {uefa_2nd_turn_winner[t].nom} : {uefa_2nd_turn_winner[t].point}")
	print(f"{uefa_2nd_turn_winner[0].nom}, {uefa_2nd_turn_winner[1].nom}, {uefa_2nd_turn_winner[2].nom}, {uefa_2nd_turn_winner[3].nom}, {uefa_2nd_turn_winner[4].nom} et {uefa_2nd_turn_winner[5].nom} seront à la Copa América {b} !")
	print("---")

	#Copa America
	copa_teams = [uefa_1st_turn_winner[0][0], uefa_1st_turn_winner[1][0], uefa_1st_turn_winner[2][0], uefa_1st_turn_winner[3][0], uefa_1st_turn_winner[4][0], uefa_1st_turn_winner[5][0], uefa_1st_turn_winner[6][0], uefa_1st_turn_winner[7][0], uefa_1st_turn_winner[8][0], uefa_1st_turn_winner[0][1], uefa_1st_turn_winner[1][1], uefa_1st_turn_winner[2][1], uefa_1st_turn_winner[3][1], uefa_1st_turn_winner[4][1], uefa_1st_turn_winner[5][1], uefa_1st_turn_winner[6][1], uefa_1st_turn_winner[7][1], uefa_1st_turn_winner[8][1], uefa_2nd_turn_winner[0], uefa_2nd_turn_winner[1], uefa_2nd_turn_winner[2], uefa_2nd_turn_winner[3], uefa_2nd_turn_winner[4], uefa_2nd_turn_winner[5]]
	copa_teams = table_special(copa_teams, "atq") 
	copa_teams = [_enter_tournament(t, "Copa América") for t in copa_teams]
	print(f"Copa América {b} : Phase de Groupe :")
	r8th_teams = []
	best_third = []
	print(copa_teams)
	groups_detail = []
	for l in range(6):
		groups = []
		for i in range(4):
			groups.append(copa_teams[i*6 + l])
		# v11.7.5 : repère d'historique avant la phase de groupes (matchs de chaque équipe affichés au survol)
		_mk = phase_mark(groups)
		groups = table_league(group_1m(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		groups_detail.append({
			"name": f"Groupe {chr(65+l)}",
			# v11.7.5 : + "matches" (adversaires affrontés et scores, pour l'infobulle du classement)
			"table": [{"rank": t + 1, "name": groups[t].nom, "points": groups[t].point, "matches": phase_matches(groups[t], _mk)} for t in range(len(groups))],
		})
		r8th_teams.append(_advance(groups[0]))
		r8th_teams.append(_advance(groups[1]))
		best_third.append(_advance(groups[2]))
	best_third = table_league(best_third)
	for t in range(4):
		r8th_teams.append(_advance(best_third[t]))
	print("---")
	print(f"Copa América {b} - Phase éliminatoire :")
	rounds_detail = {}
	copa_participants = {}
	copa_winner = cup_16(r8th_teams, rounds=rounds_detail, competition="Copa América", participants=copa_participants)
	attach_penalty_shooters(rounds_detail, plist, squads=nation_squads)
	_register_all(copa_participants)
	for i in range(len(nlist)):
		if nlist[i].nom == copa_winner[0].nom:
			nlist[i].copa_america += 1
	wc_winner_nation = []
	for k in range(len(nlist)):
		if nlist[k].nom == copa_winner[0].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == copa_winner[1].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == copa_winner[2].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == copa_winner[3].nom:
			wc_winner_nation.append(nlist[k])
	print("---")
	national_team_winner, national_team_finalist, national_team_third, national_team_fourth = _squads_for_top4(
		nation_squads, wc_winner_nation, "copa_america"
	)
	print(f"L'équipe de {copa_winner[0].nom} :")
	_print_squad(national_team_winner)
	print("---")
	print(f"Face à l'équipe de {copa_winner[1].nom} :")
	_print_squad(national_team_finalist)
	team_comp = []
	for k in range(len(national_team_winner)):
		team_comp.append(national_team_winner[k])
	for k in range(len(national_team_finalist)):
		team_comp.append(national_team_finalist[k])
	for k in range(len(national_team_third)):
		team_comp.append(national_team_third[k])
	for k in range(len(national_team_fourth)):
		team_comp.append(national_team_fourth[k])
	print("---")
	teamofthcomp(team_comp, f"Copa América {b}", wc_winner_nation[0])
	totc_eleven, potc_dict = team_of_competition_dict(team_comp, wc_winner_nation[0])
	print("---")
	# Niveau FIFA : le vainqueur et les 3 autres demi-finalistes progressent
	# (aucune pénalité pour les autres nations — cf. discussion refactoring).
	nlist = new_fifa_lvl(nlist, [], [wc_winner_nation[0]], 7)
	nlist = new_fifa_lvl(nlist, [], wc_winner_nation[1:4], 3)
	return nlist, plist, {
		"label": "Copa América", "champion": copa_winner[0].nom, "finaliste": copa_winner[1].nom, "annee": b,
		"champion_lineup": national_lineup_dict_from_squad(national_team_winner, wc_winner_nation[0], slots=club_tactic_slots(wc_winner_nation[0].nom)), "finaliste_lineup": national_lineup_dict_from_squad(national_team_finalist, wc_winner_nation[1], slots=club_tactic_slots(wc_winner_nation[1].nom)),
		"champion_names": [p.name for p in national_team_winner], "finaliste_names": [p.name for p in national_team_finalist],
		"demi_names": [p.name for p in national_team_third] + [p.name for p in national_team_fourth],
		"groups": groups_detail, "huitiemes": rounds_detail.get("huitiemes"),
		"quarts": rounds_detail.get("quarts"), "demi": rounds_detail.get("demi"), "finale": rounds_detail.get("finale"),
		"team_of_competition": totc_eleven, "player_of_competition": potc_dict,
	}

def can(nlist, plist, b, result, club_list, nation_squads, phase1=None):
	#Qualifiers (1er tour joué la saison de Ligue des Nations précédente, cf. _can_qualif_phase1) :
	phase1 = phase1 or _can_qualif_phase1(nlist, b)
	uefa_1st_turn_winner = []
	for l in range(9):
		uefa_1st_turn_winner.append([
			_nation_club(_find_nation(nlist, phase1["top1"][l]), "Coupe d'Afrique des Nations - Qualifications"),
			_nation_club(_find_nation(nlist, phase1["top2"][l]), "Coupe d'Afrique des Nations - Qualifications"),
		])
	uefa_2nd_turn_teams = [_nation_club(_find_nation(nlist, phase1["third"][l]), "Coupe d'Afrique des Nations - Qualifications") for l in range(9)]
	print(f"CAN {b} : Qualification - 2nd Tour :")
	uefa_2nd_turn_winner = table_league(group_1m(uefa_2nd_turn_teams))
	for t in range(len(uefa_2nd_turn_winner)):
		print(f"{t+1} - {uefa_2nd_turn_winner[t].nom} : {uefa_2nd_turn_winner[t].point}")
	print(f"{uefa_2nd_turn_winner[0].nom}, {uefa_2nd_turn_winner[1].nom}, {uefa_2nd_turn_winner[2].nom}, {uefa_2nd_turn_winner[3].nom}, {uefa_2nd_turn_winner[4].nom} et {uefa_2nd_turn_winner[5].nom} seront à la CAN {b} !")
	print("---")

	#CAN
	can_teams = [uefa_1st_turn_winner[0][0], uefa_1st_turn_winner[1][0], uefa_1st_turn_winner[2][0], uefa_1st_turn_winner[3][0], uefa_1st_turn_winner[4][0], uefa_1st_turn_winner[5][0], uefa_1st_turn_winner[6][0], uefa_1st_turn_winner[7][0], uefa_1st_turn_winner[8][0], uefa_1st_turn_winner[0][1], uefa_1st_turn_winner[1][1], uefa_1st_turn_winner[2][1], uefa_1st_turn_winner[3][1], uefa_1st_turn_winner[4][1], uefa_1st_turn_winner[5][1], uefa_1st_turn_winner[6][1], uefa_1st_turn_winner[7][1], uefa_1st_turn_winner[8][1], uefa_2nd_turn_winner[0], uefa_2nd_turn_winner[1], uefa_2nd_turn_winner[2], uefa_2nd_turn_winner[3], uefa_2nd_turn_winner[4], uefa_2nd_turn_winner[5]]
	can_teams = table_special(can_teams, "atq") 
	can_teams = [_enter_tournament(t, "Coupe d'Afrique des Nations") for t in can_teams]
	print(f"CAN {b} : Phase de Groupe :")
	r8th_teams = []
	best_third = []
	groups_detail = []
	for l in range(6):
		groups = []
		for i in range(4):
			groups.append(can_teams[i*6 + l])
		# v11.7.5 : repère d'historique avant la phase de groupes (matchs de chaque équipe affichés au survol)
		_mk = phase_mark(groups)
		groups = table_league(group_1m(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		groups_detail.append({
			"name": f"Groupe {chr(65+l)}",
			# v11.7.5 : + "matches" (adversaires affrontés et scores, pour l'infobulle du classement)
			"table": [{"rank": t + 1, "name": groups[t].nom, "points": groups[t].point, "matches": phase_matches(groups[t], _mk)} for t in range(len(groups))],
		})
		r8th_teams.append(_advance(groups[0]))
		r8th_teams.append(_advance(groups[1]))
		best_third.append(_advance(groups[2]))
	best_third = table_league(best_third)
	for t in range(4):
		r8th_teams.append(_advance(best_third[t]))
	print("---")
	print(f"CAN {b} - Phase éliminatoire :")
	rounds_detail = {}
	can_participants = {}
	can_winner = cup_16(r8th_teams, rounds=rounds_detail, competition="Coupe d'Afrique des Nations", participants=can_participants)
	attach_penalty_shooters(rounds_detail, plist, squads=nation_squads)
	_register_all(can_participants)
	for i in range(len(nlist)):
		if nlist[i].nom == can_winner[0].nom:
			nlist[i].can += 1
	wc_winner_nation = []
	for k in range(len(nlist)):
		if nlist[k].nom == can_winner[0].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == can_winner[1].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == can_winner[2].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == can_winner[3].nom:
			wc_winner_nation.append(nlist[k])
	print("---")
	national_team_winner, national_team_finalist, national_team_third, national_team_fourth = _squads_for_top4(
		nation_squads, wc_winner_nation, "can"
	)
	print(f"L'équipe de {can_winner[0].nom} :")
	_print_squad(national_team_winner)
	print("---")
	print(f"Face à l'équipe de {can_winner[1].nom} :")
	_print_squad(national_team_finalist)
	team_comp = []
	for k in range(len(national_team_winner)):
		team_comp.append(national_team_winner[k])
	for k in range(len(national_team_finalist)):
		team_comp.append(national_team_finalist[k])
	for k in range(len(national_team_third)):
		team_comp.append(national_team_third[k])
	for k in range(len(national_team_fourth)):
		team_comp.append(national_team_fourth[k])
	print("---")
	teamofthcomp(team_comp, f"CAN {b}", wc_winner_nation[0])
	totc_eleven, potc_dict = team_of_competition_dict(team_comp, wc_winner_nation[0])
	print("---")
	# Niveau FIFA : le vainqueur et les 3 autres demi-finalistes progressent
	# (aucune pénalité pour les autres nations — cf. discussion refactoring).
	nlist = new_fifa_lvl(nlist, [], [wc_winner_nation[0]], 5)
	nlist = new_fifa_lvl(nlist, [], wc_winner_nation[1:4], 2)
	return nlist, plist, {
		"label": "Coupe d'Afrique des Nations", "champion": can_winner[0].nom, "finaliste": can_winner[1].nom, "annee": b,
		"champion_lineup": national_lineup_dict_from_squad(national_team_winner, wc_winner_nation[0], slots=club_tactic_slots(wc_winner_nation[0].nom)), "finaliste_lineup": national_lineup_dict_from_squad(national_team_finalist, wc_winner_nation[1], slots=club_tactic_slots(wc_winner_nation[1].nom)),
		"champion_names": [p.name for p in national_team_winner], "finaliste_names": [p.name for p in national_team_finalist],
		"demi_names": [p.name for p in national_team_third] + [p.name for p in national_team_fourth],
		"groups": groups_detail, "huitiemes": rounds_detail.get("huitiemes"),
		"quarts": rounds_detail.get("quarts"), "demi": rounds_detail.get("demi"), "finale": rounds_detail.get("finale"),
		"team_of_competition": totc_eleven, "player_of_competition": potc_dict,
	}

def coupe_asie(nlist, plist, b, result, club_list, nation_squads, phase1=None):
	#Qualifiers (manche aller jouée la saison de Ligue des Nations précédente, cf. _coupe_asie_qualif_phase1) :
	phase1 = phase1 or _coupe_asie_qualif_phase1(nlist, b)
	print(f"Coupe d'Asie {b} : Qualification - Manche Retour :")
	uefa_1st_turn_winner = []
	# v13.7.7 : nombre de poules et de qualifiés par poule lus dans l'état de la manche aller ; un état sauvegardé AVANT la réforme (2 groupes de 23, 12 qualifiés par
	#           groupe, sans clé "format") est terminé selon l'ancien format
	legacy_format = phase1.get("format") != 2
	n_qualif_groups = len(phase1["groups_names"])
	slots_per_group = 12 if legacy_format else AFC_QUALIF_SLOTS_PER_GROUP
	for l in range(n_qualif_groups):
		groups = _rebuild_from_names(nlist, phase1["groups_names"][l], "Coupe d'Asie des Nations - Qualifications")
		groups = _classic_league_leg(groups, "retour", competition="Coupe d'Asie des Nations - Qualifications")
		groups = _apply_carried_points(groups, phase1["groups_points"][l])
		groups = table_league(groups)
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		uefa_1st_turn_winner.append(groups)
	coupe_asie_teams = []
	for k in range(n_qualif_groups):
		for i in range(slots_per_group):
			coupe_asie_teams.append(uefa_1st_turn_winner[k][i])
	qualif = ", ".join(t.nom for t in coupe_asie_teams) + ", "
	qualif += f"seront à la Coupe d'Asie des Nations {b} !"
	print(qualif)
	print("---")

	#Coupe d'Asie
	coupe_asie_teams = table_special(coupe_asie_teams, "atq") 
	coupe_asie_teams = [_enter_tournament(t, "Coupe d'Asie des Nations") for t in coupe_asie_teams]
	print(f"Coupe d'Asie {b} : Phase de Groupe :")
	r8th_teams = []
	best_third = []
	groups_detail = []
	for l in range(6):
		groups = []
		for i in range(4):
			groups.append(coupe_asie_teams[i*6 + l])
		# v11.7.5 : repère d'historique avant la phase de groupes (matchs de chaque équipe affichés au survol)
		_mk = phase_mark(groups)
		groups = table_league(group_1m(groups))
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		groups_detail.append({
			"name": f"Groupe {chr(65+l)}",
			# v11.7.5 : + "matches" (adversaires affrontés et scores, pour l'infobulle du classement)
			"table": [{"rank": t + 1, "name": groups[t].nom, "points": groups[t].point, "matches": phase_matches(groups[t], _mk)} for t in range(len(groups))],
		})
		r8th_teams.append(_advance(groups[0]))
		r8th_teams.append(_advance(groups[1]))
		best_third.append(_advance(groups[2]))
	best_third = table_league(best_third)
	for t in range(4):
		r8th_teams.append(_advance(best_third[t]))
	print("---")
	print(f"Coupe d'Asie {b} - Phase éliminatoire :")
	rounds_detail = {}
	coupe_asie_participants = {}
	coupe_asie_winner = cup_16(r8th_teams, rounds=rounds_detail, competition="Coupe d'Asie des Nations", participants=coupe_asie_participants)
	attach_penalty_shooters(rounds_detail, plist, squads=nation_squads)
	_register_all(coupe_asie_participants)
	for i in range(len(nlist)):
		if nlist[i].nom == coupe_asie_winner[0].nom:
			nlist[i].coupe_asie += 1
	wc_winner_nation = []
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_asie_winner[0].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_asie_winner[1].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_asie_winner[2].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_asie_winner[3].nom:
			wc_winner_nation.append(nlist[k])
	print("---")
	national_team_winner, national_team_finalist, national_team_third, national_team_fourth = _squads_for_top4(
		nation_squads, wc_winner_nation, "coupe_asie"
	)
	print(f"L'équipe de {coupe_asie_winner[0].nom} :")
	_print_squad(national_team_winner)
	print("---")
	print(f"Face à l'équipe de {coupe_asie_winner[1].nom} :")
	_print_squad(national_team_finalist)
	team_comp = []
	for k in range(len(national_team_winner)):
		team_comp.append(national_team_winner[k])
	for k in range(len(national_team_finalist)):
		team_comp.append(national_team_finalist[k])
	for k in range(len(national_team_third)):
		team_comp.append(national_team_third[k])
	for k in range(len(national_team_fourth)):
		team_comp.append(national_team_fourth[k])
	print("---")
	teamofthcomp(team_comp, f"Coupe d'Asie des Nations {b}", wc_winner_nation[0])
	totc_eleven, potc_dict = team_of_competition_dict(team_comp, wc_winner_nation[0])
	print("---")
	# Niveau FIFA : le vainqueur et les 3 autres demi-finalistes progressent
	# (aucune pénalité pour les autres nations — cf. discussion refactoring).
	nlist = new_fifa_lvl(nlist, [], [wc_winner_nation[0]], 5)
	nlist = new_fifa_lvl(nlist, [], wc_winner_nation[1:4], 2)
	return nlist, plist, {
		"label": "Coupe d'Asie des Nations", "champion": coupe_asie_winner[0].nom, "finaliste": coupe_asie_winner[1].nom, "annee": b,
		"champion_lineup": national_lineup_dict_from_squad(national_team_winner, wc_winner_nation[0], slots=club_tactic_slots(wc_winner_nation[0].nom)), "finaliste_lineup": national_lineup_dict_from_squad(national_team_finalist, wc_winner_nation[1], slots=club_tactic_slots(wc_winner_nation[1].nom)),
		"champion_names": [p.name for p in national_team_winner], "finaliste_names": [p.name for p in national_team_finalist],
		"demi_names": [p.name for p in national_team_third] + [p.name for p in national_team_fourth],
		"groups": groups_detail, "huitiemes": rounds_detail.get("huitiemes"),
		"quarts": rounds_detail.get("quarts"), "demi": rounds_detail.get("demi"), "finale": rounds_detail.get("finale"),
		"team_of_competition": totc_eleven, "player_of_competition": potc_dict,
	}

def coupe_oceanie(nlist, plist, b, result, club_list, nation_squads):
	oceanie_teams = []
	for k in range(len(nlist)):
		if nlist[k].cont == "Océanie":
			oceanie_teams.append(_nation_club(nlist[k], "Coupe d'Océanie"))
	# v11.7.5 : repère d'historique avant la phase (matchs de chaque équipe affichés au survol)
	_mk = phase_mark(oceanie_teams)
	coupe_oceanie = table_league(classic_league(oceanie_teams, competition="Coupe d'Océanie"))
	# v11.7.5 : + "matches"
	league_phase_detail = [{"rank": k + 1, "name": coupe_oceanie[k].nom, "points": coupe_oceanie[k].point, "matches": phase_matches(coupe_oceanie[k], _mk)} for k in range(len(coupe_oceanie))]
	for k in range(len(coupe_oceanie)):
		print(f"{k+1} - {coupe_oceanie[k].nom} : {coupe_oceanie[k].point}")
	for i in range(len(nlist)):
		if nlist[i].nom == coupe_oceanie[0].nom:
			nlist[i].coupe_oceanie += 1
	wc_winner_nation = []
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_oceanie[0].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_oceanie[1].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_oceanie[2].nom :
			wc_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_oceanie[3].nom:
			wc_winner_nation.append(nlist[k])
	print("---")
	national_team_winner, national_team_finalist, national_team_third, national_team_fourth = _squads_for_top4(
		nation_squads, wc_winner_nation, "coupe_oceanie"
	)
	print(f"L'équipe de {coupe_oceanie[0].nom} :")
	_print_squad(national_team_winner)
	print("---")
	print(f"Face à l'équipe de {coupe_oceanie[1].nom} :")
	_print_squad(national_team_finalist)
	team_comp = []
	for k in range(len(national_team_winner)):
		team_comp.append(national_team_winner[k])
	for k in range(len(national_team_finalist)):
		team_comp.append(national_team_finalist[k])
	for k in range(len(national_team_third)):
		team_comp.append(national_team_third[k])
	for k in range(len(national_team_fourth)):
		team_comp.append(national_team_fourth[k])
	print("---")
	teamofthcomp(team_comp, f"Coupe d'Océanie {b}", wc_winner_nation[0])
	totc_eleven, potc_dict = team_of_competition_dict(team_comp, wc_winner_nation[0])
	print("---")
	# Niveau FIFA : le vainqueur et les 3 autres demi-finalistes progressent
	# (aucune pénalité pour les autres nations — cf. discussion refactoring).
	nlist = new_fifa_lvl(nlist, [], [wc_winner_nation[0]], 5)
	nlist = new_fifa_lvl(nlist, [], wc_winner_nation[1:4], 2)
	return nlist, plist, {
		"label": "Coupe d'Océanie", "champion": coupe_oceanie[0].nom, "finaliste": coupe_oceanie[1].nom, "annee": b,
		"champion_lineup": national_lineup_dict_from_squad(national_team_winner, wc_winner_nation[0], slots=club_tactic_slots(wc_winner_nation[0].nom)), "finaliste_lineup": national_lineup_dict_from_squad(national_team_finalist, wc_winner_nation[1], slots=club_tactic_slots(wc_winner_nation[1].nom)),
		"league_phase": league_phase_detail,
		"team_of_competition": totc_eleven, "player_of_competition": potc_dict,
		# Noms à plat des joueurs des 4 demi-finalistes (cf. le même champ sur
		# world_cup/euro/copa_america/can/coupe_asie ci-dessus), exploités par
		# player_history.award_mvp_and_team_selection pour le bonus collectif
		# (vainqueur/finaliste/demi-finaliste DE CETTE compétition).
		"champion_names": [p.name for p in national_team_winner], "finaliste_names": [p.name for p in national_team_finalist],
		"demi_names": [p.name for p in national_team_third] + [p.name for p in national_team_fourth],
	}

def nation_league_cup(nlist, plist, b, result, teams, club_list, groups_detail=None, nation_squads=None):
	nlr_teams = []
	for k in range(len(teams)):
		nlr_teams.append(_enter_tournament(teams[k], "UEFA Nations League"))
	print("---")
	print(f"Nations League {b} - Phase éliminatoire :")
	rounds_detail = {}
	nlr_participants = {}
	coupe_nlr_winner = cup_8(nlr_teams, rounds=rounds_detail, competition="UEFA Nations League", participants=nlr_participants)
	attach_penalty_shooters(rounds_detail, plist, squads=nation_squads or {})
	_register_all(nlr_participants)
	for i in range(len(nlist)):
		if nlist[i].nom == coupe_nlr_winner[0].nom:
			nlist[i].nation_league += 1
	nlr_winner_nation = []
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_nlr_winner[0].nom :
			nlr_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_nlr_winner[1].nom :
			nlr_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_nlr_winner[2].nom :
			nlr_winner_nation.append(nlist[k])
	for k in range(len(nlist)):
		if nlist[k].nom == coupe_nlr_winner[3].nom:
			nlr_winner_nation.append(nlist[k])
	print("---")
	national_team_winner, national_team_finalist, national_team_third, national_team_fourth = _squads_for_top4(
		nation_squads or {}, nlr_winner_nation, "nation_league"
	)
	print(f"L'équipe de {coupe_nlr_winner[0].nom} :")
	_print_squad(national_team_winner)
	print("---")
	print(f"Face à l'équipe de {coupe_nlr_winner[1].nom} :")
	_print_squad(national_team_finalist)
	team_comp = []
	for k in range(len(national_team_winner)):
		team_comp.append(national_team_winner[k])
	for k in range(len(national_team_finalist)):
		team_comp.append(national_team_finalist[k])
	for k in range(len(national_team_third)):
		team_comp.append(national_team_third[k])
	for k in range(len(national_team_fourth)):
		team_comp.append(national_team_fourth[k])
	print("---")
	teamofthcomp(team_comp, f"Nations League {b}", nlr_winner_nation[0])
	totc_eleven, potc_dict = team_of_competition_dict(team_comp, nlr_winner_nation[0])
	print("---")
	# Niveau FIFA : le vainqueur et les 3 autres demi-finalistes progressent
	# (aucune pénalité pour les autres nations — cf. discussion refactoring).
	nlist = new_fifa_lvl(nlist, [], [nlr_winner_nation[0]], 3)
	nlist = new_fifa_lvl(nlist, [], nlr_winner_nation[1:4], 1)
	return nlist, plist, {
		"label": "UEFA Nations League", "champion": coupe_nlr_winner[0].nom, "finaliste": coupe_nlr_winner[1].nom, "annee": b,
		"champion_lineup": national_lineup_dict_from_squad(national_team_winner, nlr_winner_nation[0], slots=club_tactic_slots(nlr_winner_nation[0].nom)), "finaliste_lineup": national_lineup_dict_from_squad(national_team_finalist, nlr_winner_nation[1], slots=club_tactic_slots(nlr_winner_nation[1].nom)),
		"groups": groups_detail or [], "quarts": rounds_detail.get("quarts"), "demi": rounds_detail.get("demi"), "finale": rounds_detail.get("finale"),
		"team_of_competition": totc_eleven, "player_of_competition": potc_dict,
		"champion_names": [p.name for p in national_team_winner], "finaliste_names": [p.name for p in national_team_finalist],
		"demi_names": [p.name for p in national_team_third] + [p.name for p in national_team_fourth],
	}

def nation_league(nlist, plist, b, result, nlr, club_list, nation_squads):
	nlr_teams = []
	for k in range(len(nlr)):
		nlr_teams.append(_nation_club(nlr[k], "UEFA Nations League - Phase de Ligue"))
	nlr = [nlr[0:16], nlr[16:32], nlr[32:48], nlr[48:55]]
	level_groups = [nlr_teams[0:16], nlr_teams[16:32], nlr_teams[32:48], nlr_teams[48:55]]
	print("Nation League - Ligue A :")
	ligue_a = []
	for l in range(4):
		groups = []
		for i in range(4):
			groups.append(level_groups[0][i*4 + l])
		_comp_mod._STAGE_NOTE = f"Ligue A · Groupe {chr(65+l)}"  # v11.6.4
		groups = table_league(classic_league(groups))
		_comp_mod._STAGE_NOTE = None
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		ligue_a.append(groups)
	print("Nation League - Ligue B :")
	ligue_b = []
	for l in range(4):
		groups = []
		for i in range(4):
			groups.append(level_groups[1][i*4 + l])
		_comp_mod._STAGE_NOTE = f"Ligue B · Groupe {chr(65+l)}"  # v11.6.4
		groups = table_league(classic_league(groups))
		_comp_mod._STAGE_NOTE = None
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		ligue_b.append(groups)
	print("Nation League - Ligue C :")
	ligue_c = []
	for l in range(4):
		groups = []
		for i in range(4):
			groups.append(level_groups[2][i*4 + l])
		_comp_mod._STAGE_NOTE = f"Ligue C · Groupe {chr(65+l)}"  # v11.6.4
		groups = table_league(classic_league(groups))
		_comp_mod._STAGE_NOTE = None
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		ligue_c.append(groups)
	print("Nation League - Ligue D :")
	ligue_d = []
	o = 0
	for l in range(2):
		groups = []
		for i in range(3):
			groups.append(level_groups[3][i*2 + l])
		if o == 1:
			groups.append(level_groups[3][6])
		_comp_mod._STAGE_NOTE = f"Ligue D · Groupe {chr(65+l)}"  # v11.6.4
		groups = table_league(classic_league(groups))
		_comp_mod._STAGE_NOTE = None
		print(f"Groupe {chr(65+l)} :")
		for t in range(len(groups)):
			print(f"{t+1} - {groups[t].nom} : {groups[t].point}")
		ligue_d.append(groups)
		o += 1
	title_contender = nlr_promotion(ligue_a, 2)
	ligue_b_promoted = nlr_promotion(ligue_b, 1)
	ligue_c_promoted = nlr_promotion(ligue_c, 1)
	ligue_d_promoted= nlr_promotion(ligue_d, 2)
	ligue_a_relegated = nlr_relegation(ligue_a)
	ligue_b_relegated = nlr_relegation(ligue_b)
	ligue_c_relegated = nlr_relegation(ligue_c)
	for i in range(len(nlr[0])):
		for k in range(len(ligue_a_relegated)):
			if nlr[0][i] != None:
				if nlr[0][i].nom == ligue_a_relegated[k].nom:
					nlr[1].append(nlr[0][i])
					nlr[0][i] = None
	for i in range(len(nlr[1])):
		for k in range(len(ligue_b_promoted)):
			if nlr[1][i] != None:
				if nlr[1][i].nom == ligue_b_promoted[k].nom:
					nlr[0].append(nlr[1][i])
					nlr[1][i] = None
		for k in range(len(ligue_b_relegated)):
			if nlr[1][i] != None:
				if nlr[1][i].nom == ligue_b_relegated[k].nom:
					nlr[2].append(nlr[1][i])
					nlr[1][i] = None
	for i in range(len(nlr[2])):
		for k in range(len(ligue_c_promoted)):
			if nlr[2][i] != None:
				if nlr[2][i].nom == ligue_c_promoted[k].nom:
					nlr[1].append(nlr[2][i])
					nlr[2][i] = None
		for k in range(len(ligue_c_relegated)):
			if nlr[2][i] != None:
				if nlr[2][i].nom == ligue_c_relegated[k].nom:
					nlr[3].append(nlr[2][i])
					nlr[2][i] = None
	for i in range(len(nlr[3])):
		for k in range(len(ligue_d_promoted)):
			if nlr[3][i] != None:
				if nlr[3][i].nom == ligue_d_promoted[k].nom:
					nlr[2].append(nlr[3][i])
					nlr[3][i] = None
	real_nlr = []
	for k in range(len(nlr)):
		for t in range(len(nlr[k])):
			if nlr[k][t] != None:
				real_nlr.append(nlr[k][t])
	# v11.7.5 : + "matches" (matchs de poule de chaque équipe, pour l'infobulle ; leur historique ne contient ici que ces matchs : repère None = depuis le début)
	nlr_result = nation_league_cup(nlist, plist, b, result, title_contender, club_list, groups_detail=[
		{"name": f"Groupe {chr(65+l)}", "table": [{"rank": t + 1, "name": ligue_a[l][t].nom, "points": ligue_a[l][t].point, "matches": phase_matches(ligue_a[l][t], None)} for t in range(len(ligue_a[l]))]}
		for l in range(len(ligue_a))
	], nation_squads=nation_squads)
	nlist = nlr_result[0]
	plist = nlr_result[1]
	nation_league_winner = nlr_result[2]
	return nlist, plist, real_nlr, nation_league_winner

def nlr_relegation(league):
	relegated = []
	for o in range(len(league)):
		relegated.append(league[o][len(league[o])-1])
	return relegated

def nlr_promotion(league, num):
	promoted = []
	for k in range(num):
		for o in range(len(league)):
			promoted.append(league[o][k])
	return promoted

def national(nwc, ncc, nnl, nlist, b, plist, result, nlr, club_list, qualif_state=None):
	# État inter-saisons pour la 1ère moitié des qualifications non-
	# européennes, jouée pendant la Ligue des Nations qui précède la Coupe du
	# Monde / les coupes continentales (cf. _world_cup_qualif_phase1 & Cie) :
	# {"world_cup": {...}, "can": {...}, "copa_america": {...}, "coupe_asie": {...}}.
	# Traité EXACTEMENT comme nwc/ncc/nnl/nlr : transmis en argument, renvoyé
	# mis à jour, réassigné par l'appelant (run_simulation.py) — pour rester
	# correctement capturé/restauré par les checkpoints de season_state.py.
	qualif_state = dict(qualif_state) if qualif_state else {}
	_comp_mod.STAGE_LOG.clear()   # v11.6.4 : étapes (qualifications, Ligue des Nations) de CETTE saison
	_comp_mod._STAGE_NOTE = None
	# Comble d'abord, pour chaque nation, le manque éventuel de vrais
	# joueurs suivis à certains postes (agents libres de faible niveau,
	# cf. players.py::_fill_national_pool_with_regens) — AVANT de calculer
	# la sélection de la saison, pour que ces joueurs de complément soient
	# de vrais joueurs trackés (Onze Type, Joueur de la Compétition...)
	# plutôt qu'un simple nom d'appoint réservé au seul affichage.
	plist = _fill_national_pool_with_regens(plist, nlist)
	# Sélection réaliste (~23 joueurs, cf. players.py::_select_national_squad)
	# précalculée UNE SEULE FOIS ici, pour CHAQUE nation, AVANT de jouer le
	# moindre match international de la saison — puis transmise telle
	# quelle à world_cup/euro/... : c'est elle qui déterminera À LA FOIS la
	# composition de finale affichée sur la fiche résumé de la compétition
	# ET l'effectif de la fiche nation ET la répartition des buts/passes en
	# sélection (cf. player_saison(), à qui ce même dict est retransmis
	# depuis run_simulation.py). Sans ce point de calcul unique, chacun de
	# ces usages recalculait sa propre sélection séparément, d'où des
	# compositions sans rapport les unes avec les autres.
	# 9.4 : quotas d'appel adaptés à la tactique du sélectionneur (toujours 3
	# gardiens, sinon 2 joueurs par titulaire prévu par sa tactique — cf.
	# players._national_squad_quotas_for_tactic) plutôt que le profil fixe
	# (~4-3-3) par défaut. Le sélectionneur (et donc sa tactique) doit déjà
	# être en poste à ce stade : assign_national_coaches()/coach_saison() ont
	# tourné à l'intersaison précédente, AVANT ce national() de la nouvelle
	# saison — même hypothèse que national_coach_style_fx() plus bas dans ce
	# module (_nation_club).
	from coaches import national_coach_tactic_slots
	nation_squads_precomputed = {}
	_players_by_nation = group_players_by_nation(plist)
	for nation in nlist:
		_quotas = _national_squad_quotas_for_tactic(national_coach_tactic_slots(nation.nom)) or _NATION_SQUAD_QUOTAS
		nation_squads_precomputed[nation.nom] = _select_national_squad(_players_by_nation.get(nation.nom, []), quotas=_quotas)
	register_nation_live(nation_squads_precomputed)   # v13.5.17 : blessés / suspendus du soir des sélections (cf. match.register_nation_live)
	international_winners = []
	if nwc == 0:
		result_wc = world_cup(nlist, plist, b, result, club_list, nation_squads_precomputed, qualif_state.pop("world_cup", None))
		nlist = result_wc[0]
		plist = result_wc[1]
		international_winners.append(result_wc[2])
		nwc = 4
	if ncc == 0:
		result_euro = euro(nlist, plist, b, result, club_list, nation_squads_precomputed)
		nlist = result_euro[0]
		plist = result_euro[1]
		international_winners.append(result_euro[2])
		result_copa = copa_america(nlist, plist, b, result, club_list, nation_squads_precomputed, qualif_state.pop("copa_america", None))
		nlist = result_copa[0]
		plist = result_copa[1]
		international_winners.append(result_copa[2])
		result_can = can(nlist, plist, b, result, club_list, nation_squads_precomputed, qualif_state.pop("can", None))
		nlist = result_can[0]
		plist = result_can[1]
		international_winners.append(result_can[2])
		result_ca = coupe_asie(nlist, plist, b, result, club_list, nation_squads_precomputed, qualif_state.pop("coupe_asie", None))
		nlist = result_ca[0]
		plist = result_ca[1]
		international_winners.append(result_ca[2])
		result_coceanie = coupe_oceanie(nlist, plist, b, result, club_list, nation_squads_precomputed)
		nlist = result_coceanie[0]
		plist = result_coceanie[1]
		international_winners.append(result_coceanie[2])
		ncc = 4
	if nnl == 0:
		nation_league_result = nation_league(nlist, plist, b, result, nlr, club_list, nation_squads_precomputed)
		nlist = nation_league_result[0]
		plist = nation_league_result[1]
		nlr = nation_league_result[2]
		international_winners.append(nation_league_result[3])
		nnl = 2
	# 1ère moitié (non-européenne) des qualifications de la PROCHAINE grande
	# compétition, jouée dès CETTE saison de Ligue des Nations si l'an
	# prochain est bien l'année d'une Coupe du Monde / de coupes
	# continentales (nwc/ncc valent alors 1 juste avant leur décrément plus
	# bas) — cf. discussion : dans la vraie vie, CONMEBOL/CAF/CONCACAF/AFC et
	# les qualifs CAN/Copa América/Coupe d'Asie démarrent bien avant l'année
	# de la compétition elle-même, contrairement à l'UEFA (non concernée).
	if nwc == 1:
		qualif_state["world_cup"] = _world_cup_qualif_phase1(nlist, b + 1)
	if ncc == 1:
		qualif_state["can"] = _can_qualif_phase1(nlist, b + 1)
		qualif_state["copa_america"] = _copa_qualif_phase1(nlist, b + 1)
		qualif_state["coupe_asie"] = _coupe_asie_qualif_phase1(nlist, b + 1)
	nwc = nwc - 1
	ncc = ncc - 1
	nnl = nnl - 1

	# Matchs amicaux : complète à `min_matches` le nombre de matchs
	# internationaux des nations qui, cette saison, n'ont participé à
	# aucune grande compétition (ou en ont été éliminées très tôt) — cf.
	# _friendlies() plus haut. Placé APRÈS les qualifications phase 1
	# ci-dessus pour que le décompte des matchs déjà joués cette saison
	# en tienne compte, et AVANT nouveaux_joueurs() pour que ces matchs
	# fassent bien partie de la saison en cours (comme n'importe quel
	# autre match international) plutôt que de la suivante.
	nlist = _friendlies(nlist, min_matches=2)

	for k in range(len(nlist)):
		nlist[k].nouveaux_joueurs(plist)

	# Fusionne l'historique de tous les proxys de nation créés cette saison
	# (un par compétition jouée, cf. _nation_club) pour pouvoir répartir les
	# buts internationaux des joueurs sélectionnés (cf. players.py /
	# run_simulation.py), puis vide le registre pour la saison suivante.
	nation_historique_par_nom = {}
	for proxy in _NATION_PROXY_REGISTRY:
		if proxy.nom not in nation_historique_par_nom:
			nation_historique_par_nom[proxy.nom] = []
		existing_keys = {
			(h.get("adversaire"), h.get("competition"), h.get("score_pour"), h.get("score_contre"), h.get("terrain"))
			for h in nation_historique_par_nom[proxy.nom]
		}
		for h in proxy.historique:
			# Club.match()/cup_match() étiquettent par défaut "Championnat"
			# (valeur par défaut générique, partagée avec les championnats de
			# club) ; les finales de coupe_X()/cup_X() (competition.py) sont,
			# elles, étiquetées "Finale" (également générique, partagé par
			# les coupes nationales/d'Europe des clubs). Dans les deux cas on
			# utilise le vrai label de compétition mémorisé sur le proxy (cf.
			# _nation_club, propagé de tour en tour par _advance) pour
			# distinguer Coupe du Monde, Euro, Ligue des Nations, etc. dans
			# le détail des matchs d'un joueur et sur la fiche nation.
			h = dict(h)
			if h.get("competition") in ("Championnat", "Finale"):
				h["competition"] = getattr(proxy, "_competition_label", "Sélection nationale")
			key = (h.get("adversaire"), h.get("competition"), h.get("score_pour"), h.get("score_contre"), h.get("terrain"))
			if key not in existing_keys:
				nation_historique_par_nom[proxy.nom].append(h)
				existing_keys.add(key)
	_NATION_PROXY_REGISTRY.clear()

	# v11.6.4 : 11e élément = étapes de la saison (copie, car STAGE_LOG est vidé au prochain national()) ; accès positionnels inchangés
	return nwc, ncc, nnl, nlist, plist, nlr, international_winners, nation_historique_par_nom, nation_squads_precomputed, qualif_state, list(_comp_mod.STAGE_LOG)