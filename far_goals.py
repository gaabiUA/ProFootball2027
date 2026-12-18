# -*- coding: utf-8 -*-
# v13.5.11 : NOUVEAU MODULE -- « But le plus lointain » : registres all-time, badges joueur et buts de la saison.
#
# Jumeau de fast_goals.py (« But le plus rapide ») : même organisation, même vocabulaire, mais le critère n'est plus la minute du but
# (le plus petit gagne) c'est la DISTANCE DE TIR en mètres (la plus grande gagne). Quatre registres plats, un par PORTÉE, contenant une
# entrée FarGoals par équipe / compétition déjà créditée au moins une fois, retrouvée par son `.nom` :
#   - club_far_goals        : un club                        (ex : « Real Madrid »)
#   - nation_far_goals      : une sélection A                (ex : « France »)
#   - u21_far_goals         : une sélection U21              (ex : « France U21 »)
#   - competition_far_goals : une compétition ou un championnat, tous clubs / nations confondus (ex : « Ligue des Champions »,
#                             « Premier League (Angleterre) » : les matchs « Championnat » sont rattachés à leur championnat de D1,
#                             cf. league_resolver)
# Chaque entrée garde le classement des TOP_KEEP buts les plus lointains de son histoire ; le n°1 est le RECORD, et son auteur porte le
# BADGE « but le plus lointain » de cette équipe / compétition (cf. badges_of). Les registres sont de simples listes globales de
# run_simulation.py : checkpointées automatiquement par season_state.py, comme club_fast_goals.
#
# La distance vient de match_anim.shot_profile (13.5.11) : déterministe (graine = match + minute + nature + joueur), donc IDENTIQUE à celle
# affichée dans la timeline de la fiche de match. La nature du but (penalty / coup franc direct) vient de match_moments.goal_flags_quick :
# mêmes tirages que la fiche. Les PENALTYS (toujours 11 m) ne sont jamais crédités.
# Égalité de distance : le premier à avoir atteint le record le garde (comparaison stricte), comme les autres records du jeu.
import fast_goals
import match_anim
import match_moments

TOP_KEEP = 10          # nombre de buts conservés par entrée (l'affichage en montre 5)
SCOPES = ("club", "nation", "u21", "competition")
SCOPE_LABELS = dict(fast_goals.SCOPE_LABELS)
_NON_TEAM_NAMES = fast_goals._NON_TEAM_NAMES
_BADGE_ICON = "🎯"


# v13.5.11
class FarGoals:
    """v13.5.11 : classement all-time des buts les plus lointains d'une équipe ou d'une compétition."""

    # v13.5.11
    def __init__(self, nom, scope):
        self.nom = nom
        self.scope = scope
        # [{"distance","type","minute","joueur","equipe","adversaire","competition","saison","match_id","terrain"}], du plus loin au moins loin
        self.buts = []
        # v13.5.11 : anciens détenteurs du record : [{"joueur","distance","saison","fin"}] (fin = saison où le record est tombé)
        self.anciens = []

    # -- état ---------------------------------------------------------------------------------------------------------
    # v13.5.11
    def record(self):
        """Le but le plus lointain (dict) ou None."""
        return self.buts[0] if self.buts else None

    # v13.5.11
    def detenteur(self):
        r = self.record()
        return r["joueur"] if r else None

    # -- crédit -------------------------------------------------------------------------------------------------------
    # v13.5.11
    def credit(self, but):
        """Ajoute un but (dict, cf. plus haut). Renvoie True si c'est un NOUVEAU RECORD (strictement plus loin que le n°1).
        Un même (match, joueur, minute) n'est jamais compté deux fois."""
        dist = but.get("distance")
        if dist is None or not but.get("joueur"):
            return False
        cle = (but.get("match_id"), but.get("joueur"), but.get("minute"))
        for b in self.buts:
            if (b.get("match_id"), b.get("joueur"), b.get("minute")) == cle:
                return False
        ancien = self.record()
        # insertion APRÈS les buts de même distance : le premier arrivé reste devant
        i = 0
        while i < len(self.buts) and self.buts[i]["distance"] >= dist:
            i += 1
        self.buts.insert(i, dict(but))
        del self.buts[TOP_KEEP:]
        nouveau = self.record()
        if i == 0 and nouveau is not None and nouveau.get("match_id") == but.get("match_id") and nouveau is not ancien:
            if ancien is not None and ancien["joueur"] != nouveau["joueur"]:
                self.anciens.append({"joueur": ancien["joueur"], "distance": ancien["distance"], "saison": ancien.get("saison"),
                                     "fin": but.get("saison")})
            return True
        return False

    # -- lecture ------------------------------------------------------------------------------------------------------
    # v13.5.11
    def classement(self, n=5):
        """Les n buts les plus lointains, du plus loin au moins loin."""
        return list(self.buts[:n])

    # v13.5.11
    def rang(self, joueur, n=5):
        """(rang 1-based, distance) du MEILLEUR but de `joueur` dans le top `n`, ou None."""
        for i, b in enumerate(self.buts[:n]):
            if b["joueur"] == joueur:
                return i + 1, b["distance"]
        return None


