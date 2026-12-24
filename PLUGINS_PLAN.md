# JARVIS (MARK LVIII) — Plugin Architecture & Implementation Plan

This document outlines the architecture, file structure, data flow, and implementation plan for adding 8 production-ready plugins to JARVIS, following the rules in [AGENTS.md](AGENTS.md).

---

## 1. Architecture & Execution Flow

Every plugin lives in `plugins/<name>.py`, exports a `PLUGIN` schema dictionary and a `run(parameters, player, session_memory)` function, and is **auto-discovered** by `core/plugin_loader.py` on startup.

```mermaid
flowchart LR
    User["User Voice / Text"] --> Main["main.py (Asyncio AudioLoop)"]
    Main --> Loader["core/plugin_loader.py"]
    Loader --> Plugin["plugins/<name>.py (Worker Thread)"]
    Plugin --> Thread["threading.Thread (Slow I/O / API)"]
    Thread --> Gemini["core/gemini.py (FAST / SMART)"]
    Thread --> Config["memory/config_manager.py (API Keys)"]
    Thread --> Player["player (JarvisUI Thread-Safe Signals)"]
    Player --> GUI["gui/window.py (Qt Main Thread)"]
```

### Core Rules (from `AGENTS.md`)
- **Non-blocking `run()`**: Returns a short spoken summary within a few seconds; heavy network/file/AI work runs on a `threading.Thread`.
- **Thread-safe UI**: Plugins never import or touch PyQt6 widgets directly; they only call `player.write_log()`, `player.show_content()`, `player.show_review()`, etc. (and always handle `player=None`).
- **Safe LLM calls**: All model calls go through `core.gemini.text()` or `core.gemini.as_json()` with `None` fallbacks.
- **No new heavy dependencies**: Uses libraries already in `requirements.txt` (`httpx`, `playwright`, `beautifulsoup4`, `openpyxl`, `numpy`, `google-api-python-client`, `youtube-transcript-api`, `sounddevice`).

---

## 2. Planned File Structure

```text
Mark-LVIII-main/
├── plugins/
│   ├── _template.py              # Existing plugin template
│   ├── web_research.py           # 1. Browser & Web Search (Playwright / Firecrawl)
│   ├── meeting_transcribe.py     # 2. Voice & Transcription (Whisper / Gemini)
│   ├── data_analyst.py           # 3. Data Analysis & Dashboards (Excel/CSV/Video)
│   ├── diagram_builder.py        # 4. Visuals & Diagrams (Excalidraw / Mermaid)
│   ├── google_workspace.py       # 5. Email & Calendar (Gmail + Google Calendar)
│   ├── knowledge_notes.py        # 6. Notes & Knowledge Bases (Obsidian / Notion)
│   ├── task_tracker.py           # 7. Task & Project Trackers (Todoist / Trello / Asana)
│   └── automation_bridge.py      # 8. Messaging & Automation (Slack / WhatsApp / n8n)
```

---

## 3. Plugin Specifications

### 1. Browser & Web Search — `plugins/web_research.py`
- **Purpose:** Pulls full web page content, bypasses basic JS-rendered blockers, and automates page extraction.
- **Tools/Libraries:** `playwright` (headless Chromium), `httpx`, `beautifulsoup4`, optional Firecrawl API.
- **Parameters:** `url` (str), `goal` (str, optional extraction/summary instruction), `use_browser` (bool).
- **Flow:**
  1. Fetches page via `httpx` + `BeautifulSoup` (fast path) or `playwright` (JS-rendered/blocked path), or Firecrawl if API key is set.
  2. Summarizes/extracts via `core.gemini.text()`.
  3. Displays clean result in `player.show_content("Web Research", result)`.

### 2. Voice & Transcription — `plugins/meeting_transcribe.py`
- **Purpose:** Transcribes audio/video recordings or meeting clips and generates structured meeting notes.
- **Tools/Libraries:** `providers/stt_whisper.py` (local Whisper) or `core.gemini` fallback. *(ElevenLabs TTS is already available in `providers/tts_elevenlabs.py`.)*
- **Parameters:** `file_path` (str), `summarize` (bool).
- **Flow:**
  1. Runs transcription on a background thread.
  2. Extracts key decisions and action items via `core.gemini`.
  3. Displays transcript & summary via `player.show_content("Meeting Notes", ...)`.

### 3. Data Analysis & Dashboards — `plugins/data_analyst.py`
- **Purpose:** Runs number crunching on CSV/Excel/JSON files, builds summary tables/charts, and analyzes YouTube/video transcripts.
- **Tools/Libraries:** `openpyxl`, `numpy`, `pdfplumber`, `youtube-transcript-api`.
- **Parameters:** `source` (file path or YouTube URL), `question` (str).
- **Flow:**
  1. Loads data (`openpyxl`/`csv`/`json`) or video transcript (`youtube_transcript_api`).
  2. Computes stats with `numpy` and sends summary/question to `core.gemini`.
  3. Displays structured findings via `player.show_content()` or `player.show_review()`.

### 4. Visuals & Diagrams — `plugins/diagram_builder.py`
- **Purpose:** Turns ideas or workflows into editable `.excalidraw` flowcharts or Mermaid diagrams.
- **Tools/Libraries:** `json`, `core.gemini.as_json()`.
- **Parameters:** `topic` (str), `format` (`"excalidraw"` | `"mermaid"`), `output_path` (str, optional).
- **Flow:**
  1. Uses `core.gemini.as_json()` to generate nodes and edges.
  2. Builds a valid `.excalidraw` JSON file (or `.mmd` Mermaid file) and saves it.
  3. Shows the diagram summary/preview in `player.show_content()`.

