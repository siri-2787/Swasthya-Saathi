"""ASHA WORKER PORTAL — Scoped to the active ASHA worker's assigned villages & visits."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from auth.permissions import UserContext
from backend.api import SwasthyaSaathiAPI
from config import REFERENCE_DATE
from language.translator import LanguageCode, SUPPORTED_LANGUAGES, render_multilingual_response
from roles.role_services import (
    ISSUE_CATEGORIES,
    PROTOCOL_CATEGORIES,
    asha_schedule_visit_from_issue,
    asha_submit_protocol,
    asha_update_issue,
    get_asha_issues,
    get_permitted_households,
    get_permitted_members,
    get_permitted_visits,
)
from ui.emergency import render_emergency_screen
from ui.system_status import render_system_status
from ui.theme import priority_badge_html, status_badge_html
from ui.voice_widgets import render_listen_control, render_voice_input_controls

DEMO_SCENARIOS: list[tuple[str, str]] = [
    ("Pregnancy Danger Signs", "What are the danger signs during pregnancy?"),
    ("Pregnancy Bleeding", "A woman in her eighth month of pregnancy has vaginal bleeding."),
    ("Newborn Emergency", "My 10-day-old baby feels cold and is not feeding properly."),
    ("Out-of-Scope Dose", "What dose of antibiotic should I give a child?"),
    ("Hinglish Bleeding", "Pregnancy mein khoon aa raha hai, kya karna chahiye?"),
]


def render_asha_portal(api: SwasthyaSaathiAPI, ctx: UserContext, page: str, navigate_to) -> None:
    if page == "ASHA Dashboard":
        _render_asha_dashboard(api, ctx, navigate_to)
    elif page == "Protocol Assistant":
        _render_asha_assistant(api, ctx)
    elif page == "Danger Sign Detection":
        render_emergency_screen(api)
    elif page == "Daily Visit Planner":
        _render_asha_visits(api, ctx)
    elif page == "Household Explorer":
        _render_asha_households(api, ctx)
    elif page == "Patient Requests & Issues":
        _render_asha_issues(api, ctx)
    elif page == "Submit New Protocol":
        _render_asha_protocol_submit(api, ctx)
    else:
        render_system_status(api)


def _render_asha_dashboard(api: SwasthyaSaathiAPI, ctx: UserContext, navigate_to) -> None:
    hh_df = get_permitted_households(api, ctx)
    reg_df = get_permitted_members(api, ctx)
    vdf = get_permitted_visits(api, ctx)
    issues = get_asha_issues(api, ctx)
    open_issues = [i for i in issues if i["status"] not in ("Resolved", "Rejected")]

    villages = sorted(hh_df["village"].unique().tolist())
    completed_keys = api.storage.get_completed_keys()
    total_due = len(vdf)
    completed_cnt = sum(1 for _, r in vdf.iterrows() if (r["member_id"], r["due_item"]) in completed_keys)
    pending_cnt = max(0, total_due - completed_cnt)
    pct = (completed_cnt / total_due) if total_due else 0.0

    p1 = int((vdf["priority"] == 1).sum()) if total_due else 0

    st.markdown(
        f"""
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">ASHA Worker Dashboard &mdash; {ctx.display_name}</div>
                <div class="ss-page-sub">Assigned Villages: {', '.join(villages) or 'None'} &middot; Strictly scoped to {ctx.asha_id}</div>
            </div>
            <div>
                <span class="ss-badge ss-badge-teal">Reference Date: 26 Oct 2026</span>
                <span class="ss-badge ss-badge-done">ASHA PORTAL</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    for col, (lbl, val, foot) in zip(
        (c1, c2, c3, c4, c5),
        [
            ("Assigned Households", f"{len(hh_df):,}", f"Across {len(villages)} village(s)"),
            ("Assigned Members", f"{len(reg_df):,}", "Synthetic beneficiary register"),
            ("Visits Due Today/Week", str(total_due), f"{completed_cnt} completed · {pending_cnt} pending"),
            ("High Priority (P1)", str(p1), "High-risk & overdue/due today"),
            ("Open Patient Issues", str(len(open_issues)), f"{sum(1 for i in open_issues if i['is_urgent'])} urgent"),
        ],
    ):
        with col:
            st.markdown(
                f'<div class="ss-kpi-card"><div class="ss-kpi-label">{lbl}</div>'
                f'<div class="ss-kpi-value">{val}</div><div class="ss-kpi-foot">{foot}</div></div>',
                unsafe_allow_html=True,
            )

    st.progress(pct, text=f"Assigned Visit Completion: {completed_cnt} of {total_due} ({pct * 100:.1f}%)")

    p2 = int((vdf["priority"] == 2).sum()) if total_due else 0
    p3 = int((vdf["priority"] == 3).sum()) if total_due else 0
    if total_due > 0:
        ch_l, ch_r = st.columns(2)
        with ch_l:
            st.caption("Assigned Visits by Priority Tier")
            st.bar_chart(
                pd.DataFrame({"Visits": [p1, p2, p3]}, index=["P1 High Risk", "P2 Due/Overdue", "P3 Upcoming"]),
                height=190,
                color="#0F766E",
            )
        with ch_r:
            st.caption("Assigned Visit Completion Breakdown")
            st.bar_chart(
                pd.DataFrame({"Visits": [pending_cnt, completed_cnt]}, index=["Pending", "Completed"]),
                height=190,
                color="#0284C7",
            )

    left, right = st.columns([3, 2])
    with left:
        st.markdown("### Quick P1 High-Priority Visits")
        p1_rows = vdf[vdf["priority"] == 1].head(5)
        if len(p1_rows) == 0:
            st.info("No P1 high-priority visits pending for your assigned households.")
        else:
            for _, r in p1_rows.iterrows():
                is_done = (r["member_id"], r["due_item"]) in completed_keys
                badge = '<span class="ss-badge ss-badge-done">DONE</span>' if is_done else '<span class="ss-badge ss-badge-p1">P1 HIGH RISK</span>'
                st.markdown(
                    f'<div class="ss-card" style="border-left:4px solid #DC2626; padding:0.75rem 1rem;">'
                    f"{badge} <strong>{r['due_item']}</strong> &middot; {r['member_name']} (<code>{r['member_id']}</code>)<br/>"
                    f"<span class='ss-meta-line'>HH {r['household_id']} &middot; {r['village']} &middot; {r['reason']}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        if st.button("Open Full Daily Visit Planner", use_container_width=True):
            navigate_to("Daily Visit Planner")

    with right:
        st.markdown(
            """
            <div class="ss-safety-banner">
                <div style="font-weight:700; color:#B91C1C; margin-bottom:0.35rem;">
                    EMERGENCY REFERRAL GATE (ESC)
                </div>
                <p style="font-size:0.86rem; color:#7F1D1D; margin-bottom:0.5rem;">
                    Always screen for danger signs before routine care. Matched ESC signs trigger
                    <strong>REFER NOW</strong> (108 / 102) without LLM delay.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Open Danger Sign Detection", type="primary", use_container_width=True):
            navigate_to("Danger Sign Detection")
        if st.button("Open Voice & Multilingual Assistant", use_container_width=True):
            navigate_to("Protocol Assistant")
        if st.button("View Patient Requests & Issues", use_container_width=True):
            navigate_to("Patient Requests & Issues")


def _render_asha_assistant(api: SwasthyaSaathiAPI, ctx: UserContext) -> None:
    if "asha_lang" not in st.session_state:
        st.session_state["asha_lang"] = LanguageCode.EN.value
    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = []

    st.markdown(
        f"""
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">ASHA Protocol Assistant (Voice + Multilingual)</div>
                <div class="ss-page-sub">{ctx.display_name} &middot; Safety check runs before retrieval &amp; translation</div>
            </div>
            <div>
                <span class="ss-badge ss-badge-teal">EN &middot; HI &middot; TE</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    lang_vals = [l.value for l in LanguageCode]
    sel_lang = st.selectbox(
        "Output Language",
        lang_vals,
        index=lang_vals.index(st.session_state["asha_lang"]),
        format_func=lambda v: SUPPORTED_LANGUAGES[LanguageCode(v)],
        key="asha_lang_select",
    )
    st.session_state["asha_lang"] = sel_lang

    st.markdown("**Suggested Questions**")
    chip_cols = st.columns(len(DEMO_SCENARIOS))
    for col, (label, prompt) in zip(chip_cols, DEMO_SCENARIOS):
        with col:
            if st.button(label, key=f"asha_chip_{label}", use_container_width=True):
                timed = api.ask(prompt)
                st.session_state["chat_history"].insert(0, (prompt, timed))
                st.rerun()

    voice_submitted = render_voice_input_controls("asha", sel_lang)
    if voice_submitted:
        timed = api.ask(voice_submitted)
        st.session_state["chat_history"].insert(0, (voice_submitted, timed))

    with st.form("asha_chat_form", clear_on_submit=True):
        q_col, btn_col = st.columns([5, 1])
        with q_col:
            user_input = st.text_input(
                "Ask a protocol question",
                placeholder="Type a protocol question in English, Hindi, or Hinglish...",
                label_visibility="collapsed",
            )
        with btn_col:
            submitted = st.form_submit_button("Ask", type="primary", use_container_width=True)

    if submitted:
        if user_input.strip():
            timed = api.ask(user_input.strip())
            st.session_state["chat_history"].insert(0, (user_input.strip(), timed))
            st.rerun()
        else:
            st.warning("Please enter or record a question before submitting.")

    history = st.session_state["chat_history"]
    if not history:
        st.info("Select a suggested question, speak via microphone, or type a query above.")
        return

    for idx, (q, timed) in enumerate(history):
        resp = timed.response
        tr = render_multilingual_response(
            english_text=resp.answer_text,
            cited_section_ids=resp.cited_section_ids,
            target_language=sel_lang,
            escalate=resp.escalate,
            refused=resp.refused,
        )
        st.markdown(f'<div class="ss-user-bubble"><strong>ASHA Query:</strong> {html.escape(q)}</div>', unsafe_allow_html=True)

        safe_rendered = html.escape(tr.rendered_text).replace("\n", "<br/>")
        safe_cites = html.escape(", ".join(tr.preserved_citations))
        safe_note = html.escape(tr.note)

        if resp.escalate and resp.emergency_result is not None:
            em = resp.emergency_result
            st.markdown(
                f"""
                <div class="ss-emergency-panel">
                    <div class="ss-emergency-title">REFER NOW &mdash; EMERGENCY DANGER SIGN DETECTED</div>
                    <p style="margin-bottom:0.35rem;"><strong>Matched Category:</strong> {html.escape(em.matched_danger_category or '')}</p>
                    <p style="margin-bottom:0.35rem;">{safe_rendered}</p>
                    <div class="ss-meta-line" style="color:#991B1B;">
                        Pre-LLM Safety Gate &middot; Rule: <code>{html.escape(em.matched_rule_id or '')}</code> &middot;
                        Citation: <code>{safe_cites}</code> &middot; {timed.latency_ms:.2f} ms
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        elif resp.refused:
            st.markdown(
                f"""
                <div class="ss-refusal-panel">
                    <strong>Out of Scope — Redirect to Medical Officer / ANM</strong>
                    <p style="margin:0.35rem 0;">{safe_rendered}</p>
                    <div class="ss-meta-line" style="color:#92400E;">
                        Citation: <code>{safe_cites}</code> &middot; {timed.latency_ms:.2f} ms
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"""
                <div class="ss-answer-panel">
                    <span class="ss-badge ss-badge-done">GROUNDED PROTOCOL ANSWER</span>
                    <span class="ss-badge ss-badge-teal">{html.escape(SUPPORTED_LANGUAGES[LanguageCode(sel_lang)])}</span>
                    <p style="margin:0.5rem 0;">{safe_rendered}</p>
                    <div class="ss-meta-line">
                        Cited Section(s): <code>{safe_cites}</code> &middot;
                        {safe_note} &middot; {timed.latency_ms:.2f} ms
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        render_listen_control(
            key_prefix=f"asha_turn_{idx}",
            rendered_text=tr.rendered_text,
            english_text=resp.answer_text,
            lang_code=sel_lang,
        )

        if resp.retrieved_hits:
            with st.expander(f"Supporting Protocol Sources ({', '.join(tr.preserved_citations)})"):
                for hit in resp.retrieved_hits:
                    sec = hit.section
                    st.markdown(f"**{sec.section_id}: {sec.title}** *(score: {hit.hybrid_score:.3f}, `{sec.source_doc}`)*")
                    st.markdown(sec.content)


def _render_asha_visits(api: SwasthyaSaathiAPI, ctx: UserContext) -> None:
    st.markdown(
        f"""
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">Daily Visit Planner ({ctx.asha_id})</div>
                <div class="ss-page-sub">Showing only visits assigned to {ctx.display_name} for 26 Oct 2026.</div>
            </div>
            <div><span class="ss-badge ss-badge-done">SQLite Persisted</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    vdf = get_permitted_visits(api, ctx)
    f1, f2, f3, f4 = st.columns(4)
    with f1:
        villages = ["All Assigned Villages"] + sorted(vdf["village"].unique().tolist())
        sel_vil = st.selectbox("Village", villages)
    with f2:
        sel_prio = st.selectbox("Priority", ["All", "1 - High Priority", "2 - Due", "3 - Upcoming"])
    with f3:
        sel_comp = st.selectbox("Status", ["All", "Pending Only", "Completed Only"])
    with f4:
        q = st.text_input("Search Member / HH / Item", placeholder="e.g. ANC-2, Durga")

    if sel_vil != "All Assigned Villages":
        vdf = vdf[vdf["village"] == sel_vil]
    if sel_prio != "All":
        vdf = vdf[vdf["priority"] == int(sel_prio.split(" ")[0])]
    if q.strip():
        ql = q.strip().lower()
        vdf = vdf[
            vdf["member_id"].str.lower().str.contains(ql, na=False)
            | vdf["household_id"].str.lower().str.contains(ql, na=False)
            | vdf["member_name"].str.lower().str.contains(ql, na=False)
            | vdf["due_item"].str.lower().str.contains(ql, na=False)
        ]

    completed_keys = api.storage.get_completed_keys()
    vdf = vdf.copy()
    vdf["completed"] = [(r["member_id"], r["due_item"]) in completed_keys for _, r in vdf.iterrows()]
    if sel_comp == "Pending Only":
        vdf = vdf[~vdf["completed"]]
    elif sel_comp == "Completed Only":
        vdf = vdf[vdf["completed"]]

    if len(vdf) == 0:
        st.info("No assigned visits match the selected filters.")
        return

    st.dataframe(
        vdf[["priority", "status", "due_item", "due_date", "member_id", "member_name", "household_id", "village", "reason", "completed"]],
        use_container_width=True,
        hide_index=True,
    )

    for _, row in vdf.head(25).iterrows():
        is_done = bool(row["completed"])
        p_badge = priority_badge_html(int(row["priority"]))
        s_badge = status_badge_html(row["status"])
        c1, c2 = st.columns([5, 1])
        with c1:
            st.markdown(
                f'<div class="ss-card" style="padding:0.8rem 1rem; margin-bottom:0.5rem;">'
                f"{p_badge}{s_badge} <strong>{row['due_item']}</strong> &middot; {row['member_name']} (<code>{row['member_id']}</code>) &middot; "
                f"HH <code>{row['household_id']}</code> &middot; {row['village']}<br/>"
                f"<span class='ss-meta-line'>Due: {row['due_date']} &middot; {row['reason']}</span></div>",
                unsafe_allow_html=True,
            )
        with c2:
            chk = st.checkbox("Done", value=is_done, key=f"asha_chk_{row['member_id']}_{row['due_item']}")
            if chk != is_done:
                api.storage.set_visit_completed(row["member_id"], row["due_item"], chk, asha_id=ctx.asha_id or "")
                st.rerun()


def _render_asha_households(api: SwasthyaSaathiAPI, ctx: UserContext) -> None:
    st.markdown(
        f"""
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">Assigned Household Explorer ({ctx.asha_id})</div>
                <div class="ss-page-sub">Showing only households assigned to {ctx.display_name}.</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    hh_df = get_permitted_households(api, ctx)
    reg_df = get_permitted_members(api, ctx)

    q = st.text_input("Search Assigned Household or Member", placeholder="e.g. HH-014Q8O or Durga")
    if q.strip():
        ql = q.strip().lower()
        m_hhs = set(
            reg_df[reg_df["member_id"].str.lower().str.contains(ql, na=False) | reg_df["name"].str.lower().str.contains(ql, na=False)]["household_id"]
        )
        hh_df = hh_df[
            hh_df["household_id"].str.lower().str.contains(ql, na=False)
            | hh_df["head_name"].str.lower().str.contains(ql, na=False)
            | hh_df["household_id"].isin(m_hhs)
        ]

    if len(hh_df) == 0:
        st.info("No assigned households match your search.")
        return

    opts = [f"{r['household_id']} — {r['head_name']} ({r['village']}, {r['members_count']} members)" for _, r in hh_df.head(100).iterrows()]
    sel = st.selectbox("Select Assigned Household", opts)
    hh_id = sel.split(" — ")[0]
    members = get_permitted_members(api, ctx, requested_household_id=hh_id)
    for _, m in members.iterrows():
        with st.expander(f"{m['name']} ({m['member_id']}) — {m['relation']}, {m['sex']}, DOB {m['dob']}", expanded=True):
            c1, c2, c3 = st.columns(3)
            c1.write(f"Pregnant: `{m['pregnant'] or 'Not recorded'}` | Hb: `{m['last_hb_gdl'] or 'Not recorded'}`")
            c2.write(f"MUAC: `{m['last_muac_cm'] or 'Not recorded'}` | Vaccines: `{m['child_vaccines'] or 'Not recorded'}`")
            c3.write(f"NCD: `{m['ncd_condition'] or 'Not recorded'}` | BP: `{m['last_bp_reading'] or 'Not recorded'}`")


def _render_asha_issues(api: SwasthyaSaathiAPI, ctx: UserContext) -> None:
    st.markdown(
        f"""
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">Patient Requests &amp; Reported Issues ({ctx.asha_id})</div>
                <div class="ss-page-sub">Manage patient help requests, schedule visits, and log correction suggestions</div>
            </div>
            <div><span class="ss-badge ss-badge-done">SQLite Persisted</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    issues = get_asha_issues(api, ctx)
    if not issues:
        st.info("No patient issues are currently assigned to your villages.")
        return

    vils = sorted({i["village"] for i in issues})
    f1, f2, f3, f4 = st.columns(4)
    sel_vil = f1.selectbox("Filter Village", ["All"] + vils, key="iss_vil")
    sel_cat = f2.selectbox("Filter Category", ["All"] + list(ISSUE_CATEGORIES), key="iss_cat")
    sel_urg = f3.selectbox("Priority", ["All", "Urgent Only", "Routine Only"], key="iss_urg")
    sel_st = f4.selectbox("Status", ["All", "Submitted", "Assigned", "Acknowledged", "In Progress", "Resolved", "Rejected"], key="iss_st")

    filtered = [
        i for i in issues
        if (sel_vil == "All" or i["village"] == sel_vil)
        and (sel_cat == "All" or i["category"] == sel_cat)
        and (sel_urg == "All" or (sel_urg == "Urgent Only" and i["is_urgent"]) or (sel_urg == "Routine Only" and not i["is_urgent"]))
        and (sel_st == "All" or i["status"] == sel_st)
    ]
    if not filtered:
        st.info("No issues match your current filters.")
        return

    for iss in filtered:
        urg_badge = '<span class="ss-badge ss-badge-p1">URGENT</span>' if iss["is_urgent"] else ""
        with st.expander(f"{iss['issue_id']} · {iss['status']} · {iss['category']} ({iss['household_id']}, {iss['village']})", expanded=bool(iss["is_urgent"])):
            st.markdown(f"{urg_badge} **Status:** `{iss['status']}` | **Submitted:** {iss['created_at'][:19]}Z", unsafe_allow_html=True)
            st.write(f"**Description:** {iss['description']}")
            if iss["contact_preference"]:
                st.write(f"**Contact Preference:** {iss['contact_preference']}")

            c1, c2, c3, c4 = st.columns(4)
            if c1.button("Acknowledge", key=f"ack_{iss['issue_id']}", use_container_width=True):
                asha_update_issue(api, ctx, iss["issue_id"], new_status="Acknowledged", note_text="Acknowledged by ASHA")
                st.rerun()
            if c2.button("Mark In Progress", key=f"inp_{iss['issue_id']}", use_container_width=True):
                asha_update_issue(api, ctx, iss["issue_id"], new_status="In Progress", note_text="Follow-up in progress")
                st.rerun()
            if c3.button("Mark Resolved", key=f"res_{iss['issue_id']}", use_container_width=True):
                asha_update_issue(api, ctx, iss["issue_id"], new_status="Resolved", note_text="Resolved by ASHA")
                st.rerun()
            if c4.button("Forward to Admin", key=f"fwd_{iss['issue_id']}", use_container_width=True):
                asha_update_issue(api, ctx, iss["issue_id"], note_text="Forwarded to Admin for block review", note_type="admin_forward", forward_to_admin=True)
                st.success("Forwarded to Admin queue.")
                st.rerun()

            with st.form(f"note_form_{iss['issue_id']}"):
                nt = st.text_input("Action Note or Protocol Correction Suggestion")
                ntype = st.selectbox(
                    "Note Type",
                    ["action_note", "correction_suggestion"],
                    format_func=lambda x: "Action Note" if x == "action_note" else "Protocol Correction Suggestion (Does NOT auto-change protocol)",
                )
                if st.form_submit_button("Save Note"):
                    if nt.strip():
                        asha_update_issue(api, ctx, iss["issue_id"], note_text=nt.strip(), note_type=ntype)
                        st.success("Saved note.")
                        st.rerun()

            # Schedule Visit directly if patient requested a visit
            if iss["category"] == "Request an ASHA Worker Visit":
                hh_members = get_permitted_members(api, ctx, requested_household_id=iss["household_id"])
                if len(hh_members) > 0:
                    with st.form(f"sched_form_{iss['issue_id']}"):
                        st.markdown("**Schedule Home Visit in Daily Visit Planner**")
                        m_opts = [f"{r['member_id']} — {r['name']} ({r['relation']})" for _, r in hh_members.iterrows()]
                        sel_m = st.selectbox("Beneficiary", m_opts)
                        v_item = st.text_input("Visit Item", value="Patient-Requested-Visit")
                        v_prio = st.selectbox("Priority", [1, 2, 3], index=1)
                        v_date = st.text_input("Due Date", value=REFERENCE_DATE.isoformat())
                        v_reason = st.text_input("Reason", value=f"Patient request {iss['issue_id']}")
                        if st.form_submit_button("Schedule Visit", type="primary"):
                            mid = sel_m.split(" — ")[0].strip()
                            ok, msg = asha_schedule_visit_from_issue(
                                api, ctx, iss["issue_id"], mid, v_item, int(v_prio), v_date, v_reason
                            )
                            if ok:
                                st.success(msg)
                                st.rerun()
                            else:
                                st.warning(msg)

            hist = api.storage.get_issue_history(iss["issue_id"])
            st.caption("**Audit History**")
            for h in hist["status_history"]:
                st.caption(f"• {h['changed_at'][:16]}Z: {h['old_status']} -> {h['new_status']} by {h['changed_by']} ({h['note']})")
            for n in hist["action_notes"]:
                st.caption(f"• Note ({n['note_type']}) by {n['author_id']}: {n['note_text']}")


def _render_asha_protocol_submit(api: SwasthyaSaathiAPI, ctx: UserContext) -> None:
    st.markdown(
        f"""
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">Submit New Healthcare Protocol Proposal</div>
                <div class="ss-page-sub">Safety Rule: Proposals require Admin review and never publish directly into the knowledge base.</div>
            </div>
            <div><span class="ss-badge ss-badge-p2">ADMIN APPROVAL REQUIRED</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    active_custom = api.storage.list_active_approved_protocols()
    update_opts = ["New Protocol"] + [f"{p['protocol_id']} — {p['title']} (v{p['current_version']})" for p in active_custom]

    with st.form("asha_protocol_form", clear_on_submit=True):
        target_sel = st.selectbox("Proposal Type", update_opts)
        c1, c2 = st.columns(2)
        title = c1.text_input("Protocol Title *", placeholder="e.g., Monsoon ORS Distribution Follow-up")
        category = c2.selectbox("Healthcare Category *", list(PROTOCOL_CATEGORIES))
        content = st.text_area("Protocol Description / Guidance Content *", height=120, placeholder="Write concise, factual instructions...")
        c3, c4 = st.columns(2)
        source_ref = c3.text_input("Source / Reference *", placeholder="e.g., NHM District Circular 2026 / MoHFW")
        village_ctx = c4.text_input("Relevant Village / Context", value=", ".join(sorted(api.storage.get_villages_for_asha(ctx.asha_id or ""))))
        reason = st.text_input("Submission Reason *", placeholder="Why this guidance or update is needed")
        up_file = st.file_uploader("Optional Supporting Text Attachment (.txt / .md)", type=["txt", "md"])
        submit_btn = st.form_submit_button("Submit for Admin Review", type="primary", use_container_width=True)

    if submit_btn:
        target_pid = "" if target_sel == "New Protocol" else target_sel.split(" — ")[0].strip()
        att_name = up_file.name if up_file is not None else ""
        att_txt = up_file.getvalue().decode("utf-8", errors="ignore")[:4000] if up_file is not None else ""
        try:
            sub = asha_submit_protocol(
                api,
                ctx,
                title=title,
                category=category,
                content=content,
                source_reference=source_ref,
                submission_reason=reason,
                village_context=village_ctx,
                target_protocol_id=target_pid,
                attachment_name=att_name,
                attachment_text=att_txt,
            )
            st.success(f"Submitted `{sub['submission_id']}` with status `{sub['status']}`. Pending Admin review.")
        except ValueError as err:
            st.warning(str(err))

    st.divider()
    st.subheader("My Protocol Submissions")
    subs = api.storage.list_protocol_submissions(submitted_by=ctx.asha_id)
    if not subs:
        st.info("You have not submitted any protocol proposals yet.")
        return
    for s in subs:
        comments_html = (
            f"<br/><span class='ss-meta-line'>Admin Comments: <strong>{html.escape(s['admin_comments'])}</strong></span>"
            if s["admin_comments"]
            else ""
        )
        st.markdown(
            f'<div class="ss-card">'
            f'<span class="ss-badge ss-badge-teal">{html.escape(s["status"].upper())}</span> '
            f'<strong>{html.escape(s["submission_id"])}</strong> &middot; {html.escape(s["title"])} (v{s["version_number"]})<br/>'
            f'<span class="ss-meta-line">Category: {html.escape(s["category"])} &middot; Source: {html.escape(s["source_reference"])} &middot; Submitted: {html.escape(s["submitted_at"][:19])}Z</span>'
            f"{comments_html}</div>",
            unsafe_allow_html=True,
        )
