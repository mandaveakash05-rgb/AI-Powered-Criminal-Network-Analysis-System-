import pandas as pd
import random
from pathlib import Path

# -----------------------------
# Project data settings
# -----------------------------

random.seed(42)

NUM_PERSONS = 100
NUM_CALLS = 300
NUM_TRANSACTIONS = 200
NUM_VEHICLES = 50
NUM_LOCATIONS = 30

OUTPUT_DIR = Path(__file__).parent


# -----------------------------
# 1. Generate Persons
# -----------------------------

names = [
    "Rahul Patil", "Amit Sharma", "Vijay More", "Sagar Jadhav",
    "Akash Pawar", "Rohit Deshmukh", "Nikhil Shinde",
    "Pratik Joshi", "Kunal Mane", "Sachin Chavan"
]

persons = []

for i in range(1, NUM_PERSONS + 1):
    person_id = f"P{i:03d}"

    if i <= len(names):
        name = names[i - 1]
    else:
        name = f"Person {i}"

    age = random.randint(20, 60)

    city = random.choice([
        "Pune",
        "Mumbai",
        "Solapur",
        "Kolhapur",
        "Satara"
    ])

    persons.append({
        "person_id": person_id,
        "name": name,
        "age": age,
        "city": city
    })

persons_df = pd.DataFrame(persons)


# -----------------------------
# 2. Generate Phone Calls
# -----------------------------

calls = []

for i in range(1, NUM_CALLS + 1):

    caller = random.choice(persons)["person_id"]
    receiver = random.choice(persons)["person_id"]

    while receiver == caller:
        receiver = random.choice(persons)["person_id"]

    calls.append({
        "call_id": f"C{i:04d}",
        "caller": caller,
        "receiver": receiver,
        "duration_minutes": random.randint(1, 60),
        "date": f"2026-08-{random.randint(1, 28):02d}"
    })

calls_df = pd.DataFrame(calls)


# -----------------------------
# 3. Generate Transactions
# -----------------------------

transactions = []

for i in range(1, NUM_TRANSACTIONS + 1):

    sender = random.choice(persons)["person_id"]
    receiver = random.choice(persons)["person_id"]

    while receiver == sender:
        receiver = random.choice(persons)["person_id"]

    transactions.append({
        "transaction_id": f"T{i:04d}",
        "sender": sender,
        "receiver": receiver,
        "amount": random.randint(1000, 100000),
        "date": f"2026-08-{random.randint(1, 28):02d}"
    })

transactions_df = pd.DataFrame(transactions)


# -----------------------------
# 4. Generate Vehicles
# -----------------------------

vehicles = []

for i in range(1, NUM_VEHICLES + 1):

    owner = random.choice(persons)["person_id"]

    vehicles.append({
        "vehicle_id": f"V{i:03d}",
        "vehicle_number": f"MH12AB{i:04d}",
        "owner": owner
    })

vehicles_df = pd.DataFrame(vehicles)


# -----------------------------
# 5. Generate Locations
# -----------------------------

location_names = [
    "Pune Railway Station",
    "Mumbai Central",
    "Solapur Bus Stand",
    "Kolhapur Market",
    "Satara Highway",
    "Pune Camp",
    "Mumbai Airport",
    "Solapur Market",
    "Kolhapur Railway Station",
    "Satara Bus Stand"
]

locations = []

for i in range(1, NUM_LOCATIONS + 1):

    location_name = random.choice(location_names)

    locations.append({
        "location_id": f"L{i:03d}",
        "location_name": location_name,
        "city": random.choice([
            "Pune",
            "Mumbai",
            "Solapur",
            "Kolhapur",
            "Satara"
        ])
    })

locations_df = pd.DataFrame(locations)


# -----------------------------
# 6. Save CSV files
# -----------------------------

persons_df.to_csv(OUTPUT_DIR / "persons.csv", index=False)
calls_df.to_csv(OUTPUT_DIR / "phone_records.csv", index=False)
transactions_df.to_csv(OUTPUT_DIR / "transactions.csv", index=False)
vehicles_df.to_csv(OUTPUT_DIR / "vehicles.csv", index=False)
locations_df.to_csv(OUTPUT_DIR / "locations.csv", index=False)

print("Synthetic dataset generated successfully!")
print()
print(f"Persons: {len(persons_df)}")
print(f"Phone calls: {len(calls_df)}")
print(f"Transactions: {len(transactions_df)}")
print(f"Vehicles: {len(vehicles_df)}")
print(f"Locations: {len(locations_df)}")