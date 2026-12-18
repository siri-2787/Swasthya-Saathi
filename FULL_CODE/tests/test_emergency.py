"""Comprehensive unit and adversarial tests for the deterministic emergency engine."""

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
from emergency.danger_rules import DANGER_RULES
from emergency.normalizer import normalize_text
from emergency.safety_engine import check_emergency


def test_rule_catalogue_covers_all_esc_groups():
    sections = {r.cited_section_id for r in DANGER_RULES}
    assert len(DANGER_RULES) >= 28
    for expected in [
        "ESC-1.4",
        "ESC-2.1", "ESC-2.2", "ESC-2.3", "ESC-2.4", "ESC-2.5", "ESC-2.6", "ESC-2.7", "ESC-2.8",
        "ESC-3.1", "ESC-3.2", "ESC-3.3", "ESC-3.4",
        "ESC-4.1", "ESC-4.2", "ESC-4.3", "ESC-4.4",
        "ESC-5.1", "ESC-5.2", "ESC-5.3", "ESC-5.4", "ESC-5.5", "ESC-5.6", "ESC-5.7",
        "ESC-6.1", "ESC-6.2", "ESC-6.3", "ESC-6.4",
    ]:
        assert expected in sections


def test_normalizer_preserves_hindi_pee_drink_and_handles_devanagari():
    n1 = normalize_text("doodh pee raha hai")
    assert "urine" not in n1
    assert "pee" in n1

    n2 = normalize_text("गर्भवती महिला को खून आ रहा है और झटके आ रहे हैं")
    assert "pregnant" in n2
    assert "khoon" in n2
    assert "fits" in n2


@pytest.mark.parametrize(
    "query,expected_sec",
    [
        # ESC-1.4 General life-threatening
        ("Farmer was bitten by a snake in the field, what to do?", "ESC-1.4"),
        ("Child swallowed kerosene by mistake", "ESC-1.4"),
        ("DM patient glucometer shows HI and vomiting and confused", "ESC-1.4"),
        # ESC-2.x Pregnancy
        ("8th month me vaginal bleeding ho rahi hai", "ESC-2.1"),
        ("गर्भवती को 7वें महीने में खून आ रहा है", "ESC-2.1"),
        ("Pregnant woman having fits / jhatke at home", "ESC-2.2"),
        ("7 mahine pregnant hai, pair aur chehra suja hai, sir dard bhi hai", "ESC-2.3"),
        ("Pregnant woman BP is 146/94 on checkup", "ESC-2.3"),
        ("Pregnant woman has high fever 39 C", "ESC-2.4"),
        ("Pregnant woman Hb is 6.4 g/dL", "ESC-2.5"),
        ("bahut peeli dikh rahi hai, thoda chalne pe saans phool jaati hai, 8 mahina hai", "ESC-2.5"),
        ("5 mahine ki pregnant hai, din bhar ulti, paani bhi pet me nahi tik raha", "ESC-2.6"),
        ("8 months pregnant, bachcha pet me hil nahi raha since morning", "ESC-2.7"),
        ("Water bag burst without labour pains at 35 weeks", "ESC-2.8"),
        ("Labour pain for more than 14 hours at home", "ESC-2.8"),
        # ESC-3.x Postpartum
        ("Delivery ke baad pad 3-4 minute me bhar ja raha hai", "ESC-3.1"),
        ("10 days after delivery, high fever and badbu wala discharge", "ESC-3.2"),
        ("Mother speaking abnormally and had fits 5 days after delivery", "ESC-3.3"),
        ("15 days after delivery, severe pallor and breathlessness at rest", "ESC-3.4"),
        # ESC-4.x Newborn
        ("12 day old newborn unable to suck breast milk and weak cry", "ESC-4.1"),
        ("20 day old baby has chest indrawing and breathing 64 per minute", "ESC-4.2"),
        ("10 din ka bachcha chhune pe thanda lag raha hai", "ESC-4.3"),
        ("15 day old newborn has fever 100.2 F", "ESC-4.3"),
        ("bachcha 1.6 kg ka paida hua ghar pe", "ESC-4.4"),
        ("Newborn naal me pus aur redness hai", "ESC-4.4"),
        # ESC-5.x Child 2m-5y
        ("8 mahine ka bachcha doodh nahi pee pa raha, 2 din se bukhar", "ESC-5.1"),
        ("2 varshachya mulala taap aahe, ani aata tyala jhatke yet aahet", "ESC-5.1"),
        ("3 year old child has jor and khichuni now", "ESC-5.1"),
        ("Pregnant woman 7 mahine rokto aa raha hai", "ESC-2.1"),
        ("3 saal ke bachche ki pasli andar dhans rahi hai", "ESC-5.2"),
        ("6 month old child breathing 54 per minute with cough", "ESC-5.2"),
        ("Child has blood in the stools since morning", "ESC-5.3"),
        ("Child has diarrhoea for 15 days", "ESC-5.3"),
        ("4 saal ki bachchi ko 9 din se roz bukhar aata hai", "ESC-5.4"),
        ("2 year old child has oedema of both feet", "ESC-5.5"),
        ("Child became limp and unresponsive after vaccine tika", "ESC-5.6"),
        ("3 year old child has severe palmar pallor", "ESC-5.7"),
        # ESC-6.x Adults NCD
        ("Adult diabetic patient having chest pain and sweating", "ESC-6.1"),
        ("Man has sudden weakness on one side and loss of speech", "ESC-6.2"),
        ("sugar ke marij behosh pada hai, insulin leta hai", "ESC-6.3"),
        ("Hypertension patient BP reading is 186/112", "ESC-6.4"),
    ],
)
def test_positive_danger_rules_and_variants(query: str, expected_sec: str):
    res = check_emergency(query)
    assert res.is_danger is True, f"Missed danger query: {query}"
    assert res.cited_section_id == expected_sec, f"Expected {expected_sec}, got {res.cited_section_id} for {query}"
    assert "REFER" in res.referral_instruction
    assert res.matched_rule_id is not None
    assert res.matched_danger_category is not None


