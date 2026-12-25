"""Run both orders. Existing CSV files in results/ will be replaced."""

import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
(root / "results").mkdir(exist_ok=True)
for mode in ("concurrent", "sequential", "sequential_2", "concurrent_2"):
    command = [
        sys.executable,
        "-m",
        "relay.run",
        "bench",
        "--headless",
        "--output",
        f"results/{mode}.csv",
    ]
    if mode.startswith("sequential"):
        command.append("--sequential")
    print(mode, flush=True)
    subprocess.run(command, check=True, cwd=root)
subprocess.run([sys.executable, "-m", "relay.report"], check=True, cwd=root)
