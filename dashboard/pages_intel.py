"""CRIMENEX specialized intelligence pages: AI, NLP, Geospatial, Evidence, Alerts, Reports, Settings."""

from datetime import date, datetime
from pathlib import Path
import shutil
from typing import Any, Dict
import networkx as nx
import pandas as pd
import pydeck as pdk
import streamlit as st

from backend.auth import ROLE_PERMISSIONS
from src.geospatial.geo_analysis import build_documented_location_frame
from src.graph.network_analysis import extract_relationship_timeline
from src.ml.explainability import (
    MODEL_VERSION,
    compute_global_feature_importance,
    evaluate_model_against_reference,
    explain_subject_anomaly,
)
from src.nlp.entity_extraction import extract_entities_from_text
from src.nlp.intelligence_pipeline import (
    extract_keywords_from_text,
    extract_relationships_from_text,
    fuse_verified_relationship_into_graph,
    summarize_document,
)
from src.reporting.pdf_generator import generate_intelligence_pdf
from src.storage.db_service import (
    ALLOWED_EVIDENCE_EXTENSIONS,
    authenticate_user,
    create_database_backup,
    generate_next_evidence_id,
    get_case_details_local,
    list_ai_reviews_local,
    list_audit_logs_local,
    list_evidence_local,
    list_nlp_queue_local,
    list_users,
    queue_nlp_relationships_local,
    register_evidence_local,
    save_ai_review_local,
    update_evidence_review_local,
    update_nlp_queue_status_local,
)
from .charts import (
    build_alert_source_chart,
    build_anomaly_score_chart,
    build_confusion_matrix_chart,
    build_feature_importance_chart,
    build_geo_city_chart,
    build_subject_attribution_chart,
)
from .components import render_kpi_grid, render_section_header
from .loading import investigation_loader
from .theme import render_html, toggle_theme


