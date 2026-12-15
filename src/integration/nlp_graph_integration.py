import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import networkx as nx
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "processed"
REPORT_DIR = PROJECT_ROOT / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def _safe_node_id(entity_type: str, entity: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", str(entity)).strip("_")
    return f"nlp_{entity_type}_{cleaned or 'entity'}"


def resolve_person_node(G: nx.Graph, entity_name: str) -> Optional[str]:
    name = str(entity_name).strip()
    if not name:
        return None

    for node_id, data in G.nodes(data=True):
        if str(data.get("node_type", "")).lower() != "person":
            continue
        if str(data.get("name", "")).strip().lower() == name.lower():
            return node_id
        if str(node_id).lower() == name.lower():
            return node_id

    match = re.match(r"person\s+(\d+)$", name, flags=re.IGNORECASE)
    if match:
        person_id = f"P{int(match.group(1)):03d}"
        if person_id in G:
            return person_id
    return None


def fuse_entities_into_graph(
    G: nx.Graph,
    extracted: List[Dict[str, str]],
    source: str = "NLP",
) -> Tuple[int, int]:
    nodes_added = 0
    edges_added = 0
    if not extracted:
        return nodes_added, edges_added

    report_person_nodes = []
    nlp_non_person_nodes = []

    for item in extracted:
        entity = str(item.get("entity", "")).strip()
        entity_type = str(item.get("entity_type", "unknown")).lower()
        if not entity:
            continue

        node_id = _safe_node_id(entity_type, entity)
        if node_id not in G:
            G.add_node(node_id, node_type=entity_type, name=entity, source=source)
            nodes_added += 1

        if entity_type == "person":
            matched = resolve_person_node(G, entity)
            report_person_nodes.append(matched or node_id)
            if matched and matched != node_id and not G.has_edge(matched, node_id):
                G.add_edge(matched, node_id, relationship="MENTIONED_IN_REPORT")
                edges_added += 1
        else:
            nlp_non_person_nodes.append(node_id)

    for person_node in dict.fromkeys(report_person_nodes):
        for entity_node in nlp_non_person_nodes:
            if person_node == entity_node:
                continue
            if G.has_edge(person_node, entity_node):
                continue
            G.add_edge(person_node, entity_node, relationship="MENTIONED_WITH")
            edges_added += 1

    return nodes_added, edges_added


def integrate_nlp_entities() -> nx.Graph:
    graph_file = DATA_DIR / "criminal_network.graphml"
    G = nx.read_graphml(graph_file)

    print("Existing graph loaded!")
    print(f"Nodes before NLP integration: {G.number_of_nodes()}")
    print(f"Relationships before NLP integration: {G.number_of_edges()}")

    entity_file = REPORT_DIR / "extracted_entities.csv"
    entities = pd.read_csv(entity_file)
    print(f"\nNLP entities loaded: {len(entities)}")

    extracted = entities.to_dict(orient="records")
    fuse_entities_into_graph(G, extracted, source="NLP")

    output_graph = DATA_DIR / "criminal_network_with_nlp.graphml"
    nx.write_graphml(G, output_graph)

    print("\n" + "=" * 60)
    print("NLP + GRAPH INTEGRATION COMPLETED")
    print("=" * 60)
    print(f"Total nodes: {G.number_of_nodes()}")
    print(f"Total relationships: {G.number_of_edges()}")
    print("\nUpdated graph saved successfully!")
    print(f"File: {output_graph}")
    return G


if __name__ == "__main__":
    integrate_nlp_entities()
