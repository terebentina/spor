"""Voice: microphone -> streaming VAD -> speech to text (partials + final), and speech out.

What is here runs on this machine: Silero VAD and NVIDIA's Parakeet (speech.py) on the CPU, Kokoro-82M
through a small node process. A saved service can do both jobs instead (remote_speech.py). The listener finds speech by itself.
When idle, only speech addressed to Spor starts a task (wake word); while a task runs,
any speech interrupts or steers it.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
import zlib
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import osp, remote_speech
from .cloud import CloudError

ROOT = Path(__file__).resolve().parent.parent
SR = 16000
CHUNK = 512  # 32 ms
LOUD = 0.004  # Loudness: a chunk weaker than this is no speech

# "Hey Spor, ..." as speech models write it. Without the "hey" only "Spor" itself counts: "spore" and "sport" are words of other talk.
_HEY = r"hey[\s,.!-]*spore?"
WAKE = re.compile(r"^\s*((hey|hi|hello|ok|okay|um+|uh+|so|well|alright|all right)[\s,.]+){0,2}(" + _HEY + r"|spor)\b[\s,.!?;:…–—-]*", re.I)
STOP = re.compile(r"^\s*((" + _HEY + r"|spor)[\s,]*)?((and|ok|okay|no|please|just|hey|now|oh)[\s,]+)*(stop|cancel|abort|never mind|nevermind)"
                  r"([\s,]+(stop|it|that|this|now|please|there|wait|right now|(?:hey )?spore?|working|typing|playing))*[\s.,!]*$", re.I)
# "pause" holds the task until "continue"; "stop" ends it
HOLD = re.compile(r"^\s*((" + _HEY + r"|spor)[\s,]*)?((and|ok|okay|please|just|hey|now|oh)[\s,]+)*"
                  r"(pause|hold on|hold it|hang on|wait|wait a (sec|second|moment|minute|bit)|one (sec|second|moment)|"
                  r"give me a (sec|second|moment|minute)|take a break)"
                  r"([\s,]+(it|that|this|now|please|there|for now|for a (sec|second|moment|minute|bit)|a (sec|second|moment|minute|bit)|(?:hey )?spore?|working))*[\s.,!]*$", re.I)
RESUME = re.compile(r"^\s*((" + _HEY + r"|spor)[\s,]*)?(continue|resume|go on|go ahead|keep going|carry on|unpause|you can go on|go back to work)\b[\s.!]*$", re.I)
_YES = (r"yes|yeah|yep|yup|sure|ok|okay|do it|go ahead|confirm|approve|please do|of course|absolutely|definitely|certainly|correct|exactly|alright|all right|"
        r"(?:that|it)(?:['’]?s| is) (?:right|correct|fine|okay|ok|good)|go for it|sounds good|you (?:can|may)")
# "yes, send it" is a yes; "yes, two of them", "yes, but not to Bob" and "yes, tomorrow" are not. 23 December 2026: "yes, send it" refused the step
YES = re.compile(rf"^\s*(?:please\s+)?(?:{_YES})(?:[\s,.!]+(?:{_YES}|and|please|now|fine|thanks|thank you|i do|i am(?: sure)?|i['’]m sure|it is|(?:hey )?spore?|"
                 r"(?:please )?(?:do|send|delete|remove|buy|book|order|pay|post|publish|run|open|move|replace|overwrite|submit|click|press|share|install|change|save|use|"
                 r"accept|agree to|confirm|print|close|start|restart|put) (?:it|that|this|them|so)(?: back| anyway)?))*[\s.,!]*$", re.I)
NO = re.compile(r"^\s*(no|nope|don't|do not|stop|cancel|never mind)\b", re.I)
# the name in the middle of other talk (a TV, a video that plays): only with its "hey"
NAMED = re.compile(r"(?:^|(?<=[\s,.;:!?\u2026-]))(hey[\s,]+spore?\b)[\s,.!]*", re.I)


# a sentence that cannot end here: somebody is still thinking about the rest
UNFINISHED = re.compile(r"(\b(and|or|but|then|to|the|a|an|in|into|on|of|with|from|for|as|at|my|called|named|that|which|if|when|so|because|is|are|it'?s|um+|uh+|like|"
                        r"saying|(that|which) says|titled|about|by|your|our|their|his|her|between|without|until|than)[\s.]*"
                        r"|[,:;\-\u2014]|\.\.\.|\u2026)\s*$", re.I)
QUICK_PAUSE, PAUSE, LONG_PAUSE, LOOK = 0.32, 0.65, 1.4, 0.16   # seconds of silence; LOOK: the words are read already then
# speech without a pause is read in pieces of PIECE s; somebody can say up to DICTATION s to Spor in one go. Talk that is
# not for it (a TV) is given up after OTHER s, in a room known to be noisy after NOISY s, and from there on only listened
# through for the name: the last TAIL s, every EVERY s
PIECE, DICTATION, OTHER, NOISY, TAIL, EVERY = 20.0, 300.0, 10.0, 3.0, 4.0, 1.0
# a TV talks on behind the words for Spor, so there is no silence where they end. But who calls is nearer to the microphone:
# NEARER times as strong as the talk before or more. They have stopped when the sound of the last PAUSE s is down to a quarter of
# that (in dB), and by then have been quiet for BEHIND s. 22 December 2026: 55 of 56 sentences exactly right with the TV 9 or 12 dB
# quieter, 0.4 s after the last word. As loud as the person: the text has to tell (called_for). No end for CALL s although the
# person is not heard any more: from there on the text tells, too
NEARER, STOPPED, BEHIND, CALL = 2.0, 0.25, 0.3, 10.0
# a request that begins with the name after a silence: whatever talked before is quiet now, so it is heard as in a quiet room. Only
# when no gap of LOOK s comes for NO_GAP s, somebody else may be talking behind it. 23 December 2026: after two sentences to a
# guest, "delete the old photos. But keep the ones from Lisbon" ended behind "photos."
NO_GAP = 7.0
# "stop" in half a sentence counts at once when the speech model is at least SURE of it. If not, it is read again after MORE s of
# further sound, or as soon as the person is quiet for HUSH s, and counts when it still stands there
SURE, HUSH, MORE = 0.6, 0.09, 0.1
# ... and "stop" may go on as "stop the music" or "stop using the blue one": for WHAT s the next word is waited for. Nothing is lost
# meanwhile, a task holds still as soon as somebody speaks
WHAT = 0.5
STOPS = re.compile(r"\W*(stop|cancel|abort)\b\W*", re.I)
CANCEL_WHAT = re.compile(r"\W*cancel\s+(?!(?:the|this|that|my) (?:task|thing)\b)(?:the|my|our|his|her|their|an?|all|every|both|tomorrow|today|next)\b\W*\w", re.I)       # "cancel the meeting with Tom"
STOP_WHAT = re.compile(STOPS.pattern + r"((the|this|that|there|these|those|my|playing)\W*)?", re.I)          # "stop that video", half heard, is read as "stop there."
STOPPED_THERE = re.compile(r"\W*(stop|cancel|abort)(\s+(it|that|this|now|please))*[.!?]+\s+\w", re.I)        # a sentence of its own, and another begins
# behind a sentence that is over by its full stop: these take back or change what it said, so it is not over
HEDGES = re.compile(r"(but|only|except|if|unless|not|just|without|with|make|when|after)\b", re.I)
# Spor spoken of, not called ("this week Spor is free", "Spor and two others"); "is the door closed?" is a question to it
ABOUT = re.compile(r"(and|or|by(?! the way)|as)\b|(is|isn['\u2019]?t|was|are|has|had|can|does|did|will|would|could|should)\s+"
                   r"(?!(the|it|there|my|this|that|these|those|i|we|he|she|they|you|any|an?|all|your|our)\b)\w", re.I)
# what a person never ends with, but the talk behind them begins with
DANGLING = re.compile(r"[\s,]+(the|an?|and|or|but|my|their|our|its)\W*$", re.I)
# talking over Spor (Listener._person): a person starts this many times louder than the loudest rest of its voice,
# and goes on above ECHO_GOING times it; the first ECHO_WARMUP s of each answer only measure that rest
ECHO_LOUDER, ECHO_GOING, ECHO_WARMUP = 2.5, 1.2, 0.5


def pause_needed(text: str) -> float:
    """How much silence ends this sentence: hardly any after a plain command ("stop", "scroll down"), more when it
    breaks off in the middle."""
    from . import quick
    wake, rest = strip_wake(text)
    if not rest:
        # only the name so far: most people go on after a moment, and "Yes?" would talk into their first words (the microphone is deaf then)
        return LONG_PAUSE if wake else PAUSE
    q = quick.parse(rest) if wake else None
    # "open the text editor" often goes on with "and write ...": the program is started meanwhile (session._try_early)
    if any(r.match(rest) for r in (STOP, HOLD, RESUME, NO)) and len(rest.split()) <= 4 or q is not None and not q.get("program") and "name" not in q:
        return QUICK_PAUSE
    return LONG_PAUSE if UNFINISHED.search(rest) else PAUSE


def from_name(text: str) -> tuple[str, str]:
    """Spor's name in the middle of other talk: (what was said before it, what is said from it on). ("", "") if it is not there."""
    last = None
    for last in NAMED.finditer(text):
        pass
    return (text[:last.start()].strip(), ("Hey Spor, " + text[last.end():]).strip()) if last else ("", "")


