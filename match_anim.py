# -*- coding: utf-8 -*-
# v13.5.9 : NOUVEAU MODULE -- animations des moments clés d'une fiche de match (viewer).
"""
match_anim.py -- v13.5.9 : un clic sur un moment clé de la timeline (but, penalty, coup franc, but refusé par la VAR, arrêt, poteau, carton,
blessure, remplacement) ouvre une petite animation sur un terrain vu de dessus. « Résumé animé » enchaîne tous les moments du match.

v13.5.10 : tous les joueurs sur le terrain, enchaînements de passes, situations variées, tirs au but animés, résumé animé étendu.

v13.5.11 : (1) TYPE D'ANIMATION et DISTANCE de chaque tir / but définis côté Python (shot_profile, déterministe : base des futurs records de distance) ;
(2) nom du joueur en contact avec le ballon affiché en continu ; (3) enchaînements de passes fluides (plus de retour à la position initiale à chaque passe,
blocs équipe / adversaire qui coulissent avec le ballon, pressing) ; (4) continuité entre deux moments du « Résumé animé » (les joueurs rejoignent leur place
au lieu de se téléporter) ; (5) positions de départ légèrement différentes à chaque action.

v13.6.4 : COHÉRENCE BUT SANS PASSEUR -- un but sans passe décisive n'est plus jamais mis en scène avec un corner, un centre, une passe en profondeur ou
un enchaînement de passes (le corner, par exemple, suppose un tireur de corner = un passeur). Un but sans passeur est : un penalty, un coup franc direct,
ou un but sur PERTE DE BALLE d'un joueur adverse (le buteur récupère le ballon sur un adversaire, sans aucune passe d'un coéquipier, puis finit seul :
percée en solo, contre-attaque en solitaire ou frappe de loin).

v13.6.5 : GARDIENS BUTEURS / PASSEURS -- (1) gardien PASSEUR : un seul scénario, la relance depuis son but (« gkclear ») ; (2) gardien BUTEUR : uniquement dans les
derniers instants du match (88e-90e, cf. match_sheet.GK_GOAL_FROM), de la tête sur corner si un passeur existe, sinon corner stoppé par le gardien adverse ou un défenseur
puis repris par le gardien monté (« gkcorner ») ; jamais de coup franc ni de penalty pour un gardien.

v13.6.6 : NOUVEAUX BUTS (un-deux, jeu en triangle, passe en retrait, lob, demi-volée, retournée, tête sur coup franc, coup franc joué court, frappe surpuissante,
enroulé lointain, reprise de rebond, corner direct), RARES pour les gestes spectaculaires, et CHANCES PAR POSTE (défenseurs sur corners, milieux en actions à passes,
ailiers en profondeur, avant-centres sur centres...), cf. _goal_weights. Le passeur est toujours l'auteur de la dernière passe avant la frappe.

Les animations sont SCHÉMATIQUES : le moteur ne simule pas de positions de joueurs. Les trajectoires sont tirées de façon DÉTERMINISTE
(graine = match + minute + type) -- un même but donne toujours la même animation -- et restent cohérentes avec les données du moteur
(buteur, passeur, gardien présent, issue du tir, VAR, type et durée de la blessure, minute, score). Rien n'est inventé en contradiction
avec la fiche : l'animation ne fait que mettre en scène ce que la timeline écrit.

Technique : HTML + SVG + JavaScript pur (aucune dépendance, aucun réseau), injectés une seule fois dans la fiche de match.
  - chaque ligne cliquable de la timeline porte un descripteur JSON (attribut data-ev) construit par match_sheet._timeline_html ;
  - respect de « réduire les animations » du système (prefers-reduced-motion : image finale directe) ;
  - interrupteur « Animations » mémorisé par le navigateur (localStorage, protégé par try/catch) ;
  - clavier : les lignes cliquables prennent le focus (Tab) et s'activent avec Entrée ou Espace ; Échap ferme le panneau.

API : panel_html(mid, home, away) -> HTML du panneau + du script ; CSS -> feuille de style (ajoutée à match_sheet.EXTRA_CSS).
"""
import html as _html
import random as _random   # v13.5.11 : graine déterministe pour le profil des tirs

# v13.5.11 : TYPES D'ANIMATION d'un tir / but (clé -> libellé). La clé est celle que le script d'animation (JS) met en scène.
ANIM_TYPES = {
    "build": "Action collective",
    "counter": "Contre-attaque",
    "cross": "Centre",
    "corner": "Corner",
    "solo": "Percée en solo",
    "long": "Frappe de loin",
    "through": "Passe en profondeur",
    "fk": "Coup franc direct",
    "pen": "Penalty",
    # v13.6.5 : scénarios de GARDIEN -- relance depuis son but (gardien passeur) ; corner repoussé puis repris par le gardien monté (gardien buteur sans passeur)
    "gkclear": "Relance du gardien",
    "gkcorner": "Corner repris par le gardien",
    # v13.6.6 : nouveaux buts. Ceux qui ont un passeur : le passeur est TOUJOURS l'auteur de la dernière passe avant la frappe.
    "onetwo": "Un-deux", "triangle": "Jeu en triangle", "cutback": "Passe en retrait", "lob": "Lob du gardien",
    "volley": "Demi-volée", "bicycle": "Retournée acrobatique", "fkhead": "Tête sur coup franc", "fkshort": "Coup franc joué court",
    # v13.6.6 : sans passeur (ou presque) : frappes lointaines, reprise de rebond, corner direct
    "bomb": "Frappe surpuissante", "curler": "Enroulé lointain", "rebound": "Reprise de rebond", "olympico": "Corner direct",
}

# v13.6.6 : types qui EXIGENT un passeur (le JS ne les met jamais en scène sans passeur) / types qui n'en ont jamais (sauf bomb et curler : variante avec passeur possible)
ASSIST_ONLY = ("onetwo", "triangle", "cutback", "lob", "volley", "bicycle", "fkhead", "fkshort")
NO_ASSIST_ONLY = ("rebound", "olympico")
SPECTACULAR = ("bicycle", "bomb", "curler", "lob", "olympico", "volley")   # gestes rares (libellé / futurs records)

# v13.5.11 : distance de tir en mètres par type d'animation : (minimum, maximum, plus fréquent). Mesurée du ballon au centre de la ligne de but.
# Le penalty est fixe (11 m) ; le coup franc direct est tiré hors de la surface (>= 18 m, la surface s'arrête à 16,5 m).
_SHOT_DIST = {
    "build": (5, 20, 11), "through": (4, 14, 8), "counter": (6, 20, 11), "solo": (6, 22, 12),
    "cross": (3, 12, 7), "corner": (3, 10, 6), "long": (20, 35, 25), "fk": (18, 32, 22),
    # v13.6.5 : relance du gardien (le buteur finit après la remise en jeu longue) ; gardien monté qui reprend un corner repoussé (tir très proche du but)
    "gkclear": (6, 22, 12), "gkcorner": (2, 9, 5),
    # v13.6.6 : nouveaux types (min, max, plus fréquent). Corner direct : le corner est tiré à ~34 m du centre du but (distance fixe du drapeau)
    "onetwo": (5, 18, 10), "triangle": (6, 20, 11), "cutback": (6, 16, 10), "lob": (4, 14, 8), "volley": (4, 18, 9), "bicycle": (4, 12, 7),
    "fkhead": (3, 12, 7), "fkshort": (18, 30, 22), "bomb": (26, 38, 29), "curler": (20, 30, 24), "rebound": (3, 14, 7), "olympico": (33, 36, 34),
}

# v13.5.11 : types possibles selon la nature du tir (mêmes pondérations que celles qui étaient tirées au hasard dans le JS en 13.5.10)
# v13.6.6 : poids de base d'un but AVEC passeur (anciens poids 13.5.11 réduits pour laisser de la place aux nouveaux types ; gestes spectaculaires : < 1 %)
_W_GOAL_ASSIST = {"build": 26, "cross": 17, "through": 14, "counter": 9, "corner": 11,
                  "onetwo": 7, "triangle": 6, "cutback": 5, "fkhead": 4, "fkshort": 1.5, "lob": 2, "volley": 2,
                  "bicycle": 0.6, "bomb": 0.8, "curler": 0.8}
# v13.6.4 : plus de « corner » pour un but sans passeur (un corner a un tireur = un passeur) ; « counter », « solo » et « long » sont mis en scène
#           sur une perte de balle adverse, sans aucune passe (cf. build() côté JS)
# v13.6.6 : idem sans passeur (la reprise de rebond est la plus fréquente des nouveautés ; bomb / curler / olympico rares)
_W_GOAL_SOLO = {"solo": 28, "long": 16, "counter": 20, "rebound": 18, "bomb": 5, "curler": 4, "olympico": 0.6}

