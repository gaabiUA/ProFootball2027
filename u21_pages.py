# -*- coding: utf-8 -*-
"""
u21_pages.py -- FICHES (pages recherchables) des sélections U21, des compétitions de sélections U21, des championnats U21
nationaux et de la Youth League (v12.6.1).

v12.6.2 : refonte pour coller à l'affichage senior -- la fiche Sélection U21 a les onglets de la fiche nation (Aperçu / Effectif /
Matchs de la Saison / Palmarès / Record / Sélectionneur) et les compétitions U21 (sélections, Youth League, championnats U21)
ont la fiche d'une compétition senior (Aperçu / Dernière saison / Records joueurs / Records équipes / Titres).

Avant la 12.6.1, une sélection U21 n'existait que comme encart dans l'onglet « Autres équipes » de la fiche de sa nation, et
les compétitions U21 que comme résumé dans les onglets « U21 » / « Sél. U21 » de la saison. Ce module leur donne de VRAIES
fiches à onglets (même principe que les fiches nation / compétition), générées à la demande par le viewer (LazySite) et
indexées dans la barre de recherche (types « u » sélection U21, « v » compétition U21).

Le module est PUR côté données (tout vient du contexte de saison : `u21_nation_book`, `u21_nation_history`, `u21_history`,
`nation_list`, `nation_squads`) ; l'habillage HTML (CSS, liens joueurs / clubs / coachs) est emprunté à report_generator,
importé paresseusement à l'appel (report_generator importe ce module : import circulaire évité).

Dossiers de pages (un dossier = un onglet, tous partageant le même slug) :
  Sélection U21 :   u21_nation / u21_nation_effectif / u21_nation_matchs / u21_nation_palmares / u21_nation_records / u21_nation_autres / u21_nation_selectionneur / u21_nation_legendes / u21_nation_exportateur
  Compétition de sélections U21 (Euro U21, JO, Coupe du Monde U21...) : u21_comp / u21_comp_derniere / u21_comp_joueurs / u21_comp_equipes / u21_comp_titres
  Youth League (équipes U21 de clubs) :       u21_youth / u21_youth_derniere / u21_youth_joueurs / u21_youth_equipes / u21_youth_titres     (slug unique : youth_league)
  Championnat U21 national (un par pays) :    u21_champ / u21_champ_derniere / u21_champ_joueurs / u21_champ_equipes / u21_champ_titres     (slug = pays)
"""

import u21_competitions
import u21_nations
import u21_teams
import competition_history
import coaches as _coaches


def _rg():
    import report_generator
    return report_generator


# ---------------------------------------------------------------------------------------------------------------------
# Outils communs
# ---------------------------------------------------------------------------------------------------------------------
# v12.6.1 : onglets de la fiche Sélection U21 : (dossier, libellé)
# v12.6.2 : EXACTEMENT les 9 onglets de la fiche nation senior (cf. report_generator._NATION_TABS)
NATION_TABS = [
    ("u21_nation", "Aperçu"),
    ("u21_nation_effectif", "Effectif"),
    # v13.6.2 : « Matchs de la Saison » devient « Calendrier » (comme les clubs) ; la clé / le dossier « u21_nation_matchs » est inchangé
    ("u21_nation_matchs", "Calendrier"),
    ("u21_nation_palmares", "Palmarès"),
    ("u21_nation_records", "Record"),
    ("u21_nation_relation", "Relation"),   # v13.6.1 : hiérarchie du brassard et des tireurs (Top 5 de chacun)
    ("u21_nation_autres", "Autres équipes"),
    ("u21_nation_selectionneur", "Sélectionneur"),
    ("u21_nation_legendes", "Légendes"),
    ("u21_nation_exportateur", "Exportateur"),
]


def team_name(nation):
    return f"{nation} U21"


def nation_u21_link(nation, depth=1):
    """v12.6.1 : lien vers la fiche de la sélection U21 de `nation` (« France » -> « France U21 »)."""
    rg = _rg()
    return f'<a href="{"../" * depth}u21_nation/{rg._nation_slug(nation)}.html">{rg._esc(team_name(nation))}</a>'


def _nation_obj(nation, context):
    return next((n for n in (context.get("nation_list") or []) if n.nom == nation), None)


def _book(nation, context):
    return (context.get("u21_nation_book") or {}).get(nation)


def u21_coach(nation):
    """v12.6.1 : sélectionneur en poste de la sélection U21 de `nation` (liste de coachs de la saison affichée), ou None."""
    rg = _rg()
    team = team_name(nation)
    for c in rg._COACH_LIST or []:
        if getattr(c, "club", None) == team and getattr(c, "team_type", "club") == "selection":
            return c
    return None


def _u21_title_count(c):
    return sum(getattr(c, u21_nations.title_kind(k), 0) or 0 for k in u21_nations.COMPETITIONS)


def _tab_bar(nation, active, depth=1):
    rg = _rg()
    slug = rg._nation_slug(nation)
    prefix = "../" * depth
    links = "".join(
        f'<a class="club-tab{" active" if folder == active else ""}" href="{prefix}{folder}/{slug}.html">{label}</a>'
        for folder, label in NATION_TABS)
    return f'<div class="club-tabs">{links}</div>'