_ENDS = (r"it|that|this|now|please|there|here|wait|right (?:now|there|here|away)|immediately|at once|for now|everything|all(?: of (?:it|this|that))?|"
         r"(?:the |this |that )(?:whole |entire )?(?:task|thing)|what(?:ever)? you(?:['’]?re| are) doing|doing (?:it|that|this)|working|stop")
HALT = re.compile(rf"^\s*(?:(?:and|ok|okay|no|please|just|hey|now|oh|wait|can you|could you|will you|you can|you should|you must)[\s,]+)*(?:stop|abort|cancel|never mind|nevermind)"
                  rf"(?:[\s,]+(?:{_ENDS})\b)*(?:\s*$|\s*[.,;:!?–—-].*|\s+(?:i|i['’]\w+|you|you['’]\w+|we|he|she|they|not|because|or)\b.*)$"
                  r"|^\s*(?:(?:please|no|ok|okay|just|hey)[\s,]+)*stop (?:deleting|removing|sending|overwriting|closing|moving|changing|buying|ordering|posting)\b[^,;.]{0,30}[.!\s]*$", re.I | re.S)


def halts(rest: str) -> bool:
    """A stop with a reason behind it: "stop, that's the wrong file", "stop what you're doing", "can you stop please". Not "stop the
    music", "stop after the third page" or "cancel my order": those say something else than "end this task"."""
    return HALT.match(rest) is not None


def stops(rest: str, all_said: bool = False) -> bool | None:
    """These words begin with a stop, and what follows may be somebody else's. Is it for the task? Not "stop the music", not "stop
    using the blue one". None: the next word decides (all_said: there is none)."""
    from . import everyday
    m = STOPS.match(rest)
    if not m or CANCEL_WHAT.match(rest) or re.match(rf"{everyday.MUSIC}\b|(?!work|typ|playing\W*$)\w+ing\b", rest[m.end():], re.I):
        return False
    return True if all_said or not STOP_WHAT.fullmatch(rest) else None


def called_for(rest: str, same: float = 0.0, late: bool = False) -> str | None:
    """Spor was called in talk that is as loud as the person who called, and it goes on. Which of the words behind the name are
    for Spor? None: perhaps more to come. same: seconds without a new word. late: still no end after a long time."""
    from . import quick
    if (stop := stops(rest, late or same >= WHAT)) is not False:
        return "stop" if stop else None
    for m in re.finditer(r"[.!?]+(?=\s+(\S+))", rest):
        first = rest[:m.end()]
        # "Yes. But only two tickets": the yes alone would do what the rest takes back
        if not ((YES.match(first) or NO.match(first)) and HEDGES.match(m[1])):
            return first
    if same >= pause_needed("Hey Spor, " + rest):
        return rest
    # as it is, with what the TV has added: a model can tell the two apart, but a "yes" or a "paste" cut out of it would be done at once
    return rest if late else None


def power(chunk: np.ndarray) -> float:
    return float(np.dot(chunk, chunk)) / max(1, len(chunk))


def over_time(powers: list, seconds: float) -> np.ndarray:
    """The mean of every stretch of that length."""
    n, total = int(seconds * SR / CHUNK), np.concatenate([[0.0], np.cumsum(powers)])
    return (total[n:] - total[:-n]) / n


def gap(buf: list) -> int:
    """Where to cut speech that has no pause: in the quietest moment (0.16 s) of its last five seconds."""
    n = min(len(buf) - 1, int(5 * SR / CHUNK))
    loud = np.convolve([float(np.abs(c).mean()) for c in buf[-n:]], np.ones(5) / 5, "valid")
    return len(buf) - n + int(loud.argmin()) + 2


