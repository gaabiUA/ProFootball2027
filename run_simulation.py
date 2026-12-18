"""
run_simulation.py — Simulation ProFootball saison par saison, interactive.

Fonctionnement :
  - Une copie de travail de profootball.db est créée dans simulation_workdir/
    (le fichier original profootball.db N'EST JAMAIS modifié).
  - Chaque saison est simulée une par une (au lieu des 23 saisons d'un coup).
  - Après chaque saison : un journal texte complet de la simulation est
    sauvegardé (logs/) et un checkpoint complet de l'état du jeu est sauvegardé
    (checkpoints/). Les pages HTML ne sont plus écrites : on les consulte avec
    `python viewer.py` (elles sont construites au clic). Remettre
    WRITE_HTML_REPORTS = True pour retrouver l'ancien rapport statique.
  - Un menu s'affiche ensuite : Continuer / Arrêter / Revenir à une saison
    précédente (rollback complet de l'état, y compris joueurs/clubs/trophées).

Ce script doit être placé dans le même dossier que ProFootball2025.py
(match.py, players.py, saison.py, nations.py, table.py, all_infos.py,
profootball.db, save1/), ainsi que season_state.py et report_generator.py.
"""

import sys
import io
import os
import shutil
import contextlib
import random
import copy
from types import SimpleNamespace

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from season_state import (
    save_checkpoint, load_checkpoint, list_checkpoints,
    delete_checkpoints_after, restore_state,
    compress_existing_checkpoints,  # v13.8.0
)
from report_generator import generate_report

# ------------------------------------------------------------------
# 0) Mode « worker » : piloté par viewer.py (SimController) via un petit
# protocole texte au lieu du menu interactif [C]/[A]/[R].
#   - Commandes reçues sur stdin (une par ligne) : NEXT, ROLLBACK <année>,
#     EXPORT, QUIT.
#   - Événements envoyés sur stdout (préfixés "@@PF ", lus par viewer.py) :
#     READY <a> <b>, START <a>, DONE <a>, ROLLED <année>, EXPORTED <dossier>,
#     FAILED <raison>.
# Sans --worker (lancement manuel dans un terminal) : comportement inchangé,
# menu interactif classique.
# ------------------------------------------------------------------
WORKER_MODE = "--worker" in sys.argv


def _pf_event(*parts):
    """Envoie un événement au viewer sur le vrai stdout (jamais redirigé vers
    les logs de saison, cf. contextlib.redirect_stdout plus bas)."""
    print("@@PF " + " ".join(str(p) for p in parts), flush=True)


# ------------------------------------------------------------------
# 1) Dossier de travail : copie de la DB, jamais touchée l'originale
# ------------------------------------------------------------------
# PROFOOTBALL_WORKDIR : positionnée par viewer.py quand il démarre ce script
# en sous-processus, pour que les deux pointent vers le même dossier de
# travail même s'il a été choisi avec --workdir côté viewer.
WORKDIR = os.environ.get("PROFOOTBALL_WORKDIR") or os.path.join(SCRIPT_DIR, "simulation_workdir")
os.makedirs(WORKDIR, exist_ok=True)

_db_copy = os.path.join(WORKDIR, "profootball.db")
if not os.path.exists(_db_copy):
    shutil.copy(os.path.join(SCRIPT_DIR, "profootball.db"), _db_copy)
    print(f"Copie de travail de la base créée : {_db_copy}")
else:
    print(f"Reprise sur la copie de travail existante : {_db_copy}")

os.chdir(WORKDIR)
# À partir d'ici, tous les chemins relatifs ('profootball.db', 'save1/...')
# utilisés par match.py / table.py pointent vers WORKDIR, jamais vers l'original.

from players import *
from saison import *
from match import *
from nations import *
from all_infos import *
import coaches
import player_history
import captaincy
import set_pieces   # v13.6.1 : hiérarchie des tireurs de penalty / coup franc
import shirt_numbers   # v11.7.0 : numéros de maillot (club / sélection)
import economy
import regionalliga_at   # v12.16.0 : Regionalliga autrichienne (3e division)
import football_groups
# v13.2.0 : rivalités entre clubs (géographiques fixes, sportives évolutives) -- cf. rivalries.py
import rivalries
# v13.3.0 : rivalités entre joueurs (poste / génération) -- cf. player_rivalries.py
import player_rivalries
import club_recruitment
import squad_cap
squad_cap.install()   # 11.0.2 : garde de transfert du plafond d'effectif
import reserve_teams
import u21_teams   # v12.5.0 : équipes U21 (clubs sans équipe B)
import u21_market   # v12.5.0 : ventes / prêts vers les U21
import u21_competitions   # v12.5.0 : championnat U21 national + Youth League
import u21_nations   # v12.6.0 : sélections nationales U21 et leurs compétitions
import position_change   # v12.0.0 : changements de poste décidés par le coach (avant tout transfert)
import loans   # v12.3.0 : prêts de joueurs (retour en début de mercato, nouveaux prêts en fin de mercato)
import squad_completion   # v12.0.0 : complétion d'effectif (quarts européens + top 5 des 5 meilleurs championnats UEFA)
import uefa_coef   # v13.0.0 : classement UEFA des clubs sur 5 saisons (distinct de la note de niveau)
# v13.5.5 : badge « but le plus rapide » (club, sélection A / U21, compétition) -- registres et badges, cf. fast_goals.py
import fast_goals
# v13.5.11 : badge « but le plus lointain » (club, sélection A / U21, compétition / championnat) -- registres et badges, cf. far_goals.py
import far_goals
import competition_history   # v13.5.11 : rattachement des matchs « Championnat » à leur championnat (far_goals.league_resolver)
# v12.9.0 : centre de formation (note par club : qualité et plafond des jeunes générés)
import academy
import match_extras   # v13.8.0 : formation / tactique par match, chronologie remplacements + cartons
import coach_tenures   # v13.8.0 : mandats des coachs (raison de départ, bilan)
import club_season_summary   # v13.8.0 : fiche bilan de club par saison
import identifiers   # v13.8.0 : identifiants stables (uid) des joueurs, coachs et clubs
from league_registry import TOP_FLIGHT_ATTRS

#Liste club :
#Angleterre
club_pl = table_special(club_search("Angleterre", 1), "place")
club_pl2 = table_special(club_search("Angleterre", 2), "place")
club_pl3 = table_special(club_search("Angleterre", 3), "place")
promu_pl = [club_pl2[0], club_pl2[1], club_pl2[3]]
promu_pl2 = [club_pl3[0], club_pl3[1], club_pl3[3]]
pl_cup = Club("Crystal Palace", 79, 77)
pl_lcup = Club("Newcastle United", 82, 80)

#Italie
club_sa = table_special(club_search("Italie", 1), "place")
club_sa2 = table_special(club_search("Italie", 2), "place")
club_sa3 = table_special(club_search("Italie", 3), "place")
promu_sa = [club_sa2[0], club_sa2[1], club_sa2[2]]
promu_sa2 = [club_sa3[0], club_sa3[1], club_sa3[2], club_sa3[4]]
sa_cup = Club("Inter Milan", 86, 83)

#Espagne
club_liga = table_special(club_search("Espagne", 1), "place")
club_liga2 = table_special(club_search("Espagne", 2), "place")
club_liga3 = table_special(club_search("Espagne", 3), "place")
promu_liga = [club_liga2[0], club_liga2[1], club_liga2[2]]
promu_liga2 = [club_liga3[0], club_liga3[1], club_liga3[4], club_liga3[6]]
liga_cup = Club("FC Barcelona", 88, 84)

#Allemagne
club_bl = table_special(club_search("Allemagne", 1), "place")
club_bl2 = table_special(club_search("Allemagne", 2), "place")
club_bl3 = table_special(club_search("Allemagne", 3), "place")
promu_bl = [club_bl2[0], club_bl2[1], club_bl[15]]
promu_bl2 = [club_bl3[0], club_bl3[1], club_bl2[15]]
bl_cup = Club("FC Bayern München", 90, 83)

#France
club_l1 = table_special(club_search("France", 1), "place")
club_l12 = table_special(club_search("France", 2), "place")
club_l13 = table_special(club_search("France", 3), "place")
promu_l1 = [club_l12[0], club_l12[1], club_l12[2]]
promu_l12 = [club_l13[0], club_l13[1], club_l12[15]]
l1_cup = Club("Paris Saint-Germain", 83, 83)

#Pays Bas
club_er = table_special(club_search("Pays-Bas", 1), "atq")
club_er2 = table_special(club_search("Pays-Bas", 2), "atq")
promu_er = [club_er2[0], club_er2[1], club_er2[2]]
er_cup = Club("AZ Alkmaar", 69, 71)

#Portugal
club_lp = table_special(club_search("Portugal", 1), "atq")
club_lp2 = table_special(club_search("Portugal", 2), "atq")
club_lp3 = table_special(club_search("Portugal", 3), "atq")
promu_lp = [club_lp2[0], club_lp2[1], club_lp2[2]]
promu_lp2 = [club_lp3[0], club_lp3[1], club_lp3[2]]
lp_cup = Club("SC União Torreense", 64, 63)
lp_lcup = Club("Vitoria SC", 70, 71)

#Belgique
club_jpl = table_special(club_search("Belgique", 1), "atq")
club_jpl2 = table_special(club_search("Belgique", 2), "atq")
club_jpl3 = table_special(club_search("Belgique", 3), "place")
promu_jpl = [club_jpl2[0], club_jpl2[1]]
promu_jpl2 = [club_jpl3[0], club_jpl3[16]]
jpl_cup = Club("Union Saint-Gilloise", 77, 75)

#Turquie
club_sl = table_special(club_search("Turquie", 1), "atq")
club_sl2 = table_special(club_search("Turquie", 2), "atq")
promu_sl = [club_sl2[0], club_sl2[1], club_sl2[2], club_sl2[3]]
sl_cup = Club("Galatasaray SK", 85, 77)

#Tchéquie
club_fl = table_special(club_search("Tchéquie", 1), "atq")
club_fl2 = table_special(club_search("Tchéquie", 2), "atq")
promu_fl = [club_fl2[0], club_fl2[1], club_fl2[2]]
fl_cup = Club("Sigma Olomouc", 68, 69)

#Grèce
club_slg = table_special(club_search("Grèce", 1), "atq")
club_slg2 = table_special(club_search("Grèce", 2), "atq")
promu_slg = [club_slg2[0], club_slg2[1]]
slg_cup = Club("Olympiakos", 79, 76)

#Norvège
club_en = table_special(club_search("Norvège", 1), "atq")
club_en2 = table_special(club_search("Norvège", 2), "atq")
promu_en = [club_en2[0], club_en2[1], club_en2[2]]
# v11.10.0 : 2. divisjon (3e division norvégienne, 28 clubs en 2 groupes de 14), lue dans la base (ligue "2. Divisjon", div 3).
# Les groupes sont déduits de l'ORDRE DES ID en base : la 1re moitié = Avdeling 1, la 2e moitié = Avdeling 2. La liste est ensuite
# entrelacée (index pair = groupe 1, index impair = groupe 2, cf. competition.multi_group_league_tables), chaque groupe trié par
# niveau d'attaque décroissant.
_en3_all = sorted(club_search("Norvège", 3), key=lambda c: -c.place)   # place = -id : id croissants
if len(_en3_all) < 6 or len(_en3_all) % 2 != 0:
    raise SystemExit(f"2. divisjon (Norvège) : {len(_en3_all)} clubs trouvés ; il en faut un nombre pair (28 attendus, 2 groupes de 14).")
_en3_h = len(_en3_all) // 2
_en3_g1 = sorted(_en3_all[:_en3_h], key=lambda c: c.atq, reverse=True)
_en3_g2 = sorted(_en3_all[_en3_h:], key=lambda c: c.atq, reverse=True)
club_en3 = [c for pair in zip(_en3_g1, _en3_g2) for c in pair]
promu_en2 = [club_en3[0], club_en3[1], club_en3[2]]
en_cup = Club("Fredrikstad FK", 63, 60)

#Pologne
club_ek = table_special(club_search("Pologne", 1), "atq")
club_ek2 = table_special(club_search("Pologne", 2), "atq")
promu_ek = [club_ek2[0], club_ek2[1], club_ek2[2]]
ek_cup = Club("Legia Warszawa", 69, 68)

#Danemark
club_sld = table_special(club_search("Danemark", 1), "atq")
club_sld2 = table_special(club_search("Danemark", 2), "atq")
promu_sld = [club_sld2[0], club_sld2[1]]
club_sld3 = table_special(club_search("Danemark", 3), "atq")
promu_sld2 = [club_sld3[0], club_sld3[1]]
sld_cup = Club("FC Copenhague", 69, 71)

#Autriche
club_ba = table_special(club_search("Autriche", 1), "atq")
club_ba2 = table_special(club_search("Autriche", 2), "atq")
promu_ba = [club_ba2[0]]
# v12.16.0 : Regionalliga (3e division autrichienne, 63 clubs en 4 groupes régionaux Ost / Süd / Nord / West). Le groupe de
# chaque club est lu dans la base (tables league_groups + league_group_home) et conservé dans le registre ba3_regions
# {nom du club: (groupe, sous-groupe)} ; la liste de départ est entrelacée comme le classement fusionné (cf. regionalliga_at.py).
ba3_regions = regionalliga_at.load_regions()
club_ba3, promu_ba2 = regionalliga_at.initial_regionalliga(club_search("Autriche", 3), ba3_regions)
ba_cup = Club("Wolfsberger AC", 66, 67)

#Suisse
club_cssl = table_special(club_search("Suisse", 1), "atq")
club_cssl2 = table_special(club_search("Suisse", 2), "atq")
promu_cssl = [club_cssl2[0], club_cssl2[1]]
club_cssl3 = table_special(club_search("Suisse", 3), "atq")
promu_cssl2 = [club_cssl3[0]]
cssl_cup = Club("FC St.Gallen 1879", 67, 66)

#Israël
club_plis = table_special(club_search("Israël", 1), "atq")
club_plis2 = table_special(club_search("Israël", 2), "atq")
promu_plis = [club_plis2[0], club_plis2[1]]
plis_cup = Club("Hapoël Beer-Sheva", 75, 76)
plis_lcup = Club("Maccabi Tel Aviv FC", 74, 75)

#Écosse
club_ps = table_special(club_search("Écosse", 1), "atq")
club_ps2 = table_special(club_search("Écosse", 2), "atq")
promu_ps = [club_ps2[0], club_ps2[1], club_ps2[2]]
ps_cup = Club("Aberdeen", 69, 67)
ps_lcup = Club("Celtic", 76, 75)

#Croatie
club_hnl = table_special(club_search("Croatie", 1), "atq")
club_hnl2 = table_special(club_search("Croatie", 2), "atq")
promu_hnl = [club_hnl2[0]]
club_hnl3 = table_special(club_search("Croatie", 3), "atq")
promu_hnl2 = [club_hnl3[0], club_hnl3[1], club_hnl3[2], club_hnl3[3]]
hnl_cup = Club("Dinamo Zagreb", 70, 73)

#Azerbaïdjan
club_az = table_special(club_search("Azerbaïdjan", 1), "atq")
club_az2 = table_special(club_search("Azerbaïdjan", 2), "atq")
promu_az = [club_az2[0], 0]
az_cup = Club("Sabah FC", 53, 55)

#Slovaquie
club_nl = table_special(club_search("Slovaquie", 1), "atq")
club_nl2 = table_special(club_search("Slovaquie", 2), "atq")
promu_nl = [club_nl2[0], club_nl2[1]]
nl_cup = Club("FC Spartak Trnava", 65, 68)

#Hongrie
club_otp = table_special(club_search("Hongrie", 1), "atq")
club_otp2 = table_special(club_search("Hongrie", 2), "atq")
promu_otp = [club_otp2[0], club_otp2[1]]
otp_cup = Club("Paksi FC", 71, 69)

#Bulgarie
club_plb = table_special(club_search("Bulgarie", 1), "atq")
club_plb2 = table_special(club_search("Bulgarie", 2), "atq")
promu_plb = [club_plb2[0], club_plb2[1], club_plb2[2], club_plb2[3]]
plb_cup = Club("Ludogorets Razgrad", 68, 68)

#Russie
club_ru = table_special(club_search("Russie", 1), "atq")
club_ru2 = table_special(club_search("Russie", 2), "atq")
promu_ru = [club_ru2[0], club_ru2[1], club_ru2[2], club_ru2[3]]
ru_cup = Club("NK Celje", 71, 72)
ru_lcup = Club("Kyzyljar Petropavl", 64, 65)

#Ukraine
club_plu = table_special(club_search("Ukraine", 1), "atq")
club_plu2 = table_special(club_search("Ukraine", 2), "atq")
promu_plu = [club_plu2[0], club_plu2[1], club_plu2[2], club_plu2[3]]
plu_cup = Club("Shakhtar Donetsk", 72, 73)

#Slovénie
club_slv = table_special(club_search("Slovénie", 1), "atq")
club_slv2 = table_special(club_search("Slovénie", 2), "atq")
promu_slv = [club_slv2[0], club_slv2[1]]
slv_cup = Club("NK Celje", 64, 63)

#Finlande
club_fin = table_special(club_search("Finlande", 1), "atq")
club_fin2 = table_special(club_search("Finlande", 2), "atq")
promu_fin = [club_fin2[0], club_fin2[1]]
fin_cup = Club("Kuopion Palloseura", 66, 70)
fin_lcup = Club("FC Inter Turku", 64, 64)

#Chypre
club_cl = table_special(club_search("Chypre", 1), "atq")
club_cl2 = table_special(club_search("Chypre", 2), "atq")
promu_cl = [club_cl2[0], club_cl2[1], club_cl2[2]]
cl_cup = Club("AEK Larnaca", 72, 71)

#Roumanie
club_slr = table_special(club_search("Roumanie", 1), "atq")
club_slr2 = table_special(club_search("Roumanie", 2), "atq")
promu_slr = [club_slr2[0], club_slr2[1], club_slr2[2], club_slr2[3]]
slr_cup = Club("CFR Cluj", 68, 66)

#Kazakhstan
club_kaz = table_special(club_search("Kazakhstan", 1), "atq")
club_kaz2 = table_special(club_search("Kazakhstan", 2), "atq")
promu_kaz = [club_kaz2[0], club_kaz2[1], club_kaz2[2]]
kaz_cup = Club("FK Aktobe", 66, 65)

#Kosovo
club_kos = table_special(club_search("Kosovo", 1), "atq")
club_kos2 = table_special(club_search("Kosovo", 2), "atq")
promu_kos = [club_kos2[0], club_kos2[1], club_kos2[2]]
kos_cup = Club("FC Pristina", 65, 64)

#Îles Féroé
club_ilf = table_special(club_search("Îles Féroé", 1), "atq")
club_ilf2 = table_special(club_search("Îles Féroé", 2), "atq")
promu_ilf = [club_ilf2[0], club_ilf2[1]]
ilf_cup = Club("HB Tórshavn", 63, 63)

#Bosnie-Herzegovine
club_boh = table_special(club_search("Bosnie Herzegovine", 1), "atq")
club_boh2 = table_special(club_search("Bosnie Herzegovine", 2), "atq")
promu_boh = [club_boh2[0], club_boh2[1]]
boh_cup = Club("FK Sarajevo", 63, 64)

#Arménie
club_arm = table_special(club_search("Arménie", 1), "atq")
club_arm2 = table_special(club_search("Arménie", 2), "atq")
promu_arm = [club_arm2[0], club_arm2[1]]
arm_cup = Club("FC Noah", 63, 64)

#Luxembourg
club_bgl = table_special(club_search("Luxembourg", 1), "atq")
bgl_cup = Club("Differdange 03", 61, 65)

#Albanie
club_lux = table_special(club_search("Albanie", 1), "atq")
club_lux2 = table_special(club_search("Albanie", 2), "atq")
promu_lux = [club_lux2[0], club_lux2[1], club_lux2[2]]
lux_cup = Club("Dinamo Tirana", 58, 61)

#Moldavie
club_mol = table_special(club_search("Moldavie", 1), "atq")
club_mol2 = table_special(club_search("Moldavie", 2), "atq")
promu_mol = [club_mol2[0], club_mol2[1]]
mol_cup = Club("Sheriff Tiraspol", 58, 61)

#Suède
club_all = table_special(club_search("Suède", 1), "atq")
club_all2 = table_special(club_search("Suède", 2), "atq")
promu_all = [club_all2[0], club_all2[1], club_all2[2]]
all_cup = Club("BK Häcken", 52, 56)

#Islande
club_vl = table_special(club_search("Islande", 1), "atq")
club_vl2 = table_special(club_search("Islande", 2), "atq")
promu_vl = [club_vl2[0], club_vl2[1]]
vl_cup = Club("KA Akureyri", 48, 48)

#Bélarus
club_bel = table_special(club_search("Bélarus", 1), "atq")
club_bel2 = table_special(club_search("Bélarus", 2), "atq")
promu_bel = [club_bel2[0], club_bel2[1], club_bel2[2]]
bel_cup = Club("Nioman Hrodna", 42, 40)