def _page(title, subtitle, tab_bar, body, season_label, back_href, with_sort=False, footer="fiche sélection U21"):
    """v12.6.1 : squelette commun de toutes les fiches U21 (mêmes classes CSS que les fiches nation / compétition)."""
    rg = _rg()
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{rg._esc(title)} — Saison {season_label}</title>
<style>{rg._CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{rg._esc(title)}</h1>
  <div class="subtitle">{subtitle}</div>
  {tab_bar}
  {body}
  <footer>ProFootball — {footer}</footer>
</div>
{rg._SORT_JS if with_sort else ""}
</body>
</html>
"""


def _shell(nation, season_label, back_href, tab, subtitle, body, with_sort=False):
    return _page(team_name(nation), subtitle, _tab_bar(nation, tab), body, season_label, back_href, with_sort)


COMP_FICHES = True   # v12.6.1 : les fiches de compétitions de sélections U21 existent (cf. section « Compétitions de sélections U21 »)


def _competition_link(key, label, depth=1):
    """v12.6.1 : lien vers la fiche d'une compétition de sélections U21 (texte simple tant que la fiche n'existe pas)."""
    rg = _rg()
    if not COMP_FICHES:
        return rg._esc(label)
    return f'<a href="{"../" * depth}u21_comp/{key}.html">{rg._esc(label)}</a>'


def _no_data(msg):
    return f'<div class="card">{msg}</div>'


# ---------------------------------------------------------------------------------------------------------------------
# Effectif de la sélection U21 (calculé à la demande : les U21 de la nation non retenus en sélection A)
# ---------------------------------------------------------------------------------------------------------------------
def _played_squad(nation, season_label, player_list):
    """v12.10.3 : effectif RÉELLEMENT retenu par la sélection U21 de `nation` pour sa compétition de `season_label`, relu dans le
    journal u21n_squad_log de chaque joueur (le même effectif que celui des compositions de match). [] si la nation n'a pas joué de
    compétition cette saison-là. Si elle en a joué plusieurs, la compétition qui a gardé le plus de joueurs (puis la dernière)."""
    if not season_label or not player_list:
        return []
    by_comp = {}
    for p in player_list:
        for entry in (getattr(p, "u21n_squad_log", None) or []):
            if entry.get("nation") == nation and entry.get("saison") == season_label:
                by_comp.setdefault(entry.get("competition"), []).append(p)
    if not by_comp:
        return []
    return list(max(by_comp.values(), key=len))


def squad_of(nation, context, player_list, season_label=None):   # v12.10.3 : + season_label
    """v12.6.1 : effectif U21 de `nation` aujourd'hui = même règle que u21_nations.build_squads (joueurs de 21 ans ou moins
    non retenus dans la liste de la sélection A de la saison, 23 au plus avec quotas par poste). [] si la nation est inconnue.
    v12.10.3 : si la nation a disputé une compétition U21 cette saison (`season_label`), on renvoie l'effectif qui l'a réellement
    jouée. Avant, l'effectif était recalculé après coup (âges +1, sélection A de la saison suivante...) : la fiche montrait d'autres
    joueurs que ceux alignés en finale (1 seul joueur commun sur 12 dans une sauvegarde réelle)."""
    _played = _played_squad(nation, season_label, player_list)   # v12.10.3
    if _played:
        return _played
    nation_obj = _nation_obj(nation, context)
    if nation_obj is None or not player_list:
        return []
    # v12.10.4 : vivier restreint à la nation (build_squads regroupe désormais les joueurs comme la sélection A : inutile de parcourir tous les joueurs)
    _nat_players = [p for p in player_list if getattr(getattr(p, "nat", None), "nom", None) == nation]
    squads, _by_nation, _a_ids = u21_nations.build_squads([nation_obj], _nat_players, context.get("nation_squads") or {})
    return list(squads.get(nation, []))


# ---------------------------------------------------------------------------------------------------------------------
# ---------------------------------------------------------------------------------------------------------------------
# v12.6.2 : FICHE SÉLECTION U21 REFAITE sur le modèle de la fiche nation senior (mêmes 9 onglets, mêmes blocs d'affichage) :
#   Aperçu / Effectif / Matchs de la Saison / Palmarès / Record / Autres équipes / Sélectionneur / Légendes / Exportateur.
# Les blocs de présentation du senior sont RÉUTILISÉS (rg._bilan_html, rg._records_club_html, rg._opponents_tops_html,
# rg._top_5_*_html, rg._record_bloc_html, rg._squad_stats_card_html...) ; seules les données viennent des sélections U21 :
#   - le journal de matchs de la sélection (book["log"], 500 derniers) est rejoué dans des « contextes virtuels » (un par saison,
#     même forme que les contextes de saison) pour réutiliser nation_history.match_records / season_records / opponent_rankings ;
#   - les statistiques des joueurs viennent de p.u21n_log (cf. u21_nations.py) ;
#   - le bilan / les titres viennent du registre u21_nation_book.
# ---------------------------------------------------------------------------------------------------------------------
import re as _re

import match as _match
import nation_history
import fast_goals   # v13.5.12 : Top 5 buts rapides / lointains des sélections U21
import far_goals    # v13.5.12


def _parse_score(sc):
    m = _re.match(r"\s*(\d+)\s*-\s*(\d+)", str(sc or ""))
    return (int(m.group(1)), int(m.group(2))) if m else None


def _virtual_contexts(nation, context):
    """v12.6.2 : contextes de saison « virtuels » rejouant le journal de matchs de la sélection U21, à la forme attendue par
    nation_history (context["nation_match_events"][nom] = [{score_pour, score_contre, adversaire, competition, terrain...}])."""
    book = _book(nation, context) or {}
    by_season, order = {}, []
    for m in book.get("log") or []:
        s = _parse_score(m.get("score"))
        if s is None:
            continue
        if m["saison"] not in by_season:
            by_season[m["saison"]] = []
            order.append(m["saison"])
        by_season[m["saison"]].append({"competition": m["competition"], "adversaire": m["adversaire"], "score_pour": s[0],
                                       "score_contre": s[1], "resultat": m.get("resultat"), "terrain": "neutre",
                                       "match_id": m.get("match_id")})
    return [{"season_label": s, "nation_match_events": {nation: by_season[s]}} for s in order]


def _people_u21(nation):
    """Joueurs (actifs + retraités) ayant des statistiques de sélection U21 pour `nation`, avec leurs lignes de journal."""
    rg = _rg()
    team = team_name(nation)
    seen, out = set(), []
    for p in list((rg._COMP_SOURCE or {}).get("players") or []):
        if id(p) in seen:
            continue
        seen.add(id(p))
        rows = [e for e in (getattr(p, "u21n_log", None) or []) if e.get("equipe") == team]
        if rows:
            out.append((p, rows))
    return out


def _season_stats(p, season_label, team):
    """(buts, passes, matchs) du joueur avec la sélection U21 `team` pendant `season_label`."""
    g = a = m = 0
    for e in getattr(p, "u21n_log", None) or []:
        if e.get("equipe") == team and e.get("saison") == season_label:
            g += e.get("buts", 0)
            a += e.get("dpas", 0)
            m += e.get("matchs", 0)
    return g, a, m


# ---------------------------------------------------------------------------------------------------------------------
# Onglet 1 : Aperçu (comme _nation_page_html : identité, sélectionneur + tactique, résultats internationaux de la saison)
# ---------------------------------------------------------------------------------------------------------------------
def _coach_card(nation):
    rg = _rg()
    c = u21_coach(nation)
    if c is None:
        return ('<h2>Sélectionneur</h2><div class="card">Aucun sélectionneur U21 en poste pour le moment '
                '(il est nommé à la prochaine intersaison).</div>')
    titles = _u21_title_count(c)
    badges = f'<div class="award-meta">🏆 {titles} titre(s) remporté(s) en sélection U21</div>' if titles else ""
    if getattr(c, "btrain", 0):
        badges += f'<div class="award-meta">🥇 {c.btrain}x Coach of the Year</div>'
    return f"""
    <h2>Sélectionneur</h2>
    <div class="card">
      <div class="award-name">{rg._coach_link(c.name, depth=1)}</div>
      <div class="award-meta">{c.nat.gent} &middot; {c.age}&nbsp;ans</div>
      <span class="award-note">{c.note} / 100</span>
      {badges}
    </div>"""


def _season_participation(nation, context, season_label):
    book = _book(nation, context) or {}
    return [h for h in book.get("history", []) if h.get("saison") == season_label]


# v12.6.2 : apercu_html refait comme la page Aperçu de la fiche nation senior
def apercu_html(nation, season_label, context, player_list, back_href):
    rg = _rg()
    nation_obj = _nation_obj(nation, context)
    book = _book(nation, context)
    cont = nation_obj.cont if nation_obj else "—"
    nv = nation_obj.nv if nation_obj else "—"
    monde, cont_rank, _total = rg._nation_rank_info(nation, context)
    rank_txt = f" &middot; {rg._ordinal_fr(monde)} mondiale ({rg._ordinal_fr(cont_rank)} en {cont})" if monde else ""
    sub = (f'{cont} &middot; Niveau : {nv}{rank_txt} &middot; '
           f'<a href="../nations/{rg._nation_slug(nation)}.html">Sélection A : {rg._esc(nation)}</a>')
    coach_html = _coach_card(nation)
    # tactique type du sélectionneur (même bloc que la fiche senior) ; ignorée si indisponible
    c = u21_coach(nation)
    if c is not None:
        try:
            coach_html += rg._tactic_block_html(c, squad_of(nation, context, player_list, season_label), status_attr="nat_status")   # v12.10.3 : + season_label
        except Exception:
            pass
    parts = _season_participation(nation, context, season_label)
    played_keys = []
    for m in (book or {}).get("log", []):
        if m.get("saison") == season_label:
            k = _key_of_label(m["competition"])
            if k not in played_keys:
                played_keys.append(k)
    finals_keys = {h["key"] for h in parts}
    lines = [(h["key"], h["competition"], h["resultat"]) for h in parts]
    lines += [(k, u21_nations.COMPETITIONS[k]["label"], "Éliminée en qualifications") for k in played_keys if k not in finals_keys]
    if lines:
        rows = "".join(f'<tr><td>{_competition_link(k, lbl)}</td><td>{rg._esc(res)}</td></tr>' for k, lbl, res in lines)
        season = f'<div class="card"><table><tr><th>Compétition</th><th>Résultat</th></tr>{rows}</table></div>'
    else:
        season = ('<div class="card">Cette sélection n\'a pas disputé de compétition de sélections U21 suivie cette saison (calendrier du '
                  'cycle : les compétitions U21 se jouent la saison précédant la compétition senior correspondante).</div>')
    body = f"{coach_html}<h2>Résultats internationaux de la saison {season_label}</h2>{season}"
    return _shell(nation, season_label, back_href, "u21_nation", sub, body, with_sort=True)


def _key_of_label(label):
    """« Euro U21 - Poule » / « Coupe du Monde U21 - Finale » -> clé de compétition (pour le lien de la fiche)."""
    base = str(label).split(" - ")[0]
    for k, v in u21_nations.COMPETITIONS.items():
        if v["label"] == base:
            return k
    return "euro"


# ---------------------------------------------------------------------------------------------------------------------
# Onglet 2 : Effectif (comme _nation_effectif_page_html : encart de synthèse + tableau triable)
# ---------------------------------------------------------------------------------------------------------------------
# v12.6.2 : effectif_html refait comme l'onglet Effectif de la fiche nation senior
def effectif_html(nation, season_label, context, player_list, back_href):
    rg = _rg()
    squad = squad_of(nation, context, player_list, season_label)   # v12.10.3 : + season_label
    if not squad:
        body = _no_data("Aucune sélection retenue pour cette nation cette saison (aucun joueur suivi de 21 ans ou moins, non retenu en "
                        "sélection A).")
        return _shell(nation, season_label, back_href, "u21_nation_effectif", f"Effectif — Saison {season_label}", body, with_sort=True)
    zone = getattr(rg, "_POST_ZONE_ORDER", [])
    squad.sort(key=lambda p: (zone.index(p.post.zn) if getattr(p.post, "zn", None) in zone else 99, -p.note))
    team = team_name(nation)
    th = lambda lbl, kind: f'<th class="sortable" data-type="{kind}" onclick="sortTable(this)">{lbl}</th>'
    rows = ""
    for p in squad:
        g, a, _m = _season_stats(p, season_label, team)
        rows += (f'<tr><td>{p.post.nom}</td><td>{rg._player_link(p.name, depth=1)}</td><td>{rg._club_link(p.club, depth=1)}</td>'
                 f'<td data-value="{p.age}">{p.age}</td><td data-value="{p.valeur}">{p.valeur}&nbsp;M€</td>'
                 # v13.0.12 : note sur 100 + statut (« Titulaire indiscutable ») de la sélection U21, chacun sur une seule ligne
                 f'<td data-value="{g}">{g}</td><td data-value="{a}">{a}</td><td data-value="{p.note}" style="white-space:nowrap">{p.note}&nbsp;/&nbsp;100</td>'
                 f'<td style="white-space:nowrap" data-value="{getattr(p, "u21_status", None) if getattr(p, "u21_status", None) is not None else -1}">'
                 f'{rg._role_status_badge(getattr(p, "u21_status", None))}</td></tr>')
    stats_card = rg._squad_stats_card_html(squad, "u21n_buts", "Meilleur buteur U21 (carrière en sél. U21)")
    body = f"""
    {stats_card}
    <h2>Sélection ({len(squad)} joueurs)</h2>
    <div class="card">
      <table class="table-compact">
        <thead><tr>{th("Poste", "string")}{th("Joueur", "string")}{th("Club / sélection", "string")}{th("Âge", "number")}
        {th("Valeur", "number")}{th("Buts (sél.)", "number")}{th("Passes (sél.)", "number")}{th("Note", "number")}{th("Statut", "number")}</tr></thead>   <!-- v13.0.12 : + Statut -->
        <tbody>{rows}</tbody>
      </table>
      <div class="award-meta">
        Effectif retenu pour la compétition de la saison (joueurs de 21 ans ou moins à ce moment, non retenus dans la liste de la sélection A, 23 au plus, quotas par poste ; v12.10.3 : l'âge affiché est celui d'aujourd'hui) :
        seuls ces joueurs se partagent les buts et passes de la sélection U21. Buts et passes : ceux de la saison {season_label}.
        Cliquez sur un en-tête de colonne pour trier.
      </div>
    </div>"""
    return _shell(nation, season_label, back_href, "u21_nation_effectif", f"Effectif — Saison {season_label}", body, with_sort=True)


# ---------------------------------------------------------------------------------------------------------------------
# Onglet 3 : Matchs de la Saison (comme _nation_matches_page_html)
# ---------------------------------------------------------------------------------------------------------------------
# v13.6.2 : onglet « Calendrier » : même fonctionnement que celui des clubs et des nations (dates, mois, repos, charge calendaire,
# buteurs, score cliquable) via report_generator._team_calendar_html ; repli sur le journal de la sélection (avec la date) pour les
# sauvegardes sans événements de match U21.
def matchs_html(nation, season_label, context, back_href):
    rg = _rg()
    team = team_name(nation)
    sub = f"Calendrier de la saison {season_label}"

    def _link(n, depth=1):
        # v13.6.2 : lien vers la fiche de la sélection U21 (« France U21 » ou « France » -> u21_nation/france.html)
        return nation_u21_link((n or "").replace(" U21", ""), depth)

    def _comp(m):
        # v13.6.2 : compétition (avec le tour) cliquable vers la fiche de la compétition U21 ; texte simple si la clé est inconnue
        label = rg._cal_comp_label(m)
        try:
            return _competition_link(_key_of_label(m["competition"]), label)
        except Exception:
            return rg._esc(label)

    events = rg._u21n_context_events(context)
    html = rg._team_calendar_html(team, context, events, _link, _comp) if events else ""
    if html:
        return _shell(nation, season_label, back_href, "u21_nation_matchs", sub, f'<div class="card">{html}</div>')
    book = _book(nation, context) or {}
    this = [m for m in book.get("log") or [] if m.get("saison") == season_label]
    if this:
        cal = rg._calendar_of(context)
        # v13.6.2 : repli -- matchs classés par date du calendrier (colonne Date ajoutée)
        this = sorted(this, key=lambda m: rg.calendar_season.sort_key(cal, m.get("match_id")))
        rows = ""
        for m in this:
            res = m.get("resultat") or "nul"
            rows += (f'<tr><td>{rg.calendar_season.fmt_date(rg.calendar_season.date_of(cal, m.get("match_id")))}</td>'
                     f'<td>{_competition_link(_key_of_label(m["competition"]), m["competition"])}</td><td>{nation_u21_link(m["adversaire"])}</td>'
                     f'<td>{rg._TERRAIN_LABELS.get("neutre", "Terrain neutre")}</td><td>{rg._esc(m["score"].replace("-", " - "))}</td>'
                     f'<td><span class="badge {rg._RESULTAT_BADGES.get(res, "badge-finalist")}">{rg._RESULTAT_LABELS.get(res, res)}</span></td></tr>')
        body = (f'<div class="card"><p>{len(this)} match(s) disputé(s) par la sélection cette saison.</p>'
                f'<table><tr><th>Date</th><th>Compétition</th><th>Adversaire</th><th>Terrain</th><th>Score</th><th>Résultat</th></tr>{rows}</table></div>')
    else:
        body = '<div class="card">Aucun match enregistré pour cette sélection cette saison.</div>'
    return _shell(nation, season_label, back_href, "u21_nation_matchs", sub, body)


# ---------------------------------------------------------------------------------------------------------------------
# Onglet 4 : Palmarès (comme _nation_palmares_page_html : trophées, bilan par compétition, historique des saisons)
# ---------------------------------------------------------------------------------------------------------------------
def _result_label(res):
    r = str(res)
    if r == "Vainqueur":
        return "Vainqueur"
    return r


# v12.6.2 : palmares_html refait comme l'onglet Palmarès de la fiche nation senior
def palmares_html(nation, season_label, context, back_href):
    rg = _rg()
    book = _book(nation, context) or {}
    if not book.get("matches"):
        return _shell(nation, season_label, back_href, "u21_nation_palmares", "Palmarès",
                      '<h2>Palmarès</h2><div class="card">Palmarès indisponible pour cette sélection (aucune compétition disputée).</div>')
    total = sum(len(v) for v in book["titles"].values())
    summary_rows = "".join(
        f'<tr><td>{_competition_link(k, u21_nations.COMPETITIONS[k]["label"])}</td><td>{len(v)}</td></tr>'
        for k, v in book["titles"].items() if v)
    trophies = f"""
    <h2>Palmarès (toute l'histoire de la sélection)</h2>
    <div class="card">
      <div class="award-title">Total</div>
      <div class="award-name">{total} trophée{'s' if total > 1 else ''}</div>
      {f"<table>{summary_rows}</table>" if summary_rows else "<div>Aucun trophée remporté à ce jour.</div>"}
    </div>"""
    stats = {}
    for h in book.get("history") or []:
        s = stats.setdefault(h.get("key"), {"part": 0, "titres": 0, "finales": 0, "demis": 0, "label": h.get("competition")})
        s["part"] += 1
        res = str(h.get("resultat"))
        if res == "Vainqueur":
            s["titres"] += 1
        elif res == "Finaliste":
            s["finales"] += 1
        elif res.startswith("Demi"):
            s["demis"] += 1
    bilan = ""
    if stats:
        rows = ""
        for k, s in stats.items():
            best = ('<span class="badge badge-champion">Vainqueur</span>' if s["titres"] else
                    '<span class="badge badge-finalist">Finaliste</span>' if s["finales"] else
                    "Demi-finaliste" if s["demis"] else "Participation")
            rows += (f'<tr><td>{_competition_link(k, s["label"])}</td><td>{s["part"]}</td><td>{s["titres"]}</td>'
                     f'<td>{s["finales"]}</td><td>{s["demis"]}</td><td>{best}</td></tr>')
        bilan = f"""
    <h2>Bilan par compétition</h2>
    <div class="card">
      <table><tr><th>Compétition</th><th>Participations</th><th>Titres</th><th>Finales perdues</th><th>Demi-finales</th><th>Meilleur résultat</th></tr>{rows}</table>
    </div>"""
    # historique des saisons
    dash = '<span style="color:#9aa0ab">&mdash;</span>'
    vctx = {c["season_label"]: c for c in _virtual_contexts(nation, context)}
    seasons = list(vctx.keys())
    for h in book.get("history") or []:
        if h["saison"] not in seasons:
            seasons.append(h["saison"])
    seasons.sort(key=lambda s: (competition_history.season_year(s) or 0, s))
    body_rows = []
    for s in seasons:
        summ = nation_history.season_summary(vctx[s], nation) if s in vctx else None
        comps = [f'<span style="color:#9aa0ab">{rg._esc(h["competition"])}</span> : {rg._esc(h["resultat"])}'
                 for h in book.get("history") or [] if h["saison"] == s]
        titles = [f'<span class="badge badge-champion">{rg._esc(h["competition"])}</span>' for h in book.get("history") or []
                  if h["saison"] == s and h["resultat"] == "Vainqueur"]
        if summ and summ["played"]:
            bil = f'{summ["played"]} <span style="color:#9aa0ab">({summ["wins"]}V {summ["draws"]}N {summ["losses"]}D)</span>'
            buts = f'{summ["gf"]} - {summ["ga"]}'
        else:
            bil, buts = dash, dash
        body_rows.append(f'<tr><td>{s}</td><td data-value="{summ["played"] if summ else 0}">{bil}</td><td>{buts}</td>'
                         f'<td>{"<br>".join(comps) or dash}</td><td>{" ".join(titles) or dash}</td></tr>')
    history = (f"""
    <h2>Historique des saisons</h2>
    <div class="card">
      <table><tr><th>Saison</th><th>Matchs</th><th>Buts (p - c)</th><th>Compétitions disputées</th><th>Titres</th></tr>{"".join(reversed(body_rows))}</table>
      <div class="award-meta">Les matchs sont ceux du journal conservé de la sélection (les 500 plus récents).</div>
    </div>""" if body_rows else '<h2>Historique des saisons</h2><div class="card">Aucun match de sélection enregistré pour le moment.</div>')
    return _shell(nation, season_label, back_href, "u21_nation_palmares", "Palmarès", trophies + bilan + history)


# ---------------------------------------------------------------------------------------------------------------------
# Onglet 5 : Record (comme _nation_records_page_html : Bloc Résultats + Bloc Joueurs)
# ---------------------------------------------------------------------------------------------------------------------
# v12.6.2 : records_html refait comme l'onglet Record de la fiche nation senior (mêmes blocs)
# v13.5.12 : record « but le plus lointain » d'une sélection U21 pour la ligne du tableau des records : l'adversaire est nommé « Albanie U21 »
#            dans le registre, alors que nation_u21_link ajoute déjà « U21 » (-> « Albanie U21 U21 ») : on retire le suffixe
def _far_record_u21(entry):
    rec = entry.record() if entry else None
    if not rec:
        return None
    rec = dict(rec)
    adv = rec.get("adversaire") or ""
    rec["adversaire"] = adv[:-4] if adv.endswith(" U21") else adv
    return rec


def records_html(nation, season_label, context, back_href):
    rg = _rg()
    book = _book(nation, context) or {}
    if not book.get("matches"):
        return _shell(nation, season_label, back_href, "u21_nation_records", "Record",
                      '<div class="card">Aucun record enregistré pour cette sélection pour le moment.</div>')
    vctx = _virtual_contexts(nation, context)
    total = {"played": book["matches"], "wins": book["w"], "draws": book["d"], "losses": book["l"], "gf": book["gf"], "ga": book["ga"]}
    link = lambda n, depth=1: nation_u21_link(n, depth)
    # v13.5.12 : les registres de buts rapides / lointains nomment les U21 « France U21 » (équipe ET adversaire) : le lien retire le suffixe
    #            avant d'appeler nation_u21_link (qui le remet)
    link_reg = lambda n, depth=1: nation_u21_link(n[:-4] if n.endswith(" U21") else n, depth)
    far_entry = far_goals.get_far_goals((context or {}).get("u21_far_goals"), team_name(nation))      # v13.5.12
    fast_entry = fast_goals.get_fast_goals((context or {}).get("u21_fast_goals"), team_name(nation))  # v13.5.12
    bloc_resultats = rg._record_bloc_html("📊 Résultats", [
        rg._bilan_html(total, "Bilan de la sélection"),
        rg._records_club_html(nation_history.match_records(vctx, nation), link_fn=link, titre="Records de la sélection",
                              far_record=_far_record_u21(far_entry)),   # v13.5.12 : ligne « But le plus lointain »
        rg._nation_season_records_html(vctx, nation),
        *rg._opponents_tops_html(nation_history.opponent_rankings(vctx, nation), link_fn=link),
    ], "bloc-resultats")
    scorers, passers, caps = _match.TopButeurs(nation), _match.TopPasseurs(nation), _match.TopMatchs(nation)
    for n, v in (book.get("scorers") or {}).items():
        scorers.credit(n, v)
    for n, v in (book.get("assists") or {}).items():
        passers.credit(n, v)
    for n, v in (book.get("caps") or {}).items():
        caps.credit(n, v)
    label = "de la sélection"
    bloc_joueurs = rg._record_bloc_html("👤 Joueurs", [
        rg._top_5_scorers_html(scorers, entity_label=label),
        rg._top_5_passers_html(passers, entity_label=label),
        rg._top_5_matchs_html(caps, entity_label=label),
        # v13.5.12 : Top 5 des buts les plus rapides / les plus lointains de la sélection U21 (registres u21_fast_goals / u21_far_goals,
        #            remplis depuis la saison jouée en 13.5.11 ; vides sur une ancienne sauvegarde -> aucun bloc)
        rg._top_5_fast_goals_html(fast_entry, entity_label=label, team_link_fn=link_reg),
        rg._top_5_far_goals_html(far_entry, entity_label=label, team_link_fn=link_reg),
    ], "bloc-joueurs")
    body = bloc_resultats + bloc_joueurs
    return _shell(nation, season_label, back_href, "u21_nation_records", "Record", body or
                  '<div class="card">Aucun record enregistré pour cette sélection pour le moment.</div>')


# ---------------------------------------------------------------------------------------------------------------------
# Onglet 6 : Autres équipes (comme _nation_autres_page_html : cartes de la sélection A et de la sélection U21)
# ---------------------------------------------------------------------------------------------------------------------
# v12.6.2 : autres_html : cartes « équipe A » (lien vers la fiche senior) et « U21 » (fiche actuelle)
def autres_html(nation, season_label, context, player_list, back_href):
    rg = _rg()
    nation_obj = _nation_obj(nation, context)
    book = _book(nation, context) or {}
    card_a = rg._nation_team_card_html(nation, context, letter="A", current=False)
    card_a = card_a.replace(f'<div class="team-role">Équipe nationale A</div>',
                            f'<div class="team-role"><a href="../nations/{rg._nation_slug(nation)}.html">Voir la fiche de la sélection A &rarr;</a></div>', 1)
    coach = u21_coach(nation)
    coach_html = rg._coach_link(coach.name, depth=1) if coach is not None else "—"
    titles = sum(len(v) for v in (book.get("titles") or {}).values())
    squad_n = len(squad_of(nation, context, player_list, season_label))   # v12.10.3 : + season_label
    card_u = f"""
    <div class="team-card current">
      <div class="team-head">
        <div class="team-letter">U21</div>
        <div><div class="team-name">{rg._esc(team_name(nation))}</div><div class="team-role">Sélection espoirs — fiche actuelle</div></div>
      </div>
      <div class="team-comp">{rg._esc(nation_obj.cont) if nation_obj else ""}</div>
      <div class="team-stats">
        <div><span>Niveau</span>{nation_obj.nv if nation_obj else "—"}</div>
        <div><span>Joueurs retenus</span>{squad_n or "—"}</div>
        <div><span>Trophées</span>{titles}</div>
        <div><span>Sélectionneur</span>{coach_html}</div>
      </div>
    </div>"""
    body = f'<h2>Équipes de la sélection</h2><div class="team-cards">{card_a}{card_u}</div>'
    return _shell(nation, season_label, back_href, "u21_nation_autres", "Autres équipes de la sélection", body)


# ---------------------------------------------------------------------------------------------------------------------
# Onglet 8 : Légendes (comme _nation_legendes_page_html : encart + tableau des légendes + barème)
# ---------------------------------------------------------------------------------------------------------------------
LEGEND_W_SEASON, LEGEND_W_CAP, LEGEND_W_GOAL, LEGEND_W_ASSIST, LEGEND_W_TITLE = 3.0, 0.5, 2.0, 1.0, 10.0
LEGEND_THRESHOLD, LEGEND_MIN_SEASONS, LEGEND_IMMORTAL, LEGEND_RISING = 40.0, 2, 2.5, 0.6


def _legend_entries(nation):
    team = team_name(nation)
    out = []
    kinds = {u21_nations.title_kind(k) for k in u21_nations.COMPETITIONS}
    for p, rows in _people_u21(nation):
        seasons = sorted({e["saison"] for e in rows}, key=lambda s: (competition_history.season_year(s) or 0, s))
        caps = sum(e.get("matchs", 0) for e in rows)
        goals = sum(e.get("buts", 0) for e in rows)
        assists = sum(e.get("dpas", 0) for e in rows)
        titles = [t for t in (getattr(p, "trophy_history", None) or []) if t.get("kind") in kinds]
        score = (len(seasons) * LEGEND_W_SEASON + caps * LEGEND_W_CAP + goals * LEGEND_W_GOAL + assists * LEGEND_W_ASSIST
                 + len(titles) * LEGEND_W_TITLE)
        if score >= LEGEND_THRESHOLD * LEGEND_IMMORTAL:
            tier = "immortal"
        elif score >= LEGEND_THRESHOLD and len(seasons) >= LEGEND_MIN_SEASONS:
            tier = "legend"
        elif score >= LEGEND_THRESHOLD * LEGEND_RISING:
            tier = "rising"
        else:
            continue
        out.append({"player": p, "seasons": seasons, "caps": caps, "goals": goals, "assists": assists, "titles": titles,
                    "score": score, "tier": tier})
    out.sort(key=lambda e: (-e["score"], e["player"].name))
    return out


# v12.6.2 : legendes_html : légendes de la sélection U21 (score = longévité + impact + titres, comme les légendes seniors)
def legendes_html(nation, season_label, context, back_href):
    rg = _rg()
    legends = _legend_entries(nation)
    rule = f"""
    <details class="award-meta" style="margin-top:14px">
      <summary style="cursor:pointer">Comment devient-on une légende ?</summary>
      <div style="margin-top:6px;line-height:1.55">
        Le score d'un joueur additionne, <strong>uniquement avec la sélection U21</strong> : sa longévité ({LEGEND_W_SEASON:g} pts par saison),
        son impact ({LEGEND_W_CAP:g} pt par match, {LEGEND_W_GOAL:g} par but, {LEGEND_W_ASSIST:g} par passe décisive) et son palmarès
        ({LEGEND_W_TITLE:g} pts par titre U21). <strong>Légende</strong> : au moins {LEGEND_THRESHOLD:g} points et {LEGEND_MIN_SEASONS} saisons.
        <strong>Légende immortelle</strong> : au moins {LEGEND_THRESHOLD * LEGEND_IMMORTAL:g} points.
        <strong>Prétendant</strong> : au-delà de {round(100 * LEGEND_RISING)}&nbsp;% du seuil.
      </div>
    </details>"""
    if not legends:
        body = (f'<div class="card">Aucune légende pour {rg._esc(team_name(nation))} pour le moment : il faut au moins '
                f'{round(LEGEND_THRESHOLD * LEGEND_RISING):g} points de score.</div>{rule}')
        return _shell(nation, season_label, back_href, "u21_nation_legendes", "Légendes de la sélection", body, with_sort=True)
    th = lambda lbl, kind: f'<th class="sortable" data-type="{kind}" onclick="sortTable(this)">{lbl}</th>'
    rows = ""
    for rank, e in enumerate(legends, start=1):
        p = e["player"]
        status = "Retraité" if getattr(p, "club", None) == "Retraite" else "En activité"
        period = e["seasons"][0] if len(e["seasons"]) == 1 else f'{e["seasons"][0]} &rarr; {e["seasons"][-1]}'
        titles = rg._selectionneur_titles_cell([t.get("competition") or t.get("kind") for t in e["titles"]])
        rows += (f'<tr><td data-value="{rank}">{rank}</td><td>{rg._player_link(p.name, depth=1)}'
                 f'<div class="award-meta">{p.nat.gent} · {p.post.abrv} · {status}</div></td>'
                 f'<td>{period}<div class="award-meta">{len(e["seasons"])} saison{"s" if len(e["seasons"]) > 1 else ""}</div></td>'
                 f'<td data-value="{e["caps"]}">{e["caps"]}</td><td data-value="{e["goals"]}">{e["goals"]} b. · {e["assists"]} p.</td>'
                 f'<td data-value="{len(e["titles"])}">{titles}</td><td data-value="{e["score"]:.1f}"><strong>{e["score"]:.0f}</strong></td>'
                 f'<td><span class="legend-badge {e["tier"]}">{rg._LEGEND_TIER_LABELS[e["tier"]]}</span></td></tr>')
    n_leg = sum(1 for e in legends if e["tier"] in ("legend", "immortal"))
    body = (f'<div class="card"><div class="award-title">{n_leg} légende{"s" if n_leg > 1 else ""} &middot; '
            f'{len(legends) - n_leg} prétendant{"s" if len(legends) - n_leg > 1 else ""}</div></div>'
            f'<div class="card" style="overflow-x:auto"><table><thead><tr>{th("#", "number")}{th("Joueur", "string")}{th("Période", "number")}'
            f'{th("Sélections", "number")}{th("Buts / passes", "number")}{th("Titres", "number")}{th("Score", "number")}{th("Statut", "string")}</tr></thead>'
            f'<tbody>{rows}</tbody></table></div>{rule}')
    return _shell(nation, season_label, back_href, "u21_nation_legendes", "Légendes de la sélection", body, with_sort=True)


# ---------------------------------------------------------------------------------------------------------------------
# Onglet 9 : Exportateur (comme _nation_exportateur_page_html : clubs fournisseurs de la sélection)
# ---------------------------------------------------------------------------------------------------------------------
# v12.6.2 : exportateur_html : classement des clubs selon les joueurs envoyés en sélection U21
def exportateur_html(nation, season_label, context, back_href):
    rg = _rg()
    clubs = {}
    for p, rows in _people_u21(nation):
        by_season = {h.get("saison"): h.get("club") for h in (getattr(p, "season_history", None) or [])}
        for e in rows:
            if e.get("matchs", 0) <= 0:
                continue
            club = by_season.get(e["saison"]) or getattr(p, "club", None)
            if club in (None, "", "Libre", "Retraite", "Suspendu", "Free"):
                continue
            c = clubs.setdefault(club, {"players": set(), "caps": 0, "goals": 0})
            c["players"].add(id(p))
            c["caps"] += e.get("matchs", 0)
            c["goals"] += e.get("buts", 0)
    if not clubs:
        body = ('<h2>Clubs fournisseurs de la sélection</h2><div class="card">Aucun joueur de cette nation n\'a encore joué avec la '
                'sélection U21.</div>')
        return _shell(nation, season_label, back_href, "u21_nation_exportateur", "Exportateur de joueurs", body, with_sort=True)
    ordered = sorted(clubs.items(), key=lambda kv: (-len(kv[1]["players"]), -kv[1]["caps"], -kv[1]["goals"], kv[0]))[:50]
    # v12.6.7 : pays / division du club et mention « (étranger) », comme l'Exportateur des sélections seniors
    try:
        import exporter_history
        locator = exporter_history.build_locator((rg._COMP_SOURCE or {}).get("contexts") or [context])
    except Exception:
        locator = {}
    lines, prev, rank = [], None, 0
    for i, (club, e) in enumerate(ordered, start=1):
        if len(e["players"]) != prev:
            rank, prev = i, len(e["players"])
        loc = locator.get(club) or locator.get(u21_teams.parent_of(club) if hasattr(u21_teams, "parent_of") else None)
        where = (loc[0] or "—") + (f' · D{loc[1]}' if loc and loc[1] and not u21_teams.is_u21(club) else "") if loc else ""
        tag = ' <span class="muted">(étranger)</span>' if loc and loc[0] != nation else ""
        lines.append(f'<tr><td data-value="{rank}"><strong>{rank}</strong></td><td>{rg._club_link_plain(club, depth=1)}{tag}'
                     f'{f"<div class=\"award-meta\">{where}</div>" if where else ""}</td>'
                     f'<td data-value="{len(e["players"])}"><strong>{len(e["players"])}</strong></td>'
                     f'<td data-value="{e["caps"]}">{e["caps"]}</td><td data-value="{e["goals"]}">{e["goals"]}</td></tr>')
    th = rg._export_th
    body = (f'<h2>Clubs fournisseurs de la sélection — cumul de toutes les saisons</h2><div class="card" style="overflow-x:auto"><table><thead><tr>'
            f'{th("Rang", "number")}{th("Club", "string")}{th("Joueurs envoyés en sélection", "number")}{th("Sélections", "number")}'
            f'{th("Buts en sél.", "number")}</tr></thead><tbody>{"".join(lines)}</tbody></table></div>'
            f'<div class="award-meta">Classement des clubs selon le nombre de joueurs de {rg._esc(nation)} ayant disputé au moins un match avec la '
            f'sélection U21 sous leurs couleurs (un joueur compte une fois par club). {len(clubs)} club(s) au total, les {len(ordered)} premiers '
            f'sont affichés.</div>')
    return _shell(nation, season_label, back_href, "u21_nation_exportateur", "Exportateur de joueurs", body, with_sort=True)


# ---------------------------------------------------------------------------------------------------------------------
# Onglet 5 : Sélectionneur (historique des sélectionneurs U21)
# ---------------------------------------------------------------------------------------------------------------------
def _stint_record(book, seasons):
    """Bilan V/N/D et buts d'un mandat d'après le journal des matchs de la sélection U21 (None si aucun match)."""
    wanted = set(seasons)
    ms = [m for m in (book or {}).get("log", []) if m.get("saison") in wanted]
    if not ms:
        return None
    w = sum(1 for m in ms if m.get("resultat") == "victoire")
    d = sum(1 for m in ms if m.get("resultat") == "nul")
    l = sum(1 for m in ms if m.get("resultat") == "defaite")
    gf = ga = 0
    for m in ms:
        a, b = str(m.get("score", "0-0")).split("-")
        gf, ga = gf + int(a), ga + int(b)
    return {"played": len(ms), "wins": w, "draws": d, "losses": l, "gf": gf, "ga": ga}


def selectionneur_html(nation, season_label, context, back_href, coach_list=None):
    rg = _rg()
    import coach_history
    team = team_name(nation)
    clist = coach_list if coach_list is not None else rg._COACH_LIST
    stints = coach_history.team_stints(clist, team, True)
    body = _coach_card(nation)
    if not stints:
        body += _no_data(f"Aucun historique de sélectionneur disponible pour {rg._esc(team)} (le premier est nommé à la première "
                         "intersaison suivant la mise à jour 12.6.1).")
        return _shell(nation, season_label, back_href, "u21_nation_selectionneur", "Historique des sélectionneurs U21", body)
    book = _book(nation, context)
    rows = []
    for st in stints:
        c = st["coach"]
        n_years = len(st["seasons"])
        period = st["first"] if st["first"] == st["last"] else f"{st['first']} &rarr; {st['last']}"
        if st["last"] == season_label:
            period += ' <span class="award-meta">(en poste)</span>'
        rec = _stint_record(book, st["seasons"])
        if rec:
            pct = round(100 * rec["wins"] / rec["played"]) if rec["played"] else 0
            rec_cell = (f'{rec["played"]} m. <span style="color:#9aa0ab">({rec["wins"]}V {rec["draws"]}N {rec["losses"]}D)</span>'
                        f'<div class="award-meta">{rec["gf"]}-{rec["ga"]} · {pct}&nbsp;% de victoires</div>')
        else:
            rec_cell = "—"
        style = "<br/>".join(str(x) for x in (getattr(c, "style", None), getattr(c, "tactic", None)) if x) or "—"
        rows.append(
            f'<tr><td>{rg._coach_link(c.name, depth=1)}<div class="award-meta">{c.nat.gent}</div></td>'
            f'<td data-value="{coach_history._season_year(st["first"]) or 0}">{period}</td>'
            f'<td data-value="{n_years}">{n_years} an{"s" if n_years > 1 else ""}</td><td>{rec_cell}</td>'
            f'<td data-value="{len(st["titles"])}">{rg._selectionneur_titles_cell(st["titles"])}</td><td>{style}</td></tr>')
    rows.reverse()
    th = lambda lbl, kind: f'<th class="sortable" data-type="{kind}" onclick="sortTable(this)">{lbl}</th>'
    body += (f'<h2>Historique</h2><div class="card"><table><thead><tr>{th("Sélectionneur", "string")}{th("Période", "number")}'
             f'{th("Durée", "number")}{th("Bilan", "string")}{th("Trophées", "number")}{th("Style tactique", "string")}</tr></thead>'
             f'<tbody>{"".join(rows)}</tbody></table></div>'
             '<div class="award-meta">Mandat le plus récent en premier. Le bilan est calculé sur les matchs de la sélection U21 '
             'disputés pendant le mandat.</div>')
    return _shell(nation, season_label, back_href, "u21_nation_selectionneur", "Historique des sélectionneurs U21", body, with_sort=True)





# ---------------------------------------------------------------------------------------------------------------------
# v12.6.2 : FICHES DE COMPÉTITIONS U21 -- même fiche que les compétitions seniors (cf. report_generator._COMP_TABS) :
#   Aperçu (synthèse + historique des vainqueurs) / Dernière saison / Records joueurs / Records équipes / Titres.
# Trois familles partagent le même code (une « famille » = un dict décrivant la compétition et ses éditions normalisées) :
#   - sélections U21 (Euro U21, Coupe du Monde U21, JO...) : dossiers u21_comp*        (slug = clé de u21_nations.COMPETITIONS)
#   - Youth League (équipes U21 de clubs)                  : dossiers u21_youth*       (slug unique : youth_league)
#   - championnat U21 national (un par pays)               : dossiers u21_champ*       (slug = pays)
# L'onglet « Records joueurs » n'existe que pour les sélections U21 (buteurs / passeurs suivis) ; la Youth League et les
# championnats U21 n'ont pas de statistiques individuelles conservées.
# ---------------------------------------------------------------------------------------------------------------------
import re

import competition_history

SEL_TABS = [   # v12.6.2
    ("u21_comp", "Aperçu"), ("u21_comp_derniere", "Dernière saison"), ("u21_comp_joueurs", "Records joueurs"),
    ("u21_comp_equipes", "Records équipes"), ("u21_comp_titres", "Titres"),
]
YOUTH_TABS = [   # v12.6.2
    ("u21_youth", "Aperçu"), ("u21_youth_derniere", "Dernière saison"), ("u21_youth_joueurs", "Records joueurs"),
    ("u21_youth_equipes", "Records équipes"), ("u21_youth_titres", "Titres"),
]
CHAMP_TABS = [   # v12.6.2
    ("u21_champ", "Aperçu"), ("u21_champ_derniere", "Dernière saison"), ("u21_champ_joueurs", "Records joueurs"),
    ("u21_champ_equipes", "Records équipes"), ("u21_champ_titres", "Titres"),
]
YOUTH_SLUG = "youth_league"
SEL_CADENCE = 4   # v12.6.2 : une édition tous les 4 ans pour les sélections U21 (même cycle que le senior), 1 pour les clubs

def _tabs_bar(tabs, active, slug, depth=1):
    prefix = "../" * depth
    links = "".join(f'<a class="club-tab{" active" if folder == active else ""}" href="{prefix}{folder}/{slug}.html">{label}</a>'
                    for folder, label in tabs)
    return f'<div class="club-tabs">{links}</div>'


def _club_u21_link(name, depth=1):
    """Équipe U21 d'un club (« Paris Saint-Germain U21 ») : lien existant vers l'onglet « Autres équipes » du club."""
    return _rg()._club_link(name, depth=depth)


def country_slug(country):
    return _rg()._club_slug(country or "inconnu")


def _season_slug(season_label):
    return _rg()._slug(season_label)


def _comp_editions(context, key):
    """[(saison, dict de la compétition)] de toutes les éditions de `key` connues du contexte, ordre chronologique."""
    out = []
    for summary in context.get("u21_nation_history") or []:
        for c in summary.get("competitions") or []:
            if c.get("key") == key:
                out.append((summary.get("season"), c))
    return out


def _youth_editions(context):
    """[(saison, résumé Youth League)] chronologique."""
    return [(s_.get("season"), s_["youth_league"]) for s_ in (context.get("u21_history") or []) if s_.get("youth_league")]


def _champ_editions(context, country):
    """[(saison, entrée du championnat U21 de `country`)] chronologique."""
    out = []
    for s_ in context.get("u21_history") or []:
        for e in s_.get("national") or []:
            if e.get("country") == country:
                out.append((s_.get("season"), e))
    return out


def champ_countries(context):
    """{slug: pays} de tous les pays ayant des équipes U21 ou ayant déjà eu un championnat U21."""
    out = {}
    for u21_name in u21_teams._COUNTRY:
        country = u21_teams.country_of(u21_name)
        if country:
            out.setdefault(country_slug(country), country)
    for s_ in context.get("u21_history") or []:
        for e in s_.get("national") or []:
            if e.get("country"):
                out.setdefault(country_slug(e["country"]), e["country"])
    return out


# --- Normalisation des éditions -------------------------------------------------------------------------------------
def _score_of(sc):
    m = re.match(r"\s*(\d+)\s*-\s*(\d+)", str(sc or ""))
    return (int(m.group(1)), int(m.group(2))) if m else None


def _round_row(r):
    """(vainqueur, battu, score, match_id) d'une ligne de tour (3 ou 4 éléments selon l'âge de la sauvegarde)."""
    r = tuple(r) + (None,)
    return r[0], r[1], r[2], r[3]


def _final_score(rounds):
    for lbl, res in rounds or []:
        if str(lbl).lower().startswith("finale") and res:
            return _round_row(res[0])[2]
    return None


def _semi_losers(rounds):
    out = []
    for lbl, res in rounds or []:
        if "demi" in str(lbl).lower():
            out += [_round_row(r)[1] for r in res]
    return out


def _sel_editions(context, key):
    out = []
    for s_, c in _comp_editions(context, key):
        out.append({"saison": s_, "champion": c["champion"], "finaliste": c.get("finalist"),
                    "demis": _semi_losers(c.get("rounds")), "participants": list(c.get("participants") or []),
                    "groups": [{"name": g["name"], "table": list(g["table"])} for g in c.get("groups") or []],
                    "rounds": c.get("rounds") or [], "scorers": list(c.get("scorers") or []),
                    # v12.6.3 : meilleurs passeurs de l'édition
                    "assisters": list(c.get("assisters") or []),
                    "score": _final_score(c.get("rounds")), "table": None})
    return out


def _youth_norm(context):
    out = []
    for s_, y in _youth_editions(context):
        groups = [{"name": f"Poule {i}", "table": [{"rank": r, "name": t["name"], "points": t["points"], "gd": None,
                                                    "matches": t.get("matches")}   # v12.6.7 : survol = matchs de l'équipe
                                                   for r, t in enumerate(g, start=1)]}
                  for i, g in enumerate(y.get("groups") or [], start=1)]
        out.append({"saison": s_, "champion": y["champion"], "finaliste": y.get("finalist"), "demis": _semi_losers(y.get("rounds")),
                    "participants": list(y.get("participants") or []), "groups": groups, "rounds": y.get("rounds") or [],
                    "scorers": [], "score": _final_score(y.get("rounds")), "table": None})
    return out


def _pools(table):
    """Découpe un classement qui repart à 1 (pays scindé en poules) en une liste de poules."""
    pools, cur = [], []
    for r in table or []:
        if r["rank"] == 1 and cur:
            pools.append(cur)
            cur = []
        cur.append(r)
    if cur:
        pools.append(cur)
    return pools


def _champ_norm(context, country):
    out = []
    for s_, e in _champ_editions(context, country):
        pools = _pools(e.get("table"))
        single = len(pools) == 1
        top = pools[0] if single else []
        out.append({"saison": s_, "champion": e["champion"], "finaliste": top[1]["name"] if len(top) > 1 else None,
                    "demis": [top[2]["name"]] if len(top) > 2 else [],
                    "participants": [r["name"] for r in e.get("table") or []],
                    "groups": [{"name": f"Poule {i}" if not single else "Classement final", "table": list(p)}
                               for i, p in enumerate(pools, start=1)],
                    "rounds": [], "scorers": [], "score": None, "table": e.get("table") or []})
    return out


def family(kind, slug, context):
    """v12.6.2 : décrit une compétition U21 (kind « sel » / « youth » / « champ ») : titre, éditions normalisées, lien d'équipe,
    cadence, onglets, filtre des titres (kind de trophée + libellé) pour les joueurs et les coachs."""
    if kind == "sel":
        spec = u21_nations.COMPETITIONS[slug]
        return {"kind": kind, "slug": slug, "title": spec["label"], "what": "Compétition de sélections U21",
                "eds": _sel_editions(context, slug), "link": nation_u21_link, "cadence": SEL_CADENCE, "tabs": SEL_TABS,
                "trophy": u21_nations.title_kind(slug), "trophy_label": None, "label": spec["label"], "scorers": True,
                "team_word": "sélection", "footer": "fiche compétition U21", "prefix": "u21_comp", "context": context}
    if kind == "youth":
        return {"kind": kind, "slug": YOUTH_SLUG, "title": "Youth League", "what": "Compétition des équipes U21 de clubs",
                "eds": _youth_norm(context), "link": _club_u21_link, "cadence": 1, "tabs": YOUTH_TABS,
                "trophy": u21_competitions.KIND_YOUTH, "trophy_label": None, "label": "Youth League", "scorers": True,
                "team_word": "équipe U21", "footer": "fiche Youth League", "prefix": "u21_youth", "context": context}
    country = slug
    lbl = f"{u21_competitions.LABEL_NATIONAL} ({country})"
    return {"kind": "champ", "slug": country_slug(country), "country": country, "title": f"Championnat U21 ({country})",
            "what": "Championnat U21 national", "eds": _champ_norm(context, country), "link": _club_u21_link, "cadence": 1,
            "tabs": CHAMP_TABS, "trophy": u21_competitions.KIND_NATIONAL, "trophy_label": lbl, "label": lbl, "scorers": True,
            "team_word": "équipe U21", "footer": "fiche championnat U21", "prefix": "u21_champ", "context": context}


def _fam_page(fam, tab, subtitle_what, body, season_label, back_href):
    last = fam["eds"][-1]["saison"] if fam["eds"] else season_label
    sub = f'{fam["what"]} — {subtitle_what} (jusqu\'à la saison {season_label})'
    return _page(fam["title"], sub, _tabs_bar(fam["tabs"], tab, fam["slug"]), body, season_label, back_href, footer=fam["footer"])


def _empty(fam, tab, what, season_label, back_href, msg=None):
    return _fam_page(fam, tab, what, _no_data(msg or "Aucune édition disputée pour l'instant dans l'historique conservé."),
                     season_label, back_href)


# --- Joueurs / entraîneurs de la compétition ------------------------------------------------------------------------
def _people(kind):
    rg = _rg()
    if kind == "coaches":
        src = list(getattr(rg, "_COACH_LIST", None) or []) + list((rg._COMP_SOURCE or {}).get("coaches") or [])
    else:
        src = list((rg._COMP_SOURCE or {}).get("players") or [])
    seen, out = set(), []
    for p in src:
        if p.name not in seen:
            seen.add(p.name)
            out.append(p)
    return out


def _title_counter(fam, kind):
    """{nom: {"titres", "saisons"}} des joueurs / coachs ayant remporté cette compétition U21 (trophy_history)."""
    out = {}
    for p in _people(kind):
        for t in getattr(p, "trophy_history", None) or []:
            if t.get("kind") != fam["trophy"]:
                continue
            if fam["trophy_label"] and t.get("competition") != fam["trophy_label"]:
                continue
            e = out.setdefault(p.name, {"titres": 0, "saisons": []})
            e["titres"] += 1
            e["saisons"].append(t.get("saison"))
    return out


# v12.6.2 : statistiques de joueurs de TOUTES les compétitions U21 (records joueurs partout), au format de competition_history
#   - sélections U21 : p.u21n_log (matchs / buts / passes par compétition et par saison, cf. u21_nations.py) ;
#   - Youth League et championnats U21 : matchs de club_match_events de chaque saison conservée (buteurs, passeurs, compositions),
#     filtrés sur l'étiquette de la compétition.
def _contexts(fam):
    rg = _rg()
    ctxs = list((rg._COMP_SOURCE or {}).get("contexts") or [])
    cur = fam["context"]
    if not any(c is cur for c in ctxs):
        ctxs.append(cur)
    return ctxs


_AGES_CACHE = {}   # v12.6.3


def _fill_sel_team_editions(st, fam):
    """v12.6.7 : buts marqués / encaissés / matchs de chaque sélection U21 par édition (phase finale, hors qualifications) et
    records d'un seul match, relus dans les événements de match des éditions (match_events, depuis la 12.6.4). Équipes nommées
    « <nation> U21 » (liens vers la fiche U21)."""
    ctxs = (_rg()._COMP_SOURCE or {}).get("contexts") or []
    if not ctxs:
        return
    for summ in ctxs[-1].get("u21_nation_history") or []:
        for c in summ.get("competitions") or []:
            if c.get("key") != fam["slug"]:
                continue
            for nation, matches in (c.get("match_events") or {}).items():
                for m in matches or []:
                    if m.get("competition") != c.get("label") or m.get("score_pour") is None:
                        continue
                    adv = str(m.get("adversaire") or "")
                    rec_m = dict(m, adversaire=adv, lineup=None, scorers=None, passers=None)
                    # _add_match remplit team_editions + records d'un match ; sans composition ni buteurs (déjà comptés ailleurs)
                    competition_history._add_match(st, summ["season"], f"{nation} U21", rec_m)


def _legacy_finals(fam):
    """v12.6.5 : {(saison, joueur, équipe U21): (buts, passes, matchs_de_l'équipe)} de la PHASE FINALE d'une compétition de
    sélections U21, relu dans les événements de match (match_events) des éditions d'une sauvegarde d'avant la 12.6.5 ;
    sert de repli quand u21n_log n'a pas les champs f_*. Éditions sans événements : aucune donnée (buts = 0)."""
    rg = _rg()
    ctxs = (rg._COMP_SOURCE or {}).get("contexts") or []
    out = {}
    if not ctxs:
        return out
    for summ in ctxs[-1].get("u21_nation_history") or []:
        for c in summ.get("competitions") or []:
            if c.get("key") != fam["slug"]:
                continue
            for nation, matches in (c.get("match_events") or {}).items():
                team = f"{nation} U21"
                finals = [m for m in matches if "Qualifications" not in str(m.get("competition"))]
                for m in finals:
                    for sc in m.get("scorers") or []:
                        g, a, _n = out.get((summ["season"], sc["name"], team), (0, 0, len(finals)))
                        out[(summ["season"], sc["name"], team)] = (g + sc["buts"], a, len(finals))
                    for ps in m.get("passers") or []:
                        g, a, _n = out.get((summ["season"], ps["name"], team), (0, 0, len(finals)))
                        out[(summ["season"], ps["name"], team)] = (g, a + ps["passes"], len(finals))
    return out


def _stats(fam):
    """Statistiques de joueurs de la compétition (cf. competition_history._new_stats), calculées une fois par famille de page."""
    if fam.get("_stats") is not None:
        return fam["_stats"]
    rg = _rg()
    st = competition_history._new_stats({"min_matches": None})
    if fam["kind"] == "sel":
        _fill_sel_team_editions(st, fam)   # v12.6.7 : records d'équipes (buts) des sélections U21
        legacy = None   # v12.6.5 : calculé seulement si une saison d'une ancienne sauvegarde n'a pas de stats « phase finale »
        for p in list((rg._COMP_SOURCE or {}).get("players") or []):
            for e in getattr(p, "u21n_log", None) or []:
                if e.get("competition") != fam["label"]:
                    continue
                # v12.6.5 : records de la compétition = PHASE FINALE seule (hors qualifications), comme les compétitions seniors
                # et comme le classement des buteurs de l'édition. u21n_log garde en plus matchs / buts / passes de toutes les phases
                # (f_* = phase finale) ; anciennes sauvegardes : reconstruit depuis les événements de match de l'édition.
                if "f_buts" in e:
                    g_, a_, m_ = e["f_buts"], e["f_dpas"], e["f_matchs"]
                else:
                    if legacy is None:
                        legacy = _legacy_finals(fam)
                    g_, a_, m_ = legacy.get((e["saison"], p.name, e.get("equipe")), (0, 0, e.get("matchs", 0)))
                    m_ = min(m_, e.get("matchs", 0))
                if not (g_ or a_ or m_):
                    continue
                slot = competition_history._player_slot(st, p.name)
                slot["goals"] += g_
                slot["assists"] += a_
                slot["matches"] += m_
                slot["seasons"].add(e["saison"])
                team = e.get("equipe")
                slot["teams"][team] = slot["teams"].get(team, 0) + m_ + g_ + a_
                # v12.6.3 : passes décisives par édition (meilleur passeur de l'édition)
                if a_:
                    ea = st["edition_assists"].setdefault(e["saison"], {})
                    ea[p.name] = ea.get(p.name, 0) + a_
                if g_:
                    ss = st["scorer_seasons"].setdefault((p.name, e["saison"]), {"goals": 0, "team": team})
                    ss["goals"] += g_
                    eg = st["edition_goals"].setdefault(e["saison"], {})
                    eg[p.name] = eg.get(p.name, 0) + g_
    else:
        prefix = fam["label"]
        for ctx in _contexts(fam):
            saison = ctx.get("season_label")
            for team, matches in (ctx.get("club_match_events") or {}).items():
                for m in matches or []:
                    if str(m.get("competition") or "").startswith(prefix):
                        competition_history._add_match(st, saison, team, m)
    # records d'âge (plus jeune / plus vieux buteur) : âge du joueur à la saison, d'après Player.season_history
    # v12.6.3 : index des âges calculé une seule fois par jeu de joueurs (réutilisé par toutes les familles U21)
    _plist = list((rg._COMP_SOURCE or {}).get("players") or [])
    _akey = (id(_plist[0]) if _plist else None, len(_plist))
    if _AGES_CACHE.get("key") != _akey:
        _AGES_CACHE.update(key=_akey, ages=competition_history._ages_index(_plist))
    ages = _AGES_CACHE["ages"]
    recs = []
    for (name, saison), ss in st["scorer_seasons"].items():
        age = (ages.get(name) or {}).get(saison)
        if age is not None:
            recs.append({"name": name, "age": age, "saison": saison, "team": ss["team"], "goals": ss["goals"]})

    def _dedup(better):
        best = {}
        for r in recs:
            cur = best.get(r["name"])
            if cur is None or better(r, cur):
                best[r["name"]] = r
        return list(best.values())
    yr = lambda r: competition_history.season_year(r["saison"]) or 0
    st["age_young"] = sorted(_dedup(lambda a, b: (a["age"], yr(a)) < (b["age"], yr(b))), key=lambda r: (r["age"], yr(r), -r["goals"], r["name"]))
    st["age_old"] = sorted(_dedup(lambda a, b: (-a["age"], yr(a)) < (-b["age"], yr(b))), key=lambda r: (-r["age"], yr(r), -r["goals"], r["name"]))
    fam["_stats"] = st
    return st



# v12.6.3 : ---- RECORDS DES COMPÉTITIONS U21 SUR LA FICHE JOUEUR ----
# Les records / rangs des compétitions seniors figurent dans « Rangs et Records Historiques » de la fiche joueur
# (report_generator._player_competition_parts). Ici : même chose pour les compétitions U21 (sélections, Youth League,
# championnats U21), à partir des mêmes statistiques que leurs pages « Records joueurs » (_stats), calculées une fois (cache).
_PLAYER_REC_CACHE = {"key": None, "items": None}


def _all_family_stats():
    """[(clé, famille, stats)] de toutes les compétitions U21 ({prefix}:{slug}), ou [] si aucune source n'est définie."""
    rg = _rg()
    src = rg._COMP_SOURCE or {}
    ctxs = src.get("contexts") or []
    if not ctxs:
        return []
    key = (tuple(c.get("season_label") for c in ctxs), len(src.get("players") or []), len(src.get("coaches") or []))
    if _PLAYER_REC_CACHE["key"] == key:
        return _PLAYER_REC_CACHE["items"]
    ctx = ctxs[-1]
    fams = [family("sel", k, ctx) for k in u21_nations.COMPETITIONS]
    fams.append(family("youth", YOUTH_SLUG, ctx))
    fams += [family("champ", c, ctx) for c in sorted(champ_countries(ctx).values())]
    items = []
    for fam in fams:
        st = dict(_stats(fam))
        st["comp"] = {"title": fam["title"]}
        st["titles_players"] = _title_counter(fam, "players")   # titres des joueurs (trophy_history)
        items.append((f'{fam["prefix"]}:{fam["slug"]}', fam, st))
    _PLAYER_REC_CACHE.update(key=key, items=items)
    return items


def player_records_parts(p):
    """Records et rangs du joueur dans les compétitions U21 : (cartes, lignes), même format que
    report_generator._player_competition_parts (cartes = [(rang, est_sélection, html)], lignes = [<tr>])."""
    rg = _rg()
    items = _all_family_stats()
    if not items:
        return [], []
    fams = {k: f for k, f, _s in items}
    stats = {k: s for k, _f, s in items}
    cards = []
    for r in competition_history.player_records(stats, p.name):
        fam = fams[r["key"]]
        tab = f'{fam["prefix"]}_titres' if r["category"] == "titles" else f'{fam["prefix"]}_joueurs'
        ties = (f' &middot; ex æquo avec {r["ties"]} autre{"s" if r["ties"] > 1 else ""}' if r["ties"] else "")
        if r["category"] in ("young", "old"):
            rank_txt = f'{r["sub"]}{ties}'
        else:
            rank_txt = f'{r["sub"]} &middot; {r["rank"]}{"er" if r["rank"] == 1 else "e"} sur {r["total"]} joueurs classés{ties}'
        cards.append((r["rank"], fam["kind"] == "sel",
                      f'<div class="rank-record"><span class="rank-medal">{rg._RANK_MEDALS.get(r["rank"], "")}</span>'
                      f'<strong>{r["label"]}</strong> — <a href="../{tab}/{fam["slug"]}.html">{fam["title"]}</a>'
                      f'<div class="rank-sub">{rank_txt}</div></div>'))

    def cell(v):
        if not v:
            return '<td class="num"><span class="muted">—</span></td>'
        rank, _total, value, _ties = v
        cls = ' class="rank-top"' if rank <= 3 else ""
        return f'<td class="num">{value:g} <span{cls}>(#{rank})</span></td>'
    top = rg.legend_history.RANK_TOP
    rows = []
    for r in competition_history.player_competition_ranks(stats, p.name):
        if not any(r[c] and r[c][0] <= top for c in ("goals", "assists", "matches", "titles")):
            continue
        fam = fams[r["key"]]
        scope = "Sélections U21" if fam["kind"] == "sel" else ("Championnat U21" if fam["kind"] == "champ" else "Compétition U21 de clubs")
        rows.append(f'<tr><td><a href="../{fam["prefix"]}_joueurs/{fam["slug"]}.html">{fam["title"]}</a>'
                    f'<div class="award-meta">{scope}</div></td>'
                    f'<td><span class="muted">—</span></td><td class="num"><span class="muted">—</span></td>'
                    f'{cell(r["matches"])}{cell(r["goals"])}{cell(r["assists"])}{cell(r["titles"])}'
                    f'<td class="num"><span class="muted">—</span></td></tr>')
    return cards, rows


def _top_scorer_of(fam, ed):
    """(nom, buts, ex æquo?) du meilleur buteur de l'édition, ou None."""
    # v12.6.4 : sélections U21 : meilleur buteur de la PHASE FINALE (résumé de l'édition, comme la page de la compétition)
    if fam["kind"] == "sel" and ed.get("scorers"):
        n, _nat, g = ed["scorers"][0]
        return (n, g, sum(1 for r in ed["scorers"][1:] if r[2] == g))
    top = competition_history.edition_top_scorer(_stats(fam), ed["saison"])
    if top:
        return top
    if ed.get("scorers"):
        n, _nat, g = ed["scorers"][0]
        return (n, g, False)
    return None


# v12.6.3 : meilleur passeur de l'édition (équivalent de _top_scorer_of)
def _top_passer_of(fam, ed):
    """(nom, passes, ex æquo?) du meilleur passeur de l'édition, ou None."""
    # v12.6.4 : sélections U21 : meilleur passeur de la PHASE FINALE (résumé de l'édition)
    if fam["kind"] == "sel" and ed.get("assisters"):
        n, _nat, g = ed["assisters"][0]
        return (n, g, sum(1 for r in ed["assisters"][1:] if r[2] == g))
    top = competition_history.edition_top_passer(_stats(fam), ed["saison"])
    if top:
        return top
    if ed.get("assisters"):
        n, _nat, g = ed["assisters"][0]
        return (n, g, False)
    return None


# --- Onglet 1 : Aperçu ----------------------------------------------------------------------------------------------
def _history_table(fam):
    rg = _rg()
    link = fam["link"]
    rows = ""
    for ed in reversed(fam["eds"]):
        top = _top_scorer_of(fam, ed)
        scorer = (f'{rg._player_link(top[0], depth=1)} <span class="muted">({top[1]} but{"s" if top[1] > 1 else ""}'
                  f'{", ex æquo" if top[2] else ""})</span>') if top else "—"
        # v12.6.3 : colonne « Meilleur passeur de l'édition »
        _tp = _top_passer_of(fam, ed)
        passer = (f'{rg._player_link(_tp[0], depth=1)} <span class="muted">({_tp[1]} passe{"s" if _tp[1] > 1 else ""} D.'
                  f'{", ex æquo" if _tp[2] else ""})</span>') if _tp else "—"
        if fam["kind"] == "champ":
            champ_row = next((r for r in ed["table"] if r["name"] == ed["champion"]), None)
            pts = champ_row["points"] if champ_row else "—"
            runner = link(ed["finaliste"]) if ed.get("finaliste") else "—"
            third = ", ".join(link(d) for d in ed.get("demis") or []) or "—"
            rows += (f'<tr><td>{ed["saison"]}</td><td><span class="badge badge-champion">{link(ed["champion"])}</span></td>'
                     f'<td class="num">{pts}</td><td>{runner}</td><td>{third}</td><td class="num">{len(ed["participants"])}</td><td>{scorer}</td><td>{passer}</td></tr>')   # v12.6.3 : + passer
            continue
        demis = ", ".join(link(d) for d in ed.get("demis") or []) or "—"
        rows += (f'<tr><td>{ed["saison"]}</td><td><span class="badge badge-champion">{link(ed["champion"])}</span></td>'
                 f'<td>{link(ed["finaliste"]) if ed.get("finaliste") else "—"}</td><td>{rg._esc(ed["score"]) if ed.get("score") else "—"}</td>'
                 f'<td>{demis}</td><td class="num">{len(ed["participants"])}</td><td>{scorer}</td><td>{passer}</td></tr>')   # v12.6.3 : + passer
    if fam["kind"] == "champ":
        return ('<h2>Historique des champions</h2><div class="card" style="overflow-x:auto"><table><tr><th>Édition</th><th>Champion</th>'
                '<th class="num">Points</th><th>Vice-champion</th><th>3e place</th><th class="num">Équipes</th>'
                f'<th>Meilleur buteur de l\'édition</th><th>Meilleur passeur de l\'édition</th></tr>{rows}</table></div>')   # v12.6.3 : + passeur
    return ('<h2>Historique des vainqueurs</h2><div class="card" style="overflow-x:auto"><table><tr><th>Édition</th><th>Vainqueur</th>'
            '<th>Finaliste</th><th>Finale</th><th>Demi-finalistes</th><th class="num">Équipes</th>'
            f'<th>Meilleur buteur de l\'édition</th><th>Meilleur passeur de l\'édition</th></tr>{rows}</table></div>')   # v12.6.3 : + passeur


def apercu(fam, season_label, back_href):
    """v12.6.2 : Aperçu d'une compétition U21 : format, synthèse en cartes, historique des vainqueurs."""
    rg = _rg()
    eds = fam["eds"]
    tab = fam["tabs"][0][0]
    body = ""   # v12.6.2 : plus d'encart « Format » sur les fiches de compétitions U21
    if not eds:
        body += _no_data("Aucune édition disputée pour l'instant dans l'historique conservé : la première aura lieu quand le cycle "
                         "le prévoira (ou quand au moins deux équipes pourront jouer).")
        return _fam_page(fam, tab, "Aperçu", body, season_label, back_href)
    link = fam["link"]
    counts = competition_history.title_counts(eds)
    top_team, top_c = sorted(counts.items(), key=lambda kv: (-kv[1]["titres"], -kv[1]["finales"], -kv[1]["demis"], kv[0]))[0]
    streak = competition_history.title_streaks(eds, fam["cadence"])[0]
    last = eds[-1]
    cards = [
        rg._player_career_card_html("Éditions", len(eds), f'de {eds[0]["saison"]} à {last["saison"]}'),
        rg._player_career_card_html("Tenant du titre", link(last["champion"]), last["saison"]),
        rg._player_career_card_html(f"{fam['team_word'].capitalize()} la plus titrée", link(top_team),
                                    f'{top_c["titres"]} titre{"s" if top_c["titres"] > 1 else ""}'),
        rg._player_career_card_html("Titres d'affilée (record)", streak["length"],
                                    f'{link(streak["team"])} ({streak["first"]}'
                                    f'{"" if streak["first"] == streak["last"] else " &rarr; " + streak["last"]})'),
    ]
    best = competition_history.ranking(_stats(fam), "goals", 1)
    if best:
        cards.append(rg._player_career_card_html("Meilleur buteur de l'histoire", rg._player_link(best[0]["name"], depth=1),
                                                 f'{best[0]["value"]} but{"s" if best[0]["value"] > 1 else ""}'))
    # v12.6.3 : carte « Meilleur passeur de l'histoire » (comme le meilleur buteur)
    best_p = competition_history.ranking(_stats(fam), "assists", 1)
    if best_p:
        cards.append(rg._player_career_card_html("Meilleur passeur de l'histoire", rg._player_link(best_p[0]["name"], depth=1),
                                                 f'{best_p[0]["value"]} passe{"s" if best_p[0]["value"] > 1 else ""} D.'))
    # v12.6.7 : la carte « Plus de participations » est retirée de la synthèse (elle reste dans l'onglet Records équipes)
    body += ('<h2>Synthèse</h2><div class="player-stats" style="grid-template-columns:repeat(3,minmax(0,1fr))">' + "".join(cards) + "</div>"
             + _history_table(fam)
             + '<div class="career-note">Historique relu dans les contextes de saison conservés. Les records détaillés sont dans les '
               'onglets suivants.</div>')
    return _fam_page(fam, tab, "Aperçu", body, season_label, back_href)


# --- Onglet 2 : Dernière saison -------------------------------------------------------------------------------------
def _edition_body(fam, ed, season_label):
    rg = _rg()
    link = fam["link"]
    badge_w = "Champion" if fam["kind"] == "champ" else "Vainqueur"
    fin = f'<span class="badge badge-finalist">Finaliste : {link(ed["finaliste"])}</span>' if ed.get("finaliste") and fam["kind"] != "champ" else ""
    out = (f'<div class="card"><span class="badge badge-champion">{badge_w} : {link(ed["champion"])}</span>{fin}'
           f'<div class="match-note">{len(ed["participants"])} équipes {"en phase finale" if fam["kind"] == "sel" else "engagées"}</div></div>')
    groups = ""
    for g in ed["groups"]:
        # v12.6.7 : survol du nom d'une équipe = ses matchs de la phase (infobulle, comme les compétitions seniors)
        gr = "".join(f'<tr><td>{r["rank"]}</td><td>{rg._match_hover(link(r["name"]), r.get("matches"))}</td><td>{r["points"]}</td>'
                     f'{"<td>%+d</td>" % r["gd"] if r.get("gd") is not None else ""}</tr>' for r in g["table"])
        gd_th = "<th>Diff.</th>" if any(r.get("gd") is not None for r in g["table"]) else ""
        groups += (f'<div class="card"><div class="award-title">{rg._esc(g["name"])}</div><table><tr><th>#</th><th>Équipe</th>'
                   f'<th>Pts</th>{gd_th}</tr>{gr}</table></div>')
    if groups:
        out += f'<div class="grid-2">{groups}</div>'
    for lbl, results in ed["rounds"]:
        items = "".join(f'<tr><td>{link(w)}</td><td>{rg._esc(sc)}</td><td>{link(l_)}</td></tr>'
                        for w, l_, sc, _m in (_round_row(r) for r in results))
        out += (f'<div class="card"><div class="award-title">{rg._esc(lbl)}</div><table><tr><th>Vainqueur</th><th>Score</th>'
                f'<th>Battu</th></tr>{items}</table></div>')
    if ed.get("scorers"):
        sc = "".join(f'<tr><td>{i}</td><td>{rg._player_link(n, depth=1)}</td><td>{link(nat)}</td><td>{g}</td></tr>'
                     for i, (n, nat, g) in enumerate(ed["scorers"][:5], start=1))   # v12.6.4 : top 5
        out += (f'<div class="card"><div class="award-title">Meilleurs buteurs</div><table><tr><th>#</th><th>Joueur</th>'
                f'<th>Sélection</th><th>Buts</th></tr>{sc}</table></div>')
    # v12.6.3 : meilleurs passeurs de l'édition (comme les meilleurs buteurs)
    if ed.get("assisters"):
        sc = "".join(f'<tr><td>{i}</td><td>{rg._player_link(n, depth=1)}</td><td>{link(nat)}</td><td>{g}</td></tr>'
                     for i, (n, nat, g) in enumerate(ed["assisters"][:5], start=1))   # v12.6.4 : top 5
        out += (f'<div class="card"><div class="award-title">Meilleurs passeurs</div><table><tr><th>#</th><th>Joueur</th>'
                f'<th>Sélection</th><th>Passes D.</th></tr>{sc}</table></div>')
    if ed["saison"] == season_label:
        if fam["kind"] == "youth":
            out += (f'<div class="match-note"><a href="../u21/youth_league_{_season_slug(season_label)}.html">'
                    'Voir la page détaillée de la saison (buteurs, compositions) &rarr;</a></div>')
        elif fam["kind"] == "champ":
            out += (f'<div class="match-note"><a href="../u21/u21_{country_slug(fam["country"])}_d1_{_season_slug(season_label)}.html">'
                    'Voir la page détaillée de la saison &rarr;</a></div>')
    return out


def derniere(fam, season_label, back_href):
    """v12.6.2 : « Dernière saison » : résumé de la dernière édition en date."""
    tab = fam["tabs"][1][0]
    if not fam["eds"]:
        return _empty(fam, tab, "Dernière saison", season_label, back_href)
    ed = fam["eds"][-1]
    note = ""
    if ed["saison"] != season_label:
        note = f'<div class="match-note">Pas d\'édition cette saison ({season_label}) : dernière édition connue en {ed["saison"]}.</div>'
    return _fam_page(fam, tab, "Dernière saison", f'{note}<h2>Édition {ed["saison"]}</h2>{_edition_body(fam, ed, season_label)}',
                     season_label, back_href)


# --- Onglet 3 : Records joueurs (toutes les compétitions U21) ---------------------------------------------------------
def joueurs(fam, season_label, back_href):
    """v12.6.2 : « Records joueurs » (identique à la fiche senior) : buteurs, passeurs, recordmen de matchs, plus jeunes / plus vieux
    buteurs, + record de buts sur une édition. Disponible pour les sélections U21, la Youth League et les championnats U21."""
    rg = _rg()
    tab = f'{fam["prefix"]}_joueurs'
    if not fam["eds"]:
        return _empty(fam, tab, "Records joueurs", season_label, back_href)
    st = _stats(fam)
    if not st["players"]:
        return _fam_page(fam, tab, "Records joueurs",
                         _no_data("Aucune statistique de joueur enregistrée pour cette compétition dans l'historique conservé "
                                  "(buts, passes et matchs ne sont connus que pour les saisons dont le détail des matchs est conservé)."),
                         season_label, back_href)
    top = competition_history.TOP_N
    age_n = competition_history.TOP_AGE
    body = (
        rg._comp_ranking_table_html("Meilleurs buteurs", competition_history.ranking(st, "goals", top), "Buts", "Aucun but enregistré dans cette compétition.")
        + rg._comp_ranking_table_html("Meilleurs passeurs", competition_history.ranking(st, "assists", top), "Passes D.", "Aucune passe décisive enregistrée.")
        + rg._comp_ranking_table_html("Recordmen de matchs", competition_history.ranking(st, "matches", top), "Matchs", "Aucun match enregistré.")
        + rg._comp_age_table_html("Plus jeunes buteurs", (st.get("age_young") or [])[:age_n], "Aucun buteur dont l'âge est connu.")
        + rg._comp_age_table_html("Plus vieux buteurs", (st.get("age_old") or [])[:age_n], "Aucun buteur dont l'âge est connu."))
    best = sorted(((v["goals"], n, v["team"], s_) for (n, s_), v in st["scorer_seasons"].items()), key=lambda r: (-r[0], r[3], r[1]))[:10]
    if best:
        rows = "".join(f'<tr><td class="num">{i}</td><td>{rg._player_link(n, depth=1)}</td><td>{fam["link"](t) if fam["kind"] != "sel" else rg._team_link(t, depth=1)}</td>'
                       f'<td>{s_}</td><td class="num"><strong>{g}</strong></td></tr>' for i, (g, n, t, s_) in enumerate(best, start=1))
        body += ('<h2>Record de buts sur une édition</h2><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th>'
                 f'<th>Joueur</th><th>Équipe</th><th>Édition</th><th class="num">Buts</th></tr>{rows}</table></div>')
    # v13.5.12 : Top 5 des buts les plus rapides / les plus lointains de la compétition U21 (Euro U21, Youth League, championnats U21...),
    #            registres competition_fast_goals / competition_far_goals du contexte (entrée nommée comme le titre de la compétition ;
    #            les équipes y sont nommées « France U21 » / « Arsenal U21 », que fam["link"] ou nation_u21_link savent lier)
    _ctx = fam.get("context") or {}
    _comp = {"title": fam["title"], "event": fam.get("label")}
    _link_team = ((lambda n, depth=1: nation_u21_link(n[:-4] if n.endswith(" U21") else n, depth))
                  if fam["kind"] == "sel" else (lambda n, depth=1: fam["link"](n, depth)))
    body += (rg._top_5_fast_goals_html(far_goals.find_competition_entry(_ctx.get("competition_fast_goals"), _comp),
                                       entity_label="de la compétition", team_link_fn=_link_team, show_team=True)
             + rg._top_5_far_goals_html(far_goals.find_competition_entry(_ctx.get("competition_far_goals"), _comp),
                                        entity_label="de la compétition", team_link_fn=_link_team, show_team=True))
    body += ('<div class="career-note">Buts, passes et matchs sont relus dans le détail des matchs de chaque édition conservée'
             + (' (statistiques de sélection U21 de chaque joueur suivi par le jeu ; les joueurs de plus de 21 ans autorisés aux Jeux Olympiques sont inclus)'
                if fam["kind"] == "sel" else ' (tous les matchs de la compétition, phases de groupes et élimination directe)')
             + '. L\'âge est celui du joueur lors de la saison ; chaque joueur n\'apparaît qu\'une fois dans les classements d\'âge.</div>')
    return _fam_page(fam, tab, "Records joueurs", body, season_label, back_href)


# --- Onglet 4 : Records équipes -------------------------------------------------------------------------------------
def _team_rows(fam, title, rows, value_label, note=""):
    if not rows:
        return ""
    body = "".join(f'<tr><td class="num">{i}</td><td>{fam["link"](r["team"])}</td><td>{r["saison"]}</td>'
                   f'<td class="num"><strong>{r["value"]}</strong></td><td>{r.get("group") or "—"}</td></tr>' for i, r in enumerate(rows, start=1))
    return (f'<h3>{title}</h3><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th><th>Équipe</th><th>Saison</th>'
            f'<th class="num">{value_label}</th><th>Groupe</th></tr>{body}</table></div>{note}')


def equipes(fam, season_label, back_href):
    """v12.6.2 : « Records équipes » : points en phase de groupes / championnat, plus large victoire, plus de buts, participations."""
    rg = _rg()
    tab = f'{fam["prefix"]}_equipes'
    if not fam["eds"]:
        return _empty(fam, tab, "Records équipes", season_label, back_href)
    link = fam["link"]
    phase = "championnat" if fam["kind"] == "champ" else "phase de groupes"
    rows = []
    for ed in fam["eds"]:
        for g in ed["groups"]:
            for r in g["table"]:
                rows.append({"team": r["name"], "saison": ed["saison"], "value": r["points"], "group": g["name"],
                             "champion": r["name"] == ed["champion"], "gd": r.get("gd")})
    body = ""
    if rows:
        body += f"<h2>Points en {phase}</h2>"
        best = sorted(rows, key=lambda r: (-r["value"], r["saison"], r["team"]))[:10]
        body += _team_rows(fam, f"Record de points en {phase}", best, "Points")
        if fam["kind"] != "champ":
            worst = sorted(rows, key=lambda r: (r["value"], r["saison"], r["team"]))[:5]
            body += _team_rows(fam, f"Plus faibles totaux de points en {phase}", worst, "Points")
        champs = sorted((r for r in rows if r["champion"]), key=lambda r: (r["value"], r["saison"]))[:5]
        body += _team_rows(fam, f"Champions les moins bien classés en {phase}" if fam["kind"] != "champ" else "Champions aux plus faibles totaux",
                           champs, "Points")
        with_gd = [r for r in rows if r["gd"] is not None]
        if with_gd and fam["kind"] != "sel":   # v12.6.7 : bloc retiré pour les compétitions de sélections U21
            body += _team_rows(fam, "Meilleures différences de buts", sorted(with_gd, key=lambda r: (-r["gd"], r["saison"], r["team"]))[:5],
                               "Diff.")
    # v12.6.7 : partie « Buts » (comme les compétitions seniors) : buts marqués / encaissés par équipe et par édition
    st = dict(_stats(fam))
    if fam["kind"] == "sel":
        st["min_matches"] = 3
    elif fam["kind"] == "youth":
        st["min_matches"] = 6
    else:
        sizes = [len(g["table"]) for ed in fam["eds"] for g in ed["groups"] if g.get("table")]
        st["min_matches"] = max(1, 2 * (min(sizes) - 1)) if sizes else None   # championnat aller-retour
    rec = competition_history.team_records(st)
    if st.get("min_matches") and (rec["goals_for_max"] or rec["goals_for_min"] or rec["goals_against_min"]):
        mm = st["min_matches"]
        body += "<h2>Buts</h2>"
        body += rg._comp_team_rows_html("Plus de buts marqués sur une édition", rec["goals_for_max"], "Buts marqués", "gf", extra="played")
        body += rg._comp_team_rows_html("Plus faible nombre de buts marqués", rec["goals_for_min"], "Buts marqués", "gf", extra="played")
        body += rg._comp_team_rows_html(
            "Plus faible nombre de buts encaissés", rec["goals_against_min"], "Buts encaissés", "ga", extra="played",
            note=(f'<div class="career-note">Équipes ayant disputé au moins {mm} match{"s" if mm > 1 else ""} sur l\'édition '
                  f'(pour comparer des parcours comparables) ; le nombre de matchs disputés est indiqué.</div>'))
    # un seul match : plus large victoire / plus de buts (tours à élimination directe)
    matches = []
    for ed in fam["eds"]:
        for lbl, res in ed["rounds"]:
            for w, l_, sc, _m in (_round_row(r) for r in res):
                s = _score_of(sc)
                if s:
                    matches.append({"saison": ed["saison"], "tour": lbl, "w": w, "l": l_, "a": s[0], "b": s[1]})
    if matches:
        wide = max(matches, key=lambda m: (m["a"] - m["b"], m["a"]))
        goals = max(matches, key=lambda m: (m["a"] + m["b"], m["a"] - m["b"]))
        cards = "".join(rg._player_career_card_html(t, f'{m["a"]}&ndash;{m["b"]}',
                        f'{m["saison"]} &middot; {rg._esc(m["tour"])}<br/>{link(m["w"])} {m["a"]}&ndash;{m["b"]} {link(m["l"])}')
                        for t, m in (("Plus large victoire (élimination directe)", wide), ("Le plus de buts en un match", goals)))
        body += f'<h2>Un seul match</h2><div class="player-stats">{cards}</div>'
    # participations
    tc = competition_history.title_counts(fam["eds"])
    parts = {}
    for ed in fam["eds"]:
        for n in ed["participants"]:
            parts[n] = parts.get(n, 0) + 1
    order = sorted(parts, key=lambda n: (-parts[n], -tc.get(n, {}).get("titres", 0), n))[:10]
    if order:
        prow = "".join(f'<tr><td class="num">{i}</td><td>{link(n)}</td><td class="num"><strong>{parts[n]}</strong></td>'
                       f'<td class="num">{tc.get(n, {}).get("titres", 0)}</td><td class="num">{tc.get(n, {}).get("finales", 0)}</td></tr>'
                       for i, n in enumerate(order, start=1))
        body += ('<h2>Plus de participations</h2><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th><th>Équipe</th>'
                 f'<th class="num">Participations</th><th class="num">Titres</th><th class="num">Finales perdues</th></tr>{prow}</table></div>')
    body += ('<div class="career-note">Records calculés sur les saisons conservées dans l\'historique. '
             + ("Les classements de poules ne détaillent pas les buts de la Youth League. " if fam["kind"] == "youth" else "")
             + ("Pays scindé en poules : chaque poule compte comme un classement. " if fam["kind"] == "champ" else "") + "</div>")
    return _fam_page(fam, tab, "Records équipes", body, season_label, back_href)


# --- Onglet 5 : Titres ----------------------------------------------------------------------------------------------
def titres(fam, season_label, back_href):
    """v12.6.2 : « Titres » : équipes les plus titrées, séries de titres d'affilée, joueurs et entraîneurs les plus titrés."""
    rg = _rg()
    tab = fam["tabs"][-1][0]
    eds = fam["eds"]
    if not eds:
        return _empty(fam, tab, "Titres", season_label, back_href, "Aucune édition dans l'historique conservé : pas encore de palmarès.")
    link = fam["link"]
    lg = fam["kind"] == "champ"
    counts = competition_history.title_counts(eds)
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1]["titres"], -kv[1]["finales"], -kv[1]["demis"], kv[0]))
    team_rows = "".join(
        f'<tr><td class="num">{i}</td><td>{link(team)}</td><td class="num"><strong>{c["titres"]}</strong></td>'
        f'<td class="num">{c["finales"]}</td><td class="num">{c["demis"]}</td><td>{", ".join(c["saisons"]) or "—"}</td></tr>'
        for i, (team, c) in enumerate(ranked[:15], start=1) if c["titres"] or c["finales"])
    teams_html = ('<h2>Équipes les plus titrées</h2><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th>'
                  f'<th>Équipe</th><th class="num">Titres</th><th class="num">{"Places de vice-champion" if lg else "Finales perdues"}</th>'
                  f'<th class="num">{"Places de 3e" if lg else "Demi-finales perdues"}</th><th>Saisons des titres</th></tr>{team_rows}</table></div>')
    streaks = competition_history.title_streaks(eds, fam["cadence"])[:5]
    srows = "".join(
        f'<tr><td class="num">{i}</td><td>{link(x["team"])}</td><td class="num"><strong>{x["length"]}</strong></td>'
        f'<td>{x["first"]}{"" if x["first"] == x["last"] else " &rarr; " + x["last"]}</td></tr>' for i, x in enumerate(streaks, start=1))
    note = '<div class="career-note">Aucune équipe n\'a encore enchaîné deux titres.</div>' if streaks[0]["length"] < 2 else ""
    streaks_html = ('<h2>Plus de titres de champion d\'affilée</h2><div class="card"><table><tr><th class="num">#</th><th>Équipe</th>'
                    f'<th class="num">Titres d\'affilée</th><th>Période</th></tr>{srows}</table></div>{note}'
                    f'<div class="career-note">Deux titres sont consécutifs s\'ils sont remportés lors d\'éditions successives (une édition '
                    f'tous les {fam["cadence"]} an{"s" if fam["cadence"] > 1 else ""}) ; une édition absente de l\'historique interrompt la série.</div>')
    players_html = rg._comp_titles_table_html(
        "Joueurs les plus titrés", competition_history.titles_ranking(_title_counter(fam, "players")),
        lambda n: rg._player_link(n, depth=1), "Aucun titre de joueur enregistré dans le palmarès détaillé.")
    coaches_html = rg._comp_titles_table_html(
        "Sélectionneurs les plus titrés" if fam["kind"] == "sel" else "Entraîneurs les plus titrés",
        competition_history.titles_ranking(_title_counter(fam, "coaches")),
        lambda n: rg._coach_link(n, depth=1), "Aucun titre d'entraîneur enregistré dans le palmarès détaillé.",
        note='<div class="career-note">Les titres viennent du palmarès daté (trophy_history) des joueurs et des entraîneurs.</div>')
    return _fam_page(fam, tab, "Titres", teams_html + streaks_html + players_html + coaches_html, season_label, back_href)