def render_ai_pattern_analysis(ctx: Dict[str, Any]) -> None:
    """Phase 4: AI Explainability, Model Evaluation & Human Review matching Reference Board Page 4."""
    tokens = ctx["tokens"]
    anomaly_results: pd.DataFrame = ctx["anomaly_results"]
    large_transactions: pd.DataFrame = ctx["large_transactions"]
    long_calls: pd.DataFrame = ctx["long_calls"]
    frequent_persons: pd.DataFrame = ctx["frequent_persons"]
    transactions: pd.DataFrame = ctx["transactions"]
    calls: pd.DataFrame = ctx["calls"]
    dataset_scope: str = ctx["dataset_scope"]
    user = st.session_state.get("current_user", {"username": "ak", "role": "Lead Investigator"})
    actor = user.get("username", "ak")
    role = user.get("role", "Lead Investigator")

    if anomaly_results.empty:
        from src.ml.anomaly_detection import run_anomaly_detection

        anomaly_results = ctx["apply_scope"](run_anomaly_detection(), dataset_scope)

    st.info(
        f"**Model:** `{MODEL_VERSION}` — Anomaly scores measure statistical deviation in synthetic/documented "
        "activity only. **Never treat an anomaly score as proof of criminal activity; human review is mandatory.**"
    )

    unusual_cnt = (
        int((anomaly_results["activity_status"] == "Unusual Activity").sum())
        if "activity_status" in anomaly_results.columns
        else 0
    )
    normal_cnt = max(0, len(anomaly_results) - unusual_cnt)
    reviews = list_ai_reviews_local()

    render_kpi_grid(
        [
            {"label": "Profiles Scored", "value": len(anomaly_results), "meta": "Isolation Forest matrix", "tone": "cyan"},
            {"label": "Flagged Deviations", "value": unusual_cnt, "meta": "Require human triage", "tone": "danger"},
            {"label": "Normal Baseline", "value": normal_cnt, "meta": "Within cohort norms", "tone": "success"},
            {"label": "Human Reviews Logged", "value": len(reviews), "meta": "Persisted decisions", "tone": "teal"},
        ]
    )

    # Reference Board Page 4 Two-Column Layout: Distribution + Explanation & Review
    dist_col, exp_col = st.columns([1.45, 1.0], gap="large")
    with dist_col:
        if not anomaly_results.empty and {"anomaly_score", "name", "activity_status"}.issubset(
            anomaly_results.columns
        ):
            st.plotly_chart(build_anomaly_score_chart(anomaly_results, tokens), width="stretch")

    with exp_col:
        render_html('<div class="cx-panel-title">EXPLANATION & HUMAN REVIEW</div>')
        if not anomaly_results.empty:
            subject_ids = anomaly_results["person_id"].astype(str).tolist()
            selected_pid = st.selectbox(
                "Select Subject to Explain",
                subject_ids,
                format_func=lambda pid: next(
                    (
                        f"{pid} — {r['name']} ({r['activity_status']})"
                        for _, r in anomaly_results[anomaly_results["person_id"].astype(str) == pid].iterrows()
                    ),
                    pid,
                ),
            )
            explanation = explain_subject_anomaly(selected_pid, anomaly_results)
            if explanation.get("found"):
                st.write(
                    f"**Status:** `{explanation['activity_status']}` | "
                    f"**Score:** `{explanation['anomaly_score']:.4f}`"
                )
                for reason in explanation["reasons"]:
                    st.markdown(f"- {reason}")

                with st.form(f"ai_review_form_{selected_pid}", clear_on_submit=True):
                    decision = st.selectbox(
                        "Reviewer Decision",
                        ["Confirmed Signal", "False Positive", "Needs Follow-up"],
                    )
                    rationale = st.text_area(
                        "Review Rationale",
                        placeholder="Document supporting records or false-positive reason...",
                    )
                    if st.form_submit_button("Save Human Review", width="stretch"):
                        ok, msg = save_ai_review_local(
                            person_id=selected_pid,
                            model_version=MODEL_VERSION,
                            anomaly_score=explanation["anomaly_score"],
                            decision=decision,
                            rationale=rationale.strip(),
                            actor=actor,
                            role=role,
                        )
                        if ok:
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)

    t_xai, t_eval, t_rules, t_hist = st.tabs(
        ["Feature Attribution", "Model Evaluation & False Positives", "Rule Detections", "Human Review Log"]
    )

    with t_xai:
        xc1, xc2 = st.columns(2, gap="large")
        with xc1:
            if not anomaly_results.empty and "selected_pid" in locals():
                exp = explain_subject_anomaly(selected_pid, anomaly_results)
                if exp.get("found"):
                    st.plotly_chart(
                        build_subject_attribution_chart(exp["contributions"], tokens),
                        width="stretch",
                    )
                    sup_tx = (
                        transactions[transactions["sender"].astype(str) == selected_pid]
                        if not transactions.empty
                        else pd.DataFrame()
                    )
                    sup_calls = (
                        calls[calls["caller"].astype(str) == selected_pid]
                        if not calls.empty
                        else pd.DataFrame()
                    )
                    st.caption(
                        f"Supporting records for {selected_pid}: {len(sup_tx)} outgoing transactions, {len(sup_calls)} outgoing calls."
                    )
        with xc2:
            with investigation_loader("Loading investigation records..."):
                imp_df = compute_global_feature_importance(anomaly_results)
            if not imp_df.empty:
                st.plotly_chart(build_feature_importance_chart(imp_df, tokens), width="stretch")

    with t_eval:
        with investigation_loader("Loading investigation records...", show_skeleton=True, skeleton_rows=3):
            eval_res = evaluate_model_against_reference(
                anomaly_results, large_transactions, long_calls, frequent_persons, reviews=reviews
            )
        if not eval_res.get("available"):
            st.info("Insufficient data for model evaluation.")
        else:
            st.caption(f"Reference Ground Truth: **{eval_res['ground_truth_source']}** ({eval_res['total_evaluated']} records)")
            ec1, ec2, ec3 = st.columns(3)
            ec1.metric("Precision", f"{eval_res['precision']:.2%}")
            ec2.metric("Recall", f"{eval_res['recall']:.2%}")
            ec3.metric("F1-Score", f"{eval_res['f1_score']:.2%}")

            mc1, mc2 = st.columns([1, 1.3], gap="large")
            with mc1:
                st.plotly_chart(
                    build_confusion_matrix_chart(eval_res["confusion_matrix"], tokens),
                    width="stretch",
                )
            with mc2:
                st.markdown("**False-Positive Analysis** *(Model flagged, not in reference set)*")
                fp_df = eval_res["false_positives"]
                if fp_df.empty:
                    st.success("No false positives detected under current reference labels.")
                else:
                    cols = [c for c in ["person_id", "name", "anomaly_score", "total_transactions", "total_calls"] if c in fp_df.columns]
                    st.dataframe(fp_df[cols], width="stretch", hide_index=True)

    with t_rules:
        st.dataframe(anomaly_results, width="stretch", hide_index=True)
        rt1, rt2, rt3 = st.tabs(["Large Transactions", "Long Duration Calls", "Frequent Transactors"])
        with rt1:
            st.dataframe(large_transactions, width="stretch", hide_index=True)
        with rt2:
            st.dataframe(long_calls, width="stretch", hide_index=True)
        with rt3:
            st.dataframe(frequent_persons, width="stretch", hide_index=True)

    with t_hist:
        if reviews:
            st.dataframe(pd.DataFrame(reviews), width="stretch", hide_index=True)
        else:
            st.caption("No human review decisions logged yet.")


