#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
viewer.py — Consulter les saisons ProFootball dans le navigateur, SANS générer
de milliers de pages HTML.

    python viewer.py                  # démarre le serveur et ouvre le navigateur
    python viewer.py --latest         # ouvre directement la dernière saison simulée
    python viewer.py --port 9000 --no-browser
    python viewer.py --workdir D:/chemin/vers/simulation_workdir
    python viewer.py --no-sim         # consultation seule (ne lance pas la simulation)

Principe
--------
  * Le viewer PILOTE la simulation : en bas de la page d'une saison, le bouton
    « Saison suivante » lance la simulation de la saison d'après si elle n'existe pas
    encore (une page d'avancement s'affiche, puis la nouvelle saison s'ouvre toute
    seule). Sur la page d'accueil : bouton « Simuler la saison ... », retour en
    arrière, export des records finaux.
  * La simulation tourne dans un processus séparé (run_simulation.py --worker) démarré
    par le viewer, qui garde l'état du jeu en mémoire d'une saison à l'autre et reprend
    sur le dernier checkpoint au démarrage. Le viewer s'arrête = la simulation aussi.
  * Après chaque saison, la simulation sauvegarde un checkpoint complet
    (simulation_workdir/checkpoints/saison_<année>.pkl.gz) : c'est le "document de
    sauvegarde" qui contient TOUTES les informations de la saison.
  * Le viewer est un petit serveur web local (127.0.0.1 uniquement). Quand on ouvre une
    page (saison, club, joueur, championnat, coupe d'Europe...), il charge le
    checkpoint de la saison concernée et construit CETTE page-là, avec exactement
    le même code (report_generator.py) et donc le même rendu qu'avant.
  * Rien d'autre n'est écrit sur disque (pas de pages HTML).
"""

import argparse
import collections
import html
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_WORKDIR = os.path.join(SCRIPT_DIR, "simulation_workdir")
DEFAULT_PORT = 8765

# Renseignés par bootstrap() (imports lourds : matplotlib, la base, les classes du jeu).
_ss = None   # season_state
_rg = None   # report_generator
_fg = None   # football_groups
_rv = None   # v13.2.0 : rivalries
# v13.3.1 : rivalités entre joueurs (player_rivalries.py) -- registre à réattacher à chaque checkpoint, comme _rv
_pr = None


# ------------------------------------------------------------------
# Démarrage : même environnement que run_simulation.py
# ------------------------------------------------------------------
def ensure_workdir(workdir):
    """Crée le dossier de travail et la copie de travail de la base (comme le fait
    run_simulation.py : le profootball.db d'origine n'est jamais modifié)."""
    os.makedirs(workdir, exist_ok=True)
    db_copy = os.path.join(workdir, "profootball.db")
    if os.path.isfile(db_copy):
        return
    original = os.path.join(SCRIPT_DIR, "profootball.db")
    if not os.path.isfile(original):
        sys.exit(
            f"Base introuvable : {original}\n"
            "Place profootball.db à côté de viewer.py (elle est copiée dans le dossier de travail)."
        )
    shutil.copy(original, db_copy)
    print(f"[viewer] copie de travail de la base créée : {db_copy}", flush=True)


def bootstrap(workdir):
    """Se place dans le dossier de travail et importe le projet comme le fait
    run_simulation.py (le module `match` lit profootball.db dès son import, et
    les checkpoints contiennent des objets Club/Player/Coach... à reconstruire)."""
    # v13.3.1 : + _pr (rivalités entre joueurs)
    global _ss, _rg, _fg, _rv, _pr   # v13.2.0 : + _rv (rivalries)
    ensure_workdir(workdir)
    os.chdir(workdir)  # les modules du jeu utilisent des chemins relatifs ('profootball.db')
    if SCRIPT_DIR not in sys.path:
        sys.path.insert(0, SCRIPT_DIR)

    import importlib
    import season_state
    _ss = season_state

    # Même ordre d'import que run_simulation.py : évite tout souci d'imports
    # circulaires quand pickle réimporte les modules des objets sauvegardés.
    for name in ("players", "saison", "match", "nations", "all_infos", "coaches", "player_history", "captaincy"):
        try:
            importlib.import_module(name)
        except Exception as exc:  # noqa: BLE001 - simple avertissement, pickle réimportera au besoin
            print(f"[viewer] avertissement : import de {name} impossible ({exc!r})")

    import report_generator
    _rg = report_generator

    import football_groups
    _fg = football_groups
    # v13.2.0 : rivalités (le viewer relit les checkpoints dans un autre processus : il doit réattacher le registre, cf. plus bas)
    import rivalries
    _rv = rivalries
    # v13.3.1 : rivalités entre joueurs (même raison : le viewer est un processus séparé qui relit les checkpoints)
    import player_rivalries
    _pr = player_rivalries


# ------------------------------------------------------------------
# Saisons disponibles
# ------------------------------------------------------------------
def season_folder(year):
    """Nom de dossier de la saison (identique à celui de l'ancien rapport statique)."""
    return f"Saison {str(year)[-2:]}-{str(year + 1)[-2:]}"


def season_main_page(year):
    return f"saison_{year}_{year + 1}.html"


def checkpoint_file(workdir, year):
    # v13.8.0 : renvoie le fichier réellement présent (.pkl.gz compressé, ou ancien .pkl) : sert à l'empreinte et à la taille affichée
    return _ss._checkpoint_path(year, workdir)


class SeasonStore:
    """Charge les checkpoints à la demande et garde les derniers en mémoire."""

    def __init__(self, workdir, max_loaded=2, page_cache_mb=128):
        self.workdir = workdir
        self.max_loaded = max(1, max_loaded)
        self._loaded = collections.OrderedDict()   # année -> (empreinte, LazySite)
        self._pages = collections.OrderedDict()    # (année, empreinte, chemin) -> octets
        self._pages_bytes = 0
        self._pages_max = page_cache_mb * 1024 * 1024
        self._search = {}                          # v11.9.0 : année -> (empreinte, JSON de l'index de recherche)
        self.lock = threading.RLock()

    # -- liste ---------------------------------------------------------
    def years(self):
        return _ss.list_checkpoints(self.workdir)

    def folder_to_year(self):
        return {season_folder(y): y for y in self.years()}

    # -- chargement ----------------------------------------------------
    def _stamp(self, year):
        st = os.stat(checkpoint_file(self.workdir, year))
        return (st.st_mtime_ns, st.st_size)

    def _build_site(self, year):
        t0 = time.time()
        print(f"[viewer] chargement de la saison {year}/{year + 1}...", flush=True)
        snap = _ss.load_checkpoint(year, workdir=self.workdir)
        history = snap.get("history") or []
        if not history:
            raise RuntimeError("ce checkpoint ne contient pas l'historique des saisons ('history' vide).")
        context = history[-1]
        # 10.4.7 : football_groups.py garde son état (appartenance/rangs aux
        # groupes multi-clubs) dans un contexte module global (_CTX),
        # réattaché normalement à chaque saison par run_simulation.py via
        # set_context() -- mais viewer.py, processus séparé qui ne fait que
        # RELIRE des checkpoints, ne l'appelait jamais : toutes les pages
        # (dont la nouvelle liste "Tous les groupes de football") retombaient
        # donc systématiquement sur l'état lu dans profootball.db à l'import
        # (_STATIC_GROUPS), identique pour absolument toutes les saisons,
        # quels que soient les mouvements réellement survenus en simulation.
        # On réattache ici l'état PROPRE à CE checkpoint avant de construire
        # le rapport (site=... rend tout de suite le HTML de la page
        # principale et des index, cf. _emit) pour que la liste des groupes
        # (et le bloc \"Groupe multi-clubs\" des fiches club) reflètent bien
        # la situation de cette saison précise.
        _fg.set_context(
            snap.get("football_group_membership"),
            snap.get("football_group_ranks"),
            snap.get("football_group_marque_pending"),
            snap.get("football_group_marque_groups"),
            f"{year}/{year + 1}",
        )
        # v13.2.0 : même réattachement pour les rivalités (registre propre à CE checkpoint ; un checkpoint antérieur à la 13.2.0
        # n'a pas la clé -> retombe sur les rivalités de la base)
        _rv.set_context(snap.get("club_rivalries"), f"{year}/{year + 1}")
        # v13.3.1 : BUG v13.3.0 -- le registre des rivalités JOUEURS (player_rivalries_state) n'était jamais réattaché ici : dans le
        # viewer, player_rivalries._state() retombait sur un registre vide et TOUTES les fiches joueur affichaient « Aucune rivalité ».
        # On réattache le registre propre à CE checkpoint (clé absente d'un checkpoint antérieur à la 13.3.0 -> registre vide, sans erreur).
        _pr.set_context(snap.get("player_rivalries_state"), f"{year}/{year + 1}")
        site = _rg.LazySite()
        folder = season_folder(year)
        next_href = f"../{season_folder(year + 1)}/{season_main_page(year + 1)}"
        _rg.generate_report(
            context,
            os.path.join(folder, season_main_page(year)),   # seul le nom de fichier compte, rien n'est écrit
            history=history[:-1],
            next_season_href=next_href,
            player_list=snap.get("player_list"),
            coach_list=snap.get("coach_list"),
            coach_list_pre_mercato=snap.get("pre_mercato_coach_list"),
            winners=snap.get("winners"),
            retired_players=snap.get("top_retirees_players"),
            former_players=snap.get("retired"),
            site=site,
        )
        print(f"[viewer] saison {year}/{year + 1} prête ({time.time() - t0:.1f} s)", flush=True)
        return site

    def site_for(self, year):
        """LazySite de la saison `year` (rechargé si le checkpoint a changé sur disque,
        par exemple après un retour en arrière suivi d'une nouvelle simulation)."""
        stamp = self._stamp(year)
        entry = self._loaded.get(year)
        if entry and entry[0] == stamp:
            self._loaded.move_to_end(year)
            return entry[0], entry[1]
        site = self._build_site(year)
        self._loaded[year] = (stamp, site)
        self._loaded.move_to_end(year)
        while len(self._loaded) > self.max_loaded:
            old_year, _ = self._loaded.popitem(last=False)
            self._drop_pages(old_year)
        return stamp, site

    # -- cache de pages déjà construites ------------------------------
    def _drop_pages(self, year):
        for key in [k for k in self._pages if k[0] == year]:
            self._pages_bytes -= len(self._pages.pop(key))
        self._search.pop(year, None)   # v11.9.0 : l'index de recherche suit le même cycle de vie que la saison chargée

    # v11.9.0 : index de la barre de recherche globale (joueurs, clubs, entraîneurs de la saison)
    def search_json(self, year):
        """Octets JSON {"d": [[type, nom, slug, info], ...]} de la saison `year` (mis en cache,
        reconstruit si le checkpoint a changé). type : "j" joueur, "c" club, "e" entraîneur."""
        with self.lock:
            stamp, site = self.site_for(year)
            cached = self._search.get(year)
            if cached is not None and cached[0] == stamp:
                return cached[1]
            build = getattr(site, "search_entries", None)
            entries = build() if build is not None else []
            data = json.dumps({"d": entries}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._search[year] = (stamp, data)
            return data

    def render(self, year, relpath):
        """Octets HTML de la page, ou None si elle n'existe pas."""
        with self.lock:
            stamp, site = self.site_for(year)
            key = (year, stamp, relpath)
            cached = self._pages.get(key)
            if cached is not None:
                self._pages.move_to_end(key)
                return cached
            if not site.has(relpath):
                return None
            page = site.render(relpath)
            if page is None:
                return None
            data = page.encode("utf-8")
            if len(data) < self._pages_max // 4:
                self._pages[key] = data
                self._pages_bytes += len(data)
                while self._pages_bytes > self._pages_max and self._pages:
                    _, dropped = self._pages.popitem(last=False)
                    self._pages_bytes -= len(dropped)
            return data


# ------------------------------------------------------------------
# Pilotage de la simulation (processus séparé : run_simulation.py --worker)
# ------------------------------------------------------------------
class SimController:
    """Lance run_simulation.py en mode --worker et lui envoie des ordres.

    Protocole (voir l'en-tête de run_simulation.py) : ordres sur stdin (NEXT, ROLLBACK
    <année>, EXPORT, QUIT), événements sur stdout (lignes « @@PF READY/START/DONE/... »).
    Phases : off (pas de processus) · booting · idle · running · rollback · export · error.
    """

    def __init__(self, workdir, years_fn):
        self.workdir = workdir
        self.years_fn = years_fn
        self.lock = threading.RLock()
        self.proc = None
        self.phase = "off"
        self.want = None            # phase à prendre dès que le moteur est prêt (ordre envoyé pendant le démarrage)
        self.closing = False
        self.ready_a = None         # prochaine saison à simuler, telle que la connaît le moteur
        self.running_year = None
        self.task_started = None
        self.season_started = None
        self.durations = []
        self.error = None
        self.message = None
        self.console = collections.deque(maxlen=80)

    # -- processus -----------------------------------------------------
    def start(self):
        """Démarre le moteur s'il ne tourne pas (sans effet sinon)."""
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                return
            script = os.path.join(SCRIPT_DIR, "run_simulation.py")
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PROFOOTBALL_WORKDIR=self.workdir)
            # v13.8.0 : graine de hachage fixe pour le moteur : l'ordre des sets de chaînes ne change plus d'un lancement à l'autre,
            # donc un retour en arrière rejoue la même saison (avec l'état du générateur aléatoire sauvegardé dans le checkpoint)
            env.setdefault("PYTHONHASHSEED", "0")
            self.console.clear()
            self.error = None
            self.ready_a = None
            self.want = None
            self.running_year = None
            self.closing = False
            print("[viewer] démarrage du moteur de simulation...", flush=True)
            proc = subprocess.Popen(
                [sys.executable, "-u", script, "--worker"],
                cwd=SCRIPT_DIR, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1,
            )
            self.proc = proc
            self.phase = "booting"
            threading.Thread(target=self._reader, args=(proc,), daemon=True).start()

    def shutdown(self):
        with self.lock:
            self.closing = True
            proc = self.proc
        if proc is not None and proc.poll() is None:
            try:
                proc.stdin.close()
            except Exception:  # noqa: BLE001
                pass
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()

    # -- lecture des événements ---------------------------------------
    def _reader(self, proc):
        for raw in proc.stdout:
            line = raw.rstrip("\r\n")
            if line.startswith("@@PF "):
                try:
                    self._on_event(proc, line[5:].split())
                except Exception:  # noqa: BLE001
                    traceback.print_exc()
            else:
                self.console.append(line)
                print(f"[sim] {line}", flush=True)
        self._on_exit(proc, proc.wait())

    def _on_event(self, proc, parts):
        kind, args = parts[0], parts[1:]
        with self.lock:
            if proc is not self.proc:
                return
            if kind == "READY":
                self.ready_a = int(args[0])
                self.phase, self.want = (self.want or "idle"), None
                print(f"[viewer] moteur prêt (prochaine saison : {args[0]}/{args[1]})", flush=True)
            elif kind == "START":
                self.phase = "running"
                self.running_year = int(args[0])
                self.season_started = time.time()
            elif kind == "DONE":
                self.ready_a = int(args[0]) + 1
                self.phase = "idle"
                self.running_year = None
                if self.season_started:
                    self.durations.append(time.time() - self.season_started)
                self.season_started = None
            elif kind == "ROLLED":
                self.ready_a = int(args[0]) + 1
                self.phase = "idle"
                self.message = f"Retour effectué : la simulation reprend après la saison {args[0]}/{int(args[0]) + 1}."
            elif kind == "EXPORTED":
                self.message = "Records finaux exportés dans " + " ".join(args) + \
                               ". Le moteur s'est arrêté ; il redémarre tout seul au prochain « Saison suivante »."
            elif kind == "FAILED":
                self.phase = "idle"
                self.message = "Commande refusée : " + " ".join(args)

    def _on_exit(self, proc, returncode):
        with self.lock:
            if proc is not self.proc:
                return
            self.want = None
            self.running_year = None
            self.season_started = None
            if returncode == 0 or self.closing:
                self.phase = "off"
            else:
                self.phase = "error"
                tail = "\n".join(self.console) or "(aucune sortie)"
                self.error = f"Le moteur de simulation s'est arrêté (code {returncode}).\n\n{tail}"
                print(f"[viewer] le moteur de simulation s'est arrêté (code {returncode})", flush=True)

    # -- ordres --------------------------------------------------------
    def busy(self):
        with self.lock:
            return self.phase in ("running", "rollback", "export") or (self.phase == "booting" and self.want is not None)

    def _dispatch(self, phase, line):
        self.start()  # relance le moteur s'il est arrêté ou tombé en erreur
        self.error = None
        self.message = None
        self.task_started = time.time()
        try:
            self.proc.stdin.write(line + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError) as exc:
            self.phase = "error"
            self.error = f"Impossible de parler au moteur de simulation : {exc!r}"
            return False
        if self.phase == "booting":
            self.want = phase
        else:
            self.phase = phase
        return True

    def request_next(self):
        """Simule la saison suivante (sans effet si une opération est déjà en cours)."""
        with self.lock:
            if self.busy():
                return True
            return self._dispatch("running", "NEXT")

    def request_rollback(self, year):
        with self.lock:
            if self.busy():
                return False
            return self._dispatch("rollback", f"ROLLBACK {int(year)}")

    def request_export(self):
        with self.lock:
            if self.busy():
                return False
            return self._dispatch("export", "EXPORT")

    # -- état ----------------------------------------------------------
    def next_year(self):
        years = self.years_fn()
        if years:
            return years[-1] + 1
        return self.ready_a

    def is_next_season_folder(self, folder):
        nxt = self.next_year()
        return nxt is not None and season_folder(nxt) == folder

    def _log_tail(self, year, max_lines=25, max_bytes=6000):
        if year is not None:
            path = os.path.join(self.workdir, "logs", f"saison_{year}_{year + 1}.log")
            try:
                with open(path, "rb") as f:
                    f.seek(0, os.SEEK_END)
                    f.seek(max(0, f.tell() - max_bytes))
                    lines = f.read().decode("utf-8", "replace").splitlines()
                return "\n".join(lines[-max_lines:])
            except OSError:
                pass
        return "\n".join(list(self.console)[-max_lines:])

    def status(self):
        with self.lock:
            phase = self.phase
            year = self.running_year or self.next_year()
            label = {
                "booting": "Démarrage du moteur de simulation (chargement de la base et de la dernière sauvegarde)...",
                "running": f"Simulation de la saison {year}/{year + 1} en cours..." if year else "Simulation en cours...",
                "rollback": "Retour en arrière en cours...",
                "export": "Export des records finaux en cours...",
            }.get(phase, "")
            if phase == "booting" and self.want == "running" and year:
                label = f"Démarrage du moteur puis simulation de la saison {year}/{year + 1}..."
            started = self.season_started or self.task_started
            years = self.years_fn()
            latest = years[-1] if years else None
            return {
                "phase": phase,
                "busy": self.busy(),
                "label": label,
                "next_year": self.next_year(),
                "elapsed": (time.time() - started) if (started and self.busy()) else 0,
                "last_duration": self.durations[-1] if self.durations else None,
                "log": self._log_tail(year if phase == "running" else None),
                "error": self.error,
                "message": self.message,
                "years": years,
                "latest_url": f"/{quote(season_folder(latest))}/{season_main_page(latest)}" if latest else "/",
            }


# ------------------------------------------------------------------
# Pages "maison" (accueil, erreurs) : même thème que les rapports
# ------------------------------------------------------------------
_EXTRA_CSS = """
.btn { border: 0; cursor: pointer; font-family: inherit; }
.sim-panel { text-align: center; margin: 22px 0 6px; }
.sim-panel .hint { margin-top: 10px; }
.notice { border-left: 4px solid #4C72B0; }
.notice-error { border-left-color: #C44E52; }
pre.log { text-align: left; white-space: pre-wrap; font-size: 12px; line-height: 1.45; color: #b9c2d4;
          background: #0f1115; border-radius: 6px; padding: 10px 12px; max-height: 340px; overflow: auto; }
.tools-row { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.tools-row label { color: #9aa0ab; font-size: 13px; white-space: nowrap; }
"""


# ------------------------------------------------------------------
# v11.9.0 : barre de recherche globale (joueur, club, coach), injectée dans toutes les pages servies
# ------------------------------------------------------------------
_SEARCH_CSS = r"""
body { padding-top: 52px !important; }
#pf-search { position: fixed; top: 0; left: 0; right: 0; height: 52px; z-index: 9999; box-sizing: border-box;
  display: flex; align-items: center; gap: 14px; padding: 0 16px; background: rgba(15,17,21,.96);
  border-bottom: 1px solid #262a33; font-family: -apple-system, Segoe UI, Roboto, sans-serif; }
#pf-search a.pf-nav { color: #8fb4ff; text-decoration: none; font-size: 13px; white-space: nowrap; }
#pf-search a.pf-nav:hover { text-decoration: underline; }
.pf-wrap { position: relative; flex: 1; max-width: 560px; margin: 0 auto; }
#pf-q { width: 100%; box-sizing: border-box; padding: 8px 40px 8px 12px; border-radius: 8px; border: 1px solid #2f3541;
  background: #171a20; color: #e8e8ec; font-size: 14px; font-family: inherit; outline: none; }
#pf-q:focus { border-color: #4C72B0; }
.pf-kbd { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); font-size: 11px; color: #9aa0ab;
  border: 1px solid #2f3541; border-radius: 4px; padding: 1px 6px; pointer-events: none; }
#pf-results { display: none; position: absolute; top: calc(100% + 6px); left: 0; right: 0; background: #171a20;
  border: 1px solid #2f3541; border-radius: 8px; max-height: 70vh; overflow: auto; box-shadow: 0 12px 30px rgba(0,0,0,.5); }
.pf-r { display: flex; align-items: center; gap: 10px; padding: 8px 12px; text-decoration: none; color: #e8e8ec;
  font-size: 14px; border-bottom: 1px solid #20242c; }
.pf-r.sel { background: #232936; }
.pf-b { flex: none; width: 74px; text-align: center; font-size: 11px; font-weight: 600; border-radius: 4px; padding: 2px 0; }   /* v12.6.1 : 64 -> 74 px (libellés « Compét. U21 ») */
.pf-b-j { background: #1f4a75; color: #8fc1ff; }
.pf-b-c { background: #1e5c3a; color: #7de3a5; }
.pf-b-e { background: #5c3a1e; color: #e3b07d; }
.pf-b-n { background: #4a2f6b; color: #c9a8f0; }   /* v11.9.0 : nation */
.pf-b-t { background: #6b5a1a; color: #f0d77a; }   /* v11.9.0 : compétition */
.pf-b-l { background: #1a5c5c; color: #7de0e0; }   /* v11.9.0 : championnat */
.pf-b-u { background: #6b2f4a; color: #f0a8c9; }   /* v12.6.1 : sélection U21 */
.pf-b-v { background: #6b4a1a; color: #f0c98a; }   /* v12.6.1 : compétition / championnat U21, Youth League */
.pf-n { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pf-i { color: #9aa0ab; font-size: 12px; white-space: nowrap; max-width: 42%; overflow: hidden; text-overflow: ellipsis; }
.pf-empty { padding: 12px; color: #9aa0ab; font-size: 13px; }
@media (max-width: 640px) { .pf-kbd, .pf-nav-season { display: none; } }
"""

_SEARCH_JS = r"""
(function () {
  var FOLDER = __FOLDER__, YEAR = __YEAR__;
  var DIRS = {j: "players", c: "clubs", e: "coaches"};
  var LABELS = {j: "Joueur", c: "Club", e: "Coach", n: "Nation", t: "Compét.", l: "Champ.", u: "Sél. U21", v: "Compét. U21"};   // v11.9.0 : + nation, compétition, championnat ; v12.6.1 : + sélection U21, compétition U21
  var PRIO = {c: 0, n: 1, u: 2, t: 3, v: 4, l: 5, e: 6, j: 7};   // v12.6.1 : + u, v
  var input = document.getElementById("pf-q"), list = document.getElementById("pf-results");
  if (!input || !list) return;
  var data = null, loading = null, sel = -1, shown = [];

  // minuscules, sans accents ni ponctuation (les lettres sans décomposition Unicode sont traitées à part)
  var SPECIAL = {"ø": "o", "ł": "l", "đ": "d", "ß": "ss", "æ": "ae", "œ": "oe", "ı": "i", "ð": "d", "þ": "th"};
  function norm(t) {
    t = t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
    t = t.replace(/[øłđßæœıðþ]/g, function (c) { return SPECIAL[c]; });
    return t.replace(/[^a-z0-9]+/g, " ").trim();
  }

  function load() {
    if (data) return Promise.resolve(data);
    if (!loading) {
      loading = fetch("/recherche.json?s=" + YEAR, {cache: "no-store"})
        .then(function (r) { return r.json(); })
        .then(function (j) {
          data = j.d.map(function (e) {
            var q = norm(e[1]);
            return {k: e[0], n: e[1], s: e[2], i: e[3], q: q, w: q.split(" ")};
          });
          return data;
        })
        .catch(function () { loading = null; return null; });
    }
    return loading;
  }

  function search(text) {
    var nq = norm(text);
    if (!nq || !data) return [];
    var toks = nq.split(" "), out = [];
    for (var i = 0; i < data.length; i++) {
      var e = data[i], sc = -1;
      if (e.q === nq) sc = 0;
      else if (e.q.indexOf(nq) === 0) sc = 1;
      else {
        var ok = true;
        for (var t = 0; t < toks.length && ok; t++) {
          var hit = false;
          for (var w = 0; w < e.w.length; w++) { if (e.w[w].indexOf(toks[t]) === 0) { hit = true; break; } }
          ok = hit;
        }
        if (ok) sc = 2;
        else {
          ok = true;
          for (var t2 = 0; t2 < toks.length && ok; t2++) { ok = e.q.indexOf(toks[t2]) !== -1; }
          if (ok) sc = 3;
        }
      }
      if (sc >= 0) out.push([sc, e]);
    }
    out.sort(function (a, b) {
      return (a[0] - b[0]) || (PRIO[a[1].k] - PRIO[b[1].k]) || (a[1].q.length - b[1].q.length) ||
             (a[1].q < b[1].q ? -1 : a[1].q > b[1].q ? 1 : 0);
    });
    return out.slice(0, 12).map(function (x) { return x[1]; });
  }

  // v11.9.0 : nations / compétitions / championnats portent le chemin complet de la page (ex. "comp_apercu/wc.html")
  function href(e) {
    var base = "/" + encodeURIComponent(FOLDER) + "/";
    return DIRS[e.k] ? base + DIRS[e.k] + "/" + e.s + ".html" : base + e.s;
  }

  function mark() {
    var rows = list.querySelectorAll(".pf-r");
    for (var i = 0; i < rows.length; i++) rows[i].classList.toggle("sel", i === sel);
    if (rows[sel]) rows[sel].scrollIntoView({block: "nearest"});
  }

  function message(text) {
    list.textContent = "";
    var d = document.createElement("div"); d.className = "pf-empty"; d.textContent = text;
    list.appendChild(d); list.style.display = "block"; shown = []; sel = -1;
  }

  function render() {
    var text = input.value;
    if (!norm(text)) { list.style.display = "none"; shown = []; sel = -1; return; }
    if (!data) { message(loading ? "Chargement de l'index..." : "Index indisponible."); return; }
    shown = search(text);
    if (!shown.length) { message("Aucun résultat pour « " + text.trim() + " »"); return; }
    list.textContent = "";
    shown.forEach(function (e, idx) {
      var a = document.createElement("a"); a.className = "pf-r"; a.href = href(e);
      var b = document.createElement("span"); b.className = "pf-b pf-b-" + e.k; b.textContent = LABELS[e.k];
      var n = document.createElement("span"); n.className = "pf-n"; n.textContent = e.n;
      a.appendChild(b); a.appendChild(n);
      if (e.i) { var i = document.createElement("span"); i.className = "pf-i"; i.textContent = e.i; a.appendChild(i); }
      a.addEventListener("mousemove", function () { if (sel !== idx) { sel = idx; mark(); } });
      list.appendChild(a);
    });
    sel = 0; mark(); list.style.display = "block";
  }

  input.addEventListener("focus", function () { load().then(render); });
  input.addEventListener("input", function () {
    if (data) { render(); return; }
    render();            // affiche « Chargement... » en attendant l'index
    load().then(render);
  });
  input.addEventListener("keydown", function (ev) {
    if (ev.key === "ArrowDown" && shown.length) { ev.preventDefault(); sel = (sel + 1) % shown.length; mark(); }
    else if (ev.key === "ArrowUp" && shown.length) { ev.preventDefault(); sel = (sel - 1 + shown.length) % shown.length; mark(); }
    else if (ev.key === "Enter" && shown.length) { ev.preventDefault(); location.href = href(shown[Math.max(sel, 0)]); }
    else if (ev.key === "Escape") { list.style.display = "none"; input.blur(); }
  });
  // un clic en dehors referme la liste ; un clic dans la liste ne fait pas perdre le focus avant la navigation
  document.addEventListener("mousedown", function (ev) {
    if (!document.getElementById("pf-search").contains(ev.target)) list.style.display = "none";
  });
  input.addEventListener("click", function () { if (data && norm(input.value)) render(); });
  // raccourcis : « / » ou Ctrl/Cmd+K pour aller dans la barre de recherche
  document.addEventListener("keydown", function (ev) {
    var tag = (ev.target && ev.target.tagName || "").toLowerCase();
    var typing = tag === "input" || tag === "textarea" || tag === "select" || (ev.target && ev.target.isContentEditable);
    if ((ev.key === "k" || ev.key === "K") && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); input.focus(); input.select(); }
    else if (ev.key === "/" && !typing && !ev.ctrlKey && !ev.metaKey && !ev.altKey) { ev.preventDefault(); input.focus(); input.select(); }
  });
  // l'index est préchargé dès que la page est au repos : la recherche est instantanée au premier caractère
  setTimeout(load, 600);
})();
"""


def _with_search(page, year):
    """v11.9.0 : insère la barre de recherche globale (fixe, en haut) dans une page HTML (str ou octets) de la
    saison `year` ; les résultats pointent vers les fiches de CETTE saison."""
    if year is None:
        return page
    if isinstance(page, str):
        page = page.encode("utf-8")
    folder = season_folder(year)
    main = f"/{quote(folder)}/{season_main_page(year)}"
    js = _SEARCH_JS.replace("__FOLDER__", json.dumps(folder)).replace("__YEAR__", str(int(year)))
    widget = (
        f"<style>{_SEARCH_CSS}</style>"
        '<div id="pf-search">'
        '<a class="pf-nav" href="/" title="Toutes les saisons">&#8962; Accueil</a>'
        f'<a class="pf-nav pf-nav-season" href="{main}">Saison {year}/{year + 1}</a>'
        '<div class="pf-wrap">'
        '<input id="pf-q" type="search" autocomplete="off" spellcheck="false" '
        'placeholder="Rechercher un joueur, un club, un coach, une nation, une compétition..." aria-label="Recherche globale"/>'
        '<span class="pf-kbd">/</span>'
        '<div id="pf-results"></div></div></div>'
        f"<script>{js}</script>"
    ).encode("utf-8")
    idx = page.rfind(b"</body>")
    if idx == -1:
        return page + widget
    return page[:idx] + widget + page[idx:]


def _shell(title, body):
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"/><title>{html.escape(title)}</title>
<style>{_rg._CSS}{_EXTRA_CSS}</style></head>
<body><div class="container">{body}
<footer>ProFootball — visualiseur local</footer></div></body></html>"""


def _sim_panel(sim):
    """Bloc « simulation » de la page d'accueil : bouton, erreur éventuelle, message."""
    st = sim.status()
    parts = []
    if st["error"]:
        parts.append(
            '<div class="card notice notice-error"><h3>La simulation a rencontré une erreur</h3>'
            f'<pre class="log">{html.escape(st["error"])}</pre>'
            '<p class="award-meta">Les saisons déjà simulées sont intactes. « Réessayer » relance le moteur '
            'depuis la dernière sauvegarde.</p></div>')
    if st["message"]:
        parts.append(f'<div class="card notice"><p>{html.escape(st["message"])}</p></div>')
    if st["busy"]:
        button = '<a class="next-season-link" href="/simulation">Simulation en cours — voir l\'avancement</a>'
        hint = html.escape(st["label"])
    else:
        nxt = st["next_year"]
        text = f"Simuler la saison {nxt}/{nxt + 1}" if nxt else "Simuler la première saison"
        if st["error"]:
            text = "Réessayer : " + text[0].lower() + text[1:]
        button = f'<a class="next-season-link" href="/simuler">{text} &rarr;</a>'
        hint = ("Le moteur de simulation démarre en arrière-plan : tu peux déjà cliquer, la saison partira dès qu'il est prêt."
                if st["phase"] == "booting" else "")
    parts.append(f'<div class="sim-panel">{button}<div class="award-meta hint">{hint}</div></div>')
    return "".join(parts)


def _tools_panel(store, sim):
    years = store.years()
    if sim is None or not years:
        return ""
    options = "".join(
        f'<option value="{y}"{" selected" if y == (years[-2] if len(years) > 1 else years[-1]) else ""}>'
        f'{y}/{y + 1}</option>' for y in reversed(years))
    return f"""
    <h2>Outils</h2>
    <div class="card">
      <form class="tools-row" method="post" action="/retour"
            onsubmit="return confirm('Revenir en arrière supprime définitivement les saisons simulées après celle choisie. Continuer ?');">
        <label for="ry">Revenir à la fin de la saison</label>
        <select class="league-select" id="ry" name="year">{options}</select>
        <button class="next-season-link btn" type="submit">Revenir</button>
      </form>
    </div>
    <div class="card">
      <form class="tools-row" method="post" action="/export"
            onsubmit="return confirm('Exporter les fichiers de records finaux (save1/*.txt) ? Le moteur de simulation s\\'arrêtera puis redémarrera tout seul au prochain « Saison suivante ».');">
        <span class="award-meta" style="flex:1;min-width:220px">Exporter les records finaux (save1/*.txt) à partir de la dernière saison simulée.</span>
        <button class="next-season-link btn" type="submit">Exporter les records</button>
      </form>
    </div>"""


def home_page(store, sim=None):
    years = store.years()
    panel = _sim_panel(sim) if sim is not None else ""
    if not years:
        body = f"""
        <h1>ProFootball — saisons simulées</h1>
        <div class="card"><p>Aucune saison simulée pour l'instant.</p>
        <p class="award-meta">{"Clique sur le bouton ci-dessous pour simuler la première saison." if sim is not None else
        "Lance le viewer sans --no-sim pour simuler des saisons."}</p></div>{panel}"""
        return _shell("ProFootball", body)
    cards = []
    for y in reversed(years):
        path = checkpoint_file(store.workdir, y)
        size_mb = os.path.getsize(path) / (1024 * 1024)
        saved = time.strftime("%d/%m/%Y %H:%M", time.localtime(os.path.getmtime(path)))
        href = f"/{quote(season_folder(y))}/{season_main_page(y)}"
        cards.append(
            f'<a class="card card-link" href="{href}"><span class="click-hint">Ouvrir &rarr;</span>'
            f"<b>Saison {y}/{y + 1}</b><br/>"
            f'<span class="award-meta">sauvegarde : {size_mb:.1f}&nbsp;Mo &middot; {saved}</span></a>'
        )
    body = f"""
    <h1>ProFootball — saisons simulées</h1>
    <div class="subtitle">{len(years)} saison(s) sauvegardée(s). Les pages sont construites au moment où tu cliques.</div>
    {panel}
    <div class="grid-2">{"".join(cards)}</div>{_tools_panel(store, sim)}"""
    return _shell("ProFootball", body)


_PROGRESS_JS = """
const TASK = "__TASK__";
const el = (id) => document.getElementById(id);
const fmt = (t) => { t = Math.round(t); const m = Math.floor(t / 60), s = t % 60;
                     return m ? m + " min " + String(s).padStart(2, "0") + " s" : s + " s"; };
async function tick() {
  let s;
  try { s = await (await fetch("/simulation/status", {cache: "no-store"})).json(); }
  catch (e) { el("detail").textContent = "Connexion au viewer perdue, nouvelle tentative..."; return setTimeout(tick, 2000); }
  if (s.phase === "error") {
    el("title").textContent = "La simulation a rencontré une erreur";
    el("detail").textContent = "";
    el("spinner").style.display = "none";
    el("log").textContent = s.error || "";
    el("retry").style.display = "inline-block";
    return;
  }
  if (s.busy) {
    el("title").textContent = s.label;
    el("detail").textContent = "Temps écoulé : " + fmt(s.elapsed) +
      (s.last_duration ? " · la saison précédente a pris " + fmt(s.last_duration) : "");
    el("log").textContent = s.log || "";
    el("log").scrollTop = el("log").scrollHeight;
    return setTimeout(tick, 1500);
  }
  location.href = (TASK === "season" && s.latest_url) ? s.latest_url : "/";
}
tick();
"""


def progress_page(task="season"):
    """Page d'attente : interroge /simulation/status et ouvre la saison une fois terminée."""
    body = f"""
    <a class="back-link" href="/">&larr; Toutes les saisons</a>
    <h1>Simulation</h1>
    <div class="card">
      <h3 id="title">Chargement...</h3>
      <div class="award-meta" id="detail"></div>
      <div id="spinner" class="award-meta" style="margin:8px 0">La page s'ouvrira toute seule à la fin de la simulation.</div>
      <pre class="log" id="log"></pre>
      <p><a id="retry" class="next-season-link" style="display:none" href="/simuler">Réessayer</a></p>
    </div>
    <script>{_PROGRESS_JS.replace("__TASK__", task)}</script>"""
    return _shell("Simulation en cours", body)


def message_page(title, text, code_block=None):
    extra = f"<pre style='white-space:pre-wrap;font-size:12px;overflow:auto'>{html.escape(code_block)}</pre>" if code_block else ""
    body = f"""
    <a class="back-link" href="/">&larr; Toutes les saisons</a>
    <h1>{html.escape(title)}</h1>
    <div class="card"><p>{text}</p>{extra}</div>"""
    return _shell(title, body)


# ------------------------------------------------------------------
# Serveur HTTP
# ------------------------------------------------------------------
_LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


class Handler(BaseHTTPRequestHandler):
    server_version = "ProFootballViewer/1.1"
    store = None  # injecté dans main()
    sim = None    # SimController, ou None avec --no-sim

    def log_message(self, fmt, *args):  # on journalise nous-mêmes (voir _send)
        pass

    def _send(self, code, data, started=None, ctype="text/html; charset=utf-8"):
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)
        if started is not None and not self.path.startswith("/simulation/status"):
            print(f"[viewer] {code} {unquote(self.path)} ({time.time() - started:.2f} s)", flush=True)

    def _redirect(self, location, code=302):
        self.send_response(code)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _guard(self, fn, started):
        try:
            fn(started)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # le navigateur a fermé la connexion (clic sur un autre lien)
        except Exception:  # noqa: BLE001 - on affiche l'erreur dans le navigateur, c'est fait pour déboguer
            tb = traceback.format_exc()
            print(tb, flush=True)
            try:
                self._send(500, message_page(
                    "Erreur pendant la génération de la page",
                    "Une exception s'est produite ; la trace complète est aussi dans la console.", tb), started)
            except Exception:  # noqa: BLE001
                pass

    def do_GET(self):
        self._guard(self._route, time.time())

    do_HEAD = do_GET

    def do_POST(self):
        self._guard(self._route_post, time.time())

    def _host_ok(self):
        """Refuse les requêtes dont le Host n'est pas local (protection contre le DNS rebinding)."""
        host = (self.headers.get("Host") or "").lower()
        return (urlsplit("//" + host).hostname or "") in _LOCAL_HOSTS

    def _origin_ok(self):
        """Un POST doit venir d'une page du viewer lui-même, pas d'un autre site ouvert dans le navigateur."""
        origin = self.headers.get("Origin")
        return not origin or (urlsplit(origin).hostname or "").lower() in ("127.0.0.1", "localhost", "::1")

    # -- GET -----------------------------------------------------------
    def _route(self, started):
        if not self._host_ok():
            self._send(403, message_page("Accès refusé", "Ce viewer n'est accessible que depuis cette machine."), started)
            return
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if path == "/recherche.json":   # v11.9.0 : index de la barre de recherche globale
            try:
                ry = int(parse_qs(parsed.query).get("s", [""])[0])
            except ValueError:
                ry = None
            if ry not in self.store.years():
                self._send(404, json.dumps({"d": []}), started, "application/json; charset=utf-8")
            else:
                self._send(200, self.store.search_json(ry), started, "application/json; charset=utf-8")
            return
        if path in ("", "/"):
            years = self.store.years()   # v11.9.0 : la page d'accueil a aussi la barre de recherche (dernière saison)
            self._send(200, _with_search(home_page(self.store, self.sim), years[-1] if years else None), started)
            return

        sim = self.sim
        if path == "/simulation/status" and sim is not None:
            self._send(200, json.dumps(sim.status()), started, "application/json; charset=utf-8")
            return
        if path == "/simulation" and sim is not None:
            task = "other" if parse_qs(parsed.query).get("task") == ["other"] else "season"
            self._send(200, progress_page(task), started)
            return
        if path == "/simuler" and sim is not None:  # bouton de la page d'accueil
            sim.request_next()
            self._redirect("/simulation")
            return

        parts = [p for p in path.split("/") if p != ""]
        folder = parts[0]
        year = self.store.folder_to_year().get(folder)
        relpath = "/".join(parts[1:])
        if year is None:
            # Bouton « Saison suivante » de la dernière saison : le lien pointe vers une saison qui
            # n'existe pas encore -> on la simule, et la page d'avancement ouvre la saison à la fin.
            if sim is not None and sim.is_next_season_folder(folder) \
                    and relpath in ("", season_main_page(sim.next_year())):
                sim.request_next()
                self._send(200, progress_page("season"), started)
                return
            self._send(404, message_page(
                "Saison introuvable",
                f"Il n'y a pas de sauvegarde pour « {html.escape(folder)} ». "
                "Cette saison n'est pas encore simulée : utilise le bouton « Saison suivante » de la dernière saison."), started)
            return
        if not relpath:
            self._redirect(f"/{quote(folder)}/{season_main_page(year)}")
            return
        data = self.store.render(year, relpath)
        if data is None:
            self._send(404, message_page("Page introuvable", f"Cette saison ne contient pas de page « {html.escape(relpath)} »."), started)
            return
        self._send(200, _with_search(data, year), started)   # v11.9.0 : barre de recherche globale

    # -- POST (retour en arrière, export) -------------------------------
    def _route_post(self, started):
        if not (self._host_ok() and self._origin_ok()):
            self._send(403, message_page("Accès refusé", "Requête refusée (origine non autorisée)."), started)
            return
        length = int(self.headers.get("Content-Length") or 0)
        form = parse_qs(self.rfile.read(length).decode("utf-8", "replace")) if length else {}
        path = unquote(urlsplit(self.path).path)
        sim = self.sim
        if sim is None:
            self._send(404, message_page("Simulation désactivée", "Le viewer a été lancé avec --no-sim."), started)
            return
        if path == "/simuler":
            sim.request_next()
            self._redirect("/simulation", 303)
        elif path == "/retour":
            try:
                target = int(form.get("year", [""])[0])
            except ValueError:
                target = None
            if target not in self.store.years():
                self._send(400, message_page("Retour impossible", "Saison inconnue : aucune sauvegarde pour cette année."), started)
            elif not sim.request_rollback(target):
                self._send(409, message_page("Retour impossible", "Une opération est déjà en cours : attends qu'elle se termine."), started)
            else:
                self._redirect("/simulation?task=other", 303)
        elif path == "/export":
            if not sim.request_export():
                self._send(409, message_page("Export impossible", "Une opération est déjà en cours : attends qu'elle se termine."), started)
            else:
                self._redirect("/simulation?task=other", 303)
        else:
            self._send(404, message_page("Page introuvable", "Adresse inconnue."), started)


def pick_server(port, tries=10):
    last = None
    for p in range(port, port + tries):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            srv.daemon_threads = True
            return srv, p
        except OSError as exc:
            last = exc
    sys.exit(f"Impossible d'ouvrir un port entre {port} et {port + tries - 1} : {last}")


def main():
    ap = argparse.ArgumentParser(description="Visualiseur local des saisons ProFootball (pages générées à la demande, simulation pilotée depuis le navigateur).")
    ap.add_argument("--workdir", default=DEFAULT_WORKDIR, help="dossier de travail de la simulation (défaut : simulation_workdir/)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur automatiquement")
    ap.add_argument("--latest", action="store_true", help="ouvrir directement la dernière saison simulée")
    ap.add_argument("--cache-seasons", type=int, default=2, help="nombre de saisons gardées en mémoire (défaut : 2)")
    ap.add_argument("--no-sim", action="store_true", help="consultation seule : ne lance pas le moteur de simulation")
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

    workdir = os.path.abspath(args.workdir)
    ensure_workdir(workdir)
    sim = None
    server = None
    try:
        if not args.no_sim:
            # Le moteur démarre tout de suite, en parallèle du chargement du viewer : quand tu cliques
            # sur « Saison suivante », il est déjà prêt.
            sim = SimController(workdir, years_fn=lambda: _ss.list_checkpoints(workdir))
            sim.start()
        bootstrap(workdir)
        store = SeasonStore(workdir, max_loaded=args.cache_seasons)
        Handler.store = store
        Handler.sim = sim

        server, port = pick_server(args.port)
        url = f"http://127.0.0.1:{port}/"
        years = store.years()
        if args.latest and years:
            y = years[-1]
            url += f"{quote(season_folder(y))}/{season_main_page(y)}"
        print("=" * 66)
        print(f"ProFootball viewer — {len(years)} saison(s) sauvegardée(s)")
        print(f"Dossier de travail : {workdir}")
        print(f"Simulation : {'désactivée (--no-sim)' if sim is None else 'pilotée depuis le navigateur'}")
        print(f"Adresse : {url}")
        print("Ctrl+C pour arrêter.")
        print("=" * 66, flush=True)
        if not args.no_browser:
            threading.Timer(0.6, webbrowser.open, args=(url,)).start()
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du viewer.")
    finally:
        if server is not None:
            server.server_close()
        if sim is not None:
            sim.shutdown()


if __name__ == "__main__":
    main()