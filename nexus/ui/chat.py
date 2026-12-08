"""Chat surface: conversation stream, typing dots, composer and tool cards.

Everything here is drawn with QPainter where motion matters (bars, dots,
carer, glow, hero orb) so the app feels alive instead of looking like a
wireframe of rectangles.
"""
from __future__ import annotations

import math
import os
import time

from PySide6.QtCore import (QEasingCurve, QElapsedTimer, QEvent, QPointF,
                            QPropertyAnimation, QRectF, QSize, QTimer, Qt,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont,
                           QFontMetrics, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)
from PySide6.QtWidgets import (QApplication, QFrame, QGraphicsOpacityEffect,
                               QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit,
                               QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from .theme import (ACCENT, ACCENT_2, ACCENT_SOFT, DIM, MUTED, WARN,
                    size_str)


# ------------------------------------------------------------------ animation
def reveal(widget: QWidget, ms: int = 420, delay: int = 0) -> None:
    """Fade a new message in while it drifts up a little."""
    eff = QGraphicsOpacityEffect(widget)
    eff.setOpacity(0.0)
    widget.setGraphicsEffect(eff)

    anim = QPropertyAnimation(eff, b"opacity", widget)
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    widget._fade = anim                                      # noqa: SLF001

    def clear() -> None:
        # an attached effect renders grab() blank, so drop it once opaque
        widget.setGraphicsEffect(None)

    anim.finished.connect(clear)

    def start() -> None:
        # let the layout place the new widget before remembering where it lives
        try:
            parent = widget.parentWidget()
        except RuntimeError:
            return                                    # cleared before the delay fired
        lay = parent.layout() if parent is not None else None
        if lay is not None:
            lay.activate()
        base = widget.pos()

        slide = QVariantAnimation(widget)
        slide.setDuration(ms)
        slide.setStartValue(0.0)
        slide.setEndValue(1.0)
        slide.setEasingCurve(QEasingCurve.OutCubic)

        def step(value) -> None:
            widget.move(base.x(), base.y() + int(14 * (1.0 - float(value))))

        def finish() -> None:
            # another card may have arrived mid-flight: trust the layout again
            if lay is not None:
                lay.invalidate()
                lay.activate()
            widget.move(base)

        slide.valueChanged.connect(step)
        slide.finished.connect(finish)
        widget._slide = slide                                # noqa: SLF001
        anim.start()
        slide.start()

    QTimer.singleShot(delay, start)


def _rgba(color: str, alpha: float) -> str:
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"


def _secs(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds}s"
    return f"{seconds // 60}m {seconds % 60:02d}s"


def _short_path(path: str, width: int = 54) -> str:
    home = os.environ.get("USERPROFILE", "")
    if home and path.rstrip("\\").lower() == home.rstrip("\\").lower():
        return "~  (your profile)"
    text = path.replace(home, "~") if home and path.startswith(home) else path
    return text if len(text) <= width else "..." + text[-(width - 3):]


def _elide(text: str, width: int) -> str:
    return QFontMetrics(QFont("Segoe UI", 10)).elidedText(
        text, Qt.ElideMiddle, width)


def _wrapped(label: QLabel) -> QLabel:
    """Let layouts honour a wrapping label's real height instead of clipping it."""
    policy = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    policy.setHeightForWidth(True)
    label.setSizePolicy(policy)
    return label


# ------------------------------------------------------------------- painting
class Bar(QWidget):
    """A slim rounded bar that animates its fill, or sweeps when indeterminate."""

    def __init__(self, height: int = 6, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setMinimumWidth(60)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._value = 0.0
        self._indeterminate = False
        self._phase = 0.0
        self._anim = None
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------ api
    def set_value(self, value: float, animate: bool = True) -> None:
        value = max(0.0, min(1.0, float(value)))
        if not animate or not self.isVisible():
            self._value = value
            self.update()
            return
        anim = QVariantAnimation(self)
        anim.setDuration(850)
        anim.setStartValue(self._value)
        anim.setEndValue(value)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(self._set)
        self._anim = anim
        anim.start()

    def set_indeterminate(self, on: bool) -> None:
        self._indeterminate = bool(on)
        if on:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _set(self, value) -> None:
        self._value = float(value)
        self.update()

    def _tick(self) -> None:
        if not self.isVisible():
            return
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

    # --------------------------------------------------------------- drawing
    def paintEvent(self, _event) -> None:                     # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect())
        radius = r.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 16))
        p.drawRoundedRect(r, radius, radius)

        if self._indeterminate:
            span = max(90.0, r.width() * 0.34)
            x = -span + (r.width() + span * 2) * self._phase
            clip = QPainterPath()
            clip.addRoundedRect(r, radius, radius)
            p.save()
            p.setClipPath(clip)
            band = QRectF(x, 0, span, r.height())
            grad = QLinearGradient(band.left(), 0, band.right(), 0)
            start = QColor(ACCENT)
            start.setAlpha(0)
            mid = QColor(ACCENT_SOFT)
            end = QColor(ACCENT_2)
            end.setAlpha(0)
            grad.setColorAt(0.0, start)
            grad.setColorAt(0.5, mid)
            grad.setColorAt(1.0, end)
            p.setBrush(grad)
            p.drawRect(band)
            p.restore()
            return

        filled = max(0.0, min(1.0, self._value))
        if filled <= 0.0:
            return
        width = max(r.height(), r.width() * filled)
        grad = QLinearGradient(0, 0, r.width(), 0)
        grad.setColorAt(0.0, QColor(ACCENT))
        grad.setColorAt(1.0, QColor(ACCENT_2))
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(0, 0, width, r.height()), radius, radius)


