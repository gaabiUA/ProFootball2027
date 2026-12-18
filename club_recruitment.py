# -*- coding: utf-8 -*-
"""
club_recruitment.py — Refonte du Système de Transfert basé sur le Budget
(10.3.7 "Demandes des Clubs").

Avant (jusqu'à 10.3.6) : le mercato ne connaissait que 2 origines de
transfert, TOUJOURS initiées PAR LE JOUEUR --
    - le tirage aléatoire pur (cf. match.py::_scaled_transfert) ;
    - les "envies" du joueur (cf. desires.py : temps_jeu, réputation,
      ambition, concurrence de poste, brassard, retour au pays).
Aucun club ne regardait jamais son PROPRE effectif pour décider d'aller
chercher un renfort à un poste précis.

Ce module ajoute une 3e origine, initiée cette fois PAR LE CLUB, et exécutée
EN TOUT PREMIER dans le mercato (cf. run(), appelée par run_simulation.py
juste avant players.player_saison() (et, depuis 10.11.0, juste APRÈS
players.contract_expiry_phase() : les joueurs libérés en fin de contrat sont
déjà dans le vivier des libres) -- donc avant tout tirage aléatoire ou
toute envie de joueur) : chaque club, dans l'ordre de ses fonds disponibles
(le plus riche recrute en premier -- premier arrivé sur le marché, comme
dans la réalité), passe en revue CHAQUE POSTE de son effectif et détecte au
plus UN besoin par poste, dans cet ordre de priorité strict :

    1. "nouvelle_star"       : effectif du poste au ras (ou en-dessous) du
                                minimum verrouillé (cf. match.min_squad_depth,
                                le même seuil que celui qui bloque déjà les
                                départs) -> le club vise le meilleur renfort
                                que son budget lui permet à ce poste.
    2. "doublure_avenir"     : effectif suffisant, mais moyenne de note du
                                poste nettement sous la moyenne du reste de
                                l'effectif (cf. MARGE_POSTE_FAIBLE) -> le
                                club veut un joueur avec une meilleure note
                                à ce poste, idéalement jeune (une doublure
                                d'avenir, pas une star hors de prix).
    3. "succession_rotation" : moyenne du poste correcte, mais au moins un
                                joueur de ROTATION (hors titulaires requis
                                par la tactique du coach, cf.
                                match.club_tactic_slots) est déjà vieux
                                (cf. AGE_VIEUX_ROTATION) -> le club prépare
                                sa succession avec un profil plus jeune.

Lien avec les envies des joueurs (desires.py) : pour CHAQUE besoin, le club
regarde EN PRIORITÉ les joueurs qui ont déjà une frustration de départ
active (_frustration_temps_jeu/reputation/concurrence/brassard/ambition/
retour_pays > 0, posées par desires.update_frustration lors du mercato de
la saison précédente) au poste recherché -- ce sont des joueurs déjà enclins
à partir, donc des cibles réalistes et plus faciles à convaincre. Si aucun
joueur frustré ne joue ce poste dans la fourchette de budget, le club
retombe sur n'importe quel joueur du poste (sous contrat, dans une limite de
budget, ou libre).

Plusieurs transferts réfléchis par saison : AUCUN plafond fixe -- un club
traite TOUS les besoins qu'il détecte (au plus 1 par poste), dans l'ordre de
priorité 1 > 2 > 3, tant que son budget (une fraction DÉGRESSIVE de son
solde restant selon le palier, cf. TIER_BUDGET_FRACTION -- recalculée après
CHAQUE transfert effectivement financé, pour qu'un gros recrutement ne
mange jamais tout ce qui reste) et l'existence d'une cible valable le
permettent. Les joueurs libres (club == "Libre") sont toujours regardés, à
n'importe quel palier, quel que soit le budget restant : ils ne coûtent
rien, donc jamais écartés faute de moyens.

Standing du joueur (10.3.7, suite) : un club ne peut approcher un joueur que
si le club est un club "normal" pour la valeur marchande de CE joueur --
exactement la même échelle que le reste du moteur (match.VALUE_TO_MAX_CLUB_INDEX,
qui borne déjà TOUT transfert existant, payant ou libre, aléatoire ou motivé
par une envie de joueur, cf. match._scaled_transfert). Sans ce garde-fou, un
club milieu de tableau mais riche pouvait recruter une star hors de son
standing simplement parce qu'il avait un besoin ET le budget -- un gros
joueur ne s'intéresse tout simplement pas à un club qui n'est pas à son
niveau, quel que soit le chèque proposé.

Un seul transfert par joueur et par saison (10.3.7, suite) : un joueur déjà
déplacé par ce module cette saison ne peut plus être approché une seconde
fois DANS LA MÊME PASSE (ni par le même club, ni par un autre) -- sans quoi
un même joueur pouvait enchaîner plusieurs transferts d'affilée le temps
d'un seul mercato (un club le recrute, puis un second lui prend aussitôt
après, etc.), ce qui n'a pas de sens pour un seul et même marché des
transferts.

Compatibilité de poste (10.3.8 "Sécurité des Transferts") : un club dont la
tactique actuelle ne joue tout simplement PAS un poste (aucune place de
titulaire prévue, cf. match.club_tactic_slots) ne peut jamais y détecter le
moindre besoin, ni donc y recruter personne -- sous contrat ou libre. Le
même filtre est désormais appliqué en miroir à TOUS les autres chemins de
transfert du moteur (cf. match._scaled_transfert), qui en étaient dépourvus
jusqu'ici sur plusieurs cas (tirage aléatoire pur, envie "réputation",
départ libre direct, resignature classique d'un joueur libre).

Ce module réutilise directement match.transfert() (donc economy.try_transfer
pour le débit/crédit, et player.transfer_history) pour l'exécution réelle :
il ne fait QUE choisir QUI recruter et POURQUI -- l'exécution du transfert
et la comptabilité des fonds restent centralisées comme pour tout le reste
du moteur.
"""

