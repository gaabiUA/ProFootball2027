# -*- coding: utf-8 -*-
# v12.12.0 : NOUVEAU MODULE -- CLAUSE DE RACHAT et POURCENTAGE À LA REVENTE d'un club formateur.
"""
buyback.py — Clause de rachat et pourcentage à la revente (12.12.0).

Un club qui VEND un jeune joueur à haut potentiel qui « fonctionne dans son système » garde un droit sur lui :

  1. CLAUSE DE RACHAT : le club vendeur pourra le racheter à un prix fixé AU MOMENT DE LA VENTE, la valeur
     médiane entre la valeur du joueur et son potentiel max (plafond, cf. potential.py) à cet instant :
         prix de la clause = (valeur + plafond) / 2
     Ce prix est FIGÉ. Plus le joueur progresse après la vente, plus la clause devient avantageuse : dès que sa
     valeur marchande dépasse le prix de la clause, le club qui la détient le voit à ce prix (au lieu de sa valeur
     actuelle) pendant son mercato (cf. club_recruitment.py). Tant que la valeur reste sous le prix de la clause,
     elle ne sert à rien (on ne paie jamais PLUS que la valeur marchande). La clause dure BUYBACK_YEARS saisons ;
     elle disparaît quand elle est levée ou quand elle expire.
  2. POURCENTAGE À LA REVENTE : si le joueur est revendu (transfert payant) à un autre club que le détenteur,
     celui-ci touche SELL_ON_FORMED / SELL_ON_OTHER du prix de cette revente. Marché ZÉRO-SOMME : la part est
     prélevée sur ce que touche le vendeur, rien n'est créé. Versé une seule fois (la clause de rachat, elle,
     reste active jusqu'à son expiration).

Quand une clause est-elle posée ? À chaque transfert PAYANT (hors intra-groupe, hors équipes A/B d'un même club)
si le joueur est : jeune (<= MAX_AGE), à HAUT POTENTIEL (plafond >= MIN_PLAFOND et marge plafond - valeur >=
MIN_HEADROOM) et dans le SYSTÈME du club vendeur (formé par son centre de formation, ou titulaire de son équipe, ou
au moins remplaçant sous un coach Formateur). Tirage : PROB_FORMED (formé au club) / PROB_OTHER (autres cas).
Un club qui détient déjà une clause active sur le joueur la garde (une revente ne l'écrase pas).

Module VOLONTAIREMENT AUTONOME (aucun import de match / players / club_recruitment...), comme formateur.py :
duck-typing sur Player pour éviter tout import circulaire. L'état est porté par le joueur (attribut `buyback`),
donc sauvegardé dans les checkpoints ; un ancien checkpoint (sans attribut) n'a simplement aucune clause.
"""

from random import random

import economy
import formateur

# ---------------------------------------------------------------------------
# Réglages (tout ce qui se calibre est ici)
# ---------------------------------------------------------------------------

# v12.12.0 : False = plus aucune clause de rachat ni pourcentage à la revente (aucun effet nulle part)
ENABLED = True

# v12.12.0 : durée de la clause, en saisons (mercatos) APRÈS la vente (3 = rachetable aux 3 mercatos suivants)
BUYBACK_YEARS = 3

# v12.12.0 : ---- quels joueurs ? ----
MAX_AGE = 23              # v12.12.0 : jeune : 23 ans ou moins au moment de la vente
MIN_PLAFOND = 40          # v12.12.0 : haut potentiel : plafond (valeur max atteignable) d'au moins 40 M€...
MIN_HEADROOM = 15         # v12.12.0 : ...et au moins 15 M€ de marge de progression (plafond - valeur)
MIN_SALE_PRICE = 3.0      # v12.12.0 : pas de clause sur une vente anecdotique (< 3 M€)
STARTER_STATUS = 3        # v12.12.0 : playing_time.TITULAIRE (valeur recopiée : pas d'import)
BACKUP_STATUS = 2         # v12.12.0 : playing_time.REMPLACANT (suffisant sous un coach Formateur)
PROB_FORMED = 0.90        # v12.12.0 : joueur FORMÉ par le centre du club vendeur : clause quasi systématique
PROB_OTHER = 0.50         # v12.12.0 : joueur dans le système du club sans y avoir été formé : une fois sur deux