# -- registres ---------------------------------------------------------------------------------------------------------
# v13.5.11
def get_far_goals(registre, nom):
    """Retrouve l'entrée FarGoals de `nom` dans `registre` (liste plate), ou None."""
    for entry in registre or []:
        if entry.nom == nom:
            return entry
    return None


# v13.5.11
def _entry(registre, nom, scope):
    e = get_far_goals(registre, nom)
    if e is None:
        e = FarGoals(nom, scope)
        registre.append(e)
    return e


# v13.5.11
def credit_far_goal(registre, nom, but, scope):
    """Crédite `but` à l'entrée `nom` de `registre` (créée si besoin). Ignore pseudo-équipes et registre absent.
    Renvoie True si c'est un nouveau record pour cette entrée."""
    if registre is None or not nom or nom in _NON_TEAM_NAMES:
        return False
    return _entry(registre, nom, scope).credit(but)


# v13.5.11 : entrée d'un registre (fast_goals OU far_goals : les deux portent `.nom`) pour une compétition de competition_history.COMPETITIONS.
# Les coupes sont enregistrées sous le nom de base de l'étiquette de match (« Ligue des Champions »), qui peut différer du titre de la
# fiche (« Supercoupe d'Europe (UEFA Super Cup) » / « Ligue des Nations (UEFA) » vs « UEFA Nations League ») : on essaie le titre puis
# l'étiquette « event ». Un championnat est enregistré sous son titre de fiche (« Premier League (Angleterre) »).
def find_competition_entry(registre, comp):
    if not comp:
        return None
    for nom in (comp.get("title"), comp.get("event")):
        if nom and nom != "Championnat":
            for e in registre or []:
                if getattr(e, "nom", None) == nom:
                    return e
    return None


# -- rattachement des matchs « Championnat » à leur championnat -----------------------------------------------------------
# v13.5.11 : TOUS les championnats du monde (toutes divisions) portent l'étiquette « Championnat » : sans rattachement, un record de
#            « compétition » serait un record du monde entier. Même méthode que competition_history (_champ_team_map) : une équipe de
#            division 1 d'un championnat cette saison-là rattache le match à ce championnat. Les divisions inférieures n'ont pas de fiche
#            compétition : leurs buts ne comptent pas pour une compétition (mais comptent toujours pour le club).
def league_resolver(champ_team_map, comp_by_key):
    """-> fonction (fiche de match, nom de compétition) -> nom de compétition à créditer (ou None).
    champ_team_map : {équipe: clé « champ_xx »} (competition_history._champ_team_map(contexte de saison)) ;
    comp_by_key    : competition_history.COMP_BY_KEY."""
    def _resolve(sheet, comp):
        if comp != "Championnat":
            return comp
        for side in (sheet.get("home"), sheet.get("away")):
            key = (champ_team_map or {}).get((side or {}).get("name"))
            if key and key in comp_by_key:
                return comp_by_key[key]["title"]
        return None
    return _resolve


# -- profil d'un but -----------------------------------------------------------------------------------------------------
# v13.5.11
def goal_profile(sheet, flags, side_idx, g):
    """Profil du but `g` (dict de match_sheet.get : "scorer", "minute", "assist") de la fiche `sheet`, marqué par le côté `side_idx`
    (0 domicile, 1 extérieur) : {"kind": "goal"/"fk"/"pen", "an": type d'animation, "d": distance en mètres} -- EXACTEMENT celui que la
    timeline de la fiche affiche (match_sheet._timeline_html). None si le but n'a pas de buteur suivi ou pas de minute."""
    if g.get("scorer") is None or g.get("minute") is None:
        return None
    f = (flags or {}).get((side_idx, g["minute"])) or {}
    kind = "pen" if f.get("pen") else ("fk" if f.get("fk") else "goal")
    pr = match_anim.shot_profile(sheet["id"], kind, g["minute"], side_idx, g["scorer"], g.get("assist"), gks=bool(g.get("gks")), gka=bool(g.get("gka")), pp=g.get("pp"), ap=g.get("ap"))   # v13.6.5 : gardien buteur / passeur ; v13.6.6 : postes
    out = {"kind": kind}
    out.update(pr)
    return out


