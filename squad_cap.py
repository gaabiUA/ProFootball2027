# -*- coding: utf-8 -*-
"""
squad_cap.py -- Plafond d'effectif des clubs (11.0.2).

Avant : rien ne limitait l'effectif d'un club. Le recrutement piloté par les
clubs (club_recruitment.py) pouvait acheter jusqu'à un joueur par poste et par
saison sans jamais rien libérer, et les transferts aléatoires / la réinsertion
des libres pouvaient aussi faire grossir un effectif indéfiniment.

Maintenant : un club ne peut pas dépasser SQUAD_MAX joueurs (équipe A comme
équipe B ; B avait déjà YOUTH_MAX_SQUAD = 33 pour ses jeunes).

Mécanique :
  - ce module tient un compteur {club: effectif} (clubs réels uniquement) ;
  - install() enregistre une GARDE DE TRANSFERT (match.register_transfer_guard,
    la même que celle des équipes 2) : aucun transfert, quel que soit son
    chemin (tirage aléatoire, envie de joueur, réinsertion d'un libre,
    recrutement club), ne peut envoyer un joueur dans un club plein. Les
    listes de destinations déjà filtrées par match.transfer_blocked
    (_scaled_transfert, envies) écartent donc aussi les clubs pleins ;
  - le compteur est reconstruit depuis la liste des joueurs (rebuild) aux
    points clés du mercato, et tenu à jour en direct par on_move() entre-temps ;
  - un club plein qui veut recruter libère d'abord son joueur le moins utile
    (cf. club_recruitment._faire_de_la_place) ; un club déjà au-dessus du
    plafond (base de départ) est ramené à SQUAD_MAX au début du mercato.

Ce module ne dépend que de `match` (pas de `club_recruitment`), pour éviter
tout import circulaire.
"""

# Effectif maximum d'un club (équipe A et équipe B). Le minimum, lui, reste
# 2 joueurs par place de titulaire de la tactique (match.min_squad_depth), soit
# 22 en général : il reste donc ~11 places de marge entre les deux.
SQUAD_MAX = 33

ENABLED = True

_NON_CLUBS = ("Libre", "Retraite", "Suspendu")
_counts = {}

# Une ligne par mercato (cf. record_stats) -- pour mesurer sur une partie longue.
HISTORY = []


def rebuild(plist):
    """Recompte tous les effectifs depuis la liste des joueurs."""
    _counts.clear()
    for p in plist:
        if p is not None and p.club not in _NON_CLUBS:
            _counts[p.club] = _counts.get(p.club, 0) + 1


def count(club):
    return _counts.get(club, 0)


def is_full(club):
    """True si `club` est au plafond (ou au-dessus)."""
    return ENABLED and _counts.get(club, 0) >= SQUAD_MAX


def on_move(old_club, new_club):
    """Met à jour le compteur après un changement de club."""
    if old_club not in _NON_CLUBS and old_club in _counts:
        _counts[old_club] -= 1
    if new_club not in _NON_CLUBS:
        _counts[new_club] = _counts.get(new_club, 0) + 1


def _guard(from_club, to_club):
    """Garde de transfert : interdit d'arriver dans un club plein."""
    return from_club != to_club and is_full(to_club)


def install():
    """À appeler une fois (run_simulation.py) : branche la garde."""
    from match import register_transfer_guard
    register_transfer_guard(_guard)


def snapshot():
    """(n_clubs, moyenne, maximum, n_clubs_au_plafond_ou_plus) de l'état actuel."""
    if not _counts:
        return (0, 0.0, 0, 0)
    vals = list(_counts.values())
    return (len(vals), sum(vals) / len(vals), max(vals),
            sum(1 for v in vals if v >= SQUAD_MAX))


def record_stats(season_label, avant, apres, liberes):
    """Trace (et affiche) les effectifs d'un mercato. `avant`/`apres` = snapshot()."""
    HISTORY.append({
        "saison": season_label,
        "clubs": apres[0],
        "moyenne_avant": round(avant[1], 2), "max_avant": avant[2], "au_plafond_avant": avant[3],
        "moyenne_apres": round(apres[1], 2), "max_apres": apres[2], "au_plafond_apres": apres[3],
        "liberes_surplus": liberes,
    })
    print(f"[Effectifs {season_label}] moyenne {avant[1]:.1f} -> {apres[1]:.1f}, "
          f"max {avant[2]} -> {apres[2]}, clubs à {SQUAD_MAX}+ : {avant[3]} -> {apres[3]}, "
          f"joueurs libérés pour surplus : {liberes}")