from match import (
    post_list as _POST_LIST,
    min_squad_depth,
    _post_titulaires,
    club_tactic_slots,
    transfert as _match_transfert,
    VALUE_TO_MAX_CLUB_INDEX,
)
from random import random as _random   # v12.4.0 : tirages du coach Formateur
import economy
import football_groups
# v13.2.0 : rivalités entre clubs (surcoût d'un transfert chez un rival) -- cf. rivalries.py
import rivalries
import formateur   # v12.4.0 : coach Formateur (moins de recrues âgées, confiance à l'équipe B)
import academy   # v12.9.0 : centre de formation (confiance accrue à l'équipe la plus basse du club)
import reserve_teams
import bidding
import contracts
import playing_time
import squad_cap
# v12.12.0 : clause de rachat d'un club formateur (le détenteur voit le prix de la clause au lieu de la valeur)
import buyback

# ---------------------------------------------------------------------------
# Réglages (tout ce qui se calibre est ici)
# ---------------------------------------------------------------------------

# Âge à partir duquel un joueur de ROTATION (hors titulaires requis par la
# tactique du coach, cf. match._post_titulaires) est jugé "vieux" -> fait
# naître le besoin "succession_rotation".
AGE_VIEUX_ROTATION = 30

# Écart (en points de note, échelle ~1-100) en-dessous de la moyenne de note
# du RESTE DE L'EFFECTIF du club (tous postes confondus, poste concerné
# inclus -- simplification volontaire) à partir duquel un poste est jugé
# "faible" -> fait naître le besoin "doublure_avenir". Relatif au niveau du
# club lui-même (et non un seuil absolu) : un poste "faible" au Bayern et
# chez un petit club amateur ne se mesurent pas sur la même échelle.
MARGE_POSTE_FAIBLE = 12

# Fraction du solde RESTANT du club (recalculée -- via economy.get_balance --
# après CHAQUE transfert effectivement financé) que le club est prêt à
# engager pour combler un besoin, selon son palier de priorité. Dégressif :
# un renfort "nouvelle_star" peut mobiliser gros, les paliers suivants
# restent volontairement mesurés pour qu'un même club puisse enchaîner
# plusieurs recrutements réfléchis dans la même fenêtre de mercato.
TIER_BUDGET_FRACTION = {1: 0.80, 2: 0.30, 3: 0.25}

# "Doublure d'AVENIR" : jeune de préférence -- âge cible recherché EN
# PRIORITÉ (le club retombe sur un profil plus âgé si aucun jeune ne
# correspond, plutôt que de renoncer au besoin).
TIER2_AGE_CIBLE = 25

# "Succession" : le remplaçant doit être plus jeune que le vétéran qu'il
# prépare à remplacer -- âge cible recherché EN PRIORITÉ, sous ce seuil.
TIER3_AGE_CIBLE = 27

# Marge de note acceptée en retrait du vétéran remplacé, pour ne pas faire
# baisser le niveau du poste au passage (10 -> succession, pas relégation).
TIER3_NOTE_MARGE = 5

# 10.4.0 "Football Group" : un "espoir" de groupe (cf. _pref_pool_groupe) est
# un joueur de ce âge ou moins...
AGE_ESPOIR_GROUPE = 21
# ...dont la note reste dans cette marge de la moyenne du poste chez le club
# demandeur (donc déjà proche du niveau requis malgré son jeune âge -- pas
# un simple gamin de centre de formation qu'on ferait remonter trop tôt).
NOTE_ESPOIR_MARGE = 5

def _index_max_normal(valeur, n_clubs):
    """Index de club le moins prestigieux (dans club_list, trié par niveau,
    index 0 = le plus huppé) qu'un joueur de cette `valeur` marchande accepte
    normalement de rejoindre -- table RECOPIÉE de match.VALUE_TO_MAX_CLUB_INDEX
    (déjà utilisée par match._scaled_transfert pour TOUT transfert existant,
    payant ou libre, aléatoire ou motivé par une envie de joueur) : un club
    au-delà de cet index n'est tout simplement pas au niveau du joueur, quel
    que soit le chèque proposé -- cf. doc du module, "Standing du joueur"."""
    for threshold, max_index in VALUE_TO_MAX_CLUB_INDEX:
        if valeur > threshold:
            return max_index
    return max(0, n_clubs - 1)

# Motifs enregistrés dans best_transfert (5e champ du tuple, même structure
# que les motifs "temps_jeu"/"reputation"/... de desires.py, cf.
# match.Player.transfert) -- affichés dans le rapport de saison via
# report_generator._MOTIF_TRANSFERT_LABELS.
MOTIF_NOUVELLE_STAR = "nouvelle_star"
MOTIF_DOUBLURE_AVENIR = "doublure_avenir"
MOTIF_SUCCESSION = "succession_rotation"
# v12.12.0 : motif d'un transfert fait en levant une clause de rachat (cf. buyback.py) -- pas un besoin de poste : jamais dans _RANG_PAR_MOTIF
MOTIF_RACHAT = "clause_rachat"

