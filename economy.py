# -*- coding: utf-8 -*-
"""
economy.py — Système d'Économie des Clubs (10.1.0).

Principe général
-----------------
Les fonds d'un club sont suivis PAR NOM (pas comme attribut de l'objet Club) :
le moteur recrée sans arrêt des objets Club "jetables" (mercato, promotion/
relégation, clones de tours de coupe...) — cf. match.py::_CLUB_STYLE_FX, qui
utilise déjà ce principe pour les styles de coaching. On applique ici
exactement la même logique aux fonds disponibles.

Deux registres, tenus par run_simulation.py (donc capturés/restaurés
automatiquement par season_state.py à chaque checkpoint/rollback, comme
n'importe quelle autre variable de partie) :
  - club_funds          : {nom_du_club: solde_actuel_en_M€}
  - club_funds_history  : {nom_du_club: [ {season, solde_debut, mouvements,
                            solde_fin}, ... ]}  (un élément par saison où le
                            club a eu au moins un mouvement, dans l'ordre)

run_simulation.py appelle set_context(club_funds, club_funds_history,
season_label) une fois au début de chaque saison ; le reste du moteur
(match.py::Club.promotion(), match.py::transfert(), domestic_engine.py,
saison.py) lit/écrit ce contexte via les fonctions de ce module, sans avoir
à faire remonter club_funds dans des dizaines/centaines de signatures
existantes.
"""

# ---------------------------------------------------------------------------
# Budget de famille (11.0.3)
# ---------------------------------------------------------------------------
# Un club et son équipe 2 (cf. reserve_teams.py) forment UNE SEULE famille
# financière : un seul compte, tenu au nom de l'équipe première. Le revenu, les
# primes, les achats et les ventes de B passent tous par ce compte. Avant, B avait
# ses propres fonds : elle recrutait avec son budget, revendait ses jeunes sans que
# A en profite, et comptait comme un rival de plus dans le carnet d'enchères.
#
# Le regroupement est fourni par un "résolveur" enregistré par reserve_teams.py
# (economy ne peut pas l'importer : reserve_teams -> match -> economy).
FAMILY_BUDGET = True
# Part du revenu annuel de l'équipe 2 versée au budget de la famille (1.0 = tout).
FAMILY_B_REVENUE_SHARE = 1.0

_ACCOUNT_RESOLVER = None


def set_account_resolver(fn):
    """fn(nom_club) -> nom du compte (équipe première de la famille)."""
    global _ACCOUNT_RESOLVER
    _ACCOUNT_RESOLVER = fn


def account_of(name):
    """Nom du compte qui porte les fonds de `name` (lui-même sauf équipe 2)."""
    if not FAMILY_BUDGET or _ACCOUNT_RESOLVER is None:
        return name
    return _ACCOUNT_RESOLVER(name) or name


def is_shared_account(name):
    """True si `name` n'a pas de compte propre (équipe 2 : budget = celui de A)."""
    return account_of(name) != name


def merge_family_accounts():
    """Absorbe dans le compte de l'équipe première les fonds qu'une équipe 2
    aurait encore à son nom (parties sauvegardées avant 11.0.3). Idempotent.
    Si le compte de A n'existe pas encore, on attend (sinon A perdrait ses
    fonds de départ, cf. ensure_club)."""
    funds = _funds()
    for name in list(funds):
        acc = account_of(name)
        if acc == name or acc not in funds:
            continue
        montant = funds.pop(name)
        credit(acc, montant, f"Fusion du budget de l'équipe 2 ({name})")


def family_revenue(name, level):
    """Revenu annuel de `name`, réduit à FAMILY_B_REVENUE_SHARE pour une équipe 2."""
    rev = annual_revenue(level)
    return round(rev * FAMILY_B_REVENUE_SHARE, 2) if is_shared_account(name) else rev


# ---------------------------------------------------------------------------
# Coefficients & primes — à ajuster librement, aucune autre valeur du moteur
# n'en dépend.
# ---------------------------------------------------------------------------

# Fonds de départ (début de simulation) et revenu automatique annuel, en
# fonction du niveau du club (atq + defense, échelle ~25-190).
#
# 10.1.4 : formule EXPONENTIELLE (et non plus linéaire) — un petit club
# amateur (niveau ~25-30, ex. un finaliste de Saint-Marin/Gibraltar) doit
# démarrer avec un budget de quelques centaines de milliers d'euros, pas
# des dizaines de millions comme avec l'ancienne formule linéaire (qui, à
# 0,5 M€/point, donnait déjà 14 M€ à un club de niveau 28). Calibrée sur
# deux points de repère : niveau 28 -> ~0,5 M€ de fonds de départ (le petit
# club visé), niveau 190 -> ~95 M€ (quasi inchangé pour les tout gros clubs,
# ex. Bayern Munich). Les deux constantes ci-dessous se recalculent avec
# n'importe quel autre couple (niveau bas, fonds bas)/(niveau haut, fonds
# haut) : exponent = ln(fonds_haut/fonds_bas) / ln(niveau_haut/niveau_bas),
# coef = fonds_bas / niveau_bas ** exponent.
INITIAL_FUNDS_EXPONENT = 2.74
INITIAL_FUNDS_COEF = 5.413e-05   # fonds = COEF * niveau ** EXPONENT
# Le revenu annuel reste une fraction fixe des fonds de départ équivalents à
# ce niveau (20 %, même ratio que l'ancienne formule linéaire : 0.1/0.5) et
# suit donc la même courbe exponentielle : ~19 M€/an pour un Bayern,
# ~0,1 M€/an pour un petit club amateur.
ANNUAL_REVENUE_RATIO = 0.2

