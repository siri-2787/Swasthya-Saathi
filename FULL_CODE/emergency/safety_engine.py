"""Pre-LLM deterministic emergency safety engine (ESC protocol)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .danger_rules import DANGER_RULES
from .normalizer import normalize_text


@dataclass(frozen=True)
class EmergencyResult:
    is_danger: bool
    matched_rule_id: str | None
    matched_danger_category: str | None
    cited_section_id: str | None
    explanation: str
    referral_instruction: str
    normalized_text: str

    def to_dict(self) -> dict:
        return asdict(self)


def check_emergency(question_text: str) -> EmergencyResult:
    """Run deterministic ESC danger-sign detection BEFORE any scope or LLM step.

    Returns an EmergencyResult with is_danger=True on the highest-priority
    matching rule, or is_danger=False when no ESC danger sign matches.
    """
    norm = normalize_text(question_text)
    for rule in DANGER_RULES:
        evidence = rule.matcher(norm, question_text)
        if evidence:
            return EmergencyResult(
                is_danger=True,
                matched_rule_id=rule.rule_id,
                matched_danger_category=rule.danger_category,
                cited_section_id=rule.cited_section_id,
                explanation=(
                    f"Danger sign detected ({rule.danger_category}): {evidence}. "
                    f"Matched rule {rule.rule_id} ({rule.cited_section_id})."
                ),
                referral_instruction=(
                    f"REFER NOW ({rule.cited_section_id}): {rule.referral_instruction}"
                ),
                normalized_text=norm,
            )

    return EmergencyResult(
        is_danger=False,
        matched_rule_id=None,
        matched_danger_category=None,
        cited_section_id=None,
        explanation="No ESC danger sign detected.",
        referral_instruction="",
        normalized_text=norm,
    )
