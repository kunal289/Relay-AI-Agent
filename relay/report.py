"""Recompute statistics from the separate response logs."""

import csv
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "results"


def rows(mode):
    return run(mode) + run(mode + "_2")


def run(mode):
    with (ROOT / (mode + ".csv")).open(newline="", encoding="utf8") as f:
        return list(csv.DictReader(f))


def stats(data, key="response_ms"):
    vals = sorted(float(r[key]) for r in data)
    return (
        len(vals),
        statistics.median(vals),
        vals[math.ceil(0.95 * len(vals)) - 1],
        max(vals),
        sum(t < 1000 for t in vals),
    )


def clicks(mode):
    return [r for r in rows(mode) if r["actual"]]


def main():
    a, b = rows("concurrent"), rows("sequential")
    assert len(a) == len(b) == 44 and [r["clip"] for r in a] == [r["clip"] for r in b]
    for mode in ("concurrent", "sequential"):
        log = rows(mode)
        print(mode, "correct", sum(int(r["correct"]) for r in log), "/", len(log))
        for name in ("all", "Stable layout", "Correction", "Moving target", "Cancel"):
            group = (
                clicks(mode) if name == "all" else [r for r in log if r["case"] == name]
            )
            if group:
                print(
                    name,
                    "n=%d median=%.2f p95=%.2f max=%.2f below 1s=%d" % stats(group),
                )
        sample = clicks(mode)
        for key in ["endpoint_ms", "plan_ms", "dispatch_ms", "onset_ms"]:
            if sample:
                print(key, stats(sample, key))
        print(
            "frames / reads",
            *[int(log[21][k]) + int(log[-1][k]) for k in ("frames", "ocr_runs")],
        )
        for name in (mode, mode + "_2"):
            print(name, stats([r for r in run(name) if r["actual"]]))
    x, y = (stats(clicks(m))[1] for m in ("concurrent", "sequential"))
    print("Median reduction %.2f ms (%.1f%%)" % (y - x, 100 * (y - x) / y))


if __name__ == "__main__":
    main()
