"""Provider-agnostic AI layer plus a deterministic assistant that works offline."""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Callable, Iterator

PRESETS: dict[str, str] = {
    "Custom (OpenAI-compatible)": "",
    "OpenAI": "https://api.openai.com/v1",
    "Groq": "https://api.groq.com/openai/v1",
    "OpenRouter": "https://openrouter.ai/api/v1",
    "Together AI": "https://api.together.xyz/v1",
    "DeepSeek": "https://api.deepseek.com/v1",
    "Mistral": "https://api.mistral.ai/v1",
    "Fireworks": "https://api.fireworks.ai/inference/v1",
    "xAI": "https://api.x.ai/v1",
    "Cerebras": "https://api.cerebras.ai/v1",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "provider": "Custom (OpenAI-compatible)",
    "base_url": "",
    "api_key": "",
    "model": "",
    "temperature": 0.2,
}

SYSTEM_PROMPT = (
    "You are Nexus, a Windows storage assistant inside a desktop app. "
    "You are given a factual snapshot of the user's disk: folder totals, largest "
    "files and known junk categories. Answer briefly and concretely. "
    "Only recommend deleting items that appear in the snapshot. Never invent paths, "
    "never suggest formatting, registry edits, or deleting whole drives. "
    "If the user asks for something outside storage, say so in one line."
)


# --------------------------------------------------------------------- config
def get_config(store) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(store.get_json("ai_config", {}) or {})
    if os.environ.get("NEXUS_API_KEY"):
        cfg["api_key"] = os.environ["NEXUS_API_KEY"]
    return cfg


def save_config(store, cfg: dict[str, Any]) -> None:
    store.set_json("ai_config", cfg)


def is_configured(cfg: dict[str, Any]) -> bool:
    return bool(cfg.get("base_url") and cfg.get("model"))


# --------------------------------------------------------------------- client
def _headers(cfg: dict[str, Any]) -> dict[str, str]:
    h = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        h["Authorization"] = f"Bearer {cfg['api_key']}"
    return h


def _url(cfg: dict[str, Any], tail: str) -> str:
    return cfg["base_url"].rstrip("/") + tail


def list_models(cfg: dict[str, Any], timeout: float = 25.0) -> list[str]:
    if not cfg.get("base_url"):
        raise RuntimeError("Set a base URL first.")
    req = urllib.request.Request(_url(cfg, "/models"), headers=_headers(cfg))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"HTTP {exc.code}: {body}") from exc
    except Exception as exc:                                   # noqa: BLE001
        raise RuntimeError(str(exc)) from exc
    items = data.get("data") if isinstance(data, dict) else data
    out = []
    for m in items or []:
        if isinstance(m, dict):
            out.append(str(m.get("id") or m.get("name") or ""))
        else:
            out.append(str(m))
    return [m for m in out if m]


def normalize(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, str]]]:
    """Return (extra system text, alternating user/assistant messages).

    Many providers run strict Jinja chat templates that reject more than one
    system message or two messages with the same role, so collapse them here.
    """
    system: list[str] = []
    turns: list[dict[str, str]] = []
    for m in messages or []:
        role = str(m.get("role") or "")
        content = str(m.get("content") or "")
        if not content.strip():
            continue
        if role == "system":
            system.append(content)
            continue
        if role not in ("user", "assistant"):
            continue
        if turns and turns[-1]["role"] == role:
            turns[-1] = {"role": role,
                         "content": turns[-1]["content"] + "\n\n" + content}
        else:
            turns.append({"role": role, "content": content})
    while turns and turns[0]["role"] != "user":
        turns.pop(0)
    return "\n\n".join(system), turns


def chat(
    cfg: dict[str, Any],
    messages: list[dict[str, str]],
    timeout: float = 120.0,
    on_token: Callable[[str], None] | None = None,
) -> str:
    if not cfg.get("base_url") or not cfg.get("model"):
        raise RuntimeError("No model configured. Open Settings and pick one.")
    extra, turns = normalize(messages)
    system = SYSTEM_PROMPT + ("\n\n" + extra if extra else "")
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "system", "content": system}] + turns,
        "temperature": float(cfg.get("temperature", 0.2)),
        "stream": on_token is not None,
    }
    req = urllib.request.Request(
        _url(cfg, "/chat/completions"),
        data=json.dumps(payload).encode("utf-8"),
        headers=_headers(cfg),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if on_token is None:
                data = json.loads(resp.read().decode("utf-8", "replace"))
                return _content(data)
            return _consume_stream(resp, on_token)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"HTTP {exc.code}: {body}") from exc
    except Exception as exc:                                   # noqa: BLE001
        raise RuntimeError(str(exc)) from exc


def _content(data: Any, strip: bool = True) -> str:
    """Extract text from a completion or a stream chunk.

    Stream chunks must NOT be stripped: providers emit tokens like " Hello"
    where the leading space is part of the text.
    """
    try:
        choices = data["choices"]
        msg = choices[0].get("message") or choices[0].get("delta") or {}
        text = str(msg.get("content") or "")
        return text.strip() if strip else text
    except Exception:                                          # noqa: BLE001
        return ""


