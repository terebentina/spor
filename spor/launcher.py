"""Open apps on the real desktop, with accessibility switched on for the apps Spor starts.

The browser gets its own profile, so Spor never acts inside your logged-in accounts,
unless you said yes to your own browser (asked once) or started with --my-browser."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from . import apps
from .agent import DATA
import time
from .sandbox import CHROME_FLAGS, FIREFOX_PREFS

APPS = {  # name -> candidates, first installed wins
    "text editor": [["mousepad", "--disable-server"], ["kate", "--new"], ["kwrite"], ["gnome-text-editor"]],
    "file manager": [["dolphin", "--new-window"], ["nautilus", "--new-window"], ["thunar"]],
    "firefox": [["firefox"]],
    "chrome": [["google-chrome-stable"], ["google-chrome"], ["chromium"]],
    "browser": [["firefox"], ["google-chrome-stable"], ["google-chrome"], ["chromium"]],
}
if os.environ.get("SPOR_BROWSER", "").lower() in ("chrome", "google chrome", "chromium"):   # "browser" means Chrome
    APPS["browser"] = APPS["chrome"] + [c for c in APPS["browser"] if c not in APPS["chrome"]]
ALIASES = {"microsoft edge": "edge", "explorer": "file manager", "editor": "text editor", "notepad": "text editor", "mousepad": "text editor", "kate": "text editor",
           "files": "file manager", "dolphin": "file manager", "file explorer": "file manager",
           "web browser": "browser", "google chrome": "chrome", "chromium": "chrome"}


FLATPAKS = {"firefox": "org.mozilla.firefox", "chrome": "com.google.Chrome"}


def flatpak(key: str) -> str:
    """The browser as a Flatpak, if it is installed like that: on Bazzite, Silverblue and Kinoite it usually is."""
    name = FLATPAKS.get(key, "")
    places = ("/var/lib/flatpak/app", os.path.expanduser("~/.local/share/flatpak/app"))
    return name if name and shutil.which("flatpak") and any(os.path.isdir(f"{p}/{name}") for p in places) else ""


def browser_flatpak(key: str) -> str:
    """The Flatpak to start for "chrome", "firefox" or "browser", "" if this computer has the ordinary program."""
    if key not in ("browser", *FLATPAKS) or any(find_program(c[0]) for c in APPS[key] if c[0] != "chromium"):
        return ""
    if key != "browser":
        return flatpak(key)
    from .own_browser import default_kind
    return flatpak(default_kind()) or flatpak("firefox") or flatpak("chrome")


def find_program(name: str) -> str | None:
    """Full path of an installed program."""
    return shutil.which(name)


# A terminal tells only the lines it shows, and 24 short ones are few.
ROOMY = {"gnome-terminal": ["--geometry=150x45"], "mate-terminal": ["--geometry=150x45"], "xfce4-terminal": ["--geometry=150x45"], "xterm": ["-geometry", "150x45"], "foot": ["-W", "150x45"],
         "konsole": ["-p", "TerminalColumns=150", "-p", "TerminalRows=45"], "alacritty": ["-o", "window.dimensions.columns=150", "-o", "window.dimensions.lines=45"],
         "kitty": ["-o", "remember_window_size=no", "-o", "initial_window_width=150c", "-o", "initial_window_height=45c"]}


class DesktopLauncher:
    def __init__(self, my_browser: bool | None = False, log: Path | None = None):
        self.my_browser = my_browser     # True: the user's own, False: one of Spor's, None: ask the user when it matters
        self.own_windows: set = set()    # windows of the user's own browser that Spor was allowed to use
        self.blind = False               # the last of them could not be read
        self.restore = False             # the user quits the browser because Spor asked for it: bring the tabs back
        self.log = log or Path(os.devnull)
        self.started: list[subprocess.Popen] = []

    def argv(self, app: str, args: tuple[str, ...], profile: str = "") -> list[str]:
        key = app.lower().strip()
        key = ALIASES.get(key, key)
        if key not in APPS:
            return self._other(app, args)
        packed = browser_flatpak(key)
        argv = ["flatpak", "run", packed] if packed else next((list(c) for c in APPS[key] if find_program(c[0])), None)
        if argv is None:
            raise ValueError(f"no {key} installed")
        web, fox = key in ("browser", "firefox", "chrome"), os.path.basename(argv[0]).lower() == "firefox" or packed == FLATPAKS["firefox"]
        if web and self.my_browser:
            if not fox:   # the flag only helps when the browser was not running yet
                argv += ["--force-renderer-accessibility", *([f"--profile-directory={profile}"] if profile else []),
                         *(["--restore-last-session"] if self.restore else [])]
        elif web:
            prof = DATA / "browser-profile"
            prof.mkdir(parents=True, exist_ok=True)
            if packed:           # it sees only its own folders: let it have this one, for this start
                argv.insert(2, f"--filesystem={prof}" + ("" if fox else "-chrome:create"))
            if fox:
                (prof / "user.js").write_text(FIREFOX_PREFS)
                argv += ["--profile", str(prof), *(["--new-window"] if len(args) < 2 else [])]      # several addresses get one new window by themselves, with a tab for each
                args = args or ("about:blank",)
            else:
                argv += [f"--user-data-dir={prof}-chrome", *CHROME_FLAGS]
        return argv + ROOMY.get(os.path.basename(argv[0]).lower(), []) + list(args)

    @staticmethod
    def _other(app: str, args: tuple[str, ...]) -> list[str]:
        """Any other installed program. What goes with it is one file or one web address, never an option, and nothing
        at all for a terminal, which would run it."""
        hit = apps.find(app)
        if hit is None:
            raise ValueError(f"there is no program {app!r} on this computer. Programs: {', '.join(dict.fromkeys([*APPS, *apps.similar(app)]))}")
        args = tuple(a for a in args if a.strip())
        if args and hit.terminal:
            if len(args) == 1 and os.path.isdir(args[0]):      # it starts in that folder (__call__)
                args = ()
            else:
                raise ValueError(f"open {hit.name} without text (or with a folder to start in), then type the command in its window")
        for a in args:
            if not (os.path.exists(a) if "://" not in a else hit.links and re.match(r"https?://", a, re.I)):
                raise ValueError(f"text must be the full path of a file that exists{' or a web address' if hit.links else ''}, not {a[:80]!r}. Leave it out to just open {hit.name}")
        roomy = ROOMY.get(os.path.basename(hit.argv[0]).lower(), []) if hit.terminal and len(hit.argv) == 1 else []
        return hit.argv + roomy + [os.path.abspath(a) if "://" not in a else a for a in args]

    def ours(self, pid: int) -> bool:
        """May Spor bring this browser to the front: its own one, or the user's after they said yes?"""
        return bool(self.my_browser) or self.spors(pid)

    def spors(self, pid: int) -> bool:
        """Is this browser one with Spor's own profile, or one with the user's accounts in it?"""
        try:
            return str(DATA / "browser-profile") in Path(f"/proc/{pid}/cmdline").read_text()
        except OSError:
            return False

    def __call__(self, app: str, *args: str, profile: str = "") -> subprocess.Popen:
        argv = self.argv(app, args, profile)
        # the last two belong to Spor's own start from the menu; a program that got them would ask for the front with a used-up ticket
        env = {k: v for k, v in os.environ.items() if k not in ("NO_AT_BRIDGE", "XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID")}
        env.update(QT_LINUX_ACCESSIBILITY_ALWAYS_ON="1", GNOME_ACCESSIBILITY="1", MOZ_ENABLE_WAYLAND="1")
        argv = own_scope(argv)
        at = os.path.expanduser("~")
        if len(args) == 1 and args[0] not in argv and os.path.isdir(args[0]):    # a terminal: it opens in the folder it is started in
            at = args[0]
        with open(self.log, "a") as log:
            p = subprocess.Popen(argv, env=env, cwd=at, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        self.started.append(p)
        return p


def own_scope(argv: list[str]) -> list[str]:
    """With systemd, start the program in its own scope, as the desktop's menu does.
    Otherwise it lives in Spor's own group of processes, and when that group ends (a service stopped, a
    terminal closed, a test run over) systemd kills the program without letting it close: browsers and editors
    then say next time that they "did not close properly" and offer to restore. In its own scope it lives on."""
    import shutil
    if os.environ.get("SPOR_NO_SCOPE") or not shutil.which("systemd-run") \
            or not os.environ.get("XDG_RUNTIME_DIR") or not argv \
            or not os.path.exists(os.path.join(os.environ["XDG_RUNTIME_DIR"], "systemd", "private")):
        return argv     # no user systemd here (a walled test desktop, a container): start it as before
    name = "app-spor-" + "".join(c if c.isalnum() else "_" for c in Path(argv[0]).name)[:40] + f"-{os.getpid()}-{time.time_ns() % 10**9}"
    # --scope: systemd-run puts itself into the new scope and then becomes the program (same process id)
    return ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--unit={name}", "--"] + [a.replace("$", "$$") for a in argv]        # systemd puts variables in: "costs $5.txt" became "costs .txt"
