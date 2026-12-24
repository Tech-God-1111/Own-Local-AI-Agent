"""
Social & Messaging Control Plugin for JARVIS (Desktop Apps Only).

Controls the Windows WhatsApp and Instagram desktop apps directly using
URI schemes + pyautogui/pyperclip (no web browser).

Supports:
  • send         — write & send a message in the desktop app
  • call         — open chat to start a call
  • video_call   — open chat to start a video call
  • schedule     — schedule a message after delay_seconds
  • open_profile — open the app or profile
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
import urllib.parse

import pyautogui
import pyperclip

from memory import config_manager

PLUGIN_SETTINGS = {
    "title": "Social & Messaging (WhatsApp / Instagram Apps)",
    "fields": [
        {"key": "instagram_profile_url", "label": "Instagram Username or Profile URL"},
        {"key": "whatsapp_country_code", "label": "WhatsApp Default Country Code (e.g. +91)"},
    ],
}

PLUGIN = {
    "name": "social_messenger",
    "description": (
        "Control the WhatsApp and Instagram desktop apps: send/write messages, "
        "schedule messages, or open chats/profiles."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "platform": {
                "type": "STRING",
                "description": "'whatsapp' or 'instagram'.",
            },
            "action": {
                "type": "STRING",
                "description": "'send', 'call', 'video_call', 'schedule', or 'open_profile'.",
            },
            "recipient": {
                "type": "STRING",
                "description": "Contact name, phone number, or @username.",
            },
            "message": {
                "type": "STRING",
                "description": "Message text to send or schedule.",
            },
            "delay_seconds": {
                "type": "INTEGER",
                "description": "Delay in seconds for 'schedule' action.",
            },
        },
        "required": ["platform", "action"],
    },
}


def _get_cfg() -> dict:
    cfg = config_manager.load_config() if hasattr(config_manager, "load_config") else {}
    return cfg if isinstance(cfg, dict) else {}


def _open_uri(uri: str) -> None:
    if os.name == "nt":
        os.startfile(uri)  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", uri])


def _paste_and_send(text: str) -> None:
    pyperclip.copy(text)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.3)
    pyautogui.press("enter")


def _run_whatsapp_app(action: str, recipient: str, message: str, cfg: dict) -> str:
    digits = "".join(c for c in recipient if c.isdigit() or c == "+")
    is_phone = len(digits.lstrip("+")) >= 7 and digits.lstrip("+").isdigit()

    if action == "send" and is_phone:
        cc = (cfg.get("whatsapp_country_code") or "").strip()
        phone = digits if digits.startswith("+") else f"{cc}{digits}"
        encoded = urllib.parse.quote(message)
        _open_uri(f"whatsapp://send?phone={phone.lstrip('+')}&text={encoded}")
        time.sleep(2.5)
        pyautogui.press("enter")
        return f"Sent WhatsApp message to {phone} via WhatsApp app."

    _open_uri("whatsapp:")
    time.sleep(2.0)

    if recipient:
        pyautogui.hotkey("ctrl", "f")
        time.sleep(0.4)
        pyperclip.copy(recipient)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(1.2)
        pyautogui.press("enter")
        time.sleep(0.8)

    if action == "send" and message:
        _paste_and_send(message)
        return f"Sent WhatsApp message to {recipient or 'current chat'} via WhatsApp app."

    return f"Opened WhatsApp app ({action}) for {recipient or 'home'}."


def _run_instagram_app(action: str, recipient: str, message: str, cfg: dict) -> str:
    _open_uri("instagram:")
    time.sleep(2.5)

    if action == "send" and message:
        _paste_and_send(message)
        return f"Sent Instagram message via Instagram app."

    return f"Opened Instagram app ({action})."


def _worker(platform: str, action: str, recipient: str, message: str, player) -> None:
    try:
        cfg = _get_cfg()
        if platform == "instagram":
            result = _run_instagram_app(action, recipient, message, cfg)
        else:
            result = _run_whatsapp_app(action, recipient, message, cfg)

        if player:
            player.show_content(f"{platform.title()} App ({action})", result)
            player.write_log(f"SYS: {result}")
    except Exception as e:
        if player:
            player.show_content("Social Messenger Error", f"{platform} {action} failed: {e}")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        platform = (parameters.get("platform") or "whatsapp").strip().lower()
        if platform not in ("whatsapp", "instagram"):
            return "Only WhatsApp and Instagram desktop apps are enabled."
        action = (parameters.get("action") or "send").strip().lower()
        recipient = (parameters.get("recipient") or "").strip()
        message = (parameters.get("message") or "").strip()
        delay_seconds = int(parameters.get("delay_seconds") or 0)

        if action == "schedule":
            if delay_seconds <= 0:
                delay_seconds = 60
            threading.Timer(
                delay_seconds,
                _worker,
                args=(platform, "send", recipient, message, player),
            ).start()
            return f"Scheduled {platform} app message to {recipient or 'contact'} in {delay_seconds} seconds."

        threading.Thread(
            target=_worker,
            args=(platform, action, recipient, message, player),
            daemon=True,
        ).start()
        return f"Running {platform} {action} in the desktop app."
    except Exception as e:
        return f"Social messenger failed: {e}"
