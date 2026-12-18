# -*- coding: utf-8 -*-
# v13.5.5 : NOUVEAU MODULE -- « But le plus rapide » : registres all-time et badges joueur.
#
# Principe (même esprit que le Top 5 Buteurs / Passeurs de match.py) : quatre registres plats, un par PORTÉE, contenant une
# entrée FastGoals par équipe / compétition déjà créditée au moins une fois, retrouvée par son `.nom` :
#   - club_fast_goals        : un club                        (ex : « Real Madrid »)
#   - nation_fast_goals      : une sélection A                (ex : « France »)
#   - u21_fast_goals         : une sélection U21              (ex : « France U21 »)
#   - competition_fast_goals : une compétition, tous clubs / nations confondus (ex : « Ligue des Champions »)
# Chaque entrée garde le classement des TOP_KEEP buts les plus rapides de son histoire ; le n°1 est le RECORD, et son auteur
# porte le BADGE « but le plus rapide » de cette équipe / compétition (cf. badges_of). Les registres sont de simples listes
# globales de run_simulation.py : checkpointées automatiquement par season_state.py, comme club_top_scorers.
#
# Les minutes de but viennent de la fiche de match (match_sheet.get : mêmes minutes que celles affichées sur la fiche du match).
# Égalité de minute : le premier à avoir atteint le record le garde (comparaison stricte), comme les autres records du jeu.

TOP_KEEP = 10          # nombre de buts conservés par entrée (l'affichage en montre 5)
SCOPES = ("club", "nation", "u21", "competition")
SCOPE_LABELS = {
    "club": "Club", "nation": "Sélection A", "u21": "Sélection U21", "competition": "Compétition",
}
# v13.5.5 : pseudo-équipes jamais créditées (même liste que match._NON_CLUB_TOP_SCORER_NAMES)
_NON_TEAM_NAMES = {"Libre", "Retraite", "Suspendu", "Not_Selected", "Free", "Sans club"}
_BADGE_ICON = "⚡"


# v13.5.5
class FastGoals:
    """v13.5.5 : classement all-time des buts les plus rapides d'une équipe ou d'une compétition."""

    # v13.5.5
    def __init__(self, nom, scope):
        self.nom = nom
        self.scope = scope
        # [{"minute","joueur","equipe","adversaire","competition","saison","match_id","terrain"}], du plus rapide au moins rapide
        self.buts = []
        # v13.5.5 : anciens détenteurs du record : [{"joueur","minute","saison","fin"}] (fin = saison où le record est tombé)
        self.anciens = []

    # -- état ---------------------------------------------------------------------------------------------------------
    # v13.5.5
    def record(self):
        """Le but le plus rapide (dict) ou None."""
        return self.buts[0] if self.buts else None

    # v13.5.5
    def detenteur(self):
        r = self.record()
        return r["joueur"] if r else None

    # -- crédit -------------------------------------------------------------------------------------------------------
    # v13.5.5
    def credit(self, but):
        """Ajoute un but (dict, cf. plus haut). Renvoie True si c'est un NOUVEAU RECORD (strictement plus rapide que le n°1).
        Un même (match, joueur, minute) n'est jamais compté deux fois."""
        minute = but.get("minute")
        if minute is None or not but.get("joueur"):
            return False
        cle = (but.get("match_id"), but.get("joueur"), minute)
        for b in self.buts:
            if (b.get("match_id"), b.get("joueur"), b.get("minute")) == cle:
                return False
        ancien = self.record()
        # insertion APRÈS les buts de même minute : le premier arrivé reste devant
        i = 0
        while i < len(self.buts) and self.buts[i]["minute"] <= minute:
            i += 1
        self.buts.insert(i, dict(but))
        del self.buts[TOP_KEEP:]
        nouveau = self.record()
        if i == 0 and nouveau is not None and nouveau.get("match_id") == but.get("match_id") and nouveau is not ancien:
            if ancien is not None and ancien["joueur"] != nouveau["joueur"]:
                self.anciens.append({"joueur": ancien["joueur"], "minute": ancien["minute"], "saison": ancien.get("saison"),
                                     "fin": but.get("saison")})
            return True
        return False

    # -- lecture ------------------------------------------------------------------------------------------------------
    # v13.5.5
    def classement(self, n=5):
        """Les n buts les plus rapides, du plus rapide au moins rapide."""
        return list(self.buts[:n])

    # v13.5.5
    def rang(self, joueur, n=5):
        """(rang 1-based, minute) du MEILLEUR but de `joueur` dans le top `n`, ou None."""
        for i, b in enumerate(self.buts[:n]):
            if b["joueur"] == joueur:
                return i + 1, b["minute"]
        return None


