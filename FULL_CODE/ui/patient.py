"""PATIENT PORTAL — Simple health guidance, own-household view, and issue reporting."""

from __future__ import annotations

import html

import streamlit as st

from auth.permissions import UserContext
from backend.api import SwasthyaSaathiAPI
from language.translator import LanguageCode, SUPPORTED_LANGUAGES, render_multilingual_response
from roles.role_services import (
    ISSUE_CATEGORIES,
    get_patient_issues,
    get_permitted_households,
    get_permitted_members,
    simplify_answer_for_patient,
    submit_patient_issue,
)
from ui.voice_widgets import render_listen_control, render_voice_input_controls

PATIENT_EXAMPLES: list[tuple[str, str]] = [
    ("Pregnancy Check-ups", "chautha ANC checkup kitne hafte pe karate hai?"),
    ("Pregnancy Bleeding (Emergency)", "A woman in her eighth month of pregnancy has vaginal bleeding."),
    ("Newborn Feeding & Warmth", "My 10-day-old baby feels cold and is not feeding properly."),
    ("Medicine Dose (Doctor Only)", "What dose of antibiotic should I give a child?"),
]


def _fmt_patient_val(val: object) -> str:
    s = str(val).strip() if val is not None else ""
    return s if s else "Not recorded"


def _issue_badge(status: str, is_urgent: bool) -> str:
    urg = '<span class="ss-badge ss-badge-p1">URGENT</span>' if is_urgent else ""
    cls_map = {
        "Submitted": "ss-badge-p3",
        "Assigned": "ss-badge-teal",
        "Acknowledged": "ss-badge-teal",
        "In Progress": "ss-badge-p2",
        "Resolved": "ss-badge-done",
        "Rejected": "ss-badge-p1",
    }
    cls = cls_map.get(status, "ss-badge-muted")
    return f'{urg}<span class="ss-badge {cls}">{status.upper()}</span>'