# v12.12.0 : ---- pourcentage à la revente (part du prix de la revente) ----
SELL_ON_FORMED = 0.20     # v12.12.0 : 20 % pour le club qui l'a formé
SELL_ON_OTHER = 0.10      # v12.12.0 : 10 % sinon


# ---------------------------------------------------------------------------
# Lecture de l'état
# ---------------------------------------------------------------------------

# v12.12.0 : AJOUT
def _root(club_name):
    """v12.12.0 : club « propriétaire » (équipe première d'un club A/B) -- même résolution que les comptes de economy.py."""
    return economy.account_of(club_name)


# v12.12.0 : AJOUT
def get(player):
    """v12.12.0 : clause active du joueur (dict) ou None.
    {"club", "prix", "valeur_vente", "plafond_vente", "annees", "pct", "saison", "forme"}"""
    if not ENABLED:
        return None
    clause = getattr(player, "buyback", None)
    if not clause or clause.get("annees", 0) < 0:
        return None
    return clause


# v12.12.0 : AJOUT
def holder(player):
    """v12.12.0 : club qui détient la clause de rachat du joueur, ou None."""
    clause = get(player)
    return clause["club"] if clause else None


# v12.12.0 : AJOUT
def clause_price(valeur, plafond):
    """v12.12.0 : prix d'une clause : valeur médiane entre la valeur du joueur et son potentiel max (plafond)."""
    return round((max(0, valeur or 0) + max(valeur or 0, plafond or 0)) / 2, 2)


# v12.12.0 : AJOUT
def applies_to(player, buyer_club):
    """v12.12.0 : `buyer_club` peut-il lever la clause de rachat de ce joueur CETTE saison avec un vrai avantage ?
    Oui s'il est (la famille du) détenteur, que le joueur est sous contrat ailleurs, et que le prix de la clause est
    INFÉRIEUR à sa valeur marchande actuelle (sinon la clause ne sert à rien)."""
    clause = get(player)
    if clause is None or buyer_club is None:
        return False
    if getattr(player, "club", "Libre") in ("Libre", None) or player.club == buyer_club:
        return False
    if _root(buyer_club) != _root(clause["club"]):
        return False
    if _root(player.club) == _root(buyer_club):
        return False
    return clause["prix"] < player.valeur


# v12.12.0 : AJOUT
def effective_value(player, buyer_club):
    """v12.12.0 : la valeur que `buyer_club` « voit » pour ce joueur au mercato : le prix de la clause de rachat s'il
    la détient (et que c'est avantageux), sinon la valeur marchande habituelle."""
    if applies_to(player, buyer_club):
        return get(player)["prix"]
    return player.valeur


# v12.12.0 : AJOUT
def consume(player):
    """v12.12.0 : supprime la clause du joueur (levée, ou retour chez le détenteur)."""
    if getattr(player, "buyback", None) is not None:
        player.buyback = None


# ---------------------------------------------------------------------------
# Création de la clause / paiement du pourcentage (appelés par match.transfert)
# ---------------------------------------------------------------------------

# v12.12.0 : AJOUT
def was_formed_by(player, club_name):
    """v12.12.0 : le joueur a-t-il été formé par le centre de formation de ce club (academy.form_youth -> player.formation) ?"""
    formation = getattr(player, "formation", None)
    return bool(formation) and _root(formation.get("club")) == _root(club_name)


# v12.12.0 : AJOUT
def fits_system(player, seller_club):
    """v12.12.0 : le joueur « fonctionne dans le système » du club vendeur : formé au club, OU titulaire de son équipe,
    OU au moins remplaçant sous un coach Formateur."""
    if was_formed_by(player, seller_club):
        return True
    status = getattr(player, "club_status", None)
    if status is None:
        return False
    if status >= STARTER_STATUS:
        return True
    return status >= BACKUP_STATUS and formateur.is_formateur_club(seller_club)


