"""Central configuration for Swasthya Saathi (Paper Comet — HC-05)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

FULL_CODE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = FULL_CODE_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
PROTOCOLS_DIR = DATA_DIR / "protocols"
MODELS_DIR = PROJECT_ROOT / "models"
VOSK_MODELS_DIR = FULL_CODE_DIR / "models" / "vosk"
PIPER_MODELS_DIR = FULL_CODE_DIR / "models" / "piper"
SUBMISSION_DIR = PROJECT_ROOT / "submission"
DB_PATH = FULL_CODE_DIR / "swasthya_saathi.db"

REFERENCE_DATE = date(2026, 10, 26)
MAX_CITATIONS = 2
MAX_ANSWER_CHARS = 400

DISCLAIMER_TEXT = (
    "This application is a clinician-assisting protocol reference tool. "
    "It does not diagnose, prescribe or replace the judgement of a qualified "
    "healthcare professional. In emergencies, follow the supplied referral "
    "protocol and contact the appropriate healthcare facility. The supplied "
    "hackathon protocols are simplified and are not for clinical use."
)