def _consume_stream(resp, on_token: Callable[[str], None]) -> str:
    out: list[str] = []
    for raw in resp:
        line = raw.decode("utf-8", "replace").strip()
        if not line or not line.startswith("data:"):
            continue
        chunk = line[5:].strip()
        if chunk == "[DONE]":
            break
        try:
            data = json.loads(chunk)
        except Exception:                                      # noqa: BLE001
            continue
        piece = _content(data, strip=False)
        if piece:
            out.append(piece)
            on_token(piece)
    return "".join(out).strip()


def test_connection(cfg: dict[str, Any]) -> tuple[bool, str]:
    try:
        reply = chat(cfg, [{"role": "user", "content": "Reply with the single word: ok"}],
                     timeout=40.0)
        return True, reply[:120] or "(empty reply)"
    except Exception as exc:                                   # noqa: BLE001
        return False, str(exc)


# ------------------------------------------------------------------- grounding
def drives() -> list[dict[str, Any]]:
    """Every fixed local drive with live free space (best effort)."""
    out: list[dict[str, Any]] = []
    try:
        import psutil
        for part in psutil.disk_partitions(all=False):
            if os.name == "nt" and "fixed" not in (part.opts or "").lower():
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            out.append({"root": part.mountpoint, "total": usage.total,
                        "free": usage.free, "used": usage.used})
    except Exception:                                          # noqa: BLE001
        return out
    return out


def scanned_roots(store, session: int | None) -> list[str]:
    if not session:
        return []
    stats = store.session_stats(session)
    try:
        roots = json.loads(stats.get("roots") or "[]")
    except Exception:                                          # noqa: BLE001
        roots = []
    return [str(r) for r in roots]


def build_context(store, session: int | None, junk_items: list | None = None) -> str:
    roots = scanned_roots(store, session)
    covered = [r.rstrip("\\").lower() for r in roots]
    drive_lines = ["Drives on this PC (live):"]
    for d in drives():
        key = d["root"].rstrip("\\").lower()
        touched = any(r == key or r.startswith(key) for r in covered)
        state = "indexed in the scan" if touched else "not indexed yet"
        drive_lines.append(
            f"- {d['root']}  {d['free']/1024**3:.1f} GB free of "
            f"{d['total']/1024**3:.1f} GB  ({state})")
    if not drives():
        drive_lines.append("- no drive information available")

    if not session:
        return "\n".join(drive_lines + ["No scan has been run yet."])
    stats = store.session_stats(session)
    parts = [
        "The folder and file totals below cover only: "
        + (", ".join(roots) if roots else "the scanned folder") + ".",
        *drive_lines,
        f"Scan #{session}: {stats.get('files', 0):,} files, "
        f"{stats.get('allocated', 0)/1024**3:.1f} GB on disk.",
    ]
    buckets = store.top_buckets(session, 15)
    if buckets:
        parts.append("Largest folders:")
        for b in buckets:
            parts.append(f"- {b['bucket']}: {b['a']/1024**3:.2f} GB")
    big = store.big_files(session, 15, 200 * 1024 * 1024)
    if big:
        parts.append("Largest files:")
        for f in big:
            parts.append(f"- {f['path']}: {f['alloc']/1024**3:.2f} GB")
    if junk_items:
        safe = [i for i in junk_items if i.safety == "safe" and i.size > 0]
        if safe:
            parts.append("Removable junk found:")
            for i in safe[:12]:
                parts.append(f"- {i.title}: {i.size/1024**2:.0f} MB")
    return "\n".join(parts)


# ------------------------------------------------------- deterministic assistant
def _fmt(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} TB"


