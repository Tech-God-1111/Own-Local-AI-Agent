# 🤖 Own-Jarvis — Personal AI Voice & Desktop Assistant

A full-featured, real-time **AI Voice & Desktop Assistant** powered by **Google Gemini Live API**, built with a **PyQt6 futuristic HUD**, **Clap-to-Launch** background wake-up, **20 built-in system actions**, **10 extensible plugins**, and a **Phone Remote Control Dashboard**.

---

## 📸 Screenshots

| Main HUD & Voice Interface | Settings & Clap-to-Launch |
|---|---|
| ![Main HUD](assets/screenshots/Screenshot%202026-12-19%20192916.png) | ![Settings Drawer](assets/screenshots/Screenshot%202026-12-19%20225438.png) |

| System & Audio Controls | Plugins & Workspace |
|---|---|
| ![Audio & Controls](assets/screenshots/Screenshot%202026-12-19%20221628.png) | ![Plugins](assets/screenshots/Screenshot%202026-12-19%20222400.png) |

---

## ✨ Key Features

- **Real-Time Voice & Vision (`Gemini Live`)**: Low-latency bidirectional audio streaming with echo cancellation, live audio waveform HUD, and screen/camera vision support.
- **👏 Clap-to-Launch (Even When Closed)**:
  - Automatically runs a lightweight background daemon (`clap_launcher.py` via `core/clap_daemon.py`) when enabled.
  - **Double-clap** anywhere near your mic to launch JARVIS even when the app is closed, or raise/wake the window if it's minimized.
  - Easily toggle **`👏 CLAP TO LAUNCH: ON / OFF`** anytime inside **JARVIS Settings**.
- **🎙️ Wake Word & Push-to-Talk**: Optional `"Hey Jarvis"` local wake-word gating and customizable Push-to-Talk hotkey.
- **📱 Phone Remote Control Dashboard**: Built-in local HTTP/HTTPS web dashboard with QR code pairing so you can control JARVIS from your phone on the same Wi-Fi.
- **🎨 Futuristic PyQt6 HUD**: Live system metrics (CPU, RAM, GPU), activity log, content/quiz/review panels, and customizable themes.

---

## ⚙️ How It Operates (Architecture)

1. **Qt Main Thread (`ui.py` / `gui/`)**: Renders the fullscreen HUD (`MainWindow`), drawers, overlays, and live audio waveform.
2. **Asyncio Voice Session (`main.py`)**: Runs in a background thread, managing the Gemini Live WebSocket connection, mic input (`sounddevice`), speaker output, and tool calls.
3. **Worker Threads (`actions/` & `plugins/`)**: Every tool executes off the UI thread and reports back to the HUD via thread-safe `player` signals.
4. **Background Clap Daemon (`clap_launcher.py` + `core/clap_daemon.py`)**: Detached background process that listens for a double-clap and launches `main.py` on demand.

---

## 🧩 Built-in Actions (20) & Plugins (10)

### Actions (`actions/`)
- `background_tasks` — Run & monitor background tasks
- `browser_control` — Open URLs and control browser tabs
- `code_helper` — Code generation & assistance
- `computer_control` / `desktop_control` — Mouse, keyboard, and desktop automation
- `computer_settings` — Adjust system volume, brightness, Wi-Fi, etc.
- `dev_agent` — Built-in coding agent for self-editing
- `file_controller` / `file_processor` — File management and document processing
- `flight_finder` — Search flight options
- `game_updater` — Check/update games
- `open_app` — Launch installed applications
- `reminder` / `routines` — Scheduled reminders and daily briefings
- `send_message` — Messaging automation
- `video_player` / `youtube_video` — Play local videos or YouTube in the HUD
- `weather_report` — Live weather updates
- `web_search` — Web & news search
- `window_control` — Manage/switch/minimize windows

### Plugins (`plugins/`)
- `automation_bridge` — Connect external automation workflows
- `data_analyst` — Analyze datasets and generate insights
- `diagram_builder` — Build diagrams and flowcharts
- `google_workspace` — Google Workspace integration
- `knowledge_notes` — Personal knowledge & note-taking
- `meeting_transcribe` — Transcribe and summarize meetings
- `project_architect` — Project scaffolding & architecture planning
- `social_messenger` — Social messaging integration
- `task_tracker` — Track tasks and to-dos
- `web_research` — Deep web research

---

## 🚀 Setup From Scratch

### 1. Prerequisites
- **Python 3.10+** (Windows 10/11 recommended)
- **Google Gemini API Key** (from [Google AI Studio](https://aistudio.google.com/))

### 2. Clone the Repository
```bash
git clone https://github.com/prajindezaa/Own-Jarvis.git
cd Own-Jarvis
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure API Key
Run JARVIS once and enter your Gemini API key in the **Setup** overlay, or add it via `config/api_keys.json` (never commit your personal `config/api_keys.json`).

### 5. Run JARVIS
```bash
py main.py
```

---

## 🛠️ Troubleshooting

- **Microphone Error (`PaErrorCode -9999` / `MME error 1`)**:
  1. Open **Windows Settings → Privacy & security → Microphone** and enable **Microphone access** and **Let desktop apps access your microphone**.
  2. Open **Control Panel → Sound → Recording → Microphone → Properties → Advanced** and uncheck **Allow applications to take exclusive control of this device**.
- **Clap-to-Launch**: Enabled by default. Toggle it anytime in **Settings → `👏 CLAP TO LAUNCH: ON / OFF`**.
