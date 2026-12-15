"""Reusable CRIMENEX Command Center UI components."""

import html
from typing import Any, Callable, Dict, List, Optional
import networkx as nx
import pandas as pd
import streamlit as st

from backend.auth import ROLE_PERMISSIONS
from src.storage.db_service import authenticate_user
from .theme import render_html, toggle_theme

NAV_PAGES: List[str] = [
    "Command Center",
    "Network Intelligence",
    "Persons Intelligence",
    "Case Management",
    "AI Pattern Analysis",
    "NLP Intelligence",
    "Geospatial Intelligence",
    "Evidence Management",
    "Alert Center",
    "Reports",
    "Settings",
]

PAGE_SUBTITLES: Dict[str, str] = {
    "Command Center": "Operational overview / Authorized case data / Human review required",
    "Network Intelligence": "Topology explorer / Documented vs inferred links / Centrality & path discovery",
    "Persons Intelligence": "Subject registry / Risk profiling / Law enforcement dossiers",
    "Case Management": "Traceable investigative cases / Linked persons & evidence / Audit history",
    "AI Pattern Analysis": "Isolation Forest triage / Feature attribution / Human review required",
    "NLP Intelligence": "Document processing / Entity & relationship extraction / Human verification gate",
    "Geospatial Intelligence": "Documented incident & registry locations / Date & case filters",
    "Evidence Management": "Immutable evidence vault / SHA-256 verification / Chain of custody",
    "Alert Center": "Unified intelligence alert queue / Camera event simulator / Human triage",
    "Reports": "Executive PDF intelligence reports / Structured CSV exports",
    "Settings": "RBAC security / REST API connectivity / Database backup & architecture",
}


def _navigate_to(page_name: str) -> None:
    st.session_state.nav_page = page_name


def render_sidebar(
    api_online: bool,
    total_nodes: int,
    total_edges: int,
    total_alerts: int,
    theme_mode: str,
) -> tuple[str, str]:
    """Render the CRIMENEX sidebar matching the reference board."""
    if "nav_page" not in st.session_state or st.session_state.nav_page not in NAV_PAGES:
        st.session_state.nav_page = NAV_PAGES[0]
    if "dataset_scope" not in st.session_state:
        st.session_state.dataset_scope = "Full Dataset"

    with st.sidebar:
        render_html(
            """
            <div class="cx-brand-wrap">
                <div class="cx-brand-orb"></div>
                <div>
                    <div class="cx-brand-name">Criminal Network Analysis System</div>
                    <div class="cx-brand-sub">INTELLIGENCE PLATFORM</div>
                </div>
            </div>
            """
        )

        selected_page = st.radio(
            "Navigation",
            NAV_PAGES,
            key="nav_page",
            label_visibility="collapsed",
        )

        st.divider()
        st.caption("DATA SCOPE")
        dataset_scope = st.radio(
            "Dataset Scope",
            ["Full Dataset", "Compact (10 Records)"],
            key="dataset_scope",
            label_visibility="collapsed",
        )

        status_cls = "cx-chip--online" if api_online else "cx-chip--offline"
        status_txt = "API ONLINE" if api_online else "LOCAL DATA"
        alert_cls = "cx-chip--alert" if total_alerts > 0 else ""

        render_html(
            f"""
            <div style="display:flex; flex-direction:column; gap:0.4rem; margin-top:0.55rem;">
                <span class="cx-chip {status_cls}">
                    <span class="cx-pulse-dot"></span> {status_txt}
                </span>
                <span class="cx-chip {alert_cls}">
                    Alerts Pending: {total_alerts}
                </span>
                <span class="cx-chip">
                    {total_nodes} Nodes · {total_edges} Links
                </span>
            </div>
            """
        )

    return selected_page, dataset_scope