_RANG_PAR_MOTIF = {MOTIF_NOUVELLE_STAR: 1, MOTIF_DOUBLURE_AVENIR: 2, MOTIF_SUCCESSION: 3}

# Seuil (valeur marchande) au-delà duquel un transfert entre dans le
# classement "Plus gros transferts de la saison" -- identique au seuil déjà
# utilisé partout ailleurs dans le moteur pour ce même classement (cf.
# match.Player.transfert / players.py), pour rester cohérent : ce module
# n'a pas vocation à gonfler ce classement de signatures anecdotiques.
_SEUIL_BEST_TRANSFERT = 25

_FRUSTRATION_ATTRS = (
    "_frustration_temps_jeu", "_frustration_reputation", "_frustration_concurrence",
    "_frustration_brassard", "_frustration_ambition", "_frustration_retour_pays",
)


def _has_envie_active(player):
    """Un joueur avec au moins une frustration de départ déjà accumulée
    (desires.py, posée à la fin du mercato de la saison précédente) --
    ce sont les cibles PRÉFÉRÉES du recrutement piloté par le club (cf.
    doc du module)."""
    return any(getattr(player, attr, 0) for attr in _FRUSTRATION_ATTRS)


def _post_ok_for_club(club_name, post_abrv):
    """10.3.8 "Sécurité des Transferts" : même logique que
    players.py::_post_ok_for_club / match.Player._libre_post_ok_for_club
    (dupliquée ici EN MIROIR, même raison qu'ailleurs dans le moteur -- cf.
    desires.py::confort_index -- ce module ne veut pas dépendre de
    players.py). Un club dont la tactique actuelle ne prévoit AUCUNE place
    de titulaire à ce poste ne doit JAMAIS être considéré comme demandeur à
    ce poste -- ni pour un besoin "nouvelle_star"/"doublure_avenir"/
    "succession_rotation", ni pour un joueur sous contrat, ni pour un
    joueur libre."""
    slots = club_tactic_slots(club_name)
    if not slots:
        return True
    return slots.get(post_abrv, 0) > 0


def _build_squad_index(plist):
    """{(nom_club, poste_abrv): [indices dans plist]} -- clubs réels
    uniquement (ni Retraite, ni Libre, ni Suspendu). Tenu à jour en direct
    (cf. _move_in_index) au fil des transferts exécutés par ce module, pour
    que les besoins/verrous détectés plus tard dans la même passe restent
    exacts."""
    idx = {}
    for k, p in enumerate(plist):
        if p.club not in ("Retraite", "Libre", "Suspendu"):
            idx.setdefault((p.club, p.post.abrv), []).append(k)
    return idx


def _build_post_pool(plist):
    """{poste_abrv: [indices dans plist]} -- inclut les joueurs Libres
    (candidats à un recrutement gratuit), exclut Retraite/Suspendu. Pas
    besoin de mise à jour en cours de passe : le club ACTUEL de chaque
    joueur est relu en direct sur l'objet (plist[k].club), toujours à jour."""
    idx = {}
    for k, p in enumerate(plist):
        if p.club != "Retraite" and p.club != "Suspendu":
            idx.setdefault(p.post.abrv, []).append(k)
    return idx


def _moyenne_notes(plist, indices):
    notes = [plist[k].note for k in indices if getattr(plist[k], "note", 0)]
    return sum(notes) / len(notes) if notes else 0


def _build_club_note_totals(plist, squad_index):
    """{nom_club: [somme_notes, effectif_note]} -- agrégat tenu à jour en
    O(1) par transfert (cf. _move_in_index) plutôt que reparcouru en entier
    à chaque poste vérifié : squad_index peut contenir des dizaines de
    milliers d'entrées (tous les clubs du jeu, toutes divisions/pays
    confondus), le recalculer à chaque appel de _detect_need serait
    beaucoup trop coûteux à l'échelle d'une partie complète."""
    totals = {}
    for (club, _post), ks in squad_index.items():
        agg = totals.setdefault(club, [0, 0])
        for k in ks:
            note = getattr(plist[k], "note", 0)
            if note:
                agg[0] += note
                agg[1] += 1
    return totals


def _moyenne_club(club_name, club_note_totals):
    agg = club_note_totals.get(club_name)
    if not agg or not agg[1]:
        return 0
    return agg[0] / agg[1]


def _detect_need(plist, club_name, post_abrv, squad_index, club_note_totals):
    """Renvoie (motif, extra) : motif dans (MOTIF_NOUVELLE_STAR,
    MOTIF_DOUBLURE_AVENIR, MOTIF_SUCCESSION, None) ; `extra` est l'indice
    (dans plist) du vétéran ciblé pour un remplacement si succession, sinon
    None. Un seul besoin maximum par (club, poste), dans l'ordre de
    priorité (cf. doc du module)."""
    indices = squad_index.get((club_name, post_abrv), [])
    effectif = len(indices)
    titulaires = _post_titulaires(club_name, post_abrv)
    depth_min = min_squad_depth(club_name, post_abrv)
    if effectif < titulaires or effectif <= depth_min:
        return MOTIF_NOUVELLE_STAR, None

    post_avg = _moyenne_notes(plist, indices)
    club_avg = _moyenne_club(club_name, club_note_totals)
    if club_avg and post_avg < club_avg - MARGE_POSTE_FAIBLE:
        return MOTIF_DOUBLURE_AVENIR, None

    ranked = sorted(indices, key=lambda k: plist[k].note, reverse=True)
    rotation = ranked[titulaires:]
    veterans = [k for k in rotation if plist[k].age >= AGE_VIEUX_ROTATION]
    if veterans:
        cible = max(veterans, key=lambda k: (plist[k].age, -plist[k].note))
        return MOTIF_SUCCESSION, cible
    return None, None


