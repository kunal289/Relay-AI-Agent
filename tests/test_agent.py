import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import unittest
from time import perf_counter

from PyQt6.QtWidgets import QApplication

from relay.core import LABELS, Frame, Intent, Plan, Planner, parse, resolve, validate
from relay.ocr import Reader
from relay.speech import ROOT, Listener, wav
from relay.ui import Desk


class Guards(unittest.TestCase):
    def test_complete_only(self):
        for text in (
            "click",
            "click network no",
            "delete network",
            "cancel",
            "click printer and click audio",
            "click camera no click erase",
        ):
            self.assertIsNone(parse(text))
        self.assertEqual(parse("click audio no click display"), "display")
        self.assertEqual(parse("choose storage instead select network"), "network")

    def test_duplicate_and_uncertain(self):
        word = ("Audio", 10, 15, 95)
        self.assertEqual(resolve([word, word], "audio")[1], "ambiguous")
        self.assertEqual(resolve([word], "camera")[1], "missing")
        self.assertEqual(resolve([("audio", 1, 2, 45)], "audio")[1], "low confidence")

    def test_generation_and_expiry(self):
        frame = Frame(1, 1, b"a")
        plan = Plan(
            Intent(7, "click audio", 1, 1.26), frame, (0, 0), "ready", 1.3, True
        )
        self.assertEqual(validate(plan, frame, 7, 1.31), "ready")
        self.assertEqual(validate(plan, frame, 8, 1.31), "superseded")
        self.assertEqual(validate(plan, frame, 7, 3), "expired")
        self.assertEqual(validate(plan, Frame(1, 1, b"b"), 7, 1.31), "changed")

    def test_cache_and_sequential(self):
        for seq in (True, False):
            p = Planner(lambda f: [("Audio", 2, 4, 80)], seq)
            try:
                for i in range(2):
                    p.offer(Frame(1, 1, b"a"), Intent(i, "click audio", 0, 0))
                    self.assertEqual(p.output.get(timeout=3).point, (2, 4))
                self.assertEqual(p.reads, 2 if seq else 1)
            finally:
                p.close()

    def test_silence(self):
        s = Listener()
        for _ in range(50):
            s.feed(bytes(640), perf_counter())
        self.assertTrue(s.events.empty())

    def test_speech(self):
        for seq in (False, True):
            s = Listener(seq)
            for file in sorted((ROOT / "fixtures").glob("*.wav")):
                data = wav(file)
                for i in range(0, len(data), 640):
                    s.feed(data[i : i + 640].ljust(640, b"\0"), perf_counter())
                finals = []
                while not s.events.empty():
                    kind, event = s.events.get()
                    if kind == "final":
                        finals.append(event.text)
                self.assertEqual(finals, [" ".join(file.stem.split("_")[1:])])


class Vision(unittest.TestCase):
    def test_each_layout_and_highlight(self):
        app = QApplication.instance() or QApplication([])
        desk = Desk("TEST")
        desk.show()
        app.processEvents()
        reader = Reader()
        try:
            for selected in [""] + LABELS:
                desk.select(selected)
                desk.shift()
                words = reader(desk.grab_frame())
                for label in LABELS:
                    point, reason = resolve(words, label)
                    self.assertEqual(reason, "ready", words)
                    desk.click(point)
                    self.assertEqual(desk.actual, label)
        finally:
            reader.close()
            desk.close()


if __name__ == "__main__":
    unittest.main()
