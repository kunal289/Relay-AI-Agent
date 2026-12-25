"""Overload the single OCR worker with distinct frames and verify convergence."""

import json
import os
from time import perf_counter as clock
from time import sleep

from PyQt6.QtWidgets import QApplication

from .core import Planner
from .ocr import Reader
from .ui import Desk


def main():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication([])
    d = Desk("STRESS")
    d.show()
    app.processEvents()
    snapshots = []
    for i in range(6):
        d.shift()
        snapshots.append(d.grab_frame())
    r = Reader()
    seen = []

    def limited(frame):
        start = clock()
        words = r(frame)
        sleep(max(0, 0.5 - (clock() - start)))
        seen.append((frame, len(words)))
        return words

    p = Planner(limited)
    start = clock()
    for i in range(120):
        sleep(max(0, start + i / 30 - clock()))
        last = snapshots[i % 6]
        p.offer(last)
    end = clock()
    while (p.busy or p.dirty) and clock() - end < 5:
        sleep(0.005)
    p.close()
    r.close()
    result = dict(
        offered=120,
        seconds=round(end - start, 3),
        ocr_calls=len(seen),
        replaced=p.drops,
        latest_processed=bool(seen and seen[-1][0] == last),
        final_words=seen[-1][1] if seen else 0,
    )
    print(json.dumps(result, indent=2))
    assert result["latest_processed"] and result["final_words"] == 6 and p.drops > 90


if __name__ == "__main__":
    main()
