"""Spor as an ordinary app: an icon in the app menu, a settings window, no command lines.

  spor install-app [--autostart]   puts Spor in the app menu (and, if asked, starts it at login)
  spor app                         what the icon runs: starts with the saved settings, one copy at a time
  spor settings                    the settings window

Settings live in ~/.config/spor/settings.json. Keys for cloud models are still saved with `spor key`,
typed in a terminal and never shown.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import shutil
import tempfile
import threading
import time
import subprocess
import sys
from pathlib import Path

APP_ID = "org.spor.Spor"
ROOT = Path(__file__).resolve().parent.parent
CONF = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "spor"
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
SETTINGS = CONF / "settings.json"
LOG = DATA / "spor" / "app.log"

DEFAULTS = {
    "mode": "drive",              # drive: it does the work; guide: it only points at the next step
    "model": "deepseek",          # a cloud service saved with `spor key`, "local" for the model on this computer, "none": local commands only
    "mouse_speed": "fast",        # how the pointer moves: deliberate, balanced or fast (it jumps there)
    "echo_cancel": "auto",        # talk over Spor: auto, load (PipeWire's echo cancellation for the session), off
    "grounding": "auto",          # finding things by look: auto, local (never a cloud model just to point), verify
    "service": "",                # which saved cloud service first; "" = the one that answered last
    "api_model": "deepseek-v4.1-flash-1214-free",   # the free model at the main service (its paid ones cost money)
    "browser": "ask",             # ask / mine / separate
    "hide_open_windows": True,    # programs open when Spor starts stay hidden from the model
    "mic": "",                    # "" = the system default
    "speak": True,                # say answers out loud
    "start_at_login": False,
    "trust_my_words": False,      # old switch: the same as access "normal"
    "access": "",                 # careful / normal / full ("" = from trust_my_words)
    "phone": False,               # control Spor from a phone on the same Wi-Fi (pair once with a QR code)
    "phone_screen": True,         # the phone may see the screen (windows hidden from the model stay hidden)
    "voice": "af_heart",          # Spor's voice while it is made on this computer (Kokoro); a service has its own: remote_speech.py
    "voice_speed": 1.05,
    "listen_for_name": True,      # off: the microphone is open only while you talk with the key (Meta+Shift+Space)
    "listening": "quick",         # the model on this computer: quick, or exact: hears better, but needs 1.5 GB of memory (speech.py)
    "welcomed": False,            # the welcome window was gone through once
    "island_theme": "auto",      # the island's look: light, dark, or auto (like the desktop)
    "memory_vault": "",           # an Obsidian vault (any folder) for long memory; "" = none
}

ICONS = Path(__file__).with_name("icons")
ICON = (ICONS / "spor.svg").read_text(encoding="utf-8")
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def kind_of(name: str | None) -> str:
    """How it listens: "quick" or "exact"; settings from before 22 December 2026 name a Whisper model. It is here, not in speech.py,
    because the island reads the settings, too, and speech.py brings numpy along."""
    return name if name in ("quick", "exact") else "exact" if re.match(r"small|medium|large|turbo|distil", name or "") else "quick"


def load() -> dict:
    try:
        saved = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {**DEFAULTS, **{k: v for k, v in (saved.items() if isinstance(saved, dict) else ()) if k in DEFAULTS and _fits(k, v)}}


def _fits(k: str, v) -> bool:
    """A damaged or hand-made file: what makes no sense counts as the default, so a click on the icon always starts Spor."""
    if isinstance(DEFAULTS[k], bool):
        return isinstance(v, bool)
    if isinstance(DEFAULTS[k], float):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and 0.3 <= v <= 3
    return isinstance(v, str)


def save(s: dict):
    CONF.mkdir(parents=True, exist_ok=True)
    new = SETTINGS.with_suffix(f".{os.getpid()}.new")       # beside it, then in its place: a full disk leaves the old ones as they were
    try:
        new.write_text(json.dumps({k: s.get(k, DEFAULTS[k]) for k in DEFAULTS}, indent=1), encoding="utf-8")
        os.replace(new, SETTINGS)
    finally:
        new.unlink(missing_ok=True)
    set_autostart(bool(s.get("start_at_login")))


def change(**kw) -> dict:
    """Saves these settings and no others: another window, or the installer, may have changed those meanwhile. Returns what is saved now."""
    s = {**load(), **kw}
    save(s)
    return s


def start_args(s: dict) -> list[str]:
    """The `spor start` options these settings mean."""
    args = ["start", "--mode", s["mode"]]
    if s["model"] == "none":
        args += ["--model", "none"]           # "Skip for now" in the welcome window: local commands only
    elif s["model"] and s["model"] != "local":
        args += ["--model", s["model"]]
        if s.get("api_model"):              # only the main key's service uses it
            args += ["--api-model", s["api_model"]]
        if s.get("service"):
            args += ["--service", s["service"]]
    if s["browser"] == "mine":
        args.append("--my-browser")
    elif s["browser"] == "separate":
        args.append("--separate-browser")
    if s["hide_open_windows"]:
        args.append("--hide-open-windows")
    if s["mic"]:
        args += ["--mic", s["mic"]]
    if not s.get("listen_for_name", True):
        args.append("--talk-key-only")
    if not s["speak"]:
        args.append("--no-voice")
    access = s.get("access") or ("normal" if s.get("trust_my_words") else "")
    if access:
        args += ["--access", access]
    if s.get("voice", "af_heart") != "af_heart":
        args += ["--voice", s["voice"]]
    if abs(float(s.get("voice_speed", 1.05)) - 1.05) > 1e-6:
        args += ["--voice-speed", str(s["voice_speed"])]
    if kind_of(s.get("listening")) != "quick":
        args += ["--stt", "exact"]
    if s.get("mouse_speed", "fast") in ("deliberate", "balanced"):
        args += ["--mouse-speed", s["mouse_speed"]]
    if s.get("echo_cancel", "auto") in ("load", "off"):
        args += ["--echo-cancel", s["echo_cancel"]]
    if s.get("grounding", "auto") in ("local", "verify"):
        args += ["--grounding", s["grounding"]]
    if s.get("phone"):
        args.append("--phone")
        if not s.get("phone_screen", True):
            args.append("--phone-no-screen")
    return args


# ---------- the app menu ----------
def _exec(sub: str) -> str:
    """The menu's command lines have rules of their own: a path with a space or a special character goes in quotes, a % is written twice."""
    py = sys.executable.replace("%", "%%")
    if re.search(r"""[^\w./:%@+=,-]""", py):
        py = '"' + re.sub(r'(["`$\\])', r"\\\1", py).replace("\\", "\\\\") + '"'       # once for the command line, once more for the file
    return f"{py} -m spor.cli {sub}"


