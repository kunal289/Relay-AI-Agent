"""Shared pipeline. No Qt or knowledge of the target application."""

import re
from dataclasses import dataclass, replace
from queue import SimpleQueue
from threading import Condition, Thread
from time import perf_counter as clock

LABELS = ["network", "printer", "storage", "camera", "audio", "display"]
TTL = 1.50


def parse(text, labels=LABELS):
    """Accept only a complete final hypothesis. One inline correction is allowed."""
    action = r"(?:click|select|choose) ([a-z]+)"
    match = re.fullmatch(
        action + r"(?:(?: no | instead )" + action + r")?", text.strip().lower()
    )
    if match and all(w is None or w in labels for w in match.groups()):
        return match[2] or match[1]
    return None


@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    pixels: bytes  # tightly packed 8-bit gray
    context: int = 0


@dataclass(frozen=True)
class Intent:
    epoch: int
    text: str
    end: float
    final: float
    retries: int = 0


@dataclass(frozen=True)
class Plan:
    intent: Intent
    frame: Frame
    point: tuple | None
    reason: str
    ready: float
    cached: bool


def resolve(words, label):
    hits = [(x, y, c) for w, x, y, c in words if w.lower() == label]
    if not hits:
        return None, "missing"
    if len(hits) != 1:
        return None, "ambiguous"
    x, y, confidence = hits[0]
    if confidence < 70:
        return None, "low confidence"
    return (x, y), "ready"


def validate(plan, current, epoch, now):
    if epoch != plan.intent.epoch:
        return "superseded"
    if now - plan.intent.end > TTL:
        return "expired"
    if plan.frame != current:
        return "changed"
    return plan.reason


class Planner:
    """One latest-frame slot and one pending intent. OCR has a single owner."""

    def __init__(self, reader, sequential=False, labels=LABELS):
        self.read = reader
        self.sequential = sequential
        self.labels = labels
        self.cv = Condition()
        self.output = SimpleQueue()
        self.frame = self.intent = None
        self.dirty = self.stopped = self.busy = False
        self.reads = self.drops = 0
        self.worker = Thread(target=self.run, daemon=True)
        self.worker.start()

    def offer(self, frame, intent=None):
        with self.cv:
            if self.frame != frame:
                self.drops += int(self.dirty)
                self.frame, self.dirty = frame, True
            if intent:
                self.intent = intent
            self.cv.notify()

    def run(self):
        cache = None
        words = []
        while True:
            with self.cv:
                self.cv.wait_for(
                    lambda: (
                        self.stopped
                        or self.intent
                        or (self.dirty and not self.sequential)
                    )
                )
                if self.stopped:
                    return
                f, req = self.frame, self.intent
                self.dirty = False
                self.busy = True
                self.intent = None
            cached = not self.sequential and f == cache
            try:
                if not cached:
                    self.reads += 1
                    words = self.read(f)
                    cache = f
                if req:
                    label = parse(req.text, self.labels)
                    pos, reason = (
                        resolve(words, label) if label else (None, "cancelled")
                    )
                    self.output.put(Plan(req, f, pos, reason, clock(), cached))
            except Exception as exc:
                self.output.put(exc)
            finally:
                self.busy = False

    def close(self):
        with self.cv:
            self.stopped = True
            self.cv.notify()
        self.worker.join(timeout=4)
        if not self.worker.is_alive() and hasattr(self.read, "close"):
            self.read.close()


def retry(plan):
    return replace(plan.intent, retries=plan.intent.retries + 1)
