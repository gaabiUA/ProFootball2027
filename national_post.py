# -*- coding: utf-8 -*-
# v12.1.0 : NOUVEAU MODULE -- poste TEMPORAIRE en sélection nationale (malus de note).
"""
national_post.py — Poste temporaire en sélection nationale (12.1.0).

Problème traité : en sélection, un très bon joueur peut rester à la maison parce que
SON poste est saturé par plus fort que lui (ex. France en 4-3-3 : Mbappé 97, Kolo Muani 92
et Lepaul 87 sont tous BU, mais la tactique ne demande que 1 BU -> 2 convoqués).

Solution : un joueur non retenu à son poste peut être convoqué À UN POSTE VOISIN
(mêmes transitions que le changement de poste en club : position_change.TRANSITIONS),
avec un MALUS de TEMP_POST_MALUS points de note (-5) APPLIQUÉ UNIQUEMENT À LA SÉLECTION.
Sa note « effective » (note - malus) est ensuite comparée à celle des concurrents qui,
eux, jouent à leur vrai poste ; il n'entre que s'il les dépasse STRICTEMENT.

Exemple (cf. consigne) : AD = Doué 92, Dembélé 86 ; Lepaul (BU 87 -> 82 à l'AD) < Dembélé :
refusé. AG = Barcola 87, Nkunku 81 ; Lepaul (82 à l'AG) > Nkunku : il prend le poste
temporaire AG et rejoint la sélection.

Ce qui change et ce qui ne change PAS :
  * Le joueur garde son vrai poste (Player.post) et sa vraie note (Player.note) partout
    ailleurs : club, fiche joueur, trophées, transferts...
  * v12.1.1 : le poste tenu en sélection est FIGÉ pour tous les retenus au moment de la convocation
    (_nat_post posé même sans malus), pour qu'un changement de poste en club ultérieur ne le modifie pas.
  * Le poste temporaire est posé sur Player._nat_post (objet Post) et le malus sur
    Player._nat_malus. Ils sont REMIS À ZÉRO à chaque calcul de sélection
    (players._select_national_squad), donc ne survivent jamais à la saison.
  * En sélection, tout ce qui a besoin du poste / de la note passe par nat_post() / nat_note() :
    statuts, temps de jeu, composition, onze de départ, fiche nation (cf. v12.1.0 dans
    playing_time.py, players.py et report_generator.py).
"""

# v12.1.0 : malus de note appliqué à un joueur convoqué hors de son poste (sélection uniquement)
TEMP_POST_MALUS = 5


def reset_temp_post(players):
    """Efface tout poste temporaire laissé par une sélection précédente."""
    for p in players:
        p._nat_post = None
        p._nat_malus = 0


def has_temp_post(p):
    # v12.1.1 : _nat_post est désormais posé pour TOUS les retenus (poste figé à la convocation) ;
    # « temporaire » = poste figé avec malus (le malus n'existe que pour un poste temporaire)
    return getattr(p, "_nat_post", None) is not None and (getattr(p, "_nat_malus", 0) or 0) > 0


def nat_post(p):
    """Poste tenu en SÉLECTION : le poste temporaire s'il existe, sinon le vrai poste."""
    return getattr(p, "_nat_post", None) or p.post


def nat_post_abrv(p):
    return nat_post(p).abrv


def nat_note(p):
    """Note « de sélection » : note réelle moins le malus de poste temporaire (0 si poste naturel)."""
    return p.note - (getattr(p, "_nat_malus", 0) or 0)


def post_of(p, scope):
    """Poste à utiliser selon la portée ("nat"/"nation" -> sélection, sinon club)."""
    return nat_post(p) if scope in ("nat", "nation") else p.post


def temp_post_targets(p):
    """Postes vers lesquels `p` peut être convoqué à titre temporaire (le gardien jamais)."""
    # import local : position_change -> match -> playing_time -> national_post (évite le cycle)
    from position_change import TRANSITIONS
    return TRANSITIONS.get(p.post.abrv, ())


def assign_temp_posts(pool, selected, quotas, post_by_abrv):
    """Passe « poste temporaire » de la sélection.

    pool          : tous les joueurs sélectionnables de la nation
    selected      : liste (modifiée en place) des joueurs déjà retenus à leur VRAI poste
    quotas        : [(poste, nb de places)] de la tactique du sélectionneur
    post_by_abrv  : {abrv: objet Post}

    Les joueurs non retenus sont essayés du meilleur au moins bon (note réelle). Pour chacun,
    on regarde chaque poste voisin autorisé : s'il reste une place vide, il la prend ; sinon il
    doit battre STRICTEMENT le moins bon titulaire de ce poste (compté avec sa note de
    sélection, malus compris). Il choisit le poste où il gagne le plus de points. Le joueur
    évincé est lui-même rééssayé (une seule tentative par joueur : pas de boucle infinie).
    La taille de `selected` ne change jamais en dehors des places vides remplies."""
    quota_of = dict(quotas)
    selected_ids = {id(p) for p in selected}

    def at_post(abrv):
        return [q for q in selected if nat_post_abrv(q) == abrv]

    queue = sorted((p for p in pool if id(p) not in selected_ids), key=lambda p: -p.note)
    tried = set()
    while queue:
        p = queue.pop(0)
        if id(p) in tried or id(p) in selected_ids:
            continue
        tried.add(id(p))
        eff = p.note - TEMP_POST_MALUS
        best = None   # (gain, cible, évincé)
        for cible in temp_post_targets(p):
            quota = quota_of.get(cible, 0)
            if quota <= 0 or cible not in post_by_abrv:
                continue
            current = at_post(cible)
            if len(current) < quota:
                gain, evince = eff + 1000, None          # place vide : prioritaire
            else:
                evince = min(current, key=nat_note)
                gain = eff - nat_note(evince)
                if gain <= 0:
                    continue                             # doit battre STRICTEMENT le moins bon
            if best is None or gain > best[0]:
                best = (gain, cible, evince)
        if best is None:
            continue
        _, cible, evince = best
        p._nat_post = post_by_abrv[cible]
        p._nat_malus = TEMP_POST_MALUS
        selected.append(p)
        selected_ids.add(id(p))
        if evince is not None:
            selected.remove(evince)
            selected_ids.discard(id(evince))
            # l'évincé perd son éventuel poste temporaire et retente sa chance ailleurs
            evince._nat_post = None
            evince._nat_malus = 0
            if id(evince) not in tried:
                queue.append(evince)
                queue.sort(key=lambda q: -q.note)
    return selected
