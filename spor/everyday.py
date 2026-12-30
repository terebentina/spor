"""Everyday commands without a model: "volume up", "pause the music", "minimize this window", "switch to Firefox",
"close the calculator", "take a screenshot", "what time is it", "lock the screen".

They are done here, at once and offline. Nothing about them goes to any service, so they also work for windows that are
hidden from the model. What does not fit exactly is left to the model, as in quick.py.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import osp

TENS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())} | \
       {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)} | {"hundred": 100, "a hundred": 100, "one hundred": 100, "half": 50, "full": 100}
N = r"(?P<n>\d{1,3}|[a-z]+(?:[ -][a-z]+)?)"
WIN = r"(?:(?:the|this|that|my) )?(?:current |active |whole )?(?:window|app|application|program)"
MUSIC = r"(?:the |this |my )?(?:music|song|video|track|playback|media|movie|podcast|audio)"
BROWSER = r"(?:(?:google )?chrome|chromium|(?:mozilla )?firefox|(?:microsoft )?edge|(?:web |internet )?browser)"
_IN = rf"(?: (?:in|on|with|using) (?:my |the )?(?P<in>{BROWSER}))?"
_FIRST = rf"(?:(?:switch to|go to|open|focus) (?:my |the )?(?P<first>{BROWSER}),? (?:and |then )+)?"
_MAKE = r"(?:(?:open|make|create|start|add|give me) )?(?:up )?"
SAID = [  # what is said -> what is done
    (rf"{_FIRST}{_MAKE}(?:(?:a |one )?(?:new|fresh)|another)(?: (?P<of>{BROWSER}))? tab{_IN}", "new tab"),
    (rf"{_FIRST}{_MAKE}(?:(?:a |one )?new|another)(?: (?P<of>{BROWSER}))? window{_IN}", "new window"),
    (rf"{_MAKE}(?:an? |another )?(?:new )?(?:private|incognito)(?: (?P<of>{BROWSER}))? (?:window|tab){_IN}", "private window"),
    (r"(?:switch|change|swap)(?: the)? windows?|(?:(?:switch|change|flip|go)(?: back)? to )?(?:the |my )?(?:next|previous|last|other) (?:window|app|application|program)", "other window"),
    (rf"(?:set |turn |put |change )?(?:the )?(?:volume|sound)(?: level)?(?: up| down)?(?: to| at)? {N}(?: ?%| percent)?", "volume"),
    (r"(?:full|max|maximum) volume|(?:turn |set )?(?:the )?volume (?:all the way up|to (?:the )?(?:max|maximum))", "volume full"),
    (r"(?:turn (?:it|the (?:volume|sound|music))|volume|sound) (?P<way>up|down)(?P<bit> (?:a (?:little )?bit|a little|slightly))?|turn (?P<way2>up|down) the (?:volume|sound|music)"
     r"|(?:make it |a (?:little )?bit |a little )?(?P<loud>louder|quieter|softer)|(?P<raise>raise|increase|lower|decrease|reduce) the volume", "volume by"),
    (r"(?:mute|silence)(?: (?:the )?(?:sound|volume|computer|audio|speakers?|it))?|turn (?:off the sound|the sound off)", "mute"),
    (r"unmute(?: (?:the )?(?:sound|volume|computer|audio|speakers?|it))?|turn (?:on the sound|the sound (?:back )?on)", "unmute"),
    (rf"(?:pause|stop|hold) {MUSIC}", "pause"),
    (rf"(?:play|resume|continue|unpause|start) {MUSIC}(?: again)?", "play"),
    (rf"(?:play |skip to |go to )?(?:the )?next (?:song|track|video)|skip (?:this|the) (?:song|track|video)", "next"),
    (rf"(?:play |go (?:back )?to )?(?:the )?(?:previous|last) (?:song|track)", "previous"),
    (rf"close {WIN}", "close"),
    (rf"minimi[sz]e {WIN}|hide {WIN}", "minimize"),
    (rf"maximi[sz]e {WIN}|make {WIN} (?:as big as possible|bigger|fill the screen)", "maximize"),
    (rf"restore {WIN}|unmaximi[sz]e {WIN}|make {WIN} smaller", "restore"),
    (rf"(?:make {WIN} |go |switch to |enter |put {WIN} (?:in|into) )?(?:a )?full[ -]?screen(?: mode)?|(?:leave|exit|close|end) full[ -]?screen(?: mode)?", "fullscreen"),
    (r"(?:show|go to)(?: me)?(?: the| my)? desktop|(?:minimi[sz]e|hide) (?:everything|all(?: the| my)?(?: open)? windows)", "desktop"),
    (r"what(?:'s| is)? (?:the )?time(?: is it)?(?: (?:right )?now)?|what time is it(?: (?:right )?now)?|tell me the time|(?:the )?time,? please", "time"),
    (r"what(?:'s| is) (?:the|today'?s) date(?: today)?|what (?:day|date) is (?:it|today)(?: today)?|what day of the week is it", "date"),
    (r"(?:how much |what(?:'s| is) (?:the |my )?)?battery(?: (?:level|life|charge|percentage|status|do i have|is|left|remaining))*|how (?:full|charged) is (?:the|my) battery", "battery"),
    (r"lock (?:the |my |this )?(?:screen|computer|pc|laptop|desktop)", "lock"),
    (r"(?:take|make|grab|capture|save) (?:me )?(?:a )?screen ?shots?(?: of (?:the |my |this )?(?:whole |entire |full )?(?P<of>screen|window|page|desktop))?|screen ?shot", "screenshot"),
]
SAID = [(re.compile(rx, re.I), op) for rx, op in SAID]
SIDE = r"(?P<name>.{2,60}?)(?: (?:window|app|application|program))?"
PLACE = [(re.compile(rx, re.I), op) for rx, op in (
    (rf"(?:snap|move|put|dock|tile|place) {SIDE} (?:to|on|onto) the (?P<side>left|right)(?: (?:half|side))?(?: of (?:the |my )?screen)?", ""),
    (rf"(?:move|send|put) {SIDE} (?:to|on|onto) (?:the |my )?(?:other|next|second) (?:screen|monitor|display)", "next screen"),
    (rf"(?:minimi[sz]e|hide) {SIDE}", "minimize"), (rf"maximi[sz]e {SIDE}", "maximize"), (rf"(?:restore|unmaximi[sz]e) {SIDE}", "restore"))]
THIS_WINDOW = re.compile(rf"{WIN}|it|this|that", re.I)
NAMED_TAB = re.compile(r"(?:switch|go|change|jump|flip)(?: back)? to (?:the |my )?(?P<name>.{2,40}?) tab|(?:show me|bring up|focus(?: on)?) (?:the |my )(?P<name2>.{2,40}?) tab", re.I)
CLOSE = re.compile(r"(?:close|quit|exit)(?: (?:the|my|this))? (?P<name>.{2,60}?)(?: (?:window|app|application|program))?", re.I)
SWITCH = re.compile(r"(?:(?:switch|change|jump|go back|switch back|flip) to|focus(?: on)?|bring up|bring) (?:(?:the|my) )?(?P<name>.{2,60}?)(?: (?:window|app|application|program))?(?: to the front| back up)?", re.I)
NO_NAME = re.compile(r"(?:it|this|that|all|everything|.*\b(?:tabs?|dialog|menu|pop-?up|page|panel|file|document|dropdown|side ?bar|banner|message|notification|one|account|mode|view)\b.*)", re.I)
IN_BROWSER = ("new tab", "new window", "private window")
OF_WINDOW = ("close", "switch", "minimize", "maximize", "restore", "fullscreen", "left", "right", "next screen")
NOT_A_TAB = {"new", "other", "right", "left", "current", "same", "open", "next", "previous", "last", "browser"} | {"first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth"}
ANSWERS = ("time", "date", "battery")         # these are questions: the answer is spoken
BESIDE = (*ANSWERS, "volume", "mute", "unmute", "pause", "play", "next", "previous")      # nothing on the screen changes, so a running task can go on meanwhile


def number(text: str) -> int | None:
    """"40", "forty", "forty five", "a hundred"."""
    t = (text or "").lower().replace("-", " ").strip()
    if t.isdigit():
        return int(t)
    if t in TENS:
        return TENS[t]
    a, _, b = t.partition(" ")
    return TENS[a] + TENS[b] if a in TENS and b in TENS and TENS[a] % 10 == 0 and 20 <= TENS[a] < 100 and 0 < TENS[b] < 10 else None


def _is_program(name: str) -> bool:
    """ "file manager" is one, although "close the file" is about something else."""
    from . import apps
    from .launcher import ALIASES, APPS
    key = " ".join(name.lower().split())
    return key in APPS or key in ALIASES or apps.exact(key) is not None


def _is_window(name: str, t: str) -> bool:
    """ "hide Chrome" is about a window, "hide the files" and "minimize the risk" are not."""
    from . import apps
    if re.search(rf"\b{re.escape(name)} (?:window|app|application|program)\b", t, re.I):
        return True
    return _is_program(name) and name.lower() not in apps.PLAIN_WORDS - {"terminal", "text editor"}


def parse(t: str) -> dict | None:
    """t: the words without "please" and the like (quick.strip_polite)."""
    for rx, op in SAID:
        m = rx.fullmatch(t)
        if m is None:
            continue
        q = {"action": "everyday", "op": op, "said": ""}
        if op == "volume":
            n = number(m["n"])
            if n is None or n > 100:
                continue
            q["to"] = n
        elif op == "volume full":
            q.update(op="volume", to=100)
        elif op == "volume by":
            up = (m["way"] or m["way2"] or "").lower() == "up" or (m["loud"] or "").lower() == "louder" or (m["raise"] or "").lower() in ("raise", "increase")
            q.update(op="volume", by=(5 if m["bit"] or re.search(r"\b(bit|little)\b", t) else 10) * (1 if up else -1))
        elif op == "screenshot":
            q["of"] = "window" if (m["of"] or "").lower() == "window" else "screen"
        elif op in IN_BROWSER:
            q["browser"] = next((b.lower() for b in m.groupdict().values() if b), "")
            if op == "new window" and not q["browser"]:
                return None                  # of which program?
        return q
    for rx, op in PLACE:
        m = rx.fullmatch(t)
        if m and len(m["name"].split()) <= 6:
            q = {"action": "everyday", "op": op or m["side"].lower(), "said": ""}
            if THIS_WINDOW.fullmatch(m["name"]) or THIS_WINDOW.fullmatch(m["name"] + " window"):
                return q
            name = re.sub(r"^(?:the|my)\s+", "", m["name"], flags=re.I)
            return {**q, "name": name} if _is_window(name, t) else None
    if (m := NAMED_TAB.fullmatch(t)) and _plain(m["name"] or m["name2"]) not in NOT_A_TAB:
        return {"action": "everyday", "op": "tab", "tab": m["name"] or m["name2"], "said": ""}
    for rx, op in ((CLOSE, "close"), (SWITCH, "switch")):
        m = rx.fullmatch(t)
        if m and len(m["name"].split()) <= 6 and (_is_program(m["name"]) or not NO_NAME.fullmatch(m["name"])):
            return {"action": "everyday", "op": op, "name": m["name"].strip(" \"'“”"), "window": t.lower().endswith("window"), "said": ""}
    return None


# ---------- windows ----------
def _plain(s: str) -> str:
    return " ".join(re.sub(r"[^\w\s]+", " ", (s or "").lower()).split())


BROWSERS = ("firefox", "chrome", "chromium", "msedge", "microsoft-edge", "brave", "vivaldi", "opera", "librewolf", "zen")


def _parts(title: str) -> set[str]:
    """What a title is made of: "budget.xlsx — LibreOffice Calc" is budget.xlsx, budget and LibreOffice Calc."""
    parts = re.split(r"\s+[-–—|·:]\s+", (title or "").lstrip("*●• "))
    return {_plain(p) for p in parts} | {_plain(re.sub(r"\.\w{1,5}$", "", p)) for p in parts}


def called(name: str, windows: list[dict], loose: bool = False, closing: bool = False) -> list[dict]:
    """The open windows somebody means: those of the program with this name, else those whose title has it as one of its parts (loose: as any
    of its words). The last one lies on top. closing: what a browser shows is one tab of many, so a page's name is not that window's."""
    from . import apps
    from .agent import APP_CLASSES
    from .launcher import ALIASES
    key = re.sub(r"^(the|my)\s+", "", name.lower().strip())
    key = ALIASES.get(key, key)
    cls = next((c for names, c in APP_CLASSES.values() if key in names and key == "browser" or key in names and key in ("file manager", "text editor")), None)
    if cls is None and key in ("chrome", "firefox", "edge"):
        cls = {"chrome": ("chrome", "chromium"), "firefox": ("firefox",), "edge": ("edge",)}[key]
    if cls is not None:
        return [w for w in windows if any(c in (w.get("app") or "").lower() for c in cls)]
    app = apps.exact(key)
    if app is not None:
        # the class of a window is the name of its menu file ("org.kde.dolphin"), of the program ("kitty") or what the menu file says it is
        own = {n for n in app.names if n} | ({app.window} if app.window else set())
        hit = [w for w in windows if (w.get("app") or "").lower() in own or apps._tidy(w.get("app") or "") in own]
        if hit:
            return hit
    want = _plain(name)
    # a program that is in no menu: its window says "com.openai.codex"
    if want and (hit := [w for w in windows if want in (_plain((w.get("app") or "").rsplit(".", 1)[-1]), _plain(w.get("app")))]):
        return hit
    return [w for w in windows if want and (want in _parts(w.get("title")) or loose and re.search(rf"\b{re.escape(want)}\b", _plain(w.get("title"))))
            and not (closing and any(b in (w.get("app") or "").lower() for b in BROWSERS))]


def _is_browser(w: dict | None) -> bool:
    return any(b in ((w or {}).get("app") or "").lower() for b in BROWSERS)


def _tabs(name: str, b, browser: bool) -> list:
    """The tabs of the window in front with this name, or with these words in it if no other has them. browser: only those of the browser itself."""
    want = _plain(name)
    tabs = [e for e in b.snapshot(max_elems=400) if e.role == "page tab" and "offscreen" not in e.states and not (browser and e.page)]
    return [e for e in tabs if _plain(e.name) == want] or [e for e in tabs if re.search(rf"\b{re.escape(want)}\b", _plain(e.name))]


def _for_browser(q: dict, b, front: dict | None) -> dict | None:
    """A new tab or window: which window gets the keys, and which keys."""
    from .safety import TERMINALS
    cls = ((front or {}).get("app") or "").lower()
    if q["op"] == "new tab" and not q["browser"] and front and not _is_browser(front):
        if any(t in cls for t in ("mousepad", "kate", "kwrite", "notepad", "gedit")):
            return None                                   # a tab there is a new document
        own = "ctrl+shift+t" if any(t in cls for t in (*TERMINALS, "ptyxis")) else "ctrl+t" if any(t in cls for t in ("dolphin", "nautilus", "thunar", "nemo")) else ""
        if own:
            return {**q, "wid": front["id"], "title": front["title"], "keys": own}
    open_ = b.windows()
    hit = [w for w in open_ if _is_browser(w)] if q["browser"].split()[-1:] in ([], ["browser"]) else called(q["browser"], open_)
    if not hit:
        from . import quick
        return quick.program(q["browser"] or "browser") if q["op"] != "private window" else None
    w = next((w for w in hit if front and w["id"] == front.get("id")), hit[-1])
    private = "ctrl+shift+p" if any(f in (w.get("app") or "").lower() for f in ("firefox", "librewolf", "zen")) else "ctrl+shift+n"
    return {**q, "wid": w["id"], "title": w["title"], "keys": {"new tab": "ctrl+t", "new window": "ctrl+n"}.get(q["op"], private)}


def ready(q: dict, b) -> dict | None:
    """The command with the window it is about. None: which one is not clear, or this desktop cannot do it, so the model decides."""
    if q["op"] in IN_BROWSER:
        return _for_browser(q, b, b.active_window() if hasattr(b, "active_window") else None)
    if q["op"] == "tab":
        front = b.active_window() if hasattr(b, "active_window") else None
        if _is_browser(front):
            return {**q, "wid": front["id"], "title": front["title"]} if len(_tabs(q["tab"], b, True)) == 1 else None
        browsers = [w for w in b.windows() if _is_browser(w)]
        if not browsers or _tabs(q["tab"], b, False):     # a tab of the program in front, as in a settings window
            return None
        return {**q, "wid": browsers[-1]["id"], "title": browsers[-1]["title"], "back": (front or {}).get("id")}
    if q["op"] == "other window":
        front, behind = b.active_window() if hasattr(b, "active_window") else None, [w for w in b.windows() if not w.get("min")]
        behind = [w for w in behind if front is None or w["id"] != front.get("id")]
        return {**q, "op": "switch", "wid": behind[-1]["id"], "title": behind[-1]["title"]} if behind else None
    if q["op"] not in OF_WINDOW:
        return q
    open_ = [w for w in b.windows() if not w.get("min")] if q["op"] != "switch" else b.windows()
    front = b.active_window() if hasattr(b, "active_window") else None
    if "name" not in q:
        w = front or (open_[-1] if open_ else None)
        return {**q, "wid": w["id"], "title": w["title"]} if w and w.get("id") is not None else None
    hit = called(q["name"], open_, q.get("window", False), q["op"] == "close")
    if q["op"] == "switch":
        if not hit:                                       # not open yet: a program is opened then
            from . import quick
            return quick.program(q["name"])
        programs = {(w.get("app") or "").lower() for w in hit}
        others = [w for w in hit if front is None or w["id"] != front.get("id")]
        return {**q, "wid": (others or hit)[-1]["id"], "title": (others or hit)[-1]["title"]} if len(programs) == 1 else None
    if q["op"] != "close" and len({(w.get("app") or "").lower() for w in hit}) == 1:      # nothing is lost if it is the wrong one of two
        hit = hit[-1:]
    return {**q, "wid": hit[0]["id"], "title": hit[0]["title"]} if len(hit) == 1 else None


def _short(title: str) -> str:
    return (title or "The window").strip()[:60]


def dialog_of(b, wid) -> dict | None:
    """An open dialog keeps the window it belongs to from coming to the front: the window in front, if it is a dialog of this one."""
    by = {w.get("id"): w for w in b.windows()}
    front = by.get((b.active_window() or {}).get("id")) if hasattr(b, "active_window") else None
    above, seen = (front or {}).get("of"), set()
    while above is not None and above not in seen:        # a dialog may have opened another one
        if above == wid:
            return front
        seen.add(above)
        above = by.get(above, {}).get("of")
    return None


def _to_front(q: dict, b) -> bool:
    front = b.active_window() if hasattr(b, "active_window") else None
    return bool(front and front.get("id") == q["wid"]) or bool(b.focus_window(q["title"], wid=q["wid"]))


def _tab(q: dict, b) -> str:
    if not _to_front(q, b):
        return "NOT done: the browser did not come to the front."
    t0, hit = time.time(), _tabs(q["tab"], b, True)
    while not hit and time.time() - t0 < 1:               # a window that was behind another tells its tabs a moment later
        time.sleep(0.1)
        hit = _tabs(q["tab"], b, True)
    if len(hit) != 1:
        if q.get("back") is not None:
            b.focus_window("", wid=q["back"])
        return f"NOT done: {'more than one tab is' if hit else 'I see no tab'} called {q['tab']}."
    x, y, w, h = hit[0].box
    b.click(x + min(w / 3, 24), y + h / 2)                # not in the middle: a narrow tab has its close button there
    return f"Here is the {q['tab']} tab."


def _window(q: dict, b) -> str:
    op, title = q["op"], _short(q.get("title", ""))
    if op == "switch":
        if b.focus_window(q["title"], wid=q["wid"]):
            return f"{title} is in front."
        d = dialog_of(b, q["wid"])
        return f"{_short(d['title'])} is in front: it has to be closed first." if d else f"NOT done: {title} did not come to the front."
    if op in IN_BROWSER:
        if not _to_front(q, b):
            return f"NOT done: {title} did not come to the front."
        b.key(q["keys"])
        return {"new tab": "New tab.", "new window": "New window."}.get(op, "Private window.")
    if op == "tab":
        return _tab(q, b)
    b.window_op(op, q.get("wid"))
    if op != "close":
        return {"left": "It is on the left.", "right": "It is on the right.", "next screen": "It is on the other screen.", "minimize": "Minimized.", "maximize": "It fills the screen.", "restore": "Its old size again.", "fullscreen": "Full screen on or off.", "desktop": "Here is the desktop."}[op]
    t0 = time.time()
    while time.time() - t0 < 1.5:
        if all(w.get("id") != q["wid"] for w in b.windows()):
            return f"Closed: {title}."
        time.sleep(0.03)
    return f"{title} is still open. It may be asking you something first."


# ---------- sound ----------
def _run(*args) -> str | None:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=3)
        return p.stdout if p.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def level(run=_run, which=shutil.which) -> tuple[int, bool] | None:
    """How loud the speakers are in percent, and whether they are muted."""
    if which("wpctl"):
        m = re.search(r"([\d.]+)(\s*\[MUTED\])?", (run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@") or "").partition(":")[2])
        if m:
            return round(float(m[1]) * 100), bool(m[2])
    if which("pactl"):
        m = re.search(r"(\d+)%", run("pactl", "get-sink-volume", "@DEFAULT_SINK@") or "")
        if m:
            return int(m[1]), "yes" in (run("pactl", "get-sink-mute", "@DEFAULT_SINK@") or "")
    return None


def _sound(q: dict, run=_run, which=shutil.which) -> str:
    op = q["op"]
    now = level(run, which)
    if now is None:
        return "NOT done: I cannot reach the sound settings of this computer."
    pipewire = bool(which("wpctl"))

    def mute(on: bool):
        run("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", str(int(on))) if pipewire else run("pactl", "set-sink-mute", "@DEFAULT_SINK@", str(int(on)))
    if op in ("mute", "unmute"):
        mute(op == "mute")
        return "Muted." if op == "mute" else f"The sound is on, volume {now[0]} percent."
    want = max(0, min(100, q["to"] if "to" in q else now[0] + q["by"]))
    if "by" in q and q["by"] > 0 and now[0] > 100:         # louder than 100 already: the user chose that
        want = now[0]
    run("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{want / 100:.2f}") if pipewire else run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{want}%")
    if now[1] and want >= now[0]:
        mute(False)
    got = level(run, which)
    return f"Volume {got[0] if got else want} percent."


# ---------- music and videos ----------
def _players(bus) -> list[tuple[str, str]]:
    """The programs that play something, with what they are doing: "Playing", "Paused" or "Stopped"."""
    from gi.repository import Gio, GLib
    names = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames", None, None, 0, 1000, None).unpack()[0]
    out = []
    for n in names:
        if n.startswith("org.mpris.MediaPlayer2.") and not n.endswith(".playerctld"):
            try:
                said = bus.call_sync(n, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "Get",
                                     GLib.Variant("(ss)", ("org.mpris.MediaPlayer2.Player", "PlaybackStatus")), None, Gio.DBusCallFlags.NO_AUTO_START, 700, None).unpack()[0]
                out.append((n, said))
            except GLib.Error:
                continue
    return out


def _media(q: dict, bus=None) -> str:
    op = q["op"]
    from gi.repository import Gio, GLib
    try:
        bus = bus or Gio.bus_get_sync(Gio.BusType.SESSION, None)
        players = _players(bus)
    except GLib.Error:
        return "NOT done: I cannot reach the music players."
    playing, paused = [n for n, s in players if s == "Playing"], [n for n, s in players if s == "Paused"]
    who = playing if op == "pause" else ([] if playing else paused[:1]) if op == "play" else (playing or paused)[:1]
    if not who:
        return "It is playing already." if op == "play" and playing else "Nothing is playing." if op != "play" else "There is nothing paused that I could play."
    done = 0
    for n in who:
        try:
            bus.call_sync(n, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player", {"pause": "Pause", "play": "Play", "next": "Next", "previous": "Previous"}[op], None, None, 0, 1500, None)
            done += 1
        except GLib.Error:
            continue
    return {"pause": "Paused.", "play": "Playing.", "next": "Next one.", "previous": "The one before."}[op] if done else "NOT done: the player did not react."


# ---------- the rest ----------
def battery(base: str = "/sys/class/power_supply") -> str:
    for d in sorted(Path(base).glob("*")) if Path(base).is_dir() else ():
        try:
            if (d / "type").read_text().strip() != "Battery" or (d / "scope").exists() and (d / "scope").read_text().strip() == "Device":     # not the one in the mouse
                continue
            state = (d / "status").read_text().strip().lower() if (d / "status").exists() else ""
            return f"The battery is at {int((d / 'capacity').read_text())} percent{', and it is charging' if state == 'charging' else ''}."
        except (OSError, ValueError):
            continue
    return "This computer has no battery."


def pictures(home: str) -> Path:
    """The user's folder for pictures, whatever it is called in their language."""
    try:
        said = re.search(r'^XDG_PICTURES_DIR="([^"]+)"', (Path(os.environ.get("XDG_CONFIG_HOME") or Path(home) / ".config") / "user-dirs.dirs").read_text("utf-8", "replace"), re.M)
    except OSError:
        said = None
    p = Path(said[1].replace("$HOME", home)) if said else Path(home) / "Pictures"
    return p / "Screenshots" if (p / "Screenshots").is_dir() else p