class StreamingVAD:
    """Silero VAD (silero_vad.onnx, MIT licence) with its recurrent state kept between chunks."""

    def __init__(self):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.inter_op_num_threads = o.intra_op_num_threads = 1
        o.enable_cpu_mem_arena, o.log_severity_level = False, 4
        self.session = ort.InferenceSession(str(Path(__file__).with_name("silero_vad.onnx")), o, providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self):
        self.h = np.zeros((1, 1, 128), np.float32)
        self.c = np.zeros((1, 1, 128), np.float32)
        self.ctx = np.zeros(64, np.float32)

    def prob(self, chunk: np.ndarray) -> float:
        x = np.concatenate([self.ctx, chunk]).astype(np.float32)[None, :]
        out, self.h, self.c = self.session.run(None, {"input": x, "h": self.h, "c": self.c})
        self.ctx = chunk[-64:].astype(np.float32)
        return float(np.asarray(out).reshape(-1)[-1])


class Loudness:
    """In place of StreamingVAD where onnxruntime is missing (none was made for Python 3.15 yet): speech goes up and down, a room stays as loud as it is."""

    def __init__(self):
        self.quietest = 1.0

    def prob(self, chunk: np.ndarray) -> float:
        loud = math.sqrt(power(chunk))
        if loud > 0:                             # a headset that is not open yet sends nothing but zeros
            self.quietest = min(self.quietest, loud)
        return float(loud > max(LOUD, 4 * self.quietest))


def voice_finder() -> StreamingVAD | Loudness:
    try:
        return StreamingVAD()
    except ImportError:
        return Loudness()


def samples_begin(pipe) -> tuple[bytes, str]:
    """The first bytes of a recording and how its samples are written. pw-record used to give bare samples to a pipe; that of PipeWire 1.6
    gives a sound file (.snd), with the two bytes of every sample the other way round: speech was loud noise, and nobody was heard (24 December 2026)."""
    first = pipe.read(8)
    if first[:4] != b".snd":
        return first, "<i2"
    pipe.read(max(0, int.from_bytes(first[4:8], "big") - 8))        # the rest of its header
    return b"", ">i2"


