"""Working local support queue and telemetry. Only the grid is the capture region."""

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QFont, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QLabel, QPushButton, QWidget

from .core import LABELS, Frame

INK, SOFT, MINT, WHITE = "#122440", "#607087", "#66ecc2", "#f6f9ff"
TICKETS = {
    "network": (
        "VPN disconnects during calls",
        "Check link stability and review connection logs.",
    ),
    "printer": (
        "Print queue is paused",
        "Inspect the paper tray and resume the queue.",
    ),
    "storage": (
        "Workspace is nearly full",
        "Review archived files with the workspace owner.",
    ),
    "camera": (
        "Video feed is blank",
        "Check camera permissions and the privacy shutter.",
    ),
    "audio": ("Headset has no sound", "Review the selected output device and volume."),
    "display": (
        "External monitor is dark",
        "Check the cable and the selected display input.",
    ),
}


def panel(parent, x, y, w, h, fill, radius=16):
    p = QWidget(parent)
    p.setGeometry(x, y, w, h)
    p.setObjectName("surface")
    p.setStyleSheet(f"QWidget#surface {{background:{fill}; border-radius:{radius}px}}")
    return p


def label(p, s, x, y, w, h, size=16, color=INK, bold=False, align=False):
    a = QLabel(s, p)
    a.setGeometry(x, y, w, h)
    a.setTextFormat(Qt.TextFormat.PlainText)
    font = QFont("Inter")
    font.setPixelSize(size)
    font.setBold(bold)
    a.setFont(font)
    a.setStyleSheet(f"background:transparent; color:{color}")
    if align:
        a.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return a


class Desk(QWidget):
    def __init__(self, mode, *, replay=False):
        super().__init__()
        self.setFixedSize(1280, 720)
        self.setWindowTitle("Relay  /  Computer use lab")
        self.setStyleSheet("background:#0b182c")
        self.actual = ""
        self.history = []
        self.replay = replay
        self._dispatching = False
        self.order = LABELS.copy()
        self.click_count = 0
        for i, h in enumerate([14, 26, 39, 24, 13]):
            panel(self, 34 + i * 7, 41 - h // 2, 4, h, MINT, 2)
        label(self, "Relay", 83, 17, 135, 46, 33, WHITE, True)
        label(
            self, "COMPUTER USE    /    LOCAL AI", 217, 24, 390, 34, 14, "#a5b7cf", True
        )
        label(self, mode, 700, 24, 542, 34, 15, MINT, True, True)
        base = panel(self, 28, 84, 756, 540, "#f3f6fa", 22)
        label(base, "IT support desk", 28, 20, 490, 50, 31, INK, True)
        label(base, "06   QUEUES", 493, 27, 228, 36, 14, SOFT, True, True)
        label(
            base,
            "Automatic replay. Manual clicks are locked." if replay else
            "Choose a queue to inspect its latest ticket.",
            29,
            74,
            650,
            30,
            18,
            SOFT,
        )
        self.grid = panel(base, 18, 121, 720, 226, "#f3f6fa", 0)
        self.buttons = []
        for i, word in enumerate(self.order):
            b = QPushButton(word.title(), self.grid)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda checked=False, w=word: self.select(w))
            self.buttons.append(b)
        self.layout_buttons()
        ticket = panel(base, 26, 365, 704, 149, "#dee7f7")
        self.meta = label(ticket, "LATEST TICKET", 23, 14, 650, 28, 14, "#315796", True)
        self.title = label(ticket, "No queue selected", 23, 48, 657, 43, 26, INK, True)
        self.detail = label(
            ticket,
            "Waiting for the first recorded command." if replay else
            "Speak a command or click any queue to begin.",
            23,
            97,
            655,
            30,
            17,
            SOFT,
        )
        right = panel(self, 804, 84, 448, 540, "#142944", 22)
        label(right, "Agent trace", 25, 21, 315, 44, 27, WHITE, True)
        self.state = label(right, "READY", 215, 26, 207, 32, 14, MINT, True, True)
        self.bars = [panel(right, 27 + i * 9, 101, 5, 5, MINT, 2) for i in range(44)]
        self.levels = [0] * 44
        self.transcript = label(
            right, "Waiting for speech", 26, 138, 400, 70, 22, WHITE, True
        )
        self.transcript.setWordWrap(True)
        self.result = label(right, "No action yet", 27, 212, 398, 36, 17, MINT, True)
        panel(right, 26, 266, 395, 1, "#36516d", 0)
        label(right, "END OF SPEECH TO CLICK", 27, 284, 390, 27, 13, "#a5b7cf", True)
        self.timing = label(right, "—", 25, 310, 391, 65, 43, WHITE, True)
        self.route = label(
            right, "Waiting for a complete command", 27, 375, 400, 32, 16, "#b5c8e1"
        )
        panel(right, 26, 423, 395, 1, "#36516d", 0)
        self.stats = []
        for i, key in enumerate(["FRAMES", "OCR RUNS", "CLICKS"]):
            x = 27 + i * 137
            label(right, key, x, 439, 130, 30, 13, "#a5b7cf", True)
            self.stats.append(label(right, "0", x, 469, 122, 47, 27, WHITE, True))
        self.chapter = label(self, "", 34, 640, 1220, 31, 19, MINT, True)
        self.note = label(self, "", 34, 673, 1220, 32, 17, "#c2cfe2")
        self.select("")

    def layout_buttons(self):
        for word, b in zip(LABELS, self.buttons):
            i = self.order.index(word)
            b.setGeometry(9 + 240 * (i % 3), 7 + 113 * (i // 3), 222, 99)

    def shift(self):
        self.order = self.order[1:] + self.order[:1]
        self.layout_buttons()

    def select(self, word):
        # The fixture score must reflect only actual agent-generated input.
        if word and self.replay and not self._dispatching:
            return
        self.actual = word
        if word:
            self.history.append(word)
            self.click_count += 1
            self.meta.setText(
                f"{word.upper()}     /     TICKET  #{4201 + LABELS.index(word)}"
            )
            self.title.setText(TICKETS[word][0])
            self.detail.setText(TICKETS[word][1])
        for item, b in zip(LABELS, self.buttons):
            bg, edge = ("#ecfff9", "#42c99b") if word == item else ("white", "#ced9e6")
            b.setStyleSheet(
                'QPushButton {font: 600 25px "Inter"; color:#102440;'
                f"background:{bg}; border:2px solid {edge}; border-radius:15px;}}"
            )

    def meter(self, level):
        self.levels = self.levels[1:] + [min(50, 5 + int(level / 52))]
        for h, b in zip(self.levels, self.bars):
            b.setGeometry(b.x(), 103 - h // 2, 5, h)

    def grab_frame(self):
        img = (
            self.grid.grab().toImage().convertToFormat(QImage.Format.Format_Grayscale8)
        )
        img = img.scaled(self.grid.size())
        return Frame(
            img.width(), img.height(), img.constBits().asstring(img.sizeInBytes())
        )

    def click(self, point):
        pos = QPoint(*point)
        child = self.grid.childAt(pos)
        if child is None:
            return False
        before = len(self.history)
        self._dispatching = True
        try:
            QTest.mouseClick(
                child, Qt.MouseButton.LeftButton, pos=child.mapFrom(self.grid, pos)
            )
        finally:
            self._dispatching = False
        return len(self.history) == before + 1