def _seller_effectif_ok(seller, post_abrv, squad_index):
    """Même verrou que le mercato existant (cf. match.min_squad_depth) : un
    club sous contrat ne peut être approché à un poste que si son effectif
    y dépasse STRICTEMENT le minimum verrouillé -- jamais vidé sous ce
    plancher, comme pour n'importe quel autre type de transfert."""
    return len(squad_index.get((seller, post_abrv), [])) > min_squad_depth(seller, post_abrv)


def _candidats(plist, post_abrv, club_name, post_pool, squad_index, deja_transfere, idx_acheteur, n_clubs):
    """`deja_transfere` : {indices dans plist déjà déplacés par ce module
    DANS CETTE PASSE} -- un joueur déjà recruté cette saison (par ce club ou
    par un autre) ne peut pas être approché une seconde fois dans la même
    fenêtre de mercato (cf. doc du module, "Un seul transfert par joueur et
    par saison") : sans ce garde-fou, un joueur pouvait enchaîner plusieurs
    transferts d'affilée le temps d'un seul mercato.

    `idx_acheteur`/`n_clubs` : filtre de STANDING (cf. doc du module) -- un
    club ne peut approcher un joueur que si son index dans club_list (trié
    par niveau) reste dans la plage "normale" pour la valeur marchande de ce
    joueur (même échelle que match.VALUE_TO_MAX_CLUB_INDEX), qu'il s'agisse
    d'un joueur sous contrat OU libre."""
    out = []
    for k in post_pool.get(post_abrv, ()):
        if k in deja_transfere:
            continue
        p = plist[k]
        if getattr(p, "_national_filler", False):
            # 10.3.9 : ces joueurs "Libre" sont de purs figurants générés
            # pour combler la profondeur des sélections nationales faibles
            # (cf. players.py, valeur volontairement plancher randint(1,4))
            # -- ce ne sont pas de vrais joueurs de club et ils ne doivent
            # jamais entrer dans le mercato des clubs pros (d'où la marée
            # de transferts libres à exactement 4 M€ observée en pratique).
            continue
        if p.club == club_name:
            continue
        # v12.3.4 (correctif) : joueur intransférable (acheté par option d'achat dans ce mercato, cf. loans.is_option_locked)
        # -> écarté ICI pour que le club se rabatte sur un autre candidat au lieu d'un transfert avorté en silence
        if getattr(p, "_option_achat_saison", None) is not None and p._option_achat_saison == getattr(p, "_season_label", None):
            continue
        if reserve_teams.same_family(p.club, club_name):
            # 10.7.0 : A <-> B se gèrent uniquement via reserve_teams.run()
            # (mouvement interne gratuit), jamais par un transfert payant.
            continue
        if reserve_teams.too_old_for_reserve(p, club_name):
            # 10.8.0 : plafond d'âge dur des équipes B (cf.
            # reserve_teams.B_MAX_RECRUIT_AGE) -- filtré ici plutôt que
            # laissé au garde de match.transfert(), pour que le club retombe
            # sur un autre candidat au lieu d'un transfert avorté en silence.
            continue
        # v12.12.0 : un club qui détient une clause de rachat sur ce joueur le voit à son PRIX DE CLAUSE (valeur effective) :
        # un petit club peut donc rapatrier un ancien jeune devenu trop gros pour son standing normal
        if idx_acheteur is not None and idx_acheteur > _index_max_normal(buyback.effective_value(p, club_name), n_clubs):
            continue
        if p.club == "Libre" or _seller_effectif_ok(p.club, post_abrv, squad_index):
            out.append(k)
    return out


# v12.4.0 : ---- COACH FORMATEUR ----------------------------------------------------------------------------------
# Un coach Formateur (cf. formateur.py) recrute MOINS de joueurs âgés et fait confiance à son équipe B :
#   - _formateur_age_filter : écarte les candidats de plus de FORMATEUR_MAX_RECRUIT_AGE ans (repli 1 fois sur 5 si
#     plus personne ne convient : « moins », pas « jamais ») ;
#   - _academy_can_cover : l'équipe B (ou, plus tard, un centre de formation) a déjà un jeune capable de combler le
#     besoin -> le besoin est laissé à la filière avec la probabilité formateur.B_TRUST_PROB[palier].
def _formateur_age_filter(plist, candidats, club_name):
    """v12.4.0 : restreint les candidats d'un club Formateur aux profils jeunes ; renvoie [] (besoin abandonné) si aucun
    ne convient et que le tirage de repli (OLD_FALLBACK_PROB) échoue. Sans coach Formateur : liste inchangée."""
    if not formateur.is_formateur_club(club_name):
        return candidats
    jeunes = [k for k in candidats if plist[k].age <= formateur.FORMATEUR_MAX_RECRUIT_AGE]
    if jeunes:
        return jeunes
    return candidats if _random() < formateur.OLD_FALLBACK_PROB else []


