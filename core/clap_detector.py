"""
Local double-clap detector for JARVIS.

Design goals:
  • ZERO latency on the audio path — feed() only does a non-blocking queue push;
    all numpy analysis runs in this module's own background thread.
  • Adaptive noise floor — adjusts to quiet or noisy rooms automatically.
  • Double-clap gating — requires two short, sharp transients within ~0.12–0.65 s
    so random bumps, coughs, or speech do not false-trigger.
  • Thread-safe & never raises on the audio or caller thread.
"""
from __future__ import annotations

import queue
import threading
import time
from typing import Callable

import numpy as np

SAMPLE_RATE = 16000


class ClapDetector:
    """Detects a double-clap from 16 kHz int16 mono PCM frames."""

    def __init__(
        self,
        on_detect: Callable[[], None],
        sample_rate: int = SAMPLE_RATE,
        min_peak: float = 0.25,
        min_rms: float = 0.025,
        spike_ratio: float = 5.0,
        min_crest: float = 4.5,
        max_clap_duration: float = 0.15,
        min_gap: float = 0.12,
        max_gap: float = 0.70,
        cooldown: float = 1.5,
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self._on_detect = on_detect
        self._sample_rate = sample_rate
        self._min_peak = min_peak
        self._min_rms = min_rms
        self._spike_ratio = spike_ratio
        self._min_crest = min_crest
        self._max_clap_duration = max_clap_duration
        self._min_gap = min_gap
        self._max_gap = max_gap
        self._cooldown = cooldown
        self._log = logger or (lambda _m: None)

        self._queue: queue.Queue[bytes | None] = queue.Queue(maxsize=64)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

        # Detection state (owned by worker thread, reset via _reset_flag)
        self._reset_requested = False
        self._noise_floor = 0.01
        self._in_transient = False
        self._transient_start = 0.0
        self._transient_peak = 0.0
        self._first_clap_time: float | None = None
        self._last_trigger_time = 0.0
        self._sim_time = 0.0

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        with self._lock:
            if self.running:
                return True
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._worker,
                name="ClapDetector",
                daemon=True,
            )
            self._thread.start()
            return True

    def stop(self) -> None:
        with self._lock:
            self._stop_event.set()
            try:
                self._queue.put_nowait(None)
            except queue.Full:
                pass
            t = self._thread
            self._thread = None
        if t is not None and t.is_alive():
            t.join(timeout=1.0)

    def reset(self) -> None:
        """Clear any pending first-clap state."""
        self._reset_requested = True

    def feed(self, indata: np.ndarray | bytes) -> None:
        """Non-blocking push from the audio callback."""
        if self._stop_event.is_set():
            return
        try:
            raw = indata if isinstance(indata, (bytes, bytearray)) else indata.tobytes()
            self._queue.put_nowait(bytes(raw))
        except queue.Full:
            # Drop frame rather than blocking the real-time audio thread.
            pass
        except Exception:
            pass

    def _worker(self) -> None:
        while not self._stop_event.is_set():
            try:
                raw = self._queue.get(timeout=0.25)
            except queue.Empty:
                continue
            if raw is None:
                break
            try:
                samples = np.frombuffer(raw, dtype=np.int16)
                if samples.size == 0:
                    continue
                self._process_frame(samples)
            except Exception as e:
                self._log(f"ClapDetector error: {e}")

    def _process_frame(self, samples: np.ndarray) -> None:
        if self._reset_requested:
            self._reset_requested = False
            self._in_transient = False
            self._first_clap_time = None

        dt = samples.size / float(self._sample_rate)
        self._sim_time += dt
        now = time.monotonic()

        norm = samples.astype(np.float32) / 32768.0
        peak = float(np.max(np.abs(norm)))
        rms = float(np.sqrt(np.mean(norm * norm)))

        crest = peak / max(rms, 1e-6)
        is_spike = (
            peak >= self._min_peak
            and rms >= max(self._min_rms, self._noise_floor * self._spike_ratio)
            and crest >= self._min_crest
        )

        if not self._in_transient:
            if is_spike:
                self._in_transient = True
                self._transient_start = now
                self._transient_peak = peak
            else:
                # Slowly adapt noise floor when quiet
                self._noise_floor = 0.98 * self._noise_floor + 0.02 * rms
        else:
            if peak > self._transient_peak:
                self._transient_peak = peak

            # Transient ends when energy drops back near noise floor
            ended = (peak < self._transient_peak * 0.35) or (rms < self._noise_floor * 2.5)
            duration = now - self._transient_start

            if ended:
                self._in_transient = False
                if duration <= self._max_clap_duration:
                    self._register_clap(now)
            elif duration > self._max_clap_duration:
                # Too long to be a clap (e.g. speech or music)
                self._in_transient = False

    def _register_clap(self, now: float) -> None:
        if (now - self._last_trigger_time) < self._cooldown:
            return

        if self._first_clap_time is None:
            self._first_clap_time = now
            return

        gap = now - self._first_clap_time
        if gap < self._min_gap:
            # Too close — likely echo/ringing of the first clap
            return
        if gap <= self._max_gap:
            # Valid double clap!
            self._first_clap_time = None
            self._last_trigger_time = now
            try:
                self._on_detect()
            except Exception as e:
                self._log(f"ClapDetector callback error: {e}")
        else:
            # Previous clap expired; this becomes the new first clap
            self._first_clap_time = now

