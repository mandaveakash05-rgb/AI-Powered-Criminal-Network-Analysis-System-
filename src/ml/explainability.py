"""Explainable AI, feature attribution, and model evaluation for Isolation Forest."""

from typing import Any, Dict, List
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
from sklearn.preprocessing import StandardScaler

FEATURE_LABELS: Dict[str, str] = {
    "total_transactions": "Total Financial Transactions",
    "total_sent_amount": "Total Sent Amount",
    "average_sent_amount": "Average Transaction Amount",
    "maximum_sent_amount": "Maximum Single Transfer",
    "total_calls": "Total Phone Calls",
    "total_call_duration": "Total Call Duration (min)",
    "average_call_duration": "Average Call Duration (min)",
    "maximum_call_duration": "Maximum Single Call (min)",
}

MODEL_VERSION = "IsolationForest-v1.0 (n_estimators=200, contamination=0.10)"


def compute_global_feature_importance(anomaly_df: pd.DataFrame) -> pd.DataFrame:
    """Estimate global feature importance via perturbation sensitivity on Isolation Forest."""
    cols = [c for c in FEATURE_LABELS if c in anomaly_df.columns]
    if anomaly_df.empty or len(cols) < 2 or len(anomaly_df) < 5:
        return pd.DataFrame(columns=["feature", "label", "importance"])

    X = anomaly_df[cols].fillna(0).astype(float).values
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    contamination = 0.10 if len(X) >= 10 else max(0.01, 1 / max(len(X), 1))
    model = IsolationForest(n_estimators=200, contamination=contamination, random_state=42)
    model.fit(X_scaled)
    baseline = -model.decision_function(X_scaled)

    rng = np.random.default_rng(42)
    importances: List[Dict[str, Any]] = []
    for idx, col in enumerate(cols):
        X_perm = X_scaled.copy()
        X_perm[:, idx] = rng.permutation(X_perm[:, idx])
        perm_scores = -model.decision_function(X_perm)
        delta = float(np.mean(np.abs(perm_scores - baseline)))
        importances.append(
            {
                "feature": col,
                "label": FEATURE_LABELS[col],
                "importance": round(delta, 5),
            }
        )

    imp_df = pd.DataFrame(importances).sort_values(by="importance", ascending=False).reset_index(drop=True)
    total = imp_df["importance"].sum()
    if total > 0:
        imp_df["importance_pct"] = (imp_df["importance"] / total * 100.0).round(2)
    else:
        imp_df["importance_pct"] = 0.0
    return imp_df


def explain_subject_anomaly(person_id: str, anomaly_df: pd.DataFrame) -> Dict[str, Any]:
    """Compute per-feature Z-score contributions and human-readable explanation for a subject."""
    if anomaly_df.empty or "person_id" not in anomaly_df.columns:
        return {"found": False}

    match = anomaly_df[anomaly_df["person_id"].astype(str) == str(person_id)]
    if match.empty:
        return {"found": False}

    row = match.iloc[0]
    cols = [c for c in FEATURE_LABELS if c in anomaly_df.columns]
    contributions: List[Dict[str, Any]] = []

    for col in cols:
        series = pd.to_numeric(anomaly_df[col], errors="coerce").fillna(0.0)
        val = float(row.get(col, 0.0) or 0.0)
        mean = float(series.mean())
        std = float(series.std(ddof=0))
        z_score = (val - mean) / std if std > 1e-9 else 0.0
        contributions.append(
            {
                "feature": col,
                "label": FEATURE_LABELS[col],
                "subject_value": round(val, 2),
                "cohort_mean": round(mean, 2),
                "z_score": round(z_score, 2),
                "abs_z": round(abs(z_score), 2),
            }
        )

    contrib_df = pd.DataFrame(contributions).sort_values(by="abs_z", ascending=False).reset_index(drop=True)
    top_drivers = contrib_df.head(3)
    reasons = []
    for _, drv in top_drivers.iterrows():
        direction = "above" if drv["z_score"] >= 0 else "below"
        reasons.append(
            f"{drv['label']} is {abs(drv['z_score']):.2f}σ {direction} cohort average "
            f"({drv['subject_value']} vs {drv['cohort_mean']})"
        )

    return {
        "found": True,
        "person_id": str(row.get("person_id", person_id)),
        "name": str(row.get("name", person_id)),
        "anomaly_score": float(row.get("anomaly_score", 0.0)),
        "activity_status": str(row.get("activity_status", "Unknown")),
        "contributions": contrib_df,
        "reasons": reasons,
    }


def evaluate_model_against_reference(
    anomaly_df: pd.DataFrame,
    large_tx_df: pd.DataFrame,
    long_calls_df: pd.DataFrame,
    frequent_df: pd.DataFrame,
    reviews: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    """
    Evaluate Isolation Forest predictions against either human reviewer labels (when present)
    or deterministic rule-concordance reference labels (Large Tx / Long Call / High Freq).
    """
    if anomaly_df.empty or "person_id" not in anomaly_df.columns:
        return {"available": False}

    df = anomaly_df.copy()
    df["y_pred"] = (df["activity_status"] == "Unusual Activity").astype(int)

    # Check if human reviewer labels exist for enough records
    review_map: Dict[str, int] = {}
    for rev in reviews or []:
        pid = str(rev.get("person_id", ""))
        dec = str(rev.get("decision", ""))
        if dec == "Confirmed Signal":
            review_map[pid] = 1
        elif dec == "False Positive":
            review_map[pid] = 0

    if len(review_map) >= 4:
        eval_df = df[df["person_id"].astype(str).isin(review_map.keys())].copy()
        eval_df["y_true"] = eval_df["person_id"].astype(str).map(review_map)
        ground_truth_source = f"Human Reviewer Labels ({len(eval_df)} reviewed profiles)"
    else:
        flagged_rule_ids = set()
        if not large_tx_df.empty and "sender" in large_tx_df.columns:
            flagged_rule_ids.update(large_tx_df["sender"].astype(str).tolist())
        if not long_calls_df.empty and "caller" in long_calls_df.columns:
            flagged_rule_ids.update(long_calls_df["caller"].astype(str).tolist())
        if not frequent_df.empty and "sender" in frequent_df.columns:
            flagged_rule_ids.update(frequent_df["sender"].astype(str).tolist())
        eval_df = df.copy()
        eval_df["y_true"] = eval_df["person_id"].astype(str).isin(flagged_rule_ids).astype(int)
        ground_truth_source = "Rule-Concordance Benchmark (Large Tx / Long Calls / Frequent Tx)"

    y_true = eval_df["y_true"].values
    y_pred = eval_df["y_pred"].values
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])

    precision = float(precision_score(y_true, y_pred, zero_division=0))
    recall = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))

    false_positives = eval_df[(eval_df["y_pred"] == 1) & (eval_df["y_true"] == 0)].copy()
    false_negatives = eval_df[(eval_df["y_pred"] == 0) & (eval_df["y_true"] == 1)].copy()

    return {
        "available": True,
        "ground_truth_source": ground_truth_source,
        "confusion_matrix": cm.tolist(),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "total_evaluated": len(eval_df),
    }