class TypingDots(QWidget):
    """Three dots breathing while the model thinks."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(24)
        self.setMinimumWidth(52)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    def paintEvent(self, _event) -> None:                     # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        t = self._clock.elapsed() / 1000.0
        for i in range(3):
            wave = (math.sin(t * 3.4 - i * 0.55) + 1.0) / 2.0
            color = QColor(ACCENT_SOFT)
            color.setAlpha(int(70 + 165 * wave))
            p.setBrush(color)
            radius = 3.2 + 0.7 * wave
            p.drawEllipse(QPointF(8 + i * 14, self.height() / 2 - 2.2 * wave),
                          radius, radius)

    def stop(self) -> None:
        self._timer.stop()


class Orb(QWidget):
    """Slow, breathing brand orb for the empty state."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(104, 104)
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    def paintEvent(self, _event) -> None:                     # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        t = self._clock.elapsed() / 1000.0
        breathe = 0.75 + 0.25 * math.sin(t * 1.5)

        halo = QRadialGradient(QPointF(w / 2, h / 2), w * 0.5)
        glow = QColor(ACCENT)
        glow.setAlpha(int(58 * breathe))
        halo.setColorAt(0.0, glow)
        fade = QColor(ACCENT)
        fade.setAlpha(0)
        halo.setColorAt(0.55, glow.darker(300))
        halo.setColorAt(1.0, fade)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QRectF(0, 0, w, h))

        disc = QRectF(16, 16, w - 32, h - 32)
        base = QLinearGradient(0, 0, w, h)
        base.setColorAt(0.0, QColor(ACCENT))
        base.setColorAt(1.0, QColor(ACCENT_2))
        p.setBrush(base)
        p.drawEllipse(disc)

        sheen = QConicalGradient(QPointF(w / 2, h / 2), -(t * 38) % 360)
        white = QColor(255, 255, 255)
        white.setAlpha(46)
        clear = QColor(255, 255, 255, 0)
        sheen.setColorAt(0.0, clear)
        sheen.setColorAt(0.14, white)
        sheen.setColorAt(0.30, clear)
        sheen.setColorAt(0.62, white)
        sheen.setColorAt(0.78, clear)
        clip = QPainterPath()
        clip.addEllipse(disc)
        p.save()
        p.setClipPath(clip)
        p.setBrush(sheen)
        p.drawRect(disc)
        p.restore()

        p.setPen(QColor(9, 9, 15))
        p.setFont(QFont("Segoe UI", 19, QFont.Bold))
        p.drawText(disc, Qt.AlignCenter, "N")


class Avatar(QLabel):
    def __init__(self, letter: str = "N", size: int = 26, parent=None):
        super().__init__(letter, parent)
        self.setObjectName("Avatar")
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignCenter)
        self.setFont(QFont("Segoe UI", 9, QFont.Bold))