def render_nlp_intelligence(ctx: Dict[str, Any]) -> None:
    """Phase 5: NLP Document Processing, NER, Summarization & Human Verification Gate."""
    data_dir: Path = ctx["data_dir"]
    user = st.session_state.get("current_user", {"username": "ak", "role": "Lead Investigator"})
    actor = user.get("username", "ak")
    role = user.get("role", "Lead Investigator")

    render_section_header(
        "Investigation Document Processing & NLP Intelligence",
        "HUMAN VERIFICATION REQUIRED BEFORE GRAPH ENTRY",
    )

    sample_input = (
        "On 15 August 2026, police received intelligence regarding Person 28 and Person 37 "
        "meeting near Central Market, Pune. Person 28 used phone 9876543210 and vehicle "
        "MH12AB1234. Person 37 transferred funds to Account ACC987654 connected with ABC "
        "Syndicate. A weapon (Glock 19) was mentioned near Railway Station, Pune."
    )

    up_file = st.file_uploader("Upload Text / Report File (optional)", type=["txt", "md", "log"])
    default_text = sample_input
    doc_title = "Intelligence Document"
    if up_file is not None:
        doc_title = up_file.name
        default_text = up_file.read().decode("utf-8", errors="replace")

    doc_name = st.text_input("Document Reference Title", value=doc_title)
    user_text = st.text_area("Document Text", value=default_text, height=170)

    c1, c2 = st.columns(2)
    with c1:
        analyze_btn = st.button("Analyze Document (NER, Keywords, Summary)", width="stretch")
    with c2:
        queue_btn = st.button("Extract & Queue Relationships for Verification", width="stretch")

    if analyze_btn or queue_btn:
        if not user_text.strip():
            st.warning("Provide document text first.")
        else:
            with investigation_loader("Analyzing investigation document...", show_skeleton=True, skeleton_rows=3):
                extracted = extract_entities_from_text(user_text)
                rels = extract_relationships_from_text(user_text)
                keywords = extract_keywords_from_text(user_text, top_k=10)
                summary = summarize_document(user_text, max_sentences=3)

            render_kpi_grid(
                [
                    {"label": "Named Entities", "value": len(extracted), "meta": "Structured NER detections", "tone": "cyan"},
                    {"label": "Candidate Links", "value": len(rels), "meta": "Require verification", "tone": "warning"},
                    {"label": "Top Keywords", "value": len(keywords), "meta": "Salient terms", "tone": "teal"},
                ]
            )

            st.markdown("**Extractive Document Summary**")
            st.info(summary)

            nc1, nc2 = st.columns(2, gap="large")
            with nc1:
                st.markdown("**Extracted Entities**")
                st.dataframe(pd.DataFrame(extracted) if extracted else pd.DataFrame(), width="stretch", hide_index=True)
            with nc2:
                st.markdown("**Extracted Keywords**")
                st.dataframe(pd.DataFrame(keywords) if keywords else pd.DataFrame(), width="stretch", hide_index=True)

            if rels:
                st.markdown("**Candidate Relationships (Unverified)**")
                st.dataframe(pd.DataFrame(rels), width="stretch", hide_index=True)

            if queue_btn and rels:
                added = queue_nlp_relationships_local(doc_name.strip() or "Document", rels, actor=actor, role=role)
                st.success(
                    f"Queued {added} candidate relationship(s) into the Human Verification Queue below. "
                    "They will NOT enter the trusted NetworkX graph until verified."
                )

    render_section_header("Human Verification Queue", "TRUSTED GRAPH ENTRY GATE")
    status_view = st.selectbox("Queue Filter", ["Pending", "Verified", "Rejected", "All"])
    queue_rows = list_nlp_queue_local(status_view)

    if not queue_rows:
        st.caption(f"No relationships with status '{status_view}'.")
    else:
        st.dataframe(pd.DataFrame(queue_rows), width="stretch", hide_index=True)
        pending_only = [r for r in queue_rows if r["status"] == "Pending"]
        if pending_only:
            chosen_id = st.selectbox(
                "Select Pending Candidate to Review",
                [r["id"] for r in pending_only],
                format_func=lambda rid: next(
                    (
                        f"#{r['id']}: {r['source_entity']} --[{r['relationship']}]--> {r['target_entity']} (conf {r['confidence']})"
                        for r in pending_only
                        if r["id"] == rid
                    ),
                    str(rid),
                ),
            )
            vb1, vb2 = st.columns(2)
            with vb1:
                if st.button("Verify & Fuse into Trusted Graph", width="stretch"):
                    ok, msg, payload = update_nlp_queue_status_local(
                        chosen_id, "Verified", actor=actor, role=role
                    )
                    if ok and payload:
                        full_g = ctx["load_full_graph"]()
                        graph_path = data_dir / "criminal_network_with_nlp.graphml"
                        if graph_path.exists():
                            shutil.copy(graph_path, graph_path.with_suffix(".graphml.bak"))
                        na, ea = fuse_verified_relationship_into_graph(
                            full_g,
                            payload["source_entity"],
                            payload["source_type"],
                            payload["target_entity"],
                            payload["target_type"],
                            payload["relationship"],
                        )
                        nx.write_graphml(full_g, graph_path)
                        st.success(f"{msg} Fused {na} node(s) and {ea} verified link(s) into GraphML.")
                        st.rerun()
                    else:
                        st.error(msg)
            with vb2:
                if st.button("Reject Candidate", width="stretch"):
                    ok, msg, _ = update_nlp_queue_status_local(
                        chosen_id, "Rejected", actor=actor, role=role
                    )
                    if ok:
                        st.warning(msg)
                        st.rerun()
                    else:
                        st.error(msg)