def desktop_entry() -> str:
    return ("[Desktop Entry]\nType=Application\nName=Spor\nGenericName=Voice computer helper\n"
            "Comment=Say \"Hey Spor, ...\" and it does it on your computer\n"
            f"Exec={_exec('app')}\nPath={ROOT}\nIcon={APP_ID}\nTerminal=false\nCategories=Utility;Accessibility;\n"
            "Keywords=voice;assistant;agent;computer use;\nStartupNotify=false\nActions=settings;\n\n"
            "[Desktop Action settings]\nName=Spor settings\n"
            f"Exec={_exec('settings')}\n")


def install(autostart: bool | None = None, log=print):
    apps = DATA / "applications"
    hicolor = DATA / "icons" / "hicolor"
    icons = hicolor / "scalable" / "apps"
    apps.mkdir(parents=True, exist_ok=True)
    icons.mkdir(parents=True, exist_ok=True)
    (icons / f"{APP_ID}.svg").write_text(ICON, encoding="utf-8")
    sym = hicolor / "symbolic" / "apps"
    sym.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ICONS / "spor-symbolic.svg", sym / f"{APP_ID}-symbolic.svg")
    for n in ICON_SIZES:          # some menus and docks pick a drawn size over the scalable one
        d = hicolor / f"{n}x{n}" / "apps"
        d.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ICONS / f"spor-{n}.png", d / f"{APP_ID}.png")
    (apps / f"{APP_ID}.desktop").write_text(desktop_entry(), encoding="utf-8")
    if not SETTINGS.exists():
        save(DEFAULTS)
    if autostart is not None:
        s = load()
        s["start_at_login"] = autostart
        save(s)
    for cmd in (["update-desktop-database", str(apps)], ["gtk-update-icon-cache", "-qtf", str(hicolor)],
                ["kbuildsycoca6"]):
        if shutil.which(cmd[0]):
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    log(f"Spor is in your app menu (search for \"Spor\"). Settings: {SETTINGS}")


