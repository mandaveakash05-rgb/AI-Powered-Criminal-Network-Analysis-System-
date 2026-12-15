"""Pure-Python + Pillow multi-page PDF intelligence report generator."""

from datetime import datetime
import io
import math
from typing import Any, Dict, List, Optional
import networkx as nx
import pandas as pd
from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def _wrap_text(text: str, max_chars: int = 88) -> List[str]:
    words = str(text or "").split()
    if not words:
        return [""]
    lines: List[str] = []
    curr = words[0]
    for w in words[1:]:
        if len(curr) + 1 + len(w) <= max_chars:
            curr += " " + w
        else:
            lines.append(curr)
            curr = w
    lines.append(curr)
    return lines


def _draw_network_diagram_image(G: nx.Graph, focus_ids: Optional[List[str]] = None) -> Image.Image:
    """Render a clean, high-contrast network diagram onto a PIL image."""
    w, h = 1100, 520
    img = Image.new("RGB", (w, h), (10, 20, 40))
    draw = ImageDraw.Draw(img)
    font_sm = _load_font(15, bold=False)
    font_hd = _load_font(20, bold=True)

    draw.text((28, 18), "CRIMINAL NETWORK ANALYSIS SYSTEM // TOPOLOGY SNAPSHOT", fill=(34, 211, 238), font=font_hd)

    if G.number_of_nodes() == 0:
        draw.text((28, 80), "No graph nodes available.", fill=(203, 213, 225), font=font_sm)
        return img

    sub_nodes = set()
    if focus_ids:
        for fid in focus_ids:
            if fid in G:
                sub_nodes.add(fid)
                sub_nodes.update(list(G.neighbors(fid))[:10])
    if not sub_nodes:
        ranked = sorted(G.nodes(), key=lambda n: G.degree(n), reverse=True)[:22]
        sub_nodes.update(ranked)

    sub = G.subgraph(list(sub_nodes)[:28]).copy()
    pos = nx.spring_layout(sub, seed=42, k=0.9)

    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(max_x - min_x, 1e-4)
    span_y = max(max_y - min_y, 1e-4)

    def _to_px(xy):
        px = int(90 + (xy[0] - min_x) / span_x * (w - 180))
        py = int(80 + (xy[1] - min_y) / span_y * (h - 140))
        return px, py

    for u, v in sub.edges():
        p1 = _to_px(pos[u])
        p2 = _to_px(pos[v])
        draw.line([p1, p2], fill=(56, 189, 248), width=2)

    palette = {
        "person": (251, 113, 133),
        "phone": (251, 191, 36),
        "vehicle": (52, 211, 153),
        "location": (56, 189, 248),
        "organization": (167, 139, 250),
    }

    for n, data in sub.nodes(data=True):
        cx, cy = _to_px(pos[n])
        ntype = str(data.get("node_type", "unknown")).lower()
        col = palette.get(ntype, (148, 163, 184))
        r = 12 if ntype == "person" else 8
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col, outline=(248, 250, 252), width=2)
        lbl = str(data.get("name", n))[:16]
        draw.text((cx + r + 5, cy - 8), lbl, fill=(226, 232, 240), font=font_sm)

    return img


def _draw_anomaly_chart_image(anomaly_df: pd.DataFrame) -> Image.Image:
    """Render top anomaly scores bar chart onto a PIL image."""
    w, h = 1100, 460
    img = Image.new("RGB", (w, h), (10, 20, 40))
    draw = ImageDraw.Draw(img)
    font_sm = _load_font(15)
    font_hd = _load_font(20, bold=True)

    draw.text((28, 18), "AI ANOMALY TRIAGE // TOP SCORED PROFILES", fill=(34, 211, 238), font=font_hd)

    if anomaly_df.empty or "anomaly_score" not in anomaly_df.columns:
        draw.text((28, 80), "No anomaly records available.", fill=(203, 213, 225), font=font_sm)
        return img

    top = anomaly_df.sort_values(by="anomaly_score", ascending=False).head(8)
    max_score = max(float(top["anomaly_score"].max()), 0.01)

    y = 75
    for _, row in top.iterrows():
        name = str(row.get("name", row.get("person_id", "Unknown")))[:22]
        score = float(row.get("anomaly_score", 0.0))
        status = str(row.get("activity_status", "Normal"))
        bar_col = (251, 113, 133) if status == "Unusual Activity" else (34, 211, 238)
        bar_w = max(int((max(score, 0.0) / max_score) * 580), 8)
        draw.text((30, y + 6), name, fill=(226, 232, 240), font=font_sm)
        draw.rectangle([280, y + 4, 280 + bar_w, y + 30], fill=bar_col)
        draw.text((290 + bar_w, y + 6), f"{score:.4f} ({status})", fill=(203, 213, 225), font=font_sm)
        y += 44

    return img


