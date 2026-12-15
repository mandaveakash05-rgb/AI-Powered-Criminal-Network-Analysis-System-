"""CRIMENEX operational pages: Command Center, Network Intelligence, Persons, Case Management."""

from datetime import date, datetime
from pathlib import Path
import re
from typing import Any, Callable, Dict, List
import networkx as nx
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from backend.auth import has_permission
from src.graph.network_analysis import (
    calculate_network_centralities,
    classify_edge_provenance,
    detect_communities,
    export_graph_snapshot,
    extract_relationship_timeline,
    find_shortest_path,
)
from src.storage.db_service import (
    add_case_note_local,
    create_case_local,
    create_person_local,
    delete_case_local,
    delete_person_local,
    generate_next_case_id,
    generate_next_person_id,
    get_case_details_local,
    link_person_to_case_local,
    list_audit_logs_local,
    list_evidence_local,
    update_case_local,
)
from .charts import (
    build_activity_timeline_chart,
    build_centrality_bar_chart,
    build_centrality_scatter_chart,
    build_ingestion_volume_chart,
    build_signal_breakdown_chart,
)
from .components import (
    get_risk_badge,
    render_kpi_grid,
    render_recent_activity_card,
    render_section_header,
)
from .loading import investigation_loader
from .theme import render_html
from .network_graph import build_pyvis_html, render_entity_legend_html


def render_command_center(ctx: Dict[str, Any]) -> None:
    """Phase 1: Command Center matching CRIMENEX Reference Board Page 1."""
    tokens = ctx["tokens"]
    persons = ctx["persons"]
    calls = ctx["calls"]
    transactions = ctx["transactions"]
    vehicles = ctx["vehicles"]
    locations = ctx["locations"]
    anomaly_results = ctx["anomaly_results"]
    large_transactions = ctx["large_transactions"]
    long_calls = ctx["long_calls"]
    frequent_persons = ctx["frequent_persons"]
    entities = ctx["entities"]
    cases_list = ctx["cases_list"]
    total_nodes = ctx["total_nodes"]
    total_relationships = ctx["total_relationships"]
    total_alerts = ctx["total_alerts"]
    api_online = ctx["api_online"]
    api_request = ctx["api_request"]
    api_ok = ctx["api_ok"]
    api_url = ctx["api_url"]

    stats_resp = api_request("GET", "/statistics", api_url)
    if api_ok(stats_resp):
        stats = stats_resp.json()
        db_persons = int(stats.get("total_persons", len(persons)))
        open_cases = len([c for c in cases_list if str(c.get("status", "")).lower() != "closed"]) or int(
            stats.get("total_cases", len(cases_list))
        )
    else:
        db_persons = len(persons)
        open_cases = len([c for c in cases_list if str(c.get("status", "")).lower() != "closed"])

    unusual_cnt = (
        int((anomaly_results["activity_status"] == "Unusual Activity").sum())
        if not anomaly_results.empty and "activity_status" in anomaly_results.columns
        else 0
    )

    # 4-Column Reference KPI Row
    render_kpi_grid(
        [
            {
                "label": "OPEN CASES",
                "value": f"{open_cases:02d}",
                "meta": f"{len(cases_list)} total registered cases",
                "tone": "cyan",
            },
            {
                "label": "PERSON RECORDS",
                "value": f"{max(db_persons, len(persons)):,}",
                "meta": "Authorized / synthetic registry",
                "tone": "teal",
            },
            {
                "label": "NETWORK LINKS",
                "value": f"{total_relationships:,}",
                "meta": f"{total_nodes:,} active graph nodes",
                "tone": "warning",
            },
            {
                "label": "REVIEW ALERTS",
                "value": f"{total_alerts:02d}",
                "meta": f"{unusual_cnt} ML deviations flagged",
                "tone": "danger",
            },
        ]
    )

    # Main 65% / 35% Split matching Reference Board Page 1
    left_main, right_feed = st.columns([1.85, 1.0], gap="large")
    with left_main:
        st.plotly_chart(
            build_activity_timeline_chart(calls, transactions, tokens),
            width="stretch",
        )

    with right_feed:
        recent_events: List[Dict[str, str]] = []
        for log in list_audit_logs_local(limit=4):
            recent_events.append(
                {
                    "color": tokens["accent_cyan"],
                    "text": f"{log['Action']} ({log['Resource']})",
                    "meta": f"{log['Timestamp']} · {log['Actor']}",
                }
            )
        for c in cases_list[:2]:
            recent_events.append(
                {
                    "color": "#14b8a6",
                    "text": f"Case {c['case_id']}: {c['title']}",
                    "meta": f"Status: {c['status']} · Priority: {c['priority']}",
                }
            )
        if not ctx["camera_alerts_df"].empty:
            top_cam = ctx["camera_alerts_df"].iloc[0]
            recent_events.append(
                {
                    "color": tokens["status_warning"],
                    "text": f"Alert: {top_cam.get('Alert', 'Event')} ({top_cam.get('Subject', '-')})",
                    "meta": f"{top_cam.get('Timestamp', '')} · Review: {top_cam.get('Human Review', 'REQUIRED')}",
                }
            )
        if not anomaly_results.empty:
            top_a = anomaly_results.iloc[0]
            recent_events.append(
                {
                    "color": tokens["status_danger"],
                    "text": f"ML Flag: {top_a.get('name', top_a.get('person_id', ''))} (score {float(top_a.get('anomaly_score', 0)):.3f})",
                    "meta": "Human review required before action",
                }
            )
        render_recent_activity_card(recent_events)

    # Lower Operational Telemetry Row
    c_left, c_right = st.columns([1.05, 1.2], gap="large")
    with c_left:
        render_section_header("System & Case Overview", "REAL-TIME TELEMETRY")
        status_df = pd.DataFrame(
            {
                "Subsystem": [
                    "FastAPI REST Backend",
                    "SQLite Persistence",
                    "NetworkX Graph Engine",
                    "Isolation Forest ML",
                    "NLP Extraction Pipeline",
                    "Evidence Vault",
                ],
                "State": [
                    "ONLINE" if api_online else "STANDALONE",
                    "CONNECTED",
                    "READY" if total_nodes > 0 else "EMPTY",
                    "ACTIVE" if not anomaly_results.empty else "PENDING",
                    "ACTIVE" if not entities.empty else "READY",
                    f"{len(list_evidence_local())} items",
                ],
            }
        )
        st.dataframe(status_df, width="stretch", hide_index=True)

    with c_right:
        render_section_header("Signal Breakdown", "DOCUMENTED & ANALYTICAL")
        signal_counts = {
            "ML Anomaly Flags": unusual_cnt,
            "Large Financial Transfers": len(large_transactions),
            "Long Duration Calls": len(long_calls),
            "Frequent Transactors": len(frequent_persons),
            "Extracted NLP Entities": len(entities),
        }
        st.plotly_chart(build_signal_breakdown_chart(signal_counts, tokens), width="stretch")

    render_section_header("Multi-Source Dataset Ingestion Volume", "PROCESSED STREAMS")
    dataset_summary = pd.DataFrame(
        {
            "Source Stream": [
                "Persons Registry",
                "Call Detail Records",
                "Financial Ledger",
                "Vehicle Memos",
                "Location Registers",
            ],
            "Records Processed": [
                len(persons),
                len(calls),
                len(transactions),
                len(vehicles),
                len(locations),
            ],
        }
    )
    st.plotly_chart(build_ingestion_volume_chart(dataset_summary, tokens), width="stretch")


