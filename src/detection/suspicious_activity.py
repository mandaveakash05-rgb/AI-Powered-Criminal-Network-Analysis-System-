import pandas as pd
from pathlib import Path


# ============================================================
# PROJECT PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data" / "processed"
REPORT_DIR = PROJECT_ROOT / "reports"

REPORT_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# LOAD DATA
# ============================================================

persons = pd.read_csv(DATA_DIR / "persons_clean.csv")
transactions = pd.read_csv(DATA_DIR / "transactions_clean.csv")
calls = pd.read_csv(DATA_DIR / "phone_records_clean.csv")


print("Data loaded successfully!")

print(f"Persons: {len(persons)}")
print(f"Transactions: {len(transactions)}")
print(f"Phone calls: {len(calls)}")


# ============================================================
# 1. LARGE TRANSACTION DETECTION
# ============================================================

transaction_threshold = transactions["amount"].quantile(0.90)

large_transactions = transactions[
    transactions["amount"] >= transaction_threshold
].copy()

large_transactions["alert_type"] = "Large Transaction"


# ============================================================
# 2. LONG PHONE CALL DETECTION
# ============================================================

call_threshold = calls["duration_minutes"].quantile(0.90)

long_calls = calls[
    calls["duration_minutes"] >= call_threshold
].copy()

long_calls["alert_type"] = "Long Phone Call"


# ============================================================
# 3. FREQUENT TRANSACTION PERSONS
# ============================================================

sender_counts = (
    transactions.groupby("sender")
    .size()
    .reset_index(name="transaction_count")
)

transaction_count_threshold = sender_counts["transaction_count"].quantile(0.90)

frequent_transaction_persons = sender_counts[
    sender_counts["transaction_count"] >= transaction_count_threshold
].copy()

frequent_transaction_persons["alert_type"] = "Frequent Transactions"


# ============================================================
# DISPLAY RESULTS
# ============================================================

print("\n" + "=" * 60)
print("SUSPICIOUS ACTIVITY ANALYSIS")
print("=" * 60)

print("\n1. LARGE TRANSACTIONS")
print("-" * 60)
print(f"Threshold: {transaction_threshold:.2f}")
print(f"Alerts detected: {len(large_transactions)}")

if len(large_transactions) > 0:
    print(
        large_transactions[
            ["transaction_id", "sender", "receiver", "amount"]
        ].to_string(index=False)
    )


print("\n2. LONG PHONE CALLS")
print("-" * 60)
print(f"Threshold: {call_threshold:.2f} minutes")
print(f"Alerts detected: {len(long_calls)}")

if len(long_calls) > 0:
    print(
        long_calls[
            ["call_id", "caller", "receiver", "duration_minutes"]
        ].to_string(index=False)
    )


print("\n3. FREQUENT TRANSACTION PERSONS")
print("-" * 60)
print(f"Threshold: {transaction_count_threshold:.0f} transactions")
print(f"Persons detected: {len(frequent_transaction_persons)}")

if len(frequent_transaction_persons) > 0:
    print(
        frequent_transaction_persons[
            ["sender", "transaction_count"]
        ].to_string(index=False)
    )


# ============================================================
# SAVE RESULTS
# ============================================================

large_transaction_file = REPORT_DIR / "large_transactions.csv"
long_calls_file = REPORT_DIR / "long_phone_calls.csv"
frequent_transactions_file = REPORT_DIR / "frequent_transaction_persons.csv"

large_transactions.to_csv(
    large_transaction_file,
    index=False
)

long_calls.to_csv(
    long_calls_file,
    index=False
)

frequent_transaction_persons.to_csv(
    frequent_transactions_file,
    index=False
)


# ============================================================
# FINAL MESSAGE
# ============================================================

print("\n" + "=" * 60)
print("SUSPICIOUS ACTIVITY ANALYSIS COMPLETED")
print("=" * 60)

print("\nReports saved:")

print(f"1. {large_transaction_file}")
print(f"2. {long_calls_file}")
print(f"3. {frequent_transactions_file}")

print(
    "\nNote: These are automated alerts based on unusual "
    "patterns in the synthetic dataset. They do not prove "
    "criminal activity."
)