def render_geospatial_intelligence(ctx: Dict[str, Any]) -> None:
    """Phase 6: Documented Geospatial Intelligence (no invented movements)."""
    tokens = ctx["tokens"]
    locations = ctx["locations"]
    persons = ctx["persons"]
    calls = ctx["calls"]
    transactions = ctx["transactions"]
    camera_df = ctx["camera_alerts_df"]
    cases_list = ctx["cases_list"]

    st.info(
        "Displays ONLY documented location records, registered subject cities, and logged camera zones. "
        "Individual travel trajectories are never invented or interpolated."
    )

    all_dates = sorted(
        {
            str(d)
            for d in list(calls.get("date", [])) + list(transactions.get("date", []))
            if str(d).strip() and str(d).lower() != "nan"
        }
    )

    f1, f2, f3 = st.columns([1.4, 1.0, 1.0])
    with f1:
        case_opts = ["All Cases"] + [f"{c['case_id']} — {c['title']}" for c in cases_list]
        selected_case = st.selectbox("Filter by Case", case_opts)
    with f2:
        start_d = st.selectbox("Start Date", all_dates, index=0) if all_dates else None
    with f3:
        end_d = st.selectbox("End Date", all_dates, index=len(all_dates) - 1) if all_dates else None

    case_subjects = None
    if selected_case != "All Cases":
        cid = selected_case.split(" — ")[0].strip()
        det = get_case_details_local(cid)
        case_subjects = [l["subject_id"] for l in det["links"]]
        c_match = next((c for c in cases_list if c["case_id"] == cid), None)
        if c_match and c_match.get("subject_id"):
            case_subjects.append(str(c_match["subject_id"]))

    date_rng = (start_d, end_d) if (start_d and end_d and start_d <= end_d) else None
    geo_df = build_documented_location_frame(
        locations, persons, calls, transactions, camera_df, date_range=date_rng, case_subject_ids=case_subjects
    )

    if geo_df.empty:
        st.warning("No documented locations match the active case/date filters.")
        return

    render_kpi_grid(
        [
            {"label": "Documented Cities", "value": len(geo_df), "meta": "Verified coordinates", "tone": "cyan"},
            {"label": "Registered Venues", "value": int(geo_df["documented_venues"].sum()), "meta": "From locations registry", "tone": "teal"},
            {"label": "Matched Subjects", "value": int(geo_df["registered_subjects"].sum()), "meta": "Filtered by date/case", "tone": "indigo"},
            {"label": "Camera Zone Alerts", "value": int(geo_df["camera_alerts"].sum()), "meta": "Simulated surveillance logs", "tone": "warning"},
        ]
    )

    map_col, chart_col = st.columns([1.35, 1.0], gap="large")
    with map_col:
        render_section_header("Documented Location Map", "PYDECK INTERACTIVE LAYER")
        geo_plot = geo_df.copy()
        geo_plot["radius"] = geo_plot["total_signals"].clip(lower=1) * 900
        map_style = "dark" if tokens["mode"] == "dark" else "light"
        layer = pdk.Layer(
            "ScatterplotLayer",
            data=geo_plot,
            get_position="[longitude, latitude]",
            get_radius="radius",
            get_fill_color="[34, 211, 238, 175]",
            get_line_color="[251, 113, 133, 220]",
            line_width_min_pixels=2,
            pickable=True,
        )
        view_state = pdk.ViewState(
            latitude=float(geo_plot["latitude"].mean()),
            longitude=float(geo_plot["longitude"].mean()),
            zoom=6.2,
            pitch=25,
        )
        deck = pdk.Deck(
            layers=[layer],
            initial_view_state=view_state,
            map_style=map_style,
            tooltip={
                "html": "<b>{city}</b><br/>Subjects: {registered_subjects}<br/>Venues: {documented_venues}<br/>Camera Alerts: {camera_alerts}<br/>Venues: {sample_venues}",
                "style": {"backgroundColor": "#0a1428", "color": "#f8fafc"},
            },
        )
        st.pydeck_chart(deck, width="stretch")

    with chart_col:
        st.plotly_chart(build_geo_city_chart(geo_df, tokens), width="stretch")

    render_section_header("Documented Locations Registry", "PATTERN SUMMARY")
    st.dataframe(geo_df, width="stretch", hide_index=True)


