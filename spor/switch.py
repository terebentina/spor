""""Use the qwen model", "switch to ChatGPT", "which model is this?": another brain while Spor runs, by voice or typed."""
from __future__ import annotations

import json
import os
import re

from . import providers as pv
from .cloud import CloudError, extra_services, make_brain, order, services_dir

_ASK = re.compile(r"^\s*(?:please\s+)?(?:use|(?:switch|change|set)(?:\s+over)?(?:\s+(?:the\s+|my\s+)?model)?\s+to)\s+(?:the\s+|my\s+)?(.+?)[\s.!?]*$", re.I)
_LIST = re.compile(r"^\s*(?:(?:which|what)\s+models?\s+(?:is|are|do|does|can|am)\s+(?:this|that|it|there|available|you|i|we|in use|running)(?:\s+(?:have|use|using|running|on|now|available|there))*|(?:list|show)(?:\s+me)?(?:\s+(?:the|my|all))*\s+models)[\s.!?]*$", re.I)
_SAYS_MODEL = re.compile(r"^\s*(?:please\s+)?(?:use|switch|change|set)(?:\s+over)?(?:\s+to)?\s+(?:the\s+|my\s+)?model\b|\bmodel[\s.!?]*$", re.I)      # not "use the 3D model in Blender"
_SPOKEN = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "point": "", "dot": "",
           **dict.fromkeys(("qn", "queen", "quen", "kwen", "gwen"), "qwen")}      # what the speech models write for Qwen
_CALLED = {"chatgpt": ("chatgpt", "chat gpt", "gpt", "codex", "openai"), "omlx": ("omlx", "o mlx", "mlx", "mac", "local", "local model")}


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", " ".join(_SPOKEN.get(w, w) for w in re.split(r"[\s_-]+", text.lower().strip(" .!?"))))


def _names(service: dict) -> set[str]:
    return {_plain(n) for n in (service["name"], *_CALLED.get(service["provider"], ()))}


def choices(service: dict, hears: bool = False, speaks: bool = False) -> list[pv.Model]:
    """The models of a saved service that think, or those that hear, or those that speak."""
    key = service["key_file"].read_text().strip() if service["key_file"].exists() else None
    return pv.read_models(pv.provider(service["provider"] or "custom"), key, service["url"], timeout=4, hears=hears, speaks=speaks)


def wanted(words: str) -> str | None:
    """The model or service these words ask for, None if they are about something else ("use the red pen", "switch to Firefox")."""
    m = _ASK.match(words)
    if not m:
        return None
    name = re.sub(r"\s+model$|^model\s+", "", m.group(1), flags=re.I)
    return name if _SAYS_MODEL.search(words) or any(_plain(name) in _names(s) for s in extra_services()) else None


def lists(words: str) -> bool:
    return bool(_LIST.match(words))


def find(name: str) -> tuple[dict, pv.Model]:
    """The saved service and the model that this name means. A service alone means the model it was saved with."""
    services, asked, silent = extra_services(), _plain(name), []
    for s in services:
        if asked in _names(s):
            return s, pv.Model(s["model"], s["pictures"])
    found = []
    for s in services:
        try:
            found += [(s, m) for m in choices(s) if asked and asked in _plain(m.name)]
        except CloudError:
            silent.append(s["name"])
    if not found:
        raise CloudError(f"I know no model called {name}." + (f" {' and '.join(silent)} did not answer." if silent else ""))
    return min(found, key=lambda f: len(f[1].name))


def use(service: dict, model: pv.Model):
    """The brain for this choice. It is saved, so the next start uses it too; the other services stay as fallbacks."""
    f = services_dir() / f"{service['name']}.json"
    f.write_text(json.dumps({**json.loads(f.read_text()), "model": model.name, "pictures": model.sees}, indent=1) + "\n")
    os.environ["SPOR_SERVICE"] = service["name"]
    from . import app
    app.save({**app.load(), "model": "cloud", "service": service["name"]})
    return make_brain("cloud")


def overview() -> str:
    names = []
    for s in extra_services():
        try:
            names += [f"{m.name} ({s['name']})" for m in choices(s)]
        except CloudError:
            names.append(f"{s['name']} does not answer")
    first = order()[:1]
    now = next((f"Now: {s['model']} ({s['name']}). " for s in extra_services() if [s["name"]] == first), "")
    return now + ("You can use: " + ", ".join(names) if names else "No model service is saved yet.")
