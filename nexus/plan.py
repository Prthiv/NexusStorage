"""Plan building, dry-run preview and guarded execution."""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from typing import Callable, Iterable

from .junk import JunkItem
from .scan import allocated_size

# Paths that must never be deleted, even if a caller asks for them.
PROTECTED = [
    r"c:\windows",
    r"c:\windows\system32",
    r"c:\program files",
    r"c:\program files (x86)",
    r"c:\programdata",
    r"c:\users",
    r"c:\system volume information",
    r"c:\$recycle.bin",
    r"c:\recovery",
    r"c:\boot",
    r"c:\efi",
]
PROTECTED_NAMES = [
    "documents", "desktop", "pictures", "music", "videos", "onedrive",
    ".ssh", ".gnupg", ".git", "virtualbox vms", "windowsapps",
]


def _norm(p: str) -> str:
    return os.path.normpath(p).lower().replace("/", "\\")


def is_protected(path: str) -> bool:
    p = _norm(path)
    if len(p) <= 3:                      # "c:\" and friends
        return True
    if not p.startswith("c:\\"):
        pass
    for prot in PROTECTED:
        if p == prot:
            return True
        if prot.startswith(p + "\\"):    # deleting a parent of a protected dir
            return True
    base = os.path.basename(p)
    if base in PROTECTED_NAMES:
        return True
    if any(part in p for part in ("\\system volume information", "\\$recycle.bin")):
        return True
    if "\\.git" in p or "\\.ssh" in p:
        return True
    return False


@dataclass
class Action:
    op: str            # file | tree | command
    path: str
    size: int = 0
    label: str = ""
    command: str = ""

    def describe(self) -> str:
        if self.op == "command":
            return f"run: {self.command}"
        return self.path


def build_actions(items: Iterable[JunkItem]) -> list[Action]:
    actions: list[Action] = []
    for item in items:
        if item.kind == "command":
            actions.append(Action("command", "", item.size, item.title, item.command))
            continue
        if item.kind == "info":
            continue
        for path in item.paths:
            if not os.path.exists(path):
                continue
            if item.kind == "contents":
                actions.append(Action("contents", path, 0, item.title))
            elif item.kind == "tree":
                actions.append(Action("tree", path, item.size, item.title))
            else:
                actions.append(Action("file", path, item.size, item.title))
    return actions


def _iter_contents(path: str) -> list[str]:
    try:
        with os.scandir(path) as it:
            return [e.path for e in it]
    except (PermissionError, OSError):
        return []


def preview(actions: list[Action], limit: int = 400) -> dict:
    """Expand contents into concrete paths for a safe dry run."""
    entries: list[tuple[str, int]] = []
    total = 0
    blocked = 0
    for a in actions:
        if a.op == "command":
            entries.append(("$ " + a.command, 0))
            continue
        targets = _iter_contents(a.path) if a.op == "contents" else [a.path]
        for t in targets:
            if is_protected(t):
                blocked += 1
                continue
            size = _size_of(t)
            total += size
            if len(entries) < limit:
                entries.append((t, size))
    return {"entries": entries, "bytes": total, "blocked": blocked,
            "truncated": len(entries) >= limit}


def _size_of(path: str) -> int:
    try:
        if os.path.isfile(path):
            st = os.stat(path, follow_symlinks=False)
            return allocated_size(path, int(st.st_size))
    except OSError:
        return 0
    total = 0
    for dirpath, _dirs, files in os.walk(path):
        for fn in files:
            fp = os.path.join(dirpath, fn)
            try:
                st = os.stat(fp, follow_symlinks=False)
            except OSError:
                continue
            total += allocated_size(fp, int(st.st_size))
    return total


def execute(
    actions: list[Action],
    store,
    plan_id: int | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    cancel: Callable[[], bool] | None = None,
) -> dict:
    freed = 0
    deleted = 0
    errors = 0
    skipped = 0
    list(actions)

    total_actions = len(actions)
    for idx, a in enumerate(actions, 1):
        if cancel and cancel():
            break
        if a.op == "command":
            ok, err = _run_command(a.command)
            store.log_action(plan_id, "command", a.command, 0, ok, err)
            if progress:
                progress(idx, total_actions, a.command)
            continue

        targets = _iter_contents(a.path) if a.op == "contents" else [a.path]
        for t in targets:
            if cancel and cancel():
                break
            if is_protected(t):
                skipped += 1
                continue
            size = _size_of(t)
            ok, err = _delete(t)
            if ok:
                freed += size
                deleted += 1
                store.log_action(plan_id, "delete", t, size, True)
            else:
                errors += 1
                store.log_action(plan_id, "delete", t, size, False, err)
            if progress:
                progress(idx, total_actions, t)
    return {"freed": freed, "deleted": deleted, "errors": errors,
            "skipped": skipped, "finished": time.time()}


def _delete(path: str) -> tuple[bool, str]:
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=False)
        else:
            os.remove(path)
        return True, ""
    except Exception as exc:                                  # noqa: BLE001
        return False, str(exc)


def _run_command(command: str) -> tuple[bool, str]:
    try:
        proc = subprocess.run(command, shell=True, capture_output=True, text=True,
                              timeout=1800)
        ok = proc.returncode == 0
        return ok, (proc.stderr or proc.stdout or "").strip()[:800] if not ok else ""
    except Exception as exc:                                  # noqa: BLE001
        return False, str(exc)
