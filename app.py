from datetime import datetime
from pathlib import Path
import sys

import networkx as nx
import pandas as pd
import requests
import streamlit as st

# ============================================================
# PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="Criminal Network Analysis System",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================
# PROJECT PATHS & IMPORTS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.components import (
    render_sidebar,
    render_status_footer,
    render_top_toolbar,
)
from dashboard.pages_intel import (
    render_ai_pattern_analysis,
    render_alert_center,
    render_evidence_management,
    render_geospatial_intelligence,
    render_nlp_intelligence,
    render_reports,
    render_settings,
)
from dashboard.pages_ops import (
    render_case_management,
    render_command_center,
    render_network_intelligence,
    render_persons_intelligence,
)
from dashboard.theme import init_theme, inject_theme_css
from src.storage.db_service import (
    ensure_tables_and_seed,
    list_cases_local,
    list_persons_local,
)

DATA_DIR = PROJECT_ROOT / "data" / "processed"
REPORT_DIR = PROJECT_ROOT / "reports"
UPLOAD_DIR = PROJECT_ROOT / "uploads" / "persons"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

ensure_tables_and_seed()

DEFAULT_API_URL = "http://127.0.0.1:8000"
COMPACT_RECORD_LIMIT = 10
CAMERA_ALERT_FILE = REPORT_DIR / "camera_alerts.csv"
CAMERA_ALERT_COLUMNS = [
    "Timestamp",
    "Source",
    "Alert",
    "Subject",
    "Severity",
    "Camera",
    "Zone",
    "Confidence",
    "Human Review",
    "Notes",
]

# ============================================================
# SESSION STATE & THEME INITIALIZATION
# ============================================================

if "api_url" not in st.session_state:
    st.session_state.api_url = DEFAULT_API_URL
if "last_refreshed" not in st.session_state:
    st.session_state.last_refreshed = datetime.now().strftime("%H:%M:%S")

theme_mode = init_theme()
tokens = inject_theme_css()

# ============================================================
# DATA & API HELPER FUNCTIONS
# ============================================================


def load_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def apply_scope(df: pd.DataFrame, scope: str) -> pd.DataFrame:
    if df.empty or scope != "Compact (10 Records)":
        return df
    return df.head(COMPACT_RECORD_LIMIT).copy()


def api_request(method: str, endpoint: str, api_url: str, **kwargs):
    url = f"{api_url.rstrip('/')}{endpoint}"
    try:
        return requests.request(method, url, timeout=4, **kwargs)
    except requests.RequestException:
        return None


def api_ok(response) -> bool:
    return response is not None and 200 <= response.status_code < 300


def load_camera_alerts() -> pd.DataFrame:
    if not CAMERA_ALERT_FILE.exists():
        return pd.DataFrame(columns=CAMERA_ALERT_COLUMNS)
    try:
        df = pd.read_csv(CAMERA_ALERT_FILE)
        for col in CAMERA_ALERT_COLUMNS:
            if col not in df.columns:
                df[col] = ""
        return df[CAMERA_ALERT_COLUMNS]
    except Exception:
        return pd.DataFrame(columns=CAMERA_ALERT_COLUMNS)


def save_camera_alert(alert: dict) -> None:
    existing = load_camera_alerts()
    new_row = {col: alert.get(col, "") for col in CAMERA_ALERT_COLUMNS}
    updated = pd.concat([pd.DataFrame([new_row]), existing], ignore_index=True)
    updated.to_csv(CAMERA_ALERT_FILE, index=False)


def load_graph_data(scope: str) -> nx.Graph:
    graph_file = DATA_DIR / "criminal_network_with_nlp.graphml"
    if not graph_file.exists():
        graph_file = DATA_DIR / "criminal_network.graphml"
    if not graph_file.exists():
        return nx.Graph()
    try:
        graph = nx.read_graphml(graph_file)
        if scope == "Compact (10 Records)" and graph.number_of_nodes() > COMPACT_RECORD_LIMIT:
            nodes = list(graph.nodes())[:COMPACT_RECORD_LIMIT]
            return graph.subgraph(nodes).copy()
        return graph
    except Exception:
        return nx.Graph()


def build_unified_alerts(
    large_tx_df: pd.DataFrame,
    long_calls_df: pd.DataFrame,
    anomaly_df: pd.DataFrame,
    camera_df: pd.DataFrame,
) -> pd.DataFrame:
    rows = []

    if not anomaly_df.empty and "activity_status" in anomaly_df.columns:
        flagged = anomaly_df[anomaly_df["activity_status"] == "Unusual Activity"]
        for _, row in flagged.iterrows():
            rows.append(
                {
                    "Source": "AI Anomaly ML",
                    "Alert": f"Score {float(row.get('anomaly_score', 0.0)):.3f}",
                    "Subject": str(row.get("name", row.get("person_id", "Unknown"))),
                    "Severity": "HIGH",
                    "Details": f"Tx: {int(row.get('total_transactions', 0))} | Calls: {int(row.get('total_calls', 0))}",
                }
            )

    for _, row in large_tx_df.iterrows():
        rows.append(
            {
                "Source": "Financial",
                "Alert": "Large Transaction",
                "Subject": str(row.get("sender", row.get("person_id", "Unknown"))),
                "Severity": "MEDIUM",
                "Details": f"Amount: {row.get('amount', '')} -> {row.get('receiver', '-')}",
            }
        )

    for _, row in long_calls_df.iterrows():
        rows.append(
            {
                "Source": "Communication",
                "Alert": "Long Phone Call",
                "Subject": str(row.get("caller", row.get("person_id", "Unknown"))),
                "Severity": "MEDIUM",
                "Details": f"Duration: {row.get('duration_minutes', '')} min -> {row.get('receiver', '-')}",
            }
        )

    if not camera_df.empty:
        for _, row in camera_df.iterrows():
            rows.append(
                {
                    "Source": str(row.get("Source", "Camera Simulation")),
                    "Alert": str(row.get("Alert", "Surveillance Event")),
                    "Subject": str(row.get("Subject", "Unknown")),
                    "Severity": str(row.get("Severity", "HIGH")).upper(),
                    "Details": f"{row.get('Camera', '')} · {row.get('Zone', '')} ({row.get('Confidence', '')})",
                }
            )

    if not rows:
        return pd.DataFrame(columns=["Source", "Alert", "Subject", "Severity", "Details"])
    return pd.DataFrame(rows)


