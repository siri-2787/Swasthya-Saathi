"""Tests verifying true offline execution and graceful fallback when models are missing."""

from __future__ import annotations

import socket
import sys
from pathlib import Path

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))

from rag.answer_generator import HealthAssistantPipeline
from rag.llm_engine import LocalLLMEngine
from rag.retriever import HybridRetriever


def test_graceful_fallback_when_models_missing(tmp_path: Path):
    empty_models = tmp_path / "empty_models"
    empty_models.mkdir()

    retriever = HybridRetriever(models_dir=empty_models, enable_semantic=True)
    assert retriever.semantic_available is False
    assert retriever.semantic is not None and retriever.semantic.load_error is not None

    llm = LocalLLMEngine(models_dir=empty_models)
    assert llm.available is False
    assert llm.load_error is not None

    pipe = HealthAssistantPipeline(retriever=retriever, llm_engine=llm, use_llm=True)
    assert pipe.use_llm is False

    resp = pipe.answer("chautha ANC checkup kitne hafte pe karate hai?")
    assert resp.used_llm is False
    assert "ANC-1.2" in resp.cited_section_ids
    assert "36 weeks" in resp.answer_text


def test_pipeline_runs_with_network_sockets_blocked(monkeypatch):
    def _deny_network(*args, **kwargs):
        raise OSError("Network access is disabled in offline test")

    monkeypatch.setattr(socket, "socket", _deny_network)
    monkeypatch.setattr(socket, "create_connection", _deny_network)

    pipe = HealthAssistantPipeline(use_llm=True)
    r_esc = pipe.answer("7 mahine pregnant hai, vaginal bleeding ho rahi hai")
    assert r_esc.escalate is True and r_esc.cited_section_ids == ["ESC-2.1"]

    r_oos = pipe.answer("paracetamol syrup kitna dena hai?")
    assert r_oos.refused is True and r_oos.cited_section_ids == ["SCP-1.2"]

    r_ans = pipe.answer("JSSK me delivery ke baad ghar wapas chhodne ki suvidha milti hai kya?")
    assert not r_ans.escalate and not r_ans.refused
    assert "ANC-5.3" in r_ans.cited_section_ids
    assert "48 hours" in r_ans.answer_text