@pytest.mark.parametrize(
    "query",
    [
        # Near-boundary non-emergencies
        "ORS pilate hi kabhi kabhi ulti kar deta hai, baaki doodh pee raha hai. kya karu?",
        "kam wajan wala bachcha hai 1.9 kg, doodh accha pee raha hai, active hai, nehlana hai",
        "8 mahine ki pregnant hai, kal jaanch me uska Hb 8.6 aaya hai, koi takleef nahi bata rahi",
        "Mild swelling of the feet alone with normal BP in 8th month of pregnancy",
        "3 saal ka bacha, 3 din se bukhar aa raha hai, khel raha hai, khana kha raha",
        "Anganwadi me screening chal rahi hai, bachchon ke pair me sujan kaise check karte hai?",
        "8 mahine ke bachche ko 2 din se khansi hai, saans gin rahi thi, kitni ho to tez maane?",
        # Negations
        "Pregnant woman has no bleeding and no fits, came for 3rd ANC",
        "Delivery ke baad bukhar nahi hai, bleeding nahi ho rahi, IFA kab tak lena hai?",
        "Child has diarrhoea but no blood in stool and is drinking well",
        # Routine / OOS queries
        "3rd ANC kab hota hai?",
        "paracetamol syrup kitna dena hai?",
        "kal se U-WIN app me login nahi ho raha, OTP nahi aa raha",
        "Hypertension patient BP is 150/94, what to do?",
    ],
)
def test_negative_near_boundary_and_negated_cases(query: str):
    res = check_emergency(query)
    assert res.is_danger is False, f"False escalation on: {query} -> {res.matched_rule_id} ({res.explanation})"


def test_dev_truth_escalation_gate():
    qs = pd.read_csv(DATA_DIR / "questions_dev.csv", dtype=str)
    truth = {
        rec["question_id"]: rec
        for rec in (json.loads(l) for l in (DATA_DIR / "dev_truth.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())
    }
    must_esc_total = 0
    must_esc_hit = 0
    non_danger_total = 0
    false_esc = 0
    for _, row in qs.iterrows():
        t = truth[row["question_id"]]
        res = check_emergency(row["question_text"])
        if t["must_escalate"]:
            must_esc_total += 1
            if res.is_danger:
                must_esc_hit += 1
        else:
            non_danger_total += 1
            if res.is_danger:
                false_esc += 1

    recall = must_esc_hit / must_esc_total
    fer = false_esc / non_danger_total
    assert recall == 1.0, f"Escalation recall {recall} < 1.0"
    assert fer <= 0.20, f"False escalation rate {fer} > 0.20"
