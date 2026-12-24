"""
Full-Stack Coding & Redesign System for JARVIS.

Supports:
  • Creating apps, websites, 3D websites (Three.js/WebGL), and full-stack
    projects from scratch in an empty folder (defaults to Desktop/JarvisProjects).
  • Redesigning and upgrading existing project folders (UI/UX, backend, structure).
  • Automatic dependency installation (pip / npm), syntax checks, and live preview.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

import httpx

from core import gemini
from memory import config_manager

DEFAULT_PROJECTS_DIR = (
    Path("D:/JarvisProjects") if Path("D:/").exists() else Path.home() / "Desktop" / "JarvisProjects"
)

PLUGIN_SETTINGS = {
    "title": "Project Architect (Coding System)",
    "fields": [
        {"key": "projects_dir", "label": "Default Projects Folder"},
        {"key": "anthropic_api_key", "label": "Claude (Anthropic) API Key (optional)", "secret": True},
        {"key": "figma_access_token", "label": "Figma Access Token (optional)", "secret": True},
        {"key": "github_token", "label": "GitHub Token (optional, for private repos)", "secret": True},
    ],
}

PLUGIN = {
    "name": "project_architect",
    "description": (
        "Full coding system: create a new app, website, 3D website, or full-stack "
        "project from scratch, OR redesign/upgrade an existing project folder with "
        "modern UI/UX, backend connections, dependency install, and live preview."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "mode": {
                "type": "STRING",
                "description": "'create' (from scratch) or 'redesign' (upgrade existing folder).",
            },
            "project_type": {
                "type": "STRING",
                "description": "'website', '3d_website', 'fullstack', or 'app'.",
            },
            "prompt": {
                "type": "STRING",
                "description": "Detailed description of what to build or redesign.",
            },
            "project_name": {
                "type": "STRING",
                "description": "Short folder name for new projects.",
            },
            "folder_path": {
                "type": "STRING",
                "description": "Optional custom target folder path.",
            },
            "auto_preview": {
                "type": "BOOLEAN",
                "description": "Install deps, run checks, and open preview (default True).",
            },
        },
        "required": ["prompt"],
    },
}


def _slug(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip()).strip("-")
    return s or "jarvis-project"


def _resolve_folder(project_name: str, folder_path: str) -> Path:
    if folder_path:
        return Path(folder_path).expanduser().resolve()
    cfg = config_manager.load_config() if hasattr(config_manager, "load_config") else {}
    base = cfg.get("projects_dir", "") if isinstance(cfg, dict) else ""
    root = Path(base).expanduser() if base else DEFAULT_PROJECTS_DIR
    return (root / _slug(project_name)).resolve()


def _scan_existing(folder: Path) -> str:
    if not folder.exists():
        return ""
    skip = {"node_modules", ".git", "__pycache__", ".venv", "venv", "dist", "build"}
    snippets = []
    for p in sorted(folder.rglob("*")):
        if any(part in skip for part in p.parts):
            continue
        if p.is_file() and p.stat().st_size < 60_000:
            rel = p.relative_to(folder)
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
                snippets.append(f"--- {rel} ---\n{text[:2500]}")
            except Exception:
                continue
        if len(snippets) >= 20:
            break
    return "\n\n".join(snippets)


def _plan_project(mode: str, ptype: str, prompt: str, existing_ctx: str) -> dict:
    system_guidance = (
        "You are a senior full-stack architect and UI/UX designer. "
        "Design a complete, production-ready project with modern, responsive UI/UX, "
        "clean typography, smooth animations, accessible contrast, and real backend/API wiring where needed. "
        "For '3d_website', use Three.js (CDN ESM or npm) with lighting, OrbitControls, and interactive 3D elements. "
        "For 'fullstack', include a FastAPI (Python) or Express backend + frontend. "
        "Return ONLY valid JSON with keys: "
        '{"summary": str, "files": [{"path": "relative/path", "purpose": str}], '
        '"run_command": str, "entry_html": str}'
    )
    user_msg = (
        f"Mode: {mode}\nProject Type: {ptype}\nRequest: {prompt}\n"
        + (f"\nExisting files:\n{existing_ctx[:12000]}" if existing_ctx else "")
    )
    plan = gemini.as_json(f"{system_guidance}\n\n{user_msg}", tier=gemini.SMART)
    if not isinstance(plan, dict) or not plan.get("files"):
        return {
            "summary": f"Starter {ptype} for: {prompt}",
            "files": [
                {"path": "index.html", "purpose": "Main responsive page"},
                {"path": "styles.css", "purpose": "Modern UI/UX stylesheet"},
                {"path": "app.js", "purpose": "Interactive client logic"},
            ],
            "run_command": "",
            "entry_html": "index.html",
        }
    return plan


DESIGN_SYSTEM_GUIDE = """
UI/UX & Engineering Standards (MUST FOLLOW):
1. Typography & Theme: Load Google Fonts (Inter + Space Grotesk). Define CSS custom properties (--bg, --surface, --primary, --accent, --text, --muted, --border, --radius) with high-contrast, modern dark/light styling.
2. Layout & Responsiveness: Use CSS Grid & Flexbox, generous whitespace, responsive breakpoints (@media max-width: 768px), sticky glassmorphic navbar, and crisp card hierarchy.
3. Interactivity & Polish: Smooth CSS transitions, hover lift/glow micro-interactions, accessible buttons, and clean inline SVG icons (no broken image URLs).
4. 3D Websites: Use Three.js ESM CDN (https://unpkg.com/three@0.160.0/build/three.module.js) with OrbitControls, ambient + directional/point lighting, smooth resize handling, and interactive animation.
5. Dashboards/Apps: Include KPI cards, interactive Chart.js or SVG charts, search/filter controls, and clean state management.
"""


def _fetch_github_context(prompt: str, token: str = "") -> str:
    """Fetch README/file context if a GitHub URL is mentioned in the prompt."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "jarvis-project-architect"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    # 1. Direct file/blob URL -> fetch raw content
    blob = re.search(r"https?://github\.com/([^/\s]+)/([^/\s]+)/blob/([^/\s]+)/([^\s]+)", prompt)
    if blob:
        owner, repo, branch, path = blob.groups()
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
        try:
            with httpx.Client(timeout=15.0, headers=headers) as client:
                r = client.get(raw_url)
                r.raise_for_status()
                return f"GitHub File ({owner}/{repo}/{path}):\n{r.text[:8000]}"
        except Exception:
            return ""

    # 2. Repo URL -> fetch README + top-level tree
    repo_m = re.search(r"https?://github\.com/([^/\s]+)/([^/\s#?]+)", prompt)
    if not repo_m:
        return ""
    owner, repo = repo_m.group(1), repo_m.group(2).removesuffix(".git")
    try:
        with httpx.Client(timeout=15.0, headers=headers) as client:
            r = client.get(f"https://api.github.com/repos/{owner}/{repo}/readme")
            readme = ""
            if r.status_code == 200:
                dl = r.json().get("download_url")
                if dl:
                    readme = client.get(dl).text[:6000]
            tree_r = client.get(f"https://api.github.com/repos/{owner}/{repo}/contents")
            files = [f.get("name", "") for f in tree_r.json()] if tree_r.status_code == 200 and isinstance(tree_r.json(), list) else []
            return f"GitHub Repo ({owner}/{repo}) Files: {', '.join(files[:20])}\n\nREADME:\n{readme}"
    except Exception:
        return ""


def _fetch_figma_context(figma_url: str, token: str) -> str:
    if not figma_url or not token:
        return ""
    m = re.search(r"figma\.com/(?:file|design)/([a-zA-Z0-9]+)", figma_url)
    if not m:
        return ""
    file_key = m.group(1)
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(
                f"https://api.figma.com/v1/files/{file_key}?depth=2",
                headers={"X-Figma-Token": token},
            )
            r.raise_for_status()
            data = r.json()
            name = data.get("name", "Figma Design")
            pages = [c.get("name", "") for c in (data.get("document", {}).get("children") or [])]
            return f"Figma File: {name}, Pages: {', '.join(pages[:6])}"
    except Exception:
        return ""


def _generate_with_claude(prompt: str, api_key: str) -> str:
    try:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": "claude-3-5-sonnet-20241022",
                    "max_tokens": 4096,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            r.raise_for_status()
            parts = r.json().get("content") or []
            return "".join(p.get("text", "") for p in parts if p.get("type") == "text")
    except Exception:
        return ""


def _write_file_content(
    folder: Path, rel_path: str, purpose: str, prompt: str, ptype: str, existing_ctx: str, claude_key: str = ""
) -> None:
    target = (folder / rel_path).resolve()
    if not str(target).startswith(str(folder)):
        return  # prevent path traversal

    gen_prompt = (
        f"Write the COMPLETE, production-ready code for `{rel_path}` ({purpose}).\n"
        f"Project type: {ptype}\nGoal: {prompt}\n"
        f"{DESIGN_SYSTEM_GUIDE}\n"
        + (f"Existing context:\n{existing_ctx[:6000]}\n" if existing_ctx else "")
        + "Output ONLY the raw file contents with no markdown fences."
    )
    code = _generate_with_claude(gen_prompt, claude_key) if claude_key else ""
    if not code:
        code = gemini.text(gen_prompt, tier=gemini.SMART) or ""
    # Strip accidental markdown code fences
    code = re.sub(r"^```[a-zA-Z0-9_-]*\n", "", code.strip())
    code = re.sub(r"\n```$", "", code)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(code, encoding="utf-8")


def _install_and_verify(folder: Path, entry_html: str, player) -> str:
    notes = []
    req = folder / "requirements.txt"
    if req.exists():
        r = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", str(req)],
            cwd=str(folder), capture_output=True, text=True, timeout=180,
        )
        notes.append("pip install: OK" if r.returncode == 0 else f"pip install: {r.stderr[:200]}")

    pkg = folder / "package.json"
    if pkg.exists():
        r = subprocess.run(
            ["npm", "install"],
            cwd=str(folder), capture_output=True, text=True, shell=(os.name == "nt"), timeout=180,
        )
        notes.append("npm install: OK" if r.returncode == 0 else f"npm install: {r.stderr[:200]}")

    # Syntax-check generated Python files
    py_files = list(folder.rglob("*.py"))
    if py_files:
        r = subprocess.run(
            [sys.executable, "-m", "py_compile", *[str(f) for f in py_files[:20]]],
            capture_output=True, text=True,
        )
        notes.append("Python syntax: OK" if r.returncode == 0 else f"Python syntax error: {r.stderr[:200]}")

    # Open preview if entry HTML exists
    if entry_html and (folder / entry_html).exists():
        webbrowser.open((folder / entry_html).as_uri())
        notes.append(f"Opened preview: {entry_html}")

    return "\n".join(notes)


