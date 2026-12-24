"""
Visuals & Diagrams plugin for JARVIS.
Generates editable Excalidraw (.excalidraw) flowcharts or Mermaid (.mmd) diagrams.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from core import gemini

PLUGIN = {
    "name": "diagram_builder",
    "description": (
        "Turn an idea or workflow into an editable Excalidraw (.excalidraw) "
        "flowchart or Mermaid diagram file."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "topic": {"type": "STRING", "description": "The workflow or system to diagram."},
            "format": {"type": "STRING", "description": "'excalidraw' or 'mermaid'."},
            "output_path": {"type": "STRING", "description": "Optional output file path."},
        },
        "required": ["topic"],
    },
}


def _to_excalidraw(nodes: list[dict], edges: list[dict]) -> dict:
    elements = []
    pos_map: dict[str, tuple[int, int]] = {}
    for idx, node in enumerate(nodes):
        nid = str(node.get("id", idx))
        label = str(node.get("label", nid))
        x = 120 + (idx % 3) * 260
        y = 100 + (idx // 3) * 160
        pos_map[nid] = (x, y)
        elements.append({
            "id": f"rect_{nid}",
            "type": "rectangle",
            "x": x,
            "y": y,
            "width": 180,
            "height": 70,
            "strokeColor": "#1e1e1e",
            "backgroundColor": "#a5d8ff",
            "fillStyle": "solid",
            "strokeWidth": 2,
            "roughness": 1,
            "opacity": 100,
        })
        elements.append({
            "id": f"text_{nid}",
            "type": "text",
            "x": x + 15,
            "y": y + 22,
            "width": 150,
            "height": 25,
            "text": label,
            "fontSize": 16,
            "fontFamily": 1,
            "textAlign": "center",
            "verticalAlign": "middle",
        })

    for idx, edge in enumerate(edges):
        src = pos_map.get(str(edge.get("from")))
        dst = pos_map.get(str(edge.get("to")))
        if not src or not dst:
            continue
        elements.append({
            "id": f"arrow_{idx}",
            "type": "arrow",
            "x": src[0] + 90,
            "y": src[1] + 70,
            "width": (dst[0] - src[0]),
            "height": (dst[1] - src[1] - 70),
            "points": [[0, 0], [dst[0] - src[0], dst[1] - src[1] - 70]],
            "strokeColor": "#1e1e1e",
            "strokeWidth": 2,
        })

    return {
        "type": "excalidraw",
        "version": 2,
        "source": "jarvis-diagram-builder",
        "elements": elements,
        "appState": {"viewBackgroundColor": "#ffffff"},
    }


def _worker(topic: str, fmt: str, output_path: str, player) -> None:
    try:
        prompt = (
            f"Create a clean flowchart for: {topic}. "
            'Return JSON: {"nodes": [{"id": "n1", "label": "Start"}], '
            '"edges": [{"from": "n1", "to": "n2"}]}'
        )
        data = gemini.as_json(prompt, tier=gemini.SMART) or {
            "nodes": [{"id": "1", "label": topic[:30]}, {"id": "2", "label": "Complete"}],
            "edges": [{"from": "1", "to": "2"}],
        }
        nodes = data.get("nodes") or []
        edges = data.get("edges") or []

        ts = int(time.time())
        if fmt == "mermaid":
            lines = ["flowchart TD"]
            for n in nodes:
                lines.append(f'    {n["id"]}["{n["label"]}"]')
            for e in edges:
                lines.append(f'    {e["from"]} --> {e["to"]}')
            content = "\n".join(lines)
            out = Path(output_path) if output_path else Path.home() / "Desktop" / f"diagram_{ts}.mmd"
        else:
            content = json.dumps(_to_excalidraw(nodes, edges), indent=2)
            out = Path(output_path) if output_path else Path.home() / "Desktop" / f"diagram_{ts}.excalidraw"

        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content, encoding="utf-8")

        if player:
            player.show_content("Diagram Builder", f"Saved {fmt} diagram to:\n{out}\n\nNodes: {len(nodes)}, Edges: {len(edges)}")
            player.write_log(f"SYS: Diagram saved to {out}")
    except Exception as e:
        if player:
            player.show_content("Diagram Builder Error", f"Failed to build diagram: {e}")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        topic = (parameters.get("topic") or "").strip()
        if not topic:
            return "Please describe the workflow or diagram topic."
        fmt = (parameters.get("format") or "excalidraw").strip().lower()
        output_path = (parameters.get("output_path") or "").strip()

        threading.Thread(
            target=_worker,
            args=(topic, fmt, output_path, player),
            daemon=True,
        ).start()
        return f"Generating your {fmt} diagram in the background."
    except Exception as e:
        return f"Diagram builder failed: {e}"