def set_autostart(on: bool):
    f = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / f"{APP_ID}.desktop"
    if on:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(desktop_entry() + "X-KDE-autostart-after=panel\n", encoding="utf-8")
    elif f.exists():
        f.unlink()


def notify(text: str):
    """A desktop notification, sent off without waiting: where no notification service runs, notify-send hangs."""
    print("spor: " + text, flush=True)
    if shutil.which("notify-send"):
        try:
            subprocess.Popen(["notify-send", "-a", "Spor", "-i", APP_ID, "Spor", text], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass


# ---------- running copy ----------
def _lock(f):
    """Hold the lock file, or OSError if another copy holds it."""
    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(f):
    fcntl.flock(f, fcntl.LOCK_UN)


PID = DATA / "spor" / "app.pid"


def running_pid() -> int | None:
    """The process id of the Spor that runs now, or None."""
    lockf = LOG.parent / "app.lock"
    if not lockf.exists():
        return None
    with open(lockf, "a") as f:
        try:
            _lock(f)
            _unlock(f)
            return None                    # nobody holds it
        except OSError:
            pass
    try:
        return int(PID.read_text().strip())
    except (OSError, ValueError):
        return -1                          # running, pid unknown


def _named():
    """This copy can be found from now on. A second click on the icon sends it SIGUSR1 ("show your island"); until there is an island
    that has to do nothing. 22 December 2026: nobody handled it while Spor was starting, and an unhandled SIGUSR1 ends a program:
    two quick clicks on the icon, and nothing was running."""
    import signal
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGUSR1, signal.SIG_IGN)
    with contextlib.suppress(OSError):       # a full disk
        PID.write_text(str(os.getpid()))


def claim_running():
    """For `spor start` from a terminal: take the same lock as the app, so that `spor quit` finds this copy and
    a second one does not start beside it. True: the app in this process holds it already. None: another copy runs.
    Otherwise the open lock file, which must stay open while Spor runs."""
    if running_pid() == os.getpid():        # the lock is really held, not only named in an old pid file
        return True
    LOG.parent.mkdir(parents=True, exist_ok=True)
    lock = open(LOG.parent / "app.lock", "w")
    try:
        _lock(lock)
    except OSError:
        lock.close()
        return None
    _named()
    return lock


def quit_running(timeout: float = 15) -> str:
    """Close the running Spor as Ctrl+C would; if it does not end, end it."""
    import signal
    pid = running_pid()
    if pid is None:
        return "Spor is not running."
    if pid < 0:
        return "Spor is running, but its process id is unknown. Close it with the ✕ on its island."
    for sig, wait in ((signal.SIGINT, timeout), (signal.SIGTERM, 5)):
        try:
            os.kill(pid, sig)
        except OSError:
            return "Spor is closed."
        t0 = time.time()
        busy = LOG.parent / "recording.finishing"
        while running_pid() is not None and (time.time() - t0 < wait or (busy.exists() and time.time() - t0 < 3600)):
            time.sleep(0.2)       # a recording that is being saved may take minutes: never cut it off
        if running_pid() is None:
            return "Spor is closed."
    return f"Spor (process {pid}) did not end. End it with: kill -9 {pid}"


