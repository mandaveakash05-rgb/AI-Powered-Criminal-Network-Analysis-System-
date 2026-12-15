import json
import io
import pandas as pd
import networkx as nx
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "processed"
REPORT_DIR = PROJECT_ROOT / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

DOCUMENTED_RELATIONSHIPS = {
    "CALLS",
    "SENT_MONEY",
    "OWNS",
    "ASSOCIATED_WITH_LOCATION",
    "USES_PHONE",
    "AFFILIATED_WITH",
    "VERIFIED_NLP",
    "OWNS_VEHICLE",
    "TRANSFERRED_TO",
    "LOCATED_NEAR",
}


def resolve_graph_file() -> Path:
    nlp_graph = DATA_DIR / "criminal_network_with_nlp.graphml"
    base_graph = DATA_DIR / "criminal_network.graphml"
    if nlp_graph.exists():
        return nlp_graph
    return base_graph


def load_network_graph() -> nx.Graph:
    """Load NetworkX graph from graphml file."""
    graph_file = resolve_graph_file()
    if graph_file.exists():
        try:
            return nx.read_graphml(graph_file)
        except Exception:
            return nx.Graph()
    return nx.Graph()


def classify_edge_provenance(relationship: str, edge_data: Optional[Dict[str, Any]] = None) -> str:
    """Distinguish documented relationships from inferred/unverified analytical links."""
    data = edge_data or {}
    prov = str(data.get("provenance", "")).strip()
    if prov in {"Documented", "Inferred"}:
        return prov
    source = str(data.get("source", "")).upper()
    rel_upper = str(relationship).upper()
    if source in {"LIVE_NLP", "NLP"} and rel_upper in {"MENTIONED_IN_REPORT", "MENTIONED_WITH"}:
        return "Inferred"
    if rel_upper in DOCUMENTED_RELATIONSHIPS or source == "VERIFIED_NLP":
        return "Documented"
    return "Inferred"


def detect_communities(G: nx.Graph) -> Dict[str, str]:
    """Detect structural communities using greedy modularity optimization."""
    if G.number_of_nodes() == 0:
        return {}
    U = nx.Graph(G.to_undirected() if G.is_directed() else G)
    if U.number_of_edges() == 0:
        return {n: "Community 1" for n in U.nodes()}
    try:
        communities = list(nx.community.greedy_modularity_communities(U))
        mapping: Dict[str, str] = {}
        for idx, comm in enumerate(communities, start=1):
            label = f"Community {idx}"
            for node_id in comm:
                mapping[node_id] = label
        return mapping
    except Exception:
        return {n: "Community 1" for n in U.nodes()}


def calculate_network_centralities(G: nx.Graph) -> pd.DataFrame:
    """
    Calculate comprehensive centrality metrics and community assignments for all nodes.
    Returns DataFrame with node ranking and role classification.
    """
    if G.number_of_nodes() == 0:
        return pd.DataFrame()

    U = nx.Graph(G.to_undirected() if G.is_directed() else G)
    degree_cent = nx.degree_centrality(U)
    betweenness_cent = nx.betweenness_centrality(U)

    try:
        pagerank_cent = nx.pagerank(U, alpha=0.85)
    except Exception:
        pagerank_cent = {n: 0.0 for n in U.nodes()}

    try:
        closeness_cent = nx.closeness_centrality(U)
    except Exception:
        closeness_cent = {n: 0.0 for n in U.nodes()}

    try:
        eigenvector_cent = nx.eigenvector_centrality(U, max_iter=500)
    except Exception:
        eigenvector_cent = {n: 0.0 for n in U.nodes()}

    communities = detect_communities(U)

    records = []
    for node_id in U.nodes():
        node_data = U.nodes[node_id]
        node_type = str(node_data.get("node_type", "unknown")).lower()
        name = str(node_data.get("name", node_id))

        deg = degree_cent.get(node_id, 0.0)
        bet = betweenness_cent.get(node_id, 0.0)
        pr = pagerank_cent.get(node_id, 0.0)
        close = closeness_cent.get(node_id, 0.0)
        eig = eigenvector_cent.get(node_id, 0.0)

        priority_score = (0.35 * pr) + (0.35 * bet) + (0.20 * deg) + (0.10 * eig)

        if pr > 0.015 and bet > 0.015:
            role = "Syndicate Ringleader"
        elif bet > 0.02:
            role = "Network Broker / Facilitator"
        elif deg > 0.08:
            role = "Communication Hub"
        elif node_type == "person":
            role = "Network Associate"
        else:
            role = f"Linked {node_type.title()}"

        records.append(
            {
                "person_id": node_id,
                "name": name,
                "node_type": node_type,
                "community": communities.get(node_id, "Community 1"),
                "priority_score": round(priority_score, 4),
                "pagerank_score": round(pr, 4),
                "betweenness_centrality": round(bet, 4),
                "degree_centrality": round(deg, 4),
                "closeness_centrality": round(close, 4),
                "eigenvector_centrality": round(eig, 4),
                "classified_role": role,
                "total_connections": U.degree(node_id),
            }
        )

    df = pd.DataFrame(records)
    if not df.empty:
        df = df.sort_values(by="priority_score", ascending=False).reset_index(drop=True)
    return df


