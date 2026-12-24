"""
Browser & Web Search plugin for JARVIS.
Fetches full web page content via httpx/BeautifulSoup, Playwright, or Firecrawl.
"""
from __future__ import annotations

import threading
from bs4 import BeautifulSoup
import httpx

from core import gemini
from memory import config_manager

PLUGIN_SETTINGS = {
    "title": "Web Research",
    "fields": [
        {"key": "firecrawl_api_key", "label": "Firecrawl API Key (optional)", "secret": True},
    ],
}

PLUGIN = {
    "name": "web_research",
    "description": (
        "Fetch and summarize full web page content from a URL using httpx, "
        "Playwright headless browser (for JS-heavy pages), or Firecrawl."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "url": {"type": "STRING", "description": "The web page URL to fetch."},
            "goal": {"type": "STRING", "description": "Optional question or extraction goal."},
            "use_browser": {"type": "BOOLEAN", "description": "Use Playwright headless browser."},
        },
        "required": ["url"],
    },
}


def _fetch_httpx(url: str) -> str:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers) as client:
        resp = client.get(url)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return "\n".join(line.strip() for line in soup.get_text("\n").splitlines() if line.strip())


def _fetch_playwright(url: str) -> str:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
            return page.inner_text("body")
        finally:
            browser.close()


def _fetch_firecrawl(url: str, api_key: str) -> str:
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            "https://api.firecrawl.dev/v1/scrape",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"url": url, "formats": ["markdown"]},
        )
        resp.raise_for_status()
        data = resp.json()
        return (data.get("data") or {}).get("markdown", "")


def _worker(url: str, goal: str, use_browser: bool, player) -> None:
    try:
        cfg = config_manager.load_config() if hasattr(config_manager, "load_config") else {}
        firecrawl_key = cfg.get("firecrawl_api_key", "") if isinstance(cfg, dict) else ""

        text = ""
        if firecrawl_key:
            text = _fetch_firecrawl(url, firecrawl_key)
        elif use_browser:
            text = _fetch_playwright(url)
        else:
            try:
                text = _fetch_httpx(url)
            except Exception:
                text = _fetch_playwright(url)

        if not text:
            if player:
                player.show_content("Web Research", f"No readable content found at {url}.")
            return

        snippet = text[:12000]
        prompt = (
            f"Goal: {goal}\n\nWeb page content ({url}):\n{snippet}"
            if goal
            else f"Summarize the key points from this web page ({url}):\n\n{snippet}"
        )
        summary = gemini.text(prompt, tier=gemini.FAST) or snippet[:2500]
        if player:
            player.show_content("Web Research", summary)
            player.write_log(f"SYS: Web research complete for {url}")
    except Exception as e:
        if player:
            player.show_content("Web Research Error", f"Failed to fetch {url}: {e}")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        url = (parameters.get("url") or "").strip()
        if not url:
            return "Please provide a URL to research."
        goal = (parameters.get("goal") or "").strip()
        use_browser = bool(parameters.get("use_browser", False))

        threading.Thread(
            target=_worker,
            args=(url, goal, use_browser, player),
            daemon=True,
        ).start()
        return f"Fetching and analyzing {url} in the background."
    except Exception as e:
        return f"Web research failed: {e}"

