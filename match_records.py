# -*- coding: utf-8 -*-
# v13.5.8 : NOUVEAU MODULE -- badges « record » des fiches de match.
"""
match_records.py -- v13.5.8 : quand un match a établi un record, la fiche l'affiche sous le score.

Aucune nouvelle donnée n'est simulée : les badges relisent les registres de records DÉJÀ tenus par le jeu :
  - records de club (match.RecordsClub, registre `club_records`) : plus large victoire / plus lourde défaite de l'histoire du club, plus
    grosse remontée, séries (victoires, invincibilité, défaites, non-victoire). Depuis la 13.5.8, chaque record NOTABLE (cf. match.RECORD_MIN)
    est journalisé avec son match (`RecordsClub.palmares`) : un record battu depuis garde donc son badge (« record battu depuis ») ;
  - buts les plus rapides (fast_goals, registres club / sélection A / sélection U21 / compétition) : le but record de l'entrée. Seul le
    record EN VIGUEUR est connu (les anciens détenteurs n'ont pas de match enregistré).
Les records ne sont journalisés que pour les saisons jouées avec la 13.5.8 (les anciennes sauvegardes n'ont pas de journal) ; le but le plus
rapide suit la règle de la 13.5.5.

API : badges(m, registres) -> [{"side", "icon", "text", "kind", "live"}]   (side : 0 domicile, 1 extérieur, None neutre / compétition)
      registres = {"club_records", "club_fast_goals", "nation_fast_goals", "u21_fast_goals", "competition_fast_goals"} (valeurs facultatives)
      v13.5.11 : + "club_far_goals", "nation_far_goals", "u21_far_goals", "competition_far_goals" (buts les plus lointains, mêmes règles)
"""
import fast_goals
import far_goals   # v13.5.11 : buts les plus lointains (jumeau de fast_goals)

# v13.5.8 : libellé et icône de chaque type de record ({n} = valeur, {club} = équipe)
_LABELS = {
    "victoire": ("🏆", "Plus large victoire de l'histoire de {club} ({val} buts d'écart)"),
    "defaite": ("📉", "Plus lourde défaite de l'histoire de {club} ({val} buts d'écart)"),
    "remontee": ("🔥", "Plus grosse remontée de l'histoire de {club} (mené de {val} buts)"),
    "serie_victoires": ("🔁", "Record de {club} : {val} victoires consécutives"),
    "serie_invincibilite": ("🛡️", "Record de {club} : {val} matchs sans défaite"),
    "serie_defaites": ("🥶", "Pire série de {club} : {val} défaites consécutives"),
    "serie_non_victoire": ("🥶", "Pire série de {club} : {val} matchs sans victoire"),
}


# v13.5.8 : entrée d'un registre (liste d'objets portant .nom) retrouvée par nom -- None si absente
def _find(registre, nom):
    for e in registre or []:
        if getattr(e, "nom", None) == nom:
            return e
    return None


# v13.5.8
def badges(m, registres):
    registres = registres or {}
    mid = m["id"]
    out = []
    sides = ((m["home"], 0), (m["away"], 1))
    # --- records de club (RecordsClub.palmares) -----------------------------------------------------------------------------------
    if m.get("scope") == "club":
        for side, i in sides:
            entry = _find(registres.get("club_records"), side["name"])
            for r in (getattr(entry, "palmares", None) or []):
                if r.get("match_id") != mid or r["type"] not in _LABELS:
                    continue
                icon, tpl = _LABELS[r["type"]]
                live = bool(entry.record_en_vigueur(r["type"], mid)) if hasattr(entry, "record_en_vigueur") else False
                out.append({"side": i, "icon": icon, "text": tpl.format(club=side["name"], val=r["val"]), "kind": r["type"], "live": live})
    # --- buts les plus rapides (record en vigueur) --------------------------------------------------------------------------------
    scope = m.get("scope")
    reg_key = {"club": "club_fast_goals", "nation": "nation_fast_goals", "u21": "u21_fast_goals"}.get(scope)
    if reg_key:
        for side, i in sides:
            entry = fast_goals.get_fast_goals(registres.get(reg_key), side["name"])
            rec = entry.record() if entry else None
            if rec and rec.get("match_id") == mid:
                out.append({"side": i, "icon": "⚡", "kind": "but_rapide", "live": True,
                            "text": f"But le plus rapide de l'histoire de {side['name']} : {rec['joueur']}, {rec['minute']}'"})
    comp = fast_goals.competition_name(m.get("competition"))
    if comp and registres.get("competition_fast_goals") is not None:
        # v13.5.11 : « Championnat » est désormais rattaché à son championnat de D1 (« Premier League (Angleterre) »...) dans le registre :
        #            le nom de l'entrée n'est plus celui de l'étiquette du match -> on cherche l'entrée dont le record est CE match
        for entry in registres["competition_fast_goals"]:
            rec = entry.record()
            if rec and rec.get("match_id") == mid:
                out.append({"side": None, "icon": "⚡", "kind": "but_rapide_comp", "live": True,
                            "text": f"But le plus rapide de l'histoire de la compétition ({entry.nom}) : {rec['joueur']}, {rec['minute']}'"})
    # --- v13.5.11 : buts les plus lointains (record en vigueur) -- même principe que les buts les plus rapides ---------------------------
    far_key = {"club": "club_far_goals", "nation": "nation_far_goals", "u21": "u21_far_goals"}.get(scope)
    if far_key:
        for side, i in sides:
            entry = far_goals.get_far_goals(registres.get(far_key), side["name"])
            rec = entry.record() if entry else None
            if rec and rec.get("match_id") == mid:
                out.append({"side": i, "icon": "🎯", "kind": "but_lointain", "live": True,
                            "text": f"But le plus lointain de l'histoire de {side['name']} : {rec['joueur']}, {rec['distance']} m"})
    if comp and registres.get("competition_far_goals") is not None:
        # v13.5.11 : « Championnat » est rattaché à son championnat de D1 dans le registre (cf. far_goals.league_resolver)
        for entry in registres["competition_far_goals"]:
            rec = entry.record()
            if rec and rec.get("match_id") == mid:
                out.append({"side": None, "icon": "🎯", "kind": "but_lointain_comp", "live": True,
                            "text": f"But le plus lointain de l'histoire de la compétition ({entry.nom}) : {rec['joueur']}, {rec['distance']} m"})
    return out