# --- Pages par famille (point d'entrée des builders enregistrés dans le site) -----------------------------------------
def comp_apercu_html(key, season_label, context, back_href):
    return apercu(family("sel", key, context), season_label, back_href)


def youth_apercu_html(season_label, context, back_href):
    return apercu(family("youth", YOUTH_SLUG, context), season_label, back_href)


def champ_apercu_html(country, season_label, context, back_href):
    return apercu(family("champ", country, context), season_label, back_href)




# ---------------------------------------------------------------------------------------------------------------------
# Enregistrement dans le site (viewer) + entrées de la barre de recherche
# ---------------------------------------------------------------------------------------------------------------------
# ---------------------------------------------------------------------------------------------------------------------
# v13.6.1 : onglet « Relation » : hiérarchie du brassard et des tireurs (penalty / coup franc) de la sélection U21 (Top 5 de chacun)
# ---------------------------------------------------------------------------------------------------------------------
def relation_html(nation, season_label, context, player_list, back_href):
    rg = _rg()
    squad = squad_of(nation, context, player_list, season_label)
    if not squad:
        body = _no_data("Aucune sélection retenue pour cette nation cette saison.")
    else:
        body = rg._relation_block_html(f"Sélection {team_name(nation)}", squad, "u21") + rg._RELATION_NOTE
    return _shell(nation, season_label, back_href, "u21_nation_relation", f"Relation — Brassard et tireurs — Saison {season_label}", body)


