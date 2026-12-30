"""Listening and speaking by models of a saved service: the user's own server (oMLX), or another one with OpenAI's /audio addresses.

Each of the two jobs is in one of three states. "here": a model on this computer does it. "hosted": a model of a saved service does it.
"unset": it was to run elsewhere, but no usable model is chosen. Then nothing is loaded or downloaded, and the user is told to pick one.

Listening, hosted, while Spor listens for its name: the small model on this computer goes on hearing the name, "stop" and the half sentences,
because those must work within a moment and without a network. When a request is finished, only its sound, without the name, goes to the
server, and what the server wrote is used instead. If the server does not answer in time, the words heard here count.
Without the name nothing listens on this computer: what is said between two presses of the key, or into the phone, goes to the server.
"""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .cloud import CloudError, DeepSeek, _NoRedirect, clean_url, extra_services, services_dir, way_is_safe

LISTENING, SPEAKING = "speech", "voice"      # the two jobs, and the names of their files beside the saved services
PICK = "Pick a model in Settings, Models."

RATE = 16000
SHORTEST = 0.4      # seconds: less than that is no request
PATIENCE = 5.0      # seconds the server may take while the words heard here are there as well
ALONE = 25.0        # ... and when nothing else can read what was said: a server may have to load the model first
PIECE = 10.0        # seconds for the sound of one sentence
REST = 60.0         # seconds without asking it after it did not answer: a Mac that sleeps must not slow down every request
BIGGEST = 20 << 20  # bytes of one answer

_asleep_until = 0.0
_silent_until = 0.0              # the same for the voice
open_programs = lambda: []       # noqa: E731  set when Spor starts: the names of the programs that are open now


# ---------- what is chosen ----------
def _file(job: str):
    return services_dir() / job


