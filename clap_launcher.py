"""
Lightweight background clap-to-launch daemon for JARVIS.

Listens on the default microphone using ClapDetector. When JARVIS (main.py)
is not running and a double clap is detected, it launches main.py.
"""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import sounddevice as sd

from core.clap_detector import ClapDetector, SAMPLE_RATE

HERE = Path(__file__).resolve().parent
MAIN_PY = HERE / "main.py"
LOG_PATH = HERE / "memory" / "clap_launcher.log"
CHUNK_SIZE = 512


def _setup_logging() -> logging.Logger:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("clap_launcher")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fh = logging.FileHandler(LOG_PATH, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
    return logger


_launch_lock = threading.Lock()
_launched_proc: subprocess.Popen | None = None
_last_launch_time = 0.0
LAUNCH_COOLDOWN = 10.0


def _is_jarvis_running() -> bool:
    """Return True if JARVIS (main.py) is already running."""
    if _launched_proc is not None and _launched_proc.poll() is None:
        return True
    main_str = str(MAIN_PY).lower()
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmdline = proc.info.get("cmdline") or []
            joined = " ".join(cmdline).lower()
            if "main.py" in joined and (main_str in joined or "mark-lviii" in joined):
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return False


def _launch_jarvis(logger: logging.Logger) -> None:
    global _launched_proc, _last_launch_time
    with _launch_lock:
        now = time.monotonic()
        if (now - _last_launch_time) < LAUNCH_COOLDOWN:
            return
        if _is_jarvis_running():
            logger.info("Double clap detected, but JARVIS is already running.")
            return

        _last_launch_time = now
        logger.info("Double clap detected! Launching JARVIS...")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        log_file = open(HERE / "memory" / "jarvis_launch.log", "a", encoding="utf-8")
        _launched_proc = subprocess.Popen(
            [sys.executable, str(MAIN_PY)],
            cwd=str(HERE),
            stdout=log_file,
            stderr=log_file,
            creationflags=creationflags,
        )


def main() -> None:
    logger = _setup_logging()
    logger.info("Clap launcher started (Python %s).", sys.version.split()[0])

    detector = ClapDetector(
        on_detect=lambda: _launch_jarvis(logger),
        logger=lambda m: logger.warning(m),
    )
    detector.start()

    def callback(indata, frames, time_info, status):
        detector.feed(indata)

    while True:
        try:
            with sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="int16",
                blocksize=CHUNK_SIZE,
                callback=callback,
            ):
                while True:
                    time.sleep(1.0)
        except KeyboardInterrupt:
            logger.info("Clap launcher stopped by user.")
            break
        except Exception as e:
            logger.error("Mic stream error: %s — retrying in 3s", e)
            time.sleep(3.0)

    detector.stop()


if __name__ == "__main__":
    main()

