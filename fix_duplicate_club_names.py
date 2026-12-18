# -*- coding: utf-8 -*-
"""fix_duplicate_club_names.py -- v13.5.18 : renomme dans profootball.db les clubs qui portent EXACTEMENT le même nom qu'un autre club.
Le moteur identifie les clubs par leur nom : deux clubs homonymes ne font plus qu'un (ex. « Universitatea Craiova » en Superliga ET en Liga 2 ->
le même club jouait deux championnats en même temps). Usage : python3 fix_duplicate_club_names.py [profootball.db]"""
import sqlite3, sys

RENAMES = {("Universitatea Craiova", "Liga 2"): "FC U Craiova 1948"}   # (nom, championnat) -> nouveau nom

db = sys.argv[1] if len(sys.argv) > 1 else "profootball.db"
con = sqlite3.connect(db)
n = 0
for (name, league), new in RENAMES.items():
    cur = con.execute("UPDATE clubs SET name=? WHERE name=? AND league_name=?", (new, name, league))
    n += cur.rowcount
    print(f"{name} ({league}) -> {new} : {cur.rowcount} ligne(s)")
con.commit()
dup = con.execute("SELECT name, COUNT(*) FROM clubs GROUP BY name HAVING COUNT(*)>1").fetchall()
print("noms encore en double :", dup or "aucun")
