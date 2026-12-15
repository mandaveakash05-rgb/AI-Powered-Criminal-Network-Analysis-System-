"""Interactive theme-aware Plotly visualizations for CRIMENEX."""

from typing import Dict, List
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def _apply_command_layout(fig: go.Figure, tokens: Dict[str, str], height: int = 330) -> go.Figure:
    fig.update_layout(
        template=tokens["plotly_template"],
        paper_bgcolor=tokens["plotly_paper_bg"],
        plot_bgcolor=tokens["plotly_plot_bg"],
        font=dict(family="Inter, sans-serif", color=tokens["text_primary"], size=12),
        height=height,
        margin=dict(l=14, r=14, t=36, b=16),
        hoverlabel=dict(
            bgcolor=tokens["bg_input"],
            bordercolor=tokens["accent_cyan"],
            font=dict(family="JetBrains Mono, monospace", size=12, color=tokens["text_heading"]),
        ),
        xaxis=dict(gridcolor=tokens["plotly_grid"], zerolinecolor=tokens["plotly_grid"]),
        yaxis=dict(gridcolor=tokens["plotly_grid"], zerolinecolor=tokens["plotly_grid"]),
    )
    return fig


def build_activity_timeline_chart(
    calls_df: pd.DataFrame, transactions_df: pd.DataFrame, tokens: Dict[str, str]
) -> go.Figure:
    """Build the Command Center Case & Alert Activity timeline from real call & transaction dates."""
    frames = []
    if not calls_df.empty and "date" in calls_df.columns:
        c_grp = calls_df.groupby("date").size().reset_index(name="Events")
        c_grp["Stream"] = "CDR Calls"
        frames.append(c_grp)
    if not transactions_df.empty and "date" in transactions_df.columns:
        t_grp = transactions_df.groupby("date").size().reset_index(name="Events")
        t_grp["Stream"] = "Financial Transfers"
        frames.append(t_grp)

    if not frames:
        fig = go.Figure()
        fig.update_layout(title=dict(text="Case & Signal Activity Timeline", font=dict(size=14)))
        return _apply_command_layout(fig, tokens, height=310)

    combined = pd.concat(frames, ignore_index=True)
    totals = combined.groupby("date")["Events"].sum().reset_index().sort_values("date")

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=totals["date"],
            y=totals["Events"],
            mode="lines+markers",
            name="Total Signals",
            line=dict(color=tokens["accent_cyan"], width=3),
            marker=dict(size=6, color=tokens["accent_cyan_strong"]),
            fill="tozeroy",
            fillcolor="rgba(34, 211, 238, 0.10)"
            if tokens["mode"] == "dark"
            else "rgba(8, 145, 178, 0.12)",
            hovertemplate="<b>%{x}</b><br>Documented Events: %{y}<extra></extra>",
        )
    )
    fig.update_layout(
        title=dict(text="CASE & SIGNAL ACTIVITY TIMELINE", font=dict(size=13)),
        xaxis_title="Documented Date",
        yaxis_title="Recorded Events",
    )
    return _apply_command_layout(fig, tokens, height=310)


def build_signal_breakdown_chart(signal_counts: Dict[str, int], tokens: Dict[str, str]) -> go.Figure:
    df = pd.DataFrame(list(signal_counts.items()), columns=["Signal Type", "Count"]).sort_values(
        by="Count", ascending=True
    )
    colors = [
        tokens["accent_cyan"],
        "#14b8a6",
        tokens["accent_indigo"],
        tokens["status_warning"],
        tokens["status_danger"],
    ]
    bar_colors = [colors[i % len(colors)] for i in range(len(df))]

    fig = go.Figure(
        go.Bar(
            x=df["Count"],
            y=df["Signal Type"],
            orientation="h",
            marker=dict(color=bar_colors),
            text=df["Count"],
            textposition="outside",
            hovertemplate="<b>%{y}</b><br>Count: %{x}<extra></extra>",
        )
    )
    fig.update_layout(title=dict(text="Intelligence Signal Breakdown", font=dict(size=14)))
    return _apply_command_layout(fig, tokens, height=310)


