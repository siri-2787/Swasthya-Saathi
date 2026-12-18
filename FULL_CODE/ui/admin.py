"""ADMIN PORTAL — Aggregated operations, Village Workforce Planning, and Protocol Review."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from auth.permissions import UserContext
from backend.api import SwasthyaSaathiAPI
from roles.role_services import (
    admin_assign_worker,
    admin_review_protocol,
    admin_rollback_protocol,
    get_admin_issues,
    get_admin_summary,
    get_village_workforce_analysis,
)
from ui.system_status import render_system_status


def render_admin_portal(api: SwasthyaSaathiAPI, ctx: UserContext, page: str) -> None:
    if page == "System Status":
        render_system_status(api)
        return
    if page == "Village Workforce Planning":
        _render_workforce_planning(api, ctx)
        return
    if page == "Protocol Review & Management":
        _render_protocol_management(api, ctx)
        return

    st.markdown(
        f"""
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">Block Operations &amp; Analytics Dashboard</div>
                <div class="ss-page-sub">{ctx.display_name} &middot; Aggregated Chandrapuri Block metrics (DEMO DATA &middot; no patient PII)</div>
            </div>
            <div>
                <span class="ss-badge ss-badge-teal">Reference Date: 26 Oct 2026</span>
                <span class="ss-badge ss-badge-done">ADMIN PORTAL · DEMO DATA</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    f1, f2, f3 = st.columns(3)
    with f1:
        villages = ["All Villages"] + sorted(api.reg_data.households["village"].unique().tolist())
        sel_vil = st.selectbox("Filter by Village", villages)
    with f2:
        ashas_df = api.reg_data.ashas
        asha_opts = ["All ASHAs"] + [f"{r['asha_id']} ({r['asha_name']})" for _, r in ashas_df.iterrows()]
        sel_asha_lbl = st.selectbox("Filter by ASHA Worker", asha_opts)
        sel_asha = "All ASHAs" if sel_asha_lbl == "All ASHAs" else sel_asha_lbl.split(" ")[0]
    with f3:
        st.text_input("Register Reference Date", value="2026-10-26 (Official Snapshot)", disabled=True)

    stats = get_admin_summary(api, ctx, village_filter=sel_vil, asha_filter=sel_asha)

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    for col, (lbl, val, color) in zip(
        (k1, k2, k3, k4, k5, k6),
        [
            ("Households", f"{stats['total_households']:,}", "#0F766E"),
            ("Members", f"{stats['total_members']:,}", "#0F766E"),
            ("ASHAs", str(stats["total_ashas"]), "#0F766E"),
            ("Total Visits Due", str(stats["total_visits"]), "#0369A1"),
            ("Completed", str(stats["completed_visits"]), "#15803D"),
            ("Pending", str(stats["pending_visits"]), "#B45309"),
        ],
    ):
        with col:
            st.markdown(
                f'<div class="ss-kpi-card" style="padding:0.75rem 0.85rem;">'
                f'<div class="ss-kpi-label">{lbl}</div>'
                f'<div class="ss-kpi-value" style="color:{color}; font-size:1.35rem;">{val}</div>'
                f"</div>",
                unsafe_allow_html=True,
            )

    p_col, q_col, dq_col = st.columns(3)
    with p_col:
        st.markdown(
            f"""
            <div class="ss-card">
                <div class="ss-card-title">Priority-Wise Visit Distribution</div>
                <p style="margin:0.2rem 0;"><span class="ss-badge ss-badge-p1">P1 High Priority</span> <strong>{stats['p1_count']}</strong></p>
                <p style="margin:0.2rem 0;"><span class="ss-badge ss-badge-p2">P2 Due / Overdue</span> <strong>{stats['p2_count']}</strong></p>
                <p style="margin:0.2rem 0;"><span class="ss-badge ss-badge-p3">P3 Upcoming</span> <strong>{stats['p3_count']}</strong></p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with q_col:
        qa = stats["query_activity"]
        st.markdown(
            f"""
            <div class="ss-card">
                <div class="ss-card-title">Assistant &amp; Escalation Activity (SQLite)</div>
                <p style="margin:0.2rem 0;">Total Logged Queries: <strong>{qa['total_queries']}</strong></p>
                <p style="margin:0.2rem 0;"><span class="ss-badge ss-badge-p1">Emergency Escalations</span> <strong>{qa['emergency_escalations']}</strong></p>
                <p style="margin:0.2rem 0;"><span class="ss-badge ss-badge-p2">Out-of-Scope Refusals</span> <strong>{qa['out_of_scope_refusals']}</strong></p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with dq_col:
        dq = stats["data_quality"]
        st.markdown(
            f"""
            <div class="ss-card">
                <div class="ss-card-title">Incomplete Register Indicators</div>
                <p style="margin:0.2rem 0;">HTN missing BP check date: <strong>{dq['htn_missing_bp_check_date']}</strong></p>
                <p style="margin:0.2rem 0;">Placeholder <code>0/0</code> BP readings: <strong>{dq['zero_bp_placeholder_readings']}</strong></p>
                <p style="margin:0.2rem 0;">Pregnant missing Hb / ANC BP: <strong>{dq['pregnant_missing_hb']}</strong> / <strong>{dq['pregnant_missing_anc_bp']}</strong></p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.subheader("Village-Wise Summary")
    v_df = stats["village_summary"]
    if len(v_df) > 0:
        ch_v, ch_p = st.columns(2)
        with ch_v:
            st.caption("Pending vs Completed Visits by Village")
            st.bar_chart(v_df.set_index("Village")[["Pending", "Completed", "P1 High Priority"]], height=230)
        with ch_p:
            st.caption("Visit Priority Distribution (Block / Filtered)")
            st.bar_chart(
                pd.DataFrame(
                    {"Visits": [stats["p1_count"], stats["p2_count"], stats["p3_count"]]},
                    index=["P1 High Priority", "P2 Due/Overdue", "P3 Upcoming"],
                ),
                height=230,
                color="#0F766E",
            )
    st.dataframe(v_df, use_container_width=True, hide_index=True)
    st.download_button(
        "Export Village Summary (CSV)",
        data=v_df.to_csv(index=False).encode("utf-8"),
        file_name="chandrapuri_village_summary.csv",
        mime="text/csv",
    )

    st.subheader("ASHA Worker Activity Summary")
    a_df = stats["asha_summary"]
    st.dataframe(a_df, use_container_width=True, hide_index=True)
    st.download_button(
        "Export ASHA Summary (CSV)",
        data=a_df.to_csv(index=False).encode("utf-8"),
        file_name="chandrapuri_asha_summary.csv",
        mime="text/csv",
    )

    # Admin Escalated / Unassigned Patient Issues Queue (de-identified summary)
    all_issues = get_admin_issues(api, ctx)
    admin_issues = [i for i in all_issues if i["routed_to_admin"] or i["is_urgent"]]
    if all_issues:
        cat_counts = pd.Series([i["category"] for i in all_issues]).value_counts()
        st.subheader("Patient Issue Distribution")
        st.bar_chart(cat_counts, height=200, color="#0284C7")
    if admin_issues:
        st.subheader("Escalated / Unassigned Patient Issues Queue")
        for iss in admin_issues[:10]:
            st.markdown(
                f'<div class="ss-card" style="padding:0.7rem 1rem;">'
                f'<strong>{html.escape(iss["issue_id"])}</strong> &middot; {html.escape(iss["village"])} &middot; {html.escape(iss["category"])} &middot; Status: <code>{html.escape(iss["status"])}</code><br/>'
                f'<span class="ss-meta-line">{html.escape(iss["description"])}</span></div>',
                unsafe_allow_html=True,
            )


def _render_workforce_planning(api: SwasthyaSaathiAPI, ctx: UserContext) -> None:
    st.markdown(
        f"""
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">Village Workforce Planning &amp; Allocation</div>
                <div class="ss-page-sub">Identify understaffed villages, review capacity recommendations, and manage ASHA assignments (DEMO DATA)</div>
            </div>
            <div>
                <span class="ss-badge ss-badge-teal">SQLite Persisted</span>
                <span class="ss-badge ss-badge-done">ADMIN PORTAL</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("Configurable Workforce Capacity Assumptions", expanded=False):
        c1, c2, c3 = st.columns(3)
        max_pend = c1.slider("Max Pending Visits / ASHA", min_value=20, max_value=120, value=45, step=5)
        max_weight = c2.slider("Max Weighted Priority Load / ASHA (P1=2, P2=1, P3=0.5)", min_value=25, max_value=150, value=60, step=5)
        max_hh = c3.slider("Max Households / ASHA", min_value=40, max_value=200, value=100, step=10)

    f1, f2, f3 = st.columns(3)
    all_villages = sorted(api.reg_data.households["village"].unique().tolist())
    ashas_df = api.reg_data.ashas
    with f1:
        sel_vil = st.selectbox("Filter Village", ["All Villages"] + all_villages, key="wf_vil")
    with f2:
        asha_opts = ["All ASHAs"] + [f"{r['asha_id']} ({r['asha_name']})" for _, r in ashas_df.iterrows()]
        sel_asha_lbl = st.selectbox("Filter ASHA Worker", asha_opts, key="wf_asha")
        sel_asha = "All ASHAs" if sel_asha_lbl == "All ASHAs" else sel_asha_lbl.split(" ")[0]
    with f3:
        prio_lbl = st.selectbox("Filter Visit Priority", ["All Priorities", "1 - P1 High Priority", "2 - P2 Due", "3 - Upcoming"], key="wf_prio")
        sel_prio = None if prio_lbl == "All Priorities" else int(prio_lbl.split(" ")[0])

    wf_df = get_village_workforce_analysis(
        api,
        ctx,
        max_pending_per_asha=max_pend,
        max_weighted_load_per_asha=float(max_weight),
        max_households_per_asha=max_hh,
        village_filter=sel_vil,
        asha_filter=sel_asha,
        priority_filter=sel_prio,
    )

    if len(wf_df) == 0:
        st.info("No villages match the selected filters.")
        return

    understaffed = wf_df[wf_df["Status"] == "Understaffed"]
    if len(understaffed) > 0:
        st.markdown("### Understaffed Villages & Allocation Recommendations")
        for _, r in understaffed.iterrows():
            st.markdown(
                f"""
                <div class="ss-card" style="border-left:5px solid #D97706;">
                    <span class="ss-badge ss-badge-p2">UNDERSTAFFED</span>
                    <span class="ss-badge ss-badge-p1">P1 Pending: {r['P1 Pending']}</span>
                    <strong>{r['Village']}</strong> &mdash;
                    Pending visits: <strong>{r['Pending Visits']}</strong> (Weighted: {r['Weighted Load']}) &middot;
                    Assigned workers: <strong>{r['Assigned ASHAs']}</strong> ({r['ASHA IDs']})<br/>
                    <strong>Recommendation:</strong> {r['Recommendation']}<br/>
                    <span class="ss-meta-line">Reason: {r['Reason']}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        st.success("All filtered villages are within configured per-ASHA capacity norms.")

    st.subheader("Village-Wise Workload Comparison")
    st.bar_chart(wf_df.set_index("Village")[["Pending Visits", "Weighted Load", "P1 Pending"]], height=230)
    st.dataframe(wf_df, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Admin Worker Assignment & Reassignment (Persisted in SQLite)")
    a_col, b_col = st.columns(2)
    with a_col:
        with st.form("admin_assign_form"):
            target_vil = st.selectbox("Select Village", all_villages, key="assign_vil")
            worker_choices = [f"{r['asha_id']} — {r['asha_name']}" for _, r in ashas_df.iterrows()]
            chosen_worker = st.selectbox("Select ASHA Worker", worker_choices, key="assign_worker")
            mode = st.radio(
                "Allocation Action",
                ["Assign Additional Village (Keep Existing)", "Reassign Worker (Move From Previous Villages)"],
                key="assign_mode",
            )
            notes = st.text_input("Allocation Note (optional)", placeholder="e.g., High P1 workload support")
            submit_assign = st.form_submit_button("Save Worker Allocation", type="primary", use_container_width=True)

        if submit_assign:
            aid = chosen_worker.split(" — ")[0].strip()
            reassign = mode.startswith("Reassign")
            ok, msg = admin_assign_worker(
                api,
                ctx,
                asha_id=aid,
                target_village=target_vil,
                reassign_from_existing=reassign,
                notes=notes,
            )
            if ok:
                st.success(f"Saved: {msg}")
                st.rerun()
            else:
                st.error(msg)

    with b_col:
        st.markdown("**Current Village-Worker Assignments**")
        cur_assign = api.storage.get_village_assignments()
        st.dataframe(cur_assign, use_container_width=True, hide_index=True)

    st.subheader("Allocation History Log")
    hist = api.storage.get_allocation_history(limit=25)
    if not hist:
        st.info("No manual worker reassignments recorded yet. Initial assignments were seeded from data/ashas.csv.")
    else:
        st.dataframe(hist, use_container_width=True, hide_index=True)


def _render_protocol_management(api: SwasthyaSaathiAPI, ctx: UserContext) -> None:
    st.markdown(
        """
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">Protocol Review &amp; Knowledge Base Management</div>
                <div class="ss-page-sub">Review ASHA protocol submissions, manage versions, and update the local BM25 index</div>
            </div>
            <div><span class="ss-badge ss-badge-p2">CLINICAL VERIFICATION NOTICE</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="ss-refusal-panel">'
        "<strong>Clinical Safety Notice:</strong> Admin approval in this hackathon demo workflow publishes the approved "
        "community extension into the local index flagged as <em>Requires Formal Clinical Verification</em>. "
        "It is NOT equivalent to formal medical validation by a qualified clinician/MoHFW authority."
        "</div>",
        unsafe_allow_html=True,
    )

    pending = api.storage.list_protocol_submissions(status="Pending Review")
    active_custom = api.storage.list_active_approved_protocols()
    rev_all = api.storage.list_protocol_submissions()
    m1, m2, m3 = st.columns(3)
    m1.metric("Pending Admin Review", len(pending))
    m2.metric("Approved Custom Extensions", len(active_custom))
    m3.metric("Official Base Sections", len(api.store.base_sections), help=f"{len(rev_all)} total proposal(s) logged")

    st.subheader(f"Pending Protocol Submissions ({len(pending)})")
    if not pending:
        st.info("No pending protocol submissions awaiting review.")
    else:
        for sub in pending:
            with st.expander(f"{sub['submission_id']} · {sub['title']} ({sub['category']}) — by {sub['submitted_by']}", expanded=True):
                st.write(f"**Source / Reference:** {sub['source_reference']}")
                st.write(f"**Submission Reason:** {sub['submission_reason']}")
                st.write(f"**Village / Context:** {sub['village_context'] or 'General'}")
                st.markdown("**Proposed Content:**")
                st.code(sub["content"], language="markdown")
                if sub["attachment_text"]:
                    st.caption(f"Attachment: {sub['attachment_name']}")
                    st.text(sub["attachment_text"][:500])

                if sub["target_protocol_id"]:
                    cur_sec = api.store.get(sub["target_protocol_id"])
                    if cur_sec is not None:
                        st.markdown("**Comparison with Current Active Version:**")
                        st.info(cur_sec.content)

                with st.form(f"rev_form_{sub['submission_id']}"):
                    comments = st.text_input("Admin Review Comments (required for Reject / Revision)")
                    c1, c2, c3 = st.columns(3)
                    app_btn = c1.form_submit_button("Approve & Index", type="primary", use_container_width=True)
                    rev_btn = c2.form_submit_button("Request Revision", use_container_width=True)
                    rej_btn = c3.form_submit_button("Reject", use_container_width=True)

                if app_btn:
                    ok, msg, pid = admin_review_protocol(api, ctx, sub["submission_id"], "Approved", comments or "Approved for demo KB")
                    if ok:
                        st.success(f"{msg} Active ID: `{pid}` (BM25 index updated).")
                        st.rerun()
                    else:
                        st.error(msg)
                elif rev_btn:
                    ok, msg, _ = admin_review_protocol(api, ctx, sub["submission_id"], "Revision Required", comments)
                    if ok:
                        st.warning(msg)
                        st.rerun()
                    else:
                        st.error(msg)
                elif rej_btn:
                    ok, msg, _ = admin_review_protocol(api, ctx, sub["submission_id"], "Rejected", comments)
                    if ok:
                        st.info(msg)
                        st.rerun()
                    else:
                        st.error(msg)

    st.divider()
    st.subheader(f"Active Approved Custom Protocols ({len(api.store.custom_sections)}) & Official Base ({len(api.store.base_sections)} sections)")
    if not active_custom:
        st.caption("No custom community protocols approved yet. Base 107 official protocol sections remain active.")
    else:
        for p in active_custom:
            with st.expander(f"{p['protocol_id']} (v{p['current_version']}) — {p['title']} [Clinical Verification Flagged]"):
                st.write(f"**Author:** `{p['author_id']}` | **Approved By:** `{p['approved_by']}` at {p['approved_at'][:19]}Z")
                st.write(f"**Source:** {p['source_reference']}")
                st.markdown(p["content"])
                vers = api.storage.get_protocol_versions(p["protocol_id"])
                if len(vers) > 1:
                    ver_nums = [v["version_number"] for v in vers if v["version_number"] != p["current_version"]]
                    sel_v = st.selectbox(f"Rollback {p['protocol_id']} to version", ver_nums, key=f"rb_{p['protocol_id']}")
                    if st.button(f"Rollback {p['protocol_id']} to v{sel_v}", key=f"rb_btn_{p['protocol_id']}"):
                        ok, msg = admin_rollback_protocol(api, ctx, p["protocol_id"], int(sel_v), "Admin rollback")
                        if ok:
                            st.success(msg)
                            st.rerun()

    st.subheader("Submission & Review Audit History")
    r_hist = api.storage.get_protocol_review_history(limit=30)
    if r_hist:
        st.dataframe(r_hist, use_container_width=True, hide_index=True)
    else:
        st.caption("No protocol review events recorded yet.")