# Primes fixes liées au championnat national.
BONUS_CHAMPION = 15         # Vainqueur du championnat national
BONUS_TOP4 = 5              # Terminer dans les 4 premiers de sa division
BONUS_PROMOTION = 10        # Promotion dans une division supérieure

# Primes de coupe d'Europe : uniquement à partir de la phase éliminatoire
# (barrages inclus), pas pour la phase de ligue elle-même. Le montant
# correspond au tour où le club est éliminé (ou finaliste/vainqueur).
EUROPE_BONUS = {
    "Ligue des Champions": {
        "playoffs": 5, "huitiemes": 10, "quarts": 15,
        "demi": 25, "finaliste": 35, "vainqueur": 50,
    },
    "Ligue Europa": {
        "playoffs": 3, "huitiemes": 6, "quarts": 9,
        "demi": 15, "finaliste": 20, "vainqueur": 30,
    },
    "Ligue Europa Conférence": {
        "playoffs": 2, "huitiemes": 4, "quarts": 6,
        "demi": 10, "finaliste": 14, "vainqueur": 20,
    },
}

# Libellés des tours, pour l'affichage dans l'historique des fonds.
_STAGE_LABELS = {
    "playoffs": "Barrages",
    "huitiemes": "Huitièmes de finale",
    "quarts": "Quarts de finale",
    "demi": "Demi-finales",
    "finaliste": "Finaliste",
    "vainqueur": "Vainqueur",
}

# ---------------------------------------------------------------------------
# Contexte courant (référence vers les registres de run_simulation.py),
# réattaché à chaque saison via set_context().
# ---------------------------------------------------------------------------
_CTX = {"funds": None, "history": None, "season": None}


def set_context(funds, history, season_label):
    """À appeler une fois par saison (run_simulation.py), avant tout calcul
    de mercato/transfert/coupe : `funds` et `history` sont les dicts réels
    (capturés par les checkpoints), `season_label` le "2026/2027" affiché."""
    _CTX["funds"] = funds
    _CTX["history"] = history
    _CTX["season"] = season_label
    merge_family_accounts()   # 11.0.3


def _funds():
    if _CTX["funds"] is None:
        _CTX["funds"] = {}
    return _CTX["funds"]


def _history():
    if _CTX["history"] is None:
        _CTX["history"] = {}
    return _CTX["history"]


# ---------------------------------------------------------------------------
# Calculs de base
# ---------------------------------------------------------------------------

def initial_funds(level):
    """Fonds de départ pour un club de niveau `level` (atq + defense).
    Formule exponentielle (cf. réglages ci-dessus) : creuse volontairement
    l'écart entre petits et grands clubs par rapport à une simple
    proportionnalité linéaire."""
    return round(max(0.0, level) ** INITIAL_FUNDS_EXPONENT * INITIAL_FUNDS_COEF, 2)


def annual_revenue(level):
    """Revenu automatique d'une saison pour un club de niveau `level` :
    fraction (ANNUAL_REVENUE_RATIO) des fonds de départ équivalents à ce
    niveau — suit donc la même courbe exponentielle que initial_funds()."""
    return round(initial_funds(level) * ANNUAL_REVENUE_RATIO, 2)


def get_balance(name):
    """Solde actuel d'un club (0 si jamais rencontré). Une équipe 2 a le solde
    de sa famille (11.0.3)."""
    return _funds().get(account_of(name), 0)


def ensure_club(name, level):
    """Initialise les fonds d'un club encore jamais vu (typiquement en tout
    début de simulation, ou une petite division jamais parcourue jusque-là).
    Ne touche à rien si le club a déjà des fonds enregistrés."""
    funds = _funds()
    acc = account_of(name)
    if acc != name:
        return   # 11.0.3 : équipe 2, pas de fonds de départ propres (compte de A)
    if name not in funds:
        funds[name] = initial_funds(level)


# ---------------------------------------------------------------------------
# Mouvements & historique
# ---------------------------------------------------------------------------

def _season_entry(name):
    hist = _history()
    entries = hist.setdefault(name, [])
    season = _CTX["season"]
    if not entries or entries[-1]["season"] != season:
        solde = _funds().get(account_of(name), 0)
        entries.append({
            "season": season, "solde_debut": solde,
            "mouvements": [], "solde_fin": solde,
        })
        if is_shared_account(name):
            entries[-1]["compte"] = account_of(name)   # 11.0.3 : soldes = ceux de la famille
    return entries[-1]