def render_patient_portal(api: SwasthyaSaathiAPI, ctx: UserContext, page: str) -> None:
    st.markdown(
        f"""
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">Patient &amp; Family Health Guide</div>
                <div class="ss-page-sub">Welcome, {html.escape(ctx.display_name)} &middot; Simple protocol guidance &amp; household support</div>
            </div>
            <div>
                <span class="ss-badge ss-badge-done">PATIENT PORTAL</span>
                <span class="ss-badge ss-badge-teal">Household {html.escape(str(ctx.household_id))}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if page == "My Family Record":
        _render_patient_household(api, ctx)
        return
    if page == "Report an Issue":
        _render_patient_issue_portal(api, ctx)
        return

    # Patient Health Assistant
    if "patient_lang" not in st.session_state:
        st.session_state["patient_lang"] = LanguageCode.EN.value
    if "patient_history" not in st.session_state:
        st.session_state["patient_history"] = []

    lang_col, info_col = st.columns([1.4, 2.6])
    with lang_col:
        lang_vals = [l.value for l in LanguageCode]
        sel_lang = st.selectbox(
            "Preferred Language",
            lang_vals,
            index=lang_vals.index(st.session_state["patient_lang"]),
            format_func=lambda v: SUPPORTED_LANGUAGES[LanguageCode(v)],
            key="patient_lang_select",
        )
        st.session_state["patient_lang"] = sel_lang
    with info_col:
        st.markdown(
            '<div class="ss-notice" style="margin-top:0.35rem;">'
            "Answers come only from verified health protocols. In any emergency, contact your ASHA/ANM or call 108/102 immediately."
            "</div>",
            unsafe_allow_html=True,
        )

    st.markdown("**Common Health Questions**")
    c_cols = st.columns(len(PATIENT_EXAMPLES))
    for col, (lbl, prompt) in zip(c_cols, PATIENT_EXAMPLES):
        with col:
            if st.button(lbl, key=f"pat_chip_{lbl}", use_container_width=True):
                timed = api.ask(prompt)
                st.session_state["patient_history"].insert(0, (prompt, timed))
                st.rerun()

    voice_submitted = render_voice_input_controls("patient", sel_lang)
    if voice_submitted:
        timed = api.ask(voice_submitted)
        st.session_state["patient_history"].insert(0, (voice_submitted, timed))

    with st.form("patient_ask_form", clear_on_submit=True):
        q_in = st.text_area(
            "Or type your health question",
            height=80,
            placeholder="Type your question in English, Hindi, or Hinglish...",
        )
        send = st.form_submit_button("Get Guidance", type="primary", use_container_width=True)

    if send:
        if q_in.strip():
            timed = api.ask(q_in.strip())
            st.session_state["patient_history"].insert(0, (q_in.strip(), timed))
            st.rerun()
        else:
            st.warning("Please enter or record a question first.")

    history = st.session_state["patient_history"]
    if not history:
        st.info("Ask a question above or tap a common question button to get simple, safe guidance.")
        return

    for idx, (q, timed) in enumerate(history):
        resp = timed.response
        simple_en = simplify_answer_for_patient(resp.answer_text, resp.escalate, resp.refused)
        tr = render_multilingual_response(
            english_text=simple_en,
            cited_section_ids=resp.cited_section_ids,
            target_language=sel_lang,
            escalate=resp.escalate,
            refused=resp.refused,
        )

        st.markdown(f'<div class="ss-user-bubble"><strong>Your Question:</strong> {html.escape(q)}</div>', unsafe_allow_html=True)

        safe_rendered = html.escape(tr.rendered_text).replace("\n", "<br/>")
        safe_cites = html.escape(", ".join(tr.preserved_citations))
        safe_note = html.escape(tr.note)

        if resp.escalate:
            st.markdown(
                f"""
                <div class="ss-emergency-panel">
                    <div class="ss-emergency-title">REFER NOW &mdash; SEEK IMMEDIATE MEDICAL CARE</div>
                    <p style="font-size:1.03rem; line-height:1.55;">{safe_rendered}</p>
                    <div class="ss-meta-line" style="color:#991B1B;">
                        Reference: <code>{safe_cites}</code> &middot; {timed.latency_ms:.2f} ms
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        elif resp.refused:
            st.markdown(
                f"""
                <div class="ss-refusal-panel">
                    <strong>Please Consult a Doctor or ANM</strong>
                    <p style="font-size:1.0rem; line-height:1.55; margin:0.35rem 0;">{safe_rendered}</p>
                    <div class="ss-meta-line" style="color:#92400E;">
                        Reference: <code>{safe_cites}</code> &middot; {timed.latency_ms:.2f} ms
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"""
                <div class="ss-answer-panel">
                    <span class="ss-badge ss-badge-done">PROTOCOL GUIDANCE</span>
                    <span class="ss-badge ss-badge-teal">{html.escape(SUPPORTED_LANGUAGES[LanguageCode(sel_lang)])}</span>
                    <p style="font-size:1.03rem; line-height:1.6; margin:0.5rem 0;">{safe_rendered}</p>
                    <div class="ss-meta-line">
                        Source Reference: <code>{safe_cites}</code> &middot;
                        {safe_note} &middot; {timed.latency_ms:.2f} ms
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        render_listen_control(
            key_prefix=f"pat_turn_{idx}",
            rendered_text=tr.rendered_text,
            english_text=simple_en,
            lang_code=sel_lang,
        )


def _render_patient_household(api: SwasthyaSaathiAPI, ctx: UserContext) -> None:
    """Display ONLY the logged-in patient's own permitted synthetic household."""
    hh_df = get_permitted_households(api, ctx)
    members_df = get_permitted_members(api, ctx)

    if len(hh_df) == 0:
        st.warning("No household record found for your account.")
        return

    hh = hh_df.iloc[0]
    st.markdown(
        f"""
        <div class="ss-card">
            <span class="ss-badge ss-badge-teal">MY HOUSEHOLD: {hh['household_id']}</span>
            <span class="ss-badge ss-badge-muted">Village: {hh['village']}</span>
            <p style="margin:0.45rem 0 0 0;">
                Head of Household: <strong>{hh['head_name']}</strong> &middot;
                Assigned ASHA ID: <code>{hh['asha_id']}</code> &middot;
                Members: <strong>{hh['members_count']}</strong>
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    for _, m in members_df.iterrows():
        with st.expander(f"{m['name']} — {m['relation']} ({m['sex']}, DOB: {m['dob']})", expanded=True):
            c1, c2 = st.columns(2)
            with c1:
                st.write(f"Pregnant: `{_fmt_patient_val(m['pregnant'])}`")
                if m["pregnant"] == "Y":
                    st.write(f"Expected Delivery Date (EDD): `{_fmt_patient_val(m['edd'])}`")
                    st.write(f"ANC Check-up Dates: `{_fmt_patient_val(m['anc_visit_dates'])}`")
                    st.write(f"Td Vaccine Doses: `{_fmt_patient_val(m['td_doses'])}`")
            with c2:
                if m["child_vaccines"]:
                    st.write(f"Child Vaccines Given: `{_fmt_patient_val(m['child_vaccines'])}`")
                if m["ncd_condition"]:
                    st.write(f"Health Follow-up Condition: `{_fmt_patient_val(m['ncd_condition'])}`")
                    st.write(f"Last BP Check: `{_fmt_patient_val(m['last_bp_check_date'])}`")
                    st.write(f"Last Sugar Check: `{_fmt_patient_val(m['last_sugar_check_date'])}`")
                if not m["pregnant"] and not m["child_vaccines"] and not m["ncd_condition"]:
                    st.caption("No active pregnancy, child immunisation, or NCD follow-up recorded.")


def _render_patient_issue_portal(api: SwasthyaSaathiAPI, ctx: UserContext) -> None:
    st.subheader("Report an Issue / Request Help")
    st.caption(
        "If you have a medical emergency right now, call 108 or 102 immediately or use the Health Guide for instant danger screening."
    )

    hh_df = get_permitted_households(api, ctx)
    village = str(hh_df.iloc[0]["village"]) if len(hh_df) else "Unknown"

    with st.form("patient_issue_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            category = st.selectbox("Issue Category", list(ISSUE_CATEGORIES))
        with c2:
            st.text_input("Household & Village Reference", value=f"{ctx.household_id} · {village}", disabled=True)
        description = st.text_area(
            "Describe your request or issue",
            height=95,
            placeholder="Describe what help you need, e.g. requesting an ASHA home visit or reporting a record correction...",
        )
        contact_pref = st.text_input(
            "Optional Contact Preference",
            placeholder="e.g., Morning visit between 9 AM - 12 PM (do not enter sensitive IDs)",
        )
        submitted = st.form_submit_button("Submit Request / Issue", type="primary", use_container_width=True)

    if submitted:
        if not description.strip():
            st.warning("Please enter a short description before submitting.")
        else:
            rec = submit_patient_issue(
                api,
                ctx,
                category=category,
                description=description.strip(),
                contact_preference=contact_pref.strip(),
            )
            routed_msg = (
                f"Assigned to village ASHA (`{rec['assigned_asha_id']}`)"
                if rec["assigned_asha_id"]
                else "Routed to Admin queue (no ASHA currently assigned to village)"
            )
            st.success(f"Issue `{rec['issue_id']}` submitted ({rec['status']}). {routed_msg}.")

    st.divider()
    st.subheader("My Household Reports & Status Tracking")
    my_issues = get_patient_issues(api, ctx)
    if not my_issues:
        st.info("You have not submitted any requests or issues yet.")
        return

    for iss in my_issues:
        badge = _issue_badge(iss["status"], bool(iss["is_urgent"]))
        border = "border-left:5px solid #DC2626;" if iss["is_urgent"] else "border-left:5px solid #0F766E;"
        routed_to = iss["assigned_asha_id"] or ("Admin Queue" if iss["routed_to_admin"] else "Pending")
        contact_html = (
            f" &middot; Contact: {html.escape(iss['contact_preference'])}"
            if iss["contact_preference"]
            else ""
        )
        st.markdown(
            f'<div class="ss-card" style="{border}">'
            f"{badge} <strong>{html.escape(iss['issue_id'])}</strong> &middot; {html.escape(iss['category'])}<br/>"
            f"<p style='margin:0.35rem 0;'>{html.escape(iss['description'])}</p>"
            f"<div class='ss-meta-line'>Submitted: {html.escape(iss['created_at'][:19])}Z &middot; Routed to: <code>{html.escape(routed_to)}</code>"
            f"{contact_html}</div></div>",
            unsafe_allow_html=True,
        )
        if iss["status"] == "Rejected" and iss["rejection_reason"]:
            st.warning(f"Rejection explanation ({iss['issue_id']}): {iss['rejection_reason']}")
        hist = api.storage.get_issue_history(iss["issue_id"])
        if hist["action_notes"] or len(hist["status_history"]) > 1:
            with st.expander(f"View Updates & History ({iss['issue_id']})"):
                for n in hist["action_notes"]:
                    st.write(f"- [{n['author_role']} `{n['author_id']}` · {n['created_at'][:16]}] ({n['note_type']}): {n['note_text']}")
                for h in hist["status_history"]:
                    st.caption(f"Status: {h['old_status']} -> {h['new_status']} by {h['changed_by']} ({h['changed_at'][:16]}) {h['note']}")