def render_top_toolbar(
    active_page: str,
    api_online: bool,
    alert_summary: List[Dict[str, Any]],
    total_alerts: int,
    last_refreshed: str,
    theme_mode: str,
    persons_df: pd.DataFrame,
    cases_list: List[Dict[str, Any]],
    graph: nx.Graph,
    on_refresh: Optional[Callable[[], None]] = None,
) -> None:
    """Render the CRIMENEX top header & interactive toolbar (Search, Alerts, Theme, Refresh, User Profile)."""
    if "current_user" not in st.session_state:
        st.session_state.current_user = {
            "username": "ak",
            "full_name": "Akash K. (Lead Investigator)",
            "role": "Lead Investigator",
            "initials": "AK",
        }
    user = st.session_state.current_user

    safe_title = html.escape(active_page)
    safe_sub = html.escape(
        PAGE_SUBTITLES.get(active_page, "Operational overview / Authorized case data")
    )

    head_col, ctrl_col = st.columns([2.7, 2.3], vertical_alignment="center")
    with head_col:
        render_html(
            f"""
            <div class="cx-page-header">
                <div class="cx-page-title">{safe_title}</div>
                <div class="cx-page-sub">Criminal Network Analysis System · {safe_sub}</div>
            </div>
            """
        )

    with ctrl_col:
        b1, b2, b3, b4, b5 = st.columns([1.15, 1.25, 0.75, 0.75, 0.85])
        with b1:
            with st.popover("SEARCH", width="stretch"):
                q = st.text_input(
                    "Global Intelligence Search",
                    key="global_search_input",
                    placeholder="Person, Case ID, Node...",
                )
                if q.strip():
                    ql = q.strip().lower()
                    if not persons_df.empty:
                        p_hits = persons_df[
                            persons_df["name"].astype(str).str.lower().str.contains(ql, na=False)
                            | persons_df["person_id"].astype(str).str.lower().str.contains(ql, na=False)
                        ].head(4)
                        if not p_hits.empty:
                            st.caption("Persons")
                            for _, pr in p_hits.iterrows():
                                st.write(f"`{pr['person_id']}` — {pr['name']} ({pr.get('city', '-')})")
                    c_hits = [
                        c
                        for c in cases_list
                        if ql in str(c.get("case_id", "")).lower()
                        or ql in str(c.get("title", "")).lower()
                    ][:4]
                    if c_hits:
                        st.caption("Cases")
                        for ch in c_hits:
                            st.write(f"`{ch['case_id']}` — {ch['title']} [{ch['status']}]")
                    g_hits = [
                        (nid, d.get("name", nid), d.get("node_type", ""))
                        for nid, d in graph.nodes(data=True)
                        if ql in str(nid).lower() or ql in str(d.get("name", "")).lower()
                    ][:4]
                    if g_hits:
                        st.caption("Graph Nodes")
                        for nid, nm, nt in g_hits:
                            st.write(f"`{nid}` — {nm} ({nt})")
                else:
                    st.caption("Search across registered persons, cases, and network nodes.")

        with b2:
            with st.popover(f"ALERTS ({total_alerts})", width="stretch"):
                st.markdown("**Active Intelligence Alerts**")
                if not alert_summary:
                    st.caption("No active alerts in current scope.")
                else:
                    st.dataframe(pd.DataFrame(alert_summary[:6]), width="stretch", hide_index=True)
                st.button(
                    "Open Alert Center",
                    key="toolbar_open_alerts",
                    width="stretch",
                    on_click=_navigate_to,
                    args=("Alert Center",),
                )

        with b3:
            if st.button("🔄", key="toolbar_refresh_btn", help="Refresh telemetry", width="stretch"):
                if on_refresh is not None:
                    on_refresh()
                st.rerun()

        with b4:
            icon = "☀️" if theme_mode == "dark" else "🌙"
            st.button(
                icon,
                key="toolbar_theme_toggle",
                help="Toggle Dark / Light Theme",
                width="stretch",
                on_click=toggle_theme,
            )

        with b5:
            with st.popover(user.get("initials", "AK"), width="stretch"):
                st.markdown(f"**{user.get('full_name', 'AK')}**")
                st.caption(f"Role: `{user.get('role', 'Lead Investigator')}`")
                perms = sorted(ROLE_PERMISSIONS.get(user.get("role", "Analyst"), set()))
                st.caption("Permissions: " + ", ".join(perms[:6]) + ("..." if len(perms) > 6 else ""))
                st.divider()
                with st.form("toolbar_login_form", clear_on_submit=True):
                    uname = st.text_input("Switch User", placeholder="ak / admin / analyst / reviewer")
                    pw = st.text_input("Password", type="password", placeholder="Password")
                    if st.form_submit_button("Sign In", width="stretch"):
                        authed = authenticate_user(uname, pw)
                        if authed:
                            st.session_state.current_user = authed
                            st.success(f"Signed in as {authed['full_name']}")
                            st.rerun()
                        else:
                            st.error("Invalid credentials.")

    api_cls = "cx-chip--online" if api_online else "cx-chip--offline"
    api_txt = "API ONLINE" if api_online else "STANDALONE SQLITE + LOCAL DATA"
    render_html(
        f"""
        <div class="cx-toolbar-strip">
            <div style="display:flex; flex-wrap:wrap; align-items:center; gap:0.5rem;">
                <span class="cx-chip {api_cls}"><span class="cx-pulse-dot"></span> {api_txt}</span>
                <span class="cx-chip">OPERATOR: {html.escape(user.get('full_name', 'AK'))} ({html.escape(user.get('role', 'Lead Investigator'))})</span>
            </div>
            <div style="display:flex; flex-wrap:wrap; align-items:center; gap:0.5rem;">
                <span class="cx-chip">HUMAN REVIEW REQUIRED</span>
                <span class="cx-chip">SYNC: {html.escape(last_refreshed)}</span>
            </div>
        </div>
        """
    )