# v12.6.2 : register_nation_pages : + onglet « Record » (u21_nation_records)
def register_nation_pages(site, nation_names, season_label, context, player_list, back_href, history, coach_list_fn=None):
    """Enregistre les onglets de la fiche Sélection U21 (dossiers de NATION_TABS) dans le LazySite `site`.
    nation_names : {slug: nom de nation}."""
    builders = {
        "u21_nation": lambda n: apercu_html(n, season_label, context, player_list, back_href),
        "u21_nation_effectif": lambda n: effectif_html(n, season_label, context, player_list, back_href),
        "u21_nation_matchs": lambda n: matchs_html(n, season_label, context, back_href),
        "u21_nation_palmares": lambda n: palmares_html(n, season_label, context, back_href),
        "u21_nation_records": lambda n: records_html(n, season_label, context, back_href),   # v12.6.2
        "u21_nation_relation": lambda n: relation_html(n, season_label, context, player_list, back_href),   # v13.6.1
        "u21_nation_autres": lambda n: autres_html(n, season_label, context, player_list, back_href),   # v12.6.2
        "u21_nation_selectionneur": lambda n: selectionneur_html(n, season_label, context, back_href),
        "u21_nation_legendes": lambda n: legendes_html(n, season_label, context, back_href),   # v12.6.2
        "u21_nation_exportateur": lambda n: exportateur_html(n, season_label, context, back_href),   # v12.6.2
    }
    for folder, builder in builders.items():
        site.add_entities(folder, nation_names.get, builder, "sélection U21", back_href, season_label)