def _academy_can_cover(plist, club_name, post_abrv, squad_index, post_avg):
    """v12.4.0 : True si un jeune de l'équipe B de `club_name` (futur : + centre de formation, point d'extension
    UNIQUE) peut combler un besoin à `post_abrv` : <= B_COVER_MAX_AGE ans, note >= moyenne du poste en A - marge,
    et poste joué par la tactique de A.
    v12.9.0 : le CENTRE DE FORMATION élargit le critère : un bon centre accepte des jeunes un peu plus âgés et un peu
    plus loin de la moyenne du poste (un mauvais centre, l'inverse) ; et toutes les équipes sous le club sont regardées
    (équipes B, C... et U21), pas seulement les équipes B directes."""
    if not _post_ok_for_club(club_name, post_abrv):
        return False
    # v12.9.0 : âge maximal et marge de note modulés par la note du centre de formation du club
    note_centre = academy.note_of(club_name)
    age_max = academy.cover_max_age(formateur.B_COVER_MAX_AGE, note_centre)
    marge = academy.cover_margin(formateur.B_COVER_NOTE_MARGIN, note_centre)
    seuil = (post_avg - marge) if post_avg else 0
    for b in academy.lower_teams(club_name):   # v12.9.0 : toutes les équipes sous le club (B, C... + U21), plus seulement reserve_teams.children_of
        for k in squad_index.get((b, post_abrv), []):
            q = plist[k]
            if q.age <= age_max and getattr(q, "note", 0) >= seuil:
                return True
    return False


def _pref_pool(plist, candidats):
    """10.3.7 : priorité aux joueurs déjà en envie de départ active -- si
    aucun ne joue ce poste, retombe sur la liste complète des candidats."""
    envie = [k for k in candidats if _has_envie_active(plist[k])]
    return envie if envie else candidats


def _is_espoir_groupe(player, post_avg):
    """10.4.0 : un "espoir" de groupe -- jeune (cf. AGE_ESPOIR_GROUPE) et
    déjà bien noté pour son âge, c.-à-d. pas très loin (cf.
    NOTE_ESPOIR_MARGE) de la moyenne actuelle du poste chez le club
    demandeur. Si le club demandeur n'a encore aucun titulaire noté à ce
    poste (post_avg == 0, cas rare), l'âge seul suffit à qualifier
    l'espoir."""
    if player.age > AGE_ESPOIR_GROUPE:
        return False
    if not post_avg:
        return True
    return player.note >= post_avg - NOTE_ESPOIR_MARGE


def _pref_pool_groupe(plist, candidats, club_name, post_avg):
    """10.4.0 "Football Group" : PRIORITÉ ABSOLUE (avant même _pref_pool) à
    un espoir (cf. _is_espoir_groupe) évoluant dans un club du même groupe
    multi-clubs que `club_name` -- que ce soit un satellite qui fait monter
    un jeune vers le flagship, ou l'inverse. Liste vide (l'appelant retombe
    alors sur _pref_pool) si `club_name` n'est dans aucun groupe, ou
    qu'aucun espoir de groupe ne joue ce poste."""
    membres = set(football_groups.group_members(club_name))
    if not membres:
        return []
    return [k for k in candidats if plist[k].club in membres and _is_espoir_groupe(plist[k], post_avg)]


# v12.12.0 : AJOUT
def _pref_pool_rachat(plist, candidats, club_name, post_avg):
    """v12.12.0 : candidats sur lesquels `club_name` détient une clause de rachat AVANTAGEUSE (prix de la clause < valeur
    marchande, cf. buyback.applies_to) ET dont la note reste dans NOTE_ESPOIR_MARGE de la moyenne du poste chez le club (donc
    utile, pas un simple droit exercé pour le principe). Le club exerce son droit en priorité (avant même les espoirs de
    groupe) ; vide si aucun -> le recrutement suit son cours normal."""
    return [k for k in candidats
            if buyback.applies_to(plist[k], club_name)
            and getattr(plist[k], "note", 0) >= post_avg - NOTE_ESPOIR_MARGE]


def _prix_et_taux(player, buyer_club_name=None, ctx=None):
    """(prix, taux de commission) d'un transfert. Prix : 0 pour un joueur déjà
    libre (signature libre), sinon la valeur marchande réduite du pourcentage
    "Football Group" (10.4.0) si acheteur et vendeur sont dans le même groupe,
    puis (10.10.0) ajustée par la concurrence (cf. bidding.py) si `ctx` =
    (DemandBook, n_clubs, poste) est fourni. Un transfert intra-groupe n'est
    soumis ni aux enchères ni à la commission d'agents. Taux None = défaut."""
    if player.club == "Libre":
        return 0, 0
    if buyer_club_name is None:
        return player.valeur, None
    base = football_groups.transfer_price(buyer_club_name, player.club, player.valeur)
    if football_groups.same_group(buyer_club_name, player.club):
        return base, 0
    # v13.2.0 : un transfert chez un rival coûte plus cher (cf. rivalries.transfer_price_factor)
    base = round(base * rivalries.transfer_price_factor(buyer_club_name, player.club), 2)
    # v12.12.0 : clause de rachat levée par son détenteur : prix = prix de la clause (inférieur à la valeur marchande), droit
    # contractuel donc SANS enchères (aucun rival), commission d'agents au taux d'un transfert sans concurrence
    if buyback.applies_to(player, buyer_club_name):
        return round(min(base, buyback.effective_value(player, buyer_club_name)), 2), bidding.commission_rate(0)
    if ctx is None:
        return base, None
    demand, n_clubs, post_abrv = ctx
    rivaux = demand.rivals(post_abrv, player.valeur, _index_max_normal(player.valeur, n_clubs), buyer_club_name)
    return bidding.bid_price(base, rivaux), bidding.commission_rate(rivaux)


