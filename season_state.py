"""
Gestion des checkpoints de simulation (sauvegarde / restauration / retour en arrière).

Principe : après chaque saison simulée, on capture TOUTES les variables "de données"
présentes dans l'espace de noms du script principal (les club_xx, promu_xx, xx_cup,
player_list, coach_list, nation_list, les compteurs a/b, etc.) et on les sérialise
avec pickle dans un fichier par saison. Pour revenir en arrière, on recharge un
fichier et on réinjecte son contenu dans l'espace de noms courant.

On ne fait PAS de liste manuelle des ~150 variables du jeu : on capture tout ce qui
n'est ni un module, ni une fonction, ni une classe (donc ni les imports, ni les
fonctions comme europe()/national()/etc.), ce qui capture automatiquement tous les
objets de jeu (Club, Player, Coach, Nation, listes, entiers de compteurs...).
"""

import gzip  # v13.8.0
import os
import pickle
import platform  # v13.8.0
import random  # v13.8.0
import sqlite3
import sys  # v13.8.0
import time  # v13.8.0
import types

STATE_DIR_NAME = "checkpoints"

# v13.8.0 : les checkpoints sont désormais compressés en gzip (saison_XXXX.pkl.gz) : ~161 Mo -> ~23 Mo mesurés sur 3 saisons.
# Les anciens fichiers non compressés (saison_XXXX.pkl) restent lisibles tels quels et sont listés comme avant ;
# s'il existe les deux formats pour une même saison, le .pkl.gz (plus récent) est prioritaire.
# Niveau 6 = bon compromis taille / vitesse (le viewer relit le fichier à chaque ouverture de saison).
CHECKPOINT_COMPRESS_LEVEL = 6
# v13.8.0 : version du projet, écrite dans chaque checkpoint (clé "__meta__")
PROJECT_VERSION = "13.9.0"
META_KEY = "__meta__"
_PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
_EXT_GZ = ".pkl.gz"
_EXT_RAW = ".pkl"

# Noms qu'on ne veut jamais capturer/écraser (outils de checkpoint eux-mêmes,
# modules système, etc.)
_ALWAYS_IGNORED_NAMES = {
    "os", "sys", "io", "shutil", "pickle", "types", "contextlib", "json",
    "snapshot_state", "restore_state", "save_checkpoint", "load_checkpoint",
    "list_checkpoints", "delete_checkpoints_after", "STATE_DIR_NAME",
    # Résultats intermédiaires d'une saison, reconstruits à chaque itération :
    # inutile de les faire persister dans les checkpoints (ça alourdirait le fichier
    # pour rien, ce sont juste des variables de passage).
    "result", "national_result", "players", "coachs", "resultat",
}


def _is_data_value(value):
    """Renvoie False pour les modules, fonctions, classes, et les objets sqlite3
    (le module all_infos.py laisse une connexion/curseur ouverts au niveau module,
    récupérés via 'from all_infos import *' — inutiles à checkpointer et non
    picklables)."""
    if isinstance(value, (types.ModuleType, types.FunctionType, type)):
        return False
    if isinstance(value, (sqlite3.Connection, sqlite3.Cursor)):
        return False
    return True



# ----------------------------------------------------------------------------------------------------------------------
# v13.8.0 : métadonnées de reproductibilité (version, état du générateur aléatoire, paramètres), stockées sous META_KEY.
# Un retour en arrière / une reprise restaure l'état du générateur : la saison suivante est alors rejouée à l'identique
# (à condition que PYTHONHASHSEED soit identique : viewer.py le fixe pour le moteur, cf. SimController).
# ----------------------------------------------------------------------------------------------------------------------
def _scalar(value):
    if isinstance(value, (bool, int, float, type(None))):
        return True
    return isinstance(value, str) and len(value) <= 200


def collect_params():
    """{module: {CONSTANTE: valeur}} : constantes MAJUSCULES scalaires (ou petits tuples de scalaires) des modules du
    projet déjà importés (rotation, blessures, économie...). Sert à savoir avec quels réglages une saison a été jouée."""
    out = {}
    for mod_name, mod in list(sys.modules.items()):
        path = getattr(mod, "__file__", None)
        if not path or mod_name.startswith("generated_leagues") or mod_name == "__main__":
            continue
        try:
            if os.path.dirname(os.path.abspath(path)) != _PROJECT_DIR:
                continue
            consts = {}
            for name, value in list(vars(mod).items()):
                if not name.isupper() or name.startswith("_"):
                    continue
                if _scalar(value):
                    consts[name] = value
                elif isinstance(value, tuple) and len(value) <= 12 and all(_scalar(x) for x in value):
                    consts[name] = value
            if consts:
                out[mod_name] = consts
        except Exception:
            continue
    return out


