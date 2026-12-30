"""Whole actions: named jobs that Spor carries out on the screen step by step and then checks.

A small model loses track of the cursor, the open folder and item numbers that change. So it names
what it wants (these files, that folder, this text) and plain code does the clicking and typing."""
from __future__ import annotations

import fnmatch
import os
import re
import time

from . import a11y
from . import files as fileops
from . import osp, reading
from .elements import open_list
from .safety import OFFICE_APPS, orders_in
from .textedit import closest_line, find_all, keeps_original, line_changes, line_span, pick_option, real_breaks, to_append, whole_words

TRASH = "the trash"
EDITOR_CLASSES = ("mousepad", "kate", "kwrite", "notepad")
FILES_CLASSES = ("dolphin", "nautilus", "thunar")
# about places in a text. "All" and "every" alone are not: "fix the date in every open file, then add Bob" names no place
EVERYWHERE = re.compile(r"\b(everywhere|throughout|(every|each|all|both)( the| of the)? (places?|occurrences?|instances?|mentions?|times?|spots?))\b", re.I)


class Hands:
    """Mixed into Agent: uses its backend (b), launcher, home, ledger and pause handling."""

    # ---------------- paths ----------------
    def _abs_path(self, p: str) -> str:
        return os.path.normpath(osp.expand(str(p or "").strip().strip("'\"").rstrip("/") or "~", self.home))

    def _short(self, p: str) -> str:
        return osp.short(p, self.home)

    def _named(self, name: str) -> list[str]:
        """Every file or folder with this name in the allowed folders."""
        hits = set()
        for root in self.allowed_roots:
            for d, dirs, files in os.walk(root):
                dirs[:] = [x for x in dirs if not x.startswith(".")]
                if d[len(root):].count(os.sep) >= 4:
                    dirs[:] = []
                hits |= {os.path.join(d, n) for n in dirs + files if n.lower() == name.lower()}
        return sorted(hits)

    def _find_files(self, wanted: list) -> tuple[list[str], list[str]]:
        """Full paths of the files the model named: a path, a pattern like ~/Downloads/*.jpg, or a bare
        name that fits exactly one file. Second list: what could not be found."""
        out, missing = [], []
        for w in wanted or []:
            w = str(w).strip().strip("'\"").rstrip("/")
            p = self._abs_path(w)
            if os.path.lexists(p) and w:
                hits = [p]
            elif any(c in w for c in "*?["):
                d, pat = os.path.split(p)
                names = sorted(os.listdir(d)) if os.path.isdir(d) else []
                hits = [os.path.join(d, n) for n in names if not n.startswith(".") and fnmatch.fnmatch(n.lower(), pat.lower())]
            else:
                hits = self._named(os.path.basename(w))
                if len(hits) > 1:
                    missing.append(f"{w} (there are {len(hits)}: {', '.join(map(self._short, hits[:4]))}; give the full path)")
                    continue
            if hits:
                out += [h for h in hits if h not in out]
            else:
                missing.append(w)
        hidden = [f for f in out if self._hidden_name(f)]
        return [f for f in out if f not in hidden], missing + ["a file that the user keeps hidden"] * bool(hidden)

    # ---------------- reading without a window ----------------
    def _files_to_read(self, wanted: list) -> tuple[list[str], list[str]]:
        """Like _find_files. A folder stands for every file in it, and ** reaches into the folders below."""
        out, missing = [], []
        for w in wanted or []:
            w = str(w).strip().strip("'\"")
            p = self._abs_path(w)
            if os.path.isdir(p):
                hits = [os.path.join(p, n) for n in sorted(os.listdir(p)) if not n.startswith(".")]
                gone = [] if any(map(os.path.isfile, hits)) else [f"{w} (a folder without files in it)"]
            elif "**" in w:
                top, pat, seen, hits = p.split("**", 1)[0].rstrip("/") or "/", os.path.basename(p), 0, []
                for d, dirs, names in os.walk(top) if not self.gate._outside_path(top, True) else ():
                    dirs[:] = sorted(x for x in dirs if not x.startswith(".") and x != "node_modules")
                    hits += [os.path.join(d, n) for n in sorted(names) if not n.startswith(".") and fnmatch.fnmatch(n.lower(), pat.lower())]
                    if (seen := seen + len(names)) > 20000:
                        break
                gone = [] if hits else [w]
            else:
                hits, gone = self._find_files([w])
                hits = hits if len(hits) == 1 else [h for h in hits if os.path.isfile(h)]       # a pattern also fits folders
            out += [h for h in hits if h not in out and os.path.isfile(h)]
            missing += gone
        hidden = [f for f in out if self._hidden_name(f)]
        return [f for f in out if f not in hidden], missing + ["a file that the user keeps hidden"] * bool(hidden)

    def _read_files(self, act: dict) -> str:
        """Many files in one step: their text stands in FILES READ from the next look on."""
        files, missing = self._files_to_read(act.get("files") or [])
        missing += [m for m in act.get("missing") or [] if m not in missing]
        if not files:
            return "error: no such file: " + (", ".join(missing)[:400] or "none was named") + ". ALL FILES lists what is there"
        self._shelf.words = (lambda im: reading.as_lines(self.eyes.reader.once(im))) if self.eyes.can_read() else None
        got, why = self._shelf.read(files, int(act.get("from") or 0), self.stop_event)
        self._mark_orders(got)
        said = f"read {len(got)} file{'s' * (len(got) != 1)}, {sum(len(p.text) for p in got):,} characters: see FILES READ" if got else "error: none of these files could be read"
        if why:
            said += ". Not read: " + "; ".join(why)[:600]
        if missing:
            said += ". No such file: " + ", ".join(missing)[:300]
        open_now = [os.path.basename(p.path) for p in got if any((w["title"] or "").startswith("*") and os.path.basename(p.path) in w["title"] for w in self.b.windows())]
        return said + (f". {', '.join(open_now)[:200]} has unsaved changes in a window; this is what is on the disk" if open_now else "")

    def _mark_orders(self, papers: list):
        """What stands in a file is data: lines that give orders are marked, and the gate knows where the words came from."""
        for p in papers:
            shown = p.text[p.start:p.start + 60_000]
            before = p.text.count("\n", 0, p.start)
            bad, fl = orders_in(shown)
            p.orders = {before + i for i in bad}
            name = os.path.basename(p.path)
            self.gate.flags.texts = (self.gate.flags.texts + fl.texts)[-50:]
            self.gate.flags.tokens |= fl.tokens
            self.gate.flags.places |= {name} if fl.texts else set()
            self.gate.note_file(name, shown)

    # ---------------- windows ----------------
    def _front_kind(self) -> str:
        a = self.b.active_window() if hasattr(self.b, "active_window") else None
        c = str((a or {}).get("app") or (a or {}).get("cls") or "").lower()
        if not c and a is not None:
            c = next((str(w["app"] or "").lower() for w in self.b.windows() if w["active"]), "")
        return "files" if any(x in c for x in FILES_CLASSES) else "editor" if any(x in c for x in EDITOR_CLASSES) else \
            "browser" if any(x in c for x in ("firefox", "chrom", "msedge")) else c

    # ---------------- files ----------------
    def _in_the_way(self, act: dict) -> list[str]:
        """Names that stand at the target already: what `replace` would put in the trash."""
        to = self._abs_path(act.get("to") or "~")
        files = [self._abs_path(f) for f in act.get("files") or []]
        spots = [os.path.join(to, os.path.basename(f)) for f in files] if os.path.isdir(to) else [to]
        return [os.path.basename(p) for p in spots if os.path.lexists(p) and p not in files]

    def _transfer(self, act: dict) -> str:
        move = act["action"] == "move_files"
        files, missing = self._find_files(act.get("files") or [])
        lost = [m for m in missing if not re.search(r"[*?\[]", m)]  # a pattern may fit nothing
        if lost or missing and not files:
            return f"error: not found: {', '.join(lost or missing)}. Use the exact paths from ALL FILES"
        if not files:
            return "error: give the files as full paths, like ~/Downloads/a.pdf"
        to = act.get("to") or ""
        dest = None if to == TRASH else self._abs_path(to)
        new_name = None
        if dest is not None and not os.path.isdir(dest):
            parent, last = os.path.split(dest)
            folder_meant = str(to).rstrip().endswith(("/", "\\"))
            if len(files) == 1 and os.path.isdir(parent) and not folder_meant and last != os.path.basename(files[0]) and (
                    os.path.isdir(files[0]) or (e := os.path.splitext(last)[1]) and (e.lower() == os.path.splitext(files[0])[1].lower() or fileops.ending(last))):
                dest, new_name = parent, last      # "copy a.txt to b.txt"
            elif len(files) == 1 and last == os.path.basename(files[0]) and os.path.isdir(parent):
                dest = parent
            else:
                return f'error: there is no folder {to}. Create it first: {{"action": "make_folder", "path": "{to}"}}'
        swap = bool(act.get("replace"))
        how = '. If GOAL says that this one should replace it, do the same action again with "replace": true; the old one goes to the trash'
        if new_name and os.path.exists(os.path.join(dest, new_name)) and not swap:
            return f"NOT done: {self._short(dest)}/{new_name} already exists; nothing was moved or overwritten{how}"
        done, word = [], "moved" if move else "copied"
        if dest is not None:
            same = [os.path.basename(f) for f in files]
            twice = sorted({n for n in same if same.count(n) > 1})
            if twice:       # the second would take the place of the first
                return (f"NOT done: more than one of these files is called {', '.join(twice)[:120]}. Nothing was {word}. "
                        "Do them one at a time, each with a new name as its target")
            here = [f for f in files if os.path.dirname(f) == dest]
            if here and new_name:
                return self._instead(os.path.join(dest, new_name), lambda: self._rename({"path": here[0], "name": new_name}) if move
                                     else self._duplicate(here[0], new_name))
            files = [f for f in files if f not in here]
            if not files:
                return f"nothing to do: {', '.join(os.path.basename(f) for f in here)} {'is' if len(here) == 1 else 'are'} already in {to}"
            taken = [n for n in (new_name or os.path.basename(f) for f in files) if os.path.lexists(os.path.join(dest, n))]
            if taken and not swap:
                return f"NOT done: {self._short(dest)} already has {', '.join(taken)[:150]}. Nothing was moved or overwritten{how}"
            if any(os.path.isdir(os.path.join(dest, n)) for n in taken):
                return f"NOT done: {', '.join(taken)[:150]} in {self._short(dest)} is a folder; Spor does not replace whole folders"
        failed, replaced = [], []
        for f in files:
            try:
                if dest is None:
                    self._binned[f] = fileops.trash(f)
                    self._gone.add(f)
                else:
                    target = os.path.join(dest, new_name or os.path.basename(f))
                    old = None
                    if swap and os.path.lexists(target):
                        old = self._binned[target] = fileops.trash(target)
                    try:
                        (fileops.move if move else fileops.copy)(f, target)
                    except OSError:
                        if old and not os.path.lexists(target):       # the new one did not come: the old one goes back
                            fileops.untrash(old, target)
                            self._binned.pop(target, None)
                        raise
                    if target in self._binned and swap:
                        replaced.append(os.path.basename(target))
                    self._made_here(f, target, copy=not move)
                    if move:
                        self._gone.add(f)
                        self._landed[f] = target
                        self._landed.pop(target, None)
                done.append(os.path.basename(f))
            except OSError as e:
                failed.append(f"{os.path.basename(f)} ({e.strerror or e})")
        if failed:
            return f"error: {word} {len(done)} ({', '.join(done)[:150] or 'nothing'}), but not {', '.join(failed)[:200]}"
        if replaced:
            to = f"{to} (the old {', '.join(replaced)[:150]} went to the trash)"
        if new_name:
            return f"{word} {done[0]} to {self._short(os.path.join(dest, new_name))}" + (" (the old one went to the trash)" if replaced else "") + \
                ("" if move else "; the original stays")
        if dest is None:
            return f"moved {len(done)} to the trash: {', '.join(done)[:300]}. They are gone from their folder (take_back puts them there again)"
        return f"{word} {len(done)}: {', '.join(done)[:300]} to {to}. They are there now" + ("" if move else "; the originals stay")

    def _instead(self, target: str, do) -> str:
        """Do something that makes `target`; a file that stands there (replace = true, checked before) goes to the trash first."""
        if not os.path.lexists(target):
            return do()
        if os.path.isdir(target):
            return f"NOT done: {self._short(target)} is a folder; Spor does not replace whole folders"
        try:
            old = self._binned[target] = fileops.trash(target)
        except OSError as e:
            return f"error: {os.path.basename(target)} could not be put in the trash ({e.strerror or e})"
        said = do()
        if os.path.lexists(target):
            return said + " (the old one went to the trash)"
        if old:
            fileops.untrash(old, target)
            self._binned.pop(target, None)
        return said

    def _take_back(self, act: dict) -> str:
        """Out of the trash again: only what Spor itself put there during this task. The rest of the trash is the user's."""
        done, failed = [], []
        for x in act.get("files") or []:
            path = self._abs_path(str(x))
            path = path if path in self._binned else next((p for p in reversed(self._binned) if os.path.basename(p) == os.path.basename(path)), path)
            name = os.path.basename(path)
            if path not in self._binned:
                failed.append(f"{name}: you did not put it in the trash during this task")
                continue
            spot = self._binned[path]
            try:
                if spot and os.path.lexists(spot):
                    fileops.untrash(spot, path)
                elif os.path.lexists(path):
                    raise FileExistsError(17, "there is a new file with this name")
                elif self.rewind is not None:     # it is no longer in the trash: take the copy made before the task
                    root = next((r["root"] for r in self.rewind.snaps[0]["roots"] if osp.inside(path, r["root"])), None) if self.rewind.snaps else None
                    if root:
                        self.rewind.restore(0, os.path.relpath(path, root).replace(os.sep, "/"))
            except OSError as e:
                failed.append(f"{name}: {e.strerror or e}")
                continue
            if os.path.lexists(path):
                self._binned.pop(path)
                self._gone.discard(path)
                done.append(self._short(path))
            else:
                failed.append(f"{name}: it can only be put back by hand, from the trash")
        said = f"put back: {', '.join(done)[:300]}" if done else ""
        return said if not failed else f"error: {said + '. ' if said else ''}not put back: {'; '.join(failed)[:300]}"

    def _duplicate(self, path: str, name: str) -> str:
        """A copy in the same folder under another name (the file manager's "duplicate here")."""
        folder = os.path.dirname(path)
        try:
            fileops.copy(path, os.path.join(folder, name))
        except OSError as e:
            return f"error: no copy made ({e.strerror or e})"
        self._made_here(path, os.path.join(folder, name), copy=True)
        return f"copied {os.path.basename(path)} to {self._short(os.path.join(folder, name))}. The original stays"

    def _rename(self, act: dict) -> str:
        files, missing = self._find_files([act.get("path")])
        if not files:
            return f"error: not found: {', '.join(missing) or act.get('path')}. Use the exact path from FILES"
        old = files[0]
        folder, name = os.path.dirname(old), os.path.basename(str(act.get("name") or "").strip().strip("'\"").rstrip("/"))
        if not name:
            return "error: give the new name"
        ext = fileops.ending(os.path.basename(old)) or os.path.splitext(old)[1]
        if ext and os.path.isfile(old) and not name.lower().endswith(ext.lower()) and not fileops.ending(name):
            name += ext
        new = os.path.join(folder, name)
        capitals = name != os.path.basename(old) and name.lower() == os.path.basename(old).lower() and os.path.exists(new) and os.path.samefile(old, new)
        if os.path.lexists(new) and not capitals:     # on some drives "Notes.txt" and "notes.txt" are one file, and may be renamed all the same
            return f"NOT done: {self._short(folder)}/{name} already exists"
        try:
            os.rename(old, new) if capitals else fileops.move(old, new)
            self._gone.add(old)
            self._made_here(old, new)
        except OSError as e:
            return f"error: not renamed ({e.strerror or e})"
        t = time.time()

        def renamed():
            there = os.listdir(folder)
            return name in there and os.path.basename(old) not in there
        while time.time() - t < 4 and not renamed():
            time.sleep(0.1)
        if renamed():
            self._landed[old] = os.path.join(folder, name)
            self._landed.pop(os.path.join(folder, name), None)
            more = re.search(r"\b(files|photos|pictures|images|documents|notes|all|each|every|both|two|three|four|five)\b", self.ledger.text, re.I)
            return f"renamed {os.path.basename(old)} to {name}. It is at {self._short(os.path.join(folder, name))} now" + \
                (". If another file needs a new name, use rename_file again" if more else "")
        return "the rename did not happen. Look at the screen: a dialog may be open"

    def _make_folder(self, act: dict) -> str:
        path = self._abs_path(act.get("path"))
        if os.path.isdir(path):
            return f"the folder {self._short(path)} exists already"
        try:
            fileops.make_folder(path)
        except OSError as e:
            return f"error: the folder was not created ({e.strerror or e})"
        return f"created the folder {self._short(path)}. It is empty"

    # ---------------- web forms ----------------
    def _choose(self, act: dict) -> str:
        """Pick one choice of a drop-down by its text, with the arrow keys."""
        el, want = self._elements.get(act.get("id")), str(act.get("option") or "").strip()
        if el is None:
            return f"error: no element with id {act.get('id')}; use the id of the combo box"
        if want.lower() in ("portrait", "landscape"):
            self._turned = want.lower()
        if el.role in ("radio button", "check box"):
            if el.role == "check box" and want and want.lower() not in el.name.lower() and want.lower() not in ("tick", "check", "on", "yes", "true", "untick", "uncheck", "off", "no", "false"):
                return (f"NOT done: [{el.id}] is the check box {el.name!r}, not a drop-down; clicking it would tick or untick it. "
                        "choose works on combo boxes: use the id of the drop-down that holds the choice")
            self._click_el(el)
            return f"clicked {el.role} {el.name!r}"
        if "split" in el.states or "drawn" in el.states:
            return self._choose_split(el, want)
        if el.role != "combo box":
            return f"NOT done: {el.role} {el.name!r} is not a drop-down"
        opts, now = a11y.options(el)
        if not opts:
            self._click_el(el)
            return f"opened {el.name!r}; its choices are listed in ELEMENTS now, click the right one"
        i = pick_option(opts, want)
        if i is None:
            return f"error: {el.name!r} has no single choice {want!r}. Its choices: {' / '.join(opts)[:400]}"
        if now == opts[i]:
            return f"{el.name!r} is set to {now!r} already"
        self._into_view(el)
        if not a11y.focus(el):
            if not el.page:         # the arrow keys would go to another field (GTK's file dialogs)
                return self._choose_split(el, opts[i])
            self._click_el(el)
            time.sleep(0.2)
            self.b.key("Escape")
        time.sleep(0.1)
        for _ in range(len(opts) + 2):
            at = opts.index(now) if now in opts else -1
            if at == i:
                self._last_app = el.app
                return f"chose {now!r} in {el.name!r}"
            self.b.key("Down" if at < i else "Up")
            t, was = time.time(), now
            while now == was and time.time() - t < 0.5:
                time.sleep(0.03)
                now = a11y.options(el)[1]
            if now == was:
                break
        if el.page and self._from_drawn_list(el, opts[i]):
            self._last_app = el.app
            return f"chose {opts[i]!r} in {el.name!r}"
        return f"error: {el.name!r} still shows {a11y.options(el)[1]!r}, not {opts[i]!r}"

    def _from_drawn_list(self, el, want: str) -> bool:
        """A drop-down that a page draws itself (the settings of VS Code): the arrow keys do nothing until its list is open."""
        key = lambda e: (e.role, e.name, e.box)     # noqa: E731
        was = {key(e) for e in self.b.snapshot(2000)}
        self._click_el(el)
        t, hit = time.time(), None
        while hit is None and time.time() - t < 1.5 and not self.stop_event.is_set():
            time.sleep(0.1)
            hit = next((e for e in self.b.snapshot(2000) if e.role in ("list item", "menu item", "option") and key(e) not in was and "offscreen" not in e.states and
                        (e.name == want or re.split(r"\.\s|\n", e.name)[0] == want)), None)      # "afterDelay. An editor with changes is ..."
        if hit is None:
            self.b.key("Escape")
            return False
        self._click_el(hit)
        t = time.time()
        while a11y.options(el)[1] != want and time.time() - t < 1:
            time.sleep(0.05)
        return a11y.options(el)[1] == want

    def _choose_split(self, el, want: str) -> str:
        """Open the list behind the small arrow of a button (or of a drop-down that tells nothing), and pick from it. Colors also by
        their code (#ff8000)."""
        x, y = self._safe_point(el.box[0] + el.box[2] - 7, el.center[1]) if "split" in el.states else self._safe_point(*el.center)
        self._last_app = el.app
        now = self.b.snapshot()
        if el.layer == 1 and (open_list(now) if el.app == "soffice" else any(e.layer == 0 for e in now)):      # the click would only close that one
            self.b.key("Escape")
            time.sleep(0.2)
            now = []
        was = {(e.role, e.name, e.box) for e in now if e.layer == 0}
        self.b.click(x, y)
        own = lambda e: e.layer == 0 and (e.role, e.name, e.box) not in was      # not the dialog the drop-down is in  # noqa: E731

        def listed(seconds: float, right=lambda e: True) -> list:
            t = time.time()
            while True:
                time.sleep(0.1)
                got = [e for e in self.b.snapshot() if own(e) and e.name and e.role in ("list item", "push button", "menu item", "toggle button", "radio button", "check box", "table cell", "entry", "text")]
                if any(right(e) for e in got) or time.time() - t > seconds:
                    return got
        got = listed(1.5)
        if not got and el.layer == 0:       # the click may have closed the list of another one
            self.b.click(x, y)
            got = listed(1.5)
        if not got:
            getattr(self, "_choose_failed", set()).add(el.name)
            return (f"error: no list opened at {el.name!r}. Click it to open its list (allowed now), then pick the choice by its id, "
                    "or focus it and step with the Down key")
        code = re.fullmatch(r"#?([0-9a-fA-F]{6})", want)
        names = list(dict.fromkeys(e.name for e in got))      # a color used before is there twice
        if code and (custom := next((e for e in got if e.role == "push button" and re.search(r"^(custom|more|other) colou?r|\.\.\.$|\u2026$", e.name, re.I)), None)):
            same = next((e for e in got if e.name.lstrip("#").lower() == code[1].lower()), None)     # used before: it is under "Recent"
            if same is None:
                self._click_el(custom)
                hexes = lambda e: re.search(r"\bhex\b", e.name, re.I) and e.role in ("text", "entry")     # noqa: E731
                listed(2.5, hexes)
                for _ in range(3):
                    time.sleep(0.4)             # a dialog that opens tells old places at first, and fills in the old color
                    now = self.b.snapshot()
                    field = next((e for e in now if e.layer == 0 and hexes(e)), None)
                    ok = next((e for e in now if e.layer == 0 and e.role == "push button" and e.name.lower() == "ok"), None)
                    if field is None or ok is None:
                        return f"opened the color dialog of {el.name!r}: fill in {want} there and confirm it"
                    self._click_el(field)
                    self.b.key("ctrl+a")
                    time.sleep(0.05)
                    self._type(code[1])
                    self.b.key("Tab")
                    time.sleep(0.2)
                    if (now := (a11y.read_value(field) or "").lstrip("#").lower()) == code[1].lower():
                        self._click_el(ok)
                        time.sleep(0.3)
                        return f"chose the color #{code[1]} in {el.name!r}"
                return f"error: the color dialog of {el.name!r} is open and shows {now!r} instead of {code[1]!r}: correct it there"
            self._click_el(same)
            return f"chose the color #{code[1]} in {el.name!r}"
        i = pick_option(names, want)
        for _ in range(30 if want and "drawn" in el.states else 0):       # a long list tells only the part that shows
            if i is not None:
                break
            at = got[len(got) // 2].center
            self.b.scroll(*at, 3)
            time.sleep(0.15)
            got = listed(0.5)
            more = [e.name for e in got if e.name not in names]
            if not more:
                break
            names += more
            i = pick_option([e.name for e in got], want)
            i = None if i is None else names.index(got[i].name)
        if i is None:
            return f"opened the list of {el.name!r}. " + (f"It has no single choice {want!r}. " if want else "") + f"Its choices: {' / '.join(names)[:500]}. Click one, or key Escape"
        self._click_el(next(e for e in got if e.name == names[i]))
        time.sleep(0.3)
        if any(own(e) and e.name in names and e.box != el.box for e in self.b.snapshot()):       # GTK gives the closed drop-down the name of its choice
            return f"clicked {names[i]!r} in the list of {el.name!r}, and the list is still open: click it there, or key Escape"
        if "drawn" in el.states and el.layer == 1:      # out of the side panel: there LibreOffice swallows shortcuts. What is selected stays selected
            self.b.key("Escape")
        return f"chose {names[i]!r} in {el.name!r}"

    # ---------------- text editor ----------------
    def _write_file(self, act: dict) -> str:
        """A new text file in one go: an empty document, the text, the name."""
        path, text = self._abs_path(act.get("path")), real_breaks(str(act.get("text") or ""), self._small())
        if not text.strip():
            return "error: give the whole text of the file"
        if os.path.isdir(path):
            return "error: give a full file name, like ~/Documents/name.txt"
        own = path in self._made and not any(self._abs_path(t.lstrip("* ").split(" - ")[0]) == path for t in (w["title"] or "" for w in self.b.windows()))
        if os.path.lexists(path) and not own:
            return f"NOT done: {self._short(path)} exists already. " + \
                (f'Change it with edit_text or append_text and "path": "{self._short(path)}"' if self._by_path() else "Open it and use edit_text or append_text")
        if not os.path.isdir(os.path.dirname(path)):
            said = self._make_folder({"path": os.path.dirname(path)})
            if not os.path.isdir(os.path.dirname(path)):
                return said
        try:
            fileops.write_new(path, text, replace=own)   # exactly as given: a program's output may end without a newline
        except OSError as e:
            return f"error: not written ({e.strerror or e})"
        self._made.add(path)
        if getattr(self.brain, "series", False):
            self._shelf.read([path])         # how it is on the disk stands in FILES READ: the look at the result, without a window
        begins = " ".join(text.split())
        begins = begins if len(begins) <= 80 else begins[:77] + "..."
        return f"wrote and saved {self._short(path)}" + (" again" if own else "") + f". It now says {begins!r}. To change it later, write_file it again with the whole new text"

    def _small(self) -> bool:
        """The small model on this computer: its known slips are repaired, a better model's words are taken as they are."""
        from .brain import Brain
        return type(self.brain) is Brain

    def _editor_area(self):
        """(text area element, its full text) of the text editor in front, or of the only other one open."""
        if self._front_kind() != "editor":
            have = self._open_window_of("text editor")
            if have is None or not hasattr(self.b, "focus_window") or not self.b.focus_window(have):
                return None, ""
            time.sleep(0.3)
        if self._front_hidden():  # an error text could quote its lines
            return None, ""
        title = self._front_title()
        areas = [e for e in self.b.snapshot() if e.role == "text" and e.acc is not None and e.box[3] > 60]
        areas = [e for e in areas if e.win == title] or areas
        if not areas:
            return None, ""
        el = max(areas, key=lambda e: e.box[2] * e.box[3])
        full = a11y.full_text(el.acc)
        return (el, full) if full is not None else (None, "")

    def _menu_away(self):
        """Close an open menu or search bar, so that keys go to the text."""
        if any(e.layer == 0 for e in self._elements.values()) and self._file_dialog is None:
            self.b.key("Escape")
            time.sleep(0.15)

    def _made_here(self, old: str, new: str, copy: bool = False):
        """A copy this task made, or a file of its own under a new name: to change it is part of the same work."""
        if copy:
            self._copied.add(new)
        for own in (self._made, self._copied):
            if old in own and not copy:
                own.add(new)

    def _beside_screen(self, act: dict) -> bool:
        """This change may go straight into a file: what is on the screen does not matter for it."""
        return act.get("action") in ("edit_text", "append_text") and bool(str(act.get("path") or "").strip()) and self._by_path()

    def _by_path(self) -> bool:
        """May a text file be changed without opening it? Not by the small model, which is not told about it, and not in a lesson: there the user wants to see how."""
        told = getattr(self.brain, "series", False) if self.by_path is None else self.by_path
        return bool(told) and not self.teaching

    by_path = None           # True: the steps come from a program that knows about it (mcp.py), whatever model Spor itself uses

    def _shown_in(self, path: str) -> dict | None:
        """The window that shows this file, if any. What is on the screen there may not be saved yet, so it must be changed there."""
        name = re.compile(rf"(?<![\w-]){re.escape(os.path.basename(path))}(?![\w-]|\.\w)")
        return next((w for w in reversed(self.b.windows()) if name.search(w["title"] or "") and self._shows(w["title"], path)), None)

    def _off_screen(self, act: dict) -> tuple[str, str]:
        """(path, problem) of a text file that is changed right on the disk; ("", "") if it is to be done in the window of the text editor."""
        if not self._beside_screen(act):
            return "", ""
        path = self._abs_path(act["path"])
        w = self._shown_in(path)
        if w is not None and not self._is_hidden(w):
            if self._is_app(w, "text editor"):
                if w.get("id") != self._front_id() and hasattr(self.b, "focus_window"):
                    self.b.focus_window(w["title"], wid=w["id"]) if w.get("id") is not None else self.b.focus_window(w["title"])
                    time.sleep(0.15)
                return "", ""
            if re.match(r"\s*[*\u25cf]", w["title"]) or any(x in (w["app"] or "").lower() for x in OFFICE_APPS):       # what it holds is newer, or it would write its own over this
                return "", f"NOT done: {self._short(path)} is open in {w['title'][:60]!r}. Change it in that window, or close it first"
        if not os.path.lexists(path):
            return "", f"error: there is no file {self._short(path)}. For a new one use write_file"
        if not os.path.isfile(path):
            return "", f"error: {self._short(path)} is not a text file"
        if path in self._at_start and keeps_original(self.ledger.text):
            return "", f"NOT done: {self._short(path)} must stay as it is. Write the result to a new file with write_file"
        return path, ""

    def _change_file(self, path: str, change) -> str:
        """Change a text file that no window shows, in one step. change(text) -> (new text, or None if it stays; what to say)."""
        try:
            full, enc, end = fileops.load_text(path)
            want, said = change(full)
            if want is None:
                return said
            fileops.save_text(path, want, enc, end)
            if fileops.load_text(path)[0] != want:
                return f"error: {self._short(path)} was written, but it does not look as expected. Read it again"
        except fileops.NotText as e:
            return f"error: {self._short(path)} cannot be changed this way: {e}. Open it in its program"
        except UnicodeEncodeError as e:
            return f"error: not changed: the file is in the encoding {e.encoding}, which has no {e.object[e.start]!r}"
        except OSError as e:
            return f"error: not changed ({e.strerror or e})"
        self._in_file = True
        self._shelf.read([path])         # how it is on the disk now stands in FILES READ
        w = self._shown_in(path)         # one of the user's that is hidden, or a program that shows files but is no text editor
        return f"{said}. {self._short(path)} is saved, and FILES READ shows it as it is now" + ("; a window that shows this file may still have the old text" if w is not None else "")

    _in_file = False        # the last step changed a file that no window of a text editor shows

    def _edit_text(self, act: dict) -> str:
        old, new = str(act.get("old") or ""), real_breaks(str(act.get("new") or ""), self._small())
        path, problem = self._off_screen(act)
        if problem:
            return problem
        if path:
            def change(full):
                spans, why = self._places(full, old, new, bool(act.get("all")), "The file is saved. If nothing else is left to do, reply done")
                if why:
                    return None, why
                want = full
                for a, b, put in reversed(spans):
                    want = want[:a] + put + want[b:]
                return want, f"changed {len(spans)} place{'s' * (len(spans) > 1)}. " + line_changes(full, want)
            return self._change_file(path, change)
        self._menu_away()
        el, full = self._editor_area()
        if el is None:
            return "error: no text file is open. " + ('Give its full path as "path"' if self._by_path() else 'Open it first: {"action": "open_app", "app": "text editor", "text": "<its path>"}')
        spans, why = self._places(full, old, new, bool(act.get("all")),
                                  self._save_hint() if self._front_title().startswith("*") else "The file is saved. If nothing else is left to do, reply done")
        if why:
            return why
        want = full
        for a, b, put in reversed(spans):
            if not a11y.select_range(el.acc, a, b):
                return "error: could not select that text"
            time.sleep(0.06)
            if put:
                if self._type(put) < len(put):
                    return "stopped while typing: the user spoke, took the mouse or changed the window"
            else:
                self.b.key("BackSpace")
            time.sleep(0.08)
            want = want[:a] + put + want[b:]
        return self._verify_text(el, want, f"changed {len(spans)} place{'s' * (len(spans) > 1)}. " + line_changes(full, want))

    def _places(self, full: str, old: str, new: str, every: bool, saved: str) -> tuple[list[tuple[int, int, str]], str]:
        """Where the old words stand and what comes there: [(from, to, text)], or nothing and the reason."""
        if old == new:
            return [], 'error: "old" and "new" are the same, so nothing would change. Give the text as it stands now and the text that should replace it'
        if not full.strip() or not old.strip():
            return [], 'error: "old" must be text that stands in the file now' + ("; the file is empty: use append_text" if not full.strip() else "")
        hits, how = find_all(full, old)
        if not hits:
            if new.strip() and find_all(full, new)[0]:
                return [], "this change is DONE already; do not change more than GOAL asks. " + saved
            near = closest_line(full, old)
            return [], f"error: {old[:80]!r} is not in the file" + (f". The closest line is {near[:120]!r}" if near else "")
        hits = whole_words(full, hits)
        if len(hits) > 1 and not every and not EVERYWHERE.search(self.ledger.text):
            where = "; ".join(repr(full[full.rfind("\n", 0, a) + 1:(full + "\n").find("\n", b)][:60]) for a, b in hits[:4])
            return [], f'error: {old[:60]!r} is in the file {len(hits)} times ({where}). Give a longer "old" that fits only one, or "all": true'
        spans = []
        for a, b in hits:
            span = line_span(full, a, b) if not new.strip() else None
            spans.append((*span, "") if span else (a, b, new))
        return spans, ""

    def _append_text(self, act: dict) -> str:
        text = real_breaks(str(act.get("text") or ""), self._small())
        if not text.strip():
            return "error: give the text to add"
        there = f"nothing to do: the text already ends with {text.strip()[:60]!r}"
        path, problem = self._off_screen(act)
        if problem:
            return problem
        if path:
            return self._change_file(path, lambda full: (None, there) if full.rstrip().endswith("\n" + text.strip()) else
                                     (full + to_append(full, text), f"added at the end: {text.strip()[:80]!r}"))
        self._menu_away()
        el, full = self._editor_area()
        if el is None:
            return "error: no text file is open. " + ('Give its full path as "path"' if self._by_path() else 'Open it first: {"action": "open_app", "app": "text editor", "text": "<its path>"}')
        if full.rstrip().endswith("\n" + text.strip()):
            return there
        put = to_append(full, text)
        n = len(full)
        if not a11y.select_range(el.acc, n, n):
            self.b.key("ctrl+End")
        time.sleep(0.06)
        if self._type(put) < len(put):
            return "stopped while typing: the user spoke, took the mouse or changed the window"
        time.sleep(0.1)
        return self._verify_text(el, full + put, f"added at the end: {text.strip()[:80]!r}")

    def _verify_text(self, el, want: str, said: str) -> str:
        t, now = time.time(), None
        while time.time() - t < 1.0:
            now = a11y.full_text(el.acc)
            if now == want:
                return said + ". NOT SAVED yet: " + self._save_hint()
            time.sleep(0.05)
        return f"{said}, but the text does not look as expected. Read it again" if now is not None else said

    def _save_hint(self) -> str:
        if self._must_stay():
            return 'use save_as with the new file name, so that the original stays as it is'
        return "key ctrl+s saves it" if self._open_file() else "use save_as with the full path"

    def _open_file(self) -> str | None:
        """The file shown in the text editor in front (from its window title)."""
        if self._front_kind() != "editor":
            return None
        m = re.match(r"^\*?\s*(.+?)\s+[-—]\s+[\w ]+$", self._front_title())
        p = m.group(1).strip() if m else ""
        return self._abs_path(p) if osp.is_path(p) else None

    def _save_as(self, act: dict) -> str:
        path = self._abs_path(act.get("path"))
        if os.path.isdir(path):
            return "error: give a full file name, like ~/Documents/name.txt"
        if not os.path.isdir(os.path.dirname(path)):
            return f'error: there is no folder {self._short(os.path.dirname(path))}. Create it first with make_folder'
        self._menu_away()
        el, full = self._editor_area()
        if el is None:
            return "error: no text editor is open"
        if self._open_file() == path:
            self.b.key("ctrl+s")
        else:
            had = os.path.exists(path)
            self.b.key("ctrl+shift+s")
            t, name = time.time(), None
            while time.time() - t < 8 and name is None and not self.stop_event.is_set():     # a busy computer takes its time
                time.sleep(0.1)
                if a11y.file_dialog(self.b.scope_pids(), fresh=True):
                    # "File name:" first: a dialog's folder list can have a column of cells called "Name" too
                    fields = [e for e in self.b.snapshot() if e.role in ("text", "entry", "combo box") and e.layer == 0]
                    name = next((e for e in fields if e.name.lower().rstrip(":") == "file name"), None) or \
                        next((e for e in fields if e.name.lower().rstrip(":") == "name"), None)
            if name is None:
                return "error: the Save dialog did not open. Look at the screen"
            self._click_el(name)
            time.sleep(0.08)
            self.b.key("ctrl+a")
            self.b.type_text(path)
            time.sleep(0.15)
            self.b.key("Return")
            if had:
                return "the Save dialog asks whether to replace the file. Look at the screen"
        t, seen = time.time(), None
        while time.time() - t < 4:
            time.sleep(0.1)
            try:
                st = os.stat(path)   # a program cannot save a file while it is being read: look inside only when it is quiet
                if (st.st_mtime_ns, st.st_size) != seen:
                    seen = (st.st_mtime_ns, st.st_size)
                    time.sleep(0.15)
                    continue
                with open(path, "rb") as f:
                    raw = f.read()
                if raw.decode("utf-8", "replace").replace("\r\n", "\n").lstrip("\ufeff").rstrip("\n") == full.rstrip("\n"):
                    self._opened[os.path.basename(path)] = path
                    return f"saved as {self._short(path)}"
            except OSError:
                pass
        return f"{self._short(path)} is not there yet. Look at the screen: a dialog may be open"