def launch(sub: str = "app", *more: str):
    subprocess.Popen([sys.executable, "-m", "spor.cli", sub, *more], cwd=ROOT, start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def restart(timeout: float = 15) -> bool:
    """Stop the running Spor (as Ctrl+C would) and start it again with the saved settings."""
    import signal
    pid = running_pid()
    if pid and pid > 0:
        try:
            os.kill(pid, signal.SIGINT)
        except OSError:
            pass
        t0 = time.time()
        while running_pid() is not None and time.time() - t0 < timeout:
            time.sleep(0.2)
        if running_pid() is not None:
            return False
    launch("app")
    return True


# ---------- what the icon runs ----------
class _Log:
    """The log as standard output. When its disk is full the lines are lost, not Spor."""

    def __init__(self, f):
        self._f = f

    def write(self, text: str) -> int:
        with contextlib.suppress(OSError):
            self._f.write(text)
        return len(text)

    def flush(self):
        with contextlib.suppress(OSError):
            self._f.flush()

    def __getattr__(self, name):
        return getattr(self._f, name)


def run_app():
    """One copy at a time; without a terminal its messages go to a log, and problems to a notification."""
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        lock = open(LOG.parent / "app.lock", "w")
    except OSError as e:
        notify(f"Spor could not start: {e.strerror}: {LOG.parent}")
        return 1
    try:
        _lock(lock)
    except OSError:
        pid = running_pid()
        shown = False
        if pid and pid > 0:
            import signal
            try:
                os.kill(pid, signal.SIGUSR1)   # the running one shows its island again
                shown = True
            except OSError:
                pass
        notify("Spor is already running. " + ("Its island is at the top of the screen; ✕ closes it."
               if shown else "To close it: spor quit"))
        return 0
    _named()
    if not load().get("welcomed") and os.environ.get("DISPLAY", os.environ.get("WAYLAND_DISPLAY")):
        # first start: the welcome window, in its own process (it is GTK 4, the island GTK 3)
        if subprocess.run([sys.executable, "-m", "spor.cli", "welcome"], cwd=ROOT).returncode != 0:
            return 0                       # closed without starting
    if not sys.stdout.isatty():
        try:
            out = open(LOG, "a", buffering=1, encoding="utf-8")
        except OSError:
            out = open(os.devnull, "w", encoding="utf-8")
        os.dup2(out.fileno(), 1)
        os.dup2(out.fileno(), 2)
        sys.stdout = sys.stderr = _Log(out)
    os.chdir(ROOT)
    s = load()
    print(f"--- spor app with {start_args(s)}", flush=True)
    from . import cli
    try:
        return cli.main(start_args(s))
    except SystemExit as e:
        if e.code not in (0, None):
            notify(str(e.code) if isinstance(e.code, str) else f"Spor stopped (see {LOG}).")
        raise
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        notify(f"Spor could not start: {e}. Details in {LOG}")
        return 1


# ---------- the settings window ----------
def microphones() -> list[str]:
    try:
        r = subprocess.run(["pactl", "list", "short", "sources"], capture_output=True, text=True, timeout=5)
        return [ln.split("\t")[1] for ln in r.stdout.splitlines() if "\t" in ln and ".monitor" not in ln.split("\t")[1]]
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return []


def models() -> list[tuple[str, str]]:
    """(value, label) for the model list: the saved cloud services and the local model."""
    out = []
    try:
        from . import cloud
        try:
            names = [cloud.main_name()] if cloud.KEY_FILE.exists() else []
        except Exception:  # noqa: BLE001
            names = []
        names += [e["name"] for e in cloud.extra_services()]
    except Exception:  # noqa: BLE001
        names = []
    if names:
        out.append(("cloud", "Cloud model (" + ", then ".join(names) + ")"))
    out.append(("local", "On this computer only (slower, nothing leaves the PC)"))
    return out


def service_names() -> list[str]:
    try:
        from . import cloud
        return cloud.order()
    except Exception:  # noqa: BLE001
        return []


def _adw() -> bool:
    try:
        import gi
        gi.require_version("Adw", "1")
        gi.require_version("Gtk", "4.0")
        return True
    except (ImportError, ValueError):
        return False


def settings_window():
    if _adw():
        from . import ui
        return ui.settings_window()
    return settings_window_gtk3()


def welcome_window():
    if _adw():
        from . import ui
        return ui.welcome_window()
    change(welcomed=True)
    return 0


def settings_window_gtk3():
    """For systems without libadwaita."""
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk
    GLib.set_prgname(APP_ID)          # the desktop matches the window to Spor's menu entry and icon
    s = load()
    win = Gtk.Window(title="Spor settings")
    win.set_default_size(520, -1)
    win.set_border_width(18)
    win.set_icon_name(APP_ID)
    grid = Gtk.Grid(column_spacing=14, row_spacing=12)
    row = [0]

    def add(label, widget, note=None):
        lb = Gtk.Label(label=label, xalign=0)
        grid.attach(lb, 0, row[0], 1, 1)
        grid.attach(widget, 1, row[0], 1, 1)
        row[0] += 1
        if note:
            n = Gtk.Label(label=note, xalign=0, wrap=True, max_width_chars=60)
            n.get_style_context().add_class("dim-label")
            grid.attach(n, 1, row[0], 1, 1)
            row[0] += 1

    def combo(choices, now):
        c = Gtk.ComboBoxText()
        for v, t in choices:
            c.append(v, t)
        if not c.set_active_id(now):
            c.set_active(0)
        return c

    mode = combo([("drive", "Does the work for you"), ("guide", "Only shows you the next step")], s["mode"])
    model = combo(models(), "local" if s["model"] == "local" else "cloud")
    first = combo([("", "The one that answered last")] + [(n, n) for n in service_names()], s.get("service", ""))
    add_service = Gtk.Button(label="Add a model service\u2026", halign=Gtk.Align.START)

    def after_add(name):
        model.remove_all()
        for v, t in models():
            model.append(v, t)
        model.set_active_id("cloud")
        first.append(name, name)
        first.set_active_id(name)
        threading.Thread(target=read_services, daemon=True).start()
    add_service.connect("clicked", lambda *_: service_window(parent=win, done=after_add))
    from .voice import VOICES
    voice = combo(list(VOICES.items()), s.get("voice", "af_heart"))
    speeds = [("0.9", "Slower"), ("1.05", "Normal"), ("1.2", "Faster"), ("1.35", "Fast")]
    vspeed = combo(speeds, min((v for v, _ in speeds), key=lambda v: abs(float(v) - float(s.get("voice_speed", 1.05)))))
    from . import remote_speech as rs
    jobs = (rs.LISTENING, rs.SPEAKING)
    where = {job: combo(*rs.options(job, kind_of(s.get("listening")))) for job in jobs}
    chosen = {job: c.get_active_id() for job, c in where.items()}            # what is saved: only something else is written
    notes = {job: Gtk.Label(xalign=0, wrap=True, max_width_chars=60) for job in jobs}
    server_voice = Gtk.ComboBoxText.new_with_entry()
    server_voice.get_child().set_placeholder_text("empty: the server's own voice")
    server_voice.get_child().set_text((rs.chosen(rs.SPEAKING) or {}).get("voice", ""))

    def refill(job, found, problems):
        now, label_now = where[job].get_active_id(), where[job].get_active_text()
        opts, saved = rs.options(job, kind_of(s.get("listening")), found)
        if now and now not in dict(opts):        # picked and not saved yet, and its service does not answer any more
            opts.append((now, label_now))
        where[job].remove_all()
        for v, label in opts:
            where[job].append(v, label)
        where[job].set_active_id(now or saved)
        notes[job].set_text(" ".join([tell(job), *problems]))

    def read_services():
        """In a thread: the services may take a while, or not answer."""
        for job in jobs:
            GLib.idle_add(refill, job, *rs.offered(job))
        if (there := rs.saved(rs.SPEAKING)) is not None:
            for v in rs.voices(there):
                GLib.idle_add(server_voice.append_text, v)
    threading.Thread(target=read_services, daemon=True).start()

    def on_model(_box):
        """The voice belongs to its model. (None: the list is being filled anew.)"""
        if (now := where[rs.SPEAKING].get_active_id()) and now != voice_of[0]:
            voice_of[0] = now
            server_voice.get_child().set_text((rs.chosen(rs.SPEAKING) or {}).get("voice", "") if now == chosen[rs.SPEAKING] else "")
    voice_of = [chosen[rs.SPEAKING]]
    where[rs.SPEAKING].connect("changed", on_model)
    name = Gtk.Switch(active=s["listen_for_name"], halign=Gtk.Align.START)

    def tell(job: str) -> str:
        return rs.about(job, s["listen_for_name"]).replace(" (Settings, Voice)", "")      # the switch is in this window, below

    def save_speech() -> str:
        """What the user should know, "" if nothing."""
        told = ""
        picked, typed = where[rs.SPEAKING].get_active_id() or "", server_voice.get_child().get_text().strip()
        try:
            for job in jobs:
                value = where[job].get_active_id()
                if value and value != chosen[job]:
                    rs.pick(job, value)
                    chosen[job] = value
                    if job == rs.LISTENING and s["listen_for_name"] and not load()["listen_for_name"]:
                        s["listen_for_name"] = False             # rs.pick has saved it
                        name.set_active(False)
                        told = " “Hey Spor” is off now: talk with Meta+Shift+Space or your phone."
            if "/" in picked and typed != (rs.chosen(rs.SPEAKING) or {}).get("voice", ""):
                rs.save(*picked.split("/", 1), typed, job=rs.SPEAKING)
        except OSError as e:
            return f" The speech models could not be saved: {e.strerror or e}."
        if name.get_active() != s["listen_for_name"]:
            s["listen_for_name"] = name.get_active()
            change(listen_for_name=name.get_active())
        s["listening"] = load()["listening"]
        for job in jobs:
            notes[job].set_text(tell(job))
        return told
    test_voice = Gtk.Button(label="Hear it", halign=Gtk.Align.START)

    def on_hear(*_):
        status.set_text(save_speech().strip())
        hear(voice.get_active_id(), float(vspeed.get_active_id()), lambda error: GLib.idle_add(status.set_text, error))
    test_voice.connect("clicked", on_hear)
    browser = combo([("ask", "Ask me the first time"), ("mine", "Use my own browser (my logins and tabs)"),
                     ("separate", "Always a separate, empty browser")], s["browser"])
    mics = [("", "System default")] + [(m, m) for m in microphones()]
    mic = combo(mics, s["mic"])
    hide = Gtk.Switch(active=s["hide_open_windows"], halign=Gtk.Align.START)
    speak = Gtk.Switch(active=s["speak"], halign=Gtk.Align.START)
    login = Gtk.Switch(active=s["start_at_login"], halign=Gtk.Align.START)
    trusts = s.get("access") in ("normal", "full") or not s.get("access") and s["trust_my_words"]
    trust = Gtk.Switch(active=trusts, halign=Gtk.Align.START)
    phone = Gtk.Switch(active=s["phone"], halign=Gtk.Align.START)
    phone_screen = Gtk.Switch(active=s["phone_screen"], halign=Gtk.Align.START)
    pair = Gtk.Button(label="Show the pairing code", halign=Gtk.Align.START)
    pair.connect("clicked", lambda *_: phone_window(parent=win))
    add("Mode", mode)
    add("Models: thinking", model, "A cloud model reads the window you work in, window titles and file names. "
                        "If one service refuses or is full, the next saved one takes over. A server of your own is never replaced by a cloud service.")
    add("Try first", first)
    add("", add_service)
    add("Your browser", browser)
    add("Hide what is open at start", hide, "Programs that are open when Spor starts stay hidden from the model until you name them.")
    add("Microphone", mic)
    add("Speak answers", speak)
    add("Models: speaking", where[rs.SPEAKING])
    add("", notes[rs.SPEAKING])
    add("Voice on this computer", voice)
    add("Voice of the service", server_voice)
    add("Speaking speed", vspeed)
    add("", test_voice)
    add("Models: listening", where[rs.LISTENING])
    add("", notes[rs.LISTENING])
    add("Listen for the name", name, "Off: the microphone is open only while you talk with Meta+Shift+Space. "
                                     "On hears “Hey Spor” and “stop” with the model on this computer (131 MB, or 646 MB for the one that hears better, downloaded once).")
    add("Trust my words", trust, "Does what your task names (book, send, delete, open) without asking first. "
                                 "Paying, deleting for good, passwords, commands and private files going to a web page are always asked.")
    add("Start at login", login)
    add("Phone", phone, "Give tasks, see the screen, answer questions and stop Spor from your phone, "
                        "over your own Wi-Fi only. Nothing goes through the internet.")
    add("Phone sees the screen", phone_screen)
    add("", pair)
    status = Gtk.Label(xalign=0, wrap=True, max_width_chars=70)
    grid.attach(status, 0, row[0], 2, 1)
    row[0] += 1
    btns = Gtk.Box(spacing=8, halign=Gtk.Align.END)
    b_save = Gtk.Button(label="Save")
    b_start = Gtk.Button(label="Save and start Spor")
    b_start.get_style_context().add_class("suggested-action")
    btns.pack_start(b_save, False, False, 0)
    btns.pack_start(b_start, False, False, 0)
    grid.attach(btns, 0, row[0], 2, 1)

    def collect():
        now = dict(mode=mode.get_active_id(), model=model.get_active_id(), browser=browser.get_active_id(),
                   mic=mic.get_active_id() or "", hide_open_windows=hide.get_active(), speak=speak.get_active(),
                   start_at_login=login.get_active(), trust_my_words=trust.get_active(), phone=phone.get_active(), phone_screen=phone_screen.get_active(),
                   service=first.get_active_id() or "", voice=voice.get_active_id(), voice_speed=float(vspeed.get_active_id()))
        if trust.get_active() != trusts:          # this small window knows two levels; "full" is set in the other one
            now["access"] = "normal" if trust.get_active() else "careful"
        told = save_speech()
        change(**{k: v for k, v in now.items() if v != s[k]})        # the rest may have been changed elsewhere while this window was open
        s.update(now)
        return told

    def on_save(*_):
        status.set_text("Saved. They count from the next start of Spor." + collect())

    def on_start(*_):
        collect()
        subprocess.Popen([sys.executable, "-m", "spor.cli", "app"], cwd=ROOT, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        Gtk.main_quit()

    b_save.connect("clicked", on_save)
    b_start.connect("clicked", on_start)
    sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)      # longer than a small screen: it scrolls
    sw.set_propagate_natural_height(True)
    sw.set_max_content_height(680)
    sw.add(grid)
    win.add(sw)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


def hear(voice: str, speed: float, done=lambda error: None):
    """Say one sentence in this voice, in the background (a fresh voice process, so the choice is heard as it will be). When a service speaks, its
    saved voice counts, not this one. done("") afterwards, or done(what went wrong)."""
    hello = "Hello, I am Spor. Tell me what to do, and I will do it on your computer."

    def here():
        from .voice import Speaker
        sp = Speaker(voice=voice, speed=speed)
        try:
            if sp.proc is None:
                return "The voice is not installed: it needs Node.js and kokoro-js. Run scripts/install.sh again."
            t0 = time.time()
            while not sp.ready and time.time() - t0 < 60:
                time.sleep(0.1)
            sp.say(hello, block=True)
        finally:
            sp.stop()
        return ""

    def run():
        from . import remote_speech as rs
        try:
            if rs.state(rs.SPEAKING) == "here":
                done(here())
                return
            if (there := rs.saved(rs.SPEAKING)) is None:
                raise rs.CloudError(rs.PICK)
            sound, _ = rs.spoken(there, hello, speed, limit=60)
            with tempfile.NamedTemporaryFile(suffix=".wav") as f:
                f.write(sound)
                f.flush()
                subprocess.run(["pw-play", f.name], stderr=subprocess.DEVNULL)
            done("")
        except (rs.CloudError, OSError) as e:
            done(str(e))
    threading.Thread(target=run, daemon=True).start()


def service_window(parent=None, done=None):
    """Add a model service: pick it, paste the key, read its models, pick one, save."""
    if parent is None and _adw():
        from . import ui
        return ui.service_window()
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk
    from . import providers as pv
    from .cloud import CloudError
    win = Gtk.Window(title="Add a model service")
    if parent is not None:
        win.set_transient_for(parent)
        win.set_modal(True)
    win.set_border_width(18)
    win.set_icon_name(APP_ID)
    grid = Gtk.Grid(column_spacing=12, row_spacing=10)
    prov = Gtk.ComboBoxText()
    for pid, p in pv.CATALOG.items():
        prov.append(pid, p["label"] + ("" if p["tested"] else "  (not tried yet)"))
    prov.set_active_id("openrouter")
    sees = {}            # model -> takes pictures, as the service itself said
    url = Gtk.Entry(placeholder_text="https://api.example.com/v1", hexpand=True)
    key = Gtk.Entry(visibility=False, input_purpose=Gtk.InputPurpose.PASSWORD, hexpand=True)
    hint = Gtk.Label(xalign=0, wrap=True, max_width_chars=58)
    hint.get_style_context().add_class("dim-label")
    model = Gtk.ComboBoxText.new_with_entry()
    fetch = Gtk.Button(label="Read its models")
    pictures = Gtk.Switch(halign=Gtk.Align.START)
    status = Gtk.Label(xalign=0, wrap=True, max_width_chars=58)
    rows = [("Service", prov), ("Address", url), ("API key", key), ("", hint), ("Model", model), ("", fetch),
            ("Send pictures of the window", pictures), ("", status)]
    for i, (label, w) in enumerate(rows):
        grid.attach(Gtk.Label(label=label, xalign=0), 0, i, 1, 1)
        grid.attach(w, 1, i, 1, 1)
    btns = Gtk.Box(spacing=8, halign=Gtk.Align.END)
    cancel, save_b = Gtk.Button(label="Cancel"), Gtk.Button(label="Save")
    save_b.get_style_context().add_class("suggested-action")
    btns.pack_start(cancel, False, False, 0)
    btns.pack_start(save_b, False, False, 0)
    grid.attach(btns, 0, len(rows), 2, 1)

    def changed(*_):
        p = pv.provider(prov.get_active_id())
        url.set_text(p["url"])
        url.set_sensitive(pv.own_address(p))
        key.set_sensitive(pv.takes_key(p))
        hint.set_text((p["where"] + " " if p.get("where") else "") + "Key: " + p["key_from"] + "." + ("" if p["tested"] else " Spor has not run tasks through this service yet."))
        model.remove_all()
        for m in p.get("suggest", []):
            model.append(m, m)
        if p.get("suggest"):
            model.set_active(0)
        else:
            model.get_child().set_text("")
        status.set_text("")

    def on_fetch(*_):
        p = pv.provider(prov.get_active_id())
        status.set_text("Asking the service for its models\u2026")
        k, u = key.get_text().strip() or None, url.get_text().strip() or None

        def run():
            try:
                found = pv.read_models(p, k, u)
                sees.update({m.name: m.sees for m in found})
                GLib.idle_add(show, [m.name for m in found], "")
            except CloudError as e:
                GLib.idle_add(show, [], str(e))
        threading.Thread(target=run, daemon=True).start()

    def show(names, err):
        if err:
            status.set_text(err)
            return
        model.remove_all()
        for m in names[:200]:
            model.append(m, m)
        if names:
            model.set_active(0)
        status.set_text(f"{len(names)} models. Free ones are listed first." if names else "The service listed no models; type the name.")

    def on_model(*_):
        name = model.get_child().get_text()
        pictures.set_active(sees.get(name, pv.sees_guess(name)))

    def on_save(*_):
        p = pv.provider(prov.get_active_id())
        try:
            r = pv.add(p["id"], key.get_text().strip() or None, model.get_child().get_text().strip(), pictures.get_active(),
                       url=url.get_text().strip() or None)
        except CloudError as e:
            status.set_text(str(e))
            return
        if done:
            done(r["name"])
        win.destroy()

    prov.connect("changed", changed)
    model.connect("changed", on_model)
    fetch.connect("clicked", on_fetch)
    save_b.connect("clicked", on_save)
    cancel.connect("clicked", lambda *_: win.destroy())
    changed()
    win.add(grid)
    if parent is None:
        win.connect("destroy", Gtk.main_quit)
    win.show_all()
    if parent is None:
        Gtk.main()


def phone_window(parent=None, new: bool = False):
    """The QR code that pairs a phone, in a window (what the settings button and `spor phone` show)."""
    if parent is None and not new and _adw():
        from . import ui
        return ui.phone_window()
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk
    from . import phone as ph
    GLib.set_prgname(APP_ID)
    p = ph.pairing(new=new)
    ip = ph.lan_address()
    fp = ph.certificate(ip)
    url = ph.link(p, ip, fp)
    png = ph.qr_png(url, Path(tempfile.mkdtemp(prefix="spor-pair-")) / "pair.png", scale=7)
    own = parent is None
    win = Gtk.Window(title="Pair your phone with Spor")
    if parent is not None:
        win.set_transient_for(parent)
        win.set_modal(True)
    win.set_border_width(20)
    win.set_icon_name(APP_ID)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    box.pack_start(Gtk.Label(label="<b>Scan this in the Spor app or with your phone's camera</b>", use_markup=True), False, False, 0)
    img = Gtk.Image.new_from_file(str(png))
    box.pack_start(img, False, False, 0)
    note = (f"The phone must be on the same Wi-Fi as this computer ({ip}).\n"
            "The app connects by itself. A browser will warn that the connection is not private, because the certificate was made on "
            "this computer: choose Advanced, then continue, and add the page to your home screen. The fingerprint:\n" + fp[:47] + "\u2026\n"
            "Phone control works while Spor runs with Phone switched on.\n"
            "This code is a key: do not share a picture of it.")
    lb = Gtk.Label(label=note, wrap=True, max_width_chars=56, xalign=0)
    lb.get_style_context().add_class("dim-label")
    box.pack_start(lb, False, False, 0)
    row = Gtk.Box(spacing=8, halign=Gtk.Align.END)
    renew = Gtk.Button(label="New code (unpairs every phone)")
    done = Gtk.Button(label="Done")

    def on_renew(*_):
        ph.qr_png(ph.link(ph.pairing(new=True), ip, fp), png, scale=7)
        img.set_from_file(str(png))
        renew.set_label("New code made: phones paired before must scan it again")
        renew.set_sensitive(False)
    renew.connect("clicked", on_renew)
    done.connect("clicked", lambda *_: win.destroy())
    row.pack_start(renew, False, False, 0)
    row.pack_start(done, False, False, 0)
    box.pack_start(row, False, False, 0)
    win.add(box)

    def gone(*_):
        shutil.rmtree(png.parent, ignore_errors=True)
        if own:
            Gtk.main_quit()
    win.connect("destroy", gone)
    win.show_all()
    if own:
        Gtk.main()
