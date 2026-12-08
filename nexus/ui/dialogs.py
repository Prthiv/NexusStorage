"""Modal surfaces: settings, the full file list, and the delete confirmation."""
from __future__ import annotations

import os
import subprocess

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .. import ai, plan
from .theme import size_str

MIN_CHOICES = [("50 MB", 50), ("100 MB", 100), ("500 MB", 500),
               ("1 GB", 1024), ("5 GB", 5120)]


def reveal(path: str) -> None:
    path = os.path.normpath(path)
    try:
        if os.path.isdir(path):
            subprocess.Popen(["explorer", path])
        else:
            subprocess.Popen(["explorer", "/select,", path])
    except Exception:                                          # noqa: BLE001
        pass


class SettingsDialog(QDialog):
    """Bring-your-own provider. The key never leaves this machine."""

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("Settings")
        self.resize(620, 460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 24, 26, 22)
        lay.setSpacing(16)

        head = QLabel("Provider")
        head.setObjectName("CardTitle")
        lay.addWidget(head)
        note = QLabel("Any OpenAI-compatible endpoint. The key is stored only in your "
                      "local database.")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        lay.addWidget(note)

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)
        self.provider = QComboBox()
        self.provider.addItems(list(ai.PRESETS.keys()))
        self.provider.currentTextChanged.connect(self._provider_changed)
        form.addRow("Preset", self.provider)
        self.base_url = QLineEdit()
        self.base_url.setPlaceholderText("https://api.example.com/v1")
        form.addRow("Base URL", self.base_url)
        key_row = QWidget()
        kr = QHBoxLayout(key_row)
        kr.setContentsMargins(0, 0, 0, 0)
        kr.setSpacing(8)
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText("paste today's key")
        kr.addWidget(self.api_key, 1)
        self.show_key = QCheckBox("show")
        self.show_key.toggled.connect(
            lambda on: self.api_key.setEchoMode(
                QLineEdit.Normal if on else QLineEdit.Password))
        kr.addWidget(self.show_key)
        form.addRow("API key", key_row)
        model_row = QWidget()
        mr = QHBoxLayout(model_row)
        mr.setContentsMargins(0, 0, 0, 0)
        mr.setSpacing(8)
        self.model = QComboBox()
        self.model.setEditable(True)
        mr.addWidget(self.model, 1)
        self.btn_fetch = QPushButton("Fetch models")
        self.btn_fetch.clicked.connect(self.fetch_models)
        mr.addWidget(self.btn_fetch)
        form.addRow("Model", model_row)
        self.temp = QLineEdit("0.2")
        self.temp.setMaximumWidth(90)
        form.addRow("Temperature", self.temp)
        lay.addLayout(form)

        buttons = QHBoxLayout()
        self.save_btn = QPushButton("Save")
        self.save_btn.setObjectName("Primary")
        self.save_btn.clicked.connect(self.save)
        buttons.addWidget(self.save_btn)
        test = QPushButton("Test connection")
        test.clicked.connect(self.test)
        buttons.addWidget(test)
        clear = QPushButton("Clear key")
        clear.clicked.connect(self._clear)
        buttons.addWidget(clear)
        buttons.addStretch(1)
        lay.addLayout(buttons)

        self.status = QLabel("")
        self.status.setObjectName("Small")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        lay.addStretch(1)

        foot = QHBoxLayout()
        open_data = QPushButton("Open data folder")
        open_data.clicked.connect(lambda: reveal(os.path.dirname(self.store.path)))
        foot.addWidget(open_data)
        foot.addStretch(1)
        close = QPushButton("Done")
        close.clicked.connect(self.accept)
        foot.addWidget(close)
        lay.addLayout(foot)

        self.load()

    # ------------------------------------------------------------------ data
    def load(self) -> None:
        cfg = ai.get_config(self.store)
        self.provider.setCurrentText(cfg.get("provider") or
                                     "Custom (OpenAI-compatible)")
        self.base_url.setText(cfg.get("base_url", ""))
        self.api_key.setText(cfg.get("api_key", ""))
        if cfg.get("model"):
            self.model.setCurrentText(cfg["model"])
        self.temp.setText(str(cfg.get("temperature", 0.2)))
        self.status.setText("Key saved." if cfg.get("api_key")
                            else "No API key saved yet.")

    def _provider_changed(self, name: str) -> None:
        preset = ai.PRESETS.get(name, "")
        if preset and not self.base_url.text().strip():
            self.base_url.setText(preset)

    def _current(self) -> dict:
        try:
            temp = float(self.temp.text() or 0.2)
        except ValueError:
            temp = 0.2
        return {
            "provider": self.provider.currentText(),
            "base_url": self.base_url.text().strip(),
            "api_key": self.api_key.text().strip(),
            "model": self.model.currentText().strip(),
            "temperature": temp,
        }

    def save(self) -> dict:
        cfg = self._current()
        ai.save_config(self.store, cfg)
        self.status.setText(f"Saved. {cfg['model'] or 'no model'} on "
                            f"{cfg['base_url'] or 'no endpoint'}")
        return cfg

    def _clear(self) -> None:
        self.api_key.clear()
        self.save()
        self.status.setText("Key cleared.")

    def fetch_models(self) -> None:
        self.status.setText("Fetching ...")
        self.btn_fetch.setEnabled(False)
        try:
            models = ai.list_models(self._current())
            self.model.clear()
            self.model.addItems(models)
            self.status.setText(f"{len(models)} models found. Pick one, then Save.")
        except Exception as exc:                               # noqa: BLE001
            self.status.setText(f"Could not fetch models: {exc}")
        finally:
            self.btn_fetch.setEnabled(True)

    def test(self) -> None:
        self.status.setText("Testing ...")
        ok, message = ai.test_connection(self._current())
        self.status.setText(("Works: " if ok else "Failed: ") + message)


