# NexusStorage — let your local AI manage your storage

> **Your disk finally talks to you.**
> Ask it what's eating your space — and watch it clean up, safely.

[![Download](https://img.shields.io/badge/⬇%20Download-NexusStorage.exe-7c8cff?style=for-the-badge)](https://github.com/Prthiv/NexusStorage/releases/latest)
[![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011%20x64-2b2b33?style=for-the-badge)](https://github.com/Prthiv/NexusStorage/releases/latest)
[![License](https://img.shields.io/badge/License-MIT-4fe3c1?style=for-the-badge)](#license)

**NexusStorage is an AI storage manager for Windows.** Not another wall of
numbers you have to decode — a conversation. You type *"what's eating my C:
drive?"* and it answers with the real folders, the real sizes, and a one-click
way to fix it. It is a **native desktop app** (no browser, no web page, no
account, no cloud upload). Your disk stays on your machine, and the AI runs
local-first.

![NexusStorage AI storage assistant chat interface](docs/nexus-chat.png)

---

## Talk to your SSD. It answers.

Most storage tools hand you a treemap and wish you luck. NexusStorage is built
the other way around: **the chat is the app**, and everything else is a tool it
can use on your behalf.

Just say it:

| You say | It does |
| --- | --- |
| *"what's eating my C: drive?"* | indexes the drive, shows the heaviest folders |
| *"find large files"* | ranks everything over 500 MB, biggest first |
| *"clean up junk"* | measures 49 cleanup categories and builds a plan |
| *"how much is the Android emulator using?"* | answers from the index, not a guess |
| *"scan all drives"* | one index across every drive, live progress |

No menu hunting. No "where do I click to scan?" — **it indexes the moment it
needs to**, while you're still reading its reply.

![NexusStorage large file finder showing the biggest files on the disk](docs/nexus-large-files.png)

## Why it's better than a disk space analyzer

Three things every other tool gets wrong, and this one doesn't:

- **Sparse and virtual disks don't lie to you.** VirtualBox, VMware and Android
  images report huge *logical* sizes while occupying a fraction on disk. Every
  number here is the **real on-disk size** — what you actually get back.
- **Hardlinks are counted once.** `WinSxS`, Docker layers and npm caches have a
  thousand paths pointing at the same bytes. Deleting one frees nothing. The
  index knows.
- **It tells you what frees what.** Shared model layers and HuggingFace blobs?
  Deleting the copy frees **0 bytes**, and it says so instead of pretending.

## Cleanup that never surprises you

49 measured categories — temp files, Windows Update cache, pip / uv / npm / bun /
gradle / go caches, browser caches, crash dumps, thumbnails, HuggingFace repos,
Android emulator images, Docker disks — each tagged **safe**, **review**,
**risky** or **info**.

Nothing is deleted until you see the exact paths, the exact byte total, tick the
box, and press the button. Every deletion is written to a journal, so you can
always see what went and when.

## Your space, on your machine

- **Works with no API key.** The everyday questions — biggest files, what's
  using space, clean my temp files — are answered offline, locally, instantly.
- **Bring your own model** if you want free-form chat: OpenAI, Groq, OpenRouter,
  Together, DeepSeek, Mistral, Fireworks, xAI, Cerebras, or any
  OpenAI-compatible endpoint. Base URL, key and model are editable in Settings.
- **No account. No telemetry. No uploads.** Your index lives in a local SQLite
  file; your key only ever goes to the endpoint you configured.

## Want a free AI to plug into NexusStorage?

NexusStorage works fully offline for everyday questions, but free-form chat
needs an OpenAI-compatible endpoint. If you don't have one, our sister project
**drvstal** turns a free Kaggle notebook (2× T4 GPUs) into a free, private AI
you can point NexusStorage at — no cloud bill, no account, your data stays
yours:

- **[drvstal — free AI coding API on Kaggle](https://github.com/Prthiv/drvstal)**
- Direct notebook: https://www.kaggle.com/code/parthivsm/devstral
- Model: Devstral Small 2 (24B) — SWE-bench ~68%, 65k context, vision, Apache 2.0
- Cost: $0 on Kaggle's free GPU quota

In NexusStorage **Settings**, set Base URL to your drvstal tunnel URL
(`https://<tunnel>.trycloudflare.com/v1`), paste the printed API token as the
key, and model `devstral-small-2:latest`.

## Install (30 seconds)

1. **[Download the latest `NexusStorage.exe`](https://github.com/Prthiv/NexusStorage/releases/latest)**
2. Run it. That's it — single file, no installer, no Python.

Windows may show a SmartScreen prompt because the build is unsigned:
**More info → Run anyway**.

**Requirements:** Windows 10 or 11, 64-bit.

## Build from source

```bash
pip install -r requirements.txt
python run.py          # run it
python build.py        # package dist\NexusStorage.exe
```

## Where your data lives

| What | Path |
| --- | --- |
| Index + settings | `%LOCALAPPDATA%\NexusStorage\nexus.db` |
| Deletion journal | `%LOCALAPPDATA%\NexusStorage\actions.jsonl` |
| Crash log | `%LOCALAPPDATA%\NexusStorage\app.log` |

## Safety rules

Hard-coded in the executor — no command can override them:

- drive roots, `C:\Windows`, `C:\Program Files*`, `C:\ProgramData`, `C:\Users`
- `Documents`, `Desktop`, `Pictures`, `Music`, `Videos`, `OneDrive`
- `.git`, `.ssh`, `.gnupg`, `System Volume Information`, `$Recycle.Bin`
- anything that is a *parent* of a protected path
- junctions and symlinks are never followed or deleted

Elevated commands (`powercfg /h off`, `dism`, `vssadmin`) simply report the
permission error if the app isn't running as administrator.

## Project layout

| File | Role |
| --- | --- |
| `run.py` | entry point |
| `nexus/store.py` | SQLite schema, queries, journal |
| `nexus/scan.py` | indexer (allocated size, hardlinks, reparse-point safe) |
| `nexus/junk.py` | junk catalog + Ollama / HuggingFace / Android / Docker adapters |
| `nexus/plan.py` | plan building, dry run, guarded executor |
| `nexus/ai.py` | provider config, streaming client, local answering |
| `nexus/ui/theme.py` | colours, sizes and stylesheet |
| `nexus/ui/chat.py` | chat stream, bubbles, tool cards, composer |
| `nexus/ui/sidebar.py` | collapsible sidebar: drives, tools, index status |
| `nexus/ui/dialogs.py` | settings, confirm, file list |
| `nexus/ui/main.py` | window, workers, animations, wiring |
| `build.py` | PyInstaller packaging |

## License

MIT — do what you like with it.

---

**Keywords:** AI storage manager · AI disk cleaner · chat with your disk ·
Windows disk space analyzer · find large files · free up disk space · junk file
cleaner · local AI assistant · PySide6 desktop app · alternative to TreeSize and
WinDirStat · free AI · Kaggle GPU · Devstral · OpenAI-compatible API