# --------------------------------------------------------------------- bubble
class Bubble(QFrame):
    """Assistant replies are plain text with an avatar; user turns are pills."""

    def __init__(self, text: str = "", role: str = "assistant", parent=None):
        super().__init__(parent)
        self.role = role
        self._text = text
        self._streaming = False
        self._blink = True
        self._typing: TypingDots | None = None
        self._copy_anim = None
        self.setObjectName("MsgUser" if role == "user" else "MsgAi")

        self.body = QLabel()
        self.body.setTextFormat(Qt.PlainText)
        self.body.setWordWrap(True)
        self.body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.body.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        body_policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        body_policy.setHeightForWidth(True)
        self.body.setSizePolicy(body_policy)

        if role == "user":
            self.setObjectName("MsgUser")
            self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
            self.setMaximumWidth(640)
            self.body.setObjectName("MsgUserText")
            self.body.setFont(QFont("Segoe UI", 11))
            # a wrapping label guesses a tiny width; keep short turns on one line
            advance = QFontMetrics(self.body.font()).horizontalAdvance(text)
            self.setMinimumWidth(min(640, max(90, advance + 42)))
            lay = QVBoxLayout(self)
            lay.setContentsMargins(17, 11, 17, 12)
            lay.setSpacing(0)
            lay.addWidget(self.body)
        else:
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            self.setMaximumWidth(800)
            self.body.setObjectName("MsgText")
            row = QHBoxLayout(self)
            row.setContentsMargins(0, 2, 0, 2)
            row.setSpacing(12)
            row.addWidget(Avatar("N"), 0, Qt.AlignTop)
            self._col = QVBoxLayout()
            self._col.setContentsMargins(0, 0, 0, 0)
            self._col.setSpacing(3)
            self._col.setAlignment(Qt.AlignTop)
            self._col.addWidget(self.body)
            self.copy = QPushButton("Copy")
            self.copy.setObjectName("Copy")
            self.copy.setCursor(Qt.PointingHandCursor)
            self.copy.setToolTip("Copy this reply")
            self.copy.clicked.connect(self._copy)
            # hidden until the reply is hovered, so nothing competes with the words
            self._copy_eff = QGraphicsOpacityEffect(self.copy)
            self._copy_eff.setOpacity(0.0)
            self.copy.setGraphicsEffect(self._copy_eff)
            self._col.addWidget(self.copy, 0, Qt.AlignLeft)
            row.addLayout(self._col, 1)

        self._caret_timer = QTimer(self)
        self._caret_timer.setInterval(530)
        self._caret_timer.timeout.connect(self._tick_caret)
        self._render()

    # ------------------------------------------------------------------ text
    def _render(self) -> None:
        caret = " ▍" if (self._streaming and self._blink) else ""
        self.body.setText(self._text + caret)

    def set_text(self, text: str) -> None:
        self._text = text
        self._render()

    def text(self) -> str:
        return self._text

    def set_streaming(self, on: bool) -> None:
        self._streaming = bool(on)
        if on:
            self._caret_timer.start()
        else:
            self._caret_timer.stop()
            self._blink = True
        self._render()

    def _tick_caret(self) -> None:
        self._blink = not self._blink
        self._render()

    # --------------------------------------------------------------- typing
    def add_typing(self) -> TypingDots:
        self.body.setVisible(False)
        self._typing = TypingDots()
        self._col.insertWidget(0, self._typing)
        return self._typing

    def clear_typing(self) -> None:
        if self._typing is not None:
            self._typing.stop()
            self._typing.setParent(None)
            self._typing.deleteLater()
            self._typing = None
        self.body.setVisible(True)

    # ---------------------------------------------------------------- chrome
    def _fade_copy(self, on: bool) -> None:
        if not hasattr(self, "_copy_eff"):
            return
        anim = QPropertyAnimation(self._copy_eff, b"opacity", self)
        anim.setDuration(170 if on else 240)
        anim.setStartValue(self._copy_eff.opacity())
        anim.setEndValue(1.0 if on else 0.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        self._copy_anim = anim
        anim.start()

    def enterEvent(self, event) -> None:                       # noqa: N802
        self._fade_copy(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:                       # noqa: N802
        self._fade_copy(False)
        super().leaveEvent(event)

    def _copy(self) -> None:
        QApplication.clipboard().setText(self._text)
        self.copy.setText("Copied")
        QTimer.singleShot(1200, self._reset_copy)

    def _reset_copy(self) -> None:
        try:
            self.copy.setText("Copy")
        except RuntimeError:
            pass


# ---------------------------------------------------------------- tool cards
class ToolCard(QFrame):
    def __init__(self, glyph: str, title: str, subtitle: str = "",
                 tint: str = ACCENT, parent=None):
        super().__init__(parent)
        self.setObjectName("ToolCard")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(11)
        icon = QLabel(glyph)
        icon.setObjectName("Glyph")
        icon.setFixedSize(30, 30)
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet("background: %s; border-radius: 9px; color: %s;"
                           % (_rgba(tint, 0.13), tint))
        head.addWidget(icon, 0, Qt.AlignTop)

        words = QVBoxLayout()
        words.setSpacing(2)
        self.title = QLabel(title)
        self.title.setObjectName("CardTitle")
        self.subtitle = QLabel(subtitle)
        self.subtitle.setObjectName("CardSub")
        self.subtitle.setWordWrap(True)
        _wrapped(self.subtitle)
        words.addWidget(self.title)
        if subtitle:
            words.addWidget(self.subtitle)
        head.addLayout(words, 1)
        outer.addLayout(head)

        self.content = QVBoxLayout()
        self.content.setContentsMargins(0, 0, 0, 0)
        self.content.setSpacing(11)
        outer.addLayout(self.content)

        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        self.actions.addStretch(1)
        outer.addLayout(self.actions)

        self.set_title = self.title.setText

    def divider(self) -> None:
        line = QFrame()
        line.setObjectName("Hairline")
        line.setFixedHeight(1)
        self.content.addWidget(line)

    def add_row(self, name: str, value: str, note: str = "") -> None:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(2)
        top = QLabel(name)
        top.setObjectName("Key")
        left.addWidget(top)
        if note:
            low = QLabel(note)
            low.setObjectName("Small")
            low.setWordWrap(True)
            _wrapped(low)
            left.addWidget(low)
        h.addLayout(left, 1)
        right = QLabel(value)
        right.setObjectName("Key")
        right.setAlignment(Qt.AlignRight | Qt.AlignTop)
        h.addWidget(right)
        self.content.addWidget(row)


class FolderBarsCard(ToolCard):
    """Where the bytes live - one animated bar per folder, in conversation."""

    def __init__(self, buckets: list[dict], total: int, parent=None):
        super().__init__("▤", "Where the space goes",
                         f"{size_str(total)} indexed across {len(buckets)} folders",
                         ACCENT)
        top = buckets[:7]
        peak = max((b["a"] for b in top), default=1) or 1
        for i, bucket in enumerate(top):
            row = QWidget()
            col = QVBoxLayout(row)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(6)
            line = QHBoxLayout()
            line.setSpacing(10)
            name = QLabel(_elide(_short_path(bucket["bucket"]), 320))
            name.setObjectName("RowName")
            name.setToolTip(bucket["bucket"])
            pct = bucket["a"] / total * 100 if total else 0.0
            value = QLabel(f"{size_str(bucket['a'])}   {pct:.0f}%")
            value.setObjectName("Small")
            line.addWidget(name, 1)
            line.addWidget(value)
            bar = Bar(5)
            share = bucket["a"] / peak

            def fill(b=bar, v=share) -> None:
                try:
                    b.set_value(v)
                except RuntimeError:
                    pass                              # card went away first

            QTimer.singleShot(140 + i * 55, fill)
            col.addLayout(line)
            col.addWidget(bar)
            self.content.addWidget(row)


class FilesCard(ToolCard):
    show_all = Signal()

    def __init__(self, files: list[dict], floor_mb: int = 500, parent=None):
        biggest = files[0]["alloc"] if files else 0
        super().__init__(
            "◆", "The big ones",
            f"{len(files)} files over {floor_mb} MB"
            + (f" - largest is {size_str(biggest)}" if files else ""),
            WARN)
        for index, f in enumerate(files[:6]):
            if index:
                self.divider()
            self.add_row(_elide(f["name"], 340), size_str(f["alloc"]),
                         _short_path(f["path"], 74))
        if len(files) > 6:
            more = QLabel(f"+ {len(files) - 6} more files")
            more.setObjectName("Small")
            self.content.addWidget(more)
        btn = QPushButton("Open full file list")
        btn.setObjectName("Ghost")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self.show_all.emit)
        self.actions.addWidget(btn)


class Check(QWidget):
    """A checkbox with a real tick, drawn by hand so it matches the theme."""

    toggled = Signal(bool)

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._checked = False
        self._hover = False
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(30)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(27, 0, 0, 0)
        lay.setSpacing(0)
        self.label = QLabel(text)
        self.label.setObjectName("CheckLabel")
        lay.addWidget(self.label, 1)

    # ------------------------------------------------------------------ api
    def isChecked(self) -> bool:                               # noqa: N802
        return self._checked

    def setChecked(self, on: bool) -> None:                    # noqa: N802
        on = bool(on)
        if on == self._checked:
            return
        self._checked = on
        self.update()
        if not self.signalsBlocked():
            self.toggled.emit(on)

    # --------------------------------------------------------------- events
    def enterEvent(self, event) -> None:                       # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:                       # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:                # noqa: N802
        if event.button() == Qt.LeftButton:
            self.setChecked(not self._checked)
        super().mouseReleaseEvent(event)

    # -------------------------------------------------------------- drawing
    def paintEvent(self, _event) -> None:                      # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        size = 17.0
        box = QRectF(0.5, (self.height() - size) / 2, size, size)

        if self._checked:
            grad = QLinearGradient(box.topLeft(), box.bottomRight())
            grad.setColorAt(0.0, QColor(ACCENT))
            grad.setColorAt(1.0, QColor("#a07dff"))
            p.setPen(Qt.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(box, 5, 5)
            pen = QPen(QColor("#0a0a10"), 2.0)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            tick = QPainterPath(QPointF(box.left() + 4.4, box.center().y() + 0.4))
            tick.lineTo(box.left() + 7.4, box.bottom() - 4.4)
            tick.lineTo(box.right() - 3.8, box.top() + 4.6)
            p.drawPath(tick)
            return

        p.setPen(QPen(QColor(ACCENT) if self._hover
                      else QColor(255, 255, 255, 58), 1.3))
        p.setBrush(QColor(255, 255, 255, 8))
        p.drawRoundedRect(box, 5, 5)


class CleanupCard(ToolCard):
    """Checkbox plan: measure, select, confirm, then delete."""

    clean = Signal(list)

    def __init__(self, parent=None):
        super().__init__("✦", "Cleanup plan",
                         "Measured on disk. Nothing is deleted until you confirm.",
                         ACCENT_2)
        self.rows_host = QWidget()
        self.rows = QVBoxLayout(self.rows_host)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(11)
        self.content.addWidget(self.rows_host)

        self.bar = Bar(5)
        self.bar.setVisible(False)
        self.content.addWidget(self.bar)

        self.status = QLabel("")
        self.status.setObjectName("Small")
        self.status.setWordWrap(True)
        _wrapped(self.status)
        self.content.addWidget(self.status)

        self.btn_safe = QPushButton("Select safe only")
        self.btn_safe.setCursor(Qt.PointingHandCursor)
        self.btn_safe.clicked.connect(self._select_safe)
        self.btn_safe.setVisible(False)
        self.btn_clean = QPushButton("Free up")
        self.btn_clean.setObjectName("Primary")
        self.btn_clean.setCursor(Qt.PointingHandCursor)
        self.btn_clean.setEnabled(False)
        self.btn_clean.clicked.connect(self._emit_clean)
        self.actions.addWidget(self.btn_safe)
        self.actions.addWidget(self.btn_clean)

        self._boxes: dict[str, tuple[Check, object]] = {}
        self.rows_ready = False

    # ------------------------------------------------------------------ build
    def measuring(self, done: int, total: int, name: str) -> None:
        self.bar.setVisible(True)
        self.bar.set_indeterminate(False)
        self.bar.set_value(done / max(1, total), animate=False)
        self.status.setText(f"Measuring {name} ...")

    def set_items(self, items, preselected: list[str] | None = None) -> None:
        while self.rows.count():
            child = self.rows.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._boxes.clear()
        usable = sorted([i for i in items
                         if i.size > 0 and i.safety in ("safe", "review")],
                        key=lambda i: i.size, reverse=True)
        picked = set(preselected or [])
        for item in usable[:12]:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(10)
            box = Check(f"{item.title}")
            box.setChecked(item.key in picked)
            box.toggled.connect(self._update_total)
            tag = QLabel({"safe": "SAFE", "review": "REVIEW"}.get(item.safety, ""))
            tag.setObjectName("TagSafe" if item.safety == "safe" else "TagReview")
            size = QLabel(size_str(item.size))
            size.setObjectName("Small")
            size.setFixedWidth(76)
            size.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            h.addWidget(box, 1)
            h.addWidget(tag)
            h.addWidget(size)
            self.rows.addWidget(row)
            self._boxes[item.key] = (box, item)
        if len(usable) > 12:
            self.status.setText(f"+ {len(usable) - 12} smaller categories not shown.")
        else:
            self.status.setText("")
        self.bar.setVisible(False)
        self.btn_safe.setVisible(True)
        self.rows_ready = True
        self._update_total()

    def _select_safe(self) -> None:
        for box, item in self._boxes.values():
            box.blockSignals(True)
            box.setChecked(item.safety == "safe")
            box.blockSignals(False)
        self._update_total()

    def _update_total(self) -> None:
        total = sum(i.size for box, i in self._boxes.values() if box.isChecked())
        count = sum(1 for box, _ in self._boxes.values() if box.isChecked())
        self.btn_clean.setEnabled(count > 0)
        self.btn_clean.setText(f"Free up {size_str(total)}" if count else "Free up")

    def selected_keys(self) -> list[str]:
        return [i.key for box, i in self._boxes.values() if box.isChecked()]

    def _emit_clean(self) -> None:
        keys = self.selected_keys()
        if keys:
            self.clean.emit(keys)

    def busy(self, text: str) -> None:
        self.btn_clean.setEnabled(False)
        self.btn_safe.setEnabled(False)
        self.bar.setVisible(True)
        self.bar.set_indeterminate(True)
        self.status.setText(text)

    def set_result(self, text: str) -> None:
        self.bar.set_indeterminate(False)
        self.bar.setVisible(False)
        self.btn_clean.setEnabled(False)
        self.btn_safe.setEnabled(False)
        self.status.setText(text)


class ScanCard(ToolCard):
    cancel = Signal()

    def __init__(self, root: str, parent=None):
        super().__init__("◐", f"Scanning {_short_path(root, 40)}",
                         "Reading real on-disk sizes, file by file", ACCENT)
        self.bar = Bar(6)
        self.bar.set_indeterminate(True)
        self.content.addWidget(self.bar)
        self.line = QLabel("Starting ...")
        self.line.setObjectName("Small")
        self.line.setWordWrap(True)
        _wrapped(self.line)
        self.content.addWidget(self.line)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setObjectName("Ghost")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.cancel.emit)
        self.actions.addWidget(self.btn_cancel)
        self.started = time.time()

    def set_progress(self, files: int, total: int, path: str) -> None:
        self.line.setText(f"{files:,} files   ·   {size_str(total)}   ·   "
                          f"{_short_path(path, 46)}")

    def finish(self, files: int, allocated: int) -> None:
        self.bar.set_indeterminate(False)
        self.bar.setVisible(False)
        self.btn_cancel.setVisible(False)
        self.title.setText("✓  Scan complete")
        self.subtitle.setText(
            f"{files:,} files  ·  {size_str(allocated)} on disk  ·  "
            f"took {_secs(time.time() - self.started)}")
        self.line.setVisible(False)

    def fail(self, message: str) -> None:
        self.bar.set_indeterminate(False)
        self.bar.setVisible(False)
        self.btn_cancel.setVisible(False)
        self.title.setText("!  Scan failed")
        self.subtitle.setText(message.splitlines()[-1] if message else "Unknown error")


# ------------------------------------------------------------- suggestions
class Chip(QFrame):
    """A suggestion card: title, hint, and a soft accent hover."""

    clicked = Signal()

    def __init__(self, title: str, hint: str, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(64)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._hover = 0.0
        self._anim = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(17, 12, 17, 12)
        lay.setSpacing(2)
        head = QLabel(title)
        head.setObjectName("ChipTitle")
        sub = QLabel(hint)
        sub.setObjectName("ChipHint")
        lay.addWidget(head)
        lay.addWidget(sub)
        lay.addStretch(1)

    def paintEvent(self, _event) -> None:                     # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bg = QColor(255, 255, 255, 10 + int(9 * self._hover))
        border = QColor(ACCENT)
        border.setAlpha(int(38 + 130 * self._hover))
        p.setBrush(bg)
        p.setPen(QPen(border, 1.0))
        p.drawRoundedRect(r, 14, 14)

    def _animate(self, target: float) -> None:
        anim = QVariantAnimation(self)
        anim.setDuration(170)
        anim.setStartValue(self._hover)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(self._step)
        self._anim = anim
        anim.start()

    def _step(self, value) -> None:
        self._hover = float(value)
        self.update()

    def enterEvent(self, event) -> None:                      # noqa: N802
        self._animate(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:                      # noqa: N802
        self._animate(0.0)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:               # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class SuggestionChips(QWidget):
    """Four one-tap prompts, the start of a conversation."""

    ask = Signal(str)

    def __init__(self, prompts: list[tuple[str, str, str]] | None = None,
                 columns: int = 2, parent=None):
        super().__init__(parent)
        prompts = prompts or [
            ("What's using my space?", "See the heaviest folders",
             "what is using my space"),
            ("Find large files", "Everything over 500 MB", "largest files"),
            ("Clean temp files", "Measured junk, safe only", "clean temp"),
            ("Scan my disk", "Fresh index of C:", "scan my disk"),
        ]
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        for i, (title, hint, prompt) in enumerate(prompts):
            chip = Chip(title, hint)
            chip.clicked.connect(lambda p=prompt: self.ask.emit(p))
            grid.addWidget(chip, i // columns, i % columns)


class EmptyState(QWidget):
    ask = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 16, 0, 6)
        lay.setSpacing(0)

        orb = Orb()
        lay.addWidget(orb, 0, Qt.AlignHCenter)
        lay.addSpacing(22)

        hero = QLabel("What's taking up your space?")
        hero.setObjectName("Hero")
        hero.setAlignment(Qt.AlignCenter)
        lay.addWidget(hero)
        lay.addSpacing(10)

        sub = QLabel("Ask me anything. I'll scan the real numbers, show you where\n"
                     "they go, and clean up only what you approve.")
        sub.setObjectName("HeroSub")
        sub.setAlignment(Qt.AlignCenter)
        lay.addWidget(sub)
        lay.addWidget(sub, 0, Qt.AlignHCenter)
        lay.addSpacing(28)

        chips = SuggestionChips()
        chips.setMinimumWidth(620)
        chips.setMaximumWidth(690)
        chips.ask.connect(self.ask.emit)
        lay.addWidget(chips, 0, Qt.AlignHCenter)

        for i, widget in enumerate((orb, hero, sub, chips)):
            reveal(widget, 520, 80 * i)


# ----------------------------------------------------------------- composer
class Input(QPlainTextEdit):
    submitted = Signal()

    def keyPressEvent(self, event):                           # noqa: N802
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not (
                event.modifiers() & Qt.ShiftModifier):
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class SendButton(QPushButton):
    """Painted send control: gradient disc, crisp arrow, dots while busy."""

    def __init__(self, parent=None):
        super().__init__("", parent)
        self.setObjectName("Send")
        self.setFixedSize(40, 40)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Send  (Enter)")
        self._hover = 0.0
        self._busy = False
        self._anim = None

    def set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        self.setEnabled(not busy)
        self.update()

    def enterEvent(self, event) -> None:                       # noqa: N802
        self._spring(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:                       # noqa: N802
        self._spring(0.0)
        super().leaveEvent(event)

    def _spring(self, target: float) -> None:
        anim = QVariantAnimation(self)
        anim.setDuration(200)
        anim.setStartValue(self._hover)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutBack if target > 0.5
                            else QEasingCurve.OutCubic)
        anim.valueChanged.connect(self._spring_step)
        self._anim = anim
        anim.start()

    def _spring_step(self, value) -> None:
        self._hover = float(value)
        self.update()

    def paintEvent(self, _event) -> None:                      # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if self.isEnabled() and self._hover > 0.02:
            halo = QColor(ACCENT)
            halo.setAlpha(int(48 * self._hover))
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QRectF(0, 0, self.width(), self.height()))
        inset = 2.4 * (1.0 - max(0.0, min(1.0, self._hover)))
        disc = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1).adjusted(
            inset, inset, -inset, -inset)
        p.setPen(Qt.NoPen)

        if not self.isEnabled():
            p.setBrush(QColor(255, 255, 255, 18))
            p.drawEllipse(disc)
            p.setBrush(QColor(150, 155, 168) if self._busy else QColor(110, 115, 131))
            for i in range(3):
                p.drawEllipse(QPointF(self.width() / 2 - 6 + i * 6,
                                      self.height() / 2), 1.7, 1.7)
            return

        grad = QLinearGradient(0, 0, self.width(), self.height())
        boost = 100 + int(18 * self._hover)
        first = QColor(ACCENT).lighter(boost)
        second = QColor("#a07dff").lighter(boost)
        grad.setColorAt(0.0, first)
        grad.setColorAt(1.0, second)
        p.setBrush(grad)
        p.drawEllipse(disc)

        pen = QPen(QColor("#0a0a10"), 2.0)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        cx, cy = self.width() / 2, self.height() / 2
        p.drawLine(QPointF(cx, cy + 5.5), QPointF(cx, cy - 5.0))
        p.drawLine(QPointF(cx - 4.6, cy - 0.4), QPointF(cx, cy - 5.0))
        p.drawLine(QPointF(cx + 4.6, cy - 0.4), QPointF(cx, cy - 5.0))


class Composer(QFrame):
    submitted = Signal(str)
    tools = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Composer")
        self.setMaximumWidth(840)
        self.setMinimumHeight(62)
        self._glow = 0.0
        self._busy = False
        self._busy_phase = 0.0
        self._phase = 0.0
        self._energy = 0.0
        self._anim = None
        self._set_anim = None

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 9, 12, 9)
        row.setSpacing(7)

        self.btn_tools = QPushButton("+")
        self.btn_tools.setObjectName("ComposerBtn")
        self.btn_tools.setFixedSize(38, 38)
        self.btn_tools.setToolTip("Tools: scan, files, cleanup")
        self.btn_tools.setCursor(Qt.PointingHandCursor)
        self.btn_tools.clicked.connect(self.tools.emit)
        row.addWidget(self.btn_tools, 0, Qt.AlignVCenter)

        self.input = Input()
        self.input.setObjectName("ComposerInput")
        self.input.setPlaceholderText("Ask about your disk, files or cleanup")
        self.input.setFrameShape(QFrame.NoFrame)
        self.input.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.input.setFixedHeight(36)
        self.input.textChanged.connect(self._grow)
        self.input.submitted.connect(self._send)
        self.input.installEventFilter(self)
        row.addWidget(self.input, 1)

        self.btn_send = SendButton()
        self.btn_send.clicked.connect(self._send)
        row.addWidget(self.btn_send, 0, Qt.AlignBottom)

        self._pulse = QTimer(self)
        self._pulse.setInterval(40)
        self._pulse.timeout.connect(self._pulse_tick)

        self._motion = QTimer(self)
        self._motion.setInterval(40)
        self._motion.timeout.connect(self._motion_tick)

    # ------------------------------------------------------------------ draw
    def paintEvent(self, _event) -> None:                     # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(5, 5, -5, -5)
        radius = 24.0

        if self._glow > 0.01:
            for step in (3, 2, 1):
                halo = QColor(ACCENT)
                halo.setAlpha(int((15 + 26 * self._energy) * self._glow / step))
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(halo, 2.0))
                grow = step * 1.7
                p.drawRoundedRect(r.adjusted(-grow, -grow, grow, grow),
                                  radius + grow, radius + grow)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(19, 19, 27))
        p.drawRoundedRect(r, radius, radius)

        border = QColor(255, 255, 255, 26)
        if self._glow > 0.01:
            border = QColor(ACCENT)
            border.setAlpha(int(60 + 120 * self._glow))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(border, 1.2))
        p.drawRoundedRect(r, radius, radius)

        # A slow comet of colour that only travels while you are in the composer.
        if self._glow > 0.02 or self._busy:
            spin = QConicalGradient(QPointF(r.center()), -(self._phase * 42) % 360)
            head = QColor(ACCENT)
            head.setAlpha(int((90 + 110 * self._glow) * (1.0 - 0.35 * self._energy)))
            tail = QColor(ACCENT_2)
            tail.setAlpha(int(55 + 85 * self._glow))
            gap = QColor(255, 255, 255, 0)
            spin.setColorAt(0.00, head)
            spin.setColorAt(0.18, gap)
            spin.setColorAt(0.48, tail)
            spin.setColorAt(0.72, gap)
            spin.setColorAt(1.00, head)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QBrush(spin), 1.7))
            p.drawRoundedRect(r, radius, radius)

    # ------------------------------------------------------------------ input
    def eventFilter(self, obj, event):                         # noqa: N802
        if obj is self.input:
            if event.type() == QEvent.FocusIn and not self._busy:
                self._start_motion()
                self._animate_glow(1.0)
            elif event.type() == QEvent.FocusOut and not self._busy:
                self._animate_glow(0.0)
        return super().eventFilter(obj, event)

    def _animate_glow(self, target: float) -> None:
        anim = QVariantAnimation(self)
        anim.setDuration(220)
        anim.setStartValue(self._glow)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(self._glow_step)
        self._anim = anim
        anim.start()

    def _glow_step(self, value) -> None:
        self._glow = float(value)
        self.update()

    def _pulse_tick(self) -> None:
        self._busy_phase += 0.09
        self._glow = 0.35 + 0.30 * (0.5 + 0.5 * math.sin(self._busy_phase))
        self.update()

    def _start_motion(self) -> None:
        if not self._motion.isActive():
            self._motion.start()

    def _motion_tick(self) -> None:
        self._phase += 0.05
        self._energy *= 0.90
        self.update()
        if (not self.isVisible() or (not self._busy
                                     and not self.input.hasFocus()
                                     and self._energy < 0.02)):
            self._motion.stop()

    def _charge(self) -> None:
        """A small burst of light for every key that lands."""
        self._energy = min(1.0, self._energy + 0.55)
        self._start_motion()

    def _grow(self) -> None:
        # QPlainTextDocumentLayout reports *visual* lines, not pixels
        lines = max(1.0, self.input.document().size().height())
        spacing = QFontMetrics(self.input.font()).lineSpacing()
        height = int(min(176, max(36, lines * spacing + 12)))
        if height != self.input.height():
            self.input.setFixedHeight(height)
        self._charge()

    def _send(self) -> None:
        text = self.input.toPlainText().strip()
        if not text:
            return
        self.input.clear()
        self.submitted.emit(text)

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.btn_send.set_busy(busy)
        if busy:
            self._busy_phase = 0.0
            self._pulse.start()
            self._start_motion()
        else:
            self._pulse.stop()
            self._glow = 1.0 if self.input.hasFocus() else 0.0
            self._energy = 0.5
            self._start_motion()
            self.update()

    def focus(self) -> None:
        self.input.setFocus()