def local_answer(store, session: int | None, text: str,
                 junk_items: list | None = None) -> dict[str, Any] | None:
    """Answer common requests without any API key. Returns reply + optional action.

    Requests that need folder-level data on an unindexed drive return an
    ``auto_scan`` action: the UI starts the scan, then asks this again.
    """
    t = text.lower().strip()
    if not t:
        return None

    known = {d["root"].upper()[:2] for d in drives()}

    def drive_letter(text: str) -> str | None:
        patterns = (r"\bdrive\s+([a-z])\b", r"\b([a-z])\s+drive\b",
                    r"\b([a-z]):")
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                letter = match.group(1).upper() + ":"
                if letter in known:
                    return letter + "\\"
        # "what's on d", "tell me about e" - only real drive letters count.
        for match in re.finditer(
                r"\b(?:on|about|in|from|into)\s+([a-z])(?![a-z0-9])", text):
            letter = match.group(1).upper() + ":"
            if letter in known:
                return letter + "\\"
        return None

    if re.search(r"\b(help|what can you|commands?)\b", t):
        return {"text": (
            "Just ask in plain words - I index whatever drive I need first, "
            "so you never have to run a scan yourself.\n"
            "  - \"what is using my space\" - biggest folders\n"
            "  - \"what's on D\" - free space and the biggest folders there\n"
            "  - \"largest files\" - top files by real size\n"
            "  - \"clean temp\" - measure junk and build a safe cleanup plan\n"
            "  - \"ollama models\" - what the local models cost\n"
            "Add a provider and API key in Settings for free-form questions."
        )}

    wanted_drive = drive_letter(t)
    if wanted_drive:
        info = next((d for d in drives()
                     if d["root"].upper() == wanted_drive.upper()), None)
        if info is None:
            return {"text": f"I can't see {wanted_drive} - it may not be mounted."}
        roots = [r.rstrip("\\").lower() for r in scanned_roots(store, session)]
        key = wanted_drive.rstrip("\\").lower()
        indexed = any(r == key or r.startswith(key) for r in roots)
        lines = [f"{wanted_drive[:2]} has {_fmt(info['free'])} free of "
                 f"{_fmt(info['total'])}."]
        if not indexed:
            lines.append(f"It isn't indexed yet, so I'm reading it now - "
                         f"folder breakdown comes as soon as that finishes.")
            return {"text": "\n\n".join(lines),
                    "action": {"type": "auto_scan",
                               "roots": [wanted_drive],
                               "resume": text}}
        folders = [b for b in store.top_buckets(session, 40)
                   if b["bucket"].lower().startswith(wanted_drive.lower())][:4]
        if folders:
            lines.append("Biggest folders there:")
            for b in folders:
                lines.append(f"  {_fmt(b['a']):>9}  {b['bucket']}")
        return {"text": "\n".join(lines)}

    if re.search(r"\b(large|largest|biggest|big)\b.*\bfiles?\b", t) or "what's big" in t:
        if not session:
            return {"text": "Nothing indexed yet - reading every drive now. "
                            "Sizes arrive right after the scan.",
                    "action": {"type": "auto_scan",
                               "roots": [d["root"] for d in drives()],
                               "resume": text}}
        big = store.big_files(session, 12, 100 * 1024 * 1024)
        if not big:
            return {"text": "No files above 100 MB in the last scan."}
        lines = ["Largest files in the scan:"]
        for f in big:
            lines.append(f"  {_fmt(f['alloc']):>9}  {f['path']}")
        return {"text": "\n".join(lines), "action": {"type": "bigfiles"}}

    if re.search(r"(space|disk|full|using|eating|shrink)", t) and not re.search(r"\bfiles?\b", t):
        if not session:
            return {"text": "Nothing indexed yet - I'm reading every drive now. "
                            "The breakdown follows as soon as that finishes.",
                    "action": {"type": "auto_scan",
                               "roots": [d["root"] for d in drives()],
                               "resume": text}}
        stats = store.session_stats(session)
        lines = [f"Last scan indexed {_fmt(stats.get('allocated', 0))} "
                 f"across {stats.get('files', 0):,} files."]
        if junk_items:
            safe = [i for i in junk_items if i.safety == "safe" and i.size > 0]
            total = sum(i.size for i in safe)
            if total:
                lines.append(f"There is {_fmt(total)} of safely clearable junk in "
                             f"{len(safe)} categories - say \"clean temp\" to see the "
                             "plan.")
        return {"text": "\n\n".join(lines), "action": {"type": "folders"}}

    if re.search(r"\bclean|free up|remove|delete\b", t):
        if not junk_items:
            return {"text": "Measuring junk now - nothing is deleted until "
                            "you confirm.",
                    "action": {"type": "cleanup"}}
        wanted_safe = bool(re.search(r"temp|caches?|safe|junk|free", t))
        picks = [i for i in junk_items
                 if i.size > 0 and i.kind not in ("info", "command")
                 and (i.safety == "safe" if wanted_safe else i.safety in ("safe", "review"))]
        if not picks:
            if any(not i.measured for i in junk_items):
                return {"text": "Measuring junk now - nothing is deleted until "
                                "you confirm.",
                        "action": {"type": "cleanup"}}
            return {"text": "Nothing measurable matched that. Press Measure on the Cleanup page."}
        total = sum(i.size for i in picks)
        lines = [f"I can clear {_fmt(total)} from {len(picks)} categories:"]
        for i in picks[:14]:
            lines.append(f"  {_fmt(i.size):>9}  [{i.safety}] {i.title}")
        lines.append("")
        lines.append("Review the list, then confirm - nothing is deleted until you do.")
        return {"text": "\n".join(lines),
                "action": {"type": "cleanup", "keys": [i.key for i in picks]}}

    if "ollama" in t:
        items = [i for i in (junk_items or []) if i.key.startswith("ollama_")]
        if not items:
            return {"text": "No Ollama models found."}
        lines = ["Ollama models (size = what deleting it alone actually frees):"]
        for i in items:
            lines.append(f"  {_fmt(i.size):>9}  {i.title.replace('Ollama model  ', '')}")
            if i.why and "shared" in i.why:
                lines.append(f"             {i.why}")
        return {"text": "\n".join(lines)}

    return None
