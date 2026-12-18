"""Tests for the VIS daily visit planner and messy register normalization."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))

from visit_planner.register_loader import load_register_data, normalize_vaccine_code, parse_bp, parse_dated_codes
from visit_planner.visit_generator import compare_with_dev_truth, generate_visit_list
from visit_planner.visit_rules import evaluate_member_visits


def test_messy_vaccine_normalization_and_duplicate_earliest_date():
    assert normalize_vaccine_code("penta1") == "Penta-1"
    assert normalize_vaccine_code("DPTB1") == "DPT-B1"
    assert normalize_vaccine_code("fipv 2") == "fIPV-2"
    parsed = parse_dated_codes("penta1:2025-05-10;Penta-1:2025-05-07;PENTA 1:2025-06-01")
    assert parsed == {"Penta-1": date(2025, 5, 7)}


def test_zero_bp_and_missing_fields_handled_safely():
    assert parse_bp("0/0") is None
    assert parse_bp("") is None
    assert parse_bp("142/92") == (142, 92)

    # HTN patient with missing last_bp_check_date must generate overdue BP-followup (VIS-5.3)
    row = {
        "member_id": "M-TEST1",
        "household_id": "HH-TEST1",
        "name": "Test Patient",
        "village": "Amrapur",
        "asha_id": "ASHA-096P",
        "dob": "1980-01-01",
        "pregnant": "",
        "ncd_condition": "HTN",
        "last_bp_check_date": "",
        "last_bp_reading": "0/0",
    }
    items = evaluate_member_visits(row)
    assert len(items) == 1
    assert items[0].due_item == "BP-followup"
    assert items[0].status == "overdue"
    assert items[0].priority == 2


def test_full_register_visit_list_and_dev_truth_match():
    reg = load_register_data()
    assert len(reg.register) == 2234
    assert len(reg.households) == 500
    assert len(reg.ashas) == 5

    df = generate_visit_list(reg)
    assert len(df) > 0
    assert df["priority"].isin([1, 2, 3]).all()
    assert not df.duplicated(["member_id", "due_item"]).any()

    cmp_res = compare_with_dev_truth(df)
    assert cmp_res["f1"] == 1.0
    assert cmp_res["priority_accuracy"] == 1.0