class Mic:
    """pw-record (PipeWire) to 16 kHz mono float chunks. source=path plays a WAV file instead (tests)."""

    def __init__(self, source: str | None = None, realtime: bool = True):
        self.source = source
        self.realtime = realtime
        self.proc = None
        self.stopped = threading.Event()
        self.off = threading.Event()
        self.problem = ""        # why nothing is heard, in words for the user; empty while it works

    def switch(self, on: bool):
        """Off is off: the program that reads the microphone ends, and the desktop's own sign for it goes out."""
        if on:
            self.off.clear()
        else:
            self.off.set()
            if self.proc:
                self.proc.terminate()

    def _wait_for_on(self):
        """While the microphone is off: nothing is read. Whoever was speaking is not heard to the end (the empty piece says so)."""
        if self.off.is_set():
            yield np.zeros(0, np.float32)
        while self.off.is_set() and not self.stopped.is_set():
            time.sleep(0.05)

    def chunks(self):
        if self.source and self.source.endswith(".wav"):
            w = wave.open(self.source)
            sr = w.getframerate()
            x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
            if sr != SR:
                n = int(len(x) * SR / sr)
                x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
            x = np.concatenate([x, np.zeros(int(1.2 * SR), np.float32)])
            t0 = time.time()
            for i in range(0, len(x) - CHUNK, CHUNK):
                if self.stopped.is_set():
                    return
                if self.realtime:
                    dt = t0 + (i + CHUNK) / SR - time.time()
                    if dt > 0:
                        time.sleep(dt)
                yield x[i:i + CHUNK]
            return
        args = ["pw-record", "--rate", str(SR), "--channels", "1", "--format", "s16", "--latency", "32ms"]
        if self.source:
            args += ["--target", self.source]
        need, again = CHUNK * 2, 1.0
        while not self.stopped.is_set():
            yield from self._wait_for_on()
            if self.stopped.is_set():
                return
            try:
                self.proc = subprocess.Popen(args + ["-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except OSError:
                self.problem = "I cannot hear you: the program pw-record is missing (package pipewire). Typing still works."
                return
            b, kind = samples_begin(self.proc.stdout)
            while not self.stopped.is_set() and not self.off.is_set():
                b += self.proc.stdout.read(need - len(b))
                if not b or len(b) < need:
                    break
                self.problem, again = "", 1.0
                yield np.frombuffer(b, kind).astype(np.float32) / 32768
                b = b""
            self.proc.terminate()
            self.proc.stdout.close()
            self.proc.wait()
            if self.stopped.is_set():
                return
            if self.off.is_set():
                continue
            yield np.zeros(0, np.float32)           # whoever was speaking is not heard to the end
            # the sound server was restarted, or the microphone was unplugged: listen again as soon as there is one
            self.problem = "The microphone stopped. I am trying to get it back."
            self.stopped.wait(again)
            again = min(10.0, again * 2)

    def stop(self):
        self.stopped.set()
        if self.proc:
            self.proc.terminate()


class QueueMic(Mic):
    """Silence in real time, with speech injected by play(): drives the whole voice path in tests."""

    def __init__(self):
        super().__init__()
        self.q: queue.Queue[np.ndarray] = queue.Queue()

    def play(self, wav: str) -> float:
        w = wave.open(wav)
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        n = int(len(x) * SR / sr)
        self.q.put(np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32))
        return n / SR

    def chunks(self):
        rng = np.random.default_rng(0)
        cur, pos, t0, i = None, 0, time.time(), 0
        while not self.stopped.is_set():
            if self.off.is_set():
                yield from self._wait_for_on()
                cur, t0, i = None, time.time(), 0
                with contextlib.suppress(queue.Empty):
                    while True:
                        self.q.get_nowait()              # said while it was off: nobody heard it
            i += 1
            dt = t0 + i * CHUNK / SR - time.time()
            if dt > 0:
                time.sleep(dt)
            if cur is None and not self.q.empty():
                cur, pos = self.q.get(), 0
            if cur is not None:
                c = cur[pos:pos + CHUNK]
                pos += CHUNK
                if len(c) < CHUNK:
                    c, cur = np.pad(c, (0, CHUNK - len(c))), None
                yield c.astype(np.float32)
            else:
                yield (rng.standard_normal(CHUNK) * 1e-4).astype(np.float32)


@dataclass
class Speech:
    kind: str            # start | partial | final
    text: str = ""
    t: float = 0.0       # wall time of the event
    t_end: float = 0.0   # for final: when the person stopped talking
    stt_s: float = 0.0
    over: bool = False   # said while Spor itself was speaking (only heard with echo cancellation: echo.py)
    more: bool = False   # final: the talk goes on without a pause and was not for Spor (a TV)
    quiet: bool = False  # partial: the person has paused after these words, so none of them is half said
    ours: bool = False   # start: into the phone's talk button, so it is certainly for Spor
    recording: object = None     # final, by key or phone: session.Recording, which tells whether the words still count


def transcribe(stt, audio: np.ndarray) -> tuple[str, float]:
    """16 kHz mono float32 -> (text, seconds it took)."""
    t = time.time()
    return written(stt.hear(audio).text), time.time() - t


def written(text: str) -> str:
    """What was heard, the way it is typed."""
    from .speech import tidy
    return heard_no(tidy(text))


def heard_no(text: str) -> str:
    """Speech models write a spoken "No, the other one" as "Know the other one" (bench/stt_compare.py)."""
    return re.sub(r"^(\W*)know\b[,.!]?(?=\s+(the|that|not|no|wait|stop|don'?t|i|it|other|this|keep|leave)\b)", r"\1No,", text, flags=re.I)


class Talk:
    """What is being said right now, from its first sound to the silence behind it."""

    def __init__(self, began: float, now: float, buf: list, over: bool = False):
        self.buf, self.powers = list(buf), [power(c) for c in buf]      # the sound that is not read for good yet, and how strong each chunk of it is
        self.n = 0                               # the number of the last chunk
        self.began, self.over = began, over      # over: it began while Spor was speaking
        self.last_word = self.read_at = now
        self.silence = 0.0
        self.partials, self.took = 0, 0.0        # how often half of it was read, and the seconds that took the last time
        self.gap_at = began                      # when the last gap of LOOK s in it was
        self.sure = ""                           # what was said up to that gap
        self.room = False                        # it goes on and on and is not for Spor: only its name counts now
        self.again(began)
        self.fresh = True                        # it began after a silence: nothing else was talking then

    def again(self, at: float):
        """What was said is handled, and the talk goes on."""
        self.fresh = False
        self.began, self.said = at, []           # said: what was read of a long talk to Spor already, piece by piece
        self.guess = None                        # the words so far, read while the person pauses: (text, pause that ends it)
        self.held: tuple | None = None           # "stop", read in the middle of a sentence and not sure yet: (its event, when it was heard first)
        self.call = 0.0                          # when Spor was called in talk that may go on behind the words for it
        self.middle = False                      # ... and other words came before the name
        self.after = 0.0                         # where the name ends in the sound
        self.near = 0.0                          # how strong the name was
        self.edge: float | None = 0.0            # the person who called is stronger than this, the talk behind them is not. None: as strong
        self.late = CALL                         # after so long without an end, a call counts as it is
        self.words, self.grown = "", at          # what a call says so far, and when its last word came

    def pause(self) -> float:
        """How long the person has been quiet. A TV that talks on behind a call does not count."""
        if self.edge and self.silence < LONG_PAUSE:
            for s in (LONG_PAUSE, PAUSE):
                n = int(s * SR / CHUNK)
                if len(self.powers) >= n and sum(self.powers[-n:]) / n < self.edge:
                    return s
        return self.silence


class Listener(threading.Thread):
    """Emits Speech events on .events."""

    def __init__(self, mic: Mic, model_name: str = "quick", partial_every: float = 0.25,
                 end_silence: float | None = None, start_frames: int = 4, thr: float = 0.5,
                 stt=None, barge_in: bool = False, first_partial: float = 0.25):
        super().__init__(daemon=True)
        self.mic = mic
        self.events: queue.Queue[Speech] = queue.Queue()
        self.partial_every = partial_every  # and never sooner than 1.5 times what reading took the last time: a slow computer must keep up
        self.first_partial = first_partial  # the first words of a sentence come sooner: "stop" is short
        self.end_silence = end_silence      # a fixed pause; None: as the words need it (pause_needed)
        self.start_frames = start_frames
        self.thr = thr
        self.vad = StreamingVAD()
        if stt is None:
            from .speech import shared
            stt = shared(model_name)
        self.stt = stt
        self.muted_from = self.muted_until = 0.0
        self.level = 0.0
        self.speaking = False
        self.heard = None        # what the speech model heard last (speech.Heard), with the time of every word
        self.far: deque = deque(maxlen=int(10 * SR / CHUNK))         # how strong the last talk was that was not for Spor: (number of the chunk, power)
        self.mine = False        # what is being said is for Spor: it began with the name, or an answer is awaited
        self.wanted = lambda text: False     # the session: are these words for Spor although they do not begin with the name?
        self.noisy = lambda: False           # ... and is there a TV, or guests, so that only the name counts?
        # with echo cancellation (echo.py) the microphone stays open while Spor speaks: what is heard then must be
        # a person, louder than what the canceller leaves of Spor's voice, and its own words coming back are dropped
        self.rewrite = None                  # (sound, words heard here) -> better words: remote_speech.better
        self.barge_in = barge_in
        self.talking_until = self.talk_started = 0.0
        self.echo_level = 0.0
        self.saying = ""

    def mute(self, seconds: float):
        """Spor speaks for this long. Without echo cancellation the microphone is deaf meanwhile."""
        if self.barge_in:
            now = time.time()
            if now > self.talking_until + 0.3:        # a new answer: how loud its echo is gets measured again
                self.talk_started, self.echo_level = now, 0.0
            self.talking_until = max(self.talking_until, now + seconds)
        else:
            now = time.time()
            if now >= self.muted_until:
                self.muted_from = now      # what was heard before, and is still being read, counts
            self.muted_until = max(self.muted_until, now + seconds)

    def over_own_voice(self, at: float | None = None) -> bool:
        at = at or time.time()
        return self.barge_in and self.talk_started - 0.05 <= at < self.talking_until + 0.3

    def _person(self, level: float, at: float, going: bool) -> bool:
        """Heard while Spor speaks: is this a person? A person close to the microphone is louder than what the
        canceller leaves of Spor's voice. The first ECHO_WARMUP s of each answer only measure that rest (its
        loudest chunk). 21 December 2026, bench/fast_paths.py: without this, the rest of its voice at -30 dB cut
        Spor off by itself in 3 of 3 tries, and kept a "stop" open until its voice ended."""
        if at - self.talk_started < ECHO_WARMUP:
            self.echo_level = max(self.echo_level, level)
            return False
        # measured only then: measured later, a person's own first, softer sounds would raise it above their voice
        return level > (ECHO_GOING if going else ECHO_LOUDER) * self.echo_level

    def _clean(self, text: str, over: bool) -> str:
        """What the person said. Heard over Spor's voice, its own words coming back are taken out ("I found three
        flights to Lisbon. Stop." is "Stop."); nothing is left when it was all Spor's voice. 21 December 2026: the
        whole sentence was dropped as an echo then, and "stop" waited about 2 s for Spor's voice to end."""
        if not text or not over:
            return text
        from .echo import echoes, strip
        rest = strip(text, self.saying)
        if STOP.match(rest) or HOLD.match(rest):
            return rest
        return "" if echoes(rest, self.saying) else rest

    def _transcribe(self, audio: np.ndarray) -> tuple[str, float]:
        self.heard, t = None, time.time()
        try:
            self.heard = self.stt.hear(audio, noisy=self.noisy())
            return written(self.heard.text), time.time() - t
        except Exception as e:  # noqa: BLE001  one sentence is lost then; without this Spor was deaf from there on
            print(f"spor: speech could not be read: {e!r}", file=sys.stderr, flush=True)
            return "", 0.0

    def _meant(self, again: bool) -> bool:
        """Half a sentence that was just read says "stop" (or "cancel"). Does it count already? again: it said so before, too."""
        return again or self.heard is not None and (self.heard.sure("stop") or 0.0) >= SURE

    def _for_us(self, text: str) -> bool:
        return strip_wake(text)[0] or bool(self.wanted(text))

    @staticmethod
    def _unbroken(chunks):
        """The microphone read in its own thread. Reading the words so far takes up to a few seconds with the
        larger speech models; read in the same loop, the microphone's pipe (about 2 s of sound) overflowed in that
        time and the middle of a sentence was lost ("a four-line poem about Karachi" became "a for Archie")."""
        q: queue.Queue = queue.Queue()

        def pump():
            try:
                for c in chunks:
                    q.put((time.time(), c))     # when it was heard: our own voice is muted by that time
            except Exception as e:  # noqa: BLE001  the thread that reads would only print this
                print(f"spor: the microphone failed: {e!r}", file=sys.stderr, flush=True)
            finally:
                q.put(None)
        threading.Thread(target=pump, daemon=True, name="mic").start()
        while True:
            c = q.get()
            if c is None:
                return
            yield c

    def run(self):
        try:
            self._listen()
        finally:
            if self.speaking:            # the microphone ended in the middle of a sentence: a paused task must not wait for the rest
                self._over("", time.time(), time.time())

    def _over(self, text: str, now: float, t_end: float, dt: float = 0.0, over: bool = False, more: bool = False):
        """Somebody has finished speaking (more: they go on, but not to Spor). Also sent when empty (a cough, a door):
        a paused task must go on."""
        self.speaking, self.mine = more, False
        self.events.put(Speech("final", text, now, t_end, dt, over=over, more=more))

    def _listen(self):
        pre, run, k = [], 0, None                # k: the talk that goes on right now
        for n, (heard_at, chunk) in enumerate(self._unbroken(self.mic.chunks())):
            now = time.time()
            if not len(chunk) or self.muted_from <= heard_at < self.muted_until:    # the microphone broke off, or our own voice was playing
                if k is not None and (not k.room or k.call):
                    # somebody was talking. 22 December 2026: nobody was told that their sentence was over, and the task
                    # it had paused stood still for up to 120 s
                    self._over("", now, k.last_word)
                pre, run, k, self.speaking = [], 0, None, False
                self.vad.reset()
                continue
            level = float(np.abs(chunk).mean())
            self.level = 0.9 * self.level + 0.1 * level
            p = self.vad.prob(chunk)
            over = self.over_own_voice(heard_at)
            if over and (k is None or k.over) and not self._person(level, heard_at, k is not None):
                p, chunk = 0.0, np.zeros_like(chunk)    # what the canceller left of our voice: silence, to the VAD and to the speech model
            if p > 0.5 and not self.mine:
                self.far.append((n, power(chunk)))
            if k is None:
                pre = (pre + [chunk])[-12:]
                # over Spor's voice the level (_person) tells a person from its echo; a higher VAD threshold
                # there missed a soft "Stop." with no echo at all (bench/fast_paths.py, 21 December 2026)
                run = run + 1 if p > self.thr else 0
                if run >= self.start_frames:
                    k = Talk(heard_at, now, pre, over)
                    self.speaking, self.mine = True, False
                    self.events.put(Speech("start", t=now, over=over))
                continue
            k.buf.append(chunk)
            k.powers.append(power(chunk))
            k.n, k.silence = n, 0.0 if p > 0.35 else k.silence + CHUNK / SR
            if self._follow(k, now, heard_at):
                pre, run, k = [], 0, None
                self.vad.reset()

    def _follow(self, k: Talk, now: float, heard_at: float) -> bool:
        """One more chunk of this talk. True: it is over."""
        text = None
        if k.room and not k.call:
            # a TV: cheap, and nothing of it is kept or sent anywhere
            k.buf, k.powers = k.buf[-int(TAIL * SR / CHUNK):], k.powers[-int(TAIL * SR / CHUNK):]
            if k.silence < PAUSE and now - k.read_at <= EVERY:
                return False
            text = self._read(k, heard_at)
            if not k.call:
                self.speaking = k.silence < PAUSE
                return not self.speaking
            k.partials = 1                                      # called by its name in the middle of it
            self.events.put(Speech("start", t=now))
        pause = k.pause()
        if k.silence >= LOOK:
            k.gap_at = heard_at
        if pause == 0.0:
            k.guess, k.last_word = None, now
        elif k.guess is None and self.end_silence is None and pause >= (LOOK if k.held is None else HUSH):
            words = self._read(k, heard_at) if text is None else text
            if k.fresh and not k.call and strip_wake(words)[0]:
                k.sure = strip_wake(words)[1]
            k.guess = (words, pause_needed(" ".join([*k.said, words])))
            if words and not k.call and k.guess[1] > QUICK_PAUSE and not STOP.match(strip_wake(words)[1]):
                self.events.put(Speech("partial", " ".join([*k.said, words]), time.time(), 0.0, k.took, quiet=True))
            if k.held is not None and STOP.match(strip_wake(words)[1]):
                self.events.put(k.held[0])                      # it still stands there: not another moment
            text = k.held = None
        if pause >= (self.end_silence if self.end_silence is not None else k.guess[1] if k.guess else LONG_PAUSE):
            return self._said(k, k.guess[0] if k.guess else self._read(k, heard_at), heard_at)
        if len(k.buf) * CHUNK / SR >= (PIECE if self.mine else NOISY if self.noisy() else OTHER):
            # speech without a pause. 22 December 2026: it was never cut, and all of it was read again every 0.8 s
            cut = gap(k.buf)
            text = self._read(k, heard_at, cut)
            if k.call and k.call == heard_at:                   # the name was in it: what follows counts from there on
                return False
            k.buf, k.powers, k.guess, k.after = k.buf[cut:], k.powers[cut:], None, 0.0
            self.mine = self.mine or bool(k.said) or self._for_us(text)
            k.said.append(text)
            if not self.mine or heard_at - k.began >= (3 * PIECE if k.call else DICTATION):
                k.room = not self.mine
                self._over(" ".join(k.said).strip(), time.time(), now, k.took, over=k.over or self.over_own_voice(now), more=True)
                k.again(heard_at)
            return False
        if text is None:
            wait = self.first_partial if k.partials == 0 else max(self.partial_every, 1.5 * k.took)
            if pause >= LOOK or not (heard_at - k.held[0].t > MORE if k.held is not None else now - k.read_at > wait):
                return False
            k.partials += 1
            text = self._read(k, heard_at)
        return self._half(k, text, heard_at)

    def _read(self, k: Talk, heard_at: float, first: int | None = None) -> str:
        """The words of this talk so far (of its first chunks): of a call only those behind the name, and only the person's own."""
        text, k.took = self._transcribe(np.concatenate(k.buf[:first]))
        k.read_at, h = time.time(), self.heard
        over = k.over or self.over_own_voice(k.last_word)
        text = self._clean(text, over)          # all Spor's own words: like a cough, it only lets a paused task go on
        if not text and over or k.said and not k.call:
            return text
        if not k.call:
            before, words = ("", text) if strip_wake(text)[0] else from_name(text)
            if not words or not (k.room or self.noisy() and not (k.fresh and heard_at - k.gap_at < NO_GAP) if words is text else self._calls(k, before, words)):
                return text
            self._turn(k, heard_at, words is not text)
            if not h.end:
                return words
        end = len(k.buf) * CHUNK / SR - (BEHIND if k.edge and k.pause() != k.silence else 0.0)      # what began only just now is the TV's
        own = [w.text for w in h.words if (h.end or k.after) - 0.05 <= w.at < end] if h is not None else []
        if h is not None and h.end and k.call == heard_at:
            # what was said before the name is nobody's business any more
            a = max(0, int(h.start * SR / CHUNK) - 2)
            k.buf, k.powers, k.after = k.buf[a:], k.powers[a:], h.end - a * CHUNK / SR
        words = written(" ".join(own)).lstrip(" ,.!?;:-")
        return words if k.said else f"Hey Spor, {words}" if words else "Hey Spor."

    def _calls(self, k: Talk, before: str, words: str) -> bool:
        """The name comes in the middle of talk. Is Spor called, or only spoken of?"""
        rest = strip_wake(words)[1]
        if ABOUT.match(rest):
            return False
        return k.room or self.noisy() or any(r.match(rest) for r in (STOP, HOLD, RESUME, YES)) or bool(rest) and before.endswith((".", "!", "?", "\u2026"))

    def _turn(self, k: Talk, heard_at: float, middle: bool):
        """From here on this talk is for Spor, until the person who called stops; the rest of it may go on (a TV)."""
        h, a = self.heard, 0
        if h.end:
            a = int(h.start * SR / CHUNK)
            k.near = float(np.mean(k.powers[a:max(a + 10, int(h.end * SR / CHUNK) + 1)]))
        begins = k.n - len(k.buf) + 1 + a                       # the chunk in which the name begins
        while self.far and self.far[-1][0] >= begins:
            self.far.pop()                                      # that was the person
        if (k.room or self.noisy()) and len(self.far) > 2 * SR / CHUNK and begins - self.far[-1][0] < 3 * SR / CHUNK:
            tv = max(1e-12, float(np.median(over_time([w for _, w in self.far], PAUSE))))
            k.edge = tv * (k.near / tv) ** STOPPED if k.near >= NEARER * tv else None
        elif k.fresh and not middle:
            k.edge, k.late = None, 2 * PIECE                    # no gap for NO_GAP s: the text has to tell where the request ends
        k.call = k.grown = heard_at
        k.middle, self.mine = middle, True

    def _half(self, k: Talk, text: str, heard_at: float) -> bool:
        """The words so far, while the person still speaks."""
        over, again = k.over or self.over_own_voice(time.time()), k.held is not None
        since = k.held[1] if again else heard_at
        rest = strip_wake(text)[1]
        if k.call:
            if rest != k.words:
                k.words, k.grown = rest, heard_at
            if k.middle and ABOUT.match(rest):
                return self._said(k, "", heard_at)              # it was only spoken of
            if STOPPED_THERE.match(rest) and self._meant(again):
                return self._said(k, "Hey Spor, stop", heard_at)
            quieter = sum(k.powers[-150:]) / 150 < k.near / 2
            if k.edge is not None and heard_at - k.call > (3 * PIECE - 3 if k.edge else CALL if quieter else 1e9):
                k.edge = None                                   # a TV that was not there before, or has become louder
            if k.edge is None:
                sure = k.sure if k.sure and rest.startswith(k.sure) else ""         # that much is the person's own: a silence was behind it
                words = called_for(rest[len(sure):].strip() if sure else rest, heard_at - k.grown, heard_at - k.call > k.late)
                if sure and words is not None:
                    words = sure if words == "stop" else f"{sure} {words}".strip()
                if words == "stop" and not self._meant(again):
                    k.held = (Speech("partial", "Hey Spor, stop", heard_at, 0.0, k.took, over=over), since)
                    return False
                k.held = None
                if words is not None:
                    return self._said(k, words if k.said else "Hey Spor, " + words if words else "Hey Spor.", heard_at)
        if not text:
            return False
        self.mine = self.mine or self._for_us(text)
        ev = Speech("partial", " ".join([*k.said, text]), time.time(), 0.0, k.took, over=over)
        if STOP.match(rest) and (not self._meant(again) or STOP_WHAT.fullmatch(rest) and heard_at - since < WHAT):
            ev.t, k.held = heard_at, (ev, since)
            return False
        k.held = None
        self.events.put(ev)
        return False

    def _written_better(self, k: Talk, text: str) -> str:
        """A finished request once more, by the speech model of the user's own server (remote_speech.py). What must work at once
        ("stop", "yes") stays as it was heard here, and so does talk with a TV behind it, long dictation, and what was not for Spor."""
        woke, rest = strip_wake(text)
        if self.rewrite is None or not rest or k.said or k.edge or not (woke or self.wanted(text)) or \
                any(r.match(rest) for r in (STOP, HOLD, RESUME, YES)) or len(rest.split()) < 2:
            return text
        begins = k.after if k.call else self.heard.end if self.heard is not None and woke else 0.0
        better = strip_wake(written(self.rewrite(np.concatenate(k.buf)[int(begins * SR):], rest)))[1]
        return ("Hey Spor, " if woke else "") + (better or rest)

    def _said(self, k: Talk, text: str, heard_at: float) -> bool:
        """The person has finished. False: the talk goes on, but not to Spor."""
        more = k.call > 0 and k.silence < LOOK
        if not more:
            text = self._written_better(k, text)
        if k.call and k.edge:
            text = DANGLING.sub("", text)                       # the TV's first word
        self._over(" ".join([*k.said, text]).strip(), time.time(), k.last_word, k.took, over=k.over or self.over_own_voice(k.last_word), more=more)
        if more:
            k.buf, k.powers, k.room = k.buf[-1:], k.powers[-1:], True
            k.again(heard_at)
        return not more


class Speaker:
    """Speaks with Kokoro in a node process, or with a model of a saved service (remote_speech.py); plays with pw-play.
    Without Node.js or Kokoro, and while the service does not answer, Spor only writes."""
    hosted = False           # the voice is not made on this computer: by a service, or by nobody until a model is picked
    there: dict | None = None        # hosted: the server, model and voice of what is being said
    asked = dropped = 0      # how many texts were to be said so far, and how many of them no longer count: Spor was told to be quiet

    def __init__(self, voice: str = "af_heart", listener: Listener | None = None, speed: float = 1.05, sink: str | None = None):
        self.listener = listener
        self.sink = sink      # echo cancellation (echo.py): the voice goes into the canceller's speaker, so it can take it out again
        self.hosted = remote_speech.state(remote_speech.SPEAKING) != "here"
        self.voice, self.speed = voice if voice in VOICES else "af_heart", min(1.5, max(0.7, float(speed)))
        self.proc = None
        self.ready = False
        self.lock = threading.Lock()
        self.n = 0
        self.last = {}
        self.play_proc = None
        self.hush = threading.Event()
        if self.hosted:
            threading.Thread(target=self._wake_server, daemon=True).start()
            return
        node = shutil.which("node")
        if node and (ROOT / "node/node_modules/kokoro-js").exists():
            self.proc = subprocess.Popen([node, str(ROOT / "node/kokoro_server.mjs")], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                         cwd=ROOT / "node", env=dict(os.environ, SPOR_VOICE=voice))
            threading.Thread(target=self._wait_ready, daemon=True).start()

    def _wait_ready(self):
        line = self.proc.stdout.readline()
        self.ready = line.strip().startswith('{"ready"')
        with self.lock:
            if self.ready and not self._kept(AGAIN[0]).exists() and not self.hush.is_set():      # "On it.", before the first task
                job = self._gen(AGAIN[0])
                with contextlib.suppress(ValueError):
                    if json.loads(self.proc.stdout.readline()).get("ok"):
                        self._keep(job["out"], self._kept(AGAIN[0]))
                _drop(job["out"])

    def _wake_server(self):
        """Let the server load the voice before the first answer needs it. Whoever speaks meanwhile does not wait for this."""
        if (there := remote_speech.saved(remote_speech.SPEAKING)) is None:
            return
        try:
            sound, _ = remote_speech.spoken(there, AGAIN[0], self.speed, limit=60)
        except CloudError as e:
            remote_speech.voice_failed(e)
            return
        out = self._out()
        with contextlib.suppress(OSError):
            Path(out).write_bytes(sound)
            self._keep(out, self._kept(AGAIN[0], there))
        _drop(out)

    def _polite(self):
        """Not into somebody's words: wait until they have finished, but only for a moment if they are not talking to Spor."""
        li, t0 = self.listener, time.time()
        while getattr(li, "speaking", False) is True and not self.hush.is_set() and time.time() - t0 < (120 if getattr(li, "mine", False) is True else 1.5):
            time.sleep(0.04)

    def say(self, text: str, block: bool = False) -> dict | None:
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            return None
        self.asked += 1
        if block:
            return self._say(text, self.asked)
        threading.Thread(target=self._say, args=(text, self.asked), daemon=True).start()
        return None

    def _kept(self, text: str, there: dict | None = None) -> Path | None:
        """Where the sound of a phrase that comes again and again is kept."""
        there = there or self.there
        voice = self.voice if there is None else "-".join(_plain(there[k]) or "own" for k in ("service", "model", "voice")) + \
            f"-{zlib.crc32(json.dumps([there[k] for k in ('service', 'model', 'voice')]).encode()):08x}"       # "a b" and "a-b" are two models
        return osp.data_dir() / "voice" / (f"{voice}-{self.speed:.2f}-" + re.sub(r"\W+", "-", text.lower()).strip("-")[:60] + ".wav") if text in AGAIN else None

    def _keep(self, made: str, kept: Path):
        with contextlib.suppress(OSError):
            kept.parent.mkdir(parents=True, exist_ok=True)
            new = kept.with_suffix(f".{os.getpid()}.new")
            shutil.copyfile(made, new)
            os.replace(new, kept)                   # whole or not at all

    def _play(self, path: str, seconds: float):
        if self.listener is not None:
            self.listener.mute(seconds + 0.4)
        self.play_proc = subprocess.Popen(["pw-play", *(["--target", self.sink] if getattr(self, "sink", None) else []), path], stderr=subprocess.DEVNULL)
        self.play_proc.wait()

    def _again(self, text: str) -> dict | None:
        """A phrase from the disk: no voice model has to make it, just when a task begins and everything else is busy."""
        try:
            with wave.open(str(self._kept(text))) as w:
                seconds = w.getnframes() / w.getframerate()
        except (OSError, EOFError, wave.Error, TypeError, ZeroDivisionError):
            return None
        if self.listener is not None:
            self.listener.saying = text
        self._polite()
        if not self.hush.is_set():
            self._play(str(self._kept(text)), seconds)
        self.last = {"ok": True, "audio_s": round(seconds, 2), "seconds": 0.0, "first_sound_s": 0.0, "pieces": 1}
        return self.last

    def _gen(self, text: str) -> dict:
        """Ask the voice process, or the server, for one piece. _made() gives the replies in the same order."""
        out = self._out()
        if self.hosted:
            job = {"out": out, "text": text, "reply": queue.Queue()}
            threading.Thread(target=self._fetch, args=(job, self.there), daemon=True).start()
            return job
        self.proc.stdin.write(json.dumps({"id": self.n, "text": text, "out": out, "voice": self.voice, "speed": self.speed}) + "\n")
        self.proc.stdin.flush()
        return {"out": out, "text": text}

    def _out(self) -> str:
        self.n += 1
        return os.path.join(tempfile.gettempdir(), f"spor-say-{os.getpid()}-{self.n}.wav")

    def _fetch(self, job: dict, there: dict):
        t = time.time()
        try:
            sound, seconds = remote_speech.spoken(there, job["text"], self.speed)
            if job.get("dropped"):
                return
            Path(job["out"]).write_bytes(sound)
            job["reply"].put({"ok": True, "audio_s": seconds, "seconds": time.time() - t})
        except (CloudError, OSError) as e:
            job["reply"].put({"ok": False, "error": str(e)})
        if job.get("dropped"):
            _drop(job["out"])

    def _made(self, job: dict) -> dict:
        """The reply for this piece."""
        if not self.hosted:
            return json.loads(self.proc.stdout.readline())
        while not self.hush.is_set():
            with contextlib.suppress(queue.Empty):
                r = job["reply"].get(timeout=0.05)
                if "error" in r:
                    remote_speech.voice_failed(r["error"])
                return r
        return {"ok": False}                 # told to be quiet: nobody waits for the server

    def _say(self, text: str, number: int | None = None):
        """Sentence by sentence: the first one sounds as soon as it is made, the next is made while it plays."""
        with self.lock:
            self.hush.clear()
            if number is not None and number <= self.dropped:      # looked at after the clear(): a shutup() in between is seen in one of the two
                return None
            if self.hosted:
                self.there = remote_speech.saved(remote_speech.SPEAKING)
            if (self.there is None or remote_speech.voice_rests()) if self.hosted else self.proc is None:
                self.last = {}
                return None
            if (done := self._again(text)) is not None:
                return done
            t0 = time.time()
            while not self.hosted and not self.ready and time.time() - t0 < 60 and self.proc.poll() is None:
                time.sleep(0.05)
            if not self.hosted and not self.ready:
                return None
            parts = pieces(text) if text not in AGAIN else [text]
            if self.listener is not None:
                self.listener.saying = text           # what may come back through the microphone
            t0 = time.time()
            waiting = [self._gen(parts[0])]
            first, total, made, r = None, 0.0, 0.0, {}
            for i in range(len(parts)):
                job = waiting.pop(0)
                r = self._made(job)
                if not r.get("ok") or self.hush.is_set():          # failed, or told to be quiet: nothing more
                    job["dropped"] = True
                    _drop(job["out"])
                    break
                if i + 1 < len(parts):
                    waiting.append(self._gen(parts[i + 1]))      # made while this one plays
                made += r.get("seconds", 0)
                if first is None:
                    self._polite()
                    first = time.time() - t0
                    if self.hush.is_set():
                        _drop(job["out"])
                        break
                total += r["audio_s"]
                if text in AGAIN:
                    self._keep(job["out"], self._kept(text))
                self._play(job["out"], r["audio_s"])
                _drop(job["out"])
            for job in waiting:                                    # a failed piece: nothing more is played
                job["dropped"] = True
                if not self.hosted:
                    self._made(job)
                _drop(job["out"])
            self.last = {**r, "ok": bool(r.get("ok")), "audio_s": round(total, 2), "seconds": round(made, 2),
                         "first_sound_s": round(first, 2) if first is not None else None, "pieces": len(parts)}
            return self.last

    def busy(self) -> bool:
        return self.lock.locked()

    def shutup(self):
        """Quiet now, and nothing of what was to be said until now."""
        self.dropped = self.asked
        self.hush.set()
        if self.play_proc and self.play_proc.poll() is None:
            self.play_proc.terminate()

    def stop(self):
        self.shutup()
        if self.proc is not None:
            self.proc.terminate()


# Phrases that are always the same: made once for each voice, then played from the disk
AGAIN = ("On it.", "Still working.", "Yes?", "Okay.", "Goodbye.", "One moment, something is not right yet.",
         "The model is busy. I am waiting a moment and trying again.", "There is nothing to undo.", "Unlocked from your phone.")

# Kokoro voices offered in the settings (all English; a = American, b = British, f = female, m = male)
VOICES = {"af_heart": "Heart (US, warm)", "af_bella": "Bella (US)", "af_nicole": "Nicole (US, soft)", "am_michael": "Michael (US)",
          "am_fenrir": "Fenrir (US, deep)", "am_puck": "Puck (US, lively)", "bf_emma": "Emma (UK)", "bm_george": "George (UK)"}


def pieces(text: str, first_max: int = 60) -> list[str]:
    """Text cut at sentence ends. A short first piece makes the first sound come sooner; tiny pieces join the next."""
    out = []
    for p in re.split(r"(?<=[.!?;:])\s+", text.strip()):
        if out and len(out[-1]) < 18:
            out[-1] += " " + p
        else:
            out.append(p)
    if out and len(out[0]) > first_max + 40:                      # a long first sentence: cut at its first comma
        m = re.search(r",\s+", out[0][12:first_max + 40])
        if m:
            k = 12 + m.end()
            out[0:1] = [out[0][:k].rstrip(), out[0][k:]]
    return [p for p in out if p.strip()] or [text]


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9.]+", "-", name.lower()).strip("-.")[:40]


def _drop(path: str):
    try:
        os.unlink(path)
    except OSError:
        pass


def strip_wake(text: str) -> tuple[bool, str]:
    woke = False
    while (m := WAKE.match(text)) is not None:      # also said or typed twice: "Hey Spor, Hey Spor, undo that"
        woke, text = True, text[m.end():]
    return woke, text.strip()
