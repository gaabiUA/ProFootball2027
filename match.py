import sqlite3 
import itertools
import unicodedata
from math import exp
from random import *
import playing_time
import economy
import desires
import football_groups
# v13.2.0 : rivalités entre clubs (derbys géographiques et duels sportifs) -- cf. rivalries.py
import rivalries
# v13.3.0 : motivation de deux rivaux qui se retrouvent (cf. player_rivalries.duel_effect)
import player_rivalries
import contracts
import squad_cap   # 11.0.2 : plafond d'effectif (compteur tenu à jour par transfert())
# v12.2.0 : potentiel max de valeur des joueurs (plafond)
import potential
import long_injuries   # v12.10.0 : blessures de longue durée (tirage dédié, malus de progression des jeunes, séquelle sur le plafond)
import formateur   # v12.4.0 : coach Formateur (bonus de progression, tactiques offensives, prêts, recrutement)
# v12.12.0 : clause de rachat et pourcentage à la revente d'un club formateur (cf. buyback.py)
import buyback
# v13.5.4 : composition AVANT le match -- suspensions et cartons tirés pendant la saison (cf. match_detail.py, partie « live »)
import match_detail
# v13.8.0 : identifiants stables (uid) des joueurs, coachs et clubs (cf. identifiers.py)
import identifiers
import set_pieces   # v13.6.1 : hiérarchie des tireurs de penalty / coup franc (registre TEAM_PEN_MOD lu par Club.penalty)

# 10.10.0 : libellé de la saison en cours (ex. "2026/2027"), posé par
# run_simulation.py au début de chaque saison (cf. set_season_label). Sert de
# valeur par défaut à Player._season_label : un joueur créé EN COURS de saison
# (jeunes d'équipe B, regens, figurants...) n'a ainsi jamais de date vide, et
# ses transferts / blessures / suspensions sont datés correctement.
CURRENT_SEASON_LABEL = None


def set_season_label(label):
	global CURRENT_SEASON_LABEL
	CURRENT_SEASON_LABEL = label


def _season_label_of(player):
	"""Saison à enregistrer pour `player` : son propre libellé s'il en a un,
	sinon la saison en cours (joueurs créés après la mise à jour des libellés,
	ou rechargés d'un ancien checkpoint sans cet attribut)."""
	return getattr(player, "_season_label", None) or CURRENT_SEASON_LABEL

# Compteur global d'identifiants de match : incrémenté une fois par match
# réellement joué (_record_match), et partagé entre les deux entrées
# d'historique (self et adv) qui décrivent ce même match vu par chaque
# équipe. Permet de retrouver après coup les deux faces d'un même match
# (ex : les buteurs de l'adversaire) sans dépendre d'une clé reconstruite
# à partir du score/adversaire/compétition, qui peut collisionner (deux
# confrontations aller-retour au même score, par exemple).
_MATCH_ID_COUNTER = itertools.count(1)

# v11.6.4 : « bande » des matchs joués pendant une étape de compétition de sélections (qualifications, phase de ligue de la
# Ligue des Nations), cf. competition.py::_staged. None = inactif (cas normal : aucun surcoût pour les autres matchs).
_STAGE_TAPE = None

# v13.5.0 : journal des séances de tirs au but de la saison, par match_id du dernier match joué par les deux équipes avant la séance :
# {mid: {"a", "b", "pa", "pb", "attempts"}}. Alimenté par Club.penalty() (clubs, sélections A, tout ce qui passe par ce moteur) ;
# vidé en fin de saison par pop_shootouts() et exposé par run_simulation (context["match_shootouts"]) pour la fiche de match.
SHOOTOUTS = {}

def pop_shootouts():
	"""v13.5.0 : renvoie le journal des tirs au but accumulé depuis le dernier appel, puis le vide."""
	out = dict(SHOOTOUTS)
	SHOOTOUTS.clear()
	return out

# Avantage du terrain : bonus ajouté à l'attaque de l'équipe qui reçoit
# (`self`) lors de la comparaison avec la défense adverse dans match()/
# cup_match(). Désactivable au cas par cas via le paramètre domicile=False
# (ex : finale en terrain neutre).
HOME_ADVANTAGE = 5

# Registre des rachats de club par une marque cette saison (Club.rachat()
# y ajoute une entrée ; vidé au début de chaque europe(), lu à la fin pour
# être exposé dans le rapport — cf. saison.py et run_simulation.py).
_BUYOUTS_LOG = []

# v13.5.7 : PROLONGATIONS. Avant la 13.5.7, un match à élimination directe resté nul après 90' partait directement aux tirs au but.
# Désormais, un match nul d'un tour à match unique (terrain neutre : finales, tours de coupe, barrages, supercoupes) ou une double
# confrontation à égalité au cumul après le match retour donne lieu à 30' de prolongation ; les tirs au but ne servent qu'ensuite.
# Le score enregistré est le score APRÈS prolongation (comme dans les compétitions réelles : « 3-2 a.p. ») ; le score à 90' et les buts de
# la prolongation sont conservés dans historique[-1]["prolongation"] = {"score90": [pour, contre], "et": [pour, contre]}.
# EXTRA_TIME = False restaure le comportement de la 13.5.6.
EXTRA_TIME = True
ET_XG_SHARE = 0.42   # v13.5.7 : part du xG d'un match de 90' qui tombe en 30' de prolongation (calé pour qu'environ 4 prolongations sur 10 se décident avant les tirs au but)


# v13.5.7 : points (3/1/0) d'un score
def _pts(a, b):
	return (3, 0) if a > b else ((0, 3) if a < b else (1, 1))


# v13.5.7 : joue 30' de prolongation si le match (ou la double confrontation, via aggregate_before = (buts de self, buts de adv) à l'aller)
# est à égalité ; renvoie (buts_self, buts_adv) de la prolongation, ou None. Corrige les points (3/1/0) du match et ajoute le xG de la
# prolongation à celui du match (xG enregistré = 120').
def _play_extra_time(team, adv, score_self, score_adv, aggregate_before=None):
	if not EXTRA_TIME:
		return None
	ag_s = score_self + (aggregate_before[0] if aggregate_before else 0)
	ag_a = score_adv + (aggregate_before[1] if aggregate_before else 0)
	if ag_s != ag_a:
		return None
	global _PENDING_XG
	xg = _PENDING_XG or (1.2, 1.0)
	e_s, e_a = _poisson(xg[0] * ET_XG_SHARE), _poisson(xg[1] * ET_XG_SHARE)
	if _PENDING_XG is not None:
		_PENDING_XG = (round(xg[0] * (1 + ET_XG_SHARE), 2), round(xg[1] * (1 + ET_XG_SHARE), 2))
	old, new = _pts(score_self, score_adv), _pts(score_self + e_s, score_adv + e_a)
	team.point += new[0] - old[0]
	adv.point += new[1] - old[1]
	return e_s, e_a


def club_search(nation, div):
	connexion = sqlite3.connect('profootball.db')
	cursor = connexion.cursor()
	club_list = []
	b = cursor.execute(f"SELECT * FROM clubs JOIN leagues ON clubs.league_name = leagues.name WHERE leagues.nation_name = '{nation}' AND leagues.div = '{div}'")
	b = cursor.fetchall()
	for k in range(len(b)):
		club_list.append(Club(b[k][1], b[k][2], b[k][3]))
		club_list[len(club_list)-1].place = 0-b[k][0]
	return club_list

def player_search():
	connexion = sqlite3.connect('profootball.db')
	cursor = connexion.cursor()
	player_list = []
	# Lit toutes les lignes existantes : des id non contigus sont tolérés (on
	# peut supprimer un joueur de la table sans renuméroter), même correctif
	# que coach_search() ci-dessous.
	rows = cursor.execute("SELECT * FROM players ORDER BY id").fetchall()
	for b in rows:
		c = cursor.execute(f"SELECT * FROM posts WHERE abrv = '{b[6]}'")
		c = cursor.fetchall()
		d = cursor.execute(f"SELECT * FROM nations WHERE name = '{b[3]}'")
		d = cursor.fetchall()
		player_list.append(Player(b[5], Post(c[0][3], c[0][2], c[0][1])))
		player_list[len(player_list)-1].name = b[1]
		player_list[len(player_list)-1].age = b[2]
		player_list[len(player_list)-1].valeur = b[4]
		# v12.2.0 : joueur de la BD (non créé par le moteur) -> plafond selon l'âge et la valeur
		# (>= 30 ans : plafond = valeur ; sinon valeur + (30 - âge) x facteur 1..10, max 250)
		player_list[len(player_list)-1].plafond = potential.from_database(b[2], b[4])
		#print(player_list[len(player_list)-1].name)
		player_list[len(player_list)-1].nat = Nation(d[0][1], d[0][2], d[0][3])
		player_list[len(player_list)-1].nat.cont = d[0][4]
		player_list[len(player_list)-1].nat.names = string_to_list(d[0][5])
		player_list[len(player_list)-1].nat.firstnames = string_to_list(d[0][6])
		player_list[len(player_list)-1].club = b[5]
		# Player.__init__ donne par défaut une note ALÉATOIRE (randint(80,100),
		# cf. plus haut) sans aucun rapport avec la valeur marchande : sans
		# incidence à partir de la 2e saison (Player.stats() la recalcule
		# chaque saison à partir des vraies performances), mais ça fausse tout
		# ce qui se base sur la note dès la toute première saison, AVANT que
		# la moindre saison ait été jouée — en particulier la sélection
		# nationale (cf. players.py::_select_national_squad, appelée par
		# nations.py::national() avant player_saison()) : un crack à 200M€
		# pouvait démarrer avec 81 tandis qu'un joueur quelconque décrochait
		# 99, purement par hasard. On ancre donc la note initiale sur la
		# valeur marchande (approximation volontairement grossière — à
		# ajuster si l'échelle de valeurs de cette base diffère nettement de
		# l'hypothèse ci-dessous), avec un peu de hasard résiduel pour ne pas
		# être 100% déterministe.
		_valeur_depart = max(0.1, player_list[len(player_list)-1].valeur or 0.1)
		player_list[len(player_list)-1].note = max(15, min(96, round(28 + (_valeur_depart ** 0.4) * 9 + randint(-6, 6))))
	return player_list

def coach_search():
	connexion = sqlite3.connect('profootball.db')
	cursor = connexion.cursor()
	coach_list = []
	# Lit toutes les lignes existantes : des id non contigus sont tolérés (on peut
	# supprimer un coach de la table sans renuméroter).
	rows = cursor.execute("SELECT * FROM coach ORDER BY id").fetchall()
	for b in rows:
		d = cursor.execute("SELECT * FROM nations WHERE name = ?", (b[4],)).fetchall()
		coach = Coach(b[2])
		coach.name = b[1]
		coach.age = int(b[3])
		coach.note = b[5]
		# 9.2 : style de coaching (colonne `style`, absente sur une base non migrée).
		# Vide / nom inconnu -> tirage pondéré (cf. _style_select).
		_raw_style = b[6] if len(b) > 6 else None
		_style = _resolve_style(_raw_style)
		if _style is None and _raw_style and str(_raw_style).strip() and _COACH_STYLES:
			print(f"Style de coach inconnu « {_raw_style} » pour {b[1]} (absent de coach_styles) : style tiré au hasard")
		coach.style = _style if _style is not None else _style_select()
		# 9.4 : tactique de coaching (colonne `tactic`, absente sur une base non
		# migrée). Vide / nom inconnu -> tirage pondéré DANS LE POOL DU STYLE
		# (cf. _tactic_select), comme le style ci-dessus.
		_raw_tactic = b[7] if len(b) > 7 else None
		_tactic = _resolve_tactic(_raw_tactic)
		if _tactic is None and _raw_tactic and str(_raw_tactic).strip() and _COACH_TACTICS:
			print(f"Tactique de coach inconnue « {_raw_tactic} » pour {b[1]} (absente de coach_tactics) : tactique tirée au hasard")
		coach.tactic = _tactic if _tactic is not None else _tactic_select(coach.style)
		coach.nat = Nation(d[0][1], d[0][2], d[0][3])
		coach.nat.cont = d[0][4]
		coach.nat.names = string_to_list(d[0][5])
		coach.nat.firstnames = string_to_list(d[0][6])
		coach_list.append(coach)
	connexion.close()
	return coach_list

def string_to_list(stringlist):
	liste = []
	into_name = False
	new_index = ""
	for k in range(len(stringlist)):
		if stringlist[k] == '"' and into_name == True:
			into_name = False
			liste.append(new_index)
			new_index = ""
		elif stringlist[k] == '"':
			into_name = True
		if into_name == True:
			if stringlist[k] != '"':
				new_index = new_index + f"{stringlist[k]}"
	return liste

def brand_list():
	connexion = sqlite3.connect('profootball.db')
	cursor = connexion.cursor()
	brand_list = []
	a = cursor.execute(f"SELECT MAX(id) FROM brands")
	a = cursor.fetchall()[0][0]
	for k in range(a):
		b = cursor.execute(f"SELECT * FROM brands WHERE id = {k+1}")
		b = cursor.fetchall()
		brand_list.append(Marque(b[0][1], b[0][2]))
	return brand_list

def post_search():
	connexion = sqlite3.connect('profootball.db')
	cursor = connexion.cursor()
	post_list = []
	a = cursor.execute(f"SELECT MAX(id) FROM posts")
	a = cursor.fetchall()[0][0]
	for k in range(a):
		b = cursor.execute(f"SELECT * FROM posts WHERE id = {k+1}")
		b = cursor.fetchall()
		post_list.append(Post(b[0][3], b[0][2], b[0][1]))
	return post_list

def nation_search():
	connexion = sqlite3.connect('profootball.db')
	cursor = connexion.cursor()
	nation_list = []
	a = cursor.execute(f"SELECT MAX(id) FROM nations")
	a = cursor.fetchall()[0][0]
	for k in range(a):
		b = cursor.execute(f"SELECT * FROM nations WHERE id = {k+1}")
		b = cursor.fetchall()
		nation_list.append(Nation(b[0][1], b[0][2], b[0][3]))
		nation_list[len(nation_list)-1].cont = b[0][4]
		nation_list[len(nation_list)-1].names = string_to_list(b[0][5])
		nation_list[len(nation_list)-1].firstnames = string_to_list(b[0][6])
	return nation_list

class Transfert:
	def __init__(self, bid, name, club1, club2):
		self.bid = bid
		self.name = name 
		self.club_now = club1
		self.club_before = club2

	def __repr__(self):
		return f"{self.name} de {self.club_before} à {self.club_now} pour {self.bid} Millions d'Euros"

	def __str__(self):
		return self.__repr__()

class Marque:
	def __init__(self, nom, abreviation):
		self.nom = nom
		self.abrv = abreviation

	def __repr__(self):
		return self.nom

	def __str__(self):
		return self.nom

class Nation:
	def __init__(self, nom, gentilé, niveau_football):
		self.nom = nom
		self.gent = gentilé
		self.nv = niveau_football
		self.cont = ""
		self.names = []
		self.firstnames = []
		self.wc = 0
		self.euro = 0
		self.copa_america = 0
		self.nation_league = 0
		self.coupe_asie = 0
		self.can = 0
		self.coupe_oceanie = 0
		# Nom du sélectionneur actuel (cf. coaches.assign_national_coaches).
		self.coach = None

	def __repr__(self):
		base_return = f"{self.nom} : {self.get_trophies()} ({self.wc} Coupes du Monde"
		if self.cont == "Europe":
			base_return += f" + {self.euro} Euro + {self.nation_league} Nations Leagues )"
		elif self.cont == "Afrique":
			base_return += f" + {self.can} Coupe d'Afrique des Nations )"
		elif self.cont == "Asie":
			base_return += f" + {self.coupe_asie} Coupe d'Asie des Nations )"
		elif self.cont == "Océanie":
			base_return += f" + {self.coupe_oceanie} Coupe d'Océanie )"
		elif self.cont == "Amérique du Nord" or self.cont =="Amérique du Sud":
			base_return += f" + {self.copa_america} Copa America )"
		return base_return

	def __str__(self):
		return self.__repr__()

	def get_trophies(self):
		return self.wc + self.euro + self.copa_america + self.nation_league + self.coupe_asie + self.can + self.coupe_oceanie

	def nouveaux_joueurs(self, player_list):
		team_players = []
		for k in range(len(player_list)):
			if player_list[k].nat.nom == self.nom:
				team_players.append(player_list[k])
		if len(team_players) > 0:
			a = self.nv
			# v13.1.0 : le nom de la nation permet de retrouver la tactique du sélectionneur
			lvl_team = moyenne_lvl_players(team_players, self.nom)
			nv_red = self.nv // 20
			atq = (nv_red * 7 + lvl_team[0]) // 8
			defense = (nv_red * 7 + lvl_team[1]) // 8
			self.nv = (atq + defense) * 10 + 20
			if a*1.05 < self.nv:
				self.nv = round(a*1.05)
			elif a*0.95 > self.nv:
				self.nv = round(a*0.95)
			# Influence LÉGÈRE du sélectionneur (6.0) : +/- 4% au maximum, appliquée
			# après le lissage ci-dessus. Volontairement bien plus faible que
			# l'influence d'un coach de club (Club.maj_lvl, jusqu'à 30% du niveau),
			# une sélection ne se travaillant que quelques jours par saison.
			from coaches import national_coach_note
			_cn = national_coach_note(self.nom)
			if _cn is not None:
				self.nv = round(self.nv * (1 + (_cn - 60) / 1000))
			# --- 7.0 "Captain Update" : effet (très léger) du capitanat en
			# sélection, même esprit que Club.maj_lvl mais encore plus amorti
			# (une sélection ne se retrouve que quelques jours par saison).
			_nat_captain = next((p for p in team_players if getattr(p, "nat_captain_role", None) == "C"), None)
			if _nat_captain is not None:
				_tenure = getattr(_nat_captain, "club_tenure_seasons", 0)
				_capt_factor = 0.01 if _tenure > 1 else -0.005
				# 9.3 : style du sélectionneur (captain_mod, moitié moins fort qu'en club :
				# l'effet du capitanat en sélection est lui-même deux fois plus faible).
				from coaches import national_coach_style_fx
				_nfx = national_coach_style_fx(self.nom)
				if _nfx:
					_capt_factor += _nfx["captain_mod"] / 200
				self.nv = round(self.nv * (1 + _capt_factor))
		else:
			self.nv = self.nv 

class Post:
	def __init__(self, zone, abreviation, nom):
		self.zn = zone
		self.abrv = abreviation
		self.nom = nom

	def __repr__(self):
		return self.nom

	def __str__(self):
		return self.nom

import math   # v13.7.2 : _poisson