def extract_relationship_timeline(G: nx.Graph) -> pd.DataFrame:
    """Extract dated edges from the graph for relationship timeline analysis."""
    rows = []
    for u, v, data in G.edges(data=True):
        date_val = str(data.get("date", "")).strip()
        if not date_val or date_val.lower() == "nan":
            continue
        rel = str(data.get("relationship", "CONNECTED"))
        prov = classify_edge_provenance(rel, data)
        u_name = str(G.nodes[u].get("name", u)) if u in G else str(u)
        v_name = str(G.nodes[v].get("name", v)) if v in G else str(v)
        detail = ""
        if "amount" in data:
            detail = f"Amount: {data.get('amount')}"
        elif "duration_minutes" in data:
            detail = f"Duration: {data.get('duration_minutes')} min"
        rows.append(
            {
                "date": date_val,
                "source_id": u,
                "source_name": u_name,
                "relationship": rel,
                "target_id": v,
                "target_name": v_name,
                "provenance": prov,
                "detail": detail,
            }
        )
    if not rows:
        return pd.DataFrame(
            columns=[
                "date",
                "source_id",
                "source_name",
                "relationship",
                "target_id",
                "target_name",
                "provenance",
                "detail",
            ]
        )
    return pd.DataFrame(rows).sort_values(by="date").reset_index(drop=True)


def export_graph_snapshot(G: nx.Graph) -> Tuple[str, bytes]:
    """Export subgraph as (JSON string, GraphML bytes)."""
    json_payload = json.dumps(nx.node_link_data(G), indent=2, default=str)
    buf = io.BytesIO()
    nx.write_graphml(G, buf)
    return json_payload, buf.getvalue()


def find_shortest_path(G: nx.Graph, source: str, target: str) -> Optional[Dict[str, Any]]:
    """Find the shortest path between source and target in the network graph."""
    if source not in G or target not in G:
        return None

    try:
        U = G.to_undirected() if G.is_directed() else G
        path_nodes = nx.shortest_path(U, source=source, target=target)

        path_details = []
        for i in range(len(path_nodes)):
            curr = path_nodes[i]
            curr_data = G.nodes[curr]
            node_info = {
                "step": i + 1,
                "node_id": curr,
                "name": curr_data.get("name", curr),
                "node_type": curr_data.get("node_type", "unknown"),
            }
            if i < len(path_nodes) - 1:
                nxt = path_nodes[i + 1]
                edge_data = G.get_edge_data(curr, nxt) or G.get_edge_data(nxt, curr) or {}
                if isinstance(edge_data, dict):
                    if 0 in edge_data:
                        rel = edge_data[0].get("relationship", "CONNECTED")
                        prov = classify_edge_provenance(rel, edge_data[0])
                    else:
                        rel = edge_data.get("relationship", "CONNECTED")
                        prov = classify_edge_provenance(rel, edge_data)
                else:
                    rel = "CONNECTED"
                    prov = "Inferred"
                node_info["relationship_to_next"] = rel
                node_info["provenance"] = prov
            path_details.append(node_info)

        return {
            "source": source,
            "target": target,
            "path_length": len(path_nodes) - 1,
            "nodes": path_nodes,
            "path_details": path_details,
        }
    except nx.NetworkXNoPath:
        return None
    except Exception:
        return None


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("AI GRAPH CENTRALITY & NETWORK INFLUENCER ANALYSIS")
    print("=" * 60)

    G = load_network_graph()
    print(f"Graph loaded successfully: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")

    df = calculate_network_centralities(G)
    if not df.empty and "node_type" in df.columns:
        persons_df = df[df["node_type"].str.lower() == "person"].copy()
    else:
        persons_df = df

    output_file = REPORT_DIR / "top_network_persons.csv"
    persons_df.to_csv(output_file, index=False)

    cols = [
        "person_id",
        "name",
        "classified_role",
        "priority_score",
        "pagerank_score",
        "betweenness_centrality",
    ]
    available = [c for c in cols if c in persons_df.columns]
    if persons_df.empty or not available:
        print("No person nodes available for ranking.")
    else:
        print(persons_df[available].head(10).to_string(index=False))
