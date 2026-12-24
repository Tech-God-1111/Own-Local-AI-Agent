"""
Data Analysis & Dashboards plugin for JARVIS.
Analyzes CSV, Excel (.xlsx), JSON files, or YouTube video transcripts.
"""
from __future__ import annotations

import csv
import json
import re
import threading
from pathlib import Path

import numpy as np
import openpyxl

from core import gemini

PLUGIN = {
    "name": "data_analyst",
    "description": (
        "Analyze CSV, Excel (.xlsx), JSON data files, or YouTube video transcripts "
        "and answer questions or summarize key trends."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "source": {"type": "STRING", "description": "File path or YouTube URL."},
            "question": {"type": "STRING", "description": "Analysis question or goal."},
        },
        "required": ["source"],
    },
}


def _extract_youtube_id(url: str) -> str | None:
    m = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def _load_source(source: str) -> str:
    yt_id = _extract_youtube_id(source)
    if yt_id:
        from youtube_transcript_api import YouTubeTranscriptApi
        entries = YouTubeTranscriptApi().fetch(yt_id)
        return " ".join(getattr(e, "text", str(e)) for e in entries)

    p = Path(source).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")

    ext = p.suffix.lower()
    if ext == ".csv":
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            rows = list(csv.reader(f))
        return "\n".join(", ".join(r) for r in rows[:200])
    if ext in (".xlsx", ".xlsm"):
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        ws = wb.active
        lines = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i >= 200:
                break
            lines.append(", ".join("" if v is None else str(v) for v in row))
        wb.close()
        return "\n".join(lines)
    if ext == ".json":
        data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        if isinstance(data, list) and data and all(isinstance(x, (int, float)) for x in data):
            arr = np.array(data, dtype=float)
            return f"count={arr.size}, mean={arr.mean():.4f}, min={arr.min():.4f}, max={arr.max():.4f}"
        return json.dumps(data, indent=2)[:10000]

    return p.read_text(encoding="utf-8", errors="replace")[:10000]


def _worker(source: str, question: str, player) -> None:
    try:
        raw = _load_source(source)
        prompt = (
            f"Question: {question}\n\nData:\n{raw[:12000]}"
            if question
            else f"Analyze this data and summarize the top insights and trends:\n\n{raw[:12000]}"
        )
        analysis = gemini.text(prompt, tier=gemini.SMART) or raw[:2500]
        if player:
            player.show_content("Data Analysis", analysis)
            player.write_log(f"SYS: Data analysis complete for {source}")
    except Exception as e:
        if player:
            player.show_content("Data Analysis Error", f"Failed to analyze {source}: {e}")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        source = (parameters.get("source") or "").strip()
        if not source:
            return "Please provide a file path or YouTube URL to analyze."
        question = (parameters.get("question") or "").strip()

        threading.Thread(
            target=_worker,
            args=(source, question, player),
            daemon=True,
        ).start()
        return "Running data analysis in the background."
    except Exception as e:
        return f"Data analysis failed: {e}"

