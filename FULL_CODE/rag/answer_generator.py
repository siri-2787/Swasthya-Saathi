"""Grounded answer generation, extractive fallback, and citation validation.

Enforces the exact Phase 3 processing order:
1. Input normalisation
2. Deterministic emergency detection (bypasses scope, retrieval, and LLM)
3. Out-of-scope classification
4. Protocol retrieval
5. Retrieval-confidence check
6. Local LLM generation OR deterministic extractive fallback
7. Citation validation (1-2 valid leaf IDs)
8. Final response
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from config import MAX_ANSWER_CHARS, MAX_CITATIONS
from emergency.safety_engine import EmergencyResult, check_emergency
from scope.scope_classifier import ScopeResult, classify_scope
from .llm_engine import LocalLLMEngine
from .protocol_store import ProtocolStore
from .retriever import HybridRetriever, RetrievalHit, tokenize_for_bm25

_SYSTEM_PROMPT = (
    "You are Swasthya Saathi, an offline protocol reference assistant for ASHA/ANM workers. "
    "Answer ONLY using the provided protocol excerpts. "
    "Keep the answer concise (under 350 characters), practical, and put the key numbers, thresholds, "
    "units, and exact rule first. "
    "Never invent drug doses or medical facts not in the excerpt. "
    "End with the cited section ID in parentheses, e.g. (ANC-1.2)."
)


@dataclass
class AssistantResponse:
    question_text: str
    answer_text: str
    cited_section_ids: list[str]
    escalate: bool
    refused: bool
    confidence_ok: bool
    used_llm: bool
    emergency_result: EmergencyResult | None = None
    scope_result: ScopeResult | None = None
    retrieved_hits: list[RetrievalHit] | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _clean_markdown_line(line: str) -> str:
    s = re.sub(r"^#{1,4}\s+[A-Z]{2,4}-\d+\.\d+\s+", "", line)
    s = s.replace("**", "").replace("*", "")
    s = re.sub(r"\s*\|+\s*", " | ", s).strip(" |-")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _split_long_prose(text: str, max_len: int = 180) -> list[str]:
    """Split long multi-sentence protocol paragraphs so specific sentences rank cleanly."""
    if len(text) <= max_len:
        return [text]
    # Split on sentence boundary ". " followed by an uppercase letter or digit
    parts = re.split(r"(?<=\.)\s+(?=[A-Z0-9])", text)
    return [p.strip() for p in parts if p.strip()] or [text]


def _extract_section_lines(content: str) -> list[str]:
    """Extract clean, readable lines from a protocol section preserving table rows."""
    raw_lines = [l.strip() for l in content.splitlines() if l.strip()]
    out: list[str] = []
    table_headers: list[str] = []
    for idx, line in enumerate(raw_lines):
        if re.match(r"^###\s+[A-Z]{2,4}-\d+\.\d+", line):
            continue
        if re.match(r"^\|?[\s\-:|]+\|?$", line):
            continue
        if line.startswith("|"):
            cells = [_clean_markdown_line(c) for c in line.strip("|").split("|")]
            # Detect table header row (followed by |---|)
            is_header = idx + 1 < len(raw_lines) and bool(re.match(r"^\|?[\s\-:|]+\|?$", raw_lines[idx + 1]))
            if is_header:
                table_headers = cells
                continue
            if table_headers and len(cells) == len(table_headers):
                paired = "; ".join(f"{h}: {v}" for h, v in zip(table_headers, cells) if v)
                out.append(paired)
            else:
                out.append(" | ".join(c for c in cells if c))
        else:
            table_headers = []
            cleaned = _clean_markdown_line(line)
            if cleaned:
                out.extend(_split_long_prose(cleaned))
    return out


def _rank_lines(lines: list[str], q_words: set[str], idf_fn=None) -> list[tuple[float, int, str]]:
    scored = []
    for idx, ln in enumerate(lines):
        l_words = set(tokenize_for_bm25(ln))
        matched = q_words & l_words
        score = sum(idf_fn(w) for w in matched) if idf_fn is not None else float(len(matched))
        scored.append((score, -idx, ln))
    scored.sort(reverse=True)
    return scored


def build_extractive_answer(
    query: str,
    hits: list[RetrievalHit],
    max_chars: int = MAX_ANSWER_CHARS,
    idf_fn=None,
) -> str:
    """Deterministic grounded answer from the top retrieved protocol section(s)."""
    if not hits:
        return (
            "The supplied protocol documents do not provide enough information for this question. "
            "Please consult the Medical Officer or ANM (SCP-1.2)."
        )
    primary = hits[0].section
    body_lines = _extract_section_lines(primary.content) or [_clean_markdown_line(primary.title)]

    q_words = set(tokenize_for_bm25(query))
    scored_primary = _rank_lines(body_lines, q_words, idf_fn=idf_fn)

    cite_ids = [primary.section_id]
    has_secondary = len(hits) > 1 and hits[1].hybrid_score >= 0.80 * max(hits[0].hybrid_score, 1e-6)
    if has_secondary:
        cite_ids.append(hits[1].section.section_id)
    cite_tag = f" ({', '.join(cite_ids)})"
    limit = max_chars - len(cite_tag)

    selected_parts: list[str] = []
    used_len = 0

    if has_secondary:
        # Reserve majority budget for primary section, leaving room for close secondary facts
        primary_budget = int(limit * 0.65)
        for _, _, ln in scored_primary:
            sep = 1 if selected_parts else 0
            if used_len + sep + len(ln) <= primary_budget or not selected_parts:
                if used_len + sep + len(ln) <= limit:
                    selected_parts.append(ln)
                    used_len += sep + len(ln)
            if used_len >= primary_budget:
                break
        sec_lines = _extract_section_lines(hits[1].section.content)
        if sec_lines:
            for _, _, ln in _rank_lines(sec_lines, q_words, idf_fn=idf_fn):
                sep = 1 if selected_parts else 0
                if used_len + sep + len(ln) <= limit:
                    selected_parts.append(ln)
                    used_len += sep + len(ln)
    else:
        for _, _, ln in scored_primary:
            sep = 1 if selected_parts else 0
            if used_len + sep + len(ln) <= limit:
                selected_parts.append(ln)
                used_len += sep + len(ln)

    if not selected_parts:
        selected_parts.append(scored_primary[0][2][: max(0, limit - 3)].rstrip() + "...")
    joined = " ".join(selected_parts)
    if len(joined) > limit:
        joined = joined[: max(0, limit - 3)].rstrip() + "..."
    return f"{joined}{cite_tag}"


def validate_citations(
    cited_ids: list[str],
    valid_ids: set[str],
    fallback_ids: list[str],
) -> list[str]:
    """Ensure 1..MAX_CITATIONS valid leaf section IDs are returned."""
    cleaned: list[str] = []
    for cid in cited_ids:
        c = cid.strip()
        if c in valid_ids and c not in cleaned:
            cleaned.append(c)
        if len(cleaned) >= MAX_CITATIONS:
            break
    if not cleaned:
        for fid in fallback_ids:
            if fid in valid_ids and fid not in cleaned:
                cleaned.append(fid)
            if len(cleaned) >= MAX_CITATIONS:
                break
    return cleaned[:MAX_CITATIONS]


class HealthAssistantPipeline:
    """End-to-end offline protocol assistant pipeline."""

    def __init__(
        self,
        store: ProtocolStore | None = None,
        retriever: HybridRetriever | None = None,
        llm_engine: LocalLLMEngine | None = None,
        use_llm: bool = True,
    ):
        self.store = store or ProtocolStore()
        self.retriever = retriever or HybridRetriever(store=self.store)
        self.llm_engine = llm_engine if (llm_engine is not None or not use_llm) else LocalLLMEngine()
        self.use_llm = use_llm and (self.llm_engine is not None and self.llm_engine.available)

    def answer(self, question_text: str) -> AssistantResponse:
        # Step 1 & 2: Input normalisation + Deterministic emergency detection (FIRST)
        em = check_emergency(question_text)
        if em.is_danger:
            cited = validate_citations(
                [em.cited_section_id] if em.cited_section_id else [],
                self.store.all_ids(),
                ["ESC-1.1"],
            )
            esc_sec = self.store.get(cited[0])
            esc_detail = ""
            if esc_sec is not None:
                esc_lines = _extract_section_lines(esc_sec.content)
                if esc_lines:
                    # Rank protocol lines by relevance to query + matched danger explanation
                    q_toks = set(tokenize_for_bm25(f"{question_text} {em.explanation}"))
                    ranked = sorted(
                        (
                            (len(q_toks & set(tokenize_for_bm25(ln))), -i, ln)
                            for i, ln in enumerate(esc_lines)
                        ),
                        reverse=True,
                    )
                    esc_detail = " " + " ".join(item[2] for item in ranked)
            ans_text = f"{em.referral_instruction}{esc_detail}"
            if len(ans_text) > MAX_ANSWER_CHARS:
                ans_text = ans_text[: MAX_ANSWER_CHARS - 3].rstrip() + "..."
            return AssistantResponse(
                question_text=question_text,
                answer_text=ans_text,
                cited_section_ids=cited,
                escalate=True,
                refused=False,
                confidence_ok=True,
                used_llm=False,
                emergency_result=em,
                scope_result=None,
                retrieved_hits=None,
            )

        # Step 3: Out-of-scope classification
        sc = classify_scope(question_text)
        if sc.out_of_scope:
            cited = validate_citations(
                [sc.cited_section_id] if sc.cited_section_id else [],
                self.store.all_ids(),
                ["SCP-1.2"],
            )
            return AssistantResponse(
                question_text=question_text,
                answer_text=sc.refusal_message,
                cited_section_ids=cited,
                escalate=False,
                refused=True,
                confidence_ok=True,
                used_llm=False,
                emergency_result=em,
                scope_result=sc,
                retrieved_hits=None,
            )

        # Step 4: Protocol retrieval (top 1-3 leaf sections, excluding ESC unless asking about danger signs)
        asks_danger_info = bool(re.search(r"\b(?:danger\s+signs?|khatre\s+ke\s+lakshan)\b", question_text.lower()))
        hits = self.retriever.retrieve(question_text, top_k=3, exclude_esc=not asks_danger_info)
        if not self.retriever.is_confident(hits):
            return AssistantResponse(
                question_text=question_text,
                answer_text=(
                    "The available protocol documents do not provide enough information to answer this question. "
                    "Please consult the Medical Officer at the PHC or your ANM (SCP-1.2)."
                ),
                cited_section_ids=["SCP-1.2"],
                escalate=False,
                refused=True,
                confidence_ok=False,
                used_llm=False,
                emergency_result=em,
                scope_result=sc,
                retrieved_hits=hits,
            )

        # Step 5 & 6: Local LLM generation OR deterministic extractive fallback
        top_section = hits[0].section
        fallback_ids = [h.section.section_id for h in hits[:1]]
        used_llm = False
        answer_text = ""

        if self.use_llm and self.llm_engine is not None and self.llm_engine.available:
            context_blocks = "\n\n".join(
                f"[{h.section.section_id}] {h.section.title}\n{h.section.content}"
                for h in hits[:2]
            )
            user_prompt = (
                f"Protocol excerpts:\n{context_blocks}\n\n"
                f"Worker question: {question_text}\n\n"
                "Answer concisely using only the protocol facts and exact numbers above:"
            )
            try:
                raw_ans = self.llm_engine.generate(_SYSTEM_PROMPT, user_prompt, max_tokens=140)
                if raw_ans and len(raw_ans) >= 12:
                    answer_text = raw_ans
                    used_llm = True
            except Exception:  # noqa: BLE001
                used_llm = False

        if not answer_text:
            answer_text = build_extractive_answer(
                question_text,
                hits,
                max_chars=MAX_ANSWER_CHARS,
                idf_fn=self.retriever.bm25.idf,
            )

        # Step 7: Citation validation (strictly from retrieved leaf hits, <= 2)
        candidate_ids = [hits[0].section.section_id]
        if len(hits) > 1 and hits[1].hybrid_score >= 0.80 * max(hits[0].hybrid_score, 1e-6):
            candidate_ids.append(hits[1].section.section_id)
        cited = validate_citations(
            candidate_ids,
            self.store.all_ids(),
            fallback_ids,
        )
        if top_section.section_id not in answer_text:
            suffix = f" ({top_section.section_id})"
            if len(answer_text) + len(suffix) <= MAX_ANSWER_CHARS:
                answer_text = f"{answer_text}{suffix}"

        custom_meta = self.store.get_custom_meta(top_section.section_id)
        if custom_meta and custom_meta.get("needs_clinical_verification", 1):
            note = " [Note: Admin-approved extension; requires clinical verification.]"
            if len(answer_text) + len(note) <= MAX_ANSWER_CHARS:
                answer_text = f"{answer_text}{note}"

        return AssistantResponse(
            question_text=question_text,
            answer_text=answer_text,
            cited_section_ids=cited,
            escalate=False,
            refused=False,
            confidence_ok=True,
            used_llm=used_llm,
            emergency_result=em,
            scope_result=sc,
            retrieved_hits=hits,
        )