def _cout(player, buyer_club_name=None, ctx=None):
    """Coût TOTAL pour l'acheteur = prix + commission d'agents (10.10.0) : c'est
    ce que débite economy.try_transfer, donc le filtre budgétaire des
    _choisir_* est exact."""
    prix, taux = _prix_et_taux(player, buyer_club_name, ctx)
    return round(prix + economy.commission_for(prix, taux), 2)


def _choisir_star(plist, candidats, cap, buyer_club_name=None, ctx=None):
    """Priorité 1 : le meilleur profil (note la plus haute) que le budget du
    palier permette -- un joueur déjà libre est préféré à valeur/note égale
    (aucun coût)."""
    ok = [k for k in candidats if _cout(plist[k], buyer_club_name, ctx) <= cap]
    if not ok:
        return None
    return max(ok, key=lambda k: (plist[k].note, plist[k].club == "Libre"))


def _choisir_doublure(plist, candidats, cap, post_avg, buyer_club_name=None, ctx=None):
    """Priorité 2 : un réel gain de niveau au poste (note strictement
    supérieure à la moyenne actuelle du poste), en priorisant les jeunes
    profils (cf. TIER2_AGE_CIBLE) -- une doublure d'AVENIR, pas une star."""
    ok = [k for k in candidats if _cout(plist[k], buyer_club_name, ctx) <= cap and plist[k].note > post_avg]
    if not ok:
        return None
    return max(ok, key=lambda k: (plist[k].age <= TIER2_AGE_CIBLE, plist[k].note))


def _choisir_successeur(plist, candidats, cap, veteran_idx, buyer_club_name=None, ctx=None):
    """Priorité 3 : un profil plus jeune que le vétéran remplacé, sans trop
    céder en niveau (cf. TIER3_NOTE_MARGE) -- priorité aux profils sous
    TIER3_AGE_CIBLE, puis à la meilleure note parmi eux."""
    age_veteran = plist[veteran_idx].age
    seuil_note = plist[veteran_idx].note - TIER3_NOTE_MARGE
    ok = [k for k in candidats
          if _cout(plist[k], buyer_club_name, ctx) <= cap and plist[k].age < age_veteran and plist[k].note >= seuil_note]
    if not ok:
        return None
    return min(ok, key=lambda k: (plist[k].age > TIER3_AGE_CIBLE, -plist[k].note))


def _move_in_index(squad_index, club_note_totals, k, note, old_club, new_club, post_abrv):
    lst = squad_index.get((old_club, post_abrv))
    if lst and k in lst:
        lst.remove(k)
    if new_club not in ("Retraite", "Libre", "Suspendu"):
        squad_index.setdefault((new_club, post_abrv), []).append(k)
    if note:
        if old_club in club_note_totals:
            club_note_totals[old_club][0] -= note
            club_note_totals[old_club][1] -= 1
        if new_club not in ("Retraite", "Libre", "Suspendu"):
            agg = club_note_totals.setdefault(new_club, [0, 0])
            agg[0] += note
            agg[1] += 1


def _build_demand(plist, noms_clubs, index_par_nom, squad_index, club_note_totals):
    """10.10.0 : carnet de demande AU COUP D'ENVOI du mercato -- pour chaque
    poste, les clubs qui ont un besoin (même détection que run()), avec leur
    index de standing et leur capacité d'achat (solde x fraction du palier).
    Sert à compter les rivaux d'un joueur (cf. bidding.DemandBook)."""
    book = bidding.DemandBook(family_key=reserve_teams.root_of)   # 11.0.3 : A + B = un seul rival
    for club in noms_clubs:
        solde = max(0.0, economy.get_balance(club))
        for post in _POST_LIST:
            if not _post_ok_for_club(club, post.abrv):
                continue
            motif, _extra = _detect_need(plist, club, post.abrv, squad_index, club_note_totals)
            if motif:
                book.add_need(club, index_par_nom.get(club), post.abrv,
                              solde * TIER_BUDGET_FRACTION[_RANG_PAR_MOTIF[motif]])
    return book


# ---------------------------------------------------------------------------
# Plafond d'effectif (11.0.2, cf. squad_cap.py)
# ---------------------------------------------------------------------------

def _arrive_cette_saison(p, club_name):
    """Le joueur vient de signer à `club_name` dans ce mercato : on ne le
    libère pas aussitôt (sinon un club recruterait pour rien)."""
    th = getattr(p, "transfer_history", None)
    return bool(th) and th[-1].get("vers") == club_name and th[-1].get("saison") == getattr(p, "_season_label", None)


def _choisir_a_liberer(plist, club_name, squad_index, deja_transfere):
    """Le joueur le MOINS utile que `club_name` peut libérer : uniquement à un
    poste qui dépasse STRICTEMENT l'effectif minimum verrouillé
    (match.min_squad_depth), jamais un capitaine, jamais un joueur tout juste
    arrivé. Ordre : d'abord les joueurs en Réserve, puis la plus basse valeur
    marchande (un club résilie un contrat bon marché plutôt qu'un actif), puis
    la plus basse note. None si personne n'est libérable."""
    cands = []
    for post in _POST_LIST:
        ks = squad_index.get((club_name, post.abrv), [])
        if len(ks) <= min_squad_depth(club_name, post.abrv):
            continue
        for k in ks:
            p = plist[k]
            if k in deja_transfere or getattr(p, "captain_role", None) or _arrive_cette_saison(p, club_name):
                continue
            cands.append(k)
    if not cands:
        return None
    return min(cands, key=lambda k: (getattr(plist[k], "club_status", None) != playing_time.RESERVE,
                                     plist[k].valeur, getattr(plist[k], "note", 0)))


