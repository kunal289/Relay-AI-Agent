"""Opt-in Windows adapter. Use only with a disposable, non-sensitive test window."""

import argparse
import ctypes as C
import sys
from ctypes import wintypes as W
from time import perf_counter as clock
from time import sleep

from .core import Frame, Planner, parse, retry, validate
from .ocr import Reader
from .speech import Listener


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--box",
        required=True,
        nargs=4,
        type=int,
        metavar=("LEFT", "TOP", "WIDTH", "HEIGHT"),
    )
    cli.add_argument("--labels", required=True, nargs="+")
    cli.add_argument(
        "--execute", action="store_true", help="Enable clicks while F8 is held"
    )
    cli.add_argument("--threshold", type=int, default=160)
    args = cli.parse_args()
    if sys.platform != "win32":
        cli.error(
            "This adapter requires Windows. Use python -m relay.run mic for the Qt lab."
        )
    import mss

    user = C.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = W.HWND
    user.WindowFromPoint.argtypes = [W.POINT]
    user.WindowFromPoint.restype = W.HWND
    user.GetAncestor.argtypes = [W.HWND, W.UINT]
    user.GetAncestor.restype = W.HWND
    user.GetAsyncKeyState.restype = C.c_short
    user.SetProcessDPIAware()
    left, top, width, height = args.box
    if min(width, height) < 16 or width * height > 3000000:
        cli.error("Choose a compact region no larger than 3 megapixels.")
    s = Listener(labels=args.labels, threshold=args.threshold)
    p = Planner(Reader(), labels=args.labels)

    def held(key):
        return bool(user.GetAsyncKeyState(key) & 0x8000)

    print(
        "Focus the target window within 5 seconds. Escape stops the agent.", flush=True
    )
    print(
        "Hold F8 through the entire command for a click."
        if args.execute
        else "Preview only."
    )
    sleep(5)
    window = user.GetForegroundWindow()
    if not window:
        raise RuntimeError("No foreground window.")

    def inside(x, y):
        hwnd = user.WindowFromPoint(W.POINT(x, y))
        return hwnd and user.GetAncestor(hwnd, 2) == window

    s.run(mic=True)
    try:
        with mss.mss() as screen:

            def capture():
                img = screen.grab(dict(left=left, top=top, width=width, height=height))
                # The green plane is a fast brightness approximation for neutral UI text.
                return Frame(width, height, bytes(img.raw[1::4]), window)

            if not all(
                inside(x, y)
                for x in (left, left + width - 1)
                for y in (top, top + height - 1)
            ):
                raise RuntimeError(
                    "Keep the entire region inside the selected foreground window."
                )
            armed = False
            next_frame = 0
            print(
                "Listening. Stop by switching windows or pressing Escape.", flush=True
            )
            while user.GetForegroundWindow() == window and not held(27):
                if not held(0x77):
                    armed = False
                if clock() >= next_frame:
                    p.offer(capture())
                    next_frame = clock() + 1 / 30
                while not s.events.empty():
                    kind, value = s.events.get()
                    if kind == "error":
                        raise value
                    if kind == "start":
                        armed = held(0x77)
                    if kind == "final":
                        print("Heard", value.text, flush=True)
                        if parse(value.text, args.labels):
                            p.offer(capture(), value)
                while not p.output.empty():
                    plan = p.output.get()
                    if isinstance(plan, Exception):
                        raise plan
                    fresh = capture()
                    status = validate(plan, fresh, s.epoch, clock())
                    if status == "changed" and plan.intent.retries < 2:
                        p.offer(fresh, retry(plan))
                        continue
                    if status != "ready":
                        print("Skipped", status)
                        continue
                    x, y = left + plan.point[0], top + plan.point[1]
                    if not (args.execute and armed and held(0x77)):
                        print("Preview", x, y, flush=True)
                        continue
                    armed = False
                    if (
                        not inside(x, y)
                        or user.GetForegroundWindow() != window
                        or not user.SetCursorPos(x, y)
                    ):
                        continue
                    # Hover can change the page. Require one more exact match.
                    if validate(plan, capture(), s.epoch, clock()) != "ready":
                        print("Skipped after hover")
                        continue
                    pos = W.POINT()
                    if (
                        user.GetCursorPos(C.byref(pos))
                        and (pos.x, pos.y) == (x, y)
                        and inside(x, y)
                        and user.GetForegroundWindow() == window
                        and held(0x77)
                        and not held(27)
                        and plan.intent.epoch == s.epoch
                    ):
                        user.mouse_event(2, 0, 0, 0, 0)
                        user.mouse_event(4, 0, 0, 0, 0)
                        print("Click dispatched", x, y, flush=True)
                sleep(0.005)
    finally:
        s.close()
        p.close()


if __name__ == "__main__":
    main()
