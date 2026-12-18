"""Deterministic emergency danger-sign detection package."""

from .danger_rules import DANGER_RULES, DangerRule
from .normalizer import normalize_text
from .safety_engine import EmergencyResult, check_emergency

__all__ = [
    "DANGER_RULES",
    "DangerRule",
    "EmergencyResult",
    "check_emergency",
    "normalize_text",
]