# v12.6.2 : register_competition_pages : 5 onglets (Aperçu / Dernière saison / Records joueurs / Records équipes / Titres)
def register_competition_pages(site, season_label, context, back_href):
    """Enregistre les onglets de la fiche d'une compétition de sélections U21 (clés de u21_nations.COMPETITIONS)."""
    builders = {
        "u21_comp": lambda k: apercu(family("sel", k, context), season_label, back_href),
        "u21_comp_derniere": lambda k: derniere(family("sel", k, context), season_label, back_href),
        "u21_comp_joueurs": lambda k: joueurs(family("sel", k, context), season_label, back_href),
        "u21_comp_equipes": lambda k: equipes(family("sel", k, context), season_label, back_href),
        "u21_comp_titres": lambda k: titres(family("sel", k, context), season_label, back_href),
    }
    lookup = lambda slug: slug if slug in u21_nations.COMPETITIONS else None
    for folder, builder in builders.items():
        site.add_entities(folder, lookup, builder, "compétition U21", back_href, season_label)


# v12.6.2 : register_club_u21_pages : Youth League et championnats U21 passent aussi à la fiche senior (Aperçu / Dernière saison / Records équipes / Titres)
def register_club_u21_pages(site, season_label, context, back_href):
    """Enregistre les fiches Youth League (slug unique) et championnats U21 nationaux (slug = pays) dans le LazySite."""
    youth = {
        "u21_youth": lambda _k: apercu(family("youth", YOUTH_SLUG, context), season_label, back_href),
        "u21_youth_derniere": lambda _k: derniere(family("youth", YOUTH_SLUG, context), season_label, back_href),
        "u21_youth_joueurs": lambda _k: joueurs(family("youth", YOUTH_SLUG, context), season_label, back_href),   # v12.6.2
        "u21_youth_equipes": lambda _k: equipes(family("youth", YOUTH_SLUG, context), season_label, back_href),
        "u21_youth_titres": lambda _k: titres(family("youth", YOUTH_SLUG, context), season_label, back_href),
    }
    for folder, builder in youth.items():
        site.add_entities(folder, lambda slug: YOUTH_SLUG if slug == YOUTH_SLUG else None, builder, "Youth League", back_href, season_label)
    countries = champ_countries(context)
    champ = {
        "u21_champ": lambda c: apercu(family("champ", c, context), season_label, back_href),
        "u21_champ_derniere": lambda c: derniere(family("champ", c, context), season_label, back_href),
        "u21_champ_joueurs": lambda c: joueurs(family("champ", c, context), season_label, back_href),   # v12.6.2
        "u21_champ_equipes": lambda c: equipes(family("champ", c, context), season_label, back_href),
        "u21_champ_titres": lambda c: titres(family("champ", c, context), season_label, back_href),
    }
    for folder, builder in champ.items():
        site.add_entities(folder, countries.get, builder, "championnat U21", back_href, season_label)


