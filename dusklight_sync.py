#!/usr/bin/env python3
"""
dusklight_sync.py - cloud save sync for Dusklight (PC + Android/Termux) via rclone.

Usage:
    python dusklight_sync.py sync      # pull newer from cloud, then push newer to cloud (default)
    python dusklight_sync.py pull
    python dusklight_sync.py push
    python dusklight_sync.py restore   # list local backups

Behaviour:
  * Newest file wins (by modification time). Nothing is ever deleted remotely.
  * Before any local file is overwritten, the whole save folder is zipped to
    <config dir>/backups/ (last KEEP_BACKUPS kept).
  * Refuses to run while the game is running (if process_name is set).

First-time setup:
  1. Install rclone (https://rclone.org/install/ ; Termux: `pkg install rclone python`)
  2. Run `rclone config` and create a remote, e.g. named "gdrive".
  3. Copy config.example.json -> config.json (created automatically on first run)
     and fill in save_dir + remote.
"""
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

KEEP_BACKUPS = 20
# When frozen into an exe, keep config/backups next to the exe, not in the temp unpack dir
HERE = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
BACKUP_DIR = HERE / "backups"

EXAMPLE_CONFIG = {
    # Folder that contains Dusklight's save files (find it first: save in-game, then look
    # for recently modified files). PC example: "C:/Users/you/AppData/.../dusklight/saves"
    # Termux example: "/sdcard/Android/data/<package>/files/<saves subfolder>"
    "save_dir": "CHANGE_ME",
    # rclone remote + folder, both devices must use the same value
    "remote": "gdrive:dusklight-saves",
    # Executable name used to detect the running game (leave "" to skip the check)
    "process_name": "",
    # Extra rclone flags, e.g. ["--drive-use-trash=false"]
    "rclone_flags": [],
}


def load_config():
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(json.dumps(EXAMPLE_CONFIG, indent=2))
        sys.exit(f"Created {CONFIG_PATH}. Edit it, then run again.")
    cfg = {**EXAMPLE_CONFIG, **json.loads(CONFIG_PATH.read_text())}
    if cfg["save_dir"] == "CHANGE_ME" or not Path(cfg["save_dir"]).is_dir():
        sys.exit(f"save_dir is not set or does not exist: {cfg['save_dir']}")
    return cfg


def game_running(name):
    if not name:
        return False
    try:
        if platform.system() == "Windows":
            out = subprocess.run(["tasklist"], capture_output=True, text=True).stdout
            return name.lower() in out.lower()
        return subprocess.run(["pgrep", "-f", name], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


def backup(save_dir):
    BACKUP_DIR.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = BACKUP_DIR / f"saves-{stamp}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in Path(save_dir).rglob("*"):
            if p.is_file():
                z.write(p, p.relative_to(save_dir))
    old = sorted(BACKUP_DIR.glob("saves-*.zip"))[:-KEEP_BACKUPS]
    for f in old:
        f.unlink()
    print(f"Backup: {target.name}")


def rclone(args, flags):
    exe = shutil.which("rclone")
    bundled = Path(getattr(sys, "_MEIPASS", HERE)) / ("rclone.exe" if os.name == "nt" else "rclone")
    if bundled.exists():
        exe = str(bundled)
    if exe is None:
        sys.exit("rclone not found in PATH. Install it from https://rclone.org/install/")
    cmd = [exe, *args, "--update", "--verbose", *flags]
    print(" ".join(cmd))
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit(f"rclone failed with exit code {r.returncode}")


def pull(cfg):
    backup(cfg["save_dir"])  # always back up before cloud data may overwrite local
    rclone(["copy", cfg["remote"], cfg["save_dir"]], cfg["rclone_flags"])


def push(cfg):
    rclone(["copy", cfg["save_dir"], cfg["remote"]], cfg["rclone_flags"])


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "sync"
    cfg = load_config()
    if cmd == "restore":
        for f in sorted(BACKUP_DIR.glob("saves-*.zip")):
            print(f)
        print("Unzip the one you want into save_dir (game closed).")
        return
    if game_running(cfg["process_name"]):
        sys.exit("Game appears to be running. Close it first so saves are not half-written.")
    if cmd == "pull":
        pull(cfg)
    elif cmd == "push":
        push(cfg)
    elif cmd == "sync":
        pull(cfg)
        push(cfg)
    else:
        sys.exit(__doc__)
    print("Done.")


if __name__ == "__main__":
    main()
