"""Smoke and interaction tests for all three role portals (PATIENT, ASHA, ADMIN)."""

from __future__ import annotations

import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))


def test_streamlit_all_three_role_portals_render_cleanly():
    at = AppTest.from_file(str(FULL_CODE / "app.py"), default_timeout=30)
    at.run()
    assert not at.exception, f"Default ASHA portal exception: {at.exception}"

    # 1. Navigate ASHA portal pages (including new Issue Management & Protocol Submission)
    for page_name in [
        "Protocol Assistant",
        "Danger Sign Detection",
        "Daily Visit Planner",
        "Household Explorer",
        "Patient Requests & Issues",
        "Submit New Protocol",
        "System Status",
        "ASHA Dashboard",
    ]:
        btn = [b for b in at.button if b.key == f"nav_btn_{page_name}"]
        assert btn, f"Missing ASHA nav button: {page_name}"
        btn[0].click().run()
        assert not at.exception, f"ASHA {page_name} exception: {at.exception}"

    # 2. Test Voice Review -> Edit -> Send to Assistant workflow in ASHA portal
    pa_btn = [b for b in at.button if b.key == "nav_btn_Protocol Assistant"]
    pa_btn[0].click().run()
    at.session_state["asha_voice_draft"] = "8th month me bleeding ho rahi hai"
    at.session_state["asha_voice_ready"] = True
    at.run()
    send_btns = [b for b in at.button if b.key and b.key.startswith("asha_voice_send_btn_")]
    assert send_btns, "Missing Send to Assistant button in ASHA voice review"
    send_btns[0].click().run()
    assert not at.exception
    assert len(at.session_state["chat_history"]) >= 1
    assert at.session_state["asha_voice_draft"] == ""
    assert at.session_state["asha_voice_ready"] is False
    # Verify the backend executed and flagged emergency
    _, timed_ans = at.session_state["chat_history"][0]
    assert timed_ans.response.escalate is True
    assert timed_ans.response.cited_section_ids == ["ESC-2.1"]

    # 3. Switch to PATIENT role and test Health Guide, My Family Record, and Report an Issue
    at.selectbox(key="sidebar_demo_account_select").select("patient_hh02").run()
    assert not at.exception, f"PATIENT Health Guide exception: {at.exception}"
    at.session_state["patient_voice_draft"] = "What dose of antibiotic should I give a child?"
    at.session_state["patient_voice_ready"] = True
    at.run()
    p_send = [b for b in at.button if b.key and b.key.startswith("patient_voice_send_btn_")]
    assert p_send, "Missing Send to Assistant button in Patient voice review"
    p_send[0].click().run()
    assert not at.exception
    _, p_timed = at.session_state["patient_history"][0]
    assert p_timed.response.refused is True
    assert p_timed.response.cited_section_ids == ["SCP-1.2"]

    for p_page in ["My Family Record", "Report an Issue"]:
        p_btn = [b for b in at.button if b.key == f"nav_btn_{p_page}"]
        assert p_btn, f"Missing Patient nav button: {p_page}"
        p_btn[0].click().run()
        assert not at.exception, f"Patient {p_page} exception: {at.exception}"

    # 4. Switch to ADMIN role and inspect Operations, Workforce Planning, Protocol Review & System Status
    at.selectbox(key="sidebar_demo_account_select").select("admin_block").run()
    assert not at.exception, f"ADMIN Operations Dashboard exception: {at.exception}"
    for a_page in [
        "Village Workforce Planning",
        "Protocol Review & Management",
        "System Status",
    ]:
        a_btn = [b for b in at.button if b.key == f"nav_btn_{a_page}"]
        assert a_btn, f"Missing Admin nav button: {a_page}"
        a_btn[0].click().run()
        assert not at.exception, f"ADMIN {a_page} exception: {at.exception}"

    # Verify System Status displays clean active operational services without uninstalled clutter
    status_html = "\n".join(m.value for m in at.markdown)
    assert "BM25 Protocol Retrieval Service" in status_html
    assert "Voice Input Engine (Offline Vosk STT)" in status_html
    assert "Voice Output Engine (SAPI5 + Piper ONNX)" in status_html
    assert "NOT INSTALLED" not in status_html
    assert "PLANNED (STRETCH GOAL)" not in status_html
    assert "External Cloud APIs" not in status_html
