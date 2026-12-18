# -*- coding: utf-8 -*-
"""
u21_market.py -- Ventes et prêts de joueurs VERS les équipes U21 (v12.5.0).

Un joueur n'a pas besoin de monter en équipe première pour progresser : une U21 peut

  1. ACHETER un jeune d'un autre club (transfert payant à prix réduit, SALE_DISCOUNT x valeur, payé sur le compte de
     l'équipe première de l'U21 -- une U21 n'a pas de budget propre) ;
  2. se faire PRÊTER un jeune d'un autre club (prêt d'une saison, sans option d'achat ; le joueur revient chez son
     propriétaire au début du mercato suivant, cf. loans.recall_all) ;
  3. SIGNER un jeune libre (agent libre de 21 ans ou moins).

Vendeurs / prêteurs : un joueur de MARKET_MAX_AGE ans ou moins que son coach n'utilise guère (statut Réserve ou Rotation), à un poste où
son club reste au-dessus de son effectif minimum. Acheteur : une U21 qui a de la place (U21_MAX_SQUAD) et dont la tactique
joue le poste du joueur ; le joueur doit être au niveau de l'effectif U21 à ce poste. Les U21 d'un même pays sont
privilégiées. Pas de transfert entre un club et sa propre U21 (garde de u21_teams) : ce cas relève de run_pairs().

Tout est tracé : player.transfer_history (ventes / signatures), player.loan_history + loan_history global (prêts) -- les
mêmes structures que le reste du moteur, donc les onglets Transferts / Prêts affichent ces mouvements sans changement.
"""

import random

import contracts
import economy
import loans
import match
import playing_time
import reserve_teams
import squad_cap
import u21_teams
from match import club_tactic_slots, min_squad_depth

# v12.5.0
ENABLED = True
MARKET_MAX_AGE = 23          # âge max d'un joueur vendu/prêté en U21 (= u21_teams.U21_MAX_RECRUIT_AGE)
FREE_MAX_AGE = 21            # âge max d'un agent libre signé par une U21
MAX_IN_PER_U21 = 3           # arrivées max par U21 et par mercato
MAX_OUT_PER_CLUB = 2         # départs max par club vendeur/prêteur et par mercato
LOAN_SHARE = 0.60            # part des mouvements réalisés en prêt (le reste : ventes)
SALE_DISCOUNT = 0.60         # prix de vente = valeur x 0.60
SAME_COUNTRY_BIAS = 0.70     # probabilité de ne chercher d'abord que dans le même pays
LEVEL_RATIO_MIN = 0.80       # le joueur doit valoir au moins 80 % de la valeur moyenne de l'U21 à son poste
_NON_CLUBS = ("Libre", "Retraite", "Suspendu")


def _eligible_seller(p, season_label):
    if p.club in _NON_CLUBS or u21_teams.is_u21(p.club) or reserve_teams.is_reserve(p.club):
        return False
    if p.age > MARKET_MAX_AGE or loans.is_on_loan(p) or loans.is_option_locked(p):
        return False
    if getattr(p, "captain_role", None) or getattr(p, "injured_months", 0) >= loans.LONG_INJURY_MONTHS:
        return False
    if getattr(p, "_national_filler", False) or getattr(p, "suspension", 0) > 0:
        return False
    if loans._moved_this_mercato(p, season_label):
        return False
    # v12.5.0 : « Réserve » étant très rare (plafonds de Remplaçants/Rotation par poste), les joueurs en Rotation comptent aussi
    return getattr(p, "club_status", None) in (playing_time.RESERVE, playing_time.ROTATION)


def _post_counts(plist):
    counts, values = {}, {}
    for p in plist:
        if p.club not in _NON_CLUBS:
            counts[(p.club, p.post.abrv)] = counts.get((p.club, p.post.abrv), 0) + 1
            values.setdefault((p.club, p.post.abrv), []).append(p.valeur)
    return counts, values


def _wants(u21, post, counts, values, incoming, player):
    """L'U21 veut-elle ce joueur ? place, poste joué par sa tactique, niveau suffisant."""
    if incoming.get(u21, 0) >= MAX_IN_PER_U21 or squad_cap.is_full(u21):
        return False
    if squad_cap.count(u21) >= u21_teams.U21_MAX_SQUAD:
        return False
    slots = club_tactic_slots(u21)
    if slots and slots.get(post, 0) <= 0:
        return False
    vals = values.get((u21, post), [])
    if vals and player.valeur < LEVEL_RATIO_MIN * (sum(vals) / len(vals)):
        return False
    return True


def _record_transfer(p, de, vers, montant, commission, type_label, motif, coach, season_label):
    if getattr(p, "transfer_history", None) is None:
        p.transfer_history = []
    p.transfer_history.append({
        "saison": season_label, "de": de, "vers": vers, "montant": montant, "commission": commission,
        "valeur": p.valeur, "coach": coach, "type": type_label, "age": p.age, "motif": motif,
    })


