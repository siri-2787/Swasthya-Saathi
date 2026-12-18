"""Tests for Patient Issue Reporting, ASHA Issue Management, and Admin Protocol Review/KB Management."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))

from auth.permissions import AccessDeniedError, context_from_account
from backend.api import SwasthyaSaathiAPI
from database.local_storage import LocalStorage
from roles.role_services import (
    ISSUE_CATEGORIES,
    admin_review_protocol,
    admin_rollback_protocol,
    asha_schedule_visit_from_issue,
    asha_submit_protocol,
    asha_update_issue,
    get_admin_issues,
    get_asha_issues,
    get_patient_issues,
    get_permitted_members,
    get_permitted_visits,
    submit_patient_issue,
)


@pytest.fixture
def isolated_api(tmp_path: Path) -> SwasthyaSaathiAPI:
    api = SwasthyaSaathiAPI(use_llm=False)
    api.storage = LocalStorage(db_path=tmp_path / "test_swasthya.db")
    api.storage.seed_village_assignments_if_empty(api.reg_data.ashas)
    api.refresh_protocol_index()
    return api


# =====================================================================
# 1. PATIENT ISSUE REPORTING & ROUTING
# =====================================================================


def test_patient_issue_submission_routing_and_isolation(isolated_api: SwasthyaSaathiAPI):
    api = isolated_api
    p_hh02 = context_from_account("patient_hh02")  # Belwadi Tola -> ASHA-RRR5
    p_hh01 = context_from_account("patient_hh01")  # Belwadi Tola
    asha_belwadi = context_from_account("asha_rrr5")
    asha_amrapur = context_from_account("asha_096p")
    admin_ctx = context_from_account("admin_block")

    iss1 = submit_patient_issue(
        api,
        p_hh02,
        category=ISSUE_CATEGORIES[0],  # Request an ASHA Worker Visit
        description="Please visit our home for routine antenatal BP checkup.",
        contact_preference="Morning home visit",
    )
    iss2 = submit_patient_issue(
        api,
        p_hh02,
        category="Emergency or Urgent Assistance",
        description="Sudden severe swelling and headache started today.",
        contact_preference="Phone / urgent",
    )

    assert iss1["issue_id"] != iss2["issue_id"]
    assert iss1["issue_id"].startswith("ISS-")
    assert iss1["status"] == "Assigned"
    assert iss1["assigned_asha_id"] == "ASHA-RRR5"
    assert bool(iss1["routed_to_admin"]) is False
    assert bool(iss1["is_urgent"]) is False
    assert bool(iss2["is_urgent"]) is True

    # Patient sees only their own household's issues
    hh02_list = get_patient_issues(api, p_hh02)
    assert len(hh02_list) == 2
    assert get_patient_issues(api, p_hh01) == []

    # Assigned ASHA sees the issues; other village ASHA cannot see or update them
    belwadi_issues = get_asha_issues(api, asha_belwadi)
    assert len(belwadi_issues) == 2
    assert get_asha_issues(api, asha_amrapur) == []

    with pytest.raises(AccessDeniedError):
        asha_update_issue(api, asha_amrapur, iss1["issue_id"], new_status="Acknowledged")
    with pytest.raises(AccessDeniedError):
        get_admin_issues(api, p_hh02)
    with pytest.raises(AccessDeniedError):
        get_admin_issues(api, asha_belwadi)

    assert len(get_admin_issues(api, admin_ctx)) == 2


def test_patient_issue_routes_to_admin_when_village_has_no_asha(isolated_api: SwasthyaSaathiAPI):
    api = isolated_api
    admin_ctx = context_from_account("admin_block")
    p_hh02 = context_from_account("patient_hh02")  # Belwadi Tola

    # Reassign ASHA-RRR5 away from Belwadi Tola -> Belwadi Tola now has 0 ASHAs
    api.storage.assign_asha_to_village("ASHA-RRR5", "Amrapur", reassign_from_existing=True, notes="Test unassign")

    iss = submit_patient_issue(
        api,
        p_hh02,
        category="Other Concern",
        description="No ASHA assigned to our village currently.",
    )
    assert iss["assigned_asha_id"] is None
    assert bool(iss["routed_to_admin"]) is True
    assert iss["status"] == "Submitted"


# =====================================================================
# 2. ASHA ISSUE MANAGEMENT, VISIT SCHEDULING & PROTOCOL CORRECTION
# =====================================================================


def test_asha_issue_lifecycle_correction_note_and_visit_scheduling(isolated_api: SwasthyaSaathiAPI):
    api = isolated_api
    p_hh02 = context_from_account("patient_hh02")
    asha_belwadi = context_from_account("asha_rrr5")

    visit_req = submit_patient_issue(
        api,
        p_hh02,
        category="Request an ASHA Worker Visit",
        description="Need postnatal follow-up visit for mother.",
    )
    corr_req = submit_patient_issue(
        api,
        p_hh02,
        category="Incorrect or Incomplete Healthcare Information",
        description="ANC card timing looked confusing.",
    )

    # Acknowledge, update status, and submit a protocol correction suggestion (does NOT mutate official protocol text)
    ok, _ = asha_update_issue(
        api,
        asha_belwadi,
        corr_req["issue_id"],
        new_status="Acknowledged",
        note_text="Investigated locally; suggest clarifying ANC-2.1 wording in next admin review.",
        note_type="protocol_correction",
        forward_to_admin=True,
    )
    assert ok is True
    assert api.store.by_id.get("ANC-2.1") is not None

    # Schedule a visit from the visit request and verify it shows up in get_permitted_visits
    members_hh02 = get_permitted_members(api, asha_belwadi, requested_household_id="HH-02GGF7")
    first_member_id = str(members_hh02.iloc[0]["member_id"])

    ok_sched, _ = asha_schedule_visit_from_issue(
        api,
        asha_belwadi,
        issue_id=visit_req["issue_id"],
        member_id=first_member_id,
        due_item="ASHA Requested Follow-up",
        priority=1,
        due_date="2026-10-27",
        reason="Patient-requested checkup via portal",
    )
    assert ok_sched is True

    visits = get_permitted_visits(api, asha_belwadi)
    matched = visits[
        (visits["member_id"] == first_member_id) & (visits["due_item"] == "ASHA Requested Follow-up")
    ]
    assert len(matched) == 1

    # Verify history and notes persisted in SQLite
    detail = api.storage.get_issue_by_id(visit_req["issue_id"])
    hist = api.storage.get_issue_history(visit_req["issue_id"])
    assert detail["status"] == "In Progress"
    assert len(hist["status_history"]) >= 2
    assert len(hist["action_notes"]) >= 1

    # Complete issue resolution
    ok_res, _ = asha_update_issue(
        api,
        asha_belwadi,
        visit_req["issue_id"],
        new_status="Resolved",
        note_text="Home visit scheduled and explained.",
    )
    assert ok_res is True


# =====================================================================
# 3. ASHA PROTOCOL SUBMISSION & ADMIN APPROVAL / VERSIONING / ROLLBACK
# =====================================================================


def test_protocol_submission_approval_indexing_versioning_and_rollback(isolated_api: SwasthyaSaathiAPI):
    api = isolated_api
    p_hh02 = context_from_account("patient_hh02")
    asha_belwadi = context_from_account("asha_rrr5")
    admin_ctx = context_from_account("admin_block")

    # Non-ASHAs cannot submit proposals; ASHA cannot approve/reject
    with pytest.raises(AccessDeniedError):
        asha_submit_protocol(
            api,
            p_hh02,
            title="Unauthorized",
            category="CHD",
            content="Test",
            source_reference="Test",
            submission_reason="Test",
        )

    unique_term = "zebraxylophone heatstroke hydration protocol"
    sub_v1 = asha_submit_protocol(
        api,
        asha_belwadi,
        title="Rural Heatwave ORS Guidance v1",
        category="Community Guidance",
        content=f"During summer heatwaves, {unique_term} recommends ORS sips and shade rest.",
        source_reference="State Heat Action Plan Advisory 2026",
        submission_reason="Frequent summer heat dizziness queries",
        village_context="Belwadi Tola",
    )
    assert sub_v1["status"] == "Pending Review"

    # Pending submission MUST NOT appear in RAG retrieval or answers
    pending_hits = api.pipeline.retriever.retrieve(unique_term, top_k=3)
    assert all("EXT-" not in h.section.section_id for h in pending_hits)

    # Rejection without reason fails cleanly; rejection with reason stays excluded
    sub_rej = asha_submit_protocol(
        api,
        asha_belwadi,
        title="Unverified Herb Advice",
        category="Other",
        content="Drink unverified herbal tonic for fever.",
        source_reference="Word of mouth",
        submission_reason="Test rejection",
    )
    ok_empty, _msg, _ = admin_review_protocol(api, admin_ctx, sub_rej["submission_id"], "Rejected", comments="")
    assert ok_empty is False
    ok_rej, _msg, _ = admin_review_protocol(
        api, admin_ctx, sub_rej["submission_id"], "Rejected", comments="Lacks clinical source."
    )
    assert ok_rej is True
    rej_hits = api.pipeline.retriever.retrieve("unverified herbal tonic", top_k=3)
    assert all("EXT-" not in h.section.section_id for h in rej_hits)

    # Non-Admin cannot review
    with pytest.raises(AccessDeniedError):
        admin_review_protocol(api, asha_belwadi, sub_v1["submission_id"], "Approved", comments="Self approve")

    # Admin approves v1 -> added to active KB & BM25 index immediately
    ok_app, _msg, pid = admin_review_protocol(
        api, admin_ctx, sub_v1["submission_id"], "Approved", comments="Approved for demo KB."
    )
    assert ok_app is True and pid is not None and pid.startswith("EXT-")

    active_hits = api.pipeline.retriever.retrieve(unique_term, top_k=3)
    assert any(h.section.section_id == pid for h in active_hits)

    resp = api.pipeline.answer(f"What does {unique_term} recommend?")
    assert pid in resp.cited_section_ids
    assert resp.escalate is False
    assert "clinical verification" in resp.answer_text.lower() or "verification" in resp.answer_text.lower()

    # Submit v2 update targeting pid, approve it, then roll back to v1
    v2_marker = "shaded cool water sponging step"
    sub_v2 = asha_submit_protocol(
        api,
        asha_belwadi,
        title="Rural Heatwave ORS Guidance v2",
        category="Community Guidance",
        content=f"Updated v2 adds {v2_marker} alongside {unique_term}.",
        source_reference="State Heat Action Plan Advisory 2026 Rev 2",
        submission_reason="Added cooling step",
        target_protocol_id=pid,
    )
    ok_v2, _, pid2 = admin_review_protocol(api, admin_ctx, sub_v2["submission_id"], "Approved", comments="v2 approved")
    assert ok_v2 is True and pid2 == pid

    versions = api.storage.get_protocol_versions(pid)
    assert len(versions) == 2
    assert any(v2_marker in s.content for s in api.store.custom_sections)

    ok_rb, _ = admin_rollback_protocol(api, admin_ctx, pid, target_version=1, reason="Revert to concise v1")
    assert ok_rb is True
    active_after_rb = api.store.by_id.get(pid)
    assert active_after_rb is not None
    assert v2_marker not in active_after_rb.content
    assert unique_term in active_after_rb.content
    assert len(api.storage.get_protocol_review_history()) >= 4