# v13.5.11 : libellé du type de but (« Frappe de loin », « Coup franc direct »...)
def type_label(an):
    return match_anim.ANIM_TYPES.get(an, "")


# v13.5.11 : tous les buts « jouables » d'une fiche de match : [(côté, but, profil)] (penaltys et buts sans buteur suivi exclus)
def _sheet_goals(sheet, with_penalties=False):
    flags = match_moments.goal_flags_quick(sheet)
    out = []
    for i, side in enumerate((sheet["home"], sheet["away"])):
        for g in side["goals"]:
            pr = goal_profile(sheet, flags, i, g)
            if pr is None or (pr["kind"] == "pen" and not with_penalties):
                continue
            out.append((i, g, pr))
    return out


# -- crédit d'une saison -----------------------------------------------------------------------------------------------
# v13.5.11
def credit_season(registres, index, saison, real_clubs=None, comp_resolver=None):
    """v13.5.11 : crédite les buts de la saison dans les quatre registres.

    registres     : {"club": [...], "nation": [...], "u21": [...], "competition": [...]} (listes plates, mutées en place) ;
    index         : match_sheet.build_index({"club": ..., "nation": ..., "u21": ...}) de la saison ;
    saison        : libellé « 2026/2027 » ;
    real_clubs    : ensemble des noms de clubs « réels » (les clubs U21 ne créditent pas le registre des clubs) ; None = tous ;
    comp_resolver : cf. league_resolver (rattache « Championnat » à son championnat) ; None = « Championnat » ignoré.

    Même parcours que fast_goals.credit_season : chaque match n'est lu qu'une fois, trié par match_id (ordre chronologique réel) pour que
    « le premier à atteindre le record le garde » soit vrai d'une saison à l'autre ET à l'intérieur d'une saison.
    Renvoie la liste des NOUVEAUX RECORDS de la saison [{"scope","nom","joueur","distance","ancien"}] (pour le journal de saison)."""
    import match_sheet
    nouveaux = []
    if not index or not registres:
        return nouveaux
    for mid in sorted(index["raw"]):
        scope_match = index["raw"][mid]["scope"]            # "club" / "nation" / "u21"
        sheet = match_sheet.get(index, mid)
        if sheet is None:
            continue
        comp = fast_goals.competition_name(sheet.get("competition"))
        if comp == "Championnat" or comp_resolver is not None:
            comp = comp_resolver(sheet, comp) if comp_resolver is not None else None
        sides = ((sheet["home"], sheet["away"], "domicile"), (sheet["away"], sheet["home"], "exterieur"))
        for side_idx, g, pr in _sheet_goals(sheet):
            side, other, terrain = sides[side_idx]
            if sheet.get("neutral"):
                terrain = "neutre"
            if side.get("name") is None:
                continue
            but = {"distance": pr["d"], "type": pr["an"], "minute": g["minute"], "joueur": g["scorer"], "equipe": side["name"],
                   "adversaire": other.get("name"), "competition": sheet.get("competition"), "saison": saison, "match_id": mid,
                   "terrain": terrain}
            # équipe : club / sélection A / sélection U21 selon la portée du match
            if scope_match == "club" and (real_clubs is None or side["name"] in real_clubs):
                cible, nom = registres.get("club"), side["name"]
            elif scope_match == "nation":
                cible, nom = registres.get("nation"), side["name"]
            elif scope_match == "u21":
                cible, nom = registres.get("u21"), side["name"]
            else:
                cible, nom = None, None
            if cible is not None and credit_far_goal(cible, nom, but, scope_match):
                e = get_far_goals(cible, nom)
                nouveaux.append({"scope": scope_match, "nom": nom, "joueur": g["scorer"], "distance": pr["d"],
                                 "ancien": e.anciens[-1]["joueur"] if e.anciens else None})
            # compétition (tous clubs / nations confondus)
            if comp and registres.get("competition") is not None:
                if credit_far_goal(registres["competition"], comp, but, "competition"):
                    e = get_far_goals(registres["competition"], comp)
                    nouveaux.append({"scope": "competition", "nom": comp, "joueur": g["scorer"], "distance": pr["d"],
                                     "ancien": e.anciens[-1]["joueur"] if e.anciens else None})
    return nouveaux


