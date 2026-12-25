"""Identical 20 ms PCM blocks for replay, streaming and batch recognition."""

import re
import wave
from array import array
from collections import deque
from math import sqrt
from pathlib import Path
from queue import Empty, Full, Queue, SimpleQueue
from threading import Event, Thread
from time import perf_counter as clock

from pocketsphinx import Decoder

from .core import LABELS, Intent

RATE, BLOCK, QUIET = 16000, 320, 13
DT = BLOCK / RATE
ROOT = Path(__file__).resolve().parents[1]


def wav(path):
    with wave.open(str(path), "rb") as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (RATE, 1, 2):
            raise ValueError("Expected mono 16-bit PCM at 16 kHz")
        return f.readframes(f.getnframes())


class Listener:
    def __init__(self, sequential=False, labels=LABELS, threshold=160, *, quiet_blocks=QUIET, hold=False):
        self.decoder = d = Decoder(lm=None, loglevel="ERROR", samprate=RATE)
        if not labels or not all(
            re.fullmatch("[a-z]+", w) and d.lookup_word(w) for w in labels
        ):
            raise ValueError(
                "Use simple lowercase words in the PocketSphinx dictionary."
            )
        grammar = """#JSGF V1.0;
        grammar relay;
        public <command> = <action> [ (no | instead) <action> ] | cancel;
        <action> = (click | select | choose) ( %s );
        """ % " | ".join(labels)
        d.add_jsgf_string("commands", grammar)
        d.activate_search("commands")
        self.threshold, self.sequential = threshold, sequential
        self.events = SimpleQueue()
        self.epoch = 0
        self.active = False
        self.history = deque(maxlen=8)
        self.level = 0
        self.stop = Event()
        self.jobs = Queue()
        self.last = ""
        self.quiet_blocks = quiet_blocks
        self.hold = hold
        self.keys = SimpleQueue()
        self.pressed = False
        self.locked = False

    def key_change(self, down):
        self.keys.put("down" if down else "up")

    def cancel_hold(self):
        self.keys.put("abort")

    def hold_gate(self):
        # Only the audio worker mutates the decoder, even on key release.
        while not self.keys.empty():
            key = self.keys.get()
            if key == "down":
                if not self.pressed:
                    self.pressed = True
                    self.history.clear()
                continue
            if self.active:
                self.finalize(key == "up")
            self.pressed = False
            self.locked = False
        return self.pressed and not self.locked

    def feed(self, data, stamp):
        samples = array("h", data)
        self.level = sqrt(sum(x * x for x in samples) / BLOCK)
        if self.hold and not self.hold_gate():
            return
        loud = self.level >= self.threshold
        if not self.active:
            if not loud:
                self.history.append(data)
                return
            self.epoch += 1
            self.active, self.quiet, self.last = True, 0, ""
            self.events.put(("start", stamp - DT))
            self.buff = list(self.history)
            self.history.clear()
            if not self.sequential:
                self.decoder.start_utt()
                for b in self.buff:
                    self.decoder.process_raw(b, False, False)
        self.buff.append(data)
        if loud:
            self.end, self.quiet = stamp, 0
        else:
            self.quiet += 1
        d = self.decoder
        if not self.sequential:
            d.process_raw(data, False, False)
            h = d.hyp()
            if h and h.hypstr != self.last:
                self.last = h.hypstr
                self.events.put(("partial", self.last))
        if len(self.buff) > 400:
            self.locked = self.hold
            self.finalize(False)
        elif not self.hold and self.quiet >= self.quiet_blocks:
            self.finalize(True)

    def finalize(self, complete):
        d = self.decoder
        if self.sequential:
            d.start_utt()
            for b in self.buff:
                d.process_raw(b, False, False)
        if self.hold and complete:
            # Flush speech model look-ahead at release without waiting in real time.
            for _ in range(max(0, QUIET - self.quiet)):
                d.process_raw(bytes(BLOCK * 2), False, False)
        d.end_utt()
        h = d.hyp()
        text = h.hypstr if h and complete else ""
        self.active = False
        self.events.put(("final", Intent(self.epoch, text, self.end, clock())))

    def run(self, mic=False):
        def loop():
            try:
                if mic:
                    self.microphone()
                    return
                while not self.stop.is_set():
                    data = self.jobs.get()
                    if data is None:
                        return
                    start = clock()
                    self.events.put(("audio", (start, data)))
                    for i in range(0, len(data), BLOCK * 2):
                        due = start + (i // (2 * BLOCK) + 1) * DT
                        if self.stop.wait(max(0, due - clock())):
                            return
                        self.feed(data[i : i + BLOCK * 2].ljust(BLOCK * 2, b"\0"), due)
                    self.events.put(("eof", None))
            except Exception as exc:
                self.events.put(("error", exc))

        self.worker = Thread(target=loop, daemon=True)
        self.worker.start()

    def microphone(self):
        import sounddevice as sd

        chunks = Queue(maxsize=25)
        overflow = Event()

        def callback(buf, frames, timing, status):
            try:
                if status:
                    overflow.set()
                chunks.put_nowait((bytes(buf), clock()))
            except Full:
                overflow.set()

        with sd.RawInputStream(
            samplerate=RATE,
            blocksize=BLOCK,
            dtype="int16",
            channels=1,
            callback=callback,
        ):
            while not self.stop.is_set():
                if overflow.is_set():
                    raise RuntimeError("Audio overrun. Restart with a lower CPU load.")
                try:
                    data, stamp = chunks.get(timeout=0.1)
                except Empty:
                    continue
                self.feed(data, stamp)

    def close(self):
        self.stop.set()
        self.jobs.put(None)
        self.worker.join(timeout=2)
