"""
Task & Project Trackers plugin for JARVIS (Todoist / Trello / Asana).
"""
from __future__ import annotations

import threading
import httpx

from memory import config_manager

PLUGIN_SETTINGS = {
    "title": "Task Tracker",
    "fields": [
        {"key": "todoist_api_key", "label": "Todoist API Token", "secret": True},
        {"key": "trello_api_key", "label": "Trello API Key", "secret": True},
        {"key": "trello_token", "label": "Trello Token", "secret": True},
        {"key": "trello_list_id", "label": "Trello List ID"},
        {"key": "asana_token", "label": "Asana Personal Access Token", "secret": True},
        {"key": "asana_workspace_gid", "label": "Asana Workspace GID"},
        {"key": "asana_project_gid", "label": "Asana Project GID"},
    ],
}

PLUGIN = {
    "name": "task_tracker",
    "description": (
        "Capture action items and list pending tasks in Todoist, Trello, or Asana."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "provider": {"type": "STRING", "description": "'todoist', 'trello', or 'asana'."},
            "action": {"type": "STRING", "description": "'list' or 'add'."},
            "title": {"type": "STRING", "description": "Task title (required for 'add')."},
        },
        "required": ["action"],
    },
}


def _todoist(token: str, action: str, title: str) -> str:
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(timeout=20.0, headers=headers) as client:
        if action == "add":
            r = client.post("https://api.todoist.com/rest/v2/tasks", json={"content": title})
            r.raise_for_status()
            return f"Added Todoist task: {title}"
        r = client.get("https://api.todoist.com/rest/v2/tasks")
        r.raise_for_status()
        tasks = r.json()[:15]
        return "\n".join(f"- {t.get('content', '')}" for t in tasks) or "No active Todoist tasks."


def _asana(token: str, action: str, title: str, cfg: dict) -> str:
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(timeout=20.0, headers=headers) as client:
        if action == "add":
            workspace = cfg.get("asana_workspace_gid", "")
            if not workspace:
                raise ValueError("Set 'asana_workspace_gid' in config/api_keys.json.")
            r = client.post(
                "https://app.asana.com/api/1.0/tasks",
                json={"data": {"name": title, "workspace": workspace}},
            )
            r.raise_for_status()
            return f"Added Asana task: {title}"
        project = cfg.get("asana_project_gid", "")
        if not project:
            raise ValueError("Set 'asana_project_gid' in config/api_keys.json.")
        r = client.get(f"https://app.asana.com/api/1.0/projects/{project}/tasks")
        r.raise_for_status()
        tasks = r.json().get("data", [])[:15]
        return "\n".join(f"- {t.get('name', '')}" for t in tasks) or "No Asana tasks."


def _trello(cfg: dict, action: str, title: str) -> str:
    key = cfg.get("trello_api_key", "")
    token = cfg.get("trello_token", "")
    list_id = cfg.get("trello_list_id", "")
    if not (key and token and list_id):
        raise ValueError("Set 'trello_api_key', 'trello_token', and 'trello_list_id' in config/api_keys.json.")
    params = {"key": key, "token": token}
    with httpx.Client(timeout=20.0) as client:
        if action == "add":
            r = client.post("https://api.trello.com/1/cards", params={**params, "idList": list_id, "name": title})
            r.raise_for_status()
            return f"Added Trello card: {title}"
        r = client.get(f"https://api.trello.com/1/lists/{list_id}/cards", params=params)
        r.raise_for_status()
        cards = r.json()[:15]
        return "\n".join(f"- {c.get('name', '')}" for c in cards) or "No Trello cards."


def _worker(provider: str, action: str, title: str, player) -> None:
    try:
        cfg = config_manager.load_config() if hasattr(config_manager, "load_config") else {}
        cfg = cfg if isinstance(cfg, dict) else {}

        if provider == "asana":
            token = cfg.get("asana_token", "")
            if not token:
                raise ValueError("Set 'asana_token' in config/api_keys.json.")
            out = _asana(token, action, title, cfg)
        elif provider == "trello":
            out = _trello(cfg, action, title)
        else:
            token = cfg.get("todoist_api_key", "")
            if not token:
                raise ValueError("Set 'todoist_api_key' in config/api_keys.json.")
            out = _todoist(token, action, title)

        if player:
            player.show_content(f"Tasks ({provider})", out)
            player.write_log(f"SYS: Task tracker ({provider}) updated.")
    except Exception as e:
        if player:
            player.show_content("Task Tracker", str(e))


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        provider = (parameters.get("provider") or "todoist").strip().lower()
        action = (parameters.get("action") or "list").strip().lower()
        title = (parameters.get("title") or "").strip()
        if action == "add" and not title:
            return "Please provide a task title to add."

        threading.Thread(
            target=_worker,
            args=(provider, action, title, player),
            daemon=True,
        ).start()
        return f"Updating {provider} tasks in the background."
    except Exception as e:
        return f"Task tracker failed: {e}"

