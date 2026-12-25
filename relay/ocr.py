"""Persistent Tesseract on Linux, CLI fallback on Windows or other hosts."""

import ctypes as C
import os
import shutil
import subprocess
from pathlib import Path

os.environ.setdefault("OMP_THREAD_LIMIT", "1")


def words(tsv):
    for line in tsv.splitlines():
        cols = line.split("\t", 11)
        if len(cols) == 12 and cols[0] == "5":
            x, y, w, h = map(int, cols[6:10])
            yield cols[11].strip(), x + w // 2, y + h // 2, float(cols[10])


class Reader:
    def __init__(self):
        self.lib = None
        try:
            lib = C.CDLL("libtesseract.so.5")
        except OSError:
            path = (
                Path(os.getenv("ProgramFiles", "C:/Program Files"))
                / "Tesseract-OCR/tesseract.exe"
            )
            self.exe = shutil.which("tesseract") or str(path)
            if not Path(self.exe).is_file():
                raise RuntimeError(
                    "Install Tesseract 5 with English data and add it to PATH."
                )
            return
        ptr, num = C.c_void_p, C.c_int
        for name, ret, args in [
            ("TessBaseAPICreate", ptr, []),
            ("TessBaseAPIInit3", num, [ptr, C.c_char_p, C.c_char_p]),
            ("TessBaseAPISetPageSegMode", None, [ptr, num]),
            ("TessBaseAPISetImage", None, [ptr, C.c_char_p, num, num, num, num]),
            ("TessBaseAPIGetTsvText", ptr, [ptr, num]),
            ("TessDeleteText", None, [ptr]),
            ("TessBaseAPIDelete", None, [ptr]),
        ]:
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = args, ret
        self.lib, self.api = lib, lib.TessBaseAPICreate()
        if lib.TessBaseAPIInit3(self.api, None, b"eng"):
            raise RuntimeError("Install Tesseract English trained data.")
        lib.TessBaseAPISetPageSegMode(self.api, 11)

    def __call__(self, f):
        if len(f.pixels) != f.width * f.height:
            raise ValueError("Bad capture stride")
        if self.lib:
            self.lib.TessBaseAPISetImage(
                self.api, f.pixels, f.width, f.height, 1, f.width
            )
            ptr = self.lib.TessBaseAPIGetTsvText(self.api, 0)
            if not ptr:
                raise RuntimeError("Tesseract failed")
            try:
                tsv = C.string_at(ptr).decode()
            finally:
                self.lib.TessDeleteText(ptr)
        else:
            pgm = f"P5\n{f.width} {f.height}\n255\n".encode() + f.pixels
            tsv = subprocess.run(
                [self.exe, "stdin", "stdout", "-l", "eng", "--psm", "11", "tsv"],
                input=pgm,
                capture_output=True,
                timeout=4,
                check=True,
            ).stdout.decode()
        return list(words(tsv))

    def close(self):
        if self.lib and self.api:
            self.lib.TessBaseAPIDelete(self.api)
            self.api = None