def generate_intelligence_pdf(
    case_info: Dict[str, Any],
    persons_list: List[Dict[str, Any]],
    relationships_df: pd.DataFrame,
    anomaly_df: pd.DataFrame,
    evidence_list: List[Dict[str, Any]],
    graph: nx.Graph,
    reviewer_name: str,
    reviewer_role: str,
    model_version: str,
    notes_list: Optional[List[Dict[str, Any]]] = None,
) -> bytes:
    """
    Generate a clean, multi-page downloadable PDF intelligence report using Pillow.
    Returns raw PDF bytes.
    """
    page_w, page_h = 1240, 1754  # A4 at 150 DPI
    f_title = _load_font(34, bold=True)
    f_h2 = _load_font(24, bold=True)
    f_body = _load_font(18, bold=False)
    f_bold = _load_font(18, bold=True)
    f_mono = _load_font(16, bold=False)

    pages: List[Image.Image] = []

    def _new_page(page_num: int) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
        im = Image.new("RGB", (page_w, page_h), (248, 250, 252))
        d = ImageDraw.Draw(im)
        # Top navy header strip
        d.rectangle([0, 0, page_w, 108], fill=(6, 13, 27))
        d.rectangle([0, 108, page_w, 114], fill=(8, 145, 178))
        d.text((54, 26), "CRIMINAL NETWORK ANALYSIS SYSTEM // INTELLIGENCE REPORT", fill=(248, 250, 252), font=f_h2)
        d.text(
            (54, 66),
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}  |  Authorized Case Data  |  Human Review Required",
            fill=(148, 163, 184),
            font=f_mono,
        )
        # Footer
        d.line([(54, page_h - 68), (page_w - 54, page_h - 68)], fill=(203, 213, 225), width=2)
        d.text(
            (54, page_h - 50),
            f"Reviewer: {reviewer_name} ({reviewer_role})  |  Synthetic / Authorized Investigation Data",
            fill=(100, 116, 139),
            font=f_mono,
        )
        d.text((page_w - 140, page_h - 50), f"Page {page_num}", fill=(100, 116, 139), font=f_mono)
        return im, d, 145

    # ---------------- PAGE 1: CASE SUMMARY, PERSONS & NOTES ----------------
    p1, d1, y = _new_page(1)
    d1.text((54, y), f"Case Report: {case_info.get('case_id', 'OVERVIEW')}", fill=(15, 23, 42), font=f_title)
    y += 50
    d1.text((54, y), str(case_info.get("title", "Criminal Network Intelligence Summary")), fill=(8, 145, 178), font=f_h2)
    y += 46

    meta_lines = [
        f"Status: {case_info.get('status', 'Open')}   |   Priority: {case_info.get('priority', 'High')}   |   Primary Subject: {case_info.get('subject_id', '-')}",
        f"Report Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}   |   AI Model: {model_version}",
    ]
    for ml in meta_lines:
        d1.text((54, y), ml, fill=(51, 65, 85), font=f_body)
        y += 28

    y += 14
    d1.text((54, y), "1. Executive Case Summary", fill=(15, 23, 42), font=f_h2)
    y += 34
    desc = str(case_info.get("description") or "Comprehensive network, AI anomaly, and documented evidence review.")
    for line in _wrap_text(desc, 92):
        d1.text((54, y), line, fill=(30, 41, 59), font=f_body)
        y += 26

    y += 18
    d1.text((54, y), "2. Linked Persons & Key Subjects", fill=(15, 23, 42), font=f_h2)
    y += 34
    for p in persons_list[:10]:
        sid = p.get("subject_id", p.get("person_id", "-"))
        pname = p.get("full_name", p.get("name", "Unknown"))
        risk = p.get("risk_level", p.get("classified_role", "-"))
        d1.text((66, y), f"- {sid}: {pname}  [{risk}]", fill=(30, 41, 59), font=f_body)
        y += 26

    if notes_list:
        y += 16
        d1.text((54, y), "3. Investigation Notes", fill=(15, 23, 42), font=f_h2)
        y += 34
        for n in notes_list[:6]:
            note_line = f"[{n.get('created_at', '')}] {n.get('author', 'AK')}: {n.get('note_text', '')}"
            for wl in _wrap_text(note_line, 90):
                if y > page_h - 110:
                    break
                d1.text((66, y), wl, fill=(51, 65, 85), font=f_body)
                y += 25

    pages.append(p1)

    # ---------------- PAGE 2: NETWORK DIAGRAM & DOCUMENTED RELATIONSHIPS ----------------
    p2, d2, y = _new_page(2)
    d2.text((54, y), "4. Network Topology & Documented Relationships", fill=(15, 23, 42), font=f_h2)
    y += 40

    focus_ids = [str(p.get("subject_id", p.get("person_id", ""))) for p in persons_list[:5]]
    net_img = _draw_network_diagram_image(graph, focus_ids=focus_ids)
    p2.paste(net_img, (54, y))
    y += net_img.height + 28

    d2.text((54, y), "Documented Relationship Sample", fill=(15, 23, 42), font=f_bold)
    y += 30
    if not relationships_df.empty:
        for _, rel in relationships_df.head(14).iterrows():
            txt = (
                f"{rel.get('date', '-')} | {rel.get('source_name', rel.get('source_id', ''))} "
                f"--[{rel.get('relationship', '')}]--> {rel.get('target_name', rel.get('target_id', ''))} "
                f"({rel.get('provenance', 'Documented')})"
            )
            d2.text((64, y), txt[:102], fill=(30, 41, 59), font=f_mono)
            y += 24
    else:
        d2.text((64, y), "No dated relationship records in active filter.", fill=(100, 116, 139), font=f_body)

    pages.append(p2)

    # ---------------- PAGE 3: AI ANALYSIS, CHARTS & EVIDENCE VAULT ----------------
    p3, d3, y = _new_page(3)
    d3.text((54, y), "5. AI Anomaly Analysis & Statistical Triage", fill=(15, 23, 42), font=f_h2)
    y += 34
    d3.text(
        (54, y),
        "Notice: Isolation Forest scores indicate statistical deviation only and NEVER constitute proof of guilt.",
        fill=(185, 28, 28),
        font=f_bold,
    )
    y += 34

    anom_img = _draw_anomaly_chart_image(anomaly_df)
    p3.paste(anom_img, (54, y))
    y += anom_img.height + 28

    d3.text((54, y), "6. Registered Evidence Vault References", fill=(15, 23, 42), font=f_h2)
    y += 34
    if evidence_list:
        for ev in evidence_list[:12]:
            if y > page_h - 110:
                break
            ev_line = (
                f"{ev.get('evidence_id', '')} | {ev.get('file_name', '')} | "
                f"Status: {ev.get('review_status', '')} | SHA-256: {str(ev.get('sha256_hash', ''))[:24]}..."
            )
            d3.text((64, y), ev_line, fill=(30, 41, 59), font=f_mono)
            y += 25
    else:
        d3.text((64, y), "No evidence items linked to this report.", fill=(100, 116, 139), font=f_body)

    pages.append(p3)

    pdf_buf = io.BytesIO()
    pages[0].save(pdf_buf, format="PDF", save_all=True, append_images=pages[1:], resolution=150.0)
    return pdf_buf.getvalue()
