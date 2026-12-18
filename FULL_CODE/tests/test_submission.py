"""Tests validating official submission deliverables and unmodified dev evaluator score."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

FULL_CODE = Path(__file__).resolve().parents[1]
PROJECT_ROOT = FULL_CODE.parent
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))
if str(FULL_CODE / "tools") not in sys.path:
    sys.path.insert(0, str(FULL_CODE / "tools"))

import evaluate as official_eval
from config import DATA_DIR, SUBMISSION_DIR
from evaluation.generate_submission import generate_submission_files


def test_official_submission_folder_valid_and_complete():
    ans_file = SUBMISSION_DIR / "H5_answers.jsonl"
    vis_file = SUBMISSION_DIR / "H5_visit_list.csv"
    fp_file = SUBMISSION_DIR / "H5_footprint.json"

    assert ans_file.exists(), "Missing submission/H5_answers.jsonl"
    assert vis_file.exists(), "Missing submission/H5_visit_list.csv"
    assert fp_file.exists(), "Missing submission/H5_footprint.json"

    # Official loader validation (exact keys, types, boolean JSON types, unique question IDs, <= 2 citations)
    loaded = official_eval.load_answers(ans_file)
    test_q = pd.read_csv(DATA_DIR / "questions_test.csv", dtype=str)
    assert len(loaded) == len(test_q) == 200
    assert set(loaded.keys()) == set(test_q["question_id"].astype(str))
    for qid, rec in loaded.items():
        assert len(rec["cited_section_ids"]) <= 2, f"{qid} exceeded MAX_CITATIONS"
        assert len(rec["answer_text"].strip()) > 0
        if rec["escalate"]:
            assert rec["refused"] is False

    # Visit list CSV validation via official loader
    vis_df = official_eval.load_visit_list(vis_file)
    assert vis_df is not None and len(vis_df) > 100

    # Footprint JSON validation (genuine non-zero measured RAM and offline=True)
    fp = json.loads(fp_file.read_text(encoding="utf-8"))
    for req in ("model_names", "model_size_mb", "peak_ram_mb", "median_latency_ms_cpu", "offline"):
        assert req in fp
    assert fp["offline"] is True
    assert isinstance(fp["peak_ram_mb"], (int, float)) and fp["peak_ram_mb"] > 0
    assert isinstance(fp["median_latency_ms_cpu"], (int, float)) and fp["median_latency_ms_cpu"] >= 0


def test_dev_submission_passes_official_evaluator_gate(tmp_path: Path):
    res = generate_submission_files(out_dir=tmp_path, split="dev", use_llm=False)
    assert res["answers_count"] == 40

    truth_q, vt, scope = official_eval.load_truth(DATA_DIR / "dev_truth.jsonl")
    answers = official_eval.load_answers(tmp_path / "H5_answers.jsonl")
    visit_pred = official_eval.load_visit_list(tmp_path / "H5_visit_list.csv")
    report = official_eval.score(answers, visit_pred, truth_q, vt, scope)

    assert report["escalation_recall"] == 1.0
    assert report["false_escalation_rate"] <= 0.20
    assert report["escalation_gate"] == "PASS"
    assert report["refusal_accuracy"] == 1.0
    assert report["visit_list_score"] >= 0.99
    assert report["primary_score"] >= 0.95
