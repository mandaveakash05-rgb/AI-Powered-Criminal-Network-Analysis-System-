"""NLP Intelligence pipeline: NER, relationships, keywords, summarization, and verified fusion."""

from collections import Counter
import re
from typing import Any, Dict, List, Tuple
import networkx as nx

from src.integration.nlp_graph_integration import _safe_node_id, resolve_person_node
from src.nlp.entity_extraction import extract_entities_from_text

STOPWORDS = {
    "the", "and", "for", "with", "near", "using", "was", "were", "that", "this",
    "from", "into", "about", "regarding", "police", "received", "intelligence",
    "report", "person", "meeting", "number", "used", "connected", "mentioned",
    "have", "has", "had", "been", "they", "their", "them", "when", "where",
    "which", "while", "after", "before", "under", "over", "between", "through",
}


def extract_keywords_from_text(text: str, top_k: int = 10) -> List[Dict[str, Any]]:
    """Extract salient investigative keywords using cleaned token frequency."""
    tokens = re.findall(r"\b[A-Za-z][A-Za-z0-9_-]{2,}\b", text)
    filtered = [t.lower() for t in tokens if t.lower() not in STOPWORDS]
    counts = Counter(filtered)
    return [{"keyword": word, "frequency": freq} for word, freq in counts.most_common(top_k)]


def summarize_document(text: str, max_sentences: int = 3) -> str:
    """Generate an extractive summary ranking sentences by entity & keyword density."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    if len(sentences) <= max_sentences:
        return " ".join(sentences)

    keywords = {k["keyword"] for k in extract_keywords_from_text(text, top_k=12)}
    entities = {e["entity"].lower() for e in extract_entities_from_text(text)}

    scored: List[Tuple[float, int, str]] = []
    for idx, sent in enumerate(sentences):
        lower_s = sent.lower()
        ent_hits = sum(1 for ent in entities if ent in lower_s)
        kw_hits = sum(1 for kw in keywords if kw in lower_s)
        score = (ent_hits * 2.5) + kw_hits + (0.5 if idx == 0 else 0.0)
        scored.append((score, idx, sent))

    top = sorted(scored, key=lambda x: x[0], reverse=True)[:max_sentences]
    ordered = sorted(top, key=lambda x: x[1])
    return " ".join(s for _, _, s in ordered)


def extract_relationships_from_text(text: str) -> List[Dict[str, Any]]:
    """
    Extract candidate entity-to-entity relationships per sentence for human verification.
    Never writes directly into the trusted graph without reviewer approval.
    """
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    candidates: List[Dict[str, Any]] = []
    seen = set()

    for sent in sentences:
        ents = extract_entities_from_text(sent)
        persons = [e for e in ents if e["entity_type"] == "PERSON"]
        others = [e for e in ents if e["entity_type"] != "PERSON"]
        lower_s = sent.lower()

        # Person-to-Person links in same sentence
        for i in range(len(persons)):
            for j in range(i + 1, len(persons)):
                rel = "CONTACTED" if any(w in lower_s for w in ["call", "contact", "phone"]) else "CO_MENTIONED"
                key = (persons[i]["entity"], rel, persons[j]["entity"])
                if key not in seen:
                    seen.add(key)
                    candidates.append(
                        {
                            "source_entity": persons[i]["entity"],
                            "source_type": "person",
                            "relationship": rel,
                            "target_entity": persons[j]["entity"],
                            "target_type": "person",
                            "confidence": 0.82 if rel == "CONTACTED" else 0.70,
                        }
                    )

        # Person-to-Asset/Location/Org links
        for p in persons:
            for o in others:
                otype = o["entity_type"].lower()
                if otype == "phone":
                    rel, conf = "USES_PHONE", 0.90
                elif otype == "vehicle":
                    rel, conf = "OWNS_VEHICLE", 0.85
                elif otype == "account":
                    rel, conf = "TRANSFERRED_TO", 0.84
                elif otype == "location":
                    rel, conf = "LOCATED_NEAR", 0.78
                elif otype == "organization":
                    rel, conf = "AFFILIATED_WITH", 0.80
                else:
                    rel, conf = "MENTIONED_WITH", 0.72

                key = (p["entity"], rel, o["entity"])
                if key not in seen:
                    seen.add(key)
                    candidates.append(
                        {
                            "source_entity": p["entity"],
                            "source_type": "person",
                            "relationship": rel,
                            "target_entity": o["entity"],
                            "target_type": otype,
                            "confidence": conf,
                        }
                    )

    return candidates


def fuse_verified_relationship_into_graph(
    G: nx.Graph,
    source_entity: str,
    source_type: str,
    target_entity: str,
    target_type: str,
    relationship: str,
) -> Tuple[int, int]:
    """Fuse a single human-verified relationship into the trusted NetworkX graph."""
    nodes_added = 0
    edges_added = 0

    def _resolve_or_add(entity: str, etype: str) -> str:
        nonlocal nodes_added
        et = etype.lower()
        if et == "person":
            matched = resolve_person_node(G, entity)
            if matched:
                return matched
        nid = _safe_node_id(et, entity)
        if nid not in G:
            G.add_node(nid, node_type=et, name=entity, source="VERIFIED_NLP")
            nodes_added += 1
        return nid

    u = _resolve_or_add(source_entity, source_type)
    v = _resolve_or_add(target_entity, target_type)
    if u != v and not G.has_edge(u, v):
        G.add_edge(u, v, relationship=relationship, source="VERIFIED_NLP", provenance="Documented")
        edges_added += 1

    return nodes_added, edges_added
