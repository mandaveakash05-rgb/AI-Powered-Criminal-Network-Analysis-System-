"""Theme configuration and runtime dark/light CSS injection for CRIMENEX."""

from pathlib import Path
import textwrap
from typing import Dict
import streamlit as st

CSS_PATH = Path(__file__).resolve().parent / "styles.css"

DARK_TOKENS: Dict[str, str] = {
    "mode": "dark",
    "bg_canvas": "#050b16",
    "bg_mesh": (
        "radial-gradient(circle at 14% 8%, rgba(6, 182, 212, 0.12) 0%, transparent 32%), "
        "radial-gradient(circle at 86% 6%, rgba(20, 184, 166, 0.10) 0%, transparent 28%), "
        "linear-gradient(180deg, #050b16 0%, #081225 100%)"
    ),
    "bg_sidebar": "linear-gradient(180deg, #060e1d 0%, #0a152a 100%)",
    "bg_card": "rgba(10, 20, 40, 0.90)",
    "bg_card_elevated": "rgba(15, 29, 56, 0.96)",
    "bg_input": "#091428",
    "bg_hover": "rgba(34, 211, 238, 0.08)",
    "border_subtle": "rgba(148, 163, 184, 0.16)",
    "border_accent": "rgba(34, 211, 238, 0.40)",
    "border_input": "rgba(56, 189, 248, 0.28)",
    "accent_cyan": "#22d3ee",
    "accent_cyan_strong": "#67e8f9",
    "accent_cyan_soft": "rgba(34, 211, 238, 0.14)",
    "accent_indigo": "#818cf8",
    "text_heading": "#f8fafc",
    "text_primary": "#e2e8f0",
    "text_secondary": "#cbd5e1",
    "text_muted": "#94a3b8",
    "status_success": "#34d399",
    "status_warning": "#fbbf24",
    "status_danger": "#fb7185",
    "shadow_card": "0 8px 24px rgba(2, 6, 23, 0.42)",
    "shadow_sidebar": "6px 0 24px rgba(2, 6, 23, 0.45)",
    "plotly_template": "plotly_dark",
    "plotly_paper_bg": "rgba(0,0,0,0)",
    "plotly_plot_bg": "rgba(10, 20, 40, 0.45)",
    "plotly_grid": "rgba(148, 163, 184, 0.13)",
    "graph_bg": "#060e1d",
    "graph_font": "#e2e8f0",
    "graph_edge": "rgba(56, 189, 248, 0.42)",
}

LIGHT_TOKENS: Dict[str, str] = {
    "mode": "light",
    "bg_canvas": "#f1f5f9",
    "bg_mesh": (
        "radial-gradient(circle at 12% 8%, rgba(8, 145, 178, 0.09) 0%, transparent 32%), "
        "radial-gradient(circle at 88% 12%, rgba(20, 184, 166, 0.07) 0%, transparent 30%), "
        "linear-gradient(180deg, #f8fafc 0%, #eef2f6 100%)"
    ),
    "bg_sidebar": "linear-gradient(180deg, #ffffff 0%, #f8fafc 100%)",
    "bg_card": "rgba(255, 255, 255, 0.96)",
    "bg_card_elevated": "#f8fafc",
    "bg_input": "#ffffff",
    "bg_hover": "rgba(8, 145, 178, 0.08)",
    "border_subtle": "rgba(15, 23, 42, 0.11)",
    "border_accent": "rgba(8, 145, 178, 0.42)",
    "border_input": "rgba(15, 23, 42, 0.18)",
    "accent_cyan": "#0891b2",
    "accent_cyan_strong": "#0e7490",
    "accent_cyan_soft": "rgba(8, 145, 178, 0.12)",
    "accent_indigo": "#4f46e5",
    "text_heading": "#0f172a",
    "text_primary": "#1e293b",
    "text_secondary": "#334155",
    "text_muted": "#64748b",
    "status_success": "#059669",
    "status_warning": "#d97706",
    "status_danger": "#e11d48",
    "shadow_card": "0 4px 16px rgba(15, 23, 42, 0.06)",
    "shadow_sidebar": "4px 0 18px rgba(15, 23, 42, 0.05)",
    "plotly_template": "plotly_white",
    "plotly_paper_bg": "rgba(0,0,0,0)",
    "plotly_plot_bg": "rgba(248, 250, 252, 0.85)",
    "plotly_grid": "rgba(15, 23, 42, 0.08)",
    "graph_bg": "#f8fafc",
    "graph_font": "#0f172a",
    "graph_edge": "rgba(8, 145, 178, 0.45)",
}


def init_theme() -> str:
    """Initialize theme state in Streamlit session_state."""
    if "theme_mode" not in st.session_state:
        st.session_state.theme_mode = "dark"
    return st.session_state.theme_mode


def toggle_theme() -> None:
    """Toggle between dark navy and light intelligence themes."""
    current = init_theme()
    st.session_state.theme_mode = "light" if current == "dark" else "dark"


def get_theme_tokens(mode: str | None = None) -> Dict[str, str]:
    """Return the token dictionary for the active or requested theme mode."""
    active = mode or init_theme()
    return LIGHT_TOKENS if active == "light" else DARK_TOKENS


def render_html(markup: str, *, width: str = "stretch") -> None:
    """Render custom HTML as real DOM, not Markdown text.

    Streamlit's st.markdown() treats 4-space-indented HTML as a code block, which
    displays tags like <div class="cx-kpi-card"> as raw text. st.html() bypasses
    the Markdown parser entirely.
    """
    cleaned = textwrap.dedent(str(markup or "")).strip()
    if not cleaned:
        return
    st.html(cleaned, width=width)


def inject_theme_css() -> Dict[str, str]:
    """Inject CSS custom properties and external stylesheet into the Streamlit app."""
    tokens = get_theme_tokens()
    css_body = CSS_PATH.read_text(encoding="utf-8") if CSS_PATH.exists() else ""

    variables_css = f"""
    :root {{
        --bg-canvas: {tokens['bg_canvas']};
        --bg-mesh: {tokens['bg_mesh']};
        --bg-sidebar: {tokens['bg_sidebar']};
        --bg-card: {tokens['bg_card']};
        --bg-card-elevated: {tokens['bg_card_elevated']};
        --bg-input: {tokens['bg_input']};
        --bg-hover: {tokens['bg_hover']};
        --border-subtle: {tokens['border_subtle']};
        --border-accent: {tokens['border_accent']};
        --border-input: {tokens['border_input']};
        --accent-cyan: {tokens['accent_cyan']};
        --accent-cyan-strong: {tokens['accent_cyan_strong']};
        --accent-cyan-soft: {tokens['accent_cyan_soft']};
        --accent-indigo: {tokens['accent_indigo']};
        --text-heading: {tokens['text_heading']};
        --text-primary: {tokens['text_primary']};
        --text-secondary: {tokens['text_secondary']};
        --text-muted: {tokens['text_muted']};
        --status-success: {tokens['status_success']};
        --status-warning: {tokens['status_warning']};
        --status-danger: {tokens['status_danger']};
        --shadow-card: {tokens['shadow_card']};
        --shadow-sidebar: {tokens['shadow_sidebar']};
    }}
    """
    # Style-only HTML is routed to Streamlit's event container (takes no layout space).
    render_html(f"<style>{variables_css}\n{css_body}</style>")
    return tokens
