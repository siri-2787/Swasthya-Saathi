"""Register CSV loader and messy-data normalizer (VIS-1.4)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from config import DATA_DIR

CANONICAL_VACCINES: tuple[str, ...] = (
    "BCG", "HepB-0", "OPV-0",
    "OPV-1", "OPV-2", "OPV-3",
    "Penta-1", "Penta-2", "Penta-3",
    "RVV-1", "RVV-2", "RVV-3",
    "fIPV-1", "fIPV-2", "fIPV-3",
    "PCV-1", "PCV-2", "PCV-B",
    "MR-1", "MR-2", "OPV-B",
    "DPT-B1", "DPT-B2",
)
_VAX_KEY_MAP: dict[str, str] = {
    re.sub(r"[^a-z0-9]", "", code.lower()): code for code in CANONICAL_VACCINES
}


def normalize_vaccine_code(raw_code: str) -> str:
    """Normalize messy vaccine spellings (e.g., 'penta1', 'DPTB1', 'PENTA 1') -> canonical code."""
    key = re.sub(r"[^a-z0-9]", "", str(raw_code).strip().lower())
    return _VAX_KEY_MAP.get(key, str(raw_code).strip())


def parse_date(val: object) -> date | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "null", "na"}:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def parse_float(val: object) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_bp(val: object) -> tuple[int, int] | None:
    """Parse 'systolic/diastolic'; return None for blank or '0/0' placeholder (VIS-1.4)."""
    if val is None:
        return None
    s = str(val).strip()
    if not s or "/" not in s:
        return None
    m = re.match(r"^\s*(\d+)\s*/\s*(\d+)\s*$", s)
    if not m:
        return None
    sys_v, dia_v = int(m.group(1)), int(m.group(2))
    if sys_v <= 0 and dia_v <= 0:
        return None
    return sys_v, dia_v


def parse_dated_codes(cell: object, normalize_vax: bool = True) -> dict[str, date]:
    """Parse semicolon-separated CODE:YYYY-MM-DD entries, keeping earliest date on duplicates (VIS-1.4)."""
    out: dict[str, date] = {}
    if cell is None:
        return out
    raw = str(cell).strip()
    if not raw:
        return out
    for part in raw.split(";"):
        part = part.strip()
        if ":" not in part:
            continue
        code_raw, dt_raw = part.split(":", 1)
        dt = parse_date(dt_raw)
        if dt is None:
            continue
        code = normalize_vaccine_code(code_raw) if normalize_vax else code_raw.strip()
        if code not in out or dt < out[code]:
            out[code] = dt
    return out


def parse_date_list(cell: object) -> list[date]:
    if cell is None:
        return []
    raw = str(cell).strip()
    if not raw:
        return []
    dates = [parse_date(p) for p in raw.split(";")]
    return sorted([d for d in dates if d is not None])


def parse_int_set(cell: object) -> set[int]:
    if cell is None:
        return set()
    raw = str(cell).strip()
    if not raw:
        return set()
    out: set[int] = set()
    for p in raw.split(";"):
        p = p.strip()
        if p.isdigit():
            out.add(int(p))
    return out


@dataclass(frozen=True)
class RegisterData:
    register: pd.DataFrame
    households: pd.DataFrame
    ashas: pd.DataFrame


def load_register_data(data_dir: Path | None = None) -> RegisterData:
    ddir = data_dir or DATA_DIR
    reg = pd.read_csv(ddir / "household_register.csv", dtype=str, keep_default_na=False)
    hh = pd.read_csv(ddir / "households.csv", dtype=str, keep_default_na=False)
    ashas = pd.read_csv(ddir / "ashas.csv", dtype=str, keep_default_na=False)
    return RegisterData(register=reg, households=hh, ashas=ashas)
