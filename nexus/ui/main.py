"""Nexus: a conversation about your disks, with tools that actually act."""
from __future__ import annotations

import math
import os
import re
import sys
import traceback

from PySide6.QtCore import (QEvent, QPointF, QRectF, QThread, QTimer, Qt,
                            Signal)
from PySide6.QtGui import (QColor, QFont, QIcon, QKeySequence, QPainter,
                           QPixmap, QRadialGradient, QShortcut)
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)

from .. import ai, junk, plan
from ..scan import scan
from ..store import LOG_PATH, Store
from .chat import (Bubble, ChatStream, CleanupCard, Composer, EmptyState,
                   FilesCard, FolderBarsCard, ScanCard, SuggestionChips)
from .dialogs import ConfirmDialog, FilesDialog, SettingsDialog
from .sidebar import Sidebar
from .theme import BG, QSS, size_str

APP_ROOT = os.environ.get("USERPROFILE", "C:\\Users")


def _friendly(path: str) -> str:
    home = os.environ.get("USERPROFILE", "")
    if home and path.rstrip("\\").lower() == home.rstrip("\\").lower():
        return "your profile"
    name = os.path.basename(path.rstrip("\\")) or path
    return f"\u201c{name}\u201d"


# ------------------------------------------------------------------- workers
class ScanWorker(QThread):
    # "qlonglong" for bytes: Qt's int is 32-bit and raises OverflowError past 2 GB.
    progress = Signal(int, "qlonglong", str)
    done = Signal(int)
    failed = Signal(str)

    def __init__(self, store: Store, roots: list[str]):
        super().__init__()
        self.store = store
        self.roots = roots
        self.cancelled = False

    def run(self) -> None:
        try:
            sid = scan(self.store, self.roots,
                       progress=lambda f, b, p: self.progress.emit(f, b, p),
                       cancel=lambda: self.cancelled)
            self.done.emit(sid)
        except Exception:                                      # noqa: BLE001
            self.failed.emit(traceback.format_exc(limit=4))

    def cancel(self) -> None:
        self.cancelled = True


class MeasureWorker(QThread):
    progress = Signal(int, int, str)
    done = Signal()

    def __init__(self, items):
        super().__init__()
        self.items = items

    def run(self) -> None:
        try:
            junk.measure_items(
                self.items,
                progress=lambda n, t, name: self.progress.emit(n, t, name))
        finally:
            self.done.emit()


class DeleteWorker(QThread):
    progress = Signal(int, int, str)
    done = Signal(dict)
    failed = Signal(str)

    def __init__(self, store: Store, actions):
        super().__init__()
        self.store = store
        self.actions = actions
        self.cancelled = False

    def run(self) -> None:
        try:
            result = plan.execute(self.actions, self.store,
                                  progress=lambda n, t, p: self.progress.emit(n, t, p),
                                  cancel=lambda: self.cancelled)
            self.done.emit(result)
        except Exception:                                      # noqa: BLE001
            self.failed.emit(traceback.format_exc(limit=4))

    def cancel(self) -> None:
        self.cancelled = True


class ChatWorker(QThread):
    token = Signal(str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, cfg: dict, messages: list[dict]):
        super().__init__()
        self.cfg = cfg
        self.messages = messages

    def run(self) -> None:
        try:
            text = ai.chat(self.cfg, self.messages, on_token=self.token.emit)
            self.done.emit(text)
        except Exception as exc:                               # noqa: BLE001
            self.failed.emit(str(exc))