def build_ingestion_volume_chart(dataset_df: pd.DataFrame, tokens: Dict[str, str]) -> go.Figure:
    fig = px.bar(
        dataset_df,
        x="Source Stream",
        y="Records Processed",
        text="Records Processed",
        color="Records Processed",
        color_continuous_scale=[[0, tokens["accent_indigo"]], [1, tokens["accent_cyan"]]],
    )
    fig.update_traces(
        textposition="outside",
        hovertemplate="<b>%{x}</b><br>Records: %{y}<extra></extra>",
    )
    fig.update_layout(
        title=dict(text="Multi-Source Data Ingestion Volume", font=dict(size=14)),
        coloraxis_showscale=False,
    )
    return _apply_command_layout(fig, tokens, height=300)


def build_centrality_bar_chart(
    df: pd.DataFrame,
    metric_col: str,
    title: str,
    bar_color: str,
    tokens: Dict[str, str],
) -> go.Figure:
    plot_df = df.sort_values(by=metric_col, ascending=True)
    fig = go.Figure(
        go.Bar(
            x=plot_df[metric_col],
            y=plot_df["name"],
            orientation="h",
            marker=dict(color=bar_color),
            customdata=plot_df.get("classified_role", pd.Series([""] * len(plot_df))),
            hovertemplate="<b>%{y}</b><br>Score: %{x:.4f}<br>Role: %{customdata}<extra></extra>",
        )
    )
    fig.update_layout(title=dict(text=title, font=dict(size=14)))
    return _apply_command_layout(fig, tokens, height=340)


def build_centrality_scatter_chart(df: pd.DataFrame, tokens: Dict[str, str]) -> go.Figure:
    plot_df = df.copy()
    if "total_connections" not in plot_df.columns:
        plot_df["total_connections"] = 5
    if "classified_role" not in plot_df.columns:
        plot_df["classified_role"] = "Network Associate"

    fig = px.scatter(
        plot_df,
        x="pagerank_score",
        y="betweenness_centrality",
        size="total_connections",
        color="classified_role",
        hover_name="name",
        hover_data={
            "person_id": True,
            "priority_score": ":.4f",
            "total_connections": True,
            "pagerank_score": ":.4f",
            "betweenness_centrality": ":.4f",
        },
        color_discrete_sequence=[
            tokens["status_danger"],
            tokens["status_warning"],
            tokens["accent_cyan"],
            tokens["accent_indigo"],
            tokens["status_success"],
        ],
    )
    fig.update_layout(
        title=dict(text="PageRank Influence vs. Betweenness Brokerage", font=dict(size=14)),
        xaxis_title="PageRank Centrality",
        yaxis_title="Betweenness Centrality",
        legend_title_text="Role",
    )
    return _apply_command_layout(fig, tokens, height=350)


def build_anomaly_score_chart(anomaly_df: pd.DataFrame, tokens: Dict[str, str]) -> go.Figure:
    top_df = anomaly_df.sort_values(by="anomaly_score", ascending=False).head(15).copy()
    top_df = top_df.sort_values(by="anomaly_score", ascending=True)
    color_map = {
        "Unusual Activity": tokens["status_danger"],
        "Normal Activity": tokens["accent_cyan"],
    }
    fig = px.bar(
        top_df,
        x="anomaly_score",
        y="name",
        orientation="h",
        color="activity_status",
        color_discrete_map=color_map,
        hover_data={"person_id": True, "anomaly_score": ":.4f"},
    )
    fig.update_layout(
        title=dict(text="ANOMALY SCORE DISTRIBUTION (TOP 15)", font=dict(size=13)),
        xaxis_title="Anomaly Score",
        yaxis_title="",
        legend_title_text="Status",
    )
    return _apply_command_layout(fig, tokens, height=360)


