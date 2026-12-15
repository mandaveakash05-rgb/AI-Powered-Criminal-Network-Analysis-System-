"""Theme-aware PyVis network graph builder distinguishing documented vs inferred links."""

import html
from pathlib import Path
import tempfile
from typing import Dict, Iterable, Optional, Set, Tuple
import networkx as nx
from pyvis.network import Network

from src.graph.network_analysis import classify_edge_provenance

ENTITY_COLORS: Dict[str, str] = {
    "person": "#fb7185",
    "phone": "#fbbf24",
    "vehicle": "#34d399",
    "location": "#38bdf8",
    "organization": "#a78bfa",
    "account": "#fb923c",
    "weapon": "#ef4444",
    "cyber_alias": "#22d3ee",
    "ip_address": "#818cf8",
}


def render_entity_legend_html() -> str:
    """Return HTML markup for entity colors and Documented vs Inferred link legend."""
    items = []
    for entity_type, color in ENTITY_COLORS.items():
        label = html.escape(entity_type.replace("_", " ").title())
        items.append(
            f'<span class="cx-legend-item">'
            f'<span class="cx-legend-swatch" style="background:{color};"></span>'
            f'{label}</span>'
        )
    items.append(
        '<span class="cx-legend-item" style="margin-left:auto;">'
        '━━ Documented Link &nbsp;|&nbsp; ┄┄ Inferred / Unverified Link</span>'
    )
    return f'<div class="cx-legend-bar">{"".join(items)}</div>'


def build_pyvis_html(
    subgraph: nx.Graph,
    full_graph: nx.Graph,
    tokens: Dict[str, str],
    selected_node: Optional[str] = None,
    physics_preset: str = "Barnes-Hut",
    highlight_nodes: Optional[Iterable[str]] = None,
    highlight_edges: Optional[Set[Tuple[str, str]]] = None,
    communities: Optional[Dict[str, str]] = None,
    height_px: int = 620,
) -> str:
    """Render a NetworkX subgraph to self-contained PyVis HTML respecting active theme and provenance."""
    highlight_node_set: Set[str] = set(highlight_nodes or [])
    highlight_edge_set: Set[Tuple[str, str]] = set(highlight_edges or set())
    comm_map = communities or {}

    net = Network(
        height=f"{height_px}px",
        width="100%",
        bgcolor=tokens["graph_bg"],
        font_color=tokens["graph_font"],
        directed=False,
    )

    if physics_preset == "Hierarchical":
        physics_block = """
        "layout": {
            "hierarchical": {
                "enabled": true,
                "direction": "LR",
                "sortMethod": "directed",
                "levelSeparation": 175
            }
        },
        "physics": { "enabled": false }
        """
    elif physics_preset == "ForceAtlas2":
        physics_block = """
        "physics": {
            "enabled": true,
            "solver": "forceAtlas2Based",
            "forceAtlas2Based": {
                "gravitationalConstant": -48,
                "centralGravity": 0.01,
                "springLength": 140,
                "springConstant": 0.08
            },
            "stabilization": { "iterations": 120 }
        }
        """
    else:
        physics_block = """
        "physics": {
            "enabled": true,
            "barnesHut": {
                "gravitationalConstant": -3200,
                "centralGravity": 0.16,
                "springLength": 150,
                "damping": 0.12
            },
            "stabilization": { "iterations": 120 }
        }
        """

    edge_default = tokens["graph_edge"]
    font_color = tokens["graph_font"]
    accent_cyan = tokens["accent_cyan"]

    net.set_options(
        f"""
        {{
          "nodes": {{
            "shape": "dot",
            "font": {{ "size": 13, "face": "Inter", "color": "{font_color}" }},
            "borderWidth": 2,
            "shadow": {{ "enabled": true, "size": 8, "color": "rgba(0,0,0,0.28)" }}
          }},
          "edges": {{
            "width": 1.6,
            "color": {{ "color": "{edge_default}", "highlight": "{accent_cyan}" }},
            "font": {{ "size": 10, "face": "JetBrains Mono", "color": "{font_color}", "strokeWidth": 0 }},
            "smooth": {{ "enabled": true, "type": "dynamic" }}
          }},
          "interaction": {{
            "hover": true,
            "tooltipDelay": 120,
            "navigationButtons": true,
            "keyboard": true
          }},
          {physics_block}
        }}
        """
    )

    for node_id, data in subgraph.nodes(data=True):
        node_type = str(data.get("node_type", "unknown")).lower()
        name = str(data.get("name", node_id))
        color = ENTITY_COLORS.get(node_type, "#94a3b8")
        size = 24 if node_type == "person" else 17
        border_color = color

        if node_id in highlight_node_set:
            border_color = accent_cyan
            size = 30

        if node_id == selected_node:
            color = accent_cyan
            border_color = tokens["text_heading"]
            size = 36

        degree = full_graph.degree(node_id) if node_id in full_graph else subgraph.degree(node_id)
        comm = comm_map.get(node_id, "-")
        tooltip = (
            f"<b>{html.escape(name)}</b><br>"
            f"ID: {html.escape(str(node_id))}<br>"
            f"Type: {html.escape(node_type.title())}<br>"
            f"Community: {html.escape(comm)}<br>"
            f"Connections: {degree}"
        )
        net.add_node(
            node_id,
            label=name,
            title=tooltip,
            color={"background": color, "border": border_color},
            size=size,
        )

    for u, v, data in subgraph.edges(data=True):
        rel = str(data.get("relationship", "CONNECTED"))
        provenance = classify_edge_provenance(rel, data)
        is_highlighted = (u, v) in highlight_edge_set or (v, u) in highlight_edge_set
        edge_kwargs: Dict[str, object] = {
            "title": f"{rel} ({provenance})",
            "label": rel,
            "dashes": provenance == "Inferred",
        }
        if provenance == "Inferred":
            edge_kwargs["color"] = tokens["status_warning"]
        if is_highlighted:
            edge_kwargs["color"] = tokens["status_danger"]
            edge_kwargs["width"] = 3.5
            edge_kwargs["dashes"] = False
        net.add_edge(u, v, **edge_kwargs)

    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".html") as tmp:
            tmp_path = Path(tmp.name)
        net.write_html(str(tmp_path), notebook=False)
        return tmp_path.read_text(encoding="utf-8")
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