def screenshot(q: dict, b, home: str) -> str:
    """The screen in its full size, without Spor's own island. It stays on this computer."""
    from PIL import Image
    still = b.still(fresh=True)
    if still is None:
        return "NOT done: I cannot see the screen right now."
    px = still.rgb(still.pixels)
    w = b.active_window() if q.get("of") == "window" and hasattr(b, "active_window") else None
    if w:
        x, y, ww, h = w["box"]
        x0, y0 = max(0, x), max(0, y)
        px = px[y0:max(y0 + 1, y + h), x0:max(x0 + 1, x + ww)]
    folder = pictures(home)
    folder.mkdir(parents=True, exist_ok=True)
    stem, n = time.strftime("Screenshot %Y-%m-%d %H.%M.%S"), 1
    f = folder / f"{stem}.png"
    while f.exists():
        n += 1
        f = folder / f"{stem} {n}.png"
    Image.fromarray(px).save(f, compress_level=3)
    return f"Saved as {f.name} in {osp.short(str(folder), home)}."


def do(q: dict, b, home: str) -> str:
    """Does it, and tells what came of it. "NOT ..." when nothing was done."""
    op = q["op"]
    if op in ("volume", "mute", "unmute"):
        return _sound(q)
    if op in ("pause", "play", "next", "previous"):
        return _media(q)
    if op == "time":
        return f"It is {time.strftime('%H:%M')}."
    if op == "date":
        return f"Today is {time.strftime('%A')}, {time.localtime().tm_mday} {time.strftime('%B %Y')}."
    if op == "battery":
        return battery()
    if op == "lock":
        from . import unlock
        ok, why = unlock.lock()
        return "Locked." if ok else f"NOT done: {why or 'the screen could not be locked'}."
    if op == "screenshot":
        return screenshot(q, b, home)
    try:
        return _window(q, b)
    except NotImplementedError:
        return "NOT done: this desktop does not let me do that."
