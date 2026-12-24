"""
Messaging & Automation plugin for JARVIS (Slack, n8n webhooks, WhatsApp).
"""
from __future__ import annotations

import threading
import httpx

from memory import config_manager

PLUGIN_SETTINGS = {
    "title": "Automation Bridge",
    "fields": [
        {"key": "slack_webhook_url", "label": "Slack Webhook URL", "secret": True},
        {"key": "n8n_webhook_url", "label": "n8n Webhook URL", "secret": True},
    ],
}

PLUGIN = {
    "name": "automation_bridge",
    "description": (
        "Send messages to Slack or WhatsApp, or trigger n8n multi-app automation workflows."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "target": {"type": "STRING", "description": "'slack', 'n8n', or 'whatsapp'."},
            "message": {"type": "STRING", "description": "Message text or payload summary."},
            "recipient": {"type": "STRING", "description": "Optional recipient (for WhatsApp)."},
        },
        "required": ["target", "message"],
    },
}


def _worker(target: str, message: str, recipient: str, player) -> None:
    try:
        cfg = config_manager.load_config() if hasattr(config_manager, "load_config") else {}
        cfg = cfg if isinstance(cfg, dict) else {}

        if target == "slack":
            url = cfg.get("slack_webhook_url", "")
            if not url:
                raise ValueError("Set 'slack_webhook_url' in config/api_keys.json.")
            with httpx.Client(timeout=15.0) as client:
                r = client.post(url, json={"text": message})
                r.raise_for_status()
            msg = "Sent message to Slack."
        elif target == "n8n":
            url = cfg.get("n8n_webhook_url", "")
            if not url:
                raise ValueError("Set 'n8n_webhook_url' in config/api_keys.json.")
            with httpx.Client(timeout=20.0) as client:
                r = client.post(url, json={"message": message, "source": "jarvis"})
                r.raise_for_status()
            msg = "Triggered n8n workflow."
        elif target == "whatsapp":
            from actions.send_message import send_message
            res = send_message({"recipient": recipient, "message": message, "platform": "whatsapp"}, player=player)
            msg = str(res)
        else:
            msg = f"Unknown automation target: {target}"

        if player:
            player.write_log(f"SYS: {msg}")
            player.show_content("Automation Bridge", msg)
    except Exception as e:
        if player:
            player.show_content("Automation Bridge", str(e))


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        target = (parameters.get("target") or "").strip().lower()
        message = (parameters.get("message") or "").strip()
        recipient = (parameters.get("recipient") or "").strip()
        if not target or not message:
            return "Please specify a target ('slack', 'n8n', or 'whatsapp') and a message."

        threading.Thread(
            target=_worker,
            args=(target, message, recipient, player),
            daemon=True,
        ).start()
        return f"Sending to {target} in the background."
    except Exception as e:
        return f"Automation bridge failed: {e}"

