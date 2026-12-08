"""Filesystem indexer: one fast pass, allocated-vs-logical aware."""
from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes
from typing import Callable

from .store import Store

FILE_ATTRIBUTE_REPARSE_POINT = 0x400
LARGE_FILE = 8 * 1024 * 1024          # below this, allocated == size
BATCH = 4000

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_GetCompressedFileSizeW = _k32.GetCompressedFileSizeW
_GetCompressedFileSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
_GetCompressedFileSizeW.restype = wintypes.DWORD


def allocated_size(path: str, logical: int) -> int:
    """Bytes actually occupied on disk (this is what frees up on delete)."""
    if logical < LARGE_FILE:
        return logical
    high = wintypes.DWORD(0)
    low = _GetCompressedFileSizeW(path, ctypes.byref(high))
    if low == 0xFFFFFFFF and ctypes.get_last_error() != 0:
        return logical
    return (high.value << 32) + low


def _bucket(root: str, path: str) -> str:
    base = root.rstrip("\\")
    rel = path[len(base):].lstrip("\\") if path.startswith(base) else path
    parts = rel.split("\\")
    if len(parts) > 2:
        return base + "\\" + "\\".join(parts[:2])
    return os.path.dirname(path)


def scan(
    store: Store,
    roots: list[str],
    progress: Callable[[int, int, str], None] | None = None,
    cancel: Callable[[], bool] | None = None,
) -> int:
    """Index every file under `roots`. Returns the session id."""
    session = store.new_session(roots)
    total_files = 0
    total_bytes = 0
    batch: list[tuple] = []
    last_emit = 0.0

    for root in roots:
        root = os.path.abspath(root)
        stack = [root]
        while stack:
            if cancel and cancel():
                _flush(store, session, batch)
                store.finish_session(session, "cancelled")
                return session
            current = stack.pop()
            try:
                it = os.scandir(current)
            except (PermissionError, OSError):
                continue
            with it:
                for entry in it:
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    attrs = getattr(st, "st_file_attributes", 0)
                    if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
                        continue                     # never follow junctions / links
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(entry.path)
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    size = int(st.st_size)
                    alloc = allocated_size(entry.path, size)
                    ext = os.path.splitext(entry.name)[1].lower()
                    batch.append((
                        session, entry.path, root, current, _bucket(root, entry.path),
                        entry.name, ext, size, alloc,
                        int(st.st_dev), int(st.st_ino), int(st.st_nlink),
                        float(st.st_mtime), float(st.st_atime),
                    ))
                    total_files += 1
                    total_bytes += alloc
                    if len(batch) >= BATCH:
                        _flush(store, session, batch)
                        batch = []
                    now = time.time()
                    if progress and now - last_emit > 0.15:
                        last_emit = now
                        progress(total_files, total_bytes, entry.path)

    _flush(store, session, batch)
    store.finish_session(session, "done")
    if progress:
        progress(total_files, total_bytes, "finished")
    return session


def _flush(store: Store, session: int, batch: list[tuple]) -> None:
    if batch:
        store.add_files(session, batch)
        batch.clear()


# --------------------------------------------------------------- measurement
def measure(paths: list[str], stop_at: int = 0) -> dict[str, int]:
    """Measure real on-disk bytes for a set of paths, deduping hardlinks."""
    seen: dict[tuple[int, int], int] = {}
    files = 0
    dangling = 0

    def visit(p: str) -> None:
        nonlocal files, dangling
        try:
            st = os.stat(p, follow_symlinks=False)
        except OSError:
            return
        attrs = getattr(st, "st_file_attributes", 0)
        if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
            return
        if os.path.isdir(p):
            try:
                with os.scandir(p) as it:
                    for e in it:
                        visit(e.path)
            except (PermissionError, OSError):
                dangling += 1
            return
        key = (int(st.st_dev), int(st.st_ino))
        if key in seen:
            seen[key] = max(seen[key], int(st.st_size))
            return
        seen[key] = int(st.st_size)
        files += 1
        if stop_at and files >= stop_at:
            return

    for p in paths:
        visit(p)
    logical = sum(seen.values())
    alloc = 0
    # re-walk cheaply: allocated size only matters for big files
    return {"files": files, "logical": logical, "alloc": max(logical, _approx_alloc(paths))}


def _approx_alloc(paths: list[str]) -> int:
    total = 0
    for p in paths:
        if not os.path.exists(p):
            continue
        if os.path.isfile(p):
            st = os.stat(p, follow_symlinks=False)
            total += allocated_size(p, int(st.st_size))
            continue
        for dirpath, _dirnames, filenames in os.walk(p):
            for fn in filenames:
                fp = os.path.join(dirpath, fn)
                try:
                    st = os.stat(fp, follow_symlinks=False)
                except OSError:
                    continue
                if getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
                    continue
                total += allocated_size(fp, int(st.st_size))
    return total


def measure_fast(path: str, kind: str) -> dict[str, int]:
    """kind: file | tree | contents | missing"""
    if kind == "contents":
        if not os.path.isdir(path):
            return {"files": 0, "logical": 0, "alloc": 0}
        return _measure_one(path, contents=True)
    if kind == "tree":
        return _measure_one(path, contents=False)
    if kind == "file":
        if not os.path.isfile(path):
            return {"files": 0, "logical": 0, "alloc": 0}
        st = os.stat(path, follow_symlinks=False)
        size = int(st.st_size)
        return {"files": 1, "logical": size, "alloc": allocated_size(path, size)}
    return {"files": 0, "logical": 0, "alloc": 0}


def _measure_one(path: str, contents: bool) -> dict[str, int]:
    files = 0
    logical = 0
    alloc = 0
    stack: list[str] = []
    if contents:
        try:
            with os.scandir(path) as it:
                stack = [e.path for e in it]
        except (PermissionError, OSError):
            return {"files": 0, "logical": 0, "alloc": 0}
    else:
        stack = [path]

    while stack:
        p = stack.pop()
        try:
            st = os.stat(p, follow_symlinks=False)
        except OSError:
            continue
        if getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
            continue
        if os.path.isdir(p):
            try:
                with os.scandir(p) as it:
                    for e in it:
                        stack.append(e.path)
            except (PermissionError, OSError):
                continue
            continue
        size = int(st.st_size)
        files += 1
        logical += size
        alloc += allocated_size(p, size)
    return {"files": files, "logical": logical, "alloc": alloc}