def render_evidence_management(ctx: Dict[str, Any]) -> None:
    """Phase 7: Evidence & Audit Vault with auto-IDs, dropdowns, date picker, and SHA-256."""
    cases_list = ctx["cases_list"]
    persons_df = ctx["persons"]
    user = st.session_state.get("current_user", {"username": "ak", "role": "Lead Investigator"})
    actor = user.get("username", "ak")
    role = user.get("role", "Lead Investigator")

    evidence_rows = list_evidence_local()
    pending_cnt = len([e for e in evidence_rows if e["review_status"] == "Pending Review"])
    verified_cnt = len([e for e in evidence_rows if e["integrity_verified"]])

    render_kpi_grid(
        [
            {"label": "EVIDENCE ITEMS", "value": f"{len(evidence_rows):02d}", "meta": "Immutable registered artifacts", "tone": "cyan"},
            {"label": "PENDING REVIEW", "value": f"{pending_cnt:02d}", "meta": "Awaiting investigator sign-off", "tone": "warning"},
            {"label": "HASH VERIFIED", "value": f"{verified_cnt:02d}", "meta": "SHA-256 disk integrity confirmed", "tone": "success"},
        ]
    )

    person_opts = ["None"]
    seen_p = set()
    for p in ctx["persons_db_fallback"]():
        psid = str(p.get("subject_id", ""))
        if psid and psid not in seen_p:
            person_opts.append(f"{psid} — {p.get('full_name', psid)}")
            seen_p.add(psid)
    if not persons_df.empty:
        for _, r in persons_df.iterrows():
            psid = str(r.get("person_id", ""))
            if psid and psid not in seen_p:
                person_opts.append(f"{psid} — {r.get('name', psid)}")
                seen_p.add(psid)

    if "ev_form_ver" not in st.session_state:
        st.session_state.ev_form_ver = 0
    efv = st.session_state.ev_form_ver
    auto_ev_id = generate_next_evidence_id()

    with st.expander("Register New Evidence Item (Safe Upload + SHA-256 Hash)", expanded=len(evidence_rows) == 0):
        render_html(
            """
            <div class="cx-form-header">
                <div>
                    <div class="cx-form-title">Register Evidence Artifact</div>
                    <div class="cx-form-sub">Original files are stored immutably and verified via SHA-256. Fields marked * are required.</div>
                </div>
                <span class="cx-auto-id-badge">✓ Auto ID Generated</span>
            </div>
            """
        )

        render_html('<div class="cx-form-section-label">1. Evidence Identification & Associations</div>')
        ec1, ec2 = st.columns(2, gap="medium")
        with ec1:
            render_html(
                f'<div class="cx-id-preview"><span>Evidence ID (Auto)</span><span>{auto_ev_id}</span></div>'
            )
            ev_title = st.text_input(
                "Evidence Title *",
                key=f"ev_title_{efv}",
                placeholder="e.g. CDR Extract or Surveillance Snapshot",
            )
            ev_date = st.date_input(
                "Collection / Acquisition Date *",
                value=date.today(),
                max_value=date.today(),
                key=f"ev_date_{efv}",
            )
        with ec2:
            case_opts = ["None"] + [f"{c['case_id']} — {c['title']}" for c in cases_list]
            ev_case = st.selectbox("Related Case (Optional)", case_opts, key=f"ev_case_{efv}")
            ev_person = st.selectbox("Related Person (Optional)", person_opts, key=f"ev_person_{efv}")

        render_html('<div class="cx-form-section-label">2. File Upload & Chain of Custody</div>')
        uc1, uc2 = st.columns(2, gap="medium")
        with uc1:
            ev_file = st.file_uploader(
                f"Upload Original File * ({', '.join(sorted(ALLOWED_EVIDENCE_EXTENSIONS))})",
                type=[e.lstrip(".") for e in sorted(ALLOWED_EVIDENCE_EXTENSIONS)],
                key=f"ev_file_{efv}",
            )
        with uc2:
            ev_notes = st.text_area(
                "Chain of Custody / Notes (Optional)",
                key=f"ev_notes_{efv}",
                placeholder="Source device, collector, or preservation notes...",
            )

        eb1, eb2, eb3 = st.columns([1.6, 1, 1])
        with eb1:
            ev_save = st.button("Save & Hash Evidence", type="primary", width="stretch", key=f"ev_save_{efv}")
        with eb2:
            ev_reset = st.button("Reset", width="stretch", key=f"ev_reset_{efv}")
        with eb3:
            ev_cancel = st.button("Cancel", width="stretch", key=f"ev_cancel_{efv}")

        if ev_reset:
            st.session_state.ev_form_ver += 1
            st.rerun()

        if ev_cancel:
            st.session_state.ev_form_ver += 1
            st.info("Evidence entry cancelled and fields cleared.")

        if ev_save:
            if not ev_title.strip() or ev_file is None:
                st.error("Evidence Title and Original File are both required.")
            else:
                linked_case_id = None if ev_case == "None" else ev_case.split(" — ")[0].strip()
                linked_pid = None if ev_person == "None" else ev_person.split(" — ")[0].strip()
                note_parts = [f"Collected: {ev_date.isoformat()}"]
                if linked_pid:
                    note_parts.append(f"Subject: {linked_pid}")
                if ev_notes.strip():
                    note_parts.append(ev_notes.strip())

                with investigation_loader("Processing evidence..."):
                    ok, msg, _ = register_evidence_local(
                        title=ev_title.strip(),
                        case_id=linked_case_id,
                        filename=ev_file.name,
                        content=ev_file.read(),
                        mime_type=ev_file.type or "application/octet-stream",
                        notes=" | ".join(note_parts),
                        actor=actor,
                        role=role,
                    )
                if ok:
                    st.session_state.ev_form_ver += 1
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

    render_section_header("EVIDENCE REGISTER & AUDIT TRAIL", f"{len(evidence_rows)} RECORD(S)")
    if not evidence_rows:
        st.info("No evidence items registered yet. Use the upload panel above to register files with SHA-256 verification.")
    else:
        ev_df = pd.DataFrame(evidence_rows)
        display_cols = [
            "evidence_id",
            "title",
            "case_id",
            "file_name",
            "sha256_hash",
            "integrity_verified",
            "review_status",
            "uploaded_by",
            "created_at",
        ]
        st.dataframe(ev_df[display_cols], width="stretch", hide_index=True)

        with st.container(border=True):
            st.markdown("**Evidence Review Decision**")
            rc1, rc2, rc3 = st.columns([1.4, 1.2, 1.4])
            with rc1:
                sel_ev = st.selectbox("Select Evidence ID", [e["evidence_id"] for e in evidence_rows])
            with rc2:
                rev_stat = st.selectbox("Review Status", ["Reviewed & Verified", "Pending Review", "Flagged / Quarantined"])
            with rc3:
                rev_note = st.text_input("Review Note (Optional)", placeholder="Integrity and relevance checked")
            confirm_ev_rev = st.checkbox(f"Confirm status update for {sel_ev}", key="confirm_ev_rev_chk")
            if st.button("Update Evidence Review Status", disabled=not confirm_ev_rev, width="stretch"):
                ok, msg = update_evidence_review_local(
                    sel_ev, rev_stat, rev_note.strip() or None, actor=actor, role=role
                )
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

    render_section_header("Immutable Audit Trail", "RECENT SECURITY & EVIDENCE EVENTS")
    audit_rows = list_audit_logs_local(limit=50)
    if audit_rows:
        st.dataframe(pd.DataFrame(audit_rows), width="stretch", hide_index=True)
    else:
        st.caption("No audit events recorded yet.")


