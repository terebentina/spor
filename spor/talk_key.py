"""Talking with a key instead of the name: press it, say what you need, press it again. The microphone is open only in between, so a
Bluetooth headset stays in its good sound the rest of the time."""
from __future__ import annotations

import sys
import threading
import time

import numpy as np

from . import remote_speech
from .cloud import CloudError
from .voice import SR, Mic, Speech, voice_finder

LONGEST = 90.0       # seconds; a task that holds still for somebody who speaks goes on by itself after 120
SHORTEST = 0.3
TAIL = 0.3           # the key is pressed on the last syllable, and a Bluetooth headset is late
SPEECH = 4           # so many chunks (32 ms each) must be a voice: a speech model makes words up out of silence


class TalkKey:
    """stt: the speech model on this computer; None: there is none, and a saved service reads what is said."""

    def __init__(self, session, stt, source: str | None = None, key: str = "", mic=Mic):
        self.session, self.stt, self.source, self.key, self._mic = session, stt, source, key, mic
        self._lock = threading.Lock()
        self._now: Mic | None = None             # the microphone of the recording that goes on
        self._last: Mic | None = None            # ... or the last one: its words may still be read
        self._name_again = False                 # listening for the name goes on afterwards

    def recording(self) -> bool:
        return self._now is not None

    def press(self):
        """Called from the thread that brings the keys: nothing here may take long."""
        with self._lock:
            if self._now is not None:
                mic, self._now = self._now, None
                threading.Timer(TAIL, mic.stop).start()          # its thread goes on with what was said
                return
            if trouble := remote_speech.no_reader(self.stt):     # nobody could read it: the microphone stays closed
                self.session.events.put(Speech("unread", trouble, time.time()))
                return
            mic = self._mic(self.source)
            mic.recording = self.session.recording_begins()      # here, not in its thread: a stop right after the key must be the newer one
            self._now = self._last = mic
        threading.Thread(target=self._record, args=(mic,), daemon=True, name="talk key").start()

    def cancel(self, stop: int):
        """What was said before the stop with this number (session.stop_task) is thrown away. A newer recording goes on."""
        with self._lock:
            mic = self._last
            if mic is None or mic.recording.number >= stop:
                return
            self._now = None
        mic.thrown_away = True
        mic.stop()

    def name_listening(self, on: bool) -> bool:
        """The island's microphone switch. True: a recording goes on, and the switch counts from its end."""
        with self._lock:
            if self._now is not None:
                self._name_again = on
            return self._now is not None

    def _record(self, mic: Mic):
        """One recording, from the first press to its words. Whatever fails: a task that holds still for it goes on."""
        s, text, trouble, ended = self.session, "", "", time.time()
        try:
            chunks, voice = self._listen(mic)
            ended = time.time()
            if not getattr(mic, "thrown_away", False) and voice >= SPEECH and sum(map(len, chunks)) >= SHORTEST * SR:
                s.show("thinking", "Reading what you said")
                text = remote_speech.read_words(np.concatenate(chunks), self.stt)
        except CloudError as e:
            trouble = str(e)
        except Exception as e:  # noqa: BLE001
            trouble = "I could not read what you said, so I did nothing."
            print(f"spor: {trouble} {e!r}", file=sys.stderr, flush=True)
        late = "stopped" if getattr(mic, "thrown_away", False) else s.late(mic.recording)
        if late == "replaced" and self.stt is None:
            text, trouble = s.only_the_stop(text), ""
            if not text:
                return                           # the newer recording brings the end that a waiting task needs
        s.events.put(Speech("final", "Hey Spor, " + text if text else "", time.time(), ended, ours=bool(text), recording=mic.recording))
        if late == "stopped":
            return
        if trouble:
            s.events.put(Speech("unread", trouble, time.time()))
        elif not text and not s.running():
            s.events.put(Speech("nothing_heard", mic.problem, time.time()))

    def _listen(self, mic: Mic) -> tuple[list, int]:
        """What the microphone brings until the second press, and how many chunks of it were a voice."""
        s, chunks, shown, voice = self.session, [], False, 0
        ears = getattr(getattr(s, "listener", None), "mic", None)
        self._name_again = ears is not None and not s.microphone_off()
        if self._name_again:
            ears.switch(False)                   # or it would hear the same words, too
        if s.speaker is not None:
            s.speaker.shutup()
        s.events.put(Speech("start", t=time.time(), ours=True))
        end = threading.Timer(LONGEST, lambda: self._now is mic and self.press())
        end.daemon = True
        end.start()
        try:
            vad = voice_finder()
            for c in mic.chunks():
                if not len(c):
                    if mic.stopped.is_set():
                        break
                    s.show("listening", mic.problem)
                    continue
                if not shown and np.any(c):      # a headset takes a second to open its microphone: words before that are lost
                    shown = True
                    s.show("listening", f"Speak now. {self.key} again when you are done." if self.key else "Speak now.")
                chunks.append(c)
                voice += vad.prob(c) > 0.5
        except Exception as e:  # noqa: BLE001  what was recorded until now may still be read
            print(f"spor: the microphone failed: {e!r}", file=sys.stderr, flush=True)
        end.cancel()
        with self._lock:
            if self._now is mic:                 # it ended by itself (no pw-record, for example)
                self._now = None
        if self._name_again:
            ears.switch(True)
        return chunks, voice
