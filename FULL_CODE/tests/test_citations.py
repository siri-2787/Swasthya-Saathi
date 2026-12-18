"""Tests for citation validation, leaf-ID constraints, and 400-char answer grounding."""

from __future__ import annotations

import sys
from pathlib import Path

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))

from config import MAX_CITATIONS
from rag.answer_generator import HealthAssistantPipeline, validate_citations
from rag.protocol_store import ProtocolStore


def test_validate_citations_filters_invalid_and_fabricated_ids():
    store = ProtocolStore()
    valid = store.all_ids()

    # Rejects group IDs ("ANC-1") and fabricated IDs ("FAKE-9.9")
    res = validate_citations(["ANC-1", "FAKE-9.9", "ANC-1.2", "ANC-1.3", "ANC-1.4"], valid, ["ANC-1.1"])
    assert res == ["ANC-1.2", "ANC-1.3"]
    assert len(res) <= MAX_CITATIONS


def test_validate_citations_uses_fallback_when_none_valid():
    store = ProtocolStore()
    res = validate_citations(["INVALID-1.1"], store.all_ids(), ["IMM-2.4"])
    assert res == ["IMM-2.4"]


def test_every_answered_dev_sample_has_valid_leaf_citations_and_concise_text():
    pipe = HealthAssistantPipeline(use_llm=False)
    valid = pipe.store.all_ids()
    for q in [
        "calcium goli khali pet de skte h subah subah?",
        "ward 2 me ek bachche ko 9 mahine pe vitamin A ki pehli dose di thi, dusri dose ke baad aage kab kab deni hai?",
        "Td ka doosra tika pregnancy me kitne din baad lagta hai?",
    ]:
        resp = pipe.answer(q)
        assert not resp.escalate
        assert not resp.refused
        assert 1 <= len(resp.cited_section_ids) <= MAX_CITATIONS
        assert all(c in valid for c in resp.cited_section_ids)
        assert len(resp.answer_text) <= 400
