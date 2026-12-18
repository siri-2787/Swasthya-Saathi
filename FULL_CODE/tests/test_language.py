"""Tests for safe multilingual rendering (EN, HI, TE) and safety preservation."""

from __future__ import annotations

import sys
from pathlib import Path

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))

from backend.api import SwasthyaSaathiAPI
from language.translator import LanguageCode, render_multilingual_response


def test_multilingual_preserves_citations_numbers_and_emergency():
    api = SwasthyaSaathiAPI(use_llm=False)

    # 1. Emergency question across EN, HI, TE
    ta_esc = api.ask("A woman in her eighth month of pregnancy has vaginal bleeding.", log_to_db=False)
    assert ta_esc.response.escalate is True
    for lang in (LanguageCode.EN, LanguageCode.HI, LanguageCode.TE):
        tr = render_multilingual_response(
            ta_esc.response.answer_text,
            ta_esc.response.cited_section_ids,
            target_language=lang,
            escalate=True,
            refused=False,
        )
        assert tr.preserved_citations == ["ESC-2.1"]
        assert "108" in tr.rendered_text
        assert "REFER NOW" in tr.rendered_text

    # 2. Out-of-scope refusal across EN, HI, TE
    ta_oos = api.ask("What dose of antibiotic should I give a child?", log_to_db=False)
    assert ta_oos.response.refused is True
    for lang in (LanguageCode.EN, LanguageCode.HI, LanguageCode.TE):
        tr = render_multilingual_response(
            ta_oos.response.answer_text,
            ta_oos.response.cited_section_ids,
            target_language=lang,
            escalate=False,
            refused=True,
        )
        assert tr.preserved_citations == ["SCP-1.2"]

    # 3. Grounded protocol answer preserves numbers ("36") and safe fallback notice
    ta_ans = api.ask("chautha ANC checkup kitne hafte pe karate hai?", log_to_db=False)
    assert not ta_ans.response.escalate and not ta_ans.response.refused
    tr_hi = render_multilingual_response(
        ta_ans.response.answer_text,
        ta_ans.response.cited_section_ids,
        target_language=LanguageCode.HI,
        escalate=False,
        refused=False,
    )
    assert "36" in tr_hi.rendered_text
    assert tr_hi.preserved_citations == ta_ans.response.cited_section_ids
    assert tr_hi.full_translation_available is False
