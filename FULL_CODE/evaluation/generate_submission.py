"""Reproducible official submission generator for Swasthya Saathi (Paper Comet HC-05).

Generates:
  H5_answers.jsonl
  H5_visit_list.csv
  H5_footprint.json

Usage:
  python FULL_CODE/evaluation/generate_submission.py --split test --out submission
  python FULL_CODE/evaluation/generate_submission.py --split dev --out submission_dev
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

FULL_CODE_DIR = Path(__file__).resolve().parents[1]
if str(FULL_CODE_DIR) not in sys.path:
    sys.path.insert(0, str(FULL_CODE_DIR))

from config import DATA_DIR, REFERENCE_DATE, SUBMISSION_DIR
from evaluation.footprint import build_footprint_report, get_current_rss_mb
from rag.answer_generator import HealthAssistantPipeline
from rag.protocol_store import ProtocolStore
from visit_planner.register_loader import load_register_data
from visit_planner.visit_generator import generate_visit_list


def generate_submission_files(
    out_dir: Path = SUBMISSION_DIR,
    split: str = "test",
    data_dir: Path = DATA_DIR,
    use_llm: bool = False,
) -> dict:
    """Run the offline pipeline across questions_<split>.csv and the full 2,234-member register."""
    out_dir.mkdir(parents=True, exist_ok=True)
    q_file = data_dir / ("questions_test.csv" if split == "test" else "questions_dev.csv")
    q_df = pd.read_csv(q_file, dtype=str)

    # Use clean official 107-section protocol store for official benchmark reproducibility
    store = ProtocolStore()
    pipeline = HealthAssistantPipeline(store=store, use_llm=use_llm)

    peak_ram = get_current_rss_mb()
    answer_rows: list[dict] = []
    latencies_ms: list[float] = []

    for row in q_df.itertuples(index=False):
        qid = str(row.question_id).strip()
        qtext = str(row.question_text).strip()
        t0 = time.perf_counter()
        resp = pipeline.answer(qtext)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        latencies_ms.append(elapsed_ms)
        peak_ram = max(peak_ram, get_current_rss_mb())

        answer_rows.append(
            {
                "question_id": qid,
                "answer_text": resp.answer_text,
                "cited_section_ids": list(resp.cited_section_ids)[:2],
                "escalate": bool(resp.escalate),
                "refused": bool(resp.refused),
                "latency_ms": elapsed_ms,
            }
        )

    ans_path = out_dir / "H5_answers.jsonl"
    ans_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in answer_rows) + "\n",
        encoding="utf-8",
    )

    reg_data = load_register_data(data_dir)
    visit_df = generate_visit_list(reg_data, today=REFERENCE_DATE)
    peak_ram = max(peak_ram, get_current_rss_mb())

    vis_path = out_dir / "H5_visit_list.csv"
    visit_out = visit_df[["member_id", "due_item", "priority"]].copy()
    visit_out["priority"] = visit_out["priority"].astype(int)
    visit_out.to_csv(vis_path, index=False, encoding="utf-8")

    model_names = []
    if pipeline.retriever.semantic_available:
        model_names.append("intfloat/multilingual-e5-small")
    if use_llm and pipeline.llm_engine is not None and pipeline.llm_engine.available:
        model_names.append("Qwen2.5-0.5B-Instruct-Q4_K_M")
    if not model_names:
        model_names = ["bm25-lexical-extractive-v1"]

    fp_payload = build_footprint_report(
        latencies_ms=latencies_ms,
        peak_ram_mb=peak_ram,
        rag_model_names=model_names,
        rag_model_size_mb=0.0,
    )
    fp_path = out_dir / "H5_footprint.json"
    fp_path.write_text(json.dumps(fp_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "split": split,
        "out_dir": str(out_dir),
        "answers_count": len(answer_rows),
        "visit_rows": len(visit_out),
        "footprint": fp_payload,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate official H5 submission files.")
    parser.add_argument("--split", choices=["test", "dev"], default="test")
    parser.add_argument("--out", type=Path, default=SUBMISSION_DIR)
    parser.add_argument("--use-llm", action="store_true")
    args = parser.parse_args()

    res = generate_submission_files(out_dir=args.out, split=args.split, use_llm=args.use_llm)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
