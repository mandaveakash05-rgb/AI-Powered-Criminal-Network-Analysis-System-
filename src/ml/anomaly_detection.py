import pandas as pd
import numpy as np
from pathlib import Path

from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "processed"
REPORT_DIR = PROJECT_ROOT / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

NUMERIC_COLUMNS = [
    "total_transactions",
    "total_sent_amount",
    "average_sent_amount",
    "maximum_sent_amount",
    "total_calls",
    "total_call_duration",
    "average_call_duration",
    "maximum_call_duration",
]


def run_anomaly_detection() -> pd.DataFrame:
    persons = pd.read_csv(DATA_DIR / "persons_clean.csv")
    transactions = pd.read_csv(DATA_DIR / "transactions_clean.csv")
    calls = pd.read_csv(DATA_DIR / "phone_records_clean.csv")

    print("Data loaded successfully!")
    print(f"Persons: {len(persons)}")
    print(f"Transactions: {len(transactions)}")
    print(f"Phone calls: {len(calls)}")

    transaction_features = transactions.groupby("sender").agg(
        total_transactions=("transaction_id", "count"),
        total_sent_amount=("amount", "sum"),
        average_sent_amount=("amount", "mean"),
        maximum_sent_amount=("amount", "max"),
    ).reset_index().rename(columns={"sender": "person_id"})

    call_features = calls.groupby("caller").agg(
        total_calls=("call_id", "count"),
        total_call_duration=("duration_minutes", "sum"),
        average_call_duration=("duration_minutes", "mean"),
        maximum_call_duration=("duration_minutes", "max"),
    ).reset_index().rename(columns={"caller": "person_id"})

    features = persons[["person_id", "name", "age", "city"]].copy()
    features = features.merge(transaction_features, on="person_id", how="left")
    features = features.merge(call_features, on="person_id", how="left")
    features[NUMERIC_COLUMNS] = features[NUMERIC_COLUMNS].fillna(0)

    X = features[NUMERIC_COLUMNS].copy()
    if len(X) == 0:
        features["anomaly"] = pd.Series(dtype=int)
        features["anomaly_score"] = pd.Series(dtype=float)
        features["activity_status"] = pd.Series(dtype=str)
        return features

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    contamination = 0.10 if len(X) >= 10 else max(0.01, 1 / max(len(X), 1))
    model = IsolationForest(
        n_estimators=200,
        contamination=contamination,
        random_state=42,
    )
    model.fit(X_scaled)

    features["anomaly"] = model.predict(X_scaled)
    features["anomaly_score"] = -model.decision_function(X_scaled)
    features["activity_status"] = np.where(
        features["anomaly"] == -1,
        "Unusual Activity",
        "Normal Activity",
    )
    features = features.sort_values(by="anomaly_score", ascending=False)

    print("\n" + "=" * 60)
    print("AI ANOMALY DETECTION RESULTS")
    print("=" * 60)
    print(
        features[
            [
                "person_id",
                "name",
                "total_transactions",
                "total_sent_amount",
                "total_calls",
                "anomaly_score",
                "activity_status",
            ]
        ].head(10).to_string(index=False)
    )

    anomaly_count = int((features["anomaly"] == -1).sum())
    print("\n" + "=" * 60)
    print(f"Unusual persons detected: {anomaly_count}")
    print("=" * 60)

    output_file = REPORT_DIR / "ai_anomaly_results.csv"
    features.to_csv(output_file, index=False)
    print("\nAI anomaly analysis completed!")
    print(f"Results saved to: {output_file}")
    print(
        "\nNote: Anomaly detection identifies unusual patterns "
        "in the synthetic dataset. It does not determine whether "
        "a person committed a crime."
    )
    return features


if __name__ == "__main__":
    run_anomaly_detection()
