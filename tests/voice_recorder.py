"""Speech through the real recorder: Spor's voice plays into a made microphone of PipeWire (nobody hears it, no real microphone is
opened), pw-record records it, and the listener has to hear the name and the request. With a saved speech model the request goes to it.
Run: .venv/bin/python -W ignore tests/voice_recorder.py"""
import json
import queue
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spor import remote_speech  # noqa: E402

remote_speech.open_programs = lambda: ["Calibre", "Konsole", "Firefox"]
from spor.session import Recording  # noqa: E402
from spor.speech import shared  # noqa: E402
from spor.talk_key import TalkKey  # noqa: E402
from spor.voice import Listener, Mic, Speaker, strip_wake  # noqa: E402

SAID = [("Hey Spor, open Firefox and make two new tabs.", "firefox"), ("Hey Spor, switch to Calibre.", "calibre"), ("Hey Spor, stop.", "stop")]
NAME = "spor-test-mic"
folder, bad = Path(tempfile.mkdtemp()), 0
SOURCE = NAME + "-source"


def load(*what: str) -> str:
    return subprocess.run(["pactl", "load-module", *what], capture_output=True, text=True, check=True).stdout.strip()


def linked() -> bool:
    """Does our recorder really hang on the made microphone? pw-record takes the real one when it does not find its target."""
    out = subprocess.run(["pw-link", "--links"], capture_output=True, text=True).stdout
    at = out.split("\n" + SOURCE + ":")
    return any("pw-record" in part.split("\n")[1] for part in at[1:])


modules = [load("module-null-sink", f"sink_name={NAME}", "sink_properties=priority.session=0")]
modules.append(load("module-remap-source", f"master={NAME}.monitor", f"source_name={SOURCE}", "source_properties=priority.session=0"))
voice, ears = Speaker(), None
try:
    if voice.proc is None:
        sys.exit("this needs the voice on this computer (Settings, Models: Speaking)")
    while not voice.ready:
        time.sleep(0.1)
    ears = Listener(Mic(SOURCE), stt=shared("quick"))
    ears.rewrite = remote_speech.better
    ears.start()
    time.sleep(1.5)
    if not linked():
        sys.exit("the recorder does not listen to the made microphone: nothing was tested")
    for i, (words, want) in enumerate(SAID):
        wav = folder / f"{i}.wav"
        voice.proc.stdin.write(json.dumps({"id": i, "text": words, "out": str(wav)}) + "\n")
        voice.proc.stdin.flush()
        voice.proc.stdout.readline()
        subprocess.run(["pw-play", "--target", NAME, str(wav)], timeout=20)
        time.sleep(2.5)
        got = [e for e in iter(lambda: None if ears.events.empty() else ears.events.get(), None) if e.kind == "final" and e.text]
        heard = " ".join(e.text for e in got)
        ok = strip_wake(heard)[0] and want in heard.lower()
        bad += not ok
        print(("ok    " if ok else "FAIL  ") + f"said {words!r}, heard {heard!r}", flush=True)
    ears.mic.stop()
    # the talk key: no name is said, and the made microphone is opened by the first press only
    events = queue.Queue()
    here = types.SimpleNamespace(events=events, speaker=None, listener=None, running=lambda: False, microphone_off=lambda: True, show=lambda *a: None,
                                 recording_begins=lambda: Recording(1, 0.0), late=lambda r: "")
    key = TalkKey(here, shared("quick"), SOURCE)
    wav = folder / "key.wav"
    voice.proc.stdin.write(json.dumps({"id": 9, "text": "Switch to Calibre.", "out": str(wav)}) + "\n")
    voice.proc.stdin.flush()
    voice.proc.stdout.readline()
    key.press()
    time.sleep(1.2)
    if not linked():
        sys.exit("the talk key does not listen to the made microphone")
    subprocess.run(["pw-play", "--target", NAME, str(wav)], timeout=20)
    key.press()
    t, events_ = time.time(), [events.get(timeout=15) for _ in range(2)]
    time.sleep(0.3)
    ok = [e.kind for e in events_] == ["start", "final"] and "calibre" in events_[1].text.lower() and not linked()
    bad += not ok
    print(("ok    " if ok else "FAIL  ") + f"talk key: {events_[1].text!r}, {events_[1].t - t:.2f} s after the second press; microphone closed: {not linked()}", flush=True)
finally:
    if ears is not None:
        ears.mic.stop()
    voice.stop()
    for module in reversed(modules):
        subprocess.run(["pactl", "unload-module", module])
sys.exit(bool(bad))
