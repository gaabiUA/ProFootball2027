"""
Génère un rapport HTML autonome (CSS inclus, graphiques en PNG encodés en base64,
donc un seul fichier .html à ouvrir dans un navigateur) pour une saison simulée.

En plus du rapport principal, ce module génère une page de détail cliquable pour
chacune des 3 coupes d'Europe (Champions League, Europa League, Conference League).
"""

import economy
import base64
from html import escape as _esc
import io
import os
import random
import re

import matplotlib
matplotlib.use("Agg")  # pas d'affichage interactif, juste génération d'images
import matplotlib.pyplot as plt

import playing_time
import club_rank_history
# v13.4.0 : système de Calendrier (dates réelles de tous les matchs de la saison, pauses internationales)
import calendar_season
# v13.5.0 : fiche de match (page match/<id>.html, minutes de buts cohérentes avec les compositions)
import match_sheet
import match_anim   # v13.7.3 : animation des buts du top 3 du Prix Puskas (CSS / lecteur de match_anim)
import puskas_text   # v13.7.3 : phrase du geste recalculée d'après le but de la fiche de match finale
import json   # v13.7.3
import match_records   # v13.5.8 : badges « record » des fiches de match
import calendar_load   # v13.5.8 : charge calendaire des clubs (onglet calendrier)
import urllib.parse   # v13.5.0 : liens vers les fiches d'autres saisons
import football_groups
# v13.2.0 : rivalités entre clubs (fiches de championnat et fiches club) -- cf. rivalries.py
import rivalries
# v13.3.0 : rivalités entre joueurs (onglet « Relation » de la fiche joueur) -- cf. player_rivalries.py
import player_rivalries
import set_pieces   # v13.6.1 : hiérarchie des tireurs (onglet « Relation » des fiches club / nation / U21)
import season_extras   # v13.9.0 : détail de saison des joueurs (joueur du match, penaltys, par compétition, matchs manqués)
import contracts
import shirt_numbers   # v11.7.0 : numéros de maillot (colonnes N°, fiche joueur)
import national_post   # v12.1.0 : poste temporaire en sélection (affichage fiche nation)
import reserve_teams
import u21_teams   # v12.5.0 : équipes U21
import u21_nations   # v12.6.0 : sélections nationales U21
import u21_pages   # v12.6.1 : fiches recherchables des sélections U21, compétitions U21, championnats U21, Youth League
import potential   # v12.2.0 : plafond de valeur, trajectoire théorique et prévisions
import academy   # v12.9.0 : centre de formation (note du club, onglet « Autres équipes » ; ligne de formation, fiche joueur)
import uefa_coef   # v13.0.0 : classement UEFA sur 5 saisons (liste des clubs, courbe, onglet « Évolution »)
import league_registry   # v13.0.7 : (clé, nom, pays) des championnats (liste des championnats = valeur d'association)
from coaches import NATION_TROPHY_KINDS
import player_history   # v12.6.3 : constantes U21 (badges des distinctions des compétitions U21)
from player_history import (
    trophy_history_of, award_history_of, AWARD_FIELDS, NATION_TITLE_ATTRS,
    SCORER_AWARD_FIELDS, MVP_AWARD_FIELDS, TOTC_AWARD_FIELDS,
    YOUNG_AWARD_FIELDS,   # v12.14.0 : Jeune de l'année du championnat
    total_individual_awards,
)
# 7.2 "Captain Update" : Top 5 Buteurs all-time (club et nation), cf.
# match.py::TopButeurs / credit_buteur / get_top_buteurs.
from match import get_top_buteurs, get_top_passeurs, get_top_matchs, get_top_capitanat, get_top_trophees
# Records d'âge (plus jeune / plus vieux joueur d'un club ou d'une nation), cf.
# match.py::RecordsAge / credit_age / get_records_age.
from match import get_records_age, get_records_club
# v13.5.5 : badge « but le plus rapide » (registres, classement, badges d'un joueur)
import fast_goals
# v13.5.11 : badge « but le plus lointain » (registres, classement, badges d'un joueur, buts de la saison) -- cf. far_goals.py
import far_goals
# 11.2.0 : historique / records des sélections (déduits des contextes de saison).
import nation_history
# 11.2.2 : historique des sélectionneurs / entraîneurs (onglet « Sélectionneur »).
import coach_history
# v12.5.4 : onglet Palmarès des fiches Joueur : les titres U21 (Championnat U21, Youth League) sont intégrés au tableau et au Total des trophées.
# v11.6.0 : historique et records des COMPÉTITIONS (coupes d'Europe et sélections), cf. competition_history.py.
# v11.6.1 : les fiches compétition ne sont plus sur l'Accueil : lien depuis les pages existantes de chaque compétition.
import competition_history
# 11.2.3 : légendes de club / de sélection (onglet « Légendes »).
import legend_history
# v11.9.1 : onglet « Exportateur » de la fiche nation (clubs fournisseurs, pyramide, classement des exportateurs).
import exporter_history   # v11.9.1
# v11.6.0 : fiche COMPÉTITION (coupes d'Europe + compétitions de sélections : Aperçu / Records joueurs / Records équipes / Titres,
# cf. _COMP_TABS) et records de compétition sur l'onglet Palmarès des fiches Joueur (cf. _player_competition_records_html).
# v11.4.5 : onglet « Joueurs » de la fiche entraîneur (joueurs les plus utilisés, jeunes lancés, meilleures recrues, flops).
# v11.5.0 : fiche ENTRAÎNEUR / SÉLECTIONNEUR refaite en 7 onglets (Aperçu / Matchs / Statistiques / Palmarès / Parcours /
# Négatif / Style & Tactique, cf. _COACH_TABS) sur le modèle de la fiche Joueur ; mention « Ancien joueur » avec lien vers la
# fiche du joueur retraité (cf. _coach_former_player_html) à la place de l'ancien carton « Passé de joueur ».
# v11.4.1 : fiche Joueur RETRAITÉ terminée (suite de la v11.4.0) : onglets Stats / Palmarès / Transferts / Négatif 100 %
# historiques -- plus de « Saison X » ni de statut actuel, bloc « Dernière saison » (cf. _retired_last_season_html),
# textes de carrière terminée, et plus de pages Matchs / Statistiques / Rôle & Position générées pour un retraité.
# v11.3.12 : onglet 7 « Rôle & Position » de la fiche Joueur : Brassard & historique de statut / temps de jeu
# (titularisations, minutes), puis classement au poste et profils proches, cf. _player_role_page_html.
# v11.3.10 : onglet 3 « Statistiques » de la fiche Joueur enrichi : Face-à-face (adversaires préférés,
# hat-tricks / doublés, meilleur match) et Courbes d'évolution (note, valeur, buts, matchs par saison,
# pic de carrière, progression et déclin), cf. _player_face_a_face_html / _player_evolution_html.
# v11.3.9 : onglet « Aperçu » de la fiche Joueur : + 2 blocs synthétiques de la saison en cours --
# Duo / Partenaire (coéquipier le plus longtemps sur le terrain avec le joueur) et Rivalité
# (adversaire le plus rencontré), cf. _player_duo_partner / _player_rivalry / _player_apercu_duo_rivalry_html.
# v11.3.8 : onglet 6 « Négatif » de la fiche Joueur (historique et suivi des blessures et des suspensions,
# cf. _player_negatif_page_html).
# v11.3.7 : onglet 5 « Transferts » de la fiche Joueur (historique détaillé, coach qui a fait venir le joueur,
# mouvements internes réserve / équipe première, cf. _player_transferts_page_html).
# v11.3.6 : onglet 4 « Palmarès » de la fiche Joueur (distinctions, palmarès collectif, rangs et records
# historiques avec badges Légende / Légende immortelle club ET sélection, historique des saisons).
# v11.3.5 : onglet 3 « Statistiques » de la fiche Joueur (Carrière All-Time en club + Nation All-Time
# en sélection, cf. _player_stats_page_html).
# v11.3.0 : fiche Joueur refaite avec un système d'onglets (cf. _PLAYER_TABS) ; onglet « Aperçu » :
# 5 blocs d'identité, stats de la saison (club + sélection), résultats club / sélection, distinctions.
# 11.2.6 : Top 3 Adversaires Favoris / Victimes Préférées / Bêtes Noires dans le Bloc Résultats
# de l'onglet Record (cf. _opponents_tops_html, nation_history.opponent_rankings).
# 11.2.5 : badges Légende / Légende immortelle sur les fiches Joueur et Retraité,
# cf. _player_legend_badges_html et legend_history.player_legends.
# 11.2.4 : onglet Record des fiches Club et Nation divisé en 2 gros blocs (Résultats / Joueurs),
# cf. _record_bloc_html, _club_classements_html, _nation_classements_html.


def _bar_chart_base64(labels, values, title, color="#4C72B0"):
    fig, ax = plt.subplots(figsize=(7, 4), dpi=130)
    y_pos = range(len(labels))
    ax.barh(y_pos, values, color=color)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9)
    ax.invert_yaxis()  # rang 1 en haut
    ax.set_title(title, fontsize=12, weight="bold")
    ax.set_xlabel("Niveau (nv)")
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("ascii")


def _trend_chart_base64(history, club_name):
    """Courbe d'évolution du niveau ('nv') d'un club à travers les saisons déjà
    simulées (nécessite l'historique complet, pas seulement la saison courante)."""
    seasons = [h["season_label"] for h in history]
    values = []
    for h in history:
        found = next((c.get("uefa", c["nv"]) for c in h["top_clubs"] if c["name"] == club_name), None)   # v13.0.0 : valeur UEFA
        values.append(found)
    if all(v is None for v in values):
        return None

    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=130)
    ax.plot(seasons, values, marker="o", color="#C44E52")
    ax.set_title(f"Évolution de {club_name} (classement UEFA)", fontsize=11, weight="bold")
    ax.set_ylabel("Valeur UEFA")   # v13.0.0
    ax.tick_params(axis="x", rotation=45)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("ascii")


_RANK_LEVEL_COLORS = {1: "#8fb4ff", 2: "#e8b94c", 3: "#c39bd3"}


def _club_rank_chart_base64(rows, club_name):
    """11.1.0 : graphique des classements du club en championnat (axe X : saisons
    "26/27", axe Y : place, 1re en haut). `rows` vient de club_rank_history.

    Gestion des promotions/relégations : l'axe Y est une « pyramide » continue.
    Chaque division visitée sur la période occupe une bande (D1 en haut, D2
    dessous, ...) de la hauteur de son nombre d'équipes ; la place reste celle
    DANS la division (graduations 1, 5, 10...), et une relégation se voit donc
    comme une chute sous la bande de D1. Le trait entre deux saisons de
    divisions différentes est en pointillés (vert = promotion, rouge =
    relégation). Une saison sans classement (trou) interrompt la ligne."""
    if not rows:
        return None
    levels = sorted({r["level"] for r in rows if r["level"] is not None})
    sizes = {lv: max(r["size"] for r in rows if r["level"] == lv) for lv in levels}
    # Bandes compactées : la division la plus haute visitée garde sa taille
    # complète (la zone de relégation y compte) ; les divisions inférieures
    # ne descendent que jusqu'à la pire place atteinte (+3), pour ne pas
    # gaspiller la moitié du graphique.
    for lv in levels[1:]:
        worst = max(r["rank"] for r in rows if r["level"] == lv)
        sizes[lv] = min(sizes[lv], max(6, worst + 3))
    offsets, total = {}, 0
    for lv in levels:
        offsets[lv] = total
        total += sizes[lv]

    def ypos(r):
        return offsets[r["level"]] + r["rank"]

    fig_h = min(6.5, max(3.4, 2.6 + total * 0.07))
    fig, ax = plt.subplots(figsize=(7.5, fig_h), dpi=130)
    bg, fg, grid = "#171a20", "#e8e8ec", "#2a2f3a"
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)

    for i, lv in enumerate(levels):
        lo, hi = offsets[lv] + 0.5, offsets[lv] + sizes[lv] + 0.5
        ax.axhspan(lo, hi, facecolor="#1f2430" if i % 2 == 0 else "#14171c", zorder=0)
        if i:
            ax.axhline(lo, color=grid, linewidth=1, zorder=1)
        last = next(r for r in reversed(rows) if r["level"] == lv)
        ax.text(1.01, (lo + hi) / 2, last["division"], transform=ax.get_yaxis_transform(),
                va="center", ha="left", fontsize=8, color=_RANK_LEVEL_COLORS.get(lv, "#9aa0ab"))

    xs = list(range(len(rows)))
    for i in range(len(rows) - 1):
        a, b = rows[i], rows[i + 1]
        if a["level"] is None or b["level"] is None:
            continue
        if a["level"] == b["level"]:
            ax.plot([i, i + 1], [ypos(a), ypos(b)], color=_RANK_LEVEL_COLORS.get(a["level"], "#9aa0ab"),
                    linewidth=2, zorder=2)
        else:
            col = "#a4e8b5" if b["level"] < a["level"] else "#e8a4a4"
            ax.plot([i, i + 1], [ypos(a), ypos(b)], color=col, linewidth=2, linestyle=(0, (4, 3)), zorder=2)

    for i, r in enumerate(rows):
        if r["level"] is None:
            continue
        champion = r["level"] == 1 and r["rank"] == 1
        ax.plot([i], [ypos(r)], marker="*" if champion else "o", markersize=15 if champion else 7,
                color="#f0cf6a" if champion else _RANK_LEVEL_COLORS.get(r["level"], "#9aa0ab"),
                markeredgecolor=bg, zorder=3)
        ax.annotate(str(r["rank"]), (i, ypos(r)), textcoords="offset points", xytext=(0, 9 if not champion else 11),
                    ha="center", fontsize=8, color=fg)

    ticks, labels = [], []
    for lv in levels:
        for rk in [1] + list(range(5, sizes[lv] + 1, 5)):
            ticks.append(offsets[lv] + rk)
            labels.append(str(rk))
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels)
    ax.set_ylim(total + 0.5, -0.6)         # 1re place en haut (marge pour l'étoile du champion)
    ax.set_xlim(-0.5, len(rows) - 0.5)
    ax.set_xticks(xs)
    ax.set_xticklabels([r["short"] for r in rows])
    ax.tick_params(colors=fg, labelsize=8)
    for sp in ax.spines.values():
        sp.set_color(grid)
    ax.set_ylabel("Place dans la division", color=fg, fontsize=9)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor(), bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("ascii")


def _ordinal_fr(n):
    return "1re" if n == 1 else f"{n}e"


def _season_records_html(records):
    """Cartes de records de l'historique des saisons (11.1.4) : meilleure place,
    nombre de saisons par division, saisons jouées et titres de champion."""
    if not records:
        return ""
    best = records["best"]
    seasons = ", ".join(best["seasons"][:8]) + (f" (+{len(best['seasons']) - 8})" if len(best["seasons"]) > 8 else "")
    per_div = "".join(
        f'<tr><td>{d["division"]}</td><td>{d["seasons"]}</td></tr>' for d in records["per_division"])
    titles = records.get("league_titles", 0)
    return f"""
      <div class="grid-2" style="margin-bottom:10px">
        <div>
          <div class="award-title">Meilleure place</div>
          <div class="award-name">{_ordinal_fr(best["rank"])} &mdash; {best["division"]}</div>
          <div class="award-meta">{seasons}</div>
          <div class="award-meta" style="margin-top:8px">{records["seasons_played"]} saison{"s" if records["seasons_played"] > 1 else ""} suivie{"s" if records["seasons_played"] > 1 else ""}
          &middot; {titles} titre{"s" if titles > 1 else ""} de champion de D1</div>
        </div>
        <div>
          <div class="award-title">Saisons par division</div>
          <table style="margin-top:4px"><tr><th>Division</th><th>Saisons</th></tr>{per_div}</table>
        </div>
      </div>"""


def _season_cup_cell(run):
    if not run:
        return '<span style="color:#9aa0ab">&mdash;</span>'
    badge = {"winner": "badge-champion", "finalist": "badge-finalist"}.get(run["kind"])
    return f'<span class="badge {badge}">{run["stage"]}</span>' if badge else run["stage"]


def _season_euro_cell(runs):
    if not runs:
        return '<span style="color:#9aa0ab">&mdash;</span>'
    lines = []
    for e in runs:
        badge = {"winner": "badge-champion", "finalist": "badge-finalist"}.get(e["kind"])
        stage = f'<span class="badge {badge}">{e["stage"]}</span>' if badge else e["stage"]
        lines.append(f'<span style="color:#9aa0ab" title="{e["competition"]}">{e["short"]}</span> : {stage}')
    return "<br>".join(lines)


def _club_rank_history_html(name, contexts):
    """Bloc "Historique des saisons" de l'onglet Palmarès (11.1.0 pour le graphique,
    11.1.4 pour le tableau par saison) : records, graphique des 10 dernières
    saisons puis tableau de TOUTES les saisons (division, place, parcours en
    coupe nationale, en coupe d'Europe, titres). `contexts` = contextes des
    saisons déjà jouées, saison courante incluse."""
    hist = club_rank_history.club_season_history(contexts, name)
    rows = hist["rows"]
    if not rows:
        return """
    <h2>Historique des saisons</h2>
    <div class="card">Aucun classement de championnat enregistré pour ce club.</div>
    """
    img = _club_rank_chart_base64(rows[-club_rank_history.DEFAULT_WINDOW:], name)
    chart = f'<img src="data:image/png;base64,{img}" alt="Classements de {name}" style="background:transparent;padding:0;display:block;margin:0 auto"/>' if img else ""
    _badges = {"promoted": '<span class="badge badge-promoted">Promu</span>',
               "relegated": '<span class="badge badge-relegated">Relégué</span>',
               "champion": '<span class="badge badge-champion">Champion</span>'}
    dash = '<span style="color:#9aa0ab">&mdash;</span>'
    body = []
    for r in rows:
        if r["level"] is None:
            body.append(f'<tr><td>{r["season"]}</td><td colspan="5">{dash}</td></tr>')
            continue
        cup = _season_cup_cell(r.get("cup"))
        if r.get("league_cup"):
            lc = _season_cup_cell(r["league_cup"])
            cup = f'{cup if r.get("cup") else ""}{"<br>" if r.get("cup") else ""}<span style="color:#9aa0ab">Coupe de la Ligue</span> : {lc}'
        titles = " ".join(f'<span class="badge badge-champion">{t}</span>' for t in r.get("titles") or []) or dash
        body.append(f'<tr><td>{r["season"]}</td><td>{r["division"]}</td>'
                    f'<td data-value="{r["rank"]}">{r["rank"]}<span style="color:#9aa0ab"> / {r["size"]}</span> {_badges.get(r["outcome"], "") if r["outcome"] != "champion" else ""}</td>'
                    f'<td>{cup}</td><td>{_season_euro_cell(r.get("euro"))}</td><td>{titles}</td></tr>')
    table = ('<table><tr><th>Saison</th><th>Division</th><th>Place</th><th>Coupe nationale</th>'
             '<th>Coupe d\'Europe</th><th>Titres</th></tr>' + "".join(reversed(body)) + '</table>')
    return f"""
    <h2>Historique des saisons</h2>
    <div class="card">
      {_season_records_html(hist["records"])}
      {chart}
      <div style="color:#9aa0ab;font-size:12px;margin-top:6px">Graphique : place dans la division sur les {club_rank_history.DEFAULT_WINDOW} dernières saisons (1re en haut). En cas de changement de division,
      le trait passe en pointillés (vert : promotion, rouge : relégation). Le badge Promu/Relégué figure sur la saison qui a décidé du changement.
      Le tableau reprend toutes les saisons, la plus récente en premier.</div>
      {table}
    </div>
    """


_CSS = """
body { font-family: -apple-system, Segoe UI, Roboto, sans-serif; margin: 0; padding: 0;
       background: #0f1115; color: #e8e8ec; }
.container { max-width: 960px; margin: 0 auto; padding: 32px 20px 60px; }
/* v11.5.0 : pages Joueurs / Retraités : cartes à 11-12 colonnes, trop larges pour 960 px (la dernière colonne sortait de la carte) */
.container.wide { max-width: 1240px; }
h1 { font-size: 26px; margin-bottom: 4px; }
h2 { font-size: 18px; margin-top: 40px; border-left: 4px solid #4C72B0; padding-left: 10px; }
h3 { font-size: 14px; margin: 0 0 6px; color: #cfd3db; }
a { color: inherit; }
.subtitle { color: #9aa0ab; margin-bottom: 24px; }
.back-link { display: inline-block; margin-bottom: 20px; color: #8fb4ff; text-decoration: none; font-size: 13px; }
.back-link:hover { text-decoration: underline; }
table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 14px; }
th, td { padding: 8px 10px; text-align: left; border-bottom: 1px solid #262a33; }
th { color: #9aa0ab; font-weight: 600; text-transform: uppercase; font-size: 11px; letter-spacing: .04em; }
tr:hover { background: #171a20; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; font-weight: 600; }
.status-badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; white-space: nowrap; }   /* v13.0.12 : « Titulaire indiscutable » sur une seule ligne */
.status-indiscutable { background: #1e5c3a; color: #7de3a5; }
.status-titulaire { background: #1f4a75; color: #8fc1ff; }
.status-remplacant { background: #3a4a1f; color: #b8e37d; }
.status-rotation { background: #6b5a1e; color: #f0cf6a; }
.status-reserve { background: #4a2626; color: #f0a1a1; }
.badge-champion { background: #2e5c3b; color: #a4e8b5; }
.badge-finalist { background: #3a3a2e; color: #e8dfa4; }
.badge-semi { background: #2a2f3a; color: #b9c2d4; }
.badge-promoted { background: #2e5c3b; color: #a4e8b5; }
.badge-relegated { background: #4a2e2e; color: #e8a4a4; }
.money-pos { color: #a4e8b5; font-weight: 600; }
.money-neg { color: #e8a4a4; font-weight: 600; }
.finance-balance { font-size: 20px; margin-bottom: 6px; }
.grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
.grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 16px; }
.grid-awards { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 16px; }
img { max-width: 100%; border-radius: 8px; background: #fff; padding: 6px; }
.card { background: #171a20; border-radius: 10px; padding: 16px 20px; margin-top: 14px; }
.past-card { border: 1px solid #2a2f3a; border-radius: 12px; padding: 0 20px 22px; margin-top: 44px; background: #12151a; }
.past-card > h2 { margin-top: 22px; border-left-color: #e8b94c; }
.past-card h3.past-section { font-size: 15px; margin: 28px 0 0; border-left: 3px solid #4C72B0; padding-left: 10px; color: #e8e8ec; }
.past-card h4 { font-size: 14px; margin: 14px 0 6px; color: #cfd3db; }
/* v13.5.0 : score cliquable -> fiche du match */
.match-link { text-decoration: none; border-bottom: 1px dotted #8fb4ff; font-weight: 600; }
.match-link:hover { color: #8fb4ff; }
.card-link { display: block; text-decoration: none; transition: transform .1s ease, background .15s ease; cursor: pointer; }
.card-link:hover { background: #1c2028; transform: translateY(-1px); }
.click-hint { float: right; color: #6d7382; font-size: 11px; }
.award-name { font-size: 15px; font-weight: 700; margin: 2px 0; }
.award-meta { color: #9aa0ab; font-size: 12px; }
.award-note { display: inline-block; margin-top: 8px; padding: 2px 8px; border-radius: 4px; background: #24314a; color: #9dc0ff; font-size: 12px; font-weight: 600; }
.award-title { text-transform: uppercase; font-size: 11px; letter-spacing: .05em; color: #e8b94c; font-weight: 700; }
.pitch { position: relative; background: linear-gradient(#1f5c34, #164326); border: 2px solid #2f7a48;
         border-radius: 10px; padding: 18px 10px; margin-top: 14px;
         min-height: 460px; display: flex; flex-direction: column; justify-content: space-between; }
.pitch-row { display: flex; justify-content: space-around; margin: 0; }
.pitch-player { text-align: center; color: #fff; font-size: 12px; max-width: 110px; }
.pitch-player .dot { width: 34px; height: 34px; border-radius: 50%; background: #ffffff; color: #123018;
                      font-weight: 800; font-size: 12px; display: flex; align-items: center; justify-content: center;
                      margin: 0 auto 4px; box-shadow: 0 2px 6px rgba(0,0,0,.35); }
.pitch-player .pname { font-weight: 700; }
.pitch-player .pmeta { color: #d5ead9; font-size: 10.5px; }
.pitch-player .dot-ghost { background: transparent; border: 2px dashed #d5ead9; color: #d5ead9; }
.pitch-player .ghost-name { font-weight: 700; font-style: italic; color: #d5ead9; opacity: 0.75; cursor: default; }
footer { margin-top: 50px; color: #5c6270; font-size: 12px; }
.next-season { text-align: center; margin-top: 36px; }
.next-season-link { display: inline-block; padding: 12px 26px; border-radius: 8px;
                     background: #24314a; color: #9dc0ff; text-decoration: none;
                     font-weight: 700; font-size: 15px; transition: background .15s ease; }
.next-season-link:hover { background: #2c3c5c; }
.league-select-card { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.league-select-card label { color: #9aa0ab; font-size: 13px; white-space: nowrap; }
.league-select { flex: 1; min-width: 220px; background: #0f1115; color: #e8e8ec;
                 border: 1px solid #262a33; border-radius: 6px; padding: 8px 10px;
                 font-size: 14px; cursor: pointer; }
.league-select:hover { border-color: #4C72B0; }
.league-select:focus { outline: none; border-color: #4C72B0; }
th.sortable { cursor: pointer; user-select: none; white-space: nowrap; }
th.sortable:hover { color: #e8e8ec; }
th.sortable::after { content: "\\2005\\21C5"; opacity: .35; font-size: 10px; }
th.sortable[data-sort-dir="asc"]::after { content: "\\2005\\2191"; opacity: 1; color: #8fb4ff; }
th.sortable[data-sort-dir="desc"]::after { content: "\\2005\\2193"; opacity: 1; color: #8fb4ff; }
.table-compact { font-size: 12.5px; }
.table-compact th, .table-compact td { padding: 6px 8px; }
.table-compact th { font-size: 10px; }
/* v11.7.5 : infobulle au survol du nom d'une équipe dans un classement (poule, phase de ligue, championnat) : ses matchs */
.mh { position: relative; display: inline-block; }
.mh > a { text-decoration: underline dotted #4a5266; text-underline-offset: 3px; }
.mh-pop { display: none; position: absolute; left: 0; top: 100%; z-index: 60; min-width: 230px; max-width: 330px; max-height: 340px;
  overflow-y: auto; padding: 8px 10px; margin-top: 2px; background: #1c2028; border: 1px solid #3a4560; border-radius: 8px;
  box-shadow: 0 8px 24px rgba(0,0,0,.55); font-size: 12.5px; font-weight: 400; text-transform: none; letter-spacing: 0; white-space: nowrap; }
.mh:hover .mh-pop, .mh:focus-within .mh-pop { display: block; }
.mh-head { display: block; color: #9aa0ab; font-size: 11px; padding-bottom: 5px; margin-bottom: 3px; border-bottom: 1px solid #2d3340; }
.mh-row { display: flex; align-items: center; gap: 8px; padding: 2px 0; }
.mh-r { display: inline-block; width: 16px; text-align: center; font-weight: 700; font-size: 11px; border-radius: 3px; color: #0f1115; }
.mh-w { background: #3fb950; }
.mh-n { background: #9aa0ab; }
.mh-d { background: #f85149; }
.mh-adv { flex: 1 1 auto; color: #e8e8ec; }
.mh-sc { font-weight: 700; color: #e8e8ec; }
.mh-t { color: #9aa0ab; font-size: 11px; min-width: 28px; text-align: right; }
.club-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin: 18px 0 28px; border-bottom: 1px solid #262a33; padding-bottom: 10px; }
.club-tab { display: inline-block; padding: 7px 14px; border-radius: 8px; font-size: 13px; font-weight: 600;
            color: #9aa0ab; text-decoration: none; background: #171a20; transition: background .15s ease, color .15s ease; }
.club-tab:hover { background: #1c2028; color: #e8e8ec; }
/* 11.2.4 : gros blocs de l'onglet Record (Résultats / Joueurs) des fiches club et nation */
.record-bloc { margin-bottom: 56px; padding: 18px 20px 4px; background: #12151b; border: 1px solid #262a33; border-radius: 14px; }
.record-bloc > h2.record-bloc-title { margin-top: 0; margin-bottom: 22px; font-size: 20px; }
.record-bloc.bloc-resultats > h2.record-bloc-title { border-left-color: #4C72B0; }
.record-bloc.bloc-joueurs > h2.record-bloc-title { border-left-color: #e8b94c; }
/* v11.9.2 : styles de la pyramide désormais inutilisés (onglet Exportateur simplifié : seul le classement des clubs reste) */
/* v11.9.1 : onglet Exportateur de la fiche nation (carte de la pyramide des clubs) */
.pyr-level { margin: 0 0 14px; text-align: center; }
.pyr-level-title { font-size: 12px; font-weight: 700; color: #9aa0ab; text-transform: uppercase; letter-spacing: .04em; margin-bottom: 6px; }
.pyr-tiles { display: flex; flex-wrap: wrap; justify-content: center; gap: 5px; }
.pyr-tile { display: inline-flex; flex-direction: column; align-items: center; min-width: 92px; max-width: 132px; padding: 5px 7px;
            border-radius: 8px; border: 1px solid #262a33; background: #171a20; font-size: 11px; line-height: 1.25; color: #e8e8ec; }
.pyr-tile b { font-size: 13px; color: #e8b94c; }
.pyr-tile.zero { opacity: .45; }
.pyr-tile.h1 { background: #1d2a44; border-color: #3c5a99; }
.pyr-tile.h2 { background: #24407a; border-color: #4a6fb5; }
.pyr-tile.h3 { background: #2f58a8; border-color: #6e93d6; }
.pyr-abroad { margin-top: 18px; padding-top: 12px; border-top: 1px dashed #343a46; }
.pyr-host { display: inline-block; margin: 3px 4px; padding: 3px 10px; border-radius: 999px; background: #1c2028; border: 1px solid #343a46; font-size: 12px; }
tr.me-row td { background: #1d2a44; }
/* 11.2.3 : badges de l'onglet Légendes */
.legend-badge { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 11px; font-weight: 700; white-space: nowrap; }
.legend-badge.immortal { background: #3a2f10; color: #f5c84b; border: 1px solid #8a6d1c; }
.legend-badge.legend { background: #1d2a44; color: #8fb4ff; border: 1px solid #3c5a99; }
.legend-badge.rising { background: #1c2028; color: #9aa0ab; border: 1px solid #343a46; }
.team-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; margin-top: 14px; }
.team-card { background: #171a20; border: 1px solid #262a33; border-radius: 12px; padding: 16px 18px; position: relative; }
.team-card.current { border-color: #4a6fb5; box-shadow: 0 0 0 1px #4a6fb5 inset; }
.team-card .team-letter { display: inline-flex; align-items: center; justify-content: center; width: 34px; height: 34px;
  border-radius: 50%; background: #24314a; color: #9dc0ff; font-weight: 700; font-size: 16px; margin-right: 10px; }
.team-card .team-head { display: flex; align-items: center; margin-bottom: 10px; }
.team-card .team-name { font-size: 16px; font-weight: 700; }
.team-card .team-role { font-size: 12px; color: #8b93a3; }
.team-card .team-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 14px; margin-top: 10px; font-size: 13px; }
/* v12.9.0 : centre de formation (onglet Autres équipes) et ligne de formation (fiche joueur) */
.acad-head { display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
.acad-note { font-size: 26px; font-weight: 700; }
.acad-note small { font-size: 13px; font-weight: 400; color: #8b93a3; }
.acad-bar { height: 10px; background: #262a33; border-radius: 6px; overflow: hidden; margin: 10px 0 8px; }
.acad-fill { height: 100%; border-radius: 6px; }
.acad-meta { font-size: 13px; color: #8b93a3; margin-top: 4px; }
.formation-line { border-left: 3px solid #4a6fb5; }
.team-card .team-stats span { color: #8b93a3; display: block; font-size: 11px; text-transform: uppercase; letter-spacing: .04em; }
.team-card .team-comp { font-size: 13px; margin-top: 4px; }
.club-tab.active { background: #24314a; color: #9dc0ff; }
/* v11.3.0 : fiche Joueur -- ligne de 5 blocs d'identité + cartes de stats de la saison */
.player-blocs { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 12px; margin: 0 0 30px; }  /* v11.3.1 : 5 -> 6 blocs */
.player-bloc { background: #171a20; border: 1px solid #262a33; border-radius: 12px; padding: 14px 16px; }
.player-bloc .bloc-label { font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: #8b93a3; }
.player-bloc .bloc-value { font-size: 20px; font-weight: 700; margin-top: 6px; color: #e8e8ec; line-height: 1.2; }
.player-bloc .bloc-sub { font-size: 12px; color: #8b93a3; margin-top: 3px; }
.player-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 0 0 30px; }
.player-stat { background: #171a20; border: 1px solid #262a33; border-radius: 12px; padding: 14px 16px; }
.player-stat .stat-label { font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: #8b93a3; }
.player-stat .stat-value { font-size: 26px; font-weight: 700; margin-top: 4px; color: #e8e8ec; }
.player-stat .stat-sub { font-size: 12px; color: #8b93a3; margin-top: 2px; }
/* v11.3.4 : onglet Matchs de la fiche joueur */
.comp-summary { font-size: 12px; color: #8b93a3; margin: 2px 0 0; }
.match-table td.num, .match-table th.num { text-align: right; white-space: nowrap; }
.match-table tr.match-total td { font-weight: 700; border-top: 2px solid #262a33; color: #e8e8ec; }
.match-table .muted { color: #6f7685; }
.match-note { font-size: 12px; color: #8b93a3; margin-top: 10px; }
/* v11.3.5 : onglet Statistiques de la fiche joueur (Carrière All-Time / Nation All-Time) */
.career-note { font-size: 12px; color: #8b93a3; margin: -14px 0 30px; }
.career-empty { margin: 0 0 30px; }
.career-ratios { margin: 0 0 30px; }
.career-ratios table td.num, .career-ratios table th.num { text-align: right; white-space: nowrap; }
/* v11.3.6 : onglet Palmarès de la fiche joueur (rangs et records historiques) */
.rank-records { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; margin: 0 0 24px; }
.rank-record { background: #171a20; border: 1px solid #262a33; border-radius: 10px; padding: 10px 14px; font-size: 13px; }
.rank-record .rank-medal { font-size: 18px; margin-right: 6px; }
.rank-record .rank-sub { font-size: 12px; color: #8b93a3; margin-top: 3px; }
.legend-status { margin: 0 0 24px; }
.legend-status .legend-line { padding: 8px 0; border-bottom: 1px solid #262a33; }
.legend-status .legend-line:last-child { border-bottom: 0; }
.rank-table td.num, .rank-table th.num { text-align: right; white-space: nowrap; }
.rank-table .rank-top { color: #f5c84b; font-weight: 700; }
.season-table td.num, .season-table th.num { text-align: right; white-space: nowrap; }
.season-table tr.season-total td { font-weight: 700; border-top: 2px solid #262a33; color: #e8e8ec; }
.season-table .muted { color: #6f7685; }
.season-table .season-honours { font-size: 12px; color: #c9ced8; }
/* v11.3.7 : onglet Transferts de la fiche joueur */
.tf-path { margin: 0 0 24px; line-height: 2; }
.tf-path .tf-sep { color: #6f7685; margin: 0 6px; }
.tf-table td.num, .tf-table th.num { text-align: right; white-space: nowrap; }
.tf-table .muted { color: #6f7685; }
.tf-table tr.tf-internal td { background: rgba(76, 114, 176, .08); }
.tf-coach-est { color: #8b93a3; cursor: help; }
/* v13.3.0 : onglet Relation de la fiche joueur (rivalités en cours / passées) */
.rel-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; margin: 0 0 24px; }
.rel-card { margin: 0 0 14px; }
.rel-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px 12px; margin: 0 0 6px; }
.rel-head .rel-name { font-size: 17px; font-weight: 600; }
.rel-badge { display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: 12px; background: #2a3142; color: #c9d1e3; }
.rel-badge.rel-poste { background: #2c3f5c; }
.rel-badge.rel-gen { background: #4a3a5c; }
.rel-badge.rel-win { background: #2e5c3b; color: #e4f4e8; }
.rel-badge.rel-draw { background: #4a4f5c; }
.rel-meta { color: #8b93a3; font-size: 13px; margin: 0 0 8px; }
.rel-summary { font-size: 13px; color: #aab2c3; margin: 8px 0 0; }
.rel-cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin: 10px 0 0; }
.rel-cols h4 { margin: 0 0 4px; font-size: 14px; }
.rel-cols ul { margin: 0; padding-left: 18px; font-size: 13px; }
.rel-cols .muted, .rel-card .muted { color: #6f7685; }
.rel-duels { margin: 8px 0 0; font-size: 14px; }
/* v13.3.1 : onglet « Rivalités » du résumé de saison */
.rivt-table td { vertical-align: middle; }
.rivt-sub { color: #8b93a3; font-size: 12px; margin-top: 2px; }
.rivt-vs { color: #6f7685; text-align: center; font-size: 12px; }
.rivt-bar { display: inline-block; width: 70px; height: 7px; border-radius: 4px; background: #2a3142; vertical-align: middle; margin-right: 6px; overflow: hidden; }
.rivt-bar > span { display: block; height: 100%; background: #d8893b; }
.rivt-lead { font-weight: 700; }
@media (max-width: 560px) { .rel-cols { grid-template-columns: minmax(0, 1fr); } }
/* v11.3.8 : onglet Négatif de la fiche joueur (blessures / suspensions) */
.neg-table td.num, .neg-table th.num { text-align: right; white-space: nowrap; }
.neg-table .muted { color: #6f7685; }
/* v13.5.15 : matchs liés (blessure / carton / matchs manqués) de l'onglet Négatif et absents du calendrier */
.neg-table details > summary { cursor: pointer; color: #8fb4ff; white-space: nowrap; }
.neg-table details ul { margin: 6px 0 2px; padding-left: 16px; font-size: 12px; line-height: 1.5; }
.neg-table .neg-match { font-size: 12px; line-height: 1.45; min-width: 220px; }
.cal-absents { display: block; font-size: 12px; color: #9aa0ab; margin-top: 3px; }
.neg-status { margin: 0 0 18px; }
.neg-status.ok { border-left: 4px solid #2e5c3b; }
.neg-status.out { border-left: 4px solid #8a3a3a; }
.neg-split { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; margin: 0 0 24px; }
/* v11.3.1 : 6 blocs -> 3 colonnes sur écran moyen, 2 sur petit écran */
/* v11.3.10 : onglet Statistiques -- Face-à-face et courbes d'évolution */
.face-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-bottom: 8px; }
.face-title { font-size: 12px; color: #8b93a3; text-transform: uppercase; letter-spacing: .05em; margin: 0 0 6px; }
.evo-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin: 12px 0 18px; }
.evo-card { padding: 12px 14px; }
.evo-title { font-size: 13px; font-weight: 700; color: #e8e8ec; margin-bottom: 6px; }
.evo-svg { width: 100%; height: auto; display: block; }
.evo-verdict { font-weight: 600; }
@media (max-width: 860px) { .face-grid, .evo-grid { grid-template-columns: minmax(0, 1fr); } }
/* v11.3.9 : blocs Duo / Partenaire et Rivalité de l'onglet Aperçu (2 colonnes) */
.player-blocs.duo-rivalry { grid-template-columns: repeat(2, minmax(0, 1fr)); }
@media (max-width: 1100px) { .player-blocs { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 860px) { .player-blocs { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 560px) { .player-blocs.duo-rivalry { grid-template-columns: minmax(0, 1fr); } }  /* v11.3.9 */
.sort-bar { display: flex; align-items: center; gap: 8px; margin: 0 0 16px; position: relative; flex-wrap: wrap; }
.sort-bar .sort-caption { font-size: 12px; color: #8b93a3; }
.sort-btn, .sort-dir { background: #171a20; color: #e8e8ec; border: 1px solid #262a33; border-radius: 8px; padding: 7px 14px;
  font-size: 13px; font-weight: 600; cursor: pointer; font-family: inherit; }
.sort-btn:hover, .sort-dir:hover { border-color: #4C72B0; }
.sort-menu { display: none; position: absolute; top: 100%; left: 0; margin-top: 6px; z-index: 20; min-width: 200px;
  background: #171a20; border: 1px solid #2f3544; border-radius: 10px; padding: 6px; box-shadow: 0 8px 24px rgba(0,0,0,.45); }
.sort-menu.open { display: block; }
.sort-menu button { display: block; width: 100%; text-align: left; background: none; border: 0; color: #c9ced8; padding: 8px 10px;
  border-radius: 6px; font-size: 13px; cursor: pointer; font-family: inherit; }
.sort-menu button:hover { background: #1c2028; color: #e8e8ec; }
.sort-menu button.active { background: #24314a; color: #9dc0ff; }
.team-rows { display: flex; flex-direction: column; gap: 10px; }
.team-row { display: grid; align-items: center; gap: 8px 16px; background: #171a20; border: 1px solid #262a33; border-radius: 12px;
  padding: 12px 18px; grid-template-columns: 44px minmax(150px, 1.6fr) repeat(3, minmax(80px, .8fr)) repeat(3, minmax(120px, 1.2fr)); }
.team-row:hover { border-color: #3a4560; }
.team-row .row-pos { font-size: 15px; font-weight: 700; color: #9dc0ff; }
.team-row .row-name { font-size: 15px; font-weight: 700; }
.team-row .row-field { font-size: 13px; min-width: 0; overflow-wrap: anywhere; }
.team-row .row-field span { display: block; color: #8b93a3; font-size: 10px; text-transform: uppercase; letter-spacing: .04em; margin-bottom: 2px; }
.team-row.league-row { grid-template-columns: 44px minmax(170px, 1.6fr) minmax(120px, 1.1fr) minmax(140px, 1.4fr) minmax(140px, 1.4fr) minmax(90px, .7fr); }
.team-row.player-row { grid-template-columns: 44px minmax(150px, 1.5fr) 56px minmax(90px, 1fr) minmax(120px, 1.3fr) repeat(7, minmax(62px, .7fr)); gap: 8px 12px; }  /* v12.2.0 : 6 -> 7 colonnes (+ Potentiel) */
/* v12.2.0 : tri par potentiel -> cartes compactes (trophées, distinctions, buts, passes masqués : reste Valeur, Potentiel, Matchs) */
.compact-cards .team-row.player-row { grid-template-columns: 44px minmax(150px, 1.5fr) 56px minmax(90px, 1fr) minmax(120px, 1.3fr) repeat(3, minmax(62px, .7fr)); }
/* v11.5.0 : colonnes à largeur mini plus réaliste (« Distinctions » ne se coupe plus) et libellés sans césure */
.team-row.retired-row { grid-template-columns: 44px minmax(150px, 1.5fr) 56px minmax(90px, 1fr) minmax(120px, 1.3fr) repeat(5, minmax(60px, .7fr)) minmax(84px, .8fr) minmax(70px, .8fr); gap: 8px 12px; }
.team-row.retired-row .row-field span, .team-row.player-row .row-field span { overflow-wrap: normal; word-break: normal; }
.team-row .row-field small { display: block; color: #8b93a3; font-size: 11px; margin-top: 1px; }
/* 11.1.15 : cartes de la page Coachs (nom, nationalité, club/sélection, niveau, trophées, distinctions) */
.team-row.coach-row { grid-template-columns: 44px minmax(150px, 1.5fr) minmax(90px, 1fr) minmax(130px, 1.4fr) repeat(3, minmax(70px, .7fr)); gap: 8px 14px; }
@media (max-width: 1000px) {
  .team-row.league-row { grid-template-columns: 40px 1fr 1fr; }
  .team-row.player-row, .team-row.retired-row, .team-row.coach-row { grid-template-columns: 40px 1fr 1fr 1fr; }  /* 11.1.15 : coach-row */
  .team-row { grid-template-columns: 40px 1fr 1fr 1fr; }
  .team-row .row-name { grid-column: 2 / -1; }
}
"""

# ------------------------------------------------------------------
# Petit script générique (aucune dépendance) permettant de trier n'importe
# quel <table> du rapport en cliquant sur un <th class="sortable">. Le type
# de tri (numérique ou alphabétique) est lu depuis l'attribut data-type du
# <th> ; la valeur triée est lue depuis data-value sur la <td> correspondante
# si présente (utile quand le texte affiché n'est pas directement trié,
# ex : "27 M€"), sinon depuis le texte brut de la cellule.
# ------------------------------------------------------------------
_SORT_JS = """
<script>
function sortTable(th) {
  const table = th.closest("table");
  const tbody = table.tBodies[0];
  if (!tbody) return;
  const headerRow = th.parentElement;
  const colIndex = Array.prototype.indexOf.call(headerRow.children, th);
  const type = th.dataset.type || "string";
  const asc = th.dataset.sortDir !== "asc";
  Array.from(headerRow.children).forEach(h => h.removeAttribute("data-sort-dir"));
  th.dataset.sortDir = asc ? "asc" : "desc";
  const rows = Array.from(tbody.rows);
  rows.sort((r1, r2) => {
    const c1 = r1.cells[colIndex], c2 = r2.cells[colIndex];
    let v1 = (c1.dataset.value !== undefined) ? c1.dataset.value : c1.textContent.trim();
    let v2 = (c2.dataset.value !== undefined) ? c2.dataset.value : c2.textContent.trim();
    if (type === "number") {
      v1 = parseFloat(v1.replace(",", ".")) || 0;
      v2 = parseFloat(v2.replace(",", ".")) || 0;
    } else {
      v1 = v1.toLowerCase();
      v2 = v2.toLowerCase();
    }
    if (v1 < v2) return asc ? -1 : 1;
    if (v1 > v2) return asc ? 1 : -1;
    return 0;
  });
  rows.forEach(r => tbody.appendChild(r));
}
</script>
"""


def _slug(season_label):
    return re.sub(r"[^0-9A-Za-z]+", "_", season_label).strip("_")


def _not_found_page_html(kind_label, name, season_label, back_href):
    """Page de secours affichée à la place d'une fiche (club/nation/coach/
    joueur) référencée par un lien du rapport mais jamais générée — par
    exemple un club cité uniquement dans la page d'index complet, trop
    volumineuse pour qu'on génère une fiche par entrée (cf. _club_link_plain
    et consorts). Reprend le même thème (_CSS) que le reste du rapport plutôt
    que de laisser le navigateur afficher son erreur générique, puisque ce
    rapport est consulté en local à partir des fichiers .html."""
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Fiche non disponible — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>Fiche non disponible</h1>
  <div class="card">
    <p>Il n'y a pas de fiche {kind_label} détaillée pour <b>{name}</b> cette saison.</p>
    <p class="award-meta">Certaines fiches ne sont générées que pour les clubs, nations, coachs et joueurs
    les plus en vue d'une saison donnée, afin de ne pas produire un nombre excessif de pages.</p>
  </div>
  <footer>ProFootball2026 — fiche non disponible</footer>
</div>
</body>
</html>
"""


# ------------------------------------------------------------------
# Pages de détail des clubs (fiche club : effectif, coach, résultats de la
# saison dans toutes les compétitions, palmarès complet). Chaque nom de club
# rencontré au fil de la génération du rapport (dans les tableaux, pas dans
# les cartes qui sont déjà elles-mêmes des liens, pour éviter les <a> imbriqués)
# est enregistré dans _LINKED_CLUBS, puis une page clubs/<slug>.html est
# générée pour chacun d'eux à la fin de generate_report().
# ------------------------------------------------------------------
_LINKED_CLUBS = set()
# Valeurs sentinelles utilisées ailleurs dans le moteur (joueur libre, retraite)
# qui ne correspondent à aucun vrai club : ne jamais générer de fiche pour ça.
_NON_CLUB_NAMES = {"Libre", "Retraite", "Free", "Sans club"}

# ------------------------------------------------------------------
# Filets de sécurité anti-lien-mort : contrairement à _LINKED_CLUBS/
# _LINKED_NATIONS/_LINKED_COACHES (qui ne contiennent que les noms pour
# lesquels une fiche complète DOIT être générée), ces ensembles accumulent
# TOUT nom pointé par un lien, y compris via les variantes _plain utilisées
# par les pages d'index complet (clubs_index/nations_index/coaches_index),
# qui ne forcent pas la génération de la fiche cible. Comme le rapport est
# consulté en local (fichiers .html ouverts directement, sans serveur), un
# clic sur un lien dont la cible n'a jamais été écrite sur disque tombe sur
# l'erreur générique du navigateur plutôt que sur une page du rapport. En
# fin de generate_report(), après avoir écrit les vraies fiches, on parcourt
# ces ensembles et on écrit une fiche "indisponible" (même thème que le
# reste du rapport) à chaque emplacement encore manquant, afin qu'aucun lien
# du rapport ne puisse jamais mener à un fichier inexistant.
# ------------------------------------------------------------------
_REFERENCED_CLUBS = set()
_REFERENCED_NATIONS = set()
_REFERENCED_COACHES = set()

# Noms des sélections nationales de la saison, renseignés par generate_report.
# Depuis la 6.0 un entraîneur peut être à la tête d'une SÉLECTION et non d'un
# club : sans cette table, un lien "France" pointait vers clubs/france.html,
# une page qui n'existe pas (lien mort).
_NATION_NAMES = set()

# Liste vivante des coachs de la saison, renseignée par generate_report pour
# que la fiche nation puisse afficher son sélectionneur.
_COACH_LIST = []

# Mode "à la demande" (viewer.py) : les fiches ne sont plus écrites sur disque,
# elles sont générées quand on clique sur un lien. Le serveur reçoit alors une
# URL contenant seulement le slug (ex. clubs/paris_saint_germain.html) : ce
# registre permet de retrouver le nom d'origine. Il est alimenté par toutes
# les fonctions de lien ci-dessous (donc par tout ce qui a été affiché à
# l'écran), en plus des noms déduits directement des données de la saison.
_SLUG_NAMES = {"clubs": {}, "nations": {}, "players": {}, "coaches": {}}


def _club_slug(name):
    return re.sub(r"[^0-9A-Za-z]+", "_", name).strip("_").lower() or "club"


def _club_link(name, depth=0):
    """Enregistre `name` comme club à référencer et renvoie un lien HTML vers
    sa fiche club (clubs/<slug>.html), relatif à la profondeur du fichier
    courant (0 = racine du dossier de la saison, 1 = un sous-dossier comme
    competitions/, leagues/ ou awards/)."""
    if not name or name in _NON_CLUB_NAMES:
        return name
    # v12.5.0 : une équipe U21 n'est pas un club : son lien mène à l'onglet « Autres équipes » de son club
    _u21_parent = u21_teams.parent_of(name)
    if _u21_parent:
        _LINKED_CLUBS.add(_u21_parent)
        _REFERENCED_CLUBS.add(_u21_parent)
        _SLUG_NAMES["clubs"][_club_slug(_u21_parent)] = _u21_parent
        return f'<a href="{"../" * depth}autres/{_club_slug(_u21_parent)}.html#u21">{name}</a>'
    _LINKED_CLUBS.add(name)
    _REFERENCED_CLUBS.add(name)
    _SLUG_NAMES["clubs"][_club_slug(name)] = name
    prefix = "../" * depth
    return f'<a href="{prefix}clubs/{_club_slug(name)}.html">{name}</a>'


# ------------------------------------------------------------------
# Barre d'onglets (10.2.1) : la fiche club est désormais répartie sur 7 pages
# distinctes (clubs/, effectif/, matchs/, palmares/, finances/, classements/),
# toutes générées ensemble pour chaque club référencé (cf. _LINKED_CLUBS) et
# partageant le même slug. La même barre, identique, est affichée en haut de
# chacune de ces 6 pages, avec l'onglet de la page courante mis en évidence.
# ------------------------------------------------------------------
_CLUB_TABS = [
    ("clubs", "Aperçu"),
    ("effectif", "Effectif"),
    # v12.15.4 : onglet « Appel en Sélection » (joueurs de l'effectif appelés en sélection A / U21 cette saison)
    ("club_selections", "Appel en Sélection"),
    # v13.4.0 : « Matchs de la Saison » devient « Calendrier » (matchs ordonnés par date, avec les pauses) ; la clé / le dossier « matchs » est inchangé
    ("matchs", "Calendrier"),
    # v13.2.1 : onglet « Rivalité » (rivalités du club + matchs de la saison face aux rivaux)
    ("club_rivalite", "Rivalité"),
    # v13.6.1 : onglet « Relation » (hiérarchie du brassard et des tireurs de penalty / coup franc : Top 5 de chacun)
    ("club_relation", "Relation"),
    ("palmares", "Palmarès"),
    # v13.0.0 : onglet « Évolution » (courbe de la valeur UEFA sur 5 saisons)
    ("club_evolution", "Évolution"),
    ("finances", "Finances"),
    ("classements", "Record"),
    ("autres", "Autres équipes"),
    ("transferts", "Transferts"),
    # 11.2.2 : onglet Sélectionneur (historique des entraîneurs du club)
    # 11.2.3 : renommé « Entraîneurs » pour les clubs (la fiche nation garde
    # « Sélectionneur »). La clé / le dossier « club_selectionneur » est inchangé.
    ("club_selectionneur", "Entraîneurs"),
    # 11.2.3 : nouvel onglet Légendes (joueurs marquants de l'histoire du club)
    ("club_legendes", "Légendes"),
]


def _club_tab_bar_html(name, active, depth=1):
    """Barre d'onglets cliquable vers les 6 pages de la fiche club `name`,
    avec l'onglet `active` (une des clés de _CLUB_TABS) mis en évidence."""
    slug = _club_slug(name)
    prefix = "../" * depth
    links = "".join(
        f'<a class="club-tab{" active" if folder == active else ""}" '
        f'href="{prefix}{folder}/{slug}.html">{label}</a>'
        for folder, label in _CLUB_TABS
    )
    return f'<div class="club-tabs">{links}</div>'


# ------------------------------------------------------------------
# Pages de détail des joueurs (fiche joueur : stats all-time, résultats du
# club cette saison dans toutes les compétitions, récompenses individuelles,
# historique de clubs / transferts / blessures / suspensions). Même principe
# que les fiches club : chaque nom de joueur rencontré dans le rapport
# (tableaux d'effectif, classements de trophées, onze-types...) est enregistré
# dans _LINKED_PLAYERS, puis une page players/<slug>.html est générée pour
# chacun d'eux à la fin de generate_report().
# ------------------------------------------------------------------
_LINKED_PLAYERS = set()

_LINKED_COACHES = set()

# ------------------------------------------------------------------
# Pages de détail des nations (fiche nation : sélection réaliste de la
# saison, vrais matchs internationaux joués, palmarès carrière). Même
# principe que les fiches club/coach : chaque nom de nation rencontré dans
# le rapport (vainqueur/finaliste de Coupe du Monde, tableaux de phase de
# groupes/de ligue des compétitions de sélections...) est enregistré dans
# _LINKED_NATIONS, puis une page nations/<slug>.html est générée pour
# chacune d'elles à la fin de generate_report(). AVANT ce mécanisme, ces
# noms passaient par erreur par _club_link (cf. _nation_link), ce qui
# menait vers une fiche club vide puisqu'aucun joueur n'a .club == nom
# d'une nation.
# ------------------------------------------------------------------
_LINKED_NATIONS = set()


def _nation_slug(name):
    return re.sub(r"[^0-9A-Za-z]+", "_", name).strip("_").lower() or "nation"


def _nation_link(name, depth=0):
    """Enregistre `name` comme nation à référencer et renvoie un lien HTML
    vers sa fiche (nations/<slug>.html), relatif à la profondeur du fichier
    courant. À utiliser à la place de _club_link partout où le nom affiché
    est celui d'une sélection nationale plutôt que d'un club."""
    if not name:
        return name
    _LINKED_NATIONS.add(name)
    _REFERENCED_NATIONS.add(name)
    _SLUG_NAMES["nations"][_nation_slug(name)] = name
    prefix = "../" * depth
    return f'<a href="{prefix}nations/{_nation_slug(name)}.html">{name}</a>'


# ------------------------------------------------------------------
# 11.2.0 : barre d'onglets de la fiche nation (même principe que _CLUB_TABS) :
# 6 pages partageant le même slug, la page courante étant mise en évidence.
# Pas d'onglets Transferts / Finances (sans objet pour une sélection) ;
# « Autres équipes » est réservé aux futures sélections U21.
# ------------------------------------------------------------------
# v12.6.1 : True en mode viewer (LazySite) : les sélections U21 ont leur propre fiche (u21_pages.py), les liens « France U21 » y mènent
_U21_FICHES_ON = False

_NATION_TABS = [
    ("nations", "Aperçu"),
    ("nation_effectif", "Effectif"),
    # v13.6.2 : « Matchs de la Saison » devient « Calendrier » (comme les clubs) ; la clé / le dossier « nation_matchs » est inchangé
    ("nation_matchs", "Calendrier"),
    ("nation_palmares", "Palmarès"),
    ("nation_records", "Record"),
    # v13.6.1 : onglet « Relation » (hiérarchie du brassard et des tireurs de penalty / coup franc : Top 5 de chacun)
    ("nation_relation", "Relation"),
    ("nation_autres", "Autres équipes"),
    # 11.2.2 : onglet Sélectionneur (historique des sélectionneurs)
    ("nation_selectionneur", "Sélectionneur"),
    # 11.2.3 : nouvel onglet Légendes (joueurs marquants de l'histoire de la sélection)
    ("nation_legendes", "Légendes"),
    # v11.9.1 : onglet Exportateur (clubs fournisseurs, pyramide des clubs, meilleurs exportateurs de joueurs)
    # v11.9.2 : l'onglet n'affiche plus que le classement des clubs selon les joueurs envoyés en sélection
    ("nation_exportateur", "Exportateur"),
]


def _nation_tab_bar_html(name, active, depth=1):
    """11.2.0 : barre d'onglets cliquable vers les 6 pages de la fiche nation
    `name`, avec l'onglet `active` (une des clés de _NATION_TABS) en évidence."""
    slug = _nation_slug(name)
    prefix = "../" * depth
    links = "".join(
        f'<a class="club-tab{" active" if folder == active else ""}" '
        f'href="{prefix}{folder}/{slug}.html">{label}</a>'
        for folder, label in _NATION_TABS
    )
    return f'<div class="club-tabs">{links}</div>'


def _coach_slug(name):
    return re.sub(r"[^0-9A-Za-z]+", "_", name).strip("_").lower() or "coach"


def _coach_link(name, depth=0):
    """Enregistre `name` comme coach à référencer et renvoie un lien HTML vers
    sa fiche (coaches/<slug>.html), relatif à la profondeur du fichier
    courant. Les coachs sans club ("Libre") ou fictifs ne sont pas liés."""
    if not name or name in _NON_CLUB_NAMES:
        return name
    _LINKED_COACHES.add(name)
    _REFERENCED_COACHES.add(name)
    _SLUG_NAMES["coaches"][_coach_slug(name)] = name
    prefix = "../" * depth
    return f'<a href="{prefix}coaches/{_coach_slug(name)}.html">{name}</a>'


def _club_link_plain(name, depth=0):
    """Comme _club_link, mais sans enregistrer `name` dans _LINKED_CLUBS : le
    lien pointe vers clubs/<slug>.html sans forcer la génération de cette
    fiche si elle n'est pas déjà produite par ailleurs (utilisé par les
    index complets Club/Nation/Coach, trop volumineux pour qu'on veuille
    générer une fiche pour chaque entrée)."""
    if not name or name in _NON_CLUB_NAMES:
        return name
    _REFERENCED_CLUBS.add(name)
    _SLUG_NAMES["clubs"][_club_slug(name)] = name
    prefix = "../" * depth
    return f'<a href="{prefix}clubs/{_club_slug(name)}.html">{name}</a>'


def _nation_link_plain(name, depth=0):
    """Équivalent de _nation_link sans enregistrement dans _LINKED_NATIONS."""
    if not name:
        return name
    _REFERENCED_NATIONS.add(name)
    _SLUG_NAMES["nations"][_nation_slug(name)] = name
    prefix = "../" * depth
    return f'<a href="{prefix}nations/{_nation_slug(name)}.html">{name}</a>'


def _coach_link_plain(name, depth=0):
    """Équivalent de _coach_link sans enregistrement dans _LINKED_COACHES."""
    if not name or name in _NON_CLUB_NAMES:
        return name
    _REFERENCED_COACHES.add(name)
    _SLUG_NAMES["coaches"][_coach_slug(name)] = name
    prefix = "../" * depth
    return f'<a href="{prefix}coaches/{_coach_slug(name)}.html">{name}</a>'


def _team_link(name, depth=0, plain=False):
    """Lien vers l'équipe `name`, qu'il s'agisse d'un club ou d'une sélection
    nationale : c'est ce que doivent utiliser toutes les vues liées aux
    entraîneurs, puisqu'un coach peut diriger l'un comme l'autre."""
    if not name or name in _NON_CLUB_NAMES:
        return name
    if name in _NATION_NAMES:
        return _nation_link_plain(name, depth) if plain else _nation_link(name, depth)
    # v12.6.0 : sélection U21 (« France U21 ») -> onglet « Autres équipes » de la fiche de la nation
    if name.endswith(" U21") and name[:-4] in _NATION_NAMES:
        # v12.6.1 : la sélection U21 a désormais sa PROPRE fiche (u21_nation/<slug>.html, cf. u21_pages.py) en mode viewer
        if _U21_FICHES_ON:
            return f'<a href="{"../" * depth}u21_nation/{_nation_slug(name[:-4])}.html">{name}</a>'
        if plain:
            return name
        _nation_link(name[:-4], depth)   # enregistre la nation (fiche + onglets générés)
        return f'<a href="{"../" * depth}nation_autres/{_nation_slug(name[:-4])}.html">{name}</a>'
    return _club_link_plain(name, depth) if plain else _club_link(name, depth)


def _nation_coach(name):
    """Objet Coach sélectionneur de la nation `name`, ou None."""
    for c in _COACH_LIST or []:
        if getattr(c, "club", None) == name and getattr(c, "team_type", "club") == "selection":
            return c
    return None


def _coach_selection_trophy_count(c):
    """Nombre de titres remportés à la tête d'UNE sélection (Coupe du Monde,
    Euro, Copa América...), en carrière — indépendant du poste actuel."""
    return sum(getattr(c, k, 0) or 0 for k in NATION_TROPHY_KINDS)


def _coach_trophies_html(c):
    # getattr(..., 0) : un Coach rechargé depuis un checkpoint antérieur à la
    # 6.0 n'a ni coupe de la ligue ni compteurs internationaux.
    g = lambda attr: getattr(c, attr, 0) or 0
    rows = [
        ("Ligue des Champions (UCL)", c.ucl), ("Ligue Europa (UEL)", c.uel),
        ("Ligue Europa Conférence (UECL)", c.uecl), ("Supercoupe d'Europe", c.sup_cupn),
        ("Championnats nationaux", c.champ), ("Coupes nationales", c.cupn),
        ("Coupes de la Ligue", g("lcup")),
        ("Supercoupes nationales", c.usc),
        ("Coupe du Monde", g("wc")), ("Euro", g("euro")),
        ("Copa América", g("copa_america")),
        ("Coupe d'Afrique des Nations", g("can")),
        ("Coupe d'Asie des Nations", g("coupe_asie")),
        ("Coupe d'Océanie", g("coupe_oceanie")),
        ("Ligue des Nations", g("nation_league")),
    ]
    rows_html = "".join(f"<tr><td>{label}</td><td>{count}</td></tr>" for label, count in rows if count)
    total = c.get_trophies()
    if not rows_html:
        return """
        <h2>Palmarès (remporté en poste)</h2>
        <div class="card">Aucun trophée remporté en tant que coach en poste à ce jour.</div>
        """
    return f"""
    <h2>Palmarès (remporté en poste)</h2>
    <div class="card">
      <div class="award-title">Total</div>
      <div class="award-name">{total} trophée{'s' if total > 1 else ''}</div>
      <table><tr><th>Compétition</th><th>Titres</th></tr>{rows_html}</table>
    </div>
    {_coach_trophy_history_html(c)}
    """


def _coach_trophy_history_html(c):
    """Detail date du palmares (saison / competition / equipe). Alimente par
    coaches.credit_trophy ; les titres herites d'un ancien checkpoint
    apparaissent avec une saison inconnue."""
    history = getattr(c, "trophy_history", None) or []
    if not history:
        return ""
    rows = "".join(
        f"<tr><td>{t.get('saison', '—')}</td><td>{t.get('competition', '')}</td>"
        f"<td>{_team_link(t['equipe'], depth=1) if t.get('equipe') else '—'}</td></tr>"
        for t in reversed(history)
    )
    return f"""
    <h3>Détail des titres</h3>
    <div class="card">
      <table><tr><th>Saison</th><th>Compétition</th><th>Équipe</th></tr>{rows}</table>
    </div>
    """


def _coach_awards_html(c):
    """Distinctions personnelles : Coach of the Year mondial et Coach de la
    saison de chaque championnat (l'equivalent, cote entraineurs, de l'equipe
    de l'annee / equipe de la saison sur une fiche joueur)."""
    btrain = getattr(c, "btrain", 0) or 0
    csors = getattr(c, "csors", 0) or 0
    history = getattr(c, "award_history", None) or []
    if not (btrain or csors or history):
        return """
        <h2>Distinctions</h2>
        <div class="card">Aucune distinction personnelle à ce jour.</div>
        """
    badges = ""
    if btrain:
        badges += f'<span class="badge badge-champion">🥇 {btrain}x Coach of the Year</span> '
    if csors:
        badges += f'<span class="badge badge-finalist">⭐ {csors}x Coach de la saison d\'un championnat</span> '
    detail = ""
    if history:
        rows = "".join(
            f"<tr><td>{a.get('saison', '—')}</td><td>{a.get('label', '')}</td>"
            f"<td>{_team_link(a['equipe'], depth=1) if a.get('equipe') else '—'}</td>"
            f"<td>{a.get('points', '—')} pts</td></tr>"
            for a in reversed(history)
        )
        detail = (f'<table><tr><th>Saison</th><th>Distinction</th><th>Équipe</th>'
                  f'<th>Score</th></tr>{rows}</table>')
    return f"""
    <h2>Distinctions</h2>
    <div class="card">
      {badges}
      {detail}
    </div>
    """


def _rank_label(rank):
    return f"{rank}er" if rank == 1 else f"{rank}ème"


def _coach_season_history_html(c):
    """Historique détaillé saison par saison de l'entraîneur (c.season_history,
    cf. coaches.record_season_history), sur le modèle de l'historique des
    saisons d'un joueur : une ligne par saison dirigée, de la plus récente à la
    plus ancienne. Sans historique (coach issu d'un ancien checkpoint), on
    retombe sur le simple parcours de clubs (_coach_club_history_html)."""
    history = getattr(c, "season_history", None) or []
    if not history:
        return _coach_club_history_html(c)

    def _cell_league(h):
        if not h.get("classement"):
            return "—"
        txt = f"{_rank_label(h['classement'])}"
        if h.get("nb_equipes"):
            txt += f" / {h['nb_equipes']}"
        if h.get("points") is not None:
            txt += f" · {h['points']} pts"
        div = h.get("division")
        head = f"{div}<br/>" if div else ""
        return f"{head}{txt}"

    def _cell_team(h):
        team = h.get("equipe") or "Libre"
        link = _team_link(team, depth=1) if team not in _NON_CLUB_NAMES else team
        if h.get("type") == "selection":
            link += ' <span class="award-meta">(sélection)</span>'
        return link

    rows = "".join(
        f"<tr><td>{h.get('saison') or '?'}</td>"
        f"<td>{_cell_team(h)}</td>"
        f"<td>{_cell_league(h)}</td>"
        f"<td>{'<br/>'.join(h.get('europe') or []) or '—'}</td>"
        f"<td>{'<br/>'.join(h.get('titres') or []) or '—'}</td>"
        f"<td>{'<br/>'.join(h.get('distinctions') or []) or '—'}</td>"
        f"<td>{h.get('note', '—')} / 100</td></tr>"
        for h in reversed(history)
    )
    return f"""
    <h2>Historique des saisons</h2>
    <div class="card">
      <table><tr><th>Saison</th><th>Équipe</th><th>Championnat</th><th>Europe / International</th>
      <th>Titres</th><th>Distinctions</th><th>Niveau</th></tr>
      {rows}
      </table>
    </div>
    """


def _coach_club_history_html(c):
    path = []
    for club in c.pc:
        if not path or path[-1] != club:
            path.append(club)
    chips = " &rarr; ".join(_team_link(club, depth=1) for club in path)
    return f"""
    <h2>Historique de club</h2>
    <div class="card">{chips}</div>
    """


_H2_RE = re.compile(r"\s*<h2>.*?</h2>", re.S)


def _former_players_index(former_players):
    """Index {nom: [Player, ...]} des joueurs retraités qui se sont reconvertis
    entraîneur (Player.became_coach, posé par players.py::player_saison au
    moment de la retraite). Sert à retrouver l'ex-joueur d'un Coach : le nom est
    le seul identifiant partagé entre les deux objets (cf. players.py)."""
    idx = {}
    for p in former_players or []:
        if getattr(p, "became_coach", False):
            idx.setdefault(p.name, []).append(p)
    return idx


def _former_player_of(c, idx):
    """Ex-joueur de l'entraîneur `c`, ou None (coach de formation, ou ancien
    checkpoint sans la liste des retraités). Le nom SEUL ne suffit pas (les
    noms générés peuvent se répéter) : la nationalité doit aussi concorder."""
    if not idx:
        return None
    nat = getattr(getattr(c, "nat", None), "nom", None)
    for p in idx.get(c.name, []):
        if getattr(getattr(p, "nat", None), "nom", None) == nat:
            return p
    return None


def _past_section(title, html):
    """Réutilise tel quel un bloc de la fiche joueur dans le carton : on
    remplace son titre <h2> par `title` (rétrogradé en sous-titre du carton) et
    ses éventuels <h3> internes deviennent des <h4>. Bloc vide -> chaîne vide."""
    if not html or not html.strip():
        return ""
    body = _H2_RE.sub("", html, count=1)
    body = body.replace("<h3>", "<h4>").replace("</h3>", "</h4>")
    return f'<h3 class="past-section">{title}</h3>{body}'


def _past_sections_html(p, context):
    """Les six zones de carrière d'un joueur retraité (stats all-time, stats
    internationales, distinctions, palmarès, rangs/records, historique des
    saisons). Partagé par le carton \"Passé de joueur\" d'une fiche coach et par
    la fiche d'un joueur retraité : même affichage, sans la partie coach."""
    return "".join((
        _past_section("Statistiques Carrière (All Time)", _player_career_stats_html(p)),
        _past_section("Statistiques Carrière Internationale (All Time)",
                      _player_international_career_stats_html(p)),
        _past_section("Statistiques Carrière Sélection U21 (All Time)", _player_u21_career_html(p, retired=True)),   # v12.6.5
        _past_section("Distinctions (Joueur)", _player_awards_html(p)),
        _past_section("Palmarès (Joueur)", _player_trophies_html(p)),
        _past_section("Rangs et Records Historiques", _player_top_scorer_badge_html(p, context or {})),
        _past_section("Historique des Saisons", _player_club_history_html(p)),
    ))


def _coach_past_player_html(p, context):
    """Carton \"Passé de joueur\" en bas de la fiche d'un joueur devenu
    entraîneur : uniquement les zones de la fiche joueur demandées, générées par
    les mêmes fonctions que la fiche joueur (donc toujours identiques)."""
    if p is None:
        return ""
    return f'''
  <div class="past-card">
    <h2>Carton Passé de joueur</h2>
    {_past_sections_html(p, context)}
  </div>
'''


# v11.5.0 : ---------------------------------------------------------------
# Fiche ENTRAÎNEUR / SÉLECTIONNEUR refaite avec un système d'onglets, sur le modèle de la fiche Joueur
# (cf. _PLAYER_TABS) : une page par onglet, toutes partageant le même slug (<dossier>/<slug>.html).
#   1. Aperçu (coaches/)            : identité, saison en cours (équipe, classement, bilan), style / tactique ;
#   2. Matchs (coach_matchs/)       : tous les matchs dirigés cette saison, séparés par compétition ;
#   3. Statistiques (coach_stats/)  : carrière all-time (club / sélection), mandats, face-à-face, courbes d'évolution ;
# v12.11.2 : (les courbes d'évolution ont été déplacées dans l'onglet « Évolution » (coach_evolution/), cf. _coach_evolution_page_html)
#   4. Palmarès (coach_palmares/)   : distinctions, titres, titres par équipe, historique des saisons ;
#   5. Parcours (coach_parcours/)   : équivalent « Transferts » : mandats, mouvements, limogeages, périodes sans poste ;
#   6. Négatif (coach_negatif/)     : limogeages, saisons difficiles, séries noires, bêtes noires, plus lourdes défaites ;
#   7. Style & Tactique (coach_style/) : équivalent « Rôle & Position » : style, tactique, rang et profils proches.
# Tout est déduit de Coach.season_history / trophy_history / award_history / pc et des contextes de saison
# (club_match_events, nation_match_events, coach_sackings, coach_moves) : aucune migration de sauvegarde.
# Si le coach était joueur (Player.became_coach), une mention renvoie à sa fiche de joueur retraité (cf.
# _coach_former_player_html) : elle remplace l'ancien carton « Passé de joueur ».
# Chaque onglet = 1 entrée dans _COACH_TABS + 1 entrée dans _COACH_EXTRA_PAGES (dossier -> fonction
# (c, season_label, context, back_href, contexts=None, players=None, past_player=None)).
# ---------------------------------------------------------------------------
_COACH_TABS = [
    # v11.5.0 : onglet 1 -- Aperçu (dossier historique coaches/)
    ("coaches", "Aperçu"),
    # v11.5.0 : onglet « Matchs » retiré de la fiche entraîneur (la page _coach_matchs_page_html n'est plus générée)
    # v11.5.0 : onglet 3 -- Statistiques (cf. _coach_stats_page_html)
    ("coach_stats", "Statistiques"),
    # v12.11.2 : onglet -- Évolution (courbes + tableau de justification des montées / descentes de note, cf. _coach_evolution_page_html)
    ("coach_evolution", "Évolution"),
    # v11.4.5 : onglet -- Joueurs (cf. _coach_joueurs_page_html)
    ("coach_joueurs", "Joueurs"),
    # v11.5.0 : onglet 4 -- Palmarès (cf. _coach_palmares_page_html)
    ("coach_palmares", "Palmarès"),
    # v11.5.0 : onglet 5 -- Parcours (cf. _coach_parcours_page_html)
    ("coach_parcours", "Parcours"),
    # v11.5.0 : onglet 6 -- Négatif (cf. _coach_negatif_page_html)
    ("coach_negatif", "Négatif"),
    # v11.5.0 : onglet 7 -- Style & Tactique (cf. _coach_style_page_html)
    ("coach_style", "Style &amp; Tactique"),
]

# v11.5.0 : pages des onglets autres que « Aperçu » (remplies après chaque fonction de page).
_COACH_EXTRA_PAGES = {}


# v11.5.0 : petits utilitaires de rôle (club / sélection)
def _coach_is_selection(c):
    """v11.5.0 : True si `c` dirige une sélection nationale."""
    return getattr(c, "team_type", "club") == "selection"


def _coach_role_label(c):
    """v11.5.0 : « Sélectionneur » ou « Entraîneur »."""
    return "Sélectionneur" if _coach_is_selection(c) else "Entraîneur"


def _coach_tab_bar_html(name, active, depth=1):
    """v11.5.0 : barre d'onglets cliquable vers les pages de la fiche entraîneur `name`
    (onglet `active` en évidence), même principe que _player_tab_bar_html."""
    slug = _coach_slug(name)
    prefix = "../" * depth
    links = "".join(
        f'<a class="club-tab{" active" if folder == active else ""}" '
        f'href="{prefix}{folder}/{slug}.html">{label}</a>'
        for folder, label in _COACH_TABS
    )
    return f'<div class="club-tabs">{links}</div>'


def _coach_former_player_html(p):
    """v11.5.0 : mention « Ancien joueur » (affichée sous le titre de TOUS les onglets) avec un lien vers la
    page du joueur retraité (players/<slug>.html). Chaîne vide si le coach n'a jamais été joueur."""
    if p is None:
        return ""
    _player_link(p.name, depth=1)   # v11.5.0 : enregistre le joueur pour que sa fiche soit bien générée
    href = f"../players/{_player_slug(p.name)}.html"
    last = getattr(p, "last_club", None)
    last_txt = ""
    if last and last not in _NON_CLUB_NAMES and last != "Suspendu":
        last_txt = f" &middot; dernier club : {_club_link(last, depth=1)}"
    trophies = p.get_trophies() if hasattr(p, "get_trophies") else 0
    return (f'<div class="card former-player"><div class="award-meta">🎽 Ancien joueur &mdash; '
            f'{p.post.nom} {p.nat.gent}, retraité à {p.age}&nbsp;ans{last_txt} &middot; '
            f'🏆 {trophies} trophée(s) de joueur</div>'
            f'<div style="margin-top:8px"><a class="club-tab" href="{href}">'
            f'Voir sa fiche de joueur retraité &rarr;</a></div></div>')


def _coach_shell_html(c, season_label, back_href, tab, subtitle, body, page_title, past_player=None):
    """v11.5.0 : squelette commun aux pages de la fiche entraîneur (lien retour, titre, sous-titre,
    mention « ancien joueur », barre d'onglets puis contenu), comme _player_shell_html."""
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{page_title}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{c.name}</h1>
  <div class="subtitle">{subtitle}</div>
  {_coach_former_player_html(past_player)}
  {_coach_tab_bar_html(c.name, tab)}
  {body}
  <footer>ProFootball2026 — fiche {"sélectionneur" if _coach_is_selection(c) else "entraîneur"}</footer>
</div>
</body>
</html>
"""


# v11.5.0 : ---- données de carrière déduites de season_history et des contextes de saison ----
def _coach_contexts(contexts, context=None):
    """v11.5.0 : contextes de saison uniques (un par season_label), du plus ancien au plus récent."""
    by = {}
    for ctx in list(contexts or []) + ([context] if context else []):
        lab = (ctx or {}).get("season_label")
        if lab is not None:
            by.setdefault(lab, ctx)
    return [by[k] for k in sorted(by, key=lambda s: (_tf_year(s), str(s)))]


def _coach_season_row(c, season_label):
    """v11.5.0 : ligne de season_history de la saison `season_label`, ou None."""
    for h in getattr(c, "season_history", None) or []:
        if h.get("saison") == season_label:
            return h
    return None


def _coach_outcome(m):
    """v11.5.0 : 'W' / 'D' / 'L' d'un match d'après son score (point de vue de l'équipe du coach)."""
    pour, contre = m["score_pour"], m["score_contre"]
    return "W" if pour > contre else ("D" if pour == contre else "L")


def _coach_matches(c, contexts, context=None):
    """v11.5.0 : tous les matchs dirigés en carrière, dans l'ordre chronologique :
    [{"saison", "team", "scope" ("club" | "nation"), "m"}]. Pour chaque ligne de season_history (équipe
    dirigée cette saison-là), on relit les matchs de l'équipe dans le contexte de la saison."""
    by = {ctx.get("season_label"): ctx for ctx in _coach_contexts(contexts, context)}
    out = []
    for h in getattr(c, "season_history", None) or []:
        team = h.get("equipe")
        if not team or team in _NON_CLUB_NAMES:
            continue
        scope = "nation" if h.get("type") == "selection" else "club"
        ctx = by.get(h.get("saison"))
        if not ctx:
            continue
        key = "nation_match_events" if scope == "nation" else "club_match_events"
        for m in nation_history._matches_of(ctx, team, key):
            if m.get("score_pour") is None or m.get("score_contre") is None:
                continue
            out.append({"saison": h.get("saison"), "team": team, "scope": scope, "m": m})
    return out


def _coach_record(entries):
    """v11.5.0 : bilan {played, wins, draws, losses, gf, ga, pct} d'une liste d'entrées de _coach_matches."""
    w = d = l = gf = ga = 0
    for e in entries:
        o = _coach_outcome(e["m"])
        w += o == "W"
        d += o == "D"
        l += o == "L"
        gf += e["m"]["score_pour"]
        ga += e["m"]["score_contre"]
    n = len(entries)
    return {"played": n, "wins": w, "draws": d, "losses": l, "gf": gf, "ga": ga,
            "pct": round(100 * w / n) if n else 0}


def _coach_streaks(entries):
    """v11.5.0 : plus longues séries de la carrière (dans l'ordre chronologique) :
    {"winning", "unbeaten", "winless", "losing"}."""
    best = {"winning": 0, "unbeaten": 0, "winless": 0, "losing": 0}
    cur = dict(best)
    for e in entries:
        o = _coach_outcome(e["m"])
        cur["winning"] = cur["winning"] + 1 if o == "W" else 0
        cur["unbeaten"] = cur["unbeaten"] + 1 if o != "L" else 0
        cur["winless"] = cur["winless"] + 1 if o != "W" else 0
        cur["losing"] = cur["losing"] + 1 if o == "L" else 0
        for k in best:
            best[k] = max(best[k], cur[k])
    return best


def _coach_opponents(entries):
    """v11.5.0 : [{adversaire, scope, played, wins, draws, losses, gf, ga}] pour chaque adversaire rencontré
    (un club et une sélection homonymes restent distincts)."""
    agg = {}
    for e in entries:
        m = e["m"]
        adv = m.get("adversaire")
        if not adv:
            continue
        o = agg.setdefault((adv, e["scope"]), {"adversaire": adv, "scope": e["scope"], "played": 0,
                                               "wins": 0, "draws": 0, "losses": 0, "gf": 0, "ga": 0})
        res = _coach_outcome(m)
        o["played"] += 1
        o["wins"] += res == "W"
        o["draws"] += res == "D"
        o["losses"] += res == "L"
        o["gf"] += m["score_pour"]
        o["ga"] += m["score_contre"]
    return list(agg.values())


def _coach_stints(c):
    """v11.5.0 : mandats du coach (saisons CONSÉCUTIVES sur une même équipe), du plus ancien au plus récent :
    [{"team", "type", "first", "last", "seasons", "titles", "rows", "free"}]. Une période sans équipe
    (« Libre ») forme un mandat à part (free=True)."""
    stints = []
    for h in getattr(c, "season_history", None) or []:
        team = h.get("equipe") or "Libre"
        typ = h.get("type") or "club"
        y = _tf_year(h.get("saison"))
        last = stints[-1] if stints else None
        if (last and last["team"] == team and last["type"] == typ
                and last["year"] >= 0 and y >= 0 and y - last["year"] <= 1):
            last["last"] = h.get("saison")
            last["seasons"].append(h.get("saison"))
            last["titles"].extend(h.get("titres") or [])
            last["rows"].append(h)
            last["year"] = y
        else:
            stints.append({"team": team, "type": typ, "first": h.get("saison"), "last": h.get("saison"),
                           "seasons": [h.get("saison")], "titles": list(h.get("titres") or []),
                           "rows": [h], "year": y, "free": team in _NON_CLUB_NAMES})
    return stints


def _coach_sackings(c, contexts, context=None):
    """v11.5.0 : limogeages du coach lus dans context["coach_sackings"] de chaque saison :
    [{"saison", "team", "reason", "kind"}] (la saison est celle qui vient de se terminer)."""
    out = []
    for ctx in _coach_contexts(contexts, context):
        for s in ctx.get("coach_sackings") or []:
            if s.get("name") == c.name and s.get("nat") in (None, c.nat.gent):
                out.append({"saison": ctx.get("season_label"), "team": s.get("team"),
                            "reason": s.get("reason"), "kind": s.get("kind")})
    return out


def _coach_moves(c, contexts, context=None):
    """v11.5.0 : mouvements du coach lus dans context["coach_moves"] : [{"saison", "from", "to", "type"}]."""
    out = []
    for ctx in _coach_contexts(contexts, context):
        for m in ctx.get("coach_moves") or []:
            if m.get("name") == c.name and m.get("nat") in (None, c.nat.gent):
                out.append({"saison": ctx.get("season_label"), "from": m.get("from"),
                            "to": m.get("to"), "type": m.get("type")})
    return out


def _coach_team_cell(team, typ=None):
    """v11.5.0 : cellule d'équipe (lien, « (sélection) » pour une sélection, texte brut pour Libre)."""
    if not team or team in _NON_CLUB_NAMES:
        return team or "—"
    cell = _team_link(team, depth=1)
    if typ == "selection":
        cell += ' <span class="award-meta">(sélection)</span>'
    return cell


def _coach_record_sub(rec):
    """v11.5.0 : sous-texte « 10V 3N 2D » d'un bilan."""
    return f'{rec["wins"]}V {rec["draws"]}N {rec["losses"]}D'


def _coach_record_cards(rec, with_pct=True):
    """v11.5.0 : cartes de bilan (matchs, victoires, nuls, défaites, buts) d'un _coach_record."""
    n = rec["played"]
    pct = lambda x: f"{round(100 * x / n)}&nbsp;% des matchs" if n else ""
    cards = [
        _player_career_card_html("Matchs dirigés", n),
        _player_career_card_html("Victoires", rec["wins"], pct(rec["wins"])),
        _player_career_card_html("Nuls", rec["draws"], pct(rec["draws"])),
        _player_career_card_html("Défaites", rec["losses"], pct(rec["losses"])),
        _player_career_card_html("Buts pour / contre", f'{rec["gf"]}&ndash;{rec["ga"]}',
                                 f'différence {rec["gf"] - rec["ga"]:+d}'),
    ]
    if with_pct:
        cards.append(_player_career_card_html("% de victoires", f'{rec["pct"]}&nbsp;%'))
    return "".join(cards)


# v11.5.0 : ---- onglet 1 : Aperçu ----
def _coach_blocs_html(c):
    """v11.5.0 : ligne de 4 blocs d'identité : Nationalité, Équipe actuelle, Âge, Titres en poste."""
    nat_name = getattr(c.nat, "nom", None)
    nat_html = _nation_link(nat_name, depth=1) if nat_name else c.nat.gent
    team_html = _team_link(c.club, depth=1) if c.club not in _NON_CLUB_NAMES else "Sans club"
    sel_titles = _coach_selection_trophy_count(c)
    blocs = [
        # v11.5.0 : blocs « Rôle » et « Note de la saison » retirés de l'Aperçu
        _player_bloc_html("Nationalité", nat_html, c.nat.gent),
        _player_bloc_html("Sélection actuelle" if _coach_is_selection(c) else "Club actuel", team_html),
        _player_bloc_html("Âge", f"{c.age}&nbsp;ans"),
        _player_bloc_html("Titres en poste", f"{c.get_trophies()}",
                          f"dont {sel_titles} en sélection" if sel_titles else "en tant que coach"),
    ]
    # v11.5.0 : 4 blocs -> 4 colonnes (la grille de .player-blocs en prévoit 6 par défaut)
    return f'<div class="player-blocs" style="grid-template-columns: repeat(4, minmax(0, 1fr))">{"".join(blocs)}</div>'


def _coach_season_cards_html(c, season_label, context):
    """v11.5.0 : cartes de la saison : équipe dirigée, classement, points, parcours européen / international,
    titres, distinctions et bilan des matchs de la saison."""
    h = _coach_season_row(c, season_label)
    if h is None:
        return (f'<h2>Saison {season_label}</h2><div class="card">Aucune équipe dirigée cette saison '
                f'(pas encore de poste ou coach tout juste arrivé).</div>')
    team = h.get("equipe") or "Libre"
    typ = h.get("type") or "club"
    cards = []   # v11.5.0 : carte « Équipe » retirée (l'équipe est rappelée dans le bilan de la saison)
    if h.get("classement"):
        sub = h.get("division") or ""
        value = f'{_rank_label(h["classement"])}' + (f' / {h["nb_equipes"]}' if h.get("nb_equipes") else "")
        cards.append(_player_career_card_html("Classement", value, sub))
        if h.get("points") is not None:
            cards.append(_player_career_card_html("Points", h["points"], "en championnat"))
    europe = h.get("europe") or []
    if europe:
        cards.append(_player_career_card_html("Parcours international" if typ == "selection" else "Parcours européen",
                                              "<br/>".join(europe)))
    titres = h.get("titres") or []
    cards.append(_player_career_card_html("Titres", len(titres), " &middot; ".join(titres)))
    dist = h.get("distinctions") or []
    cards.append(_player_career_card_html("Distinctions", len(dist), " &middot; ".join(dist)))
    # v11.5.0 : carte « Niveau » retirée
    html = f'<h2>Saison {season_label}</h2><div class="player-stats">{"".join(cards)}</div>'
    if team not in _NON_CLUB_NAMES and context:
        key = "nation_match_events" if typ == "selection" else "club_match_events"
        s = nation_history.season_summary(context, team, key)
        if s and s["played"]:
            rec = {"played": s["played"], "wins": s["wins"], "draws": s["draws"], "losses": s["losses"],
                   "gf": s["gf"], "ga": s["ga"], "pct": round(100 * s["wins"] / s["played"])}
            html += (f'<h3>Bilan de la saison</h3><div class="player-stats">{_coach_record_cards(rec)}</div>'
                     f'<div class="career-note">Tous les matchs de {_team_link(team, depth=1)} cette saison, '
                     f'toutes compétitions confondues. Le détail est dans l\'onglet Matchs.</div>')
    return html


def _coach_profile_cards_html(c):
    """v11.5.0 : cartes Style / Tactique / distinctions personnelles de l'Aperçu."""
    cards = []
    if getattr(c, "style", None):
        cards.append(_player_career_card_html("Style", c.style))
    if getattr(c, "tactic", None):
        cards.append(_player_career_card_html("Tactique", c.tactic))
    cards.append(_player_career_card_html("Entraîneur de l'année", f"{c.btrain}&times;"))
    cards.append(_player_career_card_html("Coach de la saison", f'{getattr(c, "csors", 0) or 0}&times;', "d'un championnat"))
    return f'<h2>Profil</h2><div class="player-stats">{"".join(cards)}</div>'


def _coach_page_html(c, season_label, back_href, past_player=None, context=None, contexts=None, players=None):
    """v11.5.0 : onglet « Aperçu » de la fiche entraîneur (coaches/<slug>.html) : blocs d'identité,
    saison en cours, profil. Remplace l'ancienne fiche à page unique (cf. _COACH_TABS)."""
    body = (_coach_blocs_html(c) + _coach_season_cards_html(c, season_label, context)
            + _coach_profile_cards_html(c))
    return _coach_shell_html(c, season_label, back_href, "coaches",
                             f"{_coach_role_label(c)} — Saison {season_label}", body,
                             f"{c.name} — Saison {season_label}", past_player)


# v11.5.0 : ---- onglet 2 : Matchs ----
def _coach_match_group(m, scope, league_label, cup_label):
    """v11.5.0 : (groupe, priorité, tour) d'un match, mêmes règles que l'onglet Matchs d'un joueur."""
    group, stage = _match_competition_key(m.get("competition"))
    if scope == "nation" or group == "Championnat":
        prio = 0
    elif group in ("Coupe", "Coupe nationale"):
        prio = 1
    elif group in ("Ligue des Champions", "Ligue Europa", "Ligue Europa Conférence") or "UEFA" in group:
        prio = 2
    else:
        prio = 3
    if scope == "club" and group == "Championnat" and league_label:
        group = league_label
    elif scope == "club" and group in ("Coupe", "Coupe nationale") and cup_label:
        group = cup_label
    # v12.7.0 : libellé de tour corrigé pour les barrages européens (cf. _match_round_label)
    return group, prio, _match_round_label(m, stage, scope)   # v12.7.0 : + scope (U21 / sélections)


def _coach_match_table_html(group, rows):
    """v11.5.0 : tableau d'une compétition (un match par ligne) + ligne de total."""
    body = ""
    for i, r in enumerate(rows, 1):
        m = r["m"]
        letter, css = _RESULT_BADGES.get(m.get("resultat"), ("—", "badge-semi"))
        body += (f'<tr><td class="num">{i}</td><td>{r["round"] or "—"}</td>'
                 f'<td>{_team_link(m["adversaire"], depth=1)}</td>'
                 f'<td>{_TERRAIN_LABELS.get(m.get("terrain"), "—")}</td>'
                 f'<td class="num"><span class="badge {css}">{letter}</span> '
                 f'{_match_link(m.get("match_id"), str(m["score_pour"]) + "&ndash;" + str(m["score_contre"]))}</td></tr>')   # v13.5.0 : score cliquable
    rec = _coach_record([{"m": r["m"]} for r in rows])
    total = (f'<tr class="match-total"><td></td><td colspan="3">Total {group}</td>'
             f'<td class="num">{_coach_record_sub(rec)} &middot; {rec["gf"]}&ndash;{rec["ga"]}</td></tr>')
    return (f'<h3>{group}</h3><div class="card"><table class="match-table"><tr><th class="num">#</th>'
            f'<th>Tour</th><th>Adversaire</th><th>Lieu</th><th class="num">Score</th></tr>{body}{total}</table></div>')


def _coach_matchs_page_html(c, season_label, context, back_href, contexts=None, players=None, past_player=None):
    """v11.5.0 : page « Matchs » (coach_matchs/<slug>.html) : tous les matchs de l'équipe dirigée cette saison,
    séparés par compétition, dans l'ordre chronologique."""
    h = _coach_season_row(c, season_label)
    team = (h or {}).get("equipe")
    typ = (h or {}).get("type") or "club"
    body = f"<h2>Matchs de la saison ({season_label})</h2>"
    if not team or team in _NON_CLUB_NAMES:
        body += '<div class="card">Aucune équipe dirigée cette saison : aucun match à afficher.</div>'
    else:
        scope = "nation" if typ == "selection" else "club"
        key = "nation_match_events" if scope == "nation" else "club_match_events"
        matches = nation_history._matches_of(context or {}, team, key)
        league_label, cup_label = (None, None) if scope == "nation" else _player_domestic_labels(team, context)
        body += f'<h3>{_team_link(team, depth=1)}</h3>'
        rows, groups, first, prio = [], {}, {}, {}
        for idx, m in enumerate(matches):
            if m.get("score_pour") is None or m.get("score_contre") is None:
                continue
            group, pr, rnd = _coach_match_group(m, scope, league_label, cup_label)
            groups.setdefault(group, []).append({"m": m, "round": rnd})
            first.setdefault(group, idx)
            prio.setdefault(group, pr)
        if not groups:
            body += '<div class="card">Aucun match enregistré pour cette équipe cette saison.</div>'
        else:
            all_rows = [{"m": r["m"]} for g in groups.values() for r in g]
            rec = _coach_record([{"m": r["m"]} for r in all_rows])
            body += (f'<div class="comp-summary">{rec["played"]} match{"s" if rec["played"] > 1 else ""} dirigé'
                     f'{"s" if rec["played"] > 1 else ""} &middot; {_coach_record_sub(rec)} &middot; '
                     f'{rec["gf"]}&ndash;{rec["ga"]} &middot; {rec["pct"]}&nbsp;% de victoires</div>')
            for g in sorted(groups, key=lambda g: (prio[g], first[g])):
                body += _coach_match_table_html(g, groups[g])
            body += ('<div class="match-note">Les matchs sont ceux de l\'équipe dirigée : le coach est celui qui '
                     'était en poste pendant la saison.</div>')
    return _coach_shell_html(c, season_label, back_href, "coach_matchs",
                             f"Matchs — Saison {season_label}", body,
                             f"{c.name} — Matchs — Saison {season_label}", past_player)


# v11.5.0 : onglet « Matchs » retiré : plus d'enregistrement dans _COACH_EXTRA_PAGES (ni routage, ni écriture statique)


# v11.5.0 : ---- onglet 3 : Statistiques ----
# v11.5.0 : carrière en club et en sélection COMBINÉES en un seul bloc « All Time »
def _coach_all_time_html(entries, c):
    """v11.5.0 : section « All Time » : bilan de TOUS les matchs dirigés (clubs et sélections confondus)."""
    if not entries:
        return ('<h2>All Time</h2><div class="card career-empty">Aucun match dirigé enregistré '
                'pour l\'instant.</div>')
    rec = _coach_record(entries)
    teams = []
    for e in entries:
        if e["team"] not in teams:
            teams.append(e["team"])
    seasons = len({e["saison"] for e in entries})
    cards = (_coach_record_cards(rec)
             + _player_career_card_html("Saisons dirigées", seasons,
                                        f'{len(teams)} équipe{"s" if len(teams) > 1 else ""}'))
    return (f'<h2>All Time</h2><div class="player-stats">{cards}</div>'
            f'<div class="career-note">Cumul de tous les matchs dirigés, clubs et sélections confondus.</div>')


def _coach_stints_table_html(c, entries):
    """v11.5.0 : tableau des mandats (équipe, période, durée, bilan, titres), le plus récent en premier."""
    stints = [s for s in _coach_stints(c) if not s["free"]]
    if not stints:
        return ""
    rows = ""
    for st in reversed(stints):
        mine = [e for e in entries if e["team"] == st["team"] and e["saison"] in st["seasons"]]
        rec = _coach_record(mine)
        rec_cell = (f'{rec["played"]} m. <span style="color:#9aa0ab">({_coach_record_sub(rec)})</span>'
                    f'<div class="award-meta">{rec["gf"]}-{rec["ga"]} &middot; {rec["pct"]}&nbsp;% de victoires</div>'
                    if rec["played"] else "—")
        n_years = len(st["seasons"])
        period = st["first"] if st["first"] == st["last"] else f'{st["first"]} &rarr; {st["last"]}'
        rows += (f'<tr><td>{_coach_team_cell(st["team"], st["type"])}</td><td>{period}</td>'
                 f'<td>{n_years} an{"s" if n_years > 1 else ""}</td><td>{rec_cell}</td>'
                 f'<td>{_selectionneur_titles_cell(st["titles"])}</td></tr>')
    return ('<h2>Mandats</h2><div class="card" style="overflow-x:auto"><table><tr><th>Équipe</th><th>Période</th>'
            f'<th>Durée</th><th>Bilan</th><th>Titres</th></tr>{rows}</table></div>')


def _coach_opp_table_html(rows, label_value):
    """v11.5.0 : tableau d'adversaires : [(opp dict, valeur affichée)]."""
    if not rows:
        return '<div class="card career-empty">Aucun adversaire à afficher pour l\'instant.</div>'
    sel_tag = ' <span class="muted">(sél.)</span>'
    body = "".join(
        f'<tr><td class="num">{i}</td><td>{_team_link(o["adversaire"], depth=1)}{sel_tag if o["scope"] == "nation" else ""}</td>'
        f'<td class="num">{val}</td><td class="num">{o["wins"]}V {o["draws"]}N {o["losses"]}D</td></tr>'
        for i, (o, val) in enumerate(rows, 1))
    return (f'<div class="card"><table><tr><th class="num">#</th><th>Adversaire</th><th class="num">{label_value}</th>'
            f'<th class="num">Bilan</th></tr>{body}</table></div>')


def _coach_extreme_match_card(title, e):
    """v11.5.0 : carte « meilleure victoire » / « plus lourde défaite »."""
    if not e:
        return _player_career_card_html(title, "—", "Aucun match")
    m = e["m"]
    letter, css = _RESULT_BADGES.get(m.get("resultat"), ("—", "badge-semi"))
    sub = (f'{e["saison"]} &middot; {m.get("competition") or "—"}<br/>'
           f'<span class="badge {css}">{letter}</span> {_team_link(e["team"], depth=1)} '
           f'{_match_link(m.get("match_id"), str(m["score_pour"]) + "&ndash;" + str(m["score_contre"]), 1, e.get("saison"))} {_team_link(m["adversaire"], depth=1)}')   # v13.5.0 : score cliquable
    return _player_career_card_html(title, f'{m["score_pour"]}&ndash;{m["score_contre"]}', sub)


def _coach_face_a_face_html(entries):
    """v11.5.0 : section « Face-à-face » : adversaires les plus affrontés, victimes préférées,
    meilleure victoire et plus longues séries positives (les bêtes noires et séries noires sont dans Négatif)."""
    opps = _coach_opponents(entries)
    favoris = sorted(opps, key=lambda o: (-o["played"], -o["wins"], o["adversaire"]))[:5]
    victimes = sorted((o for o in opps if o["wins"] > 0),
                      key=lambda o: (-o["wins"], -o["wins"] / o["played"], -(o["gf"] - o["ga"]), o["adversaire"]))[:5]
    wins = [e for e in entries if _coach_outcome(e["m"]) == "W"]
    best = max(wins, key=lambda e: (e["m"]["score_pour"] - e["m"]["score_contre"], e["m"]["score_pour"]), default=None)
    st = _coach_streaks(entries)
    cards = [_coach_extreme_match_card("Meilleure victoire", best),
             _player_career_card_html("Série de victoires", st["winning"], "plus longue de la carrière"),
             _player_career_card_html("Série d'invincibilité", st["unbeaten"], "matchs sans défaite")]
    return f"""
  <h2>Face-à-face</h2>
  <div class="face-grid">
    <div><div class="face-title">Adversaires les plus affrontés</div>{_coach_opp_table_html([(o, o["played"]) for o in favoris], "Matchs")}</div>
    <div><div class="face-title">Victimes préférées</div>{_coach_opp_table_html([(o, o["wins"]) for o in victimes], "Victoires")}</div>
  </div>
  <div class="player-stats">{"".join(cards)}</div>
"""


def _coach_evolution_rows(c, entries):
    """v11.5.0 : une ligne par saison dirigée (ordre chronologique) : note, victoires, % de victoires, titres."""
    rows = []
    for h in getattr(c, "season_history", None) or []:
        team = h.get("equipe")
        if not team or team in _NON_CLUB_NAMES:
            continue
        rec = _coach_record([e for e in entries if e["saison"] == h.get("saison") and e["team"] == team])
        rows.append({"saison": h.get("saison") or "?", "equipe": team, "type": h.get("type") or "club",
                     "note": h.get("note") or 0, "victoires": rec["wins"], "pct": rec["pct"],
                     "matchs": rec["played"], "titres": len(h.get("titres") or [])})
    return rows


def _coach_evolution_html(c, entries):
    """v11.5.0 : section « Courbes d'évolution » (note, victoires, % de victoires, titres par saison),
    avec pic de carrière et phases, comme _player_evolution_html."""
    rows = _coach_evolution_rows(c, entries)
    if not rows:
        return ('<h2>Courbes d\'évolution</h2><div class="card career-empty">Aucun historique de saison '
                'à représenter pour l\'instant.</div>')
    labels = [r["saison"] for r in rows]
    peak_i = max(range(len(rows)), key=lambda i: (rows[i]["note"], i))
    charts = []
    for title, key, color in (("Note du coach", "note", "#4da3ff"), ("Victoires", "victoires", "#5fd38d"),
                              ("% de victoires", "pct", "#f5c542"), ("Titres", "titres", "#ff7a59")):
        vals = [r[key] for r in rows]
        pk = max(range(len(vals)), key=lambda i: (vals[i], i)) if len(rows) > 1 and max(vals) > 0 else None
        charts.append(f'<div class="card evo-card"><div class="evo-title">{title}</div>'
                      f'{_svg_line_chart(labels, vals, color, pk, None)}</div>')
    best, last, first = rows[peak_i], rows[-1], rows[0]
    if len(rows) == 1:
        verdict = "Une seule saison dirigée : la courbe de carrière reste à écrire."
    elif peak_i == len(rows) - 1:
        verdict = (f'Toujours en progression : la note est passée de {first["note"]} à {last["note"]} '
                   f'et la saison la plus récente est son meilleur niveau.')
    else:
        drop = best["note"] - last["note"]
        verdict = (f'Pic de carrière en {best["saison"]} (note {best["note"]}) ; '
                   + (f'depuis, la note a reculé de {drop} point{"s" if drop > 1 else ""}.' if drop > 0
                      else "il a depuis retrouvé ce niveau."))
    table_rows = "".join(
        f'<tr><td>{r["saison"]}</td><td>{_coach_team_cell(r["equipe"], r["type"])}</td>'
        f'<td class="num">{r["note"]}</td><td class="num">{r["matchs"]}</td><td class="num">{r["victoires"]}</td>'
        f'<td class="num">{r["pct"]}&nbsp;%</td><td class="num">{r["titres"]}</td>'
        f'<td>{_career_phase(rows, i, peak_i)}</td></tr>'
        for i, r in enumerate(rows))
    return f"""
  <h2>Courbes d'évolution</h2>
  <div class="card evo-verdict">{verdict}</div>
  <div class="evo-grid">{"".join(charts)}</div>
  <h3>Données par saison</h3>
  <div class="card" style="overflow-x:auto">
    <table><tr><th>Saison</th><th>Équipe</th><th class="num">Note</th><th class="num">Matchs</th><th class="num">Victoires</th>
    <th class="num">% V.</th><th class="num">Titres</th><th>Phase</th></tr>{table_rows}</table>
  </div>
  <div class="career-note">Le pic est la saison de plus haute note du coach (la plus récente en cas d'égalité) ;
  une saison à moins de 3 points du pic est un plateau, au-delà c'est un déclin.</div>
"""


def _coach_stats_page_html(c, season_label, context, back_href, contexts=None, players=None, past_player=None):
    """v11.5.0 : page « Statistiques » (coach_stats/<slug>.html) : bloc All Time (club + sélection),
    mandats, face-à-face. v12.11.2 : les courbes d'évolution sont dans l'onglet « Évolution »."""
    entries = _coach_matches(c, contexts, context)
    body = (_coach_all_time_html(entries, c)   # v11.5.0 : club + sélection combinés
            + _coach_stints_table_html(c, entries) + _coach_face_a_face_html(entries)
            # v12.11.2 : _coach_evolution_html(c, entries) déplacé dans l'onglet « Évolution » (cf. _coach_evolution_page_html)
            + '<div class="career-note">Les matchs sont relus dans les contextes de saison conservés : '
              'les saisons antérieures au suivi détaillé n\'apparaissent pas dans les bilans.</div>')
    return _coach_shell_html(c, season_label, back_href, "coach_stats",
                             f"Statistiques — Saison {season_label}", body,
                             f"{c.name} — Statistiques — Saison {season_label}", past_player)


_COACH_EXTRA_PAGES["coach_stats"] = _coach_stats_page_html


# v12.11.2 : ---- onglet « Évolution » de la fiche entraîneur ----
# v12.11.2 : 1. bloc « Courbes d'évolution » (déplacé de l'onglet Statistiques) ;
# v12.11.2 : 2. tableau « Justification des montées / descentes » : pour chaque saison, note avant -> après et la raison du
# v12.11.2 :    calcul (place attendue vs place finale, zone neutre, facteur de freinage, bonus de titre, parcours en sélection).
# v12.11.2 :    Les détails viennent de season_history[i]["note_detail"] (cf. coaches.evolve_coach_notes, v12.11.2). Les saisons
# v12.11.2 :    antérieures à ce suivi affichent ce qui est connu (classement final) sans le détail du calcul.
def _fmt_signed(v):
    """v12.11.2 : entier / décimal signé avec vrai signe moins (+2, −1, 0)."""
    if not v:
        return "0"
    txt = f"{abs(v):g}"
    return f"+{txt}" if v > 0 else f"−{txt}"


def _coach_note_reason_html(h, co):
    """v12.11.2 : texte HTML qui justifie la variation de note d'une saison (h = ligne de season_history, co = module coaches)."""
    d = h.get("note_detail")
    if not d:
        # v12.11.2 : saison sans détail enregistré : on montre au moins le classement final connu
        cl, nb = h.get("classement"), h.get("nb_equipes")
        if h.get("note_delta") is None:
            return '<span style="color:#6f7685">Variation non suivie à cette époque.</span>'
        base = f"Classé {cl}<sup>e</sup> sur {nb}. " if cl and nb else ""
        return base + '<span style="color:#6f7685">Détail du calcul non conservé pour cette saison.</span>'
    parts = []
    if d.get("type") == "selection":
        parcours = d.get("parcours")
        if parcours:
            label, stage, final, expected, played = parcours
            parts.append(f"Parcours le plus décevant : {_esc(str(label))}"
                         + (f" ({_esc(str(stage))})" if stage else " (non qualifié)")
                         + f", {final}<sup>e</sup> sur {played} pour {expected}<sup>e</sup> attendu.")
        if d.get("titres"):
            parts.append(f"🏆 Titre(s) : {_esc(', '.join(d['titres']))} (+{d.get('points_titres', 0)} avant freinage, plafonné à +{co.NOTE_MAX_UP}).")
        zone = d.get("zone")
        if zone == "hausse":
            parts.append(f"Hausse : base +{d.get('base')} × facteur {d.get('facteur')} (plus la note est haute, plus la hausse est freinée).")
        elif zone == "baisse":
            parts.append(f"Baisse : parcours décevant, base −{d.get('base')} × facteur {d.get('facteur')} "
                         f"(écart {d.get('ecart')} ≥ {co.NOTE_SEL_SHORTFALL_MILD if d.get('base') == 1 else co.NOTE_SEL_SHORTFALL_HARD}).")
        else:
            parts.append("Parcours conforme à l'attente (ou sans compétition) : note inchangée.")
    else:
        if not d.get("classement"):
            parts.append("Pas de classement exploitable cette saison : note inchangée.")
        else:
            div = f"{_esc(str(d['division']))} : " if d.get("division") else ""
            ecart_txt = f"{d['ecart']:+.2f}".replace("-", "−")   # v12.11.2 : vrai signe moins (sans toucher au nom de division)
            parts.append(f"{div}{d['final']}<sup>e</sup> sur {d['taille']} pour {d['attendu']}<sup>e</sup> attendu "
                         f"(écart {ecart_txt}, zone neutre ±{co.NOTE_NEUTRAL_ZONE:.2f}).")
            zone = d.get("zone")
            if zone == "hausse":
                parts.append(f"Sur-performance : base +{d['base']} × facteur {d['facteur']}" + (" (hausse freinée pour une note élevée)." if d['facteur'] < 1 else "."))
            elif zone == "baisse":
                parts.append(f"Sous-performance : base −{d['base']} × facteur {d['facteur']}" + (" (baisse atténuée pour une note basse)." if d['facteur'] < 1 else "."))
            else:
                parts.append("Dans la zone neutre : objectif rempli, note inchangée.")
            if d.get("bonus_titre"):
                parts.append(f"🏆 Bonus titre « surprise » +{d['bonus_titre']} ({_esc(', '.join(d.get('titres') or []))}).")
    if d.get("borne"):
        parts.append(f"Variation écrêtée par les bornes {co.NOTE_MIN}-{co.NOTE_MAX}.")
    return " ".join(parts)


def _coach_note_justification_html(c):
    """v12.11.2 : section « Justification des montées / descentes » (tableau saison par saison)."""
    import coaches as _co
    hist = [h for h in (getattr(c, "season_history", None) or [])
            if h.get("equipe") and h.get("equipe") not in _NON_CLUB_NAMES]
    # v12.11.3 : bloc « Comment la note évolue. » retiré (variable `rules` supprimée)
    if not hist:
        return ('<h2>Justification des montées / descentes</h2>' +   # v12.11.3 : sans le bloc de règles
                '<div class="card career-empty">Aucune saison dirigée à justifier pour l\'instant.</div>')
    rows = []
    for h in hist:
        before = h.get("note")
        after = h.get("note_apres")
        delta = h.get("note_delta")
        if delta is None:
            arrow, dcell = (str(before) if before is not None else "—"), '<span style="color:#6f7685">—</span>'
        else:
            color = "#5fd38d" if delta > 0 else ("#ff7a59" if delta < 0 else "#8b93a3")
            arrow = f"{before} &rarr; {after}"
            dcell = f'<b style="color:{color}">{_fmt_signed(delta)}</b>'
        rows.append(f'<tr><td>{h.get("saison") or "?"}</td><td>{_coach_team_cell(h.get("equipe"), h.get("type") or "club")}</td>'
                    f'<td class="num">{arrow}</td><td class="num">{dcell}</td>'
                    f'<td>{_coach_note_reason_html(h, _co)}</td></tr>')
    return f"""
  <h2>Justification des montées / descentes</h2>
  <div class="card" style="overflow-x:auto">
    <table><tr><th>Saison</th><th>Équipe</th><th class="num">Note</th><th class="num">Variation</th><th>Justification</th></tr>{"".join(rows)}</table>
  </div>
  <div class="career-note">La note affichée « avant » est celle de la saison jouée ; « après » est la note avec laquelle le coach démarre la saison suivante.</div>
"""


def _coach_evolution_page_html(c, season_label, context, back_href, contexts=None, players=None, past_player=None):
    """v12.11.2 : page « Évolution » (coach_evolution/<slug>.html) : courbes d'évolution (déplacées de l'onglet
    Statistiques) + tableau de justification des montées / descentes de note."""
    entries = _coach_matches(c, contexts, context)
    body = _coach_evolution_html(c, entries) + _coach_note_justification_html(c)
    return _coach_shell_html(c, season_label, back_href, "coach_evolution",
                             f"Évolution — Saison {season_label}", body,
                             f"{c.name} — Évolution — Saison {season_label}", past_player)


_COACH_EXTRA_PAGES["coach_evolution"] = _coach_evolution_page_html


# v11.4.5 : ---- onglet « Joueurs » de la fiche entraîneur ----
# Quatre sections, toutes DÉDUITES de Player.season_history et Player.transfer_history (aucune donnée à stocker) :
#   1. Joueurs les plus utilisés : matchs disputés sous ses ordres (clubs et sélection confondus) ;
#   2. Jeunes lancés            : joueurs de <= 21 ans ayant disputé >= 10 matchs sous ses ordres, avec ce qu'ils sont devenus ;
#   3. Meilleures recrues       : joueurs qu'il a fait venir (coach enregistré au transfert, sinon déduit, cf. _tf_coach_for)
#                                 classés par niveau la saison suivant l'arrivée ;
#   4. Flops                    : achats de >= _FLOP_MIN_PRICE M€ dont le niveau a chuté de >= _FLOP_MIN_DROP points
#                                 OU qui ont peu joué (<= _COACH_FLOP_MAX_MATCHES matchs) la saison suivant l'arrivée.
_COACH_YOUNG_MAX_AGE = 21          # même plafond d'âge que _YOUNG_SIGNING_MAX_AGE (Golden Boy)
_COACH_YOUNG_MIN_MATCHES = 10      # matchs minimum sous ses ordres pour être « lancé »
_COACH_BEST_RECRUIT_MIN_MATCHES = 10   # une recrue qui n'a pas joué n'est pas une « meilleure recrue »
_COACH_FLOP_MAX_MATCHES = 8        # en dessous : recrue placardisée
_COACH_PLAYERS_TOP = 10


def _coach_player_pool(players):
    """v11.4.5 : joueurs uniques (par nom) parmi actifs + retraités."""
    pool = {}
    for p in players or []:
        pool.setdefault(p.name, p)
    return list(pool.values())


def _coach_player_cell(p):
    """v11.4.5 : cellule joueur : lien, poste / nationalité, mention « retraité »."""
    retired = ' <span class="muted">(retraité)</span>' if _is_retired(p) else ""
    return (f'{_player_link(p.name, depth=1)}{retired}'
            f'<div class="award-meta">{p.post.abrv} &middot; {p.nat.gent}</div>')


def _coach_squad_rows(c, pool):
    """v11.4.5 : ({nom: usage}, {nom: jeune lancé}) d'après les saisons dirigées par `c`.
    usage = {p, matchs, seasons, buts, passes} ; jeune = {p, h, age, matchs}."""
    club_seasons, nation_seasons = set(), set()
    for h in getattr(c, "season_history", None) or []:
        team = h.get("equipe")
        if not team or team in _NON_CLUB_NAMES:
            continue
        (nation_seasons if h.get("type") == "selection" else club_seasons).add((team, h.get("saison")))
    used, young = {}, {}
    for p in pool:
        nat = getattr(getattr(p, "nat", None), "nom", None)
        for h in getattr(p, "season_history", None) or []:
            saison = h.get("saison")
            m_club, m_nat = h.get("matchs_joues") or 0, h.get("matchs_joues_selection") or 0
            under_club = bool(m_club) and (h.get("club"), saison) in club_seasons
            under_nat = bool(m_nat) and (nat, saison) in nation_seasons
            if not (under_club or under_nat):
                continue
            u = used.setdefault(p.name, {"p": p, "matchs": 0, "seasons": set(), "buts": 0, "passes": 0})
            if under_club:
                u["matchs"] += m_club
                u["buts"] += h.get("buts") or 0
                u["passes"] += h.get("passes_decisives") or 0
            if under_nat:
                u["matchs"] += m_nat
                u["buts"] += h.get("buts_selection") or 0
                u["passes"] += h.get("passes_selection") or 0
            u["seasons"].add(saison)
            age = h.get("age")
            if (under_club and m_club >= _COACH_YOUNG_MIN_MATCHES and age is not None
                    and age <= _COACH_YOUNG_MAX_AGE and p.name not in young):
                young[p.name] = {"p": p, "h": h, "age": age, "matchs": m_club}
    return used, young


def _coach_recruits(c, pool, context):
    """v11.4.5 : transferts dont `c` est le coach recruteur : [{p, t, price, season, club, note_then,
    note_after, matchs, valeur_after}] ; note_after / matchs = la saison SUIVANT l'arrivée au club
    (None si le joueur n'y a pas joué cette saison-là)."""
    out = []
    for p in pool:
        hist = {h.get("saison"): h for h in getattr(p, "season_history", None) or []}
        for t in getattr(p, "transfer_history", None) or []:
            dest, season = t.get("vers"), t.get("saison")
            if not dest or dest in _NON_CLUB_NAMES or dest == "Suspendu" or not season:
                continue
            recruiter, _est = _tf_coach_for(dest, season, context, t.get("coach"))
            if recruiter != c.name:
                continue
            then, nxt = hist.get(season), hist.get(_tf_next_season(season))
            if nxt is not None and nxt.get("club") != dest:
                nxt = None   # parti avant d'avoir joué une saison complète pour ce coach
            out.append({"p": p, "t": t, "price": t.get("montant") or 0, "season": season, "club": dest,
                        "note_then": then.get("note") if then else None,
                        "note_after": nxt.get("note") if nxt else None,
                        "matchs": (nxt.get("matchs_joues") or 0) if nxt else None,
                        "valeur_after": nxt.get("valeur") if nxt else None})
    return out


def _coach_price_cell(r):
    return f'{r["price"]:g}&nbsp;M€' if r["price"] else "Libre"


def _coach_used_table_html(used):
    """v11.4.5 : tableau des joueurs les plus utilisés."""
    if not used:
        return ('<h2>Joueurs les plus utilisés</h2><div class="card career-empty">Aucun joueur suivi sous ses ordres '
                '(l\'historique de saison des joueurs ne couvre pas ses mandats).</div>')
    top = sorted(used.values(), key=lambda u: (-u["matchs"], -len(u["seasons"]), u["p"].name))[:_COACH_PLAYERS_TOP]
    rows = "".join(
        f'<tr><td class="num">{i}</td><td>{_coach_player_cell(u["p"])}</td><td class="num">{u["matchs"]}</td>'
        f'<td class="num">{len(u["seasons"])}</td><td class="num">{u["buts"]}</td><td class="num">{u["passes"]}</td></tr>'
        for i, u in enumerate(top, 1))
    return ('<h2>Joueurs les plus utilisés</h2><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th>'
            '<th>Joueur</th><th class="num">Matchs</th><th class="num">Saisons</th><th class="num">Buts</th>'
            f'<th class="num">Passes D.</th></tr>{rows}</table></div>'
            '<div class="career-note">Matchs disputés sous ses ordres, en club et en sélection selon l\'équipe qu\'il dirigeait ; '
            f'{len(used)} joueurs différents ont joué pour lui.</div>')


def _coach_young_table_html(young):
    """v11.4.5 : tableau des jeunes lancés, classés par pic de carrière."""
    head = '<h2>Jeunes lancés</h2>'
    if not young:
        return (head + f'<div class="card career-empty">Aucun joueur de {_COACH_YOUNG_MAX_AGE}&nbsp;ans ou moins n\'a disputé '
                f'{_COACH_YOUNG_MIN_MATCHES} matchs ou plus sous ses ordres.</div>')
    entries = []
    for y in young.values():
        hist = getattr(y["p"], "season_history", None) or []
        entries.append({**y, "peak_note": max((h.get("note") or 0) for h in hist) if hist else 0,
                        "peak_val": max((h.get("valeur") or 0) for h in hist) if hist else 0})
    entries.sort(key=lambda e: (-e["peak_note"], -e["peak_val"], e["p"].name))
    rows = ""
    for i, e in enumerate(entries[:_COACH_PLAYERS_TOP], 1):
        h = e["h"]
        rows += (f'<tr><td class="num">{i}</td><td>{_coach_player_cell(e["p"])}</td><td class="num">{e["age"]}&nbsp;ans</td>'
                 f'<td>{h.get("saison") or "?"}<div class="award-meta">{_team_link(h.get("club"), depth=1)}</div></td>'
                 f'<td class="num">{e["matchs"]}</td><td class="num">{h.get("note", "—")} &rarr; <strong>{e["peak_note"]}</strong></td>'
                 f'<td class="num">{h.get("valeur", "—")} &rarr; <strong>{e["peak_val"]}</strong></td></tr>')
    return (head + '<div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th><th>Joueur</th>'
            '<th class="num">Âge</th><th>Saison de lancement</th><th class="num">Matchs</th>'
            '<th class="num">Note (alors &rarr; pic)</th><th class="num">Valeur M€ (alors &rarr; pic)</th></tr>'
            f'{rows}</table></div><div class="career-note">{len(young)} joueur{"s" if len(young) > 1 else ""} '
            f'de {_COACH_YOUNG_MAX_AGE}&nbsp;ans ou moins ayant disputé au moins {_COACH_YOUNG_MIN_MATCHES} matchs sous ses ordres ; '
            'classés par pic de note de carrière, puis valeur maximale.</div>')


def _coach_recruits_html(recruits):
    """v11.4.5 : sections « Meilleures recrues » et « Flops »."""
    head = '<h2>Meilleures recrues</h2>'
    if not recruits:
        return (head + '<div class="card career-empty">Aucun transfert enregistré avec ce coach comme recruteur '
                '(les transferts antérieurs à la 11.3.7 sont rattachés au coach par déduction).</div>')
    best = [r for r in recruits if r["note_after"] is not None and (r["matchs"] or 0) >= _COACH_BEST_RECRUIT_MIN_MATCHES]
    best.sort(key=lambda r: (-r["note_after"], -(r["note_after"] - (r["note_then"] if r["note_then"] is not None else r["note_after"])),
                             r["price"], r["p"].name))
    if best:
        rows = ""
        for i, r in enumerate(best[:_COACH_PLAYERS_TOP], 1):
            delta = "" if r["note_then"] is None else f' <span class="muted">({r["note_after"] - r["note_then"]:+d})</span>'
            then = "—" if r["note_then"] is None else r["note_then"]
            rows += (f'<tr><td class="num">{i}</td><td>{_coach_player_cell(r["p"])}</td><td>{r["season"]}'
                     f'<div class="award-meta">{_team_link(r["club"], depth=1)}</div></td><td class="num">{_coach_price_cell(r)}</td>'
                     f'<td class="num">{then} &rarr; <strong>{r["note_after"]}</strong>{delta}</td><td class="num">{r["matchs"]}</td></tr>')
        best_html = (head + '<div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th><th>Joueur</th>'
                     '<th>Arrivée</th><th class="num">Prix</th><th class="num">Note (arrivée &rarr; saison suivante)</th>'
                     f'<th class="num">Matchs</th></tr>{rows}</table></div>'
                     f'<div class="career-note">{len(recruits)} recrue{"s" if len(recruits) > 1 else ""} au total. Classées par niveau '
                     f'la saison suivant l\'arrivée (au moins {_COACH_BEST_RECRUIT_MIN_MATCHES} matchs), puis par progression et prix.</div>')
    else:
        best_html = head + '<div class="card career-empty">Aucune recrue n\'a encore disputé une saison complète sous ses ordres.</div>'
    flops = []
    for r in recruits:
        if r["note_after"] is None or r["price"] < _FLOP_MIN_PRICE:
            continue
        drop = (r["note_then"] - r["note_after"]) if r["note_then"] is not None else 0
        idle = (r["matchs"] or 0) <= _COACH_FLOP_MAX_MATCHES
        if drop >= _FLOP_MIN_DROP or idle:
            reasons = []
            if drop >= _FLOP_MIN_DROP:
                reasons.append(f"Chute de niveau (&minus;{drop})")
            if idle:
                reasons.append(f'Peu utilisé ({r["matchs"]} match{"s" if r["matchs"] > 1 else ""})')
            flops.append({**r, "reason": " &middot; ".join(reasons),
                          "score": r["price"] * (max(drop, 0) + (5 if idle else 0))})
    flops.sort(key=lambda r: (-r["score"], r["p"].name))
    if flops:
        rows = "".join(
            f'<tr><td class="num">{i}</td><td>{_coach_player_cell(r["p"])}</td><td>{r["season"]}'
            f'<div class="award-meta">{_team_link(r["club"], depth=1)}</div></td><td class="num">{_coach_price_cell(r)}</td>'
            f'<td>{r["reason"]}</td></tr>' for i, r in enumerate(flops[:_COACH_PLAYERS_TOP], 1))
        flop_html = ('<h2>Flops</h2><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th><th>Joueur</th>'
                     f'<th>Arrivée</th><th class="num">Prix</th><th>Raison</th></tr>{rows}</table></div>'
                     f'<div class="career-note">Achats de {_FLOP_MIN_PRICE}&nbsp;M€ ou plus dont le niveau a baissé d\'au moins '
                     f'{_FLOP_MIN_DROP} points, ou qui ont joué {_COACH_FLOP_MAX_MATCHES} matchs ou moins la saison suivant '
                     'l\'arrivée ; classés par prix &times; gravité.</div>')
    else:
        flop_html = '<h2>Flops</h2><div class="card career-empty">Aucun flop : aucune recrue chère n\'a déçu.</div>'
    return best_html + flop_html


def _coach_joueurs_page_html(c, season_label, context, back_href, contexts=None, players=None, past_player=None):
    """v11.4.5 : page « Joueurs » (coach_joueurs/<slug>.html) : joueurs les plus utilisés, jeunes lancés,
    meilleures recrues et flops."""
    pool = _coach_player_pool(players)
    used, young = _coach_squad_rows(c, pool)
    recruits = _coach_recruits(c, pool, context)
    spent = sum(r["price"] for r in recruits)
    cards = [_player_career_card_html("Joueurs utilisés", len(used)),
             _player_career_card_html("Jeunes lancés", len(young), f"{_COACH_YOUNG_MAX_AGE} ans ou moins"),
             _player_career_card_html("Recrues", len(recruits), f"{sum(1 for r in recruits if r['price'])} payantes"),
             _player_career_card_html("Dépenses en recrues", f"{spent:g}&nbsp;M€" if spent else "—", "transferts payants")]
    body = ('<h2>Joueurs</h2><div class="player-stats">' + "".join(cards) + "</div>"
            + _coach_used_table_html(used) + _coach_young_table_html(young) + _coach_recruits_html(recruits))
    if not pool:
        body += '<div class="match-note">Historique des joueurs indisponible pour cette page.</div>'
    return _coach_shell_html(c, season_label, back_href, "coach_joueurs",
                             f"Joueurs — Saison {season_label}", body,
                             f"{c.name} — Joueurs — Saison {season_label}", past_player)


_COACH_EXTRA_PAGES["coach_joueurs"] = _coach_joueurs_page_html


# v11.5.0 : ---- onglet 4 : Palmarès ----
def _coach_titles_by_team_html(c):
    """v11.5.0 : titres remportés, regroupés par équipe (depuis trophy_history)."""
    history = getattr(c, "trophy_history", None) or []
    by_team = {}
    for t in history:
        team = t.get("equipe")
        if team:
            by_team[team] = by_team.get(team, 0) + 1
    if not by_team:
        return ""
    rows = "".join(f'<tr><td>{_team_link(team, depth=1)}</td><td class="num">{n}</td></tr>'
                   for team, n in sorted(by_team.items(), key=lambda kv: (-kv[1], kv[0])))
    return ('<h3>Titres par équipe</h3><div class="card"><table><tr><th>Équipe</th><th class="num">Titres</th></tr>'
            f'{rows}</table></div>')


def _coach_palmares_page_html(c, season_label, context, back_href, contexts=None, players=None, past_player=None):
    """v11.5.0 : page « Palmarès » (coach_palmares/<slug>.html) : distinctions, titres remportés en poste,
    titres par équipe, historique des saisons."""
    body = (_coach_awards_html(c).replace("<h2>Distinctions</h2>", "<h2>Distinctions individuelles</h2>")
            + _coach_trophies_html(c) + _coach_titles_by_team_html(c) + _coach_season_history_html(c))
    return _coach_shell_html(c, season_label, back_href, "coach_palmares",
                             f"Palmarès — Saison {season_label}", body,
                             f"{c.name} — Palmarès — Saison {season_label}", past_player)


_COACH_EXTRA_PAGES["coach_palmares"] = _coach_palmares_page_html


# v11.5.0 : ---- onglet 5 : Parcours (équivalent « Transferts ») ----
def _coach_parcours_page_html(c, season_label, context, back_href, contexts=None, players=None, past_player=None):
    """v11.5.0 : page « Parcours » (coach_parcours/<slug>.html) : équipes dirigées, mandats (avec fin de
    mandat : limogeage, départ, toujours en poste), périodes sans poste, mouvements enregistrés."""
    stints = _coach_stints(c)
    sackings = _coach_sackings(c, contexts, context)
    moves = _coach_moves(c, contexts, context)
    posts = [s for s in stints if not s["free"]]
    if not posts and not moves:
        body = ('<h2>Parcours</h2><div class="card">Aucun mandat enregistré pour ce coach '
                '(sauvegarde antérieure au suivi des saisons d\'entraîneur).</div>')
    else:
        teams = []
        for s in posts:
            if s["team"] not in teams:
                teams.append(s["team"])
        longest = max(posts, key=lambda s: len(s["seasons"]), default=None)
        free_seasons = sum(len(s["seasons"]) for s in stints if s["free"])
        cards = [
            _player_career_card_html("Équipes dirigées", len(teams)),
            _player_career_card_html("Mandats", len(posts), f'{sum(len(s["seasons"]) for s in posts)} saisons au total'),
            _player_career_card_html("Mandat le plus long", f'{len(longest["seasons"])}&nbsp;an{"s" if len(longest["seasons"]) > 1 else ""}'
                                     if longest else "—", _coach_team_cell(longest["team"], longest["type"]) if longest else ""),
            _player_career_card_html("Saisons sans poste", free_seasons),
            _player_career_card_html("Limogeages", len(sackings)),
        ]
        body = '<h2>Parcours</h2><div class="player-stats">' + "".join(cards) + "</div>"
        body += _coach_club_history_html(c).replace("<h2>Historique de club</h2>", "<h3>Équipes successives</h3>")
        rows = ""
        for st in reversed(stints):
            n_years = len(st["seasons"])
            period = st["first"] if st["first"] == st["last"] else f'{st["first"]} &rarr; {st["last"]}'
            if st["free"]:
                kind, end = "Sans poste", ""
            else:
                kind = "Sélection" if st["type"] == "selection" else "Club"
                sack = next((s for s in sackings if s["saison"] == st["last"] and s["team"] == st["team"]), None)
                if sack:
                    end = f'<span class="badge badge-relegated">Limogé</span><div class="award-meta">{sack.get("reason") or ""}</div>'
                elif st is stints[-1]:
                    end = '<span class="badge badge-champion">En poste</span>'
                else:
                    end = "Départ"
            rows += (f'<tr><td>{_coach_team_cell(st["team"], st["type"])}</td><td>{kind}</td><td>{period}</td>'
                     f'<td>{n_years} an{"s" if n_years > 1 else ""}</td>'
                     f'<td>{_selectionneur_titles_cell(st["titles"])}</td><td>{end}</td></tr>')
        body += ('<h3>Détail des mandats</h3><div class="card" style="overflow-x:auto"><table><tr><th>Équipe</th><th>Type</th>'
                 f'<th>Période</th><th>Durée</th><th>Titres</th><th>Fin du mandat</th></tr>{rows}</table></div>')
        if moves:
            mrows = "".join(
                f'<tr><td>{m["saison"]}</td><td>{_coach_team_cell(m["from"])}</td><td>{_coach_team_cell(m["to"])}</td>'
                f'<td>{m["type"] or "—"}</td></tr>' for m in reversed(moves))
            body += ('<h3>Mouvements enregistrés</h3><div class="card"><table><tr><th>Intersaison</th><th>Départ de</th>'
                     f'<th>Arrivée à</th><th>Type</th></tr>{mrows}</table></div>')
        body += ('<div class="match-note">Un mandat regroupe des saisons consécutives sur une même équipe. Les limogeages '
                 'et mouvements sont relus dans les contextes de saison conservés ; un départ sans limogeage connu est '
                 'affiché « Départ ».</div>')
    return _coach_shell_html(c, season_label, back_href, "coach_parcours",
                             f"Parcours — Saison {season_label}", body,
                             f"{c.name} — Parcours — Saison {season_label}", past_player)


_COACH_EXTRA_PAGES["coach_parcours"] = _coach_parcours_page_html


# v11.5.0 : ---- onglet 6 : Négatif ----
def _coach_negatif_page_html(c, season_label, context, back_href, contexts=None, players=None, past_player=None):
    """v11.5.0 : page « Négatif » (coach_negatif/<slug>.html) : limogeages, saisons difficiles (bas de
    tableau), périodes sans poste, séries noires, bêtes noires et plus lourdes défaites."""
    entries = _coach_matches(c, contexts, context)
    sackings = _coach_sackings(c, contexts, context)
    history = getattr(c, "season_history", None) or []
    # Limogeages
    if sackings:
        rows = "".join(f'<tr><td>{s["saison"]}</td><td>{_coach_team_cell(s["team"], "selection" if s["kind"] == "selection" else None)}</td>'
                       f'<td>{s.get("reason") or "—"}</td></tr>' for s in reversed(sackings))
        sack_html = ('<h2>Limogeages</h2><div class="card"><table><tr><th>Saison</th><th>Équipe</th><th>Raison</th></tr>'
                     f'{rows}</table></div>')
    else:
        sack_html = '<h2>Limogeages</h2><div class="card">Aucun limogeage enregistré : le coach n\'a jamais été renvoyé.</div>'
    # Saisons difficiles : bas de tableau (dernier tiers) en championnat
    hard = [h for h in history if h.get("classement") and (h.get("nb_equipes") or 0) >= 8
            and h["classement"] > round(2 * h["nb_equipes"] / 3)]
    if hard:
        rows = "".join(f'<tr><td>{h.get("saison")}</td><td>{_coach_team_cell(h.get("equipe"))}</td>'
                       f'<td>{h.get("division") or "—"}</td><td class="num">{_rank_label(h["classement"])} / {h["nb_equipes"]}</td>'
                       f'<td class="num">{h.get("points", "—")}</td></tr>' for h in reversed(hard))
        hard_html = ('<h2>Saisons difficiles</h2><div class="card"><table><tr><th>Saison</th><th>Équipe</th><th>Championnat</th>'
                     f'<th class="num">Place</th><th class="num">Points</th></tr>{rows}</table></div>'
                     '<div class="career-note">Saisons terminées dans le dernier tiers du classement du championnat.</div>')
    else:
        hard_html = '<h2>Saisons difficiles</h2><div class="card">Aucune saison terminée dans le bas de tableau.</div>'
    free = sum(1 for h in history if (h.get("equipe") or "Libre") in _NON_CLUB_NAMES)
    cards = [_player_career_card_html("Limogeages", len(sackings)),
             _player_career_card_html("Saisons difficiles", len(hard), "bas de tableau"),
             _player_career_card_html("Saisons sans poste", free)]
    # Résultats négatifs
    neg_html = ""
    if entries:
        st = _coach_streaks(entries)
        rec = _coach_record(entries)
        losses = [e for e in entries if _coach_outcome(e["m"]) == "L"]
        worst = max(losses, key=lambda e: (e["m"]["score_contre"] - e["m"]["score_pour"], e["m"]["score_contre"]), default=None)
        cards += [_player_career_card_html("Défaites", rec["losses"], f'{round(100 * rec["losses"] / rec["played"])}&nbsp;% des matchs'),
                  _player_career_card_html("Série de défaites", st["losing"], "plus longue de la carrière"),
                  _player_career_card_html("Série sans victoire", st["winless"], "plus longue de la carrière"),
                  _coach_extreme_match_card("Plus lourde défaite", worst)]
        opps = _coach_opponents(entries)
        betes = sorted((o for o in opps if o["losses"] > 0),
                       key=lambda o: (-o["losses"], -o["losses"] / o["played"], o["gf"] - o["ga"], o["adversaire"]))[:5]
        neg_html = ('<h2>Bêtes noires</h2><div class="face-title">Adversaires contre qui il a le plus perdu</div>'
                    + _coach_opp_table_html([(o, o["losses"]) for o in betes], "Défaites"))
    else:
        neg_html = ('<div class="card career-empty">Aucun match enregistré : séries noires et bêtes noires '
                    'indisponibles.</div>')
    # v11.6.2 : synthèse sur 2 lignes de 3 cartes (au lieu d'une ligne de 6)
    body = ('<h2>Synthèse</h2><div class="player-stats" style="grid-template-columns:repeat(3,minmax(0,1fr))">' + "".join(cards) + "</div>"
            + sack_html + hard_html + neg_html)
    return _coach_shell_html(c, season_label, back_href, "coach_negatif",
                             f"Négatif — Saison {season_label}", body,
                             f"{c.name} — Négatif — Saison {season_label}", past_player)


_COACH_EXTRA_PAGES["coach_negatif"] = _coach_negatif_page_html


# v11.5.0 : ---- onglet 7 : Style & Tactique (équivalent « Rôle & Position ») ----
def _coach_rank_html(c):
    """v11.5.0 : rang du coach par note parmi les coachs en poste (tous, puis même rôle club / sélection)."""
    pool = [x for x in (_COACH_LIST or []) if getattr(x, "club", None) not in _NON_CLUB_NAMES]
    if c not in pool:
        return ""
    def rank_in(group):
        return 1 + sum(1 for x in group if (x.note or 0) > (c.note or 0)), len(group)
    r_all, n_all = rank_in(pool)
    same = [x for x in pool if _coach_is_selection(x) == _coach_is_selection(c)]
    r_role, n_role = rank_in(same)
    role_plural = "sélectionneurs" if _coach_is_selection(c) else "entraîneurs de club"
    cards = [_player_career_card_html("Rang (tous les coachs)", f"{r_all}<sup>{'er' if r_all == 1 else 'e'}</sup>", f"sur {n_all} coachs en poste"),
             _player_career_card_html(f"Rang ({role_plural})", f"{r_role}<sup>{'er' if r_role == 1 else 'e'}</sup>", f"sur {n_role}")]
    return (f'<h2>Classement</h2><div class="player-stats">{"".join(cards)}</div>'
            f'<div class="career-note">Classement par note de la saison ; les ex æquo partagent le même rang.</div>')


def _coach_similar_html(c):
    """v11.5.0 : coachs au profil proche (même tactique en priorité, puis même style), triés par écart de note."""
    pool = [x for x in (_COACH_LIST or []) if x is not c and x.name != c.name
            and getattr(x, "club", None) not in _NON_CLUB_NAMES]
    scored = []
    for x in pool:
        same_t = bool(getattr(c, "tactic", None)) and getattr(x, "tactic", None) == c.tactic
        same_s = bool(getattr(c, "style", None)) and getattr(x, "style", None) == c.style
        if same_t or same_s:
            scored.append((0 if same_t else 1, abs((x.note or 0) - (c.note or 0)), x.name, x))
    if not scored:
        return ""
    scored.sort(key=lambda t: t[:3])
    rows = "".join(
        f'<tr><td>{_coach_link_plain(x.name, depth=1)}<div class="award-meta">{x.nat.gent}</div></td>'
        f'<td>{_team_link(x.club, depth=1, plain=True)}</td><td>{getattr(x, "style", None) or "—"}</td>'
        f'<td>{getattr(x, "tactic", None) or "—"}</td><td class="num">{x.note}</td></tr>'
        for _p, _d, _n, x in scored[:6])
    return ('<h2>Profils proches</h2><div class="card"><table><tr><th>Coach</th><th>Équipe</th><th>Style</th>'
            f'<th>Tactique</th><th class="num">Note</th></tr>{rows}</table></div>'
            '<div class="career-note">Même tactique en priorité, puis même style ; les plus proches en note d\'abord.</div>')


def _coach_terrain_html(entries):
    """v11.5.0 : bilan par lieu (domicile / extérieur / terrain neutre) sur toute la carrière."""
    if not entries:
        return ""
    rows = ""
    for key, label in _TERRAIN_LABELS.items():
        sub = [e for e in entries if e["m"].get("terrain") == key]
        if not sub:
            continue
        rec = _coach_record(sub)
        rows += (f'<tr><td>{label}</td><td class="num">{rec["played"]}</td><td class="num">{rec["wins"]}</td>'
                 f'<td class="num">{rec["draws"]}</td><td class="num">{rec["losses"]}</td>'
                 f'<td class="num">{rec["gf"]}&ndash;{rec["ga"]}</td><td class="num">{rec["pct"]}&nbsp;%</td></tr>')
    if not rows:
        return ""
    return ('<h2>Domicile / Extérieur</h2><div class="card"><table><tr><th>Lieu</th><th class="num">Matchs</th>'
            '<th class="num">V</th><th class="num">N</th><th class="num">D</th><th class="num">Buts</th>'
            f'<th class="num">% V.</th></tr>{rows}</table></div>')


def _coach_style_page_html(c, season_label, context, back_href, contexts=None, players=None, past_player=None):
    """v11.5.0 : page « Style & Tactique » (coach_style/<slug>.html) : style et tactique de coaching,
    classement parmi les coachs, bilan domicile / extérieur, profils proches."""
    cards = []
    if getattr(c, "style", None):
        cards.append(_player_career_card_html("Style de coaching", c.style))
    if getattr(c, "tactic", None):
        cards.append(_player_career_card_html("Tactique", c.tactic))
    cards.append(_player_career_card_html("Rôle", _coach_role_label(c)))
    body = '<h2>Style &amp; Tactique</h2><div class="player-stats">' + "".join(cards) + "</div>"
    try:
        body += _tactic_block_html(c)
    except Exception:   # v11.5.0 : tactique indisponible (base non migrée...) : on n'empêche pas la page
        pass
    body += (_coach_rank_html(c) + _coach_terrain_html(_coach_matches(c, contexts, context))
             + _coach_similar_html(c))
    return _coach_shell_html(c, season_label, back_href, "coach_style",
                             f"Style &amp; Tactique — Saison {season_label}", body,
                             f"{c.name} — Style & Tactique — Saison {season_label}", past_player)


_COACH_EXTRA_PAGES["coach_style"] = _coach_style_page_html


# v11.6.0 : ---------------------------------------------------------------
# Fiche COMPÉTITION : une fiche pour chaque coupe d'Europe (Ligue des Champions, Ligue Europa, Ligue Europa Conférence,
# Supercoupe d'Europe) et chaque compétition de sélections (Coupe du Monde, Euro, Copa América, CAN, Coupe d'Asie,
# Coupe d'Océanie, Ligue des Nations), avec un système d'onglets comme les fiches Club / Nation / Joueur / Entraîneur :
#   0. (v11.9.0) Dernière saison (comp_derniere/<clé>.html) : résumé de la dernière édition en date (vainqueur, finaliste,
#                                                meilleur buteur + même détail que la page de la saison)
#   1. Aperçu (comp_apercu/<clé>.html)         : synthèse + historique des vainqueurs (finale, demi-finalistes,
#                                                meilleur buteur de chaque édition) ;
#   2. Records joueurs (comp_joueurs/<clé>)    : meilleurs buteurs / passeurs, recordmen de matchs, plus jeune et plus
#                                                vieux buteur ;
#   3. Records équipes (comp_equipes/<clé>)    : record de points sur la phase de ligue / de groupes, plus faible total de
#                                                points, buts marqués / encaissés (plus et moins), plus large victoire ;
#   4. Titres (comp_titres/<clé>)              : équipes, joueurs et entraîneurs les plus titrés, plus de titres de
#                                                champion d'affilée.
# Tout est calculé par competition_history.py à partir des contextes de saison (aucune donnée à stocker). Les records
# sont aussi affichés sur l'onglet Palmarès des fiches Joueur (cf. _player_competition_records_html), au même titre que
# ceux obtenus en club ou en sélection.
# ---------------------------------------------------------------------------
_COMP_TABS = [
    ("comp_apercu", "Aperçu"),
    ("comp_derniere", "Dernière saison"),   # v11.9.0 : résumé de la dernière édition en date
    ("comp_divisions", "Divisions"),   # v11.9.0 : championnats seulement : les divisions du pays (cf. _comp_tab_bar_html)
    ("comp_evolution", "Évolution"),   # v13.0.1 : championnats seulement : évolution du coefficient UEFA du championnat
    ("comp_rivalite", "Rivalité"),   # v13.2.1 : championnats seulement : matchs de la saison entre rivaux
    ("comp_joueurs", "Records joueurs"),
    ("comp_equipes", "Records équipes"),
    ("comp_titres", "Titres"),
]
_COMP_FOLDERS = tuple(folder for folder, _label in _COMP_TABS)

# v11.6.0 : sources du calcul (renseignées par generate_report, cf. _set_comp_source) et cache des statistiques
_COMP_SOURCE = {"contexts": [], "players": [], "coaches": []}
_COMP_CACHE = {"key": None, "stats": None, "pool": {}}


def _set_comp_source(contexts, players, coaches):
    """v11.6.0 : définit les contextes de saison (du plus ancien au plus récent, sans doublon), les joueurs (actifs +
    retraités) et les entraîneurs sur lesquels sont calculés les records des compétitions."""
    _COMP_SOURCE["contexts"] = list(contexts or [])
    _COMP_SOURCE["players"] = list(players or [])
    _COMP_SOURCE["coaches"] = list(coaches or [])


def _comp_stats():
    """v11.6.0 : statistiques de toutes les compétitions ({clé: stats}, cf. competition_history.build_stats),
    calculées UNE fois par jeu de sources (cache), ou None si aucune source n'est définie."""
    src = _COMP_SOURCE
    if not src["contexts"]:
        return None
    key = (tuple(ctx.get("season_label") for ctx in src["contexts"]), len(src["players"]), len(src["coaches"]))
    if _COMP_CACHE["key"] != key:
        _COMP_CACHE["stats"] = competition_history.build_stats(src["contexts"], src["players"], src["coaches"])
        pool = {}
        for p in src["players"]:
            pool.setdefault(p.name, p)
        _COMP_CACHE["pool"] = pool
        _COMP_CACHE["key"] = key
    return _COMP_CACHE["stats"]


def _comp_link(key, depth=0, tab="comp_apercu", label=None):
    """v11.6.0 : lien vers un onglet de la fiche d'une compétition (relatif à la profondeur de la page courante)."""
    comp = competition_history.COMP_BY_KEY[key]
    return f'<a href="{"../" * depth}{tab}/{key}.html">{label or comp["title"]}</a>'


def _comp_tab_bar_html(key, active):
    """v11.6.0 : barre d'onglets de la fiche compétition, puis une ligne pour passer à une autre compétition
    en restant sur le même onglet."""
    _comp = competition_history.COMP_BY_KEY.get(key)   # v11.9.0
    _is_lg = bool(_comp) and competition_history.is_league(_comp)   # v11.9.0 : l'onglet « Divisions » n'existe que pour les championnats
    tabs = "".join(
        f'<a class="club-tab{" active" if folder == active else ""}" href="../{folder}/{key}.html">{label}</a>'
        for folder, label in _COMP_TABS
        if (folder not in ("comp_divisions", "comp_evolution", "comp_rivalite") or _is_lg))   # v11.9.0 ; v13.0.1 : + comp_evolution ; v13.2.1 : + comp_rivalite
    # v11.6.2 : bloc « Autres compétitions » retiré
    return f'<div class="club-tabs">{tabs}</div>'


def _comp_shell_html(comp, season_label, back_href, tab, subtitle, body, page_title):
    """v11.6.0 : squelette commun aux pages de la fiche compétition (lien retour, titre, sous-titre, onglets, contenu)."""
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{page_title}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{comp["title"]}</h1>
  <div class="subtitle">{subtitle}</div>
  {_comp_tab_bar_html(comp["key"], tab)}
  {body}
  <footer>ProFootball2026 — fiche compétition</footer>
</div>
</body>
</html>
"""


def _comp_family_label(comp):
    """v11.6.0 : « Coupe d'Europe » ou « Compétition de sélections »."""
    if competition_history.is_league(comp):   # v11.8.0
        return f'Championnat national ({comp["country"]})'
    return "Coupe d'Europe" if comp.get("scope") == "club" else "Compétition de sélections"


def _comp_subtitle(comp, season_label, what):
    return f"{_comp_family_label(comp)} — {what} (jusqu'à la saison {season_label})"


def _comp_unavailable_html(comp):
    return (f'<div class="card">Historique indisponible pour cette page : aucun contexte de saison n\'est conservé '
            f'pour la {comp["title"]}.</div>')


def _comp_player_cell(name):
    """v11.6.0 : cellule joueur (lien, mention « retraité », poste et nationalité)."""
    p = _COMP_CACHE["pool"].get(name)
    tag = ' <span class="muted">(retraité)</span>' if p is not None and _is_retired(p) else ""
    meta = (f'<div class="award-meta">{p.post.abrv} &middot; {p.nat.gent}</div>' if p is not None else "")
    return f'{_player_link(name, depth=1)}{tag}{meta}'


def _comp_teams_cell(teams, limit=3):
    """v11.6.0 : équipes (clubs ou sélections) liées, les plus représentatives d'abord."""
    shown = ", ".join(_team_link(t, depth=1) for t in (teams or [])[:limit])
    more = f' <span class="muted">+{len(teams) - limit}</span>' if teams and len(teams) > limit else ""
    return (shown + more) or "—"


def _comp_plural(n, one, many=None):
    return one if n <= 1 else (many or one + "s")


# v11.6.0 : ---- onglet 1 : Aperçu ----
def _comp_final_cell(ed):
    """v11.6.0 : score de la finale (tirs au but compris) d'une édition, « — » si inconnu."""
    if not ed.get("score"):
        return "—"
    pens = f' <span class="muted">({ed["penalty_score"]} t.a.b.)</span>' if ed.get("penalties") and ed.get("penalty_score") else ""
    # v13.5.0 : score de la finale cliquable (fiche du match, saison de l'édition)
    return f'{_match_link((ed.get("match_ids") or [None])[0], str(ed["score"]), 1, ed.get("saison"))}{pens}'


def _comp_history_table_html(comp, s):
    """v11.6.0 : historique des vainqueurs (édition la plus récente en premier)."""
    eds = s["editions"]
    rows = ""
    if competition_history.is_league(comp):   # v11.8.0 : championnat -> champion / vice-champion / points / 3e place
        for ed in reversed(eds):
            top = competition_history.edition_top_scorer(s, ed["saison"])
            scorer = (f'{_player_link(top[0], depth=1)} <span class="muted">({top[1]} but{"s" if top[1] > 1 else ""}'
                      f'{", ex æquo" if top[2] else ""})</span>') if top else "—"
            runner = _team_link(ed["finaliste"], depth=1) if ed.get("finaliste") else "—"
            rpts = f' <span class="muted">({ed["runner_points"]} pts)</span>' if ed.get("runner_points") is not None and ed.get("finaliste") else ""
            third = ", ".join(_team_link(d, depth=1) for d in ed.get("demis") or []) or "—"
            rows += (f'<tr><td>{ed["saison"]}</td>'
                     f'<td><span class="badge badge-champion">{_team_link(ed["champion"], depth=1)}</span></td>'
                     f'<td class="num">{ed["points"]}</td><td>{runner}{rpts}</td><td>{third}</td><td>{scorer}</td></tr>')
        return ('<h2>Historique des champions</h2><div class="card" style="overflow-x:auto"><table><tr><th>Édition</th>'
                '<th>Champion</th><th class="num">Points</th><th>Vice-champion</th><th>3e place</th>'
                f'<th>Meilleur buteur de l\'édition</th></tr>{rows}</table></div>')
    for ed in reversed(eds):
        top = competition_history.edition_top_scorer(s, ed["saison"])
        if top:
            scorer = (f'{_player_link(top[0], depth=1)} <span class="muted">({top[1]} but{"s" if top[1] > 1 else ""}'
                      f'{", ex æquo" if top[2] else ""})</span>')
        else:
            scorer = "—"
        year = f' <span class="muted">({ed["annee"]})</span>' if ed.get("annee") else ""
        demis = ", ".join(_team_link(d, depth=1) for d in ed.get("demis") or []) or "—"
        rows += (f'<tr><td>{ed["saison"]}{year}</td>'
                 f'<td><span class="badge badge-champion">{_team_link(ed["champion"], depth=1)}</span></td>'
                 f'<td>{_team_link(ed["finaliste"], depth=1) if ed.get("finaliste") else "—"}</td>'
                 f'<td>{_comp_final_cell(ed)}</td><td>{demis}</td><td>{scorer}</td></tr>')
    return ('<h2>Historique des vainqueurs</h2><div class="card" style="overflow-x:auto"><table><tr><th>Édition</th>'
            '<th>Vainqueur</th><th>Finaliste</th><th>Finale</th><th>Demi-finalistes</th>'
            f'<th>Meilleur buteur de l\'édition</th></tr>{rows}</table></div>')


def _comp_apercu_page_html(comp, season_label, back_href):
    """v11.6.0 : page « Aperçu » (comp_apercu/<clé>.html) : synthèse et historique des vainqueurs."""
    st = _comp_stats()
    subtitle = _comp_subtitle(comp, season_label, "Aperçu")
    title = f'{comp["title"]} — Aperçu — Saison {season_label}'
    if st is None:
        return _comp_shell_html(comp, season_label, back_href, "comp_apercu", subtitle, _comp_unavailable_html(comp), title)
    s = st[comp["key"]]
    eds = s["editions"]
    if not eds:
        body = (f'<h2>Historique des vainqueurs</h2><div class="card">Aucune édition de la {comp["title"]} dans '
                f'l\'historique conservé (la compétition n\'a pas encore été disputée, ou ses saisons ne sont plus '
                f'conservées).</div>')
        return _comp_shell_html(comp, season_label, back_href, "comp_apercu", subtitle, body, title)
    counts = competition_history.title_counts(eds)
    top_team, top_c = sorted(counts.items(), key=lambda kv: (-kv[1]["titres"], -kv[1]["finales"], -kv[1]["demis"], kv[0]))[0]
    streak = competition_history.title_streaks(eds, comp["cadence"])[0]
    last = eds[-1]
    cards = [
        _player_career_card_html("Éditions", len(eds), f'de {eds[0]["saison"]} à {last["saison"]}'),
        _player_career_card_html("Tenant du titre", _team_link(last["champion"], depth=1), last["saison"]),
        _player_career_card_html("Équipe la plus titrée", _team_link(top_team, depth=1),
                                 f'{top_c["titres"]} titre{"s" if top_c["titres"] > 1 else ""}'),
        _player_career_card_html("Titres d'affilée (record)", streak["length"],
                                 f'{_team_link(streak["team"], depth=1)} ({streak["first"]}'
                                 f'{"" if streak["first"] == streak["last"] else " &rarr; " + streak["last"]})'),
    ]
    scorers = competition_history.ranking(s, "goals", 1)
    if scorers:
        cards.append(_player_career_card_html("Meilleur buteur de l'histoire", _player_link(scorers[0]["name"], depth=1),
                                              f'{scorers[0]["value"]} but{"s" if scorers[0]["value"] > 1 else ""}'))
    passers = competition_history.ranking(s, "assists", 1)
    if passers:
        cards.append(_player_career_card_html("Meilleur passeur de l'histoire", _player_link(passers[0]["name"], depth=1),
                                              f'{passers[0]["value"]} passe{"s" if passers[0]["value"] > 1 else ""} D.'))
    # v11.6.2 : synthèse sur 2 lignes de 3 cartes (au lieu d'une ligne de 6)
    body = ('<h2>Synthèse</h2><div class="player-stats" style="grid-template-columns:repeat(3,minmax(0,1fr))">' + "".join(cards) + "</div>"
            + _comp_history_table_html(comp, s)
            + _league_rivalries_html(_LEAGUE_CLUBS.get(comp["key"]), depth=1)   # v13.2.0 : rivalités du championnat
            + '<div class="career-note">Historique relu dans les contextes de saison conservés : les éditions plus '
              'anciennes que le suivi détaillé n\'apparaissent pas. Les records détaillés sont dans les onglets '
              'Records joueurs, Records équipes et Titres.</div>')
    return _comp_shell_html(comp, season_label, back_href, "comp_apercu", subtitle, body, title)


# v11.9.0 : ---- onglet « Dernière saison » ----
def _comp_extract_body(page_html):
    """v11.9.0 : contenu d'une page de détail (entre le sous-titre et le pied de page), sans son squelette HTML,
    pour le réutiliser dans la fiche compétition."""
    m = re.search(r'<div class="subtitle">.*?</div>(.*?)<footer>', page_html, re.S)
    return m.group(1) if m else ""


def _comp_last_edition_body(comp, last, ctx, back_href):
    """v11.9.0 : détail de la dernière édition = la MÊME page de détail que celle du rapport de cette saison
    (classement, tableau final, équipe / joueur de la compétition, buteurs...), construite à partir du contexte de
    la saison de l'édition. Chaîne vide si ce détail n'est pas conservé."""
    if ctx is None:
        return ""
    cme = ctx.get("club_match_events")
    try:
        if competition_history.is_league(comp):
            detail = (ctx.get("domestic_leagues") or {}).get(comp["league_key"])
            if not detail:
                return ""
            page = _league_detail_html(detail.get("label") or comp["title"], last["saison"], detail, back_href, None,
                                       depth=1, club_match_events=cme, comp_key=None)
        elif comp.get("scope") == "club":
            detail = ctx.get(comp["detail_key"]) if comp.get("detail_key") else None
            if not detail:
                return ""
            page = _competition_detail_html(comp["title"], last["saison"], detail, back_href, depth=1, club_match_events=cme,
                                            scorers_source=cme, competition_prefixes=[comp["event"]], team_label="Club", comp_key=None)
        else:
            detail = next((c for c in (ctx.get("national_competitions") or [])
                           if c.get("label") == comp["nat_label"]
                           and (last.get("annee") is None or c.get("annee") == last["annee"])), None)
            if not detail:
                return ""
            nme = ctx.get("nation_match_events")
            page = _competition_detail_html(f"{comp['title']} {detail.get('annee', '')}".strip(), last["saison"], detail, back_href,
                                            depth=1, club_match_events=nme, scorers_source=nme,
                                            competition_prefixes=[comp["event"]], team_label="Sélection", comp_key=None)
    except Exception:   # noqa: BLE001 - un détail illisible ne doit pas casser la fiche : on garde la synthèse
        return ""
    return _comp_extract_body(page)


# v12.13.0 : phase de ligue COMPLÈTE de la Ligue des Nations (Ligues A à D, tous les groupes) dans l'onglet « Dernière saison »
# de la fiche de la compétition (remplace l'ancien onglet « Sélections » du résumé de saison, retiré en v12.13.0).
# Source : context["national_stages"] de la saison de la dernière édition (classements + tous les matchs de chaque groupe).
def _comp_nl_league_phase_html(ctx):
    """v12.13.0 : bloc « phase de ligue » de la Ligue des Nations (un classement + les matchs par groupe, Ligues A à D) ;
    chaîne vide si les étapes de cette saison ne sont pas conservées."""
    if not ctx:
        return ""
    stages = [st for st in (ctx.get("national_stages") or [])
              if (st.get("label") or "").startswith("UEFA Nations League - Phase")]
    if not stages:
        return ""
    parts = []
    for i, st in enumerate(stages, 1):
        parts.append(_ns_stage_html(st, _ns_stage_title(st, i, ""), ctx, depth=1))
    n_matches = sum(len(st.get("matches") or []) for st in stages)
    return (f'<h2>Phase de ligue — Ligues A à D</h2>'
            f'<div class="award-meta">{len(stages)} groupes &middot; {n_matches} matchs</div>' + "".join(parts))


def _comp_derniere_page_html(comp, season_label, back_href):
    """v11.9.0 : page « Dernière saison » (comp_derniere/<clé>.html) : résumé de la dernière édition de la compétition
    jusqu'à la saison affichée (pour la Coupe du Monde, par exemple, la dernière édition disputée, même s'il y a plusieurs saisons)."""
    st = _comp_stats()
    subtitle = _comp_subtitle(comp, season_label, "Dernière saison")
    title = f'{comp["title"]} — Dernière saison — Saison {season_label}'
    if st is None:
        return _comp_shell_html(comp, season_label, back_href, "comp_derniere", subtitle, _comp_unavailable_html(comp), title)
    eds = st[comp["key"]]["editions"]
    if not eds:
        body = (f'<h2>Dernière saison</h2><div class="card">Aucune édition de la {comp["title"]} dans l\'historique '
                f'conservé (la compétition n\'a pas encore été disputée, ou ses saisons ne sont plus conservées).</div>')
        return _comp_shell_html(comp, season_label, back_href, "comp_derniere", subtitle, body, title)
    last = eds[-1]
    is_league = competition_history.is_league(comp)
    year = f' ({last["annee"]})' if last.get("annee") else ""
    where = "saison affichée" if last["saison"] == season_label else "dernière édition disputée"
    runner_label = "Vice-champion" if is_league else "Finaliste"
    runner = _team_link(last["finaliste"], depth=1) if last.get("finaliste") else "—"
    if is_league:
        runner_sub = f'{last["runner_points"]} pts' if last.get("runner_points") is not None and last.get("finaliste") else ""
        winner_sub = f'{last["points"]} pts'
    else:
        runner_sub = ""
        winner_sub = f'Finale : {_comp_final_cell(last)}' if last.get("score") else ""
    cards = [
        _player_career_card_html("Dernière édition", f'{last["saison"]}{year}', where),
        _player_career_card_html("Champion" if is_league else "Vainqueur", _team_link(last["champion"], depth=1), winner_sub),
        _player_career_card_html(runner_label, runner, runner_sub),
    ]
    top = competition_history.edition_top_scorer(st[comp["key"]], last["saison"])
    if top:
        cards.append(_player_career_card_html("Meilleur buteur", _player_link(top[0], depth=1),
                                              f'{top[1]} but{"s" if top[1] > 1 else ""}{", ex æquo" if top[2] else ""}'))
    ctx = next((c for c in reversed(_COMP_SOURCE["contexts"]) if c.get("season_label") == last["saison"]), None)
    detail_html = _comp_last_edition_body(comp, last, ctx, back_href)
    if not detail_html:
        detail_html = ('<div class="career-note">Le détail complet de cette édition (tableau, compositions, buteurs) n\'est plus '
                       'conservé : seule la synthèse ci-dessus est disponible.</div>')
    # v12.13.0 : Ligue des Nations -> on ajoute tous les groupes de la phase de ligue (Ligues A à D) sous le tournoi final
    if comp.get("key") == "nlr":
        detail_html += _comp_nl_league_phase_html(ctx)
    body = (f'<h2>Synthèse — {last["saison"]}</h2><div class="player-stats" style="grid-template-columns:repeat(2,minmax(0,1fr))">'
            + "".join(cards) + "</div>" + detail_html)
    return _comp_shell_html(comp, season_label, back_href, "comp_derniere", subtitle, body, title)


# v11.9.0 : ---- onglet « Divisions » (championnats) ----
def _comp_names_short(names, limit=6):
    """v11.9.0 : « A, B, C +2 » (noms de clubs en texte simple : la carte entière est un lien)."""
    names = [n for n in (names or []) if n]
    shown = ", ".join(names[:limit])
    return shown + (f' <span class="muted">+{len(names) - limit}</span>' if len(names) > limit else "")


def _comp_divisions_page_html(comp, season_label, back_href):
    """v11.9.0 : page « Divisions » (comp_divisions/<clé>.html) d'un championnat : petit résumé de chaque division du
    pays (jusqu'à 3) pour la saison affichée ; chaque carte mène au résumé de la saison de la division."""
    subtitle = _comp_subtitle(comp, season_label, "Divisions")
    title = f'{comp["title"]} — Divisions — Saison {season_label}'
    ctx = next((c for c in reversed(_COMP_SOURCE["contexts"]) if c.get("season_label") == season_label), None)
    detail = ((ctx or {}).get("domestic_leagues") or {}).get(comp.get("league_key"))
    if not detail:
        body = ('<h2>Divisions</h2><div class="card">Les divisions de ce championnat ne sont pas disponibles pour la saison '
                f'{season_label}.</div>')
        return _comp_shell_html(comp, season_label, back_href, "comp_divisions", subtitle, body, title)
    slug = _slug(season_label)
    cards, level, cur = [], 1, detail
    while cur:
        href = f'../leagues/{comp["league_key"]}_d{level}_{slug}.html'
        top_label = detail.get("label") or comp["title"]
        label = cur.get("label") or top_label
        # nom propre de la division s'il existe (« Championship »), sinon « <championnat> — Division N » (comme la page de la division)
        name = f"Division {level} — {label}" if (level == 1 or label != top_label) else f"{top_label} — Division {level}"
        table = cur.get("table") or []
        lines = [f'<div class="award-meta">{len(table)} club{"s" if len(table) > 1 else ""}</div>']
        groups = cur.get("groups")
        if groups:   # division jouée en plusieurs poules : un leader par poule
            for g in groups:
                if g.get("table"):
                    top = g["table"][0]
                    lines.append(f'<div>{g.get("name", "Groupe")} : <b>{top["name"]}</b> <span class="muted">({top["points"]} pts)</span></div>')
        elif table:
            lines.append(f'<div><span class="badge badge-champion">Champion : {table[0]["name"]}</span> '
                         f'<span class="muted">({table[0]["points"]} pts)</span></div>')
            if len(table) > 1:
                lines.append(f'<div class="award-meta">Vice-champion : {table[1]["name"]} ({table[1]["points"]} pts)</div>')
        if cur.get("promoted"):
            lines.append(f'<div class="award-meta">Promus : {_comp_names_short(cur["promoted"])}</div>')
        if cur.get("relegated"):
            lines.append(f'<div class="award-meta">Relégués : {_comp_names_short(cur["relegated"])}</div>')
        cards.append(f'<a class="card card-link" href="{href}"><span class="click-hint">Résumé de la saison &rarr;</span>'
                     f'<b>{name}</b>{"".join(lines)}</a>')
        cur = cur.get("lower_division")
        level += 1
    # v13.0.11 : phrase explicative supprimée sous la liste des divisions
    body = f'<h2>Divisions — saison {season_label}</h2><div class="grid-2">{"".join(cards)}</div>'
    return _comp_shell_html(comp, season_label, back_href, "comp_divisions", subtitle, body, title)


# v11.6.0 : ---- onglet 2 : Records joueurs ----
def _comp_ranking_table_html(title, rows, unit_label, empty_text):
    """v11.6.0 : classement de joueurs (#, joueur, équipes, valeur, saisons)."""
    if not rows:
        return f'<h2>{title}</h2><div class="card career-empty">{empty_text}</div>'
    body = "".join(
        f'<tr><td class="num">{i}</td><td>{_comp_player_cell(r["name"])}</td><td>{_comp_teams_cell(r["teams"])}</td>'
        f'<td class="num"><strong>{r["value"]}</strong></td><td class="num">{r["seasons"]}</td></tr>'
        for i, r in enumerate(rows, 1))
    return (f'<h2>{title}</h2><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th><th>Joueur</th>'
            f'<th>Équipes</th><th class="num">{unit_label}</th><th class="num">Saisons</th></tr>{body}</table></div>')


def _comp_age_table_html(title, rows, empty_text):
    """v11.6.0 : plus jeune / plus vieux buteur (un joueur n'apparaît qu'une fois : sa meilleure saison pour ce record)."""
    if not rows:
        return f'<h2>{title}</h2><div class="card career-empty">{empty_text}</div>'
    body = "".join(
        f'<tr><td class="num">{i}</td><td>{_comp_player_cell(r["name"])}</td><td class="num"><strong>{r["age"]}</strong>&nbsp;ans</td>'
        f'<td>{r["saison"]}</td><td>{_team_link(r["team"], depth=1)}</td>'
        f'<td class="num">{r["goals"]}</td></tr>' for i, r in enumerate(rows, 1))
    return (f'<h2>{title}</h2><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th><th>Joueur</th>'
            f'<th class="num">Âge</th><th>Saison</th><th>Équipe</th><th class="num">Buts cette édition</th></tr>{body}</table></div>')


# v13.5.11 : registre de buts (fast_goals / far_goals) d'une compétition ou d'un championnat : le contexte de saison le plus récent qui le porte
#            (les registres sont les mêmes listes globales d'un contexte à l'autre ; une ancienne sauvegarde n'en a pas -> None)
def _comp_goal_registre(key):
    for ctx in reversed(_COMP_SOURCE.get("contexts") or []):
        reg = ctx.get(key)
        if reg:
            return reg
    return None


# v13.5.11 : blocs « Buts les plus rapides » et « Buts les plus lointains » (Top 5 de la compétition / du championnat, toutes équipes confondues)
def _comp_goal_records_html(comp):
    link = _nation_link if comp.get("scope") == "nation" else _club_link
    fast_e = far_goals.find_competition_entry(_comp_goal_registre("competition_fast_goals"), comp)
    far_e = far_goals.find_competition_entry(_comp_goal_registre("competition_far_goals"), comp)
    return (_top_5_fast_goals_html(fast_e, entity_label="de la compétition", team_link_fn=link, show_team=True)
            + _top_5_far_goals_html(far_e, entity_label="de la compétition", team_link_fn=link, show_team=True))


def _comp_joueurs_page_html(comp, season_label, back_href):
    """v11.6.0 : page « Records joueurs » (comp_joueurs/<clé>.html)."""
    st = _comp_stats()
    subtitle = _comp_subtitle(comp, season_label, "Records joueurs")
    title = f'{comp["title"]} — Records joueurs — Saison {season_label}'
    if st is None:
        return _comp_shell_html(comp, season_label, back_href, "comp_joueurs", subtitle, _comp_unavailable_html(comp), title)
    s = st[comp["key"]]
    if not s["editions"] and not s["players"]:
        body = '<div class="card">Aucune donnée : la compétition n\'a pas encore été disputée dans l\'historique conservé.</div>'
        return _comp_shell_html(comp, season_label, back_href, "comp_joueurs", subtitle, body, title)
    top = competition_history.TOP_N
    age_n = competition_history.TOP_AGE
    body = (
        _comp_ranking_table_html("Meilleurs buteurs", competition_history.ranking(s, "goals", top), "Buts",
                                 "Aucun but enregistré dans cette compétition.")
        + _comp_ranking_table_html("Meilleurs passeurs", competition_history.ranking(s, "assists", top), "Passes D.",
                                   "Aucune passe décisive enregistrée dans cette compétition.")
        + _comp_ranking_table_html("Recordmen de matchs", competition_history.ranking(s, "matches", top), "Matchs",
                                   "Aucun match enregistré (les compositions ne sont suivies que depuis la 11.3.3).")
        + _comp_age_table_html("Plus jeunes buteurs", (s.get("age_young") or [])[:age_n],
                               "Aucun buteur dont l'âge est connu.")
        + _comp_age_table_html("Plus vieux buteurs", (s.get("age_old") or [])[:age_n],
                               "Aucun buteur dont l'âge est connu.")
        + _comp_goal_records_html(comp)   # v13.5.11 : Top 5 des buts les plus rapides / les plus lointains de la compétition
        + '<div class="career-note">Buts, passes et matchs sont relus dans le détail des matchs de chaque édition '
          '(tour préliminaire, qualifications et barrages exclus ; pour un championnat : matchs de division 1 uniquement). L\'âge est celui du joueur lors de la saison ; chaque '
          'joueur n\'apparaît qu\'une fois dans les classements d\'âge. Les matchs disputés ne sont connus que depuis le '
          'suivi des compositions (11.3.3).</div>')
    return _comp_shell_html(comp, season_label, back_href, "comp_joueurs", subtitle, body, title)


# v11.6.0 : ---- onglet 3 : Records équipes ----
def _comp_team_rows_html(title, rows, value_label, value_key, note="", extra=None):
    """v11.6.0 : tableau de records d'équipes (#, équipe, saison, valeur, matchs / groupe)."""
    if not rows:
        return ""
    body = ""
    for i, r in enumerate(rows, 1):
        detail = ""
        if extra == "played":
            detail = f'{r["played"]} match{"s" if r["played"] > 1 else ""}'
        elif extra == "group":
            detail = r.get("group") or "—"
        body += (f'<tr><td class="num">{i}</td><td>{_team_link(r["team"], depth=1)}</td><td>{r["saison"]}</td>'
                 f'<td class="num"><strong>{r[value_key]}</strong></td><td>{detail}</td></tr>')
    th_extra = {"played": "Matchs disputés", "group": "Groupe"}.get(extra, "")
    return (f'<h3>{title}</h3><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th><th>Équipe</th>'
            f'<th>Saison</th><th class="num">{value_label}</th><th>{th_extra}</th></tr>{body}</table></div>{note}')


def _comp_match_record_card(title, r):
    """v11.6.0 : carte d'un record sur un seul match (le plus de buts / la plus large victoire)."""
    if not r:
        return _player_career_card_html(title, "—", "Aucun match enregistré")
    sub = (f'{r["saison"]} &middot; {r.get("tour") or r.get("competition") or "—"}<br/>'
           f'{_team_link(r["team"], depth=1)} {r["pour"]}&ndash;{r["contre"]} {_team_link(r["adv"], depth=1)}')
    return _player_career_card_html(title, f'{r["pour"]}&ndash;{r["contre"]}', sub)


def _comp_equipes_page_html(comp, season_label, back_href):
    """v11.6.0 : page « Records équipes » (comp_equipes/<clé>.html)."""
    st = _comp_stats()
    subtitle = _comp_subtitle(comp, season_label, "Records équipes")
    title = f'{comp["title"]} — Records équipes — Saison {season_label}'
    if st is None:
        return _comp_shell_html(comp, season_label, back_href, "comp_equipes", subtitle, _comp_unavailable_html(comp), title)
    s = st[comp["key"]]
    if not s["editions"] and not s["team_editions"]:
        body = '<div class="card">Aucune donnée : la compétition n\'a pas encore été disputée dans l\'historique conservé.</div>'
        return _comp_shell_html(comp, season_label, back_href, "comp_equipes", subtitle, body, title)
    rec = competition_history.team_records(s)
    phase = comp.get("phase")
    parts = []
    if phase:
        parts.append(f'<h2>Points en {phase}</h2>')
        parts.append(_comp_team_rows_html(f'Record de points en {phase}', rec["points_max"], "Points", "points", extra="group")
                     or '<div class="card career-empty">Aucun classement de phase enregistré.</div>')
        low = rec["points_min"]
        if low:
            ex = "".join(
                f'<tr><td>{_team_link(r["team"], depth=1)}</td><td>{r["saison"]}</td><td>{r.get("group") or "—"}</td></tr>'
                for r in low["examples"])
            more = (f' <span class="muted">(et {low["count"] - len(low["examples"])} autre'
                    f'{"s" if low["count"] - len(low["examples"]) > 1 else ""})</span>' if low["count"] > len(low["examples"]) else "")
            parts.append(
                f'<h3>Plus faible total de points en {phase}</h3><div class="player-stats">'
                + _player_career_card_html("Plus faible total", f'{low["value"]}&nbsp;pt{"s" if low["value"] > 1 else ""}',
                                           f'{low["count"]} équipe{"s" if low["count"] > 1 else ""} concernée{"s" if low["count"] > 1 else ""}')
                + '</div><div class="card" style="overflow-x:auto"><table><tr><th>Équipe</th><th>Saison</th><th>Groupe</th></tr>'
                + ex + f'</table>{more}</div>')
        parts.append(_comp_team_rows_html(f'Champions les moins bien classés en {phase}', rec["champion_points_min"],
                                          "Points", "points", extra="group"))
    if s.get("min_matches"):   # v11.8.0 : min_matches de la stats (calculé pour un championnat, cf. competition_history.build_stats)
        mm = s["min_matches"]
        note = (f'<div class="career-note">Équipes ayant disputé au moins {mm} match{"s" if mm > 1 else ""} sur l\'édition '
                f'(pour comparer des parcours comparables) ; le nombre de matchs disputés est indiqué.</div>')
        parts.append('<h2>Buts</h2>')
        parts.append(_comp_team_rows_html("Plus de buts marqués sur une édition", rec["goals_for_max"], "Buts marqués", "gf",
                                          extra="played"))
        parts.append(_comp_team_rows_html("Plus faible nombre de buts marqués", rec["goals_for_min"], "Buts marqués", "gf",
                                          extra="played"))
        parts.append(_comp_team_rows_html("Plus faible nombre de buts encaissés", rec["goals_against_min"], "Buts encaissés",
                                          "ga", note=note, extra="played"))
    cards = [_comp_match_record_card("Le plus de buts en un match", rec["best_match_goals"]),
             _comp_match_record_card("Plus large victoire", rec["best_margin"])]
    parts.append('<h2>Un seul match</h2><div class="player-stats">' + "".join(cards) + "</div>")
    # v12.6.7 : « Plus de participations » (équipes les plus souvent engagées) pour toutes les compétitions, clubs et sélections
    _pc = competition_history.participation_counts(s["editions"])
    if _pc:
        _tc = competition_history.title_counts(s["editions"])
        _order = sorted(_pc, key=lambda n: (-_pc[n], -_tc.get(n, {}).get("titres", 0), n))[:10]
        _prow = "".join(f'<tr><td class="num">{i}</td><td>{_team_link(n, depth=1)}</td><td class="num"><strong>{_pc[n]}</strong></td>'
                        f'<td class="num">{_tc.get(n, {}).get("titres", 0)}</td><td class="num">{_tc.get(n, {}).get("finales", 0)}</td></tr>'
                        for i, n in enumerate(_order, start=1))
        parts.append('<h2>Plus de participations</h2><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th><th>Équipe</th>'
                     '<th class="num">Participations</th><th class="num">Titres</th><th class="num">Finales perdues</th></tr>'
                     f'{_prow}</table></div><div class="career-note">Nombre d\'éditions conservées dans l\'historique où l\'équipe a été engagée.</div>')
    if comp["key"] == "nlr":
        parts.append('<div class="career-note">Ligue des Nations : les points sont ceux de la phase de groupes de la Ligue A '
                     '(participants au tournoi final) ; les buts et matchs ne comptent que le tournoi final (quarts, demi-finales, '
                     'finale), la phase de ligue A-D étant exclue comme dans la page de détail d\'une saison.</div>')
    elif competition_history.is_league(comp):   # v11.8.0
        parts.append('<div class="career-note">Championnat : classement final de la division 1 (points de la saison entière). Les buts '
                     'et les matchs ne sont connus que pour les clubs dont les matchs sont suivis en détail ; seules les saisons '
                     'conservées dans l\'historique sont prises en compte.</div>')
    elif not phase:
        parts.append('<div class="career-note">Match unique : pas de phase de ligue ni de records par édition.</div>')
    return _comp_shell_html(comp, season_label, back_href, "comp_equipes", subtitle, "".join(parts), title)


# v11.6.0 : ---- onglet 4 : Titres ----
def _comp_titles_table_html(title, rows, link, empty_text, note=""):
    """v11.6.0 : classement des plus titrés (joueurs ou entraîneurs) : #, nom, titres, saisons des titres."""
    if not rows:
        return f'<h2>{title}</h2><div class="card career-empty">{empty_text}</div>'
    body = "".join(
        f'<tr><td class="num">{i}</td><td>{link(r["name"])}</td><td class="num"><strong>{r["value"]}</strong></td>'
        f'<td>{", ".join(str(x or "—") for x in r["saisons"])}</td></tr>' for i, r in enumerate(rows, 1))
    return (f'<h2>{title}</h2><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th><th>Nom</th>'
            f'<th class="num">Titres</th><th>Saisons</th></tr>{body}</table></div>{note}')


def _comp_titres_page_html(comp, season_label, back_href):
    """v11.6.0 : page « Titres » (comp_titres/<clé>.html) : équipes, joueurs et entraîneurs les plus titrés, séries."""
    st = _comp_stats()
    subtitle = _comp_subtitle(comp, season_label, "Titres")
    title = f'{comp["title"]} — Titres — Saison {season_label}'
    if st is None:
        return _comp_shell_html(comp, season_label, back_href, "comp_titres", subtitle, _comp_unavailable_html(comp), title)
    s = st[comp["key"]]
    eds = s["editions"]
    if not eds:
        body = '<div class="card">Aucune édition dans l\'historique conservé : pas encore de palmarès.</div>'
        return _comp_shell_html(comp, season_label, back_href, "comp_titres", subtitle, body, title)
    counts = competition_history.title_counts(eds)
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1]["titres"], -kv[1]["finales"], -kv[1]["demis"], kv[0]))
    team_rows = "".join(
        f'<tr><td class="num">{i}</td><td>{_team_link(team, depth=1)}</td><td class="num"><strong>{c["titres"]}</strong></td>'
        f'<td class="num">{c["finales"]}</td><td class="num">{c["demis"]}</td>'
        f'<td>{", ".join(c["saisons"]) or "—"}</td></tr>'
        for i, (team, c) in enumerate(ranked[:15], 1) if c["titres"] or c["finales"])
    # v11.8.0 : championnat -> « Vice-champion » / « 3e place » à la place de « Finales perdues » / « Demi-finales perdues »
    _lg = competition_history.is_league(comp)
    teams_html = ('<h2>Équipes les plus titrées</h2><div class="card" style="overflow-x:auto"><table><tr><th class="num">#</th>'
                  f'<th>Équipe</th><th class="num">Titres</th><th class="num">{"Places de vice-champion" if _lg else "Finales perdues"}</th>'
                  f'<th class="num">{"Places de 3e" if _lg else "Demi-finales perdues"}</th><th>Saisons des titres</th></tr>{team_rows}</table></div>')
    streaks = [x for x in competition_history.title_streaks(eds, comp["cadence"])][:5]
    best = streaks[0]["length"]
    srows = "".join(
        f'<tr><td class="num">{i}</td><td>{_team_link(x["team"], depth=1)}</td><td class="num"><strong>{x["length"]}</strong></td>'
        f'<td>{x["first"]}{"" if x["first"] == x["last"] else " &rarr; " + x["last"]}</td></tr>'
        for i, x in enumerate(streaks, 1))
    streak_note = ('<div class="career-note">Aucune équipe n\'a encore enchaîné deux titres.</div>' if best < 2 else "")
    streaks_html = ('<h2>Plus de titres de champion d\'affilée</h2><div class="card"><table><tr><th class="num">#</th><th>Équipe</th>'
                    f'<th class="num">Titres d\'affilée</th><th>Période</th></tr>{srows}</table></div>{streak_note}'
                    f'<div class="career-note">Deux titres sont consécutifs s\'ils sont remportés lors d\'éditions successives '
                    f'(une édition tous les {comp["cadence"]} an{"s" if comp["cadence"] > 1 else ""}) ; une édition absente de '
                    f'l\'historique conservé interrompt la série.</div>')
    players_html = _comp_titles_table_html(
        "Joueurs les plus titrés", competition_history.titles_ranking(s["titles_players"]),
        lambda n: _comp_player_cell(n), "Aucun titre de joueur enregistré dans le palmarès détaillé.")
    coaches_html = _comp_titles_table_html(
        "Entraîneurs les plus titrés", competition_history.titles_ranking(s["titles_coaches"]),
        lambda n: _coach_link(n, depth=1), "Aucun titre d'entraîneur enregistré dans le palmarès détaillé.",
        note=('<div class="career-note">Les titres de joueurs et d\'entraîneurs viennent de leur palmarès daté '
              '(trophy_history) : les titres plus anciens que ce suivi ne sont pas comptés.</div>'))
    body = teams_html + streaks_html + players_html + coaches_html
    return _comp_shell_html(comp, season_label, back_href, "comp_titres", subtitle, body, title)


# v13.0.1 : ---- onglet « Évolution » de la fiche championnat : coefficient UEFA du championnat (valeur de l'association, cf. uefa_coef.py) ----
def _comp_evolution_page_html(comp, season_label, back_href):
    """v13.0.1 : page « Évolution » (comp_evolution/<clé>.html) d'un championnat : courbe de la valeur UEFA du championnat, courbe de son
    classement parmi les championnats, puis tableau saison par saison."""
    subtitle = _comp_subtitle(comp, season_label, "Évolution du coefficient UEFA")
    title = f'{comp["title"]} — Évolution — Saison {season_label}'
    ctx = next((c for c in reversed(_COMP_SOURCE["contexts"]) if c.get("season_label") == season_label), None)
    registry = (ctx or {}).get("club_uefa")
    country = comp.get("country")
    if not isinstance(registry, dict) or not uefa_coef.ENABLED:
        body = '<div class="card career-empty">Le coefficient UEFA des championnats n\'est pas disponible pour cette saison.</div>'
        return _comp_shell_html(comp, season_label, back_href, "comp_evolution", subtitle, body, title)
    uefa_coef.set_context(registry, season_label)
    data = uefa_coef.assoc_history(country)
    hist = [h for h in data["hist"] if str(h["season"]) <= str(season_label)]
    if not hist or data["orig"] is None:
        body = ('<div class="card career-empty">Pas encore de données : la courbe du championnat apparaîtra après la première saison '
                'simulée (le coefficient d\'un championnat est la moyenne des points de ses clubs engagés en Europe).</div>')
        return _comp_shell_html(comp, season_label, back_href, "comp_evolution", subtitle, body, title)
    ranks, start_ranks = uefa_coef.assoc_rank_history()
    orig = data["orig"]
    s_rank = start_ranks.get(country)
    labels = ["Départ"] + [h["season"] for h in hist]
    values = [orig] + [h["value"] for h in hist]
    rk = [(l, v) for l, v in zip(labels, [s_rank] + [ranks.get(h["season"], {}).get(country) for h in hist]) if v is not None]
    fmt0 = lambda v: f"{v:.0f}"
    pk = max(range(len(values)), key=lambda i: (values[i], i)) if len(values) > 1 else None
    rk_best = min(range(len(rk)), key=lambda i: (rk[i][1], -i)) if len(rk) > 1 else None
    n_leagues = len(ranks.get(hist[-1]["season"], {})) or None
    last = hist[-1]
    last_rank = ranks.get(last["season"], {}).get(country)
    charts = (
        '<div class="evo-grid">'
        f'<div class="card evo-card"><div class="evo-title">Coefficient UEFA du championnat (valeur)</div>{_svg_line_chart(labels, values, "#4da3ff", pk, fmt0)}</div>'
        f'<div class="card evo-card"><div class="evo-title">Classement du championnat (rang UEFA ; 1er en haut)</div>'
        f'{_svg_line_chart([p[0] for p in rk], [p[1] for p in rk], "#c78bff", rk_best, fmt0, invert=True) if rk else ""}</div></div>')
    summary = (f'<div class="card"><b>Coefficient actuel : {last["value"]:.0f}</b>'
               f'{f" &middot; {last_rank}e championnat" + (f" sur {n_leagues}" if n_leagues else "") if last_rank else ""}'
               f' &middot; valeur de départ {orig:.0f}{f" ({s_rank}e)" if s_rank else ""}'
               '<div class="career-note" style="margin:8px 0 0">Le coefficient d\'un championnat suit le même principe que celui d\'un club : '
               'part restante de sa valeur de départ (moyenne des 10 meilleurs clubs, 1/5 en moins par saison) + points des 5 dernières saisons '
               '(moyenne des points des clubs engagés en Europe). Il fixe le plancher UEFA (20&nbsp;%) de ses clubs et, depuis la 13.0.5, les PLACES EN EUROPE : les places de la saison suivante (Ligue des Champions, Ligue Europa, Conférence) sont celles du rang qu\'occupe le championnat à ce classement ; la toute première saison garde la répartition d\'origine.</div></div>')
    alloc = data.get("alloc", {})   # v13.0.5 : rang utilisé pour répartir les places européennes de la saison
    places = {s: p for s, p in data.get("places", {}).items() if str(s) <= str(season_label)}   # v13.0.6 : {saison: [ldc, le, conf]}
    rows = [f'<tr><td>Départ</td><td>—</td><td><b>{orig:.0f}</b></td><td>{s_rank or "—"}</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>']
    # v13.0.8 : relevé des clubs envoyés en Europe : détail des places par voie d'accès, puis liste des clubs de chaque saison
    sent = {s: r for s, r in data.get("sent", {}).items() if str(s) <= str(season_label)}
    _ROUTE_LABEL = {"direct": "directes", "barrage": "barrage", "coupe": "coupe nationale", "coupe_ligue": "coupe de la Ligue",
                    "tenant": "tenant du titre", "remplaçant": "remplaçant (banque d\'équipes)"}
    _ROUTE_TAG = {"barrage": "Barrage", "coupe": "Vainqueur de coupe nationale", "coupe_ligue": "Vainqueur de coupe de la Ligue",
                  "tenant": "Tenant du titre", "remplaçant": "Remplaçant (banque d\'équipes)"}

    def _places_cell(season, ci, total):
        """v13.0.8 : « 5 : 4 directes · 1 barrage » (détail par voie d'accès si le relevé de la saison existe)."""
        if total is None:
            return "—"
        parts = {}
        for r in sent.get(season, []):
            if r[0] == ci and r[2] in _ROUTE_LABEL:
                parts[r[2]] = parts.get(r[2], 0) + 1
        ceded = sum(1 for r in sent.get(season, []) if r[0] == ci and r[2] == "cédée")
        detail = " · ".join(f"{n} {_ROUTE_LABEL[k]}" for k, n in parts.items())
        if ceded:
            detail += (" · " if detail else "") + f"{ceded} cédée{'s' if ceded > 1 else ''}"
        return f"<b>{total}</b>" + (f"<br><small>{detail}</small>" if detail else "")

    for h in hist:
        _p = places.get(h["season"])   # v13.0.6
        rows.append(f'<tr><td>{h["season"]}</td><td>{h["pts"]:g}</td><td><b>{h["value"]:.0f}</b></td>'
                    f'<td>{ranks.get(h["season"], {}).get(country, "—")}</td>'
                    f'<td>{(str(alloc[h["season"]]) + "e") if h["season"] in alloc else "—"}</td>'
                    + "".join(f'<td>{_places_cell(h["season"], _ci, _p[_ci] if _p else None)}</td>' for _ci in range(3)) + '</tr>')
    # v13.0.6 : évolution du nombre de places européennes (total, puis Ligue des Champions)
    _ps = sorted(places)
    if _ps:
        charts += (
            '<h2>Évolution du nombre de places en Europe</h2><div class="evo-grid">'
            f'<div class="card evo-card"><div class="evo-title">Places européennes au total</div>'
            f'{_svg_line_chart(_ps, [sum(places[s]) for s in _ps], "#f5a742", None, fmt0)}</div>'
            f'<div class="card evo-card"><div class="evo-title">Places en Ligue des Champions</div>'
            f'{_svg_line_chart(_ps, [places[s][0] for s in _ps], "#4da3ff", None, fmt0)}</div></div>'
            '<div class="career-note">Places RÉELLES de la saison : nombre de clubs du championnat qui ont joué chaque coupe (entrées directes, barrages, '
            'vainqueur de coupe nationale, tenant du titre, places reversées quand un club en a deux et remplaçants de la banque d\'équipes compris). '
            'Un club n\'est compté que dans la première coupe où il entre (un perdant de barrage qui retombe en Ligue Europa ne compte pas deux fois).</div>')
    table = ('<h2>Détail saison par saison</h2><div class="card" style="overflow-x:auto"><table class="table-compact"><thead><tr>'
             '<th>Saison terminée</th><th>Points de la saison (moyenne par club engagé)</th><th>Coefficient du championnat</th>'
             '<th>Classement</th><th>Rang d\'attribution des places en Europe (cette saison)</th>'
             '<th>Places Ligue des Champions</th><th>Places Ligue Europa</th><th>Places Conférence</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')
    # v13.0.8 : liste des clubs envoyés en Europe, saison par saison (la plus récente dépliée)
    sent_html = ""
    if sent:
        _comp_names = uefa_coef.COMPETITIONS
        blocks = []
        # v13.0.11 : résultat européen et points rapportés de chaque club (registre UEFA : parcours + coefficient de la saison)
        _club_hist = {}

        def _club_season(club, season):
            if club not in _club_hist:
                _club_hist[club] = {x["season"]: x for x in uefa_coef.history(club)}
            return _club_hist[club].get(season)

        for _i, _s in enumerate(sorted(sent, reverse=True)):
            lines = []
            _tot_pts, _tot_n = 0.0, 0   # v13.0.11 : total des points rapportés par les clubs de la saison
            for _ci, _cn in enumerate(_comp_names):
                rs = [r for r in sent[_s] if r[0] == _ci]
                if not rs:
                    continue
                order = {"direct": 0, "tenant": 1, "coupe": 2, "coupe_ligue": 3, "barrage": 4, "remplaçant": 5, "cédée": 6}
                rs.sort(key=lambda r: (order.get(r[2], 9), r[3] or 99, r[1]))
                items = []
                for r in rs:
                    if r[2] == "direct":
                        tag = f"{r[3]}e du championnat" if r[3] else "Qualification directe"
                    elif r[2] == "cédée":
                        tag = f"place de coupe cédée (déjà qualifié) &rarr; {_esc(r[4] or 'remplaçant')}"
                    elif r[2] == "remplaçant":
                        tag = _ROUTE_TAG["remplaçant"] + (f" — à la place de {_esc(r[4])}" if r[4] else "")
                    else:
                        tag = _ROUTE_TAG.get(r[2], r[2])
                    muted = ' style="opacity:.6"' if r[2] == "cédée" else ""
                    # v13.0.11 : parcours européen du club et points qu'il rapporte à son championnat
                    result = ""
                    if r[2] != "cédée":
                        _ch = _club_season(r[1], _s)
                        if _ch is not None:
                            _cp = _ch.get("pts") or 0.0
                            _tot_pts += _cp
                            _tot_n += 1
                            result = (f'<br><small>{_esc(_ch.get("euro") or "—")} · '
                                      f'<b>{_cp:g} pt{"s" if _cp > 1 else ""}</b></small>')
                    items.append(f'<li{muted}>{_club_link_plain(r[1], depth=1)} <span class="muted">— {tag}</span>{result}</li>')
                lines.append(f'<div class="evo-title">{_cn} ({sum(1 for r in rs if r[2] != "cédée")})</div>'
                             f'<ul style="margin:4px 0 12px;padding-left:18px">{"".join(items)}</ul>')
            # v13.0.11 : points rapportés au final : total des clubs engagés, divisé par leur nombre = points de la saison du championnat
            if _tot_n:
                _season_pts = next((x["pts"] for x in hist if x["season"] == _s), None)
                _avg = _season_pts if _season_pts is not None else _tot_pts / _tot_n
                lines.append(f'<div class="award-meta"><b>Total : {_tot_pts:g} pts</b> rapportés par {_tot_n} club{"s" if _tot_n > 1 else ""} '
                             f'engagé{"s" if _tot_n > 1 else ""} (y compris ceux à 0 point) &rarr; moyenne de {_avg:g} pts pour le championnat.</div>')
            blocks.append(f'<details{" open" if _i == 0 else ""} class="card"><summary><b>Saison {_s}</b></summary>{"".join(lines)}</details>')
        # v13.0.9 : note explicative supprimée sous la liste des clubs envoyés en Europe
        sent_html = ('<h2>Clubs envoyés en Europe</h2>' + "".join(blocks))
    return _comp_shell_html(comp, season_label, back_href, "comp_evolution", subtitle, summary + charts + table + sent_html, title)


# v13.2.1 : ---- onglet « Rivalité » de la fiche championnat ----
def _comp_rivalite_page_html(comp, season_label, back_href):
    """v13.2.1 : page « Rivalité » (comp_rivalite/<clé>.html) d'un championnat : tous les matchs de la saison entre deux clubs
    rivaux du championnat (toutes compétitions : championnat, coupes...), par compétition, dans l'ordre chronologique."""
    # v13.2.1 : sous-titre propre à la saison (la page ne couvre que la saison en cours)
    subtitle = f"{_comp_family_label(comp)} — Rivalité (saison {season_label})"
    title = f"Rivalité — {comp['title']} — Saison {season_label}"
    names = [n.strip() for n in (_LEAGUE_CLUBS.get(comp["key"]) or [])]
    ctx = next((c for c in reversed(_COMP_SOURCE["contexts"]) if c.get("season_label") == season_label), None)
    events = (ctx or {}).get("club_match_events") or {}
    pairs = {}
    for r in rivalries.rivalries_among(names):
        pairs.setdefault(tuple(sorted((r["club_a"].strip(), r["club_b"].strip()))), []).append(r)
    if not names or not pairs:
        body = '<div class="card career-empty">Aucune rivalité entre clubs de ce championnat.</div>'
        return _comp_shell_html(comp, season_label, back_href, "comp_rivalite", subtitle, body, title)
    if ctx is None:
        body = '<div class="card career-empty">Matchs de la saison indisponibles.</div>'
        return _comp_shell_html(comp, season_label, back_href, "comp_rivalite", subtitle, body, title)

    # un match figure dans les événements des DEUX clubs : on le retient une seule fois (match_id), vu du club qui reçoit
    found, seen = [], set()
    for club in names:
        for m in events.get(club) or []:
            opp = (m.get("adversaire") or "").strip()
            pk = tuple(sorted((club, opp)))
            if pk not in pairs:
                continue
            mid = m.get("match_id")
            key = ("id", mid) if mid is not None else ("x", pk, m.get("competition"), m.get("tour"), m["score_pour"], m["score_contre"], m["terrain"])
            if key in seen:
                continue
            seen.add(key)
            if m["terrain"] == "exterieur":
                home, away, hs, aws = opp, club, m["score_contre"], m["score_pour"]
            else:
                home, away, hs, aws = club, opp, m["score_pour"], m["score_contre"]
            found.append({"m": m, "home": home, "away": away, "hs": hs, "as": aws, "pair": pk,
                          "home_sc": (m.get("scorers") or []) if home == club else _match_scorers_lookup(events, home, mid),
                          "away_sc": (m.get("scorers") or []) if away == club else _match_scorers_lookup(events, away, mid)})
    found.sort(key=lambda f: (f["m"].get("match_id") is None, f["m"].get("match_id") or 0))

    n_riv = len(pairs)
    summary = (f'<div class="card"><p>{n_riv} rivalité{"s" if n_riv > 1 else ""} entre clubs du championnat, '
               f'{len(found)} match{"s" if len(found) > 1 else ""} entre rivaux cette saison (toutes compétitions).</p></div>')
    if not found:
        return _comp_shell_html(comp, season_label, back_href, "comp_rivalite", subtitle,
                                summary + '<div class="card career-empty">Aucun match entre rivaux cette saison.</div>', title)

    def _row(f, show_comp):
        m = f["m"]
        comp_label = m.get("competition") or ""
        tour = m.get("tour")
        if tour and str(tour) not in comp_label:
            comp_label = f"{comp_label} — {tour}"
        riv = "<br>".join(
            f"{_rivalry_type_html(r['type'], r['type_label'])} {_rivalry_rang_badge(r['rang'], r['rang_label'])}"
            + (f" {_esc(r['nom'])}" if r.get("nom") else "")
            for r in pairs[f["pair"]])
        bits = []
        if f["home_sc"]:
            bits.append(f"<strong>{_club_link(f['home'], depth=1)}</strong> : {_scorers_label(f['home_sc'], seed=(m.get('match_id'), f['home']), depth=1)}")
        if f["away_sc"]:
            bits.append(f"<strong>{_club_link(f['away'], depth=1)}</strong> : {_scorers_label(f['away_sc'], seed=(m.get('match_id'), f['away']), depth=1)}")
        comp_cell = f"<td>{_esc(comp_label)}</td>" if show_comp else ""
        return (f"<tr>{comp_cell}<td>{_club_link(f['home'], depth=1)} – {_club_link(f['away'], depth=1)}</td>"
                f"<td>{riv}</td><td>{_match_link(m.get('match_id'), str(f['hs']) + ' - ' + str(f['as']))}</td><td>{'<br>'.join(bits) if bits else '—'}</td></tr>")   # v13.5.0 : score cliquable

    grouped = {}
    for f in found:
        grouped.setdefault(_match_block_key(f["m"].get("competition")), []).append(f)
    blocks = []
    for key, btitle in _MATCH_BLOCKS:
        group = grouped.get(key)
        if not group:
            continue
        # v13.2.1 : la colonne « Compétition » (avec le tour de coupe : Finale, Demi-finale...) s'affiche dès que le libellé varie ou qu'un tour est précisé
        show_comp = len({(g["m"].get("competition"), g["m"].get("tour")) for g in group}) > 1 or key == "supercoupe_nat" or any(g["m"].get("tour") for g in group)
        head = ("<th>Compétition</th>" if show_comp else "") + "<th>Match</th><th>Rivalité</th><th>Score</th><th>Buteurs</th>"
        blocks.append(
            f'<h3 style="margin:28px 0 6px;font-size:16px">{btitle} <span style="color:#9aa0ab;font-weight:400;font-size:13px">'
            f'({len(group)} match{"s" if len(group) > 1 else ""})</span></h3>'
            f'<div class="card" style="overflow-x:auto"><table><tr>{head}</tr>{"".join(_row(g, show_comp) for g in group)}</table></div>')
    body = summary + "".join(blocks)
    return _comp_shell_html(comp, season_label, back_href, "comp_rivalite", subtitle, body, title)


# v11.6.0 : pages de la fiche compétition (dossier -> fonction(comp, season_label, back_href))
_COMP_PAGES = {
    "comp_apercu": _comp_apercu_page_html,
    "comp_derniere": _comp_derniere_page_html,   # v11.9.0
    "comp_divisions": _comp_divisions_page_html,   # v11.9.0
    "comp_evolution": _comp_evolution_page_html,   # v13.0.1
    "comp_rivalite": _comp_rivalite_page_html,   # v13.2.1
    "comp_joueurs": _comp_joueurs_page_html,
    "comp_equipes": _comp_equipes_page_html,
    "comp_titres": _comp_titres_page_html,
}


# v11.6.2 : plus de bouton ni de section d'Accueil : la fiche d'une compétition s'ouvre en cliquant sur le TITRE de sa page de saison.
def _comp_key_for_nation_label(label):
    """v11.6.1 : clé de fiche compétition d'après le libellé d'une compétition de sélections (None si inconnue)."""
    return competition_history._BY_NAT_LABEL.get(label)


# v11.6.0 : ---- records de compétition sur la fiche JOUEUR (onglet Palmarès) ----
def _player_competition_parts(p):
    """v11.6.2 : records et rangs du joueur dans les coupes d'Europe et les compétitions de sélections, FUSIONNÉS avec ses
    records de club / de sélection (cf. _player_rankings_html) au lieu d'une section séparée.
    Renvoie (cartes, lignes) : cartes = [(rang, est_sélection, html)] (même format que _player_rank_records_html),
    lignes = [html de <tr>] du tableau des rangs (même colonnes que _player_rank_table_html). ([], []) si indisponible."""
    stats = _comp_stats()
    if stats is None:
        return [], []
    # v12.6.3 : records / rangs des compétitions U21 (sélections, Youth League, championnats U21), fusionnés avec les autres
    try:
        _u21_cards, _u21_rows = u21_pages.player_records_parts(p)
    except Exception as _e:   # ne jamais casser une fiche joueur pour un record U21
        print(f"[u21] records U21 de {p.name} indisponibles : {_e}")
        _u21_cards, _u21_rows = [], []
    cards = []
    for r in competition_history.player_records(stats, p.name):
        tab = "comp_titres" if r["category"] == "titles" else "comp_joueurs"
        ties = (f' &middot; ex æquo avec {r["ties"]} autre{"s" if r["ties"] > 1 else ""}' if r["ties"] else "")
        if r["category"] in ("young", "old"):
            rank_txt = f'{r["sub"]}{ties}'
        else:
            rank_txt = f'{r["sub"]} &middot; {r["rank"]}{"er" if r["rank"] == 1 else "e"} sur {r["total"]} joueurs classés{ties}'
        is_nation = competition_history.COMP_BY_KEY[r["key"]]["scope"] == "nation"
        cards.append((r["rank"], is_nation,
                      f'<div class="rank-record"><span class="rank-medal">{_RANK_MEDALS.get(r["rank"], "")}</span>'
                      f'<strong>{r["label"]}</strong> — {_comp_link(r["key"], depth=1, tab=tab, label=r["title"])}'
                      f'<div class="rank-sub">{rank_txt}</div></div>'))

    def cell(v):
        if not v:
            return '<td class="num"><span class="muted">—</span></td>'
        rank, _total, value, _ties = v
        cls = ' class="rank-top"' if rank <= 3 else ""
        return f'<td class="num">{value:g} <span{cls}>(#{rank})</span></td>'
    top = legend_history.RANK_TOP
    rows = []
    for r in competition_history.player_competition_ranks(stats, p.name):
        if not any(r[c] and r[c][0] <= top for c in ("goals", "assists", "matches", "titles")):
            continue   # même règle que pour les équipes : seulement un rang dans le top RANK_TOP
        _cc = competition_history.COMP_BY_KEY[r["key"]]
        # v11.8.0 : + « Championnat »
        scope = ("Sélections" if _cc["scope"] == "nation" else "Championnat" if competition_history.is_league(_cc) else "Compétition européenne")
        rows.append(f'<tr><td>{_comp_link(r["key"], depth=1, tab="comp_joueurs")}<div class="award-meta">{scope}</div></td>'
                    f'<td><span class="muted">—</span></td><td class="num"><span class="muted">—</span></td>'
                    f'{cell(r["matches"])}{cell(r["goals"])}{cell(r["assists"])}{cell(r["titles"])}'
                    f'<td class="num"><span class="muted">—</span></td></tr>')
    return cards + _u21_cards, rows + _u21_rows   # v12.6.3 : + compétitions U21


def _player_slug(name):
    return re.sub(r"[^0-9A-Za-z]+", "_", name).strip("_").lower() or "joueur"


def _player_link(name, depth=0):
    """Enregistre `name` comme joueur à référencer et renvoie un lien HTML vers
    sa fiche (players/<slug>.html), relatif à la profondeur du fichier courant
    (0 = racine du dossier de la saison, 1 = un sous-dossier comme
    competitions/, leagues/, clubs/ ou awards/)."""
    if not name:
        return name
    _LINKED_PLAYERS.add(name)
    _SLUG_NAMES["players"][_player_slug(name)] = name
    prefix = "../" * depth
    return f'<a href="{prefix}players/{_player_slug(name)}.html">{name}</a>'


# ------------------------------------------------------------------
# v11.3.0 : barre d'onglets de la fiche JOUEUR (même principe que _CLUB_TABS /
# _NATION_TABS) : une page par onglet, toutes partageant le même slug
# (<dossier>/<slug>.html), la page courante étant mise en évidence.
#   - « Aperçu » vit dans players/ (dossier historique de la fiche joueur) ;
#   - chaque futur onglet = 1 entrée dans _PLAYER_TABS + 1 entrée dans
#     _PLAYER_EXTRA_PAGES (dossier -> fonction(p, season_label, context, back_href, legend_players=None)).
#     v11.3.6 : + legend_players (joueurs actifs + retraités, pour les légendes / rangs historiques).
#     Le routage (LazySite) et l'écriture statique parcourent ce dictionnaire :
#     rien d'autre à toucher dans generate_report().
# ------------------------------------------------------------------
_PLAYER_TABS = [
    # v11.3.0 : onglet 1 -- Aperçu
    ("players", "Aperçu"),
    # v11.3.4 : onglet 2 -- Matchs (cf. _player_matchs_page_html)
    ("player_matchs", "Matchs"),
    # v11.3.5 : onglet 3 -- Statistiques (cf. _player_stats_page_html)
    ("player_stats", "Statistiques"),
    # v11.3.6 : onglet 4 -- Palmarès (cf. _player_palmares_page_html)
    ("player_palmares", "Palmarès"),
    # v11.3.7 : onglet 5 -- Transferts (cf. _player_transferts_page_html)
    ("player_transferts", "Transferts"),
    # v11.3.8 : onglet 6 -- Négatif (cf. _player_negatif_page_html)
    ("player_negatif", "Négatif"),
    # v11.3.12 : onglet 7 -- Rôle & Position (cf. _player_role_page_html)
    ("player_role", "Rôle &amp; Position"),
    # v12.0.3 : onglet 8 -- Évolution (changements de poste + courbes de développement, cf. _player_evolution_page_html)
    ("player_evolution", "Évolution"),
    # v13.3.0 : onglet 9 -- Relation (rivalités en cours / passées, cf. _player_relation_page_html)
    ("player_relation", "Relation"),
]

# v11.3.0 : pages des onglets autres que « Aperçu » (vide pour l'instant).
_PLAYER_EXTRA_PAGES = {}

# v11.4.0 : onglets de la fiche d'un joueur RETRAITÉ. Même principe que _PLAYER_TABS, mais uniquement des
# onglets 100 % historiques (rien de la saison en cours) : « Aperçu » est remplacé par « Stats » (carrière),
# puis Palmarès / Transferts / Négatif (réutilisés tels quels, sur l'historique du joueur). Les onglets
# Matchs, Statistiques (fusionné dans « Stats ») et Rôle & Position (statut actuel) n'existent pas pour un retraité.
_RETIRED_PLAYER_TABS = [
    ("players", "Stats"),
    ("player_palmares", "Palmarès"),
    ("player_transferts", "Transferts"),
    ("player_negatif", "Négatif"),
    # v12.0.3 : « Évolution » est 100 % historique (changements de poste passés + courbes) : disponible aussi pour un retraité
    ("player_evolution", "Évolution"),
    # v13.3.0 : « Relation » est 100 % historique pour un retraité : toutes ses rivalités sont terminées (retraite = fin de rivalité)
    ("player_relation", "Relation"),
]
_RETIRED_TAB_FOLDERS = {folder for folder, _label in _RETIRED_PLAYER_TABS}


# v11.4.0 : joueur retraité (club == "Retraite", cf. players.py::player_saison)
def _is_retired(p):
    """v11.4.0 : True si `p` est un joueur retraité."""
    return getattr(p, "club", None) == "Retraite"


# v11.4.0 : suffixe de sous-titre / de titre de page : « Saison X » pour un joueur actif, « Joueur retraité »
# pour un retraité (sa fiche ne dépend pas de la saison en cours).
def _player_page_suffix(p, season_label):
    """v11.4.0 : « Saison 2031/2032 » (joueur actif) ou « Joueur retraité » (retraité)."""
    return "Joueur retraité" if _is_retired(p) else f"Saison {season_label}"


def _player_tab_bar_html(name, active, depth=1, retired=False):  # v11.4.0 : + retired
    """v11.3.0 : barre d'onglets cliquable vers les pages de la fiche joueur
    `name`, avec l'onglet `active` (une des clés de _PLAYER_TABS) en évidence.
    v11.4.0 : `retired` -> barre d'onglets des retraités (_RETIRED_PLAYER_TABS)."""
    slug = _player_slug(name)
    prefix = "../" * depth
    # v11.4.0 : liste d'onglets selon que le joueur est retraité ou non
    tabs = _RETIRED_PLAYER_TABS if retired else _PLAYER_TABS
    links = "".join(
        f'<a class="club-tab{" active" if folder == active else ""}" '
        f'href="{prefix}{folder}/{slug}.html">{label}</a>'
        for folder, label in tabs
    )
    return f'<div class="club-tabs">{links}</div>'


# v11.4.0 : la barre d'onglets et le pied de page s'adaptent aux joueurs retraités (cf. _is_retired / _RETIRED_PLAYER_TABS)
def _player_shell_html(p, season_label, back_href, tab, subtitle, body, page_title, header_extra=""):
    """v11.3.0 : squelette commun aux pages de la fiche joueur (lien retour,
    titre, sous-titre, barre d'onglets puis contenu), comme _nation_shell_html."""
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{page_title}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{p.name}{_player_number_badge_html(p)}</h1>  <!-- v11.7.0 : numéros à côté du nom -->
  <div class="subtitle">{subtitle}</div>
  {header_extra}
  {_player_tab_bar_html(p.name, tab, retired=_is_retired(p))}
  {body}
  <footer>ProFootball2026 — {"fiche joueur retraité" if _is_retired(p) else "fiche joueur"}</footer>
</div>
</body>
</html>
"""


# Copie locale (clé -> nom du championnat, pays) du registre des championnats
# nationaux défini dans run_simulation.py : sert uniquement à afficher le
# détail du palmarès (titres de championnat par pays) sur la fiche club, sans
# créer de dépendance circulaire vers run_simulation.py.
_LEAGUE_REGISTRY = [
    ("pl", "Premier League", "Angleterre"), ("liga", "LaLiga", "Espagne"),
    ("sa", "Serie A", "Italie"), ("bl", "Bundesliga", "Allemagne"),
    ("l1", "Ligue 1", "France"), ("er", "Eredivisie", "Pays-Bas"),
    ("lp", "Liga Portugal", "Portugal"), ("sl", "Trendyol Süper Lig", "Turquie"),
    ("jpl", "Jupiler Pro League", "Belgique"), ("fl", "Chance Liga", "Tchéquie"),
    ("slg", "Super League Greece", "Grèce"), ("en", "Eliteserien", "Norvège"),
    ("ek", "Ekstraklasa", "Pologne"), ("sld", "Superliga", "Danemark"),
    ("ba", "Bundesliga", "Autriche"), ("cssl", "Super League", "Suisse"),
    ("plis", "Ligat ha'Al", "Israël"), ("ps", "Premiership", "Écosse"),
    ("hnl", "HNL", "Croatie"), ("az", "Premyer Liqası", "Azerbaïdjan"),
    ("nl", "Niké Liga", "Slovaquie"), ("otp", "NB I", "Hongrie"),
    ("plb", "efbet Liga", "Bulgarie"), ("ru", "Premier-Liga", "Russie"),
    ("plu", "Premier-Liha", "Ukraine"), ("slv", "PrvaLiga", "Slovénie"),
    ("fin", "Veikkausliiga", "Finlande"), ("cl", "Protathlima A' Katigorias", "Chypre"),
    ("slr", "Superliga", "Roumanie"), ("kaz", "Kazakhstan Premier League", "Kazakhstan"),
    ("kos", "Superliga e Kosovës", "Kosovo"), ("ilf", "Betrideildin", "Îles Féroé"),
    ("boh", "Premijer Liga BiH", "Bosnie-Herzégovine"), ("arm", "Armenian Premier League", "Arménie"),
    ("bgl", "BGL Ligue", "Luxembourg"), ("lux", "Superliga", "Albanie"),
    ("mol", "Super Liga", "Moldavie"), ("all", "Allsvenskan", "Suède"),
    ("vl", "Besta deild karla", "Islande"), ("bel", "Vysheyshaya Liga", "Bélarus"),
    ("and", "Primera Divisió", "Andorre"), ("let", "Virsliga", "Lettonie"),
    ("pdi", "Premier Division", "République d'Irlande"), ("mal", "Premier League", "Malte"),
    ("mcd", "Prva Liga", "Macédoine du Nord"), ("sls", "SuperLiga", "Serbie"),
    ("mont", "Prva Liga", "Monténégro"), ("geo", "Erovnuli Liga", "Géorgie"),
    ("irn", "NIFL Premiership", "Irlande du Nord"), ("lun", "A Lyga", "Lituanie"),
    ("cp", "Cymru Premier", "Pays de Galles"), ("sama", "Campionato Sammarinese", "Saint-Marin"),
    ("nlg", "National League", "Gibraltar"), ("est", "Meistriliiga", "Estonie"),
]
# Deux champs de TrophyCabinet portent un nom différent de la clé utilisée
# partout ailleurs (héritage historique du code) : à mapper explicitement.
_TROPHY_FIELD_RENAME = {"and": "ando", "all": "alls"}


_POST_ZONE_ORDER = ["Gardien", "Défense", "Milieux", "Attaque"]


def _captain_badge(role):
    """Badge visuel pour le brassard (7.0 "Captain Update") : 🅲 pour le
    capitaine, 🆅🅲 pour le vice-capitaine, rien sinon. `role` attendu :
    None / "C" / "VC" (cf. Player.captain_role / .nat_captain_role)."""
    if role == "C":
        return ' <span class="award-meta" title="Capitaine">🅲</span>'
    if role == "VC":
        return ' <span class="award-meta" title="Vice-capitaine">🆅🅲</span>'
    return ""


def _tactic_pitch_schema_html(slots):
    """Mini-terrain SCHÉMATIQUE d'une tactique (pas un onze de match réel :
    juste sa répartition de places par poste), affiché sur les fiches
    club/nation. Réutilise le regroupement par ligne de _toty_pitch_html."""
    # Une entrée par PLACE (pas juste par poste) : (post, n=3) devient trois
    # tuples ("M", "M") -- comme pour un onze réel, une entrée par joueur --
    # pour que _split_mid_entries partage les "M" moitié-moitié entre la
    # ligne offensive et la ligne défensive (cf. sa docstring).
    by_line = {line: [] for line in _LINE_SEQUENCE}
    counts = {post: n for post, n in (slots or {}).items()}
    for post, n in (slots or {}).items():
        for _ in range(n):
            by_line[_effective_line_of_post(post, counts)].append((post, post))

    def _dots(entries):
        return "".join(
            f'<div class="pitch-player"><div class="dot">{post}</div></div>'
            for post, _label in entries
        )

    rows_html = ""
    for line in _LINE_SEQUENCE:
        entries = by_line.get(line) or []
        if not entries:
            continue
        if line == "mid":
            # cf. _toty_pitch_html : même scission MD/M/MO en 1 ou 2 lignes,
            # sinon _LINE_ORDER (qui n'a pas d'entrée "mid") lève un
            # KeyError et fait planter la fiche.
            for row in _split_mid_entries(entries):
                rows_html += f'<div class="pitch-row">{_dots(row)}</div>'
            continue
        order = _LINE_ORDER[line]
        entries.sort(key=lambda t: order.index(t[0]) if t[0] in order else 99)
        rows_html += f'<div class="pitch-row">{_dots(entries)}</div>'
    return f'<div class="pitch">{rows_html}</div>'


def _tactic_block_html(coach, players=None, status_attr="club_status"):
    """Bloc \"Tactique de la saison\" (nom + description + mini-terrain) pour
    le coach d'un club ou le sélectionneur d'une nation. Chaîne vide si le
    coach n'a pas de tactique connue (tactiques désactivées, base non
    migrée par add_coach_tactics.py, coach absent...).

    Depuis la 9.6, si `players` (effectif du club/de la sélection) est
    fourni, le mini-terrain affiche le VRAI onze type de la saison --
    l'identité réelle des joueurs, choisis POSTE PAR POSTE selon leur statut
    (indiscutable > titulaire > rotation > réserve, cf.
    playing_time.status_priority_key), dans le nombre de places par poste
    fixé par la tactique réelle du coach. Un poste sans (assez de) joueur
    suivi à ce statut reçoit un nom fantôme non cliquable, purement cosmétique
    (cf. table.build_lineup::_placeholder). Sans `players` (effectif
    indisponible), on retombe sur l'ancien mini-terrain schématique (postes
    seuls, sans identité de joueur)."""
    if coach is None:
        return ""
    from match import _COACH_TACTICS
    info = _COACH_TACTICS.get(getattr(coach, "tactic", None))
    if not info:
        return ""
    desc_html = f'<div class="award-meta">{info["description"]}</div>' if info.get("description") else ""
    if players:
        from table import build_lineup
        from playing_time import status_priority_key
        # v11.7.0 : numéro de sélection pour une sélection (status_attr == "nat_status"), de club sinon
        lineup = build_lineup(players, info["slots"], sort_key=status_priority_key(status_attr),
                              number_kind="nation" if status_attr == "nat_status" else "club")
        pitch_html = _toty_pitch_html(lineup["starting"], depth=1)
    else:
        pitch_html = _tactic_pitch_schema_html(info["slots"])
    return f"""
    <h2>Tactique de la saison</h2>
    <div class="card">
      <div class="award-name">{coach.tactic}</div>
      {desc_html}
      {pitch_html}
    </div>
    """


def _club_coach_html(name, player_list, coach_list):
    """Construit le bloc "Entraîneur" (+ bloc "Tactique Type" associé),
    affiché sur la page "Aperçu" de la fiche club, à partir des objets
    Player/Coach vivants de la saison."""
    coach = next((c for c in (coach_list or []) if getattr(c, "club", None) == name), None)
    squad = [p for p in (player_list or []) if getattr(p, "club", None) == name]
    coach_html = ""
    if coach:
        _coach_trophies = coach.get_trophies()
        _coach_trophy_badges = ""
        if _coach_trophies:
            _coach_trophy_badges = f'<div class="award-meta">🏆 {_coach_trophies} titre(s) remporté(s) en poste</div>'
        _coach_btrain_badge = ""
        if coach.btrain:
            _coach_btrain_badge = f'<div class="award-meta">🥇 {coach.btrain}x Entraîneur de l\'année</div>'
        coach_html = f"""
        <h2>Entraîneur</h2>
        <div class="card">
          <div class="award-name">{_coach_link(coach.name, depth=1)}</div>
          <div class="award-meta">{coach.nat.gent} &middot; {coach.age}&nbsp;ans</div>
          <span class="award-note">{coach.note} / 100</span>
          {_coach_trophy_badges}
          {_coach_btrain_badge}
        </div>
        """
        coach_html += _tactic_block_html(coach, squad, status_attr="club_status")
    return coach_html


def _club_tenure(p):
    """Ancienneté d'un joueur dans son club actuel, en saisons (10.9.0) :
    nombre de saisons CONSÉCUTIVES, en remontant depuis la plus récente, dont la
    ligne de season_history porte le club actuel. Un joueur arrivé à
    l'intersaison est donc à 1 (sa saison qui commence), un joueur promu de
    l'équipe B compte à partir de sa promotion, et un départ puis retour
    repart de 1. Les lignes « Suspendu » n'interrompent pas la série (le
    joueur n'a pas changé de club) sans être comptées. Minimum 1 : un joueur
    sans ligne d'historique (créé cet été) débute sa 1re saison au club."""
    club = getattr(p, "club", None)
    n = 0
    for h in reversed(getattr(p, "season_history", None) or []):
        h_club = h.get("club")
        if h_club == "Suspendu":
            continue
        if h_club != club:
            break
        n += 1
    return max(1, n)


def _club_effectif_html(name, player_list, coach_list):
    """Tableau de l'effectif actuel du club — page dédiée "Effectif"."""
    squad = [p for p in (player_list or []) if getattr(p, "club", None) == name]
    squad_html = ""
    if squad:
        squad.sort(key=lambda p: (
            _POST_ZONE_ORDER.index(p.post.zn) if p.post.zn in _POST_ZONE_ORDER else 99,
            -p.note,
        ))
        _STATUS_BADGE_CLASS = {4: "status-indiscutable", 3: "status-titulaire",
                                2: "status-remplacant", 1: "status-rotation", 0: "status-reserve"}
        rows = "".join(
            # v11.7.0 : colonne N° (numéro de club)
            f"<tr><td data-value=\"{getattr(p, 'club_number', None) or 0}\">{_number_cell(getattr(p, 'club_number', None))}</td>"
            f"<td>{p.post.abrv}</td><td>{_player_link(p.name, depth=1)}{_captain_badge(getattr(p, 'captain_role', None))}</td><td>{p.nat.gent}</td>"
            f"<td data-value=\"{p.age}\">{p.age}</td>"
            f"<td data-value=\"{_club_tenure(p)}\">{_club_tenure(p)}&nbsp;{'an' if _club_tenure(p) == 1 else 'ans'}</td>"
            f"<td data-value=\"{contracts.remaining(p)}\">{contracts.remaining(p)}&nbsp;{'an' if contracts.remaining(p) == 1 else 'ans'}</td>"
            f"<td data-value=\"{p.valeur}\">{p.valeur}&nbsp;M€</td>"
            f"<td data-value=\"{getattr(p, 'but', 0)}\">{getattr(p, 'but', 0)}</td>"
            f"<td data-value=\"{getattr(p, 'dpas', 0)}\">{getattr(p, 'dpas', 0)}</td>"
            f"<td data-value=\"{p.note}\">{p.note}</td>"
            f"<td data-value=\"{getattr(p, 'club_status', -1) if getattr(p, 'club_status', None) is not None else -1}\">"
            f"<span class=\"status-badge {_STATUS_BADGE_CLASS.get(getattr(p, 'club_status', None), '')}\">"
            f"{playing_time.status_label(getattr(p, 'club_status', None))}</span></td></tr>"
            for p in squad
        )
        squad_html = f"""
        <h2>Effectif actuel ({len(squad)} joueurs)</h2>
        <div class="card">
          <table class="table-compact">
            <thead>
              <tr>
                <!-- v11.7.0 : colonne N° -->
                <th class="sortable" data-type="number" onclick="sortTable(this)">N°</th>
                <th class="sortable" data-type="string" onclick="sortTable(this)">Poste</th>
                <th class="sortable" data-type="string" onclick="sortTable(this)">Joueur</th>
                <th class="sortable" data-type="string" onclick="sortTable(this)">Nat.</th>
                <th class="sortable" data-type="number" onclick="sortTable(this)">Âge</th>
                <th class="sortable" data-type="number" onclick="sortTable(this)">Ancienneté</th>
                <th class="sortable" data-type="number" onclick="sortTable(this)">Contrat</th>
                <th class="sortable" data-type="number" onclick="sortTable(this)">Valeur</th>
                <th class="sortable" data-type="number" onclick="sortTable(this)">Buts</th>
                <th class="sortable" data-type="number" onclick="sortTable(this)">Passes D.</th>
                <th class="sortable" data-type="number" onclick="sortTable(this)">Note</th>
                <th class="sortable" data-type="number" onclick="sortTable(this)">Statut</th>
              </tr>
            </thead>
            <tbody>{rows}</tbody>
          </table>
          <div class="award-meta">Buts et passes décisives de la saison en cours. Ancienneté : années consécutives passées au club (comptées depuis le début de la simulation). Contrat : saisons restantes (1 an = dernière année, vente ou prolongation probable). Cliquez sur un en-tête de colonne pour trier.</div>
        </div>
        """
    return squad_html


def _club_domestic_results(name, domestic_leagues):
    """Cherche le club dans la chaîne de divisions de chaque championnat
    national (une seule division peut correspondre), et récupère les coupes
    nationales/de la ligue/supercoupes gagnées cette saison par ce club."""
    results = []
    trophies = []
    for detail_d1 in (domestic_leagues or {}).values():
        level = detail_d1
        level_num = 1
        found = None
        while level:
            for row in (level.get("table") or []):
                if row["name"] == name:
                    found = (level_num, row, level)
                    break
            if found:
                break
            level = level.get("lower_division")
            level_num += 1
        if found:
            level_num, row, level_detail = found
            total = len(level_detail.get("table") or [])
            suffix = "" if level_num == 1 else f" — Division {level_num}"
            status = []
            if row["rank"] == 1:
                status.append("Champion")
            if name in (level_detail.get("promoted") or []):
                status.append("Promu")
            if name in (level_detail.get("relegated") or []):
                status.append("Relégué")
            results.append({
                "competition": f"{detail_d1.get('label', '')}{suffix}",
                "rank": row["rank"], "total": total, "points": row["points"],
                "status": status,
            })
        for cup_key, cup_kind in (("national_cup", "Coupe nationale"), ("league_cup", "Coupe de la Ligue"),
                                   ("super_cup", "Supercoupe")):
            cup = detail_d1.get(cup_key)
            if cup and cup.get("champion") == name:
                trophies.append(f"Vainqueur de {cup['label']} ({cup_kind})")
    return results, trophies


_TERRAIN_LABELS = {"domicile": "Domicile", "exterieur": "Extérieur", "neutre": "Terrain neutre"}
_RESULTAT_LABELS = {"victoire": "Victoire", "nul": "Match nul", "defaite": "Défaite"}
_RESULTAT_BADGES = {"victoire": "badge-champion", "nul": "badge-finalist", "defaite": "badge-relegated"}


def _match_scorers_lookup(club_match_events, club_name, match_id):
    """Retrouve les buteurs de `club_name` pour le match `match_id`, en
    cherchant dans les événements DÉJÀ calculés pour ce club (même liste que
    celle utilisée pour ses propres matchs). Renvoie None si ce club n'a pas
    d'effectif suivi cette saison (donc aucun buteur réel disponible), plutôt
    qu'une liste vide qui laisserait croire à un 0-0 alors qu'on ignore
    simplement qui a marqué."""
    if match_id is None:
        return None
    events = (club_match_events or {}).get(club_name)
    if events is None:
        return None
    for e in events:
        if e.get("match_id") == match_id:
            return e.get("scorers") or []
    return None


def _aggregate_scorers_passers(match_events_by_team, team_names=None, competition_prefixes=None, top_n=5, exact=False):
    """Agrège les buts et passes décisives marqués par chaque joueur sur une
    compétition donnée, à partir d'un dict {nom_équipe: [matchs de la saison]}
    (club_match_events ou nation_match_events, cf. players.py::player_saison).

    - `team_names` : si fourni, ne parcourt que les matchs de ces équipes
      (utilisé pour les championnats, où toutes les divisions du monde
      partagent la même étiquette générique "Championnat" sur leurs matchs —
      seule l'appartenance à la liste des clubs du classement permet de les
      distinguer). Si None, parcourt toutes les équipes connues (Coupe
      d'Europe / sélections, où l'étiquette de compétition suffit déjà).
    - `competition_prefixes` : liste de préfixes de compétition à retenir
      (ex. ["Ligue des Champions"] retient aussi "Ligue des Champions -
      Finale"). Si None, aucun filtre sur la compétition n'est appliqué.
    - `exact` : si True, `competition_prefixes` doit correspondre EXACTEMENT
      (pas de startswith). Utilisé pour les compétitions de sélections, dont
      les qualifications ("Coupe du Monde - Qualifications") et, pour la
      Ligue des Nations, la phase de ligue ("UEFA Nations League - Phase de
      Ligue") partagent le même préfixe que le tournoi final proprement dit
      mais ne doivent PAS compter pour son classement des buteurs/passeurs.

    Renvoie (top_scorers, top_passers), deux listes de dicts
    {"name", "team", "total"} triées par total décroissant, limitées à
    `top_n`. Un joueur ayant marqué pour deux équipes différentes dans le
    même périmètre (transfert en cours de saison) voit ses buts cumulés,
    étiquetés sous la première équipe rencontrée — cas marginal accepté.
    """
    goals, assists = {}, {}
    teams_iter = team_names if team_names is not None else (match_events_by_team or {}).keys()
    for team in teams_iter:
        for m in (match_events_by_team or {}).get(team) or []:
            comp = m.get("competition") or ""
            if competition_prefixes is not None and not any(
                comp == pfx or (not exact and comp.startswith(pfx)) for pfx in competition_prefixes
            ):
                continue
            for s in m.get("scorers") or []:
                entry = goals.setdefault(s["name"], {"name": s["name"], "team": team, "total": 0})
                entry["total"] += s["buts"]
            for ps in m.get("passers") or []:
                entry = assists.setdefault(ps["name"], {"name": ps["name"], "team": team, "total": 0})
                entry["total"] += ps["passes"]
    top_scorers = sorted(goals.values(), key=lambda x: -x["total"])[:top_n]
    top_passers = sorted(assists.values(), key=lambda x: -x["total"])[:top_n]
    return top_scorers, top_passers


# v12.5.2 : en-têtes « Buts » / « Passes D. » sur une seule ligne (white-space:nowrap)
def _top_scorers_passers_html(top_scorers, top_passers, team_label="Club", depth=1, link_fn=None):   # v12.6.4 : + link_fn (sélections U21)
    """Rend le mini-classement (top 5) buteurs/passeurs sous forme de deux
    tableaux côte à côte. Renvoie une chaîne vide si aucune donnée."""
    if not top_scorers and not top_passers:
        return ""

    def _rows(entries):
        return "".join(
            f"<tr><td>{i + 1}</td><td>{_player_link(e['name'], depth)}</td>"
            f"<td>{link_fn(e['team'], depth) if link_fn else _club_link(e['team'], depth) if team_label == 'Club' else _nation_link(e['team'], depth)}</td>"
            f"<td>{e['total']}</td></tr>"
            for i, e in enumerate(entries)
        )

    scorers_table = f"""
    <div class="card">
      <h3>Meilleurs buteurs</h3>
      <table><tr><th>#</th><th>Joueur</th><th>{team_label}</th><th style="white-space:nowrap">Buts</th></tr>{_rows(top_scorers)}</table>
    </div>
    """ if top_scorers else ""

    passers_table = f"""
    <div class="card">
      <h3>Meilleurs passeurs</h3>
      <table><tr><th>#</th><th>Joueur</th><th>{team_label}</th><th style="white-space:nowrap">Passes D.</th></tr>{_rows(top_passers)}</table>
    </div>
    """ if top_passers else ""

    return f"""
    <h2>Buteurs &amp; passeurs</h2>
    <div class="grid-2">
      {scorers_table}
      {passers_table}
    </div>
    """


# v13.5.0 : ---- Fiche de match : index des matchs de la saison, liens et minutes de buts cohérentes ----
# Saison « active » du rapport (positionnée par generate_report / _activate_season_globals : le viewer passe d'une saison à l'autre
# entre deux clics). "index" = index match_sheet de CETTE saison, construit à la première utilisation.
_MATCH_ACTIVE = {"ctx": None, "index": None, "on": False, "season": None}


# v13.5.0 : index des matchs de la saison (club + sélections A + sélections U21 + tirs au but), mis en cache
def _match_index(context=None):
    ctx = context if context is not None else _MATCH_ACTIVE["ctx"]
    if ctx is None:
        return None
    if _MATCH_ACTIVE["ctx"] is ctx and _MATCH_ACTIVE["index"] is not None:
        return _MATCH_ACTIVE["index"]
    index = match_sheet.build_index(
        {"club": ctx.get("club_match_events"), "nation": ctx.get("nation_match_events"), "u21": _u21n_context_events(ctx)},
        ctx.get("match_shootouts"), ctx.get("match_xg"))   # v13.5.0 : + xG
    if _MATCH_ACTIVE["ctx"] is ctx:
        _MATCH_ACTIVE["index"] = index
    return index


# v13.5.0 : dossier de la saison d'un libellé « 2026/2027 » (même nom que viewer.season_folder : « Saison 26-27 »)
def _season_folder_of(label):
    y = int(str(label)[:4])
    return f"Saison {y % 100:02d}-{(y + 1) % 100:02d}"


# v13.5.0 : `text` (score, libellé...) enveloppé d'un lien vers la fiche du match `mid`. `saison` = libellé de la saison du match quand
# il peut différer de la saison affichée (carrière d'un coach, records, éditions passées d'une compétition) : le lien pointe alors
# vers le dossier de cette saison (la fiche s'y génère à la demande). Sans fiche (mode statique, match sans identifiant) : `text` tel quel.
def _match_link(mid, text, depth=1, saison=None):
    if mid is None or not _MATCH_ACTIVE["on"]:
        return text
    active = _MATCH_ACTIVE["season"]
    if saison and active and str(saison) != str(active):
        href = f"{'../' * depth}{urllib.parse.quote(_season_folder_of(saison))}/match/{mid}.html"
    else:
        if not match_sheet.has(_match_index(), mid):
            return text
        href = match_sheet.match_href(mid, depth)
    return f'<a class="match-link" href="{href}" title="Voir la fiche du match">{text}</a>'


# v13.5.0 : fonctions d'aide fournies à match_sheet.render (thème, liens, dates, coach / tactique, rivalité)
def _match_helpers(context):
    cal = _calendar_of(context)

    def _team_meta(name):
        coach = next((c for c in (_COACH_LIST or []) if getattr(c, "club", None) == name), None)
        if coach is None:
            return ""
        bits = [f"Coach : {_coach_link(coach.name, 1)}"]
        tactic = getattr(coach, "tactic", None)
        if tactic:
            bits.append(f"tactique : {_esc(tactic)}")
        style = getattr(coach, "style", None)
        if style:
            bits.append(f"style : {_esc(style)}")
        return " · ".join(bits)

    def _rivalry(a, b):
        rs = [r for r in rivalries.rivalries_of(a) if (r["adversaire"] or "").strip() == (b or "").strip()]
        if not rs:
            return ""
        return "<h3>Rivalité</h3>" + "<br>".join(
            f"{_rivalry_type_html(r['type'], r['type_label'])} {_rivalry_rang_badge(r['rang'], r['rang_label'])}"
            + (f" {_esc(r['nom'])}" if r.get("nom") else "") for r in rs)

    # v13.5.0 : note générale d'un joueur (pour les notes de match) -- None si le joueur n'est pas retrouvé
    _notes = {}
    for _p in (_COMP_SOURCE.get("players") or []):
        try:
            _notes[_p.name] = getattr(_p, "note", None)
        except Exception:
            pass

    return {"css": _CSS, "team_link": _team_link, "player_link": _player_link, "note_of": lambda n: _notes.get(n),
            "date_of": lambda mid: calendar_season.date_of(cal, mid), "fmt_date": calendar_season.fmt_date,
            "comp_label": _cal_comp_label, "team_meta": _team_meta, "rivalry_html": _rivalry,
            # v13.5.8 : badges « record » du match (records de club journalisés, buts les plus rapides) -- cf. match_records.py
            "match_badges": lambda m: match_records.badges(m, {k: (context or {}).get(k) for k in (
                "club_records", "club_fast_goals", "nation_fast_goals", "u21_fast_goals", "competition_fast_goals",
                # v13.5.11 : + registres des buts les plus lointains (badges « record » du match)
                "club_far_goals", "nation_far_goals", "u21_far_goals", "competition_far_goals")})}


def _ghost_minutes_for_scorers(scorers, seed=None):
    """Tire des minutes \"fantômes\" (1' à 90') pour chaque but de `scorers`,
    uniquement pour l'affichage : le simulateur ne suit pas les matchs minute
    par minute, donc ces minutes n'ont aucune valeur statistique, seulement
    esthétique (ordre chronologique plausible dans le résumé du match).

    Si `seed` est fourni (typiquement le match_id réel), le tirage est
    déterministe : le même match affichera toujours les mêmes minutes,
    que son résumé soit affiché sur la fiche club/nation, dans un tour à
    élimination directe ou sur la page de la Finale, plutôt que de changer à
    chaque fois qu'une de ces pages est régénérée.

    Renvoie la liste `scorers` inchangée, mais chaque but consécutif d'un
    même joueur (buts > 1) se voit attribuer plusieurs minutes triées.
    """
    total_buts = sum(s["buts"] for s in scorers)
    if total_buts <= 0:
        return []
    rng = random.Random(str(seed)) if seed is not None else random
    # v13.5.14 : tirage pondéré (1re minute rare, buts plus fréquents en fin de match) -- même loi que match_sheet.goal_minutes, au lieu de
    # rng.sample(range(1, 91), ...) uniforme. Minutes distinctes tant que possible.
    minutes = []
    while len(minutes) < min(total_buts, 90):
        m_ = match_sheet._weighted_minute(rng, 1, 90)
        if m_ not in minutes:
            minutes.append(m_)
    minutes.sort()
    # Si (cas extrême) il y a plus de buts que de minutes possibles, on
    # complète avec des minutes tirées avec remise plutôt que planter.
    while len(minutes) < total_buts:
        minutes.append(match_sheet._weighted_minute(rng, 1, 90))   # v13.5.14
        minutes.sort()
    it = iter(minutes)
    return [{**s, "minutes": [next(it) for _ in range(s["buts"])]} for s in scorers]


def _scorers_label(scorers, seed=None, depth=1):
    """`depth` : profondeur du fichier courant, pour que le nom de chaque
    buteur pointe vers sa fiche joueur (players/<slug>.html) — jusqu'ici ces
    noms restaient en texte brut dans les résumés de match."""
    if not scorers:
        return ""
    dated = _ghost_minutes_for_scorers(scorers, seed=seed)
    # v13.5.0 : si le match a une fiche (seed = (match_id, équipe)), les minutes sont celles de la fiche (cohérentes avec les
    # compositions : un buteur ne marque que pendant qu'il est sur le terrain) -- plus de minutes tirées indépendamment
    if _MATCH_ACTIVE["on"] and isinstance(seed, tuple) and len(seed) == 2:
        _idx = _match_index()
        _gm = match_sheet.goal_minutes_of(_idx, seed[0], seed[1]) if match_sheet.view_scorers(_idx, seed[0], seed[1]) is scorers else None   # même liste = même saison
        if _gm is not None and all(len(_gm.get(x["name"], ())) == x["buts"] for x in scorers):
            dated = [{**x, "minutes": list(_gm[x["name"]])} for x in scorers]
    bits = []
    for s in dated:
        minutes_txt = "/".join(f"{m}'" for m in s["minutes"])
        bits.append(f"{_player_link(s['name'], depth)} {minutes_txt}")
    return ", ".join(bits)


# 11.1.0 : onglet "Matchs de la saison" -- un tableau par compétition, dans cet
# ordre. Les étiquettes viennent du moteur (competition.py / saison.py) ; "Coupe"
# (ancien libellé générique des coupes nationales, parties antérieures à la 11.1.0)
# est rangé avec la Coupe nationale.
_MATCH_BLOCKS = [
    ("championnat", "Championnat"),
    ("bar_ldc", "Barrage Ligue des Champions"),
    ("ldc", "Ligue des Champions"),
    ("bar_uel", "Barrage Ligue Europa"),
    ("uel", "Ligue Europa"),
    ("bar_uecl", "Barrage Ligue Europa Conférence"),
    ("uecl", "Ligue Europa Conférence"),
    ("coupe_nat", "Coupe nationale"),
    ("usc", "Supercoupe d'Europe"),
    ("coupe_ligue", "Coupe de la Ligue"),
    ("supercoupe_nat", "Supercoupe nationale"),
    ("autres", "Autres matchs"),
]


def _match_block_key(competition):
    c = (competition or "").strip()
    if c == "Championnat" or c == "Barrage" or c.startswith("Barrage de promotion"):
        return "championnat"          # barrages de promotion/maintien = leur championnat
    if "Supercoupe d'Europe" in c:
        return "usc"                  # y compris "Barrage - Supercoupe d'Europe"
    if c.startswith("Barrage - Ligue des Champions"):
        return "bar_ldc"
    if c.startswith("Barrage - Ligue Europa Conférence"):
        return "bar_uecl"
    if c.startswith("Barrage - Ligue Europa"):
        return "bar_uel"
    if c.startswith("Ligue des Champions"):
        return "ldc"
    if c.startswith("Ligue Europa Conférence"):
        return "uecl"
    if c.startswith("Ligue Europa"):
        return "uel"
    if c == "Coupe de la Ligue":
        return "coupe_ligue"
    if c in ("Coupe", "Coupe nationale"):
        return "coupe_nat"
    if c.startswith("Coupe d'Europe") or c.startswith("Barrage"):
        return "autres"
    return "supercoupe_nat"           # le moteur y pose le nom de la supercoupe ("Community Shield"...)


def _club_all_matches_html(name, context):
    """Tous les matchs de la saison de `name`, dans l'ordre chronologique,
    avec le vrai score et les vrais buteurs (des deux équipes quand
    disponibles) — reconstruits à partir de club_match_events (cf.
    players.py::_distribute_matches), qui associe à chaque match réellement
    joué (match_id) les buteurs effectivement tirés parmi l'effectif suivi."""
    club_match_events = context.get("club_match_events") or {}
    matches = club_match_events.get(name)
    if not matches:
        return ""

    def _row(m, show_comp):
        own_scorers = m.get("scorers") or []
        opp_scorers = _match_scorers_lookup(club_match_events, m["adversaire"], m.get("match_id"))
        buteurs_bits = []
        if own_scorers:
            buteurs_bits.append(f"<strong>{_club_link(name, depth=1)}</strong> : {_scorers_label(own_scorers, seed=(m.get('match_id'), name), depth=1)}")
        if opp_scorers:
            buteurs_bits.append(f"<strong>{_club_link(m['adversaire'], depth=1)}</strong> : {_scorers_label(opp_scorers, seed=(m.get('match_id'), m['adversaire']), depth=1)}")
        buteurs_html = "<br>".join(buteurs_bits) if buteurs_bits else "—"
        terrain_label = _TERRAIN_LABELS.get(m["terrain"], m["terrain"])
        resultat_label = _RESULTAT_LABELS.get(m["resultat"], m["resultat"])
        badge_class = _RESULTAT_BADGES.get(m["resultat"], "badge-finalist")
        comp_cell = f"<td>{m['competition']}</td>" if show_comp else ""
        return (
            f"<tr>{comp_cell}<td>{_club_link(m['adversaire'], depth=1)}</td><td>{terrain_label}</td>"
            f"<td>{_match_link(m.get('match_id'), str(m['score_pour']) + ' - ' + str(m['score_contre']))}</td>"   # v13.5.0 : score cliquable -> fiche du match
            f"<td><span class=\"badge {badge_class}\">{resultat_label}</span></td>"
            f"<td>{buteurs_html}</td></tr>"
        )

    # 11.1.0 : un tableau par compétition, dans un ordre fixe ; un bloc sans
    # match n'est pas affiché. Les matchs gardent leur ordre chronologique.
    grouped = {}
    for m in matches:
        grouped.setdefault(_match_block_key(m.get("competition")), []).append(m)

    blocks = []
    for key, title in _MATCH_BLOCKS:
        group = grouped.get(key)
        if not group:
            continue
        # La colonne "Compétition" n'a d'intérêt que si le libellé varie dans le bloc
        # (ex. "Ligue des Champions" / "... - Finale", nom de la supercoupe nationale).
        show_comp = len({m.get("competition") for m in group}) > 1 or key == "supercoupe_nat"
        head = ("<th>Compétition</th>" if show_comp else "") + "<th>Adversaire</th><th>Terrain</th><th>Score</th><th>Résultat</th><th>Buteurs</th>"
        blocks.append(
            f'<h3 style="margin:28px 0 6px;font-size:16px">{title} <span style="color:#9aa0ab;font-weight:400;font-size:13px">'
            f'({len(group)} match{"s" if len(group) > 1 else ""})</span></h3>'
            f'<table><tr>{head}</tr>{"".join(_row(m, show_comp) for m in group)}</table>'
        )

    return f"""
    <p>{len(matches)} match(s) disputé(s) cette saison, toutes compétitions confondues.</p>
    {"".join(blocks)}
    """


_EURO_ROUND_ORDER = [
    ("playoffs", "Tour de qualification"), ("seizieme", "Seizièmes de finale"),
    ("huitiemes", "Huitièmes de finale"), ("quarts", "Quarts de finale"),
    ("demi", "Demi-finales"),
]


def _team_competition_result_summary(name, detail, link_fn=None, depth=1):
    """Résumé du parcours de `name` (club ou nation) dans une compétition à
    élimination/poules au format `detail` (champion/finaliste/demi_finalistes
    + tours éventuels) — factorisé pour servir aussi bien aux coupes
    d'Europe (fiche club, cf. _club_euro_results) qu'aux compétitions de
    sélections (fiche nation, cf. _nation_intl_results).

    `link_fn` (optionnel) : fonction de lien (_club_link ou _nation_link)
    appliquée aux noms d'adversaires cités dans le résumé, pour que
    « bat X en finale » / « perdu face à X » / « éliminé ... par X » pointent
    vers la fiche de cet adversaire plutôt que de rester en texte brut."""
    link = (lambda n: link_fn(n, depth)) if link_fn else (lambda n: n)
    champion = detail.get("champion")
    finaliste = detail.get("finaliste")
    demis = detail.get("demi_finalistes") or []
    if champion == name:
        return f"Vainqueur (bat {link(finaliste)} en finale)"
    if finaliste == name:
        return f"Finaliste (perdu face à {link(champion)})"
    if name in demis:
        return "Demi-finaliste"
    last_seen, elim = None, None
    for rkey, rlabel in _EURO_ROUND_ORDER:
        for e in detail.get(rkey) or []:
            if e.get("winner") == name or e.get("loser") == name:
                last_seen = rlabel
            if e.get("loser") == name:
                elim = f"Éliminé en {rlabel.lower()} par {link(e['winner'])} ({e.get('score', '')})"
    if elim:
        return elim
    if last_seen:
        return f"Éliminé après les {last_seen.lower()}"
    for row in detail.get("league_phase") or []:
        if row.get("name") == name:
            return f"Phase de Ligue : {row['rank']}e place ({row['points']} pts)"
    for g in detail.get("groups") or []:
        for row in g.get("table") or []:
            if row.get("name") == name:
                return f"{g['name']} : {row['rank']}e place ({row['points']} pts)"
    return None


def _club_euro_results(name, context):
    """Résultats du club dans les 3 coupes d'Europe et la Supercoupe d'Europe
    cette saison, déduits de ucl_detail/uel_detail/uecl_detail/usc."""
    out = []
    for key, title in (("ucl", "UEFA Champions League"), ("uel", "UEFA Europa League"),
                        ("uecl", "UEFA Europa Conference League")):
        detail = context.get(f"{key}_detail")
        if not detail:
            continue
        summary = _team_competition_result_summary(name, detail, link_fn=_club_link, depth=1)
        if summary:
            out.append({"competition": title, "summary": summary})

    usc = context.get("usc")
    if usc:
        usc_champion, usc_finalist = usc
        if name == usc_champion:
            out.append({"competition": "Supercoupe d'Europe (UEFA Super Cup)",
                        "summary": f"Vainqueur (face à {_club_link(usc_finalist, depth=1)})"})
        elif name == usc_finalist:
            out.append({"competition": "Supercoupe d'Europe (UEFA Super Cup)",
                        "summary": f"Finaliste (face à {_club_link(usc_champion, depth=1)})"})
    return out


def _nation_intl_results(name, context):
    """Résultats de la sélection dans les compétitions internationales
    RÉELLEMENT disputées cette saison (Coupe du Monde, Euro, Copa América,
    CAN, Coupe d'Asie, Coupe d'Océanie, Ligue des Nations...), déduites de
    `national_competitions` (cf. nations.py::national()). La plupart des
    saisons, cette liste est vide : ces tournois ne se jouent pas tous les
    ans, ce qui reflète le vrai calendrier international."""
    out = []
    for comp in context.get("national_competitions") or []:
        summary = _team_competition_result_summary(name, comp, link_fn=_nation_link, depth=1)
        if summary:
            label = f"{comp.get('label', '')} {comp.get('annee', '')}".strip()
            out.append({"competition": label, "summary": summary})
    return out


def _nation_squad_html(name, player_list, context):
    """Sélection réaliste (~23 joueurs, cf. players.py::_select_national_squad)
    retenue pour cette nation cette saison, à partir des VRAIS joueurs
    suivis dans la simulation. Affiche les buts/passes marqués EN SÉLECTION
    (but_nat/dpas_nat), distincts des stats en club."""
    # Les joueurs de la sélection sont les objets Player eux-mêmes (cf.
    # players.py::player_saison), pas une liste de noms : un nom peut être
    # partagé par deux joueurs différents (notamment depuis les joueurs de
    # complément générés par _fill_national_pool_with_regens, tirés du même
    # pool de prénoms/noms que la nation), ce qui aurait pu faire apparaître
    # le mauvais joueur — ou les deux — sur la fiche.
    squad = list((context.get("nation_squads") or {}).get(name) or [])
    if not squad:
        return ""
    squad.sort(key=lambda p: (
        # v12.1.0 : tri selon le poste tenu EN SÉLECTION (poste temporaire compris) et la note de sélection
        _POST_ZONE_ORDER.index(national_post.nat_post(p).zn) if national_post.nat_post(p).zn in _POST_ZONE_ORDER else 99,
        -national_post.nat_note(p),
    ))
    _STATUS_BADGE_CLASS = {4: "status-indiscutable", 3: "status-titulaire",
                            2: "status-remplacant", 1: "status-rotation", 0: "status-reserve"}
    rows = "".join(
        # v11.7.0 : colonne N° (numéro de sélection)
        f"<tr><td data-value=\"{getattr(p, 'nat_number', None) or 0}\">{_number_cell(getattr(p, 'nat_number', None))}</td>"
        # v12.1.0 : poste de sélection (v12.1.2 : plus de mention « temp. » ni du malus dans l'affichage)
        f"<td>{national_post.nat_post(p).nom}</td><td>{_player_link(p.name, depth=1)}{_captain_badge(getattr(p, 'nat_captain_role', None))}</td><td>{_club_link(p.club, depth=1)}</td>"
        f"<td data-value=\"{p.age}\">{p.age}</td><td data-value=\"{p.valeur}\">{p.valeur}&nbsp;M€</td>"
        f"<td data-value=\"{getattr(p, 'but_nat', 0)}\">{getattr(p, 'but_nat', 0)}</td>"
        f"<td data-value=\"{getattr(p, 'dpas_nat', 0)}\">{getattr(p, 'dpas_nat', 0)}</td>"
        # v12.1.0 : note de sélection (malus du poste temporaire compris)
        # v13.0.12 : note sur 100 et statut (« Titulaire indiscutable ») chacun sur une seule ligne (white-space: nowrap)
        f"<td data-value=\"{national_post.nat_note(p)}\" style=\"white-space:nowrap\">{national_post.nat_note(p)}&nbsp;/&nbsp;100</td>"
        f"<td style=\"white-space:nowrap\" data-value=\"{getattr(p, 'nat_status', None) if getattr(p, 'nat_status', None) is not None else -1}\">"
        f"<span class=\"status-badge {_STATUS_BADGE_CLASS.get(getattr(p, 'nat_status', None), '')}\">"
        f"{playing_time.status_label(getattr(p, 'nat_status', None))}</span></td></tr>"
        for p in squad
    )
    return f"""
    <h2>Sélection ({len(squad)} joueurs)</h2>
    <div class="card">
      <table class="table-compact">
        <thead>
          <tr>
            <!-- v11.7.0 : colonne N° -->
            <th class="sortable" data-type="number" onclick="sortTable(this)">N°</th>
            <th class="sortable" data-type="string" onclick="sortTable(this)">Poste</th>
            <th class="sortable" data-type="string" onclick="sortTable(this)">Joueur</th>
            <th class="sortable" data-type="string" onclick="sortTable(this)">Club / sélection</th>
            <th class="sortable" data-type="number" onclick="sortTable(this)">Âge</th>
            <th class="sortable" data-type="number" onclick="sortTable(this)">Valeur</th>
            <th class="sortable" data-type="number" onclick="sortTable(this)">Buts (sél.)</th>
            <th class="sortable" data-type="number" onclick="sortTable(this)">Passes (sél.)</th>
            <th class="sortable" data-type="number" onclick="sortTable(this)">Note</th>
            <th class="sortable" data-type="number" onclick="sortTable(this)">Statut</th>
          </tr>
        </thead>
        <tbody>{rows}</tbody>
      </table>
      <div class="award-meta">
        Sélection réaliste (~23 joueurs format Coupe du Monde, meilleure note par poste parmi les
        joueurs suivis de cette nationalité) : seuls ces joueurs se partagent les buts et passes
        décisives de la sélection cette saison. Cliquez sur un en-tête de colonne pour trier.
      </div>
    </div>
    """


def _nation_all_matches_html(name, context):
    """Tous les matchs internationaux RÉELLEMENT joués par la sélection cette
    saison, avec le vrai score et les vrais buteurs (des deux équipes quand
    disponibles) — reconstruits à partir de nation_match_events (cf.
    players.py::_distribute_nation_matches).
    v13.6.2 : onglet « Calendrier » : même fonctionnement que celui des clubs (cf. _team_calendar_html)."""
    nation_match_events = context.get("nation_match_events") or {}
    return _team_calendar_html(name, context, nation_match_events, lambda n, depth=1: _nation_link(n, depth=depth))


# v13.6.2 : ---- Calendrier d'une sélection (A ou U21), même fonctionnement que _club_calendar_html ----
def _team_calendar_html(name, context, events, link_fn, comp_fn=None):
    """v13.6.2 : calendrier d'une sélection -- tous ses matchs de la saison classés par DATE (toutes compétitions confondues), avec
    les mois, les jours de repos (signalés quand ils sont <= 3), un encart de charge calendaire (sans effet moteur pour les sélections),
    le score cliquable vers la fiche du match et les buteurs des deux équipes.
    `events` = {équipe: [événements de match]} (nation_match_events ou _u21n_context_events) ; `link_fn(nom, depth)` = lien de la
    sélection (senior ou U21) ; `comp_fn(match)` = cellule compétition (facultatif)."""
    matches = (events or {}).get(name)
    if not matches:
        return ""
    cal = _calendar_of(context)
    ordered = sorted(matches, key=lambda m: calendar_season.sort_key(cal, m.get("match_id")))
    rest, _prev = {}, None
    for _m in ordered:
        _iso = calendar_season.date_of(cal, _m.get("match_id"))
        _d = calendar_load._day(_iso) if _iso else None
        if _d and _prev:
            rest[_m.get("match_id")] = (_d - _prev).days
        if _d:
            _prev = _d
    load_html = _club_load_html(calendar_load.row(ordered, lambda mid: calendar_season.date_of(cal, mid)), effects=False)

    def _row(m):
        own_scorers = m.get("scorers") or []
        opp_scorers = _match_scorers_lookup(events, m["adversaire"], m.get("match_id"))
        bits = []
        if own_scorers:
            bits.append(f"<strong>{link_fn(name, depth=1)}</strong> : {_scorers_label(own_scorers, seed=(m.get('match_id'), name), depth=1)}")
        if opp_scorers:
            bits.append(f"<strong>{link_fn(m['adversaire'], depth=1)}</strong> : {_scorers_label(opp_scorers, seed=(m.get('match_id'), m['adversaire']), depth=1)}")
        badge_class = _RESULTAT_BADGES.get(m["resultat"], "badge-finalist")
        iso = calendar_season.date_of(cal, m.get("match_id"))
        _r = rest.get(m.get("match_id"))
        _rest_txt = f' <small class="muted">· {_r} j de repos</small>' if (_r is not None and _r <= 3) else ""
        comp_cell = comp_fn(m) if comp_fn else _esc(_cal_comp_label(m))
        return (f'<tr id="m{m.get("match_id")}"><td>{calendar_season.fmt_date(iso)}{_rest_txt}</td><td>{comp_cell}</td>'
                f"<td>{link_fn(m['adversaire'], depth=1)}</td><td>{_TERRAIN_LABELS.get(m['terrain'], m['terrain'])}</td>"
                f"<td>{_match_link(m.get('match_id'), str(m['score_pour']) + ' - ' + str(m['score_contre']))}</td>"
                f"<td><span class=\"badge {badge_class}\">{_RESULTAT_LABELS.get(m['resultat'], m['resultat'])}</span></td>"
                f"<td>{'<br>'.join(bits) if bits else '—'}</td></tr>")

    dated = [d for d in (calendar_season.date_of(cal, m.get("match_id")) for m in ordered) if d]
    first, last = (dated[0], dated[-1]) if dated else (None, None)
    rows, month = [], None
    for m in ordered:
        iso = calendar_season.date_of(cal, m.get("match_id"))
        if iso:
            ym = iso[:7]
            if ym != month:
                month = ym
                y, mo = ym.split("-")
                rows.append(f'<tr style="{_CAL_MONTH_STYLE}"><td colspan="7">{calendar_season.MOIS[int(mo) - 1].capitalize()} {y}</td></tr>')
        rows.append(_row(m))
    span = f" du {calendar_season.fmt_date(first)} au {calendar_season.fmt_date(last)}" if first else ""
    v = sum(1 for m in ordered if m["resultat"] == "victoire")
    n = sum(1 for m in ordered if m["resultat"] == "nul")
    d = sum(1 for m in ordered if m["resultat"] == "defaite")
    head = "<th>Date</th><th>Compétition</th><th>Adversaire</th><th>Terrain</th><th>Score</th><th>Résultat</th><th>Buteurs</th>"
    return (load_html + f"<p>{len(ordered)} match(s) disputé(s){span} : {v} victoire(s), {n} nul(s), {d} défaite(s).</p>"
            f'<table><tr>{head}</tr>{"".join(rows)}</table>')


# Intitulés (sans le suffixe "(sélection)", superflu sur la fiche nation
# elle-même) des compétitions continentales de sélections, par continent —
# même répartition que _CONTINENT_INTL_TROPHIES (utilisée, elle, sur la
# fiche joueur) mais réutilisée ici pour le palmarès carrière de la nation.
_NATION_CONTINENT_TROPHIES = {
    "Europe": [("euro", "Euro"), ("nation_league", "Ligue des Nations")],
    "Afrique": [("can", "Coupe d'Afrique des Nations (CAN)")],
    "Asie": [("coupe_asie", "Coupe d'Asie des Nations")],
    "Océanie": [("coupe_oceanie", "Coupe d'Océanie des Nations")],
    "Amérique du Nord": [("copa_america", "Copa América")],
    "Amérique du Sud": [("copa_america", "Copa América")],
}


# ---------------------------------------------------------------------------
# 11.2.0 : fiche nation répartie sur 6 pages, comme la fiche club (cf.
# _CLUB_TABS / _club_tab_bar_html) : Aperçu (nations/), Effectif, Matchs de la
# Saison, Palmarès, Record et Autres équipes (futures sélections U21). Sans les
# onglets Transferts et Finances, qui n'ont pas de sens pour une sélection.
# ---------------------------------------------------------------------------
def _nation_palmares_html(nation_obj):
    """11.2.0 : onglet Palmarès -- trophées de la sélection sur toute l'histoire
    simulée, directement à partir de l'objet Nation (self.wc/.euro/.can/...
    accumulés saison après saison par nations.py::national(), cf.
    match.py::Nation). Les classements internes (Top 5...) sont passés dans
    l'onglet Record (cf. _nation_classements_html), comme pour les clubs."""
    if nation_obj is None:
        return """
    <h2>Palmarès</h2>
    <div class="card">Palmarès indisponible pour cette sélection.</div>
    """
    total = nation_obj.get_trophies()
    summary_rows = [("Coupe du Monde", nation_obj.wc)]
    summary_rows += [
        (label, getattr(nation_obj, key, 0))
        for key, label in _NATION_CONTINENT_TROPHIES.get(nation_obj.cont, [])
    ]
    summary_html = "".join(
        f"<tr><td>{label}</td><td>{count}</td></tr>" for label, count in summary_rows if count
    )
    return f"""
    <h2>Palmarès (toute l'histoire de la sélection)</h2>
    <div class="card">
      <div class="award-title">Total</div>
      <div class="award-name">{total} trophée{'s' if total > 1 else ''}</div>
      {f"<table>{summary_html}</table>" if summary_html else "<div>Aucun trophée remporté à ce jour.</div>"}
    </div>
    """


def _nation_competitions_bilan_html(name, contexts):
    """11.2.0 : bilan par compétition de sélections (Coupe du Monde, Euro...) :
    participations, titres, finales perdues, demi-finales et meilleur résultat,
    sur toutes les saisons suivies (cf. _team_competition_result_summary pour
    le test de participation)."""
    stats = {}   # label -> compteurs, dans l'ordre de première apparition
    for ctx in contexts or []:
        for comp in ctx.get("national_competitions") or []:
            if _team_competition_result_summary(name, comp) is None:
                continue
            s = stats.setdefault(comp.get("label", "?"),
                                 {"part": 0, "titres": 0, "finales": 0, "demis": 0})
            s["part"] += 1
            if comp.get("champion") == name:
                s["titres"] += 1
            elif comp.get("finaliste") == name:
                s["finales"] += 1
            elif name in (comp.get("demi_finalistes") or []):
                s["demis"] += 1
    if not stats:
        return ""
    rows = ""
    for label, s in stats.items():
        if s["titres"]:
            best = '<span class="badge badge-champion">Vainqueur</span>'
        elif s["finales"]:
            best = '<span class="badge badge-finalist">Finaliste</span>'
        elif s["demis"]:
            best = "Demi-finaliste"
        else:
            best = "Participation"
        rows += (f"<tr><td>{label}</td><td>{s['part']}</td><td>{s['titres']}</td>"
                 f"<td>{s['finales']}</td><td>{s['demis']}</td><td>{best}</td></tr>")
    return f"""
    <h2>Bilan par compétition</h2>
    <div class="card">
      <table><tr><th>Compétition</th><th>Participations</th><th>Titres</th>
      <th>Finales perdues</th><th>Demi-finales</th><th>Meilleur résultat</th></tr>{rows}</table>
    </div>
    """


def _nation_history_html(name, contexts):
    """11.2.0 : « Historique des saisons » de la sélection (onglet Palmarès, même
    esprit que _club_rank_history_html) : pour chaque saison suivie, bilan des
    matchs (V/N/D, buts), rang au classement des sélections quand elle est dans
    le top 10, tournois disputés avec le parcours, et titres. Saison la plus
    récente d'abord. `contexts` = contextes des saisons déjà jouées, saison
    courante incluse."""
    dash = '<span style="color:#9aa0ab">&mdash;</span>'
    body = []
    for ctx in contexts or []:
        label = ctx.get("season_label") or "?"
        s = nation_history.season_summary(ctx, name)
        comps, titles = [], []
        for comp in ctx.get("national_competitions") or []:
            summary = _team_competition_result_summary(name, comp, link_fn=_nation_link, depth=1)
            if not summary:
                continue
            tag = f"{comp.get('label', '')} {comp.get('annee', '')}".strip()
            comps.append(f'<span style="color:#9aa0ab">{tag}</span> : {summary}')
            if comp.get("champion") == name:
                titles.append(f'<span class="badge badge-champion">{comp.get("label", "")}</span>')
        if not s and not comps:
            continue
        if s and s["played"]:
            bilan = f'{s["played"]} <span style="color:#9aa0ab">({s["wins"]}V {s["draws"]}N {s["losses"]}D)</span>'
            buts = f'{s["gf"]} - {s["ga"]}'
        else:
            bilan, buts = dash, dash
        rank = f'{_ordinal_fr(s["rank"])}' if s and s.get("rank") else dash
        body.append(
            f'<tr><td>{label}</td><td data-value="{s["played"] if s else 0}">{bilan}</td><td>{buts}</td>'
            f'<td>{rank}</td><td>{"<br>".join(comps) or dash}</td><td>{" ".join(titles) or dash}</td></tr>')
    if not body:
        return """
    <h2>Historique des saisons</h2>
    <div class="card">Aucun match de sélection enregistré pour le moment.</div>
    """
    return f"""
    <h2>Historique des saisons</h2>
    <div class="card">
      <table><tr><th>Saison</th><th>Matchs</th><th>Buts (p - c)</th><th>Classement</th>
      <th>Tournois disputés</th><th>Titres</th></tr>{"".join(reversed(body))}</table>
      <div class="award-meta">Classement : rang parmi les 10 meilleures sélections de la saison (non renseigné hors top 10).</div>
    </div>
    """


# 11.2.4 : regroupe des sous-blocs de l'onglet Record dans un gros bloc titré
# (Bloc Résultats / Bloc Joueurs), commun aux fiches club et nation.
def _record_bloc_html(titre, blocks, css_class=""):
    """Gros bloc de l'onglet Record : titre + sous-blocs non vides espacés.
    Renvoie "" si tous les sous-blocs sont vides (le bloc n'est alors pas affiché)."""
    inner = "".join(f'<div style="margin-bottom:44px">{b}</div>' for b in blocks if b)
    if not inner:
        return ""
    return f'<div class="record-bloc {css_class}"><h2 class="record-bloc-title">{titre}</h2>{inner}</div>'


def _bilan_html(t, titre):
    """11.2.1 : bloc « Bilan » (matchs, V/N/D, buts, % victoires) -- placé EN
    HAUT de l'onglet Record des fiches nation et club. `t` = résultat de
    nation_history.all_time_summary ; vide si aucun match."""
    if not t:
        return ""
    pct = round(100 * t["wins"] / t["played"])
    diff = t["gf"] - t["ga"]
    return f"""
    <h3>{titre}</h3>
    <div class="card">
      <table>
        <tr><th>Matchs</th><th>Victoires</th><th>Nuls</th><th>Défaites</th><th>Buts pour</th><th>Buts contre</th><th>Diff.</th><th>% victoires</th></tr>
        <tr><td>{t['played']}</td><td>{t['wins']}</td><td>{t['draws']}</td><td>{t['losses']}</td>
        <td>{t['gf']}</td><td>{t['ga']}</td><td>{'+' if diff > 0 else ''}{diff}</td><td>{pct} %</td></tr>
      </table>
      <div class="award-meta">Toutes compétitions confondues, sur les saisons suivies.</div>
    </div>
    """


# 11.2.6 : Top 3 Adversaires Favoris / Victimes Préférées / Bêtes Noires (Bloc Résultats
# de l'onglet Record des fiches club et nation), cf. nation_history.opponent_rankings.
_OPPONENT_TOPS = (
    ("favoris", "Top 3 Adversaires Favoris", "Les adversaires les plus affrontés.", "played"),
    ("victimes", "Top 3 Victimes Préférées", "Les adversaires les plus souvent vaincus.", "wins"),
    ("betes_noires", "Top 3 Bêtes Noires", "Les adversaires qui ont le plus souvent battu l'équipe.", "losses"),
)


def _opponents_tops_html(rankings, link_fn=None, depth=1):
    """Liste de 3 blocs HTML (un par classement, "" si vide) : rang, adversaire,
    matchs, V/N/D et buts. La colonne qui sert au classement est en gras.
    `link_fn` : _club_link (défaut) ou _nation_link."""
    if not rankings:
        return []
    link = link_fn or _club_link
    out = []
    for key, titre, meta, col in _OPPONENT_TOPS:
        entries = rankings.get(key) or []
        if not entries:
            out.append("")
            continue
        def cell(o, c):
            return f"<b>{o[c]}</b>" if c == col else str(o[c])
        rows = "".join(
            f"<tr><td>{rank}</td><td>{link(o['adversaire'], depth=depth)}</td>"
            f"<td>{cell(o, 'played')}</td><td>{cell(o, 'wins')}</td><td>{o['draws']}</td><td>{cell(o, 'losses')}</td>"
            f"<td>{o['gf']} - {o['ga']}</td></tr>"
            for rank, o in enumerate(entries, start=1)
        )
        out.append(f"""
    <h3>{titre}</h3>
    <div class="card">
      <table>
        <tr><th>#</th><th>Adversaire</th><th>Matchs</th><th>V</th><th>N</th><th>D</th><th>Buts (pour - contre)</th></tr>
        {rows}
      </table>
      <div class="award-meta">{meta} Toutes compétitions confondues, sur les saisons suivies.</div>
    </div>
    """)
    return out


def _nation_alltime_html(contexts, name):
    """11.2.0 : « Bilan de la sélection » (cf. _bilan_html)."""
    return _bilan_html(nation_history.all_time_summary(contexts, name), "Bilan de la sélection")


def _nation_season_records_html(contexts, name):
    """11.2.0 : « Records de saison » de la sélection (onglet Record) : plus de
    victoires, meilleure attaque, meilleure défense (saisons d'au moins 5
    matchs) et meilleur rang au classement des sélections (top 10)."""
    rec = nation_history.season_records(contexts, name)
    rows = []
    for libelle, key, unite in (("Meilleure saison en victoires", "best_wins", "victoire(s)"),
                                ("Meilleure attaque", "best_attack", "buts marqués"),
                                ("Meilleure défense", "best_defense", "buts encaissés")):
        r = rec.get(key)
        if r:
            rows.append(f"<tr><td>{libelle}</td><td><b>{r['value']}</b> {unite}"
                        f"<span class=\"award-meta\"> en {r['played']} matchs</span></td>"
                        f"<td>{_seasons_label(r['seasons'])}</td></tr>")
    r = rec.get("best_rank")
    if r:
        rows.append(f"<tr><td>Meilleur classement mondial (top 10)</td><td><b>{_ordinal_fr(r['value'])}</b></td>"
                    f"<td>{_seasons_label(r['seasons'])}</td></tr>")
    if not rows:
        return ""
    return f"""
    <h3>Records de saison</h3>
    <div class="card">
      <table><tr><th>Record</th><th>Valeur</th><th>Saison(s)</th></tr>{"".join(rows)}</table>
    </div>
    """


def _nation_classements_html(nation_obj, name, contexts, top_scorers_registre=None, top_passers_registre=None,
                             top_matchs_registre=None, top_captains_registre=None, top_trophies_registre=None,
                             age_records_registre=None, fast_goals_registre=None,
                             far_goals_registre=None):   # v13.5.5 : + fast_goals_registre ; v13.5.11 : + far_goals_registre
    """11.2.0 : onglet Record de la fiche nation, même organisation que
    _club_classements_html : records collectifs (plus large victoire/défaite,
    séries, cf. match.py::RecordsClub), bilan, records de saison, puis Top 5
    buteurs / passeurs / matchs / capitanat / trophées et records d'âge de la
    sélection (anciennement dans le bloc Palmarès). Chaque bloc est espacé
    comme sur la fiche club."""
    nom = nation_obj.nom if nation_obj is not None else name
    label = "de la sélection"
    # 11.2.4 : onglet Record découpé en 2 gros blocs :
    #   - Bloc Résultats : bilan, records collectifs (victoire/défaite, séries), records de saison ;
    #   - Bloc Joueurs   : Top 5 (buteurs, passeurs, matchs, capitanat, trophées) et records d'âge.
    bloc_resultats = _record_bloc_html("📊 Résultats", [
        _nation_alltime_html(contexts, nom),   # 11.2.1 : Bilan de la sélection
        _records_club_html(nation_history.match_records(contexts, nom), link_fn=_nation_link,
                           titre="Records de la sélection",
                           far_record=(lambda e: e.record() if e else None)(far_goals.get_far_goals(far_goals_registre, nom))),   # v13.5.11
        _nation_season_records_html(contexts, nom),
        # 11.2.6 : Top 3 Adversaires Favoris / Victimes Préférées / Bêtes Noires
        *_opponents_tops_html(nation_history.opponent_rankings(contexts, nom), link_fn=_nation_link),
    ], "bloc-resultats")
    bloc_joueurs = _record_bloc_html("👤 Joueurs", [
        _top_5_scorers_html(get_top_buteurs(top_scorers_registre, nom), entity_label=label),
        _top_5_passers_html(get_top_passeurs(top_passers_registre, nom), entity_label=label),
        # v13.5.5 : Top 5 des buts les plus rapides de la sélection A
        _top_5_fast_goals_html(fast_goals.get_fast_goals(fast_goals_registre, nom), entity_label=label, team_link_fn=_nation_link),
        # v13.5.11 : Top 5 des buts les plus lointains de la sélection A
        _top_5_far_goals_html(far_goals.get_far_goals(far_goals_registre, nom), entity_label=label, team_link_fn=_nation_link),
        _top_5_matchs_html(get_top_matchs(top_matchs_registre, nom), entity_label=label),
        _top_5_captains_html(get_top_capitanat(top_captains_registre, nom), entity_label=label),
        _top_5_trophies_html(get_top_trophees(top_trophies_registre, nom), entity_label=label),
        _records_age_html(get_records_age(age_records_registre, nom), entity_label=label),
    ], "bloc-joueurs")
    return bloc_resultats + bloc_joueurs


def _nation_rank_info(name, context):
    """11.2.0 : (rang mondial, rang dans le continent, nb de sélections) d'après
    le niveau (nv) des sélections de la saison ; (None, None, 0) si inconnu.
    Tri stable : identique à l'ordre de nation_list quand celle-ci est déjà
    triée par niveau (cf. top_nations dans run_simulation.py)."""
    nl = sorted(list(context.get("nation_list") or []), key=lambda n: -n.nv)
    me = next((n for n in nl if n.nom == name), None)
    if me is None:
        return None, None, len(nl)
    monde = nl.index(me) + 1
    cont = [n for n in nl if n.cont == me.cont]
    return monde, cont.index(me) + 1, len(nl)


def _squad_stats_card_html(squad, goals_attr, scorer_label):
    """11.2.1 : encart de synthèse d'un effectif (onglet Effectif des fiches club
    ET nation, présentation des encarts de l'onglet « Autres équipes ») : taille,
    note moyenne, âge moyen, valeur, meilleur joueur et meilleur buteur de la
    saison. `goals_attr` = \"but\" (club) ou \"but_nat\" (sélection)."""
    if not squad:
        return ""
    avg_note = sum(p.note for p in squad) / len(squad)
    avg_age = sum(p.age for p in squad) / len(squad)
    valeur = round(sum(p.valeur for p in squad), 2)   # v12.4.1 : arrondi 0.00
    best = max(squad, key=lambda p: p.note)
    scorer = max(squad, key=lambda p: getattr(p, goals_attr, 0))
    n_but = getattr(scorer, goals_attr, 0)
    scorer_html = ""
    if n_but > 0:
        scorer_html = (f'<div style="grid-column: 1 / -1"><span>{scorer_label}</span>'
                       f'{_player_link(scorer.name, depth=1)} <small>({n_but} but{"s" if n_but > 1 else ""})</small></div>')
    return f"""
    <div class="team-card" style="max-width:560px;margin-bottom:22px">
      <div class="team-stats" style="margin-top:0">
        <div><span>Joueurs</span>{len(squad)}</div>
        <div><span>Note moyenne</span>{avg_note:.1f} / 100</div>
        <div><span>Âge moyen</span>{avg_age:.1f} ans</div>
        <div><span>Valeur</span>{valeur:.2f}&nbsp;M€</div>  <!-- v12.4.1 : 0.00 -->
        <div style="grid-column: 1 / -1"><span>Meilleur joueur</span>{_player_link(best.name, depth=1)} <small>({best.post.abrv}, {best.note})</small></div>
        {scorer_html}
      </div>
    </div>
    """


def _nation_squad_stats_html(name, context):
    """11.2.0 : encart de synthèse de la sélection retenue (cf. _squad_stats_card_html)."""
    squad = list((context.get("nation_squads") or {}).get(name) or [])
    return _squad_stats_card_html(squad, "but_nat", "Meilleur buteur de la saison (sél.)")


def _nation_shell_html(name, season_label, back_href, tab, subtitle, body, page_title, with_sort=False):
    """11.2.0 : squelette commun aux 6 pages de la fiche nation (même structure
    que les pages de la fiche club) : lien retour, titre, sous-titre, barre
    d'onglets (cf. _nation_tab_bar_html) puis contenu."""
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{page_title}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">{subtitle}</div>
  {_nation_tab_bar_html(name, tab)}
  {body}
  <footer>ProFootball2026 — fiche nation</footer>
</div>
{_SORT_JS if with_sort else ""}
</body>
</html>
"""


def _nation_effectif_page_html(name, season_label, context, player_list, back_href):
    """11.2.0 : page dédiée nation_effectif/<slug>.html -- sélection retenue
    cette saison (cf. _nation_squad_html) précédée d'un encart de synthèse."""
    squad_html = _nation_squad_html(name, player_list, context)
    if squad_html:
        body = _nation_squad_stats_html(name, context) + squad_html
    else:
        body = '<div class="card">Aucune sélection retenue pour cette nation cette saison.</div>'
    return _nation_shell_html(name, season_label, back_href, "nation_effectif",
                              f"Effectif — Saison {season_label}", body,
                              f"Effectif — {name} — Saison {season_label}", with_sort=True)


def _nation_matches_page_html(name, season_label, context, back_href):
    """11.2.0 : page dédiée nation_matchs/<slug>.html -- tous les matchs
    internationaux disputés par la sélection cette saison (cf.
    _nation_all_matches_html)."""
    all_matches_section = _nation_all_matches_html(name, context)
    if all_matches_section:
        body = f'<div class="card">{all_matches_section}</div>'
    else:
        body = '<div class="card">Aucun match enregistré pour cette sélection cette saison.</div>'
    return _nation_shell_html(name, season_label, back_href, "nation_matchs",
                              # v13.6.2 : onglet « Calendrier »
                              f"Calendrier de la saison {season_label}", body,
                              f"Calendrier — {name} — Saison {season_label}")


def _nation_palmares_page_html(name, season_label, context, back_href, contexts=None):
    """11.2.0 : page dédiée nation_palmares/<slug>.html -- trophées, bilan par
    compétition et historique des saisons de la sélection."""
    nation_obj = next((n for n in (context.get("nation_list") or []) if n.nom == name), None)
    body = (_nation_palmares_html(nation_obj)
            + _nation_competitions_bilan_html(name, contexts)
            + _nation_history_html(name, contexts))
    return _nation_shell_html(name, season_label, back_href, "nation_palmares",
                              "Palmarès", body, f"Palmarès — {name}")


def _nation_records_page_html(name, season_label, context, back_href, contexts=None):
    """11.2.0 : page dédiée nation_records/<slug>.html (onglet « Record ») --
    records collectifs, bilan, records de saison, Top 5 et records d'âge."""
    nation_obj = next((n for n in (context.get("nation_list") or []) if n.nom == name), None)
    body = _nation_classements_html(
        nation_obj, name, contexts,
        context.get("nation_top_scorers"), context.get("nation_top_passers"),
        context.get("nation_top_matchs"), context.get("nation_top_captains"),
        context.get("nation_top_trophies"), context.get("nation_age_records"),
        fast_goals_registre=context.get("nation_fast_goals"),   # v13.5.5
        far_goals_registre=context.get("nation_far_goals"),   # v13.5.11
    )
    if not body:
        body = '<div class="card">Aucun record enregistré pour cette sélection pour le moment.</div>'
    return _nation_shell_html(name, season_label, back_href, "nation_records",
                              "Record", body, f"Record — {name}")


def _nation_team_card_html(name, context, letter="A", current=True):
    """11.2.0 : encart de présentation de l'équipe A de la sélection (onglet
    « Autres équipes », même présentation que _team_card_html des clubs)."""
    nation_obj = next((n for n in (context.get("nation_list") or []) if n.nom == name), None)
    monde, cont_rank, total = _nation_rank_info(name, context)
    if nation_obj is None:
        stats = '<div style="grid-column: 1 / -1">Informations indisponibles.</div>'
        comp = ""
    else:
        comp = f"{nation_obj.cont}" + (f" — {_ordinal_fr(monde)} / {total} au classement mondial" if monde else "")
        coach = _nation_coach(name)
        coach_html = _coach_link(coach.name, depth=1) if coach is not None else "—"
        squad = list((context.get("nation_squads") or {}).get(name) or [])
        stats = f"""
        <div><span>Niveau</span>{nation_obj.nv}</div>
        <div><span>Joueurs retenus</span>{len(squad) if squad else "—"}</div>
        <div><span>Trophées</span>{nation_obj.get_trophies()}</div>
        <div><span>Sélectionneur</span>{coach_html}</div>"""
    return f"""
    <div class="team-card{' current' if current else ''}">
      <div class="team-head">
        <div class="team-letter">{letter}</div>
        <div>
          <div class="team-name">{name}</div>
          <div class="team-role">Équipe nationale A{' — fiche actuelle' if current else ''}</div>
        </div>
      </div>
      <div class="team-comp">{comp}</div>
      <div class="team-stats">{stats}</div>
    </div>"""


# v12.6.0 : ---- sélections nationales U21 (cf. u21_nations.py) ----
_U21N_RESULT_RANK = {"Vainqueur": 0, "Finaliste": 1, "Demi-finaliste": 2, "Quarts de finale": 3, "Huitièmes de finale": 4}


def _u21n_summary_for(context, season_label):
    # v12.6.0
    for _s in reversed(context.get("u21_nation_history") or []):
        if _s.get("season") == season_label:
            return _s
    return None


def _u21n_team_card_html(name, context):
    """v12.6.0 : encart de présentation de la sélection U21 (onglet « Autres équipes » de la fiche nation)."""
    book = (context.get("u21_nation_book") or {}).get(name)
    nation_obj = next((n for n in (context.get("nation_list") or []) if n.nom == name), None)
    if not book or nation_obj is None:
        return f"""
    <div class="team-card" style="border-style:dashed;opacity:.75" id="u21">
      <div class="team-head"><div class="team-letter">U21</div>
        <div><div class="team-name">Sélection espoirs (U21)</div><div class="team-role">Aucune compétition disputée pour l'instant</div></div>
      </div>
      <div class="team-comp">La sélection U21 jouera ses premières compétitions lors du prochain cycle.</div>
    </div>"""
    titles = sum(len(v) for v in book["titles"].values())
    w, d, l = book["w"], book["d"], book["l"]
    return f"""
    <div class="team-card" id="u21">
      <div class="team-head">
        <div class="team-letter">U21</div>
        <div>
          <div class="team-name">{_esc(name)} U21</div>
          <div class="team-role">Sélection espoirs — même niveau que la sélection A</div>
          {f'<div class="team-role"><a href="../u21_nation/{_nation_slug(name)}.html">Voir la fiche de la sélection U21 &rarr;</a></div>' if _U21_FICHES_ON else ""}
        </div>
      </div>
      <div class="team-comp">{_esc(nation_obj.cont)}</div>
      <div class="team-stats">
        <div><span>Niveau (coef. nation)</span>{nation_obj.nv}</div>
        <div><span>Titres U21</span>{titles}</div>
        <div><span>Matchs</span>{book["matches"]}</div>
        <div><span>Bilan V-N-D</span>{w}-{d}-{l}</div>
      </div>
    </div>"""


def _u21n_records_html(name, context):
    """v12.6.0 : records PROPRES à la sélection U21 : bilan, titres, finales, plus large victoire / défaite, historique des
    compétitions, meilleurs buteurs / passeurs / joueurs les plus capés (tous temps, U21)."""
    book = (context.get("u21_nation_book") or {}).get(name)
    if not book:
        return ""
    labels = {k: v["label"] for k, v in u21_nations.COMPETITIONS.items()}
    gd = book["gf"] - book["ga"]
    bilan = f"""<div class="card"><div class="award-title">Bilan de la sélection U21 (tous temps)</div>
      <table><tr><th>Matchs</th><th>V</th><th>N</th><th>D</th><th>Buts pour</th><th>Buts contre</th><th>Diff.</th></tr>
      <tr><td>{book["matches"]}</td><td>{book["w"]}</td><td>{book["d"]}</td><td>{book["l"]}</td><td>{book["gf"]}</td><td>{book["ga"]}</td><td>{gd:+d}</td></tr></table>"""
    for lbl, rec in (("Plus large victoire", book.get("best_win")), ("Plus lourde défaite", book.get("worst_loss"))):
        if rec:
            bilan += (f'<div class="match-note">{lbl} : {rec["score"]} contre {_esc(rec["adversaire"])} '
                      f'({_esc(rec["competition"])}, {rec["saison"]})</div>')
    bilan += "</div>"
    rows = ""
    for key, spec in u21_nations.COMPETITIONS.items():
        t, f = book["titles"].get(key, []), book["finals"].get(key, [])
        parts = [h for h in book["history"] if h.get("key") == key]
        if t or f or parts:
            rows += (f'<tr><td>{_esc(spec["label"])}</td><td>{len(t)}</td><td>{len(f)}</td><td>{len(parts)}</td>'
                     f'<td>{", ".join(t) if t else "—"}</td></tr>')
    titles_tbl = (f'<div class="card"><div class="award-title">Palmarès U21 par compétition</div><table><tr><th>Compétition</th>'
                  f'<th>Titres</th><th>Finales perdues</th><th>Phases finales</th><th>Saisons des titres</th></tr>{rows}</table></div>'
                  if rows else "")
    hist_rows = "".join(
        f'<tr><td>{h["saison"]}</td><td>{_esc(h["competition"])}</td><td>{h["resultat"]}</td></tr>'
        for h in reversed(book["history"][-25:]))
    hist = (f'<div class="card"><div class="award-title">Historique des phases finales</div><table><tr><th>Saison</th><th>Compétition</th>'
            f'<th>Résultat</th></tr>{hist_rows}</table></div>' if hist_rows else "")

    def _top(dct, title, unit):
        items = sorted(dct.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
        if not items:
            return ""
        rws = "".join(f'<tr><td>{i}</td><td>{_player_link(n, depth=1)}</td><td>{v}</td></tr>' for i, (n, v) in enumerate(items, start=1))
        return (f'<div class="card"><div class="award-title">{title}</div><table><tr><th>#</th><th>Joueur</th><th>{unit}</th></tr>'
                f'{rws}</table></div>')
    tops = (_top(book["scorers"], "Meilleurs buteurs U21 (tous temps)", "Buts")
            + _top(book["assists"], "Meilleurs passeurs U21 (tous temps)", "Passes")
            + _top(book["caps"], "Joueurs les plus utilisés en U21", "Matchs"))
    return (f'<h2>Sélection U21 — records</h2>{bilan}{titles_tbl}{hist}<div class="grid-2">{tops}</div>'
            f'<div class="match-note">Records séparés de la sélection A. Les statistiques ne concernent que les joueurs suivis '
            f'par le jeu ; la sélection U21 utilise le même coefficient de niveau que la sélection A.</div>')


# v12.15.2 : ---- HISTORIQUE DES PASSAGES U21 / SÉLECTION A (refonte de la v12.15.0) ----
# Joueurs de la nation passés par la sélection U21 ET la sélection A : pour chacun, ses « passages » dans l'ordre chronologique
# (U21 -> A -> éventuel retour en U21...), avec les saisons et les stats de chaque passage. Les stats sont stockées à part
# (cf. v12.6.5) : U21 = p.u21n_log, A = season_history (matchs_joues_selection / buts_selection / passes_selection).
_BASCULE_CACHE = {"key": None, "by_nation": {}}


def _short_season(s):
    # v12.15.2 : « 2026/2027 » -> « 2026/27 »
    s = str(s)
    return f"{s[:5]}{s[7:]}" if len(s) == 9 and s[4] == "/" else s


def _bascule_rows(players, season_label):
    # v12.15.2 : {nation: [{"name", "post", "spells": [{"team": "U21"|"A", "first", "last", "m", "b", "d"}], "last"}]}, mis en cache
    key = (season_label, len(players or []))
    if _BASCULE_CACHE["key"] == key:
        return _BASCULE_CACHE["by_nation"]
    by_nation = {}
    for p in players or []:
        logs = getattr(p, "u21n_log", None)
        nat = getattr(getattr(p, "nat", None), "nom", None)
        if not logs or not nat:
            continue
        per_season = {}   # saison -> {"U21": [m, b, d], "A": [m, b, d]}
        for e in logs:
            if e.get("equipe") == f"{nat} U21" and (e.get("matchs", 0) or 0) > 0 and e.get("saison"):
                t = per_season.setdefault(e["saison"], {}).setdefault("U21", [0, 0, 0])
                t[0] += e.get("matchs", 0) or 0
                t[1] += e.get("buts", 0) or 0
                t[2] += e.get("dpas", 0) or 0
        has_u21 = bool(per_season)
        for h in getattr(p, "season_history", None) or []:
            if (h.get("matchs_joues_selection") or 0) > 0 and h.get("saison"):
                t = per_season.setdefault(h["saison"], {}).setdefault("A", [0, 0, 0])
                t[0] += h.get("matchs_joues_selection") or 0
                t[1] += h.get("buts_selection") or 0
                t[2] += h.get("passes_selection") or 0
        if not has_u21 or not any("A" in v for v in per_season.values()):
            continue
        spells = []
        for saison in sorted(per_season):
            for team in ("U21", "A"):
                st = per_season[saison].get(team)
                if st is None:
                    continue
                if spells and spells[-1]["team"] == team:   # saison consécutive dans la même équipe : même passage
                    sp = spells[-1]
                    sp["last"] = saison
                    sp["m"] += st[0]; sp["b"] += st[1]; sp["d"] += st[2]
                else:
                    spells.append({"team": team, "first": saison, "last": saison, "m": st[0], "b": st[1], "d": st[2]})
        by_nation.setdefault(nat, []).append({
            "name": p.name, "post": getattr(getattr(p, "post", None), "abrv", ""),
            "spells": spells, "last": spells[-1]["last"],
        })
    for rows in by_nation.values():
        rows.sort(key=lambda r: (r["last"], r["name"]), reverse=False)
        rows.reverse()   # passages les plus récents en premier
    _BASCULE_CACHE["key"], _BASCULE_CACHE["by_nation"] = key, by_nation
    return by_nation


def _u21_vs_a_html(name, context, players, season_label):
    """v12.15.2 : bloc « Joueurs passés par la U21 et la sélection A » de l'onglet « Autres équipes » : historique des passages de
    chaque joueur (années, retours éventuels en U21) et statistiques de chaque passage. Même présentation que l'onglet Record."""
    rows = _bascule_rows(players, season_label).get(name) or []
    if not rows:
        return ""   # rien à afficher : pas de bloc vide
    body = ""
    for r in rows:
        lines = []
        for sp in r["spells"]:
            years = _short_season(sp["first"]) if sp["first"] == sp["last"] else f'{_short_season(sp["first"])} – {_short_season(sp["last"])}'
            css = "badge-champion" if sp["team"] == "A" else "badge-finalist"
            lbl = "Sélection A" if sp["team"] == "A" else "U21"
            lines.append(f'<span class="badge {css}">{lbl}</span> {years} '
                         f'<span class="award-meta">— {sp["m"]} m. · {sp["b"]} b. · {sp["d"]} p.d.</span>')
        n_ret = sum(1 for i, sp in enumerate(r["spells"]) if sp["team"] == "U21" and i > 0)
        retour = f' <span class="award-meta">(retour en U21 : {n_ret}x)</span>' if n_ret else ""
        body += (f'<tr><td>{_player_link(r["name"], depth=1)}{retour}</td><td>{_esc(r["post"])}</td>'
                 f'<td>{"<br>".join(lines)}</td></tr>')
    block = f"""
    <h3>Joueurs passés par la sélection U21 et la sélection A</h3>
    <div class="card">
      <table><tr><th>Joueur</th><th>Poste</th><th>Passages (du plus ancien au plus récent)</th></tr>{body}</table>
      <div class="award-meta">m. = matchs, b. = buts, p.d. = passes décisives, par passage. Seuls les joueurs ayant disputé au moins un match
      dans chacune des deux sélections sont listés.</div>
    </div>
    """
    return _record_bloc_html("🔁 U21 / Sélection A", [block], "bloc-joueurs")


def _u21n_nat_link(name, depth=0):
    """v12.6.1 : lien vers la sélection U21 de `name` (fiche u21_nation/<slug>.html) en mode viewer, sinon vers la nation."""
    if _U21_FICHES_ON and name:
        return f'<a href="{"../" * depth}u21_nation/{_nation_slug(name)}.html">{_esc(name)} U21</a>'
    return _nation_link(name, depth)


# v12.6.2 : détail d'une compétition de sélections U21 au format d'un détail de compétition senior (cf. _competition_detail_html)
def _u21n_detail(c):
    """Résumé d'une compétition de sélections U21 (u21_nations.play_season) -> dict au format ucl_detail / national_competitions."""
    _round_keys = {"Finale": "finale", "Demi-finales": "demi", "Quarts de finale": "quarts", "Huitièmes de finale": "huitiemes",
                   "Seizièmes de finale": "seizieme", "Tour préliminaire": "playoffs"}

    def _event(w, l, sc, mid=None):
        sc = str(sc)
        pen = "t.a.b." in sc
        pscore = sc.split("(", 1)[1].split(" t.a.b", 1)[0].strip() if pen and "(" in sc else None
        ev = {"winner": w, "loser": l, "score": sc.split(" (", 1)[0], "penalties": pen,
              "penalty_score": pscore, "match_ids": [mid] if mid is not None else None}
        # v12.6.4 : tireurs de la séance de tirs au but (même rendu que les sélections seniors) ; absents des anciennes sauvegardes
        _sh = (c.get("penalty_shooters") or {}).get(mid) if pen else None
        if _sh and _sh.get(w) and _sh.get(l):
            ev["penalty_shooters"] = {"winner": _sh[w], "loser": _sh[l]}
        return ev

    detail = {"champion": c["champion"], "finaliste": c.get("finalist") or "",
              "finale": {"score": "", "penalties": False, "match_ids": None}}
    for label, results in c.get("rounds") or []:
        key = _round_keys.get(label)
        events = [_event(*r) for r in results]
        if key == "finale":
            if events:
                detail["finale"] = {k: events[0][k] for k in ("score", "penalties", "penalty_score", "match_ids")}
                # v12.6.4 : tireurs de la finale (+ champion / finaliste, lus par _competition_detail_html)
                if events[0].get("penalty_shooters"):
                    detail["finale"]["penalty_shooters"] = events[0]["penalty_shooters"]
                detail["finale"].update(champion=c["champion"], finaliste=c.get("finalist") or "")
        elif key:
            detail[key] = events
    if c.get("groups"):
        detail["groups"] = [{"name": g["name"], "table": [{"rank": r["rank"], "name": r["name"], "points": r["points"],
                                                           "matches": r.get("matches")}   # v12.6.7 : survol = matchs de l'équipe
                                                          for r in g["table"]]} for g in c["groups"]]
    # v12.6.3 : équipe et joueur de la compétition (absents des résumés d'avant la 12.6.3 : section masquée)
    detail["team_of_competition"] = c.get("team_of_competition")
    detail["player_of_competition"] = c.get("player_of_competition")
    return detail


def _u21n_detail_html(c, season_label, back_href):
    """v12.6.2 : page de détail d'une compétition de sélections U21 de la saison (même page qu'une compétition senior) :
    le titre mène à la fiche de la compétition (u21_comp/<clé>.html) en mode viewer.
    v12.6.4 : buteurs de chaque match, tireurs des tirs au but et classement top 5 buteurs / passeurs, comme les compétitions
    internationales seniors (club_match_events / scorers_source = événements de match de la phase finale)."""
    events = c.get("match_events")
    if not events and (c.get("scorers") or c.get("assisters")):
        # v12.6.4 : anciennes sauvegardes (pas d'événements de match) : le top 5 est reconstruit depuis le résumé de l'édition
        events = {}
        for kind, lst in (("scorers", c.get("scorers") or []), ("assisters", c.get("assisters") or [])):
            for n, nat, g in lst[:5]:
                ev = events.setdefault(nat, [{"competition": c["label"], "scorers": [], "passers": []}])[0]
                (ev["scorers"] if kind == "scorers" else ev["passers"]).append(
                    {"name": n, "buts": g} if kind == "scorers" else {"name": n, "passes": g})
    html = _competition_detail_html(
        c["label"], season_label, _u21n_detail(c), back_href, team_label="Sélection",
        comp_key=(c["key"] if _U21_FICHES_ON else None), comp_folder="u21_comp",
        club_match_events=events, scorers_source=events, competition_prefixes=[c["label"]],   # v12.6.4
        link_fn_override=lambda n, depth=0: _u21n_nat_link(n, depth))
    html = re.sub(r'<h2>Compositions de la finale</h2>\s*<div class="grid-2">\s*</div>', "", html)
    return html


# v12.6.2 : onglet « Sél. U21 » refait comme le bloc des compétitions internationales seniors : une carte cliquable par compétition
# (vainqueur, finaliste) qui ouvre la page de résumé de la compétition (u21n/<clé>_<saison>.html), pas de détail dans l'onglet
def _u21n_index_body_html(summary, folder="u21n", slug=""):
    """Cartes des compétitions de sélections U21 de la saison (même présentation que le bloc « Compétitions internationales
    (sélections) » de l'Accueil) : une carte cliquable par compétition qui mène à sa page de résumé."""
    comps = (summary or {}).get("competitions") or []
    out = ""
    for c in comps:
        fin = (f'\n  <span class="badge badge-finalist">Finaliste : {_esc(c["finalist"])} U21</span>' if c.get("finalist") else "")   # texte simple : la carte est déjà un lien
        # v12.6.2 : espace entre les badges Vainqueur / Finaliste (comme les cartes des coupes d'Europe)
        out += (f'<a class="card card-link" href="{folder}/{c["key"]}_{slug}.html">\n'
                f'  <span class="click-hint">Voir le détail &rarr;</span>\n'
                f'  <b>{_esc(c["label"])}</b><br/>\n'
                f'  <span class="badge badge-champion">Vainqueur : {_esc(c["champion"])} U21</span>{fin}\n'
                f'</a>')
    return out


def _nation_autres_page_html(name, season_label, context, back_href, players=None):   # v12.15.0 : + players (comparaison U21 / A)
    """11.2.0 : page dédiée nation_autres/<slug>.html (« Autres équipes ») --
    équipe A de la sélection, et emplacement réservé aux futures équipes
    (U21 prévue) : le onglet existe déjà pour que les liens et la barre
    d'onglets n'aient pas à changer le jour où elles seront ajoutées."""
    # v12.6.0 : la sélection U21 existe (cf. u21_nations.py) : carte de présentation + records propres (≠ sélection A)
    body = f"""
  <h2>Équipes de la sélection</h2>
  <div class="team-cards">{_nation_team_card_html(name, context)}{_u21n_team_card_html(name, context)}</div>
  {_u21_vs_a_html(name, context, players, season_label)}
  """   # v12.15.1 : bloc « Sélection U21 — records » retiré de l'onglet Autres équipes des sélections seniors (fonction _u21n_records_html conservée)
    return _nation_shell_html(name, season_label, back_href, "nation_autres",
                              "Autres équipes de la sélection", body,
                              f"Autres équipes — {name} — Saison {season_label}")


# ------------------------------------------------------------------
# 11.2.2 : onglet « Sélectionneur » des fiches Nation et Club -- historique
# des sélectionneurs (nation) / entraîneurs (club) avec, pour chacun : période
# et nombre d'années, bilan, trophées, joueur le plus utilisé, style tactique.
# Tout est déduit de coach.season_history + player.season_history (cf.
# coach_history.py) : aucune migration de sauvegarde.
# ------------------------------------------------------------------
_SEL_USAGE_CACHE = {}


def _selectionneur_usage_index(players, season_label, is_nation):
    """Index des matchs joués par (équipe, saison), mis en cache par saison."""
    key = (is_nation, season_label, len(players or []))
    if key not in _SEL_USAGE_CACHE:
        _SEL_USAGE_CACHE.clear()
        _SEL_USAGE_CACHE[key] = coach_history.build_usage_index(players, is_nation)
    return _SEL_USAGE_CACHE[key]


def _selectionneur_titles_cell(titles):
    if not titles:
        return "—"
    counts = {}
    for t in titles:
        counts[t] = counts.get(t, 0) + 1
    detail = "<br/>".join(f"{n}&times; {t}" if n > 1 else t for t, n in counts.items())
    return f"<strong>{len(titles)}</strong><div class=\"award-meta\">{detail}</div>"


def _selectionneur_body_html(name, season_label, coach_list, players, contexts, is_nation):
    """Corps de l'onglet : encart de synthèse + tableau des mandats (le plus
    récent en premier)."""
    role = "sélectionneur" if is_nation else "entraîneur"
    stints = coach_history.team_stints(coach_list, name, is_nation)
    if not stints:
        return (f'<div class="card">Aucun historique de {role} disponible pour {name} '
                f'(les sauvegardes antérieures à la 11.2.2 ne conservent pas toujours le parcours des coachs).</div>')
    usage = _selectionneur_usage_index(players, season_label, is_nation)
    rows, recap = [], []
    for st in stints:
        c = st["coach"]
        n_years = len(st["seasons"])
        period = st["first"] if st["first"] == st["last"] else f"{st['first']} &rarr; {st['last']}"
        if st["last"] == season_label:
            period += ' <span class="award-meta">(en poste)</span>'
        rec = coach_history.stint_record(contexts, name, st["seasons"], is_nation)
        if rec:
            pct = round(100 * rec["wins"] / rec["played"]) if rec["played"] else 0
            rec_cell = (f'{rec["played"]} m. <span style="color:#9aa0ab">({rec["wins"]}V {rec["draws"]}N '
                        f'{rec["losses"]}D)</span><div class="award-meta">{rec["gf"]}-{rec["ga"]} · {pct}&nbsp;% de victoires</div>')
        else:
            rec_cell = "—"
        used = coach_history.most_used_player(usage, name, st["seasons"])
        used_cell = (f'{_player_link(used[0], depth=1)} <span class="award-meta">({used[1]} matchs)</span>'
                     if used else "—")
        style = getattr(c, "style", None)
        tactic = getattr(c, "tactic", None)
        style_cell = "<br/>".join(str(x) for x in (style, tactic) if x) or "—"
        rows.append(
            f'<tr><td>{_coach_link(c.name, depth=1)}<div class="award-meta">{c.nat.gent}</div></td>'
            f'<td data-value="{coach_history._season_year(st["first"]) or 0}">{period}</td>'
            f'<td data-value="{n_years}">{n_years} an{"s" if n_years > 1 else ""}</td>'
            f'<td>{rec_cell}</td>'
            f'<td data-value="{len(st["titles"])}">{_selectionneur_titles_cell(st["titles"])}</td>'
            f'<td>{used_cell}</td>'
            f'<td>{style_cell}</td></tr>'
        )
        recap.append((st, n_years))
    rows.reverse()

    # Encart de synthèse
    current = stints[-1]
    longest = max(recap, key=lambda t: t[1])
    most_titled = max(recap, key=lambda t: len(t[0]["titles"]))
    distinct = len({id(st["coach"]) for st in stints})
    summary = f"""
    <div class="team-card" style="max-width:560px;margin-bottom:22px">
      <div class="team-stats" style="margin-top:0">
        <div><span>{role.capitalize()}{'s' if distinct > 1 else ''} suivi{'s' if distinct > 1 else ''}</span>{distinct}</div>
        <div><span>Mandats</span>{len(stints)}</div>
        <div style="grid-column: 1 / -1"><span>Dernier {role} connu</span>{_coach_link(current["coach"].name, depth=1)} <small>({current["first"]}{"" if current["first"] == current["last"] else " → " + current["last"]})</small></div>
        <div style="grid-column: 1 / -1"><span>Mandat le plus long</span>{_coach_link(longest[0]["coach"].name, depth=1)} <small>({longest[1]} an{"s" if longest[1] > 1 else ""})</small></div>
        {f'<div style="grid-column: 1 / -1"><span>Le plus titré</span>{_coach_link(most_titled[0]["coach"].name, depth=1)} <small>({len(most_titled[0]["titles"])} trophée{"s" if len(most_titled[0]["titles"]) > 1 else ""})</small></div>' if most_titled[0]["titles"] else ""}
      </div>
    </div>"""

    def th(label, kind):
        return f'<th class="sortable" data-type="{kind}" onclick="sortTable(this)">{label}</th>'
    table = f"""
    <div class="card">
      <table>
        <thead><tr>{th(role.capitalize(), "string")}{th("Période", "number")}{th("Durée", "number")}
        {th("Bilan", "string")}{th("Trophées", "number")}{th("Joueur le plus utilisé", "string")}{th("Style tactique", "string")}</tr></thead>
        <tbody>{"".join(rows)}</tbody>
      </table>
    </div>
    <div class="award-meta">Mandat le plus récent en premier. Les trophées et le bilan ne comptent que les saisons passées
    à la tête de {'la sélection' if is_nation else 'du club'}. Joueur le plus utilisé : plus de matchs disputés sur la durée du mandat.
    Style / tactique : ceux du {role} aujourd'hui.</div>"""
    return summary + table


def _nation_selectionneur_page_html(name, season_label, context, back_href, contexts=None, players=None, coach_list=None):
    """11.2.2 : page dédiée nation_selectionneur/<slug>.html."""
    body = _selectionneur_body_html(name, season_label, coach_list if coach_list is not None else _COACH_LIST,
                                    players, contexts or [context], True)
    return _nation_shell_html(name, season_label, back_href, "nation_selectionneur",
                              "Historique des sélectionneurs", body,
                              f"Sélectionneur — {name} — Saison {season_label}", with_sort=True)


def _club_selectionneur_page_html(name, season_label, context, back_href, contexts=None, players=None, coach_list=None):
    """11.2.2 : page dédiée club_selectionneur/<slug>.html (entraîneurs du club).
    11.2.3 : onglet renommé « Entraîneurs » (titre de page inclus)."""
    body = _selectionneur_body_html(name, season_label, coach_list if coach_list is not None else _COACH_LIST,
                                    players, contexts or [context], False)
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Entraîneurs — {name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Historique des entraîneurs</div>
  {_club_tab_bar_html(name, "club_selectionneur")}
  {body}
  <footer>ProFootball2026 — fiche club</footer>
</div>
{_SORT_JS}
</body>
</html>
"""


# ------------------------------------------------------------------
# 11.2.3 : onglet « Légendes » des fiches Club et Nation -- joueurs ayant
# marqué l'histoire de l'équipe (longévité, impact, palmarès collectif,
# distinctions individuelles, cf. legend_history.py pour le barème complet).
# Comme l'onglet Entraîneurs/Sélectionneur : tout est déduit de
# player.season_history / trophy_history / award_history (joueurs actifs ET
# retraités), aucune migration de sauvegarde.
# ------------------------------------------------------------------
_LEGEND_INDEX_CACHE = {}

_LEGEND_TIER_LABELS = {
    "immortal": "Légende immortelle",
    "legend": "Légende",
    "rising": "Prétendant",
}


def _legend_index(players, season_label):
    """Index des statistiques (équipe, joueur), mis en cache par saison."""
    key = (season_label, len(players or []))
    if key not in _LEGEND_INDEX_CACHE:
        _LEGEND_INDEX_CACHE.clear()
        _LEGEND_INDEX_CACHE[key] = legend_history.build_legend_index(players)
    return _LEGEND_INDEX_CACHE[key]


# 11.2.5 : badges « Légende » / « Légende immortelle » sur les fiches Joueur et
# Retraité (un badge par club dont le joueur est une légende, cf.
# legend_history.player_legends). Même barème et mêmes couleurs que l'onglet Légendes.
def _player_legend_badges_html(p, legend_players, season_label):
    """Ligne de badges de légende d'un joueur (actif ou retraité), "" si aucune
    ou si la liste des joueurs de l'historique n'est pas fournie."""
    if not legend_players:
        return ""
    index = _legend_index(legend_players, season_label)
    badges = []
    for e in legend_history.player_legends(index, p):
        club = e["team"]
        club_html = _club_link(club, depth=1) if club not in _NON_CLUB_NAMES else club
        label = _LEGEND_TIER_LABELS[e["tier"]]
        badges.append(f'<span class="legend-badge {e["tier"]}">{"👑" if e["tier"] == "immortal" else "⭐"} {label}</span> '
                      f'<span class="award-meta">de {club_html}</span>')
    if not badges:
        return ""
    return '<div class="legend-badges" style="margin:8px 0">' + '<br/>'.join(badges) + '</div>'


def _legendes_body_html(name, season_label, players, is_nation):
    """Corps de l'onglet : encart de synthèse + tableau des légendes (meilleur
    score d'abord) + rappel du barème."""
    index = _legend_index(players, season_label)
    legends = legend_history.team_legends(index, name, is_nation)
    threshold = legend_history.LEGEND_THRESHOLD_NATION if is_nation else legend_history.LEGEND_THRESHOLD_CLUB
    min_seasons = legend_history.MIN_SEASONS_NATION if is_nation else legend_history.MIN_SEASONS_CLUB
    what = "la sélection" if is_nation else "le club"
    unit = "Sélections" if is_nation else "Matchs"

    rule = f"""
    <details class="award-meta" style="margin-top:14px">
      <summary style="cursor:pointer">Comment devient-on une légende ?</summary>
      <div style="margin-top:6px;line-height:1.55">
        Le score d'un joueur additionne, <strong>uniquement avec {what}</strong> : sa longévité
        ({legend_history.W_SEASON:g} pts par saison{'' if is_nation else f", +{legend_history.ONE_CLUB_BONUS:g} s'il n'a connu qu'un seul club depuis au moins {legend_history.ONE_CLUB_MIN_SEASONS} saisons"}),
        son impact (matchs, buts, passes décisives, clean sheets pour un gardien, matchs de capitaine),
        son palmarès collectif (pondéré par le prestige du trophée) et ses distinctions individuelles.
        <strong>Légende</strong> : au moins {threshold:g} points et {min_seasons} saisons.
        <strong>Légende immortelle</strong> : au moins {threshold * legend_history.IMMORTAL_FACTOR:g} points.
        <strong>Prétendant</strong> : au-delà de {round(100 * legend_history.RISING_FRACTION)}&nbsp;% du seuil.
      </div>
    </details>"""

    if not legends:
        return (f'<div class="card">Aucune légende pour {name} pour le moment : il faut au moins '
                f'{round(threshold * legend_history.RISING_FRACTION):g} points de score '
                f'(les sauvegardes antérieures à la 11.2.3 n\'ont de légendes que sur les saisons '
                f'déjà enregistrées dans l\'historique des joueurs).</div>{rule}')

    def th(label, kind):
        return f'<th class="sortable" data-type="{kind}" onclick="sortTable(this)">{label}</th>'

    rows = []
    for rank, e in enumerate(legends, start=1):
        p = e["player"]
        retired = getattr(p, "club", None) == "Retraite"
        status = "Retraité" if retired else "En activité"
        n_years = len(e["seasons"])
        period = e["first"] if e["first"] == e["last"] else f"{e['first']} &rarr; {e['last']}"
        goals_cell = (f'{e["goals"]} b. · {e["assists"]} p.'
                      + (f'<div class="award-meta">{e["cleans"]} clean sheets</div>' if e["cleans"] else ""))
        capt = (f'<div class="award-meta">{e["captain"]} m. capitaine</div>' if e["captain"] else "")
        badge = f'<span class="legend-badge {e["tier"]}">{_LEGEND_TIER_LABELS[e["tier"]]}</span>'
        total = e["score"]["total"]
        rows.append(
            f'<tr><td data-value="{rank}">{rank}</td>'
            f'<td>{_player_link(p.name, depth=1)}'
            f'<div class="award-meta">{p.nat.gent} · {p.post.abrv} · {status}</div></td>'
            f'<td data-value="{legend_history._season_year(e["first"]) or 0}">{period}'
            f'<div class="award-meta">{n_years} saison{"s" if n_years > 1 else ""}</div></td>'
            f'<td data-value="{e["matches"]}">{e["matches"]}{capt}</td>'
            f'<td data-value="{e["goals"]}">{goals_cell}</td>'
            f'<td data-value="{len(e["titles"])}">{_selectionneur_titles_cell([t.get("competition") or t.get("kind") for t in e["titles"]])}</td>'
            f'<td data-value="{len(e["awards"])}">{_selectionneur_titles_cell([a.get("label") or a.get("kind") for a in e["awards"]])}</td>'
            f'<td data-value="{total:.1f}"><strong>{total:.0f}</strong>'
            f'<div class="award-meta">{e["score"]["longevity"]:.0f} long. · {e["score"]["impact"]:.0f} imp. · '
            f'{e["score"]["honours"]:.0f} pal. · {e["score"]["awards"]:.0f} dist.</div></td>'
            f'<td>{badge}</td></tr>'
        )

    # Encart de synthèse
    true_legends = [e for e in legends if e["tier"] in ("legend", "immortal")]
    immortals = [e for e in legends if e["tier"] == "immortal"]
    top = legends[0]
    active = next((e for e in true_legends if getattr(e["player"], "club", None) != "Retraite"), None)
    most_caps = max(legends, key=lambda e: e["matches"])
    top_scorer = max(legends, key=lambda e: e["goals"])
    summary = f"""
    <div class="team-card" style="max-width:560px;margin-bottom:22px">
      <div class="team-stats" style="margin-top:0">
        <div><span>Légendes</span>{len(true_legends)}</div>
        <div><span>Légendes immortelles</span>{len(immortals)}</div>
        <div style="grid-column: 1 / -1"><span>Plus grand joueur de l'histoire</span>{_player_link(top["player"].name, depth=1)} <small>({top["score"]["total"]:.0f} pts)</small></div>
        {f'<div style="grid-column: 1 / -1"><span>Légende en activité</span>{_player_link(active["player"].name, depth=1)} <small>({active["score"]["total"]:.0f} pts)</small></div>' if active else ""}
        <div style="grid-column: 1 / -1"><span>{"Recordman de sélections" if is_nation else "Recordman de matchs"}</span>{_player_link(most_caps["player"].name, depth=1)} <small>({most_caps["matches"]})</small></div>
        {f'<div style="grid-column: 1 / -1"><span>Meilleur buteur parmi les légendes</span>{_player_link(top_scorer["player"].name, depth=1)} <small>({top_scorer["goals"]} buts)</small></div>' if top_scorer["goals"] else ""}
      </div>
    </div>"""

    table = f"""
    <div class="card">
      <table>
        <thead><tr>{th("#", "number")}{th("Joueur", "string")}{th("Période", "number")}{th(unit, "number")}
        {th("Buts · Passes", "number")}{th("Trophées", "number")}{th("Distinctions", "number")}{th("Score", "number")}{th("Statut", "string")}</tr></thead>
        <tbody>{"".join(rows)}</tbody>
      </table>
    </div>
    <div class="award-meta">Classement par score de légende (les {len(legends)} premiers). Toutes les statistiques
    ne concernent que le temps passé avec {what}.</div>"""
    return summary + table + rule


def _nation_legendes_page_html(name, season_label, context, back_href, players=None):
    """11.2.3 : page dédiée nation_legendes/<slug>.html."""
    body = _legendes_body_html(name, season_label, players or [], True)
    return _nation_shell_html(name, season_label, back_href, "nation_legendes",
                              "Légendes de la sélection", body,
                              f"Légendes — {name} — Saison {season_label}", with_sort=True)


# v11.9.2 : ---- onglet « Exportateur » de la fiche nation : classement des clubs selon les joueurs envoyés en sélection ----
_EXPORT_INDEX_CACHE = {}   # v11.9.1


def _export_index(players, contexts, season_label):   # v11.9.1
    """v11.9.1 : index (clubs fournisseurs de la sélection) mis en cache par saison, comme _legend_index."""
    key = (season_label, len(players or []), len(contexts or []))
    if key not in _EXPORT_INDEX_CACHE:
        _EXPORT_INDEX_CACHE.clear()
        _EXPORT_INDEX_CACHE[key] = exporter_history.build_index(players, contexts)
    return _EXPORT_INDEX_CACHE[key]


def _export_th(label, kind):   # v11.9.1
    return f'<th class="sortable" data-type="{kind}" onclick="sortTable(this)">{label}</th>'


def _nation_export_clubs_html(name, index):   # v11.9.2
    """v11.9.2 : classement CUMULÉ (toutes les saisons simulées) des clubs, triés selon le nombre de joueurs de la
    nation qui ont joué avec la sélection sous leurs couleurs (ex. PSG - 1 : 8 joueurs, Real Madrid - 2 : 5 joueurs)."""
    rows = exporter_history.clubs_for_nation(index, name)
    if not rows:
        return ('<h2>Clubs fournisseurs de la sélection</h2><div class="card">Aucun joueur de cette nation '
                'n\'a encore joué avec la sélection.</div>')
    shown = rows[:exporter_history.MAX_CLUB_ROWS]
    lines = []
    for r in shown:   # v11.9.2
        where = r["country"] or "—"
        if r["level"]:
            where += f' · D{r["level"]}'
        tag = ' <span class="muted">(étranger)</span>' if r["abroad"] else ""
        lines.append(
            f'<tr><td data-value="{r["rank"]}"><strong>{r["rank"]}</strong></td>'
            f'<td>{_club_link_plain(r["club"], depth=1)}{tag}<div class="award-meta">{where}</div></td>'
            f'<td data-value="{r["players"]}"><strong>{r["players"]}</strong></td>'
            f'<td data-value="{r["caps"]}">{r["caps"]}</td>'
            f'<td data-value="{r["goals"]}">{r["goals"]}</td></tr>')
    return (f'<h2>Clubs fournisseurs de la sélection — cumul de toutes les saisons</h2>'
            f'<div class="card" style="overflow-x:auto"><table><thead><tr>{_export_th("Rang", "number")}{_export_th("Club", "string")}'
            f'{_export_th("Joueurs envoyés en sélection", "number")}'
            f'{_export_th("Sélections", "number")}{_export_th("Buts en sél.", "number")}'
            f'</tr></thead><tbody>{"".join(lines)}</tbody></table></div>'
            f'<div class="award-meta">Classement des clubs selon le nombre de joueurs de {name} ayant disputé au moins un match '
            f'avec la sélection sous leurs couleurs (actifs et retraités ; un joueur compte une fois par club, même s\'il y a '
            f'joué plusieurs saisons). Sélections et buts : ceux obtenus pendant le passage au club. '
            f'{len(rows)} club(s) au total, les {len(shown)} premiers sont affichés.</div>')


def _nation_exportateur_page_html(name, season_label, context, back_href, contexts=None, players=None):   # v11.9.2
    """v11.9.2 : page dédiée nation_exportateur/<slug>.html -- uniquement le classement des clubs selon les joueurs
    envoyés en sélection (la pyramide et le classement des nations exportatrices ont été retirés)."""
    index = _export_index(players or [], contexts or [context], season_label)
    body = _nation_export_clubs_html(name, index)
    return _nation_shell_html(name, season_label, back_href, "nation_exportateur",
                              "Exportateur de joueurs", body,
                              f"Exportateur — {name} — Saison {season_label}", with_sort=True)


def _club_legendes_page_html(name, season_label, context, back_href, players=None):
    """11.2.3 : page dédiée club_legendes/<slug>.html."""
    body = _legendes_body_html(name, season_label, players or [], False)
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Légendes — {name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Légendes du club</div>
  {_club_tab_bar_html(name, "club_legendes")}
  {body}
  <footer>ProFootball2026 — fiche club</footer>
</div>
{_SORT_JS}
</body>
</html>
"""


# v13.0.0 : (page Évolution définie ci-dessus)
# v13.0.0 : onglet « Évolution » de la fiche club -- évolution de la valeur UEFA (cf. uefa_coef.py) : courbe de la valeur et du coefficient de
# chaque saison, puis tableau saison par saison (part restante de la valeur de départ, part des coefficients, plancher, rang UEFA).
def _club_evolution_page_html(name, season_label, context, back_href):
    """v13.0.0 : page dédiée club_evolution/<slug>.html."""
    registry = (context or {}).get("club_uefa")
    body = ""
    entry = (registry or {}).get(name) if isinstance(registry, dict) else None
    if not entry or name == uefa_coef.ASSOC_KEY or not uefa_coef.ENABLED:
        body = '<div class="card career-empty">Pas encore de données UEFA pour ce club : la courbe apparaîtra après la première saison simulée.</div>'
    else:
        uefa_coef.set_context(registry, season_label)   # rattache le registre de ce rapport (rangs, planchers)
        hist = [h for h in entry.get("hist", []) if str(h.get("season", "")) <= str(season_label)]
        orig = entry["orig"]
        ranks = uefa_coef.rank_history()
        orig_sorted = sorted(((n, e["orig"]) for n, e in registry.items() if not str(n).startswith("__")), key=lambda t: (-t[1], t[0]))
        start_rank = next((i + 1 for i, (n, _v) in enumerate(orig_sorted) if n == name), None)
        if not hist:
            body = (f'<div class="card career-empty">Valeur UEFA de départ : <b>{orig:.0f}</b> (rang {start_rank}). '
                    f'La courbe apparaîtra après la première saison simulée.</div>')
        else:
            labels = ["Départ"] + [h["season"] for h in hist]
            values = [orig] + [h["value"] for h in hist]
            coefs = [h["pts"] for h in hist]
            fmt0 = lambda v: f"{v:.0f}"
            fmt1 = lambda v: f"{v:g}"
            # v13.0.2 : ce qui explique chaque saison = parcours européen (infobulle des courbes + colonne du tableau)
            notes = {"Départ": "valeur de départ (attaque + défense)"}
            notes.update({h["season"]: (h.get("euro") or "") for h in hist})
            pk = max(range(len(values)), key=lambda i: (values[i], i)) if len(values) > 1 else None
            last = hist[-1]
            last_rank = ranks.get(last["season"], {}).get(name)
            country = entry.get("country") or "—"
            charts = (
                f'<div class="evo-grid">'
                f'<div class="card evo-card"><div class="evo-title">Valeur UEFA</div>{_svg_line_chart(labels, values, "#4da3ff", pk, fmt0, notes=notes)}</div>'
                f'<div class="card evo-card"><div class="evo-title">Coefficient de la saison (points UEFA)</div>'
                f'{_svg_line_chart([h["season"] for h in hist], coefs, "#5fd38d", None, fmt1, notes=notes)}</div></div>')
            # v13.0.1 : place dans la hiérarchie des clubs (rang UEFA ; 1er en haut), attaque et défense du club saison par saison
            _rk_labels = ["Départ"] + [h["season"] for h in hist]
            _rk_vals = [start_rank] + [ranks.get(h["season"], {}).get(name) for h in hist]
            _rk_pairs = [(l, v) for l, v in zip(_rk_labels, _rk_vals) if v is not None]
            _rt = uefa_coef.rating_history(name)
            _rt_by = {r["season"]: r for r in _rt["seasons"] if str(r["season"]) <= str(season_label)}
            def _rating_chart(key, idx, color):
                pts = ([("Départ", _rt["start"][idx])] if _rt["start"] and _rt["start"][idx] is not None else []) + \
                      [(s, r[key]) for s, r in _rt_by.items()]
                if not pts:
                    return '<div class="career-note" style="margin:6px 0 0">Disponible dès la prochaine saison simulée.</div>'
                return _svg_line_chart([p[0] for p in pts], [p[1] for p in pts], color, None, lambda v: f"{v:.0f}", notes=notes)   # v13.0.2
            _rk_best = min(range(len(_rk_pairs)), key=lambda i: (_rk_pairs[i][1], -i)) if len(_rk_pairs) > 1 else None
            charts += (
                f'<h2>Place dans la hiérarchie, attaque et défense</h2><div class="evo-grid">'
                f'<div class="card evo-card"><div class="evo-title">Place dans la hiérarchie des clubs (rang UEFA)</div>'
                f'{_svg_line_chart([p[0] for p in _rk_pairs], [p[1] for p in _rk_pairs], "#c78bff", _rk_best, lambda v: f"{v:.0f}", invert=True, notes=notes) if _rk_pairs else ""}</div>'
                f'<div class="card evo-card"><div class="evo-title">Attaque</div>{_rating_chart("atq", 0, "#ff7a59")}</div>'
                f'<div class="card evo-card"><div class="evo-title">Défense</div>{_rating_chart("def", 1, "#4da3ff")}</div></div>')
            # v13.0.2 : légende visible « saison : parcours européen » (les infobulles des courbes n'existent pas sur mobile)
            charts += ('<div class="card"><div class="evo-title">Ce qui explique les variations : le parcours européen de chaque saison</div><ul class="muted" style="margin:6px 0 0;padding-left:18px">'
                       + "".join(f'<li><b>{_short_season(h["season"])}</b> : {_esc(h.get("euro") or "—")} ({h["pts"]:g} pts)</li>' for h in hist[-10:])
                       + '</ul></div>')
            summary = (
                f'<div class="card"><b>Valeur UEFA actuelle : {last["value"]:.0f}</b>'
                f'{f" &middot; rang UEFA {last_rank}" if last_rank else ""}'
                f' &middot; valeur de départ {orig:.0f}{f" (rang {start_rank})" if start_rank else ""}'
                f' &middot; pays : {_esc(country)}'
                f'<div class="career-note" style="margin:8px 0 0">Valeur = part restante de la valeur de départ (1/5 en moins par saison) + '
                f'coefficients des 5 dernières saisons, avec un plancher de 20&nbsp;% de la valeur du pays.</div></div>')
            rows = [f'<tr><td>Départ</td><td>—</td><td>—</td><td>{orig:.0f}</td><td>0</td><td>—</td><td><b>{orig:.0f}</b></td><td>{start_rank or "—"}</td></tr>']
            for h in hist:
                own = h["orig_part"] + h["coef_part"]
                floored = h.get("floor", 0) > own + 0.005
                rows.append(
                    f'<tr><td>{h["season"]}</td><td>{_esc(h.get("euro") or "—")}</td><td>{h["pts"]:g}</td><td>{h["orig_part"]:.0f}</td><td>{h["coef_part"]:.0f}</td>'
                    f'<td>{h.get("floor", 0):.0f}{" ✔" if floored else ""}</td><td><b>{h["value"]:.0f}</b></td>'
                    f'<td>{ranks.get(h["season"], {}).get(name, "—")}</td></tr>')
            table = ('<h2>Détail saison par saison</h2><div class="card" style="overflow-x:auto"><table class="table-compact"><thead><tr>'
                     '<th>Saison terminée</th><th>Parcours européen</th><th>Coef. de la saison</th><th>Part valeur de départ</th><th>Part des coefficients</th>'
                     '<th>Plancher (✔ = appliqué)</th><th>Valeur UEFA</th><th>Rang UEFA</th></tr></thead><tbody>'
                     + "".join(rows) + '</tbody></table></div>')
            body = summary + charts + table
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Évolution — {name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Évolution du classement UEFA</div>
  {_club_tab_bar_html(name, "club_evolution")}
  {body}
  <footer>ProFootball2026 — fiche club</footer>
</div>
</body>
</html>
"""


# v12.15.4 : onglet « Appel en Sélection » de la fiche club -- joueurs de l'effectif appelés cette saison en sélection A
# (context["nation_squads"]) ou en sélection U21 (u21n_squad_log de la saison). Chiffres de la saison relus dans season_history /
# u21n_log pour rester justes sur les pages des saisons passées.
def _club_selections_rows(name, season_label, context, player_list):
    """v12.15.4 : (lignes sélection A, lignes sélection U21) des joueurs de l'effectif de `name`."""
    squads = (context or {}).get("nation_squads") or {}
    a_names = {nat: {sp.name for sp in sq} for nat, sq in squads.items()}
    a_rows, u_rows = [], []
    for p in (player_list or []):
        if getattr(p, "club", None) != name:
            continue
        nat = getattr(getattr(p, "nat", None), "nom", None)
        if nat and p.name in a_names.get(nat, ()):
            hist = next((h for h in (getattr(p, "season_history", None) or []) if h.get("saison") == season_label), None)
            if hist is not None and "matchs_joues_selection" in hist:
                m, b, d = hist.get("matchs_joues_selection") or 0, hist.get("buts_selection") or 0, hist.get("passes_selection") or 0
            else:
                m, b, d = getattr(p, "matchs_nat", 0) or 0, getattr(p, "but_nat", 0) or 0, getattr(p, "dpas_nat", 0) or 0
            a_rows.append((p, nat, m, b, d))
        for e in (getattr(p, "u21n_squad_log", None) or []):
            if e.get("saison") != season_label:
                continue
            lg = next((x for x in (getattr(p, "u21n_log", None) or [])
                       if x.get("saison") == season_label and x.get("competition") == e.get("competition")), None) or {}
            u_rows.append((p, e, lg.get("buts", 0) or 0, lg.get("dpas", 0) or 0))
    a_rows.sort(key=lambda r: (_POST_ZONE_ORDER.index(national_post.nat_post(r[0]).zn)
                               if national_post.nat_post(r[0]).zn in _POST_ZONE_ORDER else 99, -national_post.nat_note(r[0])))
    u_rows.sort(key=lambda r: (_POST_ZONE_ORDER.index(r[0].post.zn) if r[0].post.zn in _POST_ZONE_ORDER else 99, -r[0].note))
    return a_rows, u_rows


def _club_selections_body_html(name, season_label, context, player_list):
    """v12.15.4 : corps de la page club_selections/<slug>.html (deux tableaux : sélection A puis sélection U21)."""
    a_rows, u_rows = _club_selections_rows(name, season_label, context, player_list)
    if not a_rows and not u_rows:
        return '<div class="card">Aucun joueur de l\'effectif n\'a été appelé en sélection cette saison.</div>'
    n_players = len({id(r[0]) for r in a_rows} | {id(r[0]) for r in u_rows})
    cards = (_player_career_card_html("Joueurs appelés", n_players, "toutes sélections confondues")
             + _player_career_card_html("Sélection A", len({id(r[0]) for r in a_rows}), "joueurs appelés")
             + _player_career_card_html("Sélection U21", len({id(r[0]) for r in u_rows}), "joueurs appelés"))
    out = ['<div class="player-stats">' + cards + '</div>']
    th = lambda label, typ="string": f'<th class="sortable" data-type="{typ}" onclick="sortTable(this)">{label}</th>'
    if a_rows:
        body = "".join(
            f'<tr><td data-value="{getattr(p, "nat_number", None) or 0}">{_number_cell(getattr(p, "nat_number", None))}</td>'
            f'<td>{national_post.nat_post(p).nom}</td>'
            f'<td>{_player_link(p.name, depth=1)}{_captain_badge(getattr(p, "nat_captain_role", None))}</td>'
            f'<td>{_nation_link(nat, depth=1)}</td><td data-value="{p.age}">{p.age}</td>'
            # v13.0.12 : note sur 100 et statut sur une seule ligne
            f'<td data-value="{national_post.nat_note(p)}" style="white-space:nowrap">{national_post.nat_note(p)}&nbsp;/&nbsp;100</td>'
            f'<td style="white-space:nowrap" data-value="{getattr(p, "nat_status", None) if getattr(p, "nat_status", None) is not None else -1}">{_role_status_badge(getattr(p, "nat_status", None))}</td>'
            f'<td data-value="{m}">{m}</td><td data-value="{b}">{b}</td><td data-value="{d}">{d}</td></tr>'
            for p, nat, m, b, d in a_rows)
        out.append(f'<h2>Appelés en sélection A ({len(a_rows)})</h2><div class="card" style="overflow-x:auto"><table class="table-compact"><thead><tr>'
                   + th("N°", "number") + th("Poste") + th("Joueur") + th("Sélection") + th("Âge", "number") + th("Note sél.", "number")
                   + th("Statut", "number") + th("Matchs", "number") + th("Buts", "number") + th("Passes D.", "number")
                   + f'</tr></thead><tbody>{body}</tbody></table>'
                   '<div class="award-meta">Joueurs de l\'effectif retenus dans la liste de leur sélection nationale cette saison. '
                   'Matchs, buts et passes : ceux disputés en sélection.</div></div>')
    if u_rows:
        body = "".join(
            f'<tr><td data-value="{e.get("numero") or 0}">{_number_cell(e.get("numero"))}</td><td>{e.get("poste", p.post.abrv)}</td>'
            f'<td>{_player_link(p.name, depth=1)}{_captain_badge({"Capitaine": "C", "Vice-capitaine": "VC"}.get(e.get("brassard")))}</td>'
            # v13.1.1 : "equipe" est « <pays> U21 » : _team_link mène à la fiche de la sélection U21 (et non à nations/<pays>-u21.html, inexistante)
            f'<td>{_team_link(e.get("equipe") or "", depth=1)}</td><td>{e.get("competition", "")}</td><td data-value="{p.age}">{p.age}</td>'
            # v13.0.12 : statut sur une seule ligne
            f'<td style="white-space:nowrap" data-value="{e.get("statut") if e.get("statut") is not None else -1}">{_role_status_badge(e.get("statut"))}</td>'
            f'<td data-value="{e.get("matchs", 0)}">{e.get("matchs", 0)} / {e.get("matchs_equipe", 0)}</td>'
            f'<td data-value="{b}">{b}</td><td data-value="{d}">{d}</td></tr>'
            for p, e, b, d in u_rows)
        out.append(f'<h2>Appelés en sélection U21 ({len(u_rows)})</h2><div class="card" style="overflow-x:auto"><table class="table-compact"><thead><tr>'
                   + th("N°", "number") + th("Poste") + th("Joueur") + th("Sélection") + th("Compétition") + th("Âge", "number")
                   + th("Statut", "number") + th("Matchs", "number") + th("Buts", "number") + th("Passes D.", "number")
                   + f'</tr></thead><tbody>{body}</tbody></table>'
                   '<div class="award-meta">Une ligne par compétition de sélections U21 disputée cette saison (Euro, Jeux Olympiques, Coupe du Monde U21...).</div></div>')
    return "".join(out)


def _club_selections_page_html(name, season_label, context, back_href, player_list=None):
    """v12.15.4 : page dédiée club_selections/<slug>.html (onglet « Appel en Sélection »)."""
    body = _club_selections_body_html(name, season_label, context, player_list or [])
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Appel en Sélection — {name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Appel en Sélection — Saison {season_label}</div>
  {_club_tab_bar_html(name, "club_selections")}
  {body}
  <footer>ProFootball2026 — fiche club</footer>
</div>
{_SORT_JS}
</body>
</html>
"""


# 11.2.0 : la fiche nation devient la page « Aperçu » d'une fiche à onglets (cf. _NATION_TABS).
def _nation_page_html(name, season_label, context, player_list, back_href):
    """Page principale (« Aperçu ») de la fiche nation : même esprit que la
    fiche club (_club_page_html) -- sélectionneur + tactique type, résultats
    internationaux de la saison. Depuis la 11.2.0, l'effectif, les matchs, le
    palmarès, les records et les autres équipes sont répartis sur des pages
    dédiées, accessibles via la barre d'onglets (cf. _nation_tab_bar_html)."""
    intl_results = _nation_intl_results(name, context)
    nation_obj = next((n for n in (context.get("nation_list") or []) if n.nom == name), None)

    if intl_results:
        rows = "".join(f"<tr><td>{r['competition']}</td><td>{r['summary']}</td></tr>" for r in intl_results)
        season_inner = f"""
        <div class="card">
          <table><tr><th>Compétition</th><th>Résultat</th></tr>{rows}</table>
        </div>
        """
    else:
        season_inner = ('<div class="card">Cette sélection n\'a pas disputé de compétition '
                         'internationale suivie cette saison (calendrier international réel : '
                         'la Coupe du Monde, l\'Euro... ne se jouent pas tous les ans).</div>')

    identity_html = ""
    if nation_obj is not None:
        # 11.2.0 : + rang mondial et rang dans le continent.
        monde, cont_rank, total = _nation_rank_info(name, context)
        rank_txt = ""
        if monde:
            rank_txt = f" &middot; {_ordinal_fr(monde)} mondiale ({_ordinal_fr(cont_rank)} en {nation_obj.cont})"
        identity_html = f'<div class="subtitle">{nation_obj.cont} &middot; Niveau : {nation_obj.nv}{rank_txt}</div>'

    # Sélectionneur en poste (6.0) : même bloc que le coach sur une fiche club
    # (_club_coach_html), avec son palmarès personnel en tant que sélectionneur.
    coach_section = ""
    _coach = _nation_coach(name)
    if _coach is not None:
        # Titres remportés EN SÉLECTION uniquement (Coupe du Monde, Euro...) :
        # get_trophies() mélangerait ses éventuels titres de club d'avant,
        # non pertinents sur une fiche nation.
        _titles = _coach_selection_trophy_count(_coach)
        _badges = ""
        if _titles:
            _badges += f'<div class="award-meta">🏆 {_titles} titre(s) remporté(s) en sélection</div>'
        if getattr(_coach, "btrain", 0):
            _badges += f'<div class="award-meta">🥇 {_coach.btrain}x Coach of the Year</div>'
        coach_section = f"""
        <h2>Sélectionneur</h2>
        <div class="card">
          <div class="award-name">{_coach_link(_coach.name, depth=1)}</div>
          <div class="award-meta">{_coach.nat.gent} &middot; {_coach.age}&nbsp;ans</div>
          <span class="award-note">{_coach.note} / 100</span>
          {_badges}
        </div>
        """
        _nation_squad = list((context.get("nation_squads") or {}).get(name) or [])
        coach_section += _tactic_block_html(_coach, _nation_squad, status_attr="nat_status")

    body = f"""
  {identity_html}

  {coach_section}

  <h2>Résultats internationaux de la saison {season_label}</h2>
  {season_inner}
"""
    return _nation_shell_html(name, season_label, back_href, "nations",
                              f"Fiche nation — Saison {season_label}", body,
                              f"{name} — Saison {season_label}", with_sort=True)


def _top_5_registre_html(top_entry, titre, unite_sg, unite_pl, entity_label="du club"):
    """Bloc HTML générique du Top 5 historique (7.2 "Captain Update", puis
    même principe étendu aux passes décisives et aux matchs joués) : rend un
    TopButeurs/TopPasseurs/TopMatchs (cf. match.py) déjà retrouvé par
    l'appelant via get_top_buteurs()/get_top_passeurs()/get_top_matchs().
    `titre` est le titre du bloc (ex : "Meilleurs Buteurs Historiques"),
    `unite_sg`/`unite_pl` le nom de l'unité comptée au singulier/pluriel
    (ex : "but"/"buts", "passe décisive"/"passes décisives" — le pluriel
    n'est pas un simple "+s" pour tout le monde, d'où les deux formes
    explicites). `entity_label` distingue le club de la sélection ("du
    club" / "de la sélection"), comme pour les autres blocs de fiche
    club/nation."""
    if top_entry is None:
        return ""
    classement = top_entry.classement(5)
    if not classement:
        return ""
    rows = "".join(
        f"""<tr>
          <td>{rang}</td>
          <td>{_player_link(nom_joueur, depth=1)}</td>
          <td><b>{total}</b> {unite_sg if total <= 1 else unite_pl}</td>
        </tr>"""
        for rang, (nom_joueur, total) in enumerate(classement, start=1)
    )
    return f"""
    <h3>{titre} (Top 5 {entity_label})</h3>
    <div class="card">
      <table>
        <tr><th>#</th><th>Joueur</th><th>{unite_pl.capitalize()}</th></tr>
        {rows}
      </table>
    </div>
    """


def _top_5_scorers_html(top_buteurs, entity_label="du club"):
    """Bloc HTML du Top 5 Buteurs historiques. `entity_label` distingue juste
    le titre ("du club" / "de la sélection")."""
    return _top_5_registre_html(top_buteurs, "Meilleurs Buteurs Historiques", "but", "buts", entity_label)


def _top_5_passers_html(top_passeurs, entity_label="du club"):
    """Bloc HTML du Top 5 Passeurs historiques, même principe que
    _top_5_scorers_html mais pour les passes décisives (cf.
    match.py::TopPasseurs)."""
    return _top_5_registre_html(
        top_passeurs, "Meilleurs Passeurs Historiques", "passe décisive", "passes décisives", entity_label
    )


def _top_5_matchs_html(top_matchs, entity_label="du club"):
    """Bloc HTML du Top 5 des joueurs les plus capés historiquement, même
    principe que _top_5_scorers_html mais pour le nombre de matchs joués
    (cf. match.py::TopMatchs)."""
    return _top_5_registre_html(top_matchs, "Joueurs les Plus Capés Historiquement", "match", "matchs", entity_label)


def _top_5_captains_html(top_capitanat, entity_label="du club"):
    """Bloc HTML du Top 5 des joueurs ayant le plus porté le brassard
    historiquement, même principe que _top_5_scorers_html mais pour les
    matchs de capitanat (cf. match.py::TopCapitanat — capitaine = totalité
    de ses matchs, vice-capitaine = un tiers des siens)."""
    return _top_5_registre_html(
        top_capitanat, "Joueurs Ayant le Plus Porté le Brassard",
        "match en tant que capitaine", "matchs en tant que capitaine", entity_label,
    )


def _top_5_trophies_html(top_trophees, entity_label="du club"):
    """Bloc HTML du Top 5 des joueurs les plus titrés sous les couleurs du
    club / de la sélection, même principe que _top_5_scorers_html (cf.
    match.py::TopTrophees)."""
    return _top_5_registre_html(
        top_trophees, "Joueurs les Plus Titrés", "trophée", "trophées", entity_label,
    )


# v13.5.5 : Top 5 des buts les plus rapides (club, sélection A, sélection U21 ou compétition), même présentation que les autres Top 5.
# `entry` = fast_goals.FastGoals déjà retrouvé par l'appelant (fast_goals.get_fast_goals) ; `team_link_fn` = lien de l'adversaire
# (_club_link / _nation_link) ; `show_team` = ajoute une colonne « Équipe » (fiche de compétition : le but vient de n'importe quelle équipe).
def _top_5_fast_goals_html(entry, entity_label="du club", team_link_fn=None, show_team=False, depth=1):
    if entry is None:
        return ""
    classement = entry.classement(5)
    if not classement:
        return ""
    lien = team_link_fn or _club_link
    rows = []
    for rang, b in enumerate(classement, start=1):
        terrain = _TERRAIN_LABELS.get(b.get("terrain"), b.get("terrain") or "")
        minute = _match_link(b.get("match_id"), f"{b['minute']}'", depth, b.get("saison"))
        equipe = f"<td>{lien(b['equipe'], depth=depth)}</td>" if show_team and b.get("equipe") else ("<td>—</td>" if show_team else "")
        badge = f' <span title="Détenteur du record">{fast_goals.badge_icon()}</span>' if rang == 1 else ""
        rows.append(
            f"<tr><td>{rang}</td><td><b>{minute}</b>{badge}</td><td>{_player_link(b['joueur'], depth=depth)}</td>{equipe}"
            f"<td>{lien(b['adversaire'], depth=depth) if b.get('adversaire') else '—'} ({terrain})</td>"
            f"<td>{b.get('competition') or ''} — {b.get('saison') or ''}</td></tr>")
    th_equipe = "<th>Équipe</th>" if show_team else ""
    return f"""
    <h3>Buts les Plus Rapides (Top 5 {entity_label})</h3>
    <div class="card">
      <table>
        <tr><th>#</th><th>Minute</th><th>Joueur</th>{th_equipe}<th>Adversaire</th><th>Compétition</th></tr>
        {"".join(rows)}
      </table>
    </div>
    """


# v13.5.11 : Top 5 des buts les plus lointains (club, sélection A, sélection U21 ou compétition), jumeau de _top_5_fast_goals_html : mêmes
# paramètres, mêmes colonnes ; la distance (en mètres, la même que celle de la timeline de la fiche de match) remplace la minute et le TYPE du
# but (frappe de loin, coup franc direct...) s'ajoute. `entry` = far_goals.FarGoals déjà retrouvé par l'appelant (far_goals.get_far_goals).
def _top_5_far_goals_html(entry, entity_label="du club", team_link_fn=None, show_team=False, depth=1):
    if entry is None:
        return ""
    classement = entry.classement(5)
    if not classement:
        return ""
    lien = team_link_fn or _club_link
    rows = []
    for rang, b in enumerate(classement, start=1):
        terrain = _TERRAIN_LABELS.get(b.get("terrain"), b.get("terrain") or "")
        dist = _match_link(b.get("match_id"), f"{b['distance']} m", depth, b.get("saison"))
        equipe = f"<td>{lien(b['equipe'], depth=depth)}</td>" if show_team and b.get("equipe") else ("<td>—</td>" if show_team else "")
        badge = f' <span title="Détenteur du record">{far_goals.badge_icon()}</span>' if rang == 1 else ""
        rows.append(
            f"<tr><td>{rang}</td><td><b>{dist}</b>{badge}</td><td>{_player_link(b['joueur'], depth=depth)}</td>{equipe}"
            f"<td>{far_goals.type_label(b.get('type')) or '—'}</td>"
            f"<td>{lien(b['adversaire'], depth=depth) if b.get('adversaire') else '—'} ({terrain})</td>"
            f"<td>{b.get('competition') or ''} — {b.get('saison') or ''}</td></tr>")
    th_equipe = "<th>Équipe</th>" if show_team else ""
    return f"""
    <h3>Buts les Plus Lointains (Top 5 {entity_label})</h3>
    <div class="card">
      <table>
        <tr><th>#</th><th>Distance</th><th>Joueur</th>{th_equipe}<th>Type</th><th>Adversaire</th><th>Compétition</th></tr>
        {"".join(rows)}
      </table>
    </div>
    """


# 11.2.0 : + link_fn / titre, pour réutiliser ce bloc sur la fiche nation (onglet Record).
# v13.5.11 : + far_record (record « but le plus lointain » du registre far_goals, dict ou None) : ligne « But le plus lointain »
def _records_club_html(records, depth=1, link_fn=None, titre="Records du club", far_record=None):
    """11.1.5 : bloc \"Records du club\" (onglet Record) : plus large victoire,
    plus large défaite, meilleure série de victoires et d'invincibilité,
    toutes compétitions confondues (cf. match.py::RecordsClub).
    11.2.0 : réutilisé pour les sélections (onglet Record de la fiche nation) via
    `link_fn` (_nation_link) et `titre`."""
    if records is None:
        return ""
    rows = []
    for libelle, rec in (("Plus large victoire", records.plus_large_victoire),
                         ("Plus large défaite", records.plus_large_defaite)):
        if not rec:
            continue
        terrain = _TERRAIN_LABELS.get(rec.get("terrain"), rec.get("terrain") or "")
        rows.append(
            f"<tr><td>{libelle}</td>"
            f"<td><b>{_match_link(rec.get('match_id'), str(rec['score_pour']) + ' - ' + str(rec['score_contre']), depth, rec.get('saison'))}</b></td>"   # v13.5.0 : score cliquable (matchs enregistrés depuis la 13.5.0)
            f"<td>{(link_fn or _club_link)(rec['adversaire'], depth=depth)} ({terrain})</td>"
            f"<td>{rec['competition']} — {rec['saison']}</td></tr>"
        )
    # v13.5.4 : records tirés du détail des matchs (absents d'une sauvegarde d'avant la 13.5.4 tant qu'aucun match n'a été relu)
    _rec_vite = getattr(records, "but_plus_rapide", None)
    if _rec_vite:
        terrain = _TERRAIN_LABELS.get(_rec_vite.get("terrain"), _rec_vite.get("terrain") or "")
        _qui = _player_link(_rec_vite["joueur"], depth) if _rec_vite.get("joueur") else "<span class=\"muted\">joueur non suivi</span>"
        rows.append(
            f"<tr><td>But le plus rapide</td>"
            f"<td><b>{_match_link(_rec_vite.get('match_id'), str(_rec_vite['minute']) + chr(39), depth, _rec_vite.get('saison'))}</b> — {_qui}</td>"
            f"<td>{(link_fn or _club_link)(_rec_vite['adversaire'], depth=depth)} ({terrain})</td>"
            f"<td>{_rec_vite['competition']} — {_rec_vite['saison']}</td></tr>"
        )
    # v13.5.11 : But le plus lointain (record en vigueur du registre far_goals ; seulement depuis la saison jouée avec la 13.5.11)
    if far_record:
        terrain = _TERRAIN_LABELS.get(far_record.get("terrain"), far_record.get("terrain") or "")
        _type = far_goals.type_label(far_record.get("type"))
        rows.append(
            f"<tr><td>But le plus lointain</td>"
            f"<td><b>{_match_link(far_record.get('match_id'), str(far_record['distance']) + ' m', depth, far_record.get('saison'))}</b> — "
            f"{_player_link(far_record['joueur'], depth)}" + (f' <span class="muted">({_type})</span>' if _type else "") + "</td>"
            f"<td>{(link_fn or _club_link)(far_record['adversaire'], depth=depth) if far_record.get('adversaire') else '—'} ({terrain})</td>"
            f"<td>{far_record.get('competition') or ''} — {far_record.get('saison') or ''}</td></tr>"
        )
    _rec_rem = getattr(records, "plus_grosse_remontee", None)
    if _rec_rem:
        terrain = _TERRAIN_LABELS.get(_rec_rem.get("terrain"), _rec_rem.get("terrain") or "")
        _n = _rec_rem["deficit"]
        rows.append(
            f"<tr><td>Plus grosse remontée</td>"
            f"<td><b>{_match_link(_rec_rem.get('match_id'), str(_rec_rem['score_pour']) + ' - ' + str(_rec_rem['score_contre']), depth, _rec_rem.get('saison'))}</b>"
            f" <span class=\"muted\">(mené de {_n} but{'s' if _n > 1 else ''})</span></td>"
            f"<td>{(link_fn or _club_link)(_rec_rem['adversaire'], depth=depth)} ({terrain})</td>"
            f"<td>{_rec_rem['competition']} — {_rec_rem['saison']}</td></tr>"
        )
    for libelle, rec in (("Meilleure série de victoires", records.serie_victoires),
                         ("Meilleure série d'invincibilité", records.serie_invincibilite),
                         ("Pire série de défaites", getattr(records, "serie_defaites", None)),
                         ("Pire série sans victoire", getattr(records, "serie_non_victoire", None))):
        if not rec:
            continue
        periode = rec["debut"] if rec["debut"] == rec["fin"] else f"{rec['debut']} → {rec['fin']}"
        rows.append(
            f"<tr><td>{libelle}</td>"
            f"<td><b>{rec['nb']}</b> match{'s' if rec['nb'] > 1 else ''}</td>"
            f"<td>—</td><td>{periode}</td></tr>"
        )
    if not rows:
        return ""
    return f"""
    <h3>{titre}</h3>
    <div class=\"card\">
      <table>
        <tr><th>Record</th><th>Score / Série</th><th>Adversaire</th><th>Compétition / Saison</th></tr>
        {"".join(rows)}
      </table>
    </div>
    """


def _seasons_label(seasons, limit=6):
    """'24/25, 26/27' (+N si trop long)."""
    txt = ", ".join(seasons[:limit])
    return txt + (f" (+{len(seasons) - limit})" if len(seasons) > limit else "")


# 11.2.4 : + `part` ("saisons" / "transferts" / None = les deux) pour ranger les records de
# saison dans le Bloc Résultats et les records de transferts dans le Bloc Joueurs.
def _records_saisons_html(ext, transfers, depth=1, part=None):
    """11.1.8 : blocs \"Records de saison\" (pire place, plus longue période sans titre,
    meilleure saison en points / attaque / défense) et \"Records de transferts\" (plus
    gros transfert entrant et sortant) de l'onglet Record. `ext` = 
    club_rank_history.club_extended_records, `transfers` = club_rank_history.transfer_records."""
    rows = []
    ext = ext or {}
    worst = ext.get("worst")
    if worst:
        rows.append(f"<tr><td>Pire classement</td><td><b>{_ordinal_fr(worst['rank'])}</b>"
                    f" <span class=\"award-meta\">/ {worst['size']}</span></td>"
                    f"<td>{worst['division']}</td><td>{_seasons_label(worst['seasons'])}</td></tr>")
    drought = ext.get("drought") or {}
    for libelle, rec in (("Plus longue période sans titre de champion", drought.get("champion")),
                         ("Plus longue période sans aucun trophée", drought.get("any"))):
        if not rec:
            continue
        periode = rec["debut"] if rec["debut"] == rec["fin"] else f"{rec['debut']} → {rec['fin']}"
        if rec.get("ongoing"):
            periode += ' <span class=\"award-meta\">(en cours)</span>'
        rows.append(f"<tr><td>{libelle}</td><td><b>{rec['nb']}</b> saison{'s' if rec['nb'] > 1 else ''}</td>"
                    f"<td>—</td><td>{periode}</td></tr>")
    for libelle, rec, unite in (("Meilleure saison en points", ext.get("best_points"), "pts"),
                                ("Meilleure attaque", ext.get("best_attack"), "buts marqués"),
                                ("Meilleure défense", ext.get("best_defense"), "buts encaissés")):
        if not rec:
            continue
        matchs = f" en {rec['played']} matchs" if rec.get("played") else ""
        rows.append(f"<tr><td>{libelle}</td><td><b>{rec['value']}</b> {unite}"
                    f"<span class=\"award-meta\">{matchs}</span></td>"
                    f"<td>{rec['division']}</td><td>{_seasons_label(rec['seasons'])}</td></tr>")
    out = ""
    # 11.2.4 : part == "transferts" -> on n'affiche pas les records de saison ici.
    if rows and part != "transferts":
        out += f"""
    <h3>Records de saison</h3>
    <div class=\"card\">
      <table>
        <tr><th>Record</th><th>Valeur</th><th>Division</th><th>Saison(s)</th></tr>
        {"".join(rows)}
      </table>
    </div>
    """
    def _other(club):
        if club in (None, ""):
            return "—"
        return club if club in _NON_CLUB_NAMES else _club_link(club, depth=depth)
    t_rows = []
    transfers = transfers or {}
    for libelle, e, autre_label in (("Plus gros transfert entrant", transfers.get("in"), "de"),
                                    ("Plus gros transfert sortant", transfers.get("out"), "vers")):
        if not e:
            continue
        t_rows.append(f"<tr><td>{libelle}</td><td><b>{e['montant']}</b>&nbsp;M€</td>"
                      f"<td>{_player_link(e['joueur'], depth)}</td>"
                      f"<td>{'depuis' if autre_label == 'de' else 'vers'} {_other(e.get(autre_label))} — {e['season']}</td></tr>")
    # 11.2.4 : part == "saisons" -> on n'affiche pas les records de transferts ici.
    if t_rows and part != "saisons":
        out += f"""
    <h3>Records de transferts</h3>
    <div class=\"card\">
      <table>
        <tr><th>Record</th><th>Montant</th><th>Joueur</th><th>Club / Saison</th></tr>
        {"".join(t_rows)}
      </table>
    </div>
    """
    return out


def _records_age_html(records, entity_label="du club"):
    """Bloc HTML des records d'âge d'un club ou d'une sélection : le plus jeune
    et le plus vieux joueur à avoir disputé au moins un match sous ses
    couleurs (cf. match.py::RecordsAge, déjà retrouvé par l'appelant via
    get_records_age()). Même style que le Top 5 (_top_5_registre_html) ;
    `entity_label` vaut "du club" ou "de la sélection"."""
    if records is None:
        return ""
    lignes = (
        ("Plus jeune joueur", records.plus_jeune),
        ("Plus vieux joueur", records.plus_vieux),
    )
    rows = "".join(
        f"""<tr>
          <td>{libelle}</td>
          <td>{_player_link(rec['joueur'], depth=1)}</td>
          <td><b>{rec['age']}</b> ans</td>
          <td>{rec['saison']}</td>
        </tr>"""
        for libelle, rec in lignes if rec
    )
    if not rows:
        return ""
    return f"""
    <h3>Records d'Âge {entity_label}</h3>
    <div class="card">
      <table>
        <tr><th>Record</th><th>Joueur</th><th>Âge</th><th>Saison</th></tr>
        {rows}
      </table>
    </div>
    """


def _club_palmares_html(name, winners_list):
    """Trophées gagnés par le club sur toute l'histoire simulée, à partir de
    sa TrophyCabinet (accumulée saison après saison dans la liste `winners`)
    — page dédiée "Palmarès" (10.2.1 : ne contient plus les classements
    internes, déplacés dans _club_classements_html / page "Classements des
    Joueurs")."""
    cabinet = next((w for w in (winners_list or []) if w.nom == name), None)
    if not cabinet:
        return """
        <h2>Palmarès</h2>
        <div class="card">Aucun trophée remporté à ce jour.</div>
        """
    total = cabinet.get_trophies()
    summary_rows = [
        ("Ligue des Champions (UCL)", cabinet.ucl),
        ("Ligue Europa (UEL)", cabinet.uel),
        ("Ligue Europa Conférence (UECL)", cabinet.uecl),
        ("Supercoupe d'Europe (USC)", cabinet.usc),
        ("Championnats nationaux (total)", cabinet.champ),
        ("Coupes nationales (total)", cabinet.cupn),
        ("Supercoupes nationales (total)", cabinet.sup_cupn),
    ]
    summary_html = "".join(
        f"<tr><td>{label}</td><td>{count}</td></tr>" for label, count in summary_rows if count
    )
    return f"""
    <h2>Palmarès (toute l'histoire du club)</h2>
    <div class="card">
      <div class="award-title">Total</div>
      <div class="award-name">{total} trophée{'s' if total > 1 else ''}</div>
      {f"<table>{summary_html}</table>" if summary_html else ""}
    </div>
    """


def _club_classements_html(name, top_scorers_registre=None, top_passers_registre=None, top_matchs_registre=None, top_captains_registre=None, top_trophies_registre=None, age_records_registre=None, club_records_registre=None, contexts=None, players=None, context=None):
    """Classements internes du club (top 5 buteurs/passeurs/matchs/capitanat/
    trophées, records d'âge) — page dédiée "Classements des Joueurs" (10.2.1 :
    anciennement fusionnés avec le bloc "Palmarès", cf. _club_palmares_html)."""
    top_5_html = _top_5_scorers_html(get_top_buteurs(top_scorers_registre, name), entity_label="du club")
    top_5_passers_html = _top_5_passers_html(get_top_passeurs(top_passers_registre, name), entity_label="du club")
    top_5_matchs_html = _top_5_matchs_html(get_top_matchs(top_matchs_registre, name), entity_label="du club")
    top_5_captains_html = _top_5_captains_html(get_top_capitanat(top_captains_registre, name), entity_label="du club")
    top_5_trophies_html = _top_5_trophies_html(get_top_trophees(top_trophies_registre, name), entity_label="du club")
    age_records_html = _records_age_html(get_records_age(age_records_registre, name), entity_label="du club")
    # v13.5.11 : record « but le plus lointain » du club (registre club_far_goals) pour la ligne du tableau des records, et Top 5 du club
    _far_entry = far_goals.get_far_goals((context or {}).get("club_far_goals"), name)
    club_records_html = _records_club_html(get_records_club(club_records_registre, name),
                                           far_record=_far_entry.record() if _far_entry else None)   # 11.1.5 ; v13.5.11 : + far_record
    # 11.1.8 : records de saison (pire place, disette, points/attaque/défense) et de transferts.
    ext = club_rank_history.club_extended_records(contexts, name) if contexts else {}
    transfers = club_rank_history.transfer_records(_club_transfer_events(name, players, context or {})) if players else {}
    # 11.2.4 : records de saison -> Bloc Résultats ; records de transferts -> Bloc Joueurs.
    saisons_html = _records_saisons_html(ext, transfers, part="saisons")
    transferts_html = _records_saisons_html(ext, transfers, part="transferts")
    # 11.2.1 : « Bilan du club » (matchs, V/N/D, buts) en haut de l'onglet Record.
    bilan_html = _bilan_html(nation_history.all_time_summary(contexts, name, "club_match_events"), "Bilan du club") if contexts else ""
    # 11.2.4 : onglet Record découpé en 2 gros blocs (cf. _record_bloc_html) :
    #   - Bloc Résultats : bilan, records du club, records de saison ;
    #   - Bloc Joueurs   : records de transferts, Top 5 (buteurs, passeurs, matchs, capitanat,
    #                      trophées) et records d'âge.
    # (11.1.0 : de l'air sous chaque sous-bloc, géré par _record_bloc_html.)
    # 11.2.6 : Top 3 Adversaires Favoris / Victimes Préférées / Bêtes Noires dans le Bloc Résultats.
    opponents_html = _opponents_tops_html(
        nation_history.opponent_rankings(contexts, name, "club_match_events")) if contexts else []
    bloc_resultats = _record_bloc_html("📊 Résultats", [bilan_html, club_records_html, saisons_html, *opponents_html], "bloc-resultats")
    # v13.5.5 : Top 5 des buts les plus rapides du club (registre club_fast_goals, rempli depuis la saison jouée en 13.5.5)
    top_5_fast_html = _top_5_fast_goals_html(
        fast_goals.get_fast_goals((context or {}).get("club_fast_goals"), name), entity_label="du club")
    # v13.5.11 : Top 5 des buts les plus lointains du club (registre club_far_goals, rempli depuis la saison jouée en 13.5.11)
    top_5_far_html = _top_5_far_goals_html(_far_entry, entity_label="du club")
    bloc_joueurs = _record_bloc_html("👤 Joueurs", [transferts_html, top_5_html, top_5_passers_html, top_5_fast_html, top_5_far_html,
                                                     top_5_matchs_html, top_5_captains_html, top_5_trophies_html, age_records_html], "bloc-joueurs")
    return bloc_resultats + bloc_joueurs


def _money(value):
    """Formate un montant en M€ arrondi à 2 décimales (évite les suites de
    virgule dues aux imprécisions de flottant accumulées dans economy.py)."""
    return f"{value:.2f}"


def _finance_movements_table_html(mouvements, depth=1):
    """Table HTML d'une liste de mouvements financiers (cf. economy.py::
    credit/_apply). Colonne "Joueur" affichée uniquement pour les mouvements
    de transfert (clé "player" du mouvement), avec lien vers sa fiche."""
    rows = "".join(
        f'<tr><td>{m["label"]}</td>'
        f'<td>{_player_link(m["player"], depth=depth) if m.get("player") else "—"}</td>'
        f'<td class="{"money-pos" if m["montant"] >= 0 else "money-neg"}">{m["montant"]:+.2f} M€</td></tr>'
        for m in mouvements
    )
    return f'<table><tr><th>Mouvement</th><th>Joueur</th><th>Montant</th></tr>{rows}</table>'


def _club_buyout_html(name, context):
    """Bloc "Rachats" (quand le club a été racheté par une marque/un
    investisseur) — affiché sur la page dédiée "Finances" depuis la 10.2.1
    (auparavant sur la page principale de la fiche club)."""
    buyout_events = (context.get("club_buyout_history") or {}).get(name, [])
    if not buyout_events:
        return ""
    latest = buyout_events[-1]
    badge = f'<span class="badge badge-champion">Racheté par {latest["marque"]} ({latest["season"]})</span>'
    rows = "".join(f"<tr><td>{e['season']}</td><td>{e['marque']}</td></tr>" for e in reversed(buyout_events))
    return f"""
    <h2>Rachats</h2>
    <div class="card">
      {badge}
      <table><tr><th>Saison</th><th>Marque</th></tr>{rows}</table>
    </div>
    """


def _club_group_html(name, depth=1):
    """Bloc "Groupe multi-clubs" (10.4.0, cf. football_groups.py) : nom du
    groupe, rôle du club dans la hiérarchie (flagship ou satellite) et liens
    vers les autres clubs du groupe. Vide si le club n'appartient à aucun
    groupe -- affiché sur la page dédiée "Finances", comme les rachats
    (cf. _club_buyout_html)."""
    groupe = football_groups.group_of(name)
    if not groupe:
        return ""
    rang = football_groups.rank_of(name)
    role = "Flagship" if rang == 1 else f"Satellite (rang {rang})"
    _parent = football_groups.reserve_parent_in_group(name)   # 10.9.0
    if _parent:
        role = f"Équipe réserve de {_club_link(_parent, depth=depth)}"
    autres = football_groups.group_members(name)
    if autres:
        items = "".join(
            f"<li>{_club_link(m, depth=depth)}" + (" — Flagship" if football_groups.is_flagship(m) else (" — Équipe réserve" if football_groups.reserve_parent_in_group(m) else "")) + "</li>"
            for m in autres
        )
        membres_html = f"<ul>{items}</ul>"
    else:
        membres_html = "<p>Aucun autre club recensé dans ce groupe.</p>"
    return f"""
    <h2>Groupe multi-clubs</h2>
    <div class="card">
      <div><strong>{groupe}</strong> — {role}</div>
      {membres_html}
    </div>
    """


# ------------------------------------------------------------------
# v13.2.0 : RIVALITÉS ENTRE CLUBS (cf. rivalries.py) -- affichage dans les fiches de championnat
# (page de saison + fiche « Aperçu ») et dans la fiche club.
# ------------------------------------------------------------------
# v13.2.0 : {clé de fiche de championnat ("champ_<clé>"): [noms des clubs de la division 1]}, rempli par generate_report()
# avant l'émission des fiches de compétition (la fiche « Aperçu » n'a pas d'autre moyen de connaître les clubs du championnat).
_LEAGUE_CLUBS = {}

_RIVALRY_RANG_STYLE = {   # v13.2.0 : pastille de rang (1 = majeure ... 3 = mineure)
    1: "background:#7a2630;color:#ffd0d4",
    2: "background:#8a5a1c;color:#ffe2b8",
    3: "background:#3b4658;color:#cdd6e6",
}
_RIVALRY_TYPE_ICON = {"geographique": "🏙️", "sportive": "⚔️"}
_RIVALRY_TREND_STYLE = {"↑": "color:#6fd08c", "↓": "color:#ff8a8a", "=": "opacity:.6"}


def _rivalry_rang_badge(rang, label):
    # v13.2.0
    style = _RIVALRY_RANG_STYLE.get(rang, "")
    return f'<span class="badge" style="{style}">{rang} · {label}</span>'


def _rivalry_type_html(type_, label):
    # v13.2.0
    return f'{_RIVALRY_TYPE_ICON.get(type_, "")} {label}'


def _rivalry_trend_html(trend):
    # v13.2.0
    return f'<span style="{_RIVALRY_TREND_STYLE.get(trend, "")}">{trend}</span>'


def _club_rivalries_html(name, depth=1):
    """v13.2.0 : section « Rivalités » de la fiche club : rivaux actuels (type, rang, intensité, tendance) et
    dernières évolutions (nouveau rang, naissance, extinction). Vide si le club n'a aucune rivalité."""
    rows = rivalries.rivalries_of(name)
    if not rows:
        return ""
    body = "".join(
        f"<tr><td>{_club_link(r['adversaire'], depth)}</td>"
        f"<td>{_rivalry_type_html(r['type'], r['type_label'])}</td>"
        f"<td>{_rivalry_rang_badge(r['rang'], r['rang_label'])}</td>"
        f"<td>{r['intensite']} / 100</td>"
        f"<td>{_rivalry_trend_html(r['tendance'])}</td>"
        f"<td>{_esc(r['nom'] or '')}</td></tr>"
        for r in rows
    )
    events = rivalries.history_of(name, limit=8)
    _EV = {"monte": "monte au rang {to}", "descend": "descend au rang {to}", "nait": "naît (rang {to})",
           "eteinte": "s'éteint", "renait": "renaît (rang {to})"}
    ev_html = ""
    if events:
        lis = ""
        for e in events:
            autre = e["b"] if e["a"].strip() == name.strip() else e["a"]
            txt = _EV.get(e["event"], e["event"]).format(to=(e.get("detail") or "").split("->")[-1].replace("rang", "").strip() or "?")
            lis += (f"<li>{e['season']} — rivalité {'sportive' if e['type'] == 'sportive' else 'géographique'} avec "
                    f"{_club_link(autre, depth)} : {txt}</li>")
        ev_html = f"<h3>Évolutions récentes</h3><ul>{lis}</ul>"
    # v13.2.1 : la note « Géographique : derby local, fixe. Sportive : ... » sous le tableau est supprimée
    return f"""
    <h2>Rivalités</h2>
    <div class="card">
      <table>
        <tr><th>Rival</th><th>Type</th><th>Rang</th><th>Intensité</th><th></th><th>Nom</th></tr>
        {body}
      </table>
      {ev_html}
    </div>
    """


def _league_rivalries_html(club_names, depth=1):
    """v13.2.0 : section « Rivalités » d'une fiche de championnat : rivalités entre clubs DU championnat (triées par rang),
    v13.2.1 : le bloc « Rivalités majeures avec d'autres championnats » est supprimé. Vide si le championnat n'en a aucune."""
    if not club_names:
        return ""
    names = [n.strip() for n in club_names]
    inside = rivalries.rivalries_among(names)
    # v13.2.1 : calcul des rivalités « hors championnat » supprimé (bloc retiré de la page)
    if not inside:
        return ""
    def _row(a, b, r):
        return (f"<tr><td>{_club_link(a, depth)} – {_club_link(b, depth)}</td>"
                f"<td>{_rivalry_type_html(r['type'], r['type_label'])}</td>"
                f"<td>{_rivalry_rang_badge(r['rang'], r['rang_label'])}</td>"
                f"<td>{r['intensite']} / 100</td><td>{_rivalry_trend_html(r['tendance'])}</td>"
                f"<td>{_esc(r['nom'] or '')}</td></tr>")
    head = "<tr><th>Rivalité</th><th>Type</th><th>Rang</th><th>Intensité</th><th></th><th>Nom</th></tr>"
    html = "<h2>Rivalités</h2>"
    if inside:
        html += (f'<div class="card"><b>Entre clubs du championnat ({len(inside)})</b>'
                 f"<table>{head}{''.join(_row(r['club_a'], r['club_b'], r) for r in inside)}</table></div>")
    # v13.2.1 : bloc « Rivalités majeures avec d'autres championnats » supprimé
    html += ('<div class="career-note">Rang 1 : majeure · 2 : importante · 3 : mineure. Les rivalités géographiques sont fixes ; '
             "les rivalités sportives évoluent avec les confrontations et les transferts.</div>")
    return html


_RESERVE_ROLES = {"A": "Équipe première", "B": "Équipe 2", "C": "Équipe 3", "D": "Équipe 4",
                  "U21": "Équipe U21 (réserve de jeunes)"}   # v12.5.0


def _team_card_html(team, letter, current, context, player_list, depth=1):
    """Encart de présentation d'une équipe d'un même club (onglet "Autres
    équipes") : division/classement de la saison, taille d'effectif, note
    moyenne, âge moyen, valeur, meilleur joueur."""
    squad = [p for p in (player_list or []) if getattr(p, "club", None) == team]
    # v12.5.0 : équipe U21 -> carte dédiée (championnat U21 / Youth League, coach, effectif détaillé)
    if u21_teams.is_u21(team):
        return _u21_card_html(team, letter, current, context, squad, depth)
    results, _ = _club_domestic_results(team, context.get("domestic_leagues"))
    if results:
        r = results[0]
        comp = f"{r['competition']} — {r['rank']}e / {r['total']} ({r['points']} pts)"
        badges = "".join(
            f' <span class="badge {"badge-champion" if st == "Champion" else "badge-promoted" if st == "Promu" else "badge-relegated"}">{st}</span>'
            for st in r["status"]
        )
    else:
        comp, badges = "Championnat non disponible", ""
    if squad:
        avg_note = sum(p.note for p in squad) / len(squad)
        avg_age = sum(p.age for p in squad) / len(squad)
        valeur = round(sum(p.valeur for p in squad), 2)   # v12.4.1 : arrondi 0.00
        best = max(squad, key=lambda p: p.note)
        best_html = f"{_player_link(best.name, depth=depth)} <small>({best.post.abrv}, {best.note})</small>"
        stats = f"""
        <div><span>Effectif</span>{len(squad)} joueurs</div>
        <div><span>Note moyenne</span>{avg_note:.1f} / 100</div>
        <div><span>Âge moyen</span>{avg_age:.1f} ans</div>
        <div><span>Valeur</span>{valeur:.2f}&nbsp;M€</div>  <!-- v12.4.1 : 0.00 -->
        <div style="grid-column: 1 / -1"><span>Meilleur joueur</span>{best_html}</div>"""
    else:
        stats = '<div style="grid-column: 1 / -1">Effectif indisponible.</div>'
    name_html = team if current else _club_link(team, depth=depth)
    return f"""
    <div class="team-card{' current' if current else ''}">
      <div class="team-head">
        <div class="team-letter">{letter}</div>
        <div>
          <div class="team-name">{name_html}</div>
          <div class="team-role">{_RESERVE_ROLES.get(letter, f"Équipe {letter}")}{' — fiche actuelle' if current else ''}</div>
        </div>
      </div>
      <div class="team-comp">{comp}{badges}</div>
      <div class="team-stats">{stats}</div>
    </div>"""


# v12.5.0 : carte d'une équipe U21 dans l'onglet « Autres équipes »
def _u21_card_html(team, letter, current, context, squad, depth=1):
    coach = next((c for c in (context.get("coach_list") or []) if getattr(c, "club", None) == team), None)
    coach_html = f"{coach.name} <small>(note {coach.note})</small>" if coach else "Pas de coach"
    comps = (context.get("u21_competitions") or {}).get(team) or []
    comp_html = "<br>".join(comps) if comps else "Ne joue pas de compétition cette saison (onze incomplet ou saison de création)"
    if squad:
        avg_note = sum(p.note for p in squad) / len(squad)
        avg_age = sum(p.age for p in squad) / len(squad)
        valeur = round(sum(p.valeur for p in squad), 2)
        over = sum(1 for p in squad if p.age > u21_teams.U21_OVERAGE_AGE)
        rows = "".join(
            f'<tr><td>{_player_link(p.name, depth=depth)}</td><td>{p.post.abrv}</td><td>{p.age}</td>'
            f'<td>{p.note}</td><td>{p.valeur:.2f}</td></tr>'
            for p in sorted(squad, key=lambda p: (-p.note, p.name)))
        stats = f"""
        <div><span>Effectif</span>{len(squad)} joueurs</div>
        <div><span>Note moyenne</span>{avg_note:.1f} / 100</div>
        <div><span>Âge moyen</span>{avg_age:.1f} ans ({over} de plus de 21 ans)</div>
        <div><span>Valeur</span>{valeur:.2f}&nbsp;M€</div>
        <div style="grid-column: 1 / -1"><span>Coach</span>{coach_html}</div>
        <div style="grid-column: 1 / -1"><details><summary>Voir l'effectif</summary>
          <table class="table-compact"><thead><tr><th>Joueur</th><th>Poste</th><th>Âge</th><th>Note</th><th>Valeur (M€)</th></tr></thead>
          <tbody>{rows}</tbody></table></details></div>"""
    else:
        stats = f'<div style="grid-column: 1 / -1">Pas encore d\'effectif (l\'équipe première doit d\'abord atteindre son effectif minimum).</div><div style="grid-column: 1 / -1"><span>Coach</span>{coach_html}</div>'
    return f"""
    <div class="team-card{' current' if current else ''}" id="u21">
      <div class="team-head">
        <div class="team-letter">{letter}</div>
        <div>
          <div class="team-name">{team}</div>
          <div class="team-role">{_RESERVE_ROLES.get(letter, "Équipe U21")} — pas un club</div>
        </div>
      </div>
      <div class="team-comp">{comp_html}</div>
      <div class="team-stats">{stats}</div>
    </div>"""


def _reserve_history_html(family_names, context, depth=1):
    """Historique des mouvements entre les équipes d'un même club : joueurs
    promus/relégués (cf. reserve_teams.run) et promotions de division
    annulées (cf. reserve_teams.resolve_divisions), saison la plus récente
    d'abord."""
    fam = set(family_names)
    events = []
    for e in context.get("reserve_team_history") or []:
        if e.get("type") == "correction":
            if e.get("club_a") in fam or e.get("club_b") in fam:
                events.append(e)
        elif e.get("de") in fam or e.get("vers") in fam:
            events.append(e)
    if not events:
        return '<div class="card">Aucun mouvement enregistré entre ces équipes pour le moment.</div>'
    rows = ""
    for e in reversed(events):
        if e["type"] == "promotion":
            badge = '<span class="badge badge-promoted">Promu</span>'
            detail = f'{_player_link(e["joueur"], depth=depth)} ({e["poste"]}) : {_club_link(e["de"], depth=depth)} &rarr; {_club_link(e["vers"], depth=depth)}'
            if e.get("motif"):
                detail += f' <span style="opacity:.65">({e["motif"]})</span>'
        elif e["type"] == "relegation":
            badge = '<span class="badge badge-relegated">Relégué</span>'
            detail = f'{_player_link(e["joueur"], depth=depth)} ({e["poste"]}) : {_club_link(e["de"], depth=depth)} &rarr; {_club_link(e["vers"], depth=depth)}'
            if e.get("motif"):
                detail += f' <span style="opacity:.65">({e["motif"]})</span>'
        elif e["type"] == "jeune":
            badge = '<span class="badge badge-promoted">Jeune</span>'
            detail = f'{_player_link(e["joueur"], depth=depth)} ({e["poste"]}) intègre {_club_link(e["vers"], depth=depth)}'
        elif e["type"] == "correction" and e.get("action") == "relegation_forcee":
            badge = '<span class="badge badge-relegated">Descente forcée</span>'
            detail = (f'{_club_link(e["club_b"], depth=depth)} relégué de force ({e["regle"]}) : '
                      f'{_club_link(e["remplacant"], depth=depth)} est repêché à sa place')
        elif e["type"] == "correction":
            badge = '<span class="badge badge-finalist">Montée annulée</span>'
            detail = (f'Promotion de {_club_link(e["club_b"], depth=depth)} annulée ({e["regle"]}) : '
                      f'{_club_link(e["remplacant"], depth=depth)} monte à sa place')
        else:
            continue
        rows += f'<tr><td>{e["season"]}</td><td>{badge}</td><td>{detail}</td></tr>'
    return f"""
    <div class="card">
      <table class="table-compact">
        <thead><tr><th>Saison</th><th>Type</th><th>Détail</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>"""


# v12.9.0 : ---- centre de formation : bloc de l'onglet « Autres équipes » ----
def _academy_color(note):
    """v12.9.0 : couleur de la jauge selon la note du centre."""
    if note >= 80:
        return "#3fb27f"
    if note >= 65:
        return "#7bc96f"
    if note >= 45:
        return "#d8b04a"
    if note >= 30:
        return "#e08a45"
    return "#d0605e"


def _academy_block_html(name, famille, context):
    """v12.9.0 : encart « Centre de formation » en tête de l'onglet « Autres équipes » : note du centre (1-100), appréciation,
    rang parmi les clubs, évolution des dernières saisons et équipe qui accueille les jeunes (la plus basse de la hiérarchie).
    Vide si la partie n'a pas (encore) de note pour ce club (ancienne sauvegarde) ou si le module est désactivé."""
    registre = (context or {}).get("club_academy") or {}
    if not academy.ENABLED or not registre:
        return ""
    entry = registre.get(academy.root_club(name))
    if not entry:
        return ""
    note = int(entry["note"])
    rang = 1 + sum(1 for e in registre.values() if e["note"] > note)
    hist = entry.get("hist") or []
    evol = " → ".join(str(n) for _s, n in hist[-8:])
    evol_html = (f'<div class="acad-meta">Évolution ({hist[-min(8, len(hist))][0]} → {hist[-1][0]}) : {evol}</div>'
                 if len(hist) > 1 else "")
    accueil = famille[-1][0] if famille else None
    accueil_html = (f'<div class="acad-meta">Les jeunes sortis du centre rejoignent l\'équipe la plus basse du club : '
                    f'{accueil if accueil == name else _club_link(accueil, depth=1)}.</div>') if accueil else ""
    return f"""
  <h2>Centre de formation</h2>
  <div class="card">
    <div class="acad-head">
      <div class="acad-note">{note}<small> / 100 — {academy.label_of(note)}</small></div>
      <div class="acad-meta">{rang}{"er" if rang == 1 else "e"} sur {len(registre)} clubs</div>   <!-- v12.9.0 -->
    </div>
    <div class="acad-bar"><div class="acad-fill" style="width:{note}%;background:{_academy_color(note)}"></div></div>
    <div class="acad-meta">Plus la note est haute, meilleurs sont la valeur de départ et le potentiel des jeunes générés chaque été.</div>
    {accueil_html}
    {evol_html}
  </div>"""


# v12.9.0 : ---- centre de formation : ligne de formation en tête de l'onglet « Évolution » de la fiche joueur ----
def _player_formation_html(p):
    """v12.9.0 : « Formé au centre de formation de <club> » pour un joueur généré par un centre (p.formation posé par
    academy.form_youth) ; vide pour les joueurs de la base, les regens et les anciennes sauvegardes."""
    f = getattr(p, "formation", None)
    if not f:
        return ""
    note = f.get("note")
    return (f'\n  <div class="card formation-line">🎓 Formé au centre de formation de {_club_link(f.get("club"), depth=1)} '
            f'— note du centre {note} / 100 ({academy.label_of(note)}), saison {f.get("saison")}</div>\n')


def _club_autres_page_html(name, season_label, context, player_list, back_href):
    """Page dédiée autres/<slug>.html ("Autres équipes", 10.5.0) : encarts de
    présentation des équipes A / B / C... du même club (cf.
    reserve_teams.family_of) et historique des mouvements entre elles."""
    famille = reserve_teams.family_of(name) or u21_teams.family_of(name)   # v12.5.0 : + équipe U21
    if not famille:
        body = '<div class="card">Ce club n\'a pas d\'autre équipe (ni équipe 2, ni U21, ni équipe première).</div>'
    else:
        cards = "".join(
            _team_card_html(team, letter, team == name, context, player_list)
            for team, letter in famille
        )
        history = _reserve_history_html([t for t, _ in famille], context)
        academy_html = _academy_block_html(name, famille, context)   # v12.9.0 : note du centre de formation
        body = f"""
  {academy_html}
  <h2>Équipes du club</h2>
  <div class="team-cards">{cards}</div>
  <h2>Historique des mouvements</h2>
  {history}"""
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Autres équipes — {name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Autres équipes du club</div>
  {_club_tab_bar_html(name, "autres")}
  {body}
  <footer>ProFootball2026 — fiche club</footer>
</div>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# 10.9.0 : onglet « Transferts » de la fiche club -- traçabilité des transferts
# payants, des départs/arrivées libres et des promotions/relégations A <-> B.
# ---------------------------------------------------------------------------
_TRANSFER_MOTIF_LABELS = {
    "fin_contrat": "Fin de contrat",
    "vente_dernier_an": "Vente : dernière année de contrat",
    "vente_mercato": "Vente (mercato)",
    "temps_jeu": "Manque de temps de jeu",
    "reputation": "Réputation",
    "retour_pays": "Retour au pays natal",
    "concurrence_poste": "Concurrence de poste",
    "brassard": "Envie de brassard",
    "ambition": "Soif de trophées",
    "nouvelle_star": "Recrutement club (renfort de poste)",
    "doublure_avenir": "Recrutement club (doublure d'avenir)",
    "succession_rotation": "Recrutement club (succession)",
    "surplus_effectif": "Contrat résilié (effectif plein)",
    "option_achat": "Option d'achat levée (fin de prêt)",   # v12.3.2
    # v12.12.0 : transfert fait en levant une clause de rachat (cf. buyback.py)
    "clause_rachat": "Clause de rachat levée",
}


# v12.3.1 : motifs de prêt (cf. loans.MOTIFS) pour les onglets Transferts club / joueur
_LOAN_MOTIF_LABELS = {
    "temps_jeu": "Prêt : manque de temps de jeu",
    "surplus": "Prêt : surplus à son poste",
    "developpement": "Prêt : développement (jeune à fort potentiel)",   # v12.3.1
    "ecarte": "Prêt : écarté par le coach",   # v12.3.6
}


def _transfer_reason(t):
    """Raison affichée d'un transfert enregistré dans Player.transfer_history :
    motif explicite si présent, sinon déduit du libellé de type (anciens
    enregistrements, départs volontaires)."""
    motif = t.get("motif")
    if motif in _TRANSFER_MOTIF_LABELS:
        return _TRANSFER_MOTIF_LABELS[motif]
    typ = t.get("type") or ""
    if typ.startswith("Départ volontaire (") and typ.endswith(")"):
        return "Départ volontaire : " + typ[len("Départ volontaire ("):-1]
    if typ.startswith("Signature libre"):
        return "Agent libre recruté"
    if typ.startswith("Transfert libre"):
        return "Fin de contrat"
    if typ.startswith("Transfert payant"):
        return "Transfert (mercato)"
    return "—"


def _club_transfer_events(name, players, context):
    """Tous les mouvements où `name` est le club de départ ou d'arrivée :
    dicts {season, sens, joueur, de, vers, type, montant, raison}, plus
    récents d'abord. Sources : Player.transfer_history (payants, libres) et le
    journal reserve_team_history (promotion / relégation A <-> B)."""
    events, seen, seq = [], set(), 0
    for p in players:
        if id(p) in seen:
            continue
        seen.add(id(p))
        for t in getattr(p, "transfer_history", None) or []:
            if t.get("de") != name and t.get("vers") != name:
                continue
            seq += 1
            events.append({
                "season": t.get("saison") or "", "seq": seq, "sens": "Arrivée" if t.get("vers") == name else "Départ",
                "joueur": p.name, "de": t.get("de"), "vers": t.get("vers"), "type": t.get("type") or "Transfert",
                "montant": t.get("montant") or 0, "valeur": t.get("valeur"), "commission": t.get("commission") or 0, "raison": _transfer_reason(t),
            })
    # v12.3.1 : prêts (cf. loans.py, Player.loan_history) -- 4 mouvements gratuits : « Prêt sortant » (club
    # propriétaire) / « Prêt entrant » (club d'accueil) à la saison du prêt, puis « Retour de prêt » (propriétaire) /
    # « Fin de prêt » (accueil) à la saison du retour. Sens à part : ils ne comptent ni en arrivée/départ ni en €.
    seen_loans = set()
    for p in players:
        if id(p) in seen_loans:
            continue
        seen_loans.add(id(p))
        for l in getattr(p, "loan_history", None) or []:
            if l.get("de") != name and l.get("vers") != name:
                continue
            raison = _LOAN_MOTIF_LABELS.get(l.get("motif"), "Prêt")
            if l.get("groupe"):   # v12.3.4 : prêt entre clubs d'un même groupe de football
                raison += f" · même groupe ({l['groupe']})"
            bilan = ""
            if l.get("matchs") is not None:
                bilan = f" · bilan : {l['matchs']} match(s), {l.get('buts') or 0} but(s)"
            base = {"joueur": p.name, "montant": 0, "valeur": l.get("valeur"), "commission": 0}
            seq += 1
            events.append(dict(base, season=l.get("saison") or "", seq=seq,
                               sens="Prêt sortant" if l.get("de") == name else "Prêt entrant",
                               de=l.get("de"), vers=l.get("vers"), type="Prêt (1 saison)", raison=raison))
            # v12.3.2 : prêt suivi d'un achat -> pas de « retour » : le transfert définitif (motif option_achat) le remplace
            if l.get("retour") and not l.get("achat"):
                seq += 1
                events.append(dict(base, season=l["retour"], seq=seq,
                                   sens="Retour de prêt" if l.get("de") == name else "Fin de prêt",
                                   de=l.get("vers"), vers=l.get("de"), type="Retour de prêt",
                                   raison="Fin du prêt" + bilan))
    for e in context.get("reserve_team_history") or []:
        if e.get("type") not in ("promotion", "relegation"):
            continue
        if e.get("de") != name and e.get("vers") != name:
            continue
        seq += 1
        promo = e["type"] == "promotion"
        motif = e.get("motif") or ""
        events.append({
            "season": e.get("season") or "", "seq": seq,
            "sens": "Promotion" if promo else "Relégation", "joueur": e.get("joueur"),
            "de": e.get("de"), "vers": e.get("vers"),
            "type": "Promotion (équipe B → équipe A)" if promo else "Relégation (équipe A → équipe B)",
            "montant": 0, "raison": (motif[:1].upper() + motif[1:]) if motif else "—",
        })
    # v12.0.0 : sorties du centre de formation (jeunes d'une équipe B + complétion d'effectif, cf. squad_completion.py)
    # -- mouvement interne gratuit de type "jeune" (de=None), jusqu'ici visible seulement sur la fiche du joueur.
    for e in context.get("reserve_team_history") or []:
        if e.get("type") != "jeune" or e.get("vers") != name:
            continue
        seq += 1
        motif = e.get("motif") or ""
        events.append({
            "season": e.get("season") or "", "seq": seq, "sens": "Formation", "joueur": e.get("joueur"),
            "de": None, "vers": e.get("vers"), "type": "Sortie du centre de formation",
            "montant": 0, "raison": (motif[:1].upper() + motif[1:]) if motif else "Jeune formé au club (équipe B)",
        })
    events.sort(key=lambda e: (e["season"], e["seq"]), reverse=True)
    return events


def _transfer_price_cell(e):
    """Prix payé + écart à la valeur officielle (10.10.0, enchères) : « 62 M€
    (+24 % vs valeur) ». Sans valeur enregistrée (anciens transferts), prix seul."""
    if not e.get("montant"):
        return "—"
    txt = f'{e["montant"]}&nbsp;M€'
    val = e.get("valeur")
    if val and val > 0:
        pct = round((e["montant"] / val - 1) * 100)
        if pct:
            txt += f' <span class="award-meta">({pct:+d} % vs valeur)</span>'
    if e.get("commission"):
        txt = (f'<span title="Commission d\'agents payée par l\'acheteur en plus du prix : '
               f'{e["commission"]} M€">{txt}</span>')
    return txt


def _club_transferts_page_html(name, season_label, context, all_players, back_href):
    """Page dédiée transferts/<slug>.html (10.9.0) : historique complet, toutes
    saisons, des transferts payants, libres et des promotions/relégations
    entre équipes A et B du club, avec ancien / nouveau club, prix et raison."""
    events = _club_transfer_events(name, all_players, context)
    badge_class = {"Arrivée": "badge-promoted", "Départ": "badge-relegated",
                   "Promotion": "badge-promoted", "Relégation": "badge-relegated",
                   "Formation": "badge-finalist",   # v12.0.0
                   # v12.3.1 : prêts
                   "Prêt sortant": "badge-semi", "Prêt entrant": "badge-semi",
                   "Retour de prêt": "badge-finalist", "Fin de prêt": "badge-finalist"}
    def _club_cell(club):
        if club in (None, ""):
            return "—"
        return club if club in _NON_CLUB_NAMES else _club_link(club, depth=1)
    if not events:
        table = '<div class="card">Aucun transfert enregistré pour ce club pour le moment.</div>'
    else:
        th = lambda label, kind: f'<th class="sortable" data-type="{kind}" onclick="sortTable(this)">{label}</th>'
        # 10.10.0 : un gros bloc par saison (comme la page Finances), plus récente
        # d'abord ; dans un bloc : arrivées, départs, promotions, relégations, puis
        # prix décroissant.
        # v12.3.1 : + prêts sortants / entrants / retours / fins de prêt
        ordre = {"Arrivée": 0, "Départ": 1, "Promotion": 2, "Relégation": 3, "Formation": 4,   # v12.0.0 : + Formation
                 "Prêt entrant": 5, "Prêt sortant": 6, "Retour de prêt": 7, "Fin de prêt": 8}
        par_saison = {}
        for e in events:
            par_saison.setdefault(e["season"] or "", []).append(e)
        saisons = sorted((k for k in par_saison if k), reverse=True) + ([""] if "" in par_saison else [])
        blocs = ""
        for sais in saisons:
            evs = sorted(par_saison[sais], key=lambda e: (ordre[e["sens"]], -(e["montant"] or 0)))
            arrivees = sum(1 for e in evs if e["sens"] == "Arrivée")
            departs = sum(1 for e in evs if e["sens"] == "Départ")
            promos = sum(1 for e in evs if e["sens"] == "Promotion")
            relegs = sum(1 for e in evs if e["sens"] == "Relégation")
            formes = sum(1 for e in evs if e["sens"] == "Formation")   # v12.0.0
            depense = sum(e["montant"] or 0 for e in evs if e["sens"] == "Arrivée")
            recette = sum(e["montant"] or 0 for e in evs if e["sens"] == "Départ")
            bilan = round(recette - depense, 2)
            resume = f"{arrivees} arrivée(s) · {departs} départ(s)"
            if promos or relegs:
                resume += f" · {promos} promotion(s) · {relegs} relégation(s)"
            if formes:   # v12.0.0
                resume += f" · {formes} sortie(s) du centre de formation"
            # v12.3.1 : résumé des prêts de la saison
            p_in = sum(1 for e in evs if e["sens"] == "Prêt entrant")
            p_out = sum(1 for e in evs if e["sens"] == "Prêt sortant")
            p_back = sum(1 for e in evs if e["sens"] == "Retour de prêt")
            if p_in or p_out or p_back:
                resume += f" · {p_out} joueur(s) prêté(s) · {p_in} joueur(s) accueilli(s) en prêt"
                if p_back:
                    resume += f" · {p_back} retour(s) de prêt"
            resume += (f" &nbsp;|&nbsp; Dépensé : {_money(depense)} M€ · Encaissé : {_money(recette)} M€"
                       f" &rarr; Bilan : <strong>{bilan:+g} M€</strong>")
            rows = "".join(
                f'<tr><td><span class="badge {badge_class[e["sens"]]}">{e["sens"]}</span></td>'
                f'<td>{_player_link(e["joueur"], depth=1)}</td>'
                f'<td>{_club_cell(e["de"])}</td><td>{_club_cell(e["vers"])}</td>'
                f'<td>{e["type"]}</td>'
                f'<td data-value="{e["montant"]}">{_transfer_price_cell(e)}</td>'
                f'<td>{e["raison"]}</td></tr>'
                for e in evs
            )
            blocs += f"""
    <div class="card">
      <h3>Saison {sais or "inconnue"}</h3>
      <div>{resume}</div>
      <table class="table-compact">
        <thead><tr>{th("Mouvement", "string")}{th("Joueur", "string")}
        {th("Ancien club", "string")}{th("Nouveau club", "string")}{th("Type", "string")}
        {th("Prix", "number")}{th("Raison", "string")}</tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>"""
        table = blocs + """
    <div class="award-meta">Saison la plus récente en premier. Cliquez sur un en-tête de colonne pour trier un bloc.
    Les promotions / relégations concernent les mouvements entre équipe A et équipe B du club (sans prix).
    Les sorties du centre de formation (jeunes d'équipe B, complément d'effectif des grands clubs) sont gratuites.
    Les prêts (une saison, gratuits) apparaissent sous « Prêt sortant » / « Prêt entrant », puis « Retour de prêt » / « Fin de prêt » la saison suivante.
    Dépensé / Encaissé : somme des prix des arrivées / départs payants de la saison.</div>"""
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Transferts — {name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Historique des transferts</div>
  {_club_tab_bar_html(name, "transferts")}
  {table}
  <footer>ProFootball2026 — fiche club</footer>
</div>
{_SORT_JS}
</body>
</html>
"""


def _finances_page_html(name, season_label, context, back_href):
    """Page dédiée finances/<slug>.html : solde actuel, historique complet
    des fonds d'un club sur toutes les saisons simulées (une ligne de
    mouvements par saison où il y a eu au moins un mouvement), et éventuel
    historique de rachats (cf. _club_buyout_html)."""
    history = (context.get("club_funds_history") or {}).get(name) or []
    # 11.0.3 : une équipe 2 partage le budget de son équipe première
    _compte = economy.account_of(name)
    balance = (context.get("club_funds") or {}).get(_compte, 0)
    _partage_html = ""
    if _compte != name:
        _partage_html = f'<div class="card">Budget partagé avec <strong>{_compte}</strong> (même famille) : les soldes affichés sont ceux de la famille.</div>'
    if history:
        seasons_html = ""
        for entry in reversed(history):
            if entry["mouvements"]:
                mv_table = _finance_movements_table_html(entry["mouvements"], depth=1)
            else:
                mv_table = "<p>Aucun mouvement.</p>"
            seasons_html += f"""
            <div class="card">
              <h3>Saison {entry["season"]}</h3>
              <div>Solde en début de saison : {_money(entry["solde_debut"])} M€ &rarr; Solde en fin de saison : <strong>{_money(entry["solde_fin"])} M€</strong></div>
              {mv_table}
            </div>
            """
    else:
        seasons_html = '<div class="card">Aucun historique financier disponible pour ce club.</div>'

    buyout_section = _club_buyout_html(name, context)
    group_section = _club_group_html(name)

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Finances — {name}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Historique des finances, toutes saisons confondues</div>
  {_club_tab_bar_html(name, "finances")}
  <div class="finance-balance">Solde actuel : <strong>{_money(balance)} M€</strong></div>
  {_partage_html}
  {group_section}
  {buyout_section}
  {seasons_html}
</div>
</body>
</html>"""


def _club_effectif_page_html(name, season_label, player_list, coach_list, back_href):
    """Page dédiée effectif/<slug>.html : tableau de l'effectif actuel du
    club (cf. _club_effectif_html)."""
    squad_html = _club_effectif_html(name, player_list, coach_list)
    if squad_html:
        # 11.2.1 : encart de synthèse (comme la fiche nation) au-dessus du tableau.
        _club_squad = [p for p in (player_list or []) if getattr(p, "club", None) == name]
        squad_html = _squad_stats_card_html(_club_squad, "but", "Meilleur buteur de la saison") + squad_html
    else:
        squad_html = '<div class="card">Effectif indisponible pour ce club cette saison.</div>'
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Effectif — {name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Effectif — Saison {season_label}</div>
  {_club_tab_bar_html(name, "effectif")}
  {squad_html}
  <footer>ProFootball2026 — fiche club</footer>
</div>
{_SORT_JS}
</body>
</html>
"""


# v13.4.0 : ---- Calendrier de la saison ----
def _calendar_of(context):
    """v13.4.0 : calendrier de la saison du contexte ({"dates": {match_id: "AAAA-MM-JJ"}, "breaks": [...]}). Posé par
    run_simulation (context["match_calendar"]) ; recalculé (puis mis en cache dans le contexte) pour les sauvegardes antérieures."""
    if not isinstance(context, dict):
        return None
    cal = context.get("match_calendar")
    if cal:
        return cal
    try:
        year = int(str(context.get("season_label") or "").split("/")[0])
    except ValueError:
        return None
    cal = calendar_season.build_calendar(year, context.get("club_match_events"), context.get("nation_match_events"),
                                         _u21n_context_events(context))
    context["match_calendar"] = cal
    return cal


def _cal_comp_label(m):
    """v13.4.0 : « Compétition — Tour » d'une ligne de calendrier."""
    comp, tour = m.get("competition") or "", m.get("tour")
    if tour and str(tour) not in comp:
        comp = f"{comp} — {tour}"
    return comp


_CAL_BREAK_STYLE = "background:#232a38;color:#9aa0ab;font-style:italic"
_CAL_MONTH_STYLE = "background:#1b2230;font-weight:600;letter-spacing:.04em;text-transform:uppercase;font-size:12px"


def _cal_period(b):
    """v13.4.0 : « du 3 au 9 septembre » / « 21 décembre → 2 janvier »."""
    s, e = b["start"], b["end"]
    return calendar_season.fmt_date(s, False) if s == e else f"{calendar_season.fmt_date(s, False)} → {calendar_season.fmt_date(e, False)}"


# v13.5.8 : bloc « Charge calendaire » d'un club (cf. calendar_load.row) : nombre de matchs, indice, pic de charge, repos moyen, effets
# v13.6.2 : paramètre `effects` (False pour les sélections : la charge calendaire n'a pas d'effet moteur sur elles) + `intro` (libellé)
def _club_load_html(r, effects=True):
    if not r or not r.get("matchs"):
        return ""
    idx = r["indice"]
    color = "#4C9A6A" if idx < 0.15 else "#C9A13B" if idx < 0.45 else "#D9822B" if idx < 0.75 else "#C44E52"
    # v13.6.2 : pour une sélection (effects=False), pas de « championnat » : on n'indique que le total de matchs
    bits = [f"{r['matchs']} matchs ({r['championnat']} de championnat, {r['autres']} d'autres compétitions)" if effects else f"{r['matchs']} matchs"]
    if r.get("pic_14j"):
        bits.append(f"pic : {r['pic_14j']} matchs en 14 jours (du {calendar_season.fmt_date(r['pic_debut'])} au {calendar_season.fmt_date(r['pic_fin'])})")
    if r.get("repos_moyen") is not None:
        bits.append(f"repos moyen : {r['repos_moyen']} jours (minimum : {r['repos_min']})")
    effets = (f"Effets sur l'effectif : rotation du coach +{round(100 * r['rotation_bonus'])} points, "
              f"risque de blessure +{r['injury_pct']:g} %." if idx > 0 else "Aucun effet : calendrier limité au championnat.")
    return ('<div style="border:1px solid #2a3040;border-radius:8px;padding:10px 14px;margin:10px 0">'
            f'<strong>Charge calendaire : {_esc(r["label"])}</strong> '
            f'<span style="color:#9aa0ab">({round(100 * idx)} %)</span>'
            f'<div style="height:8px;background:#2a3040;border-radius:4px;margin:6px 0"><div style="width:{round(100 * idx)}%;height:100%;background:{color};border-radius:4px"></div></div>'
            f'<div style="font-size:13px">{_esc(" · ".join(bits))}</div>'
            # v13.6.2 : l'encart d'effets n'est affiché que pour les clubs
            + (f'<div style="font-size:12px;color:#9aa0ab;margin-top:4px">{_esc(effets)}</div>' if effects else "") + '</div>')


def _club_calendar_html(name, context):
    """v13.4.0 : calendrier du club -- tous ses matchs de la saison classés par DATE (toutes compétitions confondues), avec les
    pauses du calendrier (trêves internationales, pause hivernale, tournois de sélections) intercalées."""
    club_match_events = context.get("club_match_events") or {}
    matches = club_match_events.get(name)
    if not matches:
        return ""
    cal = _calendar_of(context)
    ordered = sorted(matches, key=lambda m: calendar_season.sort_key(cal, m.get("match_id")))
    # v13.5.8 : jours de repos avant chaque match (signalés quand ils sont <= 3) et indicateur de charge calendaire du club
    rest, _prev = {}, None
    for _m in ordered:
        _iso = calendar_season.date_of(cal, _m.get("match_id"))
        _d = calendar_load._day(_iso) if _iso else None
        if _d and _prev:
            rest[_m.get("match_id")] = (_d - _prev).days
        if _d:
            _prev = _d
    load_html = _club_load_html(calendar_load.row(ordered, lambda mid: calendar_season.date_of(cal, mid)))

    def _row(m):
        own_scorers = m.get("scorers") or []
        opp_scorers = _match_scorers_lookup(club_match_events, m["adversaire"], m.get("match_id"))
        bits = []
        if own_scorers:
            bits.append(f"<strong>{_club_link(name, depth=1)}</strong> : {_scorers_label(own_scorers, seed=(m.get('match_id'), name), depth=1)}")
        if opp_scorers:
            bits.append(f"<strong>{_club_link(m['adversaire'], depth=1)}</strong> : {_scorers_label(opp_scorers, seed=(m.get('match_id'), m['adversaire']), depth=1)}")
        badge_class = _RESULTAT_BADGES.get(m["resultat"], "badge-finalist")
        iso = calendar_season.date_of(cal, m.get("match_id"))
        _r = rest.get(m.get("match_id"))   # v13.5.8
        _rest_txt = f' <small class="muted">· {_r} j de repos</small>' if (_r is not None and _r <= 3) else ""
        # v13.5.15 : blessés / suspendus absents de ce match (détail du match) ; ancre pour les liens de l'onglet Négatif des joueurs
        _abs = (m.get("detail") or {}).get("absents") or []
        _inj = [_player_link(n, 1) for n, w in _abs if str(w).startswith("bless")]
        _sus = [_player_link(n, 1) for n, w in _abs if w == "suspendu"]
        _abs_txt = "".join(f'<span class="cal-absents">{ic} {", ".join(l)}</span>' for ic, l in (("&#129657; Blessés :", _inj), ("&#128997; Suspendus :", _sus)) if l)
        return (f'<tr id="m{m.get("match_id")}"><td>{calendar_season.fmt_date(iso)}{_rest_txt}</td><td>{_esc(_cal_comp_label(m))}</td>'
                f"<td>{_club_link(m['adversaire'], depth=1)}</td><td>{_TERRAIN_LABELS.get(m['terrain'], m['terrain'])}</td>"
                f"<td>{_match_link(m.get('match_id'), str(m['score_pour']) + ' - ' + str(m['score_contre']))}</td>"   # v13.5.0 : score cliquable -> fiche du match
                f"<td><span class=\"badge {badge_class}\">{_RESULTAT_LABELS.get(m['resultat'], m['resultat'])}</span></td>"
                f"<td>{'<br>'.join(bits) if bits else '—'}{_abs_txt}</td></tr>")

    dated = [calendar_season.date_of(cal, m.get("match_id")) for m in ordered]
    dated = [d for d in dated if d]
    first, last = (dated[0], dated[-1]) if dated else (None, None)
    breaks = list(calendar_season.breaks_between(cal, first, last)) if first else []
    rows, month = [], None
    for m, iso in zip(ordered, [calendar_season.date_of(cal, m.get("match_id")) for m in ordered]):
        # pauses du calendrier avant ce match
        while breaks and iso and breaks[0]["start"] <= iso:
            b = breaks.pop(0)
            rows.append(f'<tr style="{_CAL_BREAK_STYLE}"><td>{_cal_period(b)}</td><td colspan="6">⏸ {_esc(b["label"])} — {_esc(b["detail"])}</td></tr>')
        if iso:
            ym = iso[:7]
            if ym != month:
                month = ym
                y, mo = ym.split("-")
                rows.append(f'<tr style="{_CAL_MONTH_STYLE}"><td colspan="7">{calendar_season.MOIS[int(mo) - 1].capitalize()} {y}</td></tr>')
        rows.append(_row(m))
    for b in breaks:
        rows.append(f'<tr style="{_CAL_BREAK_STYLE}"><td>{_cal_period(b)}</td><td colspan="6">⏸ {_esc(b["label"])} — {_esc(b["detail"])}</td></tr>')
    span = f" du {calendar_season.fmt_date(first)} au {calendar_season.fmt_date(last)}" if first else ""
    v = sum(1 for m in ordered if m["resultat"] == "victoire")
    n = sum(1 for m in ordered if m["resultat"] == "nul")
    d = sum(1 for m in ordered if m["resultat"] == "defaite")
    head = "<th>Date</th><th>Compétition</th><th>Adversaire</th><th>Terrain</th><th>Score</th><th>Résultat</th><th>Buteurs</th>"
    return (load_html + f"<p>{len(ordered)} match(s) disputé(s){span} : {v} victoire(s), {n} nul(s), {d} défaite(s).</p>"
            f'<table><tr>{head}</tr>{"".join(rows)}</table>')


def _club_matches_page_html(name, season_label, context, back_href):
    """v13.4.0 : page dédiée matchs/<slug>.html = onglet « Calendrier » : tous les matchs du club cette saison, classés par
    date (cf. _club_calendar_html) ; remplace la liste « Matchs de la Saison » par compétition (_club_all_matches_html)."""
    all_matches_section = _club_calendar_html(name, context)
    if all_matches_section:
        matches_section = f"""
        <div class="card">
          {all_matches_section}
        </div>
        """
    else:
        matches_section = '<div class="card">Aucun match enregistré pour ce club cette saison.</div>'
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Calendrier — {name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Calendrier de la saison {season_label}</div>
  {_club_tab_bar_html(name, "matchs")}
  {matches_section}
  <footer>ProFootball2026 — fiche club</footer>
</div>
</body>
</html>
"""


# v13.2.1 : ---- onglet « Rivalité » de la fiche club ----
def _club_rival_matches_html(name, context):
    """v13.2.1 : matchs de la saison de `name` face à ses rivaux ACTIFS (toutes compétitions), dans l'ordre chronologique
    (les match_id sont attribués dans l'ordre de jeu). Vide si le club n'a aucun rival ; message dédié s'il n'a croisé aucun rival."""
    rivals = {}
    for r in rivalries.rivalries_of(name):
        rivals.setdefault(r["adversaire"].strip(), []).append(r)
    if not rivals:
        return ""
    club_match_events = (context or {}).get("club_match_events") or {}
    matches = [m for m in (club_match_events.get(name) or []) if (m.get("adversaire") or "").strip() in rivals]
    matches.sort(key=lambda m: (m.get("match_id") is None, m.get("match_id") or 0))
    if not matches:
        return '<h2>Matchs de la saison face aux rivaux</h2><div class="card career-empty">Aucun match face à un rival cette saison.</div>'

    def _row(m):
        adv = m["adversaire"]
        comp = m.get("competition") or ""
        tour = m.get("tour")
        if tour and str(tour) not in comp:
            comp = f"{comp} — {tour}"
        riv_cell = "<br>".join(
            f"{_rivalry_type_html(r['type'], r['type_label'])} {_rivalry_rang_badge(r['rang'], r['rang_label'])}"
            for r in rivals[adv.strip()])
        own = m.get("scorers") or []
        opp = _match_scorers_lookup(club_match_events, adv, m.get("match_id"))
        bits = []
        if own:
            bits.append(f"<strong>{_club_link(name, depth=1)}</strong> : {_scorers_label(own, seed=(m.get('match_id'), name), depth=1)}")
        if opp:
            bits.append(f"<strong>{_club_link(adv, depth=1)}</strong> : {_scorers_label(opp, seed=(m.get('match_id'), adv), depth=1)}")
        badge_class = _RESULTAT_BADGES.get(m["resultat"], "badge-finalist")
        return (f"<tr><td>{_esc(comp)}</td><td>{_club_link(adv, depth=1)}</td><td>{riv_cell}</td>"
                f"<td>{_TERRAIN_LABELS.get(m['terrain'], m['terrain'])}</td>"
                f"<td>{_match_link(m.get('match_id'), str(m['score_pour']) + ' - ' + str(m['score_contre']))}</td>"   # v13.5.0 : score cliquable -> fiche du match
                f"<td><span class=\"badge {badge_class}\">{_RESULTAT_LABELS.get(m['resultat'], m['resultat'])}</span></td>"
                f"<td>{'<br>'.join(bits) if bits else '—'}</td></tr>")

    v = sum(1 for m in matches if m["resultat"] == "victoire")
    n = sum(1 for m in matches if m["resultat"] == "nul")
    d = sum(1 for m in matches if m["resultat"] == "defaite")
    head = "<th>Compétition</th><th>Rival</th><th>Rivalité</th><th>Terrain</th><th>Score</th><th>Résultat</th><th>Buteurs</th>"
    return (f'<h2>Matchs de la saison face aux rivaux</h2><div class="card">'
            f"<p>{len(matches)} match(s) face à un rival cette saison : {v} victoire(s), {n} nul(s), {d} défaite(s).</p>"
            f'<table><tr>{head}</tr>{"".join(_row(m) for m in matches)}</table></div>')


def _club_rivalite_page_html(name, season_label, context, back_href):
    """v13.2.1 : page dédiée club_rivalite/<slug>.html : rivalités du club (type, rang, intensité, évolutions récentes)
    puis matchs de la saison face aux rivaux."""
    rivalries_section = _club_rivalries_html(name)
    if not rivalries_section:
        body = '<div class="card career-empty">Ce club n\'a aucune rivalité active.</div>'
    else:
        body = rivalries_section + _club_rival_matches_html(name, context)
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Rivalité — {name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Rivalités — Saison {season_label}</div>
  {_club_tab_bar_html(name, "club_rivalite")}
  {body}
  <footer>ProFootball2026 — fiche club</footer>
</div>
</body>
</html>
"""


# v13.6.1 : ---- onglet « Relation » des fiches club, nation et sélection U21 : hiérarchie du BRASSARD et des TIREURS (penalty / coup franc) ----
_REL_CAP_ATTR = {"club": "captain_rank", "nat": "nat_captain_rank", "u21": "u21n_captain_rank"}


def _relation_rank_label(kind, i):
    """v13.6.1 : libellé du rang `i` (0 = premier) d'une hiérarchie."""
    if kind == "cap":
        return ("Capitaine", "Vice-capitaine")[i] if i < 2 else f"{i + 1}e"
    return "1er" if i == 0 else f"{i + 1}e"


def _relation_profile(p, scope, kind):
    """v13.6.1 : ce qui fonde le classement du joueur (colonne « Profil »)."""
    if kind == "cap":
        trophies = p.get_trophies() if hasattr(p, "get_trophies") else 0
        tenure = getattr(p, "club_tenure_seasons", 0) or 0
        return (f"{tenure} saison(s) au club · " if scope == "club" else "") + f"{trophies} trophée(s)"
    goals, matches, assists = set_pieces.career_stats(p, scope)
    if kind == "pen":
        return f"{goals} but(s) en {matches} match(s)"
    return f"{assists} passe(s) décisive(s) en {matches} match(s)"


def _relation_table_html(title, players, attr, kind, scope, depth=1):
    """v13.6.1 : un Top 5 (brassard, penalty ou coup franc) sous forme de tableau."""
    ranked = set_pieces.hierarchy(players, attr)
    if not ranked:
        return f'<div class="card"><h3>{title}</h3><div class="career-empty">Hiérarchie non encore établie.</div></div>'
    rows = "".join(
        f'<tr><td><strong>{_relation_rank_label(kind, i)}</strong></td><td>{_player_link(p.name, depth=depth)}</td>'
        f'<td>{p.post.nom}</td><td>{p.age}</td><td style="white-space:nowrap">{p.note}&nbsp;/&nbsp;100</td>'
        f'<td>{_relation_profile(p, scope, kind)}</td></tr>'
        for i, p in enumerate(ranked))
    return (f'<div class="card"><h3>{title}</h3><table class="table-compact"><thead><tr><th>Rang</th><th>Joueur</th><th>Poste</th>'
            f'<th>Âge</th><th>Note</th><th>Profil</th></tr></thead><tbody>{rows}</tbody></table></div>')


def _relation_block_html(label, players, scope, depth=1):
    """v13.6.1 : les trois Top 5 (capitaine, tireurs de penalty, tireurs de coup franc) d'une équipe. `scope` : « club » / « nat » / « u21 »."""
    pen_attr, fk_attr = set_pieces.rank_attrs(scope)
    return (f'<h2>{_esc(label)}</h2>'
            + _relation_table_html("Capitaine (Top 5)", players, _REL_CAP_ATTR[scope], "cap", scope, depth)
            + _relation_table_html("Tireurs de penalty (Top 5)", players, pen_attr, "pen", scope, depth)
            + _relation_table_html("Tireurs de coup franc (Top 5)", players, fk_attr, "fk", scope, depth))


_RELATION_NOTE = ('<div class="award-meta">Hiérarchie posée à l\'intersaison. En match, le brassard et les coups de pied arrêtés reviennent au '
                  'mieux classé des joueurs présents sur le terrain (le suivant prend le relais s\'il sort). Le penalty favorise buteurs et '
                  'défenseurs centraux, le coup franc ailiers et milieux, sans exclure les autres profils.</div>')


def _club_relation_page_html(name, season_label, context, player_list, back_href):
    """v13.6.1 : page dédiée club_relation/<slug>.html : hiérarchie du brassard et des tireurs du club, puis de ses autres équipes
    (U21, équipe réserve)."""
    famille = reserve_teams.family_of(name) or u21_teams.family_of(name) or []
    teams = [name] + [t for t, _ in famille if t != name]
    body = "".join(
        _relation_block_html(t if t == name else f"Autre équipe : {t}", [p for p in (player_list or []) if getattr(p, "club", None) == t], "club")
        for t in teams) + _RELATION_NOTE
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Relation — {name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Relation — Brassard et tireurs — Saison {season_label}</div>
  {_club_tab_bar_html(name, "club_relation")}
  {body}
  <footer>ProFootball2026 — fiche club</footer>
</div>
</body>
</html>
"""


def _nation_relation_page_html(name, season_label, context, player_list, back_href):
    """v13.6.1 : page dédiée nation_relation/<slug>.html : hiérarchie du brassard et des tireurs de la sélection A retenue cette saison."""
    squad = list((context.get("nation_squads") or {}).get(name) or [])
    if not squad:
        body = '<div class="card">Aucune sélection retenue pour cette nation cette saison.</div>'
    else:
        body = _relation_block_html(f"Sélection {name}", squad, "nat") + _RELATION_NOTE
    return _nation_shell_html(name, season_label, back_href, "nation_relation",
                              f"Relation — Brassard et tireurs — Saison {season_label}", body,
                              f"Relation — {name} — Saison {season_label}")


def _club_palmares_page_html(name, season_label, winners_list, back_href, contexts=None):
    """Page dédiée palmares/<slug>.html : trophées gagnés par le club sur
    toute l'histoire simulée (cf. _club_palmares_html — depuis la 10.2.1, ne
    contient plus les classements internes, cf. _club_classements_page_html)."""
    palmares_html = _club_palmares_html(name, winners_list) + _club_rank_history_html(name, contexts)
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Palmarès — {name}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Palmarès</div>
  {_club_tab_bar_html(name, "palmares")}
  {palmares_html}
  <footer>ProFootball2026 — fiche club</footer>
</div>
</body>
</html>
"""


def _club_classements_page_html(name, season_label, context, back_href, contexts=None, players=None):
    """Page dédiée classements/<slug>.html : classements internes du club
    (top 5 buteurs/passeurs/matchs/capitanat/trophées, records d'âge — cf.
    _club_classements_html, séparés du "Palmarès" depuis la 10.2.1)."""
    classements_html = _club_classements_html(
        name, context.get("club_top_scorers"),
        context.get("club_top_passers"), context.get("club_top_matchs"),
        context.get("club_top_captains"), context.get("club_top_trophies"),
        context.get("club_age_records"), context.get("club_records"),
        contexts=contexts, players=players, context=context,   # 11.1.8
    )
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Record — {name}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Record</div>
  {_club_tab_bar_html(name, "classements")}
  {classements_html}
  <footer>ProFootball2026 — fiche club</footer>
</div>
</body>
</html>
"""


def _club_season_awards_html(name, season_label, player_list):
    """Bloc « Distinctions individuelles de la saison » en bas de l'Aperçu de la fiche club : joueurs du club cette saison
    ayant obtenu au moins une distinction (award_history_of(p), entrées de la saison `season_label`).
    Sont retenus : les joueurs actuellement au club et ceux dont la distinction a été obtenue avec ce club (equipe == name),
    même s'ils sont partis depuis."""
    badges = {**_AWARD_BADGES, **_SCORER_AWARD_BADGES, **_MVP_TOTC_BADGES}
    entries = []
    for p in player_list or []:
        mine = getattr(p, "club", None) == name
        awards = [a for a in award_history_of(p)
                  if a.get("saison") == season_label and (mine or a.get("equipe") == name)]
        if awards:
            entries.append((p, mine, awards))
    if not entries:
        return f"""
  <h2>Distinctions individuelles de la saison {season_label}</h2>
  <div class="card">Aucun joueur du club n'a obtenu de distinction individuelle cette saison.</div>
"""
    entries.sort(key=lambda e: (-len(e[2]), e[0].name))
    rows = ""
    for p, mine, awards in entries:
        chips = ""
        for a in awards:
            emoji, css = badges.get(a.get("kind"), ("⭐", "badge-finalist"))
            equipe = a.get("equipe")
            extra = f' <span style="color:#9aa0ab">({_team_link(equipe, depth=1)})</span>' if equipe and equipe != name else ""
            chips += f'<span class="badge {css}">{emoji} {a.get("label", "")}</span>{extra} '
        post = getattr(getattr(p, "post", None), "abrv", "") or "—"
        left = "" if mine else ' <span style="color:#9aa0ab">(parti depuis)</span>'
        rows += (f'<tr><td>{post}</td><td>{_player_link(p.name, depth=1)}{left}</td>'
                 f'<td data-value="{len(awards)}">{len(awards)}</td><td>{chips}</td></tr>')
    return f"""
  <h2>Distinctions individuelles de la saison {season_label} ({len(entries)} joueur{"s" if len(entries) > 1 else ""})</h2>
  <div class="card">
    <table class="table-compact"><thead><tr><th>Poste</th><th>Joueur</th><th>Nb</th><th>Distinctions</th></tr></thead>
    <tbody>{rows}</tbody></table>
  </div>
"""


def _club_page_html(name, season_label, context, player_list, coach_list, winners_list, back_href):
    """Page principale ("Aperçu") de la fiche club : Entraîneur + Tactique
    Type, et Résultats de la saison. Depuis la 10.2.1, l'effectif, tous les
    matchs de la saison, le palmarès et les classements des joueurs sont
    répartis sur des pages dédiées, accessibles via la barre d'onglets
    (cf. _club_tab_bar_html)."""
    coach_html = _club_coach_html(name, player_list, coach_list)
    domestic_results, domestic_trophies = _club_domestic_results(name, context.get("domestic_leagues"))
    euro_results = _club_euro_results(name, context)

    domestic_section = ""
    if domestic_results:
        badge_map = {"Champion": "badge-champion", "Promu": "badge-promoted", "Relégué": "badge-relegated"}

        def _status_badges(statuses):
            return " ".join(
                '<span class="badge {}">{}</span>'.format(badge_map.get(s, "badge-finalist"), s)
                for s in statuses
            )

        rows = "".join(
            f"<tr><td>{r['competition']}</td><td>{r['rank']}e / {r['total']}</td><td>{r['points']} pts</td>"
            f"<td>{_status_badges(r['status'])}</td></tr>"
            for r in domestic_results
        )
        domestic_section = f"""
        <h3>Championnat national</h3>
        <table><tr><th>Compétition</th><th>Position</th><th>Points</th><th>Statut</th></tr>{rows}</table>
        """

    trophies_section = ""
    if domestic_trophies:
        badges = "".join(f'<span class="badge badge-champion">{t}</span> ' for t in domestic_trophies)
        trophies_section = f'<h3>Coupes nationales</h3><div>{badges}</div>'

    euro_section = ""
    if euro_results:
        rows = "".join(f"<tr><td>{e['competition']}</td><td>{e['summary']}</td></tr>" for e in euro_results)
        euro_section = f"""
        <h3>Coupes d'Europe</h3>
        <table><tr><th>Compétition</th><th>Résultat</th></tr>{rows}</table>
        """

    if domestic_section or trophies_section or euro_section:
        season_inner = f"""
        <div class="card">
          {domestic_section}
          {trophies_section}
          {euro_section}
        </div>
        """
    else:
        season_inner = '<div class="card">Ce club n\'a pas évolué dans une compétition suivie cette saison.</div>'

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{name} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{name}</h1>
  <div class="subtitle">Fiche club — Saison {season_label}</div>
  {_club_tab_bar_html(name, "clubs")}

  {coach_html}

  <h2>Résultats de la saison {season_label}</h2>
  {season_inner}

  {_club_season_awards_html(name, season_label, player_list)}

  <!-- v13.2.1 : les rivalités du club sont désormais dans l'onglet « Rivalité » (club_rivalite/) -->

  <footer>ProFootball2026 — fiche club</footer>
</div>
{_SORT_JS}
</body>
</html>
"""


# v12.6.5 : ---- SÉLECTION U21 SUR LA FICHE JOUEUR ----
# Les matchs / buts / passes en sélection U21 (p.u21n_log, p.u21n_matchs / u21n_buts / u21n_dpas) sont stockés à part des compteurs
# de sélection senior (but_nat...), qui alimentent les records des nations seniors. On les AJOUTE donc à l'affichage des totaux
# (saison et all-time) sans toucher à ces compteurs, et on détaille la sélection U21 dans les onglets Matchs, Statistiques et Rôle.
def _u21n_season_stats(p, season_label):
    """v12.6.5 : (matchs, buts, passes D.) du joueur en sélection U21 sur la saison `season_label` (toutes phases)."""
    m = b = d = 0
    for e in getattr(p, "u21n_log", None) or []:
        if e.get("saison") == season_label:
            m += e.get("matchs", 0) or 0
            b += e.get("buts", 0) or 0
            d += e.get("dpas", 0) or 0
    return m, b, d


def _u21n_career_stats(p):
    """v12.6.5 : (matchs, buts, passes D.) du joueur en sélection U21 sur toute sa carrière."""
    return (getattr(p, "u21n_matchs", 0) or 0, getattr(p, "u21n_buts", 0) or 0, getattr(p, "u21n_dpas", 0) or 0)


# v12.6.6 : STATS U21 GÉNÉRALES (clubs U21 + sélection U21), NON additionnées aux stats séniors.
# Un joueur de club U21 (« Lazio U21 ») a ses matchs / buts / passes dans les compteurs de club (p.smatchs, p.sbut...), mêmes
# compteurs que le senior : on les retranche donc de l'affichage « senior » (Aperçu, Statistiques, historique) et on les réunit
# avec la sélection U21 dans un bloc « Statistiques U21 » à part.
def _is_u21_club(name):
    """v12.6.6 : True pour une équipe U21 de club (« Paris SG U21 »)."""
    return isinstance(name, str) and name.endswith(" U21") and name[:-4] not in _NATION_NAMES


def _u21_club_entries(p):
    """v12.6.6 : lignes de season_history jouées dans une équipe U21 de club."""
    return [h for h in (getattr(p, "season_history", None) or []) if _is_u21_club(h.get("club"))]


def _u21_club_career(p):
    """v12.6.6 : (matchs, buts, passes D.) en CLUB U21 sur toute la carrière."""
    es = _u21_club_entries(p)
    return (sum(h.get("matchs_joues", 0) or 0 for h in es), sum(h.get("buts", 0) or 0 for h in es),
            sum(h.get("passes_decisives", 0) or 0 for h in es))


def _club_season_entry(p, season_label):
    for h in reversed(getattr(p, "season_history", None) or []):
        if h.get("saison") == season_label:
            return h
    return None


def _u21_club_season(p, season_label):
    """v12.6.6 : (matchs, buts, passes D.) en club U21 sur la saison `season_label` (0 si le joueur était en club senior)."""
    h = _club_season_entry(p, season_label)
    if h is not None and _is_u21_club(h.get("club")):
        return (h.get("matchs_joues", 0) or 0, h.get("buts", 0) or 0, h.get("passes_decisives", 0) or 0)
    if h is None and _is_u21_club(getattr(p, "club", None)):   # saison en cours pas encore archivée : compteurs du joueur
        return (getattr(p, "matchs", 0) or 0, getattr(p, "but", 0) or 0, getattr(p, "dpas", 0) or 0)
    return (0, 0, 0)


def _senior_season_counts(p, season_label):
    """v12.6.6 : (matchs, buts, passes D.) de CLUB SENIOR sur la saison (compteurs de la saison moins la part en club U21)."""
    um, ub, ud = _u21_club_season(p, season_label)
    return (max(0, (getattr(p, "matchs", 0) or 0) - um), max(0, (getattr(p, "but", 0) or 0) - ub),
            max(0, (getattr(p, "dpas", 0) or 0) - ud))


def _senior_career_counts(p):
    """v12.6.6 : (matchs, buts, passes D.) de CLUB SENIOR sur la carrière (compteurs « s » moins la part en club U21)."""
    um, ub, ud = _u21_club_career(p)
    return (max(0, (getattr(p, "smatchs", 0) or 0) - um), max(0, (getattr(p, "sbut", 0) or 0) - ub),
            max(0, (getattr(p, "sdpas", 0) or 0) - ud))


def _u21_total(club, sel):
    return tuple(a + b for a, b in zip(club, sel))


def _player_u21_season_html(p, season_label):
    """v12.6.6 : cartes « Statistiques U21 de la saison » (club U21 + sélection U21), séparées des stats séniors."""
    club, sel = _u21_club_season(p, season_label), _u21n_season_stats(p, season_label)
    if not any(club) and not any(sel):
        return ""
    tot = _u21_total(club, sel)
    cards = "".join(
        _player_career_card_html(label, tot[i], f"Club U21 {club[i]} &middot; Sél. U21 {sel[i]}")
        for i, label in enumerate(("Matchs joués", "Buts", "Passes décisives")))
    return (f'<h2>Statistiques U21 de la saison ({season_label})</h2><div class="player-stats">{cards}</div>'
            '<div class="career-note">Équipes U21 (clubs et sélection) : ces statistiques ne sont pas ajoutées aux statistiques séniors.</div>')


def _player_u21_career_html(p, retired=False):
    """v12.6.6 : section « Statistiques U21 All-Time » (onglet Statistiques) : TOTAL U21 = clubs U21 + sélection U21, avec le
    détail par équipe ; non additionné aux statistiques séniors (cf. _senior_career_counts)."""
    club, sel = _u21_club_career(p), _u21n_career_stats(p)
    logs = getattr(p, "u21n_log", None) or []
    if not any(club) and not any(sel) and not logs:
        return ""
    tot = _u21_total(club, sel)
    seasons = {h.get("saison") for h in _u21_club_entries(p) if h.get("matchs_joues")} | {e.get("saison") for e in logs if e.get("matchs")}
    cards = [
        _player_career_card_html("Matchs U21", tot[0], f"Club U21 {club[0]} &middot; Sél. U21 {sel[0]} &middot; {len(seasons)} saison{'s' if len(seasons) > 1 else ''}"),
        _player_career_card_html("Buts U21", tot[1], f"{_career_ratio(tot[1], tot[0])} par match &middot; Club {club[1]} &middot; Sél. {sel[1]}"),
        _player_career_card_html("Passes décisives U21", tot[2], f"{_career_ratio(tot[2], tot[0])} par match &middot; Club {club[2]} &middot; Sél. {sel[2]}"),
    ]
    if getattr(p, "smatchs_capitanat_u21", 0):   # v13.6.0 : vrais matchs joués en capitaine de la sélection U21
        cards.append(_player_career_card_html("Matchs en capitaine (sél. U21)", round(p.smatchs_capitanat_u21), "Brassard porté sur le terrain"))
    # v12.6.7 : le tableau récapitulatif par équipe / compétition sous les cartes est supprimé
    return f"""
  <h2>Statistiques U21 All-Time</h2>
  <div class="player-stats">{"".join(cards)}</div>
  <div class="career-note">Total des équipes U21 (clubs et sélection, qualifications comprises). Ces statistiques ne sont PAS ajoutées aux
  statistiques séniors (clubs et sélection A) affichées ailleurs sur la fiche.</div>
"""


_U21_MATCH_CACHE = {"ctx": None, "events": {}}


def _u21n_context_events(context):
    """v12.6.5 : {« France U21 »: [événements de match]} de la saison du contexte, toutes compétitions de sélections U21
    confondues (summary["match_events"], posé par u21_nations.play_season ; absent des sauvegardes d'avant la 12.6.4)."""
    if _U21_MATCH_CACHE["ctx"] is context:
        return _U21_MATCH_CACHE["events"]
    out = {}
    season = (context or {}).get("season_label")
    for summ in (context or {}).get("u21_nation_history") or []:
        if summ.get("season") != season:
            continue
        for c in summ.get("competitions") or []:
            for nation, matches in (c.get("match_events") or {}).items():
                out.setdefault(f"{nation} U21", []).extend(matches or [])
    _U21_MATCH_CACHE["ctx"], _U21_MATCH_CACHE["events"] = context, out
    return out


def _scope_match_events(context, scope):
    """v12.6.5 : événements de match d'une portée (club / nation / u21) pour la saison du contexte."""
    if scope == "u21":
        return _u21n_context_events(context)
    return (context or {}).get("club_match_events" if scope == "club" else "nation_match_events") or {}


_STATUS_NAMES = {4: "Indiscutable", 3: "Titulaire", 2: "Remplaçant", 1: "Rotation", 0: "Réserve"}


def _player_u21_role_html(p):
    """v12.6.5 : section « Sélection U21 » de l'onglet Rôle & Position : place dans l'effectif, numéro, statut, brassard et temps
    de jeu (mêmes informations que pour la sélection senior), saison par saison et compétition par compétition."""
    logs = list(getattr(p, "u21n_squad_log", None) or [])
    if not logs:
        return ""
    last = logs[-1]
    starts = sum(e.get("titularisations", 0) for e in logs)
    mins = sum(e.get("minutes", 0) for e in logs)
    apps = sum(e.get("matchs", 0) for e in logs)
    n_cap = sum(1 for e in logs if e.get("brassard") == "Capitaine")
    n_vice = sum(1 for e in logs if e.get("brassard") == "Vice-capitaine")
    cards = [
        _player_career_card_html("Statut actuel (sél. U21)", _role_status_badge(last.get("statut")), f'{last["nation"]} U21 · {last["competition"]}'),
        _player_career_card_html("Numéro en sél. U21", last.get("numero") or "—", f'{last["saison"]}'),
        _player_career_card_html("Place dans l'effectif", f'{last["rang"]}<sup>{"er" if last["rang"] == 1 else "e"}</sup> / {last["taille"]}',
                                 f'{last["rang_poste"]}<sup>{"er" if last["rang_poste"] == 1 else "e"}</sup> / {last["taille_poste"]} au poste'),
        _player_career_card_html("Brassard en sél. U21", last.get("brassard") or "Aucun", f"{n_cap} fois capitaine · {n_vice} vice-capitaine"),
        _player_career_card_html("Titularisations (sél. U21)", _role_int(starts), f"{_role_int(apps)} matchs joués"),
        _player_career_card_html("Minutes jouées (sél. U21)", _role_int(mins), ""),
    ]
    rows = []
    for e in reversed(logs):
        rank = e["rang"]
        rows.append(
            # v13.1.1 : même correction que l'onglet club (lien vers la fiche de la sélection U21)
            f'<tr><td>{e.get("saison")}</td><td>{e.get("competition")}</td><td>{_team_link(e.get("equipe") or "", depth=1)}</td>'
            f'<td class="num">{_number_cell(e.get("numero"))}</td>'
            f'<td class="num" data-value="{rank}">{rank}<sup>{"er" if rank == 1 else "e"}</sup> / {e["taille"]}</td>'
            f'<td>{e.get("poste", "")} ({e["rang_poste"]}/{e["taille_poste"]})</td><td>{_role_status_badge(e.get("statut"))}</td>'
            f'<td>{("🅲 " if e.get("brassard") == "Capitaine" else "🆅🅲 ") + e["brassard"] if e.get("brassard") else _NEG_DASH}</td>'
            f'<td class="num">{e.get("matchs", 0)} / {e.get("matchs_equipe", 0)}</td><td class="num">{e.get("titularisations", 0)}</td>'
            f'<td class="num">{e.get("entrees", 0)}</td><td class="num">{_role_int(e.get("minutes", 0))}</td></tr>')
    table = ('<h3>Saison par saison (sélection U21)</h3><div class="card" style="overflow-x:auto"><table class="season-table">'
             '<tr><th>Saison</th><th>Compétition</th><th>Équipe</th><th class="num">N°</th><th class="num">Effectif</th><th>Poste</th>'
             '<th>Statut</th><th>Brassard</th><th class="num">Matchs</th><th class="num">Titul.</th><th class="num">Entrées</th>'
             '<th class="num">Minutes</th></tr>' + "".join(rows) + '</table></div>'
             '<div class="match-note">Chaque compétition de sélections U21 réattribue numéros, statuts et brassards. Le statut dépend '
             'de la part de matchs de l\'équipe disputés comme titulaire (qualifications comprises) ; l\'effectif est classé par note.</div>')
    return '<h2>Sélection U21</h2><div class="player-stats">' + "".join(cards) + "</div>" + table


def _player_season_stats_html(p, season_label):
    """Statistiques précises de la SAISON EN COURS, lues sur les compteurs
    non préfixés de l'objet Player (remis à zéro à chaque nouvelle saison,
    reconstruits match par match par _distribute_matches) — contrairement à
    leur équivalent préfixé 's' (carrière, jamais réinitialisé) utilisé par
    _player_career_stats_html ci-dessous.

    Les buts/passes décisives affichés fusionnent club (but/dpas) ET
    sélection nationale (but_nat/dpas_nat) : sans ça, un but marqué en
    équipe nationale n'apparaissait nulle part dans le total de la fiche,
    alors même que le match correspondant est listé dans la section
    "Sélection nationale" plus bas sur la même page. Même fusion pour les
    matchs joués (matchs/matchs_nat)."""
    # v12.6.6 : stats SÉNIORS seulement (club senior + sélection A) : la part en club U21 est retranchée et la sélection U21
    # n'est pas ajoutée (elles ont leur bloc « Statistiques U21 »)
    _cm, _cb, _cd = _senior_season_counts(p, season_label)
    buts_total = _cb + getattr(p, "but_nat", 0)
    dpas_total = _cd + getattr(p, "dpas_nat", 0)
    matchs_total = _cm + getattr(p, "matchs_nat", 0)
    rows = [
        ("Note moyenne", f"{p.note} / 100"), ("Matchs joués", matchs_total),
        ("Buts", buts_total), ("Passes décisives", dpas_total),
    ]
    _club_status = getattr(p, "club_status", None)
    if _club_status is not None:
        rows.insert(1, ("Statut club", playing_time.status_label(_club_status)))
    _nat_status = getattr(p, "nat_status", None)
    if _nat_status is not None:
        rows.append(("Statut sélection", playing_time.status_label(_nat_status)))
    if p.post.zn == "Gardien":
        rows.append(("Clean sheets", p.cleans))
    elif p.post.abrv == "MD" or p.post.zn == "Défense":
        rows.append(("% de tacles réussis", p.tacler))
    elif p.post.abrv == "M":
        rows.append(("Passes clés", p.passc))
    rows += [("Cartons jaunes", p.yelcard), ("Cartons rouges", p.redcard)]
    rows.append(("Joueur du match", getattr(p, "motm", 0)))   # v13.5.3
    rows_html = "".join(f"<tr><td>{label}</td><td>{value}</td></tr>" for label, value in rows)
    return f"""
    <h2>Statistiques de la saison ({season_label})</h2>
    <div class="card">
      <table><tr><th>Statistique</th><th>Saison {season_label}</th></tr>{rows_html}</table>
    </div>
    """


def _player_career_stats_html(p):
    """Statistiques carrière (all-time), lues directement sur les compteurs
    cumulés de l'objet Player (préfixe 's' = cumul carrière, jamais réinitialisé
    entre deux saisons, contrairement à leur équivalent sans préfixe qui ne
    reflète que la saison en cours).

    Comme pour _player_season_stats_html, les buts/passes décisives fusionnent
    club (sbut/sdpas) ET sélection nationale (sbut_nat/sdpas_nat). Idem pour
    les matchs joués (smatchs/smatchs_nat, cf. match.py::Player) — demande
    utilisateur : ce total carrière était affiché nulle part avant, alors que
    les buts/passes et le Top 5 Matchs (match.py::TopMatchs) en dépendent
    déjà tous les deux. Idem pour les matchs de capitanat (smatchs_capitanat/
    smatchs_capitanat_nat), qui alimentent le Top 5 Capitanat (match.py::
    TopCapitanat)."""
    # v12.6.6 : stats SÉNIORS seulement (cf. _player_season_stats_html) ; les stats U21 sont dans « Statistiques U21 All-Time »
    _cm, _cb, _cd = _senior_career_counts(p)
    sbuts_total = _cb + getattr(p, "sbut_nat", 0)
    sdpas_total = _cd + getattr(p, "sdpas_nat", 0)
    smatchs_total = _cm + getattr(p, "smatchs_nat", 0)
    smatchs_capitanat_total = getattr(p, "smatchs_capitanat", 0) + getattr(p, "smatchs_capitanat_nat", 0)
    rows = [("Matchs joués", smatchs_total), ("Buts", sbuts_total), ("Passes décisives", sdpas_total)]
    if smatchs_capitanat_total:
        rows.append(("Matchs en tant que capitaine", round(smatchs_capitanat_total)))
    if p.post.zn == "Gardien":
        rows.append(("Clean sheets", p.scleans))
    elif p.post.abrv == "MD" or p.post.zn == "Défense":
        rows.append(("% de tacles réussis (moyenne carrière)", p.stacler))
    elif p.post.abrv == "M":
        rows.append(("Passes clés", p.spassc))
    rows += [("Cartons jaunes", p.syelcard), ("Cartons rouges", p.sredcard)]
    rows.append(("Joueur du match", getattr(p, "smotm", 0)))   # v13.5.3
    rows_html = "".join(f"<tr><td>{label}</td><td>{value}</td></tr>" for label, value in rows)
    return f"""
    <h2>Statistiques carrière (all-time)</h2>
    <div class="card">
      <table><tr><th>Statistique</th><th>Total carrière</th></tr>{rows_html}</table>
    </div>
    """


def _player_international_career_stats_html(p):
    """Statistiques carrière (all-time) EN SÉLECTION NATIONALE uniquement :
    même principe que _player_career_stats_html, mais on ne garde que les
    compteurs carrière propres à la sélection (suffixe '_nat'), sans les
    fusionner avec leurs équivalents club. Seuls buts/passes/matchs/
    capitanat existent en version nation-only sur l'objet Player (cf.
    match.py) : il n'existe pas de clean sheets, % de tacles, passes clés ou
    cartons spécifiques à la sélection, donc ces lignes ne sont pas
    reprises ici. Retourne une chaîne vide pour un joueur n'ayant jamais
    joué en sélection (smatchs_nat == 0), pour ne pas afficher un bloc
    entièrement à zéro."""
    smatchs_nat = getattr(p, "smatchs_nat", 0)
    if not smatchs_nat:
        return ""
    sbut_nat = getattr(p, "sbut_nat", 0)
    sdpas_nat = getattr(p, "sdpas_nat", 0)
    smatchs_capitanat_nat = getattr(p, "smatchs_capitanat_nat", 0)
    rows = [("Matchs joués", smatchs_nat), ("Buts", sbut_nat), ("Passes décisives", sdpas_nat)]
    if smatchs_capitanat_nat:
        rows.append(("Matchs en tant que capitaine", round(smatchs_capitanat_nat)))
    rows_html = "".join(f"<tr><td>{label}</td><td>{value}</td></tr>" for label, value in rows)
    return f"""
    <h2>Statistiques carrière internationale (all-time)</h2>
    <div class="card">
      <table><tr><th>Statistique</th><th>Total carrière (sélection)</th></tr>{rows_html}</table>
    </div>
    """


def _player_national_trophy_count(p):
    """Titres remportés AVEC LA SÉLECTION (Coupe du Monde, Euro, Copa...)."""
    return sum(getattr(p, k, 0) or 0 for k in NATION_TITLE_ATTRS)


def _player_trophies_html(p, retired=False):  # v11.4.1 : + retired (texte de carrière terminée)
    """Palmarès collectif de la carrière : même présentation que la fiche
    entraîneur (_coach_trophies_html) — tableau des titres par compétition,
    puis \"Détail des titres\" daté (saison / compétition / équipe, cf.
    player_history.py)."""
    g = lambda attr: getattr(p, attr, 0) or 0
    rows = [
        ("Ligue des Champions (UCL)", g("ucl")), ("Ligue Europa (UEL)", g("uel")),
        ("Ligue Europa Conférence (UECL)", g("uecl")), ("Supercoupe d'Europe", g("usc")),
        ("Championnats nationaux", g("champ")), ("Coupes nationales", g("cupn")),
        ("Supercoupes nationales", g("sup_cupn")),
        ("Coupe du Monde", g("wc")), ("Euro", g("euro")),
        ("Copa América", g("copa_america")),
        ("Coupe d'Afrique des Nations", g("can")),
        ("Coupe d'Asie des Nations", g("coupe_asie")),
        ("Coupe d'Océanie", g("coupe_oceanie")),
        ("Ligue des Nations", g("nation_league")),
    ]
    # v12.5.4 : les titres de jeunes (Championnat U21, Youth League) sont désormais AJOUTÉS au tableau du palmarès collectif
    # et au « Total » de cet onglet (avant : bloc « Titres U21 » séparé, hors total). Comptés d'après le palmarès daté
    # (trophy_history) ET le compteur de carrière (le plus grand des deux). Seul l'affichage change : p.get_trophies() et les
    # classements de trophées (Top 5 Trophées, légendes...) restent inchangés.
    _hist_kinds = [t.get("kind") for t in trophy_history_of(p)]
    u21_rows = [(label, max(g(kind), _hist_kinds.count(kind)))
                for label, kind in (("Championnat U21", "u21_champ"), ("Youth League", "youth_league"))]
    # v12.6.0 : + titres de sélections U21 (Euro U21, Jeux Olympiques, Coupe du Monde U21...), cf. u21_nations.py
    u21_rows += [(label, max(g(kind), _hist_kinds.count(kind))) for kind, label in u21_nations.kind_labels().items()]
    rows = rows + u21_rows   # v12.5.4
    rows_html = "".join(f"<tr><td>{label}</td><td>{count}</td></tr>" for label, count in rows if count)
    total = p.get_trophies() + sum(count for _label, count in u21_rows)   # v12.5.4 : + titres U21
    # v12.6.0 : statistiques en sélection U21 (matchs / buts / passes, détail par compétition)
    u21n_card = ""   # v12.6.7 : le bloc « Sélection U21 » sous le palmarès collectif est supprimé (stats U21 : onglet Statistiques)
    if False and getattr(p, "u21n_matchs", 0):
        log_rows = "".join(
            f"<tr><td>{e['saison']}</td><td>{e['competition']}</td><td>{_team_link(e['equipe'], depth=1)}</td>"
            f"<td>{e['matchs']}</td><td>{e['buts']}</td><td>{e['dpas']}</td></tr>"
            for e in reversed(getattr(p, "u21n_log", None) or []))
        u21n_card = f"""
    <h3>Sélection U21</h3>
    <div class="card">
      <div class="award-name">{p.u21n_matchs} match{'s' if p.u21n_matchs > 1 else ''} &middot; {getattr(p, 'u21n_buts', 0)} but(s) &middot; {getattr(p, 'u21n_dpas', 0)} passe(s)</div>
      <table><tr><th>Saison</th><th>Compétition</th><th>Équipe</th><th>Matchs</th><th>Buts</th><th>Passes</th></tr>{log_rows}</table>
    </div>"""
    if not rows_html:
        return f"""
        <h2>Palmarès (toute la carrière)</h2>
        <div class="card">Aucun trophée collectif remporté {"durant sa carrière" if retired else "à ce jour"}.</div>
        {u21n_card}
        """  # v11.4.1 : texte adapté à un retraité
    main_card = (f"""
    <div class="card">
      <div class="award-title">Total</div>
      <div class="award-name">{total} trophée{'s' if total > 1 else ''}</div>
      <table><tr><th>Compétition</th><th>Titres</th></tr>{rows_html}</table>
    </div>""" if rows_html else "")
    return f"""
    <h2>Palmarès (toute la carrière)</h2>
    {main_card}
    {_player_trophy_history_html(p)}
    {u21n_card}
    """  # v12.5.4 : bloc « Titres U21 » séparé supprimé (intégré au tableau et au total ci-dessus)


def _player_trophy_history_html(p):
    """Détail daté du palmarès (saison / compétition / équipe), du plus récent
    au plus ancien. Les titres antérieurs à l'historique daté apparaissent
    avec une saison inconnue (\"—\")."""
    history = trophy_history_of(p)
    if not history:
        return ""
    rows = "".join(
        f"<tr><td>{t.get('saison', '—')}</td><td>{t.get('competition', '')}</td>"
        f"<td>{_team_link(t['equipe'], depth=1) if t.get('equipe') else '—'}</td></tr>"
        for t in reversed(history)
    )
    return f"""
    <h3>Détail des titres</h3>
    <div class="card">
      <table><tr><th>Saison</th><th>Compétition</th><th>Équipe</th></tr>{rows}</table>
    </div>
    """


_AWARD_BADGES = {
    "bo": ("🥇", "badge-champion"), "gobo": ("🌟", "badge-finalist"),
    "toty": ("⭐", "badge-finalist"), "uefam": ("🎖️", "badge-finalist"),
    "sdom": ("👟", "badge-champion"), "pk": ("🚀", "badge-finalist"),
    "yas": ("🧤", "badge-champion"), "bocaf": ("🌍", "badge-champion"),
}

# Badges des titres de meilleur buteur/passeur par compétition (cf.
# player_history.SCORER_AWARD_FIELDS) : même présentation que _AWARD_BADGES
# ci-dessus, ⚽ pour les buteurs et 🎯 pour les passeurs.
_SCORER_AWARD_BADGES = {
    "mb_champ": ("⚽", "badge-champion"), "mp_champ": ("🎯", "badge-finalist"),
    "mb_ucl": ("⚽", "badge-champion"), "mp_ucl": ("🎯", "badge-finalist"),
    "mb_uel": ("⚽", "badge-champion"), "mp_uel": ("🎯", "badge-finalist"),
    "mb_uecl": ("⚽", "badge-champion"), "mp_uecl": ("🎯", "badge-finalist"),
    "mb_wc": ("⚽", "badge-champion"), "mp_wc": ("🎯", "badge-finalist"),
    "mb_euro": ("⚽", "badge-champion"), "mp_euro": ("🎯", "badge-finalist"),
    "mb_copa": ("⚽", "badge-champion"), "mp_copa": ("🎯", "badge-finalist"),
    "mb_can": ("⚽", "badge-champion"), "mp_can": ("🎯", "badge-finalist"),
    "mb_asie": ("⚽", "badge-champion"), "mp_asie": ("🎯", "badge-finalist"),
    "mb_oceanie": ("⚽", "badge-champion"), "mp_oceanie": ("🎯", "badge-finalist"),
    "mb_lnations": ("⚽", "badge-champion"), "mp_lnations": ("🎯", "badge-finalist"),
}

# Badges des MVP/équipes type PAR SCOPE (9.9, cf.
# player_history.MVP_AWARD_FIELDS / TOTC_AWARD_FIELDS) : 🏅 pour le
# meilleur joueur, 🧩 pour une sélection en équipe type.
_MVP_TOTC_BADGES = {
    "mvp_champ": ("🏅", "badge-champion"), "totc_champ": ("🧩", "badge-finalist"),
    # 9.10 : idem, coupes d'Europe (🏅) et compétitions de sélection (🌍),
    # cf. player_history.award_mvp_and_team_europe/award_mvp_and_team_selection.
    "mvp_ucl": ("🏅", "badge-champion"), "totc_ucl": ("🧩", "badge-finalist"),
    "mvp_uel": ("🏅", "badge-champion"), "totc_uel": ("🧩", "badge-finalist"),
    "mvp_uecl": ("🏅", "badge-champion"), "totc_uecl": ("🧩", "badge-finalist"),
    "mvp_wc": ("🌍", "badge-champion"), "totc_wc": ("🧩", "badge-finalist"),
    "mvp_euro": ("🌍", "badge-champion"), "totc_euro": ("🧩", "badge-finalist"),
    "mvp_copa": ("🌍", "badge-champion"), "totc_copa": ("🧩", "badge-finalist"),
    "mvp_can": ("🌍", "badge-champion"), "totc_can": ("🧩", "badge-finalist"),
    "mvp_asie": ("🌍", "badge-champion"), "totc_asie": ("🧩", "badge-finalist"),
    "mvp_oceanie": ("🌍", "badge-champion"), "totc_oceanie": ("🧩", "badge-finalist"),
    "mvp_lnations": ("🌍", "badge-champion"), "totc_lnations": ("🧩", "badge-finalist"),
    # v12.14.0 : Jeune de l'année du championnat (même icône que le Golden Boy)
    "jeune_champ": ("🌟", "badge-champion"),
}


# v12.6.3 : badges des distinctions des compétitions U21 (mêmes icônes que le senior : ⚽ buteur, 🎯 passeur, 🏅/🌍 MVP, 🧩 équipe type)
for _suf in [x[1] for x in player_history.U21_SEL_COMPS + player_history.U21_CLUB_COMPS]:
    _is_sel = _suf in player_history.U21_SEL_SUFFIXES
    _SCORER_AWARD_BADGES[f"mb_{_suf}"] = ("⚽", "badge-champion")
    _SCORER_AWARD_BADGES[f"mp_{_suf}"] = ("🎯", "badge-finalist")
    _MVP_TOTC_BADGES[f"mvp_{_suf}"] = ("🌍" if _is_sel else "🏅", "badge-champion")
    _MVP_TOTC_BADGES[f"totc_{_suf}"] = ("🧩", "badge-finalist")


def _player_awards_html(p, retired=False):  # v11.4.1 : + retired (texte de carrière terminée)
    """Distinctions individuelles (Ballon d'Or, Golden Boy, TOTY..., et
    depuis la 9.8 les titres de meilleur buteur/passeur par compétition,
    cf. SCORER_AWARD_FIELDS) : même présentation que la fiche entraîneur
    (_coach_awards_html) — badges de synthèse, puis tableau daté (saison /
    distinction / équipe)."""
    badges = ""
    for key, label in AWARD_FIELDS:
        count = getattr(p, key, 0) or 0
        if count:
            emoji, css = _AWARD_BADGES.get(key, ("⭐", "badge-finalist"))
            badges += f'<span class="badge {css}">{emoji} {count}x {label}</span> '
    for key, label in SCORER_AWARD_FIELDS:
        count = getattr(p, key, 0) or 0
        if count:
            emoji, css = _SCORER_AWARD_BADGES.get(key, ("⚽", "badge-finalist"))
            badges += f'<span class="badge {css}">{emoji} {count}x {label}</span> '
    # v12.14.0 : + YOUNG_AWARD_FIELDS (Jeune de l'année du championnat)
    for key, label in MVP_AWARD_FIELDS + TOTC_AWARD_FIELDS + YOUNG_AWARD_FIELDS:
        count = getattr(p, key, 0) or 0
        if count:
            emoji, css = _MVP_TOTC_BADGES.get(key, ("🏅", "badge-finalist"))
            badges += f'<span class="badge {css}">{emoji} {count}x {label}</span> '
    history = award_history_of(p)
    if not (badges or history):
        return f"""
        <h2>Distinctions</h2>
        <div class="card">Aucune distinction personnelle {"durant sa carrière" if retired else "à ce jour"}.</div>
        """  # v11.4.1 : f-string + texte adapté à un retraité
    detail = ""
    if history:
        rows = "".join(
            f"<tr><td>{a.get('saison', '—')}</td><td>{a.get('label', '')}</td>"
            f"<td>{_team_link(a['equipe'], depth=1) if a.get('equipe') else '—'}</td></tr>"
            for a in reversed(history)
        )
        detail = (f'<table><tr><th>Saison</th><th>Distinction</th>'
                  f'<th>Équipe</th></tr>{rows}</table>')
    return f"""
    <h2>Distinctions</h2>
    <div class="card">
      {badges}
      {detail}
    </div>
    """


def _player_season_results_html(p, season_label, context):
    """Résultats du CLUB actuel du joueur cette saison, dans toutes les
    compétitions disputées (championnat national + coupes nationales +
    coupes d'Europe + supercoupe d'Europe) : réutilise exactement la même
    logique que la fiche club, pour rester cohérent d'une page à l'autre."""
    if p.club in _NON_CLUB_NAMES or p.club == "Suspendu":
        return f'<div class="card">{p.name} n\'a pas de club cette saison ({p.club}).</div>'
    domestic_results, domestic_trophies = _club_domestic_results(p.club, context.get("domestic_leagues"))
    euro_results = _club_euro_results(p.club, context)
    sections = []
    if domestic_results:
        rows = "".join(
            f"<tr><td>{r['competition']}</td><td>{r['rank']}e / {r['total']}</td><td>{r['points']} pts</td>"
            f"<td>{' '.join(f'<span class=\"badge badge-champion\">{s}</span>' for s in r['status'])}</td></tr>"
            for r in domestic_results
        )
        sections.append(f"<h3>Championnat national</h3><table><tr><th>Compétition</th><th>Position</th><th>Points</th><th>Statut</th></tr>{rows}</table>")
    if domestic_trophies:
        badges = "".join(f'<span class="badge badge-champion">{t}</span> ' for t in domestic_trophies)
        sections.append(f"<h3>Coupes nationales</h3><div>{badges}</div>")
    if euro_results:
        rows = "".join(f"<tr><td>{e['competition']}</td><td>{e['summary']}</td></tr>" for e in euro_results)
        sections.append(f"<h3>Coupes d'Europe</h3><table><tr><th>Compétition</th><th>Résultat</th></tr>{rows}</table>")
    if not sections:
        return f'<div class="card">{_club_link(p.club, depth=1)} n\'a pas évolué dans une compétition suivie cette saison.</div>'
    return f'<div class="card">{"".join(sections)}</div>'


def _player_club_history_html(p):
    """Historique saison par saison du joueur (p.season_history) : une ligne
    par saison jouée, avec le club de l'époque et les stats réalisées cette
    saison-là (buts, passes décisives, matchs, note). Remplace l'ancien
    résumé sous forme de chips de clubs (self.pc), moins informatif."""
    history = getattr(p, "season_history", None) or []
    if not history:
        # Compat. ascendante : aucune saison encore enregistrée (ex : joueur
        # tout juste créé, ou sauvegarde antérieure au suivi season_history)
        # -> on retombe sur l'ancien parcours de clubs dédupliqué.
        path = []
        for c in p.pc:
            if not path or path[-1] != c:
                path.append(c)
        chips = " &rarr; ".join(_club_link(c, depth=1) if c not in _NON_CLUB_NAMES and c != "Suspendu" else c for c in path)
        return f"""
        <h2>Historique de club</h2>
        <div class="card">{chips}</div>
        """
    # FIX (demande utilisateur) : les buts/passes décisives inscrits en
    # SÉLECTION NATIONALE cette saison-là (h["buts_selection"] /
    # h["passes_selection"], cf. players.py::player_saison) n'étaient
    # jusqu'ici jamais ajoutés aux colonnes "Buts"/"Passes décisives" de ce
    # tableau — celui-ci n'affichait que les buts inscrits en club
    # (h["buts"]). Un but marqué en équipe nationale disparaissait donc de
    # l'historique saison par saison du joueur (alors qu'il est bien compté
    # dans son total carrière, cf. _player_career_stats_html qui fait déjà
    # p.sbut + p.sbut_nat). On fusionne donc club + sélection ici aussi, par
    # cohérence avec le reste de la fiche joueur.
    # FIX (demande utilisateur) : même chose pour les matchs joués — la
    # colonne n'affichait jusqu'ici que h["matchs_joues"] (club), jamais
    # h["matchs_joues_selection"] (sélection nationale, cf. players.py::
    # player_saison), par cohérence avec la fusion club+sélection déjà faite
    # juste au-dessus pour les buts/passes décisives.
    rows = "".join(
        f"<tr><td>{h.get('saison') or '?'}</td>"
        f"<td>{_club_link(h['club'], depth=1) if h.get('club') not in _NON_CLUB_NAMES and h.get('club') != 'Suspendu' else h.get('club')}</td>"
        # v12.6.6 : la sélection U21 n'est plus ajoutée à ces totaux (elle a son bloc « Statistiques U21 »)
        f"<td>{h.get('buts', 0) + h.get('buts_selection', 0)}</td>"
        f"<td>{h.get('passes_decisives', 0) + h.get('passes_selection', 0)}</td>"
        f"<td>{h.get('matchs_joues', 0) + h.get('matchs_joues_selection', 0)}</td>"
        f"<td>{h.get('note', '—')} / 100</td></tr>"
        for h in reversed(history)
    )
    return f"""
    <h2>Historique des saisons</h2>
    <div class="card">
      <table><tr><th>Saison</th><th>Club</th><th>Buts</th><th>Passes décisives</th><th>Matchs</th><th>Note</th></tr>
      {rows}
      </table>
    </div>
    """


def _player_transfer_history_html(p):
    if not p.transfer_history:
        return """
        <h2>Historique des transferts</h2>
        <div class="card">Aucun transfert enregistré depuis la mise en place du suivi détaillé
        (les mouvements antérieurs restent visibles dans l'historique de club ci-dessus).</div>
        """
    rows = "".join(
        f"<tr><td>{t['saison'] or '?'}</td><td>{_club_link(t['de'], depth=1) if t['de'] not in _NON_CLUB_NAMES else t['de']}</td>"
        f"<td>{_club_link(t['vers'], depth=1) if t['vers'] not in _NON_CLUB_NAMES else t['vers']}</td>"
        f"<td>{t['type']}</td><td>{(str(t['montant']) + '&nbsp;M€') if t['montant'] else '—'}</td><td>{t['age']}&nbsp;ans</td></tr>"
        for t in reversed(p.transfer_history)
    )
    return f"""
    <h2>Historique des transferts</h2>
    <div class="card">
      <table><tr><th>Saison</th><th>De</th><th>Vers</th><th>Type</th><th>Montant</th><th>Âge</th></tr>{rows}</table>
    </div>
    """


def _player_injury_history_html(p):
    if not p.injury_history:
        return """
        <h2>Historique des blessures</h2>
        <div class="card">Aucune blessure enregistrée depuis la mise en place du suivi détaillé.</div>
        """
    rows = "".join(
        f"<tr><td>{i['saison'] or '?'}</td><td>{_club_link(i['club'], depth=1) if i.get('club') not in _NON_CLUB_NAMES else i.get('club')}</td>"
        f"<td>{i.get('type', 'Blessure')}{' (chronique)' if i.get('chronique') else ''}</td><td>{i.get('zone', '?')}</td>"
        f"<td>{i.get('gravite', '?')}</td><td>{i.get('duree_matchs', i.get('duree_mois', '?'))}&nbsp;match(s)</td><td>{i['age']}&nbsp;ans</td></tr>"
        for i in reversed(p.injury_history)
    )
    return f"""
    <h2>Historique des blessures</h2>
    <div class="card">
      <table><tr><th>Saison</th><th>Club</th><th>Type</th><th>Zone</th><th>Gravité</th><th>Indisponibilité</th><th>Âge</th></tr>{rows}</table>
    </div>
    """


def _player_suspension_history_html(p):
    if not p.suspension_history:
        return """
        <h2>Historique des suspensions</h2>
        <div class="card">Aucune suspension enregistrée depuis la mise en place du suivi détaillé.</div>
        """
    rows = "".join(
        f"<tr><td>{s['saison'] or '?'}</td><td>{_club_link(s['club'], depth=1) if s.get('club') not in _NON_CLUB_NAMES else s.get('club')}</td>"
        f"<td>{s.get('duree_matchs', s.get('duree_ans'))}{'&nbsp;match(s)' if 'duree_matchs' in s else '&nbsp;an(s)'}</td>"
        f"<td>{s.get('gravite', '?')}</td><td>{s['motif']}{' (chronique)' if s.get('chronique') else ''}</td><td>{s['age']}&nbsp;ans</td></tr>"
        for s in reversed(p.suspension_history)
    )
    return f"""
    <h2>Historique des suspensions</h2>
    <div class="card">
      <table><tr><th>Saison</th><th>Club au moment des faits</th><th>Durée</th><th>Gravité</th><th>Motif</th><th>Âge</th></tr>{rows}</table>
    </div>
    """


def _player_notable_matches_html(p, season_label):
    """Détail match par match des buts/passes décisives de la saison en
    cours (cf. players.py::_repartir_buts_passes), pour rattacher les stats
    du joueur à des matchs précis plutôt qu'à un simple cumul (audit §4/§5).
    """
    history = getattr(p, "season_history", None) or []
    entry = None
    for h in reversed(history):
        if h.get("saison") == season_label:
            entry = h
            break
    matchs = (entry or {}).get("matchs") or []
    matchs = [m for m in matchs if m.get("buts") or m.get("passes")]
    if not matchs:
        return ""
    terrain_label = {"domicile": "dom.", "exterieur": "ext.", "neutre": "terrain neutre"}
    rows = []
    for m in matchs:
        contrib = []
        if m["buts"]:
            contrib.append(f"{'⚽ ' * min(m['buts'], 5)}{m['buts']} but" + ("s" if m["buts"] > 1 else ""))
        if m["passes"]:
            contrib.append(f"{m['passes']} passe" + ("s" if m["passes"] > 1 else "") + " décisive" + ("s" if m["passes"] > 1 else ""))
        rows.append(
            f"<tr><td>{_club_link(m['adversaire'], depth=1)}</td>"
            f"<td>{_match_link(m.get('match_id'), str(m['score_pour']) + '-' + str(m['score_contre']))}</td>"   # v13.5.0 : score cliquable
            f"<td>{m['competition']}</td>"
            f"<td>{terrain_label.get(m['terrain'], m['terrain'])}</td>"
            f"<td>{' &middot; '.join(contrib)}</td></tr>"
        )
    return f"""
    <h2>Matchs marquants ({season_label})</h2>
    <div class="card">
      <table><tr><th>Adversaire</th><th>Score</th><th>Compétition</th><th>Terrain</th><th>Contribution</th></tr>
      {"".join(rows)}
      </table>
    </div>
    """


def _player_selection_html(p, season_label):
    """Détail match par match des buts/passes décisives EN SÉLECTION
    NATIONALE cette saison (players.py::_distribute_nation_matches),
    même principe que _player_notable_matches_html mais pour les matchs
    internationaux (Coupe du Monde, Euro, Ligue des Nations...)."""
    history = getattr(p, "season_history", None) or []
    entry = None
    for h in reversed(history):
        if h.get("saison") == season_label:
            entry = h
            break
    if not entry or not (entry.get("buts_selection") or entry.get("passes_selection")):
        return ""
    matchs = [m for m in (entry.get("matchs_selection") or []) if m.get("buts") or m.get("passes")]
    terrain_label = {"domicile": "dom.", "exterieur": "ext.", "neutre": "terrain neutre"}
    rows = []
    for m in matchs:
        contrib = []
        if m["buts"]:
            contrib.append(f"{'⚽ ' * min(m['buts'], 5)}{m['buts']} but" + ("s" if m["buts"] > 1 else ""))
        if m["passes"]:
            contrib.append(f"{m['passes']} passe" + ("s" if m["passes"] > 1 else "") + " décisive" + ("s" if m["passes"] > 1 else ""))
        rows.append(
            f"<tr><td>{_nation_link(m['adversaire'], depth=1)}</td>"
            f"<td>{_match_link(m.get('match_id'), str(m['score_pour']) + '-' + str(m['score_contre']))}</td>"   # v13.5.0 : score cliquable
            f"<td>{m['competition']}</td>"
            f"<td>{terrain_label.get(m['terrain'], m['terrain'])}</td>"
            f"<td>{' &middot; '.join(contrib)}</td></tr>"
        )
    rows_html = "".join(rows) if rows else '<tr><td colspan="5">Détail match par match indisponible.</td></tr>'
    return f"""
    <h2>Sélection nationale ({season_label})</h2>
    <div class="card">
      <div class="award-meta">{entry.get('buts_selection', 0)} but(s) &middot; {entry.get('passes_selection', 0)} passe(s) décisive(s) avec {p.nat.gent.lower()}</div>
      <table><tr><th>Adversaire</th><th>Score</th><th>Compétition</th><th>Terrain</th><th>Contribution</th></tr>
      {rows_html}
      </table>
    </div>
    """


_PLAYERS_INDEX_MAX_LINKED = 500  # au-delà, le nom reste affiché mais sans fiche générée (volume trop important)


def _players_index_html(player_list, season_label, back_href, max_linked=None, header_html=""):
    """Page « Joueurs » (11.1.9) : une carte pleine largeur par joueur — nom,
    abréviation du poste, nationalité, club, valeur, trophées, distinctions,
    et totaux CARRIÈRE de buts, passes décisives et matchs (club + sélection,
    mêmes totaux que la fiche joueur). Triée par valeur marchande par défaut ;
    bouton « Trier par » à liste déroulante.

    Au-delà de `max_linked` entrées, le nom est affiché sans lien (fiche non
    générée en mode statique). En mode à la demande (viewer.py), `max_linked`
    est très grand et tous les joueurs sont cliquables."""
    if max_linked is None:
        max_linked = _PLAYERS_INDEX_MAX_LINKED
    joueurs = sorted(
        [p for p in (player_list or []) if getattr(p, "club", None) not in (None, "Retraite")],
        key=lambda p: p.valeur, reverse=True,
    )
    rows = []
    for i, p in enumerate(joueurs):
        name_cell = _player_link(p.name, depth=0) if i < max_linked else _esc(p.name)
        club_cell = _club_link(p.club, depth=0) if p.club not in _NON_CLUB_NAMES and p.club != "Suspendu" else p.club
        trophies = p.get_trophies() if hasattr(p, "get_trophies") else getattr(p, "trophies", 0)
        awards = total_individual_awards(p)
        # v12.6.6 : totaux SÉNIORS (la part en club U21 est retranchée, elle est dans « Statistiques U21 »)
        _sc = _senior_career_counts(p)
        buts = _sc[1] + (getattr(p, "sbut_nat", 0) or 0)
        passes = _sc[2] + (getattr(p, "sdpas_nat", 0) or 0)
        matchs = _sc[0] + (getattr(p, "smatchs_nat", 0) or 0)
        pot = potential.ensure(p)   # v12.2.0 : potentiel (plafond de valeur), calculé à la volée pour les anciennes sauvegardes
        rows.append(_team_row_html(
            i + 1, name_cell,
            {"valeur": p.valeur, "potentiel": pot, "trophees": trophies, "distinctions": awards, "buts": buts,
             "passes": passes, "matchs": matchs, "nom": p.name, "poste": p.post.abrv,
             "nat": p.nat.gent, "club": p.club},
            [("Poste", p.post.abrv), ("Nationalité", p.nat.gent), ("Club", club_cell),
             ("Valeur", f"{p.valeur}&nbsp;M€", "valeur"),
             ("Potentiel", f"{pot}&nbsp;M€", "potentiel"),   # v12.2.0
             # v12.2.0 : clés data-field (masquables par le tri « Potentiel », cf. data-hide plus bas)
             ("Trophées", trophies, "trophees"), ("Distinctions", awards, "distinctions"),
             ("Buts", buts, "buts"), ("Passes D.", passes, "passes"), ("Matchs", matchs, "matchs")],
            extra_class="player-row",
        ))
    note = ""
    if len(joueurs) > max_linked:
        note = (
            f'<p class="award-meta">Seuls les {max_linked} premiers ont une fiche cliquable '
            f"(sur {len(joueurs)} joueurs au total) afin de ne pas générer un nombre excessif de pages.</p>"
        )
    sort_box = _sortable_cards_html("players-cards", "".join(rows), [
        ("valeur", "Valeur marchande", "number", True),
        # v12.2.0 : tri par potentiel (plafond de valeur) ; 5e élément = champs masqués quand ce tri est choisi
        ("potentiel", "Potentiel", "number", False, ["trophees", "distinctions", "buts", "passes"]),
        ("trophees", "Trophées", "number", False),
        ("distinctions", "Distinctions", "number", False),
        ("buts", "Buts (carrière)", "number", False),
        ("passes", "Passes décisives (carrière)", "number", False),
        ("matchs", "Matchs (carrière)", "number", False),
        ("nom", "Nom du joueur", "string", False),
        ("poste", "Poste", "string", False),
        ("nat", "Nationalité", "string", False),
        ("club", "Club", "string", False),
    ])
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Tous les joueurs — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container wide">  <!-- v11.5.0 : conteneur élargi (les 12 colonnes de la ligne débordaient de la carte) -->
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>Tous les joueurs</h1>
  <div class="subtitle">{len(joueurs)} joueurs — Saison {season_label}</div>
  {header_html}
  {note}
  {sort_box}
  <footer>ProFootball2026 — classement des joueurs</footer>
</div>
{_CARD_SORT_JS}
</body>
</html>
"""


def _retired_index_html(former_players, season_label, back_href, max_linked=None, header_html=""):
    """Page « Retraités » (11.1.9) : une carte pleine largeur par joueur retraité
    — nom, poste, nationalité, dernier club, âge, trophées, distinctions, buts,
    passes décisives, matchs et transfert record. Triée par transfert record
    (valeur au pic de carrière) par défaut ; bouton « Trier par » à liste
    déroulante. Cliquables vers leur fiche de carrière."""
    if max_linked is None:
        max_linked = _PLAYERS_INDEX_MAX_LINKED
    retraites = sorted(former_players or [], key=lambda p: (-(p.pval or 0), p.name))
    rows = []
    for i, p in enumerate(retraites):
        name_cell = _player_link(p.name, depth=0) if i < max_linked else _esc(p.name)
        last = getattr(p, "last_club", None)
        last_cell = (_club_link(last, depth=0) if last not in _NON_CLUB_NAMES and last != "Suspendu" else last) if last else "—"
        buts = (p.sbut or 0) + (getattr(p, "sbut_nat", 0) or 0)
        passes = (p.sdpas or 0) + (getattr(p, "sdpas_nat", 0) or 0)
        matchs = sum((h.get("matchs_joues") or 0) for h in (p.season_history or []))
        # 9.11 : total_individual_awards() inclut aussi mvp_*/totc_* (Meilleur
        # joueur / Équipe Type de la compétition), oubliés jusqu'ici de ce total.
        awards = total_individual_awards(p)
        trophies = p.get_trophies()
        pval = p.pval or 0
        rows.append(_team_row_html(
            i + 1, name_cell,
            {"valeur": pval, "age": p.age, "trophees": trophies, "distinctions": awards,
             "buts": buts, "passes": passes, "matchs": matchs, "nom": p.name,
             "poste": p.post.abrv, "nat": p.nat.gent, "club": last or ""},
            [("Poste", p.post.abrv), ("Nationalité", p.nat.gent), ("Dernier club", last_cell),
             ("Âge", f"{p.age}&nbsp;ans"), ("Trophées", trophies), ("Distinctions", awards),
             ("Buts", buts), ("Passes D.", passes), ("Matchs", matchs),
             ("Transfert record", f"{pval}&nbsp;M€" if pval else "—")],
            extra_class="retired-row",
        ))
    note = ""
    if len(retraites) > max_linked:
        note = (
            f'<p class="award-meta">Seuls les {max_linked} premiers ont une fiche cliquable '
            f"(sur {len(retraites)} retraités au total) afin de ne pas générer un nombre excessif de pages.</p>"
        )
    sort_box = _sortable_cards_html("retired-cards", "".join(rows), [
        ("valeur", "Transfert record", "number", True),
        ("trophees", "Trophées", "number", False),
        ("distinctions", "Distinctions", "number", False),
        ("buts", "Buts (carrière)", "number", False),
        ("passes", "Passes décisives (carrière)", "number", False),
        ("matchs", "Matchs (carrière)", "number", False),
        ("age", "Âge", "number", False),
        ("nom", "Nom du joueur", "string", False),
        ("poste", "Poste", "string", False),
        ("nat", "Nationalité", "string", False),
        ("club", "Dernier club", "string", False),
    ])
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Tous les joueurs retraités — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container wide">  <!-- v11.5.0 : conteneur élargi (les 12 colonnes de la ligne débordaient de la carte) -->
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>Tous les joueurs retraités</h1>
  <div class="subtitle">{len(retraites)} retraités — Saison {season_label}</div>
  {header_html}
  {note}
  {sort_box}
  <footer>ProFootball2026 — joueurs retraités</footer>
</div>
{_CARD_SORT_JS}
</body>
</html>
"""


def _clubs_index_html(club_list, player_list, season_label, back_href, header_html="",
                      winners=None, link_players=True, coach_list=None, academy_registry=None):   # v12.9.1 : + academy_registry
    """Page « Clubs » (11.1.9) : un carte pleine largeur par club — nom, valeur
    totale (somme des valeurs de ses joueurs), niveau UEFA, trophées gagnés,
    entraîneur, capitaine et vice-capitaine. Triée par niveau UEFA par défaut ;
    un bouton à liste déroulante permet de changer le mode de tri."""
    valeur_totale = {}
    captains, vices = {}, {}
    for p in (player_list or []):
        club = getattr(p, "club", None)
        if club in (None, "Retraite", "Suspendu"):
            continue
        valeur_totale[club] = round(valeur_totale.get(club, 0) + p.valeur, 2)   # v12.4.1 : arrondi 0.00
        role = getattr(p, "captain_role", None)
        if role == "C":
            captains[club] = p.name
        elif role == "VC":
            vices[club] = p.name
    trophies = {w.nom: w.get_trophies() for w in (winners or [])}
    # Entraîneur : MÊME source que le bloc « Entraîneur » de la fiche club
    # (coach_list, i.e. le coach en poste pendant la saison), car `club.coach`
    # peut être vide/obsolète sur les objets Club du contexte.
    coach_of_club = {}
    for _c in (coach_list or []):
        _team = getattr(_c, "club", None)
        if _team and getattr(_c, "team_type", "club") != "selection":
            coach_of_club.setdefault(_team, _c.name)

    def _pl(name):
        if not name:
            return "—"
        return _player_link(name, depth=0) if link_players else _esc(name)

    # v13.0.0 : tri par VALEUR UEFA (5 saisons, cf. uefa_coef.py) et non plus par note de niveau nv
    clubs = sorted(club_list or [], key=lambda c: (-getattr(c, "uefa", 0), -c.nv, c.nom))
    rows = []
    for i, c in enumerate(clubs):
        v = round(valeur_totale.get(c.nom, 0), 2)   # v12.4.1 : arrondi 0.00
        t = trophies.get(c.nom, 0)
        coach = coach_of_club.get(c.nom) or getattr(c, "coach", None)
        # v12.9.1 : note du centre de formation du club (celle de l'équipe première pour une équipe B/U21) ; -1 = inconnue (ancienne sauvegarde)
        _acad = (academy_registry or {}).get(academy.root_club(c.nom)) if academy.ENABLED else None
        note_centre = int(_acad["note"]) if _acad else -1
        rows.append(_team_row_html(
            i + 1, _club_link_plain(c.nom, depth=0),
            {"nom": c.nom, "valeur": v, "niveau": round(getattr(c, "uefa", 0), 2), "trophees": t, "formation": note_centre},   # v12.9.1 : + formation ; v13.0.0 : niveau = valeur UEFA
            # v12.4.1 : valeur totale affichée à 0.00
            # v12.9.2 : champs « Valeur totale » (clé valeur) et « Centre de formation » (clé formation) masquables selon le tri choisi
            [("Valeur totale", f"{v:.2f}&nbsp;M€", "valeur"), ("Niveau UEFA", f"{getattr(c, 'uefa', 0):.0f}"), ("Note de niveau", c.nv),   # v13.0.0 : valeur UEFA (5 saisons) + note de niveau (attaque + défense)
             ("Centre de formation", f"{note_centre} / 100" if note_centre >= 0 else "—", "formation"),   # v12.9.1
             ("Trophées", t),
             ("Entraîneur", _coach_link_plain(coach, depth=0) if coach else "—"),
             ("Capitaine", _pl(captains.get(c.nom)))],   # v13.0.3 : « Vice-capitaine » retiré de la liste des clubs
        ))
    # v12.9.2 : la note du centre de formation n'est affichée que si le tri choisi est « Centre de formation » ;
    # dans ce cas, la valeur totale de l'effectif est masquée (5e élément = champs à cacher quand l'option est choisie)
    sort_box = _sortable_cards_html("clubs-cards", "".join(rows), [
        ("niveau", "Niveau UEFA", "number", True, ["formation"]),
        ("valeur", "Valeur totale", "number", False, ["formation"]),
        ("formation", "Centre de formation", "number", False, ["valeur"]),   # v12.9.1 : tri par note du centre de formation
        ("trophees", "Trophées gagnés", "number", False, ["formation"]),
        ("nom", "Nom du club", "string", False, ["formation"]),
    ])
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Tous les clubs — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>Tous les clubs</h1>
  <div class="subtitle">{len(clubs)} clubs — Saison {season_label}</div>
  {header_html}
  {sort_box}
  <footer>ProFootball2026 — classement des clubs</footer>
</div>
{_CARD_SORT_JS}
</body>
</html>
"""


def _nations_index_html(nation_list, nation_squads, season_label, back_href, header_html="",
                        link_players=True):
    """Page « Nations » (11.1.9) : même principe que la page Clubs — une carte
    pleine largeur par nation (valeur totale de la sélection, niveau FIFA,
    trophées, sélectionneur, capitaine, vice-capitaine), triée par niveau FIFA
    par défaut avec un bouton à liste déroulante pour changer le tri."""
    nation_squads = nation_squads or {}

    def _pl(name):
        if not name:
            return "—"
        return _player_link(name, depth=0) if link_players else _esc(name)

    nations = sorted(nation_list or [], key=lambda n: n.nv, reverse=True)
    rows = []
    for i, n in enumerate(nations):
        squad = nation_squads.get(n.nom) or []
        v = round(sum(p.valeur for p in squad), 2)   # v12.4.1 : arrondi 0.00
        t = n.get_trophies()
        cap = next((p.name for p in squad if getattr(p, "nat_captain_role", None) == "C"), None)
        vice = next((p.name for p in squad if getattr(p, "nat_captain_role", None) == "VC"), None)
        coach = _nation_coach(n.nom)
        rows.append(_team_row_html(
            i + 1, _nation_link_plain(n.nom, depth=0),
            {"nom": n.nom, "valeur": v, "niveau": n.nv, "trophees": t},
            # v12.4.1 : valeur totale affichée à 0.00
            [("Valeur totale", f"{v:.2f}&nbsp;M€"), ("Niveau FIFA", n.nv), ("Trophées", t),
             ("Sélectionneur", _coach_link_plain(coach.name, depth=0) if coach else "—"),
             ("Capitaine", _pl(cap)), ("Vice-capitaine", _pl(vice))],
        ))
    sort_box = _sortable_cards_html("nations-cards", "".join(rows), [
        ("niveau", "Niveau FIFA", "number", True),
        ("valeur", "Valeur totale", "number", False),
        ("trophees", "Trophées gagnés", "number", False),
        ("nom", "Nom de la nation", "string", False),
    ])
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Toutes les nations — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>Toutes les nations</h1>
  <div class="subtitle">{len(nations)} nations — Saison {season_label}</div>
  {header_html}
  {sort_box}
  <footer>ProFootball2026 — classement des nations</footer>
</div>
{_CARD_SORT_JS}
</body>
</html>
"""


def _coaches_index_html(coach_list, season_label, back_href, header_html="",
                        club_list=None, nation_list=None):
    """Page « Coachs » (11.1.15) : une carte pleine largeur par entraîneur ou
    sélectionneur — nom, nationalité, club / sélection dirigé(e), niveau de
    cette équipe (niveau UEFA du club, ou niveau FIFA si c'est une sélection),
    nombre de trophées gagnés (carrière, en poste : club + sélection, même
    total que la fiche coach) et nombre de distinctions reçues (Coach of the
    Year + Coach de la saison d'un championnat). Triée par niveau UEFA / FIFA
    de l'équipe par défaut (11.1.15 : plus de tri sur la note du coach) ;
    bouton « Trier par » à liste déroulante (cf. _sortable_cards_html)."""
    # 11.1.15 : niveau de l'équipe dirigée (UEFA pour un club, FIFA pour une sélection).
    club_nv = {c.nom: c.nv for c in (club_list or [])}
    nation_nv = {n.nom: n.nv for n in (nation_list or [])}

    def _team_level(c):
        """(niveau, libellé) de l'équipe du coach ; (0, 'Niveau') si sans équipe."""
        team = getattr(c, "club", None)
        # v12.6.1 : sélectionneur d'une sélection U21 (« France U21 ») : niveau de la nation
        if getattr(c, "team_type", "club") == "selection" and isinstance(team, str) and team.endswith(" U21") and team[:-4] in nation_nv:
            return nation_nv[team[:-4]], "FIFA U21"
        if getattr(c, "team_type", "club") == "selection":
            return nation_nv.get(team, 0), "FIFA"
        if team in club_nv:
            return club_nv[team], "UEFA"
        if team in nation_nv:   # sécurité : sélection non marquée team_type
            return nation_nv[team], "FIFA"
        return 0, None

    levels = {id(c): _team_level(c) for c in (coach_list or [])}
    coachs = sorted(coach_list or [], key=lambda c: (-levels[id(c)][0], c.name))
    rows = []
    for i, c in enumerate(coachs):
        # 11.1.15 : club OU sélection (un coach peut diriger l'un comme l'autre) ;
        # « Libre » / noms non-clubs restent affichés tels quels, sans lien.
        team = getattr(c, "club", None) or "Libre"
        team_cell = _team_link(team, depth=0, plain=True)
        lvl, kind = levels[id(c)]
        lvl_label = f"Niveau {kind}" if kind else "Niveau UEFA / FIFA"
        lvl_cell = lvl if kind else "—"
        # 11.1.15 : getattr(..., 0) pour les Coach rechargés d'un ancien checkpoint.
        trophies = c.get_trophies()
        distinctions = (getattr(c, "btrain", 0) or 0) + (getattr(c, "csors", 0) or 0)
        rows.append(_team_row_html(
            i + 1, _coach_link_plain(c.name, depth=0),
            {"nom": c.name, "nat": c.nat.gent, "club": team, "niveau": lvl,
             "trophees": trophies, "distinctions": distinctions},
            [("Nationalité", c.nat.gent), ("Club / Sélection", team_cell),
             (lvl_label, lvl_cell), ("Trophées", trophies), ("Distinctions", distinctions)],
            extra_class="coach-row",
        ))
    sort_box = _sortable_cards_html("coaches-cards", "".join(rows), [
        ("niveau", "Niveau UEFA / FIFA de l'équipe", "number", True),
        ("trophees", "Trophées gagnés", "number", False),
        ("distinctions", "Distinctions reçues", "number", False),
        ("nom", "Nom du coach", "string", False),
        ("nat", "Nationalité", "string", False),
        ("club", "Club / Sélection", "string", False),
    ])
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Tous les coachs — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>Tous les coachs</h1>
  <div class="subtitle">{len(coachs)} coachs — Saison {season_label}</div>
  {header_html}
  {sort_box}
  <footer>ProFootball2026 — classement des coachs</footer>
</div>
{_CARD_SORT_JS}
</body>
</html>
"""


def _groups_index_html(groups, season_label, back_href, header_html=""):
    """Page listant tous les groupes multi-clubs (cf. football_groups.py) :
    nom du groupe, flagship, satellites et réduction de transfert
    applicable entre membres, triée par nombre de clubs décroissant (même
    principe que les pages \"Tous les coachs\"/\"Tous les joueurs
    retraités\")."""
    rows = []
    for i, g in enumerate(groups or []):
        membres = g["members"]
        flagship_cell = _club_link_plain(membres[0], depth=0) if membres else "—"
        # 10.9.0 : les équipes B/C d'un membre font partie du groupe mais
        # ne sont ni flagship ni satellites : colonne à part.
        reserves = [m for m in membres[1:] if football_groups.reserve_parent_in_group(m)]
        satellites = [m for m in membres[1:] if m not in reserves]
        if satellites:
            satellites_cell = ", ".join(_club_link_plain(m, depth=0) for m in satellites)
        else:
            satellites_cell = "—"
        reserves_cell = ", ".join(_club_link_plain(m, depth=0) for m in reserves) if reserves else "—"
        rows.append(
            f"<tr><td data-value=\"{i + 1}\">{i + 1}</td><td>{g['name']}</td>"
            f"<td>{flagship_cell}</td><td>{satellites_cell}</td><td>{reserves_cell}</td>"
            f"<td data-value=\"{len(membres)}\">{len(membres)}</td>"
            f"<td data-value=\"{g['discount_pct']}\">{g['discount_pct']}&nbsp;%</td></tr>"
        )
    th = lambda label, kind: f'<th class="sortable" data-type="{kind}" onclick="sortTable(this)">{label}</th>'
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>Tous les groupes de football — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>Tous les groupes de football</h1>
  <div class="subtitle">Classement par nombre de clubs — Saison {season_label}</div>
  {header_html}
  <div class="card">
    <table class="table-compact">
      <thead>
        <tr>
          {th("#", "number")}{th("Groupe", "string")}{th("Flagship", "string")}
          {th("Satellites", "string")}{th("Équipes réserves", "string")}{th("Nb clubs", "number")}{th("Réduction transferts", "number")}
        </tr>
      </thead>
      <tbody>
      {"".join(rows)}
      </tbody>
    </table>
    <div class="award-meta">Cliquez sur un en-tête de colonne pour trier.</div>
  </div>
  <footer>ProFootball2026 — groupes de football</footer>
</div>
{_SORT_JS}
</body>
</html>
"""


def _player_top_scorer_badge_html(p, context):
    """7.2 "Captain Update", puis étendu aux passes décisives et aux matchs
    joués : si `p` figure actuellement dans un Top 5 all-time (buteurs,
    passeurs, ou joueurs les plus capés) de son club et/ou de sa nation (cf.
    match.py::TopButeurs/TopPasseurs/TopMatchs .rang()), affiche un encadré
    distinctif au-dessus de son historique des saisons. Les classements
    (club/sélection, buteur/passeur/matchs) sont tous indépendants et
    peuvent être affichés en même temps (ex : 3ème buteur au Real Madrid ET
    1er passeur en Équipe de France).

    FIX (demande utilisateur) : un joueur qui a quitté le club où il a
    inscrit ses buts (transfert, retraite, libre) reste crédité de ceux-ci
    dans le registre `club_top_scorers` (cf. match.py::TopButeurs, qui garde
    tout l'historique all-time et n'est jamais remis à zéro) — mais cette
    fonction ne regardait jusqu'ici QUE `p.club`, son club ACTUEL. Un ancien
    grand buteur d'un club qu'il a quitté ne voyait donc plus jamais son
    rang chez cet ancien club, alors même qu'il y figure toujours (le
    registre, lui, n'a rien perdu). On parcourt donc désormais TOUS les
    clubs par lesquels le joueur est réellement passé (p.pc, son historique
    de club), pas seulement le club actuel — un joueur peut ainsi afficher
    plusieurs badges "club" s'il fait partie du top 5 de plusieurs anciens
    clubs à la fois."""
    lignes = []

    # Tous les vrais clubs (jamais "Suspendu"/"Libre"/"Retraite"/...) par
    # lesquels le joueur est passé au cours de sa carrière, club actuel
    # inclus, dédupliqués en conservant l'ordre chronologique.
    clubs_vus = []
    for c in list(p.pc) + [p.club]:
        if c and c not in _NON_CLUB_NAMES and c != "Suspendu" and c not in clubs_vus:
            clubs_vus.append(c)

    # Les trois classements (buteur/passeur/matchs joués) suivent exactement
    # le même schéma : un registre club et un registre nation (cf. match.py
    # TopButeurs/TopPasseurs/TopMatchs), chacun consulté pour tous les clubs
    # traversés par le joueur PUIS pour sa nation. `libelle` est le texte
    # ("meilleur buteur" / "meilleur passeur" / "joueur le plus capé"),
    # `unite_sg`/`unite_pl` l'unité affichée après le total (mêmes formes
    # que _top_5_registre_html), `emoji` l'icône de tête de ligne (hors 🥇
    # réservé au rang 1, commun aux trois classements).
    _classements = (
        (get_top_buteurs, "club_top_scorers", "nation_top_scorers", "meilleur buteur", "but", "buts", "⚽"),
        (get_top_passeurs, "club_top_passers", "nation_top_passers", "meilleur passeur", "passe décisive", "passes décisives", "🎯"),
        (get_top_matchs, "club_top_matchs", "nation_top_matchs", "joueur le plus capé", "match", "matchs", "🎽"),
        (get_top_capitanat, "club_top_captains", "nation_top_captains", "joueur ayant le plus porté le brassard",
         "match en tant que capitaine", "matchs en tant que capitaine", "🧢"),
        (get_top_trophees, "club_top_trophies", "nation_top_trophies", "joueur le plus titré",
         "trophée", "trophées", "🏆"),
    )

    for getter, club_key, nation_key, libelle, unite_sg, unite_pl, emoji in _classements:
        for club_nom in clubs_vus:
            club_top = getter(context.get(club_key), club_nom)
            if club_top is not None:
                rang_club = club_top.rang(p.name)
                if rang_club is not None:
                    rang, total = rang_club
                    suffixe = "er" if rang == 1 else "ème"
                    unite = unite_sg if total <= 1 else unite_pl
                    lignes.append((rang, emoji, f"<b>{rang}{suffixe}</b> {libelle} de l'histoire de "
                                                 f"{_club_link(club_nom, depth=1)} — {total} {unite}"))

        nation_top = getter(context.get(nation_key), getattr(p.nat, "nom", None))
        if nation_top is not None:
            rang_nation = nation_top.rang(p.name)
            if rang_nation is not None:
                rang, total = rang_nation
                suffixe = "er" if rang == 1 else "ème"
                unite = unite_sg if total <= 1 else unite_pl
                lignes.append((rang, emoji, f"<b>{rang}{suffixe}</b> {libelle} de l'histoire de "
                                             f"{_nation_link(p.nat.nom, depth=1)} — {total} {unite}"))

    # Records d'âge (plus jeune / plus vieux joueur d'un club ou d'une nation) :
    # un record est détenu ou non (pas de rang), donc rang=0 — ce qui laisse
    # l'emoji propre au record au lieu du 🥇 réservé au rang 1 plus bas.
    # Même parcours que ci-dessus : tous les clubs traversés, puis la nation.
    _records_age = (
        ("plus_jeune", "👶", "Plus jeune joueur"),
        ("plus_vieux", "👴", "Plus vieux joueur"),
    )
    _entites_age = [
        (get_records_age(context.get("club_age_records"), club_nom), _club_link(club_nom, depth=1))
        for club_nom in clubs_vus
    ]
    if getattr(p.nat, "nom", None):
        _entites_age.append(
            (get_records_age(context.get("nation_age_records"), p.nat.nom), _nation_link(p.nat.nom, depth=1))
        )
    for _entry, _lien in _entites_age:
        if _entry is None:
            continue
        _detenus = dict(_entry.records_de(p.name))
        for cle, emoji_age, libelle_age in _records_age:
            if cle in _detenus:
                rec = _detenus[cle]
                lignes.append((0, emoji_age, f"<b>{libelle_age}</b> de l'histoire de {_lien} — "
                                              f"{rec['age']} ans (saison {rec['saison']})"))

    if not lignes:
        return ""

    items = "".join(
        f"<li>{'🥇' if rang == 1 else emoji} {texte}</li>" for rang, emoji, texte in lignes
    )
    return f"""
    <h2>Rangs et Records Historiques</h2>
    <div class="card" style="border-left: 4px solid #e8b94c;">
      <ul style="margin: 0; padding-left: 20px; line-height: 1.6;">
        {items}
      </ul>
    </div>
    """


def _retired_coach_of(p, coaches_by_name):
    """Coach issu de ce joueur retraité (même nom ET même nation), ou None."""
    if not getattr(p, "became_coach", False) or not coaches_by_name:
        return None
    c = coaches_by_name.get(p.name)
    if c is not None and getattr(getattr(c, "nat", None), "nom", None) == getattr(getattr(p, "nat", None), "nom", None):
        return c
    return None


# v11.4.0 : ---------------------------------------------------------------
# Fiche d'un joueur RETRAITÉ, refaite sur la base de la fiche joueur (onglets, cf. _RETIRED_PLAYER_TABS).
# Plus rien de la saison en cours : l'onglet « Aperçu » est remplacé par « Stats » (carrière complète),
# et tous les blocs viennent de l'historique du joueur (season_history, compteurs all-time, palmarès...).
# ---------------------------------------------------------------------------
def _retired_last_season(p):
    """v11.4.0 : dernière ligne de season_history d'un retraité (sa saison de retraite), ou None."""
    history = getattr(p, "season_history", None) or []
    return history[-1] if history else None


def _retired_peak_season(p):
    """v11.4.0 : ligne de season_history de la meilleure note de carrière (la plus récente en cas d'égalité)."""
    history = [h for h in (getattr(p, "season_history", None) or []) if h.get("note") is not None]
    if not history:
        return None
    return max(enumerate(history), key=lambda ih: (ih[1].get("note") or 0, ih[0]))[1]


def _retired_blocs_html(p):
    """v11.4.0 : ligne de 6 blocs d'identité d'un retraité, TOUS tirés de l'historique : Poste, Nationalité,
    Dernier club, Retraité à (âge + saison de retraite), Transfert record, Meilleure note de carrière."""
    nat_name = getattr(p.nat, "nom", None)
    nat_html = _nation_link(nat_name, depth=1) if nat_name else p.nat.gent
    last = getattr(p, "last_club", None) or None
    last_html = (_club_link(last, depth=1) if last not in _NON_CLUB_NAMES and last != "Suspendu" else last) if last else "—"
    end = _retired_last_season(p)
    end_sub = f"Dernière saison : {end.get('saison')}" if end and end.get("saison") else ""
    if p.pval:
        pclub = _club_link(p.pclub, depth=1) if p.pclub not in _NON_CLUB_NAMES else p.pclub
        record_html, record_sub = f"{p.pval}&nbsp;M€", f"à {p.page}&nbsp;ans ({pclub})"
    else:
        record_html, record_sub = '<span class="muted">—</span>', "Jamais transféré contre une indemnité"
    peak = _retired_peak_season(p)
    if peak:
        peak_html = f"{peak.get('note')}"
        peak_sub = f"/ 100 &middot; {peak.get('saison') or '?'}"
    else:
        peak_html, peak_sub = '<span class="muted">—</span>', "Aucune saison enregistrée"
    blocs = [
        _player_bloc_html("Poste", p.post.nom, getattr(p.post, "abrv", "")),
        _player_bloc_html("Nationalité", nat_html, p.nat.gent),
        _player_bloc_html("Dernier club", last_html),
        _player_bloc_html("Retraité à", f"{p.age}&nbsp;ans", end_sub),
        _player_bloc_html("Transfert record", record_html, record_sub),
        _player_bloc_html("Meilleure note", peak_html, peak_sub),
    ]
    return f'<div class="player-blocs">{"".join(blocs)}</div>'


def _retired_identity_html(p, season_label, coaches_by_name=None, legend_players=None):
    """v11.4.0 : carte sous les blocs : badges Légende, trophées au total et reconversion en entraîneur."""
    coach = _retired_coach_of(p, coaches_by_name)
    reconv = ""
    if coach is not None:
        where = (f" ({_team_link(coach.club, depth=1)})"
                 if coach.club and coach.club not in _NON_CLUB_NAMES else " (sans club)")
        reconv = f'<div class="award-meta">Reconverti entraîneur : {_coach_link(coach.name, depth=1)}{where}</div>'
    return f"""
    <div class="card">
      {_player_legend_badges_html(p, legend_players, season_label)}
      <div class="award-meta">🏆 {p.get_trophies()} trophée(s) au total</div>
      {reconv}
    </div>
    """


# v11.4.1 : équivalent historique de « Statistiques de la saison » de l'Aperçu : la DERNIÈRE saison jouée,
# relue dans season_history (jamais dans les compteurs de la saison en cours).
def _retired_last_season_html(p):
    """v11.4.1 : cartes de la dernière saison de carrière d'un retraité (club, note, matchs, buts, passes,
    clean sheets pour un gardien, cartons, sélection), "" s'il n'a aucune saison enregistrée."""
    h = _retired_last_season(p)
    if not h:
        return ""
    n = lambda k: h.get(k) or 0
    club = h.get("club")
    club_html = (_club_link(club, depth=1) if club and club not in _NON_CLUB_NAMES and club != "Suspendu"
                 else (club or "—"))
    cards = [
        _player_career_card_html("Club", club_html, f"à {h.get('age')}&nbsp;ans" if h.get("age") is not None else ""),
        _player_career_card_html("Note", h.get("note", "—"), "/ 100"),
        _player_career_card_html("Matchs joués", n("matchs_joues") + n("matchs_joues_selection"),
                                 f"Club {n('matchs_joues')} &middot; Sél. {n('matchs_joues_selection')}"),
        _player_career_card_html("Buts", n("buts") + n("buts_selection"),
                                 f"Club {n('buts')} &middot; Sél. {n('buts_selection')}"),
        _player_career_card_html("Passes décisives", n("passes_decisives") + n("passes_selection"),
                                 f"Club {n('passes_decisives')} &middot; Sél. {n('passes_selection')}"),
    ]
    if p.post.zn == "Gardien" and h.get("clean_sheets") is not None:
        cards.append(_player_career_card_html("Clean sheets", n("clean_sheets")))
    cards.append(_player_career_card_html("Cartons jaunes", n("cartons_jaunes")))
    cards.append(_player_career_card_html("Cartons rouges", n("cartons_rouges")))
    return f"""
  <h2>Dernière saison ({h.get('saison') or '?'})</h2>
  <div class="player-stats">{"".join(cards)}</div>
"""


def _retired_stats_page_html(p, season_label, context, back_href, coaches_by_name=None, legend_players=None):
    """v11.4.0 : onglet « Stats » d'un joueur retraité (players/<slug>.html), qui remplace l'Aperçu :
    blocs d'identité historiques, Carrière All-Time (clubs) + Nation All-Time, Face-à-face (carrière)
    et Courbes d'évolution. Aucune donnée de la saison en cours."""
    # v12.1.2 : les courbes d'évolution ne sont plus ici (elles sont dans l'onglet « Évolution »)
    body = (_retired_blocs_html(p)
            + _retired_identity_html(p, season_label, coaches_by_name, legend_players)
            + _retired_last_season_html(p)   # v11.4.1 : dernière saison de carrière (historique)
            + _player_club_career_html(p, retired=True)
            + _player_nation_career_html(p, retired=True) + _player_u21_career_html(p, retired=True)   # v12.6.6
            + _player_face_a_face_html(p, season_label, context, retired=True))
    return _player_shell_html(p, season_label, back_href, "players",
                              "Stats — Joueur retraité", body, f"{p.name} — Stats — Joueur retraité")


# v11.4.0 : l'ancienne fiche retraité (identité + « Carrière de joueur » en six zones) est remplacée par la fiche
# à onglets ci-dessus ; le nom et la signature sont conservés pour les appelants (_player_page_html).
def _retired_player_page_html(p, season_label, context, back_href, coaches_by_name=None, legend_players=None):  # 11.2.5 : + legend_players
    """Fiche d'un joueur retraité (v11.4.0 : onglet « Stats », cf. _retired_stats_page_html)."""
    return _retired_stats_page_html(p, season_label, context, back_href, coaches_by_name, legend_players)


def _player_contract_text(p):
    """10.9.0 : durée de contrat affichée sur la fiche joueur (cf. contracts.py).
    « Sans contrat » pour un joueur libre, « Contrat : n an(s) restant(s) » sinon,
    avec la mention « dernière année » quand il ne reste qu'une saison."""
    if getattr(p, "club", None) in _NON_CLUB_NAMES:
        return "Contrat : sans contrat"
    n = contracts.remaining(p)
    if n <= 0:
        return "Contrat : en cours de renouvellement"
    if n == 1:
        return "Contrat : 1&nbsp;an restant (dernière année)"
    return f"Contrat : {n}&nbsp;ans restants"


# v11.3.0 : ---------------------------------------------------------------
# Onglet 1 « Aperçu » de la fiche joueur
# ---------------------------------------------------------------------------
def _player_bloc_html(label, value_html, sub_html=""):
    """v11.3.0 : un bloc de la ligne d'identité (étiquette, valeur, sous-texte)."""
    sub = f'<div class="bloc-sub">{sub_html}</div>' if sub_html else ""
    return (f'<div class="player-bloc"><div class="bloc-label">{label}</div>'
            f'<div class="bloc-value">{value_html}</div>{sub}</div>')


# v11.3.1 : la ligne passe de 5 à 6 blocs (ajout du bloc Club à côté de Nationalité)
def _player_blocs_html(p):
    """v11.3.0 : ligne de blocs d'identité.
    v11.3.1 : 6 blocs -- Poste, Nationalité, Club, Âge, Valeur marchande,
    Note de la saison (dans cet ordre)."""
    nat_name = getattr(p.nat, "nom", None)
    nat_html = _nation_link(nat_name, depth=1) if nat_name else p.nat.gent
    # v11.3.1 : bloc Club (lien vers la fiche club ; texte brut pour Libre / Suspendu)
    club_html = (_club_link(p.club, depth=1)
                 if p.club not in _NON_CLUB_NAMES and p.club != "Suspendu" else p.club)
    blocs = [
        _player_bloc_html("Poste", p.post.nom, getattr(p.post, "abrv", "")),
        _player_bloc_html("Nationalité", nat_html, p.nat.gent),
        # v11.3.1 : nouveau bloc Club ; la durée de contrat (retirée du sous-titre) passe en sous-texte
        _player_bloc_html("Club", club_html, _player_contract_text(p)),
        _player_bloc_html("Âge", f"{p.age}&nbsp;ans"),
        _player_bloc_html("Valeur marchande", f"{p.valeur}&nbsp;M€"),
        _player_bloc_html("Note de la saison", f"{p.note}", "/ 100"),
    ]
    return f'<div class="player-blocs">{"".join(blocs)}</div>'


def _player_season_total(p, club_attr, nat_attr):
    """v11.3.0 : (total, part club, part sélection) d'un compteur de la SAISON.
    Les compteurs non préfixés sont ceux de la saison en cours (cf.
    _player_season_stats_html) ; `nat_attr` est le compteur équivalent en
    sélection, lu avec un défaut à 0 s'il n'existe pas sur l'objet."""
    club = getattr(p, club_attr, 0) or 0
    nat = (getattr(p, nat_attr, 0) or 0) if nat_attr else 0
    return club + nat, club, nat


def _player_stat_card_html(label, total, club, nat, always_split=False, u21=0):   # v12.6.5 : + u21
    """v11.3.0 : carte d'une statistique ; détail « Club x · Sél. y » affiché
    pour les stats cumulant club + sélection (ou dès que la part sélection > 0)."""
    sub = f"Club {club} &middot; Sél. {nat}" if (always_split or nat or u21) else ""
    if u21:   # v12.6.5 : part en sélection U21
        sub += f" &middot; U21 {u21}"
    sub_html = f'<div class="stat-sub">{sub}</div>' if sub else ""
    return (f'<div class="player-stat"><div class="stat-label">{label}</div>'
            f'<div class="stat-value">{total}</div>{sub_html}</div>')


def _player_apercu_stats_html(p, season_label):
    """v11.3.0 : statistiques de la saison -- Matchs joués, Buts, Passes
    décisives, Clean sheets (gardien uniquement), Cartons jaunes, Cartons
    rouges. Chaque stat cumule Club + Sélection."""
    cards = []
    for label, club_attr, nat_attr, split in (
        ("Matchs joués", "matchs", "matchs_nat", True),
        ("Buts", "but", "but_nat", True),
        ("Passes décisives", "dpas", "dpas_nat", True),
        ("Clean sheets", "cleans", "cleans_nat", False),
        ("Cartons jaunes", "yelcard", "yelcard_nat", False),
        ("Cartons rouges", "redcard", "redcard_nat", False),
    ):
        if club_attr == "cleans" and p.post.zn != "Gardien":
            continue   # Clean sheets : réservé aux gardiens
        total, club, nat = _player_season_total(p, club_attr, nat_attr)
        # v12.6.6 : matchs / buts / passes SÉNIORS : on retranche la part jouée en club U21 (affichée dans le bloc U21 ci-dessous)
        if club_attr in ("matchs", "but", "dpas"):
            club = _senior_season_counts(p, season_label)[{"matchs": 0, "but": 1, "dpas": 2}[club_attr]]
            total = club + nat
        cards.append(_player_stat_card_html(label, total, club, nat, always_split=split))
    return f"""
  <h2>Statistiques de la saison ({season_label})</h2>
  <div class="player-stats">{"".join(cards)}</div>
  {_player_u21_season_html(p, season_label)}
"""


def _player_selection_results_html(p, context):
    """v11.3.0 : résultats de la SÉLECTION du joueur dans les compétitions
    internationales disputées cette saison (même source que la fiche nation)."""
    nat_name = getattr(p.nat, "nom", None)
    if not nat_name:
        return '<div class="card">Nationalité inconnue : pas de sélection.</div>'
    if not (getattr(p, "matchs_nat", 0) or getattr(p, "nat_status", None)):
        return (f'<div class="card">{p.name} n\'a pas été retenu avec '
                f'{_nation_link(nat_name, depth=1)} cette saison.</div>')
    intl = _nation_intl_results(nat_name, context)
    if not intl:
        return (f'<div class="card">{_nation_link(nat_name, depth=1)} n\'a pas disputé de '
                f'compétition internationale suivie cette saison.</div>')
    rows = "".join(f"<tr><td>{r['competition']}</td><td>{r['summary']}</td></tr>" for r in intl)
    return f'<div class="card"><table><tr><th>Compétition</th><th>Résultat</th></tr>{rows}</table></div>'


def _player_apercu_results_html(p, season_label, context):
    """v11.3.0 : « Résultats en Clubs / Sélection » -- club (réutilise
    _player_season_results_html) puis sélection."""
    club_label = (_club_link(p.club, depth=1)
                  if p.club not in _NON_CLUB_NAMES and p.club != "Suspendu" else p.club)
    nat_label = _nation_link(p.nat.nom, depth=1) if getattr(p.nat, "nom", None) else p.nat.gent
    return f"""
  <h2>Résultats en Clubs / Sélection ({season_label})</h2>
  <h3>Club — {club_label}</h3>
  {_player_season_results_html(p, season_label, context)}
  <h3>Sélection — {nat_label}</h3>
  {_player_selection_results_html(p, context)}
"""


def _player_apercu_awards_html(p, season_label):
    """v11.3.0 : distinctions individuelles obtenues CETTE saison uniquement
    (filtre sur award_history_of(p)[i]["saison"]) ; l'historique complet reste
    celui de _player_awards_html (futur onglet)."""
    badges = {**_AWARD_BADGES, **_SCORER_AWARD_BADGES, **_MVP_TOTC_BADGES}
    entries = [a for a in award_history_of(p) if a.get("saison") == season_label]
    if not entries:
        return f"""
  <h2>Distinctions de la saison ({season_label})</h2>
  <div class="card">Aucune distinction individuelle cette saison.</div>
"""
    rows = ""
    for a in entries:
        emoji, css = badges.get(a.get("kind"), ("⭐", "badge-finalist"))
        team = _team_link(a["equipe"], depth=1) if a.get("equipe") else "—"
        rows += (f'<tr><td><span class="badge {css}">{emoji} {a.get("label", "")}</span></td>'
                 f"<td>{team}</td></tr>")
    return f"""
  <h2>Distinctions de la saison ({season_label})</h2>
  <div class="card">
    <table><tr><th>Distinction</th><th>Équipe</th></tr>{rows}</table>
  </div>
"""


# v11.3.9 : ---------------------------------------------------------------
# Onglet Aperçu : Duo / Partenaire et Rivalité (saison en cours uniquement)
# ---------------------------------------------------------------------------
# v11.3.9 : tout est relu dans les compositions match par match (clé "lineup" de
# club_match_events / nation_match_events), via _player_match_index -- donc les
# mêmes données que l'onglet Matchs, sans nouveau compteur à stocker.
def _lineup_span(entry):
    """v11.3.9 : (minute d'entrée, minute de sortie) d'une entrée de composition."""
    if entry.get("titulaire"):
        return 0, (entry.get("sortie") or 90)
    return (entry.get("entree") or 90), 90


def _player_duo_partner(p, context):
    """v11.3.9 : coéquipier avec lequel `p` a partagé le plus de minutes sur le
    terrain cette saison (club + sélection cumulés ; chevauchement exact des
    minutes de présence dans chaque match). Renvoie None si aucun, sinon
    {"name", "minutes", "matchs", "scope"} ; `scope` = « club » / « nation » (où
    l'essentiel du temps a été partagé). Égalité : plus de matchs, puis ordre alphabétique."""
    entries = _player_match_index(context).get(p.name) or {"club": [], "nation": []}
    shared = {}   # nom -> {"minutes", "matchs", "club", "nation"}
    for scope in ("club", "nation"):
        for _team, m in entries[scope]:
            lineup = m.get("lineup") or {}
            mine = lineup.get(p.name)
            if not mine:
                continue
            a0, a1 = _lineup_span(mine)
            for name, e in lineup.items():
                if name == p.name:
                    continue
                b0, b1 = _lineup_span(e)
                overlap = min(a1, b1) - max(a0, b0)
                if overlap <= 0:
                    continue
                d = shared.setdefault(name, {"minutes": 0, "matchs": 0, "club": 0, "nation": 0})
                d["minutes"] += overlap
                d["matchs"] += 1
                d[scope] += overlap
    if not shared:
        return None
    name = min(shared, key=lambda n: (-shared[n]["minutes"], -shared[n]["matchs"], n))
    d = shared[name]
    return {"name": name, "minutes": d["minutes"], "matchs": d["matchs"],
            "scope": "club" if d["club"] >= d["nation"] else "nation"}


def _player_rivalry(p, context):
    """v11.3.9 : adversaire le plus rencontré par `p` cette saison (matchs où il
    a joué, club + sélection). Renvoie None si aucun, sinon {"team", "matchs",
    "v", "n", "d", "scope"}. Égalité : plus de victoires, puis ordre alphabétique."""
    entries = _player_match_index(context).get(p.name) or {"club": [], "nation": []}
    seen = {}   # (scope, adversaire) -> {"matchs", "v", "n", "d"}
    for scope in ("club", "nation"):
        for _team, m in entries[scope]:
            opp = m.get("adversaire")
            if not opp:
                continue
            d = seen.setdefault((scope, opp), {"matchs": 0, "v": 0, "n": 0, "d": 0})
            d["matchs"] += 1
            res = m.get("resultat")
            if res == "victoire":
                d["v"] += 1
            elif res == "nul":
                d["n"] += 1
            elif res == "defaite":
                d["d"] += 1
    if not seen:
        return None
    key = min(seen, key=lambda k: (-seen[k]["matchs"], -seen[k]["v"], k[1]))
    return {"team": key[1], "scope": key[0], **seen[key]}


def _player_apercu_duo_rivalry_html(p, season_label, context):
    """v11.3.9 : 2 blocs synthétiques -- Duo / Partenaire et Rivalité."""
    duo = _player_duo_partner(p, context)
    if duo:
        duo_val = _player_link(duo["name"], depth=1)
        duo_sub = (f'{duo["minutes"]}\' partagées &middot; {duo["matchs"]} match'
                   f'{"s" if duo["matchs"] > 1 else ""} ensemble'
                   f' ({"club" if duo["scope"] == "club" else "sélection"})')
    else:
        duo_val, duo_sub = '<span class="muted">—</span>', "Aucun match partagé cette saison"
    riv = _player_rivalry(p, context)
    if riv:
        riv_val = _team_link(riv["team"], depth=1)
        riv_sub = (f'{riv["matchs"]} rencontre{"s" if riv["matchs"] > 1 else ""} &middot; '
                   f'{riv["v"]}V {riv["n"]}N {riv["d"]}D'
                   f' ({"club" if riv["scope"] == "club" else "sélection"})')
    else:
        riv_val, riv_sub = '<span class="muted">—</span>', "Aucun adversaire rencontré cette saison"
    blocs = (_player_bloc_html("Duo / Partenaire", duo_val, duo_sub)
             + _player_bloc_html("Rivalité", riv_val, riv_sub))
    return f"""
  <h2>Duo &amp; Rivalité ({season_label})</h2>
  <div class="player-blocs duo-rivalry">{blocs}</div>
"""


def _player_apercu_page_html(p, season_label, context, back_href, legend_players=None):
    """v11.3.0 : page « Aperçu » (players/<slug>.html) : 5 blocs, stats de la
    saison, résultats club / sélection, distinctions de la saison."""
    # v11.3.1 : « Club actuel » et « Contrat » retirés du sous-titre (le club est désormais un bloc)
    subtitle = f"Fiche joueur — Saison {season_label}"
    body = (_player_blocs_html(p)
            + _player_apercu_stats_html(p, season_label)
            + _player_apercu_results_html(p, season_label, context)
            + _player_apercu_awards_html(p, season_label)
            # v11.3.10 : Hat-tricks / Doublés / Meilleur match de la saison, au-dessus de Duo & Rivalité
            + _player_apercu_season_highlights_html(p, season_label, context)
            # v11.3.9 : Duo / Partenaire + Rivalité placés après les distinctions de la saison
            + _player_apercu_duo_rivalry_html(p, season_label, context))
    # v11.3.6 : badge Légende retiré du haut de page (désormais dans l'onglet Palmarès, « Rangs et Records Historiques »)
    return _player_shell_html(p, season_label, back_href, "players", subtitle, body,
                              f"{p.name} — Saison {season_label}")


# v11.3.4 : ---------------------------------------------------------------
# Onglet 2 « Matchs » de la fiche joueur
# ---------------------------------------------------------------------------
# v11.3.4 : la liste vient des compositions match par match posées par
# players.py::_distribute_matches (clé "lineup" de chaque match de
# club_match_events / nation_match_events, cf. playing_time.build_match_lineups).
# Ce sont les MÊMES compositions pour tous les coéquipiers : titulaires, rentrées
# et minutes de cet onglet sont donc cohérents avec ceux de l'effectif, et avec
# le compteur « Matchs joués » de l'onglet Aperçu (apply_lineups).
_PLAYER_MATCH_INDEX = {"ctx": None, "index": {}, "squads": {}}


def _player_match_index(context):
    """v11.3.4 : {nom: {"club": [(équipe, match)], "nation": [(équipe, match)]}} --
    tous les matchs où le joueur figure dans la composition. Construit une seule
    fois par contexte de saison (réutilisé pour toutes les fiches)."""
    cache = _PLAYER_MATCH_INDEX
    if cache["ctx"] is context:
        return cache["index"]
    index = {}
    # v12.6.5 : + « u21 » (sélections U21 : u21_nation_history[saison]["competitions"][*]["match_events"])
    for scope in ("club", "nation", "u21"):
        for team, matches in _scope_match_events(context, scope).items():
            for m in matches or []:
                for name in (m.get("lineup") or {}):
                    index.setdefault(name, {"club": [], "nation": [], "u21": []})[scope].append((team, m))
    cache["ctx"], cache["index"], cache["squads"] = context, index, {}
    return index


def _team_squad_usage(context, scope, team):
    """v11.3.4 : {nom: {"apps", "starts", "minutes"}} de tout l'effectif d'une équipe
    sur la saison, relu dans ses compositions (sert au rang de temps de jeu)."""
    _player_match_index(context)
    squads = _PLAYER_MATCH_INDEX["squads"]
    key = (scope, team)
    if key in squads:
        return squads[key]
    usage = {}
    events = _scope_match_events(context, scope).get(team) or []   # v12.6.5 : + scope « u21 »
    for m in events:
        for name, e in (m.get("lineup") or {}).items():
            u = usage.setdefault(name, {"apps": 0, "starts": 0, "minutes": 0})
            u["apps"] += 1
            u["starts"] += 1 if e.get("titulaire") else 0
            u["minutes"] += playing_time.lineup_minutes(e)
    squads[key] = usage
    return usage


def _player_domestic_labels(club, context):
    """v11.3.4 : (nom du championnat, nom de la coupe nationale) du club, pour
    remplacer les étiquettes génériques « Championnat » / « Coupe » des matchs."""
    league_label, cup_label = None, None
    results, _ = _club_domestic_results(club, (context or {}).get("domestic_leagues"))
    if results:
        league_label = results[0]["competition"]
    for detail_d1 in ((context or {}).get("domestic_leagues") or {}).values():
        level = detail_d1
        while level:
            if any(row["name"] == club for row in (level.get("table") or [])):
                cup = detail_d1.get("national_cup")
                if cup and cup.get("label"):
                    cup_label = cup["label"]
                break
            level = level.get("lower_division")
        if cup_label:
            break
    return league_label, cup_label


# v12.7.0 : suffixes d'étape des compétitions U21 (cf. u21_competitions._knockout / _round_robin) -> libellé de « Tour » (singulier)
_U21_STAGE_SUFFIXES = ((" - Poule", "Phase de groupes"), (" - Huitièmes de finale", "Huitième de finale"),
                       (" - Quarts de finale", "Quart de finale"), (" - Demi-finales", "Demi-finale"),
                       (" - Tour préliminaire", "Tour préliminaire"))


def _match_competition_key(comp):
    """v11.3.4 : (groupe, étape) d'une étiquette de compétition. Les finales et
    barrages sont rattachés à leur compétition (« X - Finale », « Barrage - X »)."""
    comp = (comp or "").strip() or "Autre"
    # v12.6.6 : Youth League : un SEUL tableau pour toutes les phases (poules, tours à élimination, finale) ; la phase va
    # dans la colonne « Tour » (étape renvoyée ici)
    if comp.startswith("Youth League - "):
        # v12.7.0 : libellés de tour homogènes avec les autres compétitions (« Phase de groupes », « Demi-finale »...)
        _yl = comp[len("Youth League - "):]
        _yl = {"Poule": "Phase de groupes", "Huitièmes de finale": "Huitième de finale", "Quarts de finale": "Quart de finale",
               "Demi-finales": "Demi-finale"}.get(_yl, _yl)
        return "Youth League", _yl
    if comp.endswith(" - Finale"):
        return comp[:-len(" - Finale")], "Finale"
    # v12.7.0 : compétitions U21 (Euro U21, Championnat U21 (pays)...) : un SEUL tableau par compétition, la phase (poule, huitièmes,
    # quarts, demi-finales...) va dans la colonne « Tour » (comme la Youth League depuis la 12.6.6)
    for _suffix, _label in _U21_STAGE_SUFFIXES:
        if comp.endswith(_suffix):
            return comp[:-len(_suffix)], _label
    if comp.startswith("Barrage - "):
        return comp[len("Barrage - "):], "Barrage"
    return comp, None


# v12.7.0 : colonne « Tour » des tableaux de matchs. Un match de barrage européen (« Barrage - <compétition> ») ne porte jamais
# un nom de tableau final (« Demi-finale », « Quart de finale »...) : on garde « Tour de barrage N » et, pour les sauvegardes
# créées avant la 12.7.0 (où le barrage était étiqueté « Demi-finale »...), on retombe sur « Barrage ».
def _match_round_label(m, stage, scope=None):
    comp = m.get("competition") or ""
    tour = m.get("tour")
    if comp.startswith("Barrage - "):
        return tour if (tour and str(tour).startswith("Tour de barrage")) else "Barrage"
    if tour or stage:
        return tour or stage
    # v12.7.0 : sélections U21 (aucun tour enregistré à la source) : un match sans étape dans son libellé est un match de poule
    # (le championnat à poule unique ou les poules de qualification) -> « Phase de groupes » / « Qualifications »
    if scope == "u21":
        # v12.10.1 : sauvegardes d'avant la 12.10.1 -- le libellé générique de la compétition n'a plus l'étape, mais `phase` (libellé
        # d'origine, posé par u21_nations) la porte encore : on en tire le tour au lieu de tout classer en « Phase de groupes »
        _phase = m.get("phase") or ""
        for _suffix, _label in _U21_STAGE_SUFFIXES + ((" - Finale", "Finale"),):   # v12.10.1
            if _phase.endswith(_suffix):
                return _label
        return "Qualifications" if (comp.endswith(" - Qualifications") or _phase.endswith(" - Qualifications")) else "Phase de groupes"
    # v12.7.0 : sélections seniors (anciennes sauvegardes sans tour) : les matchs d'une phase de qualification portent le nom du tour
    if scope == "nation" and comp.endswith(" - Qualifications"):
        return "Qualifications"
    return None


def _player_match_rows(p, context):
    """v11.3.4 : lignes de l'onglet Matchs, pour club puis sélection, dans l'ordre
    chronologique de la saison (un dict par match où le joueur a pris part)."""
    entries = _player_match_index(context).get(p.name) or {"club": [], "nation": [], "u21": []}
    league_label, cup_label = None, None
    if entries["club"]:
        league_label, cup_label = _player_domestic_labels(entries["club"][0][0], context)
    rows = {"club": [], "nation": [], "u21": []}   # v12.6.5 : + sélection U21
    for scope in ("club", "nation", "u21"):
        for team, m in entries.get(scope, []):
            e = m["lineup"][p.name]
            group, stage = _match_competition_key(m.get("competition"))
            # v11.3.4 : priorité d'affichage (0 championnat / sélection, 1 coupe nationale, 2 Europe, 3 reste)
            if scope in ("nation", "u21") or group == "Championnat":
                prio = 0
            elif group in ("Coupe", "Coupe nationale"):
                prio = 1
            elif group in ("Ligue des Champions", "Ligue Europa", "Ligue Europa Conférence") or "UEFA" in group:
                prio = 2
            else:
                prio = 3
            if scope == "club" and group == "Championnat" and league_label:
                group = league_label
            elif scope == "club" and group in ("Coupe", "Coupe nationale") and cup_label:
                group = cup_label
            buts = sum(s["buts"] for s in (m.get("scorers") or []) if s["name"] == p.name)
            passes = sum(s["passes"] for s in (m.get("passers") or []) if s["name"] == p.name)
            rows[scope].append({
                "team": team, "m": m, "entry": e, "group": group, "prio": prio,
                # v12.7.0 : libellé de tour corrigé pour les barrages européens (cf. _match_round_label)
                "round": _match_round_label(m, stage, scope),   # v12.7.0 : + scope (U21 / sélections)
                "minutes": playing_time.lineup_minutes(e), "buts": buts, "passes": passes,
            })
    return rows


_RESULT_BADGES = {"victoire": ("V", "badge-champion"), "nul": ("N", "badge-finalist"),
                  "defaite": ("D", "badge-relegated")}
_TERRAIN_LABELS = {"domicile": "Domicile", "exterieur": "Extérieur", "neutre": "Neutre"}


def _player_match_row_html(i, r, cal=None):
    """v11.3.4 : une ligne de tableau (un match). v13.4.0 : + colonnes Date et Compétition (tableau chronologique)."""
    m, e = r["m"], r["entry"]
    letter, css = _RESULT_BADGES.get(m.get("resultat"), ("—", "badge-semi"))
    if e["titulaire"]:
        statut = "Titulaire" + (f' <span class="muted">&darr; {e["sortie"]}\'</span>' if e.get("sortie") else "")
    else:
        statut = f'Remplaçant <span class="muted">&uarr; {e["entree"]}\'</span>'
    buts = r["buts"] or '<span class="muted">0</span>'
    passes = r["passes"] or '<span class="muted">0</span>'
    # v13.4.0 : date du match dans le calendrier de la saison + compétition (avec le tour)
    date_txt = calendar_season.fmt_date(calendar_season.date_of(cal, m.get("match_id")))
    comp = r["group"] + (f' — {r["round"]}' if r.get("round") else "")
    return (f'<tr><td class="num">{i}</td><td>{date_txt}</td><td>{_esc(comp)}</td>'
            f'<td>{_team_link(m["adversaire"], depth=1)}</td>'
            f'<td>{_TERRAIN_LABELS.get(m.get("terrain"), "—")}</td>'
            f'<td class="num"><span class="badge {css}">{letter}</span> {_match_link(m.get("match_id"), str(m["score_pour"]) + "&ndash;" + str(m["score_contre"]))}</td>'   # v13.5.0 : score cliquable
            f'<td>{statut}</td><td class="num">{r["minutes"]}\'</td>'
            f'<td class="num">{buts}</td><td class="num">{passes}</td></tr>')


# v13.4.0 : tableau UNIQUE classé par date du calendrier (remplace un tableau par compétition) + totaux par compétition
def _player_match_table_html(rows, cal=None):
    """v13.4.0 : tous les matchs d'une portée, dans l'ordre du calendrier, puis un récapitulatif par compétition."""
    rows = sorted(rows, key=lambda r: calendar_season.sort_key(cal, r["m"].get("match_id")))
    body = "".join(_player_match_row_html(i, r, cal) for i, r in enumerate(rows, 1))
    starts = sum(1 for r in rows if r["entry"]["titulaire"])
    total = (f'<tr class="match-total"><td></td><td colspan="5">Total</td>'
             f'<td>{starts} titu. &middot; {len(rows) - starts} remp.</td>'
             f'<td class="num">{sum(r["minutes"] for r in rows)}\'</td>'
             f'<td class="num">{sum(r["buts"] for r in rows)}</td>'
             f'<td class="num">{sum(r["passes"] for r in rows)}</td></tr>')
    groups, first_idx = {}, {}
    for idx, r in enumerate(rows):
        first_idx.setdefault(r["group"], idx)
        groups.setdefault(r["group"], []).append(r)
    order = sorted(groups, key=lambda g: (groups[g][0]["prio"], first_idx[g]))
    recap = "".join(
        f'<tr><td>{_esc(g)}</td><td class="num">{len(groups[g])}</td>'
        f'<td class="num">{sum(1 for r in groups[g] if r["entry"]["titulaire"])}</td>'
        f'<td class="num">{sum(r["minutes"] for r in groups[g])}\'</td>'
        f'<td class="num">{sum(r["buts"] for r in groups[g])}</td><td class="num">{sum(r["passes"] for r in groups[g])}</td></tr>'
        for g in order)
    return (f'<div class="card"><table class="match-table"><tr><th class="num">#</th><th>Date</th><th>Compétition</th>'
            f'<th>Adversaire</th><th>Lieu</th><th class="num">Score</th><th>Statut</th><th class="num">Min.</th>'
            f'<th class="num">Buts</th><th class="num">Passes D.</th></tr>{body}{total}</table></div>'
            f'<h3>Par compétition</h3><div class="card"><table class="match-table"><tr><th>Compétition</th>'
            f'<th class="num">Matchs</th><th class="num">Titu.</th><th class="num">Min.</th><th class="num">Buts</th>'
            f'<th class="num">Passes D.</th></tr>{recap}</table></div>')


def _player_match_scope_html(p, context, scope, rows):
    """v11.3.4 : bloc complet club ou sélection : résumé de participation
    (rapporté aux matchs de l'équipe et à l'effectif). v13.4.0 : puis UN tableau classé par date du calendrier."""
    if not rows:
        return ""
    team = rows[0]["team"]
    n_team = len(_scope_match_events(context, scope).get(team) or [])   # v12.6.5 : + scope « u21"
    usage = _team_squad_usage(context, scope, team)
    mine = usage.get(p.name, {"apps": len(rows), "starts": 0, "minutes": 0})
    rank = 1 + sum(1 for n, u in usage.items() if u["minutes"] > mine["minutes"])
    share = round(100 * mine["minutes"] / (n_team * 90)) if n_team else 0
    summary = (f'<div class="comp-summary">{mine["apps"]} match{"s" if mine["apps"] > 1 else ""} sur {n_team} '
               f'de l\'équipe &middot; {mine["starts"]} titularisation{"s" if mine["starts"] > 1 else ""} '
               f'&middot; {mine["minutes"]}\' jouées ({share}&nbsp;% du temps de jeu possible) '
               f'&middot; {rank}<sup>{"er" if rank == 1 else "e"}</sup> temps de jeu de l\'effectif suivi '
               f'({len(usage)} joueur{"s" if len(usage) > 1 else ""})</div>')
    return summary + _player_match_table_html(rows, _calendar_of(context))


def _player_matchs_page_html(p, season_label, context, back_href, legend_players=None):  # v11.3.6 : + legend_players (inutilisé ici)
    """v11.3.4 : page « Matchs » (player_matchs/<slug>.html) : tous les matchs auxquels
    le joueur a pris part cette saison -- décisif ou non --, v13.4.0 : classés par date du calendrier,
    d'abord en club puis en sélection."""
    subtitle = f"Matchs — Saison {season_label}"
    rows = _player_match_rows(p, context)
    club_name = rows["club"][0]["team"] if rows["club"] else None
    nat_name = rows["nation"][0]["team"] if rows["nation"] else None
    parts = []
    if rows["club"]:
        parts.append(f'<h2>Club — {_team_link(club_name, depth=1)}</h2>'
                     + _player_match_scope_html(p, context, "club", rows["club"]))
    if rows["nation"]:
        parts.append(f'<h2>Sélection — {_team_link(nat_name, depth=1)}</h2>'
                     + _player_match_scope_html(p, context, "nation", rows["nation"]))
    if rows.get("u21"):   # v12.6.5 : matchs en sélection U21 (qualifications et phase finale)
        parts.append(f'<h2>Sélection U21 — {_team_link(rows["u21"][0]["team"], depth=1)}</h2>'
                     + _player_match_scope_html(p, context, "u21", rows["u21"]))
    if not parts:
        parts.append('<div class="card">Aucun match joué cette saison (aucune apparition enregistrée '
                     'en club ni en sélection).</div>')
    else:
        parts.append('<div class="match-note">Les matchs où le joueur est resté sur le banc sans entrer en jeu '
                     'ne sont pas comptés. Les compositions sont communes à tous les joueurs de l\'équipe : '
                     'chaque match aligne jusqu\'à 11 titulaires et au plus 5 remplaçants.</div>')
    body = f'<h2>Matchs de la saison ({season_label})</h2>' + "".join(parts)
    return _player_shell_html(p, season_label, back_href, "player_matchs", subtitle, body,
                              f"{p.name} — Matchs — Saison {season_label}")


# v11.3.4 : enregistrement de l'onglet (routage LazySite + écriture statique : cf. _PLAYER_EXTRA_PAGES)
_PLAYER_EXTRA_PAGES["player_matchs"] = _player_matchs_page_html


# v11.3.5 : ---------------------------------------------------------------
# Onglet 3 « Statistiques » de la fiche joueur
# ---------------------------------------------------------------------------
# v11.3.5 : deux sections --
#   - « Carrière All-Time » : cumul global des stats EN CLUB (compteurs préfixés
#     « s » de match.Player : smatchs, sbut, sdpas, scleans, stacler, spassc,
#     syelcard, sredcard, smatchs_capitanat), jamais réinitialisés ;
#   - « Nation All-Time » : cumul global des stats EN SÉLECTION (suffixe « _nat » :
#     smatchs_nat, sbut_nat, sdpas_nat, smatchs_capitanat_nat).
# Contrairement à _player_career_stats_html (v < 11.3), le club et la sélection
# ne sont PAS fusionnés ici : chaque section ne lit que ses propres compteurs.
# v11.3.5 : ratio arrondi à 2 décimales (affiche « — » si le dénominateur est nul)
def _career_ratio(num, den):
    """v11.3.5 : num / den arrondi à 2 décimales, « — » si den == 0."""
    return f"{num / den:.2f}" if den else "—"


# v11.3.5 : une valeur de compteur lue sans risque (None / attribut absent -> 0)
def _career_val(p, attr):
    """v11.3.5 : valeur numérique d'un compteur de carrière (0 si absent ou None)."""
    return getattr(p, attr, 0) or 0


def _player_career_seasons(p, scope):
    """v11.3.5 : lignes de season_history où le joueur a réellement joué
    (matchs_joues > 0 en club, matchs_joues_selection > 0 en sélection)."""
    key = "matchs_joues" if scope == "club" else "matchs_joues_selection"
    return [h for h in (getattr(p, "season_history", None) or []) if (h.get(key) or 0) > 0]


def _player_career_card_html(label, value, sub=""):
    """v11.3.5 : carte d'une statistique de carrière (réutilise .player-stat)."""
    sub_html = f'<div class="stat-sub">{sub}</div>' if sub else ""
    return (f'<div class="player-stat"><div class="stat-label">{label}</div>'
            f'<div class="stat-value">{value}</div>{sub_html}</div>')


def _player_club_career_html(p, retired=False):  # v11.4.0 : + retired (textes de carrière terminée)
    """v11.3.5 : section « Carrière All-Time » -- cumul global des statistiques
    EN CLUB (hors sélection), toutes saisons et tous clubs confondus."""
    # v12.6.6 : carrière en club SENIOR : la part jouée en club U21 est retranchée (bloc « Statistiques U21 All-Time »)
    matchs = _senior_career_counts(p)[0]
    seasons = [h for h in _player_career_seasons(p, "club") if not _is_u21_club(h.get("club"))]
    clubs = []
    for h in seasons:
        c = h.get("club")
        if c and c not in _NON_CLUB_NAMES and c != "Suspendu" and c not in clubs:
            clubs.append(c)
    if not matchs and not seasons:
        # v11.4.0 : f-string + texte adapté à une carrière terminée
        return f"""
  <h2>Carrière All-Time (clubs)</h2>
  <div class="card career-empty">Aucun match disputé en club {"durant sa carrière" if retired else "à ce jour"}.</div>
"""
    buts, passes = _senior_career_counts(p)[1:]   # v12.6.6 : senior seulement
    cards = [
        _player_career_card_html("Matchs joués", matchs,
                                 f"{len(seasons)} saison{'s' if len(seasons) > 1 else ''} &middot; "
                                 f"{len(clubs)} club{'s' if len(clubs) > 1 else ''}"),
        _player_career_card_html("Buts", buts, f"{_career_ratio(buts, matchs)} par match"),
        _player_career_card_html("Passes décisives", passes, f"{_career_ratio(passes, matchs)} par match"),
    ]
    capitanat = round(_career_val(p, "smatchs_capitanat"))
    if capitanat:
        cards.append(_player_career_card_html("Matchs de capitaine", capitanat))
    # v11.3.5 : stat propre au poste (même règle que _player_career_stats_html)
    if p.post.zn == "Gardien":
        cleans = _career_val(p, "scleans")
        cards.append(_player_career_card_html("Clean sheets", cleans, f"{_career_ratio(cleans, matchs)} par match"))
    elif p.post.abrv == "MD" or p.post.zn == "Défense":
        cards.append(_player_career_card_html("% de tacles réussis", _career_val(p, "stacler"), "moyenne carrière"))
    elif p.post.abrv == "M":
        cards.append(_player_career_card_html("Passes clés", _career_val(p, "spassc")))
    jaunes, rouges = _career_val(p, "syelcard"), _career_val(p, "sredcard")
    cards.append(_player_career_card_html("Cartons jaunes", jaunes))
    cards.append(_player_career_card_html("Cartons rouges", rouges))
    return f"""
  <h2>Carrière All-Time (clubs)</h2>
  <div class="player-stats">{"".join(cards)}</div>
  <div class="career-note">Cumul de toutes les saisons disputées en club, sélection exclue.</div>
"""


def _player_nation_career_html(p, retired=False):  # v11.4.0 : + retired (textes de carrière terminée)
    """v11.3.5 : section « Nation All-Time » -- cumul global des statistiques
    EN SÉLECTION (hors club), toutes saisons confondues."""
    nat_name = getattr(p.nat, "nom", None)
    nat_label = _nation_link(nat_name, depth=1) if nat_name else p.nat.gent
    matchs = _career_val(p, "smatchs_nat")
    seasons = _player_career_seasons(p, "nation")
    if not matchs and not seasons:
        return f"""
  <h2>Nation All-Time ({nat_label})</h2>
  <div class="card career-empty">{p.name} n'a {"jamais" if retired else "encore jamais"} joué avec {nat_label}.</div>
"""
    buts, passes = _career_val(p, "sbut_nat"), _career_val(p, "sdpas_nat")
    cards = [
        _player_career_card_html("Sélections", matchs,
                                 f"{len(seasons)} saison{'s' if len(seasons) > 1 else ''} avec la sélection"),
        _player_career_card_html("Buts", buts, f"{_career_ratio(buts, matchs)} par match"),
        _player_career_card_html("Passes décisives", passes, f"{_career_ratio(passes, matchs)} par match"),
    ]
    capitanat = round(_career_val(p, "smatchs_capitanat_nat"))
    if capitanat:
        cards.append(_player_career_card_html("Matchs de capitaine", capitanat))
    # v11.3.5 : rapport au total carrière (club + sélection) pour situer le poids de la sélection
    total_matchs = _career_val(p, "smatchs") + matchs
    cards.append(_player_career_card_html("Part de la carrière", f"{100 * matchs / total_matchs:.1f}&nbsp;%"
                                          if total_matchs else "—", "des matchs en sélection"))
    return f"""
  <h2>Nation All-Time ({nat_label})</h2>
  <div class="player-stats">{"".join(cards)}</div>
  <div class="career-note">Cumul de toutes les saisons disputées en sélection, clubs exclus.
  Clean sheets, tacles, passes clés et cartons ne sont suivis qu'en club.</div>
"""


# v11.3.10 : ---------------------------------------------------------------
# Onglet 3 « Statistiques » enrichi : Face-à-face + Courbes d'évolution
# ---------------------------------------------------------------------------
# v11.3.10 : trois sections --
#   1. Carrière & Nation All-Time (inchangé, cf. v11.3.5) ;
#   2. Face-à-face : adversaires préférés (buts / passes), hat-tricks et doublés,
#      meilleur match (carrière et saison) ;
#   3. Courbes d'évolution : note, valeur marchande, buts, matchs par saison
#      (season_history), avec pic de carrière, progression et déclin.
# Sources : la CARRIÈRE est relue dans le détail match par match de season_history
# (clés "matchs" = club, "matchs_selection" = sélection, un événement par match où le
# joueur a marqué / délivré une passe) ; la SAISON EN COURS est relue dans
# club_match_events / nation_match_events (listes "scorers" / "passers"), comme l'onglet Matchs.
def _player_career_goal_log(p):
    """v11.3.10 : tous les matchs décisifs (but et/ou passe) de la carrière, club puis
    sélection : [{"saison", "scope", "adversaire", "competition", "score_pour", "score_contre",
    "resultat", "buts", "passes"}]."""
    log = []
    for h in getattr(p, "season_history", None) or []:
        for scope, key in (("club", "matchs"), ("nation", "matchs_selection")):
            for e in h.get(key) or []:
                if not (e.get("buts") or e.get("passes")):
                    continue
                log.append({
                    "saison": h.get("saison"), "scope": scope,
                    "adversaire": e.get("adversaire"), "competition": e.get("competition"),
                    "score_pour": e.get("score_pour"), "score_contre": e.get("score_contre"),
                    "resultat": e.get("resultat"),
                    "buts": e.get("buts") or 0, "passes": e.get("passes") or 0,
                })
    return log


def _player_season_goal_log(p, context):
    """v11.3.10 : même format que _player_career_goal_log, pour la SEULE saison en cours,
    relu dans les buteurs / passeurs de club_match_events et nation_match_events."""
    log = []
    entries = _player_match_index(context).get(p.name) or {"club": [], "nation": []}
    for scope in ("club", "nation"):
        for _team, m in entries[scope]:
            buts = sum(s["buts"] for s in (m.get("scorers") or []) if s["name"] == p.name)
            passes = sum(s["passes"] for s in (m.get("passers") or []) if s["name"] == p.name)
            if not (buts or passes):
                continue
            log.append({
                "saison": None, "scope": scope, "adversaire": m.get("adversaire"),
                "competition": m.get("competition"), "score_pour": m.get("score_pour"),
                "score_contre": m.get("score_contre"), "resultat": m.get("resultat"),
                "buts": buts, "passes": passes,
            })
    return log


def _multi_goal_counts(log):
    """v11.3.10 : {"club": (hat-tricks, doublés), "nation": (...)} -- un hat-trick =
    3 buts ou plus dans un même match (poker et au-delà inclus), un doublé = exactement 2."""
    out = {}
    for scope in ("club", "nation"):
        goals = [e["buts"] for e in log if e["scope"] == scope]
        out[scope] = (sum(1 for g in goals if g >= 3), sum(1 for g in goals if g == 2))
    return out


def _best_match(log):
    """v11.3.10 : meilleur match d'un journal : le plus de buts, puis de passes
    (un but vaut 2 points, une passe 1), puis une victoire, puis le plus récent."""
    if not log:
        return None
    return max(enumerate(log), key=lambda t: (t[1]["buts"] * 2 + t[1]["passes"], t[1]["buts"],
                                              t[1]["resultat"] == "victoire", t[0]))[1]


def _favourite_opponents(log, key, limit=5):
    """v11.3.10 : top `limit` des adversaires contre lesquels le joueur a le plus
    marqué (key="buts") ou délivré (key="passes"), club et sélection confondus
    (une sélection et un club homonyme restent distincts). Renvoie [(adversaire, scope, total, matchs)]."""
    agg = {}
    for e in log:
        if not e["adversaire"] or not e[key]:
            continue
        a = agg.setdefault((e["adversaire"], e["scope"]), [0, 0])
        a[0] += e[key]
        a[1] += 1
    ranked = sorted(agg.items(), key=lambda kv: (-kv[1][0], -kv[1][1], kv[0][0]))
    return [(opp, scope, tot, n) for (opp, scope), (tot, n) in ranked[:limit]]


def _opponents_table_html(rows, label, unit):
    """v11.3.10 : tableau « adversaires préférés » (buts ou passes)."""
    if not rows:
        return f'<div class="card career-empty">Aucun {unit} enregistré pour l\'instant.</div>'
    sel_tag = ' <span class="muted">(sél.)</span>'   # v11.3.10 : hors f-string (pas d'antislash dans une expression)
    body = "".join(
        f'<tr><td class="num">{i}</td><td>{_team_link(opp, depth=1)}{"" if scope == "club" else sel_tag}</td>'
        f'<td class="num">{tot}</td><td class="num">{n}</td></tr>'
        for i, (opp, scope, tot, n) in enumerate(rows, 1))
    return (f'<div class="card"><table><tr><th class="num">#</th><th>Adversaire</th>'
            f'<th class="num">{label}</th><th class="num">Matchs décisifs</th></tr>{body}</table></div>')


def _best_match_html(title, e):
    """v11.3.10 : bloc « meilleur match »."""
    if not e:
        return _player_career_card_html(title, "—", "Aucun match décisif")
    letter, css = _RESULT_BADGES.get(e["resultat"], ("—", "badge-semi"))
    when = f'{e["saison"]} &middot; ' if e.get("saison") else ""
    perf = f'{e["buts"]} but{"s" if e["buts"] > 1 else ""}'
    if e["passes"]:
        perf += f' + {e["passes"]} passe{"s" if e["passes"] > 1 else ""} D.'
    sub = (f'{when}{e.get("competition") or "—"}{" (sél.)" if e["scope"] == "nation" else ""}<br/>'
           f'<span class="badge {css}">{letter}</span> {_match_link(e.get("match_id"), str(e["score_pour"]) + "&ndash;" + str(e["score_contre"]), 1, e.get("saison"))} '
           f'face à {_team_link(e["adversaire"], depth=1)}')   # v13.5.0 : score cliquable
    return _player_career_card_html(title, perf, sub)


# v11.3.10 : cartes Hat-tricks / Doublés (partagées par l'onglet Statistiques -- carrière -- et l'Aperçu -- saison)
def _mc_cards(suffix, mc):
    ht = mc["club"][0] + mc["nation"][0]
    db = mc["club"][1] + mc["nation"][1]
    return [
        _player_career_card_html(f"Hat-tricks {suffix}".strip(), ht, f'Club {mc["club"][0]} &middot; Sél. {mc["nation"][0]}'),
        _player_career_card_html(f"Doublés {suffix}".strip(), db, f'Club {mc["club"][1]} &middot; Sél. {mc["nation"][1]}'),
    ]


# v11.3.10 : onglet Aperçu : Hat-tricks, Doublés et Meilleur match de la saison en cours
def _player_apercu_season_highlights_html(p, season_label, context):
    """v11.3.10 : 3 cartes de la saison en cours (hat-tricks, doublés, meilleur match), relues dans les
    buteurs / passeurs de club_match_events et nation_match_events. Placées au-dessus de Duo & Rivalité."""
    season = _player_season_goal_log(p, context)
    cards = _mc_cards("", _multi_goal_counts(season)) + [_best_match_html("Meilleur match", _best_match(season))]
    return f"""
  <h2>Temps forts de la saison ({season_label})</h2>
  <div class="player-stats">{"".join(cards)}</div>
"""


def _player_face_a_face_html(p, season_label, context, retired=False):  # v11.4.0 : + retired
    """v11.3.10 : section « Face-à-face »."""
    career = _player_career_goal_log(p)
    # v11.4.0 : un retraité n'a pas de « saison en cours » : la note ne renvoie plus vers l'onglet Aperçu
    _tail = "" if retired else (" Les temps forts de la saison en cours sont dans l'onglet Aperçu.")
    # v11.3.10 : les cartes Hat-tricks / Doublés / Meilleur match de la SAISON sont déplacées dans l'onglet
    # Aperçu (cf. _player_apercu_season_highlights_html) ; cet onglet ne garde que la carrière.
    cards = _mc_cards("(carrière)", _multi_goal_counts(career)) + [
        _best_match_html("Meilleur match (carrière)", _best_match(career))]
    return f"""
  <h2>Face-à-face</h2>
  <h3>Adversaires préférés</h3>
  <div class="face-grid">
    <div><div class="face-title">Contre qui il marque le plus</div>{_opponents_table_html(_favourite_opponents(career, "buts"), "Buts", "but")}</div>
    <div><div class="face-title">Contre qui il délivre le plus de passes</div>{_opponents_table_html(_favourite_opponents(career, "passes"), "Passes D.", "passe décisive")}</div>
  </div>
  <h3>Hat-tricks, doublés et meilleurs matchs</h3>
  <div class="player-stats">{"".join(cards)}</div>
  <div class="career-note">Un hat-trick compte 3 buts ou plus dans un même match ; un doublé exactement 2.
  Le meilleur match est celui qui rapporte le plus de buts (2 pts) et de passes (1 pt).
  La carrière est relue dans le détail match par match de l'historique du joueur.{_tail}</div>
"""


# v11.3.10 : ---- courbes d'évolution (SVG inline, sans JavaScript) ----
def _short_season(label):
    """v11.3.10 : '2031/2032' -> '31/32' (libellé d'axe compact)."""
    m = re.match(r"^(\d{2})(\d{2})/(\d{2})(\d{2})$", str(label or ""))
    return f"{m.group(2)}/{m.group(4)}" if m else str(label or "?")


def _svg_line_chart(labels, values, color, peak_index=None, fmt=None, invert=False, notes=None):   # v13.0.1 : + invert ; v13.0.2 : + notes
    """v11.3.10 : courbe SVG responsive (viewBox) ; points cerclés, valeur du point maximum
    mise en évidence (anneau doré + étiquette « pic »). v13.0.1 : invert=True -> axe inversé (la plus petite valeur est EN HAUT :
    pour un rang, le 1er est en haut de la courbe) ; `peak_index` désigne alors le meilleur rang (le plus petit)."""
    fmt = fmt or (lambda v: f"{v:g}")
    if invert:
        _fmt0, fmt = fmt, (lambda v, _f=fmt: _f(-v))
        values = [-v for v in values]
    w, h, pl, pr, pt, pb = 420, 190, 38, 14, 18, 30
    n = len(values)
    vmin, vmax = min(values), max(values)
    if vmax == vmin:
        vmin, vmax = vmin - 1, vmax + 1
    pad = (vmax - vmin) * 0.12
    lo, hi = max(0, vmin - pad) if vmin >= 0 else vmin - pad, vmax + pad

    def X(i):
        return pl + (w - pl - pr) * (i / (n - 1) if n > 1 else 0.5)

    def Y(v):
        return pt + (h - pt - pb) * (1 - (v - lo) / (hi - lo))

    grid = ""
    for k in range(4):
        gv = lo + (hi - lo) * k / 3
        gy = Y(gv)
        grid += (f'<line x1="{pl}" x2="{w - pr}" y1="{gy:.1f}" y2="{gy:.1f}" stroke="#262a33" stroke-width="1"/>'
                 f'<text x="{pl - 5}" y="{gy + 3:.1f}" text-anchor="end" font-size="9" fill="#8b93a3">{fmt(round(gv))}</text>')
    step = max(1, -(-n // 8))   # au plus ~8 étiquettes d'axe X
    xl = "".join(f'<text x="{X(i):.1f}" y="{h - 10}" text-anchor="middle" font-size="9" fill="#8b93a3">{_short_season(labels[i])}</text>'
                 for i in range(0, n, step))
    pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(values))
    dots = "".join(f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="3" fill="{color}"><title>{labels[i]} : {fmt(v)}{(" — " + _esc(notes[labels[i]])) if notes and notes.get(labels[i]) else ""}</title></circle>'   # v13.0.2 : + note (parcours européen)
                   for i, v in enumerate(values))
    peak = ""
    if peak_index is not None and n > 1:
        px, py = X(peak_index), Y(values[peak_index])
        peak = (f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6.5" fill="none" stroke="#f5c542" stroke-width="2"/>'
                f'<text x="{px:.1f}" y="{max(10, py - 10):.1f}" text-anchor="middle" font-size="10" '
                f'font-weight="700" fill="#f5c542">pic {fmt(values[peak_index])}</text>')
    line = (f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>'
            if n > 1 else "")
    return (f'<svg class="evo-svg" viewBox="0 0 {w} {h}" role="img" xmlns="http://www.w3.org/2000/svg">'
            f'{grid}{xl}{line}{dots}{peak}</svg>')


def _player_evolution_rows(p):
    """v11.3.10 : une ligne par saison de season_history (ordre chronologique) avec note,
    valeur, buts et matchs (club + sélection cumulés)."""
    rows = []
    for h in getattr(p, "season_history", None) or []:
        n = lambda k: h.get(k) or 0
        rows.append({
            "saison": h.get("saison") or "?", "age": h.get("age"),
            "note": h.get("note") or 0, "valeur": h.get("valeur") or 0,
            "buts": n("buts") + n("buts_selection"),
            "matchs": n("matchs_joues") + n("matchs_joues_selection"),
        })
    return rows


def _career_phase(rows, i, peak_i):
    """v11.3.10 : phase de carrière d'une saison d'après la note : « Progression » avant
    le pic, « Pic » à la saison du pic, « Plateau » dans les 3 points de note qui suivent,
    puis « Déclin »."""
    if i < peak_i:
        return "Progression"
    if i == peak_i:
        return "Pic"
    return "Plateau" if rows[peak_i]["note"] - rows[i]["note"] <= 3 else "Déclin"


def _player_evolution_html(p, retired=False):  # v11.4.0 : + retired
    """v11.3.10 : section « Courbes d'évolution »."""
    rows = _player_evolution_rows(p)
    if not rows:
        # v11.4.0 : f-string + texte adapté à une carrière terminée
        return f"""
  <h2>Courbes d'évolution</h2>
  <div class="card career-empty">{"Aucun" if retired else "Pas encore d'"}{" historique de saison à représenter." if retired else "historique de saison à représenter."}</div>
"""
    labels = [r["saison"] for r in rows]
    peak_i = max(range(len(rows)), key=lambda i: (rows[i]["note"], i))
    charts = []
    for title, key, color, fmt in (
        ("Note", "note", "#4da3ff", None),
        ("Valeur marchande (M€)", "valeur", "#f5c542", None),
        ("Buts (club + sélection)", "buts", "#ff7a59", None),
        ("Matchs joués (club + sélection)", "matchs", "#5fd38d", None),
    ):
        vals = [r[key] for r in rows]
        pk = max(range(len(vals)), key=lambda i: (vals[i], i)) if len(rows) > 1 and max(vals) > 0 else None
        charts.append(f'<div class="card evo-card"><div class="evo-title">{title}</div>'
                      f'{_svg_line_chart(labels, vals, color, pk, fmt)}</div>')
    best = rows[peak_i]
    last = rows[-1]
    first = rows[0]
    # v11.4.1 : textes de carrière terminée pour un retraité (plus de « saison en cours »)
    if len(rows) == 1:
        verdict = ("Une seule saison disputée en carrière." if retired
                   else "Une seule saison disputée : la courbe de carrière reste à écrire.")
    elif peak_i == len(rows) - 1:
        verdict = (f'Carrière terminée au sommet : la note est passée de {first["note"]} à {last["note"]}, '
                   f'son meilleur niveau, atteint à sa dernière saison.' if retired else
                   f'Toujours en progression : la note est passée de {first["note"]} à {last["note"]} '
                   f'et la saison en cours est son meilleur niveau.')
    else:
        drop = best["note"] - last["note"]
        verdict = (f'Pic de carrière en {best["saison"]} (note {best["note"]}'
                   f'{", " + str(best["age"]) + " ans" if best["age"] else ""}) ; '
                   + (f'depuis, la note a reculé de {drop} point{"s" if drop > 1 else ""}.' if drop > 0
                      else "il a depuis retrouvé ce niveau."))
    table_rows = "".join(
        f'<tr><td>{r["saison"]}</td><td class="num">{r["age"] if r["age"] is not None else "—"}</td>'
        f'<td class="num">{r["note"]}</td><td class="num">{r["valeur"]}</td>'
        f'<td class="num">{r["buts"]}</td><td class="num">{r["matchs"]}</td>'
        f'<td>{_career_phase(rows, i, peak_i)}</td></tr>'
        for i, r in enumerate(rows))
    return f"""
  <h2>Courbes d'évolution</h2>
  <div class="card evo-verdict">{verdict}</div>
  <div class="evo-grid">{"".join(charts)}</div>
  <h3>Données par saison</h3>
  <div class="card" style="overflow-x:auto">
    <table><tr><th>Saison</th><th class="num">Âge</th><th class="num">Note</th><th class="num">Valeur (M€)</th>
    <th class="num">Buts</th><th class="num">Matchs</th><th>Phase</th></tr>{table_rows}</table>
  </div>
  <div class="career-note">Le pic est la saison de plus haute note (la plus récente en cas d'égalité) ; une saison
  à moins de 3 points du pic est un plateau, au-delà c'est un déclin. Les points portent leur valeur en infobulle.</div>
"""


def _player_stats_page_html(p, season_label, context, back_href, legend_players=None):  # v11.3.6 : + legend_players (inutilisé ici)
    """v11.3.5 : page « Statistiques » (player_stats/<slug>.html) : Carrière
    All-Time (clubs) puis Nation All-Time (sélection).
    v11.3.10 : + Face-à-face + Courbes d'évolution."""
    subtitle = f"Statistiques — Saison {season_label}"
    # v11.3.10 : + Face-à-face et Courbes d'évolution après la Carrière / Nation All-Time
    # v12.1.2 : les courbes d'évolution ne sont plus ici (elles sont dans l'onglet « Évolution »)
    body = (_player_club_career_html(p) + _player_nation_career_html(p) + _player_u21_career_html(p)   # v12.6.5 : + sélection U21
            + _player_face_a_face_html(p, season_label, context))
    return _player_shell_html(p, season_label, back_href, "player_stats", subtitle, body,
                              f"{p.name} — Statistiques — Saison {season_label}")


# v11.3.5 : enregistrement de l'onglet (routage LazySite + écriture statique : cf. _PLAYER_EXTRA_PAGES)
_PLAYER_EXTRA_PAGES["player_stats"] = _player_stats_page_html


# v12.0.3 : ---------------------------------------------------------------
# Onglet 8 « Évolution » de la fiche joueur
# ---------------------------------------------------------------------------
# v12.2.0 : ---- Potentiel, niveau théorique et prévisions (onglet « Évolution » de la fiche joueur) ----
def _shift_season_label(label, delta):
    """v12.2.0 : '2031/2032' décalé de `delta` saisons -> '2033/2034' (libellé inchangé si illisible)."""
    m = re.match(r"^(\d{4})/(\d{4})$", str(label or ""))
    if not m:
        return str(label or "?")
    return f"{int(m.group(1)) + delta}/{int(m.group(2)) + delta}"


def _svg_potential_chart(labels, actual, theory, forecast, plafond, fmt=None):
    """v12.2.0 : courbe SVG multi-séries : valeur réelle (trait plein bleu), niveau théorique
    (pointillés verts), prévision (pointillés dorés) et plafond de potentiel (ligne rouge).
    Chaque série est une liste de même longueur que `labels` (None = pas de point)."""
    fmt = fmt or (lambda v: f"{v:g}")
    w, h, pl, pr, pt, pb = 640, 240, 40, 16, 20, 30
    n = len(labels)
    allv = [v for ser in (actual, theory, forecast) for v in ser if v is not None] + [plafond]
    lo, hi = 0, max(allv) * 1.08 or 1

    def X(i):
        return pl + (w - pl - pr) * (i / (n - 1) if n > 1 else 0.5)

    def Y(v):
        return pt + (h - pt - pb) * (1 - (v - lo) / (hi - lo))

    grid = ""
    for k in range(5):
        gv = lo + (hi - lo) * k / 4
        gy = Y(gv)
        grid += (f'<line x1="{pl}" x2="{w - pr}" y1="{gy:.1f}" y2="{gy:.1f}" stroke="#262a33" stroke-width="1"/>'
                 f'<text x="{pl - 5}" y="{gy + 3:.1f}" text-anchor="end" font-size="9" fill="#8b93a3">{fmt(round(gv))}</text>')
    step = max(1, -(-n // 10))
    xl = "".join(f'<text x="{X(i):.1f}" y="{h - 10}" text-anchor="middle" font-size="9" fill="#8b93a3">{_short_season(labels[i])}</text>'
                 for i in range(0, n, step))
    py = Y(plafond)
    cap = (f'<line x1="{pl}" x2="{w - pr}" y1="{py:.1f}" y2="{py:.1f}" stroke="#ff5d5d" stroke-width="1.5" stroke-dasharray="2 4"/>'
           f'<text x="{w - pr}" y="{max(10, py - 4):.1f}" text-anchor="end" font-size="10" font-weight="700" fill="#ff5d5d">potentiel {fmt(plafond)}</text>')

    def series(vals, color, dash, dots, name):
        pts = [(X(i), Y(v), i, v) for i, v in enumerate(vals) if v is not None]
        if not pts:
            return ""
        dash_attr = ' stroke-dasharray="' + dash + '"' if dash else ""   # compatible Python < 3.12 (pas d'antislash dans une f-string)
        poly_pts = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in pts)
        line = (f'<polyline points="{poly_pts}" fill="none" stroke="{color}" '
                f'stroke-width="2" stroke-linejoin="round"{dash_attr}/>') if len(pts) > 1 else ""
        circles = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}"><title>{labels[i]} — {name} : {fmt(round(v, 1))}</title></circle>'
                          for x, y, i, v in pts) if dots else ""
        return line + circles

    body = (grid + xl + cap + series(theory, "#5fd38d", "5 4", False, "niveau théorique")
            + series(forecast, "#f5c542", "3 4", True, "prévision") + series(actual, "#4da3ff", None, True, "valeur"))
    return (f'<svg class="evo-svg" viewBox="0 0 {w} {h}" role="img" xmlns="http://www.w3.org/2000/svg">{body}</svg>')


def _player_potential_html(p, season_label, retired=False):
    """v12.2.0 : section « Potentiel et prévisions » : potentiel (plafond), courbe valeur réelle vs
    niveau théorique, et prévision des saisons à venir (joueurs actifs uniquement)."""
    plafond = getattr(p, "plafond", None)
    if plafond is None:
        if retired:
            return """
  <h2>Potentiel et prévisions</h2>
  <div class="card career-empty">Potentiel non enregistré pour ce joueur retraité (carrière antérieure à la v12.2.0).</div>
"""
        plafond = potential.ensure(p)
    rows = _player_evolution_rows(p)
    is_gk = p.post.abrv == "G"
    # ancrage âge -> libellé de saison : dernière ligne d'historique, sinon la saison de la page
    if rows and rows[-1]["age"] is not None:
        anchor_age, anchor_label = rows[-1]["age"], rows[-1]["saison"]
    else:
        anchor_age, anchor_label = p.age, season_label
    label_of = lambda a: _shift_season_label(anchor_label, a - anchor_age)

    actual_by_age = {r["age"]: r["valeur"] for r in rows if r["age"] is not None}
    if not retired and p.age not in actual_by_age and (not rows or p.age > rows[-1]["age"]):
        actual_by_age[p.age] = p.valeur          # valeur actuelle (après vieillissement)
    fc = [] if retired else potential.forecast(p)
    if not actual_by_age and not fc:
        return """
  <h2>Potentiel et prévisions</h2>
  <div class="card career-empty">Pas encore de données de valeur à représenter.</div>
"""
    ages = sorted(set(actual_by_age) | {a for a, _ in fc})
    ages = list(range(ages[0], ages[-1] + 1))
    labels = [label_of(a) for a in ages]
    actual = [actual_by_age.get(a) for a in ages]
    # niveau théorique : depuis la 1re valeur connue jusqu'à la dernière valeur réelle
    theory = [None] * len(ages)
    if len(actual_by_age) > 1:
        a0 = min(actual_by_age)
        path = potential.theoretical_path(a0, actual_by_age[a0], is_gk, plafond, max(actual_by_age))
        theory = [path.get(a) for a in ages]
    forecast_vals = [None] * len(ages)
    if fc:
        start_age = max(actual_by_age) if actual_by_age else p.age
        forecast_vals[ages.index(start_age)] = actual_by_age.get(start_age, p.valeur)
        for a, v in fc:
            forecast_vals[ages.index(a)] = v

    cur = actual_by_age[max(actual_by_age)] if actual_by_age else p.valeur
    pct = round(100 * cur / plafond) if plafond else 0
    peak_v = max([v for _, v in fc] + [cur]) if fc else max(actual_by_age.values())
    peak_a = (max(fc, key=lambda t: (t[1], -t[0]))[0] if fc and max(v for _, v in fc) > cur else
              (max(actual_by_age) if actual_by_age else p.age))
    if retired:
        best = max(actual_by_age.values()) if actual_by_age else getattr(p, "pval", 0)
        summary = (f'Potentiel : <b>{plafond} M€</b> · valeur maximale atteinte : <b>{best:g} M€</b> '
                   f'(<b>{round(100 * best / plafond) if plafond else 0} %</b> du potentiel).')
    else:
        theo_now = theory[ages.index(max(actual_by_age))] if (actual_by_age and theory[ages.index(max(actual_by_age))] is not None) else None
        ecart = ""
        if theo_now is not None:
            d = cur - theo_now
            ecart = (f' · par rapport à la trajectoire théorique : <b>{d:+.1f} M€</b> '
                     f'({"en avance" if d > 1 else "en retard" if d < -1 else "dans la trajectoire"})')
        summary = (f'Potentiel : <b>{plafond} M€</b> · valeur actuelle : <b>{cur:g} M€</b> (<b>{pct} %</b> du potentiel){ecart}'
                   f' · pic prévu : <b>{peak_v:g} M€</b> à {peak_a} ans.')
    chart = (f'<div class="card evo-card"><div class="evo-title">Valeur réelle, niveau théorique et prévisions (M€)</div>'
             f'{_svg_potential_chart(labels, actual, theory, forecast_vals, plafond)}'
             f'<div class="career-note" style="margin:6px 0 0"><span style="color:#4da3ff">━</span> valeur réelle · '
             f'<span style="color:#5fd38d">╍</span> niveau théorique · <span style="color:#f5c542">┅</span> prévision · '
             f'<span style="color:#ff5d5d">┄</span> potentiel</div></div>')
    fc_table = ""
    if fc:
        trs = "".join(
            f'<tr><td>{label_of(a)}</td><td class="num">{a}</td><td class="num">{v:g}</td>'
            f'<td class="num">{round(100 * v / plafond) if plafond else 0} %</td></tr>' for a, v in fc)
        fc_table = f"""
  <h3>Prévision des prochaines saisons</h3>
  <div class="card" style="overflow-x:auto">
    <table><tr><th>Saison</th><th class="num">Âge</th><th class="num">Valeur prévue (M€)</th><th class="num">% du potentiel</th></tr>{trs}</table>
  </div>"""
    note = ("Le niveau théorique est la progression moyenne d'un joueur vers son potentiel : l'écart avec le plafond est "
            "réparti sur les saisons restantes avant l'âge de pic (30 ans, 35 pour un gardien), puis la valeur décline en "
            f"moyenne. La prévision suit la même logique à partir de la valeur actuelle jusqu'à la retraite moyenne (~{potential.RETIREMENT_AGE_MEAN} ans). "
            "Blessures, bonus de saison, changements de poste et retraite anticipée peuvent s'en écarter.")
    return f"""
  <h2>Potentiel et prévisions</h2>
  <div class="card evo-verdict">{summary}</div>
  {chart}{fc_table}
  <div class="career-note">{note}</div>
"""


# v12.0.3 : développement du joueur : (1) changements de poste décidés par le coach (Player.evolution_history,
# alimenté par position_change.py avant les transferts de chaque intersaison), avec leur effet sur la valeur ;
# (2) courbes d'évolution de carrière (réutilise _player_evolution_html).
def _player_position_changes_html(p):
    """v12.0.3 : section « Changements de poste » (du plus récent au plus ancien)."""
    entries = [e for e in (getattr(p, "evolution_history", None) or []) if e.get("type") == "poste"]
    if not entries:
        return f"""
  <h2>Changements de poste</h2>
  <div class="card career-empty">Aucun changement de poste : {p.name} a toujours évolué à son poste d'origine ({p.post.nom}).</div>
"""
    total = sum(e.get("delta") or 0 for e in entries)
    # v12.6.5 : l'effet sur la valeur peut être décimal (M€) : « :+d » plantait la fiche (onglet Évolution) sur un float
    total_txt = (f"{total:+d}" if isinstance(total, int) else f"{total:+.1f}") if total else "0"
    summary = (f'<div class="card evo-verdict">Poste actuel : <b>{p.post.nom}</b> · {len(entries)} changement'
               f'{"s" if len(entries) > 1 else ""} de poste · effet cumulé sur la valeur : <b>{total_txt} M€</b>.</div>')
    rows = []
    for e in reversed(entries):
        delta = e.get("delta") or 0
        rows.append(
            f'<tr><td>{e.get("saison") or "?"}</td>'
            f'<td class="num">{e["age"] if e.get("age") is not None else "—"}</td>'
            f'<td>{e.get("club") or "—"}</td>'
            f'<td>{e.get("de_nom") or e.get("de") or "?"} → <b>{e.get("vers_nom") or e.get("vers") or "?"}</b></td>'
            f'<td>{e.get("motif") or "—"}</td>'
            f'<td class="num">{e.get("valeur_avant", "—")} → {e.get("valeur_apres", "—")}</td>'
            f'<td class="num">{(f"{delta:+d}" if isinstance(delta, int) else f"{delta:+.1f}") if delta else "0"}</td></tr>')   # v12.6.5 : delta décimal (M€)
    return f"""
  <h2>Changements de poste</h2>
  {summary}
  <div class="card" style="overflow-x:auto">
    <table><tr><th>Saison</th><th class="num">Âge</th><th>Club</th><th>Poste</th><th>Motif</th>
    <th class="num">Valeur (M€)</th><th class="num">Effet</th></tr>{"".join(rows)}</table>
  </div>
  <div class="career-note">Le coach reconvertit un joueur à un poste voisin avant le mercato, quand son poste n'existe pas
  dans la tactique ou qu'un poste de la tactique manque d'effectif. Effet sur la valeur : jusqu'à 21 ans, bonus de 1 à 5 M€ ;
  de 22 à 25 ans, aucun effet ; à partir de 26 ans, malus de 1 à 5 M€.</div>
"""


def _player_evolution_page_html(p, season_label, context, back_href, legend_players=None):
    """v12.0.3 : page « Évolution » (player_evolution/<slug>.html) : changements de poste puis courbes de carrière."""
    _suffix = _player_page_suffix(p, season_label)
    subtitle = f"Évolution — {_suffix}"
    # v12.2.0 : section « Potentiel et prévisions » en tête de l'onglet
    # v12.9.0 : ligne de formation (centre de formation d'origine) tout en haut de l'onglet
    body = (_player_formation_html(p) + _player_potential_html(p, season_label, retired=_is_retired(p)) + _player_position_changes_html(p)
            + _player_evolution_html(p, retired=_is_retired(p)))
    return _player_shell_html(p, season_label, back_href, "player_evolution", subtitle, body,
                              f"{p.name} — Évolution — {_suffix}")


# v12.0.3 : enregistrement de l'onglet (routage LazySite + écriture statique : cf. _PLAYER_EXTRA_PAGES)
_PLAYER_EXTRA_PAGES["player_evolution"] = _player_evolution_page_html


# v11.3.6 : ---------------------------------------------------------------
# Onglet 4 « Palmarès » de la fiche joueur
# ---------------------------------------------------------------------------
# v11.3.6 : quatre sections --
#   1. Distinctions individuelles   (réutilise _player_awards_html) ;
#   2. Palmarès collectif           (réutilise _player_trophies_html : titres gagnés) ;
#   3. Rangs et Records Historiques (badges « Légende » / « Légende immortelle » d'un
#      CLUB ou d'une SÉLECTION + rang du joueur dans l'histoire de chaque équipe,
#      cf. legend_history.player_team_standings) ;
#   4. Historique des Saisons       (une ligne par saison : club, stats, sélection, titres).
# v11.3.6 : libellés des records par catégorie : (club, sélection)
_RANK_RECORD_LABELS = {
    "score": ("Plus grande légende", "Plus grande légende"),
    "matches": ("Recordman de matchs", "Recordman de sélections"),
    "goals": ("Meilleur buteur de l'histoire", "Meilleur buteur de l'histoire"),
    "assists": ("Meilleur passeur de l'histoire", "Meilleur passeur de l'histoire"),
    "titles": ("Joueur le plus titré", "Joueur le plus titré"),
    "awards": ("Joueur le plus distingué", "Joueur le plus distingué"),
}
_RANK_MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}


# v11.3.6 : lien vers la fiche de l'équipe (nation ou club) d'une ligne de classement
def _standing_team_link(e):
    return _nation_link(e["team"], depth=1) if e["is_nation"] else _club_link(e["team"], depth=1)


def _player_legend_status_html(standings, retired=False):  # v11.4.1 : + retired
    """v11.3.6 : badges spéciaux « Légende » / « Légende immortelle » (club ET
    sélection), puis « Prétendant » (en retrait) avec la progression vers le seuil."""
    lines = []
    for e in standings:
        if e["tier"] is None:
            continue
        label = _LEGEND_TIER_LABELS[e["tier"]]
        scope = "de la sélection" if e["is_nation"] else "du club"
        if e["tier"] == "rising":
            pct = min(99, round(100 * e["total"] / e["threshold"]))
            # v11.4.1 : un retraité ne progresse plus : on indique où sa carrière s'est arrêtée
            _stop = "Carrière terminée à " if retired else ""
            detail = (f'{_stop}{pct}&nbsp;% du seuil Légende ({e["total"]:.0f} / {e["threshold"]:g} pts, '
                      f'{e["seasons"]} saison{"s" if e["seasons"] > 1 else ""})')
            icon = "📈"
        else:
            detail = (f'{e["total"]:.0f} pts &middot; {e["seasons"]} saison{"s" if e["seasons"] > 1 else ""} '
                      f'&middot; {e["matches"]} match{"s" if e["matches"] > 1 else ""}')  # v11.3.6
            icon = "👑" if e["tier"] == "immortal" else "⭐"
        lines.append(f'<div class="legend-line"><span class="legend-badge {e["tier"]}">{icon} {label}</span> '
                     f'<span class="award-meta">{scope} {_standing_team_link(e)}</span>'
                     f'<div class="award-meta">{detail}</div></div>')
    if not lines:
        return ('<div class="card legend-status">Aucun statut de légende pour le moment, ni en club '
                'ni en sélection.</div>')
    return f'<div class="card legend-status">{"".join(lines)}</div>'


def _player_rank_records_html(standings, extra_cards=()):  # v11.6.2 : + extra_cards (records de compétition)
    """v11.3.6 : records — cartes pour chaque catégorie où le joueur est dans le
    top 3 de l'histoire d'une équipe (club ou sélection) avec une valeur > 0."""
    cards = []
    for e in standings:
        for cat, (rank, total) in e["ranks"].items():
            if rank > 3 or e["values"][cat] <= 0 or total < 2:
                continue
            label = _RANK_RECORD_LABELS[cat][1 if e["is_nation"] else 0]
            value = e["values"][cat]
            value_txt = f"{value:.0f} pts" if cat == "score" else f"{value:g}"
            ties = e["ties"].get(cat, 0)
            tie_txt = f" &middot; ex æquo avec {ties} autre{'s' if ties > 1 else ''}" if ties else ""
            cards.append((rank, e["is_nation"], f'<div class="rank-record"><span class="rank-medal">{_RANK_MEDALS[rank]}</span>'
                          f'<strong>{label}</strong> — {_standing_team_link(e)}'
                          f'<div class="rank-sub">{value_txt} &middot; {rank}{"er" if rank == 1 else "e"} sur '
                          f'{total} joueurs suivis{tie_txt}</div></div>'))
    cards.extend(extra_cards)   # v11.6.2 : records en compétitions européennes / de sélections, dans la même liste
    if not cards:
        return ""
    cards.sort(key=lambda c: (c[0], c[1]))   # rang 1 d'abord, clubs avant sélections
    return f'<h3>Records historiques</h3><div class="rank-records">{"".join(c[2] for c in cards[:24])}</div>'


def _player_rank_table_html(standings, extra_rows=()):  # v11.6.2 : + extra_rows (compétitions)
    """v11.3.6 : tableau des rangs dans l'histoire de chaque équipe (club puis
    sélection) : seules les équipes avec un statut ou un rang dans le top RANK_TOP."""
    top = legend_history.RANK_TOP

    def rank_cell(e, cat):
        rank, total = e["ranks"][cat]
        if e["values"][cat] <= 0:
            return '<td class="num"><span class="muted">—</span></td>'
        value = f"{e['values'][cat]:.0f}" if cat == "score" else f"{e['values'][cat]:g}"
        cls = ' class="rank-top"' if rank <= 3 else ""
        return f'<td class="num">{value} <span{cls}>(#{rank})</span></td>'

    rows = []
    for is_nation in (False, True):
        kept = [e for e in standings if e["is_nation"] == is_nation and
                (e["tier"] is not None or any(e["values"][c] > 0 and e["ranks"][c][0] <= top for c in e["ranks"]))]
        for e in kept[:8]:
            tier = (f'<span class="legend-badge {e["tier"]}">{_LEGEND_TIER_LABELS[e["tier"]]}</span>'
                    if e["tier"] else '<span class="muted">—</span>')
            rows.append(f'<tr><td>{_standing_team_link(e)}<div class="award-meta">'
                        f'{"Sélection" if is_nation else "Club"} &middot; {e["n_players"]} joueur{"s" if e["n_players"] > 1 else ""} suivi{"s" if e["n_players"] > 1 else ""}</div></td>'
                        f'<td>{tier}</td>{rank_cell(e, "score")}{rank_cell(e, "matches")}{rank_cell(e, "goals")}'
                        f'{rank_cell(e, "assists")}{rank_cell(e, "titles")}{rank_cell(e, "awards")}</tr>')
    rows.extend(extra_rows)   # v11.6.2 : lignes des compétitions européennes / de sélections
    if not rows:
        return ""
    return ('<h3>Rangs dans l\'histoire de chaque équipe et compétition</h3><div class="card"><table class="rank-table">'
            '<tr><th>Équipe</th><th>Statut</th><th class="num">Score</th><th class="num">Matchs</th>'
            '<th class="num">Buts</th><th class="num">Passes D.</th><th class="num">Titres</th>'
            '<th class="num">Distinctions</th></tr>' + "".join(rows) + '</table></div>')


def _player_rankings_html(p, season_label, legend_players, retired=False):  # v11.4.1 : + retired
    """v11.3.6 : section « Rangs et Records Historiques » (badges Légende / Légende
    immortelle d'un Club ou d'une Sélection, records, rangs par équipe).
    v11.6.2 : les records et rangs des coupes d'Europe / compétitions de sélections y sont FUSIONNÉS (cartes de records
    et tableau des rangs), ils n'ont plus de section propre."""
    head = "<h2>Rangs et Records Historiques</h2>"
    comp_cards, comp_rows = _player_competition_parts(p)   # v11.6.2
    standings = []
    if legend_players:
        index = _legend_index(legend_players, season_label)
        standings = legend_history.player_team_standings(index, p, include_nation=True)
    if not standings and not comp_cards and not comp_rows:
        if not legend_players:
            return head + '<div class="card">Historique des légendes indisponible pour cette page.</div>'
        # v11.4.1 : « pas encore » -> « aucun » pour un retraité
        _none = "n'a aucun " if retired else "n'a pas encore d'"
        return head + (f'<div class="card">{p.name} {_none}historique en club ni en sélection : '
                       f'aucun rang à afficher.</div>')
    note = ('<div class="match-note">Le rang compare le joueur à tous les joueurs (actifs et retraités) ayant un '
            'historique avec la même équipe ou dans la même compétition ; le score de légende suit le barème de l\'onglet '
            '« Légendes » des fiches Club et Nation. Seuls les rangs dans le top '
            f'{legend_history.RANK_TOP} sont affichés.</div>')
    status = ("<h3>Statut de légende</h3>" + _player_legend_status_html(standings, retired)) if standings else ""
    return (head + status
            + _player_rank_records_html(standings, comp_cards) + _player_rank_table_html(standings, comp_rows) + note)


def _player_season_honours(p):
    """v11.3.6 : {saison: [libellés]} des titres collectifs et distinctions de la saison."""
    by_season = {}
    for t in trophy_history_of(p):
        by_season.setdefault(t.get("saison"), []).append("🏆 " + (t.get("competition") or "Titre"))
    for a in award_history_of(p):
        by_season.setdefault(a.get("saison"), []).append("⭐ " + (a.get("label") or "Distinction"))
    return by_season


def _player_season_history_html(p):
    """v11.3.6 : section « Historique des Saisons » : une ligne par saison
    (club, âge, stats en club, stats en sélection, cartons, note, titres et
    distinctions de la saison), avec une ligne de total de carrière."""
    history = getattr(p, "season_history", None) or []
    if not history:
        return _player_club_history_html(p).replace("<h2>Historique de club</h2>",
                                                    "<h2>Historique des Saisons</h2>")
    honours = _player_season_honours(p)
    n = lambda h, k: h.get(k) or 0
    rows, tot = [], {"m": 0, "b": 0, "d": 0, "ms": 0, "bs": 0, "ds": 0, "j": 0, "r": 0, "n": 0}
    tot_u21 = dict(tot)   # v12.6.7 : total des saisons en club U21 (non ajouté au total senior)
    is_gk = p.post.zn == "Gardien"
    for h in reversed(history):
        club = h.get("club")
        club_html = (_club_link(club, depth=1) if club not in _NON_CLUB_NAMES and club != "Suspendu"
                     else (club or "—"))
        cs = (f'<div class="award-meta">{n(h, "clean_sheets")} clean sheets</div>'
              if is_gk and h.get("clean_sheets") is not None else "")
        sel = ""
        if n(h, "matchs_joues_selection"):
            sel = (f'{n(h, "matchs_joues_selection")} m. &middot; {n(h, "buts_selection")} b. '
                   f'&middot; {n(h, "passes_selection")} p.')
        else:
            sel = '<span class="muted">—</span>'
        season_honours = honours.get(h.get("saison")) or []
        honours_html = (f'<div class="season-honours">{"<br/>".join(season_honours)}</div>'
                        if season_honours else '<span class="muted">—</span>')
        rows.append(
            f'<tr><td>{h.get("saison") or "?"}</td><td class="num">{h.get("age", "—")}</td><td>{club_html}</td>'
            f'<td class="num">{n(h, "matchs_joues")}</td><td class="num">{n(h, "buts")}{cs}</td>'
            f'<td class="num">{n(h, "passes_decisives")}</td><td>{sel}</td>'
            f'<td class="num">{n(h, "cartons_jaunes")} / {n(h, "cartons_rouges")}</td>'
            f'<td class="num">{h.get("note", "—")}</td><td>{honours_html}</td></tr>')
        # v12.6.7 : les saisons jouées en CLUB U21 ne s'ajoutent pas au total (senior) du tableau : elles ont leur propre ligne de total
        _tgt = tot_u21 if _is_u21_club(club) else tot
        _tgt["m"] += n(h, "matchs_joues"); _tgt["b"] += n(h, "buts"); _tgt["d"] += n(h, "passes_decisives")
        _tgt["ms"] += n(h, "matchs_joues_selection"); _tgt["bs"] += n(h, "buts_selection")
        _tgt["ds"] += n(h, "passes_selection"); _tgt["j"] += n(h, "cartons_jaunes"); _tgt["r"] += n(h, "cartons_rouges")
        _tgt["n"] += 1
    n_senior = tot["n"]
    total_row = (f'<tr class="season-total"><td colspan="3">Total ({n_senior} saison{"s" if n_senior > 1 else ""})</td>'
                 f'<td class="num">{tot["m"]}</td><td class="num">{tot["b"]}</td><td class="num">{tot["d"]}</td>'
                 f'<td>{tot["ms"]} m. &middot; {tot["bs"]} b. &middot; {tot["ds"]} p.</td>'
                 f'<td class="num">{tot["j"]} / {tot["r"]}</td><td></td><td></td></tr>')
    if tot_u21["n"]:   # v12.6.7 : ligne de total U21 séparée
        total_row += (f'<tr class="season-total"><td colspan="3">Total U21 ({tot_u21["n"]} saison{"s" if tot_u21["n"] > 1 else ""} en club U21)</td>'
                      f'<td class="num">{tot_u21["m"]}</td><td class="num">{tot_u21["b"]}</td><td class="num">{tot_u21["d"]}</td>'
                      f'<td>{tot_u21["ms"]} m. &middot; {tot_u21["bs"]} b. &middot; {tot_u21["ds"]} p.</td>'
                      f'<td class="num">{tot_u21["j"]} / {tot_u21["r"]}</td><td></td><td></td></tr>')
    return f"""
  <h2>Historique des Saisons</h2>
  <div class="card" style="overflow-x:auto">
    <table class="season-table"><tr><th>Saison</th><th class="num">Âge</th><th>Club</th><th class="num">Matchs</th>
    <th class="num">Buts</th><th class="num">Passes D.</th><th>Sélection</th><th class="num">Cartons J / R</th>
    <th class="num">Note</th><th>Titres &amp; distinctions</th></tr>{"".join(rows)}{total_row}</table>
  </div>
  <div class="match-note">Matchs, buts et passes en club ; la colonne Sélection détaille matchs (m.), buts (b.) et
  passes décisives (p.) avec la sélection nationale.</div>
"""


# v13.9.0 : section « Détail des saisons » (onglet Palmarès) : joueur du match, penaltys, matchs manqués et buts / passes / matchs par
#           compétition, en club puis en sélection A (cf. season_extras.py). « ? » = pas de composition ni de fiche de match suivie pour
#           l'équipe cette saison-là : la donnée n'existe pas (ce n'est pas un 0). Les saisons d'avant la 13.9.0 n'apparaissent pas.
def _season_extras_cells(h, suffix):
    motm = h.get(f"joueur_du_match{suffix}")
    pens = h.get(f"penaltys{suffix}")
    miss = h.get(f"matchs_manques{suffix}")
    comps = h.get(f"par_competition{suffix}") or {}
    unk = '<span class="muted">?</span>'
    motm_html = unk if motm is None else str(motm)
    pens_html = unk if pens is None else (f'{pens["marques"]} / {pens["tires"]}' if pens["tires"] else '<span class="muted">—</span>')
    if miss is None:
        miss_html = unk
    elif miss["total"]:
        miss_html = f'{miss["total"]} <span class="muted">({miss["blessure"]} bless. &middot; {miss["suspension"]} susp.)</span>'
    else:
        miss_html = "0"
    parts = []
    for comp, v in sorted(comps.items(), key=lambda t: (-(t[1].get("matchs") or 0), -(t[1].get("buts") or 0), t[0])):
        m = v.get("matchs")
        parts.append(f'<b>{_esc(comp)}</b> : {"?" if m is None else m} m. &middot; {v.get("buts", 0)} b. &middot; {v.get("passes", 0)} p.')
    comps_html = "<br/>".join(parts) if parts else '<span class="muted">—</span>'
    return motm_html, pens_html, miss_html, comps_html


def _player_season_extras_html(p):
    history = [h for h in (getattr(p, "season_history", None) or []) if "par_competition" in h]
    if not history:
        return ""
    rows = []
    for h in reversed(history):
        for suffix, label in (("", None), ("_selection", "Sélection")):
            if suffix and h.get("par_competition_selection") is None:
                continue   # pas retenu en sélection cette saison
            if not suffix and not h.get("par_competition") and h.get("joueur_du_match") is None:
                continue   # aucune donnée de club (libre, retraité, équipe sans journal de matchs)
            team = label or h.get("club") or "—"
            team_html = _esc(team) if label else (_club_link(team, depth=1) if team not in _NON_CLUB_NAMES and team != "Suspendu" else _esc(team))
            motm_html, pens_html, miss_html, comps_html = _season_extras_cells(h, suffix)
            rows.append(f'<tr><td>{_esc(h.get("saison") or "?")}</td><td>{team_html}</td><td class="num">{motm_html}</td>'
                        f'<td class="num">{pens_html}</td><td>{miss_html}</td><td>{comps_html}</td></tr>')
    if not rows:
        return ""
    tires, marques = season_extras.penalty_rate(p)
    pen_note = (f" En carrière (saisons suivies) : {marques} penalty{'s' if marques > 1 else ''} marqué{'s' if marques > 1 else ''} "
                f"sur {tires} tiré{'s' if tires > 1 else ''}." if tires else "")
    return f"""
  <h2>Détail des saisons</h2>
  <div class="card" style="overflow-x:auto">
    <table class="season-table"><tr><th>Saison</th><th>Équipe</th><th class="num">Joueur du match</th>
    <th class="num">Penaltys (marqués / tirés)</th><th>Matchs manqués</th><th>Par compétition</th></tr>{"".join(rows)}</table>
  </div>
  <div class="match-note">Penaltys pendant le match (hors séances de tirs au but). Par compétition : matchs joués (m.), buts (b.) et
  passes décisives (p.). « ? » : l'équipe n'a pas de composition ni de fiche de match suivie cette saison-là.{pen_note}</div>
"""


# v13.5.11 : section « Records de buts » de la fiche joueur (onglet Palmarès) : les buts les plus RAPIDES et les plus LOINTAINS du joueur qui
#            figurent dans un Top 5 all-time de club, de sélection A / U21 ou de compétition / championnat (rang 1 = record = badge).
#            Lu directement dans les registres du contexte (rien n'est stocké sur le joueur). Vide si le joueur n'en a aucun.
_GOAL_REC_SCOPES = (("competition", "Compétition"), ("nation", "Sélection"), ("u21", "Sélection U21"), ("club", "Club"))


def _player_goal_records_html(p, context):
    ctx = context or {}
    rows = []
    for kind, icon, label in (("far", far_goals.badge_icon(), "But le plus lointain"), ("fast", "⚡", "But le plus rapide")):
        for scope, scope_label in _GOAL_REC_SCOPES:
            for entry in ctx.get(f"{scope}_{kind}_goals") or []:
                for rang, b in enumerate(entry.buts[:5], start=1):
                    if b.get("joueur") != p.name:
                        continue
                    valeur = f"{b['distance']} m" if kind == "far" else f"{b['minute']}'"
                    detail = far_goals.type_label(b.get("type")) if kind == "far" else ""
                    terrain = _TERRAIN_LABELS.get(b.get("terrain"), b.get("terrain") or "")
                    rows.append((rang, 0 if kind == "far" else 1, scope_label, entry.nom, icon, label, valeur, detail, b, terrain))
                    break    # un seul but par joueur et par classement : son meilleur
    if not rows:
        return ""
    rows.sort(key=lambda r: (r[0], r[1], [x[1] for x in _GOAL_REC_SCOPES].index(r[2]), r[3]))
    trs = []
    for rang, _k, scope_label, nom, icon, label, valeur, detail, b, terrain in rows:
        trophee = " 🏆" if rang == 1 else ""
        trs.append(
            f"<tr><td>{rang}{trophee}</td><td>{icon} {label}</td><td>{_esc(scope_label)} — {_esc(nom)}</td>"
            f"<td><b>{_match_link(b.get('match_id'), valeur, 1, b.get('saison'))}</b>"
            + (f' <span class="muted">({_esc(detail)})</span>' if detail else "") + "</td>"
            f"<td>{_esc(b.get('equipe') or '')} — {_esc(b.get('adversaire') or '—')} ({terrain})</td>"
            f"<td>{_esc(b.get('competition') or '')} — {_esc(b.get('saison') or '')}</td></tr>")
    return ('<h2>Records de buts</h2>'
            '<div class="muted" style="margin:-6px 0 8px">Buts les plus rapides et les plus lointains de l\'histoire (Top 5) : club, sélection, compétition. '
            "Le rang 1 est le record en cours.</div>"
            '<div class="card"><table><thead><tr><th>Rang</th><th>Record</th><th>Classement</th><th>But</th><th>Match</th><th>Compétition</th>'
            "</tr></thead><tbody>" + "".join(trs) + "</tbody></table></div>")


def _player_palmares_page_html(p, season_label, context, back_href, legend_players=None):
    """v11.3.6 : page « Palmarès » (player_palmares/<slug>.html) : distinctions
    individuelles, palmarès collectif, rangs et records historiques, historique des saisons."""
    # v11.4.1 : « Saison X » remplacé par « Joueur retraité » pour un retraité (rien de la saison en cours)
    _suffix = _player_page_suffix(p, season_label)
    _ret = _is_retired(p)
    subtitle = f"Palmarès — {_suffix}"
    awards = _player_awards_html(p, _ret).replace("<h2>Distinctions</h2>", "<h2>Distinctions individuelles</h2>")
    trophies = _player_trophies_html(p, _ret).replace("<h2>Palmarès (toute la carrière)</h2>",
                                                      "<h2>Palmarès collectif (titres gagnés)</h2>")
    body = (awards + trophies + _player_rankings_html(p, season_label, legend_players, _ret)
            + _player_goal_records_html(p, context)   # v13.5.11 : records de buts (plus rapides / plus lointains)
            + _player_season_history_html(p)
            + _player_season_extras_html(p))   # v13.9.0
    # v11.3.6 : pas de bandeau de badges en haut de page (les badges sont dans la section Rangs et Records)
    return _player_shell_html(p, season_label, back_href, "player_palmares", subtitle, body,
                              f"{p.name} — Palmarès — {_suffix}")


# v11.3.6 : enregistrement de l'onglet (routage LazySite + écriture statique : cf. _PLAYER_EXTRA_PAGES)
_PLAYER_EXTRA_PAGES["player_palmares"] = _player_palmares_page_html


# v11.3.7 : ---------------------------------------------------------------
# Onglet 5 « Transferts » de la fiche joueur
# ---------------------------------------------------------------------------
# v11.3.7 : une seule chronologie qui fusionne
#   - Player.transfer_history : transferts payants, libres, départs, résiliations ;
#   - context["reserve_team_history"] : MOUVEMENTS INTERNES entre les équipes d'un même
#     club (promotion réserve -> équipe première, relégation inverse, formation d'un
#     jeune dans l'équipe B, cf. reserve_teams.run) -- ils ne passent pas par
#     transfer_history (aucun flux financier), d'où cette seconde source.
# Le « coach qui l'a fait venir » est le coach du club d'arrivée :
#   - exact pour les transferts enregistrés depuis la 11.3.7 (clé "coach", cf. match.transfert) ;
#   - déduit (affiché « ≈ ») pour les anciens transferts et les mouvements internes, à partir de
#     Coach.season_history : coach de l'équipe d'arrivée la saison suivante, sinon la même saison.
_TF_INTERNAL_LABELS = {
    "promotion": ("Promotion interne", "badge-promoted", "Équipe B → équipe A"),
    "relegation": ("Relégation interne", "badge-relegated", "Équipe A → équipe B"),
    "jeune": ("Formé au club", "badge-finalist", "Intègre l'équipe B"),
}


def _tf_year(label):
    """v11.3.7 : '2031/2032' -> 2031 (-1 si illisible : trié en premier)."""
    m = re.match(r"\s*(\d{4})", str(label or ""))
    return int(m.group(1)) if m else -1


def _tf_next_season(label):
    """v11.3.7 : '2031/2032' -> '2032/2033' (None si illisible)."""
    y = _tf_year(label)
    return f"{y + 1}/{y + 2}" if y >= 0 else None


_TF_COACH_CACHE = {"ctx": None, "by_team_season": {}, "current": {}}


def _tf_coach_index(context):
    """v11.3.7 : ({(équipe, saison): nom du coach}, {équipe: coach actuel}), construit une
    seule fois par contexte de saison à partir de Coach.season_history."""
    cache = _TF_COACH_CACHE
    if cache["ctx"] is context:
        return cache["by_team_season"], cache["current"]
    by_ts, current = {}, {}
    coaches = list((context or {}).get("coach_list") or []) + list((context or {}).get("coach_list_pre_mercato") or [])
    for c in coaches:
        for h in getattr(c, "season_history", None) or []:
            if (h.get("type") or "club") == "club" and h.get("equipe"):
                by_ts.setdefault((h["equipe"], h.get("saison")), c.name)
    for c in (context or {}).get("coach_list") or []:
        team = getattr(c, "club", None)
        if team and team not in _NON_CLUB_NAMES:
            current.setdefault(team, c.name)
    cache["ctx"], cache["by_team_season"], cache["current"] = context, by_ts, current
    return by_ts, current


def _tf_coach_for(team, season, context, recorded=None):
    """v11.3.7 : (nom du coach, estimé ?) de `team` pour un mouvement de la saison `season`."""
    if recorded:
        return recorded, False
    if not team or team in _NON_CLUB_NAMES:
        return None, False
    by_ts, current = _tf_coach_index(context)
    for s in (_tf_next_season(season), season):
        if s and (team, s) in by_ts:
            return by_ts[(team, s)], True
    if season == (context or {}).get("season_label") and team in current:
        return current[team], True
    return None, False


def _player_transfer_events(p, context):
    """v11.3.7 : chronologie complète (du plus ancien au plus récent) des mouvements de
    club du joueur : transferts (transfer_history) + mouvements internes A/B.
    Dans une même saison, les mouvements internes viennent d'abord (reserve_teams.run
    s'exécute en tout premier dans le mercato, cf. run_simulation.py)."""
    events = []
    for i, t in enumerate(getattr(p, "transfer_history", None) or []):
        events.append({"kind": "transfert", "season": t.get("saison") or "", "order": (_tf_year(t.get("saison")), 1, i), "t": t})
    # v12.3.1 : prêts (Player.loan_history) : départ en prêt (fin du mercato, après les transferts) et retour de prêt
    # (tout début du mercato suivant, avant les mouvements internes) -- cf. loans.py
    for i, l in enumerate(getattr(p, "loan_history", None) or []):
        events.append({"kind": "pret", "season": l.get("saison") or "", "order": (_tf_year(l.get("saison")), 2, i), "l": l})
        # v12.3.2 : pas de ligne « retour » si l'option d'achat a été levée (le transfert définitif la remplace)
        if l.get("retour") and not l.get("achat"):
            events.append({"kind": "retour_pret", "season": l["retour"], "order": (_tf_year(l["retour"]), -1, i), "l": l})
    j = 0
    for e in (context or {}).get("reserve_team_history") or []:
        if e.get("type") in _TF_INTERNAL_LABELS and e.get("joueur") == p.name:
            events.append({"kind": e["type"], "season": e.get("season") or "", "order": (_tf_year(e.get("season")), 0, j), "e": e})
            j += 1
    events.sort(key=lambda ev: ev["order"])
    return events


def _tf_age_at(p, season, fallback=None):
    """v11.3.7 : âge du joueur lors d'une saison (ligne de season_history), sinon `fallback`."""
    for h in getattr(p, "season_history", None) or []:
        if h.get("saison") == season and h.get("age") is not None:
            return h["age"]
    return fallback


def _tf_team_cell(name):
    if not name:
        return '<span class="muted">—</span>'
    return _club_link(name, depth=1) if name not in _NON_CLUB_NAMES and name != "Suspendu" else name


def _tf_coach_cell(coach, estimated):
    if not coach:
        return '<span class="muted">—</span>'
    link = _coach_link(coach, depth=1)
    if estimated:
        return (f'{link} <span class="tf-coach-est" title="Coach déduit de l\'historique des entraîneurs '
                f'(non enregistré au moment du transfert)">≈</span>')
    return link


def _player_transfer_rows(p, context):
    """v11.3.7 : lignes normalisées de l'onglet (une par mouvement), du plus récent au plus ancien."""
    rows = []
    for ev in reversed(_player_transfer_events(p, context)):
        if ev["kind"] == "transfert":
            t = ev["t"]
            coach, est = _tf_coach_for(t.get("vers"), ev["season"], context, t.get("coach"))
            rows.append({
                "season": ev["season"], "internal": False, "label": t.get("type") or "Transfert",
                "badge": "badge-relegated" if t.get("vers") in _NON_CLUB_NAMES else "badge-promoted",
                "de": t.get("de"), "vers": t.get("vers"), "t": t, "age": t.get("age"),
                "reason": _transfer_reason(t), "coach": coach, "estimated": est,
                "montant": t.get("montant") or 0,
            })
        elif ev["kind"] in ("pret", "retour_pret"):
            # v12.3.1 : prêt (gratuit, une saison) ou retour de prêt chez le club propriétaire
            l = ev["l"]
            if ev["kind"] == "pret":
                coach, est = _tf_coach_for(l.get("vers"), ev["season"], context)
                reason = _LOAN_MOTIF_LABELS.get(l.get("motif"), "Prêt")
                if l.get("groupe"):   # v12.3.4 : prêt entre clubs d'un même groupe de football
                    reason += f" · même groupe ({l['groupe']})"
                # v12.3.2 : option d'achat (prix de la clause, levée ou non)
                # v12.3.5 : prêt SANS option d'achat (clause None) ou option au prix du potentiel (espoir d'un petit club)
                if "clause" in l and l["clause"] is None:
                    reason += " · sans option d'achat"
                else:
                    _clause = l.get("clause") if l.get("clause") is not None else round((l.get("valeur") or 0) * 1.10, 2)
                    # v12.3.6 : + « potentiel partiel » (jeune prometteur) ; temps de jeu garanti (respecté / non respecté + indemnité)
                    # v12.3.7 : montants arrondis à 0.00
                    reason += (f" · option d'achat : {_fmt_money2(_clause)} M€" + (" (prix du potentiel)" if l.get("clause_type") == "potentiel"
                                                                        else " (prix majoré selon le potentiel)" if l.get("clause_type") == "potentiel_partiel" else "")
                               + (" (levée)" if l.get("achat") else ""))
                if l.get("garantie"):   # v12.3.6
                    reason += " · temps de jeu garanti"
                    if l.get("garantie_respectee") is True:
                        reason += " (tenu)"
                    elif l.get("garantie_respectee") is False:
                        reason += f" (non tenu : indemnité {_fmt_money2(l.get('indemnite') or 0)} M€)"   # v12.3.7
                label = "Prêt (en cours)" if not l.get("retour") else "Prêt"
                de, vers, age = l.get("de"), l.get("vers"), l.get("age")
            else:
                coach, est = None, False
                reason = "Fin du prêt"
                if l.get("matchs") is not None:
                    reason += f" : {l['matchs']} match(s), {l.get('buts') or 0} but(s)"
                label, de, vers, age = "Retour de prêt", l.get("vers"), l.get("de"), None
            rows.append({
                "season": ev["season"], "internal": False, "loan": True, "label": label, "badge": "badge-semi",
                "de": de, "vers": vers, "t": None,
                "age": age if age is not None else _tf_age_at(p, ev["season"]), "reason": reason,
                "coach": coach, "estimated": est, "montant": 0,
            })
        else:
            e = ev["e"]
            label, badge, sub = _TF_INTERNAL_LABELS[ev["kind"]]
            coach, est = _tf_coach_for(e.get("vers"), ev["season"], context)
            motif = e.get("motif") or ""
            reason = (motif[:1].upper() + motif[1:]) if motif else sub
            if e.get("poste"):
                reason += f" ({e['poste']})"
            rows.append({
                "season": ev["season"], "internal": True, "label": label, "badge": badge,
                "de": e.get("de"), "vers": e.get("vers"), "t": None,
                "age": _tf_age_at(p, ev["season"]), "reason": reason, "coach": coach,
                "estimated": est, "montant": 0,
            })
    return rows


def _player_transfer_summary_html(p, rows):
    """v11.3.7 : cartes de synthèse (transferts, montants, clubs, mouvements internes, coachs)."""
    loan_rows = [r for r in rows if r.get("loan")]   # v12.3.1 : prêts à part (ni transferts ni mouvements internes)
    real = [r for r in rows if not r["internal"] and not r.get("loan")]   # v12.3.1 : hors prêts
    paid = [r for r in real if r["montant"]]
    internal = [r for r in rows if r["internal"]]
    teams = []
    for r in reversed(rows):
        for name in (r["de"], r["vers"]):
            if name and name not in _NON_CLUB_NAMES and name != "Suspendu" and name not in teams:
                teams.append(name)
    coaches = {r["coach"] for r in rows if r["coach"] and r["vers"] not in _NON_CLUB_NAMES}
    total = sum(r["montant"] for r in paid)
    cards = [
        _player_career_card_html("Transferts", len(real), f"{len(paid)} payant{'s' if len(paid) > 1 else ''}"),
        _player_career_card_html("Montant cumulé", f"{total:g}&nbsp;M€" if total else "—", "transferts payants"),
    ]
    if paid:
        best = max(paid, key=lambda r: r["montant"])
        cards.append(_player_career_card_html("Plus gros transfert", f"{best['montant']:g}&nbsp;M€",
                                              f"vers {best['vers']} ({best['season'] or '?'})"))
    cards.append(_player_career_card_html("Mouvements internes", len(internal), "réserve &harr; équipe première"))
    # v12.3.1 : carte « Prêts » (départs en prêt uniquement, les retours ne sont pas recomptés)
    _n_loans = sum(1 for r in loan_rows if r["label"] != "Retour de prêt")
    cards.append(_player_career_card_html("Prêts", _n_loans, "gratuits, une saison"))
    cards.append(_player_career_card_html("Équipes connues", len(teams)))
    cards.append(_player_career_card_html("Coachs recruteurs", len(coaches)))
    return f'<div class="player-stats">{"".join(cards)}</div>'


def _player_transfer_path_html(p, rows):
    """v11.3.7 : parcours chronologique des équipes (A -> B -> C), mouvements internes inclus."""
    path, kinds = [], []
    for r in reversed(rows):
        for name in (r["de"], r["vers"]):
            if name and (not path or path[-1] != name):
                path.append(name)
                kinds.append(r["internal"] and name == r["vers"])
    if len(path) < 2:
        return ""
    chips = '<span class="tf-sep">&rarr;</span>'.join(_tf_team_cell(n) for n in path)
    return f'<h3>Parcours</h3><div class="card tf-path">{chips}</div>'


def _player_transfer_table_html(rows):
    """v11.3.7 : tableau détaillé de tous les mouvements (plus récent d'abord)."""
    body = []
    for r in rows:
        t = r["t"]
        # v12.3.1 : prêt -> prix « prêt gratuit »
        if r.get("loan"):
            price = '<span class="muted">prêt gratuit</span>'
        elif r["internal"]:
            price = '<span class="muted">interne</span>'
        elif t is not None:
            price = _transfer_price_cell({"montant": r["montant"], "valeur": t.get("valeur"), "commission": t.get("commission") or 0})
        else:
            price = "—"
        age = f'{r["age"]}&nbsp;ans' if r["age"] is not None else '<span class="muted">—</span>'
        # v12.3.1 : prêts surlignés comme les mouvements internes
        body.append(
            f'<tr class="{"tf-internal" if (r["internal"] or r.get("loan")) else ""}"><td>{r["season"] or "?"}</td>'
            f'<td><span class="badge {r["badge"]}">{r["label"]}</span></td>'
            f'<td>{_tf_team_cell(r["de"])}</td><td>{_tf_team_cell(r["vers"])}</td>'
            f'<td class="num">{price}</td><td class="num">{age}</td>'
            f'<td>{r["reason"]}</td><td>{_tf_coach_cell(r["coach"], r["estimated"])}</td></tr>')
    return ('<div class="card" style="overflow-x:auto"><table class="tf-table"><tr><th>Saison</th><th>Mouvement</th>'
            '<th>De</th><th>Vers</th><th class="num">Prix</th><th class="num">Âge</th><th>Motif</th>'
            '<th>Coach qui l\'a fait venir</th></tr>' + "".join(body) + '</table></div>')


def _player_transfer_coaches_html(rows):
    """v11.3.7 : récapitulatif « coach -> équipe(s) où il a fait venir le joueur »."""
    seen, lines = {}, []
    for r in reversed(rows):
        if not r["coach"] or r["vers"] in _NON_CLUB_NAMES or r["vers"] == "Suspendu":
            continue
        seen.setdefault((r["coach"], r["vers"]), []).append(r)
    for (coach, team), rs in seen.items():
        est = all(x["estimated"] for x in rs)
        seasons = ", ".join(x["season"] or "?" for x in rs)
        lines.append(f'<tr><td>{_tf_coach_cell(coach, est)}</td><td>{_tf_team_cell(team)}</td>'
                     f'<td>{seasons}</td><td class="num">{len(rs)}</td></tr>')
    if not lines:
        return ""
    return ('<h3>Coachs qui ont fait venir le joueur</h3><div class="card"><table class="tf-table"><tr><th>Coach</th>'
            '<th>Équipe</th><th>Saison(s)</th><th class="num">Arrivées</th></tr>' + "".join(lines) + '</table></div>')


def _player_transferts_page_html(p, season_label, context, back_href, legend_players=None):
    """v11.3.7 : page « Transferts » (player_transferts/<slug>.html) : historique détaillé des
    transferts du joueur, coach qui l'a fait venir, mouvements internes entre équipes d'un même club."""
    _suffix = _player_page_suffix(p, season_label)   # v11.4.1 : « Joueur retraité » pour un retraité
    subtitle = f"Transferts — {_suffix}"
    rows = _player_transfer_rows(p, context)
    if not rows:
        body = ('<h2>Historique des transferts</h2><div class="card">Aucun transfert ni mouvement interne enregistré '
                'pour ce joueur (les mouvements antérieurs au suivi détaillé restent visibles dans l\'onglet Palmarès, '
                'section Historique des Saisons).</div>')
    else:
        body = ("<h2>Historique des transferts</h2>" + _player_transfer_summary_html(p, rows)
                + _player_transfer_path_html(p, rows) + "<h3>Détail des mouvements</h3>"
                + _player_transfer_table_html(rows) + _player_transfer_coaches_html(rows)
                + '<div class="match-note">Les mouvements internes (lignes surlignées) sont les passages entre les équipes '
                  'd\'un même club : sans prix ni commission. « ≈ » : coach déduit de l\'historique des entraîneurs '
                  '(transfert antérieur à la 11.3.7 ou mouvement interne) ; sans symbole, le coach a été enregistré au moment '
                  'de la signature. '
                  'Les prêts (lignes surlignées, gratuits, une saison) n\'entrent ni dans le compteur de transferts ni dans les montants.</div>')   # v12.3.1
    return _player_shell_html(p, season_label, back_href, "player_transferts", subtitle, body,
                              f"{p.name} — Transferts — {_suffix}")  # v11.4.1


# v11.3.7 : enregistrement de l'onglet (routage LazySite + écriture statique : cf. _PLAYER_EXTRA_PAGES)
_PLAYER_EXTRA_PAGES["player_transferts"] = _player_transferts_page_html


# v11.3.8 : ---------------------------------------------------------------
# Onglet 6 « Négatif » de la fiche joueur
# ---------------------------------------------------------------------------
# v11.3.8 : historique ET suivi des blessures et des suspensions, lus sur
# Player.injury_history / suspension_history (une entrée par blessure / suspension,
# cf. match.Player.blessure / ban) et sur les compteurs de suivi du joueur :
#   - injury_matches_out / suspension_matches_out : matchs RESTANT à purger (statut actuel) ;
#   - injury_fragility / suspension_fragility : fragilité physique / casier disciplinaire
#     cumulés (points de % ajoutés au risque du tirage suivant).
# Anciennes entrées : durée en mois (duree_mois) ou en ans (duree_ans) au lieu de duree_matchs ;
# elles sont affichées telles quelles et exclues des totaux de matchs manqués.
_NEG_TIER_BADGES = {"légère": "badge-semi", "moyenne": "badge-finalist",
                    "grave": "badge-relegated", "très grave": "badge-relegated"}
_NEG_TIER_ORDER = {"légère": 0, "moyenne": 1, "grave": 2, "très grave": 3}
_NEG_DASH = '<span class="muted">—</span>'   # v11.3.8 : tiret discret (évite les antislashs dans les f-strings)


def _neg_matches(e):
    """v11.3.8 : matchs manqués d'une entrée (None si l'ancienne unité n'est pas en matchs)."""
    v = e.get("duree_matchs")
    return v if isinstance(v, (int, float)) else None


# v13.5.15 : cellule « match » d'une blessure / d'un carton et liste des matchs manqués (liens vers les fiches de match et le calendrier)
def _neg_opp_link(b, depth=1):
    adv = b.get("adv") or "?"
    return _nation_link(adv, depth) if b.get("scope") == "nation" else _club_link(adv, depth)


def _neg_match_line(b, depth=1, with_minute=False):
    """« sam. 15 août 2026 · Championnat — J3 · vs Lyon (2 - 1) [· 34'] » ; le score mène à la fiche du match."""
    bits = [calendar_season.fmt_date(b.get("d")) if b.get("d") else "date ?", _esc(_cal_comp_label({"competition": b.get("comp"), "tour": b.get("tour")})),
            f'{"à" if b.get("terrain") == "exterieur" else "vs"} {_neg_opp_link(b, depth)} '
            f'({_match_link(b.get("id"), str(b.get("sc", "")).replace("-", " - "), depth, b.get("saison"))})']
    if with_minute and b.get("minute") is not None:
        bits.append(f"{b['minute']}'")
    return " &middot; ".join(bits)


def _neg_calendar_href(e, b, depth=1):
    """Lien vers la ligne du match dans l'onglet Calendrier du club de l'entrée (saison du match)."""
    club = e.get("club")
    if e.get("scope") == "nation" or not club or club in _NON_CLUB_NAMES or club == "Suspendu" or b.get("id") is None:
        return None
    saison = b.get("saison")
    active = _MATCH_ACTIVE.get("season")
    base = "../" * depth
    if saison and active and str(saison) != str(active):
        base += urllib.parse.quote(_season_folder_of(saison)) + "/"
    return f"{base}matchs/{_club_slug(club)}.html#m{b['id']}"


def _neg_match_cell(e):
    b = e.get("match")
    if not b:
        return _NEG_DASH
    cal = _neg_calendar_href(e, b)
    link = f' <a href="{cal}" title="Voir dans le calendrier du club">&#128197;</a>' if cal else ""
    return f'<div class="neg-match">{_neg_match_line(b, 1, True)}{link}</div>'


def _neg_missed_cell(e):
    ms = sorted(e.get("manques") or [], key=lambda b: (b.get("d") or "9999", b.get("id") or 0))
    if not ms:
        return _NEG_DASH
    items = ""
    for b in ms:
        cal = _neg_calendar_href(e, b)
        link = f' <a href="{cal}" title="Voir dans le calendrier du club">&#128197;</a>' if cal else ""
        items += f"<li>{_neg_match_line(b, 1)}{link}</li>"
    return f'<details><summary>{len(ms)}&nbsp;match{"s" if len(ms) > 1 else ""}</summary><ul>{items}</ul></details>'


def _neg_duration_text(e):
    """v11.3.8 : durée affichée (matchs ; anciennes unités conservées)."""
    if e.get("duree_matchs") is not None:
        _fin = " <small class=\"muted\">(fin de saison)</small>" if e.get("fin_saison") else ""   # v13.5.15
        return f'{e["duree_matchs"]}&nbsp;match{"s" if e["duree_matchs"] > 1 else ""}{_fin}'
    if e.get("duree_mois") is not None:
        return f'{e["duree_mois"]}&nbsp;mois'
    if e.get("duree_ans") is not None:
        return f'{e["duree_ans"]}&nbsp;an{"s" if e["duree_ans"] > 1 else ""}'
    return "?"


def _neg_tier_badge(tier):
    return f'<span class="badge {_NEG_TIER_BADGES.get(tier, "badge-semi")}">{tier or "?"}</span>'


def _neg_status_html(p, remaining, kind):
    """v11.3.8 : statut ACTUEL (reliquat de matchs à purger) d'une blessure / suspension."""
    # v11.4.1 : un retraité n'a pas de statut « actuel » (ni blessé ni suspendu) : on n'affiche plus de carte
    if getattr(p, "club", None) == "Retraite":
        return ""
    remaining = round(remaining or 0)
    if remaining > 0:
        what = "Actuellement blessé" if kind == "injury" else "Actuellement suspendu"
        return (f'<div class="card neg-status out"><strong>{what}</strong> : encore {remaining} match'
                f'{"s" if remaining > 1 else ""} à purger (reliquat reporté sur la saison suivante).</div>')
    what = "Aucune blessure en cours" if kind == "injury" else "Aucune suspension en cours"
    return f'<div class="card neg-status ok">{what} : le joueur est disponible.</div>'


def _neg_breakdown_html(entries, key, title, label):
    """v11.3.8 : répartition par `key` (zone, gravité, motif...) : nombre et matchs manqués."""
    groups = {}
    for e in entries:
        g = groups.setdefault(e.get(key) or "?", {"n": 0, "m": 0})
        g["n"] += 1
        g["m"] += _neg_matches(e) or 0
    if not groups:
        return ""
    order = sorted(groups.items(), key=lambda kv: (-kv[1]["n"], -kv[1]["m"], kv[0]))
    if key == "gravite":
        order = sorted(groups.items(), key=lambda kv: -_NEG_TIER_ORDER.get(kv[0], -1))
    rows = "".join(
        f'<tr><td>{_neg_tier_badge(k) if key == "gravite" else k}</td><td class="num">{v["n"]}</td>'
        f'<td class="num">{v["m"]}</td></tr>' for k, v in order)
    return (f'<div><h3>{title}</h3><div class="card"><table class="neg-table"><tr><th>{label}</th>'
            f'<th class="num">Nombre</th><th class="num">Matchs manqués</th></tr>{rows}</table></div></div>')


def _neg_summary_cards(entries, fragility, frag_label, unit_one, unit_many, retired=False):  # v11.4.1 : + retired
    """v11.3.8 : cartes de synthèse communes aux blessures et aux suspensions."""
    total_m = sum(_neg_matches(e) or 0 for e in entries)
    chroniques = sum(1 for e in entries if e.get("chronique"))
    longest = max(entries, key=lambda e: _neg_matches(e) or 0)
    lm = _neg_matches(longest)
    detail = longest.get("type") or longest.get("motif") or ""
    cards = [
        _player_career_card_html(unit_many.capitalize(), len(entries),
                                 f"{round(len(entries) / max(1, len({e.get('saison') for e in entries})), 1):g} par saison concernée"),
        _player_career_card_html("Matchs manqués", total_m, "cumul de carrière"),
        _player_career_card_html("Plus longue", f"{lm}&nbsp;m." if lm is not None else "—",
                                 f"{detail} ({longest.get('saison') or '?'})" if detail else (longest.get('saison') or "")),
        _player_career_card_html("Séquelles durables" if frag_label == "Fragilité physique" else "Casier alourdi",
                                 chroniques, f"sur {len(entries)} {unit_one if len(entries) == 1 else unit_many}"),
        _player_career_card_html(frag_label, f"+{fragility:g}&nbsp;%" if fragility else "0&nbsp;%",
                                 "niveau atteint en fin de carrière" if retired else "risque supplémentaire au prochain tirage"),  # v11.4.1
    ]
    return f'<div class="player-stats">{"".join(cards)}</div>'


def _player_injuries_section_html(p):
    """v11.3.8 : section « Blessures » : statut actuel, synthèse, répartitions, chronologie."""
    entries = list(getattr(p, "injury_history", None) or [])
    head = "<h2>Blessures</h2>" + _neg_status_html(p, getattr(p, "injury_matches_out", 0), "injury")
    if not entries:
        return head + '<div class="card">Aucune blessure enregistrée depuis la mise en place du suivi détaillé.</div>'
    rows = "".join(
        f'<tr><td>{i.get("saison") or "?"}</td><td class="num">{i.get("age", "—")}</td>'
        f'<td>{_club_link(i["club"], depth=1) if i.get("club") not in _NON_CLUB_NAMES and i.get("club") != "Suspendu" else (i.get("club") or "—")}</td>'
        f'<td>{i.get("type", "Blessure")}</td><td>{i.get("zone", "?")}</td><td>{_neg_tier_badge(i.get("gravite"))}</td>'
        f'<td class="num">{_neg_duration_text(i)}</td>'
        f'<td>{"Séquelle durable" if i.get("chronique") else _NEG_DASH}</td>'
        f'<td>{_neg_match_cell(i)}</td><td>{_neg_missed_cell(i)}</td></tr>'   # v13.5.15
        for i in reversed(entries))
    table = ('<h3>Chronologie des blessures</h3><div class="card" style="overflow-x:auto"><table class="neg-table">'
             '<tr><th>Saison</th><th class="num">Âge</th><th>Club</th><th>Type</th><th>Zone</th><th>Gravité</th>'
             f'<th class="num">Indisponibilité</th><th>Séquelle</th><th>Match de la blessure</th><th>Matchs manqués</th></tr>{rows}</table></div>')   # v13.5.15
    return (head + _neg_summary_cards(entries, getattr(p, "injury_fragility", 0) or 0, "Fragilité physique",
                                      "blessure", "blessures", _is_retired(p))  # v11.4.1
            + '<div class="neg-split">' + _neg_breakdown_html(entries, "zone", "Par zone du corps", "Zone")
            + _neg_breakdown_html(entries, "gravite", "Par gravité", "Gravité") + "</div>" + table)


def _player_suspensions_section_html(p):
    """v11.3.8 : section « Suspensions » : statut actuel, synthèse, répartitions, chronologie, cartons."""
    entries = list(getattr(p, "suspension_history", None) or [])
    cartons = (f'<div class="match-note">Cartons en club sur la carrière : '
               f'{getattr(p, "syelcard", 0) or 0} jaune(s) &middot; {getattr(p, "sredcard", 0) or 0} rouge(s).</div>')
    head = "<h2>Suspensions</h2>" + _neg_status_html(p, getattr(p, "suspension_matches_out", 0), "suspension")
    if not entries:
        return head + '<div class="card">Aucune suspension enregistrée depuis la mise en place du suivi détaillé.</div>' + cartons
    rows = "".join(
        f'<tr><td>{s.get("saison") or "?"}</td><td class="num">{s.get("age", "—")}</td>'
        f'<td>{_club_link(s["club"], depth=1) if s.get("club") not in _NON_CLUB_NAMES and s.get("club") != "Suspendu" else (s.get("club") or "—")}</td>'
        f'<td>{(s.get("motif") or "?")[:1].upper() + (s.get("motif") or "?")[1:]}</td><td>{_neg_tier_badge(s.get("gravite"))}</td>'
        f'<td class="num">{_neg_duration_text(s)}</td>'
        f'<td>{"Casier alourdi" if s.get("chronique") else _NEG_DASH}</td>'
        f'<td>{_neg_match_cell(s)}</td><td>{_neg_missed_cell(s)}</td></tr>'   # v13.5.15
        for s in reversed(entries))
    table = ('<h3>Chronologie des suspensions</h3><div class="card" style="overflow-x:auto"><table class="neg-table">'
             '<tr><th>Saison</th><th class="num">Âge</th><th>Club au moment des faits</th><th>Motif</th><th>Gravité</th>'
             f'<th class="num">Durée</th><th>Casier</th><th>Match du carton</th><th>Matchs manqués</th></tr>{rows}</table></div>')   # v13.5.15
    return (head + _neg_summary_cards(entries, getattr(p, "suspension_fragility", 0) or 0, "Casier disciplinaire",
                                      "suspension", "suspensions", _is_retired(p))  # v11.4.1
            + '<div class="neg-split">' + _neg_breakdown_html(entries, "motif", "Par motif", "Motif")
            + _neg_breakdown_html(entries, "gravite", "Par gravité", "Gravité") + "</div>" + table + cartons)


def _player_negative_seasons_html(p):
    """v11.3.8 : suivi saison par saison (blessures, suspensions, matchs manqués, cartons, matchs joués)."""
    inj = list(getattr(p, "injury_history", None) or [])
    sus = list(getattr(p, "suspension_history", None) or [])
    seasons = {e.get("saison") for e in inj + sus}
    if not seasons:
        return ""
    hist = {h.get("saison"): h for h in (getattr(p, "season_history", None) or [])}
    rows = []
    for s in sorted(seasons, key=lambda x: (_tf_year(x), str(x)), reverse=True):
        i_s = [e for e in inj if e.get("saison") == s]
        s_s = [e for e in sus if e.get("saison") == s]
        h = hist.get(s) or {}
        rows.append(
            f'<tr><td>{s or "?"}</td><td class="num">{len(i_s)}</td><td class="num">{sum(_neg_matches(e) or 0 for e in i_s)}</td>'
            f'<td class="num">{len(s_s)}</td><td class="num">{sum(_neg_matches(e) or 0 for e in s_s)}</td>'
            f'<td class="num">{h.get("cartons_jaunes", "—")} / {h.get("cartons_rouges", "—")}</td>'
            f'<td class="num">{h.get("matchs_joues", "—")}</td></tr>')
    return ('<h2>Suivi saison par saison</h2><div class="card" style="overflow-x:auto"><table class="neg-table">'
            '<tr><th>Saison</th><th class="num">Blessures</th><th class="num">Matchs manqués (bless.)</th>'
            '<th class="num">Suspensions</th><th class="num">Matchs manqués (susp.)</th>'
            '<th class="num">Cartons J / R</th><th class="num">Matchs joués (club)</th></tr>' + "".join(rows)
            + '</table></div><div class="match-note">Seules les saisons avec au moins une blessure ou une suspension '
              'sont listées. Les matchs manqués s\'ajoutent au calendrier du club : une longue indisponibilité '
              'peut déborder sur la saison suivante.</div>')


def _player_negatif_page_html(p, season_label, context, back_href, legend_players=None):
    """v11.3.8 : page « Négatif » (player_negatif/<slug>.html) : historique et suivi des
    blessures et des suspensions du joueur."""
    _suffix = _player_page_suffix(p, season_label)   # v11.4.1 : « Joueur retraité » pour un retraité
    subtitle = f"Négatif — {_suffix}"
    body = (_player_injuries_section_html(p) + _player_suspensions_section_html(p)
            + _player_negative_seasons_html(p))
    return _player_shell_html(p, season_label, back_href, "player_negatif", subtitle, body,
                              f"{p.name} — Négatif — {_suffix}")  # v11.4.1


# v11.3.8 : enregistrement de l'onglet (routage LazySite + écriture statique : cf. _PLAYER_EXTRA_PAGES)
_PLAYER_EXTRA_PAGES["player_negatif"] = _player_negatif_page_html


# v13.3.0 : ---------------------------------------------------------------
# Onglet 9 « Relation » de la fiche joueur : RIVALITÉS ENTRE JOUEURS (cf. player_rivalries.py)
#   - bloc « Rivalité en cours » : le/les rival(aux) actuel(s) du joueur ;
#   - bloc « Rivalité passée » : rivalités terminées avec leur bilan (duels directs, trophées et distinctions de chacun
#     pendant la rivalité, vainqueur). Un joueur RETRAITÉ garde cet onglet : sa retraite a clôturé toutes ses rivalités.
# ---------------------------------------------------------------------------
# v13.3.0
def _rel_type_badge(view):
    css = "rel-poste" if view["type"] == "poste" else "rel-gen"
    return f'<span class="rel-badge {css}">{_esc(view["type_label"])}</span>'


# v13.3.0
def _rel_rival_line(info):
    """Poste, club (lien) et nation du rival, d'après la dernière photo enregistrée dans la rivalité."""
    bits = []
    if info.get("post"):
        bits.append(_esc(str(info["post"])))
    club = info.get("club")
    if club and club not in _NON_CLUB_NAMES:
        bits.append(_club_link(club, depth=1))
    if info.get("nat"):
        bits.append(_esc(str(info["nat"])))
    return " &middot; ".join(bits)


# v13.3.0
def _rel_honours_html(honours):
    """Liste groupée des trophées collectifs puis des distinctions individuelles (libellé ×n et saisons)."""
    if not honours:
        return '<div class="muted">Aucun trophée pendant la rivalité.</div>'
    groups = {}
    for h in honours:
        groups.setdefault((not h.get("collectif"), str(h.get("label") or h.get("kind"))), []).append(h.get("saison"))
    items = []
    for (indiv, label), seasons in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        n = f" &times;{len(seasons)}" if len(seasons) > 1 else ""
        saisons = ", ".join(str(x) for x in seasons if x)
        items.append(f'<li>{"&#9733; " if indiv else ""}{_esc(label)}{n} '
                     f'<span class="muted">({saisons})</span></li>')
    return "<ul>" + "".join(items) + "</ul>"


# v13.3.0
def _rel_current_card(v):
    since = v["since"] or "?"
    return (f'<div class="card rel-card"><div class="rel-head">'
            f'<span class="rel-name">{_player_link(v["rival"], depth=1)}</span>{_rel_type_badge(v)}</div>'
            f'<div class="rel-meta">{_rel_rival_line(v["rival_info"])}</div>'
            f'<div>Rivaux depuis {_esc(str(since))} ({v["seasons"]} saison(s)) &middot; '
            f'intensité {v["intensite"]:.0f}/100</div></div>')


# v13.3.0
def _rel_past_card(p, v):
    since, until = v["since"] or "?", v["until"] or "?"
    if v["winner"] == "moi":
        winner = f'<span class="rel-badge rel-win">Vainqueur : {_esc(p.name)}</span>'
    elif v["winner"] == "rival":
        winner = f'<span class="rel-badge rel-win">Vainqueur : {_esc(v["rival"])}</span>'
    else:
        winner = '<span class="rel-badge rel-draw">Égalité</span>'
    d = v["duels"]
    duels = (f'<div class="rel-duels"><strong>Duels directs : {d["total"]}</strong> '
             f'(victoires de son équipe : {d["win"]} &middot; nuls : {d["draw"]} &middot; défaites : {d["loss"]})</div>'
             if d["total"] else '<div class="rel-duels"><strong>Duels directs : 0</strong></div>')
    return (f'<div class="card rel-card"><div class="rel-head">'
            f'<span class="rel-name">{_player_link(v["rival"], depth=1)}</span>{_rel_type_badge(v)}{winner}</div>'
            f'<div class="rel-meta">{_esc(str(since))} &rarr; {_esc(str(until))} ({v["seasons"]} saison(s))'
            f' &middot; {_esc(v["motif_label"] or "Terminée")}<br>{_rel_rival_line(v["rival_info"])}</div>'
            f'{duels}'
            f'<div class="rel-cols">'
            f'<div><h4>{_esc(p.name)} &mdash; {v["my_pts"]} pt(s)</h4>{_rel_honours_html(v["mine"])}</div>'
            f'<div><h4>{_esc(v["rival"])} &mdash; {v["their_pts"]} pt(s)</h4>{_rel_honours_html(v["theirs"])}</div>'
            f'</div>'
            f'<div class="rel-summary">{_esc(v["summary"])}</div></div>')


# v13.3.0
def _player_relation_blocks_html(p):
    current = player_rivalries.current_of(p.name)
    past = player_rivalries.past_of(p.name)
    retired = _is_retired(p)
    if current:
        cur_html = "".join(_rel_current_card(v) for v in current)
    elif retired:
        cur_html = '<div class="card">Aucune rivalité en cours : le joueur a pris sa retraite.</div>'
    else:
        cur_html = '<div class="card">Aucune rivalité en cours.</div>'
    if past:
        past_html = "".join(_rel_past_card(p, v) for v in past)
    else:
        past_html = '<div class="card">Aucune rivalité terminée.</div>'
    return ("<h2>Rivalité en cours</h2>" + cur_html
            + "<h2>Rivalité passée</h2>" + past_html
            # v13.3.0 : note explicative retirée de l'onglet Relation
            )


# v13.3.0
def _player_relation_page_html(p, season_label, context, back_href, legend_players=None):
    """v13.3.0 : page « Relation » (player_relation/<slug>.html) : rivalités en cours et passées du joueur."""
    _suffix = _player_page_suffix(p, season_label)   # « Joueur retraité » pour un retraité
    subtitle = f"Relation — {_suffix}"
    return _player_shell_html(p, season_label, back_href, "player_relation", subtitle,
                              _player_relation_blocks_html(p), f"{p.name} — Relation — {_suffix}")


# v13.3.0 : enregistrement de l'onglet (routage LazySite + écriture statique : cf. _PLAYER_EXTRA_PAGES)
_PLAYER_EXTRA_PAGES["player_relation"] = _player_relation_page_html


# v13.3.1 : ---------------------------------------------------------------
# Onglet « Rivalités » du RÉSUMÉ DE SAISON : les rivalités entre joueurs les plus marquantes du moment (cf. player_rivalries.py)
#   - « Rivalités en cours » : classées par intensité (puis par valeur cumulée des deux joueurs) ;
#   - « Nouvelles rivalités » / « Rivalités terminées » de la saison (journal de player_rivalries) ;
#   - « Dernières rivalités terminées » : bilan et vainqueur.
# Tout est lu dans le registre RATTACHÉ à la saison affichée (player_rivalries.set_context), donc propre à chaque checkpoint.
# ---------------------------------------------------------------------------
RIVT_MAX_ACTIVE = 30   # v13.3.1 : nombre maximal de rivalités en cours listées
RIVT_MAX_PAST = 15     # v13.3.1 : nombre maximal de rivalités terminées listées


# v13.3.1
def _rivt_pts(honours):
    return sum(h.get("w", 0) for h in (honours or []))


# v13.3.1
def _rivt_player_cell(name, info, depth=0):
    """Nom (lien) + poste / club / nation d'après la dernière photo enregistrée dans la rivalité."""
    info = info or {}
    bits = []
    if info.get("post"):
        bits.append(_esc(str(info["post"])))
    club = info.get("club")
    if club and club not in _NON_CLUB_NAMES:
        bits.append(_club_link(club, depth=depth))
    if info.get("nat"):
        bits.append(_esc(str(info["nat"])))
    sub = f'<div class="rivt-sub">{" &middot; ".join(bits)}</div>' if bits else ""
    return f"<strong>{_player_link(name, depth=depth)}</strong>{sub}"


# v13.3.1
def _rivt_type_badge(type_):
    css = "rel-poste" if type_ == player_rivalries.TYPE_POSTE else "rel-gen"
    return f'<span class="rel-badge {css}">{_esc(player_rivalries.TYPE_LABELS.get(type_, str(type_)))}</span>'


# v13.3.1
def _rivt_sort_key(row):
    va = (row.get("info_a") or {}).get("valeur") or 0
    vb = (row.get("info_b") or {}).get("valeur") or 0
    return (-float(row.get("intensite") or 0), -(float(va) + float(vb)))


# v13.3.1
def _rivt_active_table_html(rows):
    body = []
    for i, r in enumerate(rows, 1):
        d = r.get("duels") or {"a": 0, "n": 0, "b": 0}
        pa, pb = _rivt_pts(r.get("honours_a")), _rivt_pts(r.get("honours_b"))
        ca = ' class="rivt-lead"' if pa > pb else ""
        cb = ' class="rivt-lead"' if pb > pa else ""
        inten = max(0.0, min(100.0, float(r.get("intensite") or 0)))
        body.append(
            f"<tr><td>{i}</td>"
            f"<td>{_rivt_player_cell(r['a'], r.get('info_a'))}</td>"
            f'<td class="rivt-vs">vs</td>'
            f"<td>{_rivt_player_cell(r['b'], r.get('info_b'))}</td>"
            f"<td>{_rivt_type_badge(r.get('type'))}</td>"
            f"<td>{_esc(str(r.get('since') or '?'))}<div class=\"rivt-sub\">{r.get('seasons', 0)} saison(s)</div></td>"
            f'<td><span class="rivt-bar"><span style="width:{inten:.0f}%"></span></span>{inten:.0f}</td>'
            f"<td>{d.get('a', 0)} &ndash; {d.get('n', 0)} &ndash; {d.get('b', 0)}</td>"
            f"<td><span{ca}>{pa}</span> &ndash; <span{cb}>{pb}</span></td></tr>")
    return (
        '<div class="card"><table class="rivt-table">'
        "<tr><th>#</th><th>Joueur</th><th></th><th>Joueur</th><th>Type</th><th>Depuis</th><th>Intensité</th>"
        '<th title="Duels directs : victoires du club (ou de la sélection) du 1er joueur – nuls – victoires de ceux du 2e">Duels</th>'
        '<th title="Points de palmarès (trophées et distinctions) gagnés par chacun depuis le début de la rivalité">Palmarès</th></tr>'
        + "".join(body) + "</table></div>")


# v13.3.1
def _rivt_event_list_html(events, rows_by_key, closed):
    items = []
    for e in events:
        key = (e["a"], e["b"], e["type"]) if e["a"] <= e["b"] else (e["b"], e["a"], e["type"])
        row = rows_by_key.get(key) or {}
        txt = f"{_player_link(e['a'])} &amp; {_player_link(e['b'])} {_rivt_type_badge(e['type'])}"
        if closed:
            motif = player_rivalries.MOTIF_LABELS.get(e.get("detail") or e.get("motif"))
            if motif:
                txt += f' <span class="muted">&mdash; {_esc(motif)}</span>'
        elif row.get("since"):
            txt += f' <span class="muted">&mdash; rivaux depuis {_esc(str(row["since"]))}</span>'
        items.append(f"<li>{txt}</li>")
    return '<div class="card"><ul>' + "".join(items) + "</ul></div>"


# v13.3.1
def _rivt_past_table_html(rows):
    body = []
    for r in rows:
        w = r.get("winner")
        if w == "a":
            win = f"Vainqueur : {_esc(r['a'].strip())}"
        elif w == "b":
            win = f"Vainqueur : {_esc(r['b'].strip())}"
        else:
            win = "Égalité"
        d = r.get("duels") or {"a": 0, "n": 0, "b": 0}
        body.append(
            f"<tr><td>{_rivt_player_cell(r['a'], r.get('info_a'))}</td>"
            f'<td class="rivt-vs">vs</td>'
            f"<td>{_rivt_player_cell(r['b'], r.get('info_b'))}</td>"
            f"<td>{_rivt_type_badge(r.get('type'))}</td>"
            f"<td>{_esc(str(r.get('since') or '?'))} &rarr; {_esc(str(r.get('until') or '?'))}</td>"
            f"<td>{d.get('a', 0)} &ndash; {d.get('n', 0)} &ndash; {d.get('b', 0)}</td>"
            f"<td>{_rivt_pts(r.get('honours_a'))} &ndash; {_rivt_pts(r.get('honours_b'))}</td>"
            f'<td><span class="rel-badge {"rel-win" if w in ("a", "b") else "rel-draw"}">{win}</span></td></tr>')
    return ('<div class="card"><table class="rivt-table">'
            "<tr><th>Joueur</th><th></th><th>Joueur</th><th>Type</th><th>Période</th><th>Duels</th><th>Palmarès</th><th>Bilan</th></tr>"
            + "".join(body) + "</table></div>")


# v13.3.1
# v13.5.3 : onglet « Meilleurs matchs » du résumé de saison (plus gros scores, matchs à buts, remontadas, derbys serrés, tirs au but)
def _season_best_matches_body_html(context):
    idx = _match_index(context)
    if not idx:
        return '<div class="card">Aucune fiche de match disponible pour cette saison.</div>'
    H = _match_helpers(context)
    ms = []
    for mid in idx["raw"]:
        m = match_sheet.get(idx, mid)
        if m is not None and (m["home"]["score"] + m["away"]["score"]) >= 0:
            ms.append(m)

    def _date(m):
        try:
            return H["fmt_date"](H["date_of"](m["id"])) or ""
        except Exception:
            return ""

    def _row(m, extra=""):
        h, a = m["home"], m["away"]
        pen = m.get("shootout")
        score = f'{h["score"]}–{a["score"]}' + (f' (tab {pen["home"]}–{pen["away"]})' if pen else "")
        return ("<tr><td>" + _esc(_date(m)) + "</td><td>" + _team_link(h["name"], 0) + " "
                + _match_link(m["id"], score, 0) + " " + _team_link(a["name"], 0) + "</td><td>"
                + _esc(H["comp_label"]({"competition": m["competition"], "tour": m.get("tour")})) + "</td><td>" + extra + "</td></tr>")

    def _table(title, rows, note=""):
        if not rows:
            return ""
        return (f"<h2>{title}</h2>" + (f'<div class="muted" style="margin:-6px 0 8px">{note}</div>' if note else "")
                + '<div class="card"><table><thead><tr><th>Date</th><th>Match</th><th>Compétition</th><th></th></tr></thead><tbody>'
                + "".join(rows) + "</tbody></table></div>")

    def _comeback(m):
        # plus grand déficit du vainqueur final (buts de l'une et l'autre équipe, dans l'ordre des minutes)
        h, a = m["home"]["score"], m["away"]["score"]
        if h == a:
            return 0
        win = 0 if h > a else 1
        worst = 0
        for g in sorted((g for side in (m["home"], m["away"]) for g in side["goals"]), key=lambda g: g["minute"]):
            run = g.get("running")
            if run:
                worst = max(worst, run[1 - win] - run[win])
        return worst

    big = sorted(ms, key=lambda m: (-abs(m["home"]["score"] - m["away"]["score"]), -(m["home"]["score"] + m["away"]["score"])))[:10]
    goals = sorted(ms, key=lambda m: -(m["home"]["score"] + m["away"]["score"]))[:10]
    comebacks = sorted((m for m in ms if _comeback(m) >= 2), key=lambda m: -_comeback(m))[:10]
    derbies = []
    for m in ms:
        a_, b_ = m["home"]["name"], m["away"]["name"]
        try:
            rs = [r for r in rivalries.rivalries_of(a_) if (r["adversaire"] or "").strip() == (b_ or "").strip()]
        except Exception:
            rs = []
        if rs and abs(m["home"]["score"] - m["away"]["score"]) <= 1:
            derbies.append(m)
    derbies = sorted(derbies, key=lambda m: -(m["home"]["score"] + m["away"]["score"]))[:10]
    shoot = [m for m in ms if m.get("shootout")][:10]

    # v13.5.11 : « Buts les plus rapides de la saison » et « Buts les plus lointains de la saison » (clubs, sélections A et U21 confondus),
    #            relus dans les mêmes fiches de match que les registres (mêmes minutes, mêmes distances que la timeline du match)
    def _goal_table(title, goals_list, value_fn, note=""):
        if not goals_list:
            return ""
        rows = []
        for rang, b in enumerate(goals_list, start=1):
            try:
                d = _esc(H["fmt_date"](H["date_of"](b["match_id"])) or "")
            except Exception:
                d = ""
            comp = _esc(H["comp_label"]({"competition": b["competition"], "tour": b.get("tour")}))
            rows.append(f"<tr><td>{rang}</td><td>{d}</td><td>{_player_link(b['joueur'], 0)}</td>"
                        f"<td>{_team_link(b['equipe'], 0)} — {_team_link(b['adversaire'], 0) if b.get('adversaire') else '—'}</td>"
                        f"<td>{comp}</td><td><b>{_match_link(b['match_id'], value_fn(b), 0)}</b></td></tr>")
        return (f"<h2>{title}</h2>" + (f'<div class="muted" style="margin:-6px 0 8px">{note}</div>' if note else "")
                + '<div class="card"><table><thead><tr><th>#</th><th>Date</th><th>Buteur</th><th>Match</th><th>Compétition</th>'
                  "<th></th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")

    try:
        _season_goal_list = far_goals.season_goals(idx)
        _fast_html = _goal_table("Buts les plus rapides de la saison", far_goals.season_fastest(_season_goal_list, 10),
                                 lambda b: f"{b['minute']}'", "Les buts les plus précoces de la saison, penaltys compris.")
        _far_html = _goal_table("Buts les plus lointains de la saison", far_goals.season_farthest(_season_goal_list, 10),
                                lambda b: f"{b['distance']} m" + (f" ({far_goals.type_label(b.get('type'))})" if far_goals.type_label(b.get("type")) else ""),
                                "Distance de tir, penaltys exclus (toujours 11 m).")
    except Exception as _goal_err:
        print(f"[v13.5.11 meilleurs matchs] buts de la saison ignorés : {_goal_err!r}")
        _fast_html = _far_html = ""
    parts = [
        _table("Plus gros scores", [_row(m, f'écart {abs(m["home"]["score"] - m["away"]["score"])}') for m in big]),
        _table("Matchs à buts", [_row(m, f'{m["home"]["score"] + m["away"]["score"]} buts') for m in goals]),
        _table("Remontadas", [_row(m, f'remonté de {_comeback(m)} buts') for m in comebacks],
               "Le vainqueur a été mené d'au moins deux buts."),
        _table("Derbys les plus disputés", [_row(m) for m in derbies], "Matchs entre rivaux séparés d'un but ou moins, les plus riches en buts d'abord."),
        _fast_html,   # v13.5.11
        _far_html,    # v13.5.11
        _table("Séances de tirs au but", [_row(m) for m in shoot]),
    ]
    return "".join(p for p in parts if p) or '<div class="card">Rien à signaler cette saison.</div>'


def _season_rivalries_body_html(season_label):
    """Corps de l'onglet « Rivalités » du résumé de saison (vide de rivalités -> message explicatif)."""
    state = player_rivalries._state()
    pairs = state.get("pairs") or {}
    actives = sorted((r for r in pairs.values() if r.get("actif")), key=_rivt_sort_key)
    closed = sorted((r for r in pairs.values() if not r.get("actif")),
                    key=lambda r: (str(r.get("until")), str(r.get("since"))), reverse=True)
    parts = []
    if actives:
        shown = actives[:RIVT_MAX_ACTIVE]
        n_poste = sum(1 for r in actives if r.get("type") == player_rivalries.TYPE_POSTE)
        n_gen = len(actives) - n_poste
        parts.append(f"<h2>Rivalités en cours ({len(actives)})</h2>")
        parts.append(f'<div class="muted" style="margin:-6px 0 10px;">{n_poste} de poste &middot; {n_gen} de génération'
                     + (f" &middot; les {len(shown)} plus intenses sont affichées" if len(shown) < len(actives) else "")
                     + "</div>")
        parts.append(_rivt_active_table_html(shown))
    else:
        parts.append('<div class="card">Aucune rivalité entre joueurs en cours pour le moment : une rivalité naît après plusieurs saisons '
                     "consécutives au même niveau (génération) ou dans deux clubs rivaux au même poste (poste).</div>")
    # Journal de la saison affichée (naissances / fins).
    log = [e for e in (state.get("log") or []) if e.get("season") == season_label]
    rows_by_key = {k: r for k, r in pairs.items()}
    births = [e for e in log if e.get("event") == "nait"]
    ends = [e for e in log if e.get("event") == "fin"]
    if births:
        parts.append(f"<h2>Nouvelles rivalités de la saison ({len(births)})</h2>")
        parts.append(_rivt_event_list_html(births, rows_by_key, closed=False))
    if ends:
        parts.append(f"<h2>Rivalités terminées cette saison ({len(ends)})</h2>")
        parts.append(_rivt_event_list_html(ends, rows_by_key, closed=True))
    if closed:
        parts.append("<h2>Dernières rivalités terminées</h2>")
        parts.append(_rivt_past_table_html(closed[:RIVT_MAX_PAST]))
    return "".join(parts)


# v11.3.12 : ---------------------------------------------------------------
# Onglet 7 « Rôle & Position » de la fiche joueur
# ---------------------------------------------------------------------------
# v11.3.12 : section 1 -- Brassard & Historique de Statut
#   - brassard actuel (club / sélection) + Player.captain_history (captaincy.py) ;
#   - statut dans l'équipe saison par saison (season_history["statut_club"/"statut_selection"],
#     posés par playing_time.assign_club_statuses) ;
#   - temps de jeu : titularisations et minutes issues des compositions de la 11.3.3
#     (season_history["titularisations"/"minutes_jouees"], recopiées en 11.3.11).
# v11.3.12 : section 2 -- Classement au poste & Profils proches (cf. _player_position_rank_html).
_ROLE_STATUS_BADGE = {4: "status-indiscutable", 3: "status-titulaire",
                      2: "status-remplacant", 1: "status-rotation", 0: "status-reserve"}  # v11.3.12


def _role_status_badge(status):  # v11.3.12
    """v11.3.12 : pastille de statut (None -> tiret discret)."""
    if status is None:
        return _NEG_DASH
    return (f'<span class="status-badge {_ROLE_STATUS_BADGE.get(status, "")}">'
            f'{playing_time.status_label(status)}</span>')


def _role_int(value):  # v11.3.12
    """v11.3.12 : entier avec espace insécable comme séparateur de milliers."""
    return f"{int(value):,}".replace(",", "&nbsp;")


def _role_armband_label(role):  # v11.3.12
    return {"C": "Capitaine", "VC": "Vice-capitaine"}.get(role, "Aucun")


# v11.7.0 : ---------------------------------------------------------------
# Numéros de maillot (cf. shirt_numbers.py)
# ---------------------------------------------------------------------------
def _number_cell(n):
    """v11.7.0 : contenu d'une cellule « N° » (« — » si le joueur n'a pas de numéro)."""
    return f"<strong>{n}</strong>" if n else "—"


def _player_number_badge_html(p):
    """v11.7.0 : petit repère à côté du nom (club « #10 », sélection « 🌍 7 »), vide sans numéro."""
    bits = []
    cn = getattr(p, "club_number", None)
    nn = getattr(p, "nat_number", None)
    if cn and getattr(p, "club", None) not in _NON_CLUB_NAMES:
        bits.append(f'<span title="Numéro en club">#{cn}</span>')
    if nn:
        bits.append(f'<span title="Numéro en sélection">🌍&nbsp;{nn}</span>')
    if not bits:
        return ""
    return ' <span style="font-size:0.55em;font-weight:600;opacity:.75;margin-left:8px;">' + " &nbsp;·&nbsp; ".join(bits) + "</span>"


def _player_numbers_html(p):
    """v11.7.0 : section « Numéros » -- numéro actuel en club / en sélection, numéro fétiche,
    ancienneté du numéro, puis historique saison par saison (Player.number_history)."""
    fav = getattr(p, "fav_number", None)
    cn = getattr(p, "club_number", None)
    nn = getattr(p, "nat_number", None)
    in_club = getattr(p, "club", None) not in _NON_CLUB_NAMES
    streak = getattr(p, "nat_number_streak", 0) or 0
    if fav is None:
        fav_text, fav_sub = "Aucun", "pas de numéro fétiche"
    else:
        wears = (cn == fav and in_club)
        fav_text, fav_sub = str(fav), ("il le porte" if wears else "ne le porte pas actuellement")
    cards = [
        _player_career_card_html("Numéro en club", cn if (cn and in_club) else "—", p.club if in_club else ""),
        _player_career_card_html("Numéro en sélection", nn if nn else "—",
                                 (getattr(p.nat, "nom", "") + (f" · {streak} rappel{'s' if streak > 1 else ''} d'affilée" if streak else "")) if nn else "non sélectionné"),
        _player_career_card_html("Numéro fétiche", fav_text, fav_sub),
        _player_career_card_html("Saisons avec ce numéro", shirt_numbers.seasons_with_current_club_number(p) or "—",
                                 "numéro de club actuel"),
    ]
    head = '<h2>Numéros</h2><div class="player-stats">' + "".join(cards) + "</div>"
    history = list(getattr(p, "number_history", None) or [])
    # v12.6.6 : numéros portés en SÉLECTION U21 (p.u21n_squad_log, un par compétition) ajoutés à l'historique des maillots
    _prev_u21 = None
    for e in getattr(p, "u21n_squad_log", None) or []:
        # v12.6.7 : motif comme les autres numéros (« Numéro fétiche », « Numéro de son poste »...), et non le nom de la compétition ;
        # « Numéro conservé » si le joueur garde le numéro de sa sélection U21 précédente
        _m = "fav" if (fav is not None and e.get("numero") == fav) else (e.get("motif") or "poste")
        if _prev_u21 is not None and _prev_u21 == e.get("numero") and _m != "fav":
            _m = "garde"
        _prev_u21 = e.get("numero")
        history.append({"saison": e.get("saison"), "equipe": e.get("equipe"), "numero": e.get("numero"), "motif": _m, "u21": True})
    # saisons en ordre chronologique (tri stable : à saison égale, club / sélection avant U21)
    history.sort(key=lambda h: str(h.get("saison") or ""))
    if not history:
        return head + '<div class="card">Aucun numéro attribué pour le moment.</div>'
    rows = []
    for h in reversed(history):
        team = h.get("equipe") or "—"
        if team.startswith(_SELECTION_PREFIX) or team.startswith("Sélection "):
            team_html = "Sélection " + _nation_link(team.split("Sélection ", 1)[1], depth=1)
        elif team in _NON_CLUB_NAMES or team == "—":
            team_html = team
        else:
            team_html = _club_link(team, depth=1)
        num = h.get("numero")
        is_fav = fav is not None and num == fav
        if h.get("u21"):   # v12.6.7 : ligne « sélection U21 » : juste le nom cliquable (fiche de la sélection U21), motif classique
            rows.append(f'<tr><td>{h.get("saison") or "?"}</td><td>{_team_link(team, depth=1)}</td>'
                        f'<td data-value="{num or 0}"><strong>{num}</strong>{" ⭐" if is_fav else ""}</td>'
                        f'<td>{shirt_numbers.motif_label(h.get("motif"))}</td></tr>')
            continue
        rows.append(f'<tr><td>{h.get("saison") or "?"}</td><td>{team_html}</td>'
                    f'<td data-value="{num or 0}"><strong>{num}</strong>{" ⭐" if is_fav else ""}</td>'
                    f'<td>{shirt_numbers.motif_label(h.get("motif"))}</td></tr>')
    table = ('<h3>Historique des numéros</h3><div class="card" style="overflow-x:auto"><table class="season-table">'
             '<tr><th>Saison</th><th>Équipe</th><th>N°</th><th>Détail</th></tr>' + "".join(rows) + '</table>'
             '<div class="award-meta">⭐ = numéro fétiche. En club, un joueur garde son numéro tant qu\'il reste ; il récupère son '
             'numéro fétiche quand il se libère. En sélection, les numéros sont réattribués chaque saison, avec continuité '
             'pour les joueurs rappelés d\'affilée.</div></div>')
    return head + table


def _player_armband_html(p):  # v11.3.12
    """v11.3.12 : « Brassard » -- brassard actuel (club / sélection), totaux et chronologie
    d'après Player.captain_history ({saison, club, role}, « Sélection <nation> » pour le brassard national)."""
    history = list(getattr(p, "captain_history", None) or [])
    n_cap = sum(1 for h in history if h.get("role") == "Capitaine")
    n_vice = sum(1 for h in history if h.get("role") == "Vice-capitaine")
    matchs = (getattr(p, "smatchs_capitanat", 0) or 0) + (getattr(p, "smatchs_capitanat_nat", 0) or 0)
    cards = [
        _player_career_card_html("Brassard en club", _role_armband_label(getattr(p, "captain_role", None)),
                                 p.club if p.club not in _NON_CLUB_NAMES else ""),
        _player_career_card_html("Brassard en sélection", _role_armband_label(getattr(p, "nat_captain_role", None)),
                                 getattr(p.nat, "nom", "")),
        _player_career_card_html("Saisons capitaine", n_cap, "club et sélection"),
        _player_career_card_html("Saisons vice-capitaine", n_vice, "club et sélection"),
        _player_career_card_html("Matchs avec le brassard", matchs, "carrière, estimation (cf. capitanat)"),
    ]
    head = '<h2>Brassard</h2><div class="player-stats">' + "".join(cards) + "</div>"
    if not history:
        return head + '<div class="card">Aucun brassard (capitaine ou vice-capitaine) porté depuis la mise en place du suivi.</div>'
    rows = []
    for h in reversed(history):
        team = h.get("club") or "—"
        if team.startswith(_SELECTION_PREFIX):
            team_html = "Sélection " + _nation_link(team[len(_SELECTION_PREFIX):], depth=1)
        elif team in _NON_CLUB_NAMES or team == "—":
            team_html = team
        else:
            team_html = _club_link(team, depth=1)
        badge = "🅲 Capitaine" if h.get("role") == "Capitaine" else "🆅🅲 Vice-capitaine"
        rows.append(f'<tr><td>{h.get("saison") or "?"}</td><td>{team_html}</td><td>{badge}</td></tr>')
    table = ('<h3>Historique du brassard</h3><div class="card" style="overflow-x:auto"><table class="season-table">'
             '<tr><th>Saison</th><th>Équipe</th><th>Rôle</th></tr>' + "".join(rows) + '</table></div>')
    return head + table


def _player_status_playtime_html(p):  # v11.3.12
    """v11.3.12 : « Historique de statut & temps de jeu » -- statut actuel, répartition des statuts,
    et tableau saison par saison (statut, matchs, titularisations, minutes, club puis sélection)."""
    hist = list(getattr(p, "season_history", None) or [])
    starts = sum(h.get("titularisations") or 0 for h in hist)
    mins = sum(h.get("minutes_jouees") or 0 for h in hist)
    starts_n = sum(h.get("titularisations_selection") or 0 for h in hist)
    mins_n = sum(h.get("minutes_selection") or 0 for h in hist)
    apps = sum((h.get("matchs_joues") or 0) for h in hist if h.get("titularisations") is not None)
    ratio = f"{round(100 * starts / apps)}&nbsp;%" if apps else "—"
    cards = [
        _player_career_card_html("Statut actuel (club)", _role_status_badge(getattr(p, "club_status", None)), p.club if p.club not in _NON_CLUB_NAMES else ""),
        _player_career_card_html("Statut actuel (sélection)", _role_status_badge(getattr(p, "nat_status", None)), getattr(p.nat, "nom", "")),
        _player_career_card_html("Titularisations (club)", _role_int(starts), "depuis les compositions"),
        _player_career_card_html("Minutes jouées (club)", _role_int(mins), "depuis les compositions"),
        _player_career_card_html("Taux de titularisation", ratio, "titularisations / matchs joués"),
        _player_career_card_html("Titularisations (sél.)", _role_int(starts_n), ""),
        _player_career_card_html("Minutes jouées (sél.)", _role_int(mins_n), ""),
    ]
    head = '<h2>Historique de statut &amp; temps de jeu</h2><div class="player-stats">' + "".join(cards) + "</div>"
    if not hist:
        return head + '<div class="card">Aucune saison jouée enregistrée pour ce joueur.</div>'
    # répartition des statuts de club (saisons où il est connu)
    counts = {}
    for h in hist:
        if h.get("statut_club") is not None:
            counts[h["statut_club"]] = counts.get(h["statut_club"], 0) + 1
    dist = ""
    if counts:
        dist = ('<div class="card">Répartition des statuts en club : '
                + " &nbsp;".join(f'{_role_status_badge(s)}&nbsp;×&nbsp;{counts[s]}' for s in sorted(counts, reverse=True))
                + "</div>")
    rows = []
    for h in reversed(hist):
        club = h.get("club")
        club_html = _club_link(club, depth=1) if club and club not in _NON_CLUB_NAMES and club != "Suspendu" else (club or "—")
        def _n(key):
            v = h.get(key)
            return _role_int(v) if v is not None else _NEG_DASH
        rows.append(
            f'<tr><td>{h.get("saison") or "?"}</td><td>{club_html}</td><td>{_role_status_badge(h.get("statut_club"))}</td>'
            f'<td class="num">{h.get("matchs_joues", "—")}</td><td class="num">{_n("titularisations")}</td>'
            f'<td class="num">{_n("minutes_jouees")}</td><td>{_role_status_badge(h.get("statut_selection"))}</td>'
            f'<td class="num">{_n("titularisations_selection")}</td><td class="num">{_n("minutes_selection")}</td></tr>')
    rows.append(
        f'<tr class="season-total"><td>Total</td><td></td><td></td><td class="num">{apps}</td><td class="num">{_role_int(starts)}</td>'
        f'<td class="num">{_role_int(mins)}</td><td></td><td class="num">{_role_int(starts_n)}</td><td class="num">{_role_int(mins_n)}</td></tr>')
    table = ('<h3>Saison par saison</h3><div class="card" style="overflow-x:auto"><table class="season-table">'
             '<tr><th>Saison</th><th>Club</th><th>Statut club</th><th class="num">Matchs</th><th class="num">Titul.</th>'
             '<th class="num">Minutes</th><th>Statut sél.</th><th class="num">Titul. sél.</th><th class="num">Min. sél.</th></tr>'
             + "".join(rows) + '</table></div>')
    note = ('<div class="match-note">Titularisations et minutes viennent des compositions match par match (onglet « Matchs ») ; '
            'les saisons antérieures au suivi des compositions, ou le statut avant la 11.3.12, apparaissent avec un tiret. '
            'Le total des matchs ne compte que les saisons où les compositions existent.</div>')
    return head + dist + table + note


# v11.3.12 : ---------------------------------------------------------------
# Section 2 de l'onglet « Rôle & Position » : Classement au poste & Profils proches
#   - rang du joueur parmi les joueurs ACTIFS de son poste (post.abrv), classé par note, valeur
#     marchande et buts de la saison (ex æquo : même rang, le meilleur des deux) ;
#   - profils proches : même poste, tranche d'âge ± _ROLE_AGE_WINDOW ans, classés par proximité
#     de note / valeur / buts (_ROLE_SIM_WEIGHTS).
# ---------------------------------------------------------------------------
_ROLE_AGE_WINDOW = 2     # v11.3.12 : tranche d'âge des profils proches (± ans)
_ROLE_SIMILAR_N = 6      # v11.3.12 : nombre de profils proches affichés
_ROLE_TOP_N = 5          # v11.3.12 : taille du « Top du poste » affiché
_ROLE_SIM_WEIGHTS = (("note", 0.5), ("valeur", 0.3), ("but", 0.2))  # v11.3.12 : poids de la proximité


def _role_is_active(q):  # v11.3.12
    """v11.3.12 : joueur actif (ni retraité, ni sans note) -- seuls ceux-là entrent dans les classements."""
    return getattr(q, "club", None) != "Retraite" and (getattr(q, "note", 0) or 0) > 0


def _role_position_pool(p, legend_players):  # v11.3.12
    """v11.3.12 : joueurs actifs du même poste que `p` (dédupliqués par nom, `p` inclus s'il est actif)."""
    abrv = p.post.abrv
    seen, pool = set(), []
    for q in list(legend_players or []) + [p]:
        if q.name in seen or not _role_is_active(q) or q.post.abrv != abrv:
            continue
        seen.add(q.name)
        pool.append(q)
    return pool


def _role_ordinal(n):  # v11.3.12
    return "1er" if n == 1 else f"{n}e"


def _role_rank(p, pool, attr):  # v11.3.12
    """v11.3.12 : rang (1 = meilleur) de `p` sur `attr` dans `pool` ; les ex æquo partagent le même rang."""
    mine = getattr(p, attr, 0) or 0
    return 1 + sum(1 for q in pool if q is not p and (getattr(q, attr, 0) or 0) > mine)


def _role_rank_card(label, rank, total, value_txt):  # v11.3.12
    top = max(1, round(100 * rank / total)) if total else 100
    return _player_career_card_html(label, _role_ordinal(rank), f"sur {total} · top {top}&nbsp;% · {value_txt}")


def _role_leaders_html(p, pool):  # v11.3.12
    """v11.3.12 : Top du poste par note (le joueur y est surligné ; ajouté en dernière ligne s'il est hors du top)."""
    ordered = sorted(pool, key=lambda q: (-(q.note or 0), -(q.valeur or 0), q.name))
    shown = ordered[:_ROLE_TOP_N]
    if p not in shown:
        shown = shown + [p]
    rows = []
    for q in shown:
        rank = _role_rank(q, pool, "note")
        style = ' style="background:#1c2028;font-weight:700"' if q is p else ""
        club = _club_link(q.club, depth=1) if q.club not in _NON_CLUB_NAMES else q.club
        rows.append(f'<tr{style}><td class="num">{rank}</td><td>{_player_link(q.name, depth=1)}</td><td>{club}</td>'
                    f'<td class="num">{q.age}</td><td class="num">{q.note}</td><td class="num">{q.valeur}&nbsp;M€</td>'
                    f'<td class="num">{getattr(q, "but", 0) or 0}</td></tr>')
    return (f'<h3>Top {p.post.nom} (par note)</h3><div class="card" style="overflow-x:auto"><table class="season-table">'
            '<tr><th class="num">Rang</th><th>Joueur</th><th>Club</th><th class="num">Âge</th><th class="num">Note</th>'
            '<th class="num">Valeur</th><th class="num">Buts</th></tr>' + "".join(rows) + '</table></div>')


def _player_position_rank_html(p, legend_players):  # v11.3.12
    """v11.3.12 : « Classement au poste » -- rang par note, valeur marchande et buts parmi les joueurs du poste."""
    head = f"<h2>Classement au poste ({p.post.nom})</h2>"
    if not _role_is_active(p):
        return head + '<div class="card">Joueur retraité (ou sans note cette saison) : pas de classement au poste.</div>'
    pool = _role_position_pool(p, legend_players)
    n = len(pool)
    cards = [
        _role_rank_card("Rang par note", _role_rank(p, pool, "note"), n, f"note {p.note}"),
        _role_rank_card("Rang par valeur marchande", _role_rank(p, pool, "valeur"), n, f"{p.valeur}&nbsp;M€"),
        _role_rank_card("Rang par buts", _role_rank(p, pool, "but"), n, f"{getattr(p, 'but', 0) or 0}&nbsp;but(s) cette saison"),
    ]
    note = (f'<div class="match-note">Le rang compare {p.name} aux {n} joueurs actifs du poste « {p.post.nom} » '
            '(retraités exclus) ; les ex æquo partagent le même rang. Les buts sont ceux de la saison en cours, '
            'la note et la valeur sont les valeurs actuelles.</div>')
    return head + '<div class="player-stats">' + "".join(cards) + "</div>" + _role_leaders_html(p, pool) + note


def _role_similar_profiles(p, pool):  # v11.3.12
    """v11.3.12 : [(joueur, similarité %)] -- même poste, âge à ± _ROLE_AGE_WINDOW ans, du plus proche au moins proche."""
    ranges = {}
    for attr, _w in _ROLE_SIM_WEIGHTS:
        vals = [getattr(q, attr, 0) or 0 for q in pool]
        ranges[attr] = max(1, max(vals) - min(vals)) if vals else 1
    out = []
    for q in pool:
        if q is p or abs((q.age or 0) - (p.age or 0)) > _ROLE_AGE_WINDOW:
            continue
        dist = sum(w * min(1.0, abs((getattr(q, a, 0) or 0) - (getattr(p, a, 0) or 0)) / ranges[a])
                   for a, w in _ROLE_SIM_WEIGHTS)
        out.append((q, round(100 * (1 - dist))))
    out.sort(key=lambda t: (-t[1], t[0].name))
    return out[:_ROLE_SIMILAR_N]


def _player_similar_profiles_html(p, legend_players):  # v11.3.12
    """v11.3.12 : « Profils proches » -- joueurs du même poste et de la même tranche d'âge."""
    head = "<h2>Profils proches</h2>"
    if not _role_is_active(p):
        return head + '<div class="card">Joueur retraité (ou sans note cette saison) : pas de profils proches.</div>'
    similar = _role_similar_profiles(p, _role_position_pool(p, legend_players))
    lo, hi = p.age - _ROLE_AGE_WINDOW, p.age + _ROLE_AGE_WINDOW
    if not similar:
        return head + f'<div class="card">Aucun autre {p.post.nom} actif de {lo} à {hi} ans.</div>'
    best, best_sim = similar[0]
    reco = (f'<div class="card">Profil le plus proche : {_player_link(best.name, depth=1)} '
            f'({best.club if best.club in _NON_CLUB_NAMES else _club_link(best.club, depth=1)}, {best.age} ans, '
            f'similarité {best_sim}&nbsp;%).</div>')
    rows = []
    for q, sim in similar:
        club = _club_link(q.club, depth=1) if q.club not in _NON_CLUB_NAMES else q.club
        rows.append(f'<tr><td>{_player_link(q.name, depth=1)}</td><td>{club}</td><td class="num">{q.age}</td>'
                    f'<td class="num">{q.note}</td><td class="num">{q.valeur}&nbsp;M€</td>'
                    f'<td class="num">{getattr(q, "but", 0) or 0}</td><td class="num">{sim}&nbsp;%</td></tr>')
    table = ('<div class="card" style="overflow-x:auto"><table class="season-table"><tr><th>Joueur</th><th>Club</th>'
             '<th class="num">Âge</th><th class="num">Note</th><th class="num">Valeur</th><th class="num">Buts</th>'
             '<th class="num">Similarité</th></tr>' + "".join(rows) + '</table></div>')
    note = (f'<div class="match-note">Même poste, âge de {lo} à {hi} ans. La similarité compare la note (50&nbsp;%), '
            'la valeur marchande (30&nbsp;%) et les buts de la saison (20&nbsp;%), relativement à l\'écart observé dans le poste.</div>')
    return head + reco + table + note


def _player_role_page_html(p, season_label, context, back_href, legend_players=None):  # v11.3.12
    """v11.3.12 : page « Rôle & Position » (player_role/<slug>.html)."""
    subtitle = f"Rôle &amp; Position — Saison {season_label}"
    # v11.3.12 : + section 2 (classement au poste, profils proches)
    body = (_player_armband_html(p) + _player_numbers_html(p) + _player_status_playtime_html(p)   # v11.7.0 : + _player_numbers_html
            # v12.6.6 : bloc « Sélection U21 » de l'onglet Rôle & Position supprimé (le numéro U21 est dans l'historique des maillots)
            + _player_position_rank_html(p, legend_players) + _player_similar_profiles_html(p, legend_players))
    return _player_shell_html(p, season_label, back_href, "player_role", subtitle, body,
                              f"{p.name} — Rôle & Position — Saison {season_label}")


# v11.3.12 : enregistrement de l'onglet (routage LazySite + écriture statique : cf. _PLAYER_EXTRA_PAGES)
_PLAYER_EXTRA_PAGES["player_role"] = _player_role_page_html


def _player_page_html(p, season_label, context, back_href, coaches_by_name=None, legend_players=None):  # 11.2.5 : + legend_players
    if getattr(p, "club", None) == "Retraite":
        return _retired_player_page_html(p, season_label, context, back_href, coaches_by_name, legend_players)
    # v11.3.0 : la fiche joueur passe en onglets ; cette fonction rend l'onglet « Aperçu ».
    # Les anciens blocs (stats carrière, trophées, historiques...) restent disponibles via
    # _player_career_stats_html, _player_trophies_html, _player_club_history_html... pour les futurs onglets.
    return _player_apercu_page_html(p, season_label, context, back_href, legend_players)


def _award_card(title, award, href=None):
    if not award:
        return ""
    # score_suffix/score_label : permet à un trophée (ex : Ballon d'Or) d'afficher
    # un score composite ("X pts") plutôt que la note brute ("X / 100") par défaut.
    score_suffix = award.get("score_suffix", "/ 100")
    is_coach = bool(award.get("is_coach"))
    if href:
        # Déjà un lien (vers la page de détail du trophée) : le nom du
        # lauréat reste en texte brut ici pour éviter un <a> imbriqué.
        inner = f"""
      <div class="award-title">{title}</div>
      <div class="award-name">{award['name']}</div>
      <div class="award-meta">{award['post']} {award['nat']} &middot; {award['club']}</div>
      <span class="award-note">{award['note']} {score_suffix}</span>
    """
        return f"""
        <a class="card card-link" href="{href}">
          <span class="click-hint">Voir le détail &rarr;</span>
          {inner}
        </a>
        """
    name_link = (_coach_link if is_coach else _player_link)(award['name'], depth=0)
    club_link = (_team_link if is_coach else _club_link)(award['club'], depth=0)
    inner = f"""
      <div class="award-title">{title}</div>
      <div class="award-name">{name_link}</div>
      <div class="award-meta">{award['post']} {award['nat']} &middot; {club_link}</div>
      <span class="award-note">{award['note']} {score_suffix}</span>
    """
    return f"""
    <div class="card">
      {inner}
    </div>
    """


def _award_ranking_rows(shortlist, link_fn=None):
    """`link_fn` : fonction de lien appliquée au nom (fiche joueur par
    défaut, fiche entraîneur pour le classement du Coach of the Year)."""
    link_fn = link_fn or _player_link
    rows = []
    for entry in shortlist or []:
        stat_bits = []
        if "buts" in entry:
            stat_bits.append(f"{entry['buts']} buts")
        if "passes" in entry:
            stat_bits.append(f"{entry['passes']} passes D.")
        # v13.7.0 : Soulier d'Or -- coefficient du championnat appliqué aux buts de championnat
        if "coef" in entry:
            stat_bits.append(f"coef. championnat x{entry['coef']:g}" + (f" ({_esc(str(entry['pays']))})" if entry.get("pays") else ""))
        stat_html = f"<br/><span class=\"award-meta\">{' &middot; '.join(stat_bits)}</span>" if stat_bits else ""
        # bo_points : présent uniquement sur la shortlist du Ballon d'Or (cf.
        # players.py::balon_dor), affiché à la place de la note brute.
        # coach_points : shortlist du Coach of the Year (cf. coaches.py).
        if "bo_points" in entry:
            score_html = f"{entry['bo_points']} pts"
        elif "coach_points" in entry:
            score_html = f"{entry['coach_points']} pts"
        elif "points" in entry:
            # 9.12 : Golden Boy / Yashin / Ballon d'Or Africain / UEFA Man
            # of the Year (score composite, cf. players._AWARD_PROFILES).
            score_html = f"{entry['points']} pts"
        else:
            score_html = f"{entry['note']} / 100"
        rows.append(
            f"<tr><td>{entry['rank']}</td><td>{link_fn(entry['name'], depth=1)}{stat_html}</td>"
            f"<td>{entry['post']}</td><td>{entry['nat']}</td>"
            f"<td>{_team_link(entry['club'], depth=1) if 'coach_points' in entry else _club_link(entry['club'], depth=1)}</td>"
            f"<td>{score_html}</td></tr>"
        )
    return "".join(rows)


# v13.3.0 : rivalités entre joueurs citées dans les pages de distinctions (Ballon d'Or, Golden Boy...)
def _award_rivalry_section_html(shortlist, top=5):
    """Section « Rivalité » : paires de joueurs du haut du classement liés par une rivalité (en cours ou passée), cf.
    player_rivalries.between_players. Vide s'il n'y en a aucune."""
    entries = [e for e in (shortlist or [])[:top] if e.get("name")]
    lines = []
    for i in range(len(entries)):
        for j in range(i + 1, len(entries)):
            a, b = entries[i], entries[j]
            for v in player_rivalries.between_players(a["name"], b["name"]):
                etat = "en cours" if v["actif"] else f"terminée ({_esc(v['motif_label'] or '')})"
                lines.append(
                    f"<li>{_player_link(a['name'], depth=1)} ({a['rank']}<sup>e</sup>) &amp; "
                    f"{_player_link(b['name'], depth=1)} ({b['rank']}<sup>e</sup>) : rivalité "
                    f"{_esc(v['type_label'].lower())} depuis {_esc(str(v['since']))}, {etat} &middot; "
                    f"duels directs {v['duels']['win']}&nbsp;V &ndash; {v['duels']['draw']}&nbsp;N &ndash; {v['duels']['loss']}&nbsp;D "
                    f"&middot; palmarès pendant la rivalité {v['my_pts']} pt(s) contre {v['their_pts']}</li>")
    if not lines:
        return ""
    return '<h2>Rivalité</h2><div class="card"><ul>' + "".join(lines) + "</ul></div>"


# v13.7.3 : TOP 3 DU PRIX PUSKAS -- une carte par but (joueur, description, type de but, distance, passeur, match) avec un bouton qui REJOUE L'ANIMATION du but (même
# animation que sur la fiche du match : match_sheet.goal_clip reprend le descripteur de la timeline) et un lien vers la fiche du match, ancré sur le but.
# Sans fiches de match (mode statique, match introuvable) : cartes sans animation ni lien. Renvoie (html, css).
_PUSKAS_MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}
_PUSKAS_TOP3_CSS = """
.pk-card{margin-bottom:14px}.pk-head{display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;font-size:16px}.pk-rank{font-size:22px}
.pk-meta{color:#9aa0ab;font-size:13px}.pk-card p{margin:8px 0}.pk-actions{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:10px}
.pk-card .ms-ev.pk-ev{display:inline-block;margin:0;padding:6px 14px;border-radius:8px;background:#232b44;color:#dfe6ff;border:1px solid #3a4560;font-size:13.5px;cursor:pointer}
.pk-card .ms-ev.pk-ev:hover,.pk-card .ms-ev.pk-ev.ms-on{background:#2c3656}
.ms-a-bar #ms-a-auto{display:none}.ms-a-bar label:not([style]){display:none}
"""


def _puskas_top3_html(top3, season_label, name_link):
    ctx = _MATCH_ACTIVE.get("ctx") if _MATCH_ACTIVE.get("on") else None
    H = _match_helpers(ctx) if ctx is not None else None
    index = _match_index() if H is not None else None
    cards, first_clip, any_clip = [], None, False
    for g in top3:
        mid = g.get("match_id")
        clip = None
        if H is not None and index is not None and mid is not None and match_sheet.has(index, mid):
            try:
                m = match_sheet.get(index, mid)
                minute = g.get("minute") if isinstance(g.get("minute"), int) else None
                clip = match_sheet.goal_clip(H, m, g["name"], minute) if m else None
            except Exception:
                clip = None
        if clip and first_clip is None:
            first_clip = clip
        if clip:
            # v13.7.3 : la fiche de match FINALE fait foi (les passeurs ne sont définitifs qu'après l'attribution du trophée) : type de but, distance, passeur, minute et
            # phrase du geste sont recalculés d'après le but animé, pour que le texte colle toujours à l'animation et à la timeline du match
            _ev = clip["ev"]
            _geste = puskas_text.geste(_ev["an"], _ev["d"], bool(_ev.get("hd")), _ev.get("a"), f"{mid}|{clip['minute']}|{g['name']}")
            _desc = g.get("description", "")
            if g.get("geste") and g["geste"] in _desc:
                _desc = _desc.replace(g["geste"], _geste)
            if g.get("minute") is not None and g.get("minute") != clip["minute"]:
                _desc = _desc.replace(f"À la {g['minute']}e minute", f"À la {clip['minute']}e minute")
            # lieu : le côté de la fiche (0 = domicile) fait foi, sauf terrain neutre (finales...)
            _lieu = g.get("lieu")
            if _lieu in ("Domicile", "Extérieur"):
                _lieu_new = "Domicile" if clip["side"] == 0 else "Extérieur"
                if _lieu_new != _lieu:
                    _txt = {"Domicile": "à domicile", "Extérieur": "à l'extérieur"}
                    _desc = _desc.replace(_txt[_lieu] + " face à", _txt[_lieu_new] + " face à", 1)
                    _lieu = _lieu_new
            g = dict(g, type=match_anim.ANIM_TYPES.get(_ev["an"], g.get("type")), distance=_ev["d"], passeur=_ev.get("a"), minute=clip["minute"], geste=_geste, description=_desc, lieu=_lieu)
        any_clip = any_clip or bool(clip)
        adv = g.get("adversaire")
        if clip:
            match_txt = f"{_esc(str(clip['home']))} {clip['score'][0]} – {clip['score'][1]} {_esc(str(clip['away']))}"
        else:
            match_txt = (f"{_esc(str(g.get('equipe')))} {_esc(str(g.get('score')))} " if g.get("equipe") and g.get("score") else "") + (_esc(str(adv)) if adv else "")
        rows = "".join(
            f"<tr><td>{label}</td><td>{value}</td></tr>"
            for label, value in [
                ("Compétition", _esc(str(g.get("competition"))) if g.get("competition") else None),
                ("Match", match_txt or None),
                ("Minute", f"{g.get('minute')}'" if g.get("minute") is not None else None),
                ("Type de but", _esc(str(g.get("type"))) if g.get("type") else None),
                ("Distance", f"{g.get('distance')} m" if g.get("distance") is not None else None),
                ("Passeur", name_link(g["passeur"], depth=1) if g.get("passeur") else None),
                ("Lieu", _esc(str(g.get("lieu"))) if g.get("lieu") else None),
            ]
            if value
        )
        actions = ""
        if clip:
            ev = _esc(json.dumps(clip["ev"], ensure_ascii=False, separators=(",", ":")))
            cx = _esc(json.dumps(dict(clip["ctx"], ht=clip["ht"], ft=clip["ft"]), ensure_ascii=False, separators=(",", ":")))
            actions += f'<div class="ms-ev pk-ev" data-ev="{ev}" data-ctx="{cx}" tabindex="0" role="button">▶ Voir l\'animation du but</div>'
        link = _match_link(mid, "📋 Voir la fiche du match", depth=1, saison=g.get("saison") or season_label)
        if link and link != "📋 Voir la fiche du match":
            if clip:   # lien ancré sur la ligne du but dans la timeline de la fiche
                link = re.sub(r'href="([^"]+)"', lambda mm: f'href="{mm.group(1)}#{clip["anchor"]}"', link, count=1)
            actions += link
        cards.append(
            f'<div class="card pk-card"><div class="pk-head"><span class="pk-rank">{_PUSKAS_MEDALS.get(g.get("rang"), "")}</span>'
            f'<b>{name_link(g["name"], depth=1)}</b><span class="pk-meta">{_esc(str(g.get("post", "")))} {_esc(str(g.get("nat", "")))} &middot; {_club_link(g["club"], depth=1)}</span></div>'
            f'<p>{g.get("description", "")}</p>{f"<table>{rows}</table>" if rows else ""}'
            f'{f"<div class=pk-actions>{actions}</div>" if actions else ""}</div>')
    panel = ""
    if first_clip:
        c = first_clip
        panel = match_anim.panel_html(c["ctx"]["mid"], c["home"], c["away"], xi=c["ctx"]["xi"], end=c["ctx"]["end"], so=None, ht=c["ht"], ft=c["ft"])
    html = f"<h2>Top 3 du Prix Puskas</h2>{panel}{''.join(cards)}"
    return html, (_PUSKAS_TOP3_CSS + match_anim.CSS if any_clip else _PUSKAS_TOP3_CSS)


def _award_detail_html(title, season_label, award, back_href):
    # is_coach : trophée d'entraîneur (Coach of the Year) — le lauréat est un
    # coach, pas un joueur : on pointe vers sa fiche entraîneur, et les
    # statistiques affichées sont fournies clé en main via "custom_stats"
    # (buts/passes n'ont évidemment aucun sens ici).
    is_coach = bool(award.get("is_coach"))
    name_link = _coach_link if is_coach else _player_link
    custom_stats = award.get("custom_stats")
    if custom_stats:
        stats_rows = "".join(
            f"<tr><td>{label}</td><td>{value}</td></tr>"
            for label, value in custom_stats if value is not None
        )
        stats = {}
    else:
        stats = award.get("season_stats") or {}
        stats_rows = "".join(
        f"<tr><td>{label}</td><td>{value}</td></tr>"
            for label, value in [
            ("Buts (saison)", stats.get("buts")),
            ("Passes décisives (saison)", stats.get("passes_decisives")),
            ("Clean sheets (saison)", stats.get("clean_sheets")),
            ("Cartons jaunes (saison)", stats.get("cartons_jaunes")),
            ("Cartons rouges (saison)", stats.get("cartons_rouges")),
            ("Âge", stats.get("age")),
            ("Valeur marchande", f"{stats.get('valeur')}&nbsp;M€" if stats.get("valeur") is not None else None),
            ("Trophées en carrière", stats.get("trophees_carriere")),
            ]
            if value is not None
        )
    stats_section = ""
    if stats_rows:
        stats_section = f"""
        <h2>Statistiques de la saison</h2>
        <div class="card">
          <table>{stats_rows}</table>
        </div>
        """

    trophies_this_season = award.get("trophies_this_season") or []
    trophies_section = ""
    if trophies_this_season:
        badges = "".join(
            f'<span class="badge badge-champion">{t}</span> ' for t in trophies_this_season
        )
        trophies_section = f"""
        <h2>Trophées remportés cette saison</h2>
        <div class="card">{badges}</div>
        """

    shortlist = award.get("shortlist") or []
    ranking_section = ""
    if shortlist:
        ranking_rows = _award_ranking_rows(shortlist, link_fn=name_link)
        # En-tête de colonne adapté au contenu réel des lignes (bo_points
        # pour le Ballon d'Or, note brute sinon) plutôt que "Note" en dur.
        if "bo_points" in shortlist[0]:
            score_column_header = "Points Ballon d'Or"
        elif "coach_points" in shortlist[0]:
            score_column_header = "Points Coach of the Year"
        elif "points" in shortlist[0]:
            score_column_header = award.get("score_label") or "Points"
        else:
            score_column_header = "Note"
        ranking_section = f"""
        <h2>Classement complet</h2>
        <div class="card">
          <table><tr><th>#</th><th>{'Entraîneur' if is_coach else 'Joueur'}</th><th>Poste</th><th>Nationalité</th><th>{'Équipe' if is_coach else 'Club'}</th><th>{score_column_header}</th></tr>
          {ranking_rows}</table>
        </div>
        """
        # v13.3.0 : les rivaux du haut du classement (rivalités entre joueurs, cf. player_rivalries.py)
        if not is_coach:
            ranking_section += _award_rivalry_section_html(shortlist)

    goal = award.get("goal")
    goal_section = ""
    top3_css = ""
    top3 = award.get("top3")
    if top3:
        # v13.7.3 : top 3 avec animation et lien vers le match, à la place de l'ancienne carte « Le but primé » (le 1er du top 3 EST le but primé)
        goal_section, top3_css = _puskas_top3_html(top3, season_label, name_link)
    elif goal:
        _goal_adversaire = goal.get("adversaire")
        goal_rows = "".join(
            f"<tr><td>{label}</td><td>{value}</td></tr>"
            for label, value in [
                ("Compétition", goal.get("competition")),
                ("Adversaire", _team_link(_goal_adversaire, depth=1) if _goal_adversaire else None),
                ("Minute", f"{goal.get('minute')}'" if goal.get("minute") is not None else None),
                # v13.6.7 : type de but (celui de l'animation du match), distance de tir et passeur du but primé
                ("Type de but", goal.get("type")),
                ("Distance", f"{goal.get('distance')} m" if goal.get("distance") is not None else None),
                ("Passeur", name_link(goal["passeur"], depth=1) if goal.get("passeur") else None),
                ("Lieu", goal.get("lieu")),
            ]
            if value is not None
        )
        goal_section = f"""
        <h2>Le but primé</h2>
        <div class="card">
          <p>{goal.get("description", "")}</p>
          {f"<table>{goal_rows}</table>" if goal_rows else ""}
        </div>
        """

    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{title} — Saison {season_label}</title>
<style>{_CSS}{top3_css}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour au rapport de la saison</a>
  <h1>{title}</h1>
  <div class="subtitle">Saison {season_label}</div>

  <div class="card">
    <div class="award-title">Vainqueur</div>
    <div class="award-name">{name_link(award['name'], depth=1)}</div>
    <div class="award-meta">{award['post']} {award['nat']} &middot; {_team_link(award['club'], depth=1) if is_coach else _club_link(award['club'], depth=1)}</div>
    <span class="award-note">{award['note']} {award.get('score_suffix', '/ 100')}</span>
  </div>

  {goal_section}

  {trophies_section}

  {stats_section}

  {ranking_section}

  <footer>ProFootball2026 — détail du trophée</footer>
</div>
</body>
</html>
"""
    return html


# Poste -> ligne d'affichage sur le mini-terrain (indépendant du nombre de
# titulaires à ce poste, donc valable pour n'importe quelle tactique — cf.
# match.coach_tactics — et pas seulement le 4-3-3 du Onze Type).
_LINE_OF_POST = {
    "G": "gk",
    "DD": "def", "DC": "def", "DG": "def",
    "MD": "mid", "M": "mid", "MO": "mid",
    "AD": "att", "AG": "att", "BU": "att",
}
# Ordre gauche -> droite au sein d'une ligne (hors "mid", scindée à part --
# cf. _split_mid_entries).
_LINE_ORDER = {
    "att": ("AG", "BU", "AD"),
    "def": ("DG", "DC", "DD"), "gk": ("G",),
}
_LINE_SEQUENCE = ("att", "mid", "def", "gk")


def _effective_line_of_post(post, counts):
    """Comme _LINE_OF_POST, sauf pour AD/AG qui rejoignent le milieu (les
    couloirs) plutôt que l'attaque quand ce onze n'a NI MD NI MO (un milieu
    100% axial, sans latéral dédié) ET compte déjà au moins 2 buteurs (BU) :
    ses ailiers ne sont alors pas des renforts offensifs en plus, mais bien
    les côtés du bloc médian -- le cas du 4-4-2 classique (2 buteurs, 2
    ailiers, aucun MD/MO). Sans cette exception, ce onze affichait 4 joueurs
    en ligne d'attaque (2 ailiers + 2 buteurs) et une ligne de milieu resserrée
    au centre, ce qui n'a pas de sens pour un 4-4-2 : les ailiers descendent
    donc d'un cran, sur la ligne de milieu, comme sur un vrai terrain.
    `counts` : {poste: nb de titulaires à ce poste} pour CE onze entier."""
    if post in ("AD", "AG") and not counts.get("MD") and not counts.get("MO") and counts.get("BU", 0) >= 2:
        return "mid"
    return _LINE_OF_POST.get(post, "mid")


def _split_mid_entries(mid_entries):
    """Scinde les entrées du milieu (MD/M/MO -- et, pour un 4-4-2 classique,
    AD/AG rabattus au milieu par _effective_line_of_post -- déjà regroupées
    sous la ligne "mid") en une ou deux LIGNES d'affichage.

    Un milieu défensif (MD) et un milieu offensif (MO) ne jouent pas à la
    même hauteur : les mélanger sur une seule ligne (comme avant) rendait
    des tactiques comme le 4-2-3-1 (double pivot MD + MO derrière l'unique
    buteur) ou le 4-4-2 losange (MD-M-M-MO en losange) illisibles, voire
    trompeuses (le MO pouvait sembler plus défensif que le MD). Dès qu'une
    tactique a À LA FOIS des MD et des MO, on les sépare donc sur deux
    lignes -- le MO (et sa moitié de "M") plus haut, proche de l'attaque ;
    le MD (et l'autre moitié de "M") plus bas, proche de la défense --, ce
    qui donne par exemple un 4-2-3-1 en 4-2-1 / 1 (MD/MD puis MO) et un
    4-4-2 losange en 4-2-2-2 (MD+M puis MO+M). Une tactique qui n'a que des
    MD (ou que des MO, ou ni l'un ni l'autre -- ex. 4-3-3 équilibré, 4-4-2
    classique, 3-5-2...) garde une ligne unique, comme avant (9.4) : le MD
    (un pivot, plus proche de la défense) est alors placé avant le "M" ;
    d'éventuels AD/AG rabattus au milieu (4-4-2 classique) prennent les deux
    extrémités de cette ligne (AG à gauche, AD à droite), comme sur la ligne
    d'attaque (cf. _LINE_ORDER["att"]).

    `mid_entries` : liste de tuples (poste, item) où `item` est soit un
    joueur de onze réel (cf. _toty_pitch_html), soit un simple compteur
    (cf. _tactic_pitch_schema_html) -- peu importe pour cette fonction, qui
    ne fait que trier/regrouper par poste.

    Renvoie une liste de 1 ou 2 lignes (chacune une liste de tuples
    (poste, item), déjà dans l'ordre gauche -> droite), la plus offensive
    en premier (affichée au-dessus, plus proche de l'attaque -- cf.
    _LINE_SEQUENCE : "att" avant "mid")."""
    md = [e for e in mid_entries if e[0] == "MD"]
    m = [e for e in mid_entries if e[0] == "M"]
    mo = [e for e in mid_entries if e[0] == "MO"]
    if not (md and mo):
        order = {"AG": -1, "MO": 0, "MD": 1, "M": 2, "AD": 3}
        return [sorted(mid_entries, key=lambda e: order.get(e[0], 99))] if mid_entries else []
    # Les "M" (ni franchement défensifs ni offensifs) se répartissent pour
    # moitié sur chaque ligne, l'éventuel surplus (nombre impair) restant
    # côté défensif -- cohérent avec le 4-4-2 losange (1 MD + 2 M + 1 MO ->
    # ligne défensive MD+M, ligne offensive MO+M : un vrai 4-2-2-2).
    cut = -(-len(m) // 2)  # ceil(len(m) / 2)
    row_def = md + m[:cut]
    row_off = mo + m[cut:]
    return [row for row in (row_off, row_def) if row]


def _post_of(entry):
    """Poste brut (abrv) d'une entrée de onze : `post` si présent (cf.
    table.build_lineup), sinon déduit de `slot` en retirant un éventuel
    suffixe numérique ("DC1" -> "DC", cf. le Onze Type / TOTY, antérieur au
    champ `post`)."""
    post = entry.get("post")
    if post:
        return post
    slot = entry.get("slot") or ""
    return slot.rstrip("0123456789") or slot


def _toty_pitch_html(eleven, depth=0, meta_key="club", link_fn=_club_link):
    """Mini-terrain : regroupe les titulaires par LIGNE (gardien / défense /
    milieu / attaque) plutôt que par une liste de postes fixe, pour afficher
    aussi bien le Onze Type (toujours un 4-3-3) qu'un onze de finale bâti sur
    la tactique réelle du coach (cf. table.build_lineup) -- 2 buteurs, pas de
    milieu offensif, 5 défenseurs... le nombre de places par ligne s'adapte
    tout seul, sans rien coder en dur par tactique.

    `meta_key`/`link_fn` (9.10) : champ affiché sous le nom et lien associé.
    Par défaut le club (comme jusqu'ici) ; l'équipe type d'une compétition de
    sélection (cf. player_history.award_mvp_and_team_selection) passe
    meta_key="nation", link_fn=_nation_link pour afficher la sélection de
    chaque joueur plutôt que son club -- utile ici car, à la différence
    d'une composition de finale (une seule nation, cf. _lineup_block), ce
    onze mélange des joueurs de plusieurs sélections différentes."""
    if not eleven:
        return ""

    def player_dot(p):
        initials = "".join(w[0] for w in p["name"].split()[:2]).upper()
        if p.get("number"):   # v11.7.0 : le numéro remplace les initiales quand il existe
            initials = str(p["number"])
        meta = p.get(meta_key, "")
        meta_html = f'<div class="pmeta">{link_fn(meta, depth)}</div>' if meta else ""
        # Nom fantôme (table.build_lineup::_placeholder) : purement cosmétique,
        # jamais un vrai joueur suivi -- ne doit donc JAMAIS être cliquable
        # (jusqu'ici il recevait un lien mort vers une fiche joueur inexistante).
        if p.get("placeholder"):
            dot_class, name_html = "dot dot-ghost", (
                f'<span class="pname ghost-name" title="Aucun joueur suivi à ce poste dans l\'effectif">'
                f'{p["name"]}</span>'
            )
        else:
            dot_class, name_html = "dot", f'<div class="pname">{_player_link(p["name"], depth)}</div>'
        return f"""
        <div class="pitch-player">
          <div class="{dot_class}">{initials}</div>
          {name_html}
          {meta_html}
        </div>
        """

    by_line = {line: [] for line in _LINE_SEQUENCE}
    counts = {}
    for p in eleven:
        post = _post_of(p)
        counts[post] = counts.get(post, 0) + 1
    for p in eleven:
        post = _post_of(p)
        by_line[_effective_line_of_post(post, counts)].append((post, p))

    rows_html = ""
    for line in _LINE_SEQUENCE:
        entries = by_line.get(line) or []
        if not entries:
            continue
        if line == "mid":
            # MD/M/MO n'ont pas la même hauteur de jeu : scindés en 1 ou 2
            # lignes par _split_mid_entries (cf. sa docstring) plutôt que
            # mélangés sur une seule -- sinon un 4-2-3-1 ou un 4-4-2 losange
            # perd un joueur (_LINE_ORDER n'a pas d'entrée "mid") ou affiche
            # le MO et le MD à la mauvaise hauteur.
            for row in _split_mid_entries(entries):
                row_html = "".join(player_dot(p) for _post, p in row)
                rows_html += f'<div class="pitch-row">{row_html}</div>'
            continue
        order = _LINE_ORDER[line]
        entries.sort(key=lambda t: order.index(t[0]) if t[0] in order else 99)
        row = "".join(player_dot(p) for _post, p in entries)
        rows_html += f'<div class="pitch-row">{row}</div>'

    return f"""
    <div class="pitch">
      {rows_html}
    </div>
    """


def _national_comp_block(comp, href=None):
    if href:
        return f"""
        <a class="card card-link" href="{href}">
          <span class="click-hint">Voir le détail &rarr;</span>
          <b>{comp['label']} {comp.get('annee', '')}</b><br/>
          <span class="badge badge-champion">Vainqueur : {comp['champion']}</span>
          <span class="badge badge-finalist">Finaliste : {comp['finaliste']}</span>
        </a>
        """
    return f"""
    <div class="card">
      <b>{comp['label']} {comp.get('annee', '')}</b><br/>
      <span class="badge badge-champion">Vainqueur : {_nation_link(comp['champion'], depth=0)}</span>
      <span class="badge badge-finalist">Finaliste : {_nation_link(comp['finaliste'], depth=0)}</span>
    </div>
    """


def _teams_scorers_html(team_a, team_b, match_ids, club_match_events, link_fn=_club_link, depth=1, saison=None):   # v13.5.0 : + saison (liens vers les fiches)
    """Rend les buteurs (avec minutes fantômes) de `team_a` et `team_b` sur
    un match ou une double confrontation aller/retour, à partir des VRAIS
    match_id joués. `club_match_events` est le dict {nom_équipe: [matchs]}
    dans lequel chercher (club_match_events pour les coupes de club,
    nation_match_events pour les compétitions de sélections) — même
    principe que _match_scorers_lookup, déjà utilisé pour les fiches
    club/nation, réutilisé ici tel quel pour ne pas redeviner ni recalculer
    de buteurs. Le seed passé à _scorers_label (match_id, équipe) garantit
    que les mêmes minutes fantômes s'affichent que ce même match soit vu ici
    ou sur la fiche club/nation correspondante."""
    if not match_ids or not club_match_events:
        return ""
    legs_html = []
    leg_labels = ["Aller", "Retour"] if len(match_ids) > 1 else [None]
    for leg_label, match_id in zip(leg_labels, match_ids):
        bits = []
        for team_name in (team_a, team_b):
            scorers = _match_scorers_lookup(club_match_events, team_name, match_id)
            if scorers:
                bits.append(f"<strong>{link_fn(team_name, depth)}</strong> : {_scorers_label(scorers, seed=(match_id, team_name), depth=depth)}")
        # v13.5.0 : « Aller » / « Retour » (ou « Fiche du match » pour une manche unique) -> fiche du match
        lien = _match_link(match_id, leg_label or "📋 Fiche du match", depth, saison)
        if bits:
            prefix = f"{lien} — " if leg_label else f"{lien} · "
            legs_html.append(prefix + " · ".join(bits))
        elif lien != (leg_label or "📋 Fiche du match"):
            legs_html.append(lien)
    if not legs_html:
        return ""
    return f'<div style="clear:both; color:#9aa0ab; font-size:0.9em; margin-top:4px;">{"<br>".join(legs_html)}</div>'


def _penalty_shooters_html(shooters, winner_name, loser_name, link_fn=_club_link, depth=1):
    """Rend le détail des tireurs (réussis/ratés) d'une séance de tirs au
    but, à partir de shooters = {"winner": [...], "loser": [...]} (cf.
    table.py::penalty_takers, attaché aux events par
    table.py::attach_penalty_shooters). Chaque tireur est marqué ✓ (réussi,
    vert) ou ✗ (raté, rouge). Renvoie une chaîne vide si aucun détail de
    tireurs n'est disponible (anciens checkpoints, ou compétition dont les
    tireurs n'ont pas encore été résolus)."""
    if not shooters or not shooters.get("winner") or not shooters.get("loser"):
        return ""

    def _team_line(team_name, takers):
        pills = " ".join(
            f'<span style="color:{"#3fb950" if t["scored"] else "#f85149"};">'
            f'{"✓" if t["scored"] else "✗"} {t["name"]}</span>'
            for t in takers
        )
        return f'<div><strong>{link_fn(team_name, depth)}</strong> : {pills}</div>'

    return f"""
    <div style="clear:both; color:#9aa0ab; font-size:0.85em; margin-top:2px; line-height:1.7;">
      {_team_line(winner_name, shooters["winner"])}
      {_team_line(loser_name, shooters["loser"])}
    </div>
    """


def _round_block(title, events, depth=1, club_match_events=None, link_fn=_club_link, saison=None):   # v13.5.0 : + saison
    if not events:
        return ""

    def _row(e):
        penalty_line = ""
        if e.get("penalties") and e.get("penalty_score"):
            shooters_html = _penalty_shooters_html(e.get("penalty_shooters"), e["winner"], e["loser"], link_fn=link_fn, depth=depth)
            penalty_line = f'<div style="clear:both; color:#9aa0ab; font-size:0.85em;">Tirs au but : {e["penalty_score"]}</div>{shooters_html}'
        return f"""
        <div class="card">
          <span class="badge badge-champion">{link_fn(e['winner'], depth)}</span>
          &rarr; élimine &rarr;
          <span class="badge badge-finalist">{link_fn(e['loser'], depth)}</span>
          <span style="float:right; color:#9aa0ab;">{_match_link((e.get('match_ids') or [None])[0] if len(e.get('match_ids') or []) == 1 else None, str(e['score']), depth, saison)}{' (t.a.b.)' if e.get('penalties') else ''}</span>
          {penalty_line}
          {_teams_scorers_html(e['winner'], e['loser'], e.get('match_ids'), club_match_events, link_fn=link_fn, depth=depth, saison=saison)}
        </div>
        """

    rows = "".join(_row(e) for e in events)
    return f"""
    <h2>{title}</h2>
    {rows}
    """


# v11.7.5 : infobulle « matchs de l'équipe » (survol du nom dans un classement de poule / phase de ligue / championnat)
_HOVER_TERRAIN = {"domicile": "dom.", "exterieur": "ext."}   # v11.7.5 : « neutre » (phases de groupes) n'est pas affiché


def _match_hover(name_html, matches, depth=1, saison=None):   # v13.5.0 : + depth, saison (scores cliquables)
    """v11.7.5 : enveloppe `name_html` (le lien du club / de la sélection) d'une infobulle listant les adversaires affrontés
    et les scores (`matches` = [{"adv", "pf", "pc", "t"}], cf. match.py::phase_matches). Sans matchs (ancien checkpoint,
    équipe sans historique) : le lien est rendu tel quel. Les adversaires sont en texte simple (aucun lien) pour ne pas
    déclencher la génération de fiches supplémentaires."""
    if not matches:
        return name_html
    wins = sum(1 for m in matches if m["pf"] > m["pc"])
    draws = sum(1 for m in matches if m["pf"] == m["pc"])
    losses = len(matches) - wins - draws
    gf = sum(m["pf"] for m in matches)
    ga = sum(m["pc"] for m in matches)
    rows = []
    for m in matches:
        cls, lab = ("w", "V") if m["pf"] > m["pc"] else (("d", "D") if m["pf"] < m["pc"] else ("n", "N"))
        rows.append(f'<span class="mh-row"><span class="mh-r mh-{cls}">{lab}</span><span class="mh-adv">{_esc(str(m["adv"]))}</span>'
                    f'<span class="mh-sc">{_match_link(m.get("id"), str(m["pf"]) + " - " + str(m["pc"]), depth, saison)}</span><span class="mh-t">{_HOVER_TERRAIN.get(m.get("t") or "", "")}</span></span>')
    head = f'<span class="mh-head">{len(matches)} J &middot; {wins} V &middot; {draws} N &middot; {losses} D &middot; {gf}-{ga}</span>'
    return f'<span class="mh">{name_html}<span class="mh-pop">{head}{"".join(rows)}</span></span>'


def _ns_stage_team_matches(stage):
    """v11.7.5 : {équipe: [matchs]} d'une étape de qualification / de Ligue des Nations (stage["matches"], cf. competition.py::_staged),
    au même format que match.py::phase_matches."""
    out = {}
    for m in sorted(stage.get("matches") or [], key=lambda x: x["id"]):
        neutral = bool(m.get("neutral"))
        out.setdefault(m["home"], []).append({"adv": m["away"], "pf": m["hs"], "pc": m["as"], "t": "neutre" if neutral else "domicile", "id": m["id"]})   # v13.5.0 : + id
        out.setdefault(m["away"], []).append({"adv": m["home"], "pf": m["as"], "pc": m["hs"], "t": "neutre" if neutral else "exterieur", "id": m["id"]})
    return out


# v11.7.5 : le nom de chaque équipe est enveloppé par _match_hover() (survol = adversaires affrontés et scores)
def _groups_phase_table(groups, depth=1, link_fn=_club_link, saison=None):   # v13.5.0 : + saison
    if not groups:
        return ""
    cards = "".join(
        f"""
        <div class="card">
          <b>{g['name']}</b>
          <table>
            <tr><th>#</th><th>Équipe</th><th>Points</th></tr>
            {"".join(f"<tr><td>{r['rank']}</td><td>{_match_hover(link_fn(r['name'], depth), r.get('matches'), depth, saison)}</td><td>{r['points']}</td></tr>" for r in g['table'])}
          </table>
        </div>
        """
        for g in groups
    )
    return f"""
    <h2>Phase de groupes</h2>
    <div class="grid-2">{cards}</div>
    """


def _league_phase_table(rows, depth=1, link_fn=_club_link, saison=None):   # v13.5.0 : + saison
    if not rows:
        return ""
    table_rows = "".join(
        f"<tr><td>{r['rank']}</td><td>{_match_hover(link_fn(r['name'], depth), r.get('matches'), depth, saison)}</td><td>{r['points']}</td></tr>"   # v11.7.5 : survol = matchs de l'équipe
        for r in rows
    )
    return f"""
    <h2>Phase de Ligue</h2>
    <div class="card">
      <table>
        <tr><th>#</th><th>Club</th><th>Points</th></tr>
        {table_rows}
      </table>
    </div>
    """


def _bench_table(bench, depth=1):
    if not bench:
        return ""
    # v11.7.0 : colonne « Entrée » quand la liste vient d'une vraie composition (remplaçants entrés en jeu)
    has_minute = any(p.get("entree") for p in bench)
    rows = "".join(
        f"<tr><td>{_number_cell(p.get('number'))}</td><td>{p['post']}</td><td>{_player_link(p['name'], depth)}</td><td>{p['nat']}</td>"   # v11.7.0 : + colonne N°
        + (f"<td>{str(p['entree']) + chr(39) if p.get('entree') else '—'}</td>" if has_minute else "")
        + "</tr>"
        for p in bench
    )
    return f"""
    <table>
      <tr><th>N°</th><th>Poste</th><th>Joueur</th><th>Nationalité</th>{'<th>Entrée</th>' if has_minute else ''}</tr>
      {rows}
    </table>
    """


# v11.7.0 : vraie composition d'une finale, relue dans la composition du match (club_match_events /
# nation_match_events, clé "lineup", enrichie par shirt_numbers.annotate_match_lineups) : mêmes titulaires
# que sur l'onglet « Matchs » des fiches joueurs. None si indisponible (-> ancienne composition).
def _real_final_lineup(team_name, match_id, events_by_team):
    if match_id is None or not events_by_team:
        return None
    for m in (events_by_team.get(team_name) or []):
        if m.get("match_id") != match_id:
            continue
        lineup = m.get("lineup") or {}
        starting, bench = [], []
        for name, e in lineup.items():
            if not e.get("post"):
                return None            # composition non annotée (ancienne sauvegarde) : on garde l'ancienne
            # v11.7.0 : « role » = poste réellement tenu dans le match (ex. un M qui joue MO faute de MO suivi)
            _role = e.get("role") or e["post"]
            entry = {"name": name, "post": _role if e.get("titulaire") else e["post"], "nat": e.get("nat", ""),
                     "number": e.get("number"), "note": None, "slot": _role}
            if e.get("titulaire"):
                starting.append(entry)
            elif e.get("entree"):
                entry["entree"] = e["entree"]
                bench.append(entry)
        if len(starting) < 6:
            return None                # presque aucun titulaire suivi (petit effectif) : on garde l'ancienne composition
        # v11.7.0 : on affiche les titulaires réels même s'il y en a moins de 11 (poste sans assez de joueurs
        # suivis dans la liste) : c'est exactement ce que montre l'onglet « Matchs » des fiches joueurs
        post_order = {"G": 0, "DG": 1, "DC": 2, "DD": 3, "MD": 4, "M": 5, "MO": 6, "AG": 7, "BU": 8, "AD": 9}
        bench.sort(key=lambda p: (p["entree"], post_order.get(p["post"], 99)))
        return {"starting": starting, "bench": bench, "real": True}
    return None


def _lineup_block(team_name, lineup, depth=1, link_fn=_club_link, events=None, match_id=None):  # v11.7.0 : + events, match_id
    real = _real_final_lineup(team_name, match_id, events)   # v11.7.0 : les vrais titulaires du match
    if real:
        lineup = real
    if not lineup:
        return ""
    pitch_html = _toty_pitch_html(lineup.get("starting"), depth=depth)
    bench_html = _bench_table(lineup.get("bench"), depth=depth)
    bench_title = "Remplaçants entrés en jeu :" if lineup.get("real") else "Reste de l'effectif :"   # v11.7.0
    _n_start = len(lineup.get("starting") or [])
    if lineup.get("real") and _n_start < 11:   # v11.7.0 : moins de 11 titulaires suivis dans l'effectif
        pitch_html += (f'<div class="award-meta">{_n_start} titulaires affichés : composition réelle du match, '
                       f'limitée aux joueurs suivis dans la simulation (même composition que sur les fiches joueurs).</div>')
    return f"""
    <div class="card">
      <h3>{link_fn(team_name, depth)} — Composition</h3>
      {pitch_html}
      <div style="margin-top:14px;"><b>{bench_title}</b></div>
      {bench_html}
    </div>
    """


def _competition_detail_html(comp_title, season_label, detail, main_report_filename, depth=1, club_match_events=None,
                              scorers_source=None, competition_prefixes=None, team_label="Club", comp_key=None,
                              comp_folder="comp_apercu", link_fn_override=None):   # v12.6.2 : + comp_folder (fiches U21 : u21_youth / u21_champ), + link_fn_override (liens « X U21 »)
    link_fn = _nation_link if team_label == "Sélection" else _club_link
    if link_fn_override is not None:   # v12.6.2 : sélections U21 -> lien vers la fiche de la sélection U21
        link_fn = link_fn_override
    finale = detail.get("finale") or {}
    score = finale.get("score", "")
    penalties_note = " (après une séance de penalty)" if finale.get("penalties") else ""
    finale_penalty_line = ""
    if finale.get("penalties") and finale.get("penalty_score"):
        finale_shooters_html = _penalty_shooters_html(
            finale.get("penalty_shooters"), finale.get("champion", ""), finale.get("finaliste", ""),
            link_fn=link_fn, depth=depth,
        )
        finale_penalty_line = (
            f'<div style="text-align:center; color:#9aa0ab; font-size:0.9em; margin-top:-6px;">Tirs au but : {finale["penalty_score"]}</div>'
            f'{finale_shooters_html}'
        )

    league_phase_html = _league_phase_table(detail.get("league_phase"), depth=depth, link_fn=link_fn, saison=season_label)   # v13.5.0 : + saison
    groups_phase_html = _groups_phase_table(detail.get("groups"), depth=depth, link_fn=link_fn, saison=season_label)   # v13.5.0 : + saison

    rounds_html = (
        _round_block("Tour de qualification (Play-Off)", detail.get("playoffs"), depth=depth, club_match_events=club_match_events, link_fn=link_fn, saison=season_label)
        + _round_block("Seizièmes de finale", detail.get("seizieme"), depth=depth, club_match_events=club_match_events, link_fn=link_fn, saison=season_label)
        + _round_block("Huitièmes de finale", detail.get("huitiemes"), depth=depth, club_match_events=club_match_events, link_fn=link_fn, saison=season_label)
        + _round_block("Quarts de finale", detail.get("quarts"), depth=depth, club_match_events=club_match_events, link_fn=link_fn, saison=season_label)
        + _round_block("Demi-finales", detail.get("demi"), depth=depth, club_match_events=club_match_events, link_fn=link_fn, saison=season_label)
    )

    # v11.7.0 : vraies compositions de la finale (match_id de la finale + événements de match de la saison)
    _final_match_id = (finale.get("match_ids") or [None])[0]
    champion_lineup_html = _lineup_block(detail["champion"], detail.get("champion_lineup"), depth=depth, link_fn=link_fn,
                                         events=club_match_events, match_id=_final_match_id)
    finaliste_lineup_html = _lineup_block(detail["finaliste"], detail.get("finaliste_lineup"), depth=depth, link_fn=link_fn,
                                          events=club_match_events, match_id=_final_match_id)

    totc_section = ""
    totc = detail.get("team_of_competition")
    if totc:
        # 9.10 : pour une compétition de sélection, on affiche la nation de
        # chaque joueur sous son nom plutôt que son club (cf. _toty_pitch_html)
        # -- ce onze mélange plusieurs sélections, contrairement à une
        # composition de finale qui n'en a qu'une.
        totc_meta_key = "nation" if team_label == "Sélection" else "club"
        totc_section = f"""
        <h2>Équipe de la compétition</h2>
        <div class="card">{_toty_pitch_html(totc, depth=depth, meta_key=totc_meta_key, link_fn=link_fn)}</div>
        """

    potc_section = ""
    potc = detail.get("player_of_competition")
    if potc:
        potc_team = potc.get("nation") if team_label == "Sélection" else potc.get("club")
        potc_section = f"""
        <h2>Joueur de la compétition</h2>
        <div class="card">
          <div class="award-name">{_player_link(potc['name'], depth)}</div>
          <div class="award-meta">{potc['post']} {potc['nat']} &middot; {link_fn(potc_team, depth)}</div>
          <span class="award-note">{potc['note']} / 100</span>
        </div>
        """

    scorers_passers_section = ""
    if scorers_source is not None:
        top_scorers, top_passers = _aggregate_scorers_passers(
            scorers_source, competition_prefixes=competition_prefixes, exact=(team_label == "Sélection")
        )
        scorers_passers_section = _top_scorers_passers_html(
            top_scorers, top_passers, team_label=team_label, depth=depth,
            link_fn=link_fn_override   # v12.6.4 : sélections U21 -> lien vers la fiche U21
        )

    # v11.6.2 : le titre de la page mène à la fiche de la compétition (historique, records, titres)
    # v12.6.2 : dossier de la fiche paramétrable (comp_folder) : la Youth League mène à sa fiche U21
    title_html = (f'<a class="comp-title-link" href="{"../" * depth}{comp_folder}/{comp_key}.html" '
                  f'title="Fiche de la compétition : vainqueurs, records, titres">{comp_title}</a>') if comp_key else comp_title
    barrage = detail.get("barrage")   # v11.6.2 : barrage de la Supercoupe d'Europe (vainqueur UEL vs vainqueur UECL)
    barrage_html = ""
    if barrage:
        _bpen = f' ({barrage["penalty_score"]} aux tirs au but)' if barrage.get("penalties") and barrage.get("penalty_score") else ""
        barrage_html = (f'<h2>Barrage</h2><div class="card"><div class="award-meta">Vainqueur de la Ligue Europa contre '
                        f'vainqueur de la Ligue Europa Conférence : le vainqueur affronte le vainqueur de la Ligue des champions.</div>'
                        f'<div style="text-align:center; padding:8px 0;">{link_fn(barrage["champion"], depth)} '
                        f'<b style="margin:0 12px">{barrage.get("score", "")}{_bpen}</b> {link_fn(barrage["finaliste"], depth)}</div>'
                        f'{_teams_scorers_html(barrage["champion"], barrage["finaliste"], barrage.get("match_ids"), club_match_events, link_fn=link_fn, depth=depth, saison=season_label)}</div>')
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{comp_title} — Saison {season_label}</title>
<style>{_CSS}
.comp-title-link{{color:inherit;text-decoration:none}}.comp-title-link:hover{{text-decoration:underline}}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{main_report_filename}">&larr; Retour au rapport de la saison {season_label}</a>
  <h1>{title_html}</h1>
  <div class="subtitle">Saison {season_label}</div>

  {barrage_html}

  {groups_phase_html}

  {league_phase_html}

  {rounds_html}

  <h2>Finale</h2>
  <div class="card">
    <div style="text-align:center; padding:10px 0;">
      <span class="badge badge-champion" style="font-size:15px;">{link_fn(detail['champion'], depth)}</span>
      <span style="margin:0 14px; font-weight:700; color:#9aa0ab;">{_match_link((finale.get("match_ids") or [None])[0], str(score), depth, season_label)}{penalties_note}</span>
      <span class="badge badge-finalist" style="font-size:15px;">{link_fn(detail['finaliste'], depth)}</span>
    </div>
    {finale_penalty_line}
    <p style="text-align:center; color:#9aa0ab;">{link_fn(detail['champion'], depth)} remporte le trophée face à {link_fn(detail['finaliste'], depth)}.</p>
    <div style="text-align:center;">
      {_teams_scorers_html(detail['champion'], detail['finaliste'], finale.get('match_ids'), club_match_events, link_fn=link_fn, saison=season_label, depth=depth)}
    </div>
  </div>

  <h2>Compositions de la finale</h2>
  <div class="grid-2">
    {champion_lineup_html}
    {finaliste_lineup_html}
  </div>

  {totc_section}

  {potc_section}

  {scorers_passers_section}

  <footer>ProFootball2026 — rapport détaillé de compétition</footer>
</div>
</body>
</html>
"""


def _domestic_league_card(key, detail, leagues_dir_name, slug):
    href = f"{leagues_dir_name}/{key}_d1_{slug}.html"
    coach_record = detail.get("coach_of_the_season")
    coach_badge = (
        f'<span class="badge badge-finalist">Coach de la saison : {coach_record["name"]}</span>'
        if coach_record else ""
    )
    return f"""
    <a class="card card-link" href="{href}">
      <span class="click-hint">Voir le détail &rarr;</span>
      <b>{detail['label']}</b><br/>
      <span class="badge badge-champion">Champion : {detail['champion']}</span>
      {coach_badge}
    </a>
    """


def _domestic_league_option(key, detail, leagues_dir_name, slug):
    href = f"{leagues_dir_name}/{key}_d1_{slug}.html"
    label = f"{detail['label']} — Champion : {detail['champion']}"
    return f'<option value="{href}">{label}</option>'


def _league_table_rows(table, promoted_names, relegated_names, depth=1, saison=None):   # v13.5.0 : + saison
    promoted_names = set(promoted_names or [])
    relegated_names = set(relegated_names or [])
    rows = []
    for r in table:
        tags = ""
        if r["name"] in promoted_names:
            tags += ' <span class="badge badge-promoted">Promu</span>'
        if r["name"] in relegated_names:
            tags += ' <span class="badge badge-relegated">Relégué</span>'
        # v11.7.5 : survol du club = ses matchs de championnat
        rows.append(f"<tr><td>{r['rank']}</td><td>{_match_hover(_club_link(r['name'], depth), r.get('matches'), depth, saison)}{tags}</td><td>{r['points']}</td></tr>")
    return "".join(rows)


def _domestic_groups_table(groups, promoted_names, relegated_names, depth=1):
    """Affiche séparément le classement de chaque poule d'une division
    multi-groupes (cf. run_simulation._multi_group_tables), une carte par
    poule, plutôt qu'un unique classement fusionné/entrelacé."""
    if not groups:
        return ""
    cards = "".join(
        f"""
        <div class="card">
          <b>{g['name']}</b>
          <table>
            <tr><th>#</th><th>Club</th><th>Points</th></tr>
            {_league_table_rows(g['table'], promoted_names, relegated_names, depth=depth, saison=season_label)}
          </table>
        </div>
        """
        for g in groups
    )
    grid_class = "grid-3" if len(groups) >= 3 else "grid-2"
    return f'<div class="{grid_class}">{cards}</div>'


def _domestic_cups_block(detail, depth=1):
    """Bloc affichant les résultats de la coupe nationale, de la coupe de la
    ligue et de la supercoupe du pays, en tête de la page de détail d'un
    championnat (uniquement disponible pour la division 1)."""
    cups = [
        ("Coupe nationale", detail.get("national_cup")),
        ("Coupe de la Ligue", detail.get("league_cup")),
        ("Supercoupe", detail.get("super_cup")),
    ]
    cards = "".join(
        f"""
        <div class="card">
          <div class="award-title">{title}</div>
          <div class="award-name">{cup['label']}</div>
          <span class="badge badge-champion">Vainqueur : {_club_link(cup['champion'], depth)}</span>
        </div>
        """
        for title, cup in cups if cup
    )
    if not cards:
        return ""
    return f"""
    <h2>Autres trophées nationaux</h2>
    <div class="grid-3">{cards}</div>
    """


# v11.8.0 : + comp_key (clé de la fiche « Championnat », division 1 uniquement) : le titre devient un lien vers cette fiche
# v12.6.2 : + comp_folder (championnats U21 : u21_champ)
def _league_detail_html(title, season_label, detail, back_href, lower_href, depth=1, club_match_events=None, comp_key=None,
                        comp_folder="comp_apercu"):
    # Division jouée en plusieurs poules (cf. run_simulation.MULTI_GROUP_
    # DIVISIONS) : une carte de classement par poule plutôt qu'un classement
    # fusionné unique (la table entrelacée de detail["table"] reste utilisée
    # ci-dessous pour l'équipe/joueur de la compétition et les buteurs, qui
    # portent sur la division entière, pas sur une poule en particulier).
    groups = detail.get("groups")
    if groups:
        classement_section = f"""
        <h2>Classement</h2>
        {_domestic_groups_table(groups, detail.get("promoted"), detail.get("relegated"), depth=depth)}
        """
    else:
        rows = _league_table_rows(detail["table"], detail.get("promoted"), detail.get("relegated"), depth=depth, saison=season_label)
        classement_section = f"""
        <h2>Classement</h2>
        <div class="card">
          <table><tr><th>#</th><th>Club</th><th>Points</th></tr>{rows}</table>
        </div>
        """

    cups_section = _domestic_cups_block(detail, depth=depth)
    # v13.2.0 : rivalités entre les clubs de ce championnat (cf. rivalries.py)
    rivalries_section = _league_rivalries_html([r["name"] for r in detail.get("table", [])], depth=depth)
    # v11.8.0 : titre cliquable -> fiche du championnat (vainqueurs, records, titres), comme pour les coupes d'Europe
    title_html = (f'<a class="comp-title-link" href="{"../" * depth}{comp_folder}/{comp_key}.html" '
                  f'title="Fiche du championnat : vainqueurs, records, titres">{title}</a>') if comp_key else title   # v12.6.2 : comp_folder

    scorers_passers_section = ""
    if club_match_events is not None:
        team_names = [r["name"] for r in detail["table"]]
        top_scorers, top_passers = _aggregate_scorers_passers(
            club_match_events, team_names=team_names, competition_prefixes=["Championnat"]
        )
        scorers_passers_section = _top_scorers_passers_html(top_scorers, top_passers, team_label="Club", depth=depth)

    totc_section = ""
    if detail.get("team_of_competition"):
        totc_section = f"""
        <h2>Équipe de la compétition</h2>
        <div class="card">{_toty_pitch_html(detail["team_of_competition"], depth=depth)}</div>
        """

    potc_section = ""
    potc = detail.get("player_of_competition")
    if potc:
        potc_section = f"""
        <h2>Joueur de la compétition</h2>
        <div class="card">
          <div class="award-name">{_player_link(potc['name'], depth)}</div>
          <div class="award-meta">{potc['post']} {potc['nat']} &middot; {_club_link(potc['club'], depth)}</div>
          <span class="award-note">{potc['note']} / 100</span>
        </div>
        """
    # v12.14.0 : Jeune de l'année du championnat (affiché à la suite du Joueur de la compétition)
    young = detail.get("young_player_of_competition")
    if young:
        potc_section += f"""
        <h2>Jeune de l'année</h2>
        <div class="card">
          <div class="award-name">{_player_link(young['name'], depth)}</div>
          <div class="award-meta">{young['post']} {young['nat']} &middot; {young.get('age', '')} ans &middot; {_club_link(young['club'], depth)}</div>
          <span class="award-note">{young['note']} / 100</span>
        </div>
        """

    # Coach de la saison du championnat (6.0) : le pendant, côté banc de
    # touche, de l'équipe et du joueur de la compétition affichés ci-dessus.
    coach_section = ""
    coach_record = detail.get("coach_of_the_season")
    if coach_record:
        coach_section = f"""
        <h2>Coach de la saison</h2>
        <div class="card">
          <div class="award-name">{_coach_link(coach_record['name'], depth)}</div>
          <div class="award-meta">{coach_record.get('nat', '')} &middot; {_team_link(coach_record['club'], depth)}</div>
          <span class="award-note">{coach_record.get('points', '')} pts</span>
          <div class="award-meta">Niveau de l'entraîneur : {coach_record.get('note', '')} / 100</div>
        </div>
        """

    lower_section = ""
    if lower_href:
        lower_section = f"""
        <div class="next-season">
          <a class="next-season-link" href="{lower_href}">Voir la division inférieure &rarr;</a>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{title} — Saison {season_label}</title>
<style>{_CSS}</style>
<style>.comp-title-link{{color:inherit;text-decoration:none}}.comp-title-link:hover{{text-decoration:underline}}</style>   <!-- v11.8.0 -->
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Retour</a>
  <h1>{title_html}</h1>
  <div class="subtitle">Saison {season_label}</div>

  {cups_section}

  {classement_section}

  <!-- v13.2.0 : rivalités du championnat -->
  {rivalries_section}

  {totc_section}

  {potc_section}

  {coach_section}

  {scorers_passers_section}

  {lower_section}

  <footer>ProFootball2026 — rapport détaillé de championnat</footer>
</div>
</body>
</html>
"""



# v12.6.2 : + fiche_key / fiche_folder (championnats U21 : fiche u21_champ/<pays>.html au lieu de comp_apercu/champ_<clé>.html)
def _write_league_chain(key, detail, season_label, leagues_dir, slug, main_back_href, league_label, level=1,
                         club_match_events=None, emit=None, rel_dir="leagues", fiche_key=None, fiche_folder="comp_apercu"):
    """Écrit récursivement le fichier de la division `level`, puis celui de sa
    division inférieure éventuelle (lower_division), en les chaînant entre eux.

    `emit` (optionnel) : fonction emit(chemin_relatif, fabrique_html) qui remplace
    l'écriture directe sur disque (mode à la demande, cf. LazySite)."""
    filename = f"{key}_d{level}_{slug}.html"
    if level == 1:
        title = league_label
        back_href = main_back_href
    else:
        title = f"{league_label} — Division {level}"
        back_href = f"{key}_d{level - 1}_{slug}.html"

    lower = detail.get("lower_division")
    lower_href = f"{key}_d{level + 1}_{slug}.html" if lower else None

    # v11.8.0 : seule la division 1 a une fiche de championnat (comp_apercu/champ_<clé>.html)
    _ck = f"champ_{key}" if level == 1 and f"champ_{key}" in competition_history.COMP_BY_KEY else None
    if level == 1 and fiche_key:   # v12.6.2 : championnat U21 -> sa propre fiche
        _ck = fiche_key
    if emit is not None:
        emit(f"{rel_dir}/{filename}",
             lambda title=title, detail=detail, back_href=back_href, lower_href=lower_href, _ck=_ck: _league_detail_html(
                 title, season_label, detail, back_href, lower_href, club_match_events=club_match_events, comp_key=_ck,
                 comp_folder=fiche_folder))   # v11.8.0 : + comp_key ; v12.6.2 : + comp_folder
    else:
        html = _league_detail_html(title, season_label, detail, back_href, lower_href, club_match_events=club_match_events, comp_key=_ck,
                                   comp_folder=fiche_folder)   # v11.8.0 : + comp_key ; v12.6.2 : + comp_folder
        os.makedirs(leagues_dir, exist_ok=True)
        with open(os.path.join(leagues_dir, filename), "w", encoding="utf-8") as f:
            f.write(html)

    if lower:
        _write_league_chain(key, lower, season_label, leagues_dir, slug, main_back_href, league_label, level=level + 1,
                             club_match_events=club_match_events, emit=emit, rel_dir=rel_dir,
                             fiche_key=fiche_key, fiche_folder=fiche_folder)   # v12.6.2



# ------------------------------------------------------------------
# 11.1.9 : la fiche "résumé de saison" est répartie en onglets (même principe
# que la fiche club, cf. _CLUB_TABS) : Accueil, Récompenses, Championnats,
# Transferts, Capitanat, Négatif, Joueurs, Clubs, Nations, Coachs, Retraités,
# Groupes. Toutes les pages sont à la racine du dossier de la saison.
# ------------------------------------------------------------------
# v11.6.4 : ---------------------------------------------------------------
# Onglet « Sélections » du résumé de saison : TOUS les matchs et classements des qualifications (Coupe du Monde, Euro, Copa
# América, CAN, Coupe d'Asie) et de la phase de ligue de la Ligue des Nations de la saison, + accès aux tournois finaux.
# Source : context["national_stages"] (étapes enregistrées par competition.py::_staged : équipes + matchs de chaque mini-championnat
# ou mini-tournoi). Classements recalculés (3 pts / victoire, 1 / nul) : départage points > différence de buts > buts marqués.
# ---------------------------------------------------------------------------
_NS_COMPETITIONS = [   # (clé de page, titre, étiquette ou préfixe d'étiquette des matchs)
    ("wcq", "Qualifications — Coupe du Monde", "Coupe du Monde - Qualifications"),
    ("euroq", "Qualifications — Euro", "Euro - Qualifications"),
    ("copaq", "Qualifications — Copa América", "Copa América - Qualifications"),
    ("canq", "Qualifications — Coupe d'Afrique des Nations", "Coupe d'Afrique des Nations - Qualifications"),
    ("asieq", "Qualifications — Coupe d'Asie des Nations", "Coupe d'Asie des Nations - Qualifications"),
    ("nlrl", "Ligue des Nations — phase de ligue (Ligues A à D)", "UEFA Nations League - Phase"),
]


def _ns_stages_by_comp(context):
    """v11.6.4 : {clé: [étapes dans l'ordre chronologique]} pour les compétitions de l'onglet Sélections qui ont des matchs."""
    out = {}
    for st in context.get("national_stages") or []:
        label = st.get("label") or ""
        for key, _title, prefix in _NS_COMPETITIONS:
            if label == prefix or (key == "nlrl" and label.startswith(prefix)):
                out.setdefault(key, []).append(st)
                break
    return out


def _ns_standings(stage):
    """v11.6.4 : classement [(équipe, dict(j, v, n, d, bp, bc, pts))] d'une étape, d'après ses matchs."""
    rows = {}
    for m in stage.get("matches") or []:
        for team, gf, ga in ((m["home"], m["hs"], m["as"]), (m["away"], m["as"], m["hs"])):
            r = rows.setdefault(team, {"j": 0, "v": 0, "n": 0, "d": 0, "bp": 0, "bc": 0, "pts": 0})
            r["j"] += 1
            r["bp"] += gf
            r["bc"] += ga
            if gf > ga:
                r["v"] += 1
                r["pts"] += 3
            elif gf == ga:
                r["n"] += 1
                r["pts"] += 1
            else:
                r["d"] += 1
    return sorted(rows.items(), key=lambda kv: (-kv[1]["pts"], -(kv[1]["bp"] - kv[1]["bc"]), -kv[1]["bp"], kv[0]))


def _ns_stage_title(stage, index_in_group, confed):
    note = stage.get("note")
    if note:
        return note
    if stage.get("kind") == "cup":
        return f"{confed} · Confrontation {index_in_group}" if confed else f"Confrontation {index_in_group}"
    return f"{confed} · Groupe {index_in_group}" if confed else f"Groupe {index_in_group}"


def _ns_stage_html(stage, title, context, depth=1):
    matches = sorted(stage.get("matches") or [], key=lambda m: m["id"])
    events = context.get("nation_match_events") or {}
    table_html = ""
    _stm = _ns_stage_team_matches(stage)   # v11.7.5 : matchs de chaque équipe de l'étape (infobulle au survol)
    if stage.get("kind") != "cup":
        rows = "".join(
            f'<tr><td class="num">{i}</td><td>{_match_hover(_nation_link(team, depth), _stm.get(team), depth, context.get('season_label'))}</td><td class="num">{r["j"]}</td>'
            f'<td class="num">{r["v"]}</td><td class="num">{r["n"]}</td><td class="num">{r["d"]}</td>'
            f'<td class="num">{r["bp"]}</td><td class="num">{r["bc"]}</td><td class="num">{r["bp"] - r["bc"]:+d}</td>'
            f'<td class="num"><b>{r["pts"]}</b></td></tr>' for i, (team, r) in enumerate(_ns_standings(stage), 1))
        note = ('<div class="match-note">Une seule manche (aller ou retour) est jouée cette saison : classement partiel '
                '(les points de l\'autre manche sont comptés l\'autre saison).</div>' if stage.get("kind") == "leg" else "")
        table_html = ('<table class="rank-table"><tr><th class="num">#</th><th>Équipe</th><th class="num">J</th>'
                      '<th class="num">V</th><th class="num">N</th><th class="num">D</th><th class="num">BP</th>'
                      f'<th class="num">BC</th><th class="num">Diff</th><th class="num">Pts</th></tr>{rows}</table>{note}')
    lines = []
    for m in matches:
        sc_bits = []
        for team in (m["home"], m["away"]):
            scorers = _match_scorers_lookup(events, team, m["id"])
            if scorers:
                sc_bits.append(f'<strong>{team}</strong> : {_scorers_label(scorers, seed=(m["id"], team), depth=depth)}')
        sc_html = (f'<div class="award-meta">{" · ".join(sc_bits)}</div>' if sc_bits else "")
        venue = ' <span class="award-meta">(terrain neutre)</span>' if m.get("neutral") else ""
        lines.append(f'<div style="padding:4px 0">{_nation_link(m["home"], depth)} <b style="margin:0 8px">{_match_link(m["id"], str(m["hs"]) + " - " + str(m["as"]), depth, context.get("season_label"))}</b> '
                     f'{_nation_link(m["away"], depth)}{venue}{sc_html}</div>')
    open_attr = " open" if stage.get("kind") == "cup" else ""
    return (f'<h3>{title}</h3><div class="card">{table_html}<details{open_attr} style="margin-top:8px"><summary>'
            f'{len(matches)} match{"s" if len(matches) > 1 else ""}</summary>{"".join(lines)}</details></div>')


def _ns_comp_page_html(key, title, stages, context, season_label, back_href):
    """v11.6.4 : page d'une compétition de l'onglet Sélections : une section par groupe / confrontation, classement + matchs."""
    nation_cont = {n.nom: getattr(n, "cont", "") for n in (context.get("nation_list") or [])}
    counters, parts = {}, []
    for st in stages:
        confed = ""
        if key != "nlrl":
            conts = [nation_cont.get(t, "") for t in st.get("teams") or []]
            conts = [c for c in conts if c]
            confed = max(set(conts), key=conts.count) if conts else ""
        group = (confed, st.get("kind") == "cup")
        counters[group] = counters.get(group, 0) + 1
        parts.append(_ns_stage_html(st, _ns_stage_title(st, counters[group], confed), context))
    n_matches = sum(len(st.get("matches") or []) for st in stages)
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{title} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <a class="back-link" href="{back_href}">&larr; Sélections — saison {season_label}</a>
  <h1>{title}</h1>
  <div class="subtitle">Saison {season_label} &middot; {len(stages)} étape{"s" if len(stages) > 1 else ""} &middot; {n_matches} matchs</div>
  {"".join(parts)}
  <footer>ProFootball2026 — qualifications et Ligue des Nations</footer>
</div>
</body>
</html>
"""


def _ns_index_body_html(stages_by_comp, national_comp_files, folder, slug):
    """v11.6.4 : corps de l'onglet Sélections : tournois finaux de la saison, puis qualifications / Ligue des Nations."""
    final_cards = "".join(
        f'<a class="card card-link" href="competitions/{filename}"><span class="click-hint">Voir le détail &rarr;</span>'
        f'<b>{comp.get("label", "")} {comp.get("annee", "")}</b><br/>'
        f'<span class="badge badge-champion">Vainqueur : {comp.get("champion", "")}</span></a>'
        for filename, comp in national_comp_files or [])
    qual_cards = ""
    for key, title, _prefix in _NS_COMPETITIONS:
        stages = stages_by_comp.get(key)
        if not stages:
            continue
        n_matches = sum(len(st.get("matches") or []) for st in stages)
        qual_cards += (f'<a class="card card-link" href="{folder}/{key}_{slug}.html"><span class="click-hint">Voir les matchs et '
                       f'classements &rarr;</span><b>{title}</b><br/><span class="award-meta">{len(stages)} étape'
                       f'{"s" if len(stages) > 1 else ""} &middot; {n_matches} matchs</span></a>')
    body = ""
    if final_cards:
        body += f'<h2>Tournois finaux de la saison</h2><div class="grid-2">{final_cards}</div>'
    if qual_cards:
        body += f'<h2>Qualifications et Ligue des Nations</h2><div class="grid-2">{qual_cards}</div>'
    return body or '<div class="card">Aucune compétition de sélections cette saison.</div>'


# v12.5.2 : ---- Onglet « U21 » du résumé de saison : Youth League + championnats U21 nationaux ----
# Source : context["u21_history"] (liste de résumés u21_competitions.play_season, un par saison) ; on prend celui de la saison affichée.
# Les pages réutilisent les affichages existants : Youth League = page de la Ligue des Champions (_competition_detail_html),
# championnats U21 = page des championnats séniors (_league_detail_html / _write_league_chain). Ici : simples adaptateurs de données.
def _u21_summary_for(context, season_label):
    # v12.5.2
    for _s in reversed(context.get("u21_history") or []):
        if _s.get("season") == season_label:
            return _s
    return None


def _u21_league_key(country):
    # v12.5.2 : clé « championnat » d'un championnat U21 national (sert au nom de fichier u21/<clé>_d1_<saison>.html)
    return "u21_" + _club_slug(country or "inconnu")


def _u21_youth_detail(yl):
    """v12.5.2 : résumé Youth League -> dict au format de ucl_detail (champion, finaliste, finale, groups, tours)."""
    _round_keys = {"Finale": "finale", "Demi-finales": "demi", "Quarts de finale": "quarts",
                   "Huitièmes de finale": "huitiemes", "Tour préliminaire": "playoffs"}

    def _event(w, l, sc, mid=None):   # v12.5.2 : + match_id (anciennes sauvegardes : absent -> pas de buteurs)
        sc = str(sc)
        pen = "t.a.b." in sc
        pscore = sc.split("(", 1)[1].split(" t.a.b", 1)[0].strip() if pen and "(" in sc else None
        ev = {"winner": w, "loser": l, "score": sc.split(" (", 1)[0], "penalties": pen,
              "penalty_score": pscore, "match_ids": [mid] if mid is not None else None}
        # v12.6.4 : tireurs de la séance de tirs au but (absents des anciennes sauvegardes)
        _sh = (yl.get("penalty_shooters") or {}).get(mid) if pen else None
        if _sh and _sh.get(w) and _sh.get(l):
            ev["penalty_shooters"] = {"winner": _sh[w], "loser": _sh[l]}
        return ev

    detail = {"champion": yl["champion"], "finaliste": yl.get("finalist") or "",
              "finale": {"score": "", "penalties": False, "match_ids": None}}
    for label, results in yl.get("rounds") or []:
        key = _round_keys.get(label)
        events = [_event(*r) for r in results]   # v12.5.2 : (w, l, sc) ou (w, l, sc, match_id)
        if key == "finale":
            if events:
                detail["finale"] = {k: events[0][k] for k in ("score", "penalties", "penalty_score", "match_ids")}
                # v12.6.4 : tireurs de la finale (+ champion / finaliste, lus par _competition_detail_html)
                if events[0].get("penalty_shooters"):
                    detail["finale"]["penalty_shooters"] = events[0]["penalty_shooters"]
                detail["finale"].update(champion=yl["champion"], finaliste=yl.get("finalist") or "")
        elif key:
            detail[key] = events
    if yl.get("groups"):
        detail["groups"] = [
            {"name": f"Poule {i}", "table": [{"rank": r, "name": t["name"], "points": t["points"], "matches": t.get("matches")}   # v12.6.7 : survol
                                               for r, t in enumerate(g, start=1)]}
            for i, g in enumerate(yl["groups"], start=1)]
    # v12.6.3 : équipe et joueur de la compétition (absents des résumés d'avant la 12.6.3 : section masquée)
    detail["team_of_competition"] = yl.get("team_of_competition")
    detail["player_of_competition"] = yl.get("player_of_competition")
    return detail


def _u21_league_detail(entry):
    """v12.5.2 : résumé d'un championnat U21 national -> dict au format d'un championnat sénior (label, champion, table, groups)."""
    country = entry.get("country") or "?"
    rows = [{"rank": r["rank"], "name": r["name"], "points": r["points"], "matches": r.get("matches")}   # v12.6.7 : survol
            for r in entry.get("table") or []]
    groups, cur = [], []
    for r in rows:
        if r["rank"] == 1 and cur:
            groups.append(cur)
            cur = []
        cur.append(r)
    if cur:
        groups.append(cur)
    detail = {"label": f"Championnat U21 ({country})", "champion": entry["champion"], "table": rows, "featured": False}
    if len(groups) > 1:   # pays scindé en poules : un classement par poule, comme les divisions multi-groupes séniors
        detail["groups"] = [{"name": f"Poule {i}", "table": g} for i, g in enumerate(groups, start=1)]
    # v12.6.3 : équipe et joueur de la compétition (absents des résumés d'avant la 12.6.3 : section masquée)
    detail["team_of_competition"] = entry.get("team_of_competition")
    detail["player_of_competition"] = entry.get("player_of_competition")
    return detail


# v12.6.2 : + u21n_summary : section « Compétitions internationales (sélections) » (ancien onglet « Sél. U21 », supprimé)
def _u21_index_body_html(summary, folder, slug, u21n_summary=None):
    """v12.5.2 : corps de l'onglet U21 : carte de la Youth League (comme les coupes d'Europe de l'Accueil), puis une carte par
    championnat U21 (comme _domestic_league_card). Noms en texte simple : une carte est déjà un lien."""
    summary = summary or {}
    _sel_cards = _u21n_index_body_html(u21n_summary, "u21n", slug)
    if not summary.get("youth_league") and not summary.get("national") and not _sel_cards:
        return '<div class="card">Aucune compétition U21 cette saison (aucune équipe U21 n\'a pu aligner un onze complet).</div>'
    body = ""
    yl = summary.get("youth_league")
    if yl:
        fin = (f'<span class="badge badge-finalist">Finaliste : {_esc(yl["finalist"])}</span>' if yl.get("finalist") else "")
        # v12.6.2 : le titre mène à la fiche Youth League (mode viewer)
        _yl_h2 = '<a href="u21_youth/youth_league.html">Youth League</a>' if _U21_FICHES_ON else "Youth League"
        body += (f'<h2>{_yl_h2}</h2><a class="card card-link" href="{folder}/youth_league_{slug}.html">'
                 f'<span class="click-hint">Voir le détail &rarr;</span><b>Youth League</b><br/>'
                 f'<span class="badge badge-champion">Vainqueur : {_esc(yl["champion"])}</span> {fin}</a>')   # v12.6.2 : espace entre les badges
    # v12.6.2 : chaque carte de championnat U21 a un lien explicite vers la fiche du championnat (mode viewer)
    cards = "".join(
        # v12.6.6 : le bouton « Fiche du championnat → » sous les cartes de championnats U21 est supprimé (le titre de la carte y mène déjà)
        '<div>' + _domestic_league_card(_u21_league_key(e.get("country")), _u21_league_detail(e), folder, slug) + '</div>'
        for e in sorted(summary.get("national") or [], key=lambda e: e.get("country") or ""))
    if cards:
        body += f'<h2>Championnats U21 nationaux</h2><div class="grid-2">{cards}</div>'
    if _sel_cards:   # v12.6.2
        body += f'<h2>Compétitions internationales (sélections)</h2>{_sel_cards}'
    return body


def _season_tab_bar_html(active, tabs):
    """tabs : liste de (clé, libellé, href). `active` : clé de l'onglet courant."""
    links = "".join(
        f'<a class="club-tab{" active" if key == active else ""}" href="{href}">{label}</a>'
        for key, label, href in tabs
    )
    return f'<div class="club-tabs">{links}</div>'


def _season_tab_page_html(title, subtitle, season_label, tabs_html, body, with_sort=False, extra_js=""):
    """Coquille commune des nouveaux onglets du résumé de saison."""
    sort_js = (_SORT_JS if with_sort else "") + extra_js
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>{title} — Saison {season_label}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="container">
  <h1>Saison {season_label}</h1>
  <div class="subtitle">{subtitle}</div>
  {tabs_html}
  {body}
  <footer>ProFootball2026 — rapport de saison</footer>
</div>
{sort_js}
</body>
</html>
"""


def _fmt_money2(value):
    """Montant en M€ arrondi à 2 décimales (11.1.9 : 0.00)."""
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return str(value)


def _leagues_ranking_html(domestic_leagues, club_list, season_label, leagues_dir_name, slug,
                          link_players=True, club_uefa=None):   # v13.0.7 : + club_uefa (registre du classement UEFA)
    """Onglet Championnats (11.1.9) : une carte pleine largeur par première
    division — nom (lien vers la fiche du championnat), champion, meilleur joueur,
    meilleur entraîneur, niveau UEFA moyen des clubs de D1. Triées par niveau UEFA
    moyen par défaut ; bouton « Trier par » à liste déroulante."""
    nv_by_club = {c.nom: getattr(c, "uefa", c.nv) for c in (club_list or [])}   # v13.0.0 : valeur UEFA (5 saisons) et non plus la note de niveau

    def _pl(name):
        return _player_link(name, depth=0) if link_players else _esc(name)

    # v13.0.7 : la valeur d'un championnat = sa VALEUR D'ASSOCIATION (la même que celle de l'onglet « Évolution » de sa fiche et que celle qui
    # fixe ses places européennes), et non plus la moyenne des valeurs UEFA de ses clubs (incohérente avec l'onglet Évolution).
    # Repli sur l'ancienne moyenne si le registre n'a pas encore de valeur d'association pour la saison affichée.
    _country_of = {k: c for k, _n, c in league_registry.LEAGUE_INFO}
    if isinstance(club_uefa, dict):
        uefa_coef.set_context(club_uefa, season_label)
    _assoc_ranks, _ = uefa_coef.assoc_rank_history() if isinstance(club_uefa, dict) else ({}, {})
    _assoc_season = {}
    for _k, _c in _country_of.items():
        _h = next((h for h in uefa_coef.assoc_history(_c)["hist"] if h["season"] == season_label), None) if isinstance(club_uefa, dict) else None
        if _h:
            _assoc_season[_k] = _h["value"]
    data = []
    for key, detail in domestic_leagues.items():
        names = [r["name"] for r in (detail.get("table") or [])]
        nvs = [nv_by_club[n] for n in names if n in nv_by_club]
        avg = _assoc_season.get(key, sum(nvs) / len(nvs) if nvs else 0.0)
        data.append((avg, key, detail))
    data.sort(key=lambda t: (-t[0], t[2].get("label", "")))

    rows = []
    for i, (avg, key, detail) in enumerate(data, start=1):
        href = f"{leagues_dir_name}/{key}_d1_{slug}.html"

        potc = detail.get("player_of_competition")
        if potc:
            player_cell = (f"{_pl(potc['name'])}<small>{_club_link_plain(potc['club'], depth=0)}"
                           f" &middot; {potc['note']} / 100</small>")
            player_note = potc.get("note") or 0
        else:
            player_cell, player_note = "—", 0

        coach_rec = detail.get("coach_of_the_season")
        if coach_rec:
            coach_cell = (f"{_coach_link_plain(coach_rec['name'], depth=0)}"
                          f"<small>{_club_link_plain(coach_rec['club'], depth=0)}"
                          f" &middot; {coach_rec.get('note', '')} / 100</small>")
            coach_note = coach_rec.get("note") or 0
        else:
            coach_cell, coach_note = "—", 0

        rows.append(_team_row_html(
            i, f'<a href="{href}">{detail["label"]}</a>',
            {"nom": detail["label"], "niveau": f"{avg:.2f}", "joueur": player_note, "coach": coach_note},   # v13.0.7 : "niveau" = valeur UEFA du championnat
            [("Champion", _club_link(detail["champion"], depth=0)),
             ("Meilleur joueur", player_cell),
             ("Meilleur entraîneur", coach_cell),
             ("Valeur UEFA du championnat", f"{avg:.0f}")],   # v13.0.7 : valeur d'association (cohérente avec l'onglet Évolution)
            extra_class="league-row",
        ))
    sort_box = _sortable_cards_html("leagues-cards", "".join(rows), [
        ("niveau", "Valeur UEFA du championnat", "number", True),   # v13.0.7
        ("joueur", "Note du meilleur joueur", "number", False),
        ("coach", "Note du meilleur entraîneur", "number", False),
        ("nom", "Nom du championnat", "string", False),
    ])
    return f"""
  <h2>{len(data)} championnats de première division</h2>
  {sort_box}
"""



_CARD_SORT_JS = """
<script>
function initCardSort(id) {
  const box = document.getElementById(id);
  const list = box.querySelector('.team-rows');
  const btn = box.querySelector('.sort-btn');
  const menu = box.querySelector('.sort-menu');
  const dirBtn = box.querySelector('.sort-dir');
  const options = Array.from(menu.querySelectorAll('button'));
  const state = { key: null, type: 'number', dir: -1 };
  function apply() {
    const key = state.key;
    const cards = Array.from(list.children);
    cards.sort((a, b) => {
      let x = a.dataset[key], y = b.dataset[key], r;
      if (state.type === 'number') r = (parseFloat(x) || 0) - (parseFloat(y) || 0);
      else r = x.localeCompare(y, 'fr', { sensitivity: 'base' });
      if (r === 0) r = (parseFloat(b.dataset.niveau ?? b.dataset.valeur) || 0) - (parseFloat(a.dataset.niveau ?? a.dataset.valeur) || 0);
      return r * state.dir;
    });
    const frag = document.createDocumentFragment();
    cards.forEach((c, i) => { frag.appendChild(c); c.querySelector('.row-pos').textContent = i + 1; });
    list.appendChild(frag);
    dirBtn.textContent = state.dir === -1 ? (state.type === 'number' ? '\\u2193 Décroissant' : '\\u2193 Z \\u2192 A') : (state.type === 'number' ? '\\u2191 Croissant' : '\\u2191 A \\u2192 Z');
  }
  function choose(opt, keepDir) {
    state.key = opt.dataset.key; state.type = opt.dataset.type;
    if (!keepDir) state.dir = state.type === 'number' ? -1 : 1;
    options.forEach(o => o.classList.toggle('active', o === opt));
    // v12.2.0 : champs masqués selon le tri (data-hide) + cartes compactes
    const hide = (opt.dataset.hide || '').split(',').filter(Boolean);
    box.classList.toggle('compact-cards', hide.length > 0);
    list.querySelectorAll('.row-field[data-field]').forEach(f => { f.style.display = hide.includes(f.dataset.field) ? 'none' : ''; });
    btn.textContent = 'Trier par : ' + opt.dataset.label + ' \\u25BE';
    menu.classList.remove('open');
    apply();
  }
  btn.addEventListener('click', e => { e.stopPropagation(); menu.classList.toggle('open'); });
  document.addEventListener('click', () => menu.classList.remove('open'));
  options.forEach(o => o.addEventListener('click', () => choose(o, false)));
  dirBtn.addEventListener('click', () => { state.dir = -state.dir; apply(); });
  choose(options.find(o => o.dataset.default) || options[0], false);
}
document.querySelectorAll('[data-card-sort]').forEach(b => initCardSort(b.id));
</script>
"""


def _sortable_cards_html(box_id, cards_html, sort_options):
    """Liste de cartes pleine largeur + bouton « Trier par » à liste déroulante.
    sort_options : liste de (clé data-*, libellé, type 'number'|'string', défaut?)."""
    default_attr = ' data-default="1"'
    # v12.2.0 : une option peut avoir un 5e élément (liste de clés data-field à masquer quand elle est choisie)
    items = "".join(
        f'<button type="button" data-key="{o[0]}" data-label="{o[1]}" data-type="{o[2]}"'
        f'{default_attr if o[3] else ""}'
        f'{" data-hide=" + chr(34) + ",".join(o[4]) + chr(34) if len(o) > 4 and o[4] else ""}>{o[1]}</button>'
        for o in sort_options
    )
    return f"""
  <div id="{box_id}" data-card-sort="1">
    <div class="sort-bar">
      <button type="button" class="sort-btn">Trier par ▾</button>
      <div class="sort-menu">{items}</div>
      <button type="button" class="sort-dir">↓ Décroissant</button>
    </div>
    <div class="team-rows">{cards_html}</div>
  </div>
"""


def _team_row_html(pos, name_html, data_attrs, fields, extra_class=""):
    """Une carte pleine largeur. fields : liste de (libellé, valeur HTML)."""
    attrs = " ".join(f'data-{k}="{_esc(str(v))}"' for k, v in data_attrs.items())
    # v12.2.0 : un champ peut porter une clé (3e élément) -> data-field, pour pouvoir le masquer selon le tri choisi
    cells = "".join(
        f'<div class="row-field"{f" data-field=" + chr(34) + f[2] + chr(34) if len(f) > 2 else ""}><span>{f[0]}</span>{f[1]}</div>'
        for f in fields)
    cls = f"team-row {extra_class}".strip()
    return (f'<div class="{cls}" {attrs}><div class="row-pos">{pos}</div>'
            f'<div class="row-name">{name_html}</div>{cells}</div>')


def _clear_link_registries():
    """Vide les ensembles alimentés par les fonctions de lien. En mode à la
    demande ils ne servent à rien (une fiche est toujours servable) : on les
    purge après chaque page pour qu'ils ne grossissent pas indéfiniment."""
    for _reg in (_LINKED_CLUBS, _LINKED_NATIONS, _LINKED_PLAYERS, _LINKED_COACHES,
                 _REFERENCED_CLUBS, _REFERENCED_NATIONS, _REFERENCED_COACHES):
        _reg.clear()


class LazySite:
    """Pages d'un rapport de saison, générées À LA DEMANDE au lieu d'être écrites
    sur disque (utilisé par viewer.py).

    On en passe une instance à generate_report(..., site=site) : au lieu de
    produire des milliers de fichiers .html, generate_report y enregistre
    seulement une "fabrique" par page (une fonction qui construira le HTML),
    ainsi que de quoi retrouver une fiche club/nation/joueur/coach à partir
    de son slug. Le HTML n'est construit que dans render(), donc seulement
    pour les pages réellement ouvertes.

    Les chemins sont relatifs au dossier de la saison, exactement comme les
    fichiers de l'ancien rapport statique (ex. "clubs/psg.html",
    "leagues/pl_d1_2026_2027.html"), si bien que tous les liens relatifs du
    HTML existant continuent de fonctionner tels quels.
    """

    def __init__(self):
        self.pages = {}       # chemin relatif -> fabrique () -> str
        self.entities = {}    # "clubs" | "nations" | "players" | "coaches" -> dict
        self.activate = None  # remet en place l'état global propre à CETTE saison
        # v11.9.0 : fabrique () -> liste d'entrées [type, nom, slug, info] pour la barre de recherche
        # globale du viewer (type : "j" joueur, "c" club, "e" entraîneur) ; renseignée par generate_report
        self.search_entries = None

    def add_page(self, relpath, factory):
        self.pages[relpath] = factory

    def add_entities(self, folder, lookup, render, not_found_kind, back_href, season_label):
        """lookup(slug) -> sujet ou None ; render(sujet) -> str."""
        self.entities[folder] = {
            "lookup": lookup, "render": render, "kind": not_found_kind,
            "back": back_href, "season_label": season_label,
        }

    def has(self, relpath):
        if relpath in self.pages:
            return True
        folder, _, filename = relpath.partition("/")
        return folder in self.entities and filename.endswith(".html") and "/" not in filename

    def render(self, relpath):
        """HTML de la page `relpath`, ou None si le chemin n'existe pas."""
        if self.activate is not None:
            self.activate()
        try:
            factory = self.pages.get(relpath)
            if factory is not None:
                return factory()
            folder, _, filename = relpath.partition("/")
            ent = self.entities.get(folder)
            if ent is None or not filename.endswith(".html") or "/" in filename:
                return None
            slug = filename[:-len(".html")]
            subject = ent["lookup"](slug)
            if subject is None:
                name = _SLUG_NAMES.get(folder, {}).get(slug, slug)
                return _not_found_page_html(ent["kind"], name, ent["season_label"], ent["back"])
            return ent["render"](subject)
        finally:
            _clear_link_registries()


# ---------------------------------------------------------------------------
# 11.1.16 : onglet Transferts -- « Meilleurs jeunes recrues » et « Plus gros flops »
# ---------------------------------------------------------------------------
# Réglages (11.1.16) :
_YOUNG_SIGNING_MAX_AGE = 21    # même plafond d'âge que le Golden Boy (players.py)
_YOUNG_SIGNING_TOP_N = 10
_FLOP_MIN_PRICE = 25           # M€ : en dessous, ce n'est pas un « achat cher » (même seuil que les gros transferts)
_FLOP_MIN_DROP = 5             # points de niveau (note) perdus depuis l'arrivée
_FLOP_TOP_N = 10


def _previous_season_label(label):
    """11.1.16 : "2027/2028" -> "2026/2027" ; None si le libellé n'est pas de ce format."""
    try:
        a, b = str(label).split("/")
        return f"{int(a) - 1}/{int(b) - 1}"
    except (ValueError, AttributeError):
        return None


def _season_note_of(p, label):
    """11.1.16 : niveau (note) du joueur pour la saison `label`, lu dans son
    season_history ; None s'il n'a pas d'entrée pour cette saison."""
    for h in reversed(getattr(p, "season_history", None) or []):
        if h.get("saison") == label:
            return h.get("note")
    return None


def _season_transfer_insights(player_list, season_label):
    """11.1.16 : calcule, pour l'onglet Transferts, deux classements à partir de
    Player.transfer_history et Player.season_history (aucune donnée nouvelle à
    stocker, donc compatible avec les anciennes sauvegardes) :

    - jeunes recrues : joueurs de <= 21 ans arrivés dans un club à ce mercato
      (payant OU libre), classés par niveau (note de la saison écoulée) puis
      valeur marchande -- les « Golden Boy en puissance » ;
    - flops : achats payants (>= _FLOP_MIN_PRICE M€) du mercato PRÉCÉDENT dont le
      niveau a baissé d'au moins _FLOP_MIN_DROP points depuis l'arrivée
      (niveau à l'arrivée = note de la saison précédente, niveau actuel = note
      de cette saison). Classés par montant x chute de niveau : plus l'achat
      était cher et plus le joueur a décliné, plus le flop est gros.

    Renvoie (jeunes, flops) : deux listes de dicts, déjà triées et tronquées."""
    prev_label = _previous_season_label(season_label)
    young, flops = [], []
    for p in (player_list or []):
        if getattr(p, "club", None) in (None, "Retraite"):
            continue
        history = getattr(p, "transfer_history", None) or []
        # --- jeunes recrues : dernier mouvement vers un club à CE mercato ---
        arrivals = [t for t in history
                    if t.get("saison") == season_label and t.get("vers") not in _NON_CLUB_NAMES]
        if arrivals:
            t = arrivals[-1]
            age = t.get("age")
            note = _season_note_of(p, season_label) or getattr(p, "note", 0) or 0
            if age is not None and age <= _YOUNG_SIGNING_MAX_AGE and note:
                young.append({"p": p, "t": t, "age": age, "note": note})
        # --- flops : dernier achat payant du mercato précédent ---
        if prev_label:
            bought = [t for t in history
                      if t.get("saison") == prev_label and (t.get("montant") or 0) >= _FLOP_MIN_PRICE
                      and t.get("vers") not in _NON_CLUB_NAMES]
            if bought:
                t = bought[-1]
                note_then = _season_note_of(p, prev_label)
                note_now = _season_note_of(p, season_label)
                if note_then is not None and note_now is not None and note_then - note_now >= _FLOP_MIN_DROP:
                    drop = note_then - note_now
                    flops.append({"p": p, "t": t, "note_then": note_then, "note_now": note_now,
                                  "drop": drop, "score": (t.get("montant") or 0) * drop})
    young.sort(key=lambda e: (e["note"], e["p"].valeur), reverse=True)
    flops.sort(key=lambda e: e["score"], reverse=True)
    return young[:_YOUNG_SIGNING_TOP_N], flops[:_FLOP_TOP_N]


def _young_signings_html(young):
    """11.1.16 : bloc « Meilleures jeunes recrues » (Golden Boy en puissance)."""
    if not young:
        return ""
    rows = "".join(
        f"<tr><td>{i + 1}</td><td>{_player_link(e['p'].name, depth=0)}</td>"
        f"<td>{e['age']}&nbsp;ans</td><td>{e['p'].post.abrv}</td>"
        f"<td>{_club_link(e['t']['de'], depth=0) if e['t'].get('de') not in _NON_CLUB_NAMES and e['t'].get('de') != '?' else (e['t'].get('de') or '—')}</td>"
        f"<td>{_club_link(e['t']['vers'], depth=0)}</td>"
        f"<td>{(_fmt_money2(e['t']['montant']) + '&nbsp;M€') if e['t'].get('montant') else 'Libre'}</td>"
        f"<td>{e['note']}</td><td>{e['p'].valeur}&nbsp;M€</td></tr>"
        for i, e in enumerate(young)
    )
    return f"""
        <h2>Les meilleures jeunes recrues (Golden Boy en puissance)</h2>
        <div class="award-meta">Joueurs de {_YOUNG_SIGNING_MAX_AGE}&nbsp;ans ou moins arrivés à ce mercato, classés par niveau puis par valeur.</div>
        <div class="card">
          <table>
            <tr><th>#</th><th>Joueur</th><th>Âge</th><th>Poste</th><th>Ancien club</th><th>Nouveau club</th>
                <th>Montant</th><th>Niveau</th><th>Valeur</th></tr>
            {rows}
          </table>
        </div>
        """


# v12.3.1 : ---- Top 10 des prêts les plus prometteurs (onglet Transferts du résumé) ----
_LOAN_TOP_N = 10   # v12.3.1 : nombre de prêts affichés dans le classement


def _top_loans_by_potential(player_list, n=_LOAN_TOP_N):
    """v12.3.1 : les `n` joueurs actuellement prêtés (Player.loan_parent renseigné, cf. loans.py)
    ayant le meilleur potentiel (plafond de valeur, cf. potential.py), à égalité la meilleure valeur.
    Renvoie une liste de dicts {p, parent, host, entry, pot}. Aucune donnée à stocker : tout est lu
    sur le joueur (compatible avec les anciennes sauvegardes sans prêt -> liste vide)."""
    out = []
    for p in (player_list or []):
        parent = getattr(p, "loan_parent", None)
        if parent is None or getattr(p, "club", None) in (None, "Retraite", "Libre"):
            continue
        hist = getattr(p, "loan_history", None) or []
        entry = hist[-1] if hist else {}
        out.append({"p": p, "parent": parent, "host": p.club, "entry": entry, "pot": potential.ensure(p)})
    out.sort(key=lambda e: (e["pot"], e["p"].valeur), reverse=True)
    return out[:n]


def _clause_cell(entry, loans_mod):
    """v12.3.5 : contenu de la colonne « Option d'achat » (— = aucune ; prix ; prix du potentiel pour un espoir de petit club)."""
    price = loans_mod._clause_price(entry)
    if price is None:
        return '<span class="muted">—</span>'
    # v12.3.6 : + « potentiel partiel » (jeune prometteur : prix à mi-chemin entre le standard et le potentiel)
    # v12.3.7 : prix en 0.00
    return f"{_fmt_money2(price)}&nbsp;M€" + (' <span class="muted">(potentiel)</span>' if entry.get("clause_type") == "potentiel"
                                   else ' <span class="muted">(potentiel partiel)</span>' if entry.get("clause_type") == "potentiel_partiel" else "")


def _top_loans_html(loans_top, season_label=""):
    """v12.3.1 : bloc « Les 10 prêts les plus prometteurs » (classés par potentiel)."""
    if not loans_top:
        return ""
    import loans as _loans_mod   # v12.3.1 : libellés des motifs de prêt
    rows = "".join(
        f"<tr><td>{i + 1}</td><td>{_player_link(e['p'].name, depth=0)}</td>"
        f"<td>{e['p'].age}&nbsp;ans</td><td>{e['p'].post.abrv}</td>"
        f"<td>{_club_link(e['parent'], depth=0)}</td><td>{_club_link(e['host'], depth=0)}</td>"
        f"<td>{_fmt_money2(e['p'].valeur)}&nbsp;M€</td><td><strong>{_fmt_money2(e['pot'])}&nbsp;M€</strong></td>"   # v12.3.7 : 0.00
        # v12.3.2 : prix de l'option d'achat ; v12.3.5 : « — » si le prêt n'en a pas, « (potentiel) » si prix du potentiel
        f"<td>{_clause_cell(e['entry'], _loans_mod)}</td>"
        f"<td>{_loans_mod.MOTIFS.get(e['entry'].get('motif'), '—')}"
        + (f" <span class=\"muted\">· groupe {e['entry']['groupe']}</span>" if e['entry'].get('groupe') else "")   # v12.3.4
        + "</td></tr>"
        for i, e in enumerate(loans_top)
    )
    return f"""
        <h2>Les {len(loans_top)} prêts les plus prometteurs</h2>
        <div class="award-meta">Joueurs actuellement prêtés (une saison, retour chez le club d'origine au prochain mercato), classés par potentiel (plafond de valeur).</div>
        <div class="card">
          <table>
            <tr><th>#</th><th>Joueur</th><th>Âge</th><th>Poste</th><th>Club d'origine</th><th>Prêté à</th>
                <th>Valeur</th><th>Potentiel</th><th>Option d'achat</th><th>Motif</th></tr>
            {rows}
          </table>
        </div>
        """


# v12.3.2 : ---- Options d'achat levées à la fin des prêts (onglet Transferts du résumé) ----
def _loan_buys_html(players, season_label):
    """v12.3.2 : tableau des joueurs définitivement achetés par leur club d'accueil à ce mercato (clause d'achat levée,
    cf. loans._buy_decision), triés par prix décroissant. Lu sur Player.loan_history (entrées `achat` de la saison)."""
    buys, seen = [], set()
    for p in (players or []):
        if id(p) in seen:
            continue
        seen.add(id(p))
        for l in getattr(p, "loan_history", None) or []:
            if l.get("achat") and l.get("retour") == season_label:
                buys.append((l.get("prix") or 0, p, l))
    if not buys:
        return ""
    buys.sort(key=lambda t: t[0], reverse=True)
    rows = "".join(
        f"<tr><td>{i + 1}</td><td>{_player_link(p.name, depth=0)}</td><td>{p.age}&nbsp;ans</td>"
        f"<td>{p.post.abrv}</td><td>{_club_link(l['de'], depth=0)}</td><td>{_club_link(l['vers'], depth=0)}"
        + (f' <span class="muted">· groupe {l["groupe"]}</span>' if l.get("groupe") else "")   # v12.3.4 : prix réduit du groupe
        + f"</td><td>{_fmt_money2(prix)}&nbsp;M€</td><td>{l.get('matchs') if l.get('matchs') is not None else '—'} m. · {l.get('buts') or 0} b.</td>"   # v12.3.7 : prix en 0.00
        f"<td>{round((l.get('envie') or 0) * 100)}&nbsp;%</td></tr>"
        for i, (prix, p, l) in enumerate(buys)
    )
    return f"""
        <h2>Les options d'achat levées (fin de prêt)</h2>
        <div class="award-meta">Joueurs achetés définitivement par leur club d'accueil : performances correctes pendant le prêt, envie de rester, et club propriétaire sans besoin de lui à son nouveau niveau.</div>
        <div class="card">
          <table>
            <tr><th>#</th><th>Joueur</th><th>Âge</th><th>Poste</th><th>Club d'origine</th><th>Acheté par</th>
                <th>Prix</th><th>Saison de prêt</th><th>Envie de rester</th></tr>
            {rows}
          </table>
        </div>
        """


def _transfer_flops_html(flops):
    """11.1.16 : bloc « Les plus gros flops de transfert »."""
    if not flops:
        return ""
    rows = "".join(
        f"<tr><td>{i + 1}</td><td>{_player_link(e['p'].name, depth=0)}</td>"
        f"<td>{_club_link(e['t']['vers'], depth=0)}</td>"
        f"<td>{_club_link(e['t']['de'], depth=0) if e['t'].get('de') not in _NON_CLUB_NAMES and e['t'].get('de') != '?' else (e['t'].get('de') or '—')}</td>"
        f"<td>{_fmt_money2(e['t']['montant'])}&nbsp;M€</td>"
        f"<td>{e['note_then']} &rarr; {e['note_now']}</td><td>&minus;{e['drop']}</td>"
        f"<td>{e['p'].valeur}&nbsp;M€</td></tr>"
        for i, e in enumerate(flops)
    )
    return f"""
        <h2>Les plus gros flops de transfert</h2>
        <div class="award-meta">Achats de {_FLOP_MIN_PRICE}&nbsp;M€ ou plus du mercato précédent dont le niveau a baissé d'au moins {_FLOP_MIN_DROP} points depuis l'arrivée, classés par montant &times; chute de niveau.</div>
        <div class="card">
          <table>
            <tr><th>#</th><th>Joueur</th><th>Club acheteur</th><th>Ancien club</th><th>Prix</th>
                <th>Niveau (arrivée &rarr; actuel)</th><th>Chute</th><th>Valeur actuelle</th></tr>
            {rows}
          </table>
        </div>
        """


# v12.13.1 : (bloc Révélation de la saison ci-dessous, avant « Transferts par motif »)
# v12.13.1 : ---- « Révélation de la saison » (onglet Futur) ----
# Jeunes de moins de 21 ans (20 ans ou moins) dont la valeur a progressé PLUS que la valeur attendue cette saison.
# Valeur attendue = potential.expected_step() appliquée à la valeur de la saison précédente (même trajectoire « moyenne »
# que la courbe théorique de l'onglet Évolution). Source : Player.season_history (aucune donnée nouvelle à stocker).
_REVELATION_MAX_AGE = 20      # v12.13.1 : « moins de 21 ans »
_REVELATION_MIN_SURPLUS = 1.0  # v12.13.1 : M€ au-dessus de la valeur attendue pour être cité
_REVELATION_TOP_N = 10         # v12.13.1


def _season_entry_of(p, label):
    """v12.13.1 : entrée de season_history du joueur pour la saison `label` (None si absente)."""
    for h in reversed(getattr(p, "season_history", None) or []):
        if h.get("saison") == label:
            return h
    return None


def _season_revelations(player_list, season_label):
    """v12.13.1 : [{p, age, club, prev, now, expected, surplus, plafond}] des jeunes qui dépassent leur valeur attendue,
    triés par écart décroissant (tronqués au top _REVELATION_TOP_N)."""
    prev_label = _previous_season_label(season_label)
    if not prev_label:
        return []
    out = []
    for p in (player_list or []):
        if getattr(p, "club", None) == "Retraite":
            continue
        cur, prev = _season_entry_of(p, season_label), _season_entry_of(p, prev_label)
        if not cur or not prev:
            continue
        age, v_prev, v_now = cur.get("age"), prev.get("valeur"), cur.get("valeur")
        if age is None or v_prev is None or v_now is None or age > _REVELATION_MAX_AGE:
            continue
        plafond = potential.ensure(p)
        expected = potential.expected_step(v_prev, age, p.post.abrv == "G", plafond)
        surplus = round(v_now - expected, 2)
        if surplus >= _REVELATION_MIN_SURPLUS:
            out.append({"p": p, "age": age, "club": cur.get("club"), "prev": v_prev, "now": v_now,
                        "expected": expected, "surplus": surplus, "plafond": plafond})
    out.sort(key=lambda e: (e["surplus"], e["now"]), reverse=True)
    return out[:_REVELATION_TOP_N]


def _revelations_html(revs):
    """v12.13.1 : bloc « Révélation de la saison »."""
    if not revs:
        return ""
    rows = "".join(
        f"<tr><td>{i + 1}</td><td>{_player_link(e['p'].name, depth=0)}</td><td>{e['age']}&nbsp;ans</td>"
        f"<td>{e['p'].post.abrv}</td>"
        f"<td>{_club_link(e['club'], depth=0) if e['club'] and e['club'] not in _NON_CLUB_NAMES else (e['club'] or '—')}</td>"
        f"<td class=\"num\">{e['prev']:g} &rarr; <b>{e['now']:g}</b>&nbsp;M€</td>"
        f"<td class=\"num\">{e['expected']:g}&nbsp;M€</td>"
        f"<td class=\"num\"><b>+{e['surplus']:g}</b>&nbsp;M€</td>"
        f"<td class=\"num\">{e['plafond']}&nbsp;M€</td></tr>"
        for i, e in enumerate(revs)
    )
    return f"""
        <h2>Révélation de la saison</h2>
        <div class="award-meta">Joueurs de moins de {_REVELATION_MAX_AGE + 1}&nbsp;ans dont la valeur a progressé plus que prévu cette saison
        (écart entre la valeur réelle et la valeur attendue d'après leur potentiel), classés par écart.</div>
        <div class="card" style="overflow-x:auto">
          <table>
            <tr><th>#</th><th>Joueur</th><th>Âge</th><th>Poste</th><th>Club</th><th class="num">Valeur (saison préc. &rarr; actuelle)</th>
                <th class="num">Valeur attendue</th><th class="num">Écart</th><th class="num">Potentiel</th></tr>
            {rows}
          </table>
        </div>
        """


# ---------------------------------------------------------------------------
# 11.1.17 : onglet Transferts -- « Transferts par motif »
# ---------------------------------------------------------------------------
# Groupes d'affichage, dans l'ordre : (clé de groupe, titre).
_MOTIF_GROUPS = (
    ("envie", "Départs voulus par le joueur"),
    ("club", "Recrutement piloté par le club"),
    ("vente", "Ventes et mercato"),
    ("contrat", "Fin de contrat et contrats résiliés"),
)

# clé de motif -> (groupe, libellé). Les clés « motif » existantes de
# Player.transfer_history sont réutilisées telles quelles (cf.
# _TRANSFER_MOTIF_LABELS) ; les clés ajoutées en 11.1.17 servent aux cas où
# le motif n'est pas stocké mais seulement lisible dans le champ « type ».
_MOTIF_CATEGORIES = {
    "temps_jeu": ("envie", "Manque de temps de jeu"),
    "ambition": ("envie", "Soif de trophées (ambition)"),
    "retour_pays": ("envie", "Retour au pays natal"),
    "reputation": ("envie", "Réputation"),
    "concurrence_poste": ("envie", "Concurrence de poste"),
    "brassard": ("envie", "Envie de brassard"),
    "poste_absent": ("envie", "Poste absent de la tactique"),
    "nouvelle_star": ("club", "Renfort de poste"),
    "doublure_avenir": ("club", "Doublure d'avenir"),
    "succession_rotation": ("club", "Succession / rotation"),
    "vente_dernier_an": ("vente", "Vente : dernière année de contrat"),
    "vente_mercato": ("vente", "Vente (mercato)"),
    "mercato": ("vente", "Transfert de mercato (sans motif précis)"),
    "fin_contrat": ("contrat", "Fin de contrat"),
    "agent_libre": ("contrat", "Agent libre recruté"),
    "surplus_effectif": ("contrat", "Contrat résilié (effectif plein)"),
    "option_achat": ("club", "Option d'achat levée (fin de prêt)"),   # v12.3.2
    # v12.12.0 : clause de rachat levée par le club formateur (cf. buyback.py)
    "clause_rachat": ("club", "Clause de rachat levée"),
    "autre": ("vente", "Autre mouvement"),
}

# Libellé entre parenthèses du type « Départ volontaire (...) » -> clé de motif.
_VOLUNTARY_TYPE_TO_MOTIF = {
    "temps de jeu": "temps_jeu", "ambition": "ambition", "retour au pays": "retour_pays",
    "réputation": "reputation", "concurrence de poste": "concurrence_poste",
    "brassard": "brassard", "poste absent de la tactique": "poste_absent",
}


def _transfer_motif_key(t):
    """11.1.17 : clé de motif (cf. _MOTIF_CATEGORIES) d'une entrée de
    Player.transfer_history. Motif explicite s'il est connu ; sinon déduit du
    libellé de type (les départs volontaires ne stockent pas leur motif, cf.
    players.py : seul le « type » est renseigné), comme _transfer_reason."""
    motif = t.get("motif")
    if motif in _MOTIF_CATEGORIES:
        return motif
    typ = t.get("type") or ""
    if typ.startswith("Départ volontaire (") and typ.endswith(")"):
        return _VOLUNTARY_TYPE_TO_MOTIF.get(typ[len("Départ volontaire ("):-1], "autre")
    if typ.startswith("Signature libre"):
        return "agent_libre"
    if typ.startswith("Transfert libre") or typ.startswith("Départ libre"):
        return "fin_contrat"
    if typ.startswith("Contrat résilié"):
        return "surplus_effectif"
    if typ.startswith("Transfert payant"):
        return "mercato"
    return "autre"


def _transfers_by_motif(players, season_label):
    """11.1.17 : agrège TOUS les mouvements de la saison (Player.transfer_history,
    entrées datées `season_label`) par motif -- et non plus seulement le top 10
    de context["top_transfers"], limité aux transferts > 25 M€. Renvoie une
    liste de dicts {key, group, label, count, paid, total, best} ; `best` =
    (montant, nom du joueur) du plus gros transfert du motif, ou None."""
    stats, seen = {}, set()
    for p in (players or []):
        if id(p) in seen:
            continue
        seen.add(id(p))
        for t in getattr(p, "transfer_history", None) or []:
            if t.get("saison") != season_label:
                continue
            key = _transfer_motif_key(t)
            montant = t.get("montant") or 0
            e = stats.setdefault(key, {"key": key, "group": _MOTIF_CATEGORIES[key][0],
                                       "label": _MOTIF_CATEGORIES[key][1],
                                       "count": 0, "paid": 0, "total": 0, "best": None})
            e["count"] += 1
            if montant > 0:
                e["paid"] += 1
                e["total"] += montant
                if e["best"] is None or montant > e["best"][0]:
                    e["best"] = (montant, p.name)
    return list(stats.values())


def _transfers_by_motif_html(entries):
    """11.1.17 : bloc « Transferts par motif » : un tableau groupé (départs voulus,
    recrutement club, ventes, contrats), chaque groupe avec son sous-total et
    ses motifs triés par nombre de mouvements décroissant."""
    total_count = sum(e["count"] for e in entries)
    if not total_count:
        return ""
    body = ""
    for gkey, gtitle in _MOTIF_GROUPS:
        items = sorted((e for e in entries if e["group"] == gkey),
                       key=lambda e: (-e["count"], e["label"]))
        if not items:
            continue
        g_count = sum(e["count"] for e in items)
        g_total = sum(e["total"] for e in items)
        body += (f'<tr><th colspan="6" style="text-align:left">{gtitle} &mdash; {g_count} mouvement(s) '
                 f'({g_count * 100 / total_count:.0f}&nbsp;%)'
                 f'{(" &middot; " + _fmt_money2(g_total) + "&nbsp;M€") if g_total else ""}</th></tr>')
        for e in items:
            best = (f"{_player_link(e['best'][1], depth=0)} ({_fmt_money2(e['best'][0])}&nbsp;M€)"
                    if e["best"] else "—")
            body += (f"<tr><td>{e['label']}</td><td>{e['count']}</td>"
                     f"<td>{e['count'] * 100 / total_count:.0f}&nbsp;%</td><td>{e['paid']}</td>"
                     f"<td>{(_fmt_money2(e['total']) + '&nbsp;M€') if e['total'] else '—'}</td>"
                     f"<td>{best}</td></tr>")
    return f"""
        <h2>Les transferts par motif</h2>
        <div class="award-meta">{total_count} mouvement(s) cette saison (transferts payants, libres, départs volontaires
          et contrats résiliés). Chaque mouvement est compté : un joueur libéré puis recruté par un autre club compte deux fois.</div>
        <div class="card">
          <table>
            <tr><th>Motif</th><th>Mouvements</th><th>Part</th><th>Payants</th><th>Montant total</th><th>Plus gros transfert</th></tr>
            {body}
          </table>
        </div>
        """


# ---------------------------------------------------------------------------
# 11.1.18 : onglet Capitanat -- « Capitaines de longue date »
# ---------------------------------------------------------------------------
# Source : Player.captain_history (captaincy.py : une entrée {saison, club, role}
# par saison et par brassard, « club » valant "Sélection <nation>" pour le
# brassard national). Aucune donnée nouvelle à stocker.
_LONG_CAPTAIN_MIN_SEASONS = 2    # en dessous, ce n'est pas encore « de longue date »
_LONG_CAPTAIN_TOP_N = 10
_SELECTION_PREFIX = "Sélection "


def _season_start_year(label):
    """11.1.18 : "2027/2028" -> 2027 ; None si le libellé est inexploitable."""
    try:
        return int(str(label).split("/")[0])
    except (ValueError, AttributeError):
        return None


def _captain_tenure(p, season_label, selection):
    """11.1.18 : durée du capitanat EN COURS de `p` à la saison `season_label`.

    Renvoie None si `p` n'était pas capitaine (rôle « Capitaine », pas
    vice-capitaine) à cette saison dans le périmètre demandé (`selection` False =
    brassard de club, True = brassard de sélection). Sinon un dict :
    {team, since, streak, total} -- l'équipe, la saison de la 1re nomination de
    la série en cours, le nombre de saisons CONSÉCUTIVES comme capitaine de CETTE
    équipe (une saison comme vice-capitaine, un trou ou un changement d'équipe
    interrompt la série) et le total de saisons de capitaine en carrière dans ce
    périmètre, toutes équipes confondues."""
    cur_year = _season_start_year(season_label)
    if cur_year is None:
        return None
    # Une entrée par (saison, équipe) : on déduplique au cas où la désignation
    # aurait été enregistrée deux fois pour la même saison.
    by_year = {}
    for h in getattr(p, "captain_history", None) or []:
        if h.get("role") != "Capitaine":
            continue
        team = h.get("club") or ""
        if team.startswith(_SELECTION_PREFIX) != selection:
            continue
        year = _season_start_year(h.get("saison"))
        if year is None or year > cur_year:
            continue
        by_year[year] = team
    if cur_year not in by_year:
        return None
    team = by_year[cur_year]
    first = cur_year
    while by_year.get(first - 1) == team:
        first -= 1
    return {"team": team[len(_SELECTION_PREFIX):] if selection else team,
            "since": f"{first}/{first + 1}", "streak": cur_year - first + 1, "total": len(by_year)}


def _long_serving_captains(players, season_label, selection):
    """11.1.18 : capitaines en poste (club ou sélection) depuis le plus longtemps,
    triés par durée de la série en cours, puis par total de carrière, puis par
    valeur marchande. Seules les séries >= _LONG_CAPTAIN_MIN_SEASONS comptent."""
    out, seen = [], set()
    for p in (players or []):
        if id(p) in seen:
            continue
        seen.add(id(p))
        info = _captain_tenure(p, season_label, selection)
        if info and info["streak"] >= _LONG_CAPTAIN_MIN_SEASONS:
            out.append({"p": p, **info})
    out.sort(key=lambda e: (-e["streak"], -e["total"], -(e["p"].valeur or 0), e["p"].name))
    return out[:_LONG_CAPTAIN_TOP_N]


def _long_serving_captains_html(entries, title, selection):
    """11.1.18 : tableau « Capitaines de longue date » (clubs ou sélections)."""
    if not entries:
        return ""
    team_link = _nation_link if selection else _club_link
    rows = "".join(
        f"<tr><td>{i + 1}</td><td>{_player_link(e['p'].name, depth=0)}</td>"
        f"<td>{team_link(e['team'], depth=0)}</td><td>{e['since']}</td>"
        f"<td>{e['streak']}&nbsp;saisons</td><td>{e['total']}&nbsp;saisons</td></tr>"
        for i, e in enumerate(entries)
    )
    return f"""
        <h2>{title}</h2>
        <div class="award-meta">Capitaines en poste depuis au moins {_LONG_CAPTAIN_MIN_SEASONS}&nbsp;saisons consécutives avec la même équipe.</div>
        <div class="card">
          <table>
            <tr><th>#</th><th>Capitaine</th><th>Équipe</th><th>Capitaine depuis</th>
                <th>Durée en poste</th><th>Total en carrière</th></tr>
            {rows}
          </table>
        </div>
        """


# ---------------------------------------------------------------------------
# 11.1.21 : onglet Négatif -- « Limogeages » : nombre maximal de lignes affichées
# (classées par niveau de l'équipe quittée). Mettre une grande valeur pour tout afficher.
SACKINGS_TOP_N = 15

# 11.1.19 : onglet Négatif -- « Clubs les plus touchés par les blessures » et
# « Clubs les plus sanctionnés »
# ---------------------------------------------------------------------------
# Source : Player.injury_history / Player.suspension_history (match.py), une
# entrée datée {saison, club, duree_matchs, ...} par blessure / suspension ; le
# « club » est celui du joueur AU MOMENT des faits. On agrège ici TOUTE la
# saison, alors que context["top_injuries"] / ["top_bans"] se limitent aux 10
# plus longues individuelles. Aucune donnée nouvelle à stocker.
_NEGATIVE_CLUBS_TOP_N = 10


def _club_negative_stats(players, season_label, history_attr, detail_key):
    """11.1.19 : agrège par club les entrées de `history_attr` datées
    `season_label`. Renvoie une liste de dicts {club, count, players, matches,
    worst} triée par matchs perdus décroissants (puis nombre d'événements, puis
    nom du club) ; `worst` = (durée, joueur, détail) du pire événement du club,
    `detail_key` étant la clé du libellé (« type » d'une blessure, « motif »
    d'une suspension). Les entrées sans `duree_matchs` (anciens formats) sont
    comptées mais pèsent 0 match."""
    stats, seen = {}, set()
    for p in (players or []):
        if id(p) in seen:
            continue
        seen.add(id(p))
        for h in getattr(p, history_attr, None) or []:
            club = h.get("club")
            if h.get("saison") != season_label or not club or club in _NON_CLUB_NAMES or club == "Suspendu":
                continue
            duree = h.get("duree_matchs") or 0
            e = stats.setdefault(club, {"club": club, "count": 0, "players": set(), "matches": 0, "worst": None})
            e["count"] += 1
            e["players"].add(p.name)
            e["matches"] += duree
            if e["worst"] is None or duree > e["worst"][0]:
                e["worst"] = (duree, p.name, h.get(detail_key) or "—")
    out = sorted(stats.values(), key=lambda e: (-e["matches"], -e["count"], e["club"]))
    return out[:_NEGATIVE_CLUBS_TOP_N]


def _club_negative_html(entries, title, note, count_label, matches_label, worst_label):
    """11.1.19 : tableau « clubs les plus touchés / sanctionnés » (top N)."""
    if not entries:
        return ""
    rows = "".join(
        f"<tr><td>{i + 1}</td><td>{_club_link(e['club'], depth=0)}</td>"
        f"<td>{e['count']}</td><td>{len(e['players'])}</td><td>{e['matches']}&nbsp;match(s)</td>"
        f"<td>{_player_link(e['worst'][1], depth=0)} &mdash; {e['worst'][0]}&nbsp;match(s) ({e['worst'][2]})</td></tr>"
        for i, e in enumerate(entries)
    )
    return f"""
        <h2>{title}</h2>
        <div class="award-meta">{note}</div>
        <div class="card">
          <table>
            <tr><th>#</th><th>Club</th><th>{count_label}</th><th>Joueurs concernés</th><th>{matches_label}</th><th>{worst_label}</th></tr>
            {rows}
          </table>
        </div>
        """


def generate_report(context, output_path, history=None, next_season_href=None,
                     player_list=None, coach_list=None, coach_list_pre_mercato=None,
                     winners=None, retired_players=None, site=None, former_players=None):
    """
    player_list / coach_list / winners (optionnels) : listes vivantes de la
      simulation (objets Player, Coach, TrophyCabinet) utilisées pour générer,
      pour chaque club référencé dans ce rapport, une fiche club cliquable
      (clubs/<slug>.html) avec son effectif + coach actuels, ses résultats
      dans toutes les compétitions disputées cette saison, et son palmarès
      complet sur toute l'histoire simulée.
    coach_list_pre_mercato (optionnel) : même chose que coach_list, mais AVANT
      le mercato des coachs/sélectionneurs de fin de saison (départs/arrivées).
      Utilisé de préférence à coach_list pour le bloc "Entraîneur"/"Sélectionneur"
      des fiches club/nation, afin d'y afficher le coach réellement en poste
      pendant cette saison (celui qui a pu remporter un titre) plutôt que son
      éventuel remplaçant déjà en place au moment de générer le rapport. Si
      absent (anciens appelants), on retombe sur coach_list.
    former_players (optionnel) : TOUS les joueurs retraités (liste `retired` de la
      simulation). Permet d'afficher, en bas de la fiche d'un entraîneur qui était
      joueur (became_coach), son carton "Passé de joueur" (carrière, distinctions,
      palmarès, records, historique des saisons).
    retired_players (optionnel) : objets Player (déjà .club == "Retraite")
      référencés par context["top_retirees"] — permet de générer quand même
      leur fiche joueur (players/<slug>.html), alors qu'ils ne font plus
      partie de player_list (effectifs actifs uniquement).
    context attend les clés :
      - season_label (str) : ex "2025/2026"
      - ucl / uel / uecl (tuple (champion_nom, finaliste_nom))
      - ucl_detail / uel_detail / uecl_detail (dict champion/finaliste/demi_finalistes)
      - leagues_champions (dict {label_ligue: champion_nom})
      - top_clubs (list of {"rank", "name", "nv"})
      - top_nations (list of {"rank", "name", "nv"})
      - player_awards (dict des trophées individuels de la saison, optionnel)
      - toty (liste des 11 joueurs de l'année, optionnel)
      - national_competitions (liste des compétitions de sélections disputées cette
        saison, optionnel — vide la plupart des saisons puisque Coupe du Monde/Euro/
        CAN/Copa América etc. ne se jouent pas tous les ans)
      - domestic_leagues (dict optionnel {clé_ligue: détail}) : chaque détail contient
        "label", "champion", "table" (classement complet), "team_of_competition",
        "player_of_competition", "featured" (grand championnat affiché en premier ou
        non) et "lower_division" (le même genre de dict pour la division inférieure,
        avec en plus "promoted"/"relegated", récursif jusqu'à la division 3 quand
        elle existe). Permet de générer une page de détail cliquable par championnat.
    history : liste de context déjà générés (pour tracer une courbe d'évolution
      du club n°1 actuel, si l'historique est disponible).
    site (optionnel) : instance de LazySite. Si fournie, RIEN n'est écrit sur
      disque : chaque page est enregistrée dans `site` sous forme de fabrique
      et n'est construite que quand `site.render(chemin)` est appelé (mode
      "viewer" : les fiches club/joueur/nation/coach sont créées au clic).
      Sans `site`, comportement historique : tous les fichiers .html sont
      écrits à côté de `output_path`.
    next_season_href : lien (relatif au fichier de sortie) vers le rapport de la
      saison suivante, optionnel. S'il est fourni, un bouton "Saison suivante"
      est ajouté en bas du rapport principal (le lien peut pointer vers un
      fichier pas encore généré : il deviendra actif une fois cette saison
      suivante simulée).
    """
    _former_idx = _former_players_index(former_players)
    _coaches_by_name = {}
    for _c in list(coach_list or []) + list(coach_list_pre_mercato or context.get("coach_list_pre_mercato") or []):
        _coaches_by_name.setdefault(_c.name, _c)
    _retired_all = list(former_players or [])
    _history_players = list(player_list or []) + list(retired_players or []) + _retired_all   # 10.9.0 : onglet Transferts
    # v11.8.1 : CORRECTION -- les joueurs retraités de la saison (retired_players = top_retirees_players) figurent AUSSI dans
    # former_players (liste `retired` complète) : ils étaient donc présents deux fois dans _history_players et leurs titres
    # comptés deux fois dans les classements « Titres » des compétitions (ex. Van Dijk : 2 titres de Premier League en 1 saison).
    # On dédoublonne par identité d'objet (deux joueurs homonymes distincts restent deux entrées).
    _seen_history_ids = set()
    _history_players = [_hp for _hp in _history_players
                        if id(_hp) not in _seen_history_ids and not _seen_history_ids.add(id(_hp))]
    _all_groups = football_groups.all_groups()
    # 6.0 : table des noms de sélections + liste vivante des coachs, pour que
    # les vues liées aux entraîneurs distinguent un club d'une sélection
    # (_team_link) et que la fiche nation puisse afficher son sélectionneur
    # (_nation_coach). Toute nation dirigée par un sélectionneur est en plus
    # référencée dans _LINKED_NATIONS pour que sa fiche soit bien générée :
    # sans ça, les liens "France", "Brésil"... de la liste des coachs
    # pointaient vers une page inexistante.
    _REFERENCED_CLUBS.clear()
    _REFERENCED_NATIONS.clear()
    _REFERENCED_COACHES.clear()

    def _activate_season_globals():
        """Positionne _NATION_NAMES et _COACH_LIST sur les valeurs de CETTE saison.
        Appelé ici, et à chaque page servie en mode à la demande (le viewer peut
        passer d'une saison à l'autre entre deux clics)."""
        _NATION_NAMES.clear()
        for _n in context.get("nation_list") or []:
            _NATION_NAMES.add(_n.nom)
        _COACH_LIST.clear()
        _COACH_LIST.extend(
            coach_list_pre_mercato or context.get("coach_list_pre_mercato")
            or coach_list or context.get("coach_list") or []
        )
        # v11.6.0 : sources des records de compétition de CETTE saison (contextes du plus ancien au plus récent,
        # sans doublon ; joueurs actifs + retraités ; entraîneurs)
        _comp_coaches = {}
        for _cc in list(coach_list or []) + list(coach_list_pre_mercato or context.get("coach_list_pre_mercato") or []):
            _comp_coaches.setdefault(_cc.name, _cc)
        _set_comp_source(_coach_contexts(history, context), _history_players, list(_comp_coaches.values()))
        # v13.5.0 : saison active pour la fiche de match (index recréé à la première utilisation) ; liens actifs en mode viewer seulement
        if _MATCH_ACTIVE["ctx"] is not context:   # l'index (et les fiches déjà assemblées) ne sont refaits que si la saison change
            _MATCH_ACTIVE["ctx"], _MATCH_ACTIVE["index"] = context, None
        _MATCH_ACTIVE["on"] = site is not None
        _MATCH_ACTIVE["season"] = context["season_label"]

    _activate_season_globals()
    # Priorité au coach d'AVANT mercato (cf. docstring de coach_list_pre_mercato
    # ci-dessus) : _COACH_LIST alimente _nation_coach(), donc le bloc
    # "Sélectionneur" de la fiche nation.
    for _c in _COACH_LIST:
        if getattr(_c, "team_type", "club") == "selection" and getattr(_c, "club", None) in _NATION_NAMES:
            _LINKED_NATIONS.add(_c.club)
    if site is None:
        globals()["_U21_FICHES_ON"] = False   # v12.6.1 : rapport statique : pas de fiches U21 dédiées

    # --- Fichiers de sortie ---
    season_label = context["season_label"]
    slug = _slug(season_label)
    main_filename = os.path.basename(output_path)
    out_dir = os.path.dirname(output_path) or "."
    comp_dir_name = "competitions"
    comp_dir = os.path.join(out_dir, comp_dir_name)
    leagues_dir_name = "leagues"
    leagues_dir = os.path.join(out_dir, leagues_dir_name)

    def _emit(relpath, factory):
        """Destination d'une page : écrite sur disque (comportement historique)
        ou simplement enregistrée dans `site` pour être construite plus tard."""
        if site is not None:
            site.add_page(relpath, factory)
            return
        html_page = factory()
        full_path = os.path.join(out_dir, *relpath.split("/"))
        os.makedirs(os.path.dirname(full_path) or ".", exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f_page:
            f_page.write(html_page)

    # En mode à la demande, aucune fiche n'est écrite : on peut donc rendre TOUS
    # les joueurs de l'index cliquables (l'ancienne limite de 500 n'existait que
    # pour éviter des dizaines de milliers de fichiers).
    _max_linked = None if site is None else 10 ** 9

    # --- Championnats nationaux (cliquables, avec classement complet, joueur/
    # équipe de la compétition, et accès aux divisions inférieures) ---
    domestic_leagues = context.get("domestic_leagues") or {}
    if domestic_leagues:
        featured_cards = "".join(
            _domestic_league_card(key, detail, leagues_dir_name, slug)
            for key, detail in domestic_leagues.items() if detail.get("featured")
        )
        other_options = "".join(
            _domestic_league_option(key, detail, leagues_dir_name, slug)
            for key, detail in domestic_leagues.items() if not detail.get("featured")
        )
        leagues_section = f"""
        <h2>Champions des grands championnats</h2>
        <div class="grid-2">{featured_cards}</div>
        """
        other_leagues_section = ""
        if other_options:
            other_leagues_section = f"""
            <h2>Autres championnats (petites ligues)</h2>
            <div class="card league-select-card">
              <label for="other-leagues-select">Choisir un championnat :</label>
              <select id="other-leagues-select" class="league-select"
                      onchange="if(this.value) window.location.href=this.value;">
                <option value="" selected disabled>— Sélectionner —</option>
                {other_options}
              </select>
            </div>
            """
    else:
        # Ancien format de secours, sans classement ni page de détail.
        leagues_rows = "".join(
            f"<tr><td>{label}</td><td>{_club_link(champion, depth=0)}</td></tr>"
            for label, champion in context["leagues_champions"].items()
        )
        leagues_section = f"""
        <h2>Champions des grands championnats</h2>
        <div class="card">
          <table><tr><th>Championnat</th><th>Champion</th></tr>{leagues_rows}</table>
        </div>
        """
        other_leagues_section = ""

    comp_files = {
        "ucl": (f"ucl_{slug}.html", "UEFA Champions League", context.get("ucl_detail")),
        "uel": (f"uel_{slug}.html", "UEFA Europa League", context.get("uel_detail")),
        "uecl": (f"uecl_{slug}.html", "UEFA Europa Conference League", context.get("uecl_detail")),
        # v11.6.2 : la Supercoupe d'Europe a aussi sa page de détail (finale, barrage, compositions)
        "usc": (f"usc_{slug}.html", "Supercoupe d'Europe (UEFA Super Cup)", context.get("usc_detail")),
    }

    def euro_cup_block(key, data):
        champion, finalist = data
        filename, title, detail = comp_files[key]
        href = f"{comp_dir_name}/{filename}"
        if detail:
            return f"""
            <a class="card card-link" href="{href}">
              <span class="click-hint">Voir le détail &rarr;</span>
              <b>{title}</b><br/>
              <span class="badge badge-champion">Vainqueur : {champion}</span>
              <span class="badge badge-finalist">Finaliste : {finalist}</span>
            </a>
            """
        return f"""
        <div class="card">
          <b>{title}</b><br/>
          <span class="badge badge-champion">Vainqueur : {_club_link(champion, depth=0)}</span>
          <span class="badge badge-finalist">Finaliste : {_club_link(finalist, depth=0)}</span>
        </div>
        """

    # --- Supercoupe d'Europe (UEFA Super Cup) ---
    usc_block = ""
    usc_data = context.get("usc")
    if usc_data:
        usc_champion, usc_finalist_name = usc_data
        if context.get("usc_detail"):
            usc_block = euro_cup_block("usc", (usc_champion, usc_finalist_name))   # v11.6.2 : carte cliquable vers la page de détail
        else:
            # v11.6.2 : anciens contextes (sans usc_detail) : le « finaliste » enregistré pouvait être le vainqueur lui-même
            _usc_fin = (f'<span class="badge badge-finalist">Finaliste : {_club_link(usc_finalist_name, depth=0)}</span>'
                        if usc_finalist_name != usc_champion else "")
            usc_block = f"""
        <div class="card">
          <b>Supercoupe d'Europe (UEFA Super Cup)</b><br/>
          <span class="badge badge-champion">Vainqueur : {_club_link(usc_champion, depth=0)}</span>
          {_usc_fin}
        </div>
        """

    # --- Trophées individuels ---
    awards = context.get("player_awards") or {}
    award_titles = {
        "balon_dor": "Ballon d'Or",
        "yashin": "Trophée Yashin (meilleur gardien)",
        "golden_boy": "Golden Boy (meilleur espoir)",
        "soulier_dor_mondial": "Soulier d'Or Mondial",
        "ballon_dor_africain": "Ballon d'Or Africain",
        "uefa_man_of_the_year": "UEFA Man of the Year",
        "puskas": "Prix Puskas (plus beau but)",
        "coach_of_the_year": "Coach of the Year (entraîneur de l'année)",
    }
    awards_dir_name = "awards"
    awards_dir = os.path.join(out_dir, awards_dir_name)
    award_files = []
    award_cards_parts = []
    for key, label in award_titles.items():
        award = awards.get(key)
        if not award:
            continue
        href = None
        if award.get("shortlist") or award.get("season_stats") or award.get("custom_stats"):
            filename = f"{key}_{slug}.html"
            href = f"{awards_dir_name}/{filename}"
            award_files.append((filename, label, award))
        award_cards_parts.append(_award_card(label, award, href=href))
    awards_html = "".join(award_cards_parts)
    awards_section = ""
    if awards_html:
        awards_section = f"""
        <h2>Trophées individuels de la saison</h2>
        <div class="grid-awards">{awards_html}</div>
        """

    # --- Onze de l'année ---
    toty_section = ""
    pitch_html = _toty_pitch_html(context.get("toty"), depth=0)
    if pitch_html:
        toty_section = f"""
        <h2>Onze de l'année (Team of the Year)</h2>
        {pitch_html}
        """

    # --- Compétitions de sélections nationales ---
    national_comps = context.get("national_competitions") or []
    national_comp_files = []
    national_section = ""
    if national_comps:
        blocks_parts = []
        for idx, comp in enumerate(national_comps):
            href = None
            if comp.get("champion_lineup") or comp.get("finaliste_lineup"):
                filename = f"{_slug(comp.get('label', 'competition'))}_{slug}_{idx}.html"
                href = f"{comp_dir_name}/{filename}"
                national_comp_files.append((filename, comp))
            blocks_parts.append(_national_comp_block(comp, href=href))
        blocks = "".join(blocks_parts)
        national_section = f"""
        <h2>Compétitions internationales (sélections)</h2>
        <div class="grid-2">{blocks}</div>
        """

    # --- Plus gros transferts de la saison ---
    # 10.3.0 "Envies des joueurs" : chaque transfert peut porter un motif
    # ("temps_jeu"/"reputation" pour un départ volontaire, absent/None pour
    # un tirage aléatoire classique) -- affiché en colonne dédiée pour
    # distinguer les deux origines de transfert d'un coup d'œil.
    # BUGFIX 10.3.6 : "concurrence_poste" et "brassard" (10.3.5 "Nouvelles
    # Envies") n'avaient jamais été ajoutés ici -- ces départs volontaires
    # s'affichaient donc avec un motif "—" au lieu de leur vrai libellé.
    # "ambition" (10.3.6) ajouté en même temps.
    _MOTIF_TRANSFERT_LABELS = {
        "temps_jeu": "Manque de temps de jeu",
        "reputation": "Réputation",
        "retour_pays": "Retour au pays natal",
        "concurrence_poste": "Concurrence de poste",
        "brassard": "Envie de brassard",
        "ambition": "Soif de trophées",
        # 10.3.7 "Demandes des Clubs" : transferts initiés PAR LE CLUB (cf.
        # club_recruitment.py), pas par une envie/un tirage du joueur lui-même.
        "nouvelle_star": "Recrutement club (renfort de poste)",
        "doublure_avenir": "Recrutement club (doublure d'avenir)",
        "succession_rotation": "Recrutement club (succession)",
        "option_achat": "Option d'achat levée (fin de prêt)",   # v12.3.2
        # v12.12.0 : clause de rachat levée par le club formateur (cf. buyback.py)
        "clause_rachat": "Clause de rachat levée",
    }
    def _motif_transfert_badge(t):
        return _MOTIF_TRANSFERT_LABELS.get(t.get("motif"), "—")

    top_transfers = context.get("top_transfers") or []
    transfers_section = ""
    if top_transfers:
        transfers_rows = "".join(
            f"<tr><td>{t['rank']}</td><td>{_player_link(t['name'], depth=0)}</td><td>{_club_link(t['old_club'], depth=0)}</td>"
            f"<td>{_club_link(t['new_club'], depth=0)}</td><td>{t['valeur']}&nbsp;M€</td><td>{_motif_transfert_badge(t)}</td></tr>"
            for t in top_transfers
        )
        transfers_section = f"""
        <h2>Les plus gros transferts de la saison</h2>
        <div class="card">
          <table>
            <tr><th>#</th><th>Joueur</th><th>Ancien club</th><th>Nouveau club</th><th>Montant</th><th>Motif</th></tr>
            {transfers_rows}
          </table>
        </div>
        """

    # --- 11.1.16 : meilleures jeunes recrues (Golden Boy en puissance) + plus gros flops ---
    _young_signings, _transfer_flops = _season_transfer_insights(player_list, season_label)
    young_signings_section = _young_signings_html(_young_signings)
    # 11.1.17 : transferts par motif (tous les mouvements de la saison, pas seulement le top 10)
    motif_section = _transfers_by_motif_html(_transfers_by_motif(_history_players, season_label))
    flops_section = _transfer_flops_html(_transfer_flops)
    # v12.3.1 : top 10 des prêts (meilleur potentiel) pour l'onglet Transferts
    loans_section = _top_loans_html(_top_loans_by_potential(player_list), season_label)
    # v12.3.2 : options d'achat levées à ce mercato (joueurs achetés définitivement par leur club d'accueil)
    loan_buys_section = _loan_buys_html(_history_players, season_label)
    # v12.13.1 : Révélation de la saison (onglet Futur)
    revelation_section = _revelations_html(_season_revelations(player_list, season_label))

    # --- Joueurs libres avec le plus de valeur ayant changé de club ---
    # (signature libre après une période sans club, transfert libre direct,
    # ou joueur quittant son club sans en retrouver un immédiatement).
    top_free_transfers = context.get("top_free_transfers") or []
    free_transfers_section = ""
    if top_free_transfers:
        free_transfers_rows = "".join(
            f"<tr><td>{t['rank']}</td><td>{_player_link(t['name'], depth=0)}</td><td>{_club_link(t['old_club'], depth=0)}</td>"
            f"<td>{_club_link(t['new_club'], depth=0)}</td><td>{t['valeur']}&nbsp;M€</td><td>{_motif_transfert_badge(t)}</td></tr>"
            for t in top_free_transfers
        )
        free_transfers_section = f"""
        <h2>Les joueurs libres avec le plus de valeur de la saison</h2>
        <div class="card">
          <table>
            <tr><th>#</th><th>Joueur</th><th>Ancien club</th><th>Nouveau club</th><th>Valeur</th><th>Motif</th></tr>
            {free_transfers_rows}
          </table>
        </div>
        """

    # --- Mouvements d'entraineurs de l'intersaison (top 10 par niveau) ---
    coach_moves = context.get("coach_moves") or []
    coach_moves_section = ""
    if coach_moves:
        coach_moves_rows = "".join(
            f"<tr><td>{m['rank']}</td><td>{_coach_link(m['name'], depth=0)}</td>"
            f"<td>{m.get('nat', '')}</td>"
            f"<td>{_team_link(m['from'], depth=0)}</td>"
            f"<td>{_team_link(m['to'], depth=0)}</td>"
            f"<td>{m.get('type', '')}</td><td>{m.get('level') if m.get('level') is not None else '—'}</td>"
            f"<td>{m.get('note', '')} / 100</td></tr>"
            for m in coach_moves
        )
        coach_moves_section = f"""
        <h2>Les mouvements d'entraîneurs de la saison</h2>
        <div class="award-meta">Classés par niveau de l'équipe rejointe.</div>
        <div class="card">
          <table>
            <tr><th>#</th><th>Entraîneur</th><th>Nationalité</th><th>Ancienne équipe</th>
                <th>Nouvelle équipe</th><th>Mouvement</th><th>Niveau de l'équipe</th><th>Niveau du coach</th></tr>
            {coach_moves_rows}
          </table>
        </div>
        """

    # --- 7.0 "Captain Update" : mouvements de capitanat de l'intersaison
    # (club puis sélection), même esprit que coach_moves ci-dessus. Seuls les
    # changements/premières nominations sont affichés (pas les simples
    # reconductions, trop nombreuses pour être lisibles saison après saison).
    def _captain_moves_section(moves, title):
        # Seuls les changements/premières nominations sont affichés (pas les
        # simples reconductions, trop nombreuses pour être lisibles saison
        # après saison), et seulement pour les 5 meilleures équipes (niveau
        # "level" = club.nv / nation.nv) concernées par un changement, pour
        # ne pas surcharger l'écran.
        notable = [m for m in (moves or []) if m.get("type") != "Reconduction"]
        if not notable:
            return ""
        top5 = sorted(notable, key=lambda m: m.get("level", 0), reverse=True)[:5]
        rows = "".join(
            f"<tr><td>{_team_link(m['club'], depth=0)}</td><td>{m.get('type', '')}</td>"
            f"<td>{_player_link(m['captain'], depth=0)}</td>"
            f"<td>{_player_link(m['vice_captain'], depth=0) if m.get('vice_captain') else '—'}</td>"
            f"<td>{m.get('text', '')}</td></tr>"
            for m in top5
        )
        return f"""
        <h2>{title}</h2>
        <div class="card">
          <table>
            <tr><th>Équipe</th><th>Mouvement</th><th>Capitaine</th><th>Vice-capitaine</th><th>Détail</th></tr>
            {rows}
          </table>
        </div>
        """

    captain_moves_section = _captain_moves_section(
        context.get("captain_moves"), "Les nouveaux capitaines des 5 meilleurs clubs de la saison")
    national_captain_moves_section = _captain_moves_section(
        context.get("national_captain_moves"), "Les nouveaux capitaines des 5 meilleures sélections de la saison")
    # 11.1.18 : capitaines de longue date (clubs puis sélections), d'après Player.captain_history
    long_captains_section = (
        _long_serving_captains_html(_long_serving_captains(player_list, season_label, False),
                                    "Les capitaines de longue date (clubs)", False)
        + _long_serving_captains_html(_long_serving_captains(player_list, season_label, True),
                                      "Les capitaines de longue date (sélections)", True))

    # --- Plus grosses blessures de la saison ---
    top_injuries = context.get("top_injuries") or []
    injuries_section = ""
    if top_injuries:
        injuries_rows = "".join(
            f"<tr><td>{i['rank']}</td><td>{_player_link(i['name'], depth=0)}</td><td>{i['post']}</td><td>{_club_link(i['club'], depth=0)}</td>"
            f"<td>{i.get('type', 'Blessure')}</td><td>{i.get('zone', '?')}</td><td>{i.get('gravite', '?')}</td>"
            f"<td>{i.get('duree_matchs', i.get('duree_mois', '?'))} match(s)</td></tr>"
            for i in top_injuries
        )
        injuries_section = f"""
        <h2>Blessures les plus longues de la saison</h2>
        <div class="card">
          <table>
            <tr><th>#</th><th>Joueur</th><th>Poste</th><th>Club</th><th>Type</th><th>Zone</th><th>Gravité</th><th>Indisponibilité</th></tr>
            {injuries_rows}
          </table>
        </div>
        """

    # --- v13.7.9 : BILAN DES SUSPENSIONS DE LA SAISON (toutes les entrées datées de la saison dans suspension_history, cartons compris) ---
    _sus_counts, _sus_matches = {}, 0
    _sus_players = set()
    for _hp in _history_players:
        for _s in getattr(_hp, "suspension_history", None) or ():
            if _s.get("saison") != season_label:
                continue
            _motif = str(_s.get("motif") or "")
            _cat = ("Cartons rouges directs" if _motif.startswith("Carton rouge direct") else
                    "Cartons rouges (2e jaune)" if _motif.startswith("Carton rouge (2e jaune)") else
                    "Cumuls de cartons jaunes" if _motif.startswith("Cumul de cartons jaunes") else "Autres sanctions (écarts de conduite, dopage...)")
            _sus_counts[_cat] = _sus_counts.get(_cat, 0) + 1
            _sus_matches += _s.get("duree_matchs") or 0
            _sus_players.add(id(_hp))
    sus_summary_section = ""
    if _sus_counts:
        _rows = "".join(f"<tr><td>{_c}</td><td class=\"num\">{_sus_counts[_c]}</td></tr>" for _c in ("Cartons rouges directs", "Cartons rouges (2e jaune)", "Cumuls de cartons jaunes", "Autres sanctions (écarts de conduite, dopage...)") if _c in _sus_counts)
        sus_summary_section = f"""
        <h2>Bilan des suspensions de la saison</h2>
        <div class="card">
          <table><tr><th>Type</th><th class="num">Suspensions</th></tr>{_rows}
          <tr><td><b>Total</b></td><td class="num"><b>{sum(_sus_counts.values())}</b></td></tr></table>
          <div class="match-note">{len(_sus_players)} joueurs sanctionnés, {_sus_matches} matchs de suspension au total (clubs et sélections, toutes ligues).</div>
        </div>
        """

    # --- Suspensions / interdictions de jouer de la saison ---
    top_bans = context.get("top_bans") or []
    bans_section = ""
    if top_bans:
        bans_rows = "".join(
            f"<tr><td>{s['rank']}</td><td>{_player_link(s['name'], depth=0)}</td><td>{s['post']}</td><td>{_club_link(s['club'], depth=0)}</td>"
            f"<td>{s.get('duree_matchs', s.get('duree_ans'))}{' match(s)' if 'duree_matchs' in s else ' an(s)'}</td>"
            f"<td>{s.get('gravite', '?')}</td><td>{s['motif']}</td></tr>"
            for s in top_bans
        )
        bans_section = f"""
        <h2>Interdictions de jouer de la saison</h2>
        <div class="card">
          <table>
            <tr><th>#</th><th>Joueur</th><th>Poste</th><th>Club</th><th>Durée</th><th>Gravité</th><th>Motif</th></tr>
            {bans_rows}
          </table>
        </div>
        """

    # --- 11.1.19 : clubs les plus touchés par les blessures / les plus sanctionnés ---
    injured_clubs_section = _club_negative_html(
        _club_negative_stats(_history_players, season_label, "injury_history", "type"),
        "Les clubs les plus touchés par les blessures",
        "Classés par nombre total de matchs d'indisponibilité cumulés par leurs joueurs cette saison.",
        "Blessures", "Matchs manqués", "Plus longue blessure")
    sanctioned_clubs_section = _club_negative_html(
        _club_negative_stats(_history_players, season_label, "suspension_history", "motif"),
        "Les clubs les plus sanctionnés",
        "Classés par nombre total de matchs de suspension cumulés par leurs joueurs cette saison.",
        "Suspensions", "Matchs de suspension", "Plus lourde sanction")

    # --- 11.1.21 : limogeages de la saison (entraîneurs de club + sélectionneurs), avec la raison ---
    coach_sackings = context.get("coach_sackings") or []
    sackings_section = ""
    if coach_sackings:
        _shown = coach_sackings[:SACKINGS_TOP_N]
        _sackings_rows = "".join(
            f"<tr><td>{i}</td><td>{_coach_link(s['name'], depth=0)}</td>"
            f"<td>{s.get('nat', '')}</td>"
            f"<td>{_team_link(s['team'], depth=0)}</td>"
            f"<td>{'Sélection' if s.get('kind') == 'selection' else 'Club'}</td>"
            f"<td>{s.get('reason', '—')}</td>"
            f"<td>{s.get('note', '')} / 100</td></tr>"
            for i, s in enumerate(_shown, start=1)
        )
        _total = len(coach_sackings)
        _plural = "s" if _total > 1 else ""
        _subtitle = (f"{_total} limogeage{_plural} cette saison"
                     + (f", les {len(_shown)} concernant les équipes de plus haut niveau." if _total > len(_shown) else "."))
        sackings_section = f"""
        <h2>Les limogeages de la saison</h2>
        <div class="award-meta">{_subtitle}</div>
        <div class="card">
          <table>
            <tr><th>#</th><th>Entraîneur</th><th>Nationalité</th><th>Équipe quittée</th>
                <th>Type</th><th>Raison</th><th>Niveau du coach</th></tr>
            {_sackings_rows}
          </table>
        </div>
        """

    # --- Clubs les plus dépensiers de la saison ---
    top_spenders = context.get("top_spenders") or []
    spenders_section = ""
    if top_spenders:
        spenders_rows = "".join(
            f"<tr><td>{c['rank']}</td><td>{_club_link(c['club'], depth=0)}</td><td>{_fmt_money2(c['total'])}&nbsp;M€</td></tr>"
            for c in top_spenders
        )
        spenders_section = f"""
        <h2>Clubs les plus dépensiers de la saison</h2>
        <div class="card">
          <table>
            <tr><th>#</th><th>Club</th><th>Total dépensé</th></tr>
            {spenders_rows}
          </table>
        </div>
        """

    # --- Départs à la retraite de la saison (triés par Prime = pval, la
    # valeur atteinte au pic de carrière — cf. run_simulation.py, colonne non
    # affichée, seulement utilisée pour le tri) : top 10. Chaque nom est lié
    # à sa fiche joueur (générée même si le joueur n'est plus dans
    # player_list, cf. paramètre retired_players ci-dessus). La colonne
    # Reconversion affiche simplement le club trouvé (ou "Libre"/"—").
    top_retirees = context.get("top_retirees") or []
    retirees_section = ""
    if top_retirees:
        def _retiree_reconversion_cell(r):
            if not r.get("became_coach"):
                return "—"
            if r.get("coach_club"):
                return _club_link(r["coach_club"], depth=0)
            return "Libre"

        retirees_rows = "".join(
            f"<tr><td>{r['rank']}</td><td>{_player_link(r['name'], depth=0)}</td><td>{r['post']}</td>"
            f"<td>{r['nat']}</td><td>{_club_link(r['last_club'], depth=0)}</td>"
            f"<td>{r['trophies']}</td><td>{r['individual_awards']}</td>"
            f"<td>{r['buts']}</td><td>{r['passes']}</td><td>{r['matchs']}</td>"
            f"<td>{_retiree_reconversion_cell(r)}</td></tr>"
            for r in top_retirees
        )
        retirees_section = f"""
        <h2>Départs à la retraite de la saison</h2>
        <div class="card">
          <table>
            <tr>
              <th>#</th><th>Joueur</th><th>Poste</th><th>Nation</th><th>Dernier club</th>
              <th>Trophées</th><th>Récompenses individuelles</th>
              <th>Buts</th><th>Passes D.</th><th>Matchs</th><th>Reconversion</th>
            </tr>
            {retirees_rows}
          </table>
        </div>
        """

    next_season_section = ""
    if next_season_href:
        next_season_section = f"""
        <div class="next-season">
          <a class="next-season-link" href="{next_season_href}">Saison suivante &rarr;</a>
        </div>
        """

    players_index_filename = f"joueurs_{slug}.html"
    clubs_index_filename = f"clubs_{slug}.html"
    nations_index_filename = f"nations_{slug}.html"
    coaches_index_filename = f"coachs_{slug}.html"
    retired_index_filename = f"retraites_{slug}.html"
    groups_index_filename = f"groupes_{slug}.html"
    # 11.1.9 : nouveaux onglets du résumé de saison
    rewards_filename = f"recompenses_{slug}.html"
    leagues_tab_filename = f"championnats_{slug}.html"
    transfers_tab_filename = f"transferts_{slug}.html"
    futur_tab_filename = f"futur_{slug}.html"   # v12.13.1 : onglet « Futur »
    captaincy_filename = f"capitanat_{slug}.html"
    rivalries_tab_filename = f"rivalites_{slug}.html"   # v13.3.1 : onglet « Rivalités » (rivalités entre joueurs)
    best_matches_filename = f"meilleurs_matchs_{slug}.html"   # v13.5.3 : onglet « Meilleurs matchs »
    negative_filename = f"negatif_{slug}.html"
    # v11.6.4 : onglet « Sélections » (qualifications, Ligue des Nations, accès aux tournois finaux)
    selections_filename = f"selections_{slug}.html"
    selections_dir_name = "selections"
    _ns_stages = _ns_stages_by_comp(context)

    season_tabs = [
        ("accueil", "Accueil", main_filename),
        ("recompenses", "Récompenses", rewards_filename),
        ("championnats", "Championnats", leagues_tab_filename),
        ("transferts", "Transferts", transfers_tab_filename),
        ("futur", "Futur", futur_tab_filename),   # v12.13.1
        ("capitanat", "Capitanat", captaincy_filename),
        ("rivalites", "Rivalités", rivalries_tab_filename),   # v13.3.1
        ("meilleurs_matchs", "Meilleurs matchs", best_matches_filename),   # v13.5.3
        ("negatif", "Négatif", negative_filename),
        ("joueurs", "Joueurs", players_index_filename),
        ("clubs", "Clubs", clubs_index_filename),
        ("nations", "Nations", nations_index_filename),
        ("coachs", "Coachs", coaches_index_filename),
    ]
    # v12.13.0 : l'onglet « Sélections » est RETIRÉ du résumé général de saison (ancien bloc v11.6.4 désactivé)
    # if _ns_stages or national_comp_files:   # v11.6.4
    #     season_tabs.insert(9, ("selections", "Sélections", selections_filename))
    # v12.5.2 : onglet « U21 » (Youth League + championnats U21 nationaux), juste après « Championnats »
    u21_tab_filename = f"u21_{slug}.html"
    u21_dir_name = "u21"
    _u21_summary = _u21_summary_for(context, season_label)
    # v12.6.2 : l'onglet « Sél. U21 » est SUPPRIMÉ : ses compétitions de sélections U21 sont dans l'onglet « U21 », section
    # « Compétitions internationales (sélections) » ; l'onglet existe donc aussi quand seules des sélections U21 ont joué
    _u21n_summary = _u21n_summary_for(context, season_label)
    _u21n_has_data = bool(_u21n_summary and _u21n_summary.get("competitions"))
    _u21_has_data = bool((_u21_summary and (_u21_summary.get("youth_league") or _u21_summary.get("national"))) or _u21n_has_data)
    if _u21_has_data:
        _idx_champ = next(i for i, t in enumerate(season_tabs) if t[0] == "championnats")
        season_tabs.insert(_idx_champ + 1, ("u21", "U21", u21_tab_filename))
    if _retired_all:
        season_tabs.append(("retraites", "Retraités", retired_index_filename))
    if _all_groups:
        season_tabs.append(("groupes", "Groupes de Football", groups_index_filename))

    def _tabs(active):
        return _season_tab_bar_html(active, season_tabs)

    # --- Onglet Accueil : coupes d'Europe + compétitions internationales ---
    accueil_body = f"""
  <h2>Coupes d'Europe</h2>
  {euro_cup_block("ucl", context["ucl"])}
  {euro_cup_block("uel", context["uel"])}
  {euro_cup_block("uecl", context["uecl"])}
  {usc_block}

  {national_section}

  {next_season_section}
"""
    html = _season_tab_page_html(
        "Accueil", "Rapport généré automatiquement", season_label, _tabs("accueil"), accueil_body)
    _emit(main_filename, lambda: html)

    # --- Onglet Récompenses : trophées individuels + onze de l'année ---
    rewards_body = (awards_section + toty_section) or '<div class="card">Aucune récompense cette saison.</div>'
    rewards_html = _season_tab_page_html(
        "Récompenses", "Trophées individuels et Onze de l'année", season_label, _tabs("recompenses"), rewards_body)
    _emit(rewards_filename, lambda: rewards_html)

    # --- Onglet Championnats : D1 classées par valeur UEFA du championnat (v13.0.7 ; avant : niveau UEFA moyen des clubs) ---
    if domestic_leagues:
        leagues_body = _leagues_ranking_html(
            domestic_leagues, context.get("club_list"), season_label, leagues_dir_name, slug,
            link_players=(site is not None), club_uefa=context.get("club_uefa"))   # v13.0.7
    else:
        leagues_body = leagues_section
    leagues_html = _season_tab_page_html(
        "Championnats", "Premières divisions par valeur UEFA du championnat", season_label,   # v13.0.7 : valeur d'association
        _tabs("championnats"), leagues_body,
        extra_js=(_CARD_SORT_JS if domestic_leagues else ""), with_sort=not domestic_leagues)
    _emit(leagues_tab_filename, lambda: leagues_html)

    # --- v12.5.2 : Onglet U21 + pages Youth League / championnats U21 ---
    if _u21_has_data:
        _emit(u21_tab_filename,
              lambda: _season_tab_page_html(
                  "U21", "Youth League et championnats U21 nationaux", season_label, _tabs("u21"),
                  _u21_index_body_html(_u21_summary, u21_dir_name, slug, _u21n_summary)))   # v12.6.2 : + sélections U21
        if (_u21_summary or {}).get("youth_league"):
            # v12.5.2 : page Youth League = page de la Ligue des Champions (sans compositions de finale : non suivies pour les U21)
            _emit(f"{u21_dir_name}/youth_league_{slug}.html",
                  lambda: re.sub(
                      r'<h2>Compositions de la finale</h2>\s*<div class="grid-2">\s*</div>', "",
                      _competition_detail_html(
                          "Youth League", season_label, _u21_youth_detail(_u21_summary["youth_league"]),
                          f"../{u21_tab_filename}", team_label="Club",
                          # v12.6.2 : le titre de la page mène à la fiche Youth League (mode viewer)
                          comp_key=("youth_league" if _U21_FICHES_ON else None), comp_folder="u21_youth",
                          # v12.5.2 : buteurs des matchs + meilleurs buteurs / passeurs de la Youth League
                          club_match_events=context.get("club_match_events"),
                          scorers_source=context.get("club_match_events"),
                          competition_prefixes=["Youth League"])))
        # v12.5.2 : championnats U21 = pages des championnats séniors
        for _u21_entry in (_u21_summary or {}).get("national") or []:
            _u21_detail = _u21_league_detail(_u21_entry)
            _write_league_chain(_u21_league_key(_u21_entry.get("country")), _u21_detail, season_label, None, slug,
                                f"../{u21_tab_filename}", _u21_detail["label"], emit=_emit, rel_dir=u21_dir_name,
                                club_match_events=context.get("club_match_events"),   # v12.5.2 : meilleurs buteurs / passeurs
                                # v12.6.2 : le titre de la page du championnat U21 mène à la fiche du pays (mode viewer)
                                fiche_key=(_club_slug(_u21_entry.get("country") or "inconnu") if _U21_FICHES_ON else None),
                                fiche_folder="u21_champ")

    # --- v12.6.2 : pages de résumé des compétitions de sélections U21 (l'onglet « Sél. U21 » n'existe plus : cartes dans l'onglet U21) ---
    if _u21n_has_data:
        for _u21n_c in _u21n_summary.get("competitions") or []:
            _emit(f"u21n/{_u21n_c['key']}_{slug}.html",
                  lambda _c=_u21n_c: _u21n_detail_html(_c, season_label, f"../{u21_tab_filename}"))

    # --- Onglet Transferts ---
    # v12.3.1 : + top 10 des prêts les plus prometteurs (juste après les jeunes recrues)
    # 11.1.16 : + jeunes recrues et flops de transfert (juste après les plus gros transferts)
    # 11.1.17 : + transferts par motif (juste après les plus gros transferts)
    # v12.13.1 : jeunes recrues, prêts prometteurs et flops de transfert DÉPLACÉS vers l'onglet « Futur »
    # transfers_body = (spenders_section + transfers_section + motif_section + young_signings_section + loans_section + loan_buys_section + flops_section
    #                   + free_transfers_section + coach_moves_section) \\
    #     or '<div class="card">Aucun mouvement notable cette saison.</div>'
    transfers_body = (spenders_section + transfers_section + motif_section + loan_buys_section
                      + free_transfers_section + coach_moves_section) \
        or '<div class="card">Aucun mouvement notable cette saison.</div>'
    transfers_html = _season_tab_page_html(
        "Transferts", "Mercato de la saison", season_label, _tabs("transferts"), transfers_body)
    _emit(transfers_tab_filename, lambda: transfers_html)

    # --- v12.13.1 : Onglet Futur (révélation de la saison + jeunes recrues + prêts prometteurs + flops de transfert) ---
    futur_body = (revelation_section + young_signings_section + loans_section + flops_section) \
        or '<div class="card">Aucune révélation ni jeune recrue notable cette saison.</div>'
    futur_html = _season_tab_page_html(
        "Futur", "Révélations, jeunes talents et paris de la saison", season_label, _tabs("futur"), futur_body)
    _emit(futur_tab_filename, lambda: futur_html)

    # --- Onglet Capitanat ---
    # 11.1.18 : + capitaines de longue date ; sous-titre de l'onglet élargi en conséquence
    captaincy_body = (captain_moves_section + national_captain_moves_section + long_captains_section) \
        or '<div class="card">Aucun changement de capitaine notable cette saison.</div>'
    captaincy_html = _season_tab_page_html(
        "Capitanat", "Nouveaux capitaines et capitaines de longue date", season_label, _tabs("capitanat"), captaincy_body)
    _emit(captaincy_filename, lambda: captaincy_html)

    # --- v13.3.1 : Onglet Rivalités (rivalités entre joueurs les plus marquantes du moment) ---
    rivalries_html = _season_tab_page_html(
        "Rivalités", "Les rivalités entre joueurs les plus marquantes du moment", season_label, _tabs("rivalites"),
        _season_rivalries_body_html(season_label))
    _emit(rivalries_tab_filename, lambda: rivalries_html)

    # --- v13.5.3 : Onglet Meilleurs matchs ---
    best_matches_html = _season_tab_page_html(
        "Meilleurs matchs", "Plus gros scores, remontadas, derbys, buts les plus rapides et lointains et tirs au but de la saison", season_label, _tabs("meilleurs_matchs"),
        _season_best_matches_body_html(context))
    _emit(best_matches_filename, lambda: best_matches_html)

    # --- Onglet Négatif ---
    # 11.1.19 : + clubs les plus touchés par les blessures / les plus sanctionnés (après chaque top individuel)
    # 11.1.21 : + limogeages (entraîneurs virés, avec la raison) en fin d'onglet
    negative_body = (retirees_section + injuries_section + injured_clubs_section
                     + sus_summary_section + bans_section + sanctioned_clubs_section + sackings_section) \
        or '<div class="card">Rien à signaler cette saison.</div>'
    negative_html = _season_tab_page_html(
        "Négatif", "Retraites, blessures, suspensions et limogeages", season_label, _tabs("negatif"), negative_body)
    _emit(negative_filename, lambda: negative_html)

    # --- Onglets de listes complètes (joueurs, clubs, nations, coachs, retraités, groupes) ---
    clubs_header = _tabs("clubs")
    nations_header = _tabs("nations")

    _emit(players_index_filename,
          lambda: _players_index_html(player_list, season_label, main_filename, max_linked=_max_linked,
                                      header_html=_tabs("joueurs")))
    _emit(clubs_index_filename,
          lambda: _clubs_index_html(context.get("club_list"), player_list, season_label, main_filename,
                                    header_html=clubs_header, winners=winners,
                                    link_players=(site is not None),
                                    coach_list=(coach_list_pre_mercato or context.get("coach_list_pre_mercato")
                                                or coach_list or context.get("coach_list")),
                                    academy_registry=context.get("club_academy")))   # v12.9.1 : notes de centre de formation
    _emit(nations_index_filename,
          lambda: _nations_index_html(
              context.get("nation_list"), context.get("nation_squads"), season_label, main_filename,
              header_html=nations_header, link_players=(site is not None)))
    _emit(coaches_index_filename,
          lambda: _coaches_index_html(coach_list, season_label, main_filename, header_html=_tabs("coachs"),
                                      club_list=context.get("club_list"),            # 11.1.15 : niveau UEFA
                                      nation_list=context.get("nation_list")))       # 11.1.15 : niveau FIFA
    if _retired_all:
        _emit(retired_index_filename,
              lambda: _retired_index_html(_retired_all, season_label, main_filename,
                                          max_linked=_max_linked, header_html=_tabs("retraites")))
    if _all_groups:
        _emit(groups_index_filename,
              lambda: _groups_index_html(_all_groups, season_label, main_filename,
                                         header_html=_tabs("groupes")))

    # v12.13.0 : onglet « Sélections » retiré du résumé général : ses pages (index + une par compétition) ne sont plus générées
    # # --- v11.6.4 : onglet Sélections + une page par compétition (qualifications / phase de ligue de la Ligue des Nations) ---
    # if _ns_stages or national_comp_files:
    #     _emit(selections_filename,
    #           lambda: _season_tab_page_html(
    #               "Sélections", "Compétitions de sélections : tournois finaux, qualifications et Ligue des Nations",
    #               season_label, _tabs("selections"),
    #               _ns_index_body_html(_ns_stages, national_comp_files, selections_dir_name, slug)))
    #     for _ns_key, _ns_title, _ns_prefix in _NS_COMPETITIONS:
    #         if _ns_key in _ns_stages:
    #             _emit(f"{selections_dir_name}/{_ns_key}_{slug}.html",
    #                   lambda k=_ns_key, t=_ns_title: _ns_comp_page_html(
    #                       k, t, _ns_stages[k], context, season_label, f"../{selections_filename}"))

    # --- Pages de détail des 3 coupes d'Europe (rangées dans un sous-dossier competitions/) ---
    _club_match_events = context.get("club_match_events")
    # Étiquette de compétition réellement posée sur les matchs (cf.
    # saison.py) pour chaque coupe d'Europe : différente du titre affiché
    # ("UEFA Champions League" -> "Ligue des Champions"), et retrouve aussi la
    # finale grâce au startswith (étiquetée "<label> - Finale").
    _EURO_CUP_COMPETITION_LABEL = {
        "ucl": "Ligue des Champions",
        "uel": "Ligue Europa",
        "uecl": "Ligue Europa Conférence",
        "usc": "Supercoupe d'Europe (UEFA Super Cup)",   # v11.6.2
    }
    for key, (filename, title, detail) in comp_files.items():
        if not detail:
            continue
        back_href = f"../{main_filename}"
        _emit(f"{comp_dir_name}/{filename}",
              lambda title=title, detail=detail, back_href=back_href, key=key: _competition_detail_html(
                  title, season_label, detail, back_href, club_match_events=_club_match_events,
                  scorers_source=_club_match_events,
                  competition_prefixes=[_EURO_CUP_COMPETITION_LABEL[key]],
                  team_label="Club",
                  comp_key=key,  # v11.6.1
              ))

    # --- Pages de détail des compétitions de sélections nationales ---
    # Étiquette de compétition réellement posée sur les matchs du TOURNOI
    # FINAL proprement dit (cf. nations.py::_enter_tournament) : depuis la
    # séparation qualifications/phase de ligue vs tournoi final, elle est
    # désormais identique au "label" affiché sur la carte — sauf pour la
    # Ligue des Nations, dont la phase de ligue (exclue du classement des
    # buteurs/passeurs, cf. exact=True ci-dessus) porte un suffixe distinct.
    _NATION_COMPETITION_LABEL = {
        "Coupe du Monde": "Coupe du Monde",
        "Euro": "Euro",
        "Copa América": "Copa América",
        "Coupe d'Afrique des Nations": "Coupe d'Afrique des Nations",
        "Coupe d'Asie des Nations": "Coupe d'Asie des Nations",
        "Coupe d'Océanie": "Coupe d'Océanie",
        "UEFA Nations League": "UEFA Nations League",
    }
    _nation_match_events = context.get("nation_match_events")
    for filename, comp in national_comp_files:
        back_href = f"../{main_filename}"
        title = f"{comp['label']} {comp.get('annee', '')}".strip()
        comp_label = _NATION_COMPETITION_LABEL.get(comp.get("label"))
        _emit(f"{comp_dir_name}/{filename}",
              lambda title=title, comp=comp, back_href=back_href, comp_label=comp_label: _competition_detail_html(
                  title, season_label, comp, back_href, club_match_events=_nation_match_events,
                  scorers_source=_nation_match_events,
                  competition_prefixes=[comp_label] if comp_label else None,
                  team_label="Sélection",
                  comp_key=_comp_key_for_nation_label(comp.get("label")),  # v11.6.1
              ))

    # --- v11.6.0 : fiches des compétitions (coupes d'Europe + sélections) : 4 onglets chacune, émises ici -- avant les fiches
    # club / nation / joueur / coach -- pour que les liens qu'elles contiennent soient bien enregistrés (mode statique) ---
    # v13.2.0 : clubs de chaque championnat (division 1), pour la section « Rivalités » de la fiche « Aperçu »
    _LEAGUE_CLUBS.clear()
    for _lk, _ld in domestic_leagues.items():
        _LEAGUE_CLUBS[f"champ_{_lk}"] = [_r["name"] for _r in _ld.get("table", [])]
    for _comp in competition_history.COMPETITIONS:
        # v11.8.0 : un championnat n'a de fiche que s'il existe dans cette saison (domestic_leagues)
        if competition_history.is_league(_comp) and _comp["league_key"] not in domestic_leagues:
            continue
        for _folder, _builder in _COMP_PAGES.items():
            if _folder in ("comp_divisions", "comp_evolution", "comp_rivalite") and not competition_history.is_league(_comp):
                continue   # v11.9.0 : l'onglet « Divisions » n'existe que pour les championnats ; v13.0.1 : idem « Évolution » ; v13.2.1 : idem « Rivalité »
            _emit(f"{_folder}/{_comp['key']}.html",
                  lambda _b=_builder, _c=_comp: _b(_c, season_label, f"../{main_filename}"))

    # --- Pages de détail des championnats nationaux (classement, joueur/équipe
    # de la compétition, et chaîne des divisions inférieures avec relégation/
    # promotion), rangées dans un sous-dossier leagues/ ---
    for key, detail in domestic_leagues.items():
        back_href = f"../{leagues_tab_filename}"
        _write_league_chain(key, detail, season_label, leagues_dir, slug, back_href, detail["label"],
                            club_match_events=_club_match_events, emit=_emit, rel_dir=leagues_dir_name)

    # --- Pages de détail des trophées individuels (stats de la saison, autres
    # trophées gagnés cette saison, classement complet), rangées dans un
    # sous-dossier awards/ ---
    for filename, label, award in award_files:
        back_href = f"../{rewards_filename}"
        _emit(f"{awards_dir_name}/{filename}",
              lambda label=label, award=award, back_href=back_href: _award_detail_html(
                  label, season_label, award, back_href))

    # --- Mode à la demande : au lieu d'écrire une fiche par club / nation /
    # joueur / coach (des milliers de fichiers par saison), on enregistre juste
    # comment RETROUVER chaque fiche à partir de son slug ; elle ne sera
    # construite que si on clique dessus (cf. LazySite.render). ---
    if site is not None:
        globals()["_U21_FICHES_ON"] = True   # v12.6.1 : fiches U21 recherchables disponibles (mode viewer)
        _lazy_back = f"../{main_filename}"
        _lazy_club_coaches = coach_list_pre_mercato or context.get("coach_list_pre_mercato") or coach_list

        _club_names = {}
        for _c in context.get("club_list") or []:
            _club_names.setdefault(_club_slug(_c.nom), _c.nom)
        for _p in player_list or []:
            _cl = getattr(_p, "club", None)
            if _cl and _cl not in _NON_CLUB_NAMES and _cl != "Suspendu":
                _club_names.setdefault(_club_slug(_cl), _cl)
        site.add_entities(
            "clubs",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_page_html(
                name, season_label, context, player_list, _lazy_club_coaches, winners, _lazy_back),
            "club", _lazy_back, season_label,
        )

        # Onglets de la fiche club (10.2.1) : même slug/nom que "clubs"
        # ci-dessus, une page distincte par onglet (cf. _CLUB_TABS), générée
        # à la demande exactement comme la page "Aperçu".
        site.add_entities(
            "effectif",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_effectif_page_html(
                name, season_label, player_list, _lazy_club_coaches, _lazy_back),
            "club", _lazy_back, season_label,
        )
        # v13.5.0 : fiche de match (match/<match_id>.html) -- une page par match, générée à la demande
        site.add_entities(
            "match",
            lambda slug: (int(slug) if slug.isdigit() and match_sheet.has(_match_index(context), int(slug)) else None),
            lambda mid: match_sheet.render(_match_helpers(context), _match_index(context), mid, season_label, _lazy_back, depth=1),
            "match", _lazy_back, season_label,
        )
        site.add_entities(
            "matchs",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_matches_page_html(name, season_label, context, _lazy_back),
            "club", _lazy_back, season_label,
        )
        site.add_entities(
            "palmares",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_palmares_page_html(name, season_label, winners, _lazy_back, list(history or []) + [context]),
            "club", _lazy_back, season_label,
        )
        # v13.2.1 : onglet Rivalité
        site.add_entities(
            "club_rivalite",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_rivalite_page_html(name, season_label, context, _lazy_back),
            "club", _lazy_back, season_label,
        )
        # v13.6.1 : onglet Relation (hiérarchie du brassard et des tireurs)
        site.add_entities(
            "club_relation",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_relation_page_html(name, season_label, context, player_list, _lazy_back),
            "club", _lazy_back, season_label,
        )
        # v13.0.0 : onglet Évolution (courbe UEFA)
        site.add_entities(
            "club_evolution",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_evolution_page_html(name, season_label, context, _lazy_back),
            "club", _lazy_back, season_label,
        )
        site.add_entities(
            "finances",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _finances_page_html(name, season_label, context, _lazy_back),
            "club", _lazy_back, season_label,
        )
        site.add_entities(
            "classements",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_classements_page_html(name, season_label, context, _lazy_back, list(history or []) + [context], _history_players),
            "club", _lazy_back, season_label,
        )
        site.add_entities(
            "autres",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_autres_page_html(name, season_label, context, player_list, _lazy_back),
            "club", _lazy_back, season_label,
        )
        site.add_entities(
            "transferts",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_transferts_page_html(name, season_label, context, _history_players, _lazy_back),
            "club", _lazy_back, season_label,
        )
        # 11.2.2 : onglet Sélectionneur (historique des entraîneurs du club)
        site.add_entities(
            "club_selectionneur",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_selectionneur_page_html(name, season_label, context, _lazy_back, list(history or []) + [context], _history_players),
            "club", _lazy_back, season_label,
        )
        # v12.15.4 : onglet Appel en Sélection (joueurs de l'effectif appelés en sélection A / U21)
        site.add_entities(
            "club_selections",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_selections_page_html(name, season_label, context, _lazy_back, player_list),
            "club", _lazy_back, season_label,
        )
        # 11.2.3 : onglet Légendes (joueurs marquants de l'histoire du club)
        site.add_entities(
            "club_legendes",
            lambda slug: _club_names.get(slug) or _SLUG_NAMES["clubs"].get(slug),
            lambda name: _club_legendes_page_html(name, season_label, context, _lazy_back, _history_players),
            "club", _lazy_back, season_label,
        )

        _nation_names = {}
        for _n in context.get("nation_list") or []:
            _nation_names.setdefault(_nation_slug(_n.nom), _n.nom)
        site.add_entities(
            "nations",
            lambda slug: _nation_names.get(slug) or _SLUG_NAMES["nations"].get(slug),
            lambda name: _nation_page_html(name, season_label, context, player_list, _lazy_back),
            "nation", _lazy_back, season_label,
        )
        # 11.2.0 : onglets de la fiche nation (cf. _NATION_TABS), une page distincte
        # par onglet, générée à la demande comme la page « Aperçu ».
        _nation_ctxs = list(history or []) + [context]
        for _folder, _builder in (
            ("nation_effectif", lambda name: _nation_effectif_page_html(name, season_label, context, player_list, _lazy_back)),
            ("nation_matchs", lambda name: _nation_matches_page_html(name, season_label, context, _lazy_back)),
            ("nation_palmares", lambda name: _nation_palmares_page_html(name, season_label, context, _lazy_back, _nation_ctxs)),
            ("nation_records", lambda name: _nation_records_page_html(name, season_label, context, _lazy_back, _nation_ctxs)),
            # v13.6.1 : onglet Relation
            ("nation_relation", lambda name: _nation_relation_page_html(name, season_label, context, player_list, _lazy_back)),
            # v12.15.0 : + _history_players (comparaison U21 / sélection A)
            ("nation_autres", lambda name: _nation_autres_page_html(name, season_label, context, _lazy_back, _history_players)),
            # 11.2.2 : onglet Sélectionneur
            ("nation_selectionneur", lambda name: _nation_selectionneur_page_html(name, season_label, context, _lazy_back, _nation_ctxs, _history_players)),
            # 11.2.3 : onglet Légendes
            ("nation_legendes", lambda name: _nation_legendes_page_html(name, season_label, context, _lazy_back, _history_players)),
            # v11.9.1 : onglet Exportateur
            ("nation_exportateur", lambda name: _nation_exportateur_page_html(name, season_label, context, _lazy_back, _nation_ctxs, _history_players)),
        ):
            site.add_entities(
                _folder,
                lambda slug: _nation_names.get(slug) or _SLUG_NAMES["nations"].get(slug),
                _builder,
                "nation", _lazy_back, season_label,
            )
        # v12.6.1 : fiches des sélections U21 (u21_nation/<slug>.html + onglets), recherchables
        u21_pages.register_nation_pages(site, _nation_names, season_label, context, player_list, _lazy_back, history)
        # v12.6.1 : fiches des compétitions de sélections U21 (Euro U21, Jeux Olympiques, Coupe du Monde U21...), recherchables
        u21_pages.register_competition_pages(site, season_label, context, _lazy_back)
        # v12.6.1 : fiches Youth League et championnats U21 nationaux (un par pays), recherchables
        u21_pages.register_club_u21_pages(site, season_label, context, _lazy_back)

        _players_by_slug = {}
        for _p in list(player_list or []) + list(retired_players or []) + _retired_all:
            _players_by_slug.setdefault(_player_slug(_p.name), _p)
        site.add_entities(
            "players",
            _players_by_slug.get,
            lambda p: _player_page_html(p, season_label, context, _lazy_back, _coaches_by_name, _history_players),  # 11.2.5
            "joueur", _lazy_back, season_label,
        )
        # v11.3.0 : onglets supplémentaires de la fiche joueur (cf. _PLAYER_EXTRA_PAGES)
        # v11.4.1 : un retraité n'a que les onglets de _RETIRED_PLAYER_TABS : les autres (Matchs, Statistiques,
        # Rôle & Position) renvoient « introuvable » pour lui au lieu de montrer des données de saison en cours
        def _lookup_for_tab(_folder, _by_slug=_players_by_slug):
            def _lookup(slug):
                _pl = _by_slug.get(slug)
                if _pl is not None and _is_retired(_pl) and _folder not in _RETIRED_TAB_FOLDERS:
                    return None
                return _pl
            return _lookup
        for _folder, _builder in _PLAYER_EXTRA_PAGES.items():
            site.add_entities(
                _folder, _lookup_for_tab(_folder),   # v11.4.1 : filtre retraités
                lambda p, _b=_builder: _b(p, season_label, context, _lazy_back, _history_players),  # v11.3.6 : + legend_players
                "joueur", _lazy_back, season_label,
            )

        # coach_list d'abord (comme le rapport statique), puis ceux d'avant
        # mercato : un coach parti/retraité pendant l'intersaison a quand même
        # sa fiche pour la saison où il était en poste.
        _coaches_by_slug = {}
        for _c in list(coach_list or []) + list(coach_list_pre_mercato or context.get("coach_list_pre_mercato") or []):
            _coaches_by_slug.setdefault(_coach_slug(_c.name), _c)
        site.add_entities(
            "coaches",
            _coaches_by_slug.get,
            lambda c: _coach_page_html(
                c, season_label, _lazy_back,
                past_player=_former_player_of(c, _former_idx), context=context,
                contexts=list(history or []) + [context], players=_history_players),   # v11.4.5 : actifs + retraités (onglet Joueurs)
            "entraîneur", _lazy_back, season_label,
        )
        # v11.5.0 : onglets supplémentaires de la fiche entraîneur (cf. _COACH_EXTRA_PAGES)
        for _folder, _builder in _COACH_EXTRA_PAGES.items():
            site.add_entities(
                _folder, _coaches_by_slug.get,
                lambda c, _b=_builder: _b(c, season_label, context, _lazy_back, list(history or []) + [context],
                                          _history_players, _former_player_of(c, _former_idx)),   # v11.4.5 : actifs + retraités
                "entraîneur", _lazy_back, season_label,
            )

        # v11.9.0 : index de la barre de recherche globale du viewer (joueurs, clubs, entraîneurs de CETTE saison).
        # Construit seulement quand le viewer le demande ; une entrée = [type, nom, slug, info affichée à droite]
        def _build_search_entries(_clubs=_club_names, _players=_players_by_slug, _coaches=_coaches_by_slug, _nations=_nation_names):   # v11.9.0 : + nations
            _out = []
            for _slug, _name in _clubs.items():   # v11.9.0
                _out.append(["c", _name, _slug, ""])
            for _slug, _pl in _players.items():   # v11.9.0
                _club = getattr(_pl, "club", None)
                _post = getattr(getattr(_pl, "post", None), "abrv", "") or ""
                if _is_retired(_pl):
                    _info = "Retraité"
                else:
                    _info = f"{_post} · {_club}" if _post and _club else (_club or _post or "")
                _out.append(["j", _pl.name, _slug, _info])
            for _slug, _co in _coaches.items():   # v11.9.0
                _club = getattr(_co, "club", None)
                _out.append(["e", _co.name, _slug, "" if (not _club or _club in _NON_CLUB_NAMES) else _club])
            # v11.9.0 : nations, compétitions et championnats. Ici le 3e élément n'est plus un slug mais le chemin
            # relatif complet de la page (« nations/france.html », « comp_apercu/wc.html »...) ; types :
            # "n" nation, "t" compétition (coupes d'Europe, compétitions de sélections), "l" championnat / division
            for _slug, _name in _nations.items():   # v11.9.0
                _out.append(["n", _name, f"nations/{_slug}.html", ""])
            _out.extend(u21_pages.search_entries(_nations, context))   # v12.6.1 : sélections U21 (type "u")
            _out.extend(u21_pages.competition_search_entries())   # v12.6.1 : compétitions de sélections U21 (type "v")
            _out.extend(u21_pages.club_u21_search_entries(context))   # v12.6.1 : Youth League + championnats U21 nationaux (type "v")
            for _cp in competition_history.COMPETITIONS:   # v11.9.0
                if competition_history.is_league(_cp):
                    if _cp["league_key"] not in domestic_leagues:
                        continue   # championnat absent de cette saison : pas de fiche
                    _out.append(["l", _cp["title"], f"comp_apercu/{_cp['key']}.html", "Championnat"])   # v11.9.0 : fiche de la division 1
                else:
                    _out.append(["t", _cp["title"], f"comp_apercu/{_cp['key']}.html", _cp.get("family") or "Compétition"])
            for _lk, _detail in domestic_leagues.items():   # v11.9.0 : divisions 2, 3... (la division 1 a sa fiche ci-dessus)
                _cinfo = competition_history.COMP_BY_KEY.get(f"champ_{_lk}")
                _country = (_cinfo or {}).get("country") or ""
                _lvl, _cur = 1, _detail
                while _cur:
                    _fname = f"{_lk}_d{_lvl}_{slug}.html"
                    if _lvl == 1 and _cinfo is None:   # pas de fiche de championnat : on garde la page de la division 1
                        _out.append(["l", _cur["label"], f"{leagues_dir_name}/{_fname}", _country or "Championnat"])
                    elif _lvl > 1:
                        _out.append(["l", f"{_detail['label']} — Division {_lvl}", f"{leagues_dir_name}/{_fname}", _country or "Championnat"])
                    _cur = _cur.get("lower_division")
                    _lvl += 1
            return _out
        site.search_entries = _build_search_entries   # v11.9.0

        site.activate = _activate_season_globals
        _clear_link_registries()
        return output_path

    # --- Pages de détail des clubs (10.2.1 : fiche club répartie sur 7 pages
    # partageant le même slug — clubs/ "Aperçu" (coach + tactique + résultats
    # de la saison), effectif/, matchs/, palmares/, finances/, classements/ —
    # reliées entre elles par la même barre d'onglets, cf. _club_tab_bar_html.
    # Les 6 pages sont générées ensemble pour chaque club référencé (lié)
    # quelque part dans ce rapport de saison. ---
    clubs_dir_name = "clubs"
    clubs_dir = os.path.join(out_dir, clubs_dir_name)
    effectif_dir = os.path.join(out_dir, "effectif")
    matchs_dir = os.path.join(out_dir, "matchs")
    palmares_dir = os.path.join(out_dir, "palmares")
    finances_dir = os.path.join(out_dir, "finances")
    classements_dir = os.path.join(out_dir, "classements")
    autres_dir = os.path.join(out_dir, "autres")
    transferts_dir = os.path.join(out_dir, "transferts")
    selectionneur_dir = os.path.join(out_dir, "club_selectionneur")   # 11.2.2
    legendes_dir = os.path.join(out_dir, "club_legendes")             # 11.2.3
    evolution_dir = os.path.join(out_dir, "club_evolution")           # v13.0.0
    selections_dir = os.path.join(out_dir, "club_selections")         # v12.15.4
    rivalite_dir = os.path.join(out_dir, "club_rivalite")             # v13.2.1
    relation_dir = os.path.join(out_dir, "club_relation")             # v13.6.1
    _club_tab_dirs = (clubs_dir, effectif_dir, matchs_dir, palmares_dir, finances_dir, classements_dir, autres_dir, transferts_dir, selectionneur_dir, legendes_dir, selections_dir, evolution_dir, rivalite_dir, relation_dir)   # v13.6.1 : + relation_dir   # v12.15.4 : + selections_dir ; v13.0.0 : + evolution_dir ; v13.2.1 : + rivalite_dir
    # Bloc "Entraîneur" de la fiche club : coach d'avant mercato de préférence
    # (cf. docstring de coach_list_pre_mercato), pour ne pas afficher le
    # remplaçant d'un coach qui vient de remporter un titre puis de partir.
    _club_page_coach_list = coach_list_pre_mercato or context.get("coach_list_pre_mercato") or coach_list
    club_back_href = f"../{main_filename}"
    if _LINKED_CLUBS:
        for _dir in _club_tab_dirs:
            os.makedirs(_dir, exist_ok=True)
        for club_name in sorted(_LINKED_CLUBS):
            slug = _club_slug(club_name)
            with open(os.path.join(clubs_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_page_html(
                    club_name, season_label, context, player_list, _club_page_coach_list, winners, club_back_href))
            with open(os.path.join(effectif_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_effectif_page_html(
                    club_name, season_label, player_list, _club_page_coach_list, club_back_href))
            with open(os.path.join(matchs_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_matches_page_html(club_name, season_label, context, club_back_href))
            with open(os.path.join(palmares_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_palmares_page_html(club_name, season_label, winners, club_back_href, list(history or []) + [context]))
            with open(os.path.join(finances_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_finances_page_html(club_name, season_label, context, club_back_href))
            with open(os.path.join(classements_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_classements_page_html(club_name, season_label, context, club_back_href, list(history or []) + [context], _history_players))
            with open(os.path.join(autres_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_autres_page_html(club_name, season_label, context, player_list, club_back_href))
            with open(os.path.join(transferts_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_transferts_page_html(club_name, season_label, context, _history_players, club_back_href))
            # 11.2.2 : onglet Sélectionneur
            with open(os.path.join(selectionneur_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_selectionneur_page_html(club_name, season_label, context, club_back_href, list(history or []) + [context], _history_players))
            # v13.2.1 : onglet Rivalité
            with open(os.path.join(rivalite_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_rivalite_page_html(club_name, season_label, context, club_back_href))
            # v13.6.1 : onglet Relation
            with open(os.path.join(relation_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_relation_page_html(club_name, season_label, context, player_list, club_back_href))
            # v13.0.0 : onglet Évolution
            with open(os.path.join(evolution_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_evolution_page_html(club_name, season_label, context, club_back_href))
            # 11.2.3 : onglet Légendes
            with open(os.path.join(legendes_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_legendes_page_html(club_name, season_label, context, club_back_href, _history_players))
            # v12.15.4 : onglet Appel en Sélection
            with open(os.path.join(selections_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(_club_selections_page_html(club_name, season_label, context, club_back_href, player_list))
    _LINKED_CLUBS.clear()
    # Filet de sécurité : tout club référencé (y compris via un lien "plain"
    # de la page d'index complet) dont la fiche n'a finalement pas été écrite
    # ci-dessus reçoit une page "indisponible" à la place d'un lien mort.
    # (Seule la page "Aperçu" clubs/<slug>.html est concernée : c'est la seule
    # que _club_link_plain et consorts peuvent pointer directement — les 5
    # autres onglets ne sont accessibles que depuis une fiche complète déjà
    # écrite ci-dessus, donc jamais depuis un lien mort.)
    for club_name in sorted(_REFERENCED_CLUBS):
        club_path = os.path.join(clubs_dir, f"{_club_slug(club_name)}.html")
        if not os.path.exists(club_path):
            os.makedirs(clubs_dir, exist_ok=True)
            with open(club_path, "w", encoding="utf-8") as f:
                f.write(_not_found_page_html("club", club_name, season_label, club_back_href))
    _REFERENCED_CLUBS.clear()

    # --- Pages de détail des nations (fiche nation : sélection réaliste de
    # la saison, résultats internationaux réellement disputés cette saison,
    # tous les matchs internationaux joués, palmarès complet), rangées dans
    # un sous-dossier nations/. Une fiche est générée pour chaque nation
    # référencée (liée) quelque part dans ce rapport de saison (vainqueur/
    # finaliste de Coupe du Monde, tableaux de phase de groupes/de ligue des
    # compétitions de sélections, meilleurs buteurs/passeurs en sélection...). ---
    nations_dir_name = "nations"
    nations_dir = os.path.join(out_dir, nations_dir_name)
    nation_back_href = f"../{main_filename}"
    if _LINKED_NATIONS:
        os.makedirs(nations_dir, exist_ok=True)
        for nation_name in sorted(_LINKED_NATIONS):
            nation_html = _nation_page_html(
                nation_name, season_label, context, player_list, nation_back_href
            )
            with open(os.path.join(nations_dir, f"{_nation_slug(nation_name)}.html"), "w", encoding="utf-8") as f:
                f.write(nation_html)
            # 11.2.0 : + les 5 autres onglets de la fiche nation (cf. _NATION_TABS).
            _nation_ctxs = list(history or []) + [context]
            for _folder, _html in (
                ("nation_effectif", _nation_effectif_page_html(nation_name, season_label, context, player_list, nation_back_href)),
                ("nation_matchs", _nation_matches_page_html(nation_name, season_label, context, nation_back_href)),
                ("nation_palmares", _nation_palmares_page_html(nation_name, season_label, context, nation_back_href, _nation_ctxs)),
                ("nation_records", _nation_records_page_html(nation_name, season_label, context, nation_back_href, _nation_ctxs)),
                # v13.6.1 : onglet Relation
                ("nation_relation", _nation_relation_page_html(nation_name, season_label, context, player_list, nation_back_href)),
                # v12.15.0 : + _history_players (comparaison U21 / sélection A)
                ("nation_autres", _nation_autres_page_html(nation_name, season_label, context, nation_back_href, _history_players)),
                # 11.2.2 : onglet Sélectionneur
                ("nation_selectionneur", _nation_selectionneur_page_html(nation_name, season_label, context, nation_back_href, _nation_ctxs, _history_players)),
                # 11.2.3 : onglet Légendes
                ("nation_legendes", _nation_legendes_page_html(nation_name, season_label, context, nation_back_href, _history_players)),
                # v11.9.1 : onglet Exportateur
                ("nation_exportateur", _nation_exportateur_page_html(nation_name, season_label, context, nation_back_href, _nation_ctxs, _history_players)),
            ):
                os.makedirs(os.path.join(out_dir, _folder), exist_ok=True)
                with open(os.path.join(out_dir, _folder, f"{_nation_slug(nation_name)}.html"), "w", encoding="utf-8") as f:
                    f.write(_html)
    _LINKED_NATIONS.clear()
    for nation_name in sorted(_REFERENCED_NATIONS):
        nation_path = os.path.join(nations_dir, f"{_nation_slug(nation_name)}.html")
        if not os.path.exists(nation_path):
            os.makedirs(nations_dir, exist_ok=True)
            with open(nation_path, "w", encoding="utf-8") as f:
                f.write(_not_found_page_html("nation", nation_name, season_label, nation_back_href))
    _REFERENCED_NATIONS.clear()

    # --- Pages de détail des joueurs (fiche joueur : stats all-time, résultats
    # du club actuel cette saison, palmarès/récompenses individuelles, historique
    # de club/transferts/blessures/suspensions), rangées dans un sous-dossier
    # players/. Une fiche est générée pour chaque joueur référencé (lié)
    # quelque part dans ce rapport de saison. ---
    players_dir_name = "players"
    players_dir = os.path.join(out_dir, players_dir_name)
    player_back_href = f"../{main_filename}"
    _referenced_players = sorted(_LINKED_PLAYERS)
    if _LINKED_PLAYERS:
        os.makedirs(players_dir, exist_ok=True)
        by_name = {}
        for p in (player_list or []):
            by_name.setdefault(p.name, p)
        for p in (retired_players or []) + _retired_all:
            by_name.setdefault(p.name, p)
        for player_name in _referenced_players:
            p = by_name.get(player_name)
            if p is None:
                continue
            player_html = _player_page_html(p, season_label, context, player_back_href, _coaches_by_name, _history_players)  # 11.2.5
            with open(os.path.join(players_dir, f"{_player_slug(player_name)}.html"), "w", encoding="utf-8") as f:
                f.write(player_html)
            # v11.3.0 : + les autres onglets de la fiche joueur (cf. _PLAYER_EXTRA_PAGES)
            for _folder, _builder in _PLAYER_EXTRA_PAGES.items():
                # v11.4.1 : retraité -> uniquement les onglets de _RETIRED_PLAYER_TABS
                if _is_retired(p) and _folder not in _RETIRED_TAB_FOLDERS:
                    continue
                os.makedirs(os.path.join(out_dir, _folder), exist_ok=True)
                with open(os.path.join(out_dir, _folder, f"{_player_slug(player_name)}.html"), "w", encoding="utf-8") as f:
                    f.write(_builder(p, season_label, context, player_back_href, _history_players))  # v11.3.6 : + legend_players
    _LINKED_PLAYERS.clear()
    # Filet de sécurité : un joueur lié (ex. depuis un tableau d'effectif)
    # mais introuvable dans player_list/retired_players (p is None ci-dessus)
    # recevait jusqu'ici un lien mort.
    for player_name in _referenced_players:
        player_path = os.path.join(players_dir, f"{_player_slug(player_name)}.html")
        if not os.path.exists(player_path):
            os.makedirs(players_dir, exist_ok=True)
            with open(player_path, "w", encoding="utf-8") as f:
                f.write(_not_found_page_html("joueur", player_name, season_label, player_back_href))

    # --- Pages de détail des entraîneurs (fiche coach : palmarès remporté en
    # poste, historique de club), rangées dans un sous-dossier coaches/. Une
    # fiche est générée pour chaque coach référencé (lié) quelque part dans
    # ce rapport de saison. ---
    coaches_dir_name = "coaches"
    coaches_dir = os.path.join(out_dir, coaches_dir_name)
    coach_back_href = f"../{main_filename}"
    if _LINKED_COACHES:
        os.makedirs(coaches_dir, exist_ok=True)
        coach_by_name = {}
        for c in (coach_list or []):
            coach_by_name.setdefault(c.name, c)
        for coach_name in sorted(_LINKED_COACHES):
            c = coach_by_name.get(coach_name)
            if c is None:
                continue
            _coach_ctxs = list(history or []) + [context]   # v11.5.0 : historique des saisons (bilans de carrière)
            _past = _former_player_of(c, _former_idx)
            coach_html = _coach_page_html(
                c, season_label, coach_back_href,
                past_player=_past, context=context, contexts=_coach_ctxs, players=_history_players)   # v11.4.5
            with open(os.path.join(coaches_dir, f"{_coach_slug(coach_name)}.html"), "w", encoding="utf-8") as f:
                f.write(coach_html)
            # v11.5.0 : + les autres onglets de la fiche entraîneur (cf. _COACH_EXTRA_PAGES)
            for _folder, _builder in _COACH_EXTRA_PAGES.items():
                os.makedirs(os.path.join(out_dir, _folder), exist_ok=True)
                with open(os.path.join(out_dir, _folder, f"{_coach_slug(coach_name)}.html"), "w", encoding="utf-8") as f:
                    f.write(_builder(c, season_label, context, coach_back_href, _coach_ctxs, _history_players, _past))   # v11.4.5
    _LINKED_COACHES.clear()
    # v11.4.5 : joueurs liés depuis les fiches entraîneur (mention « Ancien joueur », onglet Joueurs) : le bloc des
    # joueurs ci-dessus est déjà passé, il ne les connaissait pas -> on génère ici leurs fiches (et onglets) manquantes.
    _late_players = sorted(_LINKED_PLAYERS)
    if _late_players:
        _late_by_name = {}
        for _lp in list(player_list or []) + list(retired_players or []) + _retired_all:
            _late_by_name.setdefault(_lp.name, _lp)
        os.makedirs(players_dir, exist_ok=True)
        for _name in _late_players:
            _path = os.path.join(players_dir, f"{_player_slug(_name)}.html")
            if os.path.exists(_path):
                continue
            _lp = _late_by_name.get(_name)
            if _lp is None:
                with open(_path, "w", encoding="utf-8") as f:
                    f.write(_not_found_page_html("joueur", _name, season_label, player_back_href))
                continue
            with open(_path, "w", encoding="utf-8") as f:
                f.write(_player_page_html(_lp, season_label, context, player_back_href, _coaches_by_name, _history_players))
            for _folder, _builder in _PLAYER_EXTRA_PAGES.items():
                if _is_retired(_lp) and _folder not in _RETIRED_TAB_FOLDERS:
                    continue
                os.makedirs(os.path.join(out_dir, _folder), exist_ok=True)
                with open(os.path.join(out_dir, _folder, f"{_player_slug(_name)}.html"), "w", encoding="utf-8") as f:
                    f.write(_builder(_lp, season_label, context, player_back_href, _history_players))
    _LINKED_PLAYERS.clear()
    # Filet de sécurité : coachs référencés via _coach_link_plain (page
    # d'index complet) ou via _coach_link mais introuvables dans coach_list
    # (c is None ci-dessus).
    for coach_name in sorted(_REFERENCED_COACHES):
        coach_path = os.path.join(coaches_dir, f"{_coach_slug(coach_name)}.html")
        if not os.path.exists(coach_path):
            os.makedirs(coaches_dir, exist_ok=True)
            with open(coach_path, "w", encoding="utf-8") as f:
                f.write(_not_found_page_html("entraîneur", coach_name, season_label, coach_back_href))
    _REFERENCED_COACHES.clear()

    return output_path