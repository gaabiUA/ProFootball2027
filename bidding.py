# -*- coding: utf-8 -*-
"""
bidding.py -- Enchères / surenchère sur les transferts payants (10.10.0).

Jusqu'ici un transfert payant coûtait EXACTEMENT player.valeur (moins la
réduction "Football Group" éventuelle). Ici le prix payé varie autour de la
valeur officielle selon la CONCURRENCE : le nombre d'AUTRES clubs qui, au
moment du mercato, ont un besoin au même poste, peuvent approcher ce joueur
(standing, cf. match.VALUE_TO_MAX_CLUB_INDEX) et ont les moyens de le payer.

  0 rival  -> rabais (le vendeur n'a pas d'autre offre)
  1 rival  -> prix officiel
  2..4+    -> prime croissante, plafonnée

Le marché est ZÉRO-SOMME : l'acheteur débite exactement ce que le vendeur
crédite (economy.try_transfer), la prime est une redistribution entre clubs,
pas de l'argent créé. Aucune dépendance à la base de données : ce module se
teste seul (cf. club_recruitment.py pour le branchement).
"""

from bisect import bisect_left

# Facteur de prix selon le nombre de clubs rivaux (clé = nb de rivaux, la
# dernière clé sert de plafond). Tout ce qui se calibre est ici.
PRICE_FACTOR_BY_RIVALS = {0: 0.85, 1: 1.00, 2: 1.15, 3: 1.22, 4: 1.30}


# 10.10.0 : taux de commission d'agents (payée par l'acheteur, cf. economy.py)
# selon la concurrence : plus il y a d'acheteurs, plus les agents ont de poids.
COMMISSION_BY_RIVALS = {0: 0.05, 1: 0.06, 2: 0.07, 3: 0.08, 4: 0.10}


def commission_rate(n_rivals):
    """Taux de commission (5 à 10 %) pour `n_rivals` clubs concurrents."""
    top = max(COMMISSION_BY_RIVALS)
    return COMMISSION_BY_RIVALS[min(max(0, int(n_rivals)), top)]


def price_factor(n_rivals):
    """Multiplicateur du prix officiel pour `n_rivals` clubs concurrents."""
    top = max(PRICE_FACTOR_BY_RIVALS)
    return PRICE_FACTOR_BY_RIVALS[min(max(0, int(n_rivals)), top)]


def bid_price(base_price, n_rivals):
    """Prix final (M€, 2 décimales) d'un transfert de base `base_price`."""
    if base_price <= 0:
        return base_price
    return round(base_price * price_factor(n_rivals), 2)


class DemandBook:
    """Carnet de demande instantané du mercato : pour chaque poste, la liste
    des clubs en besoin avec (index de standing, capacité d'achat).

    rivals() répond en O(log n) grâce à des listes de capacités triées, une
    par (poste, index max de standing), construites à la demande."""

    def __init__(self, family_key=None):
        # 11.0.3 : `family_key(club) -> clé` regroupe les équipes d'un même club (A/B) en
        # UN SEUL rival (elles partagent le même budget, cf. economy.py). Par défaut :
        # chaque club est son propre rival, comme avant.
        self._fk = family_key or (lambda club: club)
        self._needs = {}      # post -> {famille: (idx, cap)}  (meilleure cap si plusieurs besoins)
        self._sorted = {}     # (post, max_index) -> [caps triées]

    def add_need(self, club, idx, post, cap):
        d = self._needs.setdefault(post, {})
        club = self._fk(club)
        old = d.get(club)
        if old is None:
            d[club] = (idx, cap)
        else:
            # même famille : le meilleur standing (index le plus bas) et la plus grosse capacité
            idxs = [i for i in (old[0], idx) if i is not None]
            d[club] = (min(idxs) if idxs else None, max(old[1], cap))
        self._sorted.clear()

    def n_needs(self, post):
        return len(self._needs.get(post, ()))

    def rivals(self, post, valeur, max_index, buyer):
        """Nombre d'AUTRES clubs (hors `buyer`) en besoin au poste `post`,
        d'index <= `max_index` (ils peuvent approcher ce joueur) et dont la
        capacité d'achat couvre `valeur`."""
        key = (post, max_index)
        caps = self._sorted.get(key)
        if caps is None:
            caps = sorted(cap for (idx, cap) in self._needs.get(post, {}).values()
                          if idx is not None and idx <= max_index)
            self._sorted[key] = caps
        n = len(caps) - bisect_left(caps, valeur)
        mine = self._needs.get(post, {}).get(self._fk(buyer))
        if mine is not None and mine[0] is not None and mine[0] <= max_index and mine[1] >= valeur:
            n -= 1
        return max(0, n)