class FilesDialog(QDialog):
    """Everything the scan found above the size floor, with delete."""

    def __init__(self, store, session: int | None, on_delete, parent=None):
        super().__init__(parent)
        self.store = store
        self.session = session
        self.on_delete = on_delete
        self.setWindowTitle("Large files")
        self.resize(1080, 680)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter by name or path ...")
        self.search.textChanged.connect(self.reload)
        bar.addWidget(self.search, 1)
        self.floor = QComboBox()
        for label, mb in MIN_CHOICES:
            self.floor.addItem(label, mb)
        self.floor.setCurrentIndex(2)
        self.floor.currentIndexChanged.connect(self.reload)
        bar.addWidget(self.floor)
        reveal_btn = QPushButton("Reveal")
        reveal_btn.clicked.connect(self._reveal)
        bar.addWidget(reveal_btn)
        self.del_btn = QPushButton("Delete selected")
        self.del_btn.setObjectName("Danger")
        self.del_btn.clicked.connect(self._delete)
        bar.addWidget(self.del_btn)
        lay.addLayout(bar)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Size", "File", "Modified", "Folder"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.horizontalHeader().setFixedHeight(34)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        head.setSectionResizeMode(1, QHeaderView.Stretch)
        head.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        head.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.cellDoubleClicked.connect(lambda *_: self._reveal())
        lay.addWidget(self.table, 1)

        self.foot = QLabel("")
        self.foot.setObjectName("Small")
        lay.addWidget(self.foot)

        self.rows: list[dict] = []
        self.reload()

    def reload(self) -> None:
        if not self.session:
            self.foot.setText("No scan yet.")
            return
        mb = self.floor.currentData() or 500
        self.rows = self.store.big_files(self.session, 600, int(mb) * 1024 * 1024,
                                         self.search.text().strip())
        self.table.setRowCount(len(self.rows))
        for i, f in enumerate(self.rows):
            size = QTableWidgetItem(size_str(f["alloc"]))
            self.table.setItem(i, 0, size)
            self.table.setItem(i, 1, QTableWidgetItem(f["name"]))
            self.table.setItem(i, 2, QTableWidgetItem(self._date(f["mtime"])))
            self.table.setItem(i, 3, QTableWidgetItem(os.path.dirname(f["path"])))
        total = sum(f["alloc"] for f in self.rows)
        self.foot.setText(f"{len(self.rows):,} files  ·  {size_str(total)} total")

    @staticmethod
    def _date(ts: float) -> str:
        try:
            return __import__("time").strftime("%Y-%m-%d", __import__("time").localtime(ts or 0))
        except Exception:                                      # noqa: BLE001
            return "-"

    def _selected(self) -> list[dict]:
        out = []
        for idx in self.table.selectionModel().selectedRows():
            if 0 <= idx.row() < len(self.rows):
                out.append(self.rows[idx.row()])
        return out

    def _reveal(self) -> None:
        picked = self._selected()
        if picked:
            reveal(picked[0]["path"])

    def _delete(self) -> None:
        picked = self._selected()
        if not picked:
            self.foot.setText("Select files first.")
            return
        actions = [plan.Action("file", f["path"], f["alloc"], f["name"])
                   for f in picked]
        self.on_delete(actions)
        self.reload()


class ConfirmDialog(QDialog):
    """Last gate before anything is deleted."""

    def __init__(self, actions, title: str = "Delete", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(780, 540)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        prev = plan.preview(actions)
        head = QLabel(
            f"<b>{size_str(prev['bytes'])}</b> will be permanently removed "
            f"({len(prev['entries'])} entries shown"
            + (", list truncated" if prev["truncated"] else "") + ").")
        head.setWordWrap(True)
        lay.addWidget(head)
        if prev["blocked"]:
            warn = QLabel(f"{prev['blocked']} protected path(s) will be skipped "
                          "automatically.")
            warn.setWordWrap(True)
            lay.addWidget(warn)

        view = QPlainTextEdit()
        view.setReadOnly(True)
        lines = [f"{size_str(size):>10}  {path}" for path, size in prev["entries"]]
        view.setPlainText("\n".join(lines) or "(nothing to do)")
        lay.addWidget(view, 1)

        self.ack = QCheckBox("I understand these files are permanently deleted")
        lay.addWidget(self.ack)
        box = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.ok = QPushButton(f"Delete {size_str(prev['bytes'])}")
        self.ok.setObjectName("Danger")
        self.ok.setEnabled(False)
        box.addButton(self.ok, QDialogButtonBox.AcceptRole)
        self.ack.toggled.connect(self.ok.setEnabled)
        self.ok.clicked.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)