def _apply(name, montant, label, player=None):
    funds = _funds()
    acc = account_of(name)   # 11.0.3 : une équipe 2 écrit sur le compte de sa famille
    funds[acc] = funds.get(acc, 0) + montant
    if _CTX["season"] is not None:
        entry = _season_entry(name)
        mouvement = {"label": label, "montant": montant}
        if player:
            mouvement["player"] = player
        entry["mouvements"].append(mouvement)
        entry["solde_fin"] = funds[acc]


def credit(name, montant, label, player=None):
    """Ajoute (ou retire, si montant < 0) une somme aux fonds d'un club, et
    l'enregistre dans son historique de la saison en cours. `player`
    (optionnel) : nom du joueur concerné (transferts), mémorisé sur le
    mouvement pour l'affichage/lien dans le rapport HTML."""
    if montant:
        _apply(name, montant, label, player=player)


def can_afford(name, montant):
    return get_balance(name) >= montant


# 10.10.0 -- Agents / commission : sur tout transfert payant (hors intra-groupe),
# l'ACHETEUR paie, en plus du prix versé au vendeur, une commission d'agents
# qui n'est créditée à personne : c'est de l'argent qui SORT du système (avant,
# les transferts étaient un circuit fermé parfait). Le vendeur touche toujours
# 100 % du prix affiché. Taux par défaut ; les enchères le font varier de 5 à
# 10 % selon la concurrence (cf. bidding.commission_rate).
AGENT_COMMISSION_RATE = 0.07
AGENT_COMMISSION_LABEL = "Commission d'agents"


def commission_for(montant, commission_rate=None):
    """Commission (M€, 2 décimales) due sur un transfert de `montant` ; None =
    taux par défaut, 0 = aucune (transfert intra-groupe)."""
    if montant <= 0:
        return 0
    rate = AGENT_COMMISSION_RATE if commission_rate is None else commission_rate
    return round(montant * rate, 2)


def try_transfer(buyer_name, seller_name, montant, player_name=None, commission_rate=None):
    """Tente un transfert payant : débite l'acheteur / crédite le vendeur
    si l'acheteur a les moyens (prix + commission d'agents). Renvoie True si
    le transfert a bien été financé (et l'a exécuté), False sinon (rien n'est
    modifié — c'est alors à l'appelant d'annuler le transfert sportif du
    joueur). `player_name` (optionnel) est mémorisé sur chaque mouvement pour
    que le rapport HTML puisse afficher/lier le joueur concerné (cf.
    report_generator.py). La commission est débitée de l'acheteur et créditée
    à personne (10.10.0)."""
    if montant <= 0:
        return True
    commission = commission_for(montant, commission_rate)
    if not can_afford(buyer_name, montant + commission):
        return False
    _apply(buyer_name, -montant, "Achat de joueur", player=player_name)
    _apply(seller_name, montant, "Vente de joueur", player=player_name)
    if commission:
        _apply(buyer_name, -commission, AGENT_COMMISSION_LABEL, player=player_name)
    return True


def season_commissions_total(season=None):
    """Somme (M€) des commissions d'agents payées sur `season` (défaut : la
    saison en cours) par tous les clubs -- l'argent sorti du système."""
    season = season or _CTX["season"]
    total = 0.0
    for entries in _history().values():
        for e in entries:
            if e["season"] == season:
                total += sum(-m["montant"] for m in e["mouvements"] if m["label"] == AGENT_COMMISSION_LABEL)
    return round(total, 2)


# ---------------------------------------------------------------------------
# Primes
# ---------------------------------------------------------------------------

def award_promotion(name):
    credit(name, BONUS_PROMOTION, "Prime de promotion")


def award_champion(name, label="Championnat national"):
    credit(name, BONUS_CHAMPION, f"Prime de champion ({label})")


def award_top4(name, rank, label="Championnat national"):
    credit(name, BONUS_TOP4, f"Prime de bonne place ({label}, {rank}e)")


def award_europe_stage(competition_label, stage, name):
    table = EUROPE_BONUS.get(competition_label)
    if not table or not name:
        return
    montant = table.get(stage)
    if montant:
        credit(name, montant, f"{competition_label} — {_STAGE_LABELS.get(stage, stage)}")


def award_europe_cup_detail(competition_label, detail):
    """Lit le dict `detail` renvoyé par competition.py::europa_cup() (clés
    'playoffs'/'huitiemes'/'quarts'/'demi'/'finale') et crédite chaque club
    d'après le tour où il a été éliminé. La phase de ligue elle-même (avant
    ce dict) n'est volontairement pas primée."""
    if not detail:
        return
    for stage in ("playoffs", "huitiemes", "quarts", "demi"):
        for m in detail.get(stage) or []:
            award_europe_stage(competition_label, stage, m.get("loser"))
    finale = detail.get("finale")
    if finale:
        award_europe_stage(competition_label, "finaliste", finale.get("finaliste"))
        award_europe_stage(competition_label, "vainqueur", finale.get("champion"))
