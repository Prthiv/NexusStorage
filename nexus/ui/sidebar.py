"""Left rail: start a new conversation, see the real drives, jump to a tool."""
from __future__ import annotations

from PySide6.QtCore import (QEasingCurve, QPropertyAnimation, Qt, QTimer,
                            Signal)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

from .chat import Bar
from .theme import size_str


class DriveRow(QFrame):
    """One physical drive: letter, free space and an animated fullness bar."""

    picked = Signal(str)

    def __init__(self, drive: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("DriveRow")
        self.setCursor(Qt.PointingHandCursor)
        self.root = drive["root"]
        self.setToolTip(f"{drive['root']}  {size_str(drive['free'])} free of "
                        f"{size_str(drive['total'])}")

        col = QVBoxLayout(self)
        col.setContentsMargins(10, 8, 10, 9)
        col.setSpacing(7)

        line = QHBoxLayout()
        line.setSpacing(8)
        letter = QLabel(drive["root"][:2])
        letter.setObjectName("DriveLetter")
        meta = QLabel(f"{size_str(drive['free'])} free")
        meta.setObjectName("DriveMeta")
        line.addWidget(letter)
        line.addStretch(1)
        line.addWidget(meta)
        col.addLayout(line)

        self.bar = Bar(4)
        total = drive.get("total") or 0
        used = 1.0 - (drive["free"] / total if total else 0.0)
        QTimer.singleShot(200, lambda: self.bar.set_value(used))
        col.addWidget(self.bar)

    def mouseReleaseEvent(self, event) -> None:                # noqa: N802
        if event.button() == Qt.LeftButton:
            self.picked.emit(self.root)
        super().mouseReleaseEvent(event)


class Sidebar(QFrame):
    """Collapsible rail. Width is animated, content is built from real data."""

    WIDTH = 238

    new_chat = Signal()
    ask = Signal(str)
    scan_all = Signal()
    files = Signal()
    cleanup = Signal()
    settings = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setMinimumWidth(self.WIDTH)
        self.setMaximumWidth(self.WIDTH)
        self._open = True
        self._anim = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 16, 14, 14)
        outer.setSpacing(8)

        new = QPushButton("\u2726   New conversation")
        new.setObjectName("SidePrimary")
        new.setCursor(Qt.PointingHandCursor)
        new.setMinimumHeight(42)
        new.clicked.connect(self.new_chat.emit)
        outer.addWidget(new)
        outer.addSpacing(8)

        outer.addWidget(self._head("DRIVES"))
        self.drives_host = QWidget()
        self.drives = QVBoxLayout(self.drives_host)
        self.drives.setContentsMargins(0, 0, 0, 0)
        self.drives.setSpacing(4)
        outer.addWidget(self.drives_host)
        outer.addSpacing(8)

        outer.addWidget(self._head("TOOLS"))
        outer.addWidget(self._tool("\u25a4", "Where the space goes", self.ask.emit,
                                   "what is using my space"))
        outer.addWidget(self._tool("\u25c6", "Large files", self.files.emit))
        outer.addWidget(self._tool("\u2726", "Clean up junk", self.cleanup.emit))
        outer.addWidget(self._tool("\u25d0", "Scan all drives", self.scan_all.emit))
        outer.addStretch(1)

        outer.addWidget(self._tool("\u2699", "Settings", self.settings.emit))
        self.foot = QLabel("")
        self.foot.setObjectName("SideFoot")
        self.foot.setWordWrap(True)
        self.foot.setContentsMargins(9, 4, 6, 0)
        outer.addWidget(self.foot)
        self.set_index(None)

    # ------------------------------------------------------------------ build
    @staticmethod
    def _head(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("SideHead")
        return label

    @staticmethod
    def _tool(glyph: str, text: str, signal, payload: str | None = None) -> QPushButton:
        button = QPushButton(f"{glyph}   {text}")
        button.setObjectName("SideBtn")
        button.setCursor(Qt.PointingHandCursor)
        button.setMinimumHeight(34)
        if payload is None:
            button.clicked.connect(signal)
        else:
            button.clicked.connect(lambda: signal(payload))
        return button

    # ------------------------------------------------------------------- data
    def refresh_drives(self, drives: list[dict]) -> None:
        while self.drives.count():
            item = self.drives.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if not drives:
            empty = QLabel("No drives found")
            empty.setObjectName("DriveMeta")
            empty.setContentsMargins(10, 4, 10, 4)
            self.drives.addWidget(empty)
            return
        for drive in drives:
            row = DriveRow(drive)
            row.picked.connect(self._pick)
            self.drives.addWidget(row)

    def _pick(self, root: str) -> None:
        self.ask.emit(f"what's on {root[:2]}")

    def set_index(self, stats: tuple[int, int] | None) -> None:
        if not stats:
            self.foot.setText("Nothing indexed yet - just ask.")
            return
        files, allocated = stats
        self.foot.setText(f"{files:,} files indexed\n"
                          f"{size_str(allocated)} on disk")

    # ------------------------------------------------------------------ width
    def is_open(self) -> bool:
        return self._open

    def set_open(self, on: bool, animate: bool = True) -> None:
        on = bool(on)
        if on == self._open and not animate:
            return
        self._open = on
        target = self.WIDTH if on else 0
        if not animate:
            self.setMinimumWidth(target)
            self.setMaximumWidth(target)
            self.setVisible(on)
            return
        if on:
            self.setVisible(True)
        anim = QPropertyAnimation(self, b"maximumWidth", self)
        anim.setDuration(240)
        anim.setStartValue(self.maximumWidth())
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(
            lambda value: self.setMinimumWidth(int(value)))
        anim.finished.connect(lambda: None if on else self.setVisible(False))
        self._anim = anim
        anim.start()
