"""Readable n8n canvas figures, rendered as vector SVG from the workflow JSON n8n imports.

Node positions, names, types and connections come straight from the JSON, laid out as in the n8n editor
(main nodes 100x100, AI sub-nodes as circles, AI agents wider, sticky notes). Large workflows are split into
sections at about 1:1 scale so labels stay readable in an A4 landscape PDF; each section overlaps the next.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

LC = "@n8n/n8n-nodes-langchain."
TILE_W, TILE_H = 1500, 900          # canvas px per landscape page section (labels print at ~8 pt)
FONT = "Segoe UI, Arial, sans-serif"

TRIG = {"webhook", "gmailTrigger", "scheduleTrigger", "executeWorkflowTrigger", "errorTrigger", "manualTrigger"}
WIDE = {"agent", "chainLlm", "textClassifier", "informationExtractor", "sentimentAnalysis", "vectorStoreQdrant",
        "vectorStoreAzureAISearch"}
SUB = {"lmChatAnthropic", "toolHttpRequest", "embeddingsOpenAi", "embeddingsAzureOpenAi", "memoryPostgresChat", "memoryRedisChat",
       "outputParserStructured", "documentDefaultDataLoader", "textSplitterRecursiveCharacterTextSplitter"}
GLYPH = {  # type -> (label, colour)
    "webhook": ("HOOK", "#e8590c"), "gmailTrigger": ("MAIL", "#e8590c"), "scheduleTrigger": ("CRON", "#e8590c"),
    "executeWorkflowTrigger": ("CALL", "#e8590c"), "errorTrigger": ("ERR", "#e03131"), "manualTrigger": ("RUN", "#e8590c"),
    "httpRequest": ("HTTP", "#3b5bdb"), "code": ("{ }", "#f08c00"), "if": ("IF", "#2f9e44"), "switch": ("SW", "#2f9e44"),
    "set": ("SET", "#5c7cfa"), "merge": ("MRG", "#0c8599"), "aggregate": ("AGG", "#e8590c"), "splitOut": ("SPLIT", "#0c8599"),
    "splitInBatches": ("LOOP", "#0c8599"), "wait": ("WAIT", "#862e9c"), "noOp": ("NOOP", "#868e96"),
    "slack": ("SLACK", "#4a154b"), "gmail": ("GMAIL", "#c92a2a"), "emailSend": ("SMTP", "#495057"),
    "postgres": ("PG", "#1864ab"), "oracleDatabase": ("ORCL", "#c74634"), "microsoftSql": ("AZ SQL", "#0078d4"),
    "azureStorage": ("BLOB", "#0078d4"), "googleDrive": ("DRIVE", "#1c7ed6"), "googleSheets": ("SHEET", "#2b8a3e"),
    "executeWorkflow": ("SUB", "#e8590c"), "respondToWebhook": ("REPLY", "#e8590c"), "extractFromFile": ("FILE", "#495057"),
    "anthropic": ("CLAUDE", "#c96442"), "agent": ("AGENT", "#7048e8"), "chainLlm": ("LLM", "#7048e8"),
    "textClassifier": ("CLASS", "#7048e8"), "informationExtractor": ("EXTRACT", "#7048e8"), "sentimentAnalysis": ("SENT", "#7048e8"),
    "lmChatAnthropic": ("A\\", "#c96442"), "toolHttpRequest": ("TOOL", "#3b5bdb"), "vectorStoreQdrant": ("QDRANT", "#dc244c"),
    "vectorStoreAzureAISearch": ("AI SRCH", "#0078d4"), "embeddingsOpenAi": ("EMB", "#10a37f"), "embeddingsAzureOpenAi": ("EMB", "#0078d4"),
    "memoryPostgresChat": ("MEM", "#1864ab"), "memoryRedisChat": ("REDIS", "#d82c20"), "outputParserStructured": ("JSON", "#7048e8"),
    "documentDefaultDataLoader": ("LOAD", "#7048e8"), "textSplitterRecursiveCharacterTextSplitter": ("SPLIT", "#7048e8"),
}


def e(s):
    return html.escape(str(s), quote=True)


def wrap(t, n=19, lines=3):
    words, out, cur = str(t).split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][: n - 1] + "…"
    return out


def kind(n):
    return n["type"].split(".")[-1]


def is_sub(n):
    k = kind(n)
    return k in SUB or (k.startswith("vectorStore") and n["parameters"].get("mode") == "retrieve-as-tool")


def size(n):
    k = kind(n)
    if k == "stickyNote":
        return n["parameters"].get("width", 240), n["parameters"].get("height", 160)
    if is_sub(n):
        return 80, 80
    if k in WIDE:
        return 300, 100
    return 100, 100


def subtitle(n):
    k, p = kind(n), n["parameters"]
    if k == "httpRequest":
        url = str(p.get("url", ""))
        m = re.search(r"env\.([A-Z_]+)", url)
        return f"{p.get('method', 'GET')} {m.group(1) if m else ''}".strip()
    if k == "slack":
        return "send and wait: approval" if p.get("operation") == "sendAndWait" else "post: message"
    if k == "oracleDatabase":
        q = p.get("query", "").lstrip().upper()
        return "PL/SQL call" if q.startswith("BEGIN") else "INSERT" if q.startswith("INSERT") else "SQL query"
    if k == "microsoftSql":
        return "INSERT" if "INSERT" in p.get("query", "")[:20].upper() else "T-SQL query"
    if k == "azureStorage":
        return f"blob: {p.get('operation', '')}"
    if k in ("lmChatAnthropic",):
        v = p.get("model", {})
        return v.get("value", "") if isinstance(v, dict) else str(v)
    return ""


def outputs(n, conn):
    k = kind(n)
    outs = len(conn.get(n["name"], {}).get("main", []))
    if k == "if":
        return ["true", "false"]
    if k == "switch":
        rules = n["parameters"].get("rules", {}).get("values", [])
        labels = [r.get("outputKey", str(i)) for i, r in enumerate(rules)]
        if n["parameters"].get("options", {}).get("fallbackOutput") == "extra":
            labels.append("fallback")
        return labels
    if k == "splitInBatches":
        return ["done", "loop"]
    if k == "textClassifier":
        return [c["category"] for c in n["parameters"].get("categories", {}).get("categories", [])] or [""] * max(outs, 1)
    return [""] * max(outs, 1)


def render(flow: dict) -> tuple[str, tuple[float, float, float, float]]:
    nodes = {n["name"]: n for n in flow["nodes"]}
    conn = flow.get("connections", {})
    geo = {}
    for n in flow["nodes"]:
        (x, y), (w, h) = n["position"], size(n)
        geo[n["name"]] = (x, y, w, h)
    parts = []
    # sticky notes first (background)
    for n in flow["nodes"]:
        if kind(n) != "stickyNote":
            continue
        x, y, w, h = geo[n["name"]]
        text = re.sub(r"[#*`]", "", n["parameters"].get("content", "")).strip().splitlines()
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#fff5d6" stroke="#f0d78c"/>')
        ty = y + 26
        for i, line in enumerate(t for t in text if t.strip()):
            for j, ln in enumerate(wrap(line, int(w / 7.4), 4)):
                if ty > y + h - 8:
                    break
                bold = i == 0
                parts.append(f'<text x="{x + 12}" y="{ty}" font-size="{15 if bold else 12.5}" font-weight="{700 if bold else 400}" fill="#3d3a2a">{e(ln)}</text>')
                ty += 20 if bold else 16
            ty += 4
    # connections
    for src, kinds in conn.items():
        if src not in geo:
            continue
        sx, sy, sw, sh = geo[src]
        for ck, outs in kinds.items():
            labels = outputs(nodes[src], conn) if ck == "main" else []
            for oi, targets in enumerate(outs):
                for t in targets:
                    if t["node"] not in geo:
                        continue
                    tx, ty, tw, th = geo[t["node"]]
                    if ck == "main":
                        k = max(len(outs), 1)
                        y1 = sy + sh * (oi + 1) / (k + 1)
                        ins = 3 if kind(nodes[t["node"]]) == "merge" and nodes[t["node"]]["parameters"].get("numberInputs") == 3 else (2 if kind(nodes[t["node"]]) == "merge" else 1)
                        y2 = ty + th * (t.get("index", 0) + 1) / (ins + 1)
                        x1, x2 = sx + sw, tx
                        dx = max(60, abs(x2 - x1) / 2)
                        if x2 < x1 + 20:  # backwards edge: loop around below
                            d = f"M{x1},{y1} C{x1 + 80},{y1} {x1 + 80},{max(y1, y2) + 120} {(x1 + x2) / 2},{max(y1, y2) + 120} S{x2 - 80},{y2} {x2},{y2}"
                        else:
                            d = f"M{x1},{y1} C{x1 + dx},{y1} {x2 - dx},{y2} {x2},{y2}"
                        parts.append(f'<path d="{d}" fill="none" stroke="#8f99a8" stroke-width="2"/>')
                        parts.append(f'<path d="M{x2 - 9},{y2 - 5} L{x2},{y2} L{x2 - 9},{y2 + 5} z" fill="#8f99a8"/>')
                        lab = labels[oi] if oi < len(labels) else ""
                        if lab:
                            parts.append(f'<text x="{x1 + 6}" y="{y1 - 5}" font-size="11" fill="#5c6370">{e(lab)}</text>')
                    else:  # AI sub-node: top of circle -> bottom of root
                        x1, y1 = sx + sw / 2, sy
                        x2, y2 = tx + tw / 2, ty + th
                        parts.append(f'<path d="M{x1},{y1} C{x1},{y1 - 60} {x2},{y2 + 60} {x2},{y2}" fill="none" stroke="#9775fa" stroke-width="1.8" stroke-dasharray="6 4"/>')
                        lab = ck.replace("ai_", "").replace("languageModel", "model").replace("outputParser", "parser").replace("textSplitter", "splitter")
                        parts.append(f'<text x="{x1}" y="{y1 - 8}" font-size="10.5" fill="#7048e8" text-anchor="middle">{e(lab)}</text>')
    # nodes
    for n in flow["nodes"]:
        k = kind(n)
        if k == "stickyNote":
            continue
        x, y, w, h = geo[n["name"]]
        label, col = GLYPH.get(k, (k[:5].upper(), "#495057"))
        gate = k == "slack" and n["parameters"].get("operation") == "sendAndWait"
        stroke = "#e03131" if gate else "#adb5bd"
        if is_sub(n):
            cx, cy = x + 40, y + 40
            parts.append(f'<circle cx="{cx}" cy="{cy}" r="40" fill="#ffffff" stroke="{stroke}" stroke-width="2"/>')
            parts.append(f'<text x="{cx}" y="{cy + 6}" font-size="{15 if len(label) <= 4 else 12}" font-weight="700" fill="{col}" text-anchor="middle">{e(label)}</text>')
            ly = y + 100
        else:
            rx = "50" if k in TRIG else "10"
            parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#ffffff" stroke="{stroke}" stroke-width="{3 if gate else 2}"/>')
            if k in TRIG:
                parts.append(f'<path d="M{x + 2},{y + 40} L{x - 14},{y + 50} L{x + 2},{y + 60}" fill="#e8590c"/>')
            if k in WIDE:  # n8n draws AI root nodes wide, with the name inside
                parts.append(f'<text x="{x + 16}" y="{y + 30}" font-size="13" font-weight="700" fill="{col}">{e(label)}</text>')
                for i, ln in enumerate(wrap(n["name"], 30, 3)):
                    parts.append(f'<text x="{x + 16}" y="{y + 54 + i * 17}" font-size="14" font-weight="600" fill="#1f2328">{e(ln)}</text>')
            else:
                parts.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 7}" font-size="{19 if len(label) <= 4 else 15}" font-weight="700" fill="{col}" text-anchor="middle">{e(label)}</text>')
            if gate:
                parts.append(f'<rect x="{x + w - 30}" y="{y - 12}" width="42" height="20" rx="10" fill="#e03131"/><text x="{x + w - 9}" y="{y + 3}" font-size="11" font-weight="700" fill="#fff" text-anchor="middle">GATE</text>')
            ly = y + h + 22
        names = [] if (k in WIDE and not is_sub(n)) else wrap(n["name"], 19)
        for i, ln in enumerate(names):
            parts.append(f'<text x="{x + w / 2}" y="{ly + i * 17}" font-size="14" font-weight="600" fill="#1f2328" text-anchor="middle">{e(ln)}</text>')
        sub = subtitle(n)
        if sub:
            nl = len(names)
            parts.append(f'<text x="{x + w / 2}" y="{ly + nl * 17 + 2}" font-size="11.5" fill="#6a737d" text-anchor="middle">{e(sub[:30])}</text>')
    real = [geo[n["name"]] for n in flow["nodes"] if kind(n) != "stickyNote"]
    xs = [g[0] - 20 for g in real] + [g[0] + g[2] for g in real]
    ys = [g[1] - 30 for g in real] + [g[1] + g[3] + 70 for g in real]
    box = (min(xs) - 40, min(ys) - 40, max(xs) + 40, max(ys) + 40)
    return "\n".join(parts), box


def svg(body, vx, vy, vw, vh, label=""):
    lab = f'<text x="{vx + 14}" y="{vy + vh - 14}" font-size="13" fill="#868e96">{e(label)}</text>' if label else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vx} {vy} {vw} {vh}" width="{vw}" height="{vh}" font-family="{FONT}">'
            f'<defs><pattern id="dots" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="#dee2e6"/></pattern></defs>'
            f'<rect x="{vx}" y="{vy}" width="{vw}" height="{vh}" fill="#fafbfc"/><rect x="{vx}" y="{vy}" width="{vw}" height="{vh}" fill="url(#dots)"/>{body}{lab}</svg>')


def tiles(flow: dict, out_dir: Path, slug: str) -> list[tuple[str, str]]:
    """Write <slug>-full.svg plus readable section tiles; returns [(file, caption)] for the sections."""
    out_dir.mkdir(parents=True, exist_ok=True)
    body, (x0, y0, x1, y1) = render(flow)
    W, H = x1 - x0, y1 - y0
    tile_h = min(TILE_H, max(H, 420))
    (out_dir / f"{slug}-full.svg").write_text(svg(body, x0, y0, W, H), encoding="utf-8")
    centres = [(n["position"][0] + size(n)[0] / 2, n["position"][1] + size(n)[1] / 2) for n in flow["nodes"] if kind(n) != "stickyNote"]
    cols = max(1, -(-int(W - 150) // (TILE_W - 150)))
    rows = max(1, -(-int(H - 100) // (tile_h - 100))) if H > tile_h else 1
    stepx = (W - TILE_W) / (cols - 1) if cols > 1 else 0
    stepy = (H - tile_h) / (rows - 1) if rows > 1 else 0
    made, k = [], 0
    total = []
    for r in range(rows):
        for c in range(cols):
            vx, vy = x0 + c * stepx, y0 + r * stepy
            if not any(vx <= cx <= vx + TILE_W and vy <= cy <= vy + tile_h for cx, cy in centres):
                continue
            total.append((r, c, vx, vy))
    for i, (r, c, vx, vy) in enumerate(total, 1):
        name = f"{slug}-s{i}.svg"
        lab = f"Section {i} of {len(total)}" + (f" (row {r + 1}, column {c + 1})" if rows > 1 else "")
        (out_dir / name).write_text(svg(body, vx, vy, TILE_W, tile_h, lab), encoding="utf-8")
        made.append((name, lab))
    return made
