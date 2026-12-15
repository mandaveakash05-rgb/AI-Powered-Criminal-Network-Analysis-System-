import pandas as pd
from pathlib import Path
import networkx as nx


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "processed"


def build_network_graph() -> nx.MultiDiGraph:
    persons = pd.read_csv(DATA_DIR / "persons_clean.csv")
    calls = pd.read_csv(DATA_DIR / "phone_records_clean.csv")
    transactions = pd.read_csv(DATA_DIR / "transactions_clean.csv")
    vehicles = pd.read_csv(DATA_DIR / "vehicles_clean.csv")
    locations = pd.read_csv(DATA_DIR / "locations_clean.csv")

    print("All datasets loaded successfully!")
    print(f"Persons: {len(persons)}")
    print(f"Phone calls: {len(calls)}")
    print(f"Transactions: {len(transactions)}")
    print(f"Vehicles: {len(vehicles)}")
    print(f"Locations: {len(locations)}")

    G = nx.MultiDiGraph()

    for _, person in persons.iterrows():
        G.add_node(
            person["person_id"],
            node_type="person",
            name=person["name"],
            city=person["city"],
            phone=person.get("phone", ""),
            organization=person.get("organization", ""),
        )

    for _, vehicle in vehicles.iterrows():
        plate = vehicle["vehicle_number"]
        G.add_node(
            vehicle["vehicle_id"],
            node_type="vehicle",
            name=plate,
            vehicle_number=plate,
        )

    for _, location in locations.iterrows():
        G.add_node(
            location["location_id"],
            node_type="location",
            name=location["location_name"],
            city=location["city"],
        )

    if "phone" in persons.columns:
        for _, person in persons.iterrows():
            phone = str(person.get("phone", "")).strip()
            if phone and phone.lower() != "nan":
                phone_id = f"phone_{phone}"
                G.add_node(phone_id, node_type="phone", name=phone)
                G.add_edge(person["person_id"], phone_id, relationship="USES_PHONE")

    if "organization" in persons.columns:
        for _, person in persons.iterrows():
            organization = str(person.get("organization", "")).strip()
            if organization and organization.lower() != "nan":
                organization_id = f"organization_{organization}"
                G.add_node(
                    organization_id,
                    node_type="organization",
                    name=organization,
                )
                G.add_edge(
                    person["person_id"],
                    organization_id,
                    relationship="AFFILIATED_WITH",
                )

    # One canonical location per city — linking every person to every
    # co-city venue previously inflated location nodes into fake hubs.
    canonical_location = {}
    for location_id, data in G.nodes(data=True):
        if data.get("node_type") != "location":
            continue
        city = str(data.get("city", "")).strip().lower()
        if city and city not in canonical_location:
            canonical_location[city] = location_id

    for person_id, data in G.nodes(data=True):
        if data.get("node_type") != "person":
            continue
        city = str(data.get("city", "")).strip().lower()
        location_id = canonical_location.get(city)
        if location_id:
            G.add_edge(
                person_id,
                location_id,
                relationship="ASSOCIATED_WITH_LOCATION",
            )

    print("\nGraph nodes created!")
    print(f"Total nodes: {G.number_of_nodes()}")

    for _, call in calls.iterrows():
        G.add_edge(
            call["caller"],
            call["receiver"],
            relationship="CALLS",
            duration_minutes=call["duration_minutes"],
            date=call["date"],
        )

    for _, transaction in transactions.iterrows():
        G.add_edge(
            transaction["sender"],
            transaction["receiver"],
            relationship="SENT_MONEY",
            amount=transaction["amount"],
            date=transaction["date"],
        )

    for _, vehicle in vehicles.iterrows():
        G.add_edge(
            vehicle["owner"],
            vehicle["vehicle_id"],
            relationship="OWNS",
        )

    print("\nGraph relationships created!")
    print(f"Total nodes: {G.number_of_nodes()}")
    print(f"Total relationships: {G.number_of_edges()}")

    GRAPH_FILE = DATA_DIR / "criminal_network.graphml"
    nx.write_graphml(G, GRAPH_FILE)
    print("\nGraph saved successfully!")
    print(f"Graph file: {GRAPH_FILE}")
    return G


if __name__ == "__main__":
    build_network_graph()