def _identifiers_state():
    try:
        import identifiers
        return identifiers.get_state()
    except Exception:
        return None


def _match_id_next():
    """Prochain match_id du compteur de match.py, sans le consommer (itertools.count se copie)."""
    try:
        import copy
        import match
        return next(copy.copy(match._MATCH_ID_COUNTER))
    except Exception:
        return None


def build_meta(season_start_year):
    return {
        "project_version": PROJECT_VERSION,
        "season_start_year": season_start_year,
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "python": platform.python_version(),
        "hash_seed": os.environ.get("PYTHONHASHSEED"),
        "rng_state": random.getstate(),   # état du générateur AU MOMENT de la sauvegarde (fin de saison)
        "params": collect_params(),
        "identifiers": _identifiers_state(),            # compteurs + table des identifiants stables (cf. identifiers.py)
        "match_id_next": _match_id_next(),              # prochain identifiant de match (évite de repartir de 1 après une reprise)
    }


def snapshot_state(namespace):
    """Capture un instantané picklable de l'état de jeu à partir d'un dict
    (typiquement globals() du script appelant)."""
    snap = {}
    for name, value in namespace.items():
        if name.startswith("_"):
            continue
        if name in _ALWAYS_IGNORED_NAMES:
            continue
        if not _is_data_value(value):
            continue
        snap[name] = value
    return snap


def restore_state(namespace, snapshot):
    """Réinjecte un instantané précédemment capturé dans un espace de noms
    (typiquement globals() du script appelant)."""
    # v13.8.0 : les métadonnées ne sont pas des variables du jeu ; on restaure l'état du générateur aléatoire
    # (un checkpoint d'avant la 13.8.0 n'en a pas : le générateur reste alors tel quel, comme avant).
    meta = snapshot.get(META_KEY) if isinstance(snapshot, dict) else None
    if meta and meta.get("rng_state") is not None:
        try:
            random.setstate(meta["rng_state"])
        except Exception:
            pass
    # v13.8.0 : identifiants stables et compteur de match_id (jamais réattribués après un retour en arrière / une reprise)
    if meta:
        try:
            if meta.get("identifiers"):
                import identifiers
                identifiers.set_state(meta["identifiers"])
            if meta.get("match_id_next"):
                import itertools
                import match
                match._MATCH_ID_COUNTER = itertools.count(int(meta["match_id_next"]))
        except Exception:
            pass
    namespace.update({k: v for k, v in snapshot.items() if k != META_KEY})


# v13.8.0 : chemin du checkpoint compressé (format d'écriture) et de l'ancien checkpoint non compressé (lecture seule)
def _checkpoint_path_gz(season_start_year, workdir):
    return os.path.join(workdir, STATE_DIR_NAME, f"saison_{season_start_year}{_EXT_GZ}")


def _checkpoint_path_raw(season_start_year, workdir):
    return os.path.join(workdir, STATE_DIR_NAME, f"saison_{season_start_year}{_EXT_RAW}")


# v13.8.0 : renvoie le fichier réellement présent sur disque pour cette saison (.pkl.gz sinon .pkl) ;
# si aucun n'existe encore, renvoie le chemin compressé (celui qu'écrira save_checkpoint).
def _checkpoint_path(season_start_year, workdir):
    gz = _checkpoint_path_gz(season_start_year, workdir)
    if os.path.exists(gz):
        return gz
    raw = _checkpoint_path_raw(season_start_year, workdir)
    if os.path.exists(raw):
        return raw
    return gz