# -- buts de la saison (blocs « Meilleurs matchs » du résumé de saison) --------------------------------------------------------
# v13.5.11
def season_goals(index, with_penalties=True):
    """v13.5.11 : TOUS les buts de la saison (clubs, sélections A et U21) relus dans les fiches de match :
    [{"minute","joueur","equipe","adversaire","competition","tour","match_id","terrain","distance","type","kind","scope"}].
    Même source que les registres (mêmes minutes, mêmes distances que la fiche). Les buts sans buteur suivi sont ignorés."""
    import match_sheet
    out = []
    if not index:
        return out
    for mid in sorted(index["raw"]):
        sheet = match_sheet.get(index, mid)
        if sheet is None:
            continue
        sides = ((sheet["home"], sheet["away"], "domicile"), (sheet["away"], sheet["home"], "exterieur"))
        for side_idx, g, pr in _sheet_goals(sheet, with_penalties=with_penalties):
            side, other, terrain = sides[side_idx]
            if side.get("name") is None or side["name"] in _NON_TEAM_NAMES:
                continue
            out.append({"minute": g["minute"], "joueur": g["scorer"], "equipe": side["name"], "adversaire": other.get("name"),
                        "competition": sheet.get("competition"), "tour": sheet.get("tour"), "match_id": mid,
                        "terrain": "neutre" if sheet.get("neutral") else terrain, "distance": pr["d"], "type": pr["an"],
                        "kind": pr["kind"], "scope": index["raw"][mid]["scope"]})
    return out


# v13.5.11 : les n buts les PLUS RAPIDES de la saison (égalité : le plus ancien d'abord, ordre des match_id)
def season_fastest(goals, n=10):
    return sorted(goals, key=lambda b: (b["minute"], b["match_id"]))[:n]


# v13.5.11 : les n buts les PLUS LOINTAINS de la saison (penaltys exclus : toujours 11 m ; égalité : le plus ancien d'abord)
def season_farthest(goals, n=10):
    return sorted((b for b in goals if b.get("kind") != "pen"), key=lambda b: (-b["distance"], b["match_id"]))[:n]


# -- badges ------------------------------------------------------------------------------------------------------------
# v13.5.11
def badges_of(joueur, registres):
    """v13.5.11 : badges « but le plus lointain » ACTUELS d'un joueur (ceux dont il détient le record aujourd'hui), lus directement dans
    les registres (rien n'est stocké sur le joueur : pas d'état à resynchroniser, compatible avec les anciennes sauvegardes).
    -> [{"scope","nom","distance","type","saison","adversaire","competition","match_id","equipe"}], triés (compétition, nation, U21, club)."""
    out = []
    for scope in SCOPES:
        for e in (registres or {}).get(scope) or []:
            r = e.record()
            if r is not None and r["joueur"] == joueur:
                out.append({"scope": scope, "nom": e.nom, "distance": r["distance"], "type": r.get("type"), "saison": r.get("saison"),
                            "adversaire": r.get("adversaire"), "competition": r.get("competition"),
                            "match_id": r.get("match_id"), "equipe": r.get("equipe")})
    order = {"competition": 0, "nation": 1, "u21": 2, "club": 3}
    out.sort(key=lambda b: (order.get(b["scope"], 9), -b["distance"], b["nom"]))
    return out


# v13.5.11
def appearances_of(joueur, registres, n=5):
    """v13.5.11 : présences d'un joueur dans les TOP `n` (record compris) des entrées de chaque registre :
    [{"scope","nom","rang","distance","type","saison","adversaire","competition","match_id","equipe"}], rang 1 d'abord."""
    out = []
    for scope in SCOPES:
        for e in (registres or {}).get(scope) or []:
            for i, b in enumerate(e.buts[:n]):
                if b["joueur"] == joueur:
                    out.append({"scope": scope, "nom": e.nom, "rang": i + 1, "distance": b["distance"], "type": b.get("type"),
                                "saison": b.get("saison"), "adversaire": b.get("adversaire"), "competition": b.get("competition"),
                                "match_id": b.get("match_id"), "equipe": b.get("equipe")})
                    break    # un joueur n'apparaît qu'une fois par entrée : son meilleur but
    order = {"competition": 0, "nation": 1, "u21": 2, "club": 3}
    out.sort(key=lambda a: (a["rang"], order.get(a["scope"], 9), -a["distance"], a["nom"]))
    return out


# v13.5.11
def badge_label(b):
    """Libellé court d'un badge : « 🎯 But le plus lointain du club — Real Madrid (34 m) »."""
    quoi = {"club": "du club", "nation": "de la sélection", "u21": "de la sélection U21", "competition": "de la compétition"}[b["scope"]]
    return f"{_BADGE_ICON} But le plus lointain {quoi} — {b['nom']} ({b['distance']} m)"


# v13.5.11
def badge_icon():
    return _BADGE_ICON