#Andorre
club_and = table_special(club_search("Andorre", 1), "atq")
and_cup = Club("Inter Club Escaldes", 52, 56)

#Lettonie
club_let = table_special(club_search("Lettonie", 1), "atq")
club_let2 = table_special(club_search("Lettonie", 2), "atq")
promu_let = [club_let2[0], club_let2[1]]
let_cup = Club("FK RFS", 52, 56)

#République d'Irlande
club_pdi = table_special(club_search("République Irlande", 1), "atq")
club_pdi2 = table_special(club_search("République Irlande", 2), "atq")
promu_pdi = [club_pdi2[0], club_pdi2[1]]
pdi_cup = Club("Drogheda United", 48, 48)

#Malte
club_mal = table_special(club_search("Malte", 1), "atq")
club_mal2 = table_special(club_search("Malte", 2), "atq")
promu_mal = [club_mal2[0], club_mal2[1]]
mal_cup = Club("Hibernians FC", 42, 42)

#Macédoine du Nord
club_mcd = table_special(club_search("Macédoine du Nord", 1), "atq")
club_mcd2 = table_special(club_search("Macédoine du Nord", 2), "atq")
promu_mcd = [club_mcd2[0], club_mcd2[1], club_mcd2[2]]
mcd_cup = Club("Vardar Skopje", 42, 40)

#Serbie
club_sls = table_special(club_search("Serbie", 1), "atq")
club_sls2 = table_special(club_search("Serbie", 2), "atq")
promu_sls = [club_sls2[0], club_sls2[1], club_sls2[2], club_sls2[3]]
sls_cup = Club("Étoile rouge de Belgrade", 42, 42)

#Monténégro
club_mont = table_special(club_search("Monténégro", 1), "atq")
club_mont2 = table_special(club_search("Monténégro", 2), "atq")
promu_mont = [club_mont2[0], club_mont2[1], club_mont2[2]]
mont_cup = Club("Dečić Tuzi", 36, 38)

#Géorgie
club_geo = table_special(club_search("Géorgie", 1), "atq")
club_geo2 = table_special(club_search("Géorgie", 2), "atq")
promu_geo = [club_geo2[0], club_geo2[1], club_geo2[2]]
geo_cup = Club("FC Spaeri", 32, 32)

#Irlande du Nord
club_irn = table_special(club_search("Irlande du Nord", 1), "atq")
club_irn2 = table_special(club_search("Irlande du Nord", 2), "atq")
promu_irn = [club_irn2[0], club_irn2[1]]
irn_cup = Club("Dungannon Swifts", 34, 32)

#Lituanie
club_lun = table_special(club_search("Lituanie", 1), "atq")
club_lun2 = table_special(club_search("Lituanie", 2), "atq")
promu_lun = [club_lun2[0], club_lun2[1]]
lun_cup = Club("FK Banga", 32, 32)

#Pays de Galles
club_cp = table_special(club_search("Pays de Galles", 1), "atq")
club_cp2 = table_special(club_search("Pays de Galles", 2), "atq")
promu_cp = [club_cp2[0], club_cp2[1]]
cp_cup = Club("The New Saints", 34, 32)

#Saint-Marin
club_sama = table_special(club_search("Saint-Marin", 1), "atq")
sama_cup = Club("Associazione Calcio Virtus", 32, 32)

#Gibraltar
club_nlg = table_special(club_search("Gibraltar", 1), "atq")
nlg_cup = Club("JK Nõmme Kalju", 28, 30)

#Estonie
club_est = table_special(club_search("Estonie", 1), "atq")
club_est2 = table_special(club_search("Estonie", 2), "atq")
promu_est = [club_est2[0], club_est2[1]]
est_cup = Club("JK Nõmme Kalju", 28, 30)

#Europe
ucl_winner = Club("Paris Saint-Germain", 83, 83), Club("Arsenal", 86, 84), Club("FC Bayern München", 90, 83), Club("Atlético Madrid", 84, 81)
uel_winner = Club("Aston Villa", 81, 80), Club("SC Freiburg", 77, 79), Club("Nottingham Forest", 80, 78), Club("Sporting Clube de Braga", 75, 72)
uecl_winner = Club("Crystal Palace", 79, 77), Club("Rayo Vallecano", 76, 76), Club("Shakhtar Donetsk", 72, 73), Club("RC Strasbourg Alsace", 76, 73)

#Club List :
club_list = list_from_list([club_sa, club_sa2, club_bl, club_bl2, club_pl, club_pl2, club_l1, club_l12, club_liga, club_liga2, club_jpl, club_jpl2, club_fl, club_fl2, club_sl, club_sl2, club_slg, club_slg2, 
              club_lp, club_lp2, club_er, club_er2, club_plis, club_plis2, club_sld, club_sld2, club_en, club_en2, club_ek, club_ek2, club_ps, club_ps2, club_hnl, club_hnl2, club_az, club_az2, 
              club_cssl, club_cssl2, club_nl, club_nl2, club_ba, club_ba2, club_otp, club_otp2, club_plb, club_plb2, club_ru, club_ru2, club_plu, club_plu2, club_slv, club_slv2, club_fin, 
              club_fin2, club_cl, club_cl2, club_slr, club_slr2, club_kaz, club_kaz2, club_kos, club_kos2, club_ilf, club_ilf2, club_boh, club_boh2, club_arm, club_arm2, club_bgl, club_lux, 
              club_lux2, club_mol, club_mol2, club_all, club_all2, club_vl, club_vl2, club_bel, club_bel2, club_and, club_let, club_let2, club_pdi, club_pdi2, club_mal, club_mal2, club_mcd, 
              club_mcd2, club_sls, club_sls2, club_mont, club_mont2, club_geo, club_geo2, club_irn, club_irn2, club_lun, club_lun2, club_cp, club_cp2, club_sama, club_nlg, club_est, club_est2, 
              club_sa3, club_bl3, club_pl3, club_l13, club_liga3, club_jpl3, club_lp3, club_hnl3, club_cssl3, club_en3, club_sld3, club_ba3])  # v11.10.0 : + club_en3 ; + club_sld3 (CampoBet 2. Division) ; v12.16.0 : + club_ba3 (Regionalliga)
club_list = table_special(club_list, "nv")

#PLayer List :
player_list = player_search()
retired = []
best_transfert = []
best_free_transfert = []
for k in range(len(player_list)):
  # stats() tire une "saison" aléatoire (buts, passes, notes...) pour donner
  # à chaque joueur un niveau de forme initial avant que la moindre saison
  # ne soit réellement simulée. Problème : stats() cumule aussi ces valeurs
  # dans les compteurs de carrière (sbut, sdpas, scleans, sredcard,
  # syelcard), donc cette saison "fantôme" qui n'a jamais eu lieu (aucun
  # match joué) venait gonfler le total carrière avant même le coup d'envoi
  # (ex : un joueur qui finit sa 1ère vraie saison à 39 buts se retrouvait
  # avec 64 buts en carrière). On tire quand même les stats pour initialiser
  # correctement note/valeur, mais on remet à zéro les compteurs cumulés
  # juste après, puisque cette saison-là ne doit pas compter.
  player_list[k].stats()
  player_list[k].sbut = 0
  player_list[k].sdpas = 0
  player_list[k].scleans = 0
  player_list[k].sredcard = 0
  player_list[k].syelcard = 0

#Coach List
coach_list = coach_search()
for k in range(len(coach_list)):
  for i in range(len(club_list)):
    if coach_list[k].club == club_list[i].nom:
      club_list[i].coach = coach_list[k].name

# Comme pour les sélections plus bas (cf. le commentaire juste avant
# coaches.assign_national_coaches) : un club dont le nom n'a PAS de ligne
# correspondante dans la table `coach` (base incomplète, club ajouté après
# coup...) reste avec club.coach == None après la synchronisation ci-dessus.
# Sans embauche, ce club n'a aucun Coach "en poste" au sens de maj_lvl() :
# ni tactique affichée sur sa fiche, ni onze de finale basé dessus (retombe
# alors sur le 4-3-3 par défaut de playing_time.POST_SLOTS) pendant toute la
# première saison -- le mercato normal (coach_saison(), cf. players.py) ne
# corrige cela qu'à l'INTERSAISON suivante. On applique donc ici, avant le
# début de la boucle de saisons, la même embauche "Coach neuf" que
# coach_saison() fait pour tout club encore sans coach en fin de saison.
for i in range(len(club_list)):
  if club_list[i].coach is None:
    new_coach = Coach(club_list[i].nom)
    coach_list.append(new_coach)
    club_list[i].coach = new_coach.name

#Nations List :
nation_list = []
for k in range(len(nations)):
  nation_list.append(nations[k])
nation_list = table_special(nation_list, "nv")

# Unicité des noms : on enregistre d'abord tous les noms déjà portés (joueurs de
# la base, retraités, coachs) pour que les sélectionneurs créés ci-dessous, puis
# tous les futurs regens/coachs, ne reprennent jamais un nom existant
# (cf. match.py::name_select). Refait au début de chaque saison.
rebuild_name_registry(player_list, retired, coach_list)
# 6.0 : contrairement aux clubs (synchronisés juste au-dessus depuis la DB),
# aucune nation n'a de sélectionneur assigné à ce stade (Nation.coach vaut
# None, cf. match.py). Sans cet appel, la toute première saison simulée
# voit ses compétitions internationales (Ligue des Nations, Euro, CAN...)
# se jouer sans qu'aucun coach ne soit "en poste" dans une sélection : au
# moment de créditer le vainqueur (coaches.credit_trophy, appelé depuis
# run_simulation.py après national()), aucun coach n'a coach.club ==
# nom_de_la_nation, donc le trophée est silencieusement perdu (credit_trophy
# retourne None faute de correspondance). On applique ici, une fois avant le
# début de la boucle de saisons, le même mécanisme que coach_saison()
# exécute normalement à chaque intersaison, pour que chaque nation ait déjà
# un sélectionneur en poste avant que la première saison ne soit jouée.
coach_list, _initial_selection_moves = coaches.assign_national_coaches(coach_list, nation_list, Coach)
# v12.6.1 : un sélectionneur par sélection U21 dès la première saison
coach_list, _initial_u21_selection_moves = coaches.assign_u21_selection_coaches(coach_list, nation_list, Coach)

nation_league_ranking = []
for k in range(len(nation_list)):
  if nation_list[k].cont == "Europe":
    nation_league_ranking.append(nation_list[k])
nation_league_ranking = table_special(nation_league_ranking, "nv")

next_world_cup = 3
next_continental_cup = 1
next_nation_league = 0 
# 1ère moitié (non-européenne) des qualifications Coupe du Monde / coupes
# continentales, jouée pendant la Ligue des Nations qui précède (cf.
# nations.py::national() et les fonctions _*_qualif_phase1) : transmis et
# réassigné à chaque saison comme next_world_cup/next_continental_cup/
# next_nation_league, pour rester capturé par les checkpoints.
qualif_state = {}



#Sim Saison
a = 2026
b = 2027
winners = []

# 7.2 "Captain Update" : registres "Top 5 Buteurs" all-time (un TopButeurs
# par club / par nation déjà crédité au moins un but, cf. match.py). Même
# principe que `winners` ci-dessus (liste plate, persistée automatiquement
# d'une saison sur l'autre par le système de checkpoint générique de
# season_state.py, qui capture toute variable de donnée du namespace) :
# aucune sérialisation particulière à écrire, il suffit que ces deux listes
# existent en global ici.
club_top_scorers = []
nation_top_scorers = []
# Même principe pour les passes décisives (match.py::TopPasseurs/
# credit_passeur) et les matchs joués (match.py::TopMatchs/credit_matchs) :
# deux registres de plus, club et nation, sur le même modèle exact que
# club_top_scorers/nation_top_scorers ci-dessus (checkpointés automatiquement
# eux aussi, même mécanisme générique).
club_top_passers = []
nation_top_passers = []
club_top_matchs = []
nation_top_matchs = []
# Idem pour les matchs de capitanat (match.py::TopCapitanat/credit_capitanat).
club_top_captains = []
nation_top_captains = []
# Idem pour les trophées gagnés par les joueurs sous les couleurs d'un club /
# d'une nation (match.py::TopTrophees/credit_trophees).
club_top_trophies = []
nation_top_trophies = []
# v11.7.0 : passe à True une fois le registre club_top_trophies reconstruit d'après les palmarès datés des joueurs
# (réparation unique des anciennes sauvegardes, cf. _rebuild_club_top_trophies) ; sans underscore pour être sauvegardé.
trophy_registry_v1170_ok = False
# Records d'âge (plus jeune / plus vieux joueur ayant joué pour un club / une
# nation, match.py::RecordsAge/credit_age) : registre séparé, même principe
# et même checkpoint automatique que les listes ci-dessus.
club_age_records = []
nation_age_records = []
# 11.1.5 : records collectifs du club (plus large victoire/défaite, meilleures
# séries, match.py::RecordsClub/credit_records_club) -- onglet "Record" du club.
club_records = []
# v13.5.5 : « But le plus rapide » -- quatre registres plats (un fast_goals.FastGoals par club / sélection A / sélection U21 /
# compétition déjà crédité), même mécanisme de checkpoint automatique que les registres ci-dessus. Le n°1 de chaque entrée est le
# record ; son auteur porte le badge (cf. fast_goals.badges_of). Le registre se remplit à partir de la saison jouée avec la 13.5.5 :
# les minutes de but des saisons précédentes ne sont pas conservées dans les anciennes sauvegardes.
club_fast_goals = []
nation_fast_goals = []
u21_fast_goals = []
competition_fast_goals = []
# v13.5.11 : « But le plus lointain » -- quatre registres plats (un far_goals.FarGoals par club / sélection A / sélection U21 / compétition ou
# championnat déjà crédité), même mécanisme de checkpoint automatique que les registres de buts rapides. Le n°1 de chaque entrée est le record ;
# son auteur porte le badge (cf. far_goals.badges_of). Le registre se remplit à partir de la saison jouée avec la 13.5.11 : une ancienne
# sauvegarde n'a pas de registre (liste vide) et les distances des saisons précédentes ne sont pas conservées.
club_far_goals = []
nation_far_goals = []
u21_far_goals = []
competition_far_goals = []

REPORTS_DIR = "reports"
LOGS_DIR = "logs"
# False (défaut) : on n'écrit PLUS les milliers de pages HTML après chaque saison.
# Le checkpoint (checkpoints/saison_XXXX.pkl.gz, compressé depuis la v13.8.0) contient toutes les informations, et
# `python viewer.py` construit les pages à la demande, quand on clique dessus.
# True : ancien comportement (rapport statique complet dans reports/).
WRITE_HTML_REPORTS = False
if WRITE_HTML_REPORTS:
    os.makedirs(REPORTS_DIR, exist_ok=True)
os.makedirs(LOGS_DIR, exist_ok=True)


def build_season_context(a_completed, b_completed, history, season_awards=None, toty_eleven=None, international_winners=None, top_transfers=None, top_injuries=None, top_bans=None, top_spenders=None, usc_winner=None, usc_finalist=None, top_free_transfers=None, top_retirees=None, usc_detail=None, national_stages=None):  # v11.6.2 : + usc_detail ; v11.6.4 : + national_stages
  # v13.0.0 : top 10 du classement UEFA (valeur sur 5 saisons) et non plus de la note de niveau ; "nv" reste la note de niveau du club
  _uefa_top = uefa_coef.ranking(club_list)[:10]
  top_clubs = [{"rank": i + 1, "name": _uefa_top[i].nom, "nv": _uefa_top[i].nv, "uefa": _uefa_top[i].uefa} for i in range(10)]
  top_nations = [{"rank": i + 1, "name": nation_list[i].nom, "nv": nation_list[i].nv} for i in range(10)]
  leagues_champions = {
    "Premier League (Angleterre)": club_pl[0].nom,
    "LaLiga (Espagne)": club_liga[0].nom,
    "Serie A (Italie)": club_sa[0].nom,
    "Bundesliga (Allemagne)": club_bl[0].nom,
    "Ligue 1 (France)": club_l1[0].nom,
    "Eredivisie (Pays-Bas)": club_er[0].nom,
    "Liga Portugal (Portugal)": club_lp[0].nom,
    "Trendyol Süper Lig (Turquie)": club_sl[0].nom,
  }

  def euro_cup_detail(winner_tuple):
    # winner_tuple = (champion, finaliste, demi-finaliste 1, demi-finaliste 2, detail)
    detail = {
      "champion": winner_tuple[0].nom,
      "finaliste": winner_tuple[1].nom,
      "demi_finalistes": [winner_tuple[2].nom, winner_tuple[3].nom],
    }
    if len(winner_tuple) > 4 and winner_tuple[4]:
      detail.update(winner_tuple[4])
    return detail

  return {
    "season_label": f"{a_completed}/{b_completed}",
    "ucl": (ucl_winner[0].nom, ucl_winner[1].nom),
    "uel": (uel_winner[0].nom, uel_winner[1].nom),
    "uecl": (uecl_winner[0].nom, uecl_winner[1].nom),
    "ucl_detail": euro_cup_detail(ucl_winner),
    "uel_detail": euro_cup_detail(uel_winner),
    "uecl_detail": euro_cup_detail(uecl_winner),
    "usc": (usc_winner.nom, usc_finalist.nom) if (usc_winner and usc_finalist) else None,
    "national_stages": national_stages or [],   # v11.6.4 : étapes (qualifications, Ligue des Nations) : équipes + matchs
    "usc_detail": usc_detail or None,  # v11.6.2 : finale / barrage / compositions de la Supercoupe d'Europe
    "leagues_champions": leagues_champions,
    "top_clubs": top_clubs,
    "top_nations": top_nations,
    "player_awards": season_awards or {},
    "toty": toty_eleven or [],
    "national_competitions": international_winners or [],
    "top_transfers": [
      # 10.3.0 "Envies des joueurs" : motif du départ (5e élément du tuple,
      # absent/None pour un tirage aléatoire classique) exposé au rapport
      # pour distinguer, sur la fiche résumé, les départs "envie" des
      # transferts aléatoires (cf. report_generator._season_summary_html).
      {"rank": i + 1, "valeur": t[0], "name": t[1], "new_club": t[2], "old_club": t[3],
       "motif": t[4] if len(t) > 4 else None}
      for i, t in enumerate(top_transfers or [])
    ],
    "top_free_transfers": [
      # Toujours None en pratique (cf. match.py::_scaled_transfert/Player.libre) :
      # les envies de joueurs ne passent jamais par un transfert libre, mais on
      # garde le même champ que top_transfers pour une lecture uniforme côté rapport.
      {"rank": i + 1, "valeur": t[0], "name": t[1], "new_club": t[2], "old_club": t[3],
       "motif": t[4] if len(t) > 4 else None}
      for i, t in enumerate(top_free_transfers or [])
    ],
    "top_injuries": [
      {"rank": i + 1, **inj}
      for i, inj in enumerate(top_injuries or [])
    ],
    "top_bans": [
      {"rank": i + 1, **s}
      for i, s in enumerate(top_bans or [])
    ],
    "top_spenders": [
      {"rank": i + 1, "club": club, "total": total}
      for i, (club, total) in enumerate(top_spenders or [])
    ],
    "top_retirees": [
      {"rank": i + 1, **r}
      for i, r in enumerate(top_retirees or [])
    ],
  }


# ------------------------------------------------------------------
# Détail des championnats (classement complet + clic + divisions
# inférieures avec relégation/promotion), pour le rapport HTML.
# ------------------------------------------------------------------
# (clé, nom du championnat, pays, "grand" championnat déjà mis en avant)
LEAGUE_REGISTRY = [
  ("pl", "Premier League", "Angleterre", True),
  ("liga", "LaLiga", "Espagne", True),
  ("sa", "Serie A", "Italie", True),
  ("bl", "Bundesliga", "Allemagne", True),
  ("l1", "Ligue 1", "France", True),
  ("er", "Eredivisie", "Pays-Bas", True),
  ("lp", "Liga Portugal", "Portugal", True),
  ("sl", "Trendyol Süper Lig", "Turquie", True),
  ("jpl", "Jupiler Pro League", "Belgique", False),
  ("fl", "Chance Liga", "Tchéquie", False),
  ("slg", "Super League Greece", "Grèce", False),
  ("en", "Eliteserien", "Norvège", False),
  ("ek", "Ekstraklasa", "Pologne", False),
  ("sld", "Superliga", "Danemark", False),
  ("ba", "Bundesliga", "Autriche", False),
  ("cssl", "Super League", "Suisse", False),
  ("plis", "Ligat ha'Al", "Israël", False),
  ("ps", "Premiership", "Écosse", False),
  ("hnl", "HNL", "Croatie", False),
  ("az", "Premyer Liqası", "Azerbaïdjan", False),
  ("nl", "Niké Liga", "Slovaquie", False),
  ("otp", "NB I", "Hongrie", False),
  ("plb", "efbet Liga", "Bulgarie", False),
  ("ru", "Premier-Liga", "Russie", False),
  ("plu", "Premier-Liha", "Ukraine", False),
  ("slv", "PrvaLiga", "Slovénie", False),
  ("fin", "Veikkausliiga", "Finlande", False),
  ("cl", "Protathlima A' Katigorias", "Chypre", False),
  ("slr", "Superliga", "Roumanie", False),
  ("kaz", "Kazakhstan Premier League", "Kazakhstan", False),
  ("kos", "Superliga e Kosovës", "Kosovo", False),
  ("ilf", "Betrideildin", "Îles Féroé", False),
  ("boh", "Premijer Liga BiH", "Bosnie-Herzégovine", False),
  ("arm", "Armenian Premier League", "Arménie", False),
  ("bgl", "BGL Ligue", "Luxembourg", False),
  ("lux", "Superliga", "Albanie", False),
  ("mol", "Super Liga", "Moldavie", False),
  ("all", "Allsvenskan", "Suède", False),
  ("vl", "Besta deild karla", "Islande", False),
  ("bel", "Vysheyshaya Liga", "Bélarus", False),
  ("and", "Primera Divisió", "Andorre", False),
  ("let", "Virsliga", "Lettonie", False),
  ("pdi", "Premier Division", "République d'Irlande", False),
  ("mal", "Premier League", "Malte", False),
  ("mcd", "Prva Liga", "Macédoine du Nord", False),
  ("sls", "SuperLiga", "Serbie", False),
  ("mont", "Prva Liga", "Monténégro", False),
  ("geo", "Erovnuli Liga", "Géorgie", False),
  ("irn", "NIFL Premiership", "Irlande du Nord", False),
  ("lun", "A Lyga", "Lituanie", False),
  ("cp", "Cymru Premier", "Pays de Galles", False),
  ("sama", "Campionato Sammarinese", "Saint-Marin", False),
  ("nlg", "National League", "Gibraltar", False),
  ("est", "Meistriliiga", "Estonie", False),
]