def render_kpi_grid(cards: List[Dict[str, Any]]) -> None:
    """Render responsive CRIMENEX KPI cards matching the reference board."""
    if not cards:
        return
    parts: List[str] = ['<div class="cx-kpi-grid">']
    for card in cards:
        tone = card.get("tone", "cyan")
        label = html.escape(str(card.get("label", "")))
        value = html.escape(str(card.get("value", "0")))
        meta = html.escape(str(card.get("meta", "")))
        parts.append(
            f"""
            <div class="cx-kpi-card cx-kpi-card--{tone}">
                <div class="cx-kpi-header">
                    <span class="cx-kpi-label">{label}</span>
                </div>
                <div class="cx-kpi-value">{value}</div>
                <div class="cx-kpi-meta">{meta}</div>
            </div>
            """
        )
    parts.append("</div>")
    render_html("".join(parts))


def render_recent_activity_card(events: List[Dict[str, str]]) -> None:
    """Render the right-side Recent Activity card matching Reference Board Page 1."""
    items_html = []
    for ev in events[:6]:
        color = html.escape(ev.get("color", "#22d3ee"))
        text = html.escape(ev.get("text", ""))
        meta = html.escape(ev.get("meta", ""))
        items_html.append(
            f"""
            <div class="cx-activity-item">
                <span class="cx-activity-dot" style="background:{color};"></span>
                <div>
                    <div class="cx-activity-text">{text}</div>
                    <div class="cx-activity-meta">{meta}</div>
                </div>
            </div>
            """
        )
    if not items_html:
        items_html.append('<div class="cx-activity-meta">No recent activity recorded yet.</div>')

    render_html(
        f"""
        <div class="cx-panel">
            <div class="cx-panel-title">RECENT ACTIVITY</div>
            <div class="cx-activity-list">{''.join(items_html)}</div>
        </div>
        """
    )


def render_section_header(title: str, subtitle: str = "") -> None:
    safe_title = html.escape(title)
    safe_sub = html.escape(subtitle)
    render_html(
        f"""
        <div class="cx-section-head">
            <span class="cx-section-title">{safe_title}</span>
            <span class="cx-section-sub">{safe_sub}</span>
        </div>
        """
    )


def render_status_footer(api_online: bool, scope: str, synced_at: str) -> None:
    api_state = "API CONNECTED" if api_online else "LOCAL DATA MODE"
    render_html(
        f"""
        <div class="cx-footer-bar">
            <span>● {api_state} • AUTHORIZED / SYNTHETIC DATA • HUMAN REVIEW REQUIRED</span>
            <span>Criminal Network Analysis System v2.1 • {html.escape(scope)} • SYNC {html.escape(synced_at)}</span>
        </div>
        """
    )


def get_risk_badge(risk: Any) -> str:
    val = str(risk).upper()
    if val == "CRITICAL":
        return f'<span class="badge-critical">{html.escape(val)}</span>'
    if val == "HIGH":
        return f'<span class="badge-high">{html.escape(val)}</span>'
    if val == "MEDIUM":
        return f'<span class="badge-medium">{html.escape(val)}</span>'
    if val == "LOW":
        return f'<span class="badge-low">{html.escape(val)}</span>'
    return f'<span class="badge-medium">{html.escape(val)}</span>'