def render_alert_center(ctx: Dict[str, Any]) -> None:
    """Unified Alert Center + Camera Alert Simulator (preserving reports/camera_alerts.csv)."""
    tokens = ctx["tokens"]
    unified_alerts_df: pd.DataFrame = ctx["unified_alerts_df"]
    save_camera_alert = ctx["save_camera_alert"]
    load_camera_alerts = ctx["load_camera_alerts"]
    refresh_cb = ctx["refresh_cb"]

    tab_queue, tab_cam = st.tabs(["Active Alerts Queue", "Camera Alert Simulator"])

    with tab_queue:
        st.info(
            "Alerts combine ML anomalies, financial/CDR rule hits, and simulated camera events. "
            "A human reviewer must verify every alert before any action."
        )
        if unified_alerts_df.empty:
            st.success("No active alerts in current scope.")
        else:
            high_sev = int(unified_alerts_df["Severity"].isin(["HIGH", "CRITICAL"]).sum())
            med_sev = int((unified_alerts_df["Severity"] == "MEDIUM").sum())
            render_kpi_grid(
                [
                    {"label": "Total Active Alerts", "value": len(unified_alerts_df), "meta": "Unified queue", "tone": "danger"},
                    {"label": "High / Critical", "value": high_sev, "meta": "Priority review", "tone": "warning"},
                    {"label": "Medium Signals", "value": med_sev, "meta": "Rule triggers", "tone": "cyan"},
                    {"label": "Telemetry Sources", "value": unified_alerts_df["Source"].nunique(), "meta": "Active channels", "tone": "teal"},
                ]
            )
            st.plotly_chart(build_alert_source_chart(unified_alerts_df, tokens), width="stretch")

            af1, af2, af3 = st.columns([2, 1, 1])
            with af1:
                aq = st.text_input("Search Alerts", placeholder="Subject, alert type, details...")
            with af2:
                src_f = st.selectbox("Source", ["All"] + sorted(unified_alerts_df["Source"].unique().tolist()))
            with af3:
                sev_f = st.selectbox("Severity", ["All"] + sorted(unified_alerts_df["Severity"].unique().tolist()))

            df_v = unified_alerts_df.copy()
            if aq.strip():
                ql = aq.strip().lower()
                df_v = df_v[
                    df_v["Subject"].str.lower().str.contains(ql, na=False)
                    | df_v["Alert"].str.lower().str.contains(ql, na=False)
                    | df_v["Details"].str.lower().str.contains(ql, na=False)
                ]
            if src_f != "All":
                df_v = df_v[df_v["Source"] == src_f]
            if sev_f != "All":
                df_v = df_v[df_v["Severity"] == sev_f]
            st.dataframe(df_v, width="stretch", hide_index=True)

    with tab_cam:
        st.warning("Academic demonstration workflow for simulated security alert triage.")
        if "cam_form_ver" not in st.session_state:
            st.session_state.cam_form_ver = 0
        cfv = st.session_state.cam_form_ver
        existing_cam = load_camera_alerts()
        auto_alert_id = f"ALT-{datetime.now().strftime('%Y%m%d')}-{len(existing_cam) + 1:03d}"

        persons_df = ctx["persons"]
        locations_df = ctx["locations"]
        subj_opts = []
        seen_s = set()
        for p in ctx["persons_db_fallback"]():
            sid = str(p.get("subject_id", ""))
            if sid and sid not in seen_s:
                subj_opts.append(f"{sid} — {p.get('full_name', sid)}")
                seen_s.add(sid)
        if not persons_df.empty:
            for _, r in persons_df.iterrows():
                sid = str(r.get("person_id", ""))
                if sid and sid not in seen_s:
                    subj_opts.append(f"{sid} — {r.get('name', sid)}")
                    seen_s.add(sid)
        if not subj_opts:
            subj_opts = ["P028 — Person 28"]

        zone_opts = sorted(
            {
                str(r["location_name"]).strip()
                for _, r in locations_df.iterrows()
                if str(r.get("location_name", "")).strip()
            }
        ) if not locations_df.empty else []
        if "Pune Railway Gate 1" not in zone_opts:
            zone_opts.insert(0, "Pune Railway Gate 1")

        render_html(
            """
            <div class="cx-form-header">
                <div>
                    <div class="cx-form-title">Camera Alert Simulator</div>
                    <div class="cx-form-sub">Log a simulated surveillance observation for human triage. Fields marked * are required.</div>
                </div>
                <span class="cx-auto-id-badge">✓ Auto ID Generated</span>
            </div>
            """
        )
        with st.container(border=True):
            render_html('<div class="cx-form-section-label">1. Event & Subject Selection</div>')
            c1, c2 = st.columns(2, gap="medium")
            with c1:
                render_html(
                    f'<div class="cx-id-preview"><span>Alert ID (Auto)</span><span>{auto_alert_id}</span></div>'
                )
                cam_id = st.text_input("Camera ID *", value="STATION-CAM-04", key=f"cam_id_{cfv}")
                zone = st.selectbox("Location Zone *", zone_opts, key=f"cam_zone_{cfv}")
                event = st.selectbox(
                    "Event Alert *",
                    ["Restricted Area Entry", "Co-location Cluster", "Unusual Night Activity"],
                    key=f"cam_event_{cfv}",
                )
            with c2:
                subject_choice = st.selectbox("Subject Reference *", subj_opts, key=f"cam_subj_{cfv}")
                event_date = st.date_input(
                    "Observation Date *",
                    value=date.today(),
                    max_value=date.today(),
                    key=f"cam_date_{cfv}",
                )
                conf = st.slider("Match Confidence %", 50, 100, 88, key=f"cam_conf_{cfv}")

            notes = st.text_area("Observation Notes (Optional)", key=f"cam_notes_{cfv}")
            cb1, cb2, cb3 = st.columns([1.6, 1, 1])
            with cb1:
                cam_save = st.button("Save Alert Event", type="primary", width="stretch", key=f"cam_save_{cfv}")
            with cb2:
                cam_reset = st.button("Reset", width="stretch", key=f"cam_reset_{cfv}")
            with cb3:
                cam_cancel = st.button("Cancel", width="stretch", key=f"cam_cancel_{cfv}")

            if cam_reset:
                st.session_state.cam_form_ver += 1
                st.rerun()
            if cam_cancel:
                st.session_state.cam_form_ver += 1
                st.info("Alert entry cancelled and cleared.")

            if cam_save:
                if not cam_id.strip():
                    st.error("Camera ID is required.")
                else:
                    subj_id = subject_choice.split(" — ")[0].strip()
                    note_txt = f"[{auto_alert_id}] {notes.strip()}".strip()
                    save_camera_alert(
                        {
                            "Timestamp": f"{event_date.isoformat()} {datetime.now().strftime('%H:%M:%S')}",
                            "Source": "Camera Simulation",
                            "Alert": event,
                            "Subject": subj_id,
                            "Severity": "HIGH" if conf >= 80 else "MEDIUM",
                            "Camera": cam_id.strip(),
                            "Zone": zone,
                            "Confidence": f"{conf}%",
                            "Human Review": "REQUIRED",
                            "Notes": note_txt,
                        }
                    )
                    refresh_cb()
                    st.session_state.cam_form_ver += 1
                    st.success(f"Camera alert event {auto_alert_id} saved!")
        st.dataframe(load_camera_alerts(), width="stretch", hide_index=True)