# Les tables finales de tous les championnats servent à l'historique des saisons des coachs.
coaches.set_league_registry(LEAGUE_REGISTRY)

# Index (dans le tuple `result` renvoyé par europe()) du champion de division 1,
# de la coupe nationale et de la coupe de la ligue de chaque pays. Utilisé pour
# calculer le palmarès "cette saison" de TOUS les championnats (grands comme
# petits), avant que club_xx / xx_cup ne soient réaffectés dans la boucle.
LEAGUE_CHAMPION_RESULT_ATTR = {"pl": "club_pl", "liga": "club_liga", "sa": "club_sa", "l1": "club_l1", "bl": "club_bl", "lp": "club_lp", "er": "club_er", "sl": "club_sl", "jpl": "club_jpl", "ba": "club_ba", "ps": "club_ps", "plu": "club_plu", "sls": "club_sls", "fl": "club_fl", "cssl": "club_cssl", "hnl": "club_hnl", "sld": "club_sld", "en": "club_en", "slg": "club_slg", "vl": "club_vl", "cl": "club_cl", "all": "club_all", "ek": "club_ek", "otp": "club_otp", "az": "club_az", "slr": "club_slr", "bgl": "club_bgl", "plb": "club_plb", "nl": "club_nl", "pdi": "club_pdi", "cp": "club_cp", "nlg": "club_nlg", "plis": "club_plis", "lux": "club_lux", "ru": "club_ru", "slv": "club_slv", "fin": "club_fin", "kaz": "club_kaz", "kos": "club_kos", "ilf": "club_ilf", "boh": "club_boh", "arm": "club_arm", "bel": "club_bel", "mol": "club_mol", "and": "club_and", "let": "club_let", "mal": "club_mal", "mcd": "club_mcd", "mont": "club_mont", "geo": "club_geo", "irn": "club_irn", "lun": "club_lun", "sama": "club_sama", "est": "club_est"}
NATIONAL_CUP_RESULT_ATTR = {"sa": "sa_cup", "bl": "bl_cup", "pl": "pl_cup", "l1": "l1_cup", "liga": "liga_cup", "jpl": "jpl_cup", "fl": "fl_cup", "sl": "sl_cup", "slg": "slg_cup", "lp": "lp_cup", "er": "er_cup", "plis": "plis_cup", "sld": "sld_cup", "en": "en_cup", "ek": "ek_cup", "ps": "ps_cup", "hnl": "hnl_cup", "az": "az_cup", "cssl": "cssl_cup", "nl": "nl_cup", "ba": "ba_cup", "otp": "otp_cup", "plb": "plb_cup", "ru": "ru_cup", "plu": "plu_cup", "slv": "slv_cup", "fin": "fin_cup", "cl": "cl_cup", "slr": "slr_cup", "kaz": "kaz_cup", "kos": "kos_cup", "ilf": "ilf_cup", "boh": "boh_cup", "arm": "arm_cup", "bgl": "bgl_cup", "lux": "lux_cup", "mol": "mol_cup", "all": "all_cup", "vl": "vl_cup", "bel": "bel_cup", "and": "and_cup", "let": "let_cup", "pdi": "pdi_cup", "mal": "mal_cup", "mcd": "mcd_cup", "sls": "sls_cup", "mont": "mont_cup", "geo": "geo_cup", "irn": "irn_cup", "lun": "lun_cup", "cp": "cp_cup", "sama": "sama_cup", "nlg": "nlg_cup", "est": "est_cup"}
LEAGUE_CUP_RESULT_ATTR = {"pl": "pl_lcup", "lp": "lp_lcup", "plis": "plis_lcup", "ps": "ps_lcup", "ru": "ru_lcup", "fin": "fin_lcup"}


def _as_club_list(x):
  """promu_XX est parfois un tuple/liste de clubs, parfois un seul Club :
  on normalise toujours vers une liste (éventuellement vide)."""
  if x is None:
    return []
  try:
    return list(x)
  except TypeError:
    return [x]


# v11.7.5 : matchs de championnat de la saison de chaque club {nom: [{"adv","pf","pc","t"}]}, pris AVANT que player_saison()
# ne vide Club.historique (cf. instantané plus bas) ; lu ici pour l'infobulle au survol des classements de championnat.
_CHAMP_MATCHES = {}


def _champ_matches_of(nom):
  # v11.7.5
  return _CHAMP_MATCHES.get(nom) or []


def _league_level_detail(div_clubs, plist, promoted_names, relegated_names, champ_award=None):
  if not div_clubs:
    return None
  # v11.7.5 : + "matches" (adversaires affrontés et scores) pour l'infobulle du classement
  table = [{"rank": i + 1, "name": c.nom, "points": c.point, "matches": _champ_matches_of(c.nom)} for i, c in enumerate(div_clubs)]
  if champ_award is not None:
    # 9.9 : MVP + équipe type RÉELLEMENT crédités (player_history.
    # award_mvp_and_team_champ, cf. run_simulation.py plus haut), disponibles
    # pour la division 1 des championnats du registre (LEAGUE_REGISTRY) —
    # remplace le recalcul via team_of_competition_dict()/totc_post ci-dessous
    # (note brute uniquement), qui pouvait afficher un onze différent de celui
    # affiché sur la fiche des joueurs.
    team_of_competition = champ_award["team_of_competition"]
    player_of_competition = champ_award["player_of_competition"]
    # v12.14.0 : Jeune de l'année du championnat (None si aucun joueur <= 21 ans dans la ligue)
    young_player_of_competition = champ_award.get("young_player_of_competition")
  else:
    young_player_of_competition = None   # v12.14.0
    comp_plist = team_selection(div_clubs, plist)
    team_of_competition, player_of_competition = [], None
    if comp_plist:
      team_of_competition, player_of_competition = team_of_competition_dict(comp_plist, div_clubs[0])
  return {
    "table": table,
    "champion": div_clubs[0].nom,
    "team_of_competition": team_of_competition,
    "player_of_competition": player_of_competition,
    "young_player_of_competition": young_player_of_competition,   # v12.14.0
    "promoted": promoted_names or [],
    "relegated": relegated_names or [],
    "lower_division": None,
  }


# (clé -> nom affiché) des coupes nationales et coupes de la ligue simulées,
# pour l'affichage en tête des pages de détail des championnats. Doit rester
# aligné avec les libellés passés à national_cup(...) dans saison.py.
DOMESTIC_CUP_LABELS = {
  "pl": "la FA Cup", "liga": "la Copa Del Rey", "sa": "la Coppa Italia",
  "bl": "la DFB-Pokal", "l1": "la Coupe de France", "er": "la KNVB Beker",
  "lp": "la Taça de Portugal", "sl": "la Türk Kupasi", "jpl": "la Croky Cup",
  "fl": "la Coupe de Tchéquie", "slg": "la Coupe de Grèce", "en": "la NM Cup",
  "ek": "la Puchar Polski", "sld": "la DBU Pokalen", "ba": "la ÖFB Cup",
  "cssl": "la Coupe de Suisse", "plis": "la State Cup", "ps": "la Scottish Cup",
  "hnl": "la Coupe de Croatie", "az": "la Coupe d'Azerbaïdjan", "nl": "la Slovnaft Cup",
  "otp": "la Mol Magyar Kupa", "plb": "la Coupe de Bulgarie", "ru": "la Coupe de Russie",
  "plu": "la Koubok Ukraïny", "slv": "la Pokal Pivovarna Union", "fin": "la Suomen Cup",
  "cl": "la Coupe de Chypre", "slr": "la Cupa României", "kaz": "la Coupe du Kazakhstan",
  "kos": "la Coupe du Kosovo", "ilf": "la Coupe des Îles Féroé", "boh": "la Coupe de Bosnie-Herzégovine",
  "arm": "la Coupe Arménie", "bgl": "la Coupe du Luxembourg", "lux": "la Coupe Albanie",
  "mol": "la Coupe de Moldavie", "all": "la Coupe de Suède", "vl": "la Fotbolti.net Cup",
  "bel": "la Coupe du Bélarus", "and": "la Coupe Andorre", "let": "la Coupe de Lettonie",
  "pdi": "la FAI Cup", "mal": "la BOV Challenge Cup", "mcd": "la Coupe de Macédoine du Nord",
  "sls": "la Coupe de Serbie", "mont": "la Coupe du Monténégro", "geo": "la Coupe de Géorgie",
  "irn": "la Irish Cup", "lun": "la Coupe de Lituanie", "cp": "la FAW Welsh Cup",
  "sama": "la Coppa Titano", "nlg": "la Gibraltar Cup", "est": "la Estonia Cup",
}
DOMESTIC_LEAGUE_CUP_LABELS = {
  "pl": "la Carabao Cup", "lp": "la Taça da Liga", "plis": "la Toto Cup",
  "ps": "la Betfred Cup", "ru": "la FNL Cup", "fin": "la Liiga Cup",
}

# Championnats dont une division est jouée en plusieurs poules géographiques
# plutôt qu'en un classement unique. Deux façons dont le code assemble ces
# poules en une seule liste de clubs, donc deux façons de les retrouver :
#  - "interleave" (cf. generated_leagues_batch1.py::process_league_boh/
#    process_league_cp, table.multi_league + table.group_fusion) : poules de
#    même taille, entrelacées club par club (poule_a[0], poule_b[0],
#    poule_a[1], poule_b[1], ...) -> on reprend un club sur `len(names)`.
#  - "concat" (cf. saison.py, National Division 1 belge) : poules de tailles
#    éventuellement différentes, simplement mises bout à bout (poule_a puis
#    poule_b) -> on découpe par tranches de `sizes`.
# Chaque poule était déjà triée par points AVANT l'assemblage : aucun retri
# n'est nécessaire pour retrouver le classement propre à chaque poule. Les
# noms des poules et le niveau de division concerné viennent des libellés
# déjà utilisés dans process_league_xxx / saison.py ("Prva Liga RS/FBiH",
# "Cymru South/North", "National Division 1 (VV)"/"(FFA)").
MULTI_GROUP_DIVISIONS = {
  "boh": {"level": 2, "mode": "interleave", "names": ("RS", "FBiH")},
  "cp": {"level": 2, "mode": "interleave", "names": ("Cymru South", "Cymru North")},
  "jpl": {"level": 3, "mode": "concat", "names": ("VV", "FFA"), "sizes": (16, 12)},
  "liga": {"level": 3, "mode": "interleave", "names": ("Grupo I", "Grupo II")},
  "sa": {"level": 3, "mode": "interleave", "names": ("Girone A", "Girone B", "Girone C")},
  # v11.10.0 : 2. divisjon norvégienne (3e division, 2 groupes de 14)
  "en": {"level": 3, "mode": "interleave", "names": ("Avdeling 1", "Avdeling 2")},
  # v12.16.0 : Regionalliga autrichienne (3e division). Groupes de tailles différentes (et qui évoluent avec les montées /
  # descentes) : le groupe de chaque club est lu dans le registre global ba3_regions (mode "registry").
  "ba": {"level": 3, "mode": "registry", "names": ("Ost", "Süd", "Nord", "West"), "registry": "ba3_regions"},
}


def _multi_group_tables(div_clubs, cfg):
  """Reconstruit les poules distinctes d'une division multi-groupes à partir
  de sa table finale assemblée, selon le mode indiqué par `cfg` (voir
  MULTI_GROUP_DIVISIONS ci-dessus)."""
  names = cfg["names"]
  groups = []
  if cfg["mode"] == "interleave":
    n = len(names)
    for offset, name in enumerate(names):
      subset = div_clubs[offset::n]
      # v11.7.5 : + "matches"
      table = [{"rank": i + 1, "name": c.nom, "points": c.point, "matches": _champ_matches_of(c.nom)} for i, c in enumerate(subset)]
      groups.append({"name": name, "table": table})
  elif cfg["mode"] == "registry":
    # v12.16.0 : groupe de chaque club lu dans un registre global {nom: (groupe, sous-groupe)} ; l'ordre du classement fusionné
    # est conservé dans chaque poule (chaque poule était déjà triée avant l'entrelacement).
    _reg = globals().get(cfg["registry"]) or {}
    for name in names:
      subset = [c for c in div_clubs if (_reg.get(c.nom) or (None,))[0] == name]
      if not subset:
        continue
      table = [{"rank": i + 1, "name": c.nom, "points": c.point, "matches": _champ_matches_of(c.nom)} for i, c in enumerate(subset)]
      groups.append({"name": name, "table": table})
  elif cfg["mode"] == "concat":
    idx = 0
    for name, size in zip(names, cfg["sizes"]):
      subset = div_clubs[idx:idx + size]
      idx += size
      # v11.7.5 : + "matches"
      table = [{"rank": i + 1, "name": c.nom, "points": c.point, "matches": _champ_matches_of(c.nom)} for i, c in enumerate(subset)]
      groups.append({"name": name, "table": table})
  return groups


def build_domestic_leagues_context(plist, domestic_supercups=None, champ_awards=None):
  """Construit, pour chaque championnat national simulé, le classement complet,
  le joueur/l'équipe de la compétition, et la chaîne des divisions inférieures
  (avec relégation/promotion), pour alimenter le rapport HTML.
  `champ_awards` (label -> {...}, cf. player_history.award_mvp_and_team_champ)
  fournit le MVP/onze RÉELLEMENT crédités pour la division 1 (seul niveau où
  ce système existe pour l'instant, comme les titres de meilleur buteur du
  championnat) ; les divisions inférieures gardent le calcul par note brute."""
  g = globals()
  domestic_supercups = domestic_supercups or {}
  champ_awards = champ_awards or {}
  leagues = {}
  for key, league_name, country, featured in LEAGUE_REGISTRY:
    try:
      div1 = g.get(f"club_{key}")
      if not div1:
        continue
      div2 = g.get(f"club_{key}2")
      div3 = g.get(f"club_{key}3")
      promu1 = _as_club_list(g.get(f"promu_{key}"))   # promus en division 1 (venant de la division 2)
      promu2 = _as_club_list(g.get(f"promu_{key}2"))  # promus en division 2 (venant de la division 3)

      label = f"{league_name} ({country})"
      relegated_d1 = [c.nom for c in div1[-len(promu1):]] if div2 and promu1 else []
      detail_d1 = _league_level_detail(div1, plist, promoted_names=None, relegated_names=relegated_d1,
                                        champ_award=champ_awards.get(label))
      if detail_d1 is None:
        continue

      # 10.1 "Économie des Clubs" : prime de champion + prime de bonne place
      # (top 4) sur la division 1 de CHAQUE championnat du registre. Fait ici
      # (et non dans domestic_engine.py/generated_leagues_batch*.py) car
      # c'est le seul point qui retrouve, de façon universelle, le classement
      # final de div1 pour tous les pays -- generated_leagues_batch1/2.py
      # réimplémentent leur propre boucle de mercato/classement sans passer
      # par les fonctions partagées de domestic_engine.py.
      economy.award_champion(div1[0].nom, label=label)
      for _rank, _c in enumerate(div1[:4], start=1):
        economy.award_top4(_c.nom, _rank, label=label)

      detail_d2 = None
      if div2:
        promoted_d2 = [c.nom for c in promu1]
        relegated_d2 = [c.nom for c in div2[-len(promu2):]] if div3 and promu2 else []
        detail_d2 = _league_level_detail(div2, plist, promoted_names=promoted_d2, relegated_names=relegated_d2)

      detail_d3 = None
      if div3:
        promoted_d3 = [c.nom for c in promu2]
        detail_d3 = _league_level_detail(div3, plist, promoted_names=promoted_d3, relegated_names=[])

      # Division jouée en plusieurs poules (National Division 1 belge en D3,
      # Prva Liga RS/FBiH et Cymru South/North en D2, ...) : on ajoute le
      # détail par poule au bon niveau, sans toucher au reste.
      _mg_cfg = MULTI_GROUP_DIVISIONS.get(key)
      if _mg_cfg:
        _mg_detail = {2: detail_d2, 3: detail_d3}.get(_mg_cfg["level"])
        _mg_clubs = {2: div2, 3: div3}.get(_mg_cfg["level"])
        if _mg_detail is not None and _mg_clubs:
          _mg_detail["groups"] = _multi_group_tables(_mg_clubs, _mg_cfg)

      if detail_d3 and detail_d2:
        detail_d2["lower_division"] = detail_d3
      if detail_d2:
        detail_d1["lower_division"] = detail_d2

      detail_d1["label"] = label
      detail_d1["featured"] = featured

      national_cup_winner = g.get(f"{key}_cup")
      if national_cup_winner is not None and key in DOMESTIC_CUP_LABELS:
        detail_d1["national_cup"] = {
          "label": DOMESTIC_CUP_LABELS[key],
          "champion": national_cup_winner.nom,
        }

      league_cup_winner = g.get(f"{key}_lcup")
      if league_cup_winner is not None and key in DOMESTIC_LEAGUE_CUP_LABELS:
        detail_d1["league_cup"] = {
          "label": DOMESTIC_LEAGUE_CUP_LABELS[key],
          "champion": league_cup_winner.nom,
        }

      # 6.0 : Coach de la saison du championnat (cf. coaches.LEAGUE_COACHES,
      # rempli par domestic_engine.process_featured_team). On essaie les
      # différentes formes de clé possibles (préfixe du pays, nom de la
      # division, "Division (Pays)").
      for _ck in (key, league_name, f"{league_name} ({country})"):
        _coach_record = coaches.LEAGUE_COACHES.get(_ck)
        if _coach_record:
          detail_d1["coach_of_the_season"] = _coach_record
          break

      super_cup_info = domestic_supercups.get(key)
      if super_cup_info:
        sc_label, sc_champion = super_cup_info
        detail_d1["super_cup"] = {"label": sc_label, "champion": sc_champion}

      leagues[key] = detail_d1
    except Exception as exc:
      print(f"(rapport) championnat '{key}' ignoré ({exc})")
  return leagues


def ask_menu():
  while True:
    print("\n--- Que veux-tu faire ? ---")
    print("[C] Continuer à la saison suivante")
    print("[A] Arrêter la simulation")
    print("[R] Revenir à une saison précédente")
    choice = input("> ").strip().upper()
    if choice in ("C", "A", "R"):
      return choice
    print("Réponse non reconnue, tape C, A ou R.")


def ask_which_checkpoint():
  years = list_checkpoints(".")
  if not years:
    print("Aucun checkpoint disponible pour l'instant.")
    return None
  print("Saisons disponibles :", ", ".join(str(y) for y in years))
  while True:
    raw = input("Revenir à la fin de quelle saison (année de début, ex 2026) ? > ").strip()
    try:
      y = int(raw)
    except ValueError:
      print("Entre une année valide.")
      continue
    if y in years:
      return y
    print("Pas de checkpoint pour cette saison.")


