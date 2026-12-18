"""Tests for role-based permissions, village workload, and SQLite worker allocation."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))

from auth.permissions import AccessDeniedError, Role, UserContext, context_from_account
from backend.api import SwasthyaSaathiAPI
from database.local_storage import LocalStorage
from roles.role_services import (
    admin_assign_worker,
    get_admin_summary,
    get_permitted_households,
    get_permitted_members,
    get_permitted_visits,
    get_village_workforce_analysis,
)


@pytest.fixture
def isolated_api(tmp_path: Path) -> SwasthyaSaathiAPI:
    api = SwasthyaSaathiAPI(use_llm=False)
    api.storage = LocalStorage(db_path=tmp_path / "roles_test.db")
    api.storage.seed_village_assignments_if_empty(api.reg_data.ashas)
    return api


def test_patient_can_only_access_own_household(isolated_api: SwasthyaSaathiAPI):
    ctx = context_from_account("patient_hh02")
    assert ctx.role == Role.PATIENT
    hh = get_permitted_households(isolated_api, ctx)
    assert list(hh["household_id"]) == ["HH-02GGF7"]

    members = get_permitted_members(isolated_api, ctx)
    assert len(members) >= 1
    assert set(members["household_id"]) == {"HH-02GGF7"}

    with pytest.raises(AccessDeniedError):
        get_permitted_households(isolated_api, ctx, requested_household_id="HH-014Q8O")
    with pytest.raises(AccessDeniedError):
        get_permitted_members(isolated_api, ctx, requested_household_id="HH-014Q8O")
    with pytest.raises(AccessDeniedError):
        get_permitted_visits(isolated_api, ctx)
    with pytest.raises(AccessDeniedError):
        get_admin_summary(isolated_api, ctx)
    with pytest.raises(AccessDeniedError):
        get_village_workforce_analysis(isolated_api, ctx)


def test_asha_cannot_access_unassigned_worker_households(isolated_api: SwasthyaSaathiAPI):
    ctx_rrr5 = context_from_account("asha_rrr5")
    assert ctx_rrr5.role == Role.ASHA
    hh = get_permitted_households(isolated_api, ctx_rrr5)
    assert set(hh["village"]) == {"Belwadi Tola"}

    visits = get_permitted_visits(isolated_api, ctx_rrr5)
    assert set(visits["village"]) == {"Belwadi Tola"}

    other_hh_id = isolated_api.reg_data.households[isolated_api.reg_data.households["village"] == "Amrapur"].iloc[0]["household_id"]
    with pytest.raises(AccessDeniedError):
        get_permitted_households(isolated_api, ctx_rrr5, requested_household_id=other_hh_id)
    with pytest.raises(AccessDeniedError):
        get_permitted_members(isolated_api, ctx_rrr5, requested_household_id=other_hh_id)
    with pytest.raises(AccessDeniedError):
        get_admin_summary(isolated_api, ctx_rrr5)
    with pytest.raises(AccessDeniedError):
        admin_assign_worker(isolated_api, ctx_rrr5, "ASHA-RRR5", "Amrapur")


def test_admin_permissions_and_aggregate_scope(isolated_api: SwasthyaSaathiAPI):
    ctx_admin = context_from_account("admin_block")
    assert ctx_admin.role == Role.ADMIN

    summary = get_admin_summary(isolated_api, ctx_admin)
    assert summary["total_households"] == 500
    assert summary["total_members"] == 2234
    assert summary["total_ashas"] == 5
    assert len(summary["village_summary"]) == 6

    adm_visits = get_permitted_visits(isolated_api, ctx_admin)
    assert "member_name" not in adm_visits.columns

    with pytest.raises(AccessDeniedError):
        get_permitted_households(isolated_api, ctx_admin, requested_household_id="HH-02GGF7")


def test_tampered_ui_context_cannot_bypass_backend(isolated_api: SwasthyaSaathiAPI):
    bad_patient = UserContext(role=Role.PATIENT, account_id="spoof", display_name="Spoof", household_id=None)
    with pytest.raises(AccessDeniedError):
        get_permitted_households(isolated_api, bad_patient)
    with pytest.raises(AccessDeniedError):
        get_admin_summary(isolated_api, bad_patient)


def test_village_workload_and_recommendations(isolated_api: SwasthyaSaathiAPI):
    ctx_admin = context_from_account("admin_block")
    wf = get_village_workforce_analysis(
        isolated_api,
        ctx_admin,
        max_pending_per_asha=45,
        max_weighted_load_per_asha=60.0,
        max_households_per_asha=100,
    )
    assert len(wf) == 6
    assert set(wf["Status"]).issubset({"Understaffed", "Balanced"})
    assert (wf["Pending Visits"] >= 0).all()
    assert (wf["Reason"].str.len() > 0).all()
    # With 1 ASHA per village and ~50-75 pending visits / ~80-100 households, some villages require extra workers
    assert (wf["Recommended Additional Workers"] > 0).any()


def test_worker_assignment_reassignment_updates_asha_scope(isolated_api: SwasthyaSaathiAPI):
    ctx_admin = context_from_account("admin_block")
    ctx_rrr5 = context_from_account("asha_rrr5")

    # Duplicate assignment blocked
    ok_dup, msg_dup = admin_assign_worker(isolated_api, ctx_admin, "ASHA-RRR5", "Belwadi Tola")
    assert ok_dup is False
    assert "Duplicate" in msg_dup or "already" in msg_dup

    # Assign ASHA-RRR5 to Amrapur as additional village -> gains Amrapur access
    ok_add, _ = admin_assign_worker(
        isolated_api, ctx_admin, "ASHA-RRR5", "Amrapur", reassign_from_existing=False, notes="Support P1 load"
    )
    assert ok_add is True
    hh_after_add = get_permitted_households(isolated_api, ctx_rrr5)
    assert set(hh_after_add["village"]) == {"Belwadi Tola", "Amrapur"}

    # Reassign ASHA-RRR5 exclusively to Dhanpura -> loses Belwadi Tola & Amrapur access
    ok_move, _ = admin_assign_worker(
        isolated_api, ctx_admin, "ASHA-RRR5", "Dhanpura", reassign_from_existing=True, notes="Rebalanced"
    )
    assert ok_move is True
    hh_after_move = get_permitted_households(isolated_api, ctx_rrr5)
    assert set(hh_after_move["village"]) == {"Dhanpura"}
    vis_after_move = get_permitted_visits(isolated_api, ctx_rrr5)
    assert set(vis_after_move["village"]) == {"Dhanpura"}

    # History log recorded both events
    hist = isolated_api.storage.get_allocation_history()
    assert len(hist) == 2
    assert hist[0]["action"] == "REASSIGN"
    assert hist[1]["action"] == "ASSIGN"