# -- registres ---------------------------------------------------------------------------------------------------------
# v13.5.5
def get_fast_goals(registre, nom):
    """Retrouve l'entrée FastGoals de `nom` dans `registre` (liste plate), ou None."""
    for entry in registre or []:
        if entry.nom == nom:
            return entry
    return None


# v13.5.5
def _entry(registre, nom, scope):
    e = get_fast_goals(registre, nom)
    if e is None:
        e = FastGoals(nom, scope)
        registre.append(e)
    return e


# v13.5.5
def credit_fast_goal(registre, nom, but, scope):
    """Crédite `but` à l'entrée `nom` de `registre` (créée si besoin). Ignore pseudo-équipes et registre absent.
    Renvoie True si c'est un nouveau record pour cette entrée."""
    if registre is None or not nom or nom in _NON_TEAM_NAMES:
        return False
    return _entry(registre, nom, scope).credit(but)


# -- libellés de compétition --------------------------------------------------------------------------------------------
# v13.5.5
def competition_name(label):
    """v13.5.5 : « Ligue des Champions - Finale » -> « Ligue des Champions » ; « Euro - Qualifications » -> « Euro (qualifications) ».
    Les amicaux ne comptent pour aucune compétition (None)."""
    c = str(label or "").strip()
    if not c or "Amical" in c:
        return None
    qualif = "Qualifications" in c
    base = c.split(" - ")[0].strip()
    return f"{base} (qualifications)" if qualif else base


# -- crédit d'une saison -----------------------------------------------------------------------------------------------
# v13.5.5
def u21_events_from_summary(summary):
    """{« France U21 »: [événements de match]} d'après le résumé de la saison des sélections U21 (u21_nations.play_season)."""
    out = {}
    for c in (summary or {}).get("competitions") or []:
        for nation, matches in (c.get("match_events") or {}).items():
            out.setdefault(f"{nation} U21", []).extend(matches or [])
    return out