def run(plist, club_list, season_label, loan_history, u21_clubs):
    """À appeler après loans.run() (fin de mercato). Renvoie {"prets": n, "ventes": n, "libres": n}."""
    out = {"prets": 0, "ventes": 0, "libres": 0}
    if not ENABLED or not u21_clubs:
        return out
    counts, values = _post_counts(plist)
    incoming, outgoing = {}, {}
    u21_names = [n for n in u21_clubs if squad_cap.count(n) > 0]
    random.shuffle(u21_names)
    by_name_coach = {n: getattr(c, "coach", None) for n, c in u21_clubs.items()}

    # --- agents libres jeunes -> U21 -----------------------------------------------------------------------------
    libres = [p for p in plist if p.club == "Libre" and p.age <= FREE_MAX_AGE and not getattr(p, "_national_filler", False)]
    random.shuffle(libres)
    for p in libres:
        dests = [u for u in u21_names if _wants(u, p.post.abrv, counts, values, incoming, p)
                 and not match.transfer_blocked("Libre", u, p)]
        if not dests:
            continue
        same = [u for u in dests if u21_teams.country_of(u) == getattr(p.nat, "nom", None)]
        u = random.choice(same or dests)
        _record_transfer(p, "Libre", u, 0, 0, "Signature libre (U21)", None, by_name_coach.get(u), season_label)
        squad_cap.on_move("Libre", u)
        p.pc.append(u)
        p.club = u
        contracts.on_arrival(p)
        incoming[u] = incoming.get(u, 0) + 1
        values.setdefault((u, p.post.abrv), []).append(p.valeur)
        out["libres"] += 1
        print(f"{p.name} ({p.age} ans, {p.post.abrv}) signe libre à {u}")
        print("↓↓↓")

    # --- joueurs inutilisés d'autres clubs -> U21 (vente ou prêt) -------------------------------------------------
    sellers = [p for p in plist if _eligible_seller(p, season_label)]
    random.shuffle(sellers)
    for p in sellers:
        cname, post = p.club, p.post.abrv
        if outgoing.get(cname, 0) >= MAX_OUT_PER_CLUB:
            continue
        if counts.get((cname, post), 0) <= min_squad_depth(cname, post):
            continue
        dests = [u for u in u21_names if _wants(u, post, counts, values, incoming, p)
                 and u21_teams.parent_of(u) != cname and not match.transfer_blocked(cname, u, p)
                 and not reserve_teams.same_family(cname, u21_teams.parent_of(u))]
        if not dests:
            continue
        pays_vendeur = u21_teams.club_country(cname)
        same = [u for u in dests if pays_vendeur and u21_teams.country_of(u) == pays_vendeur]
        pool = same if (same and random.random() < SAME_COUNTRY_BIAS) else dests
        u = random.choice(pool)
        coach = by_name_coach.get(u)
        loan = random.random() < LOAN_SHARE
        prix = round(p.valeur * SALE_DISCOUNT, 2)
        if not loan:
            commission = economy.commission_for(prix)
            if p.valeur <= 0 or not economy.try_transfer(u, cname, prix, p.name):
                loan = True   # fonds insuffisants : le joueur est prêté à la place
            else:
                _record_transfer(p, cname, u, prix, commission, "Transfert payant (U21)", "vente_u21", coach, season_label)
                squad_cap.on_move(cname, u)
                p.pc.append(u)
                p.club = u
                contracts.on_arrival(p)
                out["ventes"] += 1
                print(f"{p.name} ({p.age} ans, {post}) est vendu par {cname} à {u} pour {prix} Millions d'Euro")
        if loan:
            entry = {
                "saison": season_label, "joueur": p.name, "de": cname, "vers": u, "motif": "temps_jeu",
                "age": p.age, "poste": p.post.nom, "valeur": round(p.valeur, 2), "potentiel": None,
                "clause": None, "clause_type": None, "groupe": None, "retour": None, "matchs": None,
                "buts": None, "passes": None, "note": None, "valeur_retour": None,
                "garantie": None, "titularisations": None, "garantie_respectee": None, "indemnite": None,
                "u21": True,
            }
            try:
                import potential
                entry["potentiel"] = round(potential.ensure(p), 2)
            except Exception:
                pass
            if getattr(p, "loan_history", None) is None:
                p.loan_history = []
            p.loan_history.append(entry)
            p.loan_parent = cname
            p.loan_since = season_label
            p._loan_guarantee_bonus = 0.0
            squad_cap.on_move(cname, u)
            p.club = u
            if loan_history is not None:
                loan_history.append(entry)
            out["prets"] += 1
            print(f"{p.name} ({p.age} ans, {post}, {round(p.valeur, 2)} M€) est prêté par {cname} à {u} pour la saison")
        print("↓↓↓")
        outgoing[cname] = outgoing.get(cname, 0) + 1
        incoming[u] = incoming.get(u, 0) + 1
        counts[(cname, post)] -= 1
        counts[(u, post)] = counts.get((u, post), 0) + 1
        values.setdefault((u, post), []).append(p.valeur)
    if any(out.values()):
        print(f"[U21 {season_label}] marché : {out['ventes']} ventes, {out['prets']} prêts, {out['libres']} signatures libres vers des U21")
    return out