class Club:
	def __init__(self, nom, atq, defense):
		self.nom = nom
		identifiers.ensure(self, "club")   # v13.8.0
		self.atq = atq
		self.defense = defense
		self.point = 0
		self.coach = None
		self.nv = 1
		# v13.0.0 : valeur du classement UEFA (distincte de la note de niveau nv) -- renseignée par all_infos.list_from_list
		# depuis le registre uefa_coef (suivi PAR NOM sur 5 saisons) ; un objet Club recréé à la volée repart à 0
		self.uefa = 0
		self.place = 0
		# Historique des matchs joués cette saison : chaque entrée est un dict
		# {"adversaire", "score_pour", "score_contre", "domicile", "competition",
		# "resultat"} rempli au fil de match()/cup_match() (cf. _record_match).
		# Sert à rattacher buts/passes des joueurs à des matchs précis (au lieu
		# de simples cumuls tirés au hasard) et à la page confrontations
		# directes / Hall of Fame. Vidé/archivé en fin de saison par
		# players.py::repartir_buts_passes.
		self.historique = []

	# v13.5.7 : + et = (buts de self, buts de adv) en prolongation ; scores enregistrés = scores APRÈS prolongation, score à 90' dans "prolongation"
	def _record_match(self, adv, score_pour, score_contre, domicile, competition, tour=None, et=None):
		_s90 = (score_pour, score_contre)   # v13.5.7
		if et:   # v13.5.7
			score_pour, score_contre = score_pour + et[0], score_contre + et[1]
		if score_pour > score_contre:
			resultat, resultat_adv = "victoire", "defaite"
		elif score_pour < score_contre:
			resultat, resultat_adv = "defaite", "victoire"
		else:
			resultat = resultat_adv = "nul"
		# Dans ce moteur, domicile=False signifie systématiquement "terrain
		# neutre" (finale, barrage...), jamais "self est l'équipe extérieure" :
		# les matchs aller-retour sont modélisés par deux appels symétriques
		# avec domicile=True à chaque fois (cf. match()/cup_match()).
		terrain_self = "domicile" if domicile else "neutre"
		terrain_adv = "exterieur" if domicile else "neutre"
		match_id = next(_MATCH_ID_COUNTER)
		global _PENDING_XG, _PENDING_COND, _PENDING_DISC   # v13.5.0 / v13.5.3 / v13.5.4
		if _PENDING_XG is not None:
			MATCH_XG[match_id] = {self.nom: _PENDING_XG[0], adv.nom: _PENDING_XG[1]}   # v13.5.0 : xG par équipe
			_PENDING_XG = None
		if _PENDING_COND is not None:   # v13.5.3 : conditions de match (affluence, météo)
			MATCH_COND[match_id] = _PENDING_COND
			_PENDING_COND = None
		if _PENDING_DISC is not None:   # v13.5.4 : cartons et nouvelles suspensions du match (tirés une fois le score connu)
			_flush_disc(match_id)
		if _STAGE_TAPE is not None:   # v11.6.4
			_STAGE_TAPE.append({"id": match_id, "home": self.nom, "away": adv.nom, "hs": score_pour, "as": score_contre,
								"neutral": not domicile})
		_date_now, _PENDING_DATE_BOX[0] = _PENDING_DATE_BOX[0], None   # v13.5.17 : date exacte du match (calendrier-modèle)
		_tau_now, _PENDING_TAU_BOX[0] = _PENDING_TAU_BOX[0], None   # v13.5.17 : temps de saison du match (repère des blessés, relu par le calendrier)
		self.historique.append({
			"match_id": match_id, "adversaire": adv.nom, "score_pour": score_pour, "score_contre": score_contre,
			"terrain": terrain_self, "competition": competition, "resultat": resultat,
		})
		adv.historique.append({
			"match_id": match_id, "adversaire": self.nom, "score_pour": score_contre, "score_contre": score_pour,
			"terrain": terrain_adv, "competition": competition, "resultat": resultat_adv,
		})
		if _tau_now is not None:   # v13.5.17
			self.historique[-1]["tau"] = _tau_now
			adv.historique[-1]["tau"] = _tau_now
			if _date_now is not None:   # v13.5.17
				self.historique[-1]["date"] = adv.historique[-1]["date"] = _date_now[0]
				if _date_now[1] is not None:
					self.historique[-1]["rg"] = adv.historique[-1]["rg"] = _date_now[1]
		if et:   # v13.5.7 : prolongation jouée : score à 90' et buts de la prolongation (du point de vue de chaque équipe)
			self.historique[-1]["prolongation"] = {"score90": [_s90[0], _s90[1]], "et": [et[0], et[1]]}
			adv.historique[-1]["prolongation"] = {"score90": [_s90[1], _s90[0]], "et": [et[1], et[0]]}
		# 11.1.4 : tour de coupe (Finale, Demi-finale...) -- uniquement pose sur les matchs de
		# coupe nationale/de la ligue ; sert à l'historique des saisons du Palmarès.
		if tour:
			self.historique[-1]["tour"] = tour
			adv.historique[-1]["tour"] = tour
		# v13.2.0 : la confrontation alimente l'évolution des rivalités sportives (cf. rivalries.record_match)
		rivalries.record_match(self.nom, adv.nom, score_pour, score_contre, competition, tour)

	def __repr__(self):
		return self.nom

	def __str__(self):
		return f"{self.nom} : {self.point}"

	def get_nom(self):
		return self.nom

	def get_atq(self):
		return self.atq

	def get_def(self):
		return self.defense
    
	def mercato(self):
		# Fluctuation normale de mercato : chaque club, chaque saison. Cette
		# valeur influence réellement le niveau final (maj_lvl() fait une
		# moyenne pondérée avec self.atq/self.defense AVANT son propre appel,
		# et plafonne l'écart à ±5% de cette valeur) — donc l'effet est
		# durable, mais amorti d'une saison à l'autre.
		# 10.1 "Économie des Clubs" : fonds initiaux (si jamais vus encore)
		# + revenu automatique de la saison, sur le niveau AVANT fluctuation.
		# mercato() est appelée exactement une fois par club et par saison,
		# que ce soit via domestic_engine.process_mercato() ou les boucles
		# générées (generated_leagues_batch*.py) : c'est le point commun le
		# plus fiable pour ce hook, qui atteint donc tous les championnats.
		economy.ensure_club(self.nom, self.atq + self.defense)
		economy.credit(self.nom, economy.family_revenue(self.nom, self.atq + self.defense), "Revenu de saison")
		self.atq = round(self.atq * (1 + randint(-3, 5) / 100))
		self.defense = round(self.defense * (1 + randint(-3, 5) / 100))

	def relegation(self):
		# Choc de la relégation (perte de revenus, départ de cadres) :
		# appelée une fois, au moment où le club rejoint la division
		# inférieure. Silencieux : déjà annoncé par les lignes "Relégués X".
		self.atq = round(self.atq * 0.9)
		self.defense = round(self.defense * 0.9)

	def promotion(self):
		# Élan de la promotion (investissement, ambition) : appelée une
		# fois, au moment où le club rejoint la division supérieure.
		# Silencieux : déjà annoncé par les lignes "Promu X".
		self.atq = round(self.atq * 1.1)
		self.defense = round(self.defense * 1.1)
		self.promotion_bonus()

	def rachat(self, p_list):
		# Rachat par une marque/sponsor (type "club état-sponsorisé") : rare
		# (~1 club sur 175 et par saison), boost immédiat et notable du
		# niveau. Appelée APRÈS maj_lvl() dans le mercato (cf.
		# domestic_engine.py::process_mercato) pour que le boost ne soit
		# pas immédiatement écrasé par le recalcul atq/defense basé sur
		# les joueurs. L'effet s'estompe naturellement les saisons
		# suivantes si le niveau réel de l'effectif ne suit pas (plafond
		# ±5%/saison dans maj_lvl).
		if randint(1, 175) == 1:
			marque = brands[randint(0, len(brands) - 1)]
			self.atq = round(self.atq * 1.2)
			self.defense = round(self.defense * 1.2)
			print(f"{self.nom} est racheté par {marque.nom} : le club voit ses moyens renforcés !")
			print("↓↓↓")
			_BUYOUTS_LOG.append({"club": self.nom, "marque": marque.nom})
			# 10.4.6 "Groupes de Marque" : si CETTE MÊME marque a déjà
			# racheté un autre club (encore libre de tout groupe), les deux
			# sont réunis dans un nouveau groupe multi-clubs à son nom --
			# cf. football_groups.register_marque_buyout().
			football_groups.register_marque_buyout(self.nom, marque.nom)
		return p_list

	def promotion_bonus(self):
		# 10.1 "Économie des Clubs" : prime de promotion, versée une fois,
		# au moment où le club rejoint la division supérieure. Séparée de
		# promotion() (sportif : boost atq/def) pour rester appelable
		# isolément si un site d'appel ne veut que l'effet financier.
		economy.award_promotion(self.nom)
    
	def mauvaise_gestion(self):
		# Crise de gestion : événement rare (~1 club sur 150 et par saison,
		# même esprit que rachat() mais en négatif), appelée pour TOUS les
		# clubs (pas seulement ceux en buyback) puisqu'une mauvaise gestion
		# peut frapper n'importe quel club.
		if randint(1, 150) == 1:
			self.atq = round(self.atq * 0.85)
			self.defense = round(self.defense * 0.85)
			print(f"{self.nom} traverse une crise de gestion, la valeur de l'effectif chute !")
			print("↓↓↓")

	# v13.5.7 : + aggregate_before = (buts de self, buts de adv) au match ALLER d'une double confrontation, passé au match retour pour savoir si
	# le cumul est à égalité (prolongation)
	def match(self, adv, domicile=True, competition="Championnat", knockout=False, aggregate_before=None):
		# `self` reçoit adv à domicile par défaut (convention historique du
		# moteur : dans une double confrontation aller-retour, chaque club
		# est "self" lors de son match à domicile). Passer domicile=False
		# pour une rencontre en terrain neutre (finale, barrage...).
		# 9.2 : styles de coaching (cf. _style_factor) — facteur 1 si effets désactivés.
		# v13.5.4 : composition avant le match -- les suspendus du soir (cf. _live_pre) retirent un peu d'attaque / de défense à leur équipe
		_tau = _tau_of(self, adv, competition, None, knockout)   # v13.5.17 : temps de saison du match (blessés du soir)
		_PENDING_TAU_BOX[0] = _tau
		_pre_s, _pre_a = _live_pre(self.nom, _tau, competition), _live_pre(adv.nom, _tau, competition)
		_fs_a, _fs_d = (_pre_s[1], _pre_s[2]) if _pre_s else (1.0, 1.0)
		_fa_a, _fa_d = (_pre_a[1], _pre_a[2]) if _pre_a else (1.0, 1.0)
		_pend_disc(self.nom, _pre_s, adv.nom, _pre_a)
		atq_dom = self.atq * _style_factor(self, adv, knockout) * _fs_a + (HOME_ADVANTAGE if domicile else 0)   # v13.5.4 : * _fs_a
		adv_defense = adv.defense * _style_factor(adv, self, knockout) * _fa_d   # v13.5.4 : * _fa_d
		# v13.3.0 : duel de rivaux -- petit bonus de motivation (max +1,5 %) à l'attaque du club à domicile / à la défense du club visiteur
		# quand deux joueurs rivaux se retrouvent (cf. player_rivalries.duel_effect) ; appliqué AVANT le resserrement de derby
		_duel_h, _duel_a = player_rivalries.duel_effect(self.nom, adv.nom)
		if _duel_h != 1.0 or _duel_a != 1.0:
			atq_dom *= _duel_h
			adv_defense *= _duel_a
		# v13.2.0 : derby -- l'écart de niveau entre les deux équipes est resserré (plus d'incertitude entre rivaux ; cf. rivalries.derby_factor)
		_derby = rivalries.derby_factor(self.nom, adv.nom)
		if _derby:
			atq_dom = adv_defense + (atq_dom - adv_defense) * (1 - _derby)
		if MATCH_ENGINE_V2:   # v13.5.0 : moteur de buts attendus
			score_self, score_adv = _score_v2(self, adv, atq_dom, adv_defense, domicile, away_mult=(_fa_a, _fs_d))   # v13.5.4 : + away_mult
		elif atq_dom - 60 > adv_defense:
			score_adv, score_self = calcul_point(30, adv, self)
		elif atq_dom - 20 > adv_defense:
			score_adv, score_self = calcul_point(20, adv, self)
		elif atq_dom > adv_defense:
			score_adv, score_self = calcul_point(10, adv, self)
		elif atq_dom < adv_defense - 60:
			score_self, score_adv = calcul_point(30, self, adv)
		elif atq_dom < adv_defense - 20:
			score_self, score_adv = calcul_point(20, self, adv)
		elif atq_dom < adv_defense:
			score_self, score_adv = calcul_point(10, self, adv)
		else :
			a = randint(1, 4)
			if a == 1:
				adv.point = adv.point + 3
				score_adv, score_self = score_win()
			elif a == 4:
				self.point = self.point + 3
				score_self, score_adv = score_win()
			else:
				self.point = self.point + 1
				adv.point = adv.point + 1
				score_self = score_adv = score_null()
		# v13.5.7 : match unique à élimination directe (terrain neutre) ou match retour à égalité au cumul : prolongation
		_et = _play_extra_time(self, adv, score_self, score_adv, aggregate_before) if (knockout and (not domicile or aggregate_before is not None)) else None
		self._record_match(adv, score_self, score_adv, domicile, competition, et=_et)
		return score_self + (_et[0] if _et else 0), score_adv + (_et[1] if _et else 0)   # v13.5.7 : score APRÈS prolongation

	def cup_match(self, adv, domicile=True, competition="Coupe", tour=None):
		# Même logique d'avantage du terrain que match(). Pour une finale
		# en terrain neutre (ou un tour de coupe sans domicile désigné),
		# appeler avec domicile=False.
		# 9.2 : styles de coaching (cf. _style_factor) — facteur 1 si effets désactivés.
		# v13.5.4 : composition avant le match (mêmes facteurs d'absence qu'en championnat, cf. match())
		_tau = _tau_of(self, adv, competition, tour)   # v13.5.17
		_PENDING_TAU_BOX[0] = _tau
		_pre_s, _pre_a = _live_pre(self.nom, _tau, competition), _live_pre(adv.nom, _tau, competition)
		_fs_a, _fs_d = (_pre_s[1], _pre_s[2]) if _pre_s else (1.0, 1.0)
		_fa_a, _fa_d = (_pre_a[1], _pre_a[2]) if _pre_a else (1.0, 1.0)
		_pend_disc(self.nom, _pre_s, adv.nom, _pre_a)
		atq_dom = self.atq * _style_factor(self, adv, True) * _fs_a + (HOME_ADVANTAGE if domicile else 0)   # v13.5.4 : * _fs_a
		adv_defense = adv.defense * _style_factor(adv, self, True) * _fa_d   # v13.5.4 : * _fa_d
		# v13.3.0 : duel de rivaux -- même petit bonus de motivation qu'en championnat (cf. player_rivalries.duel_effect)
		_duel_h, _duel_a = player_rivalries.duel_effect(self.nom, adv.nom)
		if _duel_h != 1.0 or _duel_a != 1.0:
			atq_dom *= _duel_h
			adv_defense *= _duel_a
		# v13.2.0 : derby -- même resserrement de l'écart de niveau qu'en championnat (cf. rivalries.derby_factor)
		_derby = rivalries.derby_factor(self.nom, adv.nom)
		if _derby:
			atq_dom = adv_defense + (atq_dom - adv_defense) * (1 - _derby)
		if MATCH_ENGINE_V2:   # v13.5.0 : moteur de buts attendus
			score_self, score_adv = _score_v2(self, adv, atq_dom, adv_defense, domicile, away_mult=(_fa_a, _fs_d))   # v13.5.4 : + away_mult
		elif atq_dom - 60 > adv_defense:
			score_adv, score_self = calcul_point(30, adv, self)
		elif atq_dom - 20 > adv_defense:
			score_adv, score_self = calcul_point(20, adv, self)
		elif atq_dom > adv_defense:
			score_adv, score_self = calcul_point(10, adv, self)
		elif atq_dom < adv_defense - 60:
			score_self, score_adv = calcul_point(30, self, adv)
		elif atq_dom < adv_defense - 20:
			score_self, score_adv = calcul_point(20, self, adv)
		elif atq_dom < adv_defense:
			score_self, score_adv = calcul_point(10, self, adv)
		else :
			a = randint(1, 4)
			if a == 1:
				adv.point = adv.point + 3
				score_adv, score_self = score_win()
			elif a == 4:
				self.point = self.point + 3
				score_self, score_adv = score_win()
			else:
				self.point = self.point + 1
				adv.point = adv.point + 1
				score_self = score_adv = score_null()
		# v13.5.7 : tour de coupe à match unique : prolongation si le score est nul à 90' (les tirs au but ne viennent qu'ensuite)
		_et = _play_extra_time(self, adv, score_self, score_adv)
		self._record_match(adv, score_self, score_adv, domicile, competition, tour=tour, et=_et)
		return cup_point_return(self, adv)

	def penalty(self, adv):
		"""Simule une VRAIE séance de tirs au but (5 tireurs, puis mort
		subite si égalité), au lieu de ne tirer qu'un vainqueur au hasard
		sans aucun score associé. Chaque tireur réussit son tir avec ~75%
		de chances (proportion réaliste en pro), indépendamment pour
		self et adv. Retourne (winner, score_self, score_adv, attempts) :
		winner vaut 1 si self l'emporte, 2 si c'est adv — comme avant, pour
		ne rien casser chez les appelants qui ne lisent que ce premier
		élément — score_self/score_adv sont les VRAIS scores du tir au but
		affichables tels quels (ex: 5-4), et attempts est le nombre de
		tireurs qu'a eu CHAQUE équipe (5, ou plus en cas de mort subite) :
		sert ensuite à savoir combien de tireurs réels nommer (et combien
		ont raté) dans le rapport, cf. table.py::penalty_takers."""
		score_self, score_adv = 0, 0
		attempts = 0
		# 9.2 : style de coaching (pen_mod, en points de %). 75 % sinon.
		_fx_self, _fx_adv = club_style_fx(self.nom), club_style_fx(adv.nom)
		p_self = 0.75 + (_fx_self["pen_mod"] / 100 if _fx_self else 0)
		p_adv = 0.75 + (_fx_adv["pen_mod"] / 100 if _fx_adv else 0)
		# v13.5.3 : tireurs et gardiens ne se valent pas -- l'attaque d'une équipe face à la défense (gardien compris) de l'autre
		# déplace la réussite de +/- 5 points au plus ; la pression d'une séance retranche 1 point à tous les tireurs
		_pen_k = 0.05
		try:
			_ra = (self.atq / max(adv.defense * ATQ_STRUCTURAL_BIAS, 1)) - 1.0
			_rb = (adv.atq / max(self.defense * ATQ_STRUCTURAL_BIAS, 1)) - 1.0
			p_self += max(-_pen_k, min(_pen_k, _ra * 0.25))
			p_adv += max(-_pen_k, min(_pen_k, _rb * 0.25))
		except Exception:
			pass
		# v13.6.1 : niveau des tireurs de la hiérarchie du penalty (set_pieces.TEAM_PEN_MOD, posé à l'intersaison) : +/- 4 points au plus
		p_self += set_pieces.TEAM_PEN_MOD.get(self.nom, 0.0)
		p_adv += set_pieces.TEAM_PEN_MOD.get(adv.nom, 0.0)
		p_self = max(0.55, min(0.92, p_self - 0.01))
		p_adv = max(0.55, min(0.92, p_adv - 0.01))
		for _ in range(5):
			attempts += 1
			score_self += 1 if random() < p_self else 0
			score_adv += 1 if random() < p_adv else 0
		# Mort subite : un tireur de plus par équipe, jusqu'à ce que l'écart
		# se creuse (cas réel d'une séance qui continue au-delà des 5 tirs).
		while score_self == score_adv:
			attempts += 1
			score_self += 1 if random() < p_self else 0
			score_adv += 1 if random() < p_adv else 0
		winner = 1 if score_self > score_adv else 2
		# v13.5.0 : trace de la séance, rattachée au dernier match des deux équipes (même match_id des deux côtés ; sinon rien)
		_ia = (self.historique[-1].get("match_id") if self.historique else None)
		_ib = (adv.historique[-1].get("match_id") if adv.historique else None)
		if _ia is not None and _ia == _ib:
			SHOOTOUTS[_ia] = {"a": self.nom, "b": adv.nom, "pa": score_self, "pb": score_adv, "attempts": attempts}
		return winner, score_self, score_adv, attempts

	def maj_lvl(self, player_list, coach_list):
		team_players = []
		team_coach = None
		_CLUB_STYLE_FX.pop(self.nom, None)
		for k in range(len(player_list)):
			if player_list[k].club == self.nom:
				team_players.append(player_list[k])
		for k in range(len(coach_list)):
			if coach_list[k].club == self.nom:
				team_coach = coach_list[k]
		# 9.4 : tactique du coach en poste (registre lu par playing_time.py
		# pour les statuts, et par table.py/players.py pour les compositions
		# de finale). Posé indépendamment du calcul atq/def ci-dessous : un
		# effectif suivi vide (team_players) n'empêche pas d'avoir un coach.
		set_club_tactic_slots(self.nom, coach_tactic_slots(team_coach))
		# v12.4.0 : style du coach en poste (registre lu par formateur.py : bonus de progression, recrutement, prêts)
		formateur.set_club_coach_style(self.nom, getattr(team_coach, "style", None))
		# v12.11.0 : note du coach en poste (registre lu par formateur.py : niveau du Formateur -> multiplicateur de progression)
		formateur.set_club_coach_note(self.nom, getattr(team_coach, "note", None))
		if len(team_players) > 0 and team_coach != None:
			a = self.atq
			b = self.defense
			# v13.1.0 : le nom du club permet de retrouver sa tactique (onze type)
			lvl_team = moyenne_lvl_players(team_players, self.nom)
			# Un club dont l'effectif SUIVI couvre les 10 postes-clés (cf.
			# _squad_is_complete) fournit une donnée fiable : on fait alors
			# bien plus confiance au coach + aux joueurs qu'à l'inertie
			# historique du club, et on autorise une variation saisonnière
			# plus large (cap élargi). Un effectif incomplet garde l'ancien
			# comportement (1/3-1/3-1/3, cap ±5%), plus prudent car une
			# partie du niveau réel du club n'est de toute façon pas
			# observable via les joueurs suivis.
			if _squad_is_complete(team_players):
				# v13.1.0 : les joueurs pèsent 70 % (avant 50 %), historique 10 % (avant 20 %), coach 20 % (avant 30 %) ; variation max ±25 % (avant ±15 %)
				w_hist, w_coach, w_team, cap = 0.10, 0.20, 0.70, 0.25
			else:
				w_hist, w_coach, w_team, cap = 1/3, 1/3, 1/3, 0.05
			self.atq = (a * w_hist + team_coach.note * w_coach + lvl_team[0] * w_team)
			self.defense = (b * w_hist + team_coach.note * w_coach + lvl_team[1] * w_team)
			self.atq = _clamp_change(a, self.atq, cap)
			self.defense = _clamp_change(b, self.defense, cap)
			# --- 7.0 "Captain Update" : léger effet du capitanat ---
			# Un capitaine bien installé (ancienneté au club) apporte un petit
			# supplément de niveau (leadership, vestiaire soudé) ; un capitaine
			# tout juste nommé (arrivée récente, pas encore de légitimité
			# installée) ou l'absence de capitaine identifié coûte un peu.
			# Volontairement modeste (plafond ±2%) : effet d'ambiance, jamais
			# déterminant comme le coach (jusqu'à ±30% via w_coach ci-dessus).
			# 9.2 : style du coach (Gestionnaire d'hommes : captain_mod). None si désactivé.
			_fx = coach_style_fx(team_coach)
			_capt_mod = (_fx["captain_mod"] / 100) if _fx else 0
			_captain = next((p for p in team_players if getattr(p, "captain_role", None) == "C"), None)
			if _captain is not None:
				_tenure = getattr(_captain, "club_tenure_seasons", 0)
				if _tenure <= 1:
					_capt_factor = -0.01 + _capt_mod
				else:
					_capt_factor = min(0.02 + _capt_mod, (_tenure - 1) * 0.005)
				self.atq = round(self.atq * (1 + _capt_factor))
				self.defense = round(self.defense * (1 + _capt_factor))
			else:
				self.atq = round(self.atq * 0.99)
				self.defense = round(self.defense * 0.99)
			# --- 9.2 : style de coaching (désactivé par défaut, cf. COACH_STYLE_EFFECTS) ---
			if _fx:
				self.atq = round(self.atq * (1 + _fx["atq_mod"] / 100))
				self.defense = round(self.defense * (1 + _fx["def_mod"] / 100))
				# Registre lu par match()/cup_match()/penalty()/blessure() (cf. club_style_fx).
				_CLUB_STYLE_FX[self.nom] = _fx
		else:
			self.atq = self.atq 
			self.defense = self.defense


# Postes couvrant respectivement l'attaque et la défense (mêmes groupes que
# moyenne_lvl_players ci-dessous), utilisés pour juger si un effectif SUIVI
# est "complet" (cf. maj_lvl) : un joueur réel (non blessé) à chacun des 10
# postes-clés, condition pour faire davantage confiance aux données
# joueurs/coach qu'à l'inertie historique du club.
_POSTS_ATQ = {"BU", "MO", "AD", "AG", "M"}
_POSTS_DEF = {"DC", "MD", "DD", "DG", "G"}
_ALL_KEY_POSTS = _POSTS_ATQ | _POSTS_DEF


# v11.7.5 : matchs d'une phase de poule / de ligue, pour l'infobulle au survol du nom d'une équipe dans les classements
# (cf. report_generator.py::_match_hover). `phase_mark` mémorise la taille de l'historique de chaque équipe AVANT la
# phase ; `phase_matches` relit ensuite les seuls matchs joués depuis ce repère (donc uniquement ceux de la phase).
def phase_mark(clubs):
	# v11.7.5
	return {id(c): len(c.historique) for c in clubs}


def phase_matches(club, mark):
	# v11.7.5 : [{"adv": adversaire, "pf": buts pour, "pc": buts contre, "t": terrain}] dans l'ordre joué
	start = (mark or {}).get(id(club), 0)
	return [{"adv": h["adversaire"], "pf": h["score_pour"], "pc": h["score_contre"], "t": h.get("terrain"), "id": h.get("match_id")}   # v13.5.0 : + id (score de l'infobulle cliquable)
			for h in club.historique[start:]]


def _squad_is_complete(team_players):
	posts_present = {p.post.abrv for p in team_players if getattr(p, "injured_months", 0) == 0}
	return _ALL_KEY_POSTS.issubset(posts_present)


def _clamp_change(old_value, new_value, cap):
	"""Limite la variation saisonnière de new_value par rapport à old_value à
	±cap (fraction, ex : 0.05 = ±5%)."""
	if old_value * (1 + cap) < new_value:
		return round(old_value * (1 + cap))
	if old_value * (1 - cap) > new_value:
		return round(old_value * (1 - cap))
	return round(new_value)


# v13.1.0 : MOTEUR DE FORCE D'ÉQUIPE (clubs, U21, équipes B, sélections) -- remplace l'ancien calcul
# « moyenne de tous les joueurs d'un groupe de postes ». Désormais la force dépend DES JOUEURS :
#   - on ne retient que le ONZE TYPE (titulaires de la tactique du club / de la nation, cf. _post_titulaires),
#     les remplaçants ne comptent que pour BENCH_WEIGHT ;
#   - chaque poste contribue à l'attaque ET à la défense avec un poids propre (_POST_WEIGHTS) : un BU pèse
#     beaucoup en attaque, un gardien beaucoup en défense, un milieu un peu dans les deux ;
#   - les joueurs à forte valeur (« étoiles ») pèsent davantage, de façon progressive et bornée.
# atq et défense sont calculées SÉPARÉMENT et peuvent donc différer fortement (équipe offensive / défensive).
STRENGTH_SCALE = 3.0          # v13.1.0 : échelle commune atq/def = 3 x note moyenne pondérée (échelle historique de l'ancien calcul)
ATQ_STRUCTURAL_BIAS = 4 / 3   # v13.1.0 : avantage structurel historique de l'attaque (~ +33 %), conservé pour ne pas modifier le taux de victoires à domicile ; 1.0 = supprimé
BENCH_WEIGHT = 0.25           # v13.1.0 : poids d'un remplaçant par rapport à un titulaire
# v13.1.0 : poids (attaque, défense) de chaque poste dans la force de l'équipe
_POST_WEIGHTS = {
	"BU": (1.0, 0.0), "AD": (0.9, 0.1), "AG": (0.9, 0.1), "MO": (0.9, 0.2), "M": (0.5, 0.5),
	"MD": (0.2, 0.9), "DD": (0.2, 0.8), "DG": (0.2, 0.8), "DC": (0.0, 1.0), "G": (0.0, 1.0),
}


def _star_factor(valeur, avg_valeur):
	# v13.1.0 : 1 (joueur sous la moitié de la moyenne de valeur de l'équipe) -> 3 (au moins 1,5x la moyenne), progressif
	ratio = valeur / max(avg_valeur, 1)
	return 1 + 2 * max(0.0, min(1.0, ratio - 0.5))


def moyenne_lvl_players(team_players, team_name=None):
	# v13.1.0 : réécrit (cf. bandeau ci-dessus). Renvoie (lvl_atq, lvl_def). team_name sert à retrouver la tactique.
	if not team_players:
		return 1, 1
	avg_valeur = sum(p.valeur for p in team_players) / len(team_players)
	available = [p for p in team_players if getattr(p, "injured_months", 0) == 0]
	if not available:
		return 1, 1
	by_post = {}
	for p in available:
		by_post.setdefault(p.post.abrv, []).append((p.note, p.valeur, p.name))
	# v13.5.16 : HORS-POSTES. Un poste de la tactique sans assez de joueurs est complété, comme dans la composition réelle
	# (playing_time.build_match_lineups, étape 1b), par le joueur le plus proche d'un autre poste -- pris parmi les REMPLAÇANTS de ce poste
	# (jamais un titulaire) -- avec sa perte de note (playing_time.off_post_malus). Avant, un poste vide était simplement ignoré : la force
	# de l'équipe était recalculée sur les autres postes, donc un club sans défenseur central n'en souffrait pas.
	for _post in playing_time.FILL_SLOT_ORDER:
		_need = _post_titulaires(team_name, _post) - len(by_post.get(_post, ()))
		for _ in range(max(0, _need)):
			_best = None
			for _src in playing_time.FILL_FROM.get(_post, ()):
				_grp = sorted(by_post.get(_src, ()), key=lambda q: -q[0])
				_spare = _grp[_post_titulaires(team_name, _src):]
				for _q in _spare:
					_m = playing_time.off_post_malus(_src, _post)
					if _m is None:
						continue
					_key = (_m, -_q[0])
					if _best is None or _key < _best[0]:
						_best = (_key, _src, _q, _m)
			if _best is None:
				break
			_, _src, _q, _m = _best
			by_post[_src].remove(_q)
			by_post.setdefault(_post, []).append((max(1, _q[0] - _m), _q[1], _q[2]))
	sum_a = sum_d = w_a = w_d = 0.0
	for abrv, group in by_post.items():
		pa, pd = _POST_WEIGHTS.get(abrv, (0.5, 0.5))
		n_start = _post_titulaires(team_name, abrv)
		for rank, (p_note, p_valeur, _pn) in enumerate(sorted(group, key=lambda q: -q[0])):
			w = (1.0 if rank < n_start else BENCH_WEIGHT) * _star_factor(p_valeur, avg_valeur)
			sum_a += pa * w * p_note
			sum_d += pd * w * p_note
			w_a += pa * w
			w_d += pd * w
	lvl_atq = sum_a / w_a if w_a > 0 else None
	lvl_def = sum_d / w_d if w_d > 0 else None
	# Un côté sans aucun joueur contributeur retombe sur l'autre (comme l'ancien calcul).
	if lvl_atq is None and lvl_def is None:
		return 1, 1
	if lvl_atq is None:
		lvl_atq = lvl_def
	if lvl_def is None:
		lvl_def = lvl_atq
	return round(lvl_atq * STRENGTH_SCALE * ATQ_STRUCTURAL_BIAS), round(lvl_def * STRENGTH_SCALE)


# v13.5.0 : moteur de score V2 (buts attendus). Chaque équipe a un xG tiré de son attaque face à la défense adverse
# (atq/def déjà recalculés depuis la composition réelle, la tactique du coach et les blessés -- cf. moyenne_lvl_players
# -- puis modulés par styles, derby, rivalité de joueurs et avantage du terrain), un facteur de chance par match
# (gamma, qui laisse les petites équipes créer la surprise), puis les buts sont tirés par une loi de Poisson.
MATCH_ENGINE_V2 = True          # v13.5.0 : False = ancien moteur (calcul_point / score_win / score_null)
# v13.5.20 : 1.20 donnait seulement 0,83 but attendu par équipe (le rapport atq/déf moyen des équipes vaut ~0,83 après normalisation, donc r^2 ~ 0,69) ; calibré pour ~1,45
XG_BASE = 2.10                  # v13.5.0 : buts attendus d une équipe moyenne face à une défense moyenne (v13.5.20 : 1.20 -> 2.10)
XG_EXPONENT = 2.0               # v13.5.0 : sensibilité de l'xG à l'écart de niveau (rapport atq / déf)
XG_LUCK_SHAPE = 10.0            # v13.5.0 : plus c'est petit, plus la chance pèse (cv = 1/sqrt(shape))
XG_HOME_MULT = (1.10, 0.90)     # v13.5.0 : (domicile, extérieur) en plus du +HOME_ADVANTAGE ; terrain neutre = 1.0
XG_CAP = (0.15, 4.5)            # v13.5.0 : bornes de l'xG par équipe et par match
MATCH_COND = {}                 # v13.5.3 : {match_id: {"attendance": int, "weather": str}} (conditions de match)
MATCH_XG = {}                   # v13.5.0 : {match_id: (xg_dom, xg_ext)} (affichage dans la fiche de match)
_PENDING_XG = None
_PENDING_COND = None
_PENDING_DISC = None            # v13.5.4 : (club A, absents A, club B, absents B) du match en cours, rangé par _record_match une fois le score connu
_WEATHERS = (
	("Ensoleillé", 30, 1.00), ("Nuageux", 30, 1.00), ("Pluie", 18, 0.95), ("Vent fort", 8, 0.97),
	("Froid", 8, 0.98), ("Neige", 2, 0.92), ("Chaleur", 4, 0.97),
)   # v13.5.3 : (météo, poids, multiplicateur d'xG des deux équipes)


def pop_match_xg():
	# v13.5.0 : renvoie et vide le journal des xG (même principe que pop_shootouts)
	global MATCH_XG
	out, MATCH_XG = MATCH_XG, {}
	return out


def pop_match_cond():
	# v13.5.3 : renvoie et vide le journal des conditions de match
	global MATCH_COND
	out, MATCH_COND = MATCH_COND, {}
	return out


def _poisson(lam):
	# v13.5.0 : tirage de Poisson (Knuth), lam <= ~5
	limit, k, prod = exp(-lam), 0, random()
	while prod > limit:
		k += 1
		prod *= random()
	return k


# v13.5.4 : COMPOSITION AVANT LE MATCH. Chaque club suivi (cf. match_detail.live_register) porte ses cartons et ses suspensions de la
# saison. Avant de tirer le score, on regarde qui purge une suspension ce soir-là : leur absence retire un peu d'attaque / de défense
# à leur équipe (force du onze privé de ces joueurs, remplacés par les suivants du poste, rapportée à la force du onze complet ;
# jamais plus de ABSENCE_FLOOR de perte, et jamais de gain). Une fois le score connu, _record_match tire les cartons du match
# (match_detail.live_cards) : ils nourrissent les suspensions des matchs suivants, et player_saison() les relit pour les compositions.
ABSENCE_FLOOR = 0.85            # v13.5.4 : atq / déf d'une équipe amputée de suspendus ne tombent jamais sous 85 % de leur valeur
ABSENCE_FILLER_DROP = 12        # v13.5.4 : à un poste sans doublure, le remplaçant de fortune vaut la note du suspendu - 12
ABSENCE_GAIN = 2.0              # v13.5.4 : multiplicateur de l'effet des absents (1 = effet « naturel » de la fonction de force ; 2 = deux fois plus fort)
_ABS_CACHE = {}
PRE_SEASON_MATCHES = 40.0       # v13.5.17 : nombre de matchs de saison supposé pour convertir une durée de blessure (matchs) en part de saison
_TAU_SEEN = {}                  # v13.5.17 : (club, famille de compétition) -> matchs déjà joués (repère de temps de repli)
_RR_ROUND = {}                  # v13.5.17 : (compétition, {équipe A, équipe B}) -> [rondes] du championnat en cours (cf. begin_round_robin)
_RR_TOTAL = {}                  # v13.5.17 : compétition -> nombre de rondes du championnat en cours


def register_live_squads(players, u21=None):
	# v13.5.4 : instantané des effectifs des clubs, avant les compétitions (run_simulation.py). u21=False : tout sauf les équipes U21 (avant les
	# compétitions seniors) ; u21=True : seulement les U21, juste avant leurs compétitions (jouées après le mercato) ; None : tout.
	_ABS_CACHE.clear()
	if u21 is not True:   # v13.5.17
		_TAU_SEEN.clear()
		_RR_PHASE.clear()
	match_detail.live_register(players, u21=u21)
	# v13.5.17 : BLESSURES AVANT LE MATCH. Pour chaque joueur d'un club suivi, la blessure de la saison (type, durée en matchs, moment de la
	# saison) est tirée ICI, avant les compétitions : elle est ensuite appliquée telle quelle par Player.blessure(pre=...) dans player_saison.
	# Le moteur sait donc, à chaque match, qui est blessé (cf. match_detail.live_injured) et en tient compte dans le score.
	for _p in players or []:
		if u21 is not None and str(getattr(_p, "club", "")).endswith(match_detail.U21_SUFFIX) != u21:
			continue
		_p._pre_injury = None
		_p._pre_iv = []   # v13.5.17
		if not match_detail.live_active(getattr(_p, "club", None)) or getattr(_p, "post", None) is None:
			continue
		try:
			_roll = _p.roll_pre_injury(0)
		except Exception:
			continue
		_p._pre_injury = _roll
		_p._pre_iv = []   # v13.5.17 : intervalles d'absence de la saison (repris par la sélection du joueur)
		_carry = int(getattr(_p, "injury_matches_out", 0) or 0)
		if _carry > 0:
			match_detail.live_add_injury(_p.club, _p.name, -1.0, min(1.0, _carry / PRE_SEASON_MATCHES))
			_p._pre_iv.append((-1.0, min(1.0, _carry / PRE_SEASON_MATCHES)))
		if _roll["type"] is not None:
			# v13.7.2 : toutes les blessures de la saison (1re + "extra"), placées à la suite les unes des autres (jamais deux en même temps), après le reliquat
			# d'une blessure précédente ; une blessure qui dépasse la fin de saison est reportée sur la suivante, comme avant.
			_all = [_roll] + list(_roll.get("extra") or [])
			shuffle(_all)
			_cursor = min(1.0, _carry / PRE_SEASON_MATCHES) if _carry > 0 else 0.0
			for _i, _inj in enumerate(_all):
				_span = max(0.0, 0.97 - _cursor)
				# une blessure précédente qui dépasse la fin de saison laisse la suivante après elle (reportée sur la saison suivante) : jamais de chevauchement
				_t0 = min(0.97, _cursor + random() * _span / (len(_all) - _i)) if _cursor < 0.97 else _cursor
				_t1 = _t0 + _inj["gravite"] / PRE_SEASON_MATCHES
				match_detail.live_add_injury(_p.club, _p.name, _t0, _t1)
				_p._pre_iv.append((_t0, _t1))
				_cursor = _t1 + 0.01


def register_nation_live(squads):
	# v13.5.17 : suivi des SÉLECTIONS (effectif précalculé par nations.national(), avant le moindre match international de la saison) : leurs
	# blessés du soir (les intervalles d'absence tirés avant la saison pour le club du joueur, appliqués aux dates des matchs de sélection) et
	# leurs suspendus pèsent sur le score, comme pour un club. {nom de nation: [joueurs]}
	n = 0
	for name, squad in (squads or {}).items():
		if not match_detail.live_register_team(name, squad):
			continue
		n += 1
		for p in squad:
			for a, b in (getattr(p, "_pre_iv", None) or []):
				match_detail.live_add_injury(name, p.name, a, b)
	return n