# v13.5.5
# v13.5.11 : + comp_resolver (far_goals.league_resolver) : rattache les matchs « Championnat » à leur championnat de D1 (sinon un seul
#            registre « Championnat » mélangerait toutes les ligues du monde) ; None = comportement d'avant
def credit_season(registres, index, saison, real_clubs=None, comp_resolver=None):
    """v13.5.5 : crédite les buts de la saison dans les quatre registres.

    registres  : {"club": [...], "nation": [...], "u21": [...], "competition": [...]} (listes plates, mutées en place) ;
    index      : match_sheet.build_index({"club": ..., "nation": ..., "u21": ...}) de la saison ;
    saison     : libellé « 2026/2027 » ;
    real_clubs : ensemble des noms de clubs « réels » (les clubs U21 ne créditent pas le registre des clubs) ; None = tous.

    Chaque match n'est lu qu'une fois (index["raw"] : un match_id, deux vues). Triés par match_id (ordre chronologique réel) pour
    que « le premier à atteindre le record le garde » soit vrai d'une saison à l'autre ET à l'intérieur d'une saison.
    Renvoie la liste des NOUVEAUX RECORDS de la saison [{"scope","nom","joueur","minute","ancien"}] (pour le journal de saison)."""
    import match_sheet
    nouveaux = []
    if not index or not registres:
        return nouveaux
    for mid in sorted(index["raw"]):
        scope_match = index["raw"][mid]["scope"]            # "club" / "nation" / "u21"
        sheet = match_sheet.get(index, mid)
        if sheet is None:
            continue
        comp = competition_name(sheet.get("competition"))
        # v13.5.11 : « Championnat » -> « Premier League (Angleterre) » etc. (None si division inférieure : ne compte que pour le club)
        if comp_resolver is not None:
            comp = comp_resolver(sheet, comp)
        sides = ((sheet["home"], sheet["away"], "domicile"), (sheet["away"], sheet["home"], "exterieur"))
        for side, other, terrain in sides:
            if sheet.get("neutral"):
                terrain = "neutre"
            if side.get("name") is None:
                continue
            for g in side["goals"]:
                if g.get("scorer") is None or g.get("minute") is None:
                    continue    # but d'un joueur non suivi : pas de badge possible
                but = {"minute": g["minute"], "joueur": g["scorer"], "equipe": side["name"], "adversaire": other.get("name"),
                       "competition": sheet.get("competition"), "saison": saison, "match_id": mid, "terrain": terrain}
                # équipe : club / sélection A / sélection U21 selon la portée du match
                if scope_match == "club" and (real_clubs is None or side["name"] in real_clubs):
                    cible, nom = registres.get("club"), side["name"]
                elif scope_match == "nation":
                    cible, nom = registres.get("nation"), side["name"]
                elif scope_match == "u21":
                    cible, nom = registres.get("u21"), side["name"]
                else:
                    cible, nom = None, None
                if cible is not None and credit_fast_goal(cible, nom, but, scope_match if scope_match != "club" else "club"):
                    e = get_fast_goals(cible, nom)
                    nouveaux.append({"scope": scope_match, "nom": nom, "joueur": g["scorer"], "minute": g["minute"],
                                     "ancien": e.anciens[-1]["joueur"] if e.anciens else None})
                # compétition (tous clubs / nations confondus)
                if comp and registres.get("competition") is not None:
                    if credit_fast_goal(registres["competition"], comp, but, "competition"):
                        e = get_fast_goals(registres["competition"], comp)
                        nouveaux.append({"scope": "competition", "nom": comp, "joueur": g["scorer"], "minute": g["minute"],
                                         "ancien": e.anciens[-1]["joueur"] if e.anciens else None})
    return nouveaux


# -- badges ------------------------------------------------------------------------------------------------------------
# v13.5.5
def badges_of(joueur, registres):
    """v13.5.5 : badges « but le plus rapide » ACTUELS d'un joueur (ceux dont il détient le record aujourd'hui), lus directement
    dans les registres (rien n'est stocké sur le joueur : pas d'état à resynchroniser, compatible avec les anciennes sauvegardes).
    -> [{"scope","nom","minute","saison","adversaire","competition","match_id","equipe"}], triés (compétition, nation, club)."""
    out = []
    for scope in SCOPES:
        for e in (registres or {}).get(scope) or []:
            r = e.record()
            if r is not None and r["joueur"] == joueur:
                out.append({"scope": scope, "nom": e.nom, "minute": r["minute"], "saison": r.get("saison"),
                            "adversaire": r.get("adversaire"), "competition": r.get("competition"),
                            "match_id": r.get("match_id"), "equipe": r.get("equipe")})
    order = {"competition": 0, "nation": 1, "u21": 2, "club": 3}
    out.sort(key=lambda b: (order.get(b["scope"], 9), b["minute"], b["nom"]))
    return out


# v13.5.5
def badge_label(b):
    """Libellé court d'un badge : « ⚡ But le plus rapide — Real Madrid (1') »."""
    scope = b["scope"]
    quoi = {"club": "du club", "nation": "de la sélection", "u21": "de la sélection U21", "competition": "de la compétition"}[scope]
    return f"{_BADGE_ICON} But le plus rapide {quoi} — {b['nom']} ({b['minute']}')"


# v13.5.5
def badge_icon():
    return _BADGE_ICON
