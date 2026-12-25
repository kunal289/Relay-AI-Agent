import os
import unittest
from time import perf_counter

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from relay.run import TalkKeys
from relay.speech import Listener, ROOT, wav
from relay.ui import Desk


def feed(listener, clip):
    for i in range(0, len(clip), 640):
        listener.feed(clip[i:i + 640].ljust(640, b"\0"), perf_counter())


def finals(listener):
    results = []
    while not listener.events.empty():
        kind, data = listener.events.get()
        if kind == "final":
            results.append(data.text)
    return results


class InputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_replay_isolates_manual_input_but_counts_each_dispatch(self):
        desk = Desk("TEST", replay=True)
        desk.show()
        self.app.processEvents()
        QTest.mouseClick(desk.buttons[4], Qt.MouseButton.LeftButton)
        self.assertEqual(desk.history, [])
        self.assertTrue(desk.click((600, 57)))
        self.assertTrue(desk.click((120, 170)))
        self.assertEqual(desk.history, ["storage", "camera"])
        self.assertFalse(desk.click((0, 0)))
        desk.close()

    def test_manual_input_still_works_in_live_lab(self):
        desk = Desk("TEST")
        desk.buttons[4].click()
        self.assertEqual(desk.history, ["audio"])
        desk.close()

    def test_f8_release_produces_one_final(self):
        desk = Desk("TEST")
        s = Listener(hold=True)
        keys = TalkKeys(desk, s)
        desk.installEventFilter(keys)
        audio = wav(ROOT / "fixtures" / "slt_click_camera.wav")
        feed(s, audio)
        self.assertEqual(s.epoch, 0)
        QTest.keyPress(desk, Qt.Key.Key_F8)
        feed(s, audio)
        self.assertEqual(finals(s), [])
        QTest.keyRelease(desk, Qt.Key.Key_F8)
        feed(s, bytes(640))
        self.assertEqual(finals(s), ["click camera"])
        desk.close()

    def test_held_command_discarded_on_focus_loss(self):
        desk = Desk("TEST")
        s = Listener(hold=True)
        keys = TalkKeys(desk, s)
        desk.installEventFilter(keys)
        QTest.keyPress(desk, Qt.Key.Key_F8)
        feed(s, wav(ROOT / "fixtures" / "rms_click_network.wav"))
        self.app.sendEvent(desk, QEvent(QEvent.Type.WindowDeactivate))
        feed(s, bytes(640))
        self.assertEqual(finals(s), [""])
        desk.close()

    def test_longer_endpoint(self):
        s = Listener(quiet_blocks=22)
        clip = wav(ROOT / "fixtures" / "slt_click_camera.wav")
        blocks = [clip[i:i+640] for i in range(0, len(clip), 640)]
        import array
        last = max(i for i, b in enumerate(blocks)
                   if sum(x*x for x in array.array("h", b)) >= 320*160**2)
        feed(s, b"".join(blocks[:last+1]))
        feed(s, bytes(640 * 20))
        self.assertTrue(s.active)
        feed(s, bytes(640 * 2))
        self.assertFalse(s.active)
        self.assertEqual(finals(s), ["click camera"])
