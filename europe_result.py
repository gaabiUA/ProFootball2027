# -*- coding: utf-8 -*-
"""
europe_result.py — Objet retourné par europe().

Avant ce chantier, europe() retournait un tuple positionnel à 232 éléments,
consommé soit par index littéral (result[81]), soit par des tables de
correspondance {clé: index} (LEAGUE_CHAMPION_RESULT_INDEX, etc.) dans
run_simulation.py, soit par index direct ailleurs dans le code (match.py,
players.py, nations.py — hors du périmètre de ce chantier).

EuropeResult permet les DEUX styles d'accès :
  - result.club_pl        (nommé, utilisé désormais dans run_simulation.py)
  - result[1]              (positionnel, toujours utilisé par match.py/players.py)

Ça élimine le risque d'erreur silencieuse dans run_simulation.py (qui gérait
jusqu'ici ~250 accès par numéro) sans avoir à toucher au reste du code, qui
continue de fonctionner sans modification.
"""


class EuropeResult:
    def __init__(self, **kwargs):
        self._names = list(kwargs.keys())
        self._values = list(kwargs.values())
        self._index = {n: i for i, n in enumerate(self._names)}

    def __getattr__(self, name):
        # Appelé seulement si l'attribut n'existe pas "normalement" (donc pas
        # pour _names/_values/_index, posés par __init__ via __setattr__ standard).
        idx = self.__dict__.get("_index", {}).get(name)
        if idx is None:
            raise AttributeError(name)
        return self.__dict__["_values"][idx]

    def __getitem__(self, key):
        return self._values[key]

    def __len__(self):
        return len(self._values)

    def __iter__(self):
        return iter(self._values)