def club_u21_search_entries(context):
    """Entrées de recherche (type "v") : Youth League + un championnat U21 par pays ayant des équipes U21."""
    out = [["v", "Youth League", f"u21_youth/{YOUTH_SLUG}.html", "Équipes U21 de clubs"]]
    for slug, country in sorted(champ_countries(context).items(), key=lambda kv: kv[1]):
        out.append(["v", f"Championnat U21 ({country})", f"u21_champ/{slug}.html", country])
    return out


def competition_search_entries():
    """[type "v", libellé, « u21_comp/<clé>.html », info] pour chaque compétition de sélections U21."""
    # le libellé de recherche précise « U21 » (ex. « Jeux Olympiques (U21) ») pour ne pas être confondu avec une compétition senior
    return [["v", spec["label"] if "U21" in spec["label"] else f'{spec["label"]} (U21)', f"u21_comp/{key}.html", "Sélections U21"]
            for key, spec in u21_nations.COMPETITIONS.items()]


def search_entries(nation_names, context):
    """[type "u", « France U21 », « u21_nation/<slug>.html », info] pour chaque nation (211 sélections U21)."""
    out = []
    by_name = {n.nom: n for n in (context.get("nation_list") or [])}
    for slug, name in nation_names.items():
        n = by_name.get(name)
        out.append(["u", team_name(name), f"u21_nation/{slug}.html", f"Sélection espoirs · {n.cont}" if n else "Sélection espoirs"])
    return out