def chosen(job: str = LISTENING) -> dict | None:
    """{"service", "model", "voice"} as saved, also when it cannot be used now. None: this computer does the job."""
    try:
        d = json.loads(_file(job).read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {k: str(d.get(k) or "") for k in ("service", "model", "voice")}


def server(service: dict, model: str, voice: str = "") -> dict:
    """What a request needs to know about a model of a saved service (cloud.extra_services)."""
    return {"service": service["name"], "model": model, "voice": voice, "url": service["url"], "key": service["key_file"].read_text().strip(),
            "own": DeepSeek._is_own(service)}


def speech_services() -> list[dict]:
    """The saved services that may have such models. Claude and a ChatGPT plan have another way to talk to them, without sound."""
    return [s for s in extra_services() if s["kind"] == "openai"]


def saved(job: str = LISTENING) -> dict | None:
    """The server that does this job, or None: this computer does it, or what is saved cannot be used."""
    d = chosen(job)
    if d is None or not d["model"]:
        return None
    with contextlib.suppress(OSError):
        return next((server(s, d["model"], d["voice"]) for s in speech_services() if s["name"] == d["service"]), None)


def state(job: str = LISTENING) -> str:
    """"here", "hosted" or "unset"."""
    return "here" if chosen(job) is None else "hosted" if saved(job) else "unset"


def save(service: str, model: str, voice: str | None = None, job: str = LISTENING):
    """service "" and model "": to run elsewhere, but not chosen yet."""
    f = _file(job)
    f.parent.mkdir(parents=True, exist_ok=True)
    new = f.with_name(f"{job}.{os.getpid()}")          # never .json: those are services
    try:
        new.write_text(json.dumps({"service": service, "model": model, **({"voice": voice or ""} if job == SPEAKING else {})}) + "\n")
        os.replace(new, f)
    finally:
        new.unlink(missing_ok=True)


def forget(job: str = LISTENING):
    _file(job).unlink(missing_ok=True)


def listen_elsewhere(service: str = "", model: str = ""):
    """The user gives listening to a service (or to none yet). "Listen for the name" goes off with it: it needs a model on this computer."""
    from . import app
    before = app.load()
    app.change(listen_for_name=False)
    try:
        save(service, model)
    except OSError:
        app.change(listen_for_name=before["listen_for_name"])
        raise


HERE = {LISTENING: [("quick", "On this computer: quick (131 MB once)"), ("exact", "On this computer: hears better (646 MB once, needs 1.5 GB of memory)")],
        SPEAKING: [("here", "On this computer")]}


def options(job: str, listening: str, found: list[tuple[str, str]] = ()) -> tuple[list[tuple[str, str]], str]:
    """For the windows: (value, label) of all that can be picked, and the value that is saved now. listening: the setting of that name.
    found: what offered() has brought. The saved choice is always there, also before the services have answered, or when one is deleted."""
    d, now = chosen(job), listening if job == LISTENING else "here"
    out = list(HERE[job])
    if d is not None:
        now = f"{d['service']}/{d['model']}" if d["service"] and d["model"] else "unset"
        if now == "unset":
            out.insert(0, (now, "Not chosen yet"))
        elif (d["service"], d["model"]) not in found:
            out.append((now, f"{d['model']} ({d['service']}{'' if saved(job) else ', cannot be used'})"))
    return out + [(f"{s}/{m}", f"{m} ({s})") for s, m in found], now


def pick(job: str, value: str) -> bool:
    """Saves a value of options(). The name of a service has no "/" in it. True: a running Spor needs a restart for this."""
    before = state(job)
    if "/" in value:
        service, _, model = value.partition("/")
        if job == LISTENING:
            listen_elsewhere(service, model)
        else:
            d = chosen(job) or {}
            save(service, model, d.get("voice") if (d.get("service"), d.get("model")) == (service, model) else "", job)
        return before == "here"
    if value != "unset":
        if job == LISTENING:
            from . import app
            app.change(listening=value)
        forget(job)
        return True
    return False


def about(job: str, listen_for_name: bool = True) -> str:
    """Where this job runs now, and what that means, for the windows."""
    now = state(job)
    if job == SPEAKING:
        return {"here": "The voice is made on this computer.", "unset": "No model is chosen, so Spor only writes.",
                "hosted": "The service makes the voice, and nothing of it runs on this computer. While the service does not answer, Spor only writes."}[now]
    if now == "unset":
        return "No model is chosen, so Spor cannot listen."
    if now == "here":
        return "Your speech is turned into words on this computer." + ("" if listen_for_name else " “Listen for the name” is off (Settings, Voice): talk with Meta+Shift+Space.")
    return "The service writes down what you ask for. A small model on this computer hears “Hey Spor” and “stop”." if listen_for_name else \
        "The service turns your speech into words, and nothing of it runs on this computer. Talk with Meta+Shift+Space or your phone: “Hey Spor” and a spoken " \
        "“stop” work only with “Listen for the name” (Settings, Voice)."


def hears_name(listen_for_name: bool) -> bool:
    """Is the name listened for with this choice, and that switch?"""
    return state(LISTENING) != "unset" and listen_for_name


def ears_here(listen_for_name: bool) -> bool:
    """Does listening need its model on this computer?"""
    now = state(LISTENING)
    return now == "here" or now == "hosted" and listen_for_name


# ---------- what there is to choose ----------
def offered(job: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Every (service, model) for this job, and a sentence for each service that did not say what it has."""
    from .switch import choices

    def ask(s):
        try:
            return [(s["name"], m.name) for m in choices(s, hears=job == LISTENING, speaks=job == SPEAKING)], None
        except (CloudError, OSError) as e:
            return [], f"{s['name']}: {e}"
    services = speech_services()
    if not services:
        return [], []
    with ThreadPoolExecutor(min(8, len(services))) as pool:
        answers = list(pool.map(ask, services))
    return [m for models, _ in answers for m in models], [e for _, e in answers if e]


def voices(there: dict) -> list[str]:
    """The voices of a speaking model. Not every server tells them: then there is only its own voice, or a name the user types."""
    try:
        names = json.loads(_ask(there, "/audio/voices?" + urllib.parse.urlencode({"model": there["model"]}), None, {}, PATIENCE))["voices"]
        return [n for n in names if isinstance(n, str) and n]
    except (CloudError, ValueError, KeyError, TypeError):
        return []


# ---------- requests ----------
def _refusal(e: urllib.error.HTTPError, there: dict) -> str:
    """What the server says about it, in its own words."""
    said = ""
    with contextlib.suppress(OSError, http.client.HTTPException, ValueError, AttributeError):
        d = json.loads(e.read(3000))
        said = d.get("error", d.get("detail", ""))
        said = said.get("message", "") if isinstance(said, dict) else said
    return f"{there['service']} answered {e.code} for {there['model']}" + (f": {said[:200]}" if isinstance(said, str) and said else "")


def _ask(there: dict, path: str, body: bytes | None, headers: dict, limit: float) -> bytes:
    """One request. limit is for all of it: urllib's own limit counts anew for every bit that arrives, so a slow server could take forever."""
    got, end = {}, time.monotonic() + limit

    def ask():
        try:
            base = clean_url(there["url"])
            way_is_safe(base)
            req = urllib.request.Request(base + path, body, {**headers, "Authorization": "Bearer " + there["key"], "User-Agent": "api-client/1.0"})
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=limit) as r:
                parts, size = [], 0
                while part := r.read1(1 << 16):
                    parts.append(part)
                    size += len(part)
                    if size > BIGGEST:
                        raise CloudError(f"{there['service']} sent more than {BIGGEST >> 20} MB")
                    if time.monotonic() > end:
                        return
                if r.length:
                    raise CloudError(f"the answer of {there['service']} broke off")
                got["answer"] = b"".join(parts)
        except urllib.error.HTTPError as e:
            got["error"] = CloudError(_refusal(e, there))
        except CloudError as e:
            got["error"] = e
        except (OSError, ValueError, http.client.HTTPException) as e:
            got["error"] = CloudError(f"{there['service']} did not answer ({getattr(e, 'reason', e) or type(e).__name__})")
    t = threading.Thread(target=ask, daemon=True, name="speech request")
    t.start()
    t.join(limit)
    if "answer" in got:
        return got["answer"]
    raise got.get("error") or CloudError(f"{there['service']} did not answer within {limit:g} seconds")


def sound_file(audio: np.ndarray) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


def transcribe(there: dict, audio: np.ndarray, timeout: float = PATIENCE) -> str:
    """The words in 16 kHz mono sound. Raises CloudError if the server did not write them down."""
    edge = "spor" + secrets.token_hex(12)
    part = f"--{edge}\r\nContent-Disposition: form-data; name="
    fields = {"model": there["model"], "response_format": "json"}
    if there.get("own") and (names := list(dict.fromkeys(open_programs()))[:12]):
        # so that it writes "Calibre" and "Qwen", not "Caliber" and "QN"; with a list of all 102 installed programs it did not (24 December 2026)
        fields["prompt"] = ", ".join([*names, "Qwen"])
    if language := os.environ.get("SPOR_SPEECH_LANGUAGE"):
        fields["language"] = language
    body = b"".join([*(f'{part}"{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()),
                     f'{part}"file"; filename="request.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode(), sound_file(audio), f"\r\n--{edge}--\r\n".encode()])
    answer = _ask(there, "/audio/transcriptions", body, {"Content-Type": f"multipart/form-data; boundary={edge}"}, timeout)
    try:
        return json.loads(answer)["text"].strip()
    except (ValueError, KeyError, TypeError, AttributeError):
        raise CloudError(f"{there['service']} answered without the words") from None


def better(audio: np.ndarray, words: str) -> str:
    """What the server hears in this request; words, which were heard here, if it is not set up or does not answer."""
    global _asleep_until
    there = saved()
    if there is None or len(audio) < SHORTEST * RATE or time.monotonic() < _asleep_until:
        return words
    try:
        return transcribe(there, audio) or words
    except CloudError as e:
        _asleep_until = time.monotonic() + REST
        print(f"spor: {e}; using the words heard on this computer", file=sys.stderr, flush=True)
        return words


def no_reader(stt) -> str:
    """Why nobody can read what is recorded now, "" if somebody can. stt as in read_words."""
    if stt is not None or (now := state()) == "hosted":
        return ""
    return "Listening was moved to this computer. Restart Spor to use it." if now == "here" else "I cannot listen yet. " + PICK


def read_words(audio: np.ndarray, stt) -> str:
    """What was said into the key's microphone or into the phone. stt: the model on this computer, None if there is none.
    Raises CloudError with a sentence for the user if nobody could read it."""
    from .voice import HOLD, NO, RESUME, STOP, YES, strip_wake, written
    if stt is None:
        there = saved()
        if there is None:
            raise CloudError(no_reader(stt) or PICK)
        if len(audio) < SHORTEST * RATE:
            return ""
        try:
            heard = transcribe(there, audio, ALONE)
        except CloudError as e:
            print(f"spor: {e}", file=sys.stderr, flush=True)
            raise CloudError(f"Your words could not be read, so I did nothing: {e}") from None
        return strip_wake(written(heard))[1]
    try:
        here = strip_wake(written(stt.hear(audio).text))[1]
    except Exception as e:  # noqa: BLE001  the server may still read it
        print(f"spor: speech could not be read: {e!r}", file=sys.stderr, flush=True)
        here = ""
    if any(r.match(here) for r in (STOP, HOLD, RESUME, YES, NO)) and len(here.split()) < 4:
        return here                          # must work at once, and without a network
    return strip_wake(written(better(audio, here)))[1]


def spoken(there: dict, text: str, speed: float = 1.0, limit: float = PIECE) -> tuple[bytes, float]:
    """This text in the server's voice: a WAV file and its length in seconds. Raises CloudError if it did not make one."""
    body = {"model": there["model"], "input": text, "speed": round(speed, 2), "response_format": "wav", **({"voice": there["voice"]} if there.get("voice") else {})}
    answer = _ask(there, "/audio/speech", json.dumps(body).encode(), {"Content-Type": "application/json"}, limit)
    try:
        with wave.open(io.BytesIO(answer)) as w:
            kind, rate = (w.getnchannels(), w.getsampwidth(), w.getframerate()), w.getframerate()
            frames = w.readframes(w.getnframes())      # a server that sends while it speaks writes no true length into the header
        seconds = len(frames) / (kind[0] * kind[1]) / rate
        if not seconds:
            raise ValueError
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(kind[0])
            w.setsampwidth(kind[1])
            w.setframerate(rate)
            w.writeframes(frames)
        return out.getvalue(), seconds
    except (wave.Error, EOFError, ValueError, ZeroDivisionError):
        raise CloudError(f"{there['service']} sent no sound that Spor can play") from None


def voice_rests() -> bool:
    """The voice did not answer a moment ago: until it is asked again, Spor only writes."""
    return time.monotonic() < _silent_until


def voice_failed(e: CloudError | str):
    global _silent_until
    _silent_until = time.monotonic() + REST
    print(f"spor: {e}; for a minute I only write", file=sys.stderr, flush=True)


def wake():
    """Let the server load the model before the first request needs it."""
    if (there := saved()) is not None:
        try:
            transcribe(there, np.zeros(RATE, np.float32), timeout=60)
        except CloudError as e:
            print(f"spor: {e}", file=sys.stderr, flush=True)


# ---------- for scripts/install.sh ----------
def main(args: list[str]) -> int:
    """Prints where each job runs and which listening model this computer needs. "elsewhere": what runs here now is to run on a server."""
    from . import app
    if args == ["elsewhere"]:
        if state(LISTENING) == "here":
            listen_elsewhere()
        if state(SPEAKING) == "here":
            save("", "", job=SPEAKING)
    elif args:
        print("usage: python -m spor.remote_speech [elsewhere]", file=sys.stderr)
        return 2
    s = app.load()
    print(f"listening={state(LISTENING)} speaking={state(SPEAKING)} ears={app.kind_of(s['listening']) if ears_here(s['listen_for_name']) else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