def export_final_records():
  """Reproduit l'export de fin de partie du script original (fichiers save1/*.txt),
  mais UNIQUEMENT dans la copie de travail (jamais dans le save1/ d'origine)."""
  global player_list
  save1_src = os.path.join(SCRIPT_DIR, "save1")
  save1_dst = "save1"
  if not os.path.exists(save1_dst):
    shutil.copytree(save1_src, save1_dst)

  for t in range(len(retired)):
    player_list.append(retired[t])
  r = "save1"
  ftable = trophy_table(winners)
  with open(f"{r}/resultats.txt", "w", encoding="utf-8") as res:
    for l in range(len(ftable)):
      res.write(f"{l+1} : {ftable[l]} \n")
  print_all_time(f"{r}/ucl.txt", "ucl", ftable)
  print_all_time(f"{r}/uel.txt", "uel", ftable)
  print_all_time(f"{r}/uecl.txt", "uecl", ftable)
  print_all_time(f"{r}/ligue1.txt", "l1", ftable)
  print_all_time(f"{r}/laliga.txt", "liga", ftable)
  print_all_time(f"{r}/bundesliga.txt", "bl", ftable)
  print_all_time(f"{r}/eredevisie.txt", "er", ftable)
  print_all_time(f"{r}/liga_portugal.txt", "lp", ftable)
  print_all_time(f"{r}/premier_league.txt", "pl", ftable)
  print_all_time(f"{r}/serie_a.txt", "sa", ftable)
  print_all_time(f"{r}/trendyol_superlig.txt", "sl", ftable)
  player_list = print_all_time(f"{r}/valeur_prime.txt", "pval", player_list)
  print_all_time(f"{r}/player.txt", "trophies", player_list)
  print_all_time(f"{r}/balondor.txt", "bo", player_list)
  print_all_time(f"{r}/toty.txt", "toty", player_list)
  print_all_time(f"{r}/yashin.txt", "yas", player_list)
  print_all_time(f"{r}/goldenboy.txt", "gobo", player_list)
  print_all_time(f"{r}/souliermondiale.txt", "sdom", player_list)
  print_all_time(f"{r}/balondorafricain.txt", "bocaf", player_list)
  print_all_time(f"{r}/uefamanoftheyear.txt", "uefam", player_list)
  print_all_time(f"{r}/buts.txt", "sbut", player_list)
  print_all_time(f"{r}/passe_decisive.txt", "sdpas", player_list)
  print_all_time(f"{r}/clean_sheet.txt", "scleans", player_list)
  print_all_time(f"{r}/red_card.txt", "sredcard", player_list)
  print_all_time(f"{r}/yellow_card.txt", "syelcard", player_list)
  print_all_time(f"{r}/coupesdumondes.txt", "wc", nation_list)
  print_all_time(f"{r}/euros.txt", "euro", nation_list)
  print_all_time(f"{r}/copa_america.txt", "copa_america", nation_list)
  print_all_time(f"{r}/can.txt", "can", nation_list)
  print_all_time(f"{r}/coupe_asie.txt", "coupe_asie", nation_list)
  print_all_time(f"{r}/coupe_oceanie.txt", "coupe_oceanie", nation_list)
  print_all_time(f"{r}/nation_league.txt", "nation_league", nation_list)
  print_all_time(f"{r}/transferts.txt", "bid", into_tr(best_transfert))
  print_all_time(f"{r}/coachs.txt", "btrain", coach_list)
  print(f"\nFichiers exportés dans {os.path.abspath(save1_dst)}")


# ------------------------------------------------------------------
# 2) Boucle interactive saison par saison
# ------------------------------------------------------------------
history = []
# Historique persistant des rachats par une marque, club -> liste de
# {"season": "2025/2026", "marque": "Nike"}, alimenté saison après saison
# (contrairement à club_buyouts qui ne contient que la saison en cours).
club_buyout_history = {}

# 10.1 "Économie des Clubs" : fonds disponibles par club (club_funds,
# {nom: solde en M€}) et historique des mouvements par saison
# (club_funds_history, {nom: [{season, solde_debut, mouvements, solde_fin}]}).
# Comme club_buyout_history ci-dessus : variables globales de run_simulation.py,
# donc capturées/restaurées automatiquement par les checkpoints (cf.
# season_state.py) -- économie.py ne fait que lire/écrire ces mêmes dicts via
# economy.set_context(), rappelée à chaque saison ci-dessous.
club_funds = {}
club_funds_history = {}

# 10.5.0 "Équipes 2" : historique des mouvements entre équipes d'un même club
# (joueurs promus/relégués A<->B, promotions de division annulées), liste de
# dicts {"season", "type", ...}. Variable globale : capturée/restaurée par
# les checkpoints (cf. season_state.py), exposée à la fiche club via le
# contexte du rapport (onglet "Autres équipes").
reserve_team_history = []
# v12.9.0 : notes de centre de formation {club: {"note", "hist", "last"}} (cf. academy.py) -- variable globale, donc capturée/restaurée par
# les checkpoints (cf. season_state.py) ; un vieux checkpoint sans cette clé garde {} (les notes sont alors tirées au vol).
club_academy = {}
# v13.0.0 : registre du classement UEFA {club: {"orig", "coefs", "last"}} (cf. uefa_coef.py) -- variable globale, donc capturée/restaurée par
# les checkpoints (cf. season_state.py) ; un vieux checkpoint sans cette clé garde {} (la valeur originale est alors la note de niveau du moment).
club_uefa = {}
# v12.5.0 : objets Club des équipes U21 {nom: Club} (persistant, donc sauvegardé dans les checkpoints) et historique de leurs compétitions
u21_clubs = {}
u21_history = []   # v12.5.0 : résumé des compétitions U21 de chaque saison (national + Youth League)
u21_nation_book = {}      # v12.6.0 : records des sélections U21 par nation (bilan, titres, historique, buteurs...)
u21_nation_history = []   # v12.6.0 : résumé des compétitions de sélections U21 de chaque saison

# v12.3.0 : historique des prêts [{saison, joueur, de, vers, motif, age, poste, valeur, retour, matchs, buts, passes, note,
# valeur_retour}] -- variable globale, donc capturée/restaurée par les checkpoints (cf. season_state.py).
loan_history = []

# 10.4.4 "Classement des Groupes" / 10.4.5 "Mouvements de Groupes" :
# appartenance ACTUELLE aux groupes multi-clubs (football_group_membership,
# {nom: nom_du_groupe}) et rang ACTUEL au sein de son groupe
# (football_group_ranks, {nom: rang}) -- les deux évoluent saison après
# saison (cf. football_groups.evolve_groups()/recompute_ranks()) : un club
# peut rejoindre/quitter un groupe, et un satellite peut devenir le nouveau
# flagship. Même principe que club_funds ci-dessus : variables globales de
# run_simulation.py, donc capturées/restaurées automatiquement par les
# checkpoints ; football_groups.py ne fait que lire/écrire ces mêmes dicts
# via football_groups.set_context(), rappelée à chaque saison ci-dessous.
# Seedées ici depuis l'état lu en base (add_football_groups.py) : sans
# effet sur une partie déjà en cours (un vieux checkpoint qui contient déjà
# les clés écrase ce seed via restore_state() juste après).
football_group_membership = football_groups.initial_groups()
football_group_ranks = football_groups.initial_ranks()
# 10.4.6 "Groupes de Marque" : registres de football_groups.register_
# marque_buyout() (appelé par match.py::Club.rachat() à chaque rachat par
# une marque/sponsor) -- marque_pending = {nom_marque: club en attente
# d'un second rachat par la même marque}, marque_groups = {nom_marque:
# nom_du_groupe une fois formé}. Aucune donnée en base : commencent
# toujours vides, y compris pour une partie déjà en cours dont le
# checkpoint ne connaît pas encore ces deux clés (cf. club_funds ci-dessus
# pour le principe général).
football_group_marque_pending = {}
football_group_marque_groups = {}
# v13.2.0 "Rivalités" : registre des rivalités entre clubs (paires, scores de la saison, rivalités naissantes, journal des
# évolutions) -- UN SEUL dict, variable globale de run_simulation.py donc capturée/restaurée automatiquement par les
# checkpoints (cf. season_state.py) ; rivalries.py ne fait que le lire/écrire via rivalries.set_context(), rappelée à chaque
# saison plus bas. Seedé ici depuis la table `rivalries` de la base (add_rivalries.py) : sans effet sur une partie déjà en
# cours (un vieux checkpoint qui contient déjà la clé écrase ce seed via restore_state() ; un checkpoint antérieur à la
# 13.2.0 démarre simplement avec les rivalités de la base).
club_rivalries = rivalries.initial_rivalries()
# v13.3.0 "Rivalités entre joueurs" : registre des rivalités de joueurs (en cours + passées avec leur bilan, rivalités naissantes,
# journal) -- UN SEUL dict, variable globale donc capturée/restaurée automatiquement par les checkpoints (cf. season_state.py),
# exactement comme club_rivalries ci-dessus. Un checkpoint antérieur à la 13.3.0 démarre simplement avec un registre vide.
player_rivalries_state = player_rivalries.initial_state()

print("=" * 70)
print("Simulation ProFootball — mode saison par saison")
print(f"Dossier de travail : {WORKDIR}")
print("=" * 70)

# ------------------------------------------------------------------
# 1bis) Reprise automatique : si des checkpoints existent déjà (partie
# commencée lors d'une exécution précédente, fermée puis relancée), on
# recharge le PLUS RÉCENT et on continue dessus, au lieu de repartir sur les
# objets tout juste reconstruits depuis profootball.db ci-dessus. Sans ce
# bloc, un simple redémarrage du script revenait silencieusement à la
# saison 2026 avec des Club/Player/Nation flambant neufs, et écrasait les
# checkpoints existants (saison_2026.pkl, saison_2027.pkl...) avec un état
# sans rapport avec la partie en cours — la vraie cause du "problème de
# continuité" (la simulation ET le viewer se retrouvaient avec un mélange
# de deux parties différentes).
# v13.8.0 : migration automatique des anciens checkpoints non compressés (.pkl) vers .pkl.gz, avant la reprise.
_nb_conv, _avant, _apres = compress_existing_checkpoints(".")
if _nb_conv:
    print(f"Compression de {_nb_conv} ancien(s) checkpoint(s) : {_avant / 1048576:.0f} Mo -> {_apres / 1048576:.0f} Mo.")
_existing_years = list_checkpoints(".")
if _existing_years:
    _resume_year = _existing_years[-1]
    print(f"Reprise automatique sur la sauvegarde existante : fin de saison {_resume_year}/{_resume_year + 1}.")
    _snap = load_checkpoint(_resume_year, workdir=".")
    restore_state(globals(), _snap)
    # Même filet de sécurité que pour un retour en arrière manuel (cf. plus
    # bas, choix [R]) : répare un éventuel cumul but/passes en sélection
    # écrasé par un ancien checkpoint.
    _nb_repares = repair_national_career_totals(list(player_list) + list(retired))
    if _nb_repares:
        print(f"Cumul buts/passes en sélection reconstruit pour {_nb_repares} joueur(s).")
    a = _resume_year + 1
    b = a + 1
    print(f"Simulation prête à continuer à partir de la saison {a}/{b}.")
else:
    print("Aucune sauvegarde existante : nouvelle partie à partir de la saison 2026/2027.")

# v11.7.0 : reconstruit le registre du Top 5 Trophées des clubs d'après le palmarès daté (trophy_history) des joueurs.
# Les joueurs absents de la liste (retraités déjà sortis) ou dont le palmarès n'est pas daté (équipe inconnue) gardent
# leurs anciens crédits tels quels.
def _rebuild_club_top_trophies(player_list, old_registry):
  present = {}
  undated = set()
  for _p in player_list:
    present[_p.name] = _p
    for _h in (getattr(_p, "trophy_history", None) or []):
      if _h.get("kind") in player_history.CLUB_TITLE_ATTRS and not _h.get("equipe"):
        undated.add(_p.name)
  new_registry = []
  for _e in old_registry:
    for _name, _n in _e.trophees.items():
      if _name not in present or _name in undated:
        credit_trophees(new_registry, _e.nom, _name, _n)
  for _p in player_list:
    if _p.name in undated:
      continue
    _count = {}
    for _h in (getattr(_p, "trophy_history", None) or []):
      if _h.get("kind") in player_history.CLUB_TITLE_ATTRS and _h.get("equipe"):
        _count[_h["equipe"]] = _count.get(_h["equipe"], 0) + 1
    for _club, _n in _count.items():
      credit_trophees(new_registry, _club, _p.name, _n)
  return new_registry


