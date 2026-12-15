# Criminal Network Analysis System – Project Architecture

## System Overview
The **Criminal Network Analysis System** is an AI-powered investigative intelligence platform built directly on the existing Streamlit + FastAPI + SQLite + NetworkX + Scikit-learn codebase.

```text
[ Multi-Source Data: CSVs, GraphML, Uploaded Docs, Evidence Files ]
                                │
        ┌───────────────────────┼───────────────────────┐
        ▼                       ▼                       ▼
[ NLP Pipeline ]     [ NetworkX & PyVis ]     [ Isolation Forest + XAI ]
  (src/nlp/*)          (src/graph/*)            (src/ml/*)
(Verified Queue)    (Doc vs Inferred Links)   (Metrics & Human Review)
        │                       │                       │
        └───────────────────────┼───────────────────────┘
                                ▼
      [ FastAPI REST Backend + SQLite DB (backend/* & src/storage/*) ]
        ├── Persons & Cases Registry + Notes, Links & History
        ├── Evidence Vault (SHA-256 + Immutable Storage)
        ├── AI Human Review & NLP Verification Queues
        ├── RBAC Auth (PBKDF2 + HS256 JWT), Audit Logs & DB Backup
                                │
                                ▼
      [ Criminal Network Analysis System UI (app.py + dashboard/*) ]
        ├── 11 Operational Pages (Dark Navy & Light Themes)
        └── Interactive Plotly Charts, PyDeck Map & PDF Exports
```

## Key Modules
- [app.py](file:///d:/All Project Akash/AI-Criminal-Network-Analysis/app.py): Streamlit entry point, session & theme initialization, data/API loading, and 11-page router.
- [dashboard/](file:///d:/All Project Akash/AI-Criminal-Network-Analysis/dashboard): `styles.css`, `theme.py`, `components.py`, `charts.py`, `network_graph.py`, `pages_ops.py`, `pages_intel.py`.
- [backend/](file:///d:/All Project Akash/AI-Criminal-Network-Analysis/backend): `main.py`, `models.py`, `schemas.py`, `database.py`, `auth.py`.
- [src/](file:///d:/All Project Akash/AI-Criminal-Network-Analysis/src):
  - `storage/db_service.py`: Shared SQLite repository, SHA-256 Evidence Vault, Audit Trail, RBAC, and DB Backup.
  - `graph/network_analysis.py`: Centrality, communities, timeline, documented/inferred provenance, shortest path, and snapshot export.
  - `ml/explainability.py`: Feature attribution, sensitivity importance, confusion matrix, P/R/F1, false-positive analysis.
  - `nlp/intelligence_pipeline.py`: NER, relationship extraction, keywords, extractive summary, verified graph fusion.
  - `geospatial/geo_analysis.py`: Documented city/venue aggregation with date and case filters.
  - `reporting/pdf_generator.py`: Multi-page Pillow PDF intelligence report builder.
