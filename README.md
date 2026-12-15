# AI Criminal Network Analysis System 🕵️‍♂️⚡

> **CONFIDENTIAL // OPERATIONAL LAW ENFORCEMENT & INVESTIGATIVE INTELLIGENCE PLATFORM**
> *Advanced AI, Natural Language Processing (NLP), Machine Learning, and Dynamic Graph Analytics for Criminal Network Discovery & Triage.*

---

## 🌟 Overview & Objectives

Modern criminal networks are increasingly complex, operating through hidden associates, financial channels, burn phone communications, overlapping spatial locations, and clandestine organizations. Fragmented data across police reports, Call Detail Records (CDRs), financial transactions, and surveillance notes makes manual analysis slow and prone to missing critical links.

This **AI Criminal Network Analysis System** is designed to automatically ingest multi-source crime data, extract key entities, resolve hidden relationships, identify syndicate ringleaders, and detect suspicious anomalies.

### 🎨 Cyber Command UI/UX Design
Built with a sleek, non-standard cybernetic tactical HUD aesthetic (`#020617` obsidian background, glowing cyan `#00f2fe`, neon purple `#9d4edd`, threat crimson `#ff0055`, and glassmorphic panels), avoiding generic web templates to deliver an immersive law enforcement command dashboard.

---

## 🔥 Key Capabilities & Features

### 1. ⚡ Multi-Source Data Ingestion & Real-Time NLP Sandbox
- **Multi-Stream Support**: Ingests FIRs & Police Reports, Call Detail Records (CDRs), Financial Ledger Transactions, Surveillance Logs, Social Media Intel, and Criminal Databases.
- **NLP Entity Extraction Engine**: Automatically extracts **Person**, **Phone**, **Vehicle**, **Organization**, **Financial Account**, **Location**, **Weapon/Contraband**, **Cyber Handle**, and **IP Address** entities.
- **Live Graph Fusion**: One-click fusion of newly extracted entities into the live network graph.

### 2. 🕸️ Dynamic Knowledge Graph & Shortest Contact Path Finder
- **Interactive PyVis 2D/3D Network Graph**: Color-coded glowing nodes (Person = Red, Phone = Amber, Vehicle = Green, Location = Blue, Organization = Purple).
- **Hidden Link & Shortest Path Finder**: Select any Target A and Target B to compute and highlight the exact multi-hop contact/financial link chain between them!
- **Graph Filtering**: Filter by entity types, connection depth, and node attributes.

### 3. 👑 Syndicate Influencers & Ringleader Analysis
- **PageRank Centrality**: Identifies top syndicate decision-makers and ringleaders.
- **Betweenness Centrality**: Identifies financial couriers, cut-outs, and communication bridges.
- **Degree & Eigenvector Centrality**: Quantifies direct connection density and high-value reach.
- **Classified Suspect Roles**: Automated classification into *Syndicate Ringleader*, *Network Broker*, *Communication Hub*, or *Associate*.

### 4. 🚨 Machine Learning & Pattern Anomaly Detection
- **Isolation Forest ML Engine**: Multi-variable feature scaling for automated anomaly scoring.
- **Financial Structuring & Smurfing Detection**: Flags rapid transfers under reporting thresholds.
- **CDR Burst & Midnight Call Detection**: Highlights suspicious late-night communication spikes.
- **Geographic Co-location Triage**: Flags multi-subject co-appearances in high-risk zones.

### 5. 📋 Law Enforcement Dossier & Case Management System
- **Executive Dossier Generator**: One-click generation of formatted, official intelligence dossiers detailing subject biography, network rank, financial trail, and recommended law enforcement actions (Warrant Application, Asset Freeze, Interception). Downloadable in Markdown & HTML.
- **SQLite Persisted Case Management**: Full REST-backed CRUD operations for active case files.

---

## 🛠️ Architecture & System Design

```text
[ Multi-Source Data Inputs: FIRs, CDRs, Financial Records, Surveillance ]
                                   │
                                   ▼
        [ NLP Entity Extraction Engine (src/nlp/entity_extraction.py) ]
                                   │
                                   ▼
       [ NetworkX Knowledge Graph & Centrality (src/graph/network_analysis.py) ]
       ├── PageRank (Ringleaders)
       ├── Betweenness Centrality (Brokers)
       └── Shortest Path Link Discovery
                                   │
                                   ▼
    [ ML Isolation Forest Anomaly Detection (src/ml/anomaly_detection.py) ]
                                   │
                                   ▼
          [ FastAPI REST API & SQLite DB (backend/main.py) ]
                                   │
                                   ▼
        [ Cybernetic Tactical Command UI Dashboard (app.py) ]
```

---

## 🚀 Quick Start & Installation

### 1. Environment Prerequisites
Ensure Python 3.10+ is installed.

```bash
# Clone repository
cd AI-Criminal-Network-Analysis

# Activate virtual environment (Windows)
.\venv\Scripts\activate
```

### 2. Run Data Processing Pipeline
```bash
# Run data cleaning and graph construction
python src/preprocessing/data_cleaning.py
python src/graph/network_builder.py
python src/nlp/entity_extraction.py
python src/integration/nlp_graph_integration.py
python src/graph/network_analysis.py
python src/ml/anomaly_detection.py
python src/detection/suspicious_activity.py
```

### 3. Launch Backend REST API
```bash
python -m uvicorn backend.main:app --reload --port 8000
```
*API Swagger Documentation will be available at: http://127.0.0.1:8000/docs*

### 4. Launch Tactical Intelligence Dashboard
```bash
streamlit run app.py
```
*Access the Tactical Command Dashboard at: http://localhost:8501*

---

## 🧪 Automated Testing

Run the automated system test suite:
```bash
python tests/test_system.py
```

---

## 📜 Disclaimer
*This system is designed for law enforcement intelligence demonstration using synthetic data. All entities, phone numbers, and transactions in the sample dataset are synthetic.*