def render_network_intelligence(ctx: Dict[str, Any]) -> None:
    """Phase 2: Network Intelligence matching CRIMENEX Reference Board Page 2."""
    G: nx.Graph = ctx["G"]
    tokens = ctx["tokens"]
    network_results: pd.DataFrame = ctx["network_results"]

    if G.number_of_nodes() == 0:
        st.error("Network graph file not found. Run the data processing pipeline first.")
        return

    communities = detect_communities(G)
    timeline_df = extract_relationship_timeline(G)

    tab_graph, tab_cent, tab_path, tab_timeline = st.tabs(
        [
            "Relationship Graph",
            "Centrality & Communities",
            "Shortest Path Analysis",
            "Relationship Timeline",
        ]
    )

    with tab_graph:
        canvas_col, filter_col = st.columns([2.35, 1.0], gap="large")

        with filter_col:
            render_html('<div class="cx-panel-title">GRAPH FILTERS</div>')
            search_node = st.text_input(
                "Search Node (ID or Name)",
                key="net_search_node",
                placeholder="e.g. P028 or Rahul Patil",
            )
            discovered_types = sorted(
                {str(d.get("node_type", "unknown")).lower() for _, d in G.nodes(data=True)}
            )
            default_types = [
                t for t in ["person", "phone", "vehicle", "location", "organization"] if t in discovered_types
            ] or discovered_types[:5]
            selected_types = st.multiselect(
                "Entity Type", discovered_types, default=default_types, key="net_entity_types"
            )

            all_rels = sorted({str(d.get("relationship", "CONNECTED")) for _, _, d in G.edges(data=True)})
            selected_rels = st.multiselect(
                "Relationship Type", all_rels, default=all_rels, key="net_rel_types"
            )
            provenance_mode = st.selectbox(
                "Link Provenance",
                ["All Links", "Documented Only", "Inferred Only"],
                key="net_provenance",
                help="Documented links come from verified CDR, financial, vehicle, or approved NLP records.",
            )

            date_filter_range = None
            if not timeline_df.empty:
                min_d = str(timeline_df["date"].min())
                max_d = str(timeline_df["date"].max())
                use_date_filter = st.checkbox("Filter Dated Links by Range", value=False, key="net_use_dates")
                if use_date_filter:
                    d_cols = st.columns(2)
                    with d_cols[0]:
                        start_d = st.text_input("From Date", value=min_d, key="net_date_from")
                    with d_cols[1]:
                        end_d = st.text_input("To Date", value=max_d, key="net_date_to")
                    date_filter_range = (start_d.strip(), end_d.strip())

            conn_depth = st.slider("Connection Depth (Hops)", 1, 3, 1, key="net_hops")

            comm_opts = ["All Communities"] + sorted(
                set(communities.values()), key=lambda x: int(x.split()[-1]) if x.split()[-1].isdigit() else 999
            )
            selected_comm = st.selectbox("Community", comm_opts, key="net_comm")
            physics_preset = st.selectbox(
                "Graph Layout", ["Barnes-Hut", "ForceAtlas2", "Hierarchical"], key="net_layout"
            )

            if st.button("Reset Graph Filters", width="stretch", key="net_reset_btn"):
                for k in ["net_search_node", "net_use_dates"]:
                    if k in st.session_state:
                        del st.session_state[k]
                st.rerun()

        # Compute filtered subgraph
        selected_node = None
        if search_node.strip():
            q = search_node.strip().lower()
            for node_id, data in G.nodes(data=True):
                if q in str(node_id).lower() or q in str(data.get("name", "")).lower():
                    selected_node = node_id
                    break

        visible_nodes = set()
        if selected_node:
            visible_nodes.add(selected_node)
            curr = {selected_node}
            for _ in range(conn_depth):
                nxt = set()
                for n in curr:
                    nxt.update(G.neighbors(n))
                visible_nodes.update(nxt)
                curr = nxt
        else:
            for node_id, data in G.nodes(data=True):
                t = str(data.get("node_type", "unknown")).lower()
                if t in selected_types:
                    if selected_comm == "All Communities" or communities.get(node_id) == selected_comm:
                        visible_nodes.add(node_id)

        # Build edge-filtered MultiGraph/Graph view
        filtered_graph = nx.Graph()
        for n in visible_nodes:
            filtered_graph.add_node(n, **G.nodes[n])

        for u, v, data in G.edges(data=True):
            if u not in visible_nodes or v not in visible_nodes:
                continue
            rel = str(data.get("relationship", "CONNECTED"))
            if selected_rels and rel not in selected_rels:
                continue
            prov = classify_edge_provenance(rel, data)
            if provenance_mode == "Documented Only" and prov != "Documented":
                continue
            if provenance_mode == "Inferred Only" and prov != "Inferred":
                continue
            if date_filter_range is not None:
                edate = str(data.get("date", "")).strip()
                if not edate or not (date_filter_range[0] <= edate <= date_filter_range[1]):
                    continue
            filtered_graph.add_edge(u, v, **data)

        with canvas_col:
            render_html(render_entity_legend_html())
            if search_node.strip() and selected_node is None:
                st.warning(f"No node matched '{search_node.strip()}'.")
            if filtered_graph.number_of_nodes() == 0:
                st.info("No nodes match the active filter combination.")
            else:
                with investigation_loader("Analyzing network relationships...", show_skeleton=True, skeleton_rows=4):
                    html_code = build_pyvis_html(
                        subgraph=filtered_graph,
                        full_graph=G,
                        tokens=tokens,
                        selected_node=selected_node,
                        physics_preset=physics_preset,
                        communities=communities,
                        height_px=600,
                    )
                components.html(html_code, height=620, scrolling=False)
                st.caption(
                    f"Showing {filtered_graph.number_of_nodes()} nodes and {filtered_graph.number_of_edges()} edges"
                )

                # Graph Export & Node Detail Inspector
                ex1, ex2, ex3 = st.columns(3)
                json_snap, gml_snap = export_graph_snapshot(filtered_graph)
                with ex1:
                    st.download_button(
                        "Export Subgraph (JSON)",
                        json_snap.encode("utf-8"),
                        "criminal_network_snapshot.json",
                        "application/json",
                        width="stretch",
                    )
                with ex2:
                    st.download_button(
                        "Export Subgraph (GraphML)",
                        gml_snap,
                        "criminal_network_snapshot.graphml",
                        "application/xml",
                        width="stretch",
                    )
                with ex3:
                    st.download_button(
                        "Export Interactive HTML",
                        html_code.encode("utf-8"),
                        "criminal_network_graph.html",
                        "text/html",
                        width="stretch",
                    )

        # Node Detail Inspector
        render_section_header("Node Detail Inspector", "INSPECT ATTRIBUTES & DOCUMENTED LINKS")
        inspect_candidates = sorted(list(filtered_graph.nodes()))[:120]
        if inspect_candidates:
            default_idx = (
                inspect_candidates.index(selected_node)
                if selected_node in inspect_candidates
                else 0
            )
            inspected_id = st.selectbox(
                "Select Node to Inspect",
                inspect_candidates,
                index=default_idx,
                format_func=lambda nid: f"{nid} — {G.nodes[nid].get('name', nid)} ({G.nodes[nid].get('node_type', '')})",
            )
            ndata = G.nodes[inspected_id]
            i1, i2, i3, i4 = st.columns(4)
            i1.metric("Node ID", str(inspected_id))
            i2.metric("Entity Type", str(ndata.get("node_type", "unknown")).title())
            i3.metric("Community", communities.get(inspected_id, "-"))
            i4.metric("Total Degree", G.degree(inspected_id))

            nbr_rows = []
            for nbr in list(G.neighbors(inspected_id))[:30]:
                edata = G.get_edge_data(inspected_id, nbr) or G.get_edge_data(nbr, inspected_id) or {}
                if 0 in edata and isinstance(edata[0], dict):
                    edata = edata[0]
                rel = str(edata.get("relationship", "CONNECTED"))
                nbr_rows.append(
                    {
                        "Connected ID": nbr,
                        "Name": G.nodes[nbr].get("name", nbr),
                        "Type": str(G.nodes[nbr].get("node_type", "")).title(),
                        "Relationship": rel,
                        "Provenance": classify_edge_provenance(rel, edata),
                        "Date": edata.get("date", "-"),
                    }
                )
            if nbr_rows:
                st.dataframe(pd.DataFrame(nbr_rows), width="stretch", hide_index=True)

    with tab_cent:
        cent_df = (
            network_results.copy()
            if not network_results.empty and "classified_role" in network_results.columns
            else calculate_network_centralities(G)
        )
        if not cent_df.empty and "community" not in cent_df.columns:
            cent_df["community"] = cent_df["person_id"].map(communities).fillna("Community 1")
        if not cent_df.empty and "node_type" in cent_df.columns:
            cent_df = cent_df[cent_df["node_type"].astype(str).str.lower() == "person"].copy()

        if cent_df.empty:
            st.info("No centrality metrics available for current scope.")
        else:
            ringleaders = cent_df[cent_df["classified_role"].astype(str).str.contains("Ringleader", na=False)]
            brokers = cent_df[cent_df["classified_role"].astype(str).str.contains("Broker", na=False)]
            hubs = cent_df[cent_df["classified_role"].astype(str).str.contains("Hub", na=False)]
            num_comms = cent_df["community"].nunique() if "community" in cent_df.columns else 1

            render_kpi_grid(
                [
                    {"label": "Ringleaders (PageRank)", "value": len(ringleaders), "meta": "High structural influence", "tone": "danger"},
                    {"label": "Network Brokers", "value": len(brokers), "meta": "High betweenness bridges", "tone": "warning"},
                    {"label": "Communication Hubs", "value": len(hubs), "meta": "High degree volume", "tone": "cyan"},
                    {"label": "Detected Communities", "value": num_comms, "meta": "Modularity clusters", "tone": "teal"},
                ]
            )

            with st.expander("Metric Definitions (Accessibility & Interpretation Guide)"):
                st.markdown(
                    "- **Degree Centrality:** Proportion of direct links a node holds (measures immediate contact volume).\n"
                    "- **Betweenness Centrality:** How often a node lies on shortest paths between other pairs (identifies brokers/cut-outs).\n"
                    "- **PageRank:** Influence weighted by connections to other well-connected nodes (highlights central coordinators).\n"
                    "- **Community Detection:** Structural clusters detected via greedy modularity optimization."
                )

            top10 = cent_df.head(10)
            c1, c2 = st.columns(2, gap="large")
            with c1:
                st.plotly_chart(
                    build_centrality_bar_chart(
                        top10, "priority_score", "Top 10 Priority Influence Score", tokens["accent_cyan"], tokens
                    ),
                    width="stretch",
                )
            with c2:
                st.plotly_chart(
                    build_centrality_bar_chart(
                        top10, "betweenness_centrality", "Top 10 Brokerage (Betweenness)", tokens["status_warning"], tokens
                    ),
                    width="stretch",
                )

            st.plotly_chart(build_centrality_scatter_chart(cent_df.head(40), tokens), width="stretch")
            st.dataframe(cent_df, width="stretch", hide_index=True)

    with tab_path:
        render_section_header("Shortest Contact Path Finder", "MULTI-HOP LINK DISCOVERY")
        person_nodes = sorted(
            [n for n, d in G.nodes(data=True) if str(d.get("node_type", "")).lower() == "person"]
        )
        if len(person_nodes) < 2:
            st.info("At least two person nodes are needed.")
        else:
            p1, p2 = st.columns(2)
            with p1:
                src_n = st.selectbox(
                    "Target A (Origin)",
                    person_nodes,
                    index=0,
                    format_func=lambda n: f"{n} — {G.nodes[n].get('name', n)}",
                )
            with p2:
                dst_n = st.selectbox(
                    "Target B (Destination)",
                    person_nodes,
                    index=min(1, len(person_nodes) - 1),
                    format_func=lambda n: f"{n} — {G.nodes[n].get('name', n)}",
                )
            if st.button("Discover Shortest Path", width="stretch"):
                if src_n == dst_n:
                    st.warning("Select two distinct targets.")
                else:
                    res = find_shortest_path(G, src_n, dst_n)
                    if not res:
                        st.error(f"No path found between {src_n} and {dst_n}.")
                    else:
                        st.success(f"Path found — {res['path_length']} hop(s)")
                        st.dataframe(pd.DataFrame(res["path_details"]), width="stretch", hide_index=True)
                        pnodes = res["nodes"]
                        pedges = {(pnodes[i], pnodes[i + 1]) for i in range(len(pnodes) - 1)}
                        p_html = build_pyvis_html(
                            G.subgraph(pnodes).copy(),
                            G,
                            tokens,
                            selected_node=src_n,
                            physics_preset="Hierarchical",
                            highlight_nodes=pnodes,
                            highlight_edges=pedges,
                            communities=communities,
                            height_px=380,
                        )
                        components.html(p_html, height=400, scrolling=False)

    with tab_timeline:
        render_section_header("Documented Relationship Timeline", f"{len(timeline_df)} DATED INTERACTIONS")
        if timeline_df.empty:
            st.info("No dated edge records available in the active graph scope.")
        else:
            rel_filter = st.multiselect(
                "Filter Relationship Type",
                sorted(timeline_df["relationship"].unique().tolist()),
                default=sorted(timeline_df["relationship"].unique().tolist()),
                key="tl_rel_filter",
            )
            tl_view = timeline_df[timeline_df["relationship"].isin(rel_filter)]
            st.dataframe(tl_view, width="stretch", hide_index=True)


