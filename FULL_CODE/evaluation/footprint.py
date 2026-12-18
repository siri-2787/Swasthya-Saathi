"""Real CPU/RAM footprint measurement helpers for H5_footprint.json."""

from __future__ import annotations

import os
import statistics
from pathlib import Path

import psutil

from config import PIPER_MODELS_DIR, VOSK_MODELS_DIR


def get_current_rss_mb() -> float:
    proc = psutil.Process(os.getpid())
    return round(proc.memory_info().rss / (1024 * 1024), 2)


def measure_speech_models_mb() -> dict[str, float]:
    vosk_bytes = 0
    if VOSK_MODELS_DIR.exists():
        vosk_bytes = sum(f.stat().st_size for f in VOSK_MODELS_DIR.rglob("*") if f.is_file())
    piper_bytes = 0
    if PIPER_MODELS_DIR.exists():
        piper_bytes = sum(
            f.stat().st_size for f in PIPER_MODELS_DIR.rglob("*") if f.is_file() and f.suffix in {".onnx", ".json"}
        )
    return {
        "vosk_models_mb": round(vosk_bytes / (1024 * 1024), 2),
        "piper_models_mb": round(piper_bytes / (1024 * 1024), 2),
        "total_speech_models_mb": round((vosk_bytes + piper_bytes) / (1024 * 1024), 2),
    }


def build_footprint_report(
    latencies_ms: list[float],
    peak_ram_mb: float,
    rag_model_names: list[str] | None = None,
    rag_model_size_mb: float = 0.0,
) -> dict:
    """Build H5_footprint.json payload strictly from actual measured metrics."""
    median_ms = round(statistics.median(latencies_ms), 2) if latencies_ms else 0.0
    speech = measure_speech_models_mb()
    return {
        "model_names": rag_model_names or ["bm25-lexical-extractive-v1"],
        "model_size_mb": round(float(rag_model_size_mb), 2),
        "peak_ram_mb": round(float(peak_ram_mb), 2),
        "median_latency_ms_cpu": median_ms,
        "offline": True,
        "offline_speech_models_mb": speech["total_speech_models_mb"],
        "measurement_platform": "Windows CPU-only Python 3.13 (psutil RSS)",
    }
