"""Minimal investigation loading indicators and skeleton placeholders."""

from contextlib import contextmanager
import html
from typing import Iterator
import streamlit as st

from .theme import render_html


@contextmanager
def investigation_loader(
    message: str = "Loading investigation records...",
    show_skeleton: bool = False,
    skeleton_rows: int = 4,
) -> Iterator[None]:
    """
    Display a clean teal/cyan spinner with an optional temporary skeleton placeholder
    that automatically clears when the wrapped operation finishes.
    """
    placeholder = st.empty()
    if show_skeleton:
        with placeholder.container():
            render_skeleton_table(rows=skeleton_rows)
    try:
        with st.spinner(message):
            yield
    finally:
        placeholder.empty()


def render_loading_panel(
    message: str = "Loading investigation records...",
    subtitle: str = "Please wait while records are retrieved and verified.",
) -> None:
    """Render a minimal dark-navy/light-slate loading panel with a subtle teal ring."""
    safe_msg = html.escape(message)
    safe_sub = html.escape(subtitle)
    render_html(
        f"""
        <div class="cx-loader-panel">
            <div class="cx-spinner-ring" aria-hidden="true"></div>
            <div class="cx-loader-title">{safe_msg}</div>
            <div class="cx-loader-sub">{safe_sub}</div>
            <div class="cx-loader-bar"><div class="cx-loader-bar-fill"></div></div>
        </div>
        """
    )


def render_skeleton_cards(count: int = 4) -> None:
    """Render muted skeleton card placeholders matching the KPI grid."""
    cards = []
    for _ in range(max(1, count)):
        cards.append(
            """
            <div class="cx-skeleton-card">
                <div class="cx-skeleton-line cx-skeleton-line--sm"></div>
                <div class="cx-skeleton-line cx-skeleton-line--lg"></div>
                <div class="cx-skeleton-line cx-skeleton-line--md"></div>
            </div>
            """
        )
    render_html(f'<div class="cx-kpi-grid">{"".join(cards)}</div>')


def render_skeleton_table(rows: int = 5) -> None:
    """Render a minimal skeleton placeholder for tables and panels."""
    row_html = []
    for idx in range(max(1, rows)):
        w_cls = "cx-skeleton-line--lg" if idx % 2 == 0 else "cx-skeleton-line--md"
        row_html.append(
            f"""
            <div class="cx-skeleton-row">
                <div class="cx-skeleton-line cx-skeleton-line--sm"></div>
                <div class="cx-skeleton-line {w_cls}"></div>
            </div>
            """
        )
    render_html(f'<div class="cx-skeleton-box">{"".join(row_html)}</div>')