def refresh_telemetry_callback() -> None:
    st.session_state.last_refreshed = datetime.now().strftime("%H:%M:%S")


# ============================================================
# LOAD TELEMETRY, DATASETS, CASES & GRAPH
# ============================================================

dataset_scope = st.session_state.get("dataset_scope", "Full Dataset")

persons = apply_scope(load_csv(DATA_DIR / "persons_clean.csv"), dataset_scope)
calls = apply_scope(load_csv(DATA_DIR / "phone_records_clean.csv"), dataset_scope)
transactions = apply_scope(load_csv(DATA_DIR / "transactions_clean.csv"), dataset_scope)
vehicles = apply_scope(load_csv(DATA_DIR / "vehicles_clean.csv"), dataset_scope)
locations = apply_scope(load_csv(DATA_DIR / "locations_clean.csv"), dataset_scope)

network_results = apply_scope(load_csv(REPORT_DIR / "top_network_persons.csv"), dataset_scope)
anomaly_results = apply_scope(load_csv(REPORT_DIR / "ai_anomaly_results.csv"), dataset_scope)
large_transactions = apply_scope(load_csv(REPORT_DIR / "large_transactions.csv"), dataset_scope)
long_calls = apply_scope(load_csv(REPORT_DIR / "long_phone_calls.csv"), dataset_scope)
frequent_persons = apply_scope(load_csv(REPORT_DIR / "frequent_transaction_persons.csv"), dataset_scope)
entities = apply_scope(load_csv(REPORT_DIR / "extracted_entities.csv"), dataset_scope)
camera_alerts_df = load_camera_alerts()

G = load_graph_data(dataset_scope)
total_nodes = G.number_of_nodes()
total_relationships = G.number_of_edges()

unified_alerts_df = build_unified_alerts(
    large_transactions, long_calls, anomaly_results, camera_alerts_df
)
total_alerts = len(unified_alerts_df)

health_response = api_request("GET", "/health", st.session_state.api_url)
api_online = api_ok(health_response)

cases_resp = api_request("GET", "/cases", st.session_state.api_url)
cases_list = cases_resp.json() if api_ok(cases_resp) else list_cases_local()

# ============================================================
# SIDEBAR & TOP TOOLBAR
# ============================================================

page, dataset_scope = render_sidebar(
    api_online=api_online,
    total_nodes=total_nodes,
    total_edges=total_relationships,
    total_alerts=total_alerts,
    theme_mode=theme_mode,
)

alert_preview_rows = (
    unified_alerts_df[["Source", "Alert", "Subject", "Severity"]].to_dict(orient="records")
    if not unified_alerts_df.empty
    else []
)

render_top_toolbar(
    active_page=page,
    api_online=api_online,
    alert_summary=alert_preview_rows,
    total_alerts=total_alerts,
    last_refreshed=st.session_state.last_refreshed,
    theme_mode=theme_mode,
    persons_df=persons,
    cases_list=cases_list,
    graph=G,
    on_refresh=refresh_telemetry_callback,
)

# ============================================================
# PAGE ROUTING (ALL 11 CRIMENEX MODULES)
# ============================================================

ctx = {
    "tokens": tokens,
    "theme_mode": theme_mode,
    "dataset_scope": dataset_scope,
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "persons": persons,
    "calls": calls,
    "transactions": transactions,
    "vehicles": vehicles,
    "locations": locations,
    "network_results": network_results,
    "anomaly_results": anomaly_results,
    "large_transactions": large_transactions,
    "long_calls": long_calls,
    "frequent_persons": frequent_persons,
    "entities": entities,
    "camera_alerts_df": camera_alerts_df,
    "unified_alerts_df": unified_alerts_df,
    "G": G,
    "total_nodes": total_nodes,
    "total_relationships": total_relationships,
    "total_alerts": total_alerts,
    "cases_list": cases_list,
    "api_online": api_online,
    "api_url": st.session_state.api_url,
    "api_request": api_request,
    "api_ok": api_ok,
    "apply_scope": apply_scope,
    "load_camera_alerts": load_camera_alerts,
    "save_camera_alert": save_camera_alert,
    "refresh_cb": refresh_telemetry_callback,
    "persons_db_fallback": list_persons_local,
    "load_full_graph": lambda: load_graph_data("Full Dataset"),
}

PAGE_HANDLERS = {
    "Command Center": render_command_center,
    "Network Intelligence": render_network_intelligence,
    "Persons Intelligence": render_persons_intelligence,
    "Case Management": render_case_management,
    "AI Pattern Analysis": render_ai_pattern_analysis,
    "NLP Intelligence": render_nlp_intelligence,
    "Geospatial Intelligence": render_geospatial_intelligence,
    "Evidence Management": render_evidence_management,
    "Alert Center": render_alert_center,
    "Reports": render_reports,
    "Settings": render_settings,
}

PAGE_HANDLERS[page](ctx)

render_status_footer(
    api_online=api_online,
    scope=dataset_scope,
    synced_at=st.session_state.last_refreshed,
)