# v12.12.0 : AJOUT
def is_high_potential(player):
    """v12.12.0 : jeune à haut potentiel (cf. MAX_AGE / MIN_PLAFOND / MIN_HEADROOM)."""
    if getattr(player, "age", 99) > MAX_AGE:
        return False
    plafond = getattr(player, "plafond", None)
    if plafond is None:
        return False
    return plafond >= MIN_PLAFOND and (plafond - player.valeur) >= MIN_HEADROOM


# v12.12.0 : AJOUT
def on_paid_transfer(player, seller, buyer, montant, saison, intra_groupe=False, label_joueur=None):
    """v12.12.0 : à appeler par match.transfert() pour un transfert PAYANT réussi, AVANT que le joueur ne change de club
    (player.club = vendeur, valeur / plafond / statut = ceux du moment de la vente). Dans l'ordre :
      1. si l'acheteur est le détenteur de la clause (retour chez lui) : la clause est consommée ;
      2. sinon, pourcentage à la revente dû au détenteur (prélevé sur le vendeur) ;
      3. puis éventuelle pose d'une NOUVELLE clause au profit du vendeur.
    Renvoie un dict {"rachat": bool, "revente": (club, montant) | None, "nouvelle": dict | None} pour les messages
    et l'historique du joueur (clés absentes = rien)."""
    out = {}
    if not ENABLED or montant is None or montant <= 0:
        return out
    clause = get(player)
    # 1. retour chez le détenteur : la clause est levée / devenue sans objet
    if clause is not None and _root(clause["club"]) == _root(buyer):
        consume(player)
        out["rachat"] = True
        return out
    # 2. pourcentage à la revente : une seule fois, prélevé sur le vendeur, versé au détenteur
    if clause is not None and clause.get("pct", 0) > 0 and _root(clause["club"]) != _root(seller):
        part = round(montant * clause["pct"], 2)
        if part > 0:
            economy.credit(seller, -part, f"Pourcentage à la revente ({clause['club']})", player=label_joueur or getattr(player, "name", None))
            economy.credit(clause["club"], part, f"Pourcentage à la revente ({seller})", player=label_joueur or getattr(player, "name", None))
            clause["pct"] = 0.0   # versé : la clause de rachat, elle, continue jusqu'à son expiration
            out["revente"] = (clause["club"], part)
    # 3. nouvelle clause au profit du vendeur (sauf intra-groupe, vente anecdotique, ou clause d'un autre club déjà active)
    if intra_groupe or montant < MIN_SALE_PRICE or get(player) is not None:
        return out
    if _root(seller) == _root(buyer):
        return out
    if not (is_high_potential(player) and fits_system(player, seller)):
        return out
    formed = was_formed_by(player, seller)
    if random() >= (PROB_FORMED if formed else PROB_OTHER):
        return out
    player.buyback = {
        "club": seller,
        "prix": clause_price(player.valeur, getattr(player, "plafond", player.valeur)),
        "valeur_vente": player.valeur,
        "plafond_vente": getattr(player, "plafond", None),
        "annees": BUYBACK_YEARS,
        "pct": SELL_ON_FORMED if formed else SELL_ON_OTHER,
        "saison": saison,
        "forme": formed,
    }
    out["nouvelle"] = player.buyback
    return out


# ---------------------------------------------------------------------------
# Expiration (appelé une fois par intersaison, juste après contracts.tick_all)
# ---------------------------------------------------------------------------

# v12.12.0 : AJOUT
def tick_all(plist):
    """v12.12.0 : -1 saison de clause pour tout joueur qui en a une ; elle expire (supprimée) en passant sous 0 :
    posée au mercato S avec BUYBACK_YEARS = 3, elle reste utilisable aux mercatos S+1, S+2 et S+3."""
    for p in plist:
        clause = getattr(p, "buyback", None) if p is not None else None
        if not clause:
            continue
        clause["annees"] = clause.get("annees", 0) - 1
        if clause["annees"] < 0:
            p.buyback = None