### 5. Email & Calendar Connectors — `plugins/google_workspace.py`
- **Purpose:** Checks Google Calendar schedules, reads/searches Gmail, and prepares daily briefings.
- **Tools/Libraries:** `google-api-python-client`, `google-auth-oauthlib`, `google-auth-httplib2`.
- **Parameters:** `action` (`"briefing"` | `"list_emails"` | `"list_events"` | `"create_event"`), `query` (str, optional).
- **Setup Required:** User places OAuth `credentials.json` in `config/` (first run opens browser to authorize).
- **Flow:**
  1. Authenticates via OAuth2 token cached in `config/`.
  2. Fetches unread emails / upcoming events and summarizes via `core.gemini`.
  3. Displays in `player.show_content("Daily Briefing", ...)`.

### 6. Notes & Knowledge Bases — `plugins/knowledge_notes.py`
- **Purpose:** Searches personal notes, drafts summaries, and pulls context from Obsidian or Notion.
- **Tools/Libraries:** `pathlib` (Obsidian local `.md` vault), `httpx` (Notion REST API).
- **Parameters:** `backend` (`"obsidian"` | `"notion"`), `action` (`"search"` | `"summarize"` | `"create"`), `query` (str), `content` (str, optional).
- **Flow:**
  1. Searches `.md` files in the configured Obsidian vault or queries Notion's `/v1/search` endpoint.
  2. Synthesizes relevant context via `core.gemini` and shows it in `player.show_content()`.

### 7. Task & Project Trackers — `plugins/task_tracker.py`
- **Purpose:** Captures action items and surfaces pending or blocked tasks.
- **Tools/Libraries:** `httpx` (Todoist / Trello / Asana REST APIs).
- **Parameters:** `provider` (`"todoist"` | `"trello"` | `"asana"`), `action` (`"list"` | `"add"` | `"complete"`), `title` (str, optional).
- **Flow:**
  1. Calls the selected provider's REST API using the token from `memory/config_manager.py`.
  2. Returns spoken confirmation and displays task list in `player.show_content()`.

### 8. Messaging & Automation — `plugins/automation_bridge.py`
- **Purpose:** Sends messages to Slack/WhatsApp and triggers n8n multi-app automation workflows.
- **Tools/Libraries:** `httpx` (Slack & n8n webhooks), `actions/send_message.py` (WhatsApp).
- **Parameters:** `target` (`"slack"` | `"n8n"` | `"whatsapp"`), `message` / `payload` (str or dict), `recipient` (str, optional).
- **Flow:**
  1. Dispatches webhook POST (`httpx`) or delegates to `actions/send_message.py`.
  2. Logs delivery status via `player.write_log()`.

---

## 4. Uses & Voice/Text Examples

| # | Plugin | Primary Uses | Example Voice / Text Commands |
|---|---|---|---|
| 1 | `web_research` | Deep web scraping, reading JS-heavy pages, bypassing basic blockers, summarizing articles | *"Jarvis, read this article and summarize the key points: https://..."* <br> *"Pull the pricing table from example.com using the browser."* |
| 2 | `meeting_transcribe` | Transcribing recorded meetings/lectures, extracting decisions & action items | *"Jarvis, transcribe `meeting.mp3` and list the action items."* <br> *"Summarize the audio recording on my Desktop."* |
| 3 | `data_analyst` | Analyzing Excel/CSV spreadsheets, computing stats, summarizing YouTube videos | *"Jarvis, analyze `sales_2026.xlsx` and tell me the top 3 trends."* <br> *"Summarize this YouTube video: https://youtube.com/watch?v=..."* |
| 4 | `diagram_builder` | Turning ideas or code workflows into editable Excalidraw or Mermaid diagrams | *"Jarvis, create an Excalidraw flowchart for a user login & OAuth flow."* <br> *"Draw a Mermaid architecture diagram for my microservices."* |
| 5 | `google_workspace` | Checking daily schedule, reading/searching Gmail, creating calendar events | *"Jarvis, give me my morning email and calendar briefing."* <br> *"Schedule a team sync tomorrow at 3 PM on Google Calendar."* |
| 6 | `knowledge_notes` | Searching personal Obsidian/Notion notes, drafting summaries, pulling context | *"Jarvis, search my Obsidian notes for 'deployment checklist'."* <br> *"Save a summary of this topic to my Notion workspace."* |
| 7 | `task_tracker` | Capturing action items, listing overdue/blocked tasks in Todoist/Trello/Asana | *"Jarvis, add 'Review PR #42' to my Todoist."* <br> *"What tasks are currently blocked or overdue?"* |
| 8 | `automation_bridge` | Sending Slack/WhatsApp updates, triggering n8n multi-app workflows | *"Jarvis, send 'Build succeeded' to the #dev Slack channel."* <br> *"Trigger my n8n daily backup workflow."* |

---

## 5. Configuration & Secrets

All optional API keys/tokens (Firecrawl, Notion, Todoist, Trello, Asana, Slack webhook, n8n webhook, Obsidian vault path) will be read through `memory/config_manager.py` (backed by `config/api_keys.json`) so no secrets are hardcoded.

---

Say **"start"** when you're ready to begin implementing these plugins.