# v13.6.6 : COHÉRENCE PAR POSTE -- multiplicateurs appliqués aux poids de base (1 = inchangé). Deux tables : le poste du BUTEUR (qui finit l'action)
#           et le poste du PASSEUR (qui la construit). Groupes : DC (axial), DL (latéraux DG/DD), MD, M, MO, A (ailiers AG/AD), BU (avant-centre).
#   BUTEUR : défenseur -> corners et coups francs de la tête ; milieu -> actions à passes (triangle, un-deux), frappes de loin, coups francs courts ;
#            ailier -> profondeur, contres, percées, enroulés, lobs ; avant-centre -> centres, volées, retournées, retraits, reprises de rebond.
#   PASSEUR : ailier / latéral -> centres, passes en retrait, volées ; défenseur central / milieu défensif -> longs ballons (profondeur, contre, lob) ;
#            milieu -> actions collectives ; milieu offensif -> passes décisives (profondeur, triangle, coups de pied arrêtés) ; avant-centre -> un-deux, remises.
_POST_GROUP = {"DC": "DC", "DG": "DL", "DD": "DL", "MD": "MD", "M": "M", "MO": "MO", "AG": "A", "AD": "A", "BU": "BU"}
_MULT_SCORER = {
    "DC": {"corner": 3.5, "fkhead": 3.0, "cross": 1.2, "rebound": 1.5, "volley": 0.7, "bicycle": 0.8, "through": 0.3, "counter": 0.4, "onetwo": 0.5,
           "triangle": 0.4, "cutback": 0.3, "lob": 0.2, "solo": 0.3, "bomb": 0.5, "curler": 0.3, "build": 0.7, "long": 0.4, "olympico": 0.2},
    "DL": {"corner": 1.6, "fkhead": 1.5, "cross": 0.8, "through": 0.6, "counter": 0.8, "onetwo": 0.8, "triangle": 0.7, "cutback": 0.6, "lob": 0.4,
           "solo": 0.6, "bomb": 1.0, "curler": 1.4, "build": 0.9, "long": 1.0, "olympico": 0.8},
    "MD": {"build": 1.3, "triangle": 1.6, "onetwo": 1.5, "bomb": 2.4, "curler": 1.8, "fkshort": 2.0, "fkhead": 1.0, "corner": 1.0, "rebound": 1.2,
           "cross": 0.6, "through": 0.6, "cutback": 0.5, "lob": 0.5, "solo": 0.5, "counter": 0.6, "long": 1.6, "olympico": 0.6},
    "M":  {"build": 1.4, "triangle": 2.0, "onetwo": 1.8, "bomb": 2.2, "curler": 2.0, "fkshort": 2.0, "volley": 1.3, "rebound": 1.2, "long": 1.4,
           "cross": 0.6, "corner": 0.7, "through": 0.8, "cutback": 0.7, "lob": 0.8, "solo": 0.8, "olympico": 0.8},
    "MO": {"build": 1.2, "triangle": 1.6, "onetwo": 1.6, "through": 1.2, "curler": 1.6, "bomb": 1.3, "cutback": 1.1, "lob": 1.3, "fkshort": 1.5,
           "cross": 0.8, "corner": 0.8, "solo": 1.1, "long": 1.2, "olympico": 1.0},
    "A":  {"through": 1.8, "counter": 1.5, "solo": 1.5, "curler": 1.7, "lob": 1.5, "onetwo": 1.2, "cutback": 1.0, "bomb": 0.9, "olympico": 1.8,
           "cross": 0.7, "corner": 0.5, "fkhead": 0.4, "triangle": 1.0, "build": 0.9, "rebound": 0.9},
    "BU": {"cross": 2.0, "volley": 2.0, "bicycle": 2.5, "fkhead": 1.5, "cutback": 1.8, "rebound": 2.0, "corner": 1.2, "lob": 1.3, "through": 1.3,
           "onetwo": 1.0, "triangle": 0.8, "bomb": 0.4, "curler": 0.5, "long": 0.6, "olympico": 0.2},
}
_MULT_ASSIST = {
    "A":  {"cross": 2.0, "cutback": 2.2, "through": 1.3, "volley": 1.6, "bicycle": 1.4, "corner": 1.3, "counter": 1.2, "onetwo": 1.0, "fkhead": 0.6},
    "DL": {"cross": 1.8, "volley": 1.4, "cutback": 1.0, "through": 0.8, "counter": 1.2, "corner": 0.8, "onetwo": 0.6, "triangle": 0.6, "fkhead": 0.5},
    "DC": {"through": 1.5, "counter": 1.5, "lob": 1.4, "cross": 0.3, "corner": 0.7, "fkhead": 0.8, "onetwo": 0.4, "triangle": 0.5, "cutback": 0.1,
           "build": 0.9, "bomb": 0.7, "fkshort": 0.3},
    "MD": {"through": 1.6, "counter": 1.4, "lob": 1.4, "build": 1.1, "triangle": 1.0, "cross": 0.5, "corner": 0.7, "fkhead": 1.0, "cutback": 0.5},
    "M":  {"build": 1.3, "triangle": 1.6, "onetwo": 1.4, "through": 1.2, "corner": 1.0, "fkhead": 1.2, "fkshort": 1.2, "cross": 0.8, "cutback": 0.8},
    "MO": {"through": 1.7, "triangle": 1.5, "onetwo": 1.6, "cutback": 1.2, "corner": 1.5, "fkhead": 1.8, "fkshort": 1.6, "lob": 1.5, "build": 1.0},
    "BU": {"onetwo": 1.8, "triangle": 1.4, "cutback": 1.3, "through": 1.0, "lob": 1.2, "cross": 0.5, "corner": 0.2, "fkhead": 0.2, "fkshort": 0.5},
}


# v13.6.6 : poids finaux d'un but selon le poste du buteur (pp) et, s'il y en a un, du passeur (ap) ; poste inconnu / gardien = poids de base
def _goal_weights(assist, pp, ap):
    w = dict(_W_GOAL_ASSIST if assist else _W_GOAL_SOLO)
    for t, m in _MULT_SCORER.get(_POST_GROUP.get(pp), {}).items():
        if t in w:
            w[t] *= m
    if assist:
        for t, m in _MULT_ASSIST.get(_POST_GROUP.get(ap), {}).items():
            if t in w:
                w[t] *= m
    return w
_W_OTHER = {"build": 40, "counter": 15, "long": 18, "cross": 15, "solo": 12}

# v13.5.11 : natures d'événement qui sont des tirs (donc qui ont un type d'animation et une distance)
SHOT_KINDS = ("goal", "pen", "penmiss", "fk", "var", "save", "miss", "post")


# v13.5.11 : profil d'un tir -- type d'animation (« an »), distance au but en mètres (« d »), frappe de la tête (« hd », seulement si vrai).
# DÉTERMINISTE (graine = match + minute + nature + joueur) : un même but a toujours le même type et la même distance, et le JS ne tire plus rien au hasard
# pour ces deux données. Réutilisable plus tard pour les records (but le plus lointain, plus proche, par type de but...) : appeler shot_profile avec les
# mêmes arguments redonne exactement la même valeur, sans rien stocker.
# v13.6.5 : + gks (le buteur est le GARDIEN) et gka (le passeur est le GARDIEN), posés par match_sheet.goal_minutes.
#           - gardien PASSEUR : un seul scénario possible = relance depuis son but (« gkclear ») ;
#           - gardien BUTEUR avec passeur : tête sur corner (le passeur est le tireur du corner) ;
#           - gardien BUTEUR sans passeur : corner repoussé (tir stoppé par le gardien adverse ou un défenseur) puis repris par le gardien monté (« gkcorner »).
#           Les buts de gardien tombent dans les derniers instants du match (cf. match_sheet.GK_GOAL_FROM).
# v13.6.6 : + pp (poste du buteur) et ap (poste du passeur) : ils déplacent les chances de chaque type de but (cf. _goal_weights)
def shot_profile(mid, kind, minute, side, player, assist=None, fk=False, gks=False, gka=False, pp=None, ap=None):
    r = _random.Random(f"{mid}|{minute}|{kind}|{player or ''}|13.5.11")
    if kind in ("pen", "penmiss"):
        return {"an": "pen", "d": 11}
    if kind in ("goal", "var") and (gks or gka):   # v13.6.5 : scénarios imposés quand un gardien est buteur ou passeur
        # (même nombre de tirages qu'avant pour une distance : la graine reste celle du but)
        an = "gkclear" if gka else ("corner" if assist else "gkcorner")
        lo, hi, mode = _SHOT_DIST[an]
        out = {"an": an, "d": int(round(r.triangular(lo, hi, mode)))}
        if an == "corner":
            out["hd"] = 1   # v13.6.5 : le gardien marque de la tête sur corner
        if gks:
            out["gks"] = 1
        if gka:
            out["gka"] = 1
        return out
    if kind == "fk" or (fk and kind != "goal"):
        an = "fk"
    else:
        w = _goal_weights(bool(assist), pp, ap) if kind in ("goal", "var") else _W_OTHER   # v13.6.6 : poids selon les postes
        an = r.choices(list(w), weights=list(w.values()))[0]
    lo, hi, mode = _SHOT_DIST[an]
    if kind not in ("goal", "var") and an not in ("fk", "long"):
        hi = hi + 3   # une grosse occasion ratée / arrêtée part en moyenne un peu plus loin qu'un but
    out = {"an": an, "d": int(round(r.triangular(lo, hi, mode)))}
    if an in ("cross", "corner") and r.random() < .7:
        out["hd"] = 1
    if an == "fkhead":
        out["hd"] = 1   # v13.6.6 : tête sur coup franc = toujours de la tête
    return out

# v13.5.9 : feuille de style (préfixe ms-a- : n'entre en conflit avec aucune autre classe de la fiche)
CSS = """
/* v13.5.9 : animations des moments clés */
.ms-ev[data-ev]{cursor:pointer;border-radius:6px}.ms-ev[data-ev]:hover,.ms-ev[data-ev]:focus-visible{background:#1b2030;outline:none}
.ms-ev[data-ev] .min::after{content:" \\25B8";color:#6b7385;font-size:11px}.ms-ev.ms-on{background:#232b44}
.ms-a-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px}.ms-a-bar label{font-size:12.5px;color:#9aa0ab;margin-left:auto;cursor:pointer}
.ms-a-btn{background:#232b44;color:#dfe6ff;border:1px solid #3a4560;border-radius:8px;padding:5px 12px;font-size:13px;cursor:pointer}
.ms-a-btn:hover{background:#2c3656}.ms-a-btn[disabled]{opacity:.45;cursor:default}
.ms-a{display:none;margin:0 0 12px;border:1px solid #2a3040;border-radius:10px;overflow:hidden;background:#12151c}.ms-a.open{display:block}
.ms-a-head{display:flex;gap:10px;align-items:center;padding:8px 12px;background:#171b25;font-size:13px}.ms-a-title{font-weight:600;flex:1}
.ms-a-score{font-variant-numeric:tabular-nums;color:#c8d0e6}.ms-a svg{display:block;width:100%;height:auto}
.ms-a-banner{position:absolute;left:50%;top:10px;transform:translateX(-50%) scale(.9);opacity:0;background:rgba(10,12,18,.86);color:#fff;border-radius:999px;padding:6px 16px;font-size:14px;font-weight:700;white-space:nowrap;pointer-events:none;transition:opacity .25s,transform .25s}
.ms-a-banner.show{opacity:1;transform:translateX(-50%) scale(1)}.ms-a-banner.bad{background:rgba(150,30,36,.92)}.ms-a-banner.var{background:rgba(176,132,20,.94)}
.ms-a-wrap{position:relative}
@media (prefers-reduced-motion:reduce){.ms-a-banner{transition:none}}
/* v13.5.11 : joueur en contact avec le ballon (bandeau bas-gauche du terrain) + distance du but dans la timeline */
.ms-a-holder{position:absolute;left:10px;bottom:8px;display:none;max-width:72%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;background:rgba(10,12,18,.86);color:#fff;border:2px solid #fff;border-radius:999px;padding:4px 12px;font-size:13px;font-weight:600;pointer-events:none}
.ms-a-holder.show{display:block}.ms-dist{color:#9aa0ab}
"""

# v13.5.9 : terrain (105 x 68, vue de dessus) -- lignes, surfaces, points de penalty, buts (les calques d'animation viennent par-dessus)
_PITCH = (
    '<svg viewBox="-3 -3 111 74" role="img" aria-label="Terrain de football vu de dessus">'
    '<rect x="-3" y="-3" width="111" height="74" fill="#1d5f35"/>'
    + "".join(f'<rect x="{x}" y="0" width="10.5" height="68" fill="#216b3b"/>' for x in (10.5, 31.5, 52.5, 73.5, 94.5))
    + '<g fill="none" stroke="#e8f3ec" stroke-width=".35" opacity=".9">'
    '<rect x="0" y="0" width="105" height="68"/><line x1="52.5" y1="0" x2="52.5" y2="68"/><circle cx="52.5" cy="34" r="9.15"/>'
    '<rect x="0" y="13.84" width="16.5" height="40.32"/><rect x="88.5" y="13.84" width="16.5" height="40.32"/>'
    '<rect x="0" y="24.84" width="5.5" height="18.32"/><rect x="99.5" y="24.84" width="5.5" height="18.32"/>'
    '<path d="M16.5 26.7 A9.15 9.15 0 0 1 16.5 41.3"/><path d="M88.5 26.7 A9.15 9.15 0 0 0 88.5 41.3"/></g>'
    '<g fill="#e8f3ec"><circle cx="52.5" cy="34" r=".5"/><circle cx="11" cy="34" r=".5"/><circle cx="94" cy="34" r=".5"/></g>'
    '<g fill="none" stroke="#f4f4f4" stroke-width=".6"><rect x="-2.2" y="30.34" width="2.2" height="7.32"/><rect x="105" y="30.34" width="2.2" height="7.32"/></g>'
    '<g class="ms-a-layer"></g></svg>'
)

