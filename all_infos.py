import sqlite3 
from match import *
import uefa_coef   # v13.0.0 : classement UEFA sur 5 saisons (distinct de la note de niveau nv)
connexion = sqlite3.connect('profootball.db')
cursor = connexion.cursor()

def add_player(name, age, nation_name, value, club_name, post_abrv):
	cursor.execute("INSERT INTO players(name, age, nation_name, value, club_name, post_abrv) VALUES (?, ?, ?, ?, ?, ?)", (name, age, nation_name, value, club_name, post_abrv))

def add_nation(name, denonym, FIFA_coef, continent):
	cursor.execute("INSERT INTO nations(name, denonym, FIFA_coef, continent) VALUES (?, ?, ?, ?)", (name, denonym, FIFA_coef, continent))

def add_club(name, attack, defense, league_name):
	cursor.execute("INSERT INTO clubs(name, attack, defense, league_name) VALUES (?, ?, ?, ?)", (name, attack, defense, league_name))

def add_league(name, div, nation_name):
	cursor.execute("INSERT INTO leagues(name, div, nation_name) VALUES (?, ?, ?)", (name, div, nation_name))

def add_brand(name, abrv):
	cursor.execute("INSERT INTO brands(name, abrv) VALUES (?, ?)", (name, abrv))

def add_post(name, zone, abrv):
	cursor.execute("INSERT INTO posts(name, zone, abrv) VALUES (?, ?, ?)", (name, zone, abrv))

def list_from_list(all_list):
	new_list = []
	for k in range(len(all_list)):
		for i in range(len(all_list[k])):
			new_list.append(Club(all_list[k][i].nom, all_list[k][i].atq, all_list[k][i].defense))
			new_list[len(new_list)-1].nv = (all_list[k][i].atq + all_list[k][i].defense)*10
			if new_list[len(new_list)-1].nv == 0 :
				new_list[len(new_list)-1].nv = 1
			# v13.0.0 : valeur UEFA du club (registre uefa_coef) ; repli sur la note de niveau si le club est encore inconnu du registre
			new_list[len(new_list)-1].uefa = uefa_coef.value(new_list[len(new_list)-1].nom, new_list[len(new_list)-1].nv)
	return new_list

connexion.commit()
connexion.close()