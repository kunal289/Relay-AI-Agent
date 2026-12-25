"""Regenerate test speech with FFmpeg's optional Flite filter."""

import subprocess
import wave
from array import array
from pathlib import Path

ROOT = Path(__file__).parent / "fixtures"
LABELS = ["network", "printer", "storage", "camera", "audio", "display"]


def generate(phrase, voice):
    data = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"flite=text={phrase}:voice={voice}",
            "-ar",
            "16000",
            "-f",
            "s16le",
            "-",
        ]
    )
    samples = array("h", data)
    active = [i for i, x in enumerate(samples) if abs(x) > 100]
    path = ROOT / (voice + "_" + phrase.replace(" ", "_") + ".wav")
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", ""))
        f.writeframes(
            bytes(6400) + samples[active[0] : active[-1] + 1].tobytes() + bytes(16000)
        )


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    for v in ("slt", "rms"):
        for x in LABELS:
            generate("click " + x, v)
        for x in [
            "cancel",
            "click network no click printer",
            "click storage no click camera",
            "click camera no click display",
            "click audio no click storage",
        ]:
            generate(x, v)