def render_reports(ctx: Dict[str, Any]) -> None:
    """Phase 8: Multi-Page Executive PDF Reporting + Preserved CSV Intelligence Exports."""
    cases_list = ctx["cases_list"]
    persons = ctx["persons"]
    network_results = ctx["network_results"]
    anomaly_results = ctx["anomaly_results"]
    large_transactions = ctx["large_transactions"]
    long_calls = ctx["long_calls"]
    frequent_persons = ctx["frequent_persons"]
    entities = ctx["entities"]
    G = ctx["G"]
    user = st.session_state.get("current_user", {"full_name": "Akash K.", "role": "Lead Investigator"})

    render_section_header("Executive PDF Intelligence Report Generator", "CASE · GRAPH · AI · EVIDENCE")
    case_choices = ["Platform Overview"] + [f"{c['case_id']} — {c['title']}" for c in cases_list]
    sel_case = st.selectbox("Select Report Scope / Case", case_choices)

    if st.button("Generate Multi-Page PDF Intelligence Report", type="primary", width="stretch"):
        with investigation_loader("Generating investigation report...", show_skeleton=True, skeleton_rows=4):
            if sel_case == "Platform Overview":
                case_info = {
                    "case_id": "CNAS-OVERVIEW",
                    "title": "Platform-Wide Criminal Network Intelligence Summary",
                    "status": "Active",
                    "priority": "High",
                    "subject_id": "All Tracked Subjects",
                    "description": (
                        f"Consolidated report covering {len(persons)} subjects, {G.number_of_nodes()} graph nodes, "
                        f"{G.number_of_edges()} links, and {len(anomaly_results)} ML scored profiles."
                    ),
                }
                linked_persons = persons.head(10).to_dict(orient="records") if not persons.empty else []
                notes = []
                ev_list = list_evidence_local()
            else:
                cid = sel_case.split(" — ")[0].strip()
                case_info = next((c for c in cases_list if c["case_id"] == cid), {"case_id": cid, "title": cid})
                det = get_case_details_local(cid)
                linked_ids = {l["subject_id"] for l in det["links"]}
                if case_info.get("subject_id"):
                    linked_ids.add(str(case_info["subject_id"]))
                if not persons.empty and linked_ids:
                    lp = persons[persons["person_id"].astype(str).isin(linked_ids)]
                    linked_persons = lp.to_dict(orient="records") if not lp.empty else persons.head(6).to_dict(orient="records")
                else:
                    linked_persons = persons.head(6).to_dict(orient="records") if not persons.empty else []
                notes = det["notes"]
                ev_list = [e for e in list_evidence_local() if e["case_id"] == cid]

            rel_timeline = extract_relationship_timeline(G)
            pdf_bytes = generate_intelligence_pdf(
                case_info=case_info,
                persons_list=linked_persons,
                relationships_df=rel_timeline,
                anomaly_df=anomaly_results,
                evidence_list=ev_list,
                graph=G,
                reviewer_name=user.get("full_name", "AK"),
                reviewer_role=user.get("role", "Lead Investigator"),
                model_version=MODEL_VERSION,
                notes_list=notes,
            )
            st.session_state["last_generated_pdf"] = pdf_bytes
            st.session_state["last_pdf_name"] = f"Criminal_Network_Analysis_Report_{case_info['case_id']}.pdf"
        st.success(f"Generated 3-page PDF Intelligence Report ({len(pdf_bytes):,} bytes).")

    if "last_generated_pdf" in st.session_state:
        st.download_button(
            "Download Official PDF Report",
            data=st.session_state["last_generated_pdf"],
            file_name=st.session_state.get("last_pdf_name", "Criminal_Network_Analysis_Report.pdf"),
            mime="application/pdf",
            width="stretch",
        )

    render_section_header("Structured Intelligence CSV Exports", "PROCESSED ANALYTICS DATASETS")
    report_dict = {
        "Network Priority Ringleaders": network_results,
        "AI Anomaly Analysis": anomaly_results,
        "Large Transactions Alert Log": large_transactions,
        "Long Phone Calls Log": long_calls,
        "Frequent Transactors Log": frequent_persons,
        "Extracted NLP Entities": entities,
    }
    rq = st.text_input("Filter CSV Reports", placeholder="e.g. Anomaly, Calls, Ringleaders")
    for name, df in report_dict.items():
        if rq.strip() and rq.strip().lower() not in name.lower():
            continue
        with st.expander(f"{name} ({len(df)} records)"):
            if not df.empty:
                st.dataframe(df, width="stretch", hide_index=True)
                st.download_button(
                    "Export CSV Report",
                    df.to_csv(index=False).encode("utf-8"),
                    f"{name.lower().replace(' ', '_')}.csv",
                    "text/csv",
                    key=f"dl_{name}",
                )
            else:
                st.caption("No records available in this report.")


