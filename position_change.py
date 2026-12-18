# -*- coding: utf-8 -*-
# v12.0.0 : NOUVEAU MODULE -- changements de poste décidés par le coach.
"""
position_change.py — Reconversion de joueurs à un poste voisin (12.0.0).

Problème traité : quand un coach arrive, sa tactique peut ne pas comporter le poste
de certains joueurs (ex. un ailier dans un 4-4-2 sans ailiers) : ils ne jouent plus et
finissent par partir. Le coach peut désormais les reconvertir.

Déclenchement : UNE FOIS PAR INTERSAISON, EN TOUT PREMIER dans le mercato (avant
reserve_teams.run, club_recruitment.run et tout transfert, cf. run_simulation.py). À ce
moment la tactique lue (match.club_tactic_slots) est celle du coach qui vient de diriger
l'équipe toute la saison.

Deux motifs (par club, MAX_CHANGES_PER_CLUB changements au plus) :
  1. POSTE ABSENT DE LA TACTIQUE : un joueur de haut niveau (valeur >= HIGH_LEVEL_MIN_VALUE)
     dont le poste n'a aucune place de titulaire change de poste.
  2. POSTE EN MANQUE : un poste de la tactique est sous son effectif minimum
     (match.min_squad_depth) alors qu'un poste VOISIN a des joueurs en trop (ou n'est pas
     dans la tactique) : un de ces joueurs en trop est reconverti.

Un joueur ne peut changer que vers un poste similaire (TRANSITIONS) ; le gardien ne change
jamais de poste. Un joueur change au plus une fois par intersaison.

Impact sur la valeur marchande (M€, tirage 1 à 5) :
  - 21 ans ou moins : bonus ;  22 à 25 ans : aucun effet ;  26 ans ou plus : malus
    (la valeur ne descend jamais sous 1).

Trace : Player.evolution_history (une entrée par changement), affichée dans l'onglet
« Évolution » de la fiche joueur (cf. report_generator.py).
"""

import random

from match import club_tactic_slots, min_squad_depth, post_list

# Postes vers lesquels un joueur peut être reconverti.
TRANSITIONS = {
    "BU": ("MO", "AG", "AD"),
    "AG": ("BU", "MO", "DG"),
    "AD": ("BU", "MO", "DD"),
    "MO": ("M", "BU", "AD", "AG"),
    "M": ("MO", "MD"),
    "MD": ("M", "DC"),
    "DG": ("DC", "AG"),
    "DD": ("DC", "AD"),
    "DC": ("DG", "DD", "MD"),
    "G": (),
}

HIGH_LEVEL_MIN_VALUE = 20      # M€ : seuil « joueur de haut niveau » du motif 1 (à ajuster)
# v12.0.3 : plafond relevé de 3 à 6 (des joueurs de haut niveau restaient bloqués, ex. Diomande au Real Madrid)
MAX_CHANGES_PER_CLUB = 6       # changements de poste maximum par club et par intersaison
VALUE_CHANGE_MAX = 5           # M€ : amplitude maximale du bonus / malus de valeur
YOUNG_MAX_AGE = 21             # <= 21 : bonus
NEUTRAL_MAX_AGE = 25           # 22..25 : aucun effet ; > 25 : malus

MOTIF_ABSENT = "Poste absent de la tactique du coach"
MOTIF_MANQUE = "Poste de la tactique en manque d'effectif"


def value_delta(age):
    """Variation de valeur (M€) due à un changement de poste, selon l'âge."""
    if age <= YOUNG_MAX_AGE:
        return random.randint(1, VALUE_CHANGE_MAX)
    if age <= NEUTRAL_MAX_AGE:
        return 0
    return -random.randint(1, VALUE_CHANGE_MAX)


