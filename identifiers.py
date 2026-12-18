"""
v13.8.0 : identifiants stables des joueurs, entraîneurs et clubs.

Pourquoi : les noms ne sont pas uniques (35 homonymes sur 14 696 noms mesurés), donc tout calcul « par nom » peut mélanger
deux personnes. Chaque Player / Coach / Club reçoit un attribut `uid` (ex. "P000123", "C000045", "K000012") qui ne change
jamais (ni au transfert, ni à la retraite, ni au retour en arrière) et reste le même sur toutes les saisons.

Fonctionnement :
  * Player.__init__ / Coach.__init__ / Club.__init__ (match.py) appellent ensure() : tout nouvel objet est numéroté tout de suite ;
  * assign_all() (appelé par run_simulation.py avant chaque checkpoint) numérote les objets créés autrement (anciens
    checkpoints d'avant la 13.8.0, objets reconstruits) et met à jour la table ;
  * l'état (compteurs + table) est sauvegardé dans les métadonnées de chaque checkpoint (season_state.py, clé "__meta__")
    et restauré par restore_state() : un retour en arrière ne réattribue donc jamais deux fois le même identifiant.

Les anciens checkpoints restent lisibles : un objet sans `uid` est simplement numéroté au prochain checkpoint.
Aucun appel au générateur aléatoire : la simulation n'en est pas modifiée.
"""

_PREFIX = {"player": "P", "coach": "C", "club": "K"}
_COUNTERS = {"player": 0, "coach": 0, "club": 0}
# {uid: {"type": "player"|"coach"|"club", "name": nom actuel, "since": libellé de saison de la 1re inscription ou None}}
_TABLE = {}
_SEASON_LABEL = [None]
# Clubs : les objets Club sont reconstruits à chaque saison (all_infos.list_from_list...), donc l'identifiant d'un club est
# attaché à son NOM : {nom: uid}. Un club renommé reçoit un nouvel identifiant.
_CLUB_BY_NAME = {}


def set_season_label(label):
    _SEASON_LABEL[0] = label


def _new_uid(kind):
    _COUNTERS[kind] += 1
    return f"{_PREFIX[kind]}{_COUNTERS[kind]:06d}"


def _name_of(obj, kind):
    return getattr(obj, "nom" if kind == "club" else "name", None)


def ensure(obj, kind):
    """Donne un `uid` à `obj` s'il n'en a pas encore ; le renvoie. Idempotent."""
    if kind == "club":
        return _ensure_club(obj)
    uid = obj.__dict__.get("uid")
    if uid is None:
        uid = _new_uid(kind)
        obj.__dict__["uid"] = uid
        _TABLE[uid] = {"type": kind, "name": _name_of(obj, kind), "since": _SEASON_LABEL[0]}
    else:
        entry = _TABLE.get(uid)
        if entry is None:   # objet venu d'un checkpoint dont la table n'a pas été restaurée
            _TABLE[uid] = {"type": kind, "name": _name_of(obj, kind), "since": _SEASON_LABEL[0]}
    return uid


def _ensure_club(obj):
    name = getattr(obj, "nom", None)
    uid = _CLUB_BY_NAME.get(name) if name else None
    if uid is None:
        uid = obj.__dict__.get("uid") or _new_uid("club")
        if name:
            _CLUB_BY_NAME[name] = uid
        _TABLE.setdefault(uid, {"type": "club", "name": name, "since": _SEASON_LABEL[0]})
    obj.__dict__["uid"] = uid
    return uid


def uid_of(obj):
    """`uid` d'un objet (None s'il n'en a pas encore)."""
    return getattr(obj, "uid", None)


def assign_all(players=(), coaches=(), clubs=()):
    """Numérote les objets encore sans identifiant et rafraîchit les noms de la table. Renvoie le nombre d'objets numérotés."""
    created = 0
    for kind, objs in (("player", players), ("coach", coaches), ("club", clubs)):
        for obj in objs or ():
            if obj is None or not hasattr(obj, "__dict__"):
                continue
            had = "uid" in obj.__dict__
            ensure(obj, kind)
            if not had:
                created += 1
            entry = _TABLE.get(obj.__dict__["uid"])
            name = _name_of(obj, kind)
            if entry is not None and name and kind != "club":
                entry["name"] = name
    return created


def uids_by_name(name):
    """Tous les identifiants portant ce nom (plusieurs en cas d'homonymes)."""
    return [u for u, e in _TABLE.items() if e.get("name") == name]


def homonyms(kind="player"):
    """{nom: [uid, ...]} pour les noms portés par plus d'un identifiant du type donné."""
    by_name = {}
    for u, e in _TABLE.items():
        if e.get("type") == kind and e.get("name"):
            by_name.setdefault(e["name"], []).append(u)
    return {n: us for n, us in by_name.items() if len(us) > 1}


def get_state():
    return {"counters": dict(_COUNTERS), "table": {u: dict(e) for u, e in _TABLE.items()}}


def set_state(state):
    """Restaure compteurs et table (checkpoint). Sans effet si `state` est vide (checkpoint d'avant la 13.8.0)."""
    if not state:
        return
    for k in _COUNTERS:
        _COUNTERS[k] = int(state.get("counters", {}).get(k, 0))
    _TABLE.clear()
    _TABLE.update({u: dict(e) for u, e in (state.get("table") or {}).items()})
    _CLUB_BY_NAME.clear()
    _CLUB_BY_NAME.update({e["name"]: u for u, e in _TABLE.items() if e.get("type") == "club" and e.get("name")})