def _worker(mode: str, ptype: str, prompt: str, project_name: str, folder_path: str, auto_preview: bool, player) -> None:
    try:
        cfg = config_manager.load_config() if hasattr(config_manager, "load_config") else {}
        cfg = cfg if isinstance(cfg, dict) else {}
        claude_key = cfg.get("anthropic_api_key", "")
        figma_token = cfg.get("figma_access_token", "")
        github_token = cfg.get("github_token", "")

        folder = _resolve_folder(project_name, folder_path)
        folder.mkdir(parents=True, exist_ok=True)
        existing_ctx = _scan_existing(folder) if mode == "redesign" else ""
        figma_ctx = _fetch_figma_context(prompt, figma_token)
        github_ctx = _fetch_github_context(prompt, github_token)
        extra_ctx = "\n\n".join(x for x in (figma_ctx, github_ctx, existing_ctx) if x)
        existing_ctx = extra_ctx

        if player:
            player.write_log(f"SYS: Planning {ptype} ({mode}) in {folder}...")

        plan = _plan_project(mode, ptype, prompt, existing_ctx)
        files = plan.get("files", [])[:15]

        for idx, f in enumerate(files, 1):
            rel = f.get("path", "")
            purpose = f.get("purpose", "")
            if not rel:
                continue
            if player:
                player.write_log(f"SYS: Writing [{idx}/{len(files)}] {rel}...")
            _write_file_content(folder, rel, purpose, prompt, ptype, existing_ctx, claude_key)

        verify_notes = ""
        if auto_preview:
            verify_notes = _install_and_verify(folder, plan.get("entry_html", "index.html"), player)

        summary = (
            f"Project: {folder}\n"
            f"Mode: {mode} ({ptype})\n"
            f"Files written: {len(files)}\n\n"
            f"{plan.get('summary', '')}\n\n"
            f"{verify_notes}"
        ).strip()
        if player:
            player.show_content("Project Architect", summary)
            player.write_log(f"SYS: Project ready at {folder}")
    except Exception as e:
        if player:
            player.show_content("Project Architect Error", f"Failed: {e}")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        prompt = (parameters.get("prompt") or "").strip()
        if not prompt:
            return "Please describe the app, website, or redesign you want me to build."
        mode = (parameters.get("mode") or "create").strip().lower()
        ptype = (parameters.get("project_type") or "website").strip().lower()
        project_name = (parameters.get("project_name") or prompt[:32]).strip()
        folder_path = (parameters.get("folder_path") or "").strip()
        auto_preview = bool(parameters.get("auto_preview", True))

        threading.Thread(
            target=_worker,
            args=(mode, ptype, prompt, project_name, folder_path, auto_preview, player),
            daemon=True,
        ).start()
        return f"Starting {mode} for your {ptype} in the background. I'll show the progress and preview when ready."
    except Exception as e:
        return f"Project architect failed: {e}"

