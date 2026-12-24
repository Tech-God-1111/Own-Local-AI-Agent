"""
Manage the background clap_launcher.py daemon so JARVIS can be launched
with a double clap even when main.py is closed.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import psutil

ROOT_DIR = Path(__file__).resolve().parent.parent
CLAP_LAUNCHER_PY = ROOT_DIR / "clap_launcher.py"


def _find_daemon_pids() -> list[int]:
    """Return PIDs of any running clap_launcher.py processes."""
    pids: list[int] = []
    target = str(CLAP_LAUNCHER_PY).lower()
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            cmdline = proc.info.get("cmdline") or []
            joined = " ".join(cmdline).lower()
            if "clap_launcher.py" in joined and (target in joined or "clap_launcher.py" in joined):
                pids.append(proc.info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return pids


def is_clap_daemon_running() -> bool:
    """Return True if clap_launcher.py is currently running."""
    return len(_find_daemon_pids()) > 0


def start_clap_daemon() -> bool:
    """Start clap_launcher.py detached in the background if not already running."""
    if is_clap_daemon_running():
        return True
    if not CLAP_LAUNCHER_PY.exists():
        return False

    exe = sys.executable
    if sys.platform == "win32":
        pythonw = Path(exe).with_name("pythonw.exe")
        if pythonw.exists():
            exe = str(pythonw)

    creationflags = 0
    if sys.platform == "win32":
        creationflags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )

    log_dir = ROOT_DIR / "memory"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = open(log_dir / "clap_launcher_boot.log", "a", encoding="utf-8")

    subprocess.Popen(
        [exe, str(CLAP_LAUNCHER_PY)],
        cwd=str(ROOT_DIR),
        stdout=log_file,
        stderr=log_file,
        creationflags=creationflags,
        close_fds=True,
    )
    return True


def stop_clap_daemon() -> None:
    """Stop any running clap_launcher.py processes."""
    for pid in _find_daemon_pids():
        try:
            psutil.Process(pid).terminate()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass


def sync_clap_daemon(enabled: bool) -> bool:
    """Ensure the clap daemon state matches `enabled`."""
    if enabled:
        return start_clap_daemon()
    stop_clap_daemon()
    return False