def _liberer(plist, k, club_name, squad_index, club_note_totals, deja_transfere, best_free_transfert):
    """Résilie le contrat de plist[k] : il passe Libre (et ne sera pas réinséré
    au hasard cette saison, cf. _libre_sans_club dans players.py ; un club
    peut en revanche le recruter à l'avenir)."""
    p = plist[k]
    label = getattr(p, "_season_label", None)
    print(f"{p.name} ({p.post.abrv}, {p.valeur} M€) voit son contrat résilié par {club_name} (effectif plein)")
    print("↓↓↓")
    p.transfer_history.append({
        "saison": label, "de": club_name, "vers": "Libre", "montant": 0, "commission": 0,
        "valeur": p.valeur, "type": "Contrat résilié (surplus d'effectif)", "age": p.age,
        "motif": "surplus_effectif",
    })
    p.pc.append("Libre")
    p.club = "Libre"
    contracts.clear(p)
    p._libre_sans_club = label
    _move_in_index(squad_index, club_note_totals, k, getattr(p, "note", 0), club_name, "Libre", p.post.abrv)
    squad_cap.on_move(club_name, "Libre")
    deja_transfere.add(k)
    if best_free_transfert is not None:
        best_free_transfert.append((p.valeur, p.name, "Libre", club_name, "surplus_effectif"))


def _faire_de_la_place(plist, club_name, squad_index, club_note_totals, deja_transfere, best_free_transfert):
    """True si `club_name` a de la place pour un joueur de plus (en libérant
    au besoin le moins utile de son effectif)."""
    if not squad_cap.is_full(club_name):
        return True
    k = _choisir_a_liberer(plist, club_name, squad_index, deja_transfere)
    if k is None:
        return False
    _liberer(plist, k, club_name, squad_index, club_note_totals, deja_transfere, best_free_transfert)
    return True


def _ramener_au_plafond(plist, squad_index, club_note_totals, deja_transfere, best_free_transfert):
    """Début de mercato : un club déjà au-dessus du plafond (base de départ,
    partie chargée) est ramené à SQUAD_MAX. Renvoie le nombre de libérés."""
    n = 0
    for club_name in [cl for cl, v in list(squad_cap._counts.items()) if v > squad_cap.SQUAD_MAX]:
        while squad_cap.count(club_name) > squad_cap.SQUAD_MAX:
            k = _choisir_a_liberer(plist, club_name, squad_index, deja_transfere)
            if k is None:
                break
            _liberer(plist, k, club_name, squad_index, club_note_totals, deja_transfere, best_free_transfert)
            n += 1
    return n


def _executer(plist, k, club_name, club_list, best_transfert, motif, index_par_nom, squad_index,
               club_note_totals, post_abrv, deja_transfere, ctx=None, best_free_transfert=None):
    player = plist[k]
    club_avant = player.club
    idx_dest = index_par_nom.get(club_name)
    if idx_dest is None:
        return False
    type_ = 1 if club_avant == "Libre" else 3
    # v12.12.0 : lève-t-on une clause de rachat ? (à tester AVANT le transfert, qui consomme la clause)
    if type_ == 3 and buyback.applies_to(player, club_name):
        motif = MOTIF_RACHAT
    prix, taux = _prix_et_taux(player, club_name, ctx) if type_ == 3 else (0, 0)   # 10.10.0 : prix enchéri + commission
    _match_transfert(player, idx_dest, type_, club_list, motif,
                     prix_final=prix if type_ == 3 else None,
                     commission_rate=taux)   # 10.9.0 : motif tracé dans transfer_history
    if player.club != club_name or player.club == club_avant:
        # Transfert payant refusé faute de fonds (cf. economy.try_transfer) :
        # ne devrait normalement jamais arriver ici (cible déjà filtrée par
        # `cap` <= solde), filet de sécurité au cas où le solde aurait
        # bougé entre le calcul de `cap` et l'exécution.
        return False
    _move_in_index(squad_index, club_note_totals, k, getattr(player, "note", 0), club_avant, player.club, post_abrv)
    deja_transfere.add(k)
    if type_ == 1 and best_free_transfert is not None:
        # 10.11.0 : une signature libre (dont les joueurs libérés en fin de
        # contrat, cf. players.contract_expiry_phase) va dans le classement des
        # transferts LIBRES, avec l'ancien club comme origine s'il vient d'être libéré.
        origine = getattr(player, "_fin_contrat_de", None) if club_avant == "Libre" else None
        best_free_transfert.append((player.valeur, player.name, player.club, origine or club_avant, motif))
    elif player.valeur > _SEUIL_BEST_TRANSFERT:
        # 10.10.0 : le classement affiche le prix RÉELLEMENT payé (surenchère incluse)
        best_transfert.append((prix if type_ == 3 else player.valeur, player.name, player.club, club_avant, motif))
    return True


