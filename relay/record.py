"""Capture actual Qt frames, sync to the PCM supplied to the decoder, then mux."""

import subprocess
import tempfile
import wave
from pathlib import Path
from time import perf_counter as clock


class Recorder:
    def __init__(self, desk):
        self.desk = desk
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.start = clock()
        self.count = 0
        self.audio = []
        self.fps = 15

    def sample(self):
        due = int((clock() - self.start) * self.fps)
        if due < self.count:
            return
        while self.count < due and self.count:
            prev = self.root / f"{self.count - 1:05d}.jpg"
            (self.root / f"{self.count:05d}.jpg").write_bytes(prev.read_bytes())
            self.count += 1
        if not self.desk.grab().save(
            str(self.root / f"{self.count:05d}.jpg"), "JPG", 96
        ):
            raise OSError("Frame capture failed")
        self.count += 1

    def save(self, out):
        track = bytearray(32000 * self.count // self.fps)
        for t, pcm in self.audio:
            pos = 2 * round((t - self.start) * 16000)
            track[pos : pos + len(pcm)] = pcm
        path = self.root / "voice.wav"
        with wave.open(str(path), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(track)
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-framerate",
                str(self.fps),
                "-i",
                str(self.root / "%05d.jpg"),
                "-i",
                str(path),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "17",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                "-movflags",
                "+faststart",
                str(out),
            ],
            check=True,
        )
        self.tmp.cleanup()