while True:
  if WORKER_MODE:
    # On annonce la prochaine saison prête, puis on ATTEND un ordre du
    # viewer au lieu de simuler tout de suite (contrairement au mode
    # interactif ci-dessous, qui enchaîne directement).
    _pf_event("READY", a, b)
    _cmd_line = sys.stdin.readline()
    if not _cmd_line:
      # stdin fermé (le viewer a coupé le pipe, ex. à sa propre fermeture) :
      # on s'arrête proprement, sans planter.
      break
    _cmd = _cmd_line.strip()
    _cmd_upper = _cmd.upper()
    if _cmd_upper in ("QUIT", ""):
      break
    elif _cmd_upper == "EXPORT":
      export_final_records()
      _pf_event("EXPORTED", os.path.abspath("save1"))
      # Cf. viewer.py (SimController) : après un export, le moteur s'arrête ;
      # il redémarre tout seul dès que le prochain ordre est envoyé.
      break
    elif _cmd_upper.startswith("ROLLBACK"):
      _rb_parts = _cmd.split()
      _target = int(_rb_parts[1]) if len(_rb_parts) > 1 and _rb_parts[1].lstrip("-").isdigit() else None
      if _target is None or _target not in list_checkpoints("."):
        _pf_event("FAILED", f"saison_inconnue:{_target}")
      else:
        _snap = load_checkpoint(_target, workdir=".")
        restore_state(globals(), _snap)
        # Même filet de sécurité que la reprise automatique au démarrage
        # (cf. plus haut) et que l'ancien menu [R].
        repair_national_career_totals(list(player_list) + list(retired))
        delete_checkpoints_after(_target, workdir=".")
        a = _target + 1
        b = a + 1
        _pf_event("ROLLED", _target)
      continue
    elif _cmd_upper != "NEXT":
      _pf_event("FAILED", f"commande_inconnue:{_cmd}")
      continue
    # _cmd_upper == "NEXT" : on tombe dans la simulation de la saison ci-dessous.
    _pf_event("START", a)

  current_a, current_b = a, b
  # Reconstruit le registre des noms depuis l'état réel (couvre aussi la reprise
  # sur checkpoint et le retour en arrière, cf. match.py::name_select).
  rebuild_name_registry(player_list, retired, coach_list)
  # Valeurs par défaut (écrasées plus bas par coach_saison) : garantit que la
  # construction du contexte du rapport ne casse pas si la saison est
  # interrompue avant l'intersaison des entraîneurs.
  coach_award, coach_moves = None, []
  coach_sackings = []   # 11.1.21 : limogeages de la saison (avec raison) pour l'onglet Négatif
  captain_moves, national_captain_moves = [], []
  _log_path = os.path.join(LOGS_DIR, f"saison_{current_a}_{current_b}.log")

  print(f"\nSimulation de la saison {current_a}/{current_b} en cours...")
  with open(_log_path, "w", encoding="utf-8") as _log, contextlib.redirect_stdout(_log):
    print("---")
    print(f"Saison {a}/{b} :")
    print(">>>")
    _europe_state = SimpleNamespace(
        ucl_winner=ucl_winner,
        club_pl=club_pl,
        club_liga=club_liga,
        club_sa=club_sa,
        club_l1=club_l1,
        club_bl=club_bl,
        club_lp=club_lp,
        club_er=club_er,
        club_sl=club_sl,
        club_jpl=club_jpl,
        club_ba=club_ba,
        club_ps=club_ps,
        uel_winner=uel_winner,
        club_plu=club_plu,
        club_sls=club_sls,
        club_fl=club_fl,
        club_cssl=club_cssl,
        club_hnl=club_hnl,
        club_sld=club_sld,
        club_en=club_en,
        club_slg=club_slg,
        club_vl=club_vl,
        club_cl=club_cl,
        club_all=club_all,
        club_ek=club_ek,
        club_otp=club_otp,
        club_az=club_az,
        club_slr=club_slr,
        club_bgl=club_bgl,
        club_plb=club_plb,
        club_nl=club_nl,
        club_pdi=club_pdi,
        club_cp=club_cp,
        club_nlg=club_nlg,
        uecl_winner=uecl_winner,
        club_plis=club_plis,
        club_lux=club_lux,
        club_ru=club_ru,
        club_slv=club_slv,
        club_fin=club_fin,
        club_kaz=club_kaz,
        club_kos=club_kos,
        club_ilf=club_ilf,
        club_boh=club_boh,
        club_arm=club_arm,
        club_bel=club_bel,
        club_mol=club_mol,
        club_and=club_and,
        club_let=club_let,
        club_mal=club_mal,
        club_mcd=club_mcd,
        club_mont=club_mont,
        club_geo=club_geo,
        club_irn=club_irn,
        club_pl2=club_pl2,
        promu_pl=promu_pl,
        club_liga2=club_liga2,
        promu_liga=promu_liga,
        club_sa2=club_sa2,
        promu_sa=promu_sa,
        club_l12=club_l12,
        promu_l1=promu_l1,
        club_bl2=club_bl2,
        promu_bl=promu_bl,
        club_lp2=club_lp2,
        promu_lp=promu_lp,
        club_lp3=club_lp3,
        promu_lp2=promu_lp2,
        club_hnl3=club_hnl3,
        promu_hnl2=promu_hnl2,
        club_cssl3=club_cssl3,
        promu_cssl2=promu_cssl2,
        # v11.10.0 : 2. divisjon (3e division norvégienne)
        club_en3=club_en3,
        promu_en2=promu_en2,
        # CampoBet 2. Division (3e division danoise)
        club_sld3=club_sld3,
        promu_sld2=promu_sld2,
        # v12.16.0 : Regionalliga autrichienne (3e division) + registre des groupes régionaux
        club_ba3=club_ba3,
        promu_ba2=promu_ba2,
        ba3_regions=ba3_regions,
        club_er2=club_er2,
        promu_er=promu_er,
        club_sl2=club_sl2,
        promu_sl=promu_sl,
        club_jpl2=club_jpl2,
        promu_jpl=promu_jpl,
        club_ba2=club_ba2,
        promu_ba=promu_ba,
        club_ps2=club_ps2,
        promu_ps=promu_ps,
        club_plu2=club_plu2,
        promu_plu=promu_plu,
        club_sls2=club_sls2,
        promu_sls=promu_sls,
        datea=a,
        dateb=b,
        winners=winners,
        plist=player_list,
        club_lun=club_lun,
        sa_cup=sa_cup,
        club_sama=club_sama,
        club_est=club_est,
        club_fl2=club_fl2,
        promu_fl=promu_fl,
        club_slg2=club_slg2,
        promu_slg=promu_slg,
        club_plis2=club_plis2,
        promu_plis=promu_plis,
        club_sld2=club_sld2,
        promu_sld=promu_sld,
        club_en2=club_en2,
        promu_en=promu_en,
        club_ek2=club_ek2,
        promu_ek=promu_ek,
        club_hnl2=club_hnl2,
        promu_hnl=promu_hnl,
        club_az2=club_az2,
        promu_az=promu_az,
        club_cssl2=club_cssl2,
        promu_cssl=promu_cssl,
        club_nl2=club_nl2,
        promu_nl=promu_nl,
        club_otp2=club_otp2,
        promu_otp=promu_otp,
        club_plb2=club_plb2,
        promu_plb=promu_plb,
        club_ru2=club_ru2,
        promu_ru=promu_ru,
        club_slv2=club_slv2,
        promu_slv=promu_slv,
        club_fin2=club_fin2,
        promu_fin=promu_fin,
        club_cl2=club_cl2,
        promu_cl=promu_cl,
        club_slr2=club_slr2,
        promu_slr=promu_slr,
        club_kaz2=club_kaz2,
        promu_kaz=promu_kaz,
        club_kos2=club_kos2,
        promu_kos=promu_kos,
        club_ilf2=club_ilf2,
        promu_ilf=promu_ilf,
        club_boh2=club_boh2,
        promu_boh=promu_boh,
        club_arm2=club_arm2,
        promu_arm=promu_arm,
        club_lux2=club_lux2,
        promu_lux=promu_lux,
        club_mol2=club_mol2,
        promu_mol=promu_mol,
        club_all2=club_all2,
        promu_all=promu_all,
        club_vl2=club_vl2,
        promu_vl=promu_vl,
        club_bel2=club_bel2,
        promu_bel=promu_bel,
        club_let2=club_let2,
        promu_let=promu_let,
        club_pdi2=club_pdi2,
        promu_pdi=promu_pdi,
        club_mal2=club_mal2,
        promu_mal=promu_mal,
        club_mcd2=club_mcd2,
        promu_mcd=promu_mcd,
        club_mont2=club_mont2,
        promu_mont=promu_mont,
        club_geo2=club_geo2,
        promu_geo=promu_geo,
        club_irn2=club_irn2,
        promu_irn=promu_irn,
        club_lun2=club_lun2,
        promu_lun=promu_lun,
        club_cp2=club_cp2,
        promu_cp=promu_cp,
        club_est2=club_est2,
        promu_est=promu_est,
        bl_cup=bl_cup,
        pl_cup=pl_cup,
        pl_lcup=pl_lcup,
        l1_cup=l1_cup,
        liga_cup=liga_cup,
        jpl_cup=jpl_cup,
        fl_cup=fl_cup,
        sl_cup=sl_cup,
        slg_cup=slg_cup,
        lp_cup=lp_cup,
        er_cup=er_cup,
        plis_cup=plis_cup,
        sld_cup=sld_cup,
        lp_lcup=lp_lcup,
        plis_lcup=plis_lcup,
        en_cup=en_cup,
        ek_cup=ek_cup,
        ps_cup=ps_cup,
        ps_lcup=ps_lcup,
        hnl_cup=hnl_cup,
        az_cup=az_cup,
        cssl_cup=cssl_cup,
        nl_cup=nl_cup,
        ba_cup=ba_cup,
        otp_cup=otp_cup,
        plb_cup=plb_cup,
        ru_cup=ru_cup,
        ru_lcup=ru_lcup,
        plu_cup=plu_cup,
        slv_cup=slv_cup,
        fin_cup=fin_cup,
        fin_lcup=fin_lcup,
        cl_cup=cl_cup,
        slr_cup=slr_cup,
        kaz_cup=kaz_cup,
        kos_cup=kos_cup,
        ilf_cup=ilf_cup,
        boh_cup=boh_cup,
        arm_cup=arm_cup,
        bgl_cup=bgl_cup,
        lux_cup=lux_cup,
        mol_cup=mol_cup,
        all_cup=all_cup,
        vl_cup=vl_cup,
        bel_cup=bel_cup,
        and_cup=and_cup,
        let_cup=let_cup,
        pdi_cup=pdi_cup,
        mal_cup=mal_cup,
        mcd_cup=mcd_cup,
        sls_cup=sls_cup,
        mont_cup=mont_cup,
        geo_cup=geo_cup,
        irn_cup=irn_cup,
        lun_cup=lun_cup,
        cp_cup=cp_cup,
        sama_cup=sama_cup,
        nlg_cup=nlg_cup,
        est_cup=est_cup,
        clist=coach_list,
        club_sa3=club_sa3,
        promu_sa2=promu_sa2,
        club_bl3=club_bl3,
        promu_bl2=promu_bl2,
        club_pl3=club_pl3,
        promu_pl2=promu_pl2,
        club_l13=club_l13,
        promu_l12=promu_l12,
        club_liga3=club_liga3,
        promu_liga2=promu_liga2,
        club_jpl3=club_jpl3,
        promu_jpl2=promu_jpl2,
    )
    _TRACKED_CLUBS = {"Lille OSC", "Lillestrom SK", "Real Madrid", "Paris Saint-Germain"}
    def _scan(obj_names_values):
        found = {}
        for name, val in obj_names_values:
            if isinstance(val, (list, tuple)):
                for item in val:
                    nom = getattr(item, "nom", None)
                    if nom in _TRACKED_CLUBS:
                        hist = getattr(item, "historique", None)
                        found.setdefault(nom, []).append((name, len(hist) if hist is not None else None, id(item)))
            else:
                nom = getattr(val, "nom", None)
                if nom in _TRACKED_CLUBS:
                    hist = getattr(val, "historique", None)
                    found.setdefault(nom, []).append((name + "(scalar)", len(hist) if hist is not None else None, id(val)))
        return found
    # 6.0 : déclare la saison en cours au module coachs (palmarès daté,
    # registres de classement pour le bloc sur/sous-performance du score
    # composite) et normalise les objets Coach rechargés d'un ancien
    # checkpoint (nouveaux attributs ajoutés à la volée).
    coaches.set_season_context(f"{a}/{b}", coach_list)
    # 10.10.0 : saison en cours pour match.py -- tout joueur créé ensuite (jeunes
    # d'équipe B, regens...) hérite du libellé, donc plus de transfert daté « ? ».
    set_season_label(f"{a}/{b}")
    identifiers.set_season_label(f"{a}/{b}")   # v13.8.0 : saison d'inscription des nouveaux identifiants
    coaches.ensure_all(coach_list)
    # 10.9.0 : niveau de chaque club au coup d'envoi -> place attendue des
    # divisions non enregistrées (limogeages sur résultats, promotion B -> A).
    coaches.snapshot_levels(club_list, nation_list)
    # 9.15 : pre_season_bans() est désormais un stub inerte — les suspensions
    # sont tirées dans player_saison(), au même moment que les blessures (cf.
    # match.py::Player.ban). L'appel et la liste _season_bans_pre sont
    # conservés tels quels : c'est cette même liste, passée plus bas à
    # player_saison(season_bans=...), que ban() remplit désormais, pour que
    # le rapport ("Suspensions de la saison") la retrouve comme avant.
    _season_bans_pre = []
    pre_season_bans(player_list, a, _season_bans_pre)
    print(f"[TRACE avant europe() saison {a}/{b}] " + repr(_scan(vars(_europe_state).items())))
    # Top 5 Trophées : instantané des compteurs de trophées de chaque joueur
    # AVANT les compétitions de la saison (europe() + national()), pour
    # pouvoir créditer juste après le DELTA au club/à la nation du moment
    # (cf. match.py::TopTrophees). Stocké sur le joueur lui-même : suit
    # l'objet, et repart de zéro proprement pour les vieux checkpoints.
    for _p in player_list:
      _p._tr_club_base = club_trophy_total(_p)
      _p._tr_nat_base = nation_trophy_total(_p)
    # Palmarès daté des joueurs (player_history.py) : même instantané, mais
    # par compétition, pour pouvoir dater chaque titre après coup.
    player_history.snapshot_titles(player_list)
    # 10.1 "Économie des Clubs" : rattache les registres de fonds de CETTE
    # partie (persistés/restaurés avec le reste par les checkpoints) au
    # contexte économique lu par match.py/domestic_engine.py pendant europe()
    # -- doit être fait à CHAQUE saison (y compris après un rollback/reprise)
    # puisque economy.py ne garde qu'une référence, jamais la donnée elle-même.
    economy.set_context(club_funds, club_funds_history, f"{a}/{b}")
    # v12.9.0 : centre de formation -- rattache le registre de CETTE partie (persisté par les checkpoints) et crée les notes manquantes
    academy.set_context(club_academy, f"{a}/{b}")
    academy.init_missing(club_list)
    # v13.0.0 : classement UEFA -- rattache le registre de CETTE partie (checkpoint) et crée la valeur originale des clubs encore inconnus
    uefa_coef.set_context(club_uefa, f"{a}/{b}")
    uefa_coef.init_missing(club_list)
    # 10.4.4/10.4.5 : même réattachement que l'économie, une fois par saison
    # (avant europe()/national() : club_recruitment.py et match.py lisent
    # déjà l'appartenance/le rang courants pendant le mercato).
    football_groups.set_context(football_group_membership, football_group_ranks,
                                 football_group_marque_pending, football_group_marque_groups,
                                 f"{a}/{b}")
    # v13.2.0 : rivalités -- réattache le registre de CETTE partie (checkpoint) avant les matchs et le mercato de la saison
    rivalries.set_context(club_rivalries, f"{a}/{b}")
    # v13.3.0 : rivalités entre joueurs -- réattache le registre de CETTE partie (checkpoint) ; complète un vieux registre
    player_rivalries.set_context(player_rivalries_state, f"{a}/{b}")
    # v13.3.0 : bonus de motivation des rivaux en cours pour les matchs de la saison (clubs actuels, joueurs en forme)
    player_rivalries.refresh_duel_index(player_list)
    # v13.5.4 : composition AVANT le match -- instantané des effectifs de la saison pour le suivi des cartons / suspensions (cf. match.py)
    set_calendar_year(a)   # v13.5.17 : calendrier-modèle de la saison (date exacte de chaque match, posée au moment où il est joué)
    register_live_squads(player_list, u21=False)   # équipes U21 exclues : leurs compétitions se jouent après le mercato (cf. plus bas)
    result = europe(_europe_state)
    # 10.5.0 "Équipes 2" : règles de cohabitation de division A/B, appliquées
    # aux promu_* que chaque pays vient de calculer pour la saison suivante
    # (cf. reserve_teams.resolve_divisions) -- avant leur recopie plus bas.
    for _corr in reserve_teams.resolve_divisions(result, f"{a}/{b}"):
      _corr["season"] = f"{a}/{b}"
      _corr["type"] = "correction"
      reserve_team_history.append(_corr)
    print(f"[TRACE apres europe() saison {a}/{b}] " + repr(_scan(zip(result._names, result._values))))
    player_list = result.plist
    coach_list = result.clist
    # v12.6.0 : valeurs du calendrier AVANT leur décrément par national() (pilotent les compétitions de sélections U21)
    _u21n_nwc_pre, _u21n_ncc_pre = next_world_cup, next_continental_cup
    national_result = national(next_world_cup, next_continental_cup, next_nation_league, nation_list, b, player_list, result, nation_league_ranking, club_list, qualif_state)
    next_world_cup = national_result[0]
    next_continental_cup = national_result[1]
    next_nation_league = national_result[2]
    nation_list = table_special(national_result[3], "nv")
    player_list = national_result[4]
    nation_league_ranking = national_result[5]
    international_winners = national_result[6]
    nation_historique_par_nom = national_result[7]
    nation_squads_precomputed = national_result[8]
    qualif_state = national_result[9]
    national_stages = national_result[10] if len(national_result) > 10 else []   # v11.6.4 : qualifications / Ligue des Nations
    # v12.6.0 : sélections U21 (mêmes années que le cycle senior : cf. u21_nations.py), jouées juste après les compétitions
    # seniors : les listes de la sélection A (nation_squads_precomputed) sont connues, les U21 en sont exclus.
    # v12.6.1 : un sélectionneur par sélection U21 (sauvegardes créées en 12.6.0 : il n'y en avait pas encore)
    coach_list, _ = coaches.assign_u21_selection_coaches(coach_list, nation_list, Coach)
    # v12.10.4 : play_season ne joue plus que les MATCHS (qualifications + phases finales) et renvoie aussi les `runs` : l'effectif, les
    # statuts, les compositions et les statistiques des joueurs sont calculés dans player_saison() (u21_nations.distribute_season),
    # avec le même moteur que les sélections A, puis le résumé est complété par u21_nations.finalize_season() après player_saison().
    _u21n_summary, _u21n_runs = u21_nations.play_season(
      u21_nation_book, nation_list, player_list, nation_squads_precomputed, f"{a}/{b}", _u21n_nwc_pre, _u21n_ncc_pre,
      coach_list=coach_list)   # v12.6.1 : + sélectionneurs (titres, bilan, effectif)
    u21_nation_history.append(_u21n_summary)
    # Crédite le SÉLECTIONNEUR de chaque nation titrée cette saison (6.0) :
    # même mécanique que _credit_coach pour les clubs, le titre suit la
    # personne en poste au moment du sacre.
    _INTL_KIND_BY_LABEL = {
      "Coupe du Monde": "wc", "Euro": "euro", "Copa América": "copa_america",
      "Coupe d'Afrique des Nations": "can", "Coupe d'Asie des Nations": "coupe_asie",
      "Coupe d'Océanie": "coupe_oceanie",
      # nations.py::nation_league_cup produit le label "UEFA Nations League"
      # (pas "Ligue des Nations", qui n'est que le nom d'affichage utilisé
      # ailleurs dans le rapport) : c'est cette clé qu'il faut faire
      # correspondre pour créditer le sélectionneur vainqueur.
      "UEFA Nations League": "nation_league",
    }
    for _comp in international_winners or []:
      _kind = _INTL_KIND_BY_LABEL.get(_comp.get("label"))
      if _kind and _comp.get("champion"):
        # Libellé affiché harmonisé avec celui du palmarès de la nation
        # elle-même ("Ligue des Nations", cf. coaches.TROPHY_LABELS), plutôt
        # que le libellé brut ("UEFA Nations League") utilisé en interne par
        # nations.py pour distinguer la compétition.
        coaches.credit_trophy(coach_list, _comp["champion"], _kind)

    _transfers_before = len(best_transfert)
    _free_transfers_before = len(best_free_transfert)

    # Table club -> liste des clubs du même championnat (toutes divisions/pays
    # confondus), pour choisir un adversaire logique au but primé du Prix
    # Puskas (même championnat en championnat/coupe nationale). On la
    # construit ici, avant que `result` ne soit dépecé plus bas, à partir des
    # mêmes index que club_pl/club_liga/... (premières divisions uniquement).
    _TOP_FLIGHT_RESULT_ATTRS = TOP_FLIGHT_ATTRS
    _club_league_map = {}
    for _attr in _TOP_FLIGHT_RESULT_ATTRS:
      _league_group = getattr(result, _attr)
      for _c in _league_group:
        _club_league_map[_c.nom] = _league_group

    # Table club -> {"label": "Ligue 1 (France)", "key": "l1"}, pour le
    # titre de meilleur buteur/passeur DU CHAMPIONNAT (un titre par pays,
    # cf. player_history.award_scorer_titles) ainsi que pour le MVP/équipe
    # type du championnat (9.9, cf. player_history.award_mvp_and_team_champ
    # / players.champ_score, qui a besoin de `key` pour retrouver
    # result.club_{key}/result.{key}_cup) — construite séparément de
    # _club_league_map ci-dessus car il nous faut ici le libellé du
    # championnat (nom + pays), pas seulement la liste des clubs qui le
    # composent. Première division de chaque championnat du registre
    # uniquement (LEAGUE_REGISTRY), comme le Coach de la saison.
    _club_league_info = {}
    # 10.3.4 "Retour au pays" : club -> pays de son championnat (même valeur
    # _country que LEAGUE_REGISTRY, donc directement comparable à nat.nom
    # d'un joueur), construite dans la même boucle -- passée à player_saison()
    # ci-dessous pour que desires.py sache si un joueur évolue à l'étranger.
    _club_country_map = {}
    for _key, _league_name, _country, _featured in LEAGUE_REGISTRY:
      _grp = getattr(result, f"club_{_key}", None)
      if not _grp:
        continue
      _label = f"{_league_name} ({_country})"
      for _c in _grp:
        _club_league_info[_c.nom] = {"label": _label, "key": _key}
        _club_country_map[_c.nom] = _country

    # 10.3.5 "Nouvelles Envies" : _club_country_map ci-dessus ne couvre QUE la
    # 1ère division de chaque pays (LEAGUE_REGISTRY) -- un joueur en 2e/3e
    # division (club_<clé>2, club_<clé>3...) n'y apparaissait jamais, et donc
    # ne pouvait jamais être éligible à "retour au pays" (cf. desires.py).
    # On complète ici, génériquement, avec TOUTES les divisions exposées par
    # EuropeResult (result._names) : un nom d'attribut "club_<clé><chiffres>"
    # (ex. "club_sld2", "club_l12") est rattaché au même pays que sa 1ère
    # division "club_<clé>", à condition que ce qui suit la clé ne soit QUE
    # des chiffres (ce qui évite qu'une clé courte comme "sl" ne "mange" par
    # erreur un nom de clé différente comme "sld2" -- "d2" n'est pas que des
    # chiffres, donc pas de faux rattachement).
    _key_to_country = {_key: _country for _key, _league_name, _country, _featured in LEAGUE_REGISTRY}
    for _name in getattr(result, "_names", []):
      if not _name.startswith("club_") or _name in {f"club_{_k}" for _k in _key_to_country}:
        continue   # 1ère division déjà traitée ci-dessus
      _rest = _name[len("club_"):]
      _matched_country = None
      for _key, _country in _key_to_country.items():
        if _rest.startswith(_key) and _rest[len(_key):].isdigit():
          _matched_country = _country
          break
      if _matched_country is None:
        continue
      _grp = getattr(result, _name, None)
      if not _grp:
        continue
      for _c in _grp:
        _club_country_map.setdefault(_c.nom, _matched_country)

    # Table nom -> vrai objet Club, toutes divisions/compétitions confondues,
    # pour les "matchs marquants" et le plafonnage buts/passes par club.
    # club_list (list_from_list()) est une COPIE recréée chaque saison avec
    # .historique = [] : inutilisable. `result`, lui, contient encore les
    # objets Club originaux mutés en place par match()/cup_match() pendant
    # europe(), donc avec leur .historique de la saison intact — même principe
    # que pour le Puskas ci-dessus, mais appliqué à tout `result` plutôt qu'à
    # un sous-ensemble d'index (result mélange listes de Club, Club isolés,
    # joueurs, coachs, entiers... donc collecte générique plutôt qu'une liste
    # d'index de plus à maintenir à la main).
    def _collect_real_clubs(obj, seen=None, out=None, all_objs=None):
      # Le championnat, les coupes nationales et les compétitions
      # européennes manipulent chacun leur PROPRE copie de l'objet Club
      # (list_from_list()/dico_recre() clonent pour ne pas muter l'original
      # en place) : donc plusieurs objets Club distincts, partageant le même
      # nom, portent chacun un morceau différent de l'historique de la
      # saison. On les fusionne tous ici, sinon un but marqué en coupe ou en
      # Ligue des Champions disparaît silencieusement (l'objet qui le porte
      # est simplement écrasé par le prochain visité).
      if seen is None:
        seen = set()
      if out is None:
        out = {}
      if all_objs is None:
        all_objs = []
      if isinstance(obj, Club):
        # BUGFIX : un même club peut exister sous plusieurs objets Club
        # distincts la même saison (un pour son championnat, un pour sa
        # coupe d'Europe, etc.). `out` ne garde que l'objet "canonique"
        # (fusionné) par nom, mais le nettoyage de fin de saison doit vider
        # l'historique de TOUS les objets réels rencontrés - sinon un objet
        # non-canonique (ex : celui référencé par club_l1) garde son
        # historique de cette saison, qui s'additionne alors à celui de la
        # saison suivante (double, triple... comptage de matchs au fil des
        # saisons). `all_objs` sert exactement à ça : la liste complète et
        # non-dédupliquée de chaque objet Club visité, pour un nettoyage
        # exhaustif dans run_simulation.py juste après player_saison().
        all_objs.append(obj)
        if obj.nom in out and out[obj.nom] is not obj:
          existing = out[obj.nom]
          def _hist_key(h):
            # match_id (identifiant unique attribué par Club._record_match)
            # est fiable et évite les fausses collisions entre deux matchs
            # aller-retour au même score contre le même adversaire ; on ne
            # retombe sur l'ancienne clé reconstruite que pour d'éventuelles
            # entrées historiques sans match_id.
            mid = h.get("match_id")
            if mid is not None:
              return ("mid", mid)
            return ("legacy", h.get("adversaire"), h.get("competition"), h.get("score_pour"), h.get("score_contre"), h.get("terrain"))
          existing_keys = {_hist_key(h) for h in existing.historique}
          for h in obj.historique:
            key = _hist_key(h)
            if key not in existing_keys:
              existing.historique.append(h)
              existing_keys.add(key)
        else:
          out[obj.nom] = obj
      elif id(obj) not in seen and isinstance(obj, (list, tuple, EuropeResult)):
        seen.add(id(obj))
        for item in obj:
          _collect_real_clubs(item, seen, out, all_objs)
      elif id(obj) not in seen and isinstance(obj, dict):
        seen.add(id(obj))
        for item in obj.values():
          _collect_real_clubs(item, seen, out, all_objs)
      return out, all_objs

    _real_club_par_nom, _all_real_club_objects = _collect_real_clubs(result)

    # v13.0.0 : coefficient UEFA de la saison pour CHAQUE club (d'après ses matchs de coupe d'Europe, historiques fusionnés ci-dessus),
    # puis nouvelle valeur UEFA : 1/5 de la valeur originale fond, le coefficient de la saison s'ajoute (cf. uefa_coef.py).
    # AVANT le vidage des historiques de fin de saison, et avant la reconstruction de club_list (classement UEFA affiché plus bas).
    uefa_coef.record_season({_n: _c.historique for _n, _c in _real_club_par_nom.items()},
                            {uefa_coef.UCL: result.ucl_winner[4] if len(result.ucl_winner) > 4 else None,
                             uefa_coef.UEL: result.uel_winner[4] if len(result.uel_winner) > 4 else None,
                             uefa_coef.UECL: result.uecl_winner[4] if len(result.uecl_winner) > 4 else None},
                            f"{a}/{b}",
                            countries=squad_completion.club_countries(result),   # v13.0.0 : pays de chaque club -> plancher UEFA (20 % du coef du pays)
                            # v13.0.1 : attaque / défense de chaque club cette saison (courbes d'évolution) ; repli sur club_list pour un club absent de result
                            ratings={**{_c.nom: (_c.atq, _c.defense) for _c in club_list},
                                     **{_n: (_c.atq, _c.defense) for _n, _c in _real_club_par_nom.items()}})

    # v12.5.0 : compétitions U21 (championnat national inter-divisions + Youth League), jouées avec les effectifs de la saison
    # qui s'achève, AVANT le mercato. Les matchs vont dans Club.historique des U21 : player_saison() en tire les stats des joueurs.
    # v12.5.2 : première saison U21 -- aucune U21 n'a encore de joueurs (ils sont générés au mercato, après les compétitions) :
    # on génère les effectifs de jeunes AVANT les compétitions pour qu'il y ait un championnat U21 / une Youth League dès la 1re saison
    squad_cap.rebuild(player_list)
    for _mv in u21_teams.bootstrap(player_list, f"{a}/{b}"):
      _mv["season"] = f"{a}/{b}"
      reserve_team_history.append(_mv)
    squad_cap.rebuild(player_list)
    u21_teams.ensure_clubs(u21_clubs, player_list, club_list)
    u21_teams.ensure_coaches(coach_list, player_list, u21_clubs)   # v12.5.2 : un coach par U21 (sinon aucun coach à la 1re saison)
    # v12.5.4 : les compétitions U21 ne se jouent plus ICI (avant le mercato) mais APRÈS le mercato, juste avant player_saison()
    # (cf. plus bas) : un joueur descendu à l'U21 au mercato est dans l'effectif U21 pour toute la saison, comme les équipes B.

    # Top 5 Trophées : le crédit se fait plus bas, APRÈS player_saison(), mais
    # au club d'AVANT transfert, mémorisé ici : c'est avec lui que les titres
    # de la saison ont été gagnés (cf. le commentaire du crédit plus bas).
    for _p in player_list:
      _p._club_pre_transfer = _p.club
    # Palmarès daté des joueurs : rattache chaque titre de la saison (journal
    # coaches.TITLE_LOG) aux joueurs qui l'ont gagné, toujours AVANT les
    # transferts de player_saison(). Puis instantané des distinctions
    # individuelles, qui seront attribuées pendant player_saison().
    player_history.record_titles(player_list)
    player_history.snapshot_awards(player_list)

    # 10.3.7 "Demandes des Clubs" : recrutement piloté par les CLUBS (budget,
    # effectif par poste) -- EN TOUT PREMIER dans le mercato, avant le tirage
    # aléatoire et les envies de joueurs de player_saison() ci-dessous (cf.
    # club_recruitment.py pour le détail des 3 paliers de priorité). Doit
    # rester après economy.set_context() / result = europe() plus haut (le
    # revenu de la saison de chaque club doit déjà être crédité), et après le
    # snapshot `_transfers_before` déjà pris plus haut : les transferts
    # décidés ici doivent apparaître comme des transferts DE CETTE SAISON
    # dans best_transfert (classement "Plus gros transferts", "top spenders").
    # 10.5.0 "Équipes 2" : mouvements de joueurs entre équipe A et équipe B
    # (promotion/relégation, cf. reserve_teams.py) -- EN TOUT PREMIER,
    # avant même club_recruitment.run(), pour que le mercato pilote par les
    # clubs (juste après) parte déjà d'effectifs A/B à jour.
    # Resynchronise le registre des noms juste avant de générer les jeunes des
    # équipes B (joueurs + retraités + coachs à jour à cet instant précis).
    rebuild_name_registry(player_list, retired, coach_list)
    # 10.9.0 : club_recruitment.run() s'exécute AVANT player_saison() (qui pose
    # _season_label) : sans ça, ses transferts étaient datés de la saison
    # précédente (ou "?" au tout premier mercato) dans transfer_history.
    for _p in player_list:
      _p._season_label = f"{a}/{b}"
    # v12.0.0 : changements de poste décidés par le coach -- EN TOUT PREMIER, avant les mouvements A/B et tous les transferts :
    # joueur de haut niveau dont le poste n'est pas dans la tactique, ou poste de la tactique en manque d'effectif
    # (cf. position_change.py ; tracé dans Player.evolution_history, onglet « Évolution » de la fiche joueur).
    # v12.3.0 : retour de prêt -- EN TOUT PREMIER (avant même les changements de poste) : les joueurs prêtés la saison
    # écoulée redeviennent des joueurs normaux de leur club d'origine pour tout le mercato.
    squad_cap.rebuild(player_list)
    # v12.3.2 : + club_list / best_transfert : le club d'accueil peut lever l'option d'achat au retour de prêt
    loans.recall_all(player_list, f"{a}/{b}", loan_history, club_list, best_transfert)
    position_change.run(player_list, f"{a}/{b}")
    squad_cap.rebuild(player_list)   # 11.0.2 : effectifs à jour AVANT les mouvements A/B
    # v12.9.0 : évolution annuelle des notes de centre de formation -- AVANT la génération des jeunes (équipes B/C/U21, complétion)
    academy.evolve(club_list, f"{a}/{b}")
    for _mv in reserve_teams.run(player_list, f"{a}/{b}"):
      _mv["season"] = f"{a}/{b}"
      reserve_team_history.append(_mv)
    # v12.5.0 : équipes U21 -- mêmes mouvements que les équipes B (promotion / relégation / jeunes), + joueurs de plus de 21 ans
    squad_cap.rebuild(player_list)
    for _mv in u21_teams.run(player_list, f"{a}/{b}"):
      _mv["season"] = f"{a}/{b}"
      reserve_team_history.append(_mv)
    u21_teams.ensure_clubs(u21_clubs, player_list, club_list)

    # 10.11.0 (Pre-LookUpdate) : fin de contrat AVANT le recrutement des clubs --
    # les joueurs libérés rejoignent le vivier des libres que
    # club_recruitment.run() consulte selon les besoins réels de chaque club
    # (avant : Player.libre() tournait dans player_saison(), donc après).
    squad_cap.rebuild(player_list)
    contract_expiry_phase(player_list, f"{a}/{b}", best_free_transfert)
    squad_cap.rebuild(player_list)

    club_recruitment.run(player_list, club_list, best_transfert, best_free_transfert)

    # v12.0.0 : complétion d'effectif -- APRÈS le recrutement des clubs (elle ne comble que les trous restants) : quarts de
    # finale européens de la saison achevée + top 5 des 5 championnats à meilleure moyenne UEFA complètent leur effectif
    # (joueur + doublure à chaque poste de la tactique, 22 max) avec des jeunes de la nationalité du club (valeur <= 10 M€),
    # enregistrés comme « sorties du centre de formation » dans l'onglet Transferts (reserve_team_history, type "jeune").
    rebuild_name_registry(player_list, retired, coach_list)
    for _mv in squad_completion.run(player_list, result, f"{a}/{b}"):
      _mv["season"] = f"{a}/{b}"
      reserve_team_history.append(_mv)

    # v12.3.0 : prêts -- APRÈS toutes les étapes du mercato (recrutement, complétion d'effectif) : jeunes sans temps de jeu et
    # surplus de joueurs à un poste partent en prêt un an dans un club de niveau inférieur (cf. loans.py).
    squad_cap.rebuild(player_list)
    loans.run(player_list, club_list, f"{a}/{b}", loan_history)
    # v12.5.0 : ventes / prêts / signatures libres de jeunes directement vers les U21 (sans passer par l'équipe première)
    squad_cap.rebuild(player_list)
    u21_market.run(player_list, club_list, f"{a}/{b}", loan_history, u21_clubs)
    squad_cap.rebuild(player_list)   # 11.0.2 : recomptage juste avant les transferts de player_saison
    # 11.1.6 BUGFIX : records du club (onglet Record). Doit être crédité AVANT
    # player_saison(), qui vide Club.historique en fin de saison (players.py) :
    # l'ancien crédit placé après l'appel ne voyait qu'un historique vide, d'où
    # l'onglet Record toujours vide.
    _saison_rec = f"{current_a}/{current_a + 1}"
    for _nom_c, _c in _real_club_par_nom.items():
      credit_records_club(club_records, _nom_c, _c.historique, _saison_rec)
    # v11.7.5 : instantané des matchs de championnat de chaque club (adversaire, score, terrain), AVANT que player_saison()
    # ne vide Club.historique : sert à l'infobulle affichée au survol d'un club dans un classement de championnat.
    _CHAMP_MATCHES.clear()
    for _nom_c, _c in _real_club_par_nom.items():
      _CHAMP_MATCHES[_nom_c] = [
        {"adv": _h["adversaire"], "pf": _h["score_pour"], "pc": _h["score_contre"], "t": _h.get("terrain")}
        for _h in _c.historique if _h.get("competition") == "Championnat"
      ]
    # v12.5.4 : compétitions U21 (championnat national inter-divisions + Youth League), jouées APRÈS le mercato (promotions /
    # relégations A-B-U21, recrutement, prêts, ventes vers les U21 : tout est déjà fait) avec les effectifs de la saison : les
    # joueurs sont dans leur équipe (U21 ou première) pour toute la saison, et reçoivent donc les titres de l'équipe pour laquelle
    # leurs matchs sont comptés. Les matchs vont dans Club.historique des U21 : player_saison() en tire les stats des joueurs.
    # Les rares mouvements faits à l'intérieur de player_saison() sont rattrapés par player_history.sync_u21_titles().
    squad_cap.rebuild(player_list)
    u21_teams.ensure_clubs(u21_clubs, player_list, club_list)
    u21_teams.ensure_coaches(coach_list, player_list, u21_clubs)
    register_live_squads(player_list, u21=True)   # v13.5.4 : suivi des cartons / suspensions des U21, avec leurs effectifs d'après mercato
    _u21_summary, _u21_labels = u21_competitions.play_season(
      u21_clubs, player_list, coach_list, u21_competitions.europe_clubs_of(_all_real_club_objects), f"{a}/{b}")
    u21_history.append(_u21_summary)
    _u21_labels_context = _u21_labels
    squad_cap.rebuild(player_list)

    # v13.3.0 : player_saison() vide l'historique des matchs des clubs en fin de saison -> on en garde une copie ici, pour compter
    # les duels directs entre rivaux (clubs et sélections) à l'intersaison (cf. player_rivalries.evolve_player_rivalries)
    _pr_clubs_hist, _pr_nations_hist = player_rivalries.snapshot_histories(_real_club_par_nom, nation_historique_par_nom)

    players = player_saison(
      player_list, result, a, retired, coach_list, club_list, best_transfert,
      club_league_map=_club_league_map, international_comps=international_winners,
      historique_map={**_real_club_par_nom, **u21_clubs}, nation_historique_map=nation_historique_par_nom,
      best_free_transfert=best_free_transfert, nation_squads_map=nation_squads_precomputed,
      season_bans=_season_bans_pre, club_country_map=_club_country_map,
      # 10.3.6 "Nouvelles Envies (suite)" : `winners` est le registre GLOBAL
      # et PERSISTANT des trophées majeurs par club (liste de
      # match.TrophyCabinet, jamais vidée en fin de saison, contrairement à
      # club.historique) -- source de l'envie "ambition" (cf. desires.py).
      trophy_winners=winners,
      u21_nation_runs=_u21n_runs, u21_nation_book=u21_nation_book,   # v12.10.4 : sélections U21 (cf. u21_nations.distribute_season)
    )
    # v13.5.4 : ligne de contrôle de la discipline de la saison (journal de saison), puis libération du suivi
    import match_detail as _md_live
    print(_md_live.live_summary())
    _md_live.live_clear()

    # Palmarès daté des joueurs (suite) : le mercato de player_saison() vient
    # de s'exécuter, on peut donc remplacer, pour les titres de CLUB de cette
    # saison, l'ancien club (utilisé par record_titles() juste avant pour
    # retrouver le bon libellé) par le nouveau club du joueur — cf.
    # player_history.apply_post_transfer_club().
    player_history.apply_post_transfer_club(players[0])
    # v12.5.4 : titres U21 (Championnat U21 / Youth League) alignés sur le club réel de la saison (season_history), comme les titres
    # de club ci-dessus : un joueur descendu à l'U21 qui a disputé la finale reçoit le titre ; un joueur monté en équipe première le perd.
    # Passe sur toutes les saisons U21 connues : répare aussi les sauvegardes existantes.
    player_history.sync_u21_titles(players[0], u21_history)

    # Meilleur buteur / meilleur passeur du championnat (un titre par pays),
    # des coupes d'Europe (Ligue des Champions/Europa/Europa Conférence) et
    # des compétitions de sélection nationale disputées cette saison (Coupe
    # du Monde, Euro...) — cf. player_history.award_scorer_titles. Doit être
    # appelé APRÈS player_saison() (season_history[-1] contient les matchs
    # de la saison) et AVANT player_history.record_awards() plus bas (ces
    # distinctions sont hors AWARD_ATTRS, donc jamais détectées par
    # record_awards() : pas de risque de doublon).
    player_history.award_scorer_titles(players[0], _club_league_info)

    # Meilleur joueur (MVP) + équipe type DU CHAMPIONNAT, un par pays,
    # basés sur le score composite players.champ_score() plutôt que la
    # seule note brute (9.9, cf. player_history.award_mvp_and_team_champ).
    # `club_list` : même liste que celle passée à balon_dor() par
    # player_saison() (cf. players.py) — c'est elle qui porte `.place`
    # (classement final), nécessaire au malus de classement de champ_score().
    # `_champ_awards` (label -> {"player_of_competition", "team_of_competition"})
    # est réutilisé tel quel plus bas par build_domestic_leagues_context,
    # pour que la fiche de compétition affiche exactement le onze/le joueur
    # réellement crédités ici, plutôt qu'un onze recalculé séparément.
    _champ_awards = player_history.award_mvp_and_team_champ(players[0], result, _club_league_info, club_list)

    # 9.10 : idem, pour les coupes d'Europe (Ligue des Champions/Europa/Europa
    # Conférence) et les compétitions de sélection nationale disputées cette
    # saison (Coupe du Monde, Euro...), cf. player_history.
    # award_mvp_and_team_europe/award_mvp_and_team_selection. On répercute le
    # résultat directement dans les dicts déjà construits par saison.py/
    # nations.py (result.ucl_winner[4], et chaque entrée de
    # `international_winners`) pour que la fiche de la compétition affiche
    # exactement l'équipe/le joueur réellement crédités ci-dessous, plutôt
    # que le onze recalculé sur la seule note brute par saison.py/nations.py
    # (team_of_competition_dict()).
    _europe_awards = player_history.award_mvp_and_team_europe(players[0], result)
    for _kind, _winner_tuple in (("ucl", result.ucl_winner), ("uel", result.uel_winner), ("uecl", result.uecl_winner)):
      if _kind in _europe_awards and len(_winner_tuple) > 4 and _winner_tuple[4] is not None:
        _winner_tuple[4]["team_of_competition"] = _europe_awards[_kind]["team_of_competition"]
        _winner_tuple[4]["player_of_competition"] = _europe_awards[_kind]["player_of_competition"]

    _selection_awards = player_history.award_mvp_and_team_selection(players[0], international_winners)
    for _comp in international_winners or []:
      _kind = _INTL_KIND_BY_LABEL.get(_comp.get("label"))
      if _kind and _kind in _selection_awards:
        _comp["team_of_competition"] = _selection_awards[_kind]["team_of_competition"]
        _comp["player_of_competition"] = _selection_awards[_kind]["player_of_competition"]

    # v12.6.3 : distinctions des compétitions U21 de CLUBS (Championnat U21 de chaque pays + Youth League) : meilleur
    # buteur, meilleur passeur, MVP, équipe type. Après player_saison() (matchs de la saison répartis) et avant
    # record_awards(). Les distinctions des sélections U21 sont, elles, créditées dans u21_nations.play_season.
    # v12.10.4 : sélections U21 -- records des nations, statistiques / titres des joueurs, distinctions, résumé (cf. u21_nations.finalize_season)
    u21_nations.finalize_season(_u21n_runs, _u21n_summary, u21_nation_book, coach_list, f"{a}/{b}")
    player_history.award_u21_clubs(players[0], _u21_summary)

    # 7.2 "Captain Update" : crédite le Top 5 Buteurs all-time (club et
    # nation, cf. match.py::TopButeurs/credit_buteur) à partir des buts
    # réellement inscrits CETTE saison par chaque joueur — p.but (club) et
    # p.but_nat (sélection nationale), déjà calculés à ce stade par
    # player_saison() (répartition par vrais matchs, cf. players.py). Fait
    # ICI plutôt que dans player_saison() lui-même pour ne pas alourdir sa
    # signature : club_top_scorers/nation_top_scorers sont deux registres
    # globaux (comme `winners` pour les trophées), club et nation sont
    # crédités indépendamment donc un joueur marquant 45 buts avec son club
    # et 5 en sélection voit +45 d'un côté et +5 de l'autre, jamais mélangés.
    # credit_buteur ignore déjà silencieusement les pseudo-clubs ("Libre",
    # "Retraite", "Suspendu"...) et les totaux nuls.
    # v11.7.0 : réparation UNIQUE du Top 5 Trophées des clubs (anciennes sauvegardes) : les titres étaient crédités au
    # club d'AVANT transfert alors que le palmarès daté des joueurs (apply_post_transfer_club) les rattache au NOUVEAU
    # club. On reconstruit le registre depuis les palmarès datés ; cette saison-là est alors déjà comptée.
    _rebuilt_trophies_now = False
    if not trophy_registry_v1170_ok:
      club_top_trophies[:] = _rebuild_club_top_trophies(players[0], club_top_trophies)
      trophy_registry_v1170_ok = True
      _rebuilt_trophies_now = True
    _trophy_season_now = coaches.current_season()
    for _p in players[0]:
      credit_buteur(club_top_scorers, _p.club, _p.name, getattr(_p, "but", 0))
      credit_buteur(nation_top_scorers, getattr(_p.nat, "nom", None), _p.name, getattr(_p, "but_nat", 0))
      # Idem pour les passes décisives (p.dpas/p.dpas_nat, déjà calculées par
      # player_saison comme p.but/p.but_nat) et les matchs joués (p.matchs/
      # p.matchs_nat, cf. players.py::player_saison plus haut).
      credit_passeur(club_top_passers, _p.club, _p.name, getattr(_p, "dpas", 0))
      credit_passeur(nation_top_passers, getattr(_p.nat, "nom", None), _p.name, getattr(_p, "dpas_nat", 0))
      credit_matchs(club_top_matchs, _p.club, _p.name, getattr(_p, "matchs", 0))
      credit_matchs(nation_top_matchs, getattr(_p.nat, "nom", None), _p.name, getattr(_p, "matchs_nat", 0))
      # Idem pour les matchs de capitanat (p.matchs_capitanat/
      # p.matchs_capitanat_nat, déjà pondérés capitaine/vice-capitaine par
      # player_saison, cf. players.py).
      credit_capitanat(club_top_captains, _p.club, _p.name, getattr(_p, "matchs_capitanat", 0))
      credit_capitanat(nation_top_captains, getattr(_p.nat, "nom", None), _p.name, getattr(_p, "matchs_capitanat_nat", 0))
      # Top 5 Trophées : titres gagnés CETTE saison (delta vs l'instantané pris
      # avant europe()). Contrairement aux buts/matchs (répartis sur le club
      # de la saison, donc APRÈS le transfert), un titre est attribué pendant
      # europe()/national() aux joueurs du club champion AVANT le mercato de
      # player_saison() (cf. saison.py : `plist[l].club == vainqueur`). Il est
      # donc crédité au club d'AVANT transfert (_club_pre_transfer, posé plus
      # haut) : le crédit au club actuel faisait compter dans le Top 5 d'un
      # club les trophées gagnés avec le club quitté. Repli sur p.club pour
      # un joueur sans _club_pre_transfer (créé pendant player_saison, delta 0).
      # v11.7.0 : CORRECTION -- crédit d'après le palmarès daté de la saison (club RÉEL de chaque titre, après
      # apply_post_transfer_club : le mercato est réputé avoir eu lieu avant la saison) au lieu du club d'avant transfert
      # et d'un delta de compteurs (qui s'annulait pour un joueur dont un titre perdu était compensé par un titre gagné).
      if not _rebuilt_trophies_now:
        for _h in (getattr(_p, "trophy_history", None) or []):
          if (_h.get("saison") == _trophy_season_now and _h.get("kind") in player_history.CLUB_TITLE_ATTRS
                  and _h.get("equipe")):
            credit_trophees(club_top_trophies, _h["equipe"], _p.name, 1)
      _d_nat = nation_trophy_total(_p) - getattr(_p, "_tr_nat_base", nation_trophy_total(_p))
      credit_trophees(nation_top_trophies, getattr(_p.nat, "nom", None), _p.name, _d_nat)
      _p._tr_club_base = club_trophy_total(_p)
      _p._tr_nat_base = nation_trophy_total(_p)
      # Records d'âge : âge que le joueur avait PENDANT cette saison (p.age
      # est déjà +1 ici, aging() ayant tourné dans player_saison(), d'où la
      # lecture dans season_history, cf. match.py::age_de_la_saison). Un
      # joueur tout juste généré cette saison (seasons_played == 0 : remplaçant
      # d'un retraité, etc.) n'a pas encore disputé de vraie saison, même
      # règle que _regen_safe (players.py) : il n'est pas crédité.
      if getattr(_p, "seasons_played", 1) > 0:
        _saison_age = f"{current_a}/{current_a + 1}"
        _age_joue = age_de_la_saison(_p, _saison_age)
        credit_age(club_age_records, _p.club, _p.name, _age_joue, _saison_age, getattr(_p, "matchs", 0))
        credit_age(nation_age_records, getattr(_p.nat, "nom", None), _p.name, _age_joue, _saison_age, getattr(_p, "matchs_nat", 0))

    # Distinctions individuelles de la saison (Ballon d'Or, Golden Boy, TOTY,
    # Puskás...) : delta des compteurs avant/après player_saison(), daté.
    player_history.record_awards(players[0])

    # v13.3.0 "Rivalités entre joueurs" : APRÈS record_awards() (les trophées et distinctions de la saison sont datés) -- met à
    # jour les rivalités en cours (duels directs, trophées de chacun, intensité, fin), clôture celles des joueurs qui prennent
    # leur retraite (players[12]) et attribue les nouvelles. Le journal (player_rivalries.recent_changes) alimente le rapport.
    player_rivalry_changements = player_rivalries.evolve_player_rivalries(
      players[0], f"{a}/{a + 1}", players[12], _pr_clubs_hist, _pr_nations_hist)
    if player_rivalry_changements:
      print(f"[Rivalités joueurs {a}/{a + 1}] {len(player_rivalry_changements)} évolution(s) : " + ", ".join(
        f"{c['a']}-{c['b']} ({c['event']})" for c in player_rivalry_changements[:5]) + (" ..." if len(player_rivalry_changements) > 5 else ""))

    # BUGFIX (suite) : player_saison() ne vide que les objets "canoniques"
    # de _real_club_par_nom (cf. players.py). On vide ici en plus TOUS les
    # objets Club réellement rencontrés cette saison (y compris les
    # doublons fusionnés, comme le club_l1/club_pl/... qui a servi de base
    # à d'éventuels autres objets du même nom), pour qu'aucun ne reparte en
    # saison suivante avec un historique non vidé.
    # v12.5.0 : les objets Club des U21 sont vidés eux aussi
    for _c in list(u21_clubs.values()):
      _c.historique = []
    for _c in _all_real_club_objects:
      _c.historique = []
    best_transfert = players[3]
    season_transfers = best_transfert[_transfers_before:]
    top_transfers = sorted(season_transfers, key=lambda t: t[0], reverse=True)[:10]
    best_free_transfert = players[10]
    season_free_transfers = best_free_transfert[_free_transfers_before:]
    top_free_transfers = sorted(season_free_transfers, key=lambda t: t[0], reverse=True)[:10]
    season_injuries = players[6]
    season_bans = players[7]
    club_match_events = players[8]
    # v13.5.4 : records de clubs tirés du détail des matchs (but le plus rapide, plus grosse remontée). Les minutes de but n'existent qu'après
    # player_saison() (compositions) : crédit ICI, à part des autres records (credit_records_club, plus haut, fait avant player_saison).
    # Ne bloque jamais la simulation.
    try:
      import match_sheet as _ms_rec
      _rec_idx = _ms_rec.build_index({"club": club_match_events})
      credit_records_club_detail(club_records, {_n: club_match_events.get(_n) for _n in _real_club_par_nom}, _saison_rec, _rec_idx)
    except Exception as _rec_err:
      print(f"[v13.5.4 records de clubs] détail ignoré : {_rec_err!r}")
    nation_match_events = players[9]
    nation_squads = players[11]
    # v13.5.11 : le crédit des buts les plus rapides (v13.5.5) et des buts les plus lointains est fait plus bas, juste après la construction
    #            de context["domestic_leagues"] (il faut les classements de D1 pour rattacher les matchs « Championnat » à leur championnat)
    season_retirees = players[12]
    top_injuries = sorted(season_injuries, key=lambda inj: inj["duree_matchs"], reverse=True)[:10]
    top_bans = sorted(season_bans, key=lambda s: s["duree_matchs"], reverse=True)[:10]
    spending_by_club = {}
    for t in season_transfers:
      # 10.3.0 : tuples à 5 éléments désormais (motif du départ en 5e position,
      # None pour un tirage aléatoire classique) -- t[:4] reste compatible avec
      # d'éventuels anciens tuples à 4 éléments restaurés depuis un vieux checkpoint.
      valeur, name, new_club, old_club = t[0], t[1], t[2], t[3]
      spending_by_club[new_club] = spending_by_club.get(new_club, 0) + valeur
    top_spenders = sorted(spending_by_club.items(), key=lambda kv: kv[1], reverse=True)[:10]
    # FIX (8.17) : table_special() écarte tout objet dont la clé vaut 0. Or
    # player_saison() remet .note à 0 pour les joueurs Libre / Suspendu (banni)
    # en fin de saison : ils sortaient donc de player_list, et par ricochet
    # (a) n'avaient aucune fiche dans le rapport / le viewer, (b) disparaissaient
    # de la simulation pour toujours (ni réinsertion après le bannissement, ni
    # retraite). On garde ici le même tri par note décroissante, mais SANS rien
    # exclure : les joueurs sans club se retrouvent simplement en fin de liste.
    # Les retraités, eux, ont déjà été déplacés vers `retired` par player_saison().
    player_list = sorted(players[0], key=lambda _p: getattr(_p, "note", 0) or 0, reverse=True)
    season_awards = players[4]
    toty_eleven = players[5]

    # --- Compétitions (club + sélection) réellement remportées cette saison par
    # chaque lauréat de trophée individuel, pour l'affichage dans les fiches
    # détail de trophées ("Trophées remportés cette saison"). On utilise
    # directement `result` / `international_winners`, car les tables de
    # championnats/coupes ne sont réaffectées (club_pl, l1_cup, ...) qu'après
    # cet appel. On couvre TOUS les championnats du LEAGUE_REGISTRY (grands
    # comme petits championnats), pas seulement les 8 grands championnats.
    _leagues_this_season = {}
    _cups_this_season = {}
    for _key, _league_name, _country, _featured in LEAGUE_REGISTRY:
      _label = f"{_league_name} ({_country})"
      _league_result_attr = LEAGUE_CHAMPION_RESULT_ATTR.get(_key)
      if _league_result_attr is not None:
        _leagues_this_season[_label] = getattr(result, _league_result_attr)[0].nom
      _cup_result_attr = NATIONAL_CUP_RESULT_ATTR.get(_key)
      if _cup_result_attr is not None and _key in DOMESTIC_CUP_LABELS:
        _cups_this_season[DOMESTIC_CUP_LABELS[_key]] = getattr(result, _cup_result_attr).nom
      _lcup_result_attr = LEAGUE_CUP_RESULT_ATTR.get(_key)
      if _lcup_result_attr is not None and _key in DOMESTIC_LEAGUE_CUP_LABELS:
        _cups_this_season[DOMESTIC_LEAGUE_CUP_LABELS[_key]] = getattr(result, _lcup_result_attr).nom
    _european_cups_this_season = {
      "Ligue des Champions": result.ucl_winner[0].nom,
      "Ligue Europa": result.uel_winner[0].nom,
      "Ligue Europa Conférence": result.uecl_winner[0].nom,
      "Supercoupe d'Europe (UEFA Super Cup)": result.usc_winner.nom,
    }
    # Supercoupes nationales (Community Shield, Supercopa de España, etc.) :
    # domestic_supercups (dernier élément de `result`) associe chaque pays à
    # (libellé de la supercoupe, nom du club vainqueur).
    _domestic_super_cups_this_season = {
      label: champion for label, champion in (result.domestic_supercups or {}).values()
    }

    def _competition_trophies_for_award(info):
      trophies = []
      club = info.get("club")
      name = info.get("name")
      if club:
        for label, champion in _european_cups_this_season.items():
          if champion == club:
            trophies.append(label)
        for label, champion in _leagues_this_season.items():
          if champion == club:
            trophies.append(label)
        for label, champion in _cups_this_season.items():
          if champion == club:
            trophies.append(label)
        for label, champion in _domestic_super_cups_this_season.items():
          if champion == club:
            trophies.append(label)
      for comp in international_winners or []:
        lineup = comp.get("champion_lineup") or {}
        squad_names = {e.get("name") for e in lineup.get("starting", [])} | {e.get("name") for e in lineup.get("bench", [])}
        if name in squad_names:
          trophies.append(comp.get("label"))
      seen = set()
      unique = []
      for t in trophies:
        if t and t not in seen:
          seen.add(t)
          unique.append(t)
      return unique

    for _award_info in season_awards.values():
      _award_info["trophies_this_season"] = _competition_trophies_for_award(_award_info)

    # Instantané des coachs/sélectionneurs AVANT le mercato (coach_saison()
    # juste en dessous fait déjà partir/arriver des coachs pour la saison
    # SUIVANTE). Une copie superficielle par coach suffit : les attributs que
    # coach_saison() modifie ensuite (.club, .team_type, .age) sont des
    # valeurs immuables réassignées sur l'objet ORIGINAL, donc invisibles
    # depuis cette copie ; on évite ainsi une deepcopy coûteuse (et inutile)
    # des objets Nat partagés référencés par .nat. Sert uniquement à afficher,
    # sur la fiche club/nation de CETTE saison, le coach qui était réellement
    # en poste au moment des faits (ex : celui qui vient de remporter un
    # trophée puis a été remplacé) plutôt que son remplaçant.
    pre_mercato_coach_list = [copy.copy(_c) for _c in players[2]]
    # v12.6.2 : + données U21 de la saison (limogeages / démissions des coachs U21)
    coachs = coach_saison(players[2], result, a, club_list, nation_list=nation_list,
                         international_comps=international_winners,
                         u21_clubs=u21_clubs, u21_summary=(u21_history[-1] if u21_history else None),
                         u21_nation_summary=(u21_nation_history[-1] if u21_nation_history else None),
                         u21_nation_book=u21_nation_book)
    coach_list = table_special(coachs[0], "note")
    club_list = coachs[1]
    # v12.5.0 : chaque U21 qui a des joueurs a un coach (créé ou pris parmi les libres, profil copié sur l'équipe première)
    u21_teams.ensure_clubs(u21_clubs, players[0], club_list)
    u21_teams.ensure_coaches(coach_list, players[0], u21_clubs)
    # 10.4.5 "Mouvements de Groupes" : entrées/sorties/fusions de groupes
    # multi-clubs, d'après le niveau sportif et la situation financière de
    # LA SAISON QUI VIENT DE S'ACHEVER (club_list ci-dessus) -- AVANT le
    # recalcul du rang (juste en dessous), pour que les clubs qui viennent
    # de rejoindre/quitter un groupe soient déjà pris en compte.
    football_group_movements = football_groups.evolve_groups(club_list, f"{a}/{a + 1}")
    # 10.4.4 "Classement des Groupes" : fait évoluer le rang de chaque club
    # au sein de son groupe multi-clubs d'après son niveau sportif de LA
    # SAISON QUI VIENT DE S'ACHEVER (club_list ci-dessus, déjà stabilisée) --
    # avant la construction du rapport (build_domestic_leagues_context plus
    # bas), qui affiche le rang/flagship courant via football_groups.
    football_group_changements = football_groups.recompute_ranks(club_list, f"{a}/{a + 1}")
    # v13.2.0 "Rivalités" : les rivalités SPORTIVES évoluent d'après les confrontations et les transferts de LA SAISON QUI VIENT
    # DE S'ACHEVER (intensité, rang, extinction, naissance) ; les rivalités géographiques ne changent jamais. Le journal des
    # évolutions (rivalries.recent_changes) alimente le rapport.
    rivalry_changements = rivalries.evolve_rivalries(club_list, f"{a}/{a + 1}")
    if rivalry_changements:
      print(f"[Rivalités {a}/{a + 1}] {len(rivalry_changements)} évolution(s) : " + ", ".join(
        f"{c['a']}-{c['b']} ({c['event']})" for c in rivalry_changements[:5]) + (" ..." if len(rivalry_changements) > 5 else ""))
    # 6.0 : trophée d'entraîneur de l'année (score composite) + top 10 des
    # mouvements d'entraîneurs de l'intersaison, pour le rapport HTML.
    coach_award = coachs[2]
    coach_moves = coachs[3]
    coach_sackings = coachs[4]   # 11.1.21
    if coach_award:
      season_awards["coach_of_the_year"] = coach_award
    # refresh_clist (pas set_season_context) : le rapport de LA SAISON QUI
    # VIENT DE S'ACHEVER n'est généré que plus bas (build_domestic_leagues_
    # context) et a encore besoin du registre coaches.LEAGUE_COACHES rempli
    # pendant cette même saison — set_season_context le viderait avant que le
    # rapport ait pu le lire.
    coaches.refresh_clist(coach_list)

    # --- 7.0 "Captain Update" : brassard club + sélection, à l'intersaison,
    # une fois l'effectif de la saison qui vient de s'achever stabilisé (même
    # timing que le recrutement des coachs juste au-dessus). nation_squads
    # (déjà calculé par player_saison, cf. players[11]) fournit la sélection
    # réaliste de chaque nation pour le brassard national.
    captain_moves = captaincy.assign_captains(club_list, player_list, season_label=f"{a}/{a + 1}")
    national_captain_moves = captaincy.assign_national_captains(nation_squads, season_label=f"{a}/{a + 1}", nation_list=nation_list)
    # v13.6.1 : hiérarchie des tireurs de penalty et de coup franc (club, équipes U21 de clubs, sélections A), posée en même temps que le brassard
    set_pieces.assign_clubs(club_list, player_list)
    set_pieces.assign_nations(nation_squads, nation_list=nation_list)
    # v11.7.0 : numéros de maillot. Club d'abord (le capitaine est protégé, un nouvel appelé reprend
    # volontiers son numéro de club), puis sélections (continuité pour les joueurs rappelés d'affilée).
    number_moves = shirt_numbers.assign_club_numbers(club_list, player_list, season_label=f"{a}/{a + 1}")
    number_moves += shirt_numbers.assign_national_numbers(nation_squads, season_label=f"{a}/{a + 1}", player_list=player_list)
    # v11.7.0 : recopie poste / nat. / numéro dans les compositions réelles des matchs (affichage des vraies finales)
    shirt_numbers.annotate_match_lineups(club_match_events, nation_match_events, player_list, nation_squads)

    # --- Top 10 des départs à la retraite de la saison (classés par Prime,
    # cf. build_season_context) : pour chaque joueur devenu coach (marqué par
    # player_saison via .became_coach), on cherche son club dans coach_list
    # (déjà mis à jour par coach_saison ci-dessus, donc un coach fraîchement
    # reconverti a pu être embauché dès cette même transition de saison). Le
    # rapprochement se fait par nom, seul identifiant partagé entre le joueur
    # retraité et l'objet Coach créé pour lui (cf. players.py::player_saison).
    _coach_by_name = {}
    for _c in coach_list:
      _coach_by_name.setdefault(_c.name, _c)
    # tri sans filtre : table_special() écarte les pval == 0 (joueur jamais transféré)
    top_retirees_players = sorted(season_retirees, key=lambda _x: _x.pval, reverse=True)[:10]
    top_retirees = []
    for _p in top_retirees_players:
      _became_coach = bool(getattr(_p, "became_coach", False))
      _coach_obj = _coach_by_name.get(_p.name) if _became_coach else None
      _coach_club = _coach_obj.club if (_coach_obj and _coach_obj.club not in (None, "Libre")) else None
      _career_matchs = sum((h.get("matchs_joues") or 0) for h in (_p.season_history or []))
      # 9.11 : total_individual_awards() inclut toutes les distinctions
      # (Ballon d'Or..., meilleur buteur/passeur, MVP et équipe type de
      # compétition) — l'ancien calcul à la main oubliait ces 3 dernières.
      _career_awards = player_history.total_individual_awards(_p)
      top_retirees.append({
        "name": _p.name,
        "post": _p.post.nom,
        "nat": _p.nat.gent,
        "last_club": getattr(_p, "last_club", None) or _p.club,
        "pval": _p.pval,
        "pclub": _p.pclub,
        "page": _p.page,
        "age": _p.age,
        "trophies": _p.get_trophies(),
        "individual_awards": _career_awards,
        # FIX (demande utilisateur) : total carrière fusionnant club (sbut)
        # ET sélection nationale (sbut_nat), comme _player_career_stats_html
        # dans report_generator.py — sinon un joueur auteur de nombreux buts
        # en sélection se retrouvait avec un total carrière tronqué sur cette
        # liste "Top 10 départs à la retraite".
        "buts": _p.sbut + getattr(_p, "sbut_nat", 0),
        "passes": _p.sdpas + getattr(_p, "sdpas_nat", 0),
        "matchs": _career_matchs,
        "became_coach": _became_coach,
        "coach_club": _coach_club,
      })

    # FIX : table_special() écartait les retraités à pval == 0 (jamais transférés) et
    # les faisait donc disparaître définitivement de la liste des retraités.
    retired = sorted(players[1], key=lambda _x: _x.pval, reverse=True)
    a = a + 1
    b = b + 1
    ucl_winner = result.ucl_winner
    uel_winner = result.uel_winner
    uecl_winner = result.uecl_winner
    usc_winner = result.usc_winner
    usc_finalist = result.usc_finalist
    domestic_supercups = result.domestic_supercups
    club_buyouts = result.club_buyouts

    club_sa = result.club_sa
    promu_sa = result.promu_sa
    club_sa2 = result.club_sa2
    promu_sa2 = result.promu_sa2
    club_sa3 = result.club_sa3
    sa_cup = result.sa_cup

    club_bl = result.club_bl
    promu_bl = result.promu_bl
    club_bl2 = result.club_bl2
    promu_bl2 = result.promu_bl2
    club_bl3 = result.club_bl3
    bl_cup = result.bl_cup

    club_pl = result.club_pl
    promu_pl = result.promu_pl
    club_pl2 = result.club_pl2
    promu_pl2 = result.promu_pl2
    club_pl3 = result.club_pl3
    pl_cup = result.pl_cup
    pl_lcup = result.pl_lcup

    club_l1 = result.club_l1
    promu_l1 = result.promu_l1
    club_l12 = result.club_l12
    promu_l12 = result.promu_l12
    club_l13 = result.club_l13
    l1_cup = result.l1_cup

    club_liga = result.club_liga
    promu_liga = result.promu_liga
    club_liga2 = result.club_liga2
    promu_liga2 = result.promu_liga2
    club_liga3 = result.club_liga3
    liga_cup = result.liga_cup

    club_jpl = result.club_jpl
    promu_jpl = result.promu_jpl
    club_jpl2 = result.club_jpl2
    club_jpl3 = result.club_jpl3
    promu_jpl2 = result.promu_jpl2
    jpl_cup = result.jpl_cup

    club_fl = result.club_fl
    promu_fl = result.promu_fl
    club_fl2 = result.club_fl2
    fl_cup = result.fl_cup

    club_sl = result.club_sl
    promu_sl = result.promu_sl
    club_sl2 = result.club_sl2
    sl_cup = result.sl_cup

    club_slg = result.club_slg
    promu_slg = result.promu_slg
    club_slg2 = result.club_slg2
    slg_cup = result.slg_cup

    club_lp = result.club_lp
    promu_lp = result.promu_lp
    club_lp2 = result.club_lp2
    club_lp3 = result.club_lp3
    promu_lp2 = result.promu_lp2
    lp_cup = result.lp_cup
    lp_lcup = result.lp_lcup

    club_er = result.club_er
    promu_er = result.promu_er
    club_er2 = result.club_er2
    er_cup = result.er_cup

    club_plis = result.club_plis
    promu_plis = result.promu_plis
    club_plis2 = result.club_plis2
    plis_cup = result.plis_cup
    plis_lcup = result.plis_lcup

    club_sld = result.club_sld
    promu_sld = result.promu_sld
    club_sld2 = result.club_sld2
    sld_cup = result.sld_cup

    club_en = result.club_en
    promu_en = result.promu_en
    club_en2 = result.club_en2
    # v11.10.0 : 2. divisjon (3e division norvégienne)
    club_en3 = result.club_en3
    promu_en2 = result.promu_en2
    # CampoBet 2. Division (3e division danoise)
    club_sld3 = result.club_sld3
    promu_sld2 = result.promu_sld2
    en_cup = result.en_cup

    club_ek = result.club_ek
    promu_ek = result.promu_ek
    club_ek2 = result.club_ek2
    ek_cup = result.ek_cup

    club_ps = result.club_ps
    promu_ps = result.promu_ps
    club_ps2 = result.club_ps2
    ps_cup = result.ps_cup
    ps_lcup = result.ps_lcup

    club_hnl = result.club_hnl
    promu_hnl = result.promu_hnl
    club_hnl2 = result.club_hnl2
    club_hnl3 = result.club_hnl3
    promu_hnl2 = result.promu_hnl2
    hnl_cup = result.hnl_cup

    club_az = result.club_az
    promu_az = result.promu_az
    club_az2 = result.club_az2
    az_cup = result.az_cup

    club_cssl = result.club_cssl
    promu_cssl = result.promu_cssl
    club_cssl2 = result.club_cssl2
    club_cssl3 = result.club_cssl3
    promu_cssl2 = result.promu_cssl2
    cssl_cup = result.cssl_cup

    club_nl = result.club_nl
    promu_nl = result.promu_nl
    club_nl2 = result.club_nl2
    nl_cup = result.nl_cup

    club_ba = result.club_ba
    promu_ba = result.promu_ba
    club_ba2 = result.club_ba2
    # v12.16.0 : Regionalliga autrichienne (3e division)
    club_ba3 = result.club_ba3
    promu_ba2 = result.promu_ba2
    ba3_regions = result.ba3_regions
    ba_cup = result.ba_cup

    club_otp = result.club_otp
    promu_otp = result.promu_otp
    club_otp2 = result.club_otp2
    otp_cup = result.otp_cup

    club_plb = result.club_plb
    promu_plb = result.promu_plb
    club_plb2 = result.club_plb2
    plb_cup = result.plb_cup

    club_ru = result.club_ru
    promu_ru = result.promu_ru
    club_ru2 = result.club_ru2
    ru_cup = result.ru_cup
    ru_lcup = result.ru_lcup

    club_plu = result.club_plu
    promu_plu = result.promu_plu
    club_plu2 = result.club_plu2
    plu_cup = result.plu_cup

    club_slv = result.club_slv
    promu_slv = result.promu_slv
    club_slv2 = result.club_slv2
    slv_cup = result.slv_cup

    club_fin = result.club_fin
    promu_fin = result.promu_fin
    club_fin2 = result.club_fin2
    fin_cup = result.fin_cup
    fin_lcup = result.fin_lcup

    club_cl = result.club_cl
    promu_cl = result.promu_cl
    club_cl2 = result.club_cl2
    cl_cup = result.cl_cup

    club_slr = result.club_slr
    promu_slr = result.promu_slr
    club_slr2 = result.club_slr2
    slr_cup = result.slr_cup

    club_kaz = result.club_kaz
    promu_kaz = result.promu_kaz
    club_kaz2 = result.club_kaz2
    kaz_cup = result.kaz_cup

    club_kos = result.club_kos
    promu_kos = result.promu_kos
    club_kos2 = result.club_kos2
    kos_cup = result.kos_cup

    club_ilf = result.club_ilf
    promu_ilf = result.promu_ilf
    club_ilf2 = result.club_ilf2
    ilf_cup = result.ilf_cup

    club_boh = result.club_boh
    promu_boh = result.promu_boh
    club_boh2 = result.club_boh2
    boh_cup = result.boh_cup

    club_arm = result.club_arm
    promu_arm = result.promu_arm
    club_arm2 = result.club_arm2
    arm_cup = result.arm_cup

    club_bgl = result.club_bgl
    bgl_cup = result.bgl_cup

    club_lux = result.club_lux
    promu_lux = result.promu_lux
    club_lux2 = result.club_lux2
    lux_cup = result.lux_cup

    club_mol = result.club_mol
    promu_mol = result.promu_mol
    club_mol2 = result.club_mol2
    mol_cup = result.mol_cup

    club_all = result.club_all
    promu_all = result.promu_all
    club_all2 = result.club_all2
    all_cup = result.all_cup

    club_vl = result.club_vl
    promu_vl = result.promu_vl
    club_vl2 = result.club_vl2
    vl_cup = result.vl_cup

    club_bel = result.club_bel
    promu_bel = result.promu_bel
    club_bel2 = result.club_bel2
    bel_cup = result.bel_cup

    club_and = result.club_and
    and_cup = result.and_cup

    club_let = result.club_let
    promu_let = result.promu_let
    club_let2 = result.club_let2
    let_cup = result.let_cup

    club_pdi = result.club_pdi
    promu_pdi = result.promu_pdi
    club_pdi2 = result.club_pdi2
    pdi_cup = result.pdi_cup

    club_mal = result.club_mal
    promu_mal = result.promu_mal
    club_mal2 = result.club_mal2
    mal_cup = result.mal_cup

    club_mcd = result.club_mcd
    promu_mcd = result.promu_mcd
    club_mcd2 = result.club_mcd2
    mcd_cup = result.mcd_cup

    club_sls = result.club_sls
    promu_sls = result.promu_sls
    club_sls2 = result.club_sls2
    sls_cup = result.sls_cup

    club_mont = result.club_mont
    promu_mont = result.promu_mont
    club_mont2 = result.club_mont2
    mont_cup = result.mont_cup

    club_geo = result.club_geo
    promu_geo = result.promu_geo
    club_geo2 = result.club_geo2
    geo_cup = result.geo_cup

    club_irn = result.club_irn
    promu_irn = result.promu_irn
    club_irn2 = result.club_irn2
    irn_cup = result.irn_cup

    club_lun = result.club_lun
    promu_lun = result.promu_lun
    club_lun2 = result.club_lun2
    lun_cup = result.lun_cup

    club_cp = result.club_cp
    promu_cp = result.promu_cp
    club_cp2 = result.club_cp2
    cp_cup = result.cp_cup

    club_sama = result.club_sama
    sama_cup = result.sama_cup

    club_nlg = result.club_nlg
    nlg_cup = result.nlg_cup

    club_est = result.club_est
    promu_est = result.promu_est
    club_est2 = result.club_est2
    est_cup = result.est_cup

    print("Top 10 Classement FIFA des Nations :")
    for k in range(10):
      print(f"{k+1}- {nation_list[k].nom} ({nation_list[k].nv})")
    print("---")
    print("Top 10 Classement UEFA des Clubs :")
    club_list = list_from_list([club_sa, club_sa2, club_bl, club_bl2, club_pl, club_pl2, club_l1, club_l12, club_liga, club_liga2, club_jpl, club_jpl2, club_fl, club_fl2, club_sl, club_sl2, club_slg, club_slg2, 
                  club_lp, club_lp2, club_er, club_er2, club_plis, club_plis2, club_sld, club_sld2, club_en, club_en2, club_ek, club_ek2, club_ps, club_ps2, club_hnl, club_hnl2, club_az, club_az2, 
                  club_cssl, club_cssl2, club_nl, club_nl2, club_ba, club_ba2, club_otp, club_otp2, club_plb, club_plb2, club_ru, club_ru2, club_plu, club_plu2, club_slv, club_slv2, club_fin, 
                  club_fin2, club_cl, club_cl2, club_slr, club_slr2, club_kaz, club_kaz2, club_kos, club_kos2, club_ilf, club_ilf2, club_boh, club_boh2, club_arm, club_arm2, club_bgl, club_lux, 
                  club_lux2, club_mol, club_mol2, club_all, club_all2, club_vl, club_vl2, club_bel, club_bel2, club_and, club_let, club_let2, club_pdi, club_pdi2, club_mal, club_mal2, club_mcd, 
                  club_mcd2, club_sls, club_sls2, club_mont, club_mont2, club_geo, club_geo2, club_irn, club_irn2, club_lun, club_lun2, club_cp, club_cp2, club_sama, club_nlg, club_est, club_est2, 
                  club_sa3, club_bl3, club_pl3, club_l13, club_liga3, club_jpl3, club_lp3, club_hnl3, club_cssl3, club_en3, club_sld3, club_ba3])  # v11.10.0 : + club_en3 ; + club_sld3 (CampoBet 2. Division) ; v12.16.0 : + club_ba3 (Regionalliga)
    club_list = table_special(club_list, "nv")
    # v13.0.0 : le classement UEFA n'est plus la note de niveau : tri par valeur UEFA (5 saisons), la note de niveau reste affichée à côté
    for k, _uc in enumerate(uefa_coef.ranking(club_list)[:10]):
      print(f"{k+1}- {_uc.nom} ({_uc.uefa:.0f} pts UEFA, niveau {_uc.nv})")
    print("________________________________________________________________________________________")

  _season_label_buyouts = f"{current_a}/{current_b}"
  for _b in club_buyouts:
    club_buyout_history.setdefault(_b["club"], []).append({"season": _season_label_buyouts, "marque": _b["marque"]})

  _season_folder_name = f"Saison {str(current_a)[-2:]}-{str(current_b)[-2:]}"
  _season_dir = os.path.join(REPORTS_DIR, _season_folder_name)
  _next_season_folder_name = f"Saison {str(current_a + 1)[-2:]}-{str(current_b + 1)[-2:]}"
  _next_season_href = f"../{_next_season_folder_name}/saison_{current_a + 1}_{current_b + 1}.html"
  _context = build_season_context(current_a, current_b, history, season_awards, toty_eleven, international_winners, top_transfers, top_injuries, top_bans, top_spenders, usc_winner, usc_finalist, top_free_transfers, top_retirees, usc_detail=getattr(result, "usc_detail", None), national_stages=national_stages)  # v11.6.2 ; v11.6.4
  _context["domestic_leagues"] = build_domestic_leagues_context(player_list, domestic_supercups, _champ_awards)
  # v13.5.11 : buts les plus rapides (ex-v13.5.5, déplacé ici) et buts les plus lointains de la saison -> registres (club, sélection A,
  # sélection U21, compétition / championnat). Même fiche de match que celle affichée (mêmes minutes, mêmes distances). Les matchs
  # « Championnat » sont rattachés à leur championnat de D1 grâce aux classements de la saison. Ne bloque jamais la simulation.
  try:
    import match_sheet as _ms_fast
    _fast_idx = _ms_fast.build_index({"club": club_match_events, "nation": nation_match_events,
                                      "u21": fast_goals.u21_events_from_summary(_u21n_summary)})
    _goal_comp_resolver = far_goals.league_resolver(competition_history._champ_team_map(_context), competition_history.COMP_BY_KEY)
  except Exception as _fast_err:
    _fast_idx, _goal_comp_resolver = None, None
    print(f"[v13.5.11 registres de buts] index des matchs ignoré : {_fast_err!r}")
  try:
    _fast_new = fast_goals.credit_season(
      {"club": club_fast_goals, "nation": nation_fast_goals, "u21": u21_fast_goals, "competition": competition_fast_goals},
      _fast_idx, _saison_rec, real_clubs=set(_real_club_par_nom), comp_resolver=_goal_comp_resolver)   # v13.5.11 : + comp_resolver
    _fast_battus = [r for r in _fast_new if r.get("ancien")]
    print(f"[v13.5.5 buts les plus rapides {_saison_rec}] {len(_fast_new)} record(s) établi(s) ou battu(s) dont {len(_fast_battus)} record(s) battu(s)"
          + (" : " + ", ".join(f"{r['nom']} {r['joueur']} {r['minute']}'" for r in _fast_battus[:5]) if _fast_battus else ""))
  except Exception as _fast_err:
    print(f"[v13.5.5 buts les plus rapides] ignoré : {_fast_err!r}")
  try:
    _far_new = far_goals.credit_season(
      {"club": club_far_goals, "nation": nation_far_goals, "u21": u21_far_goals, "competition": competition_far_goals},
      _fast_idx, _saison_rec, real_clubs=set(_real_club_par_nom), comp_resolver=_goal_comp_resolver)
    _far_battus = [r for r in _far_new if r.get("ancien")]
    print(f"[v13.5.11 buts les plus lointains {_saison_rec}] {len(_far_new)} record(s) établi(s) ou battu(s) dont {len(_far_battus)} record(s) battu(s)"
          + (" : " + ", ".join(f"{r['nom']} {r['joueur']} {r['distance']} m" for r in _far_battus[:5]) if _far_battus else ""))
  except Exception as _far_err:
    print(f"[v13.5.11 buts les plus lointains] ignoré : {_far_err!r}")
  _context["coach_moves"] = coach_moves
  _context["coach_sackings"] = coach_sackings   # 11.1.21 : limogeages + raison (onglet Négatif)
  _context["coach_list"] = coach_list
  # 7.0 "Captain Update" : mouvements de capitanat (club + sélection) de
  # l'intersaison, pour le rapport HTML (même esprit que coach_moves).
  _context["captain_moves"] = captain_moves
  _context["national_captain_moves"] = national_captain_moves
  # Coachs/sélectionneurs tels qu'en poste à la fin de CETTE saison, avant le
  # mercato qui vient d'avoir lieu juste au-dessus (cf. pre_mercato_coach_list) :
  # utilisé par report_generator pour afficher, sur la fiche club/nation de
  # cette saison, le bon entraîneur (voir generate_report(coach_list_pre_mercato=...)).
  _context["coach_list_pre_mercato"] = pre_mercato_coach_list
  _context["club_buyout_history"] = club_buyout_history
  _context["club_match_events"] = club_match_events
  # v13.5.0 : séances de tirs au but de la saison (par match_id) -> fiche de match (cf. match_sheet.py)
  _context["match_shootouts"] = pop_shootouts()
  _context["match_xg"] = pop_match_xg()   # v13.5.0
  _context["match_cond"] = pop_match_cond()   # v13.5.3 : affluence / météo
  # v13.5.0 : contrôle de cohérence des fiches de match (avertissements seulement, ne bloque jamais la simulation)
  try:
    import match_sheet as _ms_check
    _ms_idx = _ms_check.build_index({"club": club_match_events, "nation": nation_match_events}, _context["match_shootouts"], _context["match_xg"])
    _ms_pb = _ms_check.verify(_ms_idx, limit=10)
    if _ms_pb:
      print(f"[v13.5.0 contrôle matchs] {len(_ms_pb)}+ anomalie(s) : " + " | ".join(_ms_pb[:5]))
  except Exception as _ms_err:
    print(f"[v13.5.0 contrôle matchs] ignoré : {_ms_err!r}")
  _context["nation_match_events"] = nation_match_events
  # v13.8.0 : historique des mandats des coachs et sélectionneurs (cf. coach_tenures.py), avec raison de départ
  coach_tenures.update(coach_list, f"{current_a}/{current_b}", club_match_events, nation_match_events, coach_sackings)
  # v13.8.0 : formation alignée + tactique / style du coach en poste, ajoutés à chaque match (cf. match_extras.py)
  match_extras.annotate(club_match_events, nation_match_events, pre_mercato_coach_list)
  _context["nation_squads"] = nation_squads
  # Objets Nation vivants (palmarès carrière déjà accumulé sur nation.wc/
  # .euro/.can/... au fil des saisons, cf. match.py::Nation) — exposés pour
  # que la fiche nation du rapport (report_generator.py::_nation_page_html)
  # puisse afficher le même genre de palmarès qu'une fiche club, sans
  # dupliquer ce décompte dans une structure séparée.
  _context["nation_list"] = nation_list
  # 7.2 "Captain Update" : registres Top 5 Buteurs all-time (cf. plus haut),
  # exposés au rapport pour l'affichage sur les fiches club/nation/joueur.
  _context["club_top_scorers"] = club_top_scorers
  _context["nation_top_scorers"] = nation_top_scorers
  # Idem pour les registres Top 5 Passeurs et Top 5 Matchs joués (cf. plus
  # haut, juste après l'appel à player_saison()).
  _context["club_top_passers"] = club_top_passers
  _context["nation_top_passers"] = nation_top_passers
  _context["club_top_matchs"] = club_top_matchs
  _context["nation_top_matchs"] = nation_top_matchs
  _context["club_top_captains"] = club_top_captains
  _context["nation_top_captains"] = nation_top_captains
  _context["club_top_trophies"] = club_top_trophies
  _context["nation_top_trophies"] = nation_top_trophies
  _context["club_age_records"] = club_age_records
  _context["club_records"] = club_records
  # v13.8.0 : fiche bilan de chaque club pour la saison (cf. club_season_summary.py)
  _context["club_season_summary"] = club_season_summary.build(club_match_events, _context["domestic_leagues"], player_list, f"{current_a}/{current_b}")
  # v13.5.5 : registres des buts les plus rapides (fiches club / nation / U21 / compétition et badge sur la fiche joueur)
  _context["club_fast_goals"] = club_fast_goals
  _context["nation_fast_goals"] = nation_fast_goals
  _context["u21_fast_goals"] = u21_fast_goals
  _context["competition_fast_goals"] = competition_fast_goals
  # v13.5.11 : registres des buts les plus lointains (fiches club / nation / U21 / compétition / joueur, résumé de saison, badges de match)
  _context["club_far_goals"] = club_far_goals
  _context["nation_far_goals"] = nation_far_goals
  _context["u21_far_goals"] = u21_far_goals
  _context["competition_far_goals"] = competition_far_goals
  _context["nation_age_records"] = nation_age_records
  # Objets Club vivants de la saison (déjà triés par niveau UEFA décroissant,
  # cf. table_special ci-dessus) — exposés pour que la page d'index "Tous les
  # clubs" du rapport (report_generator.py::_clubs_index_html) puisse lister
  # chaque club avec sa valeur totale (somme des valeurs de son effectif) et
  # son niveau UEFA, sur le même principe que la page "Tous les joueurs".
  _context["club_list"] = club_list
  # v13.0.0 : registre du classement UEFA (valeur, coefficients et historique de chaque club) -> onglet « Évolution » de la fiche club
  _context["club_uefa"] = club_uefa
  # Système d'Économie des Clubs (10.1) : soldes actuels + historique des
  # mouvements par saison, pour l'affichage dans la fiche club et la page
  # dédiée "finances/<slug>.html" (cf. report_generator.py::_club_page_html
  # et _finances_page_html). economy.py ne garde qu'une référence vers ces
  # deux dicts (via set_context), donc les exposer ici ne fait aucune copie :
  # ce sont bien les données réellement à jour de fin de saison.
  _context["club_funds"] = club_funds
  _context["club_funds_history"] = club_funds_history
  _context["reserve_team_history"] = reserve_team_history
  # v12.9.0 : notes de centre de formation (onglet « Autres équipes » du club) -- état de CETTE saison (checkpoint)
  _context["club_academy"] = club_academy
  _context["u21_competitions"] = _u21_labels_context   # v12.5.0 : {nom U21: [compétitions de la saison]}
  _context["u21_history"] = u21_history   # v12.5.0
  # v13.4.0 : calendrier de la saison (date de chaque match, trêves, tournois) -- cf. calendar_season.py ; lu par report_generator._calendar_of
  try:
    import calendar_season
    _cal_events_u21 = {}
    for _summ in (u21_nation_history[-1:] if u21_nation_history else []):
      for _c in _summ.get("competitions") or []:
        for _nat, _ms in (_c.get("match_events") or {}).items():
          _cal_events_u21.setdefault(f"{_nat} U21", []).extend(_ms or [])
    _context["match_calendar"] = calendar_season.build_calendar(current_a, club_match_events, nation_match_events, _cal_events_u21)
    # v13.5.15 : date de chaque match de blessure / de carton / manqué (historiques Négatif des joueurs) d'après ce calendrier
    import match_negatif
    match_negatif.stamp_dates(list(player_list) + list(season_retirees or []), f"{current_a}/{current_b}", _context["match_calendar"], calendar_season.date_of)
  except Exception as _cal_err:   # le calendrier ne doit jamais bloquer une saison : _calendar_of le recalculera au besoin
    print(f"[calendrier] non calculé : {_cal_err}")
  _context["u21_nation_history"] = u21_nation_history   # v12.6.0 : compétitions de sélections U21 (une entrée par saison)
  _context["u21_nation_book"] = u21_nation_book   # v12.6.0 : records des sélections U21 par nation
  _context["loan_history"] = loan_history   # v12.3.0
  _report_path = None
  if WRITE_HTML_REPORTS:
    _report_path = generate_report(
      _context,
      os.path.join(_season_dir, f"saison_{current_a}_{current_b}.html"),
      history=history,
      next_season_href=_next_season_href,
      player_list=player_list,
      coach_list=coach_list,
      coach_list_pre_mercato=pre_mercato_coach_list,
      winners=winners,
      retired_players=top_retirees_players,
      former_players=retired,
    )
  history.append(_context)
  # v13.8.0 : numérote les joueurs / coachs / clubs encore sans identifiant stable (anciens checkpoints, objets créés à la volée)
  _nb_uid = identifiers.assign_all(
    list(player_list) + list(retired) + list(season_retirees or []),
    list(coach_list),
    list(club_list) + list(u21_clubs.values()),
  )
  if _nb_uid:
    print(f"[identifiants] {_nb_uid} nouvel(s) identifiant(s) attribué(s).")
  save_checkpoint(globals(), current_a, workdir=".")

  print(f"=== Saison {current_a}/{current_b} terminée ===")
  print(f"Vainqueur Champions League : {_context['ucl'][0]} (finaliste : {_context['ucl'][1]})")
  print(f"1er au classement UEFA clubs : {_context['top_clubs'][0]['name']}")
  print(f"1ère nation FIFA : {_context['top_nations'][0]['name']}")
  if _report_path:
    print(f"Rapport détaillé : {os.path.abspath(_report_path)}")
  else:
    print("Pour consulter la saison : python viewer.py --latest  (pages générées à la demande)")
  print(f"(journal complet de la simulation : {os.path.abspath(_log_path)})")

  if WORKER_MODE:
    _pf_event("DONE", current_a)
    continue

  _choice = ask_menu()
  if _choice == "A":
    _want_export = input("Exporter les fichiers de records finaux (save1/*.txt) ? [o/N] > ").strip().lower()
    if _want_export == "o":
      export_final_records()
    print("Simulation arrêtée. Tu peux relancer ce script plus tard : il reprendra")
    print("automatiquement sur la copie de travail et les checkpoints existants.")
    break
  elif _choice == "R":
    _target = ask_which_checkpoint()
    if _target is not None:
      _snap = load_checkpoint(_target, workdir=".")
      restore_state(globals(), _snap)
      # Un checkpoint créé avant la correction du cumul but/passes en sélection
      # contient des sbut_nat/sdpas_nat écrasés : on les reconstruit depuis
      # season_history (sans danger sur un checkpoint déjà sain, cf.
      # players.py::repair_national_career_totals).
      _nb_repares = repair_national_career_totals(list(player_list) + list(retired))
      if _nb_repares:
        print(f"Cumul buts/passes en sélection reconstruit pour {_nb_repares} joueur(s).")
      delete_checkpoints_after(_target, workdir=".")
      print(f"Retour effectué à la fin de la saison {_target}. Reprise à partir de là.")
  # si _choice == "C" : on continue simplement la boucle