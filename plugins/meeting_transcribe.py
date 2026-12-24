"""
Voice & Transcription plugin for JARVIS.
Transcribes audio/video files using local Whisper (if available) and summarizes
key decisions & action items via Gemini.
"""
from __future__ import annotations

import threading
from pathlib import Path

from core import gemini

PLUGIN = {
    "name": "meeting_transcribe",
    "description": (
        "Transcribe an audio or video file and optionally summarize key "
        "decisions and action items."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "file_path": {"type": "STRING", "description": "Path to the audio or video file."},
            "summarize": {"type": "BOOLEAN", "description": "Whether to summarize action items."},
        },
        "required": ["file_path"],
    },
}


def _transcribe_file(path: Path) -> str:
    try:
        from providers import stt_whisper
        if hasattr(stt_whisper, "transcribe_file"):
            return stt_whisper.transcribe_file(str(path)) or ""
    except Exception:
        pass
    return ""


def _worker(file_path: str, summarize: bool, player) -> None:
    try:
        p = Path(file_path).expanduser()
        if not p.exists():
            if player:
                player.show_content("Meeting Transcribe", f"File not found: {p}")
            return

        transcript = _transcribe_file(p)
        if not transcript:
            if player:
                player.show_content(
                    "Meeting Transcribe",
                    f"Could not transcribe {p.name}. Ensure Whisper STT is configured in Providers.",
                )
            return

        output = transcript
        if summarize:
            summary = gemini.text(
                f"Summarize this meeting transcript into Key Decisions and Action Items:\n\n{transcript[:12000]}",
                tier=gemini.SMART,
            )
            if summary:
                output = f"{summary}\n\n--- Transcript ---\n{transcript[:3000]}"

        if player:
            player.show_content(f"Transcript: {p.name}", output)
            player.write_log(f"SYS: Transcribed {p.name}")
    except Exception as e:
        if player:
            player.show_content("Meeting Transcribe Error", f"Transcription failed: {e}")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        file_path = (parameters.get("file_path") or "").strip()
        if not file_path:
            return "Please provide the audio or video file path."
        summarize = bool(parameters.get("summarize", True))

        threading.Thread(
            target=_worker,
            args=(file_path, summarize, player),
            daemon=True,
        ).start()
        return f"Transcribing {Path(file_path).name} in the background."
    except Exception as e:
        return f"Meeting transcription failed: {e}"

