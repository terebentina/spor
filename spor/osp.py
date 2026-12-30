"""Paths as the rest of Spor reads them: with "/" between the parts, and with ~ for the home folder."""
from __future__ import annotations

import os
import re


def shown(name: str) -> str:
    """A file name as it can be shown and written down. An old zip can hold names that are not UTF-8, and a name can hold signs that
    steer a terminal or turn the reading direction."""
    return re.sub("[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]", "\ufffd", name)


PATH_START = re.compile(r"^[~/]")          # how a full path starts in text


def is_path(text: str) -> bool:
    return bool(PATH_START.match((text or "").strip()))


def user_dirs(home: str) -> list[str]:
    """The user's own folders, as the desktop calls them: "Téléchargements", "Dokumente". Not the home folder itself, which stands there for a folder that was switched off."""
    out = []
    for conf in dict.fromkeys((os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "user-dirs.dirs"), os.path.join(home, ".config", "user-dirs.dirs"))):
        try:
            with open(conf, encoding="utf-8", errors="surrogateescape") as f:
                text = f.read(20_000)
        except OSError:
            continue
        for m in re.finditer(r'^\s*XDG_\w+_DIR\s*=\s*"([^"\n]+)"', text, re.M):
            p = os.path.normpath(m.group(1).replace("${HOME}", home).replace("$HOME", home))
            if os.path.isabs(p) and p != os.path.normpath(home) and p != "/" and p not in out:
                out.append(p)
    return out


def expand(p: str, home: str) -> str:
    """The full path that a text like ~/Documents/a.txt, a.txt or /home/me/a.txt means."""
    p, home = str(p or "").strip().strip("'\""), home.rstrip("/")
    if p.startswith("~"):
        p = p[1:].lstrip("/")
        return home + ("/" + p if p else "")
    return p if p.startswith("/") else home + "/" + p


def short(p: str, home: str) -> str:
    """The way the model and the user see a path: ~/Documents/a.txt."""
    home = home.rstrip("/")
    return "~" + p[len(home):] if same(p, home) or inside(p, home) else p


def same(a: str, b: str) -> bool:
    return a == b


def inside(p: str, folder: str) -> bool:
    """Is p below this folder? Both must be full paths."""
    return p.startswith(folder.rstrip("/") + "/")


def data_dir() -> "os.PathLike":
    """Where Spor keeps its logs, undo copies and browser profile."""
    from pathlib import Path
    if os.environ.get("SPOR_DATA"):
        return Path(os.environ["SPOR_DATA"])
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "spor"


def config_dir():
    from pathlib import Path
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "spor"
