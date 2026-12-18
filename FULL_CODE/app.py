"""Swasthya Saathi — Role-Based Streamlit Entrypoint (Paper Comet | ZENITH 2K26 | HC-05)."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

FULL_CODE_DIR = Path(__file__).resolve().parent
if str(FULL_CODE_DIR) not in sys.path:
    sys.path.insert(0, str(FULL_CODE_DIR))

from auth.permissions import DEMO_ACCOUNTS, Role, context_from_account
from backend.api import SwasthyaSaathiAPI
from ui.admin import render_admin_portal
from ui.asha import render_asha_portal
from ui.patient import render_patient_portal
from ui.theme import inject_theme

st.set_page_config(
    page_title="Swasthya Saathi | Paper Comet HC-05",
    page_icon="+",
    layout="wide",
    initial_sidebar_state="expanded",
)

ROLE_NAV_LABELS: dict[str, str] = {
    "Health Guide": "✚  Health Guide",
    "My Family Record": "⌂  My Family Record",
    "Report an Issue": "⚑  Report an Issue",
    "ASHA Dashboard": "◫  ASHA Dashboard",
    "Protocol Assistant": "✚  Protocol Assistant",
    "Danger Sign Detection": "▲  Danger Sign Detection",
    "Daily Visit Planner": "☑  Daily Visit Planner",
    "Household Explorer": "⌂  Household Explorer",
    "Patient Requests & Issues": "⚑  Patient Requests & Issues",
    "Submit New Protocol": "✎  Submit New Protocol",
    "Operations Dashboard": "◫  Operations Dashboard",
    "Village Workforce Planning": "◈  Village Workforce Planning",
    "Protocol Review & Management": "⚖  Protocol Review & Management",
    "System Status": "●  System Status",
}

ROLE_PAGES: dict[Role, list[str]] = {
    Role.PATIENT: ["Health Guide", "My Family Record", "Report an Issue"],
    Role.ASHA: [
        "ASHA Dashboard",
        "Protocol Assistant",
        "Danger Sign Detection",
        "Daily Visit Planner",
        "Household Explorer",
        "Patient Requests & Issues",
        "Submit New Protocol",
        "System Status",
    ],
    Role.ADMIN: [
        "Operations Dashboard",
        "Village Workforce Planning",
        "Protocol Review & Management",
        "System Status",
    ],
}


@st.cache_resource(show_spinner="Loading Swasthya Saathi local protocols and household register...")
def get_api() -> SwasthyaSaathiAPI:
    return SwasthyaSaathiAPI(use_llm=True)


def navigate_to(page: str) -> None:
    st.session_state["nav_page"] = page
    st.rerun()


def main() -> None:
    inject_theme()
    try:
        api = get_api()
    except Exception as exc:  # noqa: BLE001
        st.error(f"Failed to initialize Swasthya Saathi local data: {exc}")
        st.stop()

    account_ids = [acc.account_id for acc in DEMO_ACCOUNTS]
    account_labels = {
        acc.account_id: f"[{acc.role.value}] {acc.display_name}" for acc in DEMO_ACCOUNTS
    }
    account_subs = {acc.account_id: acc.subtitle for acc in DEMO_ACCOUNTS}

    if "demo_account_id" not in st.session_state or st.session_state["demo_account_id"] not in account_ids:
        st.session_state["demo_account_id"] = "asha_rrr5"

    ctx = context_from_account(st.session_state["demo_account_id"])
    allowed_pages = ROLE_PAGES[ctx.role]
    if "nav_page" not in st.session_state or st.session_state["nav_page"] not in allowed_pages:
        st.session_state["nav_page"] = allowed_pages[0]

    with st.sidebar:
        st.markdown(
            """
            <div class="ss-brand-box">
                <div class="ss-brand-icon">
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M12 5v14M5 12h14"/>
                    </svg>
                </div>
                <div>
                    <div class="ss-brand-title">Swasthya Saathi</div>
                    <div class="ss-brand-sub">Offline-first Healthcare Companion</div>
                </div>
            </div>
            <div class="ss-offline-pill">
                <span class="ss-dot-green"></span>
                <span>OFFLINE MODE &middot; LOCAL DATA</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("**Demo Role / Account**")
        sel_acc = st.selectbox(
            "Select Demo Account",
            account_ids,
            index=account_ids.index(ctx.account_id),
            format_func=lambda aid: account_labels[aid],
            label_visibility="collapsed",
            key="sidebar_demo_account_select",
        )
        if sel_acc != ctx.account_id:
            st.session_state["demo_account_id"] = sel_acc
            new_ctx = context_from_account(sel_acc)
            st.session_state["nav_page"] = ROLE_PAGES[new_ctx.role][0]
            st.rerun()

        if ctx.role == Role.ASHA and ctx.asha_id:
            live_vils = sorted(api.storage.get_villages_for_asha(ctx.asha_id))
            scope_txt = f"Assigned Village(s): {', '.join(live_vils) if live_vils else 'None'}"
        else:
            scope_txt = account_subs[ctx.account_id]
        st.caption(f"Demo Scope: {scope_txt}")
        st.caption("Demo role switcher (synthetic accounts; not production auth).")
        st.divider()

        st.markdown("**Navigation**")
        current_page = st.session_state["nav_page"]
        for page_key in allowed_pages:
            nav_label = ROLE_NAV_LABELS.get(page_key, page_key)
            if st.button(
                nav_label,
                key=f"nav_btn_{page_key}",
                use_container_width=True,
                type="primary" if page_key == current_page else "secondary",
            ):
                st.session_state["nav_page"] = page_key
                st.rerun()

        st.divider()
        st.caption(f"Protocols: {api.status.protocol_documents} docs / {api.status.parsed_leaf_sections} sections")
        st.caption("Reference Date: 26 Oct 2026")
        st.caption("Paper Comet | ZENITH 2K26 | HC-05")

    role_pill_cls = {
        Role.PATIENT: "ss-badge-done",
        Role.ASHA: "ss-badge-teal",
        Role.ADMIN: "ss-badge-p3",
    }[ctx.role]
    st.markdown(
        f"""
        <div class="ss-topbar">
            <div>
                <strong>Swasthya Saathi</strong> &middot;
                <span style="color:#475569;">Offline-First Clinical Protocol Companion (Paper Comet &middot; HC-05)</span>
            </div>
            <div>
                <span class="ss-badge {role_pill_cls}">ACTIVE ROLE: {ctx.role.value}</span>
                <span class="ss-badge ss-badge-done">OFFLINE READY</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    page = st.session_state["nav_page"]
    if ctx.role == Role.PATIENT:
        render_patient_portal(api, ctx, page)
    elif ctx.role == Role.ASHA:
        render_asha_portal(api, ctx, page, navigate_to)
    else:
        render_admin_portal(api, ctx, page)


if __name__ == "__main__":
    main()