def render_persons_intelligence(ctx: Dict[str, Any]) -> None:
    """Preserved & upgraded Persons Intelligence & Dossier Generator."""
    persons = ctx["persons"]
    G = ctx["G"]
    network_results = ctx["network_results"]
    anomaly_results = ctx["anomaly_results"]
    large_transactions = ctx["large_transactions"]
    long_calls = ctx["long_calls"]
    api_request = ctx["api_request"]
    api_ok = ctx["api_ok"]
    api_url = ctx["api_url"]
    project_root: Path = ctx["project_root"]

    user = st.session_state.get("current_user", {"username": "ak", "role": "Lead Investigator"})
    actor = user.get("username", "ak")
    role = user.get("role", "Lead Investigator")
    cases_list = ctx["cases_list"]
    locations_df = ctx["locations"]

    tabs = st.tabs(["Target Profiles", "Executive Intelligence Dossier", "Add New Person"])

    with tabs[0]:
        response = api_request("GET", "/persons", api_url)
        if api_ok(response):
            db_persons = response.json()
        else:
            db_persons = ctx["persons_db_fallback"]()
            if not db_persons and not persons.empty:
                db_persons = persons.to_dict(orient="records")

        db_subject_ids = {str(p.get("subject_id", "")) for p in ctx["persons_db_fallback"]()}
        # Merge CSV persons after DB persons so search & dossier cover all records cleanly
        seen_sids = {str(p.get("subject_id", p.get("person_id", ""))) for p in db_persons}
        all_persons_view = list(db_persons)
        if not persons.empty:
            for row in persons.to_dict(orient="records"):
                pid = str(row.get("person_id", ""))
                if pid and pid not in seen_sids:
                    all_persons_view.append(row)
                    seen_sids.add(pid)

        s1, s2 = st.columns([2.2, 1])
        with s1:
            search_q = st.text_input("Search Subject ID, Name, or City", placeholder="e.g. P028 or Rahul")
        with s2:
            risk_filter = st.selectbox("Filter Risk Level", ["All", "Critical", "High", "Medium", "Low", "Unknown"])

        filtered_p = all_persons_view
        if search_q.strip():
            sq = search_q.strip().lower()
            filtered_p = [
                p
                for p in filtered_p
                if sq in str(p.get("subject_id", p.get("person_id", ""))).lower()
                or sq in str(p.get("full_name", p.get("name", ""))).lower()
                or sq in str(p.get("city", "")).lower()
                or sq in str(p.get("address", "")).lower()
            ]
        if risk_filter != "All":
            filtered_p = [
                p for p in filtered_p if str(p.get("risk_level", "Unknown")).lower() == risk_filter.lower()
            ]

        st.caption(f"Showing {min(len(filtered_p), 20)} of {len(filtered_p)} matching subject record(s)")
        can_delete_person = has_permission(role, "delete_case")
        for p in filtered_p[:20]:
            sid = str(p.get("subject_id", p.get("person_id", "-")))
            full_name = str(p.get("full_name", p.get("name", "Unknown")))
            is_db_record = sid in db_subject_ids
            with st.container(border=True):
                c1, c2, c3 = st.columns([0.9, 3.2, 1.3])
                with c1:
                    img_path = p.get("profile_image")
                    if img_path and (project_root / img_path).exists():
                        st.image(str(project_root / img_path), width=88)
                    else:
                        st.markdown("### 👤")
                with c2:
                    st.markdown(f"**{full_name}**")
                    city_info = f" | **Location:** {p.get('city') or p.get('address')}" if (p.get("city") or p.get("address")) else ""
                    st.write(
                        f"**Person ID:** `{sid}` | **Status:** {p.get('status', 'Under Investigation')}{city_info}"
                    )
                    risk = p.get("risk_level", "Medium")
                    render_html(
                        f"<div><strong>Risk Level:</strong> {get_risk_badge(risk)} &nbsp;|&nbsp; "
                        f"<strong>AI Score:</strong> {p.get('ai_risk_score', 0.0)}</div>"
                    )
                with c3:
                    if st.button("Prepare Dossier", key=f"dos_{sid}", width="stretch"):
                        st.session_state["dossier_target"] = sid
                        st.toast(f"Dossier target set to {sid}. Switch to 'Executive Intelligence Dossier' tab.")
                    if is_db_record and can_delete_person:
                        confirm_p_del = st.checkbox("Confirm delete", key=f"chk_del_p_{sid}")
                        if st.button(
                            "Delete",
                            key=f"btn_del_p_{sid}",
                            disabled=not confirm_p_del,
                            width="stretch",
                        ):
                            ok_d, msg_d = delete_person_local(sid, actor=actor, role=role)
                            if ok_d:
                                st.success(msg_d)
                                st.rerun()
                            else:
                                st.error(msg_d)

    with tabs[1]:
        render_section_header("Automated Law Enforcement Intelligence Dossier", "EVIDENTIARY BRIEF")
        dossier_options = []
        seen_dos = set()
        for p in ctx["persons_db_fallback"]():
            psid = str(p.get("subject_id", ""))
            if psid and psid not in seen_dos:
                dossier_options.append((psid, f"{psid} — {p.get('full_name', psid)}"))
                seen_dos.add(psid)
        if not persons.empty:
            for _, r in persons.iterrows():
                psid = str(r.get("person_id", ""))
                if psid and psid not in seen_dos:
                    dossier_options.append((psid, f"{psid} — {r.get('name', psid)}"))
                    seen_dos.add(psid)

        if dossier_options:
            ids_only = [o[0] for o in dossier_options]
            labels_map = dict(dossier_options)
            default_sid = st.session_state.get("dossier_target", "P028")
            default_idx = ids_only.index(default_sid) if default_sid in ids_only else 0
            target_id = st.selectbox(
                "Select Target Subject",
                ids_only,
                index=default_idx,
                format_func=lambda x: labels_map.get(x, x),
            )
        else:
            target_id = st.text_input("Target Subject ID", value=st.session_state.get("dossier_target", "P028"))

        if st.button("Generate Full Dossier Report", type="primary", width="stretch"):
            with investigation_loader("Loading investigation records..."):
                clean_id = target_id.strip() or "P028"
                target_name = str(G.nodes[clean_id].get("name", clean_id)) if clean_id in G else clean_id
                link_count = G.degree(clean_id) if clean_id in G else 0

                role_label = "Subject of Interest"
                priority_score = "N/A"
                rank_label = "Unranked"
                if not network_results.empty and "person_id" in network_results.columns:
                    match_net = network_results[
                        network_results["person_id"].astype(str).str.upper() == clean_id.upper()
                    ]
                    if not match_net.empty:
                        row_net = match_net.iloc[0]
                        target_name = str(row_net.get("name", target_name))
                        role_label = str(row_net.get("classified_role", role_label))
                        priority_score = f"{float(row_net.get('priority_score', 0.0)):.4f}"
                        rank_label = f"#{int(match_net.index[0]) + 1}"
                        if link_count == 0:
                            link_count = int(row_net.get("total_connections", 0))

                anom_score_str = "N/A"
                anom_status_str = "Not Scored"
                if not anomaly_results.empty and "person_id" in anomaly_results.columns:
                    match_anom = anomaly_results[
                        anomaly_results["person_id"].astype(str).str.upper() == clean_id.upper()
                    ]
                    if not match_anom.empty:
                        row_anom = match_anom.iloc[0]
                        anom_score_str = f"{float(row_anom.get('anomaly_score', 0.0)):.4f}"
                        anom_status_str = str(row_anom.get("activity_status", anom_status_str))

                tx_hits = (
                    int((large_transactions["sender"].astype(str).str.upper() == clean_id.upper()).sum())
                    if not large_transactions.empty and "sender" in large_transactions.columns
                    else 0
                )
                call_hits = (
                    int((long_calls["caller"].astype(str).str.upper() == clean_id.upper()).sum())
                    if not long_calls.empty and "caller" in long_calls.columns
                    else 0
                )

                dossier_md = f"""# OFFICIAL LAW ENFORCEMENT INTELLIGENCE DOSSIER
**AUTHORIZED CASE DATA // HUMAN REVIEW REQUIRED**
**Date Generated:** {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
**Platform:** Criminal Network Analysis System

---

## 1. SUBJECT IDENTIFICATION
- **Target ID:** {clean_id}
- **Subject Name:** {target_name}
- **Status:** UNDER INVESTIGATION (Requires Human Verification)

## 2. GRAPH NETWORK POSITION & ROLE
- **Classified Role:** {role_label}
- **Priority Network Score:** {priority_score}
- **Network Rank:** {rank_label}
- **Observed Connections:** {link_count}

## 3. ANOMALY & FINANCIAL TRIAGE
- **Isolation Forest Score:** {anom_score_str} ({anom_status_str}) — *Statistical signal only, not proof of guilt*
- **Large Transaction Rule Flags:** {tx_hits}
- **Long Duration Call Flags:** {call_hits}

## 4. RECOMMENDED INVESTIGATIVE ACTIONS
1. Verify documented CDR and financial ledger source records before escalation.
2. Cross-check linked entities and documented locations in Network & Geospatial Intelligence.
3. Attach verified supporting artifacts in the Evidence Vault.
"""
            st.markdown(dossier_md)
            st.download_button(
                "Download Official Dossier (Markdown)",
                dossier_md.encode("utf-8"),
                f"Dossier_{clean_id}.md",
                "text/markdown",
                width="stretch",
            )

    with tabs[2]:
        if "person_form_ver" not in st.session_state:
            st.session_state.person_form_ver = 0
        fv = st.session_state.person_form_ver
        csv_ids = persons["person_id"].astype(str).tolist() if not persons.empty else []
        auto_person_id = generate_next_person_id(extra_existing_ids=csv_ids)

        render_html(
            """
            <div class="cx-form-header">
                <div>
                    <div class="cx-form-title">Add New Person</div>
                    <div class="cx-form-sub">Register an individual in the investigation system. Fields marked * are required.</div>
                </div>
                <span class="cx-auto-id-badge">✓ Auto ID Generated</span>
            </div>
            """
        )

        with st.container(border=True):
            render_html('<div class="cx-form-section-label">1. Personal Information</div>')
            p_c1, p_c2 = st.columns(2, gap="medium")
            with p_c1:
                render_html(
                    f'<div class="cx-id-preview"><span>Person ID (Auto)</span><span>{auto_person_id}</span></div>'
                )
                p_name = st.text_input(
                    "Full Name *",
                    key=f"p_name_{fv}",
                    placeholder="e.g. Aarav Kulkarni",
                )
                p_dob = st.date_input(
                    "Date of Birth (Optional)",
                    value=None,
                    min_value=date(1930, 1, 1),
                    max_value=date.today(),
                    key=f"p_dob_{fv}",
                )
            with p_c2:
                p_phone = st.text_input(
                    "Phone Number *",
                    key=f"p_phone_{fv}",
                    placeholder="e.g. +91 9876543210",
                )
                p_gender = st.selectbox(
                    "Gender (Optional)",
                    ["Not Specified", "Male", "Female", "Other"],
                    key=f"p_gender_{fv}",
                )
                p_type = st.selectbox(
                    "Person Type / Status *",
                    ["Suspect", "Person of Interest", "Associate", "Witness", "Under Investigation"],
                    key=f"p_type_{fv}",
                )

            render_html('<div class="cx-form-section-label">2. Location & Risk Classification</div>')
            l_c1, l_c2, l_c3 = st.columns(3, gap="medium")
            city_choices = ["Select or Enter Below"] + sorted(
                {
                    str(c).strip()
                    for c in list(locations_df.get("city", [])) + list(persons.get("city", []))
                    if str(c).strip() and str(c).strip().lower() != "nan"
                }
            )
            with l_c1:
                p_city = st.selectbox("City (Optional)", city_choices, key=f"p_city_{fv}")
            with l_c2:
                p_risk = st.selectbox(
                    "Risk Level *",
                    ["Medium", "High", "Critical", "Low"],
                    key=f"p_risk_{fv}",
                )
            with l_c3:
                p_org = st.text_input("Organization / Group (Optional)", key=f"p_org_{fv}", placeholder="Optional")

            p_address = st.text_input(
                "Address / Residence (Optional)",
                key=f"p_addr_{fv}",
                placeholder="Enter street or locality...",
            )

            render_html('<div class="cx-form-section-label">3. Case Association & Attachments</div>')
            a_c1, a_c2 = st.columns(2, gap="medium")
            with a_c1:
                case_dropdown_opts = ["None"] + [f"{c['case_id']} — {c['title']}" for c in cases_list]
                p_case_choice = st.selectbox(
                    "Case Association (Optional)",
                    case_dropdown_opts,
                    key=f"p_case_{fv}",
                )
                p_photo = st.file_uploader(
                    "Profile Photo (Optional — PNG, JPG, WEBP up to 5 MB)",
                    type=["png", "jpg", "jpeg", "webp"],
                    key=f"p_photo_{fv}",
                )
            with a_c2:
                p_notes = st.text_area(
                    "Additional Notes (Optional)",
                    key=f"p_notes_{fv}",
                    height=120,
                    placeholder="Enter any additional investigative context...",
                )

            b_save, b_reset, b_cancel = st.columns([1.6, 1, 1])
            with b_save:
                save_person_clicked = st.button("Save Person", type="primary", width="stretch", key=f"p_save_{fv}")
            with b_reset:
                reset_person_clicked = st.button("Reset", width="stretch", key=f"p_reset_{fv}")
            with b_cancel:
                cancel_person_clicked = st.button("Cancel", width="stretch", key=f"p_cancel_{fv}")

            if reset_person_clicked:
                st.session_state.person_form_ver += 1
                st.rerun()

            if cancel_person_clicked:
                st.session_state.person_form_ver += 1
                st.info("Person entry cancelled and form cleared.")

            if save_person_clicked:
                clean_name = p_name.strip()
                clean_phone = re.sub(r"[\s-]+", "", p_phone.strip())
                errors = []
                if len(clean_name) < 2:
                    errors.append("Full Name is required (at least 2 characters).")
                if not clean_phone:
                    errors.append("Phone Number is required.")
                elif not re.fullmatch(r"\+?\d{10,15}", clean_phone):
                    errors.append("Phone Number must contain 10 to 15 digits (optional leading +).")

                if errors:
                    for err in errors:
                        st.error(err)
                elif st.session_state.get("last_submitted_person_sig") == f"{clean_name.lower()}|{clean_phone}":
                    st.warning("This person record was just submitted. Click Reset to enter a different person.")
                else:
                    computed_age = None
                    notes_parts = []
                    if p_dob is not None:
                        today_d = date.today()
                        computed_age = (
                            today_d.year - p_dob.year - ((today_d.month, today_d.day) < (p_dob.month, p_dob.day))
                        )
                        notes_parts.append(f"DOB: {p_dob.isoformat()}")
                    if p_notes.strip():
                        notes_parts.append(p_notes.strip())

                    chosen_addr = p_address.strip()
                    if p_city != "Select or Enter Below":
                        chosen_addr = f"{chosen_addr}, {p_city}".strip(", ") if chosen_addr else p_city
                    linked_cid = (
                        p_case_choice.split(" — ")[0].strip() if p_case_choice != "None" else None
                    )
                    photo_bytes = p_photo.read() if p_photo is not None else None
                    photo_name = p_photo.name if p_photo is not None else None

                    with investigation_loader("Saving person record..."):
                        # Try FastAPI first if online, always ensure SQLite persistence + case link
                        api_res = None
                        if ctx["api_online"]:
                            api_res = api_request(
                                "POST",
                                "/persons",
                                api_url,
                                json={
                                    "subject_id": auto_person_id,
                                    "full_name": clean_name,
                                    "age": computed_age,
                                    "gender": None if p_gender == "Not Specified" else p_gender,
                                    "phone": clean_phone,
                                    "address": chosen_addr or None,
                                    "organization": p_org.strip() or None,
                                    "status": p_type,
                                    "risk_level": p_risk,
                                    "notes": " | ".join(notes_parts) or None,
                                },
                            )
                        if api_ok(api_res):
                            if linked_cid:
                                link_person_to_case_local(linked_cid, auto_person_id, p_type, actor=actor, role=role)
                            if photo_bytes and photo_name:
                                api_request(
                                    "POST",
                                    f"/persons/{auto_person_id}/photo",
                                    api_url,
                                    files={"file": (photo_name, photo_bytes)},
                                )
                            ok_p, msg_p = True, f"Person '{clean_name}' saved with ID {auto_person_id}."
                        else:
                            ok_p, msg_p = create_person_local(
                                subject_id=auto_person_id,
                                full_name=clean_name,
                                phone=clean_phone,
                                age=computed_age,
                                gender=None if p_gender == "Not Specified" else p_gender,
                                address=chosen_addr or None,
                                organization=p_org.strip() or None,
                                status=p_type,
                                risk_level=p_risk,
                                notes=" | ".join(notes_parts) or None,
                                photo_bytes=photo_bytes,
                                photo_filename=photo_name,
                                case_id=linked_cid,
                                actor=actor,
                                role=role,
                            )

                    if ok_p:
                        st.session_state["last_submitted_person_sig"] = f"{clean_name.lower()}|{clean_phone}"
                        st.session_state.person_form_ver += 1
                        st.success(msg_p)
                        st.rerun()
                    else:
                        st.error(msg_p)


