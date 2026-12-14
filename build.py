"""Native PyInstaller build for Windows, Linux and macOS.

Run on the target operating system:
    python -m pip install -r requirements.txt pyinstaller
    python build.py
"""
import os
import sys
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)

icon_ext = {"win32": "ico", "darwin": "icns"}.get(sys.platform)
args = [
    "LoxLauncher.py",
    "--name", "LoxLauncher",
    "--windowed",
    "--onedir",
    "--noconfirm",
    "--clean",
    "--distpath", "dist",
    "--workpath", "build",
    "--specpath", ".",
    "--add-data", f"assets{os.pathsep}assets",
    "--add-data", f"lox_launcher_icon.png{os.pathsep}.",
    "--add-data", f"lox_launcher_icon.ico{os.pathsep}.",
    "--add-data", f"lox_launcher_icon.icns{os.pathsep}.",
]

# PyInstaller does not apply --icon on Linux; Qt loads the bundled PNG instead.
if icon_ext:
    args += ["--icon", f"lox_launcher_icon.{icon_ext}"]

# On macOS, --windowed creates LoxLauncher.app and embeds the ICNS application icon.
PyInstaller.__main__.run(args)