# ------------------------------------------------------------ conversation
class ChatStream(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ChatArea")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        host = QWidget()
        host.setObjectName("ChatHost")
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addStretch(1)

        self.column = QWidget()
        self.column.setObjectName("ChatHost")
        self.column.setFixedWidth(860)
        self.column.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        row.addWidget(self.column, 0)
        row.addStretch(1)
        self.setWidget(host)

        self.vbox = QVBoxLayout(self.column)
        self.vbox.setContentsMargins(30, 26, 30, 22)
        self.vbox.setSpacing(24)
        self.vbox.addStretch(1)
        self._scroll_anim = None

        # Stay pinned to the newest message until the user scrolls up by hand.
        self._pin = True
        bar = self.verticalScrollBar()
        bar.rangeChanged.connect(self._stay_pinned)
        bar.sliderMoved.connect(self._user_scrolled)
        self.widget().installEventFilter(self)

    def resizeEvent(self, event) -> None:                      # noqa: N802
        super().resizeEvent(event)
        width = max(320, min(860, self.viewport().width() - 56))
        if self.column.width() != width:
            self.column.setFixedWidth(width)

    def eventFilter(self, obj, event):                         # noqa: N802
        if obj is self.widget() and event.type() == QEvent.Resize and self._pin:
            # the content grew: snap after Qt has updated the scroll range
            QTimer.singleShot(0, self._snap)
            QTimer.singleShot(60, self._snap)
        return super().eventFilter(obj, event)

    def _snap(self) -> None:
        if self._pin:
            bar = self.verticalScrollBar()
            bar.setValue(bar.maximum())

    def _stay_pinned(self, _minimum: int, maximum: int) -> None:
        self._snap()

    def _user_scrolled(self, value: int) -> None:
        self._pin = value >= self.verticalScrollBar().maximum() - 8

    def wheelEvent(self, event):                               # noqa: N802
        super().wheelEvent(event)
        bar = self.verticalScrollBar()
        QTimer.singleShot(0, lambda: self._user_scrolled(bar.value()))

    # ------------------------------------------------------------------ add
    def _add(self, widget: QWidget, animate: bool = True) -> None:
        self.vbox.insertWidget(self.vbox.count() - 1, widget)
        if animate:
            reveal(widget)
        self.to_bottom(animate)

    def add_widget(self, widget: QWidget) -> QWidget:
        self._add(widget)
        return widget

    def add_bubble(self, text: str, role: str) -> Bubble:
        bubble = Bubble(text, role)
        holder = QWidget()
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(0)
        if role == "user":
            line.addStretch(1)
            line.addWidget(bubble)
        else:
            line.addWidget(bubble, 1)
        self._add(holder)
        return bubble

    def add_card(self, card: QWidget) -> QWidget:
        holder = QWidget()
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(card, 1)
        self._add(holder)
        return card

    def clear(self) -> None:
        while self.vbox.count() > 1:
            item = self.vbox.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    # ------------------------------------------------------------- scrolling
    def to_bottom(self, smooth: bool = True) -> None:
        self._pin = True
        bar = self.verticalScrollBar()

        def jump() -> None:
            if not smooth:
                bar.setValue(bar.maximum())
                return
            anim = QPropertyAnimation(bar, b"value", self)
            anim.setDuration(260)
            anim.setStartValue(bar.value())
            anim.setEndValue(bar.maximum())
            anim.setEasingCurve(QEasingCurve.OutCubic)
            self._scroll_anim = anim
            anim.start()

        def settle() -> None:
            bar.setValue(bar.maximum())

        # the layout only knows its new height after it has been laid out once
        QTimer.singleShot(0, jump)
        QTimer.singleShot(120, settle)
        QTimer.singleShot(320, settle)
