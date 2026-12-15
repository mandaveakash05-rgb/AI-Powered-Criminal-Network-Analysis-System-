import pandas as pd
from pathlib import Path


# Project root directory
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Synthetic data directory
DATA_DIR = PROJECT_ROOT / "data" / "synthetic"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)



def load_data():
    """Load all synthetic datasets."""

    persons = pd.read_csv(DATA_DIR / "persons.csv")
    calls = pd.read_csv(DATA_DIR / "phone_records.csv")
    transactions = pd.read_csv(DATA_DIR / "transactions.csv")
    vehicles = pd.read_csv(DATA_DIR / "vehicles.csv")
    locations = pd.read_csv(DATA_DIR / "locations.csv")

    return persons, calls, transactions, vehicles, locations


def check_data(name, dataframe):
    """Display basic information about a dataset."""

    print(f"\n{'=' * 50}")
    print(f"{name}")
    print(f"{'=' * 50}")

    print(f"Number of records: {len(dataframe)}")
    print(f"Number of columns: {len(dataframe.columns)}")

    print("\nColumns:")
    print(list(dataframe.columns))

    print("\nMissing values:")
    print(dataframe.isnull().sum().to_string())

    print(f"\nDuplicate records: {dataframe.duplicated().sum()}")
    
def save_processed_data(persons, calls, transactions, vehicles, locations):
      """Save cleaned datasets."""

      persons.to_csv(PROCESSED_DIR / "persons_clean.csv", index=False)
      calls.to_csv(PROCESSED_DIR / "phone_records_clean.csv", index=False)
      transactions.to_csv(PROCESSED_DIR / "transactions_clean.csv", index=False)
      vehicles.to_csv(PROCESSED_DIR / "vehicles_clean.csv", index=False)
      locations.to_csv(PROCESSED_DIR / "locations_clean.csv", index=False)

      print("\nProcessed datasets saved successfully!")


if __name__ == "__main__":

    persons, calls, transactions, vehicles, locations = load_data()

    check_data("PERSONS", persons)
    check_data("PHONE CALLS", calls)
    check_data("TRANSACTIONS", transactions)
    check_data("VEHICLES", vehicles)
    check_data("LOCATIONS", locations)
    
        # Validate person references in phone calls
    person_ids = set(persons["person_id"])

    invalid_callers = calls[~calls["caller"].isin(person_ids)]
    invalid_receivers = calls[~calls["receiver"].isin(person_ids)]

    # Validate person references in transactions
    invalid_senders = transactions[~transactions["sender"].isin(person_ids)]
    invalid_transaction_receivers = transactions[
        ~transactions["receiver"].isin(person_ids)
    ]

    # Validate vehicle owners
    invalid_vehicle_owners = vehicles[~vehicles["owner"].isin(person_ids)]

    print("\n" + "=" * 50)
    print("RELATIONSHIP VALIDATION")
    print("=" * 50)

    print(f"Invalid callers: {len(invalid_callers)}")
    print(f"Invalid call receivers: {len(invalid_receivers)}")
    print(f"Invalid transaction senders: {len(invalid_senders)}")
    print(
        f"Invalid transaction receivers: "
        f"{len(invalid_transaction_receivers)}"
    )
    print(f"Invalid vehicle owners: {len(invalid_vehicle_owners)}")
    
    save_processed_data(
        persons,
        calls,
        transactions,
        vehicles,
        locations
    )