def build_feature_importance_chart(imp_df: pd.DataFrame, tokens: Dict[str, str]) -> go.Figure:
    plot_df = imp_df.sort_values(by="importance_pct", ascending=True)
    fig = go.Figure(
        go.Bar(
            x=plot_df["importance_pct"],
            y=plot_df["label"],
            orientation="h",
            marker=dict(color=tokens["accent_cyan"]),
            text=[f"{v:.1f}%" for v in plot_df["importance_pct"]],
            textposition="outside",
            hovertemplate="<b>%{y}</b><br>Relative Importance: %{x:.2f}%<extra></extra>",
        )
    )
    fig.update_layout(
        title=dict(text="Global Isolation Forest Feature Sensitivity (%)", font=dict(size=14)),
        xaxis_title="Sensitivity Share (%)",
    )
    return _apply_command_layout(fig, tokens, height=320)


def build_subject_attribution_chart(contrib_df: pd.DataFrame, tokens: Dict[str, str]) -> go.Figure:
    plot_df = contrib_df.sort_values(by="abs_z", ascending=True)
    colors = [
        tokens["status_danger"] if z >= 1.5 else (tokens["status_warning"] if z >= 0.75 else tokens["accent_cyan"])
        for z in plot_df["abs_z"]
    ]
    fig = go.Figure(
        go.Bar(
            x=plot_df["z_score"],
            y=plot_df["label"],
            orientation="h",
            marker=dict(color=colors),
            hovertemplate="<b>%{y}</b><br>Z-Score: %{x:.2f}σ<extra></extra>",
        )
    )
    fig.update_layout(
        title=dict(text="Subject Feature Deviation (Z-Score vs Cohort)", font=dict(size=14)),
        xaxis_title="Standard Deviations (σ) from Cohort Mean",
    )
    return _apply_command_layout(fig, tokens, height=310)


def build_confusion_matrix_chart(cm: List[List[int]], tokens: Dict[str, str]) -> go.Figure:
    labels = ["Normal (0)", "Flagged (1)"]
    fig = go.Figure(
        data=go.Heatmap(
            z=cm,
            x=labels,
            y=labels,
            text=[[str(val) for val in row] for row in cm],
            texttemplate="%{text}",
            textfont=dict(size=16),
            colorscale=[[0, tokens["bg_card_elevated"]], [1, tokens["accent_cyan"]]],
            showscale=False,
        )
    )
    fig.update_layout(
        title=dict(text="Confusion Matrix", font=dict(size=14)),
        xaxis_title="Model Prediction",
        yaxis_title="Reference Label",
    )
    return _apply_command_layout(fig, tokens, height=290)


def build_alert_source_chart(alerts_df: pd.DataFrame, tokens: Dict[str, str]) -> go.Figure:
    counts = alerts_df.groupby(["Source", "Severity"]).size().reset_index(name="Count")
    color_map = {
        "CRITICAL": tokens["status_danger"],
        "HIGH": tokens["status_warning"],
        "MEDIUM": tokens["accent_cyan"],
        "LOW": tokens["status_success"],
    }
    fig = px.bar(
        counts,
        x="Source",
        y="Count",
        color="Severity",
        barmode="stack",
        color_discrete_map=color_map,
        text="Count",
    )
    fig.update_layout(title=dict(text="Active Alerts by Source & Severity", font=dict(size=14)))
    return _apply_command_layout(fig, tokens, height=300)


def build_geo_city_chart(geo_df: pd.DataFrame, tokens: Dict[str, str]) -> go.Figure:
    fig = px.bar(
        geo_df,
        x="city",
        y=["registered_subjects", "documented_venues", "camera_alerts"],
        barmode="group",
        color_discrete_sequence=[tokens["accent_cyan"], tokens["accent_indigo"], tokens["status_warning"]],
    )
    fig.update_layout(
        title=dict(text="Documented Geographic Signal Breakdown by City", font=dict(size=14)),
        xaxis_title="Documented City",
        yaxis_title="Count",
        legend_title_text="Signal Type",
    )
    return _apply_command_layout(fig, tokens, height=320)
