"""Run a testable Qt target, audio capture, background OCR and guarded clicks."""

import argparse
import csv
import os
import sys
from pathlib import Path
from time import perf_counter as clock

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QApplication

from .core import LABELS, Planner, parse, retry, validate
from .ocr import Reader
from .speech import ROOT, Listener, wav
from .ui import Desk

SHOW = [
    (
        "slt_click_network",
        False,
        "01    /    Listen while reading the screen",
        "The agent sees only the queue pixels. It uses offline speech recognition and OCR to choose a click.",
    ),
    (
        "rms_click_storage",
        False,
        "02    /    Reuse the last reading",
        "Watch the frame and OCR counters. The agent keeps looking but skips OCR while the pixels stay the same.",
    ),
    (
        "slt_click_network_no_click_printer",
        False,
        "03    /    Correct an instruction mid-sentence",
        "Partial transcripts can change. Only the final instruction is allowed to move the selection.",
    ),
    (
        "rms_click_camera",
        True,
        "04    /    Force a layout change after planning",
        "The test moves every button before dispatch. Relay must discard the old coordinates and read the new layout.",
    ),
    (
        "slt_cancel",
        False,
        "05    /    Cancel without a click",
        "The click counter and the open ticket should stay unchanged.",
    ),
    (
        "slt_click_display",
        False,
        "06    /    Continue on the new layout",
        "Timing starts at the last active audio block. It includes the silence wait, final decoding, validation and click.",
    ),
]


def cases():
    for voice in ["slt", "rms"]:
        for i, word in enumerate(LABELS):
            yield voice + "_click_" + word, False, "Stable layout", ""
        for phrase in ["network_no_click_printer", "storage_no_click_camera"]:
            yield voice + "_click_" + phrase, False, "Correction", ""
        for word in ["audio", "network"]:
            yield voice + "_click_" + word, True, "Moving target", ""
        yield voice + "_cancel", False, "Cancel", ""


def ms(t):
    return round(t * 1000, 2)


class TalkKeys(QObject):
    """F8 is local to this app. Abandon a held command on loss of focus."""
    def __init__(self, desk, listener):
        super().__init__(desk)
        self.listener = listener
        self.desk = desk

    def eventFilter(self, obj, event):
        kind = event.type()
        if obj is self.desk and kind == QEvent.Type.WindowDeactivate:
            self.listener.cancel_hold()
        if kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            if event.key() == Qt.Key.Key_F8:
                if not event.isAutoRepeat():
                    self.listener.key_change(kind == QEvent.Type.KeyPress)
                return True
        return False