def save_checkpoint(namespace, season_start_year, workdir=".", compress_level=None):
    os.makedirs(os.path.join(workdir, STATE_DIR_NAME), exist_ok=True)
    path = _checkpoint_path_gz(season_start_year, workdir)  # v13.8.0 : on écrit toujours en .pkl.gz
    level = CHECKPOINT_COMPRESS_LEVEL if compress_level is None else compress_level
    snap = snapshot_state(namespace)
    snap[META_KEY] = build_meta(season_start_year)   # v13.8.0

    def _dump(obj, target):
        # v13.8.0 : écriture compressée (mtime=0 : fichier reproductible, sans horodatage dans l'en-tête gzip)
        with open(target, "wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=level, mtime=0) as f:
                pickle.dump(obj, f, protocol=pickle.HIGHEST_PROTOCOL)

    # Écriture atomique : on écrit dans un fichier temporaire puis on le renomme.
    # Ainsi viewer.py (ou un arrêt brutal) ne tombe jamais sur un checkpoint à
    # moitié écrit. Le suffixe ".tmp" n'est pas listé par list_checkpoints().
    tmp_path = path + ".tmp"
    try:
        _dump(snap, tmp_path)
    except (TypeError, pickle.PicklingError):
        # Filet de sécurité : si une variable non sérialisable traîne dans les
        # globals (connexion sqlite oubliée, handle de fichier, etc.), on la
        # retire plutôt que de faire planter tout le checkpoint.
        cleaned = {}
        for key, value in snap.items():
            try:
                pickle.dumps(value)
                cleaned[key] = value
            except Exception:
                pass
        cleaned[META_KEY] = snap[META_KEY]   # v13.8.0
        _dump(cleaned, tmp_path)
    os.replace(tmp_path, path)
    # v13.8.0 : un ancien .pkl non compressé de la même saison devient inutile (le .pkl.gz le remplace) : on le supprime
    # seulement APRÈS l'écriture réussie du nouveau fichier.
    raw_old = _checkpoint_path_raw(season_start_year, workdir)
    if os.path.exists(raw_old):
        try:
            os.remove(raw_old)
        except OSError:
            pass
    return path


def load_checkpoint(season_start_year, workdir="."):
    path = _checkpoint_path(season_start_year, workdir)
    # v13.8.0 : lit indifféremment un .pkl.gz (nouveau format) ou un .pkl (ancien format)
    opener = gzip.open if path.endswith(_EXT_GZ) else open
    with opener(path, "rb") as f:
        return pickle.load(f)


def list_checkpoints(workdir="."):
    d = os.path.join(workdir, STATE_DIR_NAME)
    if not os.path.isdir(d):
        return []
    years = set()  # v13.8.0 : set, car une même saison peut exister en .pkl et en .pkl.gz
    for fname in os.listdir(d):
        if not fname.startswith("saison_"):
            continue
        # v13.8.0 : accepte les deux extensions (le suffixe ".tmp" reste ignoré)
        for ext in (_EXT_GZ, _EXT_RAW):
            if fname.endswith(ext):
                try:
                    years.add(int(fname[len("saison_"):-len(ext)]))
                except ValueError:
                    pass
                break
    return sorted(years)


def delete_checkpoints_after(season_start_year, workdir="."):
    """Supprime les checkpoints strictement postérieurs à une saison donnée
    (utilisé après un retour en arrière, pour repartir sur une branche propre)."""
    for y in list_checkpoints(workdir):
        if y > season_start_year:
            # v13.8.0 : supprime les deux formats possibles
            for path in (_checkpoint_path_gz(y, workdir), _checkpoint_path_raw(y, workdir)):
                try:
                    os.remove(path)
                except OSError:
                    pass


def compress_existing_checkpoints(workdir=".", compress_level=None, delete_original=True):
    """v13.8.0 : convertit les anciens checkpoints saison_XXXX.pkl en saison_XXXX.pkl.gz (migration à lancer une fois).
    Écriture atomique ; l'original n'est supprimé qu'après une relecture réussie du fichier compressé.
    Renvoie (nombre de fichiers convertis, octets avant, octets après)."""
    level = CHECKPOINT_COMPRESS_LEVEL if compress_level is None else compress_level
    done, before, after = 0, 0, 0
    for y in list_checkpoints(workdir):
        raw = _checkpoint_path_raw(y, workdir)
        if not os.path.exists(raw):
            continue
        gz = _checkpoint_path_gz(y, workdir)
        tmp = gz + ".tmp"
        with open(raw, "rb") as src, open(tmp, "wb") as dst_raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=dst_raw, compresslevel=level, mtime=0) as dst:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    dst.write(chunk)
        # vérification : le fichier compressé doit se relire entièrement avant de supprimer l'original
        with gzip.open(tmp, "rb") as chk:
            while chk.read(1024 * 1024):
                pass
        os.replace(tmp, gz)
        before += os.path.getsize(raw)
        after += os.path.getsize(gz)
        if delete_original:
            os.remove(raw)
        done += 1
    return done, before, after


if __name__ == "__main__":
    # v13.8.0 : `python season_state.py [dossier]` compresse les anciens checkpoints .pkl d'un dossier de simulation
    import sys as _sys
    _wd = _sys.argv[1] if len(_sys.argv) > 1 else "."
    _n, _b, _a = compress_existing_checkpoints(_wd)
    print(f"{_n} checkpoint(s) converti(s) : {_b / 1048576:.1f} Mo -> {_a / 1048576:.1f} Mo")