# -------------------------------------------------------------- background
class Root(QWidget):
    """Deep backdrop with a slow drifting aura, so the window never sits still."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._base: QPixmap | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(70)
        self._timer.timeout.connect(self._drift)

    def showEvent(self, event) -> None:                        # noqa: N802
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:                        # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    def resizeEvent(self, event) -> None:                      # noqa: N802
        self._base = None
        super().resizeEvent(event)

    def _drift(self) -> None:
        if not self.isVisible() or self.window().isMinimized():
            return
        self._phase = (self._phase + 0.008) % (2 * math.pi)
        self.update()

    def _backdrop(self) -> QPixmap:
        """The still part of the scene, painted once per size."""
        dpr = self.devicePixelRatioF()
        w, h = max(1, self.width()), max(1, self.height())
        pix = QPixmap(int(w * dpr), int(h * dpr))
        pix.setDevicePixelRatio(dpr)
        p = QPainter(pix)
        p.scale(dpr, dpr)
        p.fillRect(QRectF(0, 0, w, h), QColor(BG))

        clear = QColor(108, 124, 255)
        clear.setAlpha(0)

        top = QRadialGradient(QPointF(w * 0.5, -h * 0.18), max(w, h) * 0.95)
        glow = QColor(108, 124, 255)
        glow.setAlpha(46)
        mid = QColor(108, 124, 255)
        mid.setAlpha(12)
        top.setColorAt(0.0, glow)
        top.setColorAt(0.45, mid)
        top.setColorAt(1.0, clear)
        p.fillRect(QRectF(0, 0, w, h), top)

        low = QRadialGradient(QPointF(w * 0.92, h * 1.06), max(w, h) * 0.62)
        teal = QColor(79, 227, 193)
        teal.setAlpha(24)
        low.setColorAt(0.0, teal)
        low.setColorAt(1.0, clear)
        p.fillRect(QRectF(0, 0, w, h), low)
        p.end()
        return pix

    def paintEvent(self, _event) -> None:                      # noqa: N802
        if self._base is None:
            self._base = self._backdrop()
        p = QPainter(self)
        p.drawPixmap(0, 0, self._base)
        w, h = self.width(), self.height()
        t = self._phase

        span = max(w, h) * 0.58
        cx = w * (0.5 + 0.18 * math.sin(t))
        cy = h * (0.10 + 0.18 * (0.5 + 0.5 * math.cos(t * 0.7)))
        aura = QRadialGradient(QPointF(cx, cy), span)
        head = QColor(108, 124, 255)
        head.setAlpha(30)
        fade = QColor(108, 124, 255)
        fade.setAlpha(0)
        aura.setColorAt(0.0, head)
        aura.setColorAt(0.55, QColor(108, 124, 255, 8))
        aura.setColorAt(1.0, fade)
        p.fillRect(QRectF(cx - span, cy - span, span * 2, span * 2), aura)

        span2 = max(w, h) * 0.32
        cx2 = w * (0.86 + 0.08 * math.cos(t * 1.2))
        cy2 = h * (0.92 + 0.05 * math.sin(t))
        aura2 = QRadialGradient(QPointF(cx2, cy2), span2)
        tail = QColor(79, 227, 193)
        tail.setAlpha(18)
        fade2 = QColor(79, 227, 193)
        fade2.setAlpha(0)
        aura2.setColorAt(0.0, tail)
        aura2.setColorAt(1.0, fade2)
        p.fillRect(QRectF(cx2 - span2, cy2 - span2, span2 * 2, span2 * 2), aura2)


# -------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.setWindowTitle("Nexus")
        self.resize(1280, 920)
        self.setMinimumSize(900, 620)
        icon_path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                                 "assets", "nexus.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.session_id: int | None = None
        self.junk_items: list[junk.JunkItem] = []
        self.history: list[dict[str, str]] = []
        self._scan_worker = None
        self._measure_worker = None
        self._delete_worker = None
        self._chat_worker = None
        self._bubble: Bubble | None = None
        self._answer = ""
        self._after_scan: str | None = None

        root = Root()
        root.setObjectName("Root")
        page = QVBoxLayout(root)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)

        page.addWidget(self._build_header())
        page.addWidget(self._build_body(), 1)
        self.setCentralWidget(root)

        QShortcut(QKeySequence("Ctrl+B"), self, activated=self.toggle_sidebar)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.new_chat)

        row = self.store.latest_session("done")
        if row:
            self.session_id = int(row["id"])
        self.reload_junk()
        self.refresh_status()
        self.show_welcome()
        self._fit_composer()

    # ---------------------------------------------------------------- chrome
    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(64)
        line = QHBoxLayout(header)
        line.setContentsMargins(16, 10, 18, 10)
        line.setSpacing(11)

        self.btn_side = QPushButton("\u2630")
        self.btn_side.setObjectName("IconBtn")
        self.btn_side.setFixedSize(34, 34)
        self.btn_side.setToolTip("Show or hide the sidebar  (Ctrl+B)")
        self.btn_side.setCursor(Qt.PointingHandCursor)
        self.btn_side.clicked.connect(self.toggle_sidebar)
        line.addWidget(self.btn_side)

        logo = QLabel("N")
        logo.setObjectName("Logo")
        logo.setFixedSize(30, 30)
        logo.setAlignment(Qt.AlignCenter)
        line.addWidget(logo)

        words = QVBoxLayout()
        words.setSpacing(0)
        brand = QLabel("Nexus")
        brand.setObjectName("Brand")
        tag = QLabel("storage copilot")
        tag.setObjectName("Tagline")
        words.addWidget(brand)
        words.addWidget(tag)
        line.addLayout(words)
        line.addStretch(1)

        self.pill = QLabel("")
        self.pill.setObjectName("StatusPill")
        line.addWidget(self.pill)

        settings = QPushButton("⚙")
        settings.setObjectName("IconBtn")
        settings.setFixedSize(34, 34)
        settings.setToolTip("Settings: provider, key, model")
        settings.setCursor(Qt.PointingHandCursor)
        settings.clicked.connect(self.open_settings)
        line.addWidget(settings)
        return header

    def _build_body(self) -> QWidget:
        body = QWidget()
        row = QHBoxLayout(body)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        self.sidebar = Sidebar()
        self.sidebar.new_chat.connect(self.new_chat)
        self.sidebar.ask.connect(self.handle)
        self.sidebar.scan_all.connect(
            lambda: self.run_scan([d["root"] for d in ai.drives()]))
        self.sidebar.files.connect(self.show_files_card)
        self.sidebar.cleanup.connect(lambda: self.run_cleanup())
        self.sidebar.settings.connect(self.open_settings)
        row.addWidget(self.sidebar)

        self.right_host = QWidget()
        self.right_host.installEventFilter(self)
        column = QVBoxLayout(self.right_host)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.stream = ChatStream()
        column.addWidget(self.stream, 1)
        column.addWidget(self._build_composer())
        row.addWidget(self.right_host, 1)
        return body

    def _build_composer(self) -> QWidget:
        holder = QWidget()
        outer = QVBoxLayout(holder)
        outer.setContentsMargins(30, 2, 30, 12)
        outer.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(0)
        self.composer = Composer()
        self.composer.submitted.connect(self.handle)
        self.composer.tools.connect(self.open_tools)
        row.addStretch(1)
        row.addWidget(self.composer, 0)
        row.addStretch(1)
        outer.addLayout(row)

        note = QLabel("Nexus reads real files. It asks before deleting anything.")
        note.setObjectName("Disclaimer")
        note.setAlignment(Qt.AlignCenter)
        outer.addWidget(note)
        return holder

    def resizeEvent(self, event) -> None:                       # noqa: N802
        super().resizeEvent(event)
        self._fit_composer()

    def eventFilter(self, obj, event):                         # noqa: N802
        # the chat area changes width whenever the sidebar animates
        if obj is getattr(self, "right_host", None) and event.type() == QEvent.Resize:
            self._fit_composer()
        return super().eventFilter(obj, event)

    def _fit_composer(self) -> None:
        """Keep the composer exactly as wide as the message column."""
        if not hasattr(self, "composer") or not hasattr(self, "right_host"):
            return
        avail = self.right_host.width()
        if avail < 240:
            return
        column = max(320, min(860, avail - 56))
        width = max(280, column - 60)
        if self.composer.width() != width:
            self.composer.setFixedWidth(width)

    def toggle_sidebar(self) -> None:
        if not hasattr(self, "sidebar"):
            return
        self.sidebar.set_open(not self.sidebar.is_open())

    def new_chat(self) -> None:
        self.history.clear()
        self.stream.clear()
        empty = EmptyState()
        empty.ask.connect(self.handle)
        self.stream.add_widget(empty)
        self.composer.focus()

    def reload_junk(self) -> None:
        try:
            self.junk_items = junk.all_items()
        except Exception:                                      # noqa: BLE001
            self.junk_items = []

    def refresh_status(self) -> None:
        try:
            found = ai.drives()
        except Exception:                                      # noqa: BLE001
            found = []
        if hasattr(self, "sidebar"):
            self.sidebar.refresh_drives(found)
            self._update_index_note()
        if not found:
            self.pill.setText("no drive info")
            self.pill.setToolTip("")
            return
        if len(found) <= 2:
            self.pill.setText("   ·   ".join(
                f"{d['root'][:2]} {size_str(d['free'])} free" for d in found))
        else:
            free = sum(d["free"] for d in found)
            self.pill.setText(f"{len(found)} drives  ·  {size_str(free)} free")
        self.pill.setToolTip("\n".join(
            f"{d['root']}  {size_str(d['free'])} free of {size_str(d['total'])}"
            for d in found))

    def _update_index_note(self) -> None:
        if not hasattr(self, "sidebar"):
            return
        if not self.session_id:
            self.sidebar.set_index(None)
            return
        try:
            stats = self.store.session_stats(self.session_id)
        except Exception:                                      # noqa: BLE001
            return
        self.sidebar.set_index((int(stats.get("files", 0)),
                                int(stats.get("allocated", 0))))

    # -------------------------------------------------------------- greeting
    def show_welcome(self) -> None:
        if not self.session_id:
            empty = EmptyState()
            empty.ask.connect(self.handle)
            self.stream.add_widget(empty)
            return
        stats = self.store.session_stats(self.session_id)
        parts = [f"Welcome back. Last scan indexed "
                 f"{stats.get('files', 0):,} files - "
                 f"{size_str(stats.get('allocated', 0))} on disk."]
        buckets = self.store.top_buckets(self.session_id, 1)
        if buckets:
            parts.append(f"Most of it sits in {_friendly(buckets[0]['bucket'])}: "
                         f"{size_str(buckets[0]['a'])}.")
        parts.append("Ask me anything about your space, or use + for tools.")
        self.stream.add_bubble("\n\n".join(parts), "assistant")
        chips = SuggestionChips()
        chips.ask.connect(self.handle)
        self.stream.add_widget(chips)

    def note(self, text: str) -> Bubble:
        return self.stream.add_bubble(text, "assistant")

    # ----------------------------------------------------------------- input
    def handle(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        self.stream.add_bubble(text, "user")
        self.history.append({"role": "user", "content": text})

        target = self.scan_target(text)
        if target:
            self.run_scan(target)
            return

        local = ai.local_answer(self.store, self.session_id, text, self.junk_items)
        if local:
            self.stream.add_bubble(local["text"], "assistant")
            self.history.append({"role": "assistant", "content": local["text"]})
            self._show_action(local.get("action") or {})
            return

        cfg = ai.get_config(self.store)
        if not (cfg.get("base_url") and cfg.get("model")):
            self.note("I can only answer the basics without a model. Try "
                      "\"what is using my space\", \"largest files\" or "
                      "\"clean temp\" - or add a provider and key in Settings.")
            return
        self.ask_model(cfg)

    def _show_action(self, action: dict) -> None:
        kind = action.get("type")
        if kind == "auto_scan":
            roots = [r for r in (action.get("roots") or []) if os.path.isdir(r)]
            if roots:
                self.run_scan(roots, then=action.get("resume"))
            else:
                self.note("I couldn't open that drive to read it.")
            return
        if kind == "folders" and self.session_id:
            buckets = self.store.top_buckets(self.session_id, 10)
            stats = self.store.session_stats(self.session_id)
            if buckets:
                self.stream.add_card(
                    FolderBarsCard(buckets, int(stats.get("allocated", 0))))
            return
        if kind == "bigfiles":
            self.show_files_card()
            return
        if kind == "cleanup":
            self.run_cleanup(action.get("keys") or None)
            return

    @staticmethod
    def scan_target(text: str) -> str | list[str] | None:
        t = text.lower().strip().rstrip("!?.")
        if t in ("scan", "scan my disk", "scan my drive", "scan disk", "scan pc",
                 "scan my pc", "scan all drives", "scan everything"):
            return [d["root"] for d in ai.drives()] or "C:\\"
        if t in ("scan c", "scan c:"):
            return "C:\\"
        if t in ("scan my users", "scan users", "scan c:\\users", "scan my profile"):
            return APP_ROOT
        drive = re.fullmatch(r"scan\s+(?:drive\s+)?([a-z])(?:\s+drive)?:?", t)
        if drive:
            root = f"{drive.group(1).upper()}:\\"
            return root if os.path.isdir(root) else None
        if t.startswith("scan ") and ("\\" in t or ":" in t):
            raw = text.strip()[5:].strip().strip('"')
            return raw if os.path.isdir(raw) else None
        return None

    # ------------------------------------------------------------------- ai
    def ask_model(self, cfg: dict) -> None:
        ctx = ai.build_context(self.store, self.session_id, self.junk_items)
        messages = [{"role": "system", "content": "Current disk snapshot:\n" + ctx}]
        messages += self.history[-8:]
        self.composer.set_busy(True)
        self._bubble = self.stream.add_bubble("", "assistant")
        self._bubble.body.setVisible(False)
        self._bubble.add_typing()
        self._bubble.set_streaming(True)
        self._answer = ""

        self._chat_worker = ChatWorker(cfg, messages)
        self._chat_worker.token.connect(self._on_token)
        self._chat_worker.done.connect(self._on_answer)
        self._chat_worker.failed.connect(self._on_chat_error)
        self._chat_worker.start()

    def _on_token(self, piece: str) -> None:
        if self._bubble is None:
            return
        if getattr(self._bubble, "_typing", None) is not None:
            self._bubble.clear_typing()
        self._answer += piece
        self._bubble.set_text(self._answer)
        self.stream.to_bottom(smooth=False)

    def _on_answer(self, text: str) -> None:
        self.composer.set_busy(False)
        if self._bubble is not None:
            self._bubble.clear_typing()
            self._bubble.set_streaming(False)
            self._bubble.set_text(text or "(empty reply)")
        self.history.append({"role": "assistant", "content": text})
        self._bubble = None

    def _on_chat_error(self, message: str) -> None:
        self.composer.set_busy(False)
        if self.history and self.history[-1]["role"] == "user":
            self.history.pop()
        if self._bubble is not None:
            self._bubble.clear_typing()
            self._bubble.set_streaming(False)
            self._bubble.set_text(f"Request failed: {message}")
        self._bubble = None

    # ------------------------------------------------------------------ scan
    def run_scan(self, roots: str | list[str], then: str | None = None) -> None:
        if self._scan_worker is not None and self._scan_worker.isRunning():
            if then:
                self._after_scan = then
            self.note("Hold on - the current scan is still running.")
            return
        if isinstance(roots, str):
            roots = [roots]
        roots = [r for r in roots if os.path.isdir(r)]
        if not roots:
            self.note("I couldn't open that path to read it.")
            return
        label = roots[0] if len(roots) == 1 else f"{len(roots)} drives"
        card = ScanCard(label)
        self.stream.add_card(card)
        worker = ScanWorker(self.store, roots)
        card.cancel.connect(worker.cancel)
        worker.progress.connect(card.set_progress)
        worker.done.connect(lambda sid: self._scan_done(sid, card))
        worker.failed.connect(card.fail)
        self._scan_worker = worker
        self._after_scan = then
        worker.start()

    def _scan_done(self, session: int, card: ScanCard) -> None:
        self.session_id = session
        stats = self.store.session_stats(session)
        card.finish(int(stats.get("files", 0)), int(stats.get("allocated", 0)))
        self.refresh_status()
        self._update_index_note()
        self.reload_junk()
        buckets = self.store.top_buckets(session, 10)
        if buckets:
            self.stream.add_card(FolderBarsCard(buckets,
                                                int(stats.get("allocated", 0))))
        self._scan_worker = None
        pending = self._after_scan
        self._after_scan = None
        if pending:
            self.resume(pending)

    def resume(self, question: str) -> None:
        """Answer again now that the drive really is indexed."""
        local = ai.local_answer(self.store, self.session_id, question, self.junk_items)
        if not local:
            return
        self.stream.add_bubble(local["text"], "assistant")
        self.history.append({"role": "assistant", "content": local["text"]})
        action = local.get("action") or {}
        if action.get("type") == "auto_scan":
            return
        self._show_action(action)

    # ----------------------------------------------------------- large files
    def show_files_card(self) -> None:
        if not self.session_id:
            self.note("I haven't indexed anything yet - starting that now.")
            self.run_scan([d["root"] for d in ai.drives()],
                          then="largest files")
            return
        rows = self.store.big_files(self.session_id, 200, 500 * 1024 * 1024)
        if not rows:
            self.note("Nothing over 500 MB in the last scan. That's a good sign.")
            return
        card = FilesCard(rows, 500)
        card.show_all.connect(self.open_files_dialog)
        self.stream.add_card(card)

    def open_files_dialog(self) -> None:
        dialog = FilesDialog(self.store, self.session_id, self._delete_actions, self)
        dialog.exec()

    # --------------------------------------------------------------- cleanup
    def run_cleanup(self, keys: list[str] | None = None) -> None:
        self.reload_junk()
        card = CleanupCard()
        card.clean.connect(lambda picked: self._clean_keys(picked, card))
        self.stream.add_card(card)

        pending = [i for i in self.junk_items
                   if not i.measured and i.kind not in ("command", "info")]
        if pending:
            card.measuring(0, len(pending), "junk")
            worker = MeasureWorker(self.junk_items)
            worker.progress.connect(card.measuring)
            worker.done.connect(lambda: self._measured(card, keys))
            self._measure_worker = worker
            worker.start()
        else:
            card.set_items(self.junk_items, keys)

    def _measured(self, card: CleanupCard, keys: list[str] | None) -> None:
        card.set_items(self.junk_items, keys)
        total = sum(i.size for i in self.junk_items
                    if i.safety == "safe" and i.size > 0)
        self.pill.setToolTip(f"Safe to clear right now: {size_str(total)}")
        self._measure_worker = None

    def _clean_keys(self, keys: list[str], card: CleanupCard) -> None:
        picked = [i for i in self.junk_items if i.key in keys]
        actions = plan.build_actions(picked)
        if not actions:
            card.set_result("Nothing in that selection can be removed.")
            return
        self._delete_actions(actions, card)

    # ----------------------------------------------------------------- delete
    def _delete_actions(self, actions, card: CleanupCard | None = None) -> None:
        if not actions:
            self.note("Nothing to delete.")
            return
        dialog = ConfirmDialog(actions, "Delete these?", self)
        if int(dialog.exec()) != int(QDialog.Accepted):
            if card is not None:
                card.set_result("Cancelled - nothing was deleted.")
            return
        if card is not None:
            card.busy("Deleting ...")
        worker = DeleteWorker(self.store, actions)
        worker.progress.connect(
            lambda n, t, p: card.busy(f"Deleting {n}/{t} ...") if card else None)
        worker.done.connect(lambda result: self._deleted(result, card))
        worker.failed.connect(lambda msg: self._delete_failed(msg, card))
        self._delete_worker = worker
        worker.start()

    def _deleted(self, result: dict, card: CleanupCard | None) -> None:
        freed = size_str(result.get("freed", 0))
        bits = [f"Freed {freed}", f"{result.get('deleted', 0)} items removed"]
        if result.get("errors"):
            bits.append(f"{result['errors']} failed")
        if result.get("skipped"):
            bits.append(f"{result['skipped']} protected")
        text = "  ·  ".join(bits)
        if card is not None:
            card.set_result(text)
        else:
            self.note(text)
        self.refresh_status()
        self.reload_junk()
        self._delete_worker = None

    def _delete_failed(self, message: str, card: CleanupCard | None) -> None:
        if card is not None:
            card.set_result("Delete failed - see the error dialog.")
        self._show_error("Delete failed", message)
        self._delete_worker = None

    # ----------------------------------------------------------------- chrome
    def open_tools(self) -> None:
        menu = QMenu(self)
        menu.addAction("Scan all drives",
                       lambda: self.run_scan([d["root"] for d in ai.drives()]))
        menu.addAction("Scan C: drive", lambda: self.run_scan("C:\\"))
        menu.addAction("Scan my user folder", lambda: self.run_scan(APP_ROOT))
        menu.addAction("Choose a folder ...", self.choose_folder)
        menu.addSeparator()
        menu.addAction("Find large files", self.show_files_card)
        menu.addAction("Clean up junk", lambda: self.run_cleanup())
        menu.addSeparator()
        menu.addAction("Settings", self.open_settings)
        button = self.composer.btn_tools
        menu.exec(button.mapToGlobal(button.rect().topLeft()))

    def choose_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Choose a folder to index")
        if chosen:
            self.run_scan(chosen)

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.store, self)
        dialog.exec()
        self.refresh_status()

    def _show_error(self, title: str, message: str) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle(title)
        box.setText(title)
        lines = [ln for ln in (message or "").strip().splitlines() if ln.strip()]
        box.setInformativeText((lines[-1] if lines else "No details were reported.")[:500])
        box.setDetailedText((message or "").strip())
        box.setMinimumWidth(560)
        box.exec()


def run() -> int:
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Nexus")
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    app.setFont(QFont("Segoe UI", 10))

    def _hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except Exception:                                      # noqa: BLE001
            pass
        box = QMessageBox()
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("Nexus error")
        box.setText("Something went wrong.")
        box.setDetailedText(text)
        box.setMinimumWidth(560)
        box.exec()

    sys.excepthook = _hook

    store = Store()
    win = MainWindow(store)
    win.show()
    win.composer.focus()
    return app.exec()