def _apply(p, club, new_post, motif, season_label, history_sink):
    """Change le poste de `p`, applique l'effet sur la valeur et trace le changement."""
    old_post = p.post
    avant = p.valeur
    delta = value_delta(getattr(p, "age", 99))
    p.valeur = max(1, avant + delta)
    p.post = new_post
    entree = {
        "type": "poste", "saison": season_label, "age": getattr(p, "age", None), "club": club,
        "de": old_post.abrv, "de_nom": old_post.nom, "vers": new_post.abrv, "vers_nom": new_post.nom,
        "valeur_avant": avant, "valeur_apres": p.valeur, "delta": p.valeur - avant, "motif": motif,
    }
    if not hasattr(p, "evolution_history") or p.evolution_history is None:
        p.evolution_history = []
    p.evolution_history.append(entree)
    history_sink.append({"joueur": p.name, **entree})
    return entree


def run(plist, season_label=None):
    """À appeler une fois par intersaison, avant tout transfert. Modifie `plist` en place
    (p.post, p.valeur, p.evolution_history) ; renvoie la liste des changements effectués."""
    by_abrv = {po.abrv: po for po in post_list}
    clubs = {}
    for p in plist:
        clubs.setdefault(p.club, []).append(p)

    changements = []
    for club, joueurs in clubs.items():
        slots = club_tactic_slots(club)
        if not slots:
            continue  # pas de tactique enregistrée (Libre, Retraite, équipe sans coach...) : rien à faire
        groups = {}
        for p in joueurs:
            groups.setdefault(p.post.abrv, []).append(p)
        depth = {abrv: min_squad_depth(club, abrv) for abrv in by_abrv}
        moved, faits = set(), 0

        def deplacer(p, cible, motif):
            nonlocal faits
            src = p.post.abrv
            _apply(p, club, by_abrv[cible], motif, season_label, changements)
            groups[src].remove(p)
            groups.setdefault(cible, []).append(p)
            moved.add(id(p))
            faits += 1
            print(f"[Changement de poste{f' {season_label}' if season_label else ''}] {p.name} ({club}) : "
                  f"{src} -> {cible} ({motif}).")

        def manque(abrv):
            return depth[abrv] - len(groups.get(abrv, []))

        # --- Motif 1 : joueur de haut niveau dont le poste n'est pas dans la tactique ---
        orphelins = [p for p in joueurs
                     if slots.get(p.post.abrv, 0) <= 0 and p.valeur >= HIGH_LEVEL_MIN_VALUE
                     and TRANSITIONS.get(p.post.abrv)]
        for p in sorted(orphelins, key=lambda q: -q.valeur):
            if faits >= MAX_CHANGES_PER_CLUB:
                break
            cibles = [c for c in TRANSITIONS[p.post.abrv] if slots.get(c, 0) > 0 and c in by_abrv]
            if not cibles:
                continue
            # v12.0.3 : anti-surcharge -- le joueur calcule, pour chaque poste où il peut se reconvertir, le RATIO
            # (joueurs actuellement à ce poste / places de titulaire demandées par la tactique) et choisit le plus FAIBLE
            # (ex. 1 BU pour 3 places = 1/3, plus faible que 1 DD pour 1 place = 1/1). Égalité : plus gros manque, hasard.
            cible = min(cibles, key=lambda c: (len(groups.get(c, [])) / slots[c], -manque(c), random.random()))
            deplacer(p, cible, MOTIF_ABSENT)

        # --- Motif 2 : poste de la tactique en manque, poste voisin en surplus ---
        while faits < MAX_CHANGES_PER_CLUB:
            besoins = [a for a in by_abrv if slots.get(a, 0) > 0 and manque(a) > 0]
            if not besoins:
                break
            fait_un = False
            for cible in sorted(besoins, key=lambda a: (-manque(a), random.random())):
                candidats = []
                for src, autorises in TRANSITIONS.items():
                    if cible not in autorises:
                        continue
                    ordre = sorted(groups.get(src, []), key=lambda q: -q.valeur)
                    extras = ordre[depth[src]:] if slots.get(src, 0) > 0 else ordre
                    candidats += [q for q in extras if id(q) not in moved]
                if candidats:
                    deplacer(max(candidats, key=lambda q: (q.valeur, random.random())), cible, MOTIF_MANQUE)
                    fait_un = True
                    break
            if not fait_un:
                break
    return changements