# v13.5.9 : script d'animation (JavaScript pur). Repère de dessin : l'équipe qui attaque marque à droite (x = 105) ; X() retourne le repère
# pour l'équipe extérieure (qui attaque vers la gauche). Toutes les trajectoires sortent d'un générateur à graine (rnd).
# v13.5.10 : moteur d'animation réécrit -- effectifs complets sur le terrain (tous les joueurs présents à la minute de l'action, noms réels), enchaînements
# de 2 à 6 passes entre vrais coéquipiers avant le tir, 7 situations de jeu (action collective, contre-attaque, centre, corner, percée en solo,
# frappe de loin, passe en profondeur), duel gardien, tête ou pied, séance de tirs au but animée (tous les tireurs, gardiens, score en direct),
# « Résumé animé » étendu (coup d'envoi, mi-temps, prolongation, moments clés, fin du match, tirs au but ; option remplacements et jaunes).
# Les situations sont tirées au hasard avec la graine (match, minute, type) : jamais de contradiction avec la fiche.
JS = r"""
(function(){function init(){
var root=document.getElementById('ms-a');if(!root)return;
var L=root.querySelector('.ms-a-layer'),TI=root.querySelector('.ms-a-title'),SB=root.querySelector('.ms-a-score'),BN=root.querySelector('.ms-a-banner');
var NS='http://www.w3.org/2000/svg',MID=root.getAttribute('data-mid'),HOME=root.getAttribute('data-home'),AWAY=root.getAttribute('data-away');
var XI=[[],[]],END=+root.getAttribute('data-end')||90,SO=null;try{XI=JSON.parse(root.getAttribute('data-xi')||'[[],[]]')}catch(e){}
try{SO=JSON.parse(root.getAttribute('data-so')||'null')}catch(e){}
var CH='#5b8bd6',CA='#e0636a',reduce=false,enabled=true,token=0,raf=0,dir=0,tl=document.querySelector('.ms-tl');
try{reduce=window.matchMedia('(prefers-reduced-motion: reduce)').matches}catch(e){}
try{enabled=localStorage.getItem('ms-anim-off')!=='1'}catch(e){}
// v13.5.11 : état de la scène en cours -- FR numéro d'image, SHP blocs qui coulissent avec le ballon, CAR porteur du ballon (le ballon le suit), HL dernier joueur en contact,
// BALL ballon, CUR effectifs de la scène, PB position précédente du ballon
var FR=0,SHP=false,CAR=null,HL=null,BALL=null,CUR=null,PB=null,MEM=null,CONT=false,HD=root.querySelector('.ms-a-holder');   // v13.5.11 : MEM = positions de fin de la scène précédente, CONT = continuité active (Résumé animé)
// v13.5.11 : plafond de profondeur de chaque ligne quand les blocs coulissent vers l'avant (équipe / adversaire) : pas d'empilement sur la ligne de but
var CAPO={G:5,DC:80,DG:84,DD:84,MD:86,M:90,MO:94,AG:96,AD:96,BU:97},CAPD={G:104,DC:96,DG:96,DD:96,MD:90,M:92,MO:90,AG:85,AD:85,BU:82};
var POSN={G:'Gardien',DG:'Latéral gauche',DD:'Latéral droit',DC:'Défenseur central',M:'Milieu',MD:'Milieu défensif',MO:'Milieu offensif',AG:'Ailier gauche',AD:'Ailier droit',BU:'Attaquant'};
function h32(s){var h=2166136261;for(var i=0;i<s.length;i++){h^=s.charCodeAt(i);h=Math.imul(h,16777619)}return h>>>0}
function rnd(s){var a=h32(s);return function(){a=a+0x6D2B79F5|0;var t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}}
function el(tag,at,par){var e=document.createElementNS(NS,tag);for(var k in at)e.setAttribute(k,at[k]);(par||L).appendChild(e);return e}
function X(x){return dir?105-x:x}
function lerp(a,b,t){return a+(b-a)*t}
function ease(t){return t<.5?2*t*t:1-Math.pow(-2*t+2,2)/2}
function bez(p0,c,p1,t){var u=1-t;return[u*u*p0[0]+2*u*t*c[0]+t*t*p1[0],u*u*p0[1]+2*u*t*c[1]+t*t*p1[1]]}
function cl(v,a,b){return Math.max(a,Math.min(b,v))}
function short(n){if(!n)return'';var p=String(n).split(' ');return p.length>1?p[0].charAt(0)+'. '+p.slice(1).join(' '):n}
function pick(R,a){return a[Math.floor(R()*a.length)]}
function wpick(R,o){var t=0,k;for(k in o)t+=o[k];var r=R()*t;for(k in o){r-=o[k];if(r<=0)return k}return k}
// ---- primitives SVG ---------------------------------------------------------------------------------------------------------------
function pl(x,y,col,label,keeper,big){var g=el('g',{});var c=el('circle',{r:big?2:1.5,fill:keeper?'#f1c232':col,stroke:'#0b0e14','stroke-width':.3},g);
 var t=el('text',{y:4.3,'text-anchor':'middle','font-size':2.6,fill:'#fff','stroke':'#0b0e14','stroke-width':.5,'paint-order':'stroke','font-family':'system-ui,sans-serif'},g);t.textContent=short(label);
 g.setAttribute('transform','translate('+X(x)+' '+y+')');return{g:g,t:t,c:c,x:x,y:y,col:col,base:short(label),big:!!big}}   // v13.5.11 : base = nom affiché hors contact avec le ballon
function lab(o,name){if(name){o.t.textContent=short(name);o.c.setAttribute('r',2);o.c.setAttribute('stroke','#fff');o.base=short(name);o.big=true}}   // v13.5.11 : base/big
function mv(o,x,y){o.x=x;o.y=y;o.g.setAttribute('transform','translate('+X(x)+' '+y+')')}
function ball(x,y){var c=el('circle',{r:.95,fill:'#fff',stroke:'#111','stroke-width':.3});bm(c,x,y);BALL=c;return c}   // v13.5.11 : BALL
function bm(c,x,y,r){c.x=x;c.y=y;c.setAttribute('cx',X(x));c.setAttribute('cy',y);if(r)c.setAttribute('r',r)}
function banner(t,cls){BN.textContent=t;BN.className='ms-a-banner show'+(cls?' '+cls:'')}
// v13.5.11 : clear remet aussi à zéro l'état de la scène (porteur, bandeau, blocs)
function clear(){L.innerHTML='';BN.className='ms-a-banner';BN.textContent='';CAR=null;HL=null;BALL=null;CUR=null;PB=null;SHP=false;if(HD){HD.className='ms-a-holder';HD.textContent=''}}
function net(){return el('rect',{x:dir?-2.2:105,y:30.34,width:2.2,height:7.32,fill:'#fff','fill-opacity':0})}
function put(o,x,y){if(o.g)mv(o,x,y);else bm(o,x,y)}
// ---- moteur d'étapes : {d: durée ms, f: function(p 0..1)} exécutées l'une après l'autre ; reduce : image finale directe ---------------------
function run(steps,done){var my=++token,i=0,t0=0;cancelAnimationFrame(raf);
 if(reduce){for(var k=0;k<steps.length;k++)steps[k].f(1);done&&done();return}
 function next(){if(my!==token)return;if(i>=steps.length){done&&done();return}var s=steps[i++];t0=0;
  (function tick(ts){if(my!==token)return;if(!t0)t0=ts;var p=s.d?Math.min(1,(ts-t0)/s.d):1;FR++;s.f(p);flow();if(p<1)raf=requestAnimationFrame(tick);else next()})(performance.now())}   // v13.5.11 : FR++ et flow() à chaque image
 next()}
function wait(d){return{d:d,f:function(){}}}
function now(fn){return{d:1,f:function(p){if(p===1)fn()}}}
// v13.5.11 : o.drv=FR (objet piloté à cette image : le flux n'y touche pas) ; le ballon qui part n'est plus attaché au porteur
function go(o,x1,y1,d,cv){var s=null;return{d:d,f:function(p){if(!s){s=[o.x,o.y];if(o===BALL)CAR=null}o.drv=FR;var q=ease(p),r=cv?bez(s,[(s[0]+x1)/2,(s[1]+y1)/2+cv],[x1,y1],q):[lerp(s[0],x1,q),lerp(s[1],y1,q)];put(o,r[0],r[1])}}}
function par(){var a=arguments,d=1,i;for(i=0;i<a.length;i++)d=Math.max(d,a[i].d);return{d:d,f:function(p){for(var i=0;i<a.length;i++)a[i].f(a[i].d?Math.min(1,p*d/a[i].d):1)}}}
// ---- effectifs : tous les joueurs sur le terrain à la minute de l'action ------------------------------------------------------------
var AN={G:[4,34,0],DG:[26,58,0],DD:[26,10,0],DC:[26,34,16],M:[42,34,15],MD:[38,34,10],MO:[54,34,14],AG:[64,60,0],AD:[64,8,0],BU:[70,34,11]};
var DEF=['G','DG','DC','DC','DD','M','M','MO','AG','BU','AD'];
function roster(s,t){var r=[],i,x;for(i=0;i<XI[s].length;i++){x=XI[s][i];if(x[2]<=t&&t<=x[3])r.push({n:x[0],p:AN[x[1]]?x[1]:'M'})}
 if(r.length<8){r=[];for(i=0;i<DEF.length;i++)r.push({n:'',p:DEF[i]})}return r}
// v13.5.11 : layout reçoit J (aléatoire à graine) : léger décalage de chaque joueur -> la composition de départ n'est plus identique d'une action à l'autre ;
// chaque joueur porte son équipe (team), son camp (own) et un index (i) ; la scène courante est mémorisée dans CUR (pour flow)
function layout(side,t,J){var C={own:[],opp:[],by:{},gk:null,ogk:null,side:side,col:side?CA:CH,oc:side?CH:CA},ix=[0,0];CUR=C;
 [true,false].forEach(function(own){var tm=own?side:1-side,list=roster(tm,t),by={};list.forEach(function(q){(by[q.p]=by[q.p]||[]).push(q)});
  for(var p in by){var a=AN[p],k=by[p].length;by[p].forEach(function(q,i){var y=a[1]+(i-(k-1)/2)*a[2],x=own?(p==='G'?4:a[0]*.95+10):(p==='G'?103.6:105-a[0]*.58-4),yy=own?y:68-y,
    jx=p==='G'?0:(J()-.5)*5,jy=p==='G'?0:(J()-.5)*4;
   var o=pl(cl(x+jx,2,103.6),cl(yy+jy,3,65),own?C.col:C.oc,'',p==='G');o.n=q.n;o.p=q.p;o.team=tm;o.own=own;o.i=ix[tm]++;(own?C.own:C.opp).push(o);if(q.n)C.by[q.n]=o;if(p==='G')own?C.gk=o:C.ogk=o})}});
 return C}
function dotOf(C,name,x,y){if(name&&C.by[name]){return C.by[name]}var o=pl(x,y,C.col,name||'',false,true);o.n=name;o.p='M';o.team=C.side;o.own=true;o.i=99;C.own.push(o);return o}   // v13.5.11 : rattaché à l'équipe (flow)
function outfield(C){return C.own.filter(function(o){return o.p!=='G'})}
function nearest(list,o,skip){var b=null,bd=1e9;list.forEach(function(q){if(q===skip)return;var d=(q.x-o.x)*(q.x-o.x)+(q.y-o.y)*(q.y-o.y);if(d<bd){bd=d;b=q}});return b}
// v13.5.11 : passe -- le ballon part du porteur, le receveur s'y rend, le receveur devient porteur à l'arrivée. L'ancienne version capturait la position de TOUS les
// joueurs à la construction de l'animation : chaque passe les ramenait à leur place de départ (« la compo se remet pareil à chaque fois »). Maintenant ce sont
// flow() (blocs équipe / adversaire qui coulissent avec le ballon, pressing, gardien) et les positions réelles courantes qui font vivre le jeu.
function pass(C,b,to,x,y,d,arc){var s=0;return par(go(b,x+.9,y,d,arc),go(to,x,y,d),{d:d,f:function(p){if(!s){s=1;CAR=null}if(p===1)setH(to,true)}})}
// v13.5.11 : conduite de balle -- le ballon reste collé au porteur (flow)
function carry(b,o,x,y,d){var s=0;return par(go(o,x,y,d),{d:d,f:function(){if(!s){s=1;setH(o,true)}}})}
// v13.5.11 : joueur en contact avec le ballon -- bandeau + nom sur le terrain + anneau ; car=true : le ballon le suit
function tag(o,on){if(!o||!o.t)return;if(on){o.t.textContent=short(o.n)||POSN[o.p]||'';o.c.setAttribute('r',2.4);o.c.setAttribute('stroke','#ffe27a');o.c.setAttribute('stroke-width',.7)}
 else{o.t.textContent=o.base||'';o.c.setAttribute('r',o.big||o.base?2:1.5);o.c.setAttribute('stroke',o.base?'#fff':'#0b0e14');o.c.setAttribute('stroke-width',.3)}}
function setH(o,car){CAR=car?o:null;if(HL&&HL!==o)tag(HL,false);HL=o;if(!o)return;tag(o,true);
 if(HD){HD.textContent='⚽ '+(o.n||POSN[o.p]||'Joueur')+(o.p==='G'?' (gardien)':'');HD.style.borderColor=o.col;HD.className='ms-a-holder show'}}
// v13.5.11 : « flow » -- appelé après CHAQUE image. 1) le ballon suit son porteur ; 2) tant que SHP est actif, tous les joueurs libres coulissent d'une fraction
// du déplacement du ballon (équipe : suit le jeu ; adversaire : recule / se resserre vers le ballon, un peu plus que l'équipe) ; 3) pressing : les deux adversaires
// les plus proches du ballon se rapprochent ; 4) le gardien adverse suit le ballon sur sa ligne. Les positions persistent d'une passe à l'autre.
function flow(){var b=BALL;if(!b||!CUR)return;if(CAR&&b.drv!==FR)bm(b,CAR.x+1.2,CAR.y);var bx=b.x,by=b.y;
 if(SHP&&PB){var dx=bx-PB[0],dy=by-PB[1];
  if(dx||dy)CUR.own.concat(CUR.opp).forEach(function(o){if(o.p==='G'||o.drv===FR||o===CAR)return;var cp=(o.own?CAPO:CAPD)[o.p]||92,nx=o.x+(o.own?.3:.38)*dx;if(dx>0)nx=Math.min(nx,Math.max(o.x,cp));mv(o,cl(nx,3,103),cl(o.y+(o.own?.2:.3)*dy,3,65))});   // v13.5.11 : plafond par poste
  var pr=CUR.opp.filter(function(o){return o.p!=='G'&&o.drv!==FR}),p1=nearest(pr,{x:bx,y:by});
  if(p1&&Math.hypot(p1.x-bx,p1.y-by)>5)mv(p1,p1.x+(bx+3-p1.x)*.03,p1.y+(by-p1.y)*.03);
  var p2=nearest(pr,{x:bx,y:by},p1);if(p2&&Math.hypot(p2.x-bx,p2.y-by)>9)mv(p2,p2.x+(bx+6-p2.x)*.015,p2.y+(by-p2.y)*.015);
  var g=CUR.ogk;if(g&&g.drv!==FR)mv(g,g.x,cl(g.y+(34+(by-34)*.25-g.y)*.08,29,39))}
 PB=[bx,by]}
function mode(f){return now(function(){SHP=f})}   // v13.5.11 : active / coupe le coulissement des blocs
// ---- situations : construisent l'action jusqu'au tireur ; renvoie {sh: tireur, how: libellé, head: frappe de la tête ?, duel: face au gardien, kx: position du gardien} ----
// v13.5.11 : le TYPE (ev.an) et la DISTANCE (ev.d) viennent de Python (match_anim.shot_profile) ; le script ne les tire plus au hasard. Le tireur frappe à
// exactement ev.d mètres du centre de la ligne de but (point de tir SP).
// v13.6.5 : + gkclear (relance du gardien depuis son but) et gkcorner (corner repoussé, repris par le gardien monté)
var HOW={build:'Action collective',counter:'Contre-attaque',cross:'Centre',corner:'Corner',solo:'Percée en solo','long':'Frappe de loin',through:'Passe en profondeur',gkclear:'Relance du gardien',gkcorner:'Corner repris par le gardien',
 // v13.6.6 : nouveaux buts
 onetwo:'Un-deux',triangle:'Jeu en triangle',cutback:'Passe en retrait',lob:'Lob du gardien',volley:'Demi-volée',bicycle:'Retournée acrobatique',fkhead:'Tête sur coup franc',fkshort:'Coup franc joué court',
 bomb:'Frappe surpuissante',curler:'Enroulé lointain',rebound:'Reprise de rebond',olympico:'Corner direct'};
var ASO=['onetwo','triangle','cutback','lob','volley','bicycle','fkhead','fkshort'],NAO=['rebound','olympico'];   // v13.6.6 : types avec passeur obligatoire / sans passeur obligatoire
// v13.5.11 : point de tir à d mètres du but (angle aléatoire borné) ; coup franc : toujours hors de la surface (x <= 87,5)
function spot(R,d,fk){var m=fk?Math.min(.6,Math.acos(Math.min(1,17.5/d))):(d<8?1:d<16?.75:.5),a=(R()-.5)*2*m;return[cl(105-d*Math.cos(a),40,104),cl(34+d*Math.sin(a),5,63)]}
// v13.5.11 : les n joueurs de champ « de relais » (du plus reculé au plus avancé) hors tireur et passeur
function relay(of,sh,as,n){var pool=of.filter(function(o){return o!==sh&&o!==as}).sort(function(a,c){return a.x-c.x}),seq=[],cnt=Math.min(n,pool.length);for(var i=0;i<cnt;i++)seq.push(pool[Math.floor(i*pool.length/cnt)]);return{pool:pool,seq:seq}}
// v13.5.11 : joueurs envoyés dans la surface sur un centre / corner (les plus avancés), placés autour du point de tir sans le recouvrir
// (v13.5.11 : d = durée de la course en ms -- les joueurs rejoignent la surface en courant au lieu d'apparaître d'un coup)
function boxRun(C,ev,R,SP,skip,d){var o=C.own.filter(function(q){return skip.indexOf(q)<0&&q.p!=='G'}).sort(function(a,c){return c.x-a.x}).slice(0,3),a=[];
 o.forEach(function(q,i){a.push(go(q,cl(SP[0]-2-(i%2)*2.5,84,100),cl(SP[1]+[-9,8,15][i],12,56),d))});
 C.opp.filter(function(q){return q.p!=='G'}).slice(0,4).forEach(function(q,i){a.push(go(q,cl(SP[0]+1.5+(i%2)*2.5,88,101),cl(SP[1]+(i-1.5)*5.5,8,60),d))});
 return a.length?par.apply(null,a):wait(1)}
function build(C,ev,R,st,b,sit,SP){
 var of=outfield(C),shy=SP[1],out={how:HOW[sit]},n=sit==='solo'?1+Math.floor(R()*2):(ev.k==='goal'||ev.k==='var'?3+Math.floor(R()*4):2+Math.floor(R()*4));
 var sh=dotOf(C,ev.p,70,shy);lab(sh,ev.p);var as=ev.a?dotOf(C,ev.a,60,30):null;if(as)lab(as,ev.a);
 var rl=relay(of,sh,as,n),starter=rl.seq[0]||as||sh,rc=rl.seq.slice(1);
 // v13.6.4 : BUT SANS PASSEUR (solo / long / counter) -- perte de balle d'un joueur ADVERSE : il porte le ballon, le buteur le lui prend, puis finit seul.
 //           Aucune passe d'un coéquipier, aucun relais, aucun centre : le buteur est le seul joueur de son équipe à toucher le ballon.
 if((ev.k==='goal'||ev.k==='var')&&!as&&(sit==='solo'||sit==='counter'||sit==='long')){
  var ox=sit==='counter'?26+R()*10:sit==='long'?cl(SP[0]-26-R()*6,38,72):44+R()*10,oy=cl(shy+(R()<.5?-14:14),8,60),
   vic=nearest(C.opp.filter(function(q){return q.p!=='G'}),{x:ox,y:oy}),sy=oy>34?-1:1;
  mv(sh,cl(ox-11,8,80),cl(oy+sy*8,6,62));
  if(vic){mv(vic,ox,oy);bm(b,ox+1.2,oy);setH(vic,true)}else bm(b,ox,oy);
  st.push(mode(true));
  // l'adversaire conduit le ballon vers son propre but ; le buteur le rattrape et lui prend le ballon (perte de balle)
  st.push(par(vic?carry(b,vic,ox-4,oy,650):wait(650),go(sh,ox-5.5,oy+sy*1.5,650)),now(function(){setH(sh,true)}));
  var cv=nearest(C.opp.filter(function(q){return q.p!=='G'}),sh,vic);
  if(sit==='counter'){var tx=SP[0]-1.2,ty=SP[1];st.push(par(carry(b,sh,tx,ty,1900),cv?go(cv,tx-4,ty+(R()<.5?-5:5),1900):wait(1)))}
  else if(sit==='long'){st.push(carry(b,sh,SP[0]-1.2,SP[1],950));out.far=true}
  else{var zy=cl(shy+(R()<.5?-13:13),8,60),zx=Math.min(66,SP[0]-12);
   st.push(par(carry(b,sh,zx,zy,850),vic?go(vic,zx-7,zy+(zy>34?-4:4),850):wait(1)),par(carry(b,sh,SP[0]-1.2,shy,800),cv?go(cv,SP[0]-3,shy+(R()<.5?-5:5),800):wait(1)))}
  out.sh=sh;out.nb=0;out.how=HOW[sit]+' sur perte de balle adverse';return out}
 // ---- contre-attaque : relance profonde, passe longue au meneur, course, (passe au tireur)
 if(sit==='counter'){var lead=as&&as!==sh?as:sh,c0=starter===lead?(of.filter(function(o){return o!==lead})[0]||lead):starter;
  mv(c0,28+R()*8,cl(c0.y,12,56));bm(b,c0.x,c0.y);setH(c0,true);st.push(mode(true));
  var ly=cl(lead.y,12,56),dfn=nearest(C.opp,lead),tx=as?SP[0]-9:SP[0]-1.2,ty=as?cl(SP[1]+(R()<.5?-7:7),10,58):SP[1];
  st.push(carry(b,c0,c0.x+12,c0.y,800),pass(C,b,lead,56+R()*8,ly,800,-3),par(carry(b,lead,tx,ty,1000),dfn?go(dfn,tx-3,ty+(R()<.5?-4:4),1000):wait(1)));
  if(as)st.push(pass(C,b,sh,SP[0]-.9,SP[1],520));
  out.sh=sh;return out}
 bm(b,starter.x,starter.y);setH(starter,true);
 var wing=null;
 if(sit==='cross'){wing=as&&as!==sh?as:(rc.pop()||starter)}else if(as&&as!==starter)rc.push(as);
 rc=rc.filter(function(o){return o!==wing&&o!==sh&&o!==starter});
 // ---- enchaînement de passes (les positions de départ sont lues À L'EXÉCUTION : plus de retour à la case départ)
 st.push(mode(true));var xs=starter.x,xe=Math.max(xs+8,SP[0]-9);
 rc.forEach(function(r,i){var px=lerp(xs+4,xe,(i+1)/(rc.length+1)),py=cl(r.y+(R()-.5)*14,6,62);st.push(pass(C,b,r,px,py,420+R()*220,R()<.3?(R()<.5?-4:4):0))});
 out.sh=sh;out.nb=rc.length+1;
 if(sit==='cross'){var wy=R()<.5?5:63;
  st.push(par(pass(C,b,wing,80+R()*5,wy,520),go(sh,SP[0],SP[1],520),boxRun(C,ev,R,SP,[sh,wing],520)),mode(false),wait(250),go(b,SP[0],SP[1],700,wy<34?6:-6));   // v13.5.11 : le centre atterrit sur le tireur (bug 13.5.10 : visait sa position de départ)
  out.head=ev.an?!!ev.hd:R()<.7;out.how=HOW.cross;return out}
 if(sit==='through'){st.push(par(go(b,SP[0],SP[1],800,R()<.5?5:-5),go(sh,SP[0]-.9,SP[1],800)));out.duel=true;out.kx=cl(SP[0]+3.2,95.5,101.5);return out}
 if(sit==='solo'){st.push(pass(C,b,sh,44+R()*10,cl(sh.y,12,56),480));
  var d1=nearest(C.opp,sh),d2=nearest(C.opp,sh,d1),zy=cl(shy+(R()<.5?-13:13),8,60),zx=Math.min(66,SP[0]-12);
  st.push(par(carry(b,sh,zx,zy,850),d1?go(d1,zx-1,zy+(zy>34?-3:3),850):wait(1)),par(carry(b,sh,SP[0]-1.2,shy,800),d2?go(d2,SP[0]-3,shy+(R()<.5?-5:5),800):wait(1)));out.nb=0;return out}
 // action collective / frappe de loin : le dernier passeur trouve le tireur au point de tir
 st.push(pass(C,b,sh,SP[0]-.9,SP[1],520));if(sit==='long')out.far=true;return out}
// v13.6.4 : le tireur du corner (ev.a) est toujours un autre joueur que le buteur ; plus jamais appelé pour un but sans passeur (cf. plan)
function corner(C,ev,R,st,b,SP){var sh=dotOf(C,ev.p,90,34);lab(sh,ev.p);var cy=R()<.5?0:68,tk=ev.a?dotOf(C,ev.a,100,cy):nearest(outfield(C),{x:105,y:cy},sh);lab(tk,ev.a||tk.n);
 mv(tk,103,cy);bm(b,104.4,cy);
 // v13.6.5 : GARDIEN BUTEUR (tête sur corner) -- il est monté dans la surface adverse dès le début du corner (dernières minutes), son but reste vide
 if(sh.p==='G'||ev.gks){mv(sh,cl(82+R()*4,78,86),cl(28+R()*12,24,44));st.push(now(function(){banner('🧤 Dernières minutes : le gardien est monté','')}),wait(800))}
 st.push(par(boxRun(C,ev,R,SP,[sh,tk],700),go(sh,SP[0],SP[1],700)),wait(250));
 st.push(now(function(){setH(tk,false)}),par(go(b,SP[0],SP[1],950,cy?-9:9),go(tk,103,cy,1)));return{sh:sh,how:HOW.corner,head:ev.an?!!ev.hd:R()<.7}}
// v13.6.5 : GARDIEN PASSEUR -- seul scénario possible : RELANCE DEPUIS SON BUT. Le gardien (ev.a) a le ballon au pied de sa ligne de but, dégage long ;
//           le buteur (ev.p) démarque dans la moitié adverse, contrôle sous la pression d'un défenseur puis finit seul (aucun autre coéquipier ne touche le ballon).
function gkclear(C,ev,R,st,b,SP){var gk=dotOf(C,ev.a,4,34);lab(gk,ev.a);mv(gk,4,34);var sh=dotOf(C,ev.p,70,SP[1]);lab(sh,ev.p);
 var px=cl(SP[0]-24-R()*8,46,70),py=cl(SP[1]+(R()<.5?-13:13),8,60),dfn=nearest(C.opp.filter(function(q){return q.p!=='G'}),{x:px,y:py});
 mv(sh,cl(px-14,28,60),cl(py+(py>34?-6:6),6,62));bm(b,5.4,34);setH(gk,true);
 st.push(mode(true),now(function(){banner('🧤 Relance du gardien : '+short(ev.a),'')}),wait(700),
  par(pass(C,b,sh,px,py,1300,py>34?9:-9),dfn?go(dfn,px+2.5,py+(py>34?3:-3),1300):wait(1)),
  par(carry(b,sh,SP[0]-1.2,SP[1],1500),dfn?go(dfn,SP[0]-4,SP[1]+(R()<.5?-5:5),1500):wait(1)));
 return{sh:sh,how:HOW.gkclear,nb:0,far:ev.d>=20}}
// v13.6.5 : GARDIEN BUTEUR SANS PASSEUR -- corner : une première frappe (tête) est stoppée par le gardien adverse ou par un défenseur, le ballon revient
//           dans les pieds du gardien monté (il attendait au bord de la surface) qui frappe et marque. Pas de passeur : le tireur du corner ne donne pas la balle au buteur.
// v13.6.6 : généralisé en REPRISE DE REBOND pour un joueur de champ (sans passeur) : la 1re frappe (corner ou frappe de loin d'un coéquipier) est repoussée,
//           le buteur reprend. Une frappe n'est pas une passe : le but reste sans passeur.
function rebound(C,ev,R,st,b,SP,gkS){var sh=dotOf(C,ev.p,84,34);lab(sh,ev.p);
 if(gkS)mv(sh,cl(82+R()*4,78,86),cl(28+R()*12,24,44));else mv(sh,cl(SP[0]-9,74,90),cl(SP[1]+(R()<.5?-9:9),12,56));
 var corner=gkS||R()<.55,cy=R()<.5?0:68,tk=corner?nearest(outfield(C),{x:105,y:cy},sh):null,hm=nearest(outfield(C),{x:96,y:34},tk||sh)||tk,og=C.ogk,byGk=R()<.5,
  df=nearest(C.opp.filter(function(q){return q.p!=='G'}),{x:97,y:34}),hy=cl(34+(R()<.5?-4:4),28,40),gy=34+(hy>34?-1.6:1.6),
  intro=gkS?'🧤 Dernières minutes : le gardien est monté':(corner?'⛳ Corner':'Frappe de loin');
 if(corner){if(tk)mv(tk,103,cy);bm(b,104.4,cy)}else{if(hm)mv(hm,84+R()*3,cl(34+(R()<.5?-6:6),20,48));bm(b,hm?hm.x:84,hm?hm.y:34);if(hm)setH(hm,true)}
 st.push(mode(true),now(function(){banner(intro,'')}),wait(gkS?800:400),
  par(boxRun(C,ev,R,SP,[sh,tk,hm],700),(corner&&hm)?go(hm,96,hy,700):wait(1)),wait(200));
 if(corner){if(tk)st.push(now(function(){setH(tk,false)}));st.push(go(b,96,hy,900,cy?-9:9))}
 var why=byGk?'🧤 première frappe repoussée par le gardien':'🛡 première frappe contrée par un défenseur';
 st.push(now(function(){if(hm)setH(hm,false);banner(why,'')}),
  par(go(b,102.2,gy,380),byGk&&og?go(og,102,gy,380):(df?go(df,99.5,hy,380):wait(1))),
  par(go(b,SP[0]-.9,SP[1],700,R()<.5?-3:3),go(sh,SP[0],SP[1],700),og?go(og,103.6,34,700):wait(1)));
 return{sh:sh,how:gkS?HOW.gkcorner:HOW.rebound,head:false,nb:0}}
function gkcorner(C,ev,R,st,b,SP){return rebound(C,ev,R,st,b,SP,true)}
// ---- v13.6.6 : nouvelles mises en scène. RÈGLE : le passeur (ev.a) est l'auteur de la DERNIÈRE passe avant la frappe du buteur (ev.p) ----
function defOf(C,x,y){return nearest(C.opp.filter(function(q){return q.p!=='G'}),{x:x,y:y})}
// un-deux : le buteur donne à un partenaire (le mur), qui lui rend en une touche (= la passe décisive), puis frappe
function onetwo(C,ev,R,st,b,SP){var sd=R()<.5?-1:1,sh=dotOf(C,ev.p,70,SP[1]);lab(sh,ev.p);var as=dotOf(C,ev.a,60,30);lab(as,ev.a);
 var ax=cl(SP[0]-13,40,86),ay=cl(SP[1]-sd*11,8,60),dfn=defOf(C,SP[0]-8,SP[1]);
 mv(sh,cl(SP[0]-24-R()*4,40,74),cl(SP[1]+sd*10,8,60));mv(as,ax-5,ay-sd*3);bm(b,sh.x,sh.y);setH(sh,true);
 st.push(mode(true),par(pass(C,b,as,ax,ay,430),go(sh,SP[0]-10,SP[1]+sd*3,430),dfn?go(dfn,SP[0]-8,SP[1]+sd*2,430):wait(1)),
  par(pass(C,b,sh,SP[0]-.9,SP[1],520),dfn?go(dfn,SP[0]-5,SP[1]+sd*3,520):wait(1)));
 return{sh:sh,how:HOW.onetwo,nb:0}}
// jeu en triangle : buteur -> relayeur -> passeur -> buteur (la dernière passe vient du passeur)
function triangle(C,ev,R,st,b,SP){var sd=R()<.5?-1:1,sh=dotOf(C,ev.p,70,SP[1]);lab(sh,ev.p);var as=dotOf(C,ev.a,60,30);lab(as,ev.a);
 var r=relay(outfield(C),sh,as,1).seq[0];if(!r)return onetwo(C,ev,R,st,b,SP);
 var rx=cl(SP[0]-26,34,72),ry=cl(SP[1]+sd*17,6,62),ax=cl(SP[0]-14,40,86),ay=cl(SP[1]-sd*11,8,60),dfn=defOf(C,SP[0]-9,SP[1]);
 mv(sh,cl(SP[0]-27,34,72),cl(SP[1]+sd*5,8,60));mv(r,rx-6,ry+sd*3);mv(as,ax-6,ay-sd*3);bm(b,sh.x,sh.y);setH(sh,true);
 st.push(mode(true),par(pass(C,b,r,rx,ry,420),go(sh,SP[0]-18,SP[1]+sd*4,420)),
  par(pass(C,b,as,ax,ay,430),go(sh,SP[0]-9,SP[1]+sd*2,430),dfn?go(dfn,SP[0]-9,SP[1]+sd*3,430):wait(1)),
  pass(C,b,sh,SP[0]-.9,SP[1],520));
 return{sh:sh,how:HOW.triangle,nb:2}}
// passe en retrait : le passeur déborde jusqu'à la ligne de fond puis remet en retrait sur le buteur, qui frappe en première intention
function cutback(C,ev,R,st,b,SP){var wy=R()<.5?5:63,sh=dotOf(C,ev.p,70,SP[1]);lab(sh,ev.p);var as=dotOf(C,ev.a,60,30);lab(as,ev.a);
 var dfn=defOf(C,96,wy);mv(as,76,wy+(wy<34?3:-3));bm(b,as.x,as.y);setH(as,true);
 st.push(mode(true),par(carry(b,as,99.5,wy,1100),dfn?go(dfn,97,wy+(wy<34?3:-3),1100):wait(1)),
  par(pass(C,b,sh,SP[0]-.9,SP[1],560),boxRun(C,ev,R,SP,[sh,as],560)));
 return{sh:sh,how:HOW.cutback,nb:0}}
// tête sur coup franc : le passeur est le tireur du coup franc (excentré, ~30 m), le buteur monte de la tête dans la surface
function fkhead(C,ev,R,st,b,SP){var sh=dotOf(C,ev.p,90,34);lab(sh,ev.p);var fy=R()<.5?12:56,fx=cl(70+R()*8,66,80),
 tk=ev.a?dotOf(C,ev.a,fx-4,fy):nearest(outfield(C),{x:fx,y:fy},sh);lab(tk,ev.a||tk.n);mv(tk,fx-3.4,fy+(fy<34?-2:2));bm(b,fx,fy);
 st.push(par(boxRun(C,ev,R,SP,[sh,tk],800),go(sh,SP[0],SP[1],800)),wait(250),now(function(){setH(tk,false)}),go(tk,fx-1.6,fy+(fy<34?-.8:.8),300),
  go(b,SP[0],SP[1],950,fy<34?7:-7));
 return{sh:sh,how:HOW.fkhead,head:true}}
// coup franc joué court : le tireur (buteur) donne à un partenaire (passeur) qui lui rend le ballon ; le tireur frappe
function fkshort(C,ev,R,st,b,SP){var sd=R()<.5?2.4:-2.4,fx=SP[0]-4,fy=SP[1],sh=dotOf(C,ev.p,fx-3,fy+3);lab(sh,ev.p);var as=dotOf(C,ev.a,fx+1,fy-6);lab(as,ev.a);
 bm(b,fx,fy);mv(sh,fx-2.6,fy+sd*.5);mv(as,fx+.5,fy-sd*1.9);
 var opn=C.opp.filter(function(q){return q.p!=='G'});opn.slice(0,4).forEach(function(q,i){mv(q,cl(fx+9.15,3,100),cl(fy+(i-1.5)*2.1,3,65))});
 st.push(now(function(){setH(sh,false)}),pass(C,b,as,fx+1.2,fy-sd*1.4,420),pass(C,b,sh,SP[0]-.9,SP[1],520));
 return{sh:sh,how:HOW.fkshort,nb:0}}
// corner direct (olympico) : le tireur du corner marque directement, sans passeur -- le ballon rentre en courbe depuis le coin
function olympico(C,ev,R,st,b,SP){var cy=R()<.5?0:68,sh=dotOf(C,ev.p,100,cy);lab(sh,ev.p);mv(sh,103,cy);bm(b,104.4,cy);var BP=[94,34];
 st.push(par(boxRun(C,ev,R,BP,[sh],700),wait(700)),now(function(){setH(sh,false)}),go(b,96.5,cy?41:27,720,cy?-12:12));
 return{sh:sh,how:HOW.olympico,arc:true}}
// types « classiques » mis en scène avec une variante : frappe surpuissante / enroulé lointain (build 'long'), volée / retournée (build 'cross'), lob (build 'through')
function viaBuild(C,ev,R,st,b,SP,base,how,x){var o=build(C,ev,R,st,b,base,SP);o.how=how;for(var k in x)o[k]=x[k];return o}
// v13.6.4 : but SANS passeur -> uniquement solo / long / counter (perte de balle adverse, aucune passe) ; corner, centre, passe en profondeur et action
// collective exigent un passeur. Une ancienne donnée (ev.an = corner...) sur un but sans passeur est ramenée à l'un de ces trois types.
function plan(C,ev,R,st,b,SP){var hasA=!!ev.a,gl=ev.k==='goal'||ev.k==='var'||ev.k==='fk',
 // v13.6.5 : GARDIEN buteur / passeur (drapeaux Python ev.gks / ev.gka, ou poste lu dans l'effectif de la scène) -> scénarios imposés
 gP=!!(ev.gks||(ev.p&&C.by[ev.p]&&C.by[ev.p].p==='G')),gA=!!(ev.gka||(ev.a&&C.by[ev.a]&&C.by[ev.a].p==='G'));
 if(gl&&ev.k!=='fk'&&(gP||gA)){if(gA)return gkclear(C,ev,R,st,b,SP);if(hasA){ev.an='corner';ev.hd=1;return corner(C,ev,R,st,b,SP)}return gkcorner(C,ev,R,st,b,SP)}
 var w=gl?(hasA?{build:34,cross:22,through:18,counter:12,corner:14}:{solo:30,'long':24,counter:22}):{build:40,counter:15,'long':18,cross:15,solo:12};
 var sit=ev.an&&HOW[ev.an]?ev.an:wpick(R,w);
 // v13.6.6 : COHÉRENCE passeur -- un type qui exige un passeur n'est jamais joué sans passeur ; un type sans passeur (reprise, corner direct) n'est jamais joué avec un passeur
 if(gl&&!hasA&&ASO.indexOf(sit)>=0)sit=wpick(R,{solo:28,'long':16,counter:20,rebound:18});
 if(gl&&hasA&&NAO.indexOf(sit)>=0)sit=wpick(R,{build:34,cross:22,through:18,counter:12,corner:14});
 if(gl&&!hasA&&sit!=='solo'&&sit!=='long'&&sit!=='counter'&&sit!=='gkcorner'&&sit!=='rebound'&&sit!=='olympico'&&sit!=='bomb'&&sit!=='curler')sit=wpick(R,{solo:30,'long':24,counter:22});   // v13.5.11 : type imposé par Python (ev.an) ; tirage au hasard seulement pour d'anciennes données sans type
 if(sit==='gkclear')return gkclear(C,ev,R,st,b,SP);if(sit==='gkcorner')return gkcorner(C,ev,R,st,b,SP);   // v13.6.5
 // v13.6.6 : nouveaux types
 if(sit==='onetwo')return onetwo(C,ev,R,st,b,SP);if(sit==='triangle')return triangle(C,ev,R,st,b,SP);if(sit==='cutback')return cutback(C,ev,R,st,b,SP);
 if(sit==='fkhead')return fkhead(C,ev,R,st,b,SP);if(sit==='fkshort')return fkshort(C,ev,R,st,b,SP);if(sit==='olympico')return olympico(C,ev,R,st,b,SP);
 if(sit==='rebound')return rebound(C,ev,R,st,b,SP,false);
 if(sit==='bomb')return viaBuild(C,ev,R,st,b,SP,'long',HOW.bomb,{far:true,arc:true});if(sit==='curler')return viaBuild(C,ev,R,st,b,SP,'long',HOW.curler,{far:true,curve:true});
 if(sit==='volley')return viaBuild(C,ev,R,st,b,SP,'cross',HOW.volley,{head:false,arc:true});if(sit==='bicycle')return viaBuild(C,ev,R,st,b,SP,'cross',HOW.bicycle,{head:false,arc:true});
 if(sit==='lob')return viaBuild(C,ev,R,st,b,SP,'through',HOW.lob,{arc:true});
 if(sit==='corner')return corner(C,ev,R,st,b,SP);return build(C,ev,R,st,b,sit,SP)}
// ---- scènes -----------------------------------------------------------------------------------------------------------------------
function shotSteps(C,ev,R,st,b,sh,res,o){var gy=34,kp=C.ogk||pl(103.6,gy,C.oc,'',true);if(ev.g)lab(kp,ev.g);
 var goalLeft=R()<.5,ty=goalLeft?31.4+R()*1.6:35.0+R()*1.6,fk=ev.k==='fk'||(ev.fk&&ev.k!=='goal'),curve=fk?(goalLeft?-9:9):0,fx0=0,fy0=0,ky0=34,sv=null;
 if(o.curve&&!fk)curve=goalLeft?-9:9;   // v13.6.6 : enroulé lointain   // v13.5.11 : ky0 = position réelle du gardien au début de la frappe
 var n=net();
 st.push(now(function(){SHP=false;setH(sh,false)}));   // v13.5.11 : le tireur est en contact avec le ballon ; les blocs se figent pour la frappe
 var kx=o.kx||98.5;if(o.duel){st.push(go(kp,kx,34,500))}   // v13.5.11 : le gardien sort à la rencontre du tireur (kx)
 var shot={d:o.far?640:(o.head?420:520),f:function(p){if(!fx0){fx0=b.x;fy0=b.y;ky0=kp.y}var tx=105,y=ty;if(res==='off'){tx=106;y=goalLeft?27:41}if(res==='post'){y=goalLeft?30.34:37.66}
  var q=ease(p),c=[(fx0+tx)/2,(fy0+y)/2+curve],r=bez([fx0,fy0],c,[tx,y],q);bm(b,r[0],r[1],.95+(curve||o.head||o.arc?Math.sin(q*Math.PI)*.7:0));
  var dive=(res==='saved'||res==='post')?(y>=34?1:-1):(y>=34?-1:1),kyT=res==='saved'?y:34+dive*3.6;mv(kp,o.duel?lerp(kx,kx+1.5,q):103.6,lerp(ky0,kyT,q))}};
 st.push(shot);
 // v13.5.11 : libellé de l'animation = distance du tir (ev.d) + type d'animation (+ « de la tête », + nombre de passes)
 var pt=[ev.d+' m'];if(o.how)pt.push(o.how===HOW.build&&o.nb?'action de '+o.nb+' passes':o.how.toLowerCase());if(o.head)pt.push('de la tête');var how=' — '+pt.join(' · ');
 return{net:n,kp:kp,how:how,goalLeft:goalLeft,rebound:function(){sv=sv||[b.x,b.y,R()<.5?-6:6];return sv}}}
function shotScene(ev){
 var R=rnd(MID+'|'+ev.t+'|'+ev.k+'|'+(ev.p||'')),side=ev.s,st=[],k=ev.k;dir=side;var C=layout(side,ev.t,rnd(MID+'|j|'+ev.t+'|'+ev.k+'|'+(ev.p||''))),b=ball(60,34);   // v13.5.11 : J
 var res=ev.o||(k==='save'?'saved':k==='miss'?'off':k==='post'?'post':'goal');if(k==='goal'||k==='fk'||k==='var'||k==='pen')res='goal';
 // v13.5.11 : distance du tir en mètres (Python : ev.d ; repli pour d'anciennes données) et point de tir correspondant
 var D=ev.d||(k==='pen'||k==='penmiss'?11:ev.fk||k==='fk'?22:8+Math.floor(R()*14));ev.d=D;var SP=spot(R,D,false);
 var sh,o={};
 if(k==='pen'||k==='penmiss'){sh=dotOf(C,ev.p,80,34);lab(sh,ev.p);var pk=C.ogk||pl(103.6,34,C.oc,'',true);if(ev.g)lab(pk,ev.g);
  // joueurs hors de la surface pendant le penalty
  C.own.concat(C.opp).forEach(function(q,i){if(q===sh||q===C.ogk||q===C.gk)return;put(q,q.col===C.col?72+(i%3)*2:75+(i%3)*2,8+i*2.4)});
  mv(sh,78,34);bm(b,94,34);st.push(now(function(){setH(sh,false)}),go(sh,91.6,34,750));o={how:null}}   // v13.5.11 : porteur
 // v13.5.11 : coup franc -- le ballon est posé à D mètres du but (hors de la surface), le mur est à 9,15 m dans l'axe du but, le tireur prend son élan derrière le ballon
 else if(k==='fk'||(ev.fk&&k!=='goal')){var FS=spot(R,D,true),fx=FS[0],fy=FS[1],ux=105-fx,uy=34-fy,ul=Math.hypot(ux,uy)||1;ux/=ul;uy/=ul;
  sh=dotOf(C,ev.p,fx-4,fy+3);lab(sh,ev.p);bm(b,fx,fy);var sd=R()<.5?2.2:-2.2;mv(sh,fx-3.6*ux-uy*sd,fy-3.6*uy+ux*sd);
  var opn=C.opp.filter(function(q){return q.p!=='G'});
  opn.slice(0,4).forEach(function(q,i){mv(q,cl(fx+9.15*ux-uy*(i-1.5)*2.1,3,102),cl(fy+9.15*uy+ux*(i-1.5)*2.1,3,65))});
  opn.slice(4,7).forEach(function(q,i){mv(q,97,26+i*7)});
  C.own.filter(function(q){return q!==sh&&q.p!=='G'}).slice(0,4).forEach(function(q,i){mv(q,cl(fx+11+(i%2)*3,60,98),cl(26+i*5,6,62))});
  st.push(now(function(){setH(sh,false)}),go(sh,fx-1.9*ux,fy-1.9*uy,350));o={how:null,fk:true}}
 else{o=plan(C,ev,R,st,b,SP);sh=o.sh}   // v13.5.11 : SP
 var S=shotSteps(C,ev,R,st,b,sh,res,o);var n=S.net;
 if(k==='var'){st.push(now(function(){n.setAttribute('fill-opacity',.55)}),wait(500),now(function(){banner('📺 VAR en cours…','var')}),wait(1200),
   now(function(){n.setAttribute('fill-opacity',0);banner('✗ BUT REFUSÉ — '+(ev.r||'VAR'),'bad');
    if(ev.r==='hors-jeu'){var ox=X(Math.min(sh.x+3,100));el('line',{x1:ox,y1:2,x2:ox,y2:66,stroke:'#f1c232','stroke-width':.5,'stroke-dasharray':'2 1.4'})}}))}
 else if(res==='goal'){st.push(now(function(){n.setAttribute('fill-opacity',.6);banner('⚽ BUT ! '+short(ev.p)+' '+ev.t+"'"+(k==='pen'?' (pen.)':k==='fk'?' (c.f.)':'')+S.how)}),wait(600))}
 else if(res==='saved'){st.push(now(function(){setH(S.kp,false);banner('🧤 Arrêt'+(ev.g?' de '+short(ev.g):'')+(k==='penmiss'?' — penalty manqué ('+D+' m)':S.how),'')}),
   {d:420,f:function(p){var s=S.rebound(),q=ease(p);bm(b,lerp(s[0],98,q),lerp(s[1],s[1]+s[2],q))}},wait(500))}
 else if(res==='post'){st.push(now(function(){banner('🥅 Poteau !'+(k==='penmiss'?' — penalty manqué ('+D+' m)':S.how),'')}),
   {d:420,f:function(p){var s=S.rebound(),q=ease(p);bm(b,lerp(s[0],98,q),lerp(s[1],s[1]+(S.goalLeft?-6:6),q))}},wait(500))}
 else{st.push(now(function(){banner('🎯 À côté'+(k==='penmiss'?' — penalty manqué ('+D+' m)':S.how),'bad')}),wait(500))}
 return st}
function otherScene(ev){var R=rnd(MID+'|'+ev.t+'|'+ev.k+'|'+(ev.p||'')),side=ev.s,st=[],k=ev.k;dir=side;var C=layout(side,ev.t,rnd(MID+'|j|'+ev.t+'|'+ev.k+'|'+(ev.p||''))),col=C.col;   // v13.5.11 : J
 if(k==='yellow'||k==='red'){var pp=dotOf(C,ev.p,48,34);lab(pp,ev.p);mv(pp,48+R()*8,26+R()*16);var ref=pl(pp.x+4,pp.y+3,'#222','');
  var near=nearest(C.opp,pp);if(near)mv(near,pp.x-3,pp.y-2);
  var card=el('rect',{x:X(pp.x+4)-1,y:pp.y+3,width:2.4,height:3.4,fill:k==='red'?'#d33':'#f2d233',stroke:'#000','stroke-width':.25,rx:.3,opacity:0});
  st.push({d:500,f:function(p){card.setAttribute('opacity',p);card.setAttribute('y',lerp(pp.y+3,pp.y-5.5,ease(p)))}},
   now(function(){banner((k==='red'?'🟥 Expulsion':'🟨 Carton jaune')+' : '+short(ev.p)+(ev.w?' ('+ev.w+')':''),k==='red'?'bad':'')}),wait(700));
  if(k==='red')st.push(go(pp,pp.x,-3,800))}
 else if(k==='injury'){var ip=dotOf(C,ev.p,48,34);lab(ip,ev.p);mv(ip,40+R()*22,24+R()*20);var md=pl(ip.x,-1.5,'#fff','');
  st.push({d:500,f:function(p){ip.g.setAttribute('opacity',1-.35*p)}},{d:900,f:function(p){mv(md,ip.x,lerp(-1.5,ip.y-3,ease(p)))}},
   now(function(){var c=el('text',{x:X(ip.x),y:ip.y-3.8,'text-anchor':'middle','font-size':4});c.textContent='✚';c.setAttribute('fill','#e44');banner('🩹 '+short(ev.p)+' se blesse'+(ev.ty?' ('+ev.ty+')':''),'bad')}),wait(700))}
 else if(k==='sub'){var o=dotOf(C,ev.out,50,34);lab(o,ev.out);var i2=pl(52,70.5,col,ev.in,false,true),oy=o.y,ox=o.x;
  st.push({d:900,f:function(p){var q=ease(p);mv(o,lerp(ox,52,q),lerp(oy,70.5,q));mv(i2,52,lerp(70.5,oy,q))}},
   now(function(){banner('🔁 ↓ '+short(ev.out)+'   ↑ '+short(ev.in),'')}),wait(600))}
 return st}
// v13.5.11 : continuité entre deux moments du « Résumé animé » -- à la fin de chaque scène on mémorise la place de chaque joueur (par équipe + nom) et du ballon ;
// la scène suivante les fait partir de là et les fait glisser vers leur place de départ, au lieu de redessiner la composition d'un coup.
function saveMem(){if(!CONT||!CUR)return;var m={p:{},b:null};CUR.own.concat(CUR.opp).forEach(function(o){if(o.team!==undefined)m.p[o.team+':'+(o.n||o.p+o.i)]=[X(o.x),o.y]});if(BALL)m.b=[X(BALL.x),BALL.y];MEM=m}
function seam(st){var C=CUR,b=BALL;if(!MEM||!C)return st;var tg=[],mx=0;
 C.own.concat(C.opp).forEach(function(o){var m=MEM.p[o.team+':'+(o.n||o.p+o.i)];if(!m)return;var tx=o.x,ty=o.y,fx=dir?105-m[0]:m[0];mx=Math.max(mx,Math.hypot(tx-fx,ty-m[1]));mv(o,fx,m[1]);tg.push([o,tx,ty])});
 var dur=cl(500+mx*14,700,1600),a=tg.map(function(q){return go(q[0],q[1],q[2],dur)});
 if(b&&MEM.b){var bx=b.x,by=b.y;bm(b,dir?105-MEM.b[0]:MEM.b[0],MEM.b[1]);a.push(go(b,bx,by,dur))}
 return a.length?[par.apply(null,a)].concat(st):st}
function scene(ev){var k=ev.k,st=(k==='yellow'||k==='red'||k==='injury'||k==='sub')?otherScene(ev):shotScene(ev);return CONT?seam(st):st}
// ---- séance de tirs au but : tous les tireurs, tous les gardiens, score en direct ---------------------------------------------------
// v13.5.11 : séance de tirs au but corrigée -- 1) les joueurs attendent EN LIGNE hors de la surface (comme pour un penalty) au lieu d'un cercle au milieu du terrain ;
// 2) chaque tireur sort de sa ligne, tire, puis retourne dans la ligne et son point disparaît : le nom des buteurs ne s'accumule plus sur le point de penalty ;
// 3) les résultats des DEUX équipes (● marqué / ✕ raté) sont affichés en haut du terrain, une rangée par équipe (l'équipe 2 n'est plus en bas).
function shootout(so){clear();dir=0;var R=rnd(MID+'|so'),st=[],tally=[0,0],mk=[[],[]],kicks=so.kicks||[],line=[[],[]],used=[0,0];
 // v13.5.11 : ligne d'attente de chaque équipe (domicile x=74, extérieur x=68, décalées d'un demi-pas pour ne pas se superposer)
 [0,1].forEach(function(s){var r=roster(s,END).filter(function(q){return q.p!=='G'}).slice(0,10),n=r.length||10;
  for(var i=0;i<n;i++){var o=pl(s?68:74,(s?10.6:8)+i*5.2,s?CA:CH,'');o.g.setAttribute('opacity',.55);line[s].push(o)}});
 var gks=[0,1].map(function(s){var r=roster(s,END).filter(function(q){return q.p==='G'});return r.length?r[0].n:''});
 var b=ball(94,34),kp=pl(103.6,34,'#888','',true);net();
 // v13.5.11 : pastille de couleur d'équipe au début de chaque rangée de résultats (en haut du terrain)
 [0,1].forEach(function(s){el('circle',{cx:2,cy:(s?2.9:-0.6)-1.1,r:1,fill:s?CA:CH,stroke:'#0b0e14','stroke-width':.2})});
 function upd(){SB.textContent=HOME+' '+tally[0]+' – '+tally[1]+' '+AWAY+' (t.a.b.)'}
 function marks(){[0,1].forEach(function(s){mk[s].forEach(function(m,i){m.setAttribute('x',X(5+i*3.4))})})}
 // v13.5.11 : les deux rangées sont en haut (équipe 1 : y=-0,6 ; équipe 2 : y=2,9) ; avant : l'équipe 2 était en bas du terrain (y=70,2)
 function mkMark(s,ok){var t=el('text',{x:5+mk[s].length*3.4,y:s?2.9:-0.6,'font-size':3.2,fill:ok?'#6fdc8c':'#ff7b7b','font-family':'system-ui,sans-serif'});t.textContent=ok?'●':'✕';mk[s].push(t)}
 upd();
 kicks.forEach(function(kk,i){var s=kk.s,col=s?CA:CH,kr=null,Rk=rnd(MID+'|so|'+i),lo=null,sx=0,sy=0;
  // v13.5.11 : le tireur sort de SA ligne (le point de la ligne est masqué le temps du tir)
  st.push(now(function(){var gn=gks[1-s];lab(kp,gn);kp.c.setAttribute('fill','#f1c232');mv(kp,103.6,34);bm(b,94,34);
   lo=line[s][used[s]%line[s].length];used[s]++;sx=lo.x;sy=lo.y;lo.g.setAttribute('opacity',0);
   kr=pl(sx,sy,col,kk.n,false,true);setH(kr,false);banner('Tir au but '+(Math.floor(i/2)+1)+' — '+short(kk.n),'')}));
  st.push({d:reduce?1:800,f:function(p){if(kr){var q=ease(p);mv(kr,lerp(sx,91.6,q),lerp(sy,34,q))}}});   // v13.5.11 : trajet depuis la ligne
  var left=Rk()<.5,ty=left?31.5+Rk()*1.4:35.1+Rk()*1.4,res=kk.ok?'goal':wpick(Rk,{saved:5,off:3,post:2}),f0=null;
  st.push({d:560,f:function(p){if(!f0)f0=[b.x,b.y];var tx=105,y=ty;if(res==='off'){tx=106;y=left?27:41}if(res==='post'){y=left?30.34:37.66}
   var q=ease(p),r=bez(f0,[(f0[0]+tx)/2,(f0[1]+y)/2],[tx,y],q);bm(b,r[0],r[1]);
   var dive=(res==='saved')?(y>=34?1:-1):(y>=34?-1:1);mv(kp,103.6,lerp(34,res==='saved'?y:34+dive*3.6,q))}});
  st.push(now(function(){if(kk.ok)tally[s]++;mkMark(s,!!kk.ok);upd();banner(kk.ok?'⚽ Marqué !':res==='saved'?'🧤 Arrêté !':res==='post'?'🥅 Poteau !':'🎯 À côté !',kk.ok?'':'bad')}),wait(650));
  // v13.5.11 : le tireur retourne dans sa ligne puis son point est retiré (avant : il restait sur le point de penalty avec son nom -> les noms s'empilaient)
  st.push({d:reduce?1:450,f:function(p){if(kr){var q=ease(p);mv(kr,lerp(91.6,sx,q),lerp(34,sy,q))}}},
   now(function(){if(kr&&kr.g.parentNode)kr.g.parentNode.removeChild(kr.g);if(HL===kr)HL=null;if(HD){HD.className='ms-a-holder';HD.textContent=''}if(lo)lo.g.setAttribute('opacity',.55)}));
 });
 st.push(now(function(){var w=tally[0]>tally[1]?HOME:tally[1]>tally[0]?AWAY:'';banner('🏆 '+(w||'Séance terminée')+' gagne aux tirs au but ('+tally[0]+'–'+tally[1]+')','')}),wait(900));
 TI.textContent='Séance de tirs au but';return st}
function card(text,sub){return[now(function(){clear();dir=0;var t=el('text',{x:52.5,y:32,'text-anchor':'middle','font-size':6,'font-weight':700,fill:'#fff','font-family':'system-ui,sans-serif'});t.textContent=text;
 if(sub){var u=el('text',{x:52.5,y:40,'text-anchor':'middle','font-size':3.6,fill:'#cfe3d5','font-family':'system-ui,sans-serif'});u.textContent=sub}}),wait(1300)]}
// ---- panneau ------------------------------------------------------------------------------------------------------------------------
function show(row,done){var ev=JSON.parse(row.getAttribute('data-ev'));clear();root.classList.add('open');
 // v13.7.3 : une ligne peut porter son propre contexte de match (data-ctx = {mid,home,away,xi,end}) : plusieurs matchs sur une même page (top 3 du Prix Puskas)
 var cx=row.getAttribute('data-ctx');if(cx){try{var c=JSON.parse(cx);MID=c.mid;HOME=c.home;AWAY=c.away;XI=c.xi||[[],[]];END=c.end||90;SO=null}catch(e){}}
 var prev=tl&&tl.querySelector('.ms-on');if(prev)prev.classList.remove('ms-on');row.classList.add('ms-on');
 TI.textContent=ev.t+"' — "+ev.h;SB.textContent=ev.sc?HOME+' '+ev.sc[0]+' – '+ev.sc[1]+' '+AWAY:'';
 var st=scene(ev);run(st,function(){saveMem();done&&done()});   // v13.5.11 : saveMem
 try{root.scrollIntoView({block:'nearest',behavior:reduce?'auto':'smooth'})}catch(e){}}
var cur=null,auto=false;
var btnR=document.getElementById('ms-a-replay'),btnX=document.getElementById('ms-a-close'),btnAuto=document.getElementById('ms-a-auto'),tgl=document.getElementById('ms-a-toggle'),btnSO=document.getElementById('ms-a-so'),full=document.getElementById('ms-a-full'),soDone=null;
function stopAuto(){auto=false;CONT=false;MEM=null;btnAuto.textContent='▶ Résumé animé'}   // v13.5.11 : fin de la continuité
function open(row){if(!enabled)return;stopAuto();cur=row;soDone=null;show(row)}
function playSO(done){clear();root.classList.add('open');var prev=tl&&tl.querySelector('.ms-on');if(prev)prev.classList.remove('ms-on');cur=null;soDone=true;run(shootout(SO),done);try{root.scrollIntoView({block:'nearest'})}catch(e){}}
var rows=function(){return Array.prototype.slice.call(document.querySelectorAll('.ms-ev[data-ev]'))};
btnR.onclick=function(){MEM=null;if(soDone&&SO)playSO();else if(cur)show(cur)};   // v13.5.11 : MEM=null (rejouer repart du onze de départ)
btnX.onclick=function(){token++;stopAuto();root.classList.remove('open')};
if(btnSO)btnSO.onclick=function(){if(!enabled||!SO)return;stopAuto();playSO()};
btnAuto.onclick=function(){if(!enabled)return;if(auto){stopAuto();token++;return}
 var all=full&&full.checked,rs=rows().filter(function(r){var k=JSON.parse(r.getAttribute('data-ev')).k;return all||(k!=='sub'&&k!=='yellow')});
 if(!rs.length&&!SO)return;auto=true;CONT=true;MEM=null;   // v13.5.11 : continuité entre moments
 btnAuto.textContent='⏹ Arrêter';var i=0,ht=root.getAttribute('data-ht'),ft=root.getAttribute('data-ft'),seq=[];
 // séquence : coup d'envoi, moments clés, mi-temps (avant le premier moment après la 45e), fin du temps réglementaire, séance de tirs au but, coup de sifflet final
 seq.push({card:[HOME+' – '+AWAY,'Coup d\'envoi']});var htDone=!ht,regDone=END<=90;
 rs.forEach(function(r){var t=JSON.parse(r.getAttribute('data-ev')).t;if(!htDone&&t>45){seq.push({card:['Mi-temps',ht]});htDone=true}
  if(!regDone&&t>90){seq.push({card:['Prolongation','Fin du temps réglementaire']});regDone=true}seq.push({row:r})});
 if(!htDone)seq.push({card:['Mi-temps',ht]});seq.push({card:['Fin du match',ft||'']});if(SO)seq.push({so:1});
 (function step(){if(!auto||i>=seq.length){stopAuto();return}var q=seq[i++],gap=function(){setTimeout(step,reduce?150:350)};
  if(q.card){clear();root.classList.add('open');TI.textContent=q.card[0];SB.textContent='';run(card(q.card[0],q.card[1]),gap)}
  else if(q.so){playSO(gap)}else{cur=q.row;soDone=null;show(q.row,gap)}})()};
tgl.checked=enabled;tgl.onchange=function(){enabled=tgl.checked;try{localStorage.setItem('ms-anim-off',enabled?'0':'1')}catch(e){}if(!enabled)btnX.onclick()};
document.addEventListener('click',function(e){var r=e.target.closest&&e.target.closest('.ms-ev[data-ev]');if(r&&!e.target.closest('a'))open(r)});
document.addEventListener('keydown',function(e){if(e.key==='Escape'&&root.classList.contains('open')){btnX.onclick();return}
 if((e.key==='Enter'||e.key===' ')&&e.target.matches&&e.target.matches('.ms-ev[data-ev]')){e.preventDefault();open(e.target)}});
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
"""


