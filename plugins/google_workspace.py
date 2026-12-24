"""
Email & Calendar Connectors plugin for JARVIS (Gmail + Google Calendar).
Requires config/credentials.json (OAuth2 desktop client) on first use.
"""
from __future__ import annotations

import datetime
import threading
from pathlib import Path

from core import gemini

PLUGIN = {
    "name": "google_workspace",
    "description": (
        "Check Google Calendar schedules, read or search Gmail, and prepare "
        "daily email & calendar briefings."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "'briefing', 'list_emails', or 'list_events'.",
            },
            "query": {"type": "STRING", "description": "Optional Gmail search query."},
        },
        "required": ["action"],
    },
}

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
]


def _get_creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    cfg_dir = Path(__file__).resolve().parent.parent / "config"
    token_path = cfg_dir / "google_token.json"
    creds_path = cfg_dir / "credentials.json"

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not creds_path.exists():
                raise FileNotFoundError(
                    f"Missing OAuth client file: {creds_path}. "
                    "Download credentials.json from Google Cloud Console and place it in config/."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _worker(action: str, query: str, player) -> None:
    try:
        from googleapiclient.discovery import build

        creds = _get_creds()
        sections = []

        if action in ("briefing", "list_events"):
            cal = build("calendar", "v3", credentials=creds)
            now = datetime.datetime.utcnow().isoformat() + "Z"
            events_res = cal.events().list(
                calendarId="primary", timeMin=now, maxResults=8, singleEvents=True, orderBy="startTime"
            ).execute()
            events = events_res.get("items", [])
            ev_lines = [
                f"- {e.get('start', {}).get('dateTime', e.get('start', {}).get('date', ''))}: {e.get('summary', '(No title)')}"
                for e in events
            ]
            sections.append("Upcoming Events:\n" + ("\n".join(ev_lines) or "No upcoming events."))

        if action in ("briefing", "list_emails"):
            gmail = build("gmail", "v1", credentials=creds)
            q = query or "is:unread"
            msgs_res = gmail.users().messages().list(userId="me", q=q, maxResults=8).execute()
            msgs = msgs_res.get("messages", [])
            mail_lines = []
            for m in msgs:
                detail = gmail.users().messages().get(
                    userId="me", id=m["id"], format="metadata", metadataHeaders=["From", "Subject"]
                ).execute()
                hdrs = {h["name"]: h["value"] for h in detail.get("payload", {}).get("headers", [])}
                mail_lines.append(f"- {hdrs.get('From', 'Unknown')}: {hdrs.get('Subject', '(No subject)')}")
            sections.append("Emails:\n" + ("\n".join(mail_lines) or "No matching emails."))

        raw = "\n\n".join(sections)
        summary = gemini.text(f"Summarize this briefing concisely:\n\n{raw}", tier=gemini.FAST) or raw
        if player:
            player.show_content("Google Workspace", summary)
            player.write_log("SYS: Google Workspace briefing ready.")
    except Exception as e:
        if player:
            player.show_content("Google Workspace", str(e))


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        action = (parameters.get("action") or "briefing").strip().lower()
        query = (parameters.get("query") or "").strip()

        threading.Thread(
            target=_worker,
            args=(action, query, player),
            daemon=True,
        ).start()
        return "Checking your Google Workspace in the background."
    except Exception as e:
        return f"Google Workspace failed: {e}"

