import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import networkx as nx
from fastapi.testclient import TestClient

from backend.main import app
from src.nlp.entity_extraction import extract_entities_from_text
from src.graph.network_analysis import load_network_graph, calculate_network_centralities, find_shortest_path

client = TestClient(app)

def test_backend_health():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"

def test_backend_statistics():
    response = client.get("/statistics")
    assert response.status_code == 200
    data = response.json()
    assert "total_persons" in data

def test_nlp_entity_extraction():
    text = "Person 28 was seen with Person 37 using phone 9876543210 and vehicle MH12AB1234 near Central Market, Pune."
    entities = extract_entities_from_text(text)
    assert len(entities) >= 4
    entity_types = {e["entity_type"] for e in entities}
    assert "PERSON" in entity_types
    assert "PHONE" in entity_types
    assert "VEHICLE" in entity_types
    assert "LOCATION" in entity_types

def test_graph_centrality_and_shortest_path():
    G = nx.Graph()
    G.add_node("P001", node_type="person", name="Rahul Patil")
    G.add_node("P002", node_type="person", name="Amit Sharma")
    G.add_node("C001", node_type="phone", name="9876543210")
    G.add_edge("P001", "C001", relationship="USES_PHONE")
    G.add_edge("C001", "P002", relationship="CALLS")

    df = calculate_network_centralities(G)
    assert not df.empty
    assert "priority_score" in df.columns

    path_res = find_shortest_path(G, "P001", "P002")
    assert path_res is not None
    assert path_res["path_length"] == 2
    assert path_res["nodes"] == ["P001", "C001", "P002"]

def test_nlp_api_endpoint():
    payload = {"text": "Person 28 contacted Person 37 using phone 9876543210."}
    response = client.post("/nlp/extract", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["total_extracted"] > 0

if __name__ == "__main__":
    print("Running system unit tests...")
    test_backend_health()
    print("[OK] test_backend_health passed!")
    test_backend_statistics()
    print("[OK] test_backend_statistics passed!")
    test_nlp_entity_extraction()
    print("[OK] test_nlp_entity_extraction passed!")
    test_graph_centrality_and_shortest_path()
    print("[OK] test_graph_centrality_and_shortest_path passed!")
    test_nlp_api_endpoint()
    print("[OK] test_nlp_api_endpoint passed!")
    print("\nALL 5 SYSTEM TESTS PASSED SUCCESSFULLY!")