def render_settings(ctx: Dict[str, Any]) -> None:
    """Phase 9: Security, RBAC, REST API Settings, Database Backup & Architecture."""
    api_request = ctx["api_request"]
    api_ok = ctx["api_ok"]
    theme_mode = ctx["theme_mode"]
    total_nodes = ctx["total_nodes"]
    total_relationships = ctx["total_relationships"]
    user = st.session_state.get("current_user", {"username": "ak", "role": "Lead Investigator"})
    actor = user.get("username", "ak")
    role = user.get("role", "Lead Investigator")

    s_left, s_right = st.columns(2, gap="large")
    with s_left:
        render_section_header("FastAPI REST Connection", "BACKEND INTEGRATION")
        with st.form("api_settings_form"):
            new_api_url = st.text_input("FastAPI REST Base URL", value=st.session_state.api_url)
            if st.form_submit_button("Save & Test Connection", width="stretch"):
                if new_api_url.strip():
                    st.session_state.api_url = new_api_url.strip()
                    ctx["refresh_cb"]()
                    st.rerun()

        health = api_request("GET", "/health", st.session_state.api_url)
        if api_ok(health):
            st.success("FastAPI REST backend is online and healthy!")
            st.json(health.json())
        else:
            st.info("FastAPI server offline — operating seamlessly via shared SQLite + local CSV/GraphML mode.")

        render_section_header("Database Backup & Recovery", "SQLITE SNAPSHOT")
        if st.button("Create Verified SQLite Backup Snapshot", width="stretch"):
            ok, msg, bpath = create_database_backup(actor=actor, role=role)
            if ok and bpath and bpath.exists():
                st.success(msg)
                st.session_state["last_db_backup"] = str(bpath)
            else:
                st.error(msg)
        if "last_db_backup" in st.session_state and Path(st.session_state["last_db_backup"]).exists():
            bp = Path(st.session_state["last_db_backup"])
            st.download_button(
                f"Download Backup ({bp.name})",
                bp.read_bytes(),
                file_name=bp.name,
                mime="application/octet-stream",
                width="stretch",
            )

    with s_right:
        render_section_header("RBAC Security & Workspace Controls", "ACCESS CONTROL")
        st.write(f"**Signed-in Operator:** `{user.get('full_name', actor)}` (`{role}`)")
        st.write(f"**Active Theme:** `{theme_mode.upper()}`")
        st.button(
            "Switch to Light Mode" if theme_mode == "dark" else "Switch to Dark Navy Mode",
            key="settings_theme_switch",
            on_click=toggle_theme,
            width="stretch",
        )
        st.write(f"**Graph Scope:** `{total_nodes}` nodes / `{total_relationships}` edges")

        st.markdown("**Registered RBAC Accounts (Demo Credentials)**")
        st.dataframe(pd.DataFrame(list_users()), width="stretch", hide_index=True)

        perm_rows = [
            {"Role": r, "Permissions": ", ".join(sorted(p))}
            for r, p in ROLE_PERMISSIONS.items()
        ]
        st.dataframe(pd.DataFrame(perm_rows), width="stretch", hide_index=True)

    render_section_header("System Audit Logs", "TRACEABLE OPERATIONS")
    audits = list_audit_logs_local(limit=40)
    if audits:
        st.dataframe(pd.DataFrame(audits), width="stretch", hide_index=True)
    else:
        st.caption("No audit records logged yet.")

    render_section_header("Platform Architecture", "END-TO-END PIPELINE")
    st.code(
        """
        [ Multi-Source Data: CSVs, GraphML, Uploaded Docs, Evidence Files ]
                                        │
        ┌───────────────────────────────┼───────────────────────────────┐
        ▼                               ▼                               ▼
        [ NLP Pipeline ]      [ NetworkX & PyVis ]         [ Isolation Forest + XAI ]
        (Human Verified)      (Doc vs Inferred Links)      (Evaluation & Human Review)
        └───────────────────────────────┼───────────────────────────────┘
                                        ▼
               [ FastAPI REST + SQLite DB (RBAC, Evidence, Audit) ]
                                        ▼
               [ Criminal Network Analysis System UI (Streamlit + Plotly) ]
        """,
        language="text",
    )