def _absence_factors(club_name, susp):
	# v13.5.4 : (facteur atq, facteur déf) d'un club dont les joueurs `susp` manquent -- même fonction de force que maj_lvl
	# (moyenne_lvl_players : onze type de la tactique, étoiles, banc), appliquée à l'effectif sans eux puis comparée à l'effectif complet
	try:
		squad = match_detail.live_squad(club_name)
		xi_names = {n for n, _p, _n in match_detail.live_xi(club_name, set(), lambda post: _post_titulaires(club_name, post))}
		if not any(n in xi_names for n in susp):
			return (1.0, 1.0)          # un suspendu qui n'aurait pas joué (banc, réserve) ne change rien
		base = moyenne_lvl_players(squad, club_name)
		rest = [p for p in squad if p.name not in susp]
		rest += [match_detail.live_filler(p, ABSENCE_FILLER_DROP) for p in squad if p.name in susp and p.injured_months == 0]
		lv = moyenne_lvl_players(rest, club_name)
		f_atq = lv[0] / max(base[0], 1)
		f_def = lv[1] / max(base[1], 1)
	except Exception:
		return (1.0, 1.0)
	f_atq = 1.0 - ABSENCE_GAIN * (1.0 - f_atq)   # v13.5.4
	f_def = 1.0 - ABSENCE_GAIN * (1.0 - f_def)
	return (max(ABSENCE_FLOOR, min(1.0, f_atq)), max(ABSENCE_FLOOR, min(1.0, f_def)))


# v13.5.17 : TEMPS DE SAISON d'un match (0 = août, 1 = mai), seul repère commun à tous les championnats et coupes pour dire « qui est blessé
# ce soir-là ». Un championnat dispute ses rondes dans l'ordre du cercle (begin_round_robin, appelé par classic_league : même méthode que
# calendar_season._rounds) ; une coupe suit ses tours ; les compétitions d'Europe suivent leur phase ; le reste, un compteur par club.
# v13.5.17 : valeurs mesurées sur le calendrier réel (calendar_season) : part de la saison (1er août -> 1er juin) à laquelle tombe chaque tour
_TAU_CUP = {"Soixante-quatrième de finale": 0.165, "Trente-deuxième de finale": 0.172, "Seizième de finale": 0.29, "Huitième de finale": 0.40,
			"Quart de finale": 0.57, "Demi-finale": 0.61, "Finale": 0.97}
_TAU_LCUP = {"Soixante-quatrième de finale": 0.24, "Trente-deuxième de finale": 0.30, "Seizième de finale": 0.41, "Huitième de finale": 0.45,
			 "Quart de finale": 0.57, "Demi-finale": 0.61, "Finale": 0.72}   # v13.5.17 : finale de la Coupe de la Ligue à sa date réelle
_TAU_EU_KO = {"Play-off": 0.67, "Huitième de finale": 0.74, "Quart de finale": 0.82, "Demi-finale": 0.89, "Finale": 0.97}
_TAU_BARRAGE = {"1": -0.09, "2": -0.06, "3": -0.03, "4": -0.015}   # v13.5.17 : un tour = un temps distinct, tous avant la 1re journée
_PENDING_TAU_BOX = [None]   # v13.5.17 : temps de saison du match qui va être enregistré
# date moyenne (part de la saison) de la k-ième journée d'un championnat à 38 journées, mesurée sur le calendrier réel (trêves, pause hivernale et
# jours de coupe compris) ; les championnats plus courts sont ramenés à cette échelle par interpolation
_TAU_LEAGUE = (0.02, 0.043, 0.066, 0.092, 0.139, 0.161, 0.184, 0.206, 0.269, 0.293, 0.316, 0.361, 0.384, 0.408, 0.435, 0.458, 0.514, 0.526, 0.541,
			   0.569, 0.592, 0.614, 0.636, 0.659, 0.686, 0.699, 0.711, 0.734, 0.756, 0.801, 0.84, 0.854, 0.865, 0.89, 0.914, 0.932, 0.944, 0.968)
_TAU_LP = (0.153, 0.199, 0.268, 0.314, 0.383, 0.429)   # v13.5.17 : date moyenne des matchs successifs d'un club en phase de ligue européenne


def _interp(tab, x):
	# v13.5.17 : interpolation linéaire dans `tab` à l'abscisse x (0 .. len-1)
	x = max(0.0, min(len(tab) - 1.0, x))
	i = int(x)
	if i >= len(tab) - 1:
		return tab[-1]
	return tab[i] + (tab[i + 1] - tab[i]) * (x - i)


_RR_PHASE = {}   # v13.5.17 : équipes déjà vues en championnat cette saison -> nombre de phases déjà jouées (phases finales : après la phase régulière)
_CUR_KO = None   # v13.5.17 : nombre de confrontations du tour à élimination directe en cours (posé par competition.cup_tour)
_TAU_KO_BY_TIES = {8: 0.70, 4: 0.82, 2: 0.89, 1: 0.97}


