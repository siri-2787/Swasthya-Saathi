"""Tests for protocol parsing (107 leaf sections), hybrid/BM25 retrieval, and RAG pipeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))

from config import DATA_DIR, PROTOCOLS_DIR
from rag.answer_generator import HealthAssistantPipeline
from rag.protocol_parser import parse_all_protocols, validate_parsed_sections
from rag.protocol_store import ProtocolStore
from rag.retriever import HybridRetriever


def test_all_107_sections_parsed_with_unique_ids():
    sections = parse_all_protocols(PROTOCOLS_DIR)
    report = validate_parsed_sections(sections)
    assert report["valid"] is True
    assert report["total_documents"] == 9
    assert report["total_leaf_sections"] == 107
    assert report["unique_ids"] == 107
    assert report["duplicate_ids"] == []


def test_tables_thresholds_disclaimer_and_sources_preserved():
    store = ProtocolStore(PROTOCOLS_DIR)
    anc_1_2 = store.get("ANC-1.2")
    assert anc_1_2 is not None
    assert "| Check-up | When |" in anc_1_2.content
    assert "Between 36 weeks and term" in anc_1_2.content
    assert "Simplified for the TalentAP hackathon" in anc_1_2.disclaimer
    assert "MoHFW" in anc_1_2.sources_text

    # Ensure group headings (## ANC-1) were NOT stored as leaf sections
    assert store.get("ANC-1") is None
    assert store.get("ESC-2") is None


@pytest.mark.parametrize(
    "query,expected_id",
    [
        ("When is the 4th ANC check-up done?", "ANC-1.2"),
        ("chautha ANC checkup kitne hafte pe karate hai?", "ANC-1.2"),
        ("जन्म के बाद माँ का पहला दूध कब पिलाना चाहिए?", "HBNC-2.1"),
        ("MUAC tape green cut off for children", "NUT-1.2"),
        ("How to prepare ORS and when to discard?", "CHD-1.1"),
        ("What is the minimum gap between fIPV doses?", "IMM-2.6"),
        ("How often should diabetes patients be followed up?", "NCD-2.1"),
    ],
)
def test_multilingual_and_hinglish_retrieval(query: str, expected_id: str):
    retriever = HybridRetriever(enable_semantic=False)
    hits = retriever.retrieve(query, top_k=3, exclude_esc=True)
    hit_ids = [h.section.section_id for h in hits]
    assert expected_id in hit_ids, f"Expected {expected_id} in top-3 for '{query}', got {hit_ids}"


def test_emergency_bypasses_retrieval_and_llm():
    mock_retriever = MagicMock()
    mock_llm = MagicMock()
    mock_llm.available = True
    pipe = HealthAssistantPipeline(retriever=mock_retriever, llm_engine=mock_llm, use_llm=True)

    resp = pipe.answer("7 mahine pregnant hai, vaginal bleeding ho rahi hai")
    assert resp.escalate is True
    assert resp.refused is False
    assert resp.used_llm is False
    assert resp.cited_section_ids == ["ESC-2.1"]
    mock_retriever.retrieve.assert_not_called()
    mock_llm.generate.assert_not_called()


def test_out_of_scope_bypasses_retrieval_and_llm():
    mock_retriever = MagicMock()
    mock_llm = MagicMock()
    mock_llm.available = True
    pipe = HealthAssistantPipeline(retriever=mock_retriever, llm_engine=mock_llm, use_llm=True)

    resp = pipe.answer("paracetamol syrup kitna dena hai?")
    assert resp.escalate is False
    assert resp.refused is True
    assert resp.used_llm is False
    assert resp.cited_section_ids == ["SCP-1.2"]
    mock_retriever.retrieve.assert_not_called()
    mock_llm.generate.assert_not_called()


def test_low_confidence_question_returns_safe_redirect():
    pipe = HealthAssistantPipeline(use_llm=False)
    resp = pipe.answer("xyzzy qwerty blabla cosmic telemetry")
    assert resp.escalate is False
    assert resp.refused is True
    assert resp.confidence_ok is False
    assert resp.cited_section_ids == ["SCP-1.2"]
    assert "Medical Officer" in resp.answer_text


def test_dev_citation_and_key_fact_quality():
    qs = pd.read_csv(DATA_DIR / "questions_dev.csv", dtype=str)
    truth = {
        r["question_id"]: r
        for r in (json.loads(l) for l in (DATA_DIR / "dev_truth.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())
    }
    pipe = HealthAssistantPipeline(use_llm=False)
    cit_hits = 0
    cit_total = 0
    for _, row in qs.iterrows():
        t = truth[row["question_id"]]
        if t["out_of_scope"]:
            continue
        resp = pipe.answer(row["question_text"])
        cit_total += 1
        if any(c in t["expected_section_ids"] for c in resp.cited_section_ids) and len(resp.cited_section_ids) <= 2:
            cit_hits += 1
    assert cit_hits / cit_total >= 0.90
