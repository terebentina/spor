"""Commands that need no model: "scroll down", "next tab", "click Sign in", "go to wikipedia.org", "open the calculator".

They are turned into ordinary actions, so the safety gate judges them like everything else. What does not
fit exactly is left to the model: a wrong guess here costs more than a few seconds."""
from __future__ import annotations

import re
from urllib.parse import quote_plus

from . import everyday

SITES = {"youtube": "youtube.com", "google": "google.com", "gmail": "mail.google.com", "google maps": "maps.google.com", "wikipedia": "wikipedia.org", "github": "github.com",
         "reddit": "reddit.com", "twitter": "x.com", "x": "x.com", "facebook": "facebook.com", "instagram": "instagram.com", "linkedin": "linkedin.com", "whatsapp": "web.whatsapp.com",
         "whatsapp web": "web.whatsapp.com", "chatgpt": "chatgpt.com", "netflix": "netflix.com", "amazon": "amazon.com", "google drive": "drive.google.com", "hacker news": "news.ycombinator.com"}
NUMBERS = {"one": 1, "once": 1, "two": 2, "twice": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
POLITE = re.compile(r"^\s*((ok(ay)?|alright|so|um+|uh+|now|and|then|please|just|hey|let'?s|go ahead and|can you|could you|would you|i(?:'d| would) like you to|i want you to)[\s,]+)*|([\s,]+(please|now|for me|thanks?( you)?|again))*[\s.!?]*$", re.I)
CONTROL = re.compile(r"button|link|tab|menu|check box|radio|switch|toggle|list item|icon|tree item|entry|combo|seen text", re.I)
TAB = r"(?:browser )?tab"
TIMES = rf"(?: (\d+|{'|'.join(NUMBERS)})(?: times| pages)?)?"
KEYS = [  # what is said, the keys, only with a browser in front, what Spor says
    (rf"(?:go to |switch to |show )?(?:the )?next {TAB}", "ctrl+pagedown", True, "Next tab."),
    (rf"(?:go to |switch to |show )?(?:the )?(?:previous|last|prev) {TAB}", "ctrl+pageup", True, "Previous tab."),
    (rf"close (?:this |the |the current |my )?{TAB}", "ctrl+w", True, "Tab closed."),
    (rf"(?:reopen|bring back|open again) (?:the |my )?(?:last |closed |last closed )?{TAB}", "ctrl+shift+t", True, "Tab is back."),
    (r"(?:go )?back(?: a page| one page)?|(?:go to )?(?:the )?(?:previous|last) page", "alt+left", True, "Back."),
    (r"(?:go )?forward(?: a page| one page)?", "alt+right", True, "Forward."),
    (r"(?:refresh|reload)(?: (?:the |this )?(?:page|tab|site|website))?", "f5", True, "Reloaded."),
    (r"zoom in", "ctrl+=", False, "Zoomed in."),
    (r"zoom out", "ctrl+-", False, "Zoomed out."),
    (r"(?:reset (?:the )?zoom|normal size)", "ctrl+0", False, "Normal size."),
    (r"(?:scroll |go )?(?:all the way )?(?:down )?to the (?:bottom|end)(?: of (?:the |this )?page)?", "ctrl+end", False, "At the bottom."),
    (r"(?:scroll |go )?(?:all the way )?(?:back )?(?:up )?to the (?:top|start|beginning)(?: of (?:the |this )?page)?", "ctrl+home", False, "At the top."),
    (r"page down", "pagedown", False, "Down."), (r"page up", "pageup", False, "Up."),
    (r"select (?:all|everything)", "ctrl+a", False, "Everything is selected."),
    (r"copy(?: (?:that|this|it))?", "ctrl+c", False, "Copied."),
    (r"cut(?: (?:that|this|it))?", "ctrl+x", False, "Cut."),
    (r"save(?: (?:the|this|my) (?:file|document|changes))?", "ctrl+s", False, "I pressed Save."),
    (r"paste(?: (?:that|this|it))?(?: here)?", "ctrl+v", False, "Pasted."),
]
PRESS = re.compile(r"(?:press|hit)(?: the)? ((?:(?:ctrl|control|alt|shift|super|meta|win|windows)[\s+-]+)*(?:enter|return|escape|esc|tab|space|delete|backspace|home|end|page ?up|page ?down|up|down|left|right|f\d{1,2}|[a-z0-9]))(?: key| arrow)?" + TIMES, re.I)
SCROLL = re.compile(r"(?:keep )?scroll(?:ing)?(?: (?:the |this )?(?:page|window|list))?(?: (up|down))?(?: (?:a )?(?:little|bit|bit more|more|page|lot|further))*" + TIMES, re.I)
CLICK = re.compile(r"(?:click|tap|press|hit|push|select|choose)(?: on)?(?: the)? (.{1,60}?)(?: (button|link|tab|checkbox|check box|menu|icon|field))?", re.I)
GO = re.compile(r"(?:open|go to|go on|visit|navigate to|take me to|bring up|pull up)(?: the)?(?: website| site| page)?(?: of)? (\S+(?: (?:maps|drive|web|news))?)"
                r"(?: (?:in|on) (?:my |the |this |a |another )?(?:current |open |new |same |existing |active |separate )?(?:browser )?tab)?(?: (?:in|on|with|using) (?:my |the )?(?:google )?(?:chrome|chromium|firefox|edge|browser))?"
                r"(?: (?:in|on) (?:my |the |this |a |another )?(?:current |open |new |same |existing |active |separate )?(?:browser )?tab)?", re.I)
# "open a new tab in Chrome and go to ...", "switch to Firefox and search for ...": one step, because a page opens in a new tab anyway
IN_NEW_TAB = re.compile(rf"(?:(?:open|make|create) (?:up )?(?:(?:a )?new|another)(?: (?P<of>{everyday.BROWSER}))? tab(?: (?:in|on) (?:my |the )?(?P<in>{everyday.BROWSER}))?"
                        rf"|(?:open|switch to|go to) (?:my |the )?(?P<first>{everyday.BROWSER})),? (?:and |then )+(?P<rest>.+)", re.I)
SEARCH = re.compile(r"(?:google|search (?:google|the web|the internet|online) for|look up on google) (?P<a>.{2,90})|(?:search for|look up) (?P<b>.{2,90}) (?:on google|on the (?:web|internet)|online)", re.I)
SEARCH_THERE = re.compile(r"(?:search for|google|look up) (?P<a>.{2,90})", re.I)
NTH_TAB = re.compile(r"(?:(?:switch|go|change|jump) to |show(?: me)? )(?:the )?(?:(?P<nth>first|second|third|fourth|fifth|sixth|seventh|eighth) (?:browser )?tab|(?:browser )?tab (?:number )?(?P<n>[1-8]|one|two|three|four|five|six|seven|eight))", re.I)
NTH = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth")
# one quoted text and nothing after it: 'type "hello" and then press "enter"' is a case for the model
TYPE = re.compile(r"(?:type|write|enter) (?:in )?(?:\"([^\"“”]+)\"|“([^“”]+)”|‘([^‘’]+)’|'([^']+)')", re.I | re.S)
# the ending of a file, not of a web address: "open budget.xlsx"
FILE_NAME = re.compile(r"[^/:]+\.(txt|pdf|md|csv|tsv|py|ipynb|docx?|xlsx?|pptx?|od[tsp]|rtf|png|jpe?g|gif|svg|webp|bmp|heic|mp[34]|m4a|mkv|webm|avi|wav|flac|ogg|zip|tar|gz|7z|rar|"
                       r"sh|exe|msi|deb|rpm|appimage|iso|json|ya?ml|toml|xml|html?|css|js|ts|log|ini|conf|cfg|tex|bib|epub|sql|db|sqlite|c|h|cpp|java|psd|xcf|kdbx)", re.I)
# a Guide drawing without a model: a circle around the one control with this name
POINT = re.compile(r"(?:show me|point (?:to|at)|where(?:'s| is)|highlight)(?: the)? (.{1,60}?)(?: (button|link|tab|checkbox|check box|menu|icon|field))?", re.I)
OPEN = re.compile(r"(?:open|start|launch|run|fire up|bring up)(?: up)?(?: (?:the|my|a|an))? (.{2,40}?)( app| application| program)?", re.I)
# names of programs that may as well be a folder, a page or a part of the window in front: a program only with "app" behind them
VAGUE = {"calendar", "email", "mail", "email client", "mail client", "presentation", "spreadsheet", "console", "code", "studio", "designer", "assistant", "settings", "menu", "help",
         "home", "search", "music", "videos", "pictures", "documents", "downloads", "desktop", "discover", "store"}
HOST = re.compile(r"(?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?(?:/\S*)?", re.I)


def count(word: str | None) -> int:
    n = int(word) if word and word.isdigit() else NUMBERS.get((word or "").lower(), 1)
    return max(1, min(n, 20))


def plain(text: str) -> str:
    """For comparing a spoken label with one on the screen."""
    return " ".join(re.sub(r"[^\w\s]+", " ", (text or "").lower()).split())


def strip_polite(text: str) -> str:
    was = None
    while was != text:
        was, text = text, POLITE.sub("", text, count=0)
    return text.strip()


def program(name: str, app_said: bool = False) -> dict | None:
    """Opening an installed program by its exact name, by the kind it is ("the calculator") or by a name everybody uses for it."""
    from . import apps
    from .launcher import ALIASES, APPS
    key = " ".join(name.lower().split())
    if key in VAGUE and not app_said:
        return None
    if key in APPS or key in ALIASES:
        say = key if key in ("chrome", "firefox", "edge", "chromium", "google chrome", "microsoft edge", "mousepad", "kate", "notepad", "dolphin", "explorer") else ""
        return {"action": "open_app", "app": key, "program": key, "said": f"{say.title()} is open." if say else f"The {key} {'are' if key == 'files' else 'is'} open."}
    app = apps.exact(key)
    if app is None:
        return None
    kind = key in apps.KINDS
    return {"action": "open_app", "app": key if kind else app.name, "program": key, "said": f"The {key} is open." if kind else f"{app.name} is open."}


def _page(site: str, app: str = "browser") -> dict:
    return {"action": "open_app", "app": app, "text": site if "://" in site else "https://" + site, "said": f"{site} is open."}


def _site(t: str) -> str:
    m = GO.fullmatch(t)
    site = (SITES.get(m.group(1).lower()) or (m.group(1) if HOST.fullmatch(m.group(1)) else "")) if m else ""
    return "" if FILE_NAME.fullmatch(site) else site


def _results(m: re.Match | None, app: str = "browser") -> dict | None:
    """The page with what Google finds. More than words to look for ("... and buy the cheapest") is a task for the model."""
    words = next((g for g in m.groups() if g), "").strip(" \"'“”.?!") if m else ""
    if not words or f"google {words}".lower() in (*SITES, "google chrome") or re.search(r",|\b(?:and|then|tab|tell me|it|this|that)\b", words, re.I):
        return None
    return {**_page("https://www.google.com/search?q=" + quote_plus(words), app), "said": f"Here is what Google finds for {words}."}


def _in_new_tab(t: str) -> dict | None:
    m = IN_NEW_TAB.fullmatch(t)
    if m is None or re.search(r"\btab\b", m["rest"], re.I):         # "... in my current tab"
        return None
    app = re.sub(r"^(?:google|mozilla|microsoft|web|internet) ", "", (m["of"] or m["in"] or m["first"] or "browser").lower())
    site = _site(m["rest"])
    return _page(site, app) if site else _results(SEARCH.fullmatch(m["rest"]) or SEARCH_THERE.fullmatch(m["rest"]), app)


def parse(text: str) -> dict | None:
    """The command as one action, or None. {"labels": [...]} is a thing on the screen that still has to be found."""
    t = " ".join(strip_polite(text).split())
    if not t or len(t) > 120:
        return None
    m = TYPE.fullmatch(" ".join(text.split()).strip(" .!"))
    if m:
        return {"action": "type", "text": next(g for g in m.groups() if g), "said": "Typed."}
    m = SCROLL.fullmatch(t)
    if m:
        way = (m.group(1) or "down").lower()
        return {"action": "scroll", "direction": way, "times": count(m.group(2)), "said": f"Scrolled {way}."}
    for pat, keys, browser, said in KEYS:
        if re.fullmatch(pat, t, re.I):
            return {"action": "key", "keys": keys, "browser": browser, "said": said}
    m = PRESS.fullmatch(t)
    if m:
        keys = re.sub(r"[\s+-]+", "+", m.group(1).lower().replace("page up", "pageup").replace("page down", "pagedown")).replace("control", "ctrl").replace("windows", "super").replace("win+", "super+")
        return {"action": "key", "keys": keys, "times": count(m.group(2)), "said": "Done."}
    if site := _site(t):
        return _page(site)
    if (q := _in_new_tab(t) or _results(SEARCH.fullmatch(t))) is not None:
        return q
    if m := NTH_TAB.fullmatch(t):
        n = NTH.index(m["nth"].lower()) + 1 if m["nth"] else count(m["n"])
        return {"action": "key", "keys": f"alt+{n}", "browser": True, "said": f"Tab {n}."}
    m = OPEN.fullmatch(t)
    if m and (q := program(m.group(1), bool(m.group(2)))) is not None:
        return q
    q = everyday.parse(t)
    if q is not None:
        return q
    m = POINT.fullmatch(t)
    if m and plain(m.group(1)) not in ("", "it", "this", "that", "here", "there", "one", "all", "numbers", "how", "what"):
        return {"action": "show", "labels": [m.group(1)], "kind": (m.group(2) or "").lower(), "said": "There it is."}
    m = CLICK.fullmatch(t)
    if m and plain(m.group(1)) not in ("", "it", "this", "that", "here", "there", "one", "all"):
        full = CLICK.fullmatch(" ".join(text.split()).strip(" .!?"))   # "click Join now": the last word is part of the name
        return {"action": "click", "labels": list(dict.fromkeys([*([full.group(1)] if full else []), m.group(1)])), "kind": (m.group(2) or "").lower(), "said": ""}
    return None


def find(labels: list[str], kind: str, elements) -> object | None:
    """The one control with exactly this name. Two of them, or only a similar one, is a case for the model."""
    return next((e for e in (_find(x, kind, elements) for x in labels) if e is not None), None)


def _find(label: str, kind: str, elements) -> object | None:
    want = plain(label)
    full = plain(f"{label} {kind}") if kind else want
    hits = [e for e in elements if CONTROL.search(e.role) and "disabled" not in e.states and plain(e.name) in (want, full)]
    if kind in ("button", "link", "tab"):
        hits = [e for e in hits if kind in e.role] or hits
    top = [e for e in hits if not e.layer] or hits   # an open menu or dialog lies on top
    here = [e for e in top if "offscreen" not in e.states] or top
    return here[0] if len(here) == 1 else None


def changes_nothing(q: dict) -> bool:
    """Scrolling, zooming, tabs and opening a page: no file can change, so no restore point and no reading first."""
    if q["action"] == "everyday":
        return q["op"] != "screenshot"        # a new file: "undo that" takes it back
    return q["action"] in ("scroll", "open_app", "numbers", "show", "inspect", "clipboard") or bool(q.get("browser")) or q.get("keys") in ("ctrl+=", "ctrl+-", "ctrl+0", "ctrl+end", "ctrl+home", "pagedown", "pageup")