def begin_round_robin(teams, competition="Championnat", meetings=2):
	# v13.5.17 : pré-calcule la ronde (méthode du cercle sur les équipes triées par nom, comme calendar_season._rounds) de chaque rencontre de la
	# phase qui commence ; 1re rencontre = ronde r, suivantes = r + R, r + 2R... Les rondes sont GLOBALES au championnat : une phase suivante
	# (poule de titre / de maintien, rencontres supplémentaires) reprend après le nombre de rondes déjà jouées par ses équipes.
	_RR_ROUND.clear()
	_RR_USED.clear()
	names = sorted({getattr(t, "nom", None) for t in teams if t is not None} - {None})
	arr = list(names) + ([None] if len(names) % 2 else [])
	n = len(arr)
	if n < 2:
		return
	R = max(n - 1, 1)
	_nat = any(getattr(t, "_is_nation", False) for t in teams if t is not None)   # v13.5.17 : sélections nationales
	if _nat:
		_lab = next((getattr(t, "_competition_label", None) for t in teams if t is not None), None) or competition
		_lab = _nat_norm(_lab)[0]   # v13.5.19 : « Euro U21 - Poule » -> « Euro U21 »
		import calendar_season as _cs0
		_kind = _cs0._nation_kind(_lab, "")[0]
		offset = 0 if _kind == "t_group" else max([_NAT_DONE.get(x, 0) for x in names] or [0])   # tournoi : date fixe ; sinon créneaux à la suite
		for r in range(R):
			for i in range(n // 2):
				a, b = arr[i], arr[n - 1 - i]
				if a is not None and b is not None:
					_RR_ROUND.setdefault((competition, frozenset((a, b))), [offset + r + mm * R for mm in range(meetings)])
			arr = [arr[0]] + [arr[-1]] + arr[1:-1]
		if _kind != "t_group":
			for x in names:
				_NAT_DONE[x] = offset + meetings * R
		else:
			_NAT_GROUP_T[_lab] = max(_NAT_GROUP_T.get(_lab, 0), meetings * R)
		_RR_TOTAL[competition] = meetings * R
		return
	offset = max([_LG_DONE.get((competition, x), 0) for x in names] or [0])
	if str(competition).startswith("Championnat"):
		T = max([_LG_T.get((competition, x), 0) for x in names] or [0]) or _league_T(names, meetings * R)
	else:
		T = meetings * R
	for r in range(R):
		for i in range(n // 2):
			a, b = arr[i], arr[n - 1 - i]
			if a is not None and b is not None:
				_RR_ROUND.setdefault((competition, frozenset((a, b))), [offset + r + m * R for m in range(meetings)])
		arr = [arr[0]] + [arr[-1]] + arr[1:-1]
	for x in names:
		_LG_DONE[(competition, x)] = offset + meetings * R
		_LG_T[(competition, x)] = T
	_RR_TOTAL[competition] = T


import atexit as _atexit, os as _os


def rr_play_order(teams, competition, meetings=2, one_way=False):
	# v13.5.19 : ordre de jeu d'une phase de championnat / de poule = ORDRE DU CALENDRIER (ronde par ronde) au lieu de « équipe par équipe » :
	# un suspendu ou un blessé du moteur est alors celui du calendrier affiché (les cartons d'une ronde comptent pour les rondes suivantes).
	# À appeler APRÈS begin_round_robin. Renvoie [(i, j)] : indices dans `teams` de l'équipe qui reçoit et de celle qui se déplace ; la
	# 1re rencontre d'un couple est celle où l'équipe de plus petit indice reçoit (comme l'ancienne double boucle).
	out = []
	n = len(teams)
	for i in range(n):
		for j in range(n):
			if i == j or teams[i] is None or teams[j] is None or teams[i] == teams[j]:
				continue
			if one_way and j < i:
				continue
			m = 0 if i < j else 1
			rounds = _RR_ROUND.get((competition, frozenset((teams[i].nom, teams[j].nom)))) or [0, 0]
			out.append((rounds[min(m, len(rounds) - 1)], i, j))
	out.sort()
	return [(i, j) for _r, i, j in out]


def _dump_league_T():
	# v13.5.17 : outil de développement -- PF_DUMP_T=<fichier> : écrit le nombre de rondes de championnat de chaque club (alimente league_formats.py)
	path = _os.environ.get("PF_DUMP_T")
	if not path:
		return
	import json
	json.dump({k[1]: v for k, v in _LG_DONE.items() if str(k[0]).startswith("Championnat")}, open(path, "w"))


_atexit.register(_dump_league_T)
_NAT_DONE = {}      # v13.5.17 : sélection -> créneaux internationaux déjà utilisés cette saison
_NAT_GROUP_T = {}   # v13.5.17 : tournoi -> nombre de rondes de ses groupes (date de la 1re ronde à élimination directe)
_LG_DONE = {}   # v13.5.17 : (championnat, club) -> rondes déjà jouées / réservées cette saison
_LG_T = {}      # v13.5.17 : (championnat, club) -> nombre total de rondes prévu du championnat
_KO_LEG = {}    # v13.5.17 : (compétition, tour, {A, B}) -> manches déjà jouées
_CUR_TOUR = [None]   # v13.5.17 : tour en cours (posé par competition.cup_tour) pour les matchs joués sans paramètre `tour`
_CAL = [None]   # v13.5.17 : calendrier-modèle de la saison (calendar_season.Template)
_PENDING_DATE_BOX = [None]   # v13.5.17 : (date ISO, ronde globale) du match qui va être enregistré


def set_calendar_year(year):
	# v13.5.17 : une fois par saison, avant les compétitions : année de début de saison -> calendrier-modèle (dates exactes des matchs)
	import calendar_season
	_CAL[0] = calendar_season.Template(year) if year is not None else None
	_LG_DONE.clear()
	_LG_T.clear()
	_KO_LEG.clear()
	_NAT_DONE.clear()
	_NAT_GROUP_T.clear()


def _league_T(names, default):
	# v13.5.17 : nombre total de rondes du championnat (phases finales comprises), appris des saisons précédentes (league_formats.T_HINT) ;
	# la valeur la plus fréquente parmi les clubs connus, sinon `default` (aucune phase supplémentaire connue)
	try:
		import league_formats
		vals = [league_formats.T_HINT[x] for x in names if x in league_formats.T_HINT]
	except Exception:
		vals = []
	if not vals:
		return default
	best = max(set(vals), key=lambda v: (vals.count(v), v))
	return max(best, default)


_RR_USED = {}


def _tau_of_legacy(team, adv, competition, tour=None, knockout=False):
	# v13.5.17 : ANCIEN repère estimé (sans calendrier) -- repli quand set_calendar_year() n'a pas été appelé
	comp = competition or ""
	key = (comp, frozenset((team.nom, adv.nom)))
	if key in _RR_ROUND:
		k = _RR_USED.get(key, 0)
		_RR_USED[key] = k + 1
		rounds = _RR_ROUND[key]
		_tot = max(1, _RR_TOTAL.get(comp, 38))
		_r = rounds[min(k, len(rounds) - 1)]
		if _RR_TOTAL.get("phase", 0) >= 1:   # phase finale : après toute la phase régulière
			return 0.975 + 0.024 * (_r + 0.5) / _tot
		return _interp(_TAU_LEAGUE, _r / max(1, _tot - 1) * 37)
	fam = comp.split(" - ")[0]
	# un match n'a qu'UN temps de saison : on prend le plus avancé des deux clubs (compteur de matchs déjà joués dans cette famille de compétitions)
	n = max(_TAU_SEEN.get((team.nom, fam), 0), _TAU_SEEN.get((adv.nom, fam), 0))
	_TAU_SEEN[(team.nom, fam)] = _TAU_SEEN[(adv.nom, fam)] = n + 1
	label = tour or (comp.rsplit(" - ", 1)[1] if " - " in comp else "")
	if label.startswith("Tour de barrage"):
		return _TAU_BARRAGE.get(label.rsplit(" ", 1)[1], -0.015)
	if "Supercoupe" in comp or "Super" in fam:   # v13.5.17 : les supercoupes ouvrent la saison
		return -0.1
	if comp.startswith("Youth League"):   # v13.5.17
		return {"Huitièmes de finale": 0.72}.get(label, _TAU_LP[n] if n < len(_TAU_LP) else min(0.60, _TAU_LP[-1] + 0.04 * (n - len(_TAU_LP) + 1)))
	if label == "Barrage":   # v13.5.17 : barrage sans numéro de tour = barrage de fin de saison
		return 0.985
	if comp in ("Coupe", "Coupe nationale"):
		return _TAU_CUP.get(label, min(0.95, 0.17 + 0.12 * n))
	if comp == "Coupe de la Ligue":
		return _TAU_LCUP.get(label, min(0.95, 0.24 + 0.12 * n))
	if any(k in comp for k in ("Ligue des Champions", "Ligue Europa")):
		if label in _TAU_EU_KO:
			return _TAU_EU_KO[label]
		if knockout and _CUR_KO in _TAU_KO_BY_TIES:
			return _TAU_KO_BY_TIES[_CUR_KO]
		return _TAU_LP[n] if n < len(_TAU_LP) else min(0.50, _TAU_LP[-1] + 0.04 * (n - len(_TAU_LP) + 1))   # phase de ligue
	if label == "Poule":
		return 0.71
	if comp.startswith("Championnat") and " - " not in comp:
		return _interp(_TAU_LEAGUE, n)
	return min(0.97, 0.05 + 0.08 * n)


def _tau_of(team, adv, competition, tour=None, knockout=False):
	# v13.5.17 : DATE exacte du match (calendar_season.Template) -> temps de saison tau = (date - 1er août) / 304 j. La date est écrite dans
	# l'événement du match : le calendrier affiché est exactement celui d'après lequel les blessures ont été décidées.
	cal = _CAL[0]
	if cal is None:
		return _tau_of_legacy(team, adv, competition, tour, knockout)
	import calendar_season as _cs
	comp = competition or ""
	if getattr(team, "_is_nation", False):   # v13.5.17 : matchs de sélection
		d = _nation_date(cal, _cs, team, adv, comp, tour, knockout)
		_PENDING_DATE_BOX[0] = (d.isoformat(), None)
		import datetime as _dt0
		return max(-0.2, (d - _dt0.date(cal.Y, 8, 1)).days / 304.0)
	pair = frozenset((team.nom, adv.nom))
	a, b = sorted((team.nom, adv.nom))
	key = (comp, pair)
	rg = None
	if key in _RR_ROUND and not knockout and not tour:   # rencontre de championnat / de poule (les matchs à élimination directe ont leur tour)
		k = _RR_USED.get(key, 0)
		_RR_USED[key] = k + 1
		rounds = _RR_ROUND[key]
		g = rounds[min(k, len(rounds) - 1)]
		ek = _cs._eu_key(comp)
		if ek:
			d = cal.eu_lp(ek, g, a, b)
		elif comp.startswith("Youth League"):
			d = cal.yl(g, _RR_TOTAL.get(comp, 6))
		elif comp.startswith("Championnat U21"):
			d = cal.league(a, b, g, _RR_TOTAL.get(comp, g + 1), u21=True)
			rg = g
		else:
			d = cal.league(a, b, g, _RR_TOTAL.get(comp, g + 1))
			rg = g
	else:
		_suffix = comp.rsplit(" - ", 1)[1] if " - " in comp else ""
		label = tour or (_suffix if _suffix in _cs._KO_RANK or _suffix in _cs._CUP_RANK else None) or (_CUR_TOUR[0] if knockout else None) or _suffix
		kind, sub = _cs._club_kind(comp, label)
		lk = (comp, label, pair)
		leg = _KO_LEG.get(lk, 0)
		_KO_LEG[lk] = leg + 1
		if kind == "eu_q":
			try:
				nq = int(str(label).rsplit(" ", 1)[1])
			except (ValueError, IndexError):
				nq = 1
			d = cal.eu_q(sub, nq, a, b, leg)
		elif kind == "eu_ko":
			d = cal.eu_ko(sub, label, leg, a, b)
		elif kind == "eu_lp":
			d = cal.eu_lp(sub, 0, a, b)
		elif kind == "usc_semi":
			d = cal.usc(True)
		elif kind == "usc":
			d = cal.usc(False)
		elif kind in ("cup", "lcup"):
			d = cal.cup(kind == "lcup", label)
		elif kind == "playoff":
			d = cal.playoff(leg, final=(sub == "final"))
		elif kind == "ylko":
			d = cal.yl_ko(sub)
		elif kind == "u21ko":
			d = cal.u21_ko(sub)
		else:
			d = cal.other(comp)
	_PENDING_DATE_BOX[0] = (d.isoformat(), rg)
	import datetime as _dt
	return max(-0.2, (d - _dt.date(cal.Y, 8, 1)).days / 304.0)


_U21_STAGE = {"Poule": "", "Huitièmes de finale": "Huitième de finale", "Quarts de finale": "Quart de finale", "Demi-finales": "Demi-finale",
			  "Finale": "Finale", "Tour préliminaire": "Tour préliminaire"}


def _nat_norm(comp):
	# v13.5.19 : « Euro U21 - Quarts de finale » -> ("Euro U21", "Quart de finale") ; « Euro U21 - Poule » -> ("Euro U21", "") ; les
	# qualifications et tout le reste sont laissés tels quels (compétitions U21 : u21_competitions._round_robin / _knockout)
	comp = comp or ""
	if " - " in comp:
		base, suf = comp.split(" - ", 1)
		if (base.endswith("U21") or base == "Jeux Olympiques") and suf in _U21_STAGE:
			return base, _U21_STAGE[suf]
	return comp, ""


def _nation_date(cal, _cs, team, adv, comp, tour, knockout):
	# v13.5.17 : date d'un match de sélection. Tournois (groupes puis tours à élimination directe) et finales de Ligue des Nations : dates fixes
	# de l'été ; tout le reste (qualifications, Ligue des Nations, amicaux) : créneaux des trêves internationales, dans l'ordre de jeu de chaque
	# sélection (une sélection ne joue jamais deux fois le même jour).
	label = comp if comp not in ("", "Championnat") else (getattr(team, "_competition_label", None) or comp)
	label, _t21 = _nat_norm(label)   # v13.5.19 : sélections U21 (le tour est dans le libellé)
	t = tour or _t21 or (_CUR_TOUR[0] if knockout else None) or ""
	u21 = "U21" in str(label) or label == "Jeux Olympiques"
	kind, _key = _cs._nation_kind(label, t)
	a, b = sorted((team.nom, adv.nom))
	rk = (comp, frozenset((a, b)))
	if kind == "t_group":
		g = 0
		if rk in _RR_ROUND:
			k = _RR_USED.get(rk, 0)
			_RR_USED[rk] = k + 1
			rounds = _RR_ROUND[rk]
			g = rounds[min(k, len(rounds) - 1)]
		return cal.nation_group(label, g, _NAT_GROUP_T.get(label, 3), a, b)
	if kind == "t_ko":
		return cal.nation_ko(label, t, cal.nation_group_end(label, _NAT_GROUP_T.get(label, 3)), a, b)
	if kind == "nl_ko":
		return cal.nation_nl_ko(t, u21)
	if rk in _RR_ROUND and not knockout and not tour:
		k = _RR_USED.get(rk, 0)
		_RR_USED[rk] = k + 1
		rounds = _RR_ROUND[rk]
		idx = rounds[min(k, len(rounds) - 1)]
	else:   # match isolé (amical, barrage, tour de qualification à élimination directe) : prochain créneau libre des DEUX sélections
		idx = max(_NAT_DONE.get(a, 0), _NAT_DONE.get(b, 0))
		_NAT_DONE[a] = _NAT_DONE[b] = idx + 1
	return cal.nation_slot(idx, u21)


RED_MAN_DOWN = 0.22      # v13.5.19 : perte de force (attaque ET défense) d'une équipe à dix, tout le reste du match, avant pondération (joueur, poste)
_RED_ATQ_W = {"BU": 1.4, "AD": 1.2, "AG": 1.2, "MO": 1.2, "M": 1.0, "MD": 0.8, "DC": 0.7, "DD": 0.8, "DG": 0.8, "G": 0.5}
_RED_DEF_W = {"G": 1.6, "DC": 1.4, "DD": 1.2, "DG": 1.2, "MD": 1.2, "M": 1.0, "MO": 0.8, "AD": 0.7, "AG": 0.7, "BU": 0.6}


def _inmatch_factors(club_name, xi, rec):
	# v13.5.19 : (facteur atq, facteur déf) dus à ce qui arrive PENDANT le match -- expulsions (l'équipe joue à dix jusqu'au coup de sifflet final,
	# sans remplacement possible : perte proportionnelle au temps restant, à la qualité du joueur et à son poste) et blessés sortis (remplacés par
	# le banc : écart de force « sans lui » de _absence_factors, proportionnel au temps restant). Multiplicatif ; plancher 0,55.
	if not rec:
		return (1.0, 1.0)
	f_a = f_d = 1.0
	notes = [n for _nm, _p, n in xi] or [60]
	mean = sum(notes) / len(notes)
	where = {nm: (po, no) for nm, po, no in xi}
	for c in rec.get("cards") or []:
		if c.get("t") != "R":
			continue
		r = max(0.0, (90 - min(90, c.get("m") or 90)) / 90.0)
		po, no = where.get(c["n"], (None, mean * 0.85))
		imp = max(0.8, min(1.3, no / max(mean, 1)))
		f_a *= 1.0 - RED_MAN_DOWN * imp * _RED_ATQ_W.get(po, 1.0) * r
		f_d *= 1.0 - RED_MAN_DOWN * imp * _RED_DEF_W.get(po, 1.0) * r
	for n, minute in (rec.get("inj_out") or {}).items():
		r = max(0.0, (90 - minute) / 90.0)
		key = (club_name, (n,))
		f = _ABS_CACHE.get(key)
		if f is None:
			f = _ABS_CACHE[key] = _absence_factors(club_name, {n})
		f_a *= 1.0 - r * (1.0 - f[0])
		f_d *= 1.0 - r * (1.0 - f[1])
	return (max(0.55, f_a), max(0.55, f_d))


def _susp_group(club_name, comp):
	# v13.5.19 : compétition « de suspension » d'un match : L championnat (et le reste), C coupe, K coupe de la Ligue, E Europe, Y Youth League, N sélection
	if match_detail.live_is_nation(club_name):
		return "N"
	import calendar_season as _cs
	kind = _cs._club_kind(comp, None)[0]
	if kind in ("eu_q", "eu_lp", "eu_ko", "usc", "usc_semi"):
		return "E"
	return {"cup": "C", "lcup": "K", "yl": "Y", "ylko": "Y"}.get(kind, "L")


def _live_pre(club_name, tau=0.5, comp=""):
	# v13.5.4 : (suspendus du soir, facteur atq, facteur déf, blessés du soir) du club, ou None si le club n'est pas suivi. Fait baisser de 1 le
	# compteur de suspension de chacun des suspendus : à appeler UNE fois par club et par match.
	# v13.5.17 : + blessés du soir (match_detail.live_injured au temps de saison `tau`) dans l'effet sur l'attaque / la défense
	# v13.5.19 : + cartons et blessés sortis du match tirés ICI (avant le score) : un rouge ou une sortie sur blessure pèse sur le score de ce match
	# (5e élément du résultat : la fiche du match, rangée au journal par _flush_disc)
	if not match_detail.live_active(club_name):
		return None
	_grp = _susp_group(club_name, comp)   # v13.5.19
	susp = match_detail.live_suspended(club_name, _grp)
	inj = [n for n in match_detail.live_injured(club_name, tau) if n not in susp]
	out = sorted(set(susp) | set(inj))
	f_atq = f_def = 1.0
	if out:
		key = (club_name, tuple(out))
		f = _ABS_CACHE.get(key)
		if f is None:
			f = _ABS_CACHE[key] = _absence_factors(club_name, set(out))
		f_atq, f_def = f
	xi = match_detail.live_xi(club_name, set(out), lambda post, _n=club_name: _post_titulaires(_n, post))
	rec = match_detail.live_draw(club_name, tau, xi, susp, bench=match_detail.live_bench(club_name, set(out), xi), inj=inj, grp=_grp)
	m_a, m_d = _inmatch_factors(club_name, xi, rec)
	return (susp, f_atq * m_a, f_def * m_d, inj, rec)


def _pend_disc(name_a, pre_a, name_b, pre_b):
	# v13.5.4 : mémorise les deux côtés du match en cours pour _flush_disc
	global _PENDING_DISC
	_PENDING_DISC = (name_a, pre_a, name_b, pre_b)


def _flush_disc(match_id):
	# v13.5.4 : range au journal les cartons et nouvelles suspensions du match terminé (tirés AVANT le score depuis la v13.5.19 : cf. _live_pre)
	global _PENDING_DISC
	pend, _PENDING_DISC = _PENDING_DISC, None
	if pend is None:
		return
	for name, pre in ((pend[0], pend[1]), (pend[2], pend[3])):
		if pre is None:
			continue
		susp, f_atq, f_def, inj, rec = pre
		match_detail.live_commit(name, match_id, rec, eff=(f_atq, f_def) if (f_atq < 1.0 or f_def < 1.0) else None)


# v13.5.16 : PROFIL DE FORMATION. Le coach garde sa formation toute la saison (tactique, cf. coach_tactic_slots) : plus elle aligne d'attaquants
# et de milieux offensifs, plus son attaque pèse (et plus sa défense s'ouvre) ; une formation à cinq défenseurs fait l'inverse. Le facteur
# s'applique à l'attaque ET à la défense de l'équipe dans _score_v2 : face à une équipe très défensive (défense x1,07), une équipe très
# offensive (attaque x1,08) voit donc son avantage réduit -- l'opposition des deux styles joue d'elle-même. Effet borné à FORMATION_CAP.
FORMATION_GAIN = 0.6            # v13.5.16 : sensibilité (0 = aucun effet de formation)
FORMATION_CAP = 0.09             # v13.5.16 : effet maximal sur l'attaque / la défense (+-9 %)
_FORM_ATT_W = {"BU": 1.0, "AD": 0.8, "AG": 0.8, "MO": 0.5, "M": 0.15}
_FORM_DEF_W = {"DC": 1.0, "DD": 0.8, "DG": 0.8, "MD": 0.5, "M": 0.15}
_FORM_CACHE = {}
_FORM_REF = {'G': 1, 'DD': 1, 'DC': 2, 'DG': 1, 'MD': 1, 'M': 2, 'MO': 0, 'AD': 1, 'AG': 1, 'BU': 1}


def formation_profile(club_name):
	# v13.5.16 : (facteur d'attaque, facteur de défense) de la formation du club ; (1, 1) pour la formation de référence (POST_SLOTS) ou sans tactique
	slots = club_tactic_slots(club_name)
	if not slots or FORMATION_GAIN <= 0:
		return (1.0, 1.0)
	key = tuple(sorted(slots.items()))
	hit = _FORM_CACHE.get(key)
	if hit is not None:
		return hit
	def _share(sl):
		a = sum(w * sl.get(k, 0) for k, w in _FORM_ATT_W.items())
		d = sum(w * sl.get(k, 0) for k, w in _FORM_DEF_W.items())
		return a / max(a + d, 0.01)
	ref = _share(_FORM_REF)   # v13.5.16 : référence = 4-3-3 équilibré
	sh = _share(slots)
	f_a = 1.0 + max(-FORMATION_CAP, min(FORMATION_CAP, FORMATION_GAIN * (sh - ref) / ref))
	f_d = 1.0 + max(-FORMATION_CAP, min(FORMATION_CAP, FORMATION_GAIN * ((1 - sh) - (1 - ref)) / (1 - ref)))
	_FORM_CACHE[key] = (f_a, f_d)
	return _FORM_CACHE[key]


def _score_v2(team, adv, atq_home, def_away, domicile=True, away_mult=(1.0, 1.0)):
	# v13.5.0 : renvoie (score_team, score_adv) et attribue les points (3/1/0)
	# v13.5.4 : away_mult = (facteur d'attaque de adv, facteur de défense de team) liés aux suspendus du soir (cf. _live_pre)
	global _PENDING_XG
	norm = ATQ_STRUCTURAL_BIAS
	# v13.5.16 : formation de chaque coach (attaque / défense) -- cf. formation_profile
	_fp_t, _fp_a = formation_profile(team.nom), formation_profile(adv.nom)
	r_home = max(0.2, (atq_home * _fp_t[0] / max(def_away * _fp_a[1], 1)) / norm)
	r_away = max(0.2, (adv.atq * _style_factor(adv, team) * away_mult[0] * _fp_a[0] / max(team.defense * _style_factor(team, adv) * away_mult[1] * _fp_t[1], 1)) / norm)   # v13.5.4 : * away_mult ; v13.5.16 : * formation
	xg_h = XG_BASE * r_home ** XG_EXPONENT
	xg_a = XG_BASE * r_away ** XG_EXPONENT
	if domicile:
		xg_h *= XG_HOME_MULT[0]
		xg_a *= XG_HOME_MULT[1]
	# v13.5.3 : conditions de match -- météo (léger effet sur les deux xG) et affluence (stade plein : petit bonus à domicile)
	global _PENDING_COND
	_w = choices(_WEATHERS, weights=[w[1] for w in _WEATHERS])[0]
	if domicile:
		_att = int(max(8000, min(85000, 15000 + 180 * (atq_home - 150))) * uniform(0.78, 1.0))
	else:
		_att = int(uniform(55000, 80000))
	_att = int(round(_att, -2))
	xg_h *= _w[2]
	xg_a *= _w[2]
	if domicile and _att > 50000:
		xg_h *= 1.015
	_PENDING_COND = {"attendance": _att, "weather": _w[0]}
	xg_h *= gammavariate(XG_LUCK_SHAPE, 1.0 / XG_LUCK_SHAPE)
	xg_a *= gammavariate(XG_LUCK_SHAPE, 1.0 / XG_LUCK_SHAPE)
	xg_h = max(XG_CAP[0], min(XG_CAP[1], xg_h))
	xg_a = max(XG_CAP[0], min(XG_CAP[1], xg_a))
	sh, sa = _poisson(xg_h), _poisson(xg_a)
	_PENDING_XG = (round(xg_h, 2), round(xg_a, 2))
	if sh > sa:
		team.point = team.point + 3
	elif sh < sa:
		adv.point = adv.point + 3
	else:
		team.point = team.point + 1
		adv.point = adv.point + 1
	return sh, sa



def calcul_point(plage, over, under):
	a = randint(1, plage)
	if a == 1:
		over.point = over.point + 3
		score_over, score_under = score_win()
	elif a > 1 and a < max(3, plage//4):
		under.point = under.point + 1
		over.point = over.point + 1
		score_over = score_under = score_null()
	else:
		under.point = under.point + 3
		score_under, score_over = score_win()
	return score_over, score_under

def score_win():
	# Ancienne version : deux tirages indépendants (score du vainqueur, score
	# du perdant) puis correction "si perdant >= vainqueur, vainqueur =
	# perdant + 1". Cette correction ne fait que pousser le score du
	# vainqueur vers le haut (jamais l'inverse), ce qui, combiné à des poids
	# déjà généreux sur les scores 5-6, donnait une moyenne d'environ 3.2
	# buts pour le vainqueur et un score à 6 buts ou plus dans ~14% des
	# matchs décisifs — bien au-dessus de la réalité du football (moyenne
	# plutôt autour de 1.5-1.8 but pour le vainqueur, gros scores rares).
	#
	# Nouvelle version : on tire d'abord le score du perdant (faible mais pas
	# nul, comme dans la réalité), puis un écart de buts (le plus souvent 1,
	# rarement 4-5), et le score du vainqueur = perdant + écart. Le vainqueur
	# est donc structurellement toujours au-dessus, sans avoir besoin d'une
	# correction qui gonflait artificiellement les scores.
	score_loser = choices([0, 1, 2, 3], weights=[55, 30, 12, 3])[0]
	ecart = choices([1, 2, 3, 4, 5], weights=[62, 24, 9, 3, 2])[0]
	score_winner = score_loser + ecart
	return score_winner, score_loser

def score_null():
	# Même esprit : on tire directement le score du match nul (identique pour
	# les deux équipes) dans une distribution réaliste (0-0 et 1-1 fréquents,
	# 3-3 et plus rares), plutôt que de piocher dans une liste où les gros
	# scores (3-4) revenaient aussi souvent que les petits.
	return choices([0, 1, 2, 3], weights=[30, 42, 20, 8])[0]

def cup_point_return(team_a, team_b):
	if team_a.point == 3:
		return 1
	elif team_b.point == 3:
		return 0
	else:
		penalty, _, _, _ = team_a.penalty(team_b)
		if penalty == 1:
			return 1
		else:
			return 0

_RECIT_INTROS_SEC = [
	"Dans un stade électrique, {dom} et {ext} se neutralisent longtemps avant que tout ne bascule.",
	"{dom} et {ext} se livrent un duel serré, chaque occasion faisant retenir son souffle au public.",
	"Le suspense est total entre {dom} et {ext}, aucune des deux équipes ne voulant lâcher prise.",
]
_RECIT_INTROS_LARGE = [
	"{dom} prend rapidement le contrôle de la rencontre face à {ext}.",
	"{ext} tente de résister, mais {dom} impose son rythme dès l'entame.",
	"La physionomie du match penche vite du côté de {dom} face à {ext}.",
]
_RECIT_OUTROS_WIN = [
	"{vainqueur} s'impose {sv}-{sp} et soulève le trophée sous les acclamations.",
	"Au coup de sifflet final, {vainqueur} l'emporte {sv}-{sp} et entre dans l'histoire du club.",
	"{vainqueur} tient bon jusqu'au bout et s'adjuge la victoire {sv}-{sp}.",
]
_RECIT_OUTROS_PENALTIES = [
	"Rien ne sépare les deux équipes ({score}-{score}) et tout se joue aux tirs au but, où {vainqueur} garde son sang-froid.",
	"Après {score}-{score} et un round supplémentaire à suspense, {vainqueur} s'impose à la loterie des penaltys.",
]

def recit_match(dom, ext, score_dom, score_ext, contexte="match"):
	"""Génère un court récit narratif pour un match marquant (finale, choc
	au sommet, décideur de titre). `dom`/`ext` sont les noms des clubs,
	`score_dom`/`score_ext` le score final (avant tirs au but éventuels).
	`contexte` est injecté dans la phrase d'intro (ex : "la finale",
	"ce choc au sommet")."""
	ecart = abs(score_dom - score_ext)
	if ecart == 0:
		intro = choice(_RECIT_INTROS_SEC)
	elif ecart >= 3:
		intro = choice(_RECIT_INTROS_LARGE)
	else:
		intro = choice(_RECIT_INTROS_SEC)
	intro = intro.format(dom=dom, ext=ext)
	if score_dom == score_ext:
		vainqueur = choice([dom, ext])
		outro = choice(_RECIT_OUTROS_PENALTIES).format(score=score_dom, vainqueur=vainqueur)
	else:
		if score_dom > score_ext:
			vainqueur, sv, sp = dom, score_dom, score_ext
		else:
			vainqueur, sv, sp = ext, score_ext, score_dom
		outro = choice(_RECIT_OUTROS_WIN).format(vainqueur=vainqueur, sv=sv, sp=sp)
	return f"{intro} {outro}"

class TrophyCabinet:
	def __init__(self, nom):
		self.nom = nom
		self.ucl = 0
		self.uel = 0
		self.uecl = 0
		self.usc = 0
		self.champ = 0
		self.cupn = 0
		self.sup_cupn = 0
		self.pl = 0
		self.liga = 0
		self.sa = 0
		self.l1 = 0
		self.bl = 0
		self.lp = 0
		self.er = 0
		self.sl = 0
		self.jpl = 0
		self.ba = 0
		self.ps = 0
		self.plu = 0
		self.sls = 0
		self.fl = 0
		self.cssl = 0
		self.hnl = 0
		self.sld = 0
		self.en = 0
		self.slg = 0
		self.vl = 0
		self.cl = 0
		self.al = 0
		self.ek = 0
		self.otp = 0
		self.az = 0
		self.slr = 0
		self.bgl = 0
		self.plb = 0
		self.nl = 0
		self.pdi = 0
		self.cp = 0
		self.nlg = 0
		self.plis = 0
		self.ru = 0
		self.slv = 0
		self.fin = 0
		self.kaz = 0 
		self.kos = 0
		self.ilf = 0
		self.boh = 0
		self.arm = 0
		self.lux = 0
		self.mol = 0
		self.alls = 0
		self.bel = 0
		self.ando = 0
		self.let = 0
		self.mal = 0
		self.mcd = 0
		self.mont = 0
		self.geo = 0
		self.irn = 0
		self.lun = 0
		self.sama = 0
		self.est = 0

	def __repr__(self):
		return f"{self.nom} : {self.get_trophies()} ({self.ucl} Champions League + {self.uel} Europa League + {self.uecl} Europa Conference League + {self.champ} Championnats + {self.cupn} Coupes Nationales + {self.usc} UEFA Super Cup + {self.sup_cupn} Super Coupes Nationales"

	def __str__(self):
		return f"{self.nom} : {self.get_trophies()} ({self.ucl} Champions League + {self.uel} Europa League + {self.uecl} Europa Conference League + {self.champ} Championnats + {self.cupn} Coupes Nationales + {self.usc} UEFA Super Cup + {self.sup_cupn} Super Coupes Nationales"

	def get_trophies(self):
		return self.ucl + self.uel + self.uecl + self.champ + self.cupn + self.usc + self.sup_cupn

	def get_uefa1_5(self):
		return self.pl + self.liga + self.sa + self.l1 + self.bl 

	def get_uefa6_15(self):
		return self.jpl + self.fl + self.sl + self.slg + self.lp + self.er + self.plis + self.sld + self.en + self.ek + self.ps + self.plu + self.ru + self.cssl + self.ba 

	def get_uefa16_32(self):
		return (self.hnl + self.vl + self.cl + self.al + self.otp + self.az + self.slr + self.bgl
			+ self.plb + self.nl + self.pdi + self.cp + self.nlg + self.slv + self.fin
			+ self.kaz + self.kos + self.ilf + self.boh + self.arm + self.lux + self.mol
			+ self.alls + self.bel + self.ando + self.let + self.mal + self.mcd + self.sls
			+ self.mont + self.geo + self.irn + self.lun + self.sama + self.est)


# --- 7.2 "Captain Update" : Top 5 Buteurs (club et nation) ----------------
# Registre "Top 5 Buteurs" all-time d'un club ou d'une nation, sur le même
# principe find-or-create que TrophyCabinet ci-dessus (cf.
# competition.py::national_cup pour l'équivalent trophées) : une liste
# plate (`club_top_scorers` / `nation_top_scorers`, cf. run_simulation.py)
# contient un TopButeurs par club/nation déjà crédité au moins une fois,
# retrouvé par son `.nom`. Contrairement à TrophyCabinet, chaque entrée
# n'est pas un simple compteur mais un dict {nom_joueur: buts cumulés SOUS
# CE nom} : un but marqué par un joueur pour un AUTRE club (ou une autre
# nation, dans le cas très rare d'un changement de sélection) n'est jamais
# mélangé ici (cf. credit_buteur, appelé depuis players.py::player_saison
# séparément pour le club et pour la nation du joueur, chacun avec le seul
# total de buts inscrit sous ce nom-là cette saison).
#
# On garde volontairement TOUT l'historique des buteurs (pas seulement les
# 5 premiers) plutôt que de tronquer le dict à chaque saison : un joueur
# provisoirement sorti du top 5 doit pouvoir y revenir plus tard sans que
# ses buts passés aient été perdus en route. Seul `classement()` tronque,
# au moment de l'affichage.
_NON_CLUB_TOP_SCORER_NAMES = {"Libre", "Retraite", "Suspendu", "Not_Selected", "Free", "Sans club"}


class TopButeurs:
	def __init__(self, nom):
		self.nom = nom
		# {nom_joueur: buts cumulés sous ce nom (ce club ou cette nation)}
		self.buteurs = {}

	def credit(self, joueur, buts):
		if buts <= 0:
			return
		self.buteurs[joueur] = self.buteurs.get(joueur, 0) + buts

	def classement(self, n=5):
		"""Les n meilleurs buteurs, triés par buts décroissants. En cas
		d'égalité, `sorted` est stable : le joueur inséré en premier dans le
		dict (donc historiquement le premier à avoir atteint ce total)
		reste devant, comme un vrai classement all-time."""
		return sorted(self.buteurs.items(), key=lambda kv: kv[1], reverse=True)[:n]

	def rang(self, joueur, n=5):
		"""(rang 1-based, buts) de `joueur` dans le top `n` actuel, ou None
		s'il n'y figure pas (cf. fiche joueur : bandeau \"3ème au Real
		Madrid\")."""
		for i, (nom_joueur, buts) in enumerate(self.classement(n)):
			if nom_joueur == joueur:
				return i + 1, buts
		return None


def credit_buteur(registre, nom, joueur, buts):
	"""Crédite `buts` à `joueur` dans le TopButeurs de `nom` (club ou
	nation) au sein de la liste `registre`, en créant l'entrée si elle
	n'existe pas encore. Ne fait rien pour un pseudo-club ("Libre",
	"Retraite", "Suspendu"...) ou un total nul/négatif. Retourne `registre`
	(déjà muté en place, comme les autres accumulateurs de player_saison),
	pour pouvoir être ré-affecté au call site par cohérence avec le reste
	du fichier."""
	if registre is None or not nom or nom in _NON_CLUB_TOP_SCORER_NAMES or buts <= 0:
		return registre
	for entry in registre:
		if entry.nom == nom:
			entry.credit(joueur, buts)
			return registre
	nouvelle_entree = TopButeurs(nom)
	nouvelle_entree.credit(joueur, buts)
	registre.append(nouvelle_entree)
	return registre


def get_top_buteurs(registre, nom):
	"""Retrouve le TopButeurs de `nom` (club ou nation) dans `registre`, ou
	None si ce club/cette nation n'a encore jamais été crédité(e) d'un but
	(cf. fiches club/nation et joueur, report_generator.py)."""
	for entry in registre or []:
		if entry.nom == nom:
			return entry
	return None


# --- Top 5 Passeurs (club et nation) --------------------------------------
# Même principe EXACT que TopButeurs/credit_buteur/get_top_buteurs ci-dessus,
# mais pour les passes décisives (p.dpas / p.dpas_nat, cf. players.py) au
# lieu des buts (p.but / p.but_nat). Un registre séparé de TopButeurs : un
# joueur peut très bien être dans le Top 5 Buteurs d'un club sans être dans
# son Top 5 Passeurs (ou l'inverse), les deux classements vivent donc chacun
# dans leur propre liste plate (club_top_passers / nation_top_passers, cf.
# run_simulation.py), retrouvée par son `.nom` comme pour club_top_scorers.
class TopPasseurs:
	def __init__(self, nom):
		self.nom = nom
		# {nom_joueur: passes décisives cumulées sous ce nom (ce club ou cette nation)}
		self.passeurs = {}

	def credit(self, joueur, passes):
		if passes <= 0:
			return
		self.passeurs[joueur] = self.passeurs.get(joueur, 0) + passes

	def classement(self, n=5):
		"""Les n meilleurs passeurs, triés par passes décroissantes. Même
		stabilité du tri qu'un TopButeurs.classement (cf. plus haut)."""
		return sorted(self.passeurs.items(), key=lambda kv: kv[1], reverse=True)[:n]

	def rang(self, joueur, n=5):
		"""(rang 1-based, passes) de `joueur` dans le top `n` actuel, ou None
		s'il n'y figure pas."""
		for i, (nom_joueur, passes) in enumerate(self.classement(n)):
			if nom_joueur == joueur:
				return i + 1, passes
		return None


def credit_passeur(registre, nom, joueur, passes):
	"""Équivalent de credit_buteur, mais pour les passes décisives. Ne fait
	rien pour un pseudo-club ("Libre", "Retraite", "Suspendu"...) ou un total
	nul/négatif. Retourne `registre` (déjà muté en place)."""
	if registre is None or not nom or nom in _NON_CLUB_TOP_SCORER_NAMES or passes <= 0:
		return registre
	for entry in registre:
		if entry.nom == nom:
			entry.credit(joueur, passes)
			return registre
	nouvelle_entree = TopPasseurs(nom)
	nouvelle_entree.credit(joueur, passes)
	registre.append(nouvelle_entree)
	return registre


def get_top_passeurs(registre, nom):
	"""Retrouve le TopPasseurs de `nom` (club ou nation) dans `registre`, ou
	None si ce club/cette nation n'a encore jamais été crédité(e) d'une
	passe décisive."""
	for entry in registre or []:
		if entry.nom == nom:
			return entry
	return None


# --- Top 5 Matchs joués (club et nation) ----------------------------------
# Même principe EXACT que TopButeurs/TopPasseurs ci-dessus, mais pour le
# nombre de matchs disputés (p.matchs / p.matchs_nat, cf. players.py, qui
# reprennent le même calcul que "Matchs joués" déjà affiché saison par
# saison sur la fiche joueur — nombre de matchs de l'effectif club/sélection
# cette saison-là, proratisé par la disponibilité du joueur en cas de
# blessure). Registre séparé, sur le même modèle que club_top_scorers /
# club_top_passers (cf. run_simulation.py : club_top_matchs /
# nation_top_matchs).
class TopMatchs:
	def __init__(self, nom):
		self.nom = nom
		# {nom_joueur: matchs cumulés sous ce nom (ce club ou cette nation)}
		self.matchs = {}

	def credit(self, joueur, matchs):
		if matchs <= 0:
			return
		self.matchs[joueur] = self.matchs.get(joueur, 0) + matchs

	def classement(self, n=5):
		"""Les n joueurs les plus capés, triés par matchs décroissants. Même
		stabilité du tri qu'un TopButeurs.classement (cf. plus haut)."""
		return sorted(self.matchs.items(), key=lambda kv: kv[1], reverse=True)[:n]

	def rang(self, joueur, n=5):
		"""(rang 1-based, matchs) de `joueur` dans le top `n` actuel, ou None
		s'il n'y figure pas."""
		for i, (nom_joueur, matchs) in enumerate(self.classement(n)):
			if nom_joueur == joueur:
				return i + 1, matchs
		return None


def credit_matchs(registre, nom, joueur, matchs):
	"""Équivalent de credit_buteur, mais pour les matchs joués. Ne fait rien
	pour un pseudo-club ("Libre", "Retraite", "Suspendu"...) ou un total
	nul/négatif. Retourne `registre` (déjà muté en place)."""
	if registre is None or not nom or nom in _NON_CLUB_TOP_SCORER_NAMES or matchs <= 0:
		return registre
	for entry in registre:
		if entry.nom == nom:
			entry.credit(joueur, matchs)
			return registre
	nouvelle_entree = TopMatchs(nom)
	nouvelle_entree.credit(joueur, matchs)
	registre.append(nouvelle_entree)
	return registre


def get_top_matchs(registre, nom):
	"""Retrouve le TopMatchs de `nom` (club ou nation) dans `registre`, ou
	None si ce club/cette nation n'a encore jamais été crédité(e) d'un
	match."""
	for entry in registre or []:
		if entry.nom == nom:
			return entry
	return None


# --- Top 5 Capitanat (club et nation) -------------------------------------
# Même principe EXACT que TopMatchs ci-dessus, mais pour les matchs joués
# "en tant que capitaine" (p.matchs_capitanat / p.matchs_capitanat_nat, cf.
# players.py) plutôt que la totalité des matchs joués. Le brassard
# (captain_role / nat_captain_role, cf. captaincy.py) est fixé pour toute
# une saison à l'intersaison précédente — il n'y a donc pas de vrai décompte
# match par match du port du brassard — d'où une ESTIMATION : la totalité
# des matchs de la saison pour le titulaire du brassard ("C"), un TIERS de
# ses matchs pour le vice-capitaine ("VC", qui ne récupère le brassard que
# par intermittence, en l'absence du titulaire), 0 pour tout le monde.
# Registre séparé, sur le même modèle que club_top_matchs / nation_top_matchs
# (cf. run_simulation.py : club_top_captains / nation_top_captains).
class TopCapitanat:
	def __init__(self, nom):
		self.nom = nom
		# {nom_joueur: matchs de capitanat cumulés sous ce nom (ce club ou cette nation)}
		self.capitanat = {}

	def credit(self, joueur, matchs):
		if matchs <= 0:
			return
		self.capitanat[joueur] = self.capitanat.get(joueur, 0) + matchs

	def classement(self, n=5):
		"""Les n joueurs ayant le plus porté le brassard, triés par matchs de
		capitanat décroissants. Même stabilité du tri qu'un TopButeurs.classement
		(cf. plus haut)."""
		return sorted(self.capitanat.items(), key=lambda kv: kv[1], reverse=True)[:n]

	def rang(self, joueur, n=5):
		"""(rang 1-based, matchs) de `joueur` dans le top `n` actuel, ou None
		s'il n'y figure pas."""
		for i, (nom_joueur, matchs) in enumerate(self.classement(n)):
			if nom_joueur == joueur:
				return i + 1, matchs
		return None


def credit_capitanat(registre, nom, joueur, matchs):
	"""Équivalent de credit_matchs, mais pour les matchs de capitanat. Ne
	fait rien pour un pseudo-club ("Libre", "Retraite", "Suspendu"...) ou un
	total nul/négatif. Retourne `registre` (déjà muté en place)."""
	if registre is None or not nom or nom in _NON_CLUB_TOP_SCORER_NAMES or matchs <= 0:
		return registre
	for entry in registre:
		if entry.nom == nom:
			entry.credit(joueur, matchs)
			return registre
	nouvelle_entree = TopCapitanat(nom)
	nouvelle_entree.credit(joueur, matchs)
	registre.append(nouvelle_entree)
	return registre


def get_top_capitanat(registre, nom):
	"""Retrouve le TopCapitanat de `nom` (club ou nation) dans `registre`, ou
	None si ce club/cette nation n'a encore jamais été crédité(e) d'un match
	de capitanat."""
	for entry in registre or []:
		if entry.nom == nom:
			return entry
	return None


# --- Top 5 Trophées (club et nation) --------------------------------------
# Même principe EXACT que TopButeurs/TopMatchs/TopCapitanat ci-dessus, mais
# pour les trophées remportés PAR LE JOUEUR sous les couleurs d'un club ou
# d'une nation. Les compteurs carrière du joueur (p.ucl, p.champ, p.wc...)
# sont agrégés tous clubs confondus : on ne peut donc pas les lire tels quels
# sur la fiche d'un club. run_simulation.py mesure donc, chaque saison, le
# DELTA de trophées gagnés (avant/après europe() + national()) et le crédite
# au club/à la nation que le joueur représentait AU MOMENT du titre (avant
# le mercato, cf. players.py::player_saison qui change p.club ensuite).
# Registres séparés : club_top_trophies / nation_top_trophies.
_CLUB_TROPHY_ATTRS = ("ucl", "uel", "uecl", "usc", "champ", "cupn", "sup_cupn")
_NATION_TROPHY_ATTRS = ("wc", "euro", "copa_america", "nation_league", "coupe_asie", "can", "coupe_oceanie")


def club_trophy_total(p):
	"""Total des trophées de CLUB du joueur (compteurs carrière cumulés)."""
	return sum(getattr(p, a, 0) for a in _CLUB_TROPHY_ATTRS)


def nation_trophy_total(p):
	"""Total des trophées de SÉLECTION du joueur (compteurs carrière cumulés)."""
	return sum(getattr(p, a, 0) for a in _NATION_TROPHY_ATTRS)


class TopTrophees:
	def __init__(self, nom):
		self.nom = nom
		# {nom_joueur: trophées cumulés sous ce nom (ce club ou cette nation)}
		self.trophees = {}

	def credit(self, joueur, trophees):
		if trophees <= 0:
			return
		self.trophees[joueur] = self.trophees.get(joueur, 0) + trophees

	def classement(self, n=5):
		"""Les n joueurs les plus titrés, triés par trophées décroissants. Même
		stabilité du tri qu'un TopButeurs.classement (cf. plus haut)."""
		return sorted(self.trophees.items(), key=lambda kv: kv[1], reverse=True)[:n]

	def rang(self, joueur, n=5):
		"""(rang 1-based, trophées) de `joueur` dans le top `n` actuel, ou None
		s'il n'y figure pas."""
		for i, (nom_joueur, total) in enumerate(self.classement(n)):
			if nom_joueur == joueur:
				return i + 1, total
		return None


def credit_trophees(registre, nom, joueur, trophees):
	"""Équivalent de credit_buteur, mais pour les trophées remportés. Ne fait
	rien pour un pseudo-club (\"Libre\", \"Retraite\", \"Suspendu\"...) ou un
	total nul/négatif. Retourne `registre` (déjà muté en place)."""
	if registre is None or not nom or nom in _NON_CLUB_TOP_SCORER_NAMES or trophees <= 0:
		return registre
	for entry in registre:
		if entry.nom == nom:
			entry.credit(joueur, trophees)
			return registre
	nouvelle_entree = TopTrophees(nom)
	nouvelle_entree.credit(joueur, trophees)
	registre.append(nouvelle_entree)
	return registre


def get_top_trophees(registre, nom):
	"""Retrouve le TopTrophees de `nom` (club ou nation) dans `registre`, ou
	None si ce club/cette nation n'a encore jamais été crédité(e) d'un
	trophée gagné par un joueur."""
	for entry in registre or []:
		if entry.nom == nom:
			return entry
	return None


# --- Records d'âge (club et nation) ---------------------------------------
# Registre SÉPARÉ des records d'âge d'un club ou d'une nation : le plus jeune
# et le plus vieux joueur à avoir joué (au moins un match dans la saison)
# sous ses couleurs. Même principe find-or-create que TopButeurs & co (liste
# plate `club_age_records` / `nation_age_records`, cf. run_simulation.py, un
# RecordsAge par club/nation, retrouvé par son `.nom`), mais au lieu d'un
# dict de compteurs par joueur, chaque entrée ne garde que DEUX records :
# {"joueur", "age", "saison"}.
#
# L'âge retenu est celui que le joueur avait PENDANT la saison jouée (cf.
# age_de_la_saison), pas son âge actuel : player_saison() appelle aging()
# en fin de saison, donc p.age vaut déjà +1 quand run_simulation.py crédite.
#
# Égalité : le premier joueur à avoir atteint l'âge record le garde (comparaison
# stricte, comme le tri stable de TopButeurs.classement). Un même
# joueur peut en revanche battre son propre record de "plus vieux" en
# rejouant plus tard.
class RecordsAge:
	def __init__(self, nom):
		self.nom = nom
		# None tant qu'aucun joueur n'a été crédité.
		self.plus_jeune = None
		self.plus_vieux = None

	def credit(self, joueur, age, saison):
		"""Met à jour les deux records avec `joueur`, qui a joué la saison
		`saison` à l'âge `age`."""
		if age is None or age <= 0:
			return
		if self.plus_jeune is None or age < self.plus_jeune["age"]:
			self.plus_jeune = {"joueur": joueur, "age": age, "saison": saison}
		if self.plus_vieux is None or age > self.plus_vieux["age"]:
			self.plus_vieux = {"joueur": joueur, "age": age, "saison": saison}

	def records_de(self, joueur):
		"""Liste de (\"plus_jeune\" | \"plus_vieux\", record) que `joueur`
		détient actuellement pour cette entité (0, 1 ou 2 éléments : un joueur
		qui n'a joué qu'à un seul âge peut détenir les deux)."""
		out = []
		if self.plus_jeune is not None and self.plus_jeune["joueur"] == joueur:
			out.append(("plus_jeune", self.plus_jeune))
		if self.plus_vieux is not None and self.plus_vieux["joueur"] == joueur:
			out.append(("plus_vieux", self.plus_vieux))
		return out


def age_de_la_saison(joueur, saison_label):
	"""Âge que `joueur` avait pendant la saison `saison_label` (ex :
	\"2026/2027\"), lu dans la dernière ligne de son season_history (ajoutée
	par player_saison() AVANT aging()). None si le joueur n'a pas de ligne pour
	cette saison (il n'a pas été traité par la boucle de stats cette saison)."""
	historique = getattr(joueur, "season_history", None) or []
	if historique and historique[-1].get("saison") == saison_label:
		return historique[-1].get("age")
	return None


def credit_age(registre, nom, joueur, age, saison, matchs):
	"""Crédite les records d'âge de `nom` (club ou nation) au sein de la liste
	`registre`, en créant l'entrée si besoin. Ne fait rien pour un pseudo-club
	(\"Libre\", \"Retraite\", \"Suspendu\"...), un âge inconnu, ou un joueur qui n'a
	disputé aucun match (`matchs` <= 0) : le record porte sur les joueurs qui
	ont réellement JOUÉ. Retourne `registre` (déjà muté en place)."""
	if registre is None or not nom or nom in _NON_CLUB_TOP_SCORER_NAMES or age is None or matchs <= 0:
		return registre
	for entry in registre:
		if entry.nom == nom:
			entry.credit(joueur, age, saison)
			return registre
	nouvelle_entree = RecordsAge(nom)
	nouvelle_entree.credit(joueur, age, saison)
	registre.append(nouvelle_entree)
	return registre


def get_records_age(registre, nom):
	"""Retrouve le RecordsAge de `nom` (club ou nation) dans `registre`, ou None
	si ce club/cette nation n'a encore jamais été crédité(e)."""
	for entry in registre or []:
		if entry.nom == nom:
			return entry
	return None


# --- Records du club (11.1.5, séries de défaites/non-victoire 11.1.6) ---------------------------------------------
# Registre SÉPARÉ des records collectifs d'un club, toutes compétitions
# confondues : plus large victoire, plus large défaite, meilleure série de
# victoires et meilleure série d'invincibilité (victoires + nuls). Même
# principe find-or-create que RecordsAge (liste plate `club_records`, cf.
# run_simulation.py, un RecordsClub par club retrouvé par son `.nom`).
#
# Alimenté une fois par saison à partir de Club.historique (rempli par
# Club._record_match), trié par match_id (compteur global croissant : ordre
# chronologique réel, même quand l'historique fusionne plusieurs objets Club
# du même nom). Les séries se poursuivent d'une saison sur l'autre.
# Égalité : le premier à avoir atteint le record le garde (comparaison
# stricte). Plus large = plus gros écart de buts, à écart égal plus de buts
# marqués.
# v13.5.8 : seuils au-delà desquels un record du club est journalisé pour la fiche de match (écart de buts / longueur de série / retard comblé)
RECORD_MIN = {"victoire": 4, "defaite": 4, "remontee": 2, "serie_victoires": 7, "serie_invincibilite": 10,
			  "serie_defaites": 6, "serie_non_victoire": 12}


class RecordsClub:
	def __init__(self, nom):
		self.nom = nom
		self.plus_large_victoire = None   # {"adversaire","score_pour","score_contre","competition","terrain","saison"}
		self.plus_large_defaite = None
		self.serie_victoires = None       # {"nb","debut","fin"} (saisons)
		self.serie_invincibilite = None
		self._cours_v = 0                 # séries en cours (continuent entre saisons)
		self._cours_i = 0
		self._debut_v = None
		self._debut_i = None
		# 11.1.6 : séries de défaites et de non-victoire (nuls + défaites).
		self.serie_defaites = None
		self.serie_non_victoire = None
		self._cours_d = 0
		self._cours_n = 0
		self._debut_d = None
		self._debut_n = None
		# v13.5.4 : records tirés du DÉTAIL des matchs (minutes de but, score en cours) -- cf. credit_records_club_detail
		self.but_plus_rapide = None       # {"minute","joueur","adversaire","competition","terrain","saison","match_id"}
		self.plus_grosse_remontee = None  # {"deficit","score_pour","score_contre","adversaire","competition","terrain","saison","match_id"}

	# Valeurs par défaut (niveau classe) : un RecordsClub restauré depuis un
	# ancien checkpoint (sans les attributs 11.1.6) reste utilisable.
	serie_defaites = None
	serie_non_victoire = None
	_cours_d = 0
	_cours_n = 0
	_debut_d = None
	_debut_n = None
	but_plus_rapide = None         # v13.5.4 : idem pour un checkpoint d'avant la 13.5.4
	plus_grosse_remontee = None    # v13.5.4
	# v13.5.8 : journal des records établis ou battus, match par match, pour les badges « record » des fiches de match :
	# [{"type", "match_id", "saison", "val"}] (type : victoire / defaite / remontee / serie_victoires / serie_invincibilite / serie_defaites /
	# serie_non_victoire). Seuls les records NOTABLES sont journalisés (cf. RECORD_MIN) -- sinon les premiers matchs de l'histoire seraient tous
	# des « records ». None sur un checkpoint d'avant la 13.5.8 (créé à la volée).
	palmares = None

	def credit_detail(self, m, saison, minute=None, joueur=None, deficit=0):
		# v13.5.4 : crédite les records de détail d'UN match : `minute` / `joueur` = but le plus rapide de ce club dans le match,
		# `deficit` = plus gros retard (en buts) que le club a comblé pour finalement gagner. Égalité : le premier à avoir atteint
		# le record le garde (comparaison stricte), comme pour les autres records.
		pour, contre = m.get("score_pour"), m.get("score_contre")
		if pour is None or contre is None:
			return
		infos = {"adversaire": m.get("adversaire"), "score_pour": pour, "score_contre": contre,
		         "competition": m.get("competition"), "terrain": m.get("terrain"), "saison": saison,
		         "match_id": m.get("match_id")}
		if minute is not None:
			cur = self.but_plus_rapide
			if cur is None or minute < cur["minute"]:
				self.but_plus_rapide = dict(infos, minute=minute, joueur=joueur)
		if deficit and deficit > 0 and pour > contre:
			cur = self.plus_grosse_remontee
			if cur is None or (deficit, pour - contre) > (cur["deficit"], cur["score_pour"] - cur["score_contre"]):
				self.plus_grosse_remontee = dict(infos, deficit=deficit)
				self._log_record("remontee", m.get("match_id"), saison, deficit)   # v13.5.8

	# v13.5.8 : journalise un record notable (cf. RECORD_MIN) -- un seul enregistrement par (type, match)
	def _log_record(self, type_, match_id, saison, val):
		if match_id is None or val < RECORD_MIN.get(type_, 0):
			return
		if self.palmares is None:
			self.palmares = []
		if not any(r["type"] == type_ and r["match_id"] == match_id for r in self.palmares):
			self.palmares.append({"type": type_, "match_id": match_id, "saison": saison, "val": val})

	# v13.5.8 : le record « type_ » est-il toujours celui de ce match ? (« en vigueur ») -- sinon il a été battu depuis
	def record_en_vigueur(self, type_, match_id):
		cur = {"victoire": self.plus_large_victoire, "defaite": self.plus_large_defaite, "remontee": self.plus_grosse_remontee}.get(type_)
		if type_ in ("victoire", "defaite", "remontee"):
			return bool(cur) and cur.get("match_id") == match_id
		cur = getattr(self, type_, None)
		return bool(cur) and cur.get("match_fin") == match_id

	def _maj_serie(self, attr, nb, debut, fin, match_id=None):   # v13.5.8 : + match_id (dernier match qui a prolongé le record)
		courant = getattr(self, attr)
		if courant is None or nb > courant["nb"]:
			setattr(self, attr, {"nb": nb, "debut": debut, "fin": fin, "match_fin": match_id})
			self._log_record(attr, match_id, fin, nb)   # v13.5.8
		elif courant["nb"] == nb and courant["fin"] == fin:
			courant["fin"] = fin

	def credit_match(self, m, saison):
		pour, contre = m.get("score_pour"), m.get("score_contre")
		if pour is None or contre is None:
			return
		infos = {"adversaire": m.get("adversaire"), "score_pour": pour, "score_contre": contre,
		         "competition": m.get("competition"), "terrain": m.get("terrain"), "saison": saison,
		         "match_id": m.get("match_id")}   # v13.5.0 : + match_id (record cliquable -> fiche du match)
		ecart = pour - contre
		if ecart > 0:
			cur = self.plus_large_victoire
			if cur is None or (ecart, pour) > (cur["score_pour"] - cur["score_contre"], cur["score_pour"]):
				self.plus_large_victoire = infos
				self._log_record("victoire", m.get("match_id"), saison, ecart)   # v13.5.8
		elif ecart < 0:
			cur = self.plus_large_defaite
			if cur is None or (-ecart, contre) > (cur["score_contre"] - cur["score_pour"], cur["score_contre"]):
				self.plus_large_defaite = infos
				self._log_record("defaite", m.get("match_id"), saison, -ecart)   # v13.5.8
		# Séries
		if ecart > 0:
			if self._cours_v == 0:
				self._debut_v = saison
			self._cours_v += 1
			self._maj_serie("serie_victoires", self._cours_v, self._debut_v, saison, m.get("match_id"))   # v13.5.8
		else:
			self._cours_v = 0
		if ecart >= 0:
			if self._cours_i == 0:
				self._debut_i = saison
			self._cours_i += 1
			self._maj_serie("serie_invincibilite", self._cours_i, self._debut_i, saison, m.get("match_id"))   # v13.5.8
		else:
			self._cours_i = 0
		# 11.1.6 : série de défaites
		if ecart < 0:
			if self._cours_d == 0:
				self._debut_d = saison
			self._cours_d += 1
			self._maj_serie("serie_defaites", self._cours_d, self._debut_d, saison, m.get("match_id"))   # v13.5.8
		else:
			self._cours_d = 0
		# 11.1.6 : série de non-victoire (nuls + défaites)
		if ecart <= 0:
			if self._cours_n == 0:
				self._debut_n = saison
			self._cours_n += 1
			self._maj_serie("serie_non_victoire", self._cours_n, self._debut_n, saison, m.get("match_id"))   # v13.5.8
		else:
			self._cours_n = 0


def credit_records_club(registre, nom, historique, saison):
	"""Crédite les records de `nom` avec les matchs de la saison `saison`
	(`historique` = Club.historique), en créant l'entrée si besoin. Ignore les
	pseudo-clubs et un historique vide. Retourne `registre` (muté en place)."""
	if registre is None or not nom or nom in _NON_CLUB_TOP_SCORER_NAMES or not historique:
		return registre
	entry = get_records_club(registre, nom)
	if entry is None:
		entry = RecordsClub(nom)
		registre.append(entry)
	ordonne = sorted(enumerate(historique),
	                 key=lambda t: (t[1].get("match_id") if t[1].get("match_id") is not None else float("inf"), t[0]))
	for _, m in ordonne:
		entry.credit_match(m, saison)
	return registre


def credit_records_club_detail(registre, events_by_club, saison, index):
	"""v13.5.4 : crédite les records de club qui demandent le DÉTAIL des matchs : but le plus rapide et plus grosse remontée (le club a
	gagné après avoir été mené de N buts). Les minutes de but ne se connaissent qu'une fois les compositions construites
	(player_saison), d'où un crédit séparé de credit_records_club (qui a lieu avant, sur Club.historique) : on relit donc la fiche de
	chaque match (match_sheet.get, la même que celle affichée : mêmes minutes, même score en cours) à partir des événements de match.
	`events_by_club` = {club: [événements de match]} ; `index` = match_sheet.build_index(...). Retourne `registre` (muté en place)."""
	if registre is None or not events_by_club:
		return registre
	import match_sheet
	for nom, events in events_by_club.items():
		if not nom or nom in _NON_CLUB_TOP_SCORER_NAMES or not events:
			continue
		entry = get_records_club(registre, nom)
		if entry is None:
			entry = RecordsClub(nom)
			registre.append(entry)
		for ev in sorted(events, key=lambda e: (e.get("match_id") if e.get("match_id") is not None else float("inf"))):
			mid = ev.get("match_id")
			sheet = match_sheet.get(index, mid) if mid is not None else None
			if sheet is None:
				continue
			if sheet["home"]["name"] == nom:
				side, other, is_home = sheet["home"], sheet["away"], True
			elif sheet["away"]["name"] == nom:
				side, other, is_home = sheet["away"], sheet["home"], False
			else:
				continue
			first = min(side["goals"], key=lambda g: g["minute"]) if side["goals"] else None
			deficit = 0
			if side["score"] > other["score"]:
				for g in list(sheet["home"]["goals"]) + list(sheet["away"]["goals"]):
					run = g.get("running")
					if run:
						mine, theirs = (run[0], run[1]) if is_home else (run[1], run[0])
						deficit = max(deficit, theirs - mine)
			if first is None and not deficit:
				continue
			entry.credit_detail(ev, saison, minute=first["minute"] if first else None, joueur=first["scorer"] if first else None, deficit=deficit)
	return registre


def get_records_club(registre, nom):
	"""Retrouve le RecordsClub de `nom` dans `registre`, ou None."""
	for entry in registre or []:
		if entry.nom == nom:
			return entry
	return None


# --- Refactor §2.4 --------------------------------------------------------
# Player.transfert(), Player.reinsertion() et Player.libre() contenaient
# chacune la même échelle "valeur du joueur -> index max de club tiré au
# sort" recopiée ~25 fois (une elif par palier). Toute retouche de
# l'équilibrage devait être faite 3 fois à l'identique. On factorise cette
# échelle dans une seule table (VALUE_TO_MAX_CLUB_INDEX) parcourue par
# _scaled_transfert(), utilisée par les 3 méthodes. Le comportement est
# inchangé : mêmes seuils, mêmes bornes de tirage, même fonction globale
# `transfert()` appelée au final.

VALUE_TO_MAX_CLUB_INDEX = (
	(170, 0),    # valeur > 170 : club fixe (index 0), pas de tirage
	(155, 2), (145, 3), (135, 4), (125, 5), (115, 6), (110, 7), (105, 8),
	(100, 10), (95, 12), (90, 13), (85, 15), (80, 18), (75, 20), (70, 22),
	(65, 25), (60, 28), (55, 30), (50, 35), (45, 40), (40, 45), (35, 50),
	(30, 60), (25, 80), (20, 120), (15, 200), (10, 300), (5, 400), (1, 500),
)

def _fin_contrat_immediat(player):
	"""10.11.0 : True si `player` a été libéré en fin de contrat CETTE saison
	(cf. players.contract_expiry_phase) et signe dans la foulée."""
	return (getattr(player, "_fin_contrat_saison", None) is not None
	        and player.club == "Libre"
	        and getattr(player, "_fin_contrat_saison") == _season_label_of(player))

def _origine_libre(player, club_avant):
	if club_avant == "Libre" and getattr(player, "_fin_contrat_de", None) and getattr(player, "_fin_contrat_saison", None) == _season_label_of(player):
		return player._fin_contrat_de
	return club_avant

def _scaled_transfert(player, type_, club_list,
                       historic_msg="Transfert Historique !",
                       record_msg="Transfert Record !",
                       big_msg="Gros Transfert !",
                       best_free_transfert=None):
	if player.valeur > 120:
		print(historic_msg)
	elif player.valeur > 80:
		print(record_msg)
	elif player.valeur > 25:
		print(big_msg)

	club_avant = player.club
	# 10.3.8 "Sécurité des Transferts" : AUCUN transfert (payant, libre ou
	# signature) ne doit plus pouvoir envoyer un joueur dans un club dont la
	# tactique actuelle du coach en poste NE JOUE PAS son poste (même filtre
	# que celui déjà utilisé par les envies "temps_jeu"/"concurrence_poste"/
	# "brassard"/"retour_pays" -- cf. players.py::_post_ok_for_club -- mais
	# qui manquait jusqu'ici sur CE chemin, emprunté par le tirage aléatoire
	# pur, l'envie "réputation", les départs libres directs (type 2) et la
	# resignature classique d'un joueur libre (type 1) : ces 4 cas pouvaient
	# donc, avant, faire atterrir un joueur à un poste absent de la tactique
	# du club d'arrivée -- même un joueur libre.
	# Si aucun club compatible dans la fourchette normalement tirée au sort
	# cette saison, le transfert n'a simplement pas lieu (comme "l'envie
	# n'aboutit pas" ailleurs dans le moteur) -- retentera l'an prochain.
	for threshold, max_index in VALUE_TO_MAX_CLUB_INDEX:
		if player.valeur > threshold:
			low, high = (0, 0) if max_index == 0 else (1, max_index)
			candidats = [i for i in range(low, high + 1)
			             if player._libre_post_ok_for_club(club_list[i].nom)]
			if candidats:
				transfert(player, choice(candidats), type_, club_list)
			break
	else:
		candidats = [i for i in range(1, len(club_list))
		             if player._libre_post_ok_for_club(club_list[i].nom)]
		if candidats:
			transfert(player, choice(candidats), type_, club_list)

	# Suivi (audit §nouveau) des transferts "libres" (type 1 : signature libre
	# après une période sans club ; type 2 : transfert libre direct) qui
	# aboutissent réellement à un changement de club, pour le classement des
	# "10 joueurs libres avec le plus de valeur" du rapport de saison.
	if best_free_transfert is not None and type_ in (1, 2) and player.club != club_avant:
		# 10.3.0 : même 5e champ "motif" que best_transfert (cf. Player.transfert),
		# toujours None ici -- les envies de joueurs (temps_jeu/reputation)
		# passent uniquement par un transfert PAYANT (type 3), jamais par une
		# signature/transfert libre, donc aucun départ volontaire n'atterrit
		# jamais dans cette liste. Le champ est ajouté pour la cohérence de
		# structure avec best_transfert (même lecture côté rapport).
		# 10.11.0 : libéré en fin de contrat cette saison -> l'origine affichée est l'ancien club
		best_free_transfert.append((player.valeur, player.name, player.club, _origine_libre(player, club_avant), None))
	return best_free_transfert

# ---------------------------------------------------------------------------
# Probabilités de "tier" de saison (1 = catastrophique -> 5 = exceptionnelle)
# ---------------------------------------------------------------------------
# Avant : la pondération dépendait linéairement de `valeur / 200` (plafonnée
# à 200), ce qui laissait un plancher non-négligeable de saison ratée même
# pour un joueur à valeur max (~8% tier 1+2), et un joueur "confirmé" à 40M
# avait encore ~24% de chance de sortir une saison catastrophique (tier 1,
# quasi 0 but). Désormais la probabilité des tiers 1/2 décroît de façon
# EXPONENTIELLE avec la valeur (au lieu de linéaire) : elle devient vite
# anecdotique dès qu'un joueur passe un certain seuil de valeur, tout en
# gardant un plancher minimal (_TIER_FLOOR) pour qu'aucune saison ne soit
# strictement impossible (même Mbappé peut avoir une saison blanche, très
# rarement). Les tiers 4/5 montent en miroir, de façon convexe pour les
# très hautes valeurs, afin de bien différencier une vraie superstar
# (150-200M+) d'un joueur "juste bon" (60-100M).
#
# Ajuster ces constantes pour retoucher la "météo" des saisons :
#   - _CATASTROPHE_DECAY / _POOR_DECAY : plus PETIT = la saison ratée
#     devient rare plus VITE à mesure que `valeur` augmente.
#   - _GOOD_GROWTH / _GREAT_GROWTH : plus PETIT = la bonne/grande saison
#     devient fréquente plus vite avec `valeur`.
_TIER_FLOOR = 0.015
_CATASTROPHE_DECAY = 18
_POOR_DECAY = 32
_AVERAGE_TIER_WEIGHT = 0.18
_GOOD_GROWTH = 55
_GREAT_GROWTH = 90

# Continuité saison-à-saison : sans ce mécanisme, la note d'un joueur est
# retirée au hasard CHAQUE saison, indépendamment de la précédente — un
# joueur peut enchaîner une saison catastrophique puis légendaire sans
# transition, ce qui produit des carrières et des palmarès erratiques
# (ex : un Ballon d'Or différent quasi chaque année). On pondère donc le
# tirage de cette saison pour favoriser les tiers proches du tier de la
# saison précédente (`_prev_tier_idx`, 0=catastrophe .. 4=exceptionnelle) :
# un joueur reste globalement "dans sa forme récente", sans pour autant
# rendre les trajectoires (progression, déclin) impossibles.
# _CONTINUITY_STRENGTH proche de 1 = quasi pas de mémoire (comportement
# d'avant) ; proche de 0 = très forte inertie d'une saison sur l'autre.
_CONTINUITY_STRENGTH = 0.55

# Influence du NIVEAU DE CLUB (moyenne atq/defense en début de saison, 0-100,
# même échelle que .note) sur le tirage de la saison d'un joueur, en plus de
# sa valeur marchande individuelle. Objectif : un titulaire d'un club fort a
# une probabilité plus élevée de sortir une bonne saison, sans que ça
# n'écrase l'effet de sa propre valeur (influence "modérée").
# 0 = aucune influence (comportement d'avant) ; 1 = le niveau de club
# remplace entièrement la valeur individuelle dans le tirage.
_CLUB_INFLUENCE = 0.30
# Niveau de club considéré comme "moyen" (ligne de base sans effet ni positif
# ni négatif) : centré sur le milieu de l'échelle note (0-100).
_CLUB_LEVEL_BASELINE = 50
# Amplitude maximale du bonus/malus appliqué à la valeur effective d'un
# joueur du fait du niveau de son club (±30% par défaut), pour éviter qu'un
# club extrême (bug de données, saison de relégation catastrophique...) ne
# fasse s'effondrer ou exploser le tirage.
_CLUB_FACTOR_CLAMP = 0.30

# Probabilité, UNE FOIS dans le tier 5 ("saison exceptionnelle"), d'obtenir
# une note 95-100 plutôt que 86-94 (cf. Player.stats). Ajuster ce chiffre pour
# retoucher la rareté des notes quasi-parfaites : plus BAS = 95-100 plus rare.
_EXCEPTIONAL_NOTE_CHANCE = 0.15


def _season_tier_weights(valeur, club_level=None):
	"""Poids (non normalisés) des 5 tiers de saison en fonction de la valeur
	marchande du joueur, modulés (influence modérée, cf. _CLUB_INFLUENCE) par
	le niveau de son club si `club_level` est fourni. Voir commentaire
	ci-dessus pour la logique."""
	valeur = max(0, valeur)
	if club_level is not None:
		ecart = (club_level - _CLUB_LEVEL_BASELINE) / _CLUB_LEVEL_BASELINE
		ecart = max(-_CLUB_FACTOR_CLAMP, min(_CLUB_FACTOR_CLAMP, ecart))
		club_factor = 1 + _CLUB_INFLUENCE * ecart
		valeur = valeur * club_factor
	tier1 = _TIER_FLOOR + 0.35 * exp(-valeur / _CATASTROPHE_DECAY)
	tier2 = _TIER_FLOOR + 0.45 * exp(-valeur / _POOR_DECAY)
	tier3 = _AVERAGE_TIER_WEIGHT
	tier4 = _TIER_FLOOR + 0.55 * (1 - exp(-valeur / _GOOD_GROWTH))
	tier5 = _TIER_FLOOR + 0.42 * (1 - exp(-valeur / _GREAT_GROWTH))
	return [tier1, tier2, tier3, tier4, tier5]


def _apply_continuity(weights, prev_tier_idx, strength=_CONTINUITY_STRENGTH):
	"""Favorise les tiers proches de `prev_tier_idx` (saison précédente) par
	rapport aux tiers éloignés, pour lisser les trajectoires de forme d'un
	joueur d'une saison sur l'autre. Ne fait rien à la 1ère saison connue
	(prev_tier_idx is None)."""
	if prev_tier_idx is None:
		return weights
	return [w * (strength ** abs(i - prev_tier_idx)) for i, w in enumerate(weights)]


class Player:
	# v12.5.2 : la valeur marchande est TOUJOURS arrondie à 2 décimales, quel que soit le calcul qui la modifie (gain de saison,
	# baisse pour manque de temps de jeu, blessure, plafond...) : propriété lue/écrite dans __dict__["valeur"], donc les
	# sauvegardes existantes restent compatibles (et leurs anciennes valeurs non arrondies sont arrondies à la lecture).
	@property
	def valeur(self):
		v = self.__dict__.get("valeur", 0)
		return round(v, 2) if isinstance(v, float) else v

	@valeur.setter
	def valeur(self, v):
		self.__dict__["valeur"] = round(v, 2) if isinstance(v, float) else v

	def __init__(self, club, post):
		self.nat = nation_select()
		self.name = name_select(self.nat)
		identifiers.ensure(self, "player")   # v13.8.0
		self.club = club
		self.pc = [club]
		self.post = post
		self.age = randint(15, 21)
		self.suspension = 0
		self.tr = 0
		self.trophies = 0
		# SÉCURITÉ REGEN (troph. individuels) : nombre de saisons où le joueur a
		# réellement eu un club actif et disputé des matchs (incrémenté dans
		# player_saison, cf. players.py). Reste à 0 pour un joueur tout juste
		# généré (remplaçant d'un retraité, complément de sélection nationale,
		# etc.) tant qu'il n'a pas encore joué le moindre match — utilisé pour
		# l'écarter des nominations aux trophées individuels cette saison-là
		# (cf. _regen_safe), sauf lors de la toute première saison simulée.
		self.seasons_played = 0
		self.bo = 0
		self.bocaf = 0
		self.uefam = 0
		self.toty = 0
		self.sdom = 0
		self.pk = 0
		self.yas = 0
		self.gobo = 0
		self.valeur = randint(10, 20)
		# v12.2.0 : potentiel max de valeur (tirage rare, jusqu'à 250) ; ré-ajusté par
		# player_search() pour les joueurs de la base de données
		self.plafond = potential.draw_generated(self.valeur)
		# v12.9.0 : formation au centre d'un club {"club", "note", "saison"} (posée par academy.form_youth) ; None = joueur sans centre (BD, regen...)
		self.formation = None
		self.pval = 0
		# v12.3.0 : le club de prime est le club propriétaire, pas le club d'accueil d'un prêt
		self.pclub = getattr(self, "loan_parent", None) or self.club
		self.page = self.age
		# Renseignés uniquement au moment de la retraite (cf. players.py::player_saison) :
		# dernier vrai club occupé, et choix (True/False) de reconversion en coach.
		self.last_club = None
		self.became_coach = False
		# Nombre de mois restants d'indisponibilité pour blessure. Tant que > 0,
		# le joueur reste rattaché à son club mais est exclu du calcul de force
		# du club (moyenne_lvl_players) et voit ses stats de la saison amputées
		# au prorata (cf. Player.stats / player_saison dans players.py).
		self.injured_months = 0
		# 10.9.0 : durée de contrat en saisons (cf. contracts.py). None = pas encore
		# initialisé (base de départ / partie chargée) : tick_all() le tire alors.
		self.contrat_restant = None
		self._contrat_neuf = False
		# 9.14 : fragilité physique cumulée (points de %, >= 0), augmentée par
		# les blessures moyennes/graves/très graves (cf. INJURY_TYPES et
		# blessure()). Vient s'ajouter à injury_mod (style du coach) dans le
		# tirage de blessure suivant : un joueur qui a connu une blessure
		# sérieuse a un risque de rechute/nouvelle blessure durablement accru,
		# sans jamais redescendre (séquelle qui reste toute la carrière).
		self.injury_fragility = 0
		# v12.10.0 : état de blessure longue durée / convalescence (None = aucun, cf. long_injuries.register)
		self.long_injury = None
		# 9.15 "Suspensions en matchs" : compteur de MATCHS restant à purger
		# (blessure / suspension), décompté au fil des saisons suivantes en
		# fonction du nombre RÉEL de matchs joués par le club cette saison-là
		# (cf. player_saison), au lieu d'une fraction fixe (1/12 par mois).
		# injury_matches_out et suspension_matches_out sont cumulés ensemble
		# pour le calcul de disponibilité, mais suivis séparément pour rester
		# lisibles dans les rapports (cf. report_generator).
		self.injury_matches_out = 0
		self.suspension_matches_out = 0
		# Casier disciplinaire (équivalent de injury_fragility pour les
		# suspensions) : les motifs graves/très graves l'augmentent durablement
		# et rendent une nouvelle suspension plus probable (cf. ban()).
		self.suspension_fragility = 0
		self.csors = 0
		self.but = 0
		self.sbut = 0
		self.dpas = 0
		self.sdpas = 0
		# Buts/passes décisives EN SÉLECTION NATIONALE, distincts de but/dpas
		# (club) : mêmes noms suffixés _nat, remplis par
		# _distribute_nation_matches (players.py) à partir de l'historique
		# de la nation cette saison-là.
		self.but_nat = 0
		self.sbut_nat = 0
		self.dpas_nat = 0
		self.sdpas_nat = 0
		# Nombre de matchs disputés CETTE saison (club, puis sélection) : même
		# calcul que "Matchs joués" déjà affiché sur la fiche joueur (cf.
		# players.py::player_saison), exposé ici comme simple compteur pour
		# pouvoir être crédité au Top 5 Matchs all-time (match.py::TopMatchs /
		# credit_matchs), exactement comme but/but_nat le sont déjà pour le
		# Top 5 Buteurs. Remis à 0 (recalculé) à chaque saison, jamais
		# cumulé ici — le cumul all-time vit dans le registre TopMatchs.
		self.matchs = 0
		self.matchs_nat = 0
		# Cumul carrière (jamais réinitialisé), même principe que sbut/sdpas :
		# incrémentés chaque saison par player_saison() (players.py) à partir
		# de matchs/matchs_nat ci-dessus, avant que ceux-ci soient recalculés
		# pour la saison suivante. Alimente la fiche joueur (stats carrière
		# all-time, cf. report_generator.py::_player_career_stats_html).
		self.smatchs = 0
		self.smatchs_nat = 0
		# Matchs joués "en tant que capitaine" (saison en cours, puis cumul
		# carrière) : capitaine = tous les matchs de la saison, vice-capitaine
		# = un tiers de ses matchs (cf. players.py::player_saison, qui lit
		# captain_role/nat_captain_role pour pondérer). Alimente le Top 5
		# Capitanat all-time (TopCapitanat/credit_capitanat, cf. plus bas),
		# exactement comme matchs/matchs_nat alimentent le Top 5 Matchs.
		self.matchs_capitanat = 0
		self.matchs_capitanat_nat = 0
		self.smatchs_capitanat = 0
		self.smatchs_capitanat_nat = 0
		self.matchs_capitanat_u21 = 0   # v13.6.0 : matchs en capitaine de la sélection U21 (saison / carrière)
		self.smatchs_capitanat_u21 = 0
		self.cleans = 0
		self.scleans = 0
		# v12.8.0 : clean sheets EN SÉLECTION (gardiens), distincts de cleans/scleans (club) : mêmes noms suffixés _nat,
		# remplis par _distribute_nation_matches (players.py) à partir des vrais matchs de la sélection
		self.cleans_nat = 0
		self.scleans_nat = 0
		self.tacler = 0
		self.stacler = 0
		# BONUS FIX AUDIT : sert à ne pas faire la toute première moyenne de
		# `stacler` avec un `stacler` précédent fictif à 0 (cf. Player.stats),
		# ce qui divisait par deux le taux de tacles réussis affiché lors de
		# la 1ère saison d'un défenseur et biaisait sa moyenne carrière
		# ensuite. getattr(..., False) dans stats() rend ce flag rétro-
		# compatible avec d'éventuelles sauvegardes existantes (pickle).
		self._tacler_init = False
		self.passc = 0
		self.spassc = 0
		self.note = randint(80, 100)
		# Tier de la saison précédente (0=catastrophe .. 4=exceptionnelle),
		# utilisé par _apply_continuity pour lisser la forme d'une saison sur
		# l'autre. None tant qu'aucune saison n'a été jouée.
		self._prev_tier_idx = None
		# --- 7.0 "Captain Update" ---
		# Brassard en CLUB : None / "C" (capitaine) / "VC" (vice-capitaine).
		# Recalculé chaque intersaison par captaincy.assign_captains (score de
		# légitimité + bonus de continuité), cf. captaincy.py.
		self.captain_role = None
		# Brassard en SÉLECTION NATIONALE : indépendant du brassard club (un
		# joueur peut être capitaine de son club sans l'être en sélection, et
		# inversement). Recalculé par captaincy.assign_national_captains.
		self.nat_captain_role = None
		# v13.6.1 : HIÉRARCHIE DES TIREURS (cf. set_pieces.py) : rang de tireur de penalty / de coup franc (0 = n°1, None = hors Top 5), en club,
		# en sélection A (nat_) et en sélection U21 (u21n_). Recalculé à chaque intersaison par set_pieces.assign_*.
		self.pen_rank = None
		self.fk_rank = None
		self.nat_pen_rank = None
		self.nat_fk_rank = None
		self.u21n_pen_rank = None
		self.u21n_fk_rank = None
		# Nombre de saisons CONSÉCUTIVES passées dans le club actuel (remis à
		# 1 dès qu'il rejoint un nouveau club, à 0 s'il n'a pas de club actif
		# cette saison) : cf. players.py::player_saison (passe 1). Sert de
		# critère d'ancienneté/fidélité au score de légitimité du capitanat.
		self.club_tenure_seasons = 0
		# v12.3.0 : prêts (cf. loans.py) -- club propriétaire si le joueur est prêté (son `club` est alors le club d'accueil), historique des prêts
		self.loan_parent = None
		self.loan_history = []
		# Historique du brassard (club et sélection confondus) : une entrée
		# par saison où le joueur a porté le brassard (C ou VC), pour la
		# fiche joueur du rapport HTML.
		self.captain_history = []
		# v11.7.0 : système de NUMÉROS (cf. shirt_numbers.py). fav_number = numéro fétiche (tiré
		# une fois, None = pas de favori) ; club_number / nat_number = numéro actuel en club / en
		# sélection ; nat_number_streak = rappels consécutifs avec la même sélection (continuité) ;
		# number_history = une entrée par saison et par équipe {saison, type, equipe, numero, motif}.
		self.fav_number = None
		self._fav_done = False
		self.club_number = None
		self._club_number_team = None
		self.nat_number = None
		self._nat_number_team = None
		self.nat_number_streak = 0
		self.club_numbers_by_team = {}
		self._last_club_number = None
		self.number_history = []
		self.redcard = 0
		self.sredcard = 0
		self.yelcard = 0
		self.syelcard = 0
		self.ucl = 0
		self.uel = 0
		self.uecl = 0
		self.usc = 0
		self.champ = 0
		self.cupn = 0
		self.sup_cupn = 0
		self.wc = 0
		self.euro = 0
		self.copa_america = 0
		self.nation_league = 0
		self.coupe_asie = 0
		self.can = 0
		self.coupe_oceanie = 0
		# Historique persistant (rempli saison après saison, vivant dans l'objet
		# Player checkpointé par pickle) : sert à générer la fiche joueur complète
		# (transferts, blessures, suspensions) dans le rapport HTML.
		self._season_label = CURRENT_SEASON_LABEL   # 10.10.0 : jamais vide si la saison est connue
		self.transfer_history = []
		self.injury_history = []
		self.suspension_history = []
		self.season_history = []
		# v12.0.3 : historique d'évolution (changements de poste décidés par le coach, cf. position_change.py),
		# affiché dans l'onglet « Évolution » de la fiche joueur. Une entrée par changement.
		self.evolution_history = []

	def __repr__(self):
		base_return = f"{self.name}, le {self.post.nom} {self.nat.gent}({self.pc}), Stats carrière : \n - {self.bo} Balon D'Or, {self.gobo} Golden Boy, {self.toty} Team Of The Year, "
		if self.post.abrv == "G":
			base_return += f"{self.yas} Trophées Yashin, "
		else:
			base_return += f"{self.sdom} Soulier d'Or Mondiale, "
		base_return += f"{self.uefam} UEFA Man of the Year, "
		if self.nat.cont == "Afrique":
			base_return += f"{self.bocaf} Balon D'Or Africain "	
		base_return += f"\n - Stats : {self.sbut} Buts, {self.sdpas} Passes Décisives, "
		if self.post.zn == "Gardien":
			base_return += f"{self.scleans} Clean Sheet, "
		elif self.post.abrv == "MD" or self.post.zn == "Défense":
			base_return += f"{self.stacler} % de Tacles Réussis, "
		elif self.post.abrv == "M":
			base_return += f"{self.spassc} Passes Clés, " 
		base_return += f"{self.syelcard} Cartons Jaunes, {self.sredcard} Cartons Rouges \n - {self.valeur} Millions d'Euro "
		if self.club != "Retraite":
			base_return += f"à {self.age} "
		else:
			base_return += f"au moment de sa Retraite "
		base_return += f"\n - Prime : {self.pval} Millions d'Euro à {self.page} ans au {self.pclub} \n - Trophées : {self.get_trophies()} ({self.wc} Coupes du Monde + {self.ucl} Champions League"
		if self.nat.cont == "Europe":
			base_return += f" + {self.euro} Euro + {self.nation_league} Nations Leagues"
		elif self.nat.cont == "Afrique":
			base_return += f" + {self.can} Coupe d'Afrique des Nations"
		elif self.nat.cont == "Asie":
			base_return += f" + {self.coupe_asie} Coupe d'Asie des Nations"
		elif self.nat.cont == "Océanie":
			base_return += f" + {self.coupe_oceanie} Coupe d'Océanie"
		elif self.nat.cont == "Amérique du Nord" or self.nat.cont =="Amérique du Sud":
			base_return += f" + {self.copa_america} Copa America"
		base_return += f" + {self.uel} Europa League + {self.uecl} Europa Conference League + {self.champ} Championnats + {self.cupn} Coupes Nationales + {self.usc} UEFA Super Cup + {self.sup_cupn} Super Coupes Nationales )"
		return base_return

	def __str__(self):
		return self.__repr__()

	def get_trophies(self):
		self.trophies = self.ucl + self.uel + self.uecl + self.champ + self.cupn + self.usc + self.wc + self.euro + self.copa_america + self.nation_league + self.coupe_asie + self.can + self.coupe_oceanie + self.sup_cupn
		return self.trophies

	# v12.3.0 : `defer_gain=True` (players.player_saison) -> le bonus de valeur de la saison n'est pas ajouté tout de suite mais
	# mis de côté (_pending_gain) : le temps de jeu n'est connu qu'après les compositions, cf. apply_pending_gain()
	def stats(self, availability=1.0, club_level=None, defer_gain=False):
		# FIX AUDIT : les compteurs de la saison EN COURS doivent repartir de
		# zéro à chaque appel. Avant ce correctif, seuls les attributs
		# effectivement affectés par la branche (tier x poste) tirée plus bas
		# étaient réécrits : un poste/tier qui ne fixe pas `redcard` (ou
		# `yelcard`, `but`, `dpas`, `tacler`, `passc`, `cleans`) laissait
		# l'ancienne valeur de la saison précédente en place. Cette valeur
		# obsolète était ensuite ré-additionnée aux cumuls carrière
		# (sbut, sdpas, scleans, sredcard, syelcard, stacler...) comme si le
		# joueur l'avait de nouveau produite cette saison, gonflant les stats
		# de carrière au fil des saisons de façon incohérente. Voir l'audit
		# "application des stats aux joueurs".
		self.but = 0
		self.dpas = 0
		self.cleans = 0
		self.tacler = 0
		self.passc = 0
		self.yelcard = 0
		self.redcard = 0
		options = [1, 2, 3, 4, 5]
		poids = _season_tier_weights(self.valeur, club_level)
		poids = _apply_continuity(poids, getattr(self, "_prev_tier_idx", None))
		somme = sum(poids)
		poids = [p / somme for p in poids]
		choix = choices(options, weights=poids, k=1)
		self._prev_tier_idx = choix[0] - 1
		# v12.3.0 : valeur avant le bonus/malus du tiers tiré (pour isoler le gain de la saison)
		_valeur_avant_tier = self.valeur
		if choix[0] == 1:
			if self.post.abrv == "G":
				self.cleans = randint(0, 3)
				self.yelcard = randint(5, 7)
				self.redcard = randint(2, 3)
			elif self.post.abrv == "DC":
				self.tacler = randint(40, 50)
				self.but = randint(0, 1)
				self.yelcard = randint(7, 10)
				self.redcard = randint(3, 4)
			elif self.post.abrv == "DD" or self.post.abrv == "DG":
				self.tacler = randint(10, 20)
				self.yelcard = randint(6, 9)
				self.redcard = randint(2, 3)
			elif self.post.abrv == "MD":
				self.tacler = randint(40, 55)
				self.but = randint(0, 1)
				self.yelcard = randint(6, 8)
				self.redcard = randint(2, 3)
			elif self.post.abrv == "M":
				self.passc = randint(10, 20)
				self.dpas = randint(0, 1)
				self.but = randint(0, 1)
				self.yelcard = randint(4, 6)
				self.redcard = randint(1, 2)
			elif self.post.abrv == "MO":
				self.but = randint(0, 1)
				self.dpas = randint(0, 1)
				self.yelcard = randint(2, 4)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "AD" or self.post.abrv == "AG":
				self.dpas = randint(0, 1)
				self.but = randint(1, 3)
				self.yelcard = randint(2, 3)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "BU":
				self.but = randint(0, 5)
				self.dpas = randint(0, 1)
				self.yelcard = randint(2, 4)
				self.redcard = randint(1, 2)
			self.valeur += randint(-20, -10)
			self.note = randint(1, 10)
		elif choix[0] == 2:
			if self.post.abrv == "G":
				self.cleans = randint(3, 6)
				self.dpas = randint(0, 1)
				self.yelcard = randint(3, 5)
				self.redcard = randint(1, 2)
			elif self.post.abrv == "DC":
				self.tacler = randint(55, 65)
				self.dpas = randint(0, 1)
				self.but = randint(1, 2)
				self.yelcard = randint(5, 7)
				self.redcard = randint(2, 3)
			elif self.post.abrv == "DD" or self.post.abrv == "DG":
				self.tacler = randint(20, 35)
				self.dpas = randint(1, 2)
				self.but = randint(0, 1)
				self.yelcard = randint(4, 7)
				self.redcard = randint(1, 2)
			elif self.post.abrv == "MD":
				self.tacler = randint(55, 65)
				self.dpas = randint(0, 1)
				self.but = randint(1, 2)
				self.yelcard = randint(4, 6)
				self.redcard = randint(1, 2)
			elif self.post.abrv == "M":
				self.passc = randint(20, 30)
				self.dpas = randint(1, 2)
				self.but = randint(1, 2)
				self.yelcard = randint(3, 5)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "MO":
				self.dpas = randint(1, 3)
				self.but = randint(1, 3)
				self.yelcard = randint(1, 3)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "AD" or self.post.abrv == "AG":
				self.dpas = randint(1, 3)
				self.but = randint(3, 5)
				self.yelcard = randint(1, 2)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "BU":
				self.dpas = randint(1, 2)
				self.but = randint(5, 10)
				self.yelcard = randint(1, 3)
				self.redcard = randint(0, 1)
			self.valeur += randint(-5, 0)
			self.note = randint(11, 40)
		elif choix[0] == 3:
			if self.post.abrv == "G":
				self.cleans = randint(7, 12)
				self.dpas = randint(1, 2)
				self.but = randint(0, 1)
				self.yelcard = randint(2, 4)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "DC":
				self.tacler = randint(65, 75)
				self.dpas = randint(0, 1)
				self.but = randint(2, 3)
				self.yelcard = randint(4, 6)
				self.redcard = randint(1, 2)
			elif self.post.abrv == "DD" or self.post.abrv == "DG":
				self.tacler = randint(35, 50)
				self.dpas = randint(3, 5)
				self.but = randint(1, 2)
				self.yelcard = randint(3, 5)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "MD":
				self.tacler = randint(65, 75)
				self.dpas = randint(1, 2)
				self.but = randint(2, 4)
				self.yelcard = randint(3, 5)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "M":
				self.passc = randint(30, 50)
				self.dpas = randint(2, 4)
				self.but = randint(2, 4)
				self.yelcard = randint(2, 4)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "MO":
				self.dpas = randint(3, 6)
				self.but = randint(3, 6)
				self.yelcard = randint(1, 2)
			elif self.post.abrv == "AD" or self.post.abrv == "AG":
				self.dpas = randint(3, 6)
				self.but = randint(5, 8)
				self.yelcard = randint(1, 2)
			elif self.post.abrv == "BU":
				self.dpas = randint(3, 4)
				self.but = randint(10, 15)
				self.yelcard = randint(1, 2)
				self.redcard = randint(0, 1)
			self.note = randint(41, 70)
		elif choix[0] == 4:
			if self.post.abrv == "G":
				self.cleans = randint(12, 18)
				self.dpas = randint(2, 3)
				self.but = randint(0, 1)
				self.yelcard = randint(1, 3)
			elif self.post.abrv == "DC":
				self.tacler = randint(75, 85)
				self.dpas = randint(1, 2)
				self.but = randint(3, 5)
				self.yelcard = randint(2, 4)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "DD" or self.post.abrv == "DG":
				self.tacler = randint(50, 65)
				self.dpas = randint(5, 7)
				self.but = randint(2, 3)
				self.yelcard = randint(2, 4)
				self.redcard = randint(0, 1)
			elif self.post.abrv == "MD":
				self.tacler = randint(75, 85)
				self.dpas = randint(2, 3)
				self.but = randint(4, 6)
				self.yelcard = randint(1, 3)
			elif self.post.abrv == "M":
				self.passc = randint(50, 70)
				self.dpas = randint(4, 6)
				self.but = randint(4, 6)
				self.yelcard = randint(1, 3)
			elif self.post.abrv == "MO":
				self.dpas = randint(6, 10)
				self.but = randint(6, 10)
				self.yelcard = randint(0, 1)
			elif self.post.abrv == "AD" or self.post.abrv == "AG":
				self.dpas = randint(6, 10)
				self.but = randint(8, 12)
				self.yelcard = randint(0, 1)
			elif self.post.abrv == "BU":
				self.dpas = randint(4, 6)
				self.but = randint(15, 25)
				self.yelcard = randint(0, 1)
			self.valeur += randint(0, 5)
			self.note = randint(71, 85)
		else:
			if self.post.abrv == "G":
				self.cleans = randint(18, 30)
				self.dpas = randint(3, 5)
				self.but = randint(1, 2)
				self.yelcard = randint(0, 1)
			elif self.post.abrv == "DC":
				self.tacler = randint(85, 95)
				self.dpas = randint(2, 3)
				self.but = randint(5, 7)
				self.yelcard = randint(1, 2)
			elif self.post.abrv == "DD" or self.post.abrv == "DG":
				self.tacler = randint(65, 80)
				self.dpas = randint(8, 12)
				self.but = randint(3, 5)
				self.yelcard = randint(1, 2)
			elif self.post.abrv == "MD":
				self.tacler = randint(85, 95)
				self.dpas = randint(3, 5)
				self.but = randint(6, 10)
				self.yelcard = randint(0, 1)
			elif self.post.abrv == "M":
				self.passc = randint(70, 100)
				self.dpas = randint(6, 10)
				self.but = randint(6, 8)
				self.yelcard = randint(0, 1)
			elif self.post.abrv == "MO":
				self.dpas = randint(10, 17)
				self.but = randint(10, 17)
			elif self.post.abrv == "AD" or self.post.abrv == "AG":
				self.dpas = randint(10, 20)
				self.but = randint(15, 25)
				self.yelcard = randint(0, 1)
			elif self.post.abrv == "BU":
				self.dpas = randint(6, 10)
				self.but = randint(25, 40)
			self.valeur += randint(10, 15)
			# AJOUT (demande utilisateur) : avant ce correctif, tier 5 tirait
			# directement note = randint(86, 100) — la tranche "exceptionnelle"
			# (95-100), censée être rarissime, sortait donc quasi aussi souvent
			# que le simple "très bon" (86-94). On isole maintenant 95-100
			# derrière un tirage à part, avec une probabilité volontairement
			# faible (_EXCEPTIONAL_NOTE_CHANCE) : la tranche 86-94 reste le
			# résultat normal d'une bonne saison, 95-100 devient un évènement
			# rare même pour les meilleurs joueurs.
			if random() < _EXCEPTIONAL_NOTE_CHANCE:
				self.note = randint(95, 100)
			else:
				self.note = randint(86, 94)
		# v12.3.0 : le GAIN de valeur de la saison (tiers 4 et 5) est mis de côté si demandé ; il sera appliqué, pondéré par le
		# temps de jeu réel, par apply_pending_gain() (les baisses de valeur, elles, restent immédiates)
		self._pending_gain = 0
		if defer_gain and self.valeur > _valeur_avant_tier:
			self._pending_gain = self.valeur - _valeur_avant_tier
			self.valeur = _valeur_avant_tier
		# Un joueur qui a manqué une partie de la saison (blessure en cours,
		# cf. availability calculé dans player_saison) ne doit pas produire une
		# saison pleine : ses stats et sa note sont amputées au prorata du temps
		# manqué, sans quoi une indisponibilité de plusieurs mois resterait sans
		# effet sur son bilan de saison (audit §3).
		availability = max(0.0, min(1.0, availability))
		if availability < 1.0:
			self.but = round(self.but * availability)
			self.dpas = round(self.dpas * availability)
			self.cleans = round(self.cleans * availability)
			self.tacler = round(self.tacler * availability)
			self.passc = round(self.passc * availability)
			self.yelcard = round(self.yelcard * availability)
			self.redcard = round(self.redcard * availability)
			# La note tend vers 1 (temps de jeu quasi nul) plutôt que vers 0,
			# cohérent avec le plancher utilisé partout ailleurs dans le moteur.
			self.note = round(1 + (self.note - 1) * availability)
		self.sbut += self.but
		self.spassc += self.passc
		self.scleans += self.cleans
		self.sdpas += self.dpas
		self.sredcard += self.redcard
		self.syelcard += self.yelcard
		if self.tacler and not getattr(self, "_tacler_init", False):
			# 1ère saison avec un vrai tacler : on l'affiche tel quel plutôt
			# que de le diviser par deux avec un stacler=0 fictif.
			self.stacler = self.tacler
			self._tacler_init = True
		else:
			self.stacler = (self.stacler + self.tacler) // 2
		# v12.2.0 : les bonus de valeur de la saison ne peuvent pas dépasser le plafond
		potential.clamp(self)
		if self.valeur < 1:
			self.valeur = 1
		if self.valeur >= self.pval:
			self.pval = self.valeur
			# v12.3.0 : le club de prime est le club propriétaire, pas le club d'accueil d'un prêt
			self.pclub = getattr(self, "loan_parent", None) or self.club
			self.page = self.age

	# v12.3.0 : applique le gain de valeur de la saison mis de côté par stats(defer_gain=True), multiplié par `factor`
	# (potential.playtime_factor : 1.0 = temps de jeu normal, ~0.1 = presque aucun match). Mêmes garde-fous que stats() :
	# plafond de potentiel, plancher à 1, valeur de prime. Renvoie le gain réellement ajouté.
	def apply_pending_gain(self, factor=1.0):
		gain = getattr(self, "_pending_gain", 0) or 0
		self._pending_gain = 0
		if gain <= 0:
			return 0
		# v12.4.0 : coach Formateur -> +20 % (titulaire indiscutable) / +5 % (autres) sur le GAIN ; le plafond de potentiel reste la limite (clamp ci-dessous)
		applied = potential._round_prob(gain * max(0.0, min(1.0, factor)) * formateur.gain_multiplier(self))
		self.valeur += applied
		potential.clamp(self)
		if self.valeur < 1:
			self.valeur = 1
		if self.valeur >= self.pval:
			self.pval = self.valeur
			# v12.3.0 : le club de prime est le club propriétaire, pas le club d'accueil d'un prêt
			self.pclub = getattr(self, "loan_parent", None) or self.club
			self.page = self.age
		return applied

	def aging(self):
		self.age += 1
		if self.post.abrv == "G":
			if self.age < 35:
				# v12.2.0 : croissance pilotée par le plafond (cf. potential.growth)
				# v12.3.0 : repli linéaire lui aussi réduit par le temps de jeu (cf. potential.scale_gain)
				self.valeur += potential.growth(self) if potential.GROWTH_USES_POTENTIAL else potential.scale_gain(self, randint(1, 5))
			elif self.age < 40:
				self.valeur += randint(-5, -1)
			elif self.age < 42:
				self.valeur += randint(-20, -15)
		else:
			if self.age < 30:
				# v12.2.0 : croissance pilotée par le plafond (cf. potential.growth)
				# v12.3.0 : repli linéaire lui aussi réduit par le temps de jeu (cf. potential.scale_gain)
				self.valeur += potential.growth(self) if potential.GROWTH_USES_POTENTIAL else potential.scale_gain(self, randint(1, 5))
			elif self.age < 35:
				self.valeur += randint(-10, -1)
			elif self.age < 42:
				self.valeur += randint(-25, -15)
		# v13.3.2 : un joueur LIBRE décline toujours (sans match, il perd son niveau) : les jeunes, qui n'avaient aucun déclin lié à l'âge,
		# perdent 1 à 5 ; les plus âgés subissent déjà le déclin normal ci-dessus (pas de double peine).
		if self.club == "Libre" and self.age < (35 if self.post.abrv == "G" else 30):  # v13.3.2
			self.valeur += randint(-5, -1)  # v13.3.2
		# v12.2.0 : la valeur ne dépasse jamais le plafond
		potential.clamp(self)
		if self.valeur < 1:
			self.valeur = 1
		if self.valeur >= self.pval:
			self.pval = self.valeur
			# v12.3.0 : le club de prime est le club propriétaire, pas le club d'accueil d'un prêt
			self.pclub = getattr(self, "loan_parent", None) or self.club
			self.page = self.age

	# v13.7.2 : TIRAGE DE TOUTES LES BLESSURES DE LA SAISON d'un joueur (même tirage pour roll_pre_injury et blessure sans tirage préalable) :
	# {"type", "gravite", "extra": [{"type", "gravite"}, ...]} -- la 1re blessure dans "type"/"gravite", les suivantes dans "extra" ; {"type": None, "gravite": 0} s'il n'y en a pas.
	# Les blessures sont classées de la plus courte à la plus longue : la dernière (la plus sérieuse) est celle que retient le plan de blessures du moteur.
	# Exposition : un joueur déjà indisponible au début de saison (reliquat) a moins de temps pour se blesser (part de saison restante).
	def _draw_season_injuries(self, inj_total=0):
		age = getattr(self, "age", 25)
		factor = max(0.05, 1 + inj_total / 100) * INJURY_RATE_FACTOR
		carry = int(getattr(self, "injury_matches_out", 0) or 0)
		exposure = max(0.0, 1.0 - carry / PRE_SEASON_MATCHES)
		draws = []
		for _ in range(_poisson(_rate_for_age(_ORDINARY_RATE_BY_AGE, age) * factor * exposure)):
			t = _draw_injury_type()
			draws.append({"type": t, "gravite": randint(*t["duree"])})
		for _ in range(_poisson(_rate_for_age(_KNOCK_RATE_BY_AGE, age) * KNOCK_RATE_FACTOR * factor * exposure)):
			t = _draw_knock_type()
			draws.append({"type": t, "gravite": randint(*t["duree"])})
		# jet DÉDIÉ de blessure longue (inchangé, cf. long_injuries.roll) : un seul par saison
		if long_injuries.roll(self, inj_total):
			t = long_injuries.draw_type()
			draws.append({"type": t, "gravite": randint(*t["duree"])})
		if not draws:
			return {"type": None, "gravite": 0}
		draws.sort(key=lambda d: d["gravite"])
		draws = draws[:MAX_INJURIES_PER_SEASON]
		first = dict(draws[0])
		first["extra"] = [dict(d) for d in draws[1:]]
		return first

	# v13.5.8 : + load_pct = majoration du risque de blessure due à la charge calendaire du club (cf. calendar_load.injury_pct)
	def roll_pre_injury(self, load_pct=0):
		# v13.5.17 : tirage fait en début de saison, SANS rien appliquer : renvoie {"type", "gravite"} (type None = pas de blessure cette saison).
		# v13.7.2 : + "extra" = les blessures suivantes de la saison (cf. _draw_season_injuries) ; appliquées ensuite par blessure(pre=...).
		_fx = club_style_fx(self.club)
		_inj = _fx["injury_mod"] if _fx else 0
		_inj_total = _inj + self.injury_fragility + load_pct
		return self._draw_season_injuries(_inj_total)

	def blessure(self, season_injuries=None, load_pct=0, pre=None):
		# v13.5.17 : `pre` = tirage fait AVANT la saison (cf. roll_pre_injury, appelé par register_live_squads) : {"type": blessure ou None,
		# "gravite": matchs manqués}. Le moteur de score a besoin de savoir QUI est blessé et QUAND avant de jouer les matchs ; le tirage est donc
		# fait en début de saison puis simplement appliqué ici (même type, même durée).
		# 9.2 : style du coach du club (Gestionnaire d'hommes : injury_mod, en %).
		_fx = club_style_fx(self.club)
		_inj = _fx["injury_mod"] if _fx else 0
		# 9.14 : la fragilité accumulée (séquelles de blessures passées, cf.
		# INJURY_TYPES) s'ajoute au style du coach pour ce tirage : un joueur
		# déjà passé par une blessure sérieuse a plus de risques de se
		# reblesser, sans jamais revenir en arrière.
		_inj_total = _inj + self.injury_fragility + load_pct   # v13.5.8 : + charge calendaire
		# v13.7.2 : sans tirage préalable (joueur d'un club non suivi), mêmes blessures de la saison que roll_pre_injury (cf. _draw_season_injuries) ; le jet ordinaire,
		# le jet de blessure longue et le jet de gêne bénigne de la 13.5.15 sont devenus des nombres de blessures (Poisson), plus un seul tirage par saison.
		if pre is None:
			pre = self._draw_season_injuries(_inj_total)
		injury_type = pre.get("type")
		if injury_type is not None:
			# 9.15 : durée tirée directement en MATCHS manqués (et non plus en
			# mois) — cf. player_saison, qui convertit ce compteur en fraction
			# de saison à partir du nombre RÉEL de matchs du club, au lieu
			# d'une fraction fixe (1/12 par mois valable pour n'importe quel
			# club, gros ou petit calendrier).
			gravite_blessure = pre["gravite"] if (pre is not None and pre.get("gravite")) else randint(*injury_type["duree"])   # v13.5.17
			# Impact temporaire (valeur perdue pendant l'indisponibilité,
			# proportionnel à la durée ET à la gravité du type : une
			# blessure grave coûte plus cher par match manqué qu'une simple
			# gêne musculaire, à durée égale).
			perte_temporaire = round(gravite_blessure * injury_type["cout_match"])
			# Séquelle durable (9.14) : au-delà de l'indisponibilité elle-même,
			# les blessures moyennes et plus pèsent une fois pour toutes sur la
			# valeur du joueur (bilan physique qui ne s'efface pas), et
			# augmentent sa fragilité pour le reste de sa carrière (cf.
			# injury_fragility ci-dessus).
			sequelle = 0
			if injury_type["sequelle"] is not None:
				sequelle = randint(*injury_type["sequelle"])
			self.injury_fragility = min(60, self.injury_fragility + injury_type["fragilite"])
			# v12.10.0 : blessure de longue durée (>= long_injuries.LONG_MATCHES matchs) : état de convalescence + éventuelle séquelle
			# sur le plafond d'un jeune ; {} pour une blessure ordinaire
			_long_extra = long_injuries.register(self, injury_type, gravite_blessure)
			print(f"{self.name} s'est blessé ({injury_type['nom']}, {injury_type['zone']}) dans un match il sera indisponible pour {gravite_blessure} match(s)")
			# v12.10.0
			if _long_extra:
				print("  ↳ blessure de LONGUE DURÉE : progression freinée" + (f" et potentiel amputé de {_long_extra['plafond_perdu']}" if _long_extra.get("plafond_perdu") else ""))
			print("↓↓↓")
			# v13.7.2 : coût en valeur réduit pour les blessures légères / moyennes (cf. MINOR_INJURY_VALUE_FACTOR)
			_vf = MINOR_INJURY_VALUE_FACTOR if injury_type.get("tier") in ("légère", "moyenne") else 1.0
			self.valeur = self.valeur - round(perte_temporaire * _vf) - round(sequelle * _vf)
			# Rend l'indisponibilité réellement pesante pour le club (cf.
			# exclusion dans moyenne_lvl_players) et pour la saison individuelle
			# du joueur (cf. availability dans stats()), pas juste cosmétique.
			# injury_matches_out (9.15) pilote désormais le calcul réel de
			# disponibilité ; injured_months (approximation en mois, ~4.3
			# matchs/mois) reste alimenté en parallèle pour ne rien casser
			# côté captaincy.py / players.py, qui ne lisent que ce seuil-là.
			self.injury_matches_out += gravite_blessure
			# v13.7.2 : une gêne de 1 à 2 matchs ne compte plus pour un mois entier (plusieurs blessures bénignes par saison s'additionneraient sinon jusqu'aux
			# seuils de 6 mois de captaincy.py / loans.py) ; à partir de 3 matchs : au moins 1 mois, comme avant
			self.injured_months += (max(1, round(gravite_blessure / _MATCHES_PER_MONTH)) if gravite_blessure >= 3 else 0)
			_entry_extra = {
				"type": injury_type["nom"],
				"zone": injury_type["zone"],
				"gravite": injury_type["tier"],
				"chronique": sequelle > 0,
				# v12.10.0 : longue durée / points de plafond perdus (clés absentes = blessure ordinaire)
				**_long_extra,
			}
			if season_injuries is not None:
				season_injuries.append({
					"name": self.name,
					"club": self.club,
					"post": self.post.nom,
					"duree_matchs": gravite_blessure,
					**_entry_extra,
				})
			self.injury_history.append({
				"saison": _season_label_of(self),
				"club": self.club,
				"age": self.age,
				"duree_matchs": gravite_blessure,
				**_entry_extra,
			})
		# v13.7.2 : blessures SUIVANTES de la saison (cf. _draw_season_injuries) : chacune est appliquée comme une blessure à part entière (historique, valeur,
		# fragilité, indisponibilité) ; les entrées passées en `pre` n'ont pas de "extra", donc pas de récursion infinie.
		for _extra in (pre.get("extra") or ()):
			self.blessure(season_injuries, load_pct=load_pct, pre={"type": _extra["type"], "gravite": _extra["gravite"]})
		if self.valeur < 1:
			self.valeur = 1
		if self.valeur >= self.pval:
			self.pval = self.valeur
			# v12.3.0 : le club de prime est le club propriétaire, pas le club d'accueil d'un prêt
			self.pclub = getattr(self, "loan_parent", None) or self.club
			self.page = self.age

	def ban(self, plist, season_bans=None, record=True):
		"""9.15 "Suspensions en matchs" : même logique que blessure() — durée
		tirée en MATCHS dans un catalogue de motifs pondéré (légers fréquents,
		graves rares), disponibilité amputée au fil des saisons suivantes
		plutôt qu'un retrait pur et simple du club sur une ou plusieurs saisons
		entières (cf. player_saison, qui combine injury_matches_out et
		suspension_matches_out). Le joueur reste donc bien rattaché à son vrai
		club pendant sa suspension (visible sur sa fiche, transférable...),
		exactement comme un joueur blessé."""
		_susp = club_style_fx(self.club)
		_susp_mod = _susp["injury_mod"] if _susp else 0
		# Casier disciplinaire (cf. suspension_fragility ci-dessus) : un joueur
		# déjà sanctionné a plus de risques de récidiver, sans jamais repartir
		# à zéro — même principe que injury_fragility pour les blessures.
		_susp_total_mod = _susp_mod + self.suspension_fragility
		a = randint(1, _injury_range(220, _susp_total_mod))
		if a == 1:
			susp_type = _draw_suspension_type()
			club_avant = self.club
			gravite_suspension = randint(*susp_type["duree"])
			perte_temporaire = round(gravite_suspension * susp_type["cout_match"])
			sequelle = 0
			if susp_type["sequelle"] is not None:
				sequelle = randint(*susp_type["sequelle"])
			self.suspension_fragility = min(60, self.suspension_fragility + susp_type["fragilite"])
			if susp_type["cible_tiers"]:
				cible = plist[randint(0, len(plist) - 1)].name if plist else "un adversaire"
				print(f"{self.name}({self.club}) est suspendu {gravite_suspension} match(s) pour {susp_type['nom']} envers {cible}")
			else:
				print(f"{self.name}({self.club}) est suspendu {gravite_suspension} match(s) pour {susp_type['nom']}")
			print("↓↓↓")
			self.valeur = self.valeur - perte_temporaire - sequelle
			if self.valeur < 1:
				self.valeur = 1
			# Le joueur reste au club (pas de pseudo-club "Suspendu") : sa
			# disponibilité est amputée au prorata, comme pour une blessure.
			self.suspension_matches_out += gravite_suspension
			_entry_extra = {
				"motif": susp_type["nom"],
				"gravite": susp_type["tier"],
				"chronique": sequelle > 0,
			}
			if season_bans is not None:
				season_bans.append({
					"name": self.name,
					"club": club_avant,
					"post": self.post.nom,
					"duree_matchs": gravite_suspension,
					**_entry_extra,
				})
			self.suspension_history.append({
				"saison": _season_label_of(self),
				"club": club_avant,
				"age": self.age,
				"duree_matchs": gravite_suspension,
				**_entry_extra,
			})
		if record:
			self.record_value()

	def record_value(self):
		"""Met à jour le record de valeur marchande du joueur (pval/pclub/page).
		Isolé de ban() (8.17) : les bannissements sont désormais tirés AVANT les
		compétitions (cf. players.py::pre_season_bans), alors que ce suivi du
		record doit rester fait APRÈS le mercato, comme avant."""
		if self.valeur < 1:
			self.valeur = 1
		if self.valeur >= self.pval:
			self.pval = self.valeur
			# v12.3.0 : le club de prime est le club propriétaire, pas le club d'accueil d'un prêt
			self.pclub = getattr(self, "loan_parent", None) or self.club
			self.page = self.age

	def _libre_post_ok_for_club(self, club_name):
		"""Duplicat volontaire de players.py::_post_ok_for_club (même logique,
		même raison que la table de desires.py : ce module ne peut pas importer
		players.py -- players.py importe déjà match.py -- donc la petite
		fonction est recopiée ici EN MIROIR. À retoucher dans les 2 fichiers si
		la logique change."""
		# 10.7.0 : ecarte aussi les destinations interdites par un garde de
		# transfert (equipe A <-> equipe B, cf. reserve_teams.py), pour que le
		# tirage se rabatte sur un autre club plutot que d'echouer en silence.
		if transfer_blocked(self.club, club_name, self):
			return False
		slots = club_tactic_slots(club_name)
		if not slots:
			return True
		return slots.get(self.post.abrv, 0) > 0

	def reinsertion(self, result, club_list, best_free_transfert=None):
		# 10.3.3 "Envie des joueurs libres" : si le joueur était frustré de son
		# temps de jeu avant de devenir libre (_frustration_temps_jeu, cf.
		# desires.py), on ne le resigne plus par le tirage classique (par
		# valeur uniquement, quitte à revenir dans un club qui ne lui donnera
		# pas plus de temps de jeu) mais dans la même fourchette basse que
		# viserait son envie "temps_jeu" classique, filtrée aux clubs dont la
		# tactique joue vraiment son poste. Si aucun club compatible dans
		# cette fourchette cette saison, le joueur reste libre (retentera
		# l'an prochain, la frustration ne bougeant pas tant qu'il est libre).
		_range = desires.libre_temps_jeu_range(self, club_list)
		if _range is not None:
			_low, _high = _range
			_candidats = [i for i in range(_low, _high + 1)
			              if self._libre_post_ok_for_club(club_list[i].nom)]
			if _candidats:
				club_avant = self.club
				transfert(self, choice(_candidats), 1, club_list)
				if best_free_transfert is not None and self.club != club_avant:
					best_free_transfert.append((self.valeur, self.name, self.club, club_avant, "temps_jeu"))
			else:
				print(f"{self.name} reste libre : aucun club de sa fourchette ({_low}-{_high}) ne joue son poste")
				print("↓↓↓")
			return best_free_transfert
		return _scaled_transfert(self, 1, club_list,
		                  "Signature Historique !", "Signature Record !", "Grosse Signature !",
		                  best_free_transfert)

	def libre(self, result, club_list, best_free_transfert=None):
		# 10.9.0 \"Durée de contrat\" : un joueur ne part plus libre EN COURS de
		# contrat. Le départ libre n'est tiré qu'à l'ÉCHÉANCE (contrat_restant
		# <= 0, cf. contracts.py), avec une probabilité qui dépend de la valeur
		# (l'ancienne échelle de 10.3.9 : un crack est vendu avant, ou prolongé,
		# plutôt que de partir gratuitement -- mais jamais 0, cas Bosman) et de
		# l'âge (un club garde ses jeunes). S'il n'est pas tiré, l'appelant
		# (players.py) renouvelle le contrat.
		if contracts.remaining(self) > 0:
			return best_free_transfert
		if random() >= contracts.leave_free_probability(self):
			return best_free_transfert
		if random() < contracts.UNSIGNED_SHARE:
			new_club = "Libre"
			if new_club != self.club:
				print(f"{self.name} quite {self.club} libre mais ne trouve pas de club")
				print("↓↓↓")
				if best_free_transfert is not None:
					best_free_transfert.append((self.valeur, self.name, new_club, self.club, None))
				self.transfer_history.append({
					"saison": _season_label_of(self), "de": self.club, "vers": new_club,
					"montant": 0, "type": "Départ libre (sans club)", "age": self.age, "motif": "fin_contrat",
				})
				self.pc.append(new_club)
				self.club = new_club
				contracts.clear(self)
		else:
			club_avant = self.club
			best_free_transfert = _scaled_transfert(self, 2, club_list, best_free_transfert=best_free_transfert)
			if self.club != club_avant and self.transfer_history:
				self.transfer_history[-1]["motif"] = "fin_contrat"
		return best_free_transfert

	def transfert(self, result, club_list, best_transfert, chance=None):
		# 10.9.0 : `chance` (0-1) remplace le tirage 1/15 historique ; players.py
		# passe contracts.sale_chance() : dernière année de contrat -> vente bien
		# plus probable. None = comportement d'avant (1/15).
		if (chance is None and randint(1, 15) == 1) or (chance is not None and random() < chance):
			_scaled_transfert(self, 3, club_list)
			if self.valeur > 25 and self.pc[len(self.pc)-1] != self.pc[len(self.pc)-2]:
				# 5e élément du tuple = motif du départ (None = tirage aléatoire
				# classique) ; cf. players.py pour les motifs "temps_jeu" et
				# "reputation" (10.3.0 "Envies des joueurs"), affichés sur la
				# fiche résumé de saison (report_generator._season_summary_html).
				best_transfert.append((self.valeur, self.name, self.pc[len(self.pc)-1], self.pc[len(self.pc)-2], None))
		return best_transfert

# ---------------------------------------------------------------------------
# STYLES DE COACHING (9.2) : table `coach_styles` + colonne `coach.style`.
# Pour ajouter un style : une ligne dans coach_styles, aucun code à changer
# (cf. add_coach_styles.py pour le détail des colonnes).
#
# COACH_STYLE_EFFECTS : quand True, les colonnes atq_mod / def_mod (en %) du
# style du coach en poste modifient l'attaque / la défense du club à chaque
# maj_lvl(). Désactivé par défaut tant que les effets ne sont pas arrêtés.
# ---------------------------------------------------------------------------
COACH_STYLE_EFFECTS = False

# Colonnes numériques de coach_styles lues comme "effets" (0 si absentes de la
# base : une base migrée par une ancienne version de add_coach_styles.py reste
# lisible, il suffit de relancer le script pour ajouter les nouvelles colonnes).
#   atq_mod / def_mod : % sur l'attaque / la défense du club (maj_lvl)
#   cup_mod           : % sur atq et déf dans les matchs à élimination directe
#   big_match_mod     : % sur atq et déf quand l'adversaire est plus fort
#   injury_mod        : % sur la probabilité de blessure des joueurs du club
#                       (-25 = 25 % de blessures en moins)
#   captain_mod       : points de % ajoutés à l'effet du capitaine (+1 = le
#                       malus d'un capitaine tout juste nommé s'annule et le
#                       plafond du bonus passe de 2 % à 3 %)
#   pen_mod           : points de % ajoutés à la réussite aux tirs au but (75 %)
_STYLE_EFFECT_COLUMNS = ("atq_mod", "def_mod", "cup_mod", "big_match_mod",
						 "injury_mod", "captain_mod", "pen_mod")

def styles_search():
	"""Lit la table coach_styles -> {nom: {description, weight, <effets>}}.
	Renvoie {} si la table n'existe pas (base pas encore migrée par
	add_coach_styles.py) : les coachs n'ont alors simplement pas de style."""
	styles = {}
	try:
		connexion = sqlite3.connect('profootball.db')
		cursor = connexion.cursor()
		cursor.execute("SELECT * FROM coach_styles ORDER BY id")
		columns = [c[0] for c in cursor.description]
		for row in cursor.fetchall():
			r = dict(zip(columns, row))
			entry = {"description": r.get("description") or "", "weight": max(0, r.get("weight") or 0)}
			for col in _STYLE_EFFECT_COLUMNS:
				entry[col] = r.get(col) or 0
			styles[r["name"]] = entry
		connexion.close()
	except sqlite3.Error:
		return {}
	return styles

# Effets du style du coach en poste, PAR NOM DE CLUB. Rempli par
# Club.maj_lvl() à chaque intersaison. Indexé par nom (et non porté par l'objet
# Club) parce que le moteur recrée des Club "jetables" un peu partout
# (barrages, clones de tours de coupe, promotions/relégations...) : seul le nom
# est conservé d'un clone à l'autre.
_CLUB_STYLE_FX = {}

def coach_style_fx(coach):
	"""Effets du style d'un coach (dict) ou None (effets désactivés / sans style)."""
	if not COACH_STYLE_EFFECTS:
		return None
	return _COACH_STYLES.get(getattr(coach, "style", None))

def set_club_style_fx(club_name, fx):
	"""Enregistre (ou retire, si fx est None) les effets de style d'une équipe
	par son nom : clubs (via maj_lvl) comme sélections (via nations._nation_club)."""
	if fx:
		_CLUB_STYLE_FX[club_name] = fx
	else:
		_CLUB_STYLE_FX.pop(club_name, None)

def club_style_fx(club_name):
	"""Effets du style du coach en poste dans ce club, ou None."""
	if not COACH_STYLE_EFFECTS:
		return None
	return _CLUB_STYLE_FX.get(club_name)

def _style_factor(team, opp, knockout=False):
	"""Multiplicateur (1 = aucun effet) appliqué à l'attaque / la défense de
	`team` dans un match contre `opp`, d'après le style de son coach :
	cup_mod si match à élimination directe, big_match_mod si l'adversaire est
	plus fort (attaque + défense supérieures)."""
	fx = club_style_fx(team.nom)
	if fx is None:
		return 1
	pct = 0
	if knockout:
		pct += fx["cup_mod"]
	if fx["big_match_mod"] and (opp.atq + opp.defense) > (team.atq + team.defense):
		pct += fx["big_match_mod"]
	return 1 + pct / 100

def _injury_range(base, injury_mod):
	"""Étendue du tirage de blessure (1 chance sur `base`) ajustée par
	injury_mod (en %, négatif = moins de blessures)."""
	return max(1, round(base / max(0.05, 1 + injury_mod / 100)))

# Équivalence approximative matchs/mois (championnat + coupes + sélection),
# utilisée UNIQUEMENT pour continuer à alimenter injured_months (cf.
# captaincy.py / players.py, qui ne lisent qu'un seuil en mois) à partir d'une
# durée désormais tirée en matchs. Le calcul de disponibilité réel, lui, ne
# passe plus par cette conversion (cf. player_saison, 9.15).
_MATCHES_PER_MONTH = 4.3

# ---------------------------------------------------------------------------
# 9.14/9.15 "Blessures & suspensions détaillées" : catalogues de types,
# répartis par zone du corps (blessures) ou par motif (suspensions), avec pour
# chaque entrée une durée d'indisponibilité tirée directement en MATCHS
# MANQUÉS (et non plus en mois/années) — cf. player_saison, qui convertit ce
# nombre de matchs en fraction de saison à partir du calendrier RÉEL du club
# (gros ou petit, selon les compétitions jouées), au lieu d'une fraction fixe.
# Chaque entrée porte aussi un coût en valeur marchande par match manqué, une
# éventuelle séquelle durable (perte de valeur ponctuelle et définitive) et un
# gain de fragilité (cf. Player.injury_fragility / suspension_fragility) qui
# augmente le risque de récidive pour le reste de la carrière, sans jamais
# redescendre. "poids" fixe la fréquence relative de l'entrée au sein d'une
# blessure/suspension déjà tirée : les cas légers sont largement plus
# fréquents que les graves, eux-mêmes plus fréquents que les très graves.
#   tier       : libellé de gravité affiché dans les rapports
#   duree      : (min, max) matchs manqués
#   cout_match : perte de valeur par match manqué
#   sequelle   : (min, max) perte de valeur ponctuelle et définitive, ou None
#   fragilite  : points de % ajoutés durablement à la fragilité du joueur
#   poids      : poids relatif du tirage (plus haut = plus fréquent)
INJURY_TYPES = (
	# --- Cheville ---
	{"nom": "Entorse bénigne de la cheville", "zone": "Cheville", "tier": "légère",
	 "duree": (2, 4), "cout_match": 1.0, "sequelle": None, "fragilite": 0, "poids": 34},
	{"nom": "Entorse grave de la cheville", "zone": "Cheville", "tier": "moyenne",
	 "duree": (6, 10), "cout_match": 1.3, "sequelle": (0, 4), "fragilite": 2, "poids": 12},
	{"nom": "Fracture de la cheville", "zone": "Cheville", "tier": "grave",
	 "duree": (15, 24), "cout_match": 1.6, "sequelle": (5, 12), "fragilite": 5, "poids": 4},
	# --- Genou ---
	{"nom": "Entorse légère du genou", "zone": "Genou", "tier": "légère",
	 "duree": (3, 5), "cout_match": 1.0, "sequelle": None, "fragilite": 0, "poids": 18},
	{"nom": "Lésion méniscale", "zone": "Genou", "tier": "moyenne",
	 "duree": (8, 15), "cout_match": 1.3, "sequelle": (2, 8), "fragilite": 3, "poids": 10},
	{"nom": "Rupture des ligaments croisés", "zone": "Genou", "tier": "très grave",
	 "duree": (35, 45), "cout_match": 2.2, "sequelle": (15, 30), "fragilite": 10, "poids": 2},
	# --- Cuisse / ischio-jambiers ---
	{"nom": "Élongation musculaire (cuisse)", "zone": "Cuisse / Ischio-jambiers", "tier": "légère",
	 "duree": (2, 4), "cout_match": 1.0, "sequelle": None, "fragilite": 0, "poids": 30},
	{"nom": "Déchirure des ischio-jambiers", "zone": "Cuisse / Ischio-jambiers", "tier": "moyenne",
	 "duree": (6, 12), "cout_match": 1.3, "sequelle": (0, 5), "fragilite": 4, "poids": 14},
	{"nom": "Rupture musculaire de la cuisse", "zone": "Cuisse / Ischio-jambiers", "tier": "grave",
	 "duree": (12, 18), "cout_match": 1.6, "sequelle": (4, 10), "fragilite": 5, "poids": 5},
	# --- Épaule / bras ---
	{"nom": "Luxation de l'épaule", "zone": "Épaule / Bras", "tier": "moyenne",
	 "duree": (8, 14), "cout_match": 1.3, "sequelle": (0, 4), "fragilite": 2, "poids": 8},
	{"nom": "Fracture du bras / de la clavicule", "zone": "Épaule / Bras", "tier": "grave",
	 "duree": (12, 18), "cout_match": 1.6, "sequelle": (3, 9), "fragilite": 3, "poids": 4},
	# --- Dos / tronc ---
	{"nom": "Lombalgie / dos bloqué", "zone": "Dos / Tronc", "tier": "légère",
	 "duree": (3, 6), "cout_match": 1.0, "sequelle": None, "fragilite": 1, "poids": 12},
	{"nom": "Fracture de côtes", "zone": "Dos / Tronc", "tier": "moyenne",
	 "duree": (6, 10), "cout_match": 1.3, "sequelle": (0, 3), "fragilite": 1, "poids": 5},
	# --- Tête ---
	{"nom": "Commotion cérébrale", "zone": "Tête", "tier": "moyenne",
	 "duree": (3, 9), "cout_match": 1.5, "sequelle": (0, 6), "fragilite": 3, "poids": 6},
)

# v13.5.15 : ---- blessures BÉNIGNES en match (nouveau) ----
# Probabilité, par joueur et par saison, de se faire une blessure bénigne en match (en plus du jet ordinaire et du jet de longue durée de
# Player.blessure). Les plus âgés y sont plus exposés. Réglage : multiplier / diviser ces trois valeurs pour croiser plus / moins de sorties
# sur blessure dans les fiches de match (KNOCK_RATE_FACTOR agit sur les trois d'un coup ; 0 désactive les blessures bénignes).
KNOCK_RATE_FACTOR = 1.0
_KNOCK_CHANCE_BY_AGE = ((25, 0.22), (30, 0.28), (999, 0.34))   # (âge maximum exclu, probabilité par saison)
# Mêmes clés que INJURY_TYPES. Coût en valeur quasi nul (cout_match 0.25 : 1 à 3 matchs = 0 à 1 point), aucune séquelle ni fragilité : ces
# blessures ne changent pas l'équilibre du jeu, elles rendent seulement visibles des sorties sur blessure en cours de match.
KNOCK_TYPES = (
	{"nom": "Choc à la cheville", "zone": "Cheville", "tier": "légère",
	 "duree": (1, 3), "cout_match": 0.25, "sequelle": None, "fragilite": 0, "poids": 22},
	{"nom": "Contusion au genou", "zone": "Genou", "tier": "légère",
	 "duree": (1, 3), "cout_match": 0.25, "sequelle": None, "fragilite": 0, "poids": 16},
	{"nom": "Crampe / gêne musculaire", "zone": "Cuisse / Ischio-jambiers", "tier": "légère",
	 "duree": (1, 3), "cout_match": 0.25, "sequelle": None, "fragilite": 0, "poids": 26},
	{"nom": "Gêne à l'aine", "zone": "Aine / Hanche", "tier": "légère",
	 "duree": (1, 3), "cout_match": 0.25, "sequelle": None, "fragilite": 0, "poids": 12},
	{"nom": "Contusion à l'épaule", "zone": "Épaule / Bras", "tier": "légère",
	 "duree": (1, 2), "cout_match": 0.25, "sequelle": None, "fragilite": 0, "poids": 8},
	{"nom": "Douleur au dos", "zone": "Dos / Tronc", "tier": "légère",
	 "duree": (1, 3), "cout_match": 0.25, "sequelle": None, "fragilite": 0, "poids": 10},
	{"nom": "Coup à la tête (protocole commotion)", "zone": "Tête", "tier": "légère",
	 "duree": (1, 2), "cout_match": 0.25, "sequelle": None, "fragilite": 0, "poids": 6},
)


def _knock_chance(player, inj_total=0):
	"""v13.5.15 : probabilité de blessure bénigne de la saison (âge, style du coach / fragilité / charge calendaire via `inj_total`, en %)."""
	age = getattr(player, "age", 25)
	base = next(p for lim, p in _KNOCK_CHANCE_BY_AGE if age < lim)
	return min(0.95, base * KNOCK_RATE_FACTOR * max(0.05, 1 + inj_total / 100))


# v13.7.2 : NOMBRE DE BLESSURES PAR SAISON VARIABLE. Avant : un seul tirage par joueur et par saison (blessure ordinaire ~1 à 2,5 %, longue ~0,7 %, bénigne
# 22 à 34 %), soit ~0,28 blessure par joueur et par saison dans le top 5 contre environ 1 (voire plus) dans la réalité. Désormais le NOMBRE de blessures de
# chaque catégorie suit une loi de Poisson (un joueur peut donc se blesser 0, 1, 2... fois dans la saison) : moyenne par saison selon l'âge, avant
# modulation par le style du coach / la fragilité / la charge calendaire (inj_total, en %). Moyenne totale visée ~ 1,0 par joueur et par saison.
#   - bénignes (1 à 3 matchs, cf. KNOCK_TYPES)   : les plus fréquentes (~70 % des blessures réelles sont de moins d'une semaine) ;
#   - ordinaires (2 à 45 matchs, cf. INJURY_TYPES) : moins fréquentes, mais seules à laisser séquelle / fragilité ;
#   - longues (>= 26 matchs, cf. long_injuries)    : inchangées (un seul jet par saison).
INJURY_RATE_FACTOR = 1.0          # v13.7.2 : multiplicateur global (0 = plus aucune blessure ordinaire ni bénigne ; la longue durée garde son jet)
_KNOCK_RATE_BY_AGE = ((25, 0.60), (30, 0.72), (999, 0.85))        # v13.7.2 : (âge maximum exclu, nombre moyen de blessures bénignes par saison)
_ORDINARY_RATE_BY_AGE = ((25, 0.20), (30, 0.28), (999, 0.36))     # v13.7.2 : idem, blessures ordinaires
MAX_INJURIES_PER_SEASON = 6       # v13.7.2 : plafond du nombre de blessures d'un joueur sur une saison
# v13.7.2 : les blessures légères / moyennes étant devenues beaucoup plus fréquentes, leur coût en valeur marchande (perte temporaire ET séquelle) est réduit pour ne
# pas faire s'effondrer la valeur des joueurs (économie du jeu) ; les blessures graves / très graves / longues gardent leur coût plein. 1.0 = coût d'avant.
MINOR_INJURY_VALUE_FACTOR = 0.25


# v13.7.2 : tirage de Poisson (méthode de Knuth ; moyennes < 3 : quelques itérations seulement)
def _poisson(lam):
	if lam <= 0:
		return 0
	limit, k, p = math.exp(-lam), 0, 1.0
	while True:
		p *= random()
		if p <= limit:
			return k
		k += 1
		if k >= 50:
			return k


# v13.7.2 : nombre moyen de blessures d'une catégorie pour un âge donné
def _rate_for_age(table, age):
	return next(r for lim, r in table if age < lim)


def _draw_knock_type():
	"""v13.5.15 : tire une blessure bénigne dans KNOCK_TYPES, pondérée par 'poids'."""
	return choices(KNOCK_TYPES, weights=[t["poids"] for t in KNOCK_TYPES], k=1)[0]


def _draw_injury_type():
	"""Tire un type de blessure dans INJURY_TYPES, pondéré par 'poids' : les
	blessures légères sortent bien plus souvent que les graves/très graves
	(cf. 9.14, demande utilisateur : diversité + fréquence réaliste)."""
	return choices(INJURY_TYPES, weights=[t["poids"] for t in INJURY_TYPES], k=1)[0]

# 9.15 "Suspensions en matchs" : mêmes clés que INJURY_TYPES, plus
# "cible_tiers" (True si le motif implique un tiers nommé dans le message,
# ex. la victime d'une bagarre). Les 2 motifs les plus graves (dopage, matchs
# truqués) durent volontairement plusieurs dizaines de matchs — l'équivalent
# de 1 à 3 saisons pleines, purgées progressivement comme n'importe quelle
# longue blessure — au lieu d'un retrait pur et simple du club.
SUSPENSION_TYPES = (
	{"nom": "carton rouge / geste dangereux en match", "tier": "légère",
	 "duree": (1, 3), "cout_match": 1.0, "sequelle": None, "fragilite": 1,
	 "poids": 40, "cible_tiers": False},
	{"nom": "comportement déplacé en public", "tier": "légère",
	 "duree": (2, 5), "cout_match": 1.0, "sequelle": None, "fragilite": 1,
	 "poids": 22, "cible_tiers": False},
	{"nom": "bagarre / agression hors terrain", "tier": "moyenne",
	 "duree": (5, 12), "cout_match": 1.6, "sequelle": (0, 5), "fragilite": 4,
	 "poids": 10, "cible_tiers": True},
	{"nom": "dopage", "tier": "grave",
	 "duree": (35, 80), "cout_match": 2.5, "sequelle": (10, 25), "fragilite": 12,
	 "poids": 3, "cible_tiers": False},
	{"nom": "matchs truqués / paris sportifs", "tier": "très grave",
	 "duree": (70, 150), "cout_match": 3.5, "sequelle": (25, 50), "fragilite": 18,
	 "poids": 1, "cible_tiers": False},
)

def _draw_suspension_type():
	"""Tire un motif de suspension dans SUSPENSION_TYPES, pondéré par 'poids' :
	cartons et écarts de conduite sortent bien plus souvent que dopage/matchs
	truqués (cf. 9.15, demande utilisateur : diversité + fréquence réaliste)."""
	return choices(SUSPENSION_TYPES, weights=[t["poids"] for t in SUSPENSION_TYPES], k=1)[0]

def _resolve_style(name):
	"""Nom de style saisi à la main -> nom canonique de coach_styles (insensible
	à la casse et aux espaces autour), ou None s'il est vide / inconnu."""
	if not name or not str(name).strip():
		return None
	wanted = str(name).strip().casefold()
	for known in _COACH_STYLES:
		if known.casefold() == wanted:
			return known
	return None

def _style_select():
	"""Tire un style au hasard, pondéré par la colonne `weight`. None si la
	table est absente / vide (ou si tous les poids sont à 0)."""
	names = [n for n, s in _COACH_STYLES.items() if s["weight"] > 0]
	if not names:
		return None
	return choices(names, weights=[_COACH_STYLES[n]["weight"] for n in names])[0]

def _coach_note_select():
	"""Tire la note d'un nouveau coach (1-100), en rendant les notes > 80
	beaucoup plus rares (environ 1 fois sur 10 par rapport à un tirage
	uniforme classique, soit ~2% des coachs générés au lieu de ~20%)."""
	n = randint(1, 100)
	if n > 80 and random() >= 0.05:
		n = randint(1, 80)
	return n

class Coach:
	def __init__(self, club):
		self.nat = nation_select()
		self.name = name_select(self.nat)
		identifiers.ensure(self, "coach")   # v13.8.0
		self.club = club
		self.pc = [club]
		self.age = randint(35, 42)
		self.trophies = 0
		self.btrain = 0
		self.csors = 0
		self.note = _coach_note_select()
		# Style de coaching (cf. coach_styles) ; None si la table n'existe pas.
		self.style = _style_select()
		# 9.4 : tactique de coaching (cf. coach_tactics), tirée DANS LE POOL du
		# style ci-dessus ; None si la table n'existe pas.
		self.tactic = _tactic_select(self.style)
		# Trophées remportés en tant que coach en poste au moment du titre
		# (contrairement au palmarès du club, qui reste acquis même après
		# le départ du coach) :
		self.champ = 0     # championnat national (n'importe quel pays)
		self.cupn = 0      # coupe nationale (n'importe quel pays)
		self.usc = 0       # supercoupe nationale (n'importe quel pays)
		self.ucl = 0       # Ligue des Champions
		self.uel = 0       # Ligue Europa
		self.uecl = 0      # Ligue Conférence
		self.sup_cupn = 0  # Supercoupe d'Europe
		self.lcup = 0      # coupe de la ligue (n'importe quel pays)
		# Titres remportés à la tête d'une SÉLECTION nationale (6.0) :
		self.wc = 0              # Coupe du Monde
		self.euro = 0            # Euro
		self.copa_america = 0    # Copa América
		self.can = 0             # Coupe d'Afrique des Nations
		self.coupe_asie = 0      # Coupe d'Asie des Nations
		self.coupe_oceanie = 0   # Coupe d'Océanie
		self.nation_league = 0   # Ligue des Nations
		# "club" ou "selection" : un même coach peut passer de l'un à l'autre
		# au fil des saisons (même pool, cf. coaches.py).
		self.team_type = "club"
		# Palmarès détaillé : une entrée par titre (saison, compétition, équipe),
		# d'où sont dérivés les compteurs ci-dessus (cf. coaches.credit_trophy).
		self.trophy_history = []
		# Distinctions personnelles (Coach of the Year, Coach de la saison d'un
		# championnat) : [{saison, label, equipe, points}]
		self.award_history = []
		# Une ligne par saison dirigée (cf. coaches.record_season_history).
		self.season_history = []

	def __repr__(self):
		_role = "Sélectionneur" if getattr(self, "team_type", "club") == "selection" else "Coach"
		base_return = f"{self.name}, le {_role} {self.nat.gent}({self.pc}) de {self.age} ans - {self.btrain} Entraineur de l'année"
		return base_return

	def __str__(self):
		return self.__repr__()

	def get_trophies(self):
		# Inclut désormais la coupe de la ligue et les titres remportés à la
		# tête d'une sélection nationale. getattr(...) : un Coach rechargé
		# depuis un checkpoint antérieur à la 6.0 n'a pas ces attributs.
		self.trophies = (self.ucl + self.uel + self.uecl + self.champ + self.cupn
			+ self.usc + self.sup_cupn + getattr(self, "lcup", 0)
			+ sum(getattr(self, k, 0) for k in
				("wc", "euro", "copa_america", "can", "coupe_asie", "coupe_oceanie", "nation_league")))
		return self.trophies

	def transfert(self, club_list, rand, sacked=False):
		# 10.9.0 : sacked=True -> limogeage sur résultats (cf. coaches.coaches_to_sack),
		# message « viré » systématique au lieu du tirage viré / démission.
		a = 1 if sacked else randint(1, 2)
		new_club = "Libre"
		if rand < 50: 
			if a == 1 :
				print(f"{self.name} est viré par {self.club}, il est donc libre")
				print("↓↓↓")
			else:
				print(f"{self.name} quite son poste à {self.club}, il est donc libre")
				print("↓↓↓")
		if new_club != self.club:
			for k in range(len(club_list)):
				if self.club == club_list[k].nom:
					club_list[k].coach = None
			self.club = new_club

def nation_select():
	nation_list = nations
	a = randint(0, len(nation_list)-1)
	return nation_list[a]

# Part des noms d'origine étrangère qui gardent un prénom natif de la nation
# (ex. un joueur français d'origine maghrébine prénommé « Lucas »).
_ORIGIN_NATIVE_FIRSTNAME_CHANCE = 0.30

def origins_search():
	"""Lit la table nation_origins -> {nation: ([nations sources], [poids])}.
	Renvoie {} si la table n'existe pas (base pas encore mise à jour par
	update_names.py) : name_select retombe alors sur le comportement d'origine."""
	origins = {}
	try:
		connexion = sqlite3.connect('profootball.db')
		cursor = connexion.cursor()
		for nation, source, weight in cursor.execute("SELECT nation_name, origin_nation, weight FROM nation_origins"):
			entry = origins.setdefault(nation, ([], []))
			entry[0].append(source)
			entry[1].append(weight)
		connexion.close()
	except sqlite3.Error:
		return {}
	return origins

# ---------------------------------------------------------------------------
# UNICITÉ DES NOMS : un prénom+nom généré ne doit jamais être déjà porté par
# un joueur en activité, un joueur retraité ou un coach.
#
# `_TAKEN_NAMES` contient les noms complets déjà pris (clé normalisée, cf.
# _name_key). Il est :
#   - reconstruit depuis les listes réelles par rebuild_name_registry()
#     (au démarrage, puis au début de chaque saison : couvre donc aussi la
#     reprise sur checkpoint et le retour en arrière, sans avoir à le
#     sauvegarder dans les .pkl) ;
#   - complété par name_select() à chaque nouveau nom tiré.
# Les noms « gaspillés » (ex. celui tiré par Player.__init__ puis écrasé
# aussitôt par un autre) restent réservés jusqu'à la prochaine
# reconstruction, ce qui est sans conséquence.
#
# Volontairement NON concerné : un joueur retraité qui devient coach garde
# son propre nom (c'est la même personne, cf. players.py::player_saison).
# ---------------------------------------------------------------------------
_TAKEN_NAMES = set()
_NAME_MAX_TRIES = 80          # tirages aléatoires avant de balayer les combinaisons
_NAME_EXHAUSTED_WARNED = set()

def _name_key(full_name):
	"""Clé de comparaison d'un nom : insensible à la casse, aux accents, à la
	forme Unicode (NFC/NFD), aux espaces multiples et à la ponctuation de
	liaison (tiret, apostrophe). « José Martin », « Jose  MARTIN » et
	« Jose-Martin » donnent donc la même clé."""
	text = unicodedata.normalize("NFKD", str(full_name))
	text = "".join(ch for ch in text if not unicodedata.combining(ch))
	for sep in ("-", "\u2010", "\u2011", "'", "\u2019", "."):
		text = text.replace(sep, " ")
	return " ".join(text.split()).casefold()

def rebuild_name_registry(*groups):
	"""Reconstruit le registre des noms pris à partir de listes d'objets ayant
	un attribut `.name` (ex. player_list, retired, coach_list). Renvoie le
	nombre de noms distincts enregistrés."""
	_TAKEN_NAMES.clear()
	for group in groups:
		for obj in group or ():
			name = getattr(obj, "name", None)
			if isinstance(name, str) and name.strip():
				_TAKEN_NAMES.add(_name_key(name))
	return len(_TAKEN_NAMES)

def _draw_name(nat):
	"""Tirage brut d'un prénom+nom pour la nation (logique d'origine, sans
	vérification d'unicité)."""
	firstname_list = nat.firstnames
	name_list = nat.names
	origins = _NATION_ORIGINS.get(nat.nom)
	if origins:
		source = choices(origins[0], weights=origins[1])[0]
		if source != nat.nom and source in _NATION_NAMES:
			src_names, src_firstnames = _NATION_NAMES[source]
			name_list = src_names
			if random() >= _ORIGIN_NATIVE_FIRSTNAME_CHANCE:
				firstname_list = src_firstnames
	return f"{firstname_list[randint(0, len(firstname_list)-1)]} {name_list[randint(0, len(name_list)-1)]}"

def _first_free_name(nat):
	"""Filet de sécurité quand les tirages aléatoires tombent tous sur un nom
	pris : balaie les combinaisons possibles (prénoms/noms natifs, puis ceux
	des nations d'origine) et renvoie une combinaison libre, ou None."""
	pools = [(nat.firstnames, nat.names)]
	origins = _NATION_ORIGINS.get(nat.nom)
	if origins:
		for source in origins[0]:
			if source != nat.nom and source in _NATION_NAMES:
				src_names, src_firstnames = _NATION_NAMES[source]
				pools.append((nat.firstnames, src_names))
				pools.append((src_firstnames, src_names))
	for firsts, lasts in pools:
		firsts = list(firsts)
		shuffle(firsts)
		for first in firsts:
			free = [n for n in lasts if _name_key(f"{first} {n}") not in _TAKEN_NAMES]
			if free:
				return f"{first} {choice(free)}"
	return None

def name_select(nat, strict=False):
	"""Renvoie un prénom+nom pour la nation `nat`, garanti différent de tout
	nom déjà porté par un joueur, un retraité ou un coach (cf. _TAKEN_NAMES),
	et le réserve aussitôt. Si toutes les combinaisons de la nation sont
	déjà prises (cas théorique), accepte un doublon plutôt que de bloquer
	la simulation, avec un avertissement unique par nation.
	Avec `strict=True`, renvoie None au lieu d'accepter un doublon : à
	l'appelant de renoncer à créer le joueur (cf. reserve_teams.py)."""
	full_name = None
	for _ in range(_NAME_MAX_TRIES):
		candidate = _draw_name(nat)
		if _name_key(candidate) not in _TAKEN_NAMES:
			full_name = candidate
			break
	if full_name is None:
		full_name = _first_free_name(nat)
	if full_name is None and strict:
		if nat.nom not in _NAME_EXHAUSTED_WARNED:
			_NAME_EXHAUSTED_WARNED.add(nat.nom)
			print(f"AVERTISSEMENT : toutes les combinaisons prénom+nom de {nat.nom} sont déjà prises, génération annulée.")
		return None
	if full_name is None:
		full_name = _draw_name(nat)
		if nat.nom not in _NAME_EXHAUSTED_WARNED:
			_NAME_EXHAUSTED_WARNED.add(nat.nom)
			print(f"AVERTISSEMENT : toutes les combinaisons prénom+nom de {nat.nom} sont déjà prises, doublon accepté.")
	_TAKEN_NAMES.add(_name_key(full_name))
	return full_name

# ---------------------------------------------------------------------------
# 10.7.0 "Mercato classique" : gardes de transfert
# ---------------------------------------------------------------------------
# Un garde est une fonction garde(club_depart, club_arrivee) -> True si le
# transfert est INTERDIT. Ce module ne peut pas importer reserve_teams.py
# (reserve_teams importe match), donc reserve_teams.py enregistre lui-meme son
# garde a l'import via register_transfer_guard() -- meme raison que la
# duplication en miroir de _post_ok_for_club ailleurs dans le moteur.
_TRANSFER_GUARDS = []
# 10.8.0 : gardes qui ont besoin du JOUEUR (pas seulement des deux clubs) --
# ex. le plafond d'age des equipes B (cf. reserve_teams.py). Meme raison de
# registre : match.py ne peut pas importer reserve_teams.py.
_PLAYER_TRANSFER_GUARDS = []

def register_transfer_guard(guard):
	"""Enregistre garde(club_depart, club_arrivee) -> bool (True = interdit)."""
	if guard not in _TRANSFER_GUARDS:
		_TRANSFER_GUARDS.append(guard)

def register_player_transfer_guard(guard):
	"""10.8.0 : enregistre garde(joueur, club_arrivee) -> bool (True = interdit)."""
	if guard not in _PLAYER_TRANSFER_GUARDS:
		_PLAYER_TRANSFER_GUARDS.append(guard)

def transfer_blocked(from_club, to_club, player=None):
	"""True si un des gardes enregistres interdit le transfert from -> to.
	10.8.0 : si `player` est fourni, les gardes "joueur" (plafond d'age des
	equipes B...) sont aussi consultes."""
	if any(g(from_club, to_club) for g in _TRANSFER_GUARDS):
		return True
	# v13.2.0 : pas de transfert direct entre rivaux majeurs (cf. rivalries.transfer_blocked)
	if rivalries.transfer_blocked(from_club, to_club):
		return True
	if player is not None and any(g(player, to_club) for g in _PLAYER_TRANSFER_GUARDS):
		return True
	return False

def transfert(player, club, type, club_list, motif=None, prix_final=None, commission_rate=None):
	# 10.10.0 : `prix_final` (M€) remplace le prix calculé pour un transfert PAYANT
	# (enchères / surenchère, cf. bidding.py) ; None = prix officiel (valeur,
	# moins la réduction Football Group éventuelle), comme avant.
	# `commission_rate` : taux de commission d'agents payée par l'acheteur en plus
	# du prix (None = taux par défaut de economy.py ; toujours 0 en intra-groupe).
	new_club = club_list[club].nom
	if new_club != player.club:
		# 10.7.0 : transfert interdit (ex. entre equipe A et equipe B d'un meme club,
		# cf. reserve_teams.py) -> ignore, le joueur reste ou il est.
		if transfer_blocked(player.club, new_club, player):
			return
		montant = 0
		# 10.4.0 "Football Group" : un transfert payant entre deux clubs du
		# même groupe multi-clubs (cf. football_groups.py) est facturé à
		# prix réduit -- le joueur (player.valeur) garde sa valeur marchande
		# normale pour tout le reste du moteur (standing, classements...),
		# seul le montant réellement débité/crédité change.
		montant_facture = football_groups.transfer_price(new_club, player.club, player.valeur)
		# v13.2.0 : un transfert chez un rival coûte plus cher (hors groupe ; cf. rivalries.transfer_price_factor)
		if not football_groups.same_group(new_club, player.club):
			montant_facture = round(montant_facture * rivalries.transfer_price_factor(new_club, player.club), 2)
		if type == 3 and prix_final is not None:
			montant_facture = prix_final
		# 10.1 "Économie des Clubs" : un transfert PAYANT (type 3) dont le
		# montant dépasse les fonds disponibles de l'acheteur est annulé --
		# le joueur reste dans son club actuel cette saison. Les signatures
		# libres (type 1 et 2, montant toujours à 0) ne sont jamais
		# concernées : aucun club n'a besoin de budget pour elles.
		if football_groups.same_group(new_club, player.club):
			commission_rate = 0   # 10.10.0 : pas d'agents pour un transfert interne à un groupe
		commission_payee = 0
		if type == 3 and player.valeur > 0:
			if not economy.try_transfer(new_club, player.club, montant_facture, player.name, commission_rate):
				print(f"{new_club} ne peut pas s'offrir {player.name} ({montant_facture} M€ + commission, fonds insuffisants) : {player.name} reste à {player.club}")
				print("↓↓↓")
				return
			commission_payee = economy.commission_for(montant_facture, commission_rate)
		_immediat = type == 1 and _fin_contrat_immediat(player)   # 10.11.0
		_de = player._fin_contrat_de if _immediat else player.club
		if player.valeur > 25:
			if _immediat:
				print(f"{player.name} quitte {_de} libre et signe à {new_club}")
				type_label = "Transfert libre"
			elif type == 1:
				if len(player.pc) > 1:
					print(f"{player.name} signe à {new_club} après au moins 1 ans sans jouer")
				else:
					print(f"{player.name} signe à {new_club} après au moins 1 ans sans jouer, après son passage à {player.pc[len(player.pc)-2]}")
				type_label = "Signature libre (après une période sans club)"
			elif type == 2:
				print(f"{player.name} quite {player.club} libre et signe à {new_club}")
				type_label = "Transfert libre"
			elif type ==3:
				if football_groups.same_group(new_club, player.club):
					print(f"{player.name} est vendu par {player.club} à {new_club} pour {montant_facture} Millions d'Euro (transfert intra-groupe)")
					type_label = "Transfert payant (intra-groupe)"
				else:
					print(f"{player.name} est vendu par {player.club} à {new_club} pour {montant_facture} Millions d'Euro")
					type_label = "Transfert payant"
			print("↓↓↓")
		else:
			type_label = {1: "Transfert libre" if _immediat else "Signature libre (après une période sans club)",
						  2: "Transfert libre", 3: "Transfert payant"}.get(type, "Transfert")
			if type == 3 and football_groups.same_group(new_club, player.club):
				type_label = "Transfert payant (intra-groupe)"
		# 10.9.0 : le montant est enregistré pour TOUT transfert payant. Avant, il
		# n'était posé que dans la branche « valeur > 25 » (réservée aux prints) :
		# la fiche joueur affichait « — » pour les transferts sous 25 M€.
		if type == 3:
			montant = montant_facture
		# v12.12.0 : clause de rachat / pourcentage à la revente (cf. buyback.py). Appelé AVANT le changement de club (player.club =
		# vendeur, valeur / plafond / statut = ceux de la vente) : consomme la clause si l'acheteur est son détenteur, verse le
		# pourcentage à la revente (prélevé sur le vendeur, zéro-somme), puis pose une éventuelle nouvelle clause au profit du vendeur.
		_buyback_info = {}
		if type == 3 and montant > 0:
			_buyback_info = buyback.on_paid_transfer(player, player.club, new_club, montant, _season_label_of(player),
			                                         intra_groupe=football_groups.same_group(new_club, player.club))
			if _buyback_info.get("rachat"):
				print(f"{new_club} lève sa clause de rachat sur {player.name} ({montant} Millions d'Euro)")
				type_label = "Transfert payant (clause de rachat)"
				print("↓↓↓")
			if _buyback_info.get("revente"):
				_rv_club, _rv_part = _buyback_info["revente"]
				print(f"{_rv_club} touche {_rv_part} Millions d'Euro de pourcentage à la revente sur {player.name}")
				print("↓↓↓")
			if _buyback_info.get("nouvelle"):
				_nv = _buyback_info["nouvelle"]
				print(f"{player.club} garde une clause de rachat sur {player.name} ({_nv['prix']} M€, {round(_nv['pct'] * 100)} % à la revente)")
				print("↓↓↓")
		player.transfer_history.append({
			"saison": _season_label_of(player),
			"de": _de,
			"vers": new_club,
			"montant": montant,
			"commission": commission_payee,   # 10.10.0 : commission d'agents payée par l'acheteur (M€)
			"valeur": player.valeur,   # 10.10.0 : valeur officielle (écart prix/valeur affiché dans l'onglet Transferts)
			# v11.3.7 : coach en poste dans le club d'arrivée AU MOMENT de la signature (onglet Transferts de la
			# fiche joueur : « coach qui l'a fait venir »). None si le club n'a pas de coach à cet instant.
			"coach": getattr(club_list[club], "coach", None),
			"type": type_label,
			"age": player.age,
			# v12.12.0 : trace de la clause de rachat / du pourcentage à la revente de CE transfert (clés absentes = rien)
			"clause_rachat": bool(_buyback_info.get("rachat")),
			"revente_pct": ({"club": _buyback_info["revente"][0], "montant": _buyback_info["revente"][1]} if _buyback_info.get("revente") else None),
			"clause_posee": ({"club": _buyback_info["nouvelle"]["club"], "prix": _buyback_info["nouvelle"]["prix"], "pct": _buyback_info["nouvelle"]["pct"]} if _buyback_info.get("nouvelle") else None),
			# 10.9.0 : motif (clé, cf. report_generator._TRANSFER_MOTIF_LABELS) pour la
			# traçabilité de l'onglet « Transferts » du club ; None = déduit du type.
			"motif": motif or ("fin_contrat" if _immediat else None),
		})
		if _immediat:
			player._fin_contrat_enregistre = True
		player.pc.append(new_club)
		squad_cap.on_move(player.club, new_club)
		# v13.2.0 : un joueur qui passe chez le rival attise la rivalité (cf. rivalries.on_transfer)
		rivalries.on_transfer(_de, new_club, player.valeur, montant > 0)
		player.club = new_club
		contracts.on_arrival(player)   # 10.9.0 : 1 à 5 ans selon l'âge

brands = brand_list()
post_list = post_search()
nations = nation_search()
_NATION_NAMES = {n.nom: (n.names, n.firstnames) for n in nations}
_NATION_ORIGINS = origins_search()
_COACH_STYLES = styles_search()
# v12.4.0 : filet de sécurité -- le style « Formateur » existe même sur une base qui ne l'a pas
formateur.ensure_style(_COACH_STYLES)

def coach_db_styles():
	"""{nom du coach: style} d'après la colonne coach.style (styles valides seulement)."""
	out = {}
	try:
		connexion = sqlite3.connect('profootball.db')
		for name, style in connexion.execute("SELECT name, style FROM coach"):
			resolved = _resolve_style(style)
			if resolved:
				out[name] = resolved
		connexion.close()
	except sqlite3.Error:
		return {}
	return out

_COACH_DB_STYLES = coach_db_styles()

def style_for_existing_coach(name):
	"""Style d'un coach DÉJÀ en jeu mais sans style (partie sauvegardée avant
	les styles) : celui saisi dans la table coach s'il y figure, sinon tirage
	pondéré."""
	return _COACH_DB_STYLES.get(name) or _style_select()

# ---------------------------------------------------------------------------
# TACTIQUES DE COACHING (9.4) : table `coach_tactics` + colonne `coach.tactic`.
# Une tactique fixe le nombre de places de TITULAIRE par poste (colonnes
# slots_*), qui remplace le POST_SLOTS fixe (4-3-3) de playing_time.py pour
# l'équipe du coach en poste : c'est ce qui fait qu'un coach "2 buteurs" a
# besoin de plus d'attaquants titulaires que d'ailiers, par exemple.
# Pour ajouter une tactique : une ligne dans coach_tactics, aucun code à
# changer (cf. add_coach_tactics.py).
#
# COACH_TACTICS_ENABLED : contrairement à COACH_STYLE_EFFECTS (atq/def, encore
# en réglage), l'impact sur les statuts est actif par défaut : c'est le coeur
# de la fonctionnalité demandée, pas un effet secondaire à calibrer.
# ---------------------------------------------------------------------------
COACH_TACTICS_ENABLED = True

# Colonne DB (slots_*) -> poste (abrv utilisée par playing_time.POST_SLOTS).
_TACTIC_SLOT_COLUMNS = {
	"slots_g": "G", "slots_dd": "DD", "slots_dc": "DC", "slots_dg": "DG",
	"slots_md": "MD", "slots_m": "M", "slots_mo": "MO", "slots_ad": "AD",
	"slots_ag": "AG", "slots_bu": "BU",
}

def tactics_search():
	"""Lit la table coach_tactics -> {nom: {description, weight, style_pool,
	slots}}. Renvoie {} si la table n'existe pas (base pas encore migrée par
	add_coach_tactics.py) : les coachs n'ont alors simplement pas de tactique
	(playing_time.py retombe sur son POST_SLOTS fixe, comme avant)."""
	tactics = {}
	try:
		connexion = sqlite3.connect('profootball.db')
		cursor = connexion.cursor()
		cursor.execute("SELECT * FROM coach_tactics ORDER BY id")
		columns = [c[0] for c in cursor.description]
		for row in cursor.fetchall():
			r = dict(zip(columns, row))
			# style_pool : liste de noms de style séparés par des virgules, ou
			# vide/NULL -> tactique disponible pour TOUS les styles.
			raw_pool = (r.get("style_pool") or "").strip()
			pool = {s.strip() for s in raw_pool.split(",") if s.strip()} or None
			slots = {post: int(r.get(col) or 0) for col, post in _TACTIC_SLOT_COLUMNS.items()}
			tactics[r["name"]] = {
				"description": r.get("description") or "",
				"weight": max(0, r.get("weight") or 0),
				"style_pool": pool,
				"slots": slots,
			}
		connexion.close()
	except sqlite3.Error:
		return {}
	return tactics

# Slots de la tactique du coach en poste, PAR NOM DE CLUB (ou de nation, pour
# les sélectionneurs). Même principe que _CLUB_STYLE_FX : indexé par nom
# (et pas porté par l'objet Club) parce que le moteur recrée des Club
# "jetables" un peu partout (barrages, clones de tours de coupe...).
_CLUB_TACTIC_SLOTS = {}

def _resolve_tactic(name):
	"""Nom de tactique saisi à la main -> nom canonique de coach_tactics
	(insensible à la casse/espaces), ou None s'il est vide / inconnu."""
	if not name or not str(name).strip():
		return None
	wanted = str(name).strip().casefold()
	for known in _COACH_TACTICS:
		if known.casefold() == wanted:
			return known
	return None

def _tactic_select(style=None):
	"""Tire une tactique au hasard, pondérée par `weight`, DANS LE POOL du
	style donné (une tactique sans style_pool -- vide/NULL en base -- est
	disponible pour tous les styles). Si aucune tactique ne correspond à ce
	style (pool mal renseigné, style inconnu...), retombe sur l'ensemble des
	tactiques plutôt que de laisser le coach sans tactique. None si la table
	coach_tactics est absente/vide (ou tous les poids à 0)."""
	names = [n for n, t in _COACH_TACTICS.items()
			 if t["weight"] > 0 and (t["style_pool"] is None or style in t["style_pool"])]
	if not names:
		names = [n for n, t in _COACH_TACTICS.items() if t["weight"] > 0]
	if not names:
		return None
	return choices(names, weights=[_COACH_TACTICS[n]["weight"] for n in names])[0]

def coach_tactic_slots(coach):
	"""Carte {poste: nb de places de titulaire} de la tactique du coach en
	poste, ou None (effets désactivés / coach sans tactique / table absente).
	Lue par playing_time.py (statuts) et table.py/players.py (compositions
	de finale) pour remplacer le POST_SLOTS fixe (4-3-3)."""
	if not COACH_TACTICS_ENABLED or coach is None:
		return None
	return _COACH_TACTICS.get(getattr(coach, "tactic", None), {}).get("slots")

def set_club_tactic_slots(club_name, slots):
	"""Enregistre (ou retire, si slots est None) la carte de slots de l'équipe
	par son nom : clubs (via maj_lvl) comme sélections (via nations.py)."""
	if slots:
		_CLUB_TACTIC_SLOTS[club_name] = slots
	else:
		_CLUB_TACTIC_SLOTS.pop(club_name, None)

def club_tactic_slots(club_name):
	"""Carte de slots de la tactique du coach en poste dans ce club/cette
	nation, ou None."""
	if not COACH_TACTICS_ENABLED:
		return None
	return _CLUB_TACTIC_SLOTS.get(club_name)

# ---------------------------------------------------------------------------
# 10.0 : VERROU TRANSFERTS -- un poste sous-staffé ne peut plus se vider.
#
# Effectif minimum à conserver à un poste donné dans un club : 2 joueurs par
# place de titulaire requise par la tactique réellement jouée par ce club
# (le titulaire + un remplaçant), tactique lue via club_tactic_slots() ; si
# absente (club sans tactique enregistrée, ou COACH_TACTICS_ENABLED=False),
# on retombe sur le schéma fixe 4-3-3 (playing_time.POST_SLOTS).
#
# Tant que l'effectif du poste est <= à ce minimum, plus aucun joueur de ce
# poste ne peut quitter le club, que ce soit par transfert payant ou par
# départ libre (cf. Player.transfert / Player.libre, appelées uniquement si
# players.player_saison constate un effectif STRICTEMENT supérieur à ce
# minimum). Exemple : une tactique à 2 MD titulaires impose un minimum de 4
# MD dans l'effectif -- il en faut donc 5 pour que l'un d'entre eux puisse
# partir.
# ---------------------------------------------------------------------------

def _post_titulaires(club_name, post_abrv):
	"""Nombre de titulaires requis à `post_abrv` d'après la tactique
	réellement jouée par `club_name` (club_tactic_slots), ou le schéma fixe
	4-3-3 (playing_time.POST_SLOTS) si absente/désactivée pour ce club."""
	slots = club_tactic_slots(club_name)
	if slots is not None and post_abrv in slots:
		return slots[post_abrv]
	return playing_time.POST_SLOTS.get(post_abrv, 1)

def min_squad_depth(club_name, post_abrv):
	"""Effectif minimum (titulaire(s) + remplaçant(s), 2 par titulaire requis)
	à conserver à `post_abrv` dans `club_name` pour qu'un joueur de ce poste
	puisse encore partir (vente ou départ libre) -- cf. bandeau ci-dessus."""
	return 2 * _post_titulaires(club_name, post_abrv)

def coach_db_tactics():
	"""{nom du coach: tactique} d'après la colonne coach.tactic (tactiques
	valides seulement). Même principe que coach_db_styles()."""
	out = {}
	try:
		connexion = sqlite3.connect('profootball.db')
		for name, tactic in connexion.execute("SELECT name, tactic FROM coach"):
			resolved = _resolve_tactic(tactic)
			if resolved:
				out[name] = resolved
		connexion.close()
	except sqlite3.Error:
		return {}
	return out

_COACH_TACTICS = tactics_search()
# v12.4.0 : le style « Formateur » joue des tactiques offensives (ajout au style_pool, sans modifier la base)
formateur.patch_tactic_pools(_COACH_TACTICS)
_COACH_DB_TACTICS = coach_db_tactics()

def tactic_for_existing_coach(name, style=None):
	"""Tactique d'un coach DÉJÀ en jeu mais sans tactique (partie sauvegardée
	avant les tactiques, ou avant 9.4) : celle saisie dans la table coach si
	elle y figure, sinon tirage pondéré dans le pool du style du coach (cf.
	_tactic_select)."""
	return _COACH_DB_TACTICS.get(name) or _tactic_select(style)