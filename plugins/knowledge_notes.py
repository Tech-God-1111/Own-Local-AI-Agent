"""
Notes & Knowledge Bases plugin for JARVIS (Obsidian local vault & Notion API).
"""
from __future__ import annotations

import threading
from pathlib import Path
import httpx

from core import gemini
from memory import config_manager

PLUGIN_SETTINGS = {
    "title": "Knowledge & Notes",
    "fields": [
        {"key": "obsidian_vault_path", "label": "Obsidian Vault Path"},
        {"key": "notion_api_key", "label": "Notion Integration Token", "secret": True},
    ],
}

PLUGIN = {
    "name": "knowledge_notes",
    "description": (
        "Search personal notes, draft summaries, and pull context from an "
        "Obsidian local vault or Notion workspace."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "backend": {"type": "STRING", "description": "'obsidian' or 'notion'."},
            "action": {"type": "STRING", "description": "'search' or 'summarize'."},
            "query": {"type": "STRING", "description": "Search query or topic."},
        },
        "required": ["query"],
    },
}


def _search_obsidian(vault_path: str, query: str) -> str:
    root = Path(vault_path).expanduser()
    if not root.is_dir():
        raise FileNotFoundError(f"Obsidian vault not found: {root}")
    q = query.lower()
    matches = []
    for md in root.rglob("*.md"):
        try:
            text = md.read_text(encoding="utf-8", errors="ignore")
            if q in md.name.lower() or q in text.lower():
                matches.append(f"### {md.name}\n{text[:1500]}")
                if len(matches) >= 5:
                    break
        except Exception:
            continue
    return "\n\n".join(matches) or f"No Obsidian notes matched '{query}'."


def _search_notion(token: str, query: str) -> str:
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            "https://api.notion.com/v1/search",
            headers={
                "Authorization": f"Bearer {token}",
                "Notion-Version": "2022-06-28",
                "Content-Type": "application/json",
            },
            json={"query": query, "page_size": 5},
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        lines = []
        for r in results:
            url = r.get("url", "")
            lines.append(f"- {r.get('object', 'page')} ({r.get('id', '')}): {url}")
        return "\n".join(lines) or f"No Notion pages matched '{query}'."


def _worker(backend: str, action: str, query: str, player) -> None:
    try:
        cfg = config_manager.load_config() if hasattr(config_manager, "load_config") else {}
        cfg = cfg if isinstance(cfg, dict) else {}

        if backend == "notion":
            token = cfg.get("notion_api_key", "")
            if not token:
                raise ValueError("Set 'notion_api_key' in config/api_keys.json to use Notion.")
            raw = _search_notion(token, query)
        else:
            vault = cfg.get("obsidian_vault_path", "")
            if not vault:
                raise ValueError("Set 'obsidian_vault_path' in config/api_keys.json to use Obsidian.")
            raw = _search_obsidian(vault, query)

        output = raw
        if action == "summarize":
            output = gemini.text(f"Summarize these notes for '{query}':\n\n{raw[:10000]}", tier=gemini.FAST) or raw

        if player:
            player.show_content(f"Notes ({backend})", output)
            player.write_log(f"SYS: Notes search complete ({backend})")
    except Exception as e:
        if player:
            player.show_content("Knowledge Notes", str(e))


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        query = (parameters.get("query") or "").strip()
        if not query:
            return "Please provide a search query."
        backend = (parameters.get("backend") or "obsidian").strip().lower()
        action = (parameters.get("action") or "search").strip().lower()

        threading.Thread(
            target=_worker,
            args=(backend, action, query, player),
            daemon=True,
        ).start()
        return f"Searching your {backend} notes in the background."
    except Exception as e:
        return f"Knowledge notes failed: {e}"