# v13.5.10 : panneau + barre de commandes + script (une seule fois par fiche).
#   xi   = [[[nom, poste, première minute, dernière minute], ...] domicile, [...] extérieur] : joueurs affichés sur le terrain à la minute de l'action
#   end  = 90 ou 120 (prolongation) ; so = séance de tirs au but {"kicks": [{"s": 0|1, "n": nom, "ok": 0|1}]} ou None
#   ht / ft = scores à la mi-temps / en fin de match (cartons du « Résumé animé »)
def panel_html(mid, home, away, xi=None, end=90, so=None, ht="", ft=""):
    import json
    e = lambda s: _html.escape(str(s), quote=True)
    j = lambda o: e(json.dumps(o, ensure_ascii=False, separators=(",", ":")))
    return (
        '<div class="ms-a-bar">'
        '<button type="button" class="ms-a-btn" id="ms-a-auto">▶ Résumé animé</button>'
        '<label><input type="checkbox" id="ms-a-full"> avec remplacements et jaunes</label>'
        '<span style="font-size:12.5px;color:#9aa0ab">Cliquez sur un moment clé pour l\'animer (animations schématiques).</span>'
        '<label style="margin-left:auto"><input type="checkbox" id="ms-a-toggle" checked> Animations</label></div>'
        f'<div class="ms-a" id="ms-a" data-mid="{e(mid)}" data-home="{e(home)}" data-away="{e(away)}" data-end="{int(end)}" '
        f'data-xi="{j(xi or [[], []])}" data-so="{j(so) if so else "null"}" data-ht="{e(ht)}" data-ft="{e(ft)}">'
        '<div class="ms-a-head"><span class="ms-a-title"></span><span class="ms-a-score"></span>'
        '<button type="button" class="ms-a-btn" id="ms-a-replay">↻ Rejouer</button>'
        '<button type="button" class="ms-a-btn" id="ms-a-close" aria-label="Fermer">✕</button></div>'
        f'<div class="ms-a-wrap">{_PITCH}<div class="ms-a-banner" aria-live="polite"></div>'
        '<div class="ms-a-holder"></div></div></div>'
        f'<script>{JS}</script>'
    )