def run(plist, club_list, best_transfert, best_free_transfert=None):
    """Point d'entrée (10.3.7 "Demandes des Clubs") -- à appeler UNE FOIS par
    saison, APRÈS que club.mercato() ait crédité le revenu de la saison à
    chaque club (cf. economy) et AVANT players.player_saison() (dont le
    tirage aléatoire / les envies de joueurs restent inchangés, et
    s'appliquent ENSUITE à l'effectif qui ressort d'ici -- cf. run_simulation.py).

    Renvoie best_transfert (muté en place, comme le fait déjà tout le reste
    du moteur pour cette liste)."""
    squad_index = _build_squad_index(plist)
    post_pool = _build_post_pool(plist)
    club_note_totals = _build_club_note_totals(plist, squad_index)
    index_par_nom = {c.nom: i for i, c in enumerate(club_list) if getattr(c, "nom", None)}
    n_clubs = len(club_list)
    deja_transfere = set()

    # 11.0.2 : plafond d'effectif (cf. squad_cap.py)
    squad_cap.rebuild(plist)
    _stats_avant = squad_cap.snapshot()
    n_liberes = _ramener_au_plafond(plist, squad_index, club_note_totals, deja_transfere, best_free_transfert)

    noms_clubs = {c.nom for c in club_list if getattr(c, "nom", None)}
    # 11.0.3 : A et B partagent le même solde -> à solde égal l'équipe première passe AVANT son équipe 2
    clubs_par_richesse = sorted(noms_clubs, key=lambda nom: (-economy.get_balance(nom), economy.is_shared_account(nom)))
    # 10.10.0 : carnet de demande figé au coup d'envoi (enchères, cf. bidding.py)
    demande = _build_demand(plist, noms_clubs, index_par_nom, squad_index, club_note_totals)

    for club_name in clubs_par_richesse:
        idx_acheteur = index_par_nom.get(club_name)
        besoins = []
        for post in _POST_LIST:
            if not _post_ok_for_club(club_name, post.abrv):
                # 10.3.8 : la tactique actuelle de ce club ne joue tout
                # simplement pas ce poste -- aucun besoin possible ici,
                # quel que soit l'effectif (recruter à un poste que le
                # coach ne fait jamais jouer n'aurait aucun sens).
                continue
            motif, extra = _detect_need(plist, club_name, post.abrv, squad_index, club_note_totals)
            if motif:
                besoins.append((_RANG_PAR_MOTIF[motif], post.abrv, motif, extra))
        besoins.sort(key=lambda b: b[0])

        for rang, post_abrv, motif, extra in besoins:
            if motif == MOTIF_SUCCESSION and (extra is None or plist[extra].club != club_name):
                # Le vétéran ciblé a déjà quitté le club plus tôt dans cette
                # même passe (approché par un autre club plus riche, traité
                # avant celui-ci) : le besoin n'a plus lieu d'être cette
                # saison, il sera réévalué la saison prochaine.
                continue

            solde = economy.get_balance(club_name)
            cap = max(0.0, solde) * TIER_BUDGET_FRACTION[rang]

            post_avg = _moyenne_notes(plist, squad_index.get((club_name, post_abrv), []))
            # v12.4.0 : coach Formateur -> fait confiance à son équipe B / centre de formation quand elle peut combler le besoin
            # v12.9.0 : la probabilité dépend de la note du centre de formation ; un club SANS coach Formateur peut aussi faire
            # confiance à son équipe la plus basse, mais seulement avec un très bon centre (cf. academy.cover_trust)
            _confiance = academy.cover_trust(formateur.B_TRUST_PROB.get(rang, 0), academy.note_of(club_name),
                                             formateur.is_formateur_club(club_name))
            if (_confiance > 0
                    and _academy_can_cover(plist, club_name, post_abrv, squad_index, post_avg)
                    and _random() < _confiance):
                continue
            candidats_bruts = _candidats(plist, post_abrv, club_name, post_pool, squad_index,
                                          deja_transfere, idx_acheteur, n_clubs)
            # v12.4.0 : coach Formateur -> moins de recrues âgées
            candidats_bruts = _formateur_age_filter(plist, candidats_bruts, club_name)
            if not candidats_bruts:
                continue
            # 10.4.0 "Football Group" : priorité ABSOLUE à un espoir d'un
            # club du même groupe multi-clubs avant même les joueurs déjà en
            # envie de départ (_pref_pool) -- cf. doc de _pref_pool_groupe.
            # v12.12.0 : un club qui détient une clause de rachat avantageuse sur un candidat utile l'exerce en priorité
            candidats = _pref_pool_rachat(plist, candidats_bruts, club_name, post_avg)
            if not candidats:
                candidats = _pref_pool_groupe(plist, candidats_bruts, club_name, post_avg)
            if not candidats:
                candidats = _pref_pool(plist, candidats_bruts)

            ctx = (demande, n_clubs, post_abrv)   # 10.10.0 : prix = valeur ajustée par la concurrence
            if motif == MOTIF_NOUVELLE_STAR:
                cible = _choisir_star(plist, candidats, cap, club_name, ctx)
            elif motif == MOTIF_DOUBLURE_AVENIR:
                cible = _choisir_doublure(plist, candidats, cap, post_avg, club_name, ctx)
            else:
                cible = _choisir_successeur(plist, candidats, cap, extra, club_name, ctx)

            if cible is None:
                continue
            # 11.0.2 : club plein -> libère d'abord son joueur le moins utile
            # (sinon pas de recrutement). Un joueur libéré ne peut pas être la cible.
            if squad_cap.is_full(club_name):
                if not _faire_de_la_place(plist, club_name, squad_index, club_note_totals,
                                          deja_transfere, best_free_transfert):
                    continue
                n_liberes += 1
            _executer(plist, cible, club_name, club_list, best_transfert, motif,
                      index_par_nom, squad_index, club_note_totals, post_abrv, deja_transfere, ctx,
                      best_free_transfert=best_free_transfert)

    squad_cap.rebuild(plist)
    squad_cap.record_stats(getattr(plist[0], "_season_label", "?") if plist else "?",
                           _stats_avant, squad_cap.snapshot(), n_liberes)
    return best_transfert