def render_case_management(ctx: Dict[str, Any]) -> None:
    """Phase 3: Complete Case Management with auto-IDs, dropdowns, date picker, and confirmation."""
    user = st.session_state.get("current_user", {"username": "ak", "role": "Lead Investigator"})
    actor = user.get("username", "ak")
    role = user.get("role", "Lead Investigator")
    cases_list = ctx["cases_list"]
    persons_df = ctx["persons"]

    # Build real person dropdown options (SQLite + CSV)
    person_dropdown = ["None"]
    seen_pids = set()
    for p in ctx["persons_db_fallback"]():
        psid = str(p.get("subject_id", ""))
        if psid and psid not in seen_pids:
            person_dropdown.append(f"{psid} — {p.get('full_name', psid)}")
            seen_pids.add(psid)
    if not persons_df.empty:
        for _, r in persons_df.iterrows():
            psid = str(r.get("person_id", ""))
            if psid and psid not in seen_pids:
                person_dropdown.append(f"{psid} — {r.get('name', psid)}")
                seen_pids.add(psid)

    top_search, top_status, top_new = st.columns([2.4, 1.1, 1.1], vertical_alignment="bottom")
    with top_search:
        case_search = st.text_input(
            "Search Cases",
            placeholder="Search case ID, title, or subject...",
            label_visibility="collapsed",
        )
    with top_status:
        status_filter = st.selectbox(
            "Status Filter",
            ["All Statuses", "Open", "In Review", "Monitoring", "Closed"],
            label_visibility="collapsed",
        )
    with top_new:
        show_new_form = st.toggle("+ New Case", value=False, key="case_toggle_new")

    if show_new_form:
        if "case_form_ver" not in st.session_state:
            st.session_state.case_form_ver = 0
        cfv = st.session_state.case_form_ver
        auto_case_id = generate_next_case_id()

        render_html(
            """
            <div class="cx-form-header">
                <div>
                    <div class="cx-form-title">Register New Investigation Case</div>
                    <div class="cx-form-sub">Create a traceable investigation file. Fields marked * are required.</div>
                </div>
                <span class="cx-auto-id-badge">✓ Auto ID Generated</span>
            </div>
            """
        )
        with st.container(border=True):
            render_html('<div class="cx-form-section-label">1. Case Identification</div>')
            cc1, cc2 = st.columns(2, gap="medium")
            with cc1:
                render_html(
                    f'<div class="cx-id-preview"><span>Case ID (Auto)</span><span>{auto_case_id}</span></div>'
                )
                c_title = st.text_input(
                    "Case Title *",
                    key=f"c_title_{cfv}",
                    placeholder="e.g. Financial Structuring & CDR Review",
                )
                c_date = st.date_input(
                    "Incident / Opening Date *",
                    value=date.today(),
                    max_value=date.today(),
                    key=f"c_date_{cfv}",
                )
            with cc2:
                c_priority = st.selectbox(
                    "Priority *",
                    ["High", "Critical", "Medium", "Low"],
                    key=f"c_prio_{cfv}",
                )
                c_status = st.selectbox(
                    "Initial Status *",
                    ["Open", "In Review", "Monitoring", "Closed"],
                    key=f"c_stat_{cfv}",
                )
                c_subject_choice = st.selectbox(
                    "Primary Subject (Optional)",
                    person_dropdown,
                    key=f"c_subj_{cfv}",
                )

            render_html('<div class="cx-form-section-label">2. Case Summary</div>')
            c_desc = st.text_area(
                "Case Summary / Description (Optional)",
                key=f"c_desc_{cfv}",
                placeholder="Summarize initial complaint, scope, and review objectives...",
            )

            cb1, cb2, cb3 = st.columns([1.6, 1, 1])
            with cb1:
                save_case_btn = st.button("Save Case", type="primary", width="stretch", key=f"c_save_{cfv}")
            with cb2:
                reset_case_btn = st.button("Reset", width="stretch", key=f"c_reset_{cfv}")
            with cb3:
                cancel_case_btn = st.button("Cancel", width="stretch", key=f"c_cancel_{cfv}")

            if reset_case_btn:
                st.session_state.case_form_ver += 1
                st.rerun()

            if cancel_case_btn:
                st.session_state.case_form_ver += 1
                st.session_state.case_toggle_new = False
                st.rerun()

            if save_case_btn:
                clean_title = c_title.strip()
                if len(clean_title) < 3:
                    st.error("Case Title is required (at least 3 characters).")
                elif st.session_state.get("last_submitted_case_title") == clean_title.lower():
                    st.warning("A case with this exact title was just created. Reset or modify the title to avoid duplicates.")
                else:
                    subj_id = (
                        c_subject_choice.split(" — ")[0].strip() if c_subject_choice != "None" else None
                    )
                    full_desc = f"[Incident Date: {c_date.isoformat()}]"
                    if c_desc.strip():
                        full_desc = f"{full_desc} {c_desc.strip()}"

                    with investigation_loader("Saving investigation case..."):
                        ok, msg = create_case_local(
                            case_id=auto_case_id,
                            title=clean_title,
                            subject_id=subj_id,
                            priority=c_priority,
                            status=c_status,
                            description=full_desc,
                            actor=actor,
                            role=role,
                        )
                        if ok and subj_id:
                            link_person_to_case_local(auto_case_id, subj_id, "Primary Suspect", actor=actor, role=role)
                    if ok:
                        st.session_state["last_submitted_case_title"] = clean_title.lower()
                        st.session_state.case_form_ver += 1
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

    filtered_cases = cases_list
    if case_search.strip():
        cq = case_search.strip().lower()
        filtered_cases = [
            c
            for c in filtered_cases
            if cq in str(c.get("case_id", "")).lower()
            or cq in str(c.get("title", "")).lower()
            or cq in str(c.get("subject_id", "")).lower()
        ]
    if status_filter != "All Statuses":
        filtered_cases = [
            c for c in filtered_cases if str(c.get("status", "")).lower() == status_filter.lower()
        ]

    render_section_header("Case Registry", f"{len(filtered_cases)} CASE(S)")
    if not filtered_cases:
        st.info("No cases match the current filter. Toggle '+ New Case' above to create one.")
        return

    cases_df = pd.DataFrame(filtered_cases)
    st.dataframe(cases_df, width="stretch", hide_index=True)

    # Interactive Case Workspace (Edit, Notes, Person Links, Evidence, History, Delete)
    render_section_header("Case Investigation Workspace", "EDIT · LINK · NOTES · HISTORY")
    selected_case_id = st.selectbox(
        "Select Case to Manage",
        [c["case_id"] for c in filtered_cases],
        format_func=lambda cid: next(
            (f"{c['case_id']} — {c['title']} [{c['status']}]" for c in filtered_cases if c["case_id"] == cid),
            cid,
        ),
    )
    selected_case = next((c for c in filtered_cases if c["case_id"] == selected_case_id), None)
    if not selected_case:
        return

    details = get_case_details_local(selected_case_id)
    w1, w2, w3, w4 = st.tabs(["Edit & Delete", "Investigation Notes", "Linked Persons & Evidence", "Case History"])

    with w1:
        with st.form(f"edit_case_{selected_case_id}"):
            ec1, ec2 = st.columns(2)
            with ec1:
                new_title = st.text_input("Title *", value=selected_case.get("title", ""))
                cur_sid = str(selected_case.get("subject_id") or "")
                edit_opts = list(person_dropdown)
                if cur_sid and not any(o.startswith(f"{cur_sid} —") or o == cur_sid for o in edit_opts):
                    edit_opts.append(cur_sid)
                cur_idx = next(
                    (i for i, o in enumerate(edit_opts) if o == cur_sid or o.startswith(f"{cur_sid} —")),
                    0,
                )
                new_subj_choice = st.selectbox("Primary Subject (Optional)", edit_opts, index=cur_idx)
            with ec2:
                prio_opts = ["Critical", "High", "Medium", "Low"]
                cur_prio = selected_case.get("priority", "Medium")
                new_prio = st.selectbox(
                    "Priority", prio_opts, index=prio_opts.index(cur_prio) if cur_prio in prio_opts else 2
                )
                stat_opts = ["Open", "In Review", "Monitoring", "Closed"]
                cur_stat = selected_case.get("status", "Open")
                new_stat = st.selectbox(
                    "Status", stat_opts, index=stat_opts.index(cur_stat) if cur_stat in stat_opts else 0
                )
            new_desc = st.text_area("Case Summary", value=selected_case.get("description") or "")
            if st.form_submit_button("Save Case Changes", type="primary", width="stretch"):
                if len(new_title.strip()) < 3:
                    st.error("Case Title must be at least 3 characters.")
                else:
                    new_subj_val = (
                        None
                        if new_subj_choice == "None"
                        else new_subj_choice.split(" — ")[0].strip()
                    )
                    ok, msg = update_case_local(
                        selected_case_id,
                        new_title.strip(),
                        new_subj_val,
                        new_prio,
                        new_stat,
                        new_desc.strip() or None,
                        actor=actor,
                        role=role,
                    )
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

        st.divider()
        can_delete = has_permission(role, "delete_case")
        confirm_del = st.checkbox(
            f"Confirm permanent deletion of case {selected_case_id}",
            key=f"del_chk_{selected_case_id}",
            disabled=not can_delete,
        )
        if not can_delete:
            st.caption("Deletion restricted to Lead Investigator or Admin roles.")
        if st.button(
            "Delete Case",
            key=f"del_btn_{selected_case_id}",
            disabled=not (can_delete and confirm_del),
        ):
            ok, msg = delete_case_local(selected_case_id, actor=actor, role=role)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

    with w2:
        with st.form(f"note_form_{selected_case_id}", clear_on_submit=True):
            note_txt = st.text_area("Add Investigation Note", placeholder="Enter verified observation or action item...")
            if st.form_submit_button("Append Note"):
                if note_txt.strip():
                    ok, msg = add_case_note_local(selected_case_id, note_txt, actor=actor, role=role)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)
        if details["notes"]:
            st.dataframe(pd.DataFrame(details["notes"]), width="stretch", hide_index=True)
        else:
            st.caption("No notes recorded for this case yet.")

    with w3:
        person_choices = (
            [f"{r['person_id']} — {r['name']}" for _, r in persons_df.iterrows()]
            if not persons_df.empty
            else ["P028 — Person 28"]
        )
        with st.form(f"link_person_{selected_case_id}"):
            lc1, lc2 = st.columns(2)
            with lc1:
                chosen_p = st.selectbox("Select Person Record", person_choices)
            with lc2:
                case_role = st.selectbox(
                    "Role in Case", ["Primary Suspect", "Associate", "Witness", "Financial Intermediary"]
                )
            if st.form_submit_button("Link Person to Case"):
                sid = chosen_p.split(" — ")[0].strip()
                ok, msg = link_person_to_case_local(selected_case_id, sid, case_role, actor=actor, role=role)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.warning(msg)

        st.markdown("**Linked Persons**")
        if details["links"]:
            st.dataframe(pd.DataFrame(details["links"]), width="stretch", hide_index=True)
        else:
            st.caption("No persons explicitly linked yet.")

        st.markdown("**Linked Evidence Vault Items**")
        if details["evidence"]:
            st.dataframe(pd.DataFrame(details["evidence"]), width="stretch", hide_index=True)
        else:
            st.caption("No evidence registered to this case yet. Use Evidence Management to attach files.")

    with w4:
        if details["history"]:
            st.dataframe(pd.DataFrame(details["history"]), width="stretch", hide_index=True)
        else:
            st.caption("No change history recorded for this case yet.")
