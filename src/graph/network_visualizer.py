import networkx as nx
from pyvis.network import Network
from pathlib import Path


# ============================================================
# PROJECT PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

GRAPH_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "criminal_network_with_nlp.graphml"
)

OUTPUT_FILE = (
    PROJECT_ROOT
    / "reports"
    / "network_visualization.html"
)


# ============================================================
# LOAD GRAPH
# ============================================================

G = nx.read_graphml(GRAPH_FILE)

print("NLP-integrated graph loaded successfully!")
print(f"Total nodes: {G.number_of_nodes()}")
print(f"Total relationships: {G.number_of_edges()}")


# ============================================================
# CREATE PYVIS NETWORK
# ============================================================

net = Network(
    height="800px",
    width="100%",
    bgcolor="#111111",
    font_color="white",
    directed=False
)

net.barnes_hut(
    gravity=-3000,
    central_gravity=0.2,
    spring_length=150,
    spring_strength=0.03,
    damping=0.09
)


# ============================================================
# ADD NODES
# ============================================================

for node_id, data in G.nodes(data=True):

    node_type = str(
        data.get("node_type", "unknown")
    ).lower()

    name = str(
        data.get("name", node_id)
    )

    # Default appearance
    node_color = "#97C2FC"
    node_size = 18

    # Person
    if node_type == "person":
        node_color = "#FF6B6B"
        node_size = 25

    # Phone
    elif node_type == "phone":
        node_color = "#FFD166"
        node_size = 20

    # Vehicle
    elif node_type == "vehicle":
        node_color = "#06D6A0"
        node_size = 20

    # Location
    elif node_type == "location":
        node_color = "#4D96FF"
        node_size = 22

    # Organization
    elif node_type == "organization":
        node_color = "#C77DFF"
        node_size = 22

    # NLP entities
    if data.get("source") == "NLP":
        node_size = 28

    net.add_node(
        node_id,
        label=name,
        title=f"Type: {node_type}<br>Name: {name}",
        color=node_color,
        size=node_size
    )


# ============================================================
# ADD EDGES
# ============================================================

for source, target, data in G.edges(data=True):

    relationship = str(
        data.get("relationship", "CONNECTED")
    )

    net.add_edge(
        source,
        target,
        title=relationship,
        label=relationship
    )


# ============================================================
# SAVE VISUALIZATION
# ============================================================

net.write_html(str(OUTPUT_FILE))


# ============================================================
# FINAL MESSAGE
# ============================================================

print("\n" + "=" * 60)
print("NETWORK VISUALIZATION CREATED")
print("=" * 60)

print(f"Nodes displayed: {G.number_of_nodes()}")
print(f"Relationships displayed: {G.number_of_edges()}")

print("\nVisualization saved successfully!")
print(f"Open this file:")
print(OUTPUT_FILE)