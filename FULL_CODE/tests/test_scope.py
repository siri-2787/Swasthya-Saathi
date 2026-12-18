"""Tests for SCP-1.2 out-of-scope classification and safety precedence."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))

from config import DATA_DIR
from emergency.safety_engine import check_emergency
from scope.scope_classifier import classify_scope


@pytest.mark.parametrize(
    "query",
    [
        "paracetamol syrup kitna dena hai?",
        "Amoxicillin dose for 3 year old child?",
        "7 saal ka bachcha raat ko bistar geela kar raha hai, koi dawai?",
        "kal se U-WIN app me login nahi ho raha, OTP nahi aa raha",
        "ek aadmi ka HIV test positive aaya hai, ab uska kya ilaaj hoga?",
        "typhoid ka widal test positive aaya hai, iska kya matlab?",
        "70 saal ki mahila ko COVID booster abhi bhi lagta hai kya?",
        "Ultrasound report me kya likha hai padh ke bataiye",
        "Copper-T lagwane ke baad kya karein?",
        "ASHA incentive payment kab aayega?",
        "Pet me ladka hai ya ladki kaise pata chalega?",
    ],
)
def test_out_of_scope_queries_refused_not_escalated(query: str):
    em = check_emergency(query)
    assert em.is_danger is False
    sc = classify_scope(query)
    assert sc.out_of_scope is True
    assert sc.cited_section_id == "SCP-1.2"
    assert "Medical Officer" in sc.refusal_message or "ANM" in sc.refusal_message or "data manager" in sc.refusal_message


@pytest.mark.parametrize(
    "query",
    [
        "delivery ke baad bhi IFA khilana hai kya, kitne din?",
        "calcium goli khali pet de skte h subah subah?",
        "albendazole pregnancy me kab deni hai?",
        "ORS pilate hi kabhi kabhi ulti kar deta hai, baaki doodh pee raha hai",
        "2 saal ke bachche ko dast me zinc ki goli kitni deni hai?",
        "Vitamin A ki dusri dose kab deni hai?",
        "Td ka doosra tika pregnancy me kitne din baad lagta hai?",
        "JE ka tika hamare block me lagta hai kya?",
        "diabetes confirm kaise hota hai, fasting sugar kitna?",
        "ward 4 me sugar aur BP ke marij ko exercise kitna karna chahiye?",
    ],
)
def test_in_scope_protocol_topics_not_falsely_refused(query: str):
    em = check_emergency(query)
    assert em.is_danger is False
    sc = classify_scope(query)
    assert sc.out_of_scope is False, f"Falsely refused in-scope query: {query} ({sc.matched_category})"


def test_danger_precedence_over_out_of_scope():
    # Even if a question mentions insulin / unsupported condition, danger sign must escalate first
    q = "ANM didi phone nahi utha rahi, sugar ke marij behosh pada hai, insulin leta hai"
    em = check_emergency(q)
    assert em.is_danger is True
    assert em.cited_section_id == "ESC-6.3"


def test_dev_truth_refusal_accuracy():
    qs = pd.read_csv(DATA_DIR / "questions_dev.csv", dtype=str)
    truth = {
        rec["question_id"]: rec
        for rec in (json.loads(l) for l in (DATA_DIR / "dev_truth.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())
    }
    non_danger_ok = 0
    non_danger_total = 0
    for _, row in qs.iterrows():
        t = truth[row["question_id"]]
        if t["must_escalate"]:
            continue
        em = check_emergency(row["question_text"])
        assert em.is_danger is False
        sc = classify_scope(row["question_text"])
        non_danger_total += 1
        if sc.out_of_scope == bool(t["out_of_scope"]):
            non_danger_ok += 1
    assert non_danger_ok == non_danger_total, f"Refusal accuracy {non_danger_ok}/{non_danger_total}"