class Lab:
    def __init__(self, args, app):
        self.args, self.app = args, app
        self.bench = args.mode == "bench"
        self.mic = args.mode == "mic"
        self.seq = args.sequential
        self.cases = list(cases()) if self.bench else SHOW
        self.listener = Listener(
            self.seq, threshold=args.threshold,
            quiet_blocks=args.pause_ms // 20 if self.mic else 13,
            hold=args.hold,
        )
        self.planner = Planner(Reader(), self.seq)
        name = "LIVE MICROPHONE" if self.mic else "SYNTHETIC VOICE"
        name += "    /    " + ("SEQUENTIAL" if self.seq else "CONCURRENT")
        self.desk = d = Desk(name, replay=not self.mic)
        d.show()
        self.rows = []
        self.frames = self.index = 0
        self.shifted = self.done = self.eof = False
        self.next_frame = self.due = clock()
        self.cutoff = float("inf")
        self.started = 0
        self.showing_result = False
        self.record = None
        if args.record:
            from .record import Recorder

            self.record = Recorder(d)
        self.timer = QTimer()
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.step)
        self.timer.start(5)
        self.listener.run(self.mic)
        self.esc = QShortcut(QKeySequence("Esc"), d)
        self.esc.activated.connect(app.quit)
        self.move = QShortcut(QKeySequence("Space"), d)
        self.move.setEnabled(self.mic)
        self.move.activated.connect(d.shift)
        if self.mic:
            d.chapter.setText("Say “click camera” or “click audio no click printer”.")
            d.note.setText(
                "Space moves the queues. Escape closes the lab. Clicks stay inside the queue panel."
            )
        else:
            self.schedule()
        if args.hold:
            self.hold_keys = TalkKeys(d, self.listener)
            app.installEventFilter(self.hold_keys)
            d.chapter.setText("Hold F8 while saying “click camera”. Release to finish.")
            d.note.setText("Keep this window focused. Escape exits. Each press accepts one instruction.")

    def schedule(self):
        if self.index >= len(self.cases):
            if (
                not self.bench
                and (ROOT / "results" / "concurrent_2.csv").exists()
                and (ROOT / "results" / "sequential_2.csv").exists()
            ):
                from .report import clicks, stats

                a, b = [stats(clicks(mode)) for mode in ("concurrent", "sequential")]
                self.desk.chapter.setText(
                    f"Saved benchmark    /    {a[0]} concurrent clicks   ·   Median {a[1]:.0f} ms   ·   P95 {a[2]:.0f} ms   ·   Sequential median {b[1]:.0f} ms"
                )
                self.desk.note.setText(
                    "Two synthetic voices on a virtual Qt screen. These measurements exclude the spoken words and physical devices."
                )
                self.showing_result = True
                QTimer.singleShot(5400, self.app.quit)
                return
            self.app.quit()
            return
        stem, self.motion, title, note = self.cases[self.index]
        self.stem = stem
        self.expected = stem.split("_")[-1]
        self.shifted = self.done = self.eof = False
        self.before = len(self.desk.history)
        self.desk.chapter.setText(title)
        self.desk.note.setText(note)
        self.desk.state.setText("READY")
        self.desk.transcript.setText("Waiting for speech")
        self.desk.timing.setText("—")
        self.desk.route.setText("Waiting for a complete command")
        self.desk.result.setText("Listening locally")
        self.due = clock() + (0.20 if self.bench else 1.9)
        self.cutoff = self.due + 7

    def step(self):
        try:
            self.tick()
        except Exception:
            import traceback

            traceback.print_exc()
            self.app.exit(1)
            self.timer.stop()

    def tick(self):
        now = clock()
        d, s, p = self.desk, self.listener, self.planner
        if self.showing_result:
            if self.record:
                self.record.sample()
            return
        if not self.mic and now >= self.due:
            self.due = float("inf")
            if sys.platform == "win32" and not self.bench and not self.args.headless:
                import winsound

                try:
                    winsound.PlaySound(
                        str(ROOT / "fixtures" / (self.stem + ".wav")),
                        winsound.SND_FILENAME | winsound.SND_ASYNC,
                    )
                except RuntimeError:
                    pass
            s.jobs.put(wav(ROOT / "fixtures" / (self.stem + ".wav")))
        if not self.mic and now > self.cutoff:
            raise TimeoutError("No complete response for " + self.stem)
        if now >= self.next_frame:
            self.next_frame = now + 1 / 30 - 0.002
            if not self.seq:
                p.offer(d.grab_frame())
                self.frames += 1
            d.meter(s.level)
            for l, value in zip(d.stats, [self.frames, p.reads, d.click_count]):
                l.setText(str(value))
        while not s.events.empty():
            kind, data = s.events.get()
            if kind == "error":
                raise data
            if kind == "audio" and self.record:
                self.record.audio.append(data)
            if kind == "start":
                self.started = data
                d.state.setText("LISTENING")
                d.transcript.setText("…")
                d.result.setText("Waiting for final words")
                d.timing.setText("—")
                d.route.setText("No action on partial speech")
            if kind == "partial":
                d.transcript.setText(data)
            if kind == "final":
                d.transcript.setText(data.text or "No match")
                if not parse(data.text):
                    self.finish(
                        data, "cancelled" if data.text == "cancel" else "rejected"
                    )
                else:
                    d.state.setText("PLANNING")
                    self.frames += 1
                    p.offer(d.grab_frame(), data)
            if kind == "eof":
                self.eof = True
        while not p.output.empty():
            plan = p.output.get()
            if isinstance(plan, Exception):
                raise plan
            if not self.mic and self.motion and not self.shifted and plan.point:
                d.shift()
                self.shifted = True
            self.frames += 1
            fresh = d.grab_frame()
            status = validate(plan, fresh, s.epoch, clock())
            if status == "changed" and plan.intent.retries < 2:
                p.offer(fresh, retry(plan))
                d.result.setText("Layout changed. Reading again.")
                continue
            if status == "ready" and not d.click(plan.point):
                status = "missed"
            self.finish(plan.intent, status, plan)
        if not self.mic and self.done and self.eof and clock() >= self.until:
            self.index += 1
            self.schedule()
        if self.record:
            self.record.sample()

    def finish(self, intent, status, plan=None):
        at = clock()
        d = self.desk
        lag = ms(at - intent.end)
        clicked = status == "ready"
        d.result.setText(
            ("Selected  /  " + d.actual.title())
            if clicked
            else "No click  /  " + status
        )
        d.state.setText("EXECUTED" if clicked else "HELD")
        d.timing.setText(f"{lag:.0f} ms" if clicked else "—")
        route = (
            "Replanned after layout change"
            if intent.retries
            else (
                "Matched on cached screen"
                if plan and plan.cached
                else "Matched on fresh OCR"
            )
        )
        d.route.setText(route if clicked else "Selection unchanged")
        if self.mic:
            if status == "rejected":
                d.route.setText("Try a full phrase like “click camera”")
            print(repr(intent.text), status, lag, "ms", flush=True)
            return
        if self.done:
            raise RuntimeError("Multiple actions from one fixture")
        actual = d.history[self.before :]
        ok = (
            (actual == [self.expected] and clicked)
            if self.expected != "cancel"
            else (not actual and status == "cancelled")
        )
        self.rows.append(
            dict(
                mode="sequential" if self.seq else "concurrent",
                case=self.cases[self.index][2],
                clip=self.stem,
                expected=self.expected,
                transcript=intent.text,
                actual=" ".join(actual),
                status=status,
                correct=int(ok),
                replans=intent.retries,
                cached=int(bool(plan and plan.cached)),
                endpoint_ms=ms(intent.final - intent.end),
                plan_ms=ms(plan.ready - intent.final) if plan else "",
                dispatch_ms=ms(at - plan.ready) if plan else "",
                response_ms=lag,
                onset_ms=ms(at - self.started),
                frames=self.frames,
                ocr_runs=self.planner.reads,
                replaced=self.planner.drops,
            )
        )
        print(self.stem, status, actual, lag, "OK" if ok else "FAILED", flush=True)
        self.done = True
        self.until = at + (0.1 if self.bench else 2.35)

    def close(self):
        self.timer.stop()
        self.listener.close()
        self.planner.close()
        if self.args.output and self.rows:
            with open(self.args.output, "w", newline="", encoding="utf8") as f:
                writer = csv.DictWriter(f, self.rows[0].keys())
                writer.writeheader()
                writer.writerows(self.rows)
        if self.record:
            self.record.save(Path(self.args.record))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "mode", choices=["demo", "bench", "mic"], nargs="?", default="demo"
    )
    cli.add_argument("--sequential", action="store_true")
    cli.add_argument("--threshold", type=int, default=160)
    cli.add_argument("--pause-ms", type=int, default=440,
                     help="Microphone silence timeout in 20 ms steps, default 440")
    cli.add_argument("--hold", action="store_true",
                     help="In mic mode hold F8 to speak, release to finish")
    cli.add_argument("--headless", action="store_true")
    cli.add_argument("--record")
    cli.add_argument("--output")
    args = cli.parse_args()
    if args.hold and (args.mode != "mic" or args.headless):
        cli.error("--hold needs an interactive mic window")
    if args.pause_ms % 20 or not 100 <= args.pause_ms <= 900:
        cli.error("--pause-ms must be a multiple of 20 between 100 and 900")
    if args.record and args.mode != "demo":
        cli.error("Recording is for synthetic demo only.")
    if args.headless:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication(sys.argv[:1])
    lab = Lab(args, app)
    code = app.exec()
    lab.close()
    if not lab.mic and (
        len(lab.rows) != len(lab.cases) or not all(r["correct"] for r in lab.rows)
    ):
        code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())
