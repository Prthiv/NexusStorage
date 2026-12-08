"""Build a single-file Windows executable with PyInstaller."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ICON = os.path.join(HERE, "assets", "nexus.ico")


def main() -> int:
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", "NexusStorage",
        "--distpath", os.path.join(HERE, "dist"),
        "--workpath", os.path.join(HERE, "build"),
        "--specpath", HERE,
        "--exclude-module", "PySide6.QtWebEngineCore",
        "--exclude-module", "PySide6.QtWebEngineWidgets",
        "--exclude-module", "PySide6.Qt3DCore",
        "--exclude-module", "PySide6.QtMultimedia",
        "--exclude-module", "PySide6.QtQuick",
        "--exclude-module", "PySide6.QtQml",
        "--exclude-module", "streamlit",
        "--exclude-module", "matplotlib",
    ]
    if os.path.exists(ICON):
        cmd += ["--icon", ICON]
    cmd.append(os.path.join(HERE, "run.py"))

    print("Running:", " ".join(cmd[:6]), "...")
    result = subprocess.run(cmd, cwd=HERE)
    if result.returncode != 0:
        print("Build failed.")
        return result.returncode

    exe = os.path.join(HERE, "dist", "NexusStorage.exe")
    if os.path.exists(exe):
        size = os.path.getsize(exe) / 1024**2
        print(f"\nBuilt: {exe}  ({size:.1f} MB)")
    else:
        print("Build finished but the exe was not found.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
