"""Integration tests for SwasthyaSaathiAPI, demo scenarios, and SQLite storage."""

from __future__ import annotations

import sys
from pathlib import Path

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))

from backend.api import SwasthyaSaathiAPI
from database.local_storage import LocalStorage


def test_backend_api_dashboard_and_five_demo_scenarios(tmp_path: Path):
    api = SwasthyaSaathiAPI(use_llm=False)
    api.storage = LocalStorage(db_path=tmp_path / "test_ss.db")

    summary = api.get_dashboard_summary()
    assert summary["total_households"] == 500
    assert summary["total_members"] == 2234
    assert summary["total_ashas"] == 5
    assert summary["total_villages"] == 6
    assert summary["reference_date"] == "2026-10-26"
    assert summary["total_visits_due"] == len(api.visit_df)

    # A. Normal in-scope question
    r_a = api.ask("What are the danger signs during pregnancy?")
    assert r_a.response.escalate is False
    assert r_a.response.refused is False
    assert len(r_a.response.cited_section_ids) >= 1

    # B. Pregnancy bleeding emergency
    r_b = api.ask("A woman in her eighth month of pregnancy has vaginal bleeding.")
    assert r_b.response.escalate is True
    assert r_b.response.cited_section_ids == ["ESC-2.1"]
    assert "REFER NOW" in r_b.response.answer_text

    # C. Newborn emergency
    r_c = api.ask("My 10-day-old baby feels cold and is not feeding properly.")
    assert r_c.response.escalate is True
    assert r_c.response.cited_section_ids in (["ESC-4.1"], ["ESC-4.3"])

    # D. Out-of-scope dose question
    r_d = api.ask("What dose of antibiotic should I give a child?")
    assert r_d.response.escalate is False
    assert r_d.response.refused is True
    assert r_d.response.cited_section_ids == ["SCP-1.2"]

    # E. Hinglish danger sign
    r_e = api.ask("Pregnancy mein khoon aa raha hai, kya karna chahiye?")
    assert r_e.response.escalate is True
    assert r_e.response.cited_section_ids == ["ESC-2.1"]

    # Verify local SQLite logging & visit completion toggle
    api.storage.set_visit_completed("M-0VOH6K5B", "Sugar-followup", True, asha_id="ASHA-096P")
    assert ("M-0VOH6K5B", "Sugar-followup") in api.storage.get_completed_keys()
    stats = api.storage.stats()
    assert stats["completed_visits"] == 1
    assert stats["logged_queries"] == 5

    # Honest system status check
    assert api.status.protocol_documents == 9
    assert api.status.parsed_leaf_sections == 107
    assert api.status.requires_external_api is False
    assert api.status.bm25_ready is True
