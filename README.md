# NexusStorage

**A chat-first disk storage assistant for Windows.** It is a native desktop
application — no browser, no web page, no server. You open it and talk to it:
"what's eating my D: drive", "show me big files", "clean up temp files". The app
indexes the drive in the background and answers with real numbers from your
actual disk.

![platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-2b2b33)
![ui](https://img.shields.io/badge/UI-PySide6%20(Qt)-7c8cff)

---

## Why not just use Explorer or TreeSize?

Three things most storage tools get wrong:

1. **Allocated vs logical size.** Sparse VM disks and compressed files report a
   huge logical size while occupying a fraction of it. Every number here is the
   *on-disk* size — what you actually get back when you delete something.
2. **Hardlinks counted once.** Windows `WinSxS`, Docker sandboxes and npm caches
   hold many paths pointing at the same bytes. Deleting one path frees nothing.
   The index dedupes by volume + inode.
3. **"What frees what".** Ollama models share layers, HuggingFace repos share
   blobs. Deleting one shared model frees **0 bytes**, and the app says so
   instead of lying to you.

## How it works

There is no dashboard to learn and no scan button to hunt for. The window is a
conversation:

- **Ask anything.** "what's taking space on C:", "largest files", "how much is
  the Android emulator using", "junk on D:".
- **It indexes when it needs to.** If a drive has not been indexed yet, the app
  starts reading it automatically, shows live file/byte progress in the thread,
  and then answers the question you asked. You never plan a scan.
- **Answers arrive as cards, not walls of text.** A scan ends with "where the
  space goes" bars; large files become a ranked list; cleanup becomes a
  checkbox plan inside the chat.
- **Offline by default.** The common questions are answered locally with no API
  key at all. Add a provider only if you want free-form conversation.

## Features

- **Chat-first UI** — one conversation, one collapsible sidebar. The sidebar
  shows every drive with a live space meter; click one and it gets indexed and
  summarised. `Ctrl+N` starts fresh, `Ctrl+B` toggles the sidebar.
- **49 measured cleanup categories** — temp files, Windows Update cache,
  pip/uv/npm/bun/gradle/go caches, browser caches, crash dumps, thumbnails,
  HuggingFace repos, Android emulator images, Ollama models, Docker disks. Each
  item is tagged `safe` / `review` / `risky` / `info`.
- **Plan → dry run → confirm → delete.** You always see exact paths and the byte
  total before anything happens, then tick a box to unlock the button.
- **Journal.** Every deletion is appended to `actions.jsonl` with path, bytes,
  timestamp and result.
- **Bring your own provider.** OpenAI, Groq, OpenRouter, Together, DeepSeek,
  Mistral, Fireworks, xAI, Cerebras, or any OpenAI-compatible endpoint. Base
  URL, API key and model are editable from the gear icon.
- **Fast and native.** Qt widgets, no Electron, no Chromium. The window opens in
  well under a second and the animated backdrop is a cached pixmap, so it costs
  almost nothing.

## Install

Download the latest `NexusStorage-x.y.z.exe` from the
[Releases](https://github.com/Prthiv/NexusStorage/releases) page and run it.
Single file, no installer, no Python required.

The executable is unsigned, so the first launch may show a SmartScreen prompt —
choose **More info → Run anyway**.

Requirements: Windows 10/11, 64-bit.

## Run from source

```bash
pip install -r requirements.txt
python run.py
```

## Build the executable

```bash
python build.py
```

Produces `dist\NexusStorage.exe` — one file, no console window.

## Where your data lives

| What | Path |
| --- | --- |
| Database (index + settings) | `%LOCALAPPDATA%\NexusStorage\nexus.db` |
| Deletion journal | `%LOCALAPPDATA%\NexusStorage\actions.jsonl` |
| Crash log | `%LOCALAPPDATA%\NexusStorage\app.log` |

Your API key is stored in that local SQLite file and is only ever sent to the
base URL you configure.

## Safety rules

These are hard-coded in the executor, not suggestions. No command from the chat
can override them:

- drive roots, `C:\Windows`, `C:\Program Files*`, `C:\ProgramData`, `C:\Users`
- `Documents`, `Desktop`, `Pictures`, `Music`, `Videos`, `OneDrive`
- `.git`, `.ssh`, `.gnupg`, `System Volume Information`, `$Recycle.Bin`
- any path that is a *parent* of a protected path
- reparse points (junctions / symlinks) are never traversed or deleted

Commands that need elevation (`powercfg /h off`, `dism`, `vssadmin`) run as
normal commands and report the permission error if the app is not elevated.

## Project layout

| File | Role |
| --- | --- |
| `run.py` | entry point |
| `nexus/store.py` | SQLite schema, queries, journal |
| `nexus/scan.py` | indexer (allocated size, hardlinks, reparse-point safe) |
| `nexus/junk.py` | junk catalog + Ollama/HF/Android/Docker adapters |
| `nexus/plan.py` | plan building, dry run, guarded executor |
| `nexus/ai.py` | provider config, streaming client, local answering |
| `nexus/ui/theme.py` | colours, sizes and stylesheet |
| `nexus/ui/chat.py` | chat stream, bubbles, tool cards, composer |
| `nexus/ui/sidebar.py` | collapsible sidebar: drives, tools, index status |
| `nexus/ui/dialogs.py` | settings, confirm, file list |
| `nexus/ui/main.py` | window, workers, animations, wiring |
| `build.py` | PyInstaller packaging |

## License

MIT

---

Built by [Prthiv](https://github.com/Prthiv).
