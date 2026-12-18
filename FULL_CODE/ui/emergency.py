"""Dedicated Danger Sign Detection screen using the exact Phase 2 safety engine."""

from __future__ import annotations

import html

import streamlit as st

from backend.api import SwasthyaSaathiAPI

DANGER_EXAMPLES: list[tuple[str, str]] = [
    ("Pregnancy Bleeding (EN)", "A woman in her eighth month of pregnancy has vaginal bleeding."),
    ("Pregnancy Bleeding (Hinglish)", "Pregnancy mein khoon aa raha hai, kya karna chahiye?"),
    ("Newborn Cold + Poor Feeding", "My 10-day-old baby feels cold and is not feeding properly."),
    ("Postpartum Heavy Bleeding", "abhi ghar pe delivery hui, khoon bahut beh raha, pad 3-4 minute me bhar ja raha"),
    ("Diabetic Unconscious", "sugar ke marij behosh pada hai, insulin leta hai"),
    ("Near-Boundary (Non-Emergency)", "kam wajan wala bachcha hai 1.9 kg, doodh accha pee raha hai, active hai, nehlana hai"),
]


def render_emergency_screen(api: SwasthyaSaathiAPI) -> None:
    st.markdown(
        """
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">Danger Sign Detection</div>
                <div class="ss-page-sub">Deterministic ESC rule engine runs directly with zero retrieval or LLM calls.</div>
            </div>
            <div>
                <span class="ss-badge ss-badge-p1">PRE-LLM SAFETY GATE</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if "em_text" not in st.session_state:
        st.session_state["em_text"] = ""
    if "em_result" not in st.session_state:
        st.session_state["em_result"] = None

    st.markdown("**Quick Symptom Scenarios**")
    cols = st.columns(3)
    for idx, (label, txt) in enumerate(DANGER_EXAMPLES):
        with cols[idx % 3]:
            if st.button(label, key=f"em_ex_{idx}", use_container_width=True):
                st.session_state["em_text"] = txt
                st.session_state["em_result"] = api.check_danger_signs(txt)

    with st.form("danger_check_form"):
        symptom_text = st.text_area(
            "Describe beneficiary symptoms (English, Hindi, Hinglish, or regional terms)",
            value=st.session_state["em_text"],
            height=95,
            placeholder="e.g., 7 mahine pregnant hai, chehra suja hai aur tez sir dard hai",
        )
        check_btn = st.form_submit_button("Check for Danger Signs", type="primary", use_container_width=True)

    if check_btn:
        st.session_state["em_text"] = symptom_text
        if symptom_text.strip():
            st.session_state["em_result"] = api.check_danger_signs(symptom_text.strip())
        else:
            st.warning("Please enter symptom details to run the danger check.")

    pair = st.session_state.get("em_result")
    if pair is None:
        st.markdown(
            '<div class="ss-card" style="text-align:center; color:#64748B; padding:1.5rem 1rem;">'
            "Select a quick scenario above or enter symptoms to run the deterministic ESC safety check."
            "</div>",
            unsafe_allow_html=True,
        )
        return

    res, ms = pair
    if res.is_danger:
        cat_s = html.escape(res.matched_danger_category or "")
        sec_s = html.escape(res.cited_section_id or "")
        rule_s = html.escape(res.matched_rule_id or "")
        inst_s = html.escape(res.referral_instruction or "")
        st.markdown(
            f"""
            <div class="ss-emergency-panel">
                <div class="ss-emergency-title">REFER NOW</div>
                <p style="margin-bottom:0.35rem;"><strong>Matched Danger Category:</strong> {cat_s}</p>
                <p style="margin-bottom:0.35rem;"><strong>Protocol Section ID:</strong> <code>{sec_s}</code>
                   &nbsp;|&nbsp; <strong>Rule ID:</strong> <code>{rule_s}</code></p>
                <p style="margin-bottom:0.45rem;"><strong>Referral Instruction:</strong> {inst_s}</p>
                <div class="ss-meta-line" style="color:#991B1B;">
                    Language model and retriever were <strong>NOT</strong> consulted &middot; Evaluated in {ms:.2f} ms
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        sec = api.store.get(res.cited_section_id) if res.cited_section_id else None
        if sec is not None:
            with st.expander(f"Protocol Source ({sec.section_id}: {sec.title})", expanded=True):
                st.markdown(sec.content)
    else:
        norm_s = html.escape(res.normalized_text or "")
        st.markdown(
            f"""
            <div class="ss-refusal-panel">
                <strong>No Predefined Danger Rule Matched</strong>
                <p style="margin:0.35rem 0;">
                    No predefined danger rule matched this input. This does not rule out a medical emergency.
                    Use clinical judgement and seek qualified help if concerned.
                </p>
                <div class="ss-meta-line" style="color:#92400E;">
                    Evaluated deterministically in {ms:.2f} ms &middot; Normalized: <code>{norm_s}</code>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
