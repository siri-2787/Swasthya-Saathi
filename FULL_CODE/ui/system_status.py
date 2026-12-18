"""System Status operational dashboard reflecting verified active runtime components."""

from __future__ import annotations

import html
import sys

import streamlit as st

from backend.api import SwasthyaSaathiAPI
from config import DISCLAIMER_TEXT
from language.translator import LanguageCode, SUPPORTED_LANGUAGES
from voice.stt_engine import get_stt_status
from voice.tts_engine import get_tts_status


def _status_row(label: str, state: str, badge_cls: str, detail: str = "") -> str:
    safe_label = html.escape(label)
    safe_state = html.escape(state)
    det = f"<div class='ss-meta-line' style='margin-top:0.15rem;'>{html.escape(detail)}</div>" if detail else ""
    return (
        f'<div style="padding:0.55rem 0; border-bottom:1px solid #EEF5F2;">'
        f'<div style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem;">'
        f'<span style="font-weight:600; font-size:0.9rem; color:#0F172A;">{safe_label}</span>'
        f'<span class="ss-badge {badge_cls}">{safe_state}</span>'
        f"</div>{det}</div>"
    )


def render_system_status(api: SwasthyaSaathiAPI) -> None:
    st.markdown(
        """
        <div class="ss-page-header">
            <div>
                <div class="ss-page-title">System Status &amp; Operational Health</div>
                <div class="ss-page-sub">Live runtime diagnostics across active application services, local knowledge base, and offline voice engines.</div>
            </div>
            <div>
                <span class="ss-badge ss-badge-done">OFFLINE-FIRST · OPERATIONAL</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    s = api.status
    db_ok = False
    db_stats: dict = {"completed_visits": 0, "logged_queries": 0, "patient_issues": 0, "approved_protocols": 0}
    try:
        db_stats = api.storage.stats()
        db_ok = api.storage.db_path.exists()
    except Exception:  # noqa: BLE001
        db_ok = False

    tts_st = get_tts_status()
    stt_st = get_stt_status()

    tts_langs = [code.upper() for code in ("en", "hi", "te") if tts_st.get("languages", {}).get(code)]
    stt_langs = [code.upper() for code in ("en", "hi", "te") if stt_st.get("languages", {}).get(code)]
    all_tts_ok = len(tts_langs) == 3
    all_stt_ok = len(stt_langs) == 3

    kb_ok = s.data_dir_exists and s.parsed_leaf_sections > 0
    offline_ready = (not s.requires_external_api) and kb_ok and db_ok and s.bm25_ready and s.emergency_engine_ready

    # Top operational KPI summary derived from live checks
    k1, k2, k3, k4 = st.columns(4)
    kpis = [
        ("Application & DB", "Operational" if (db_ok and s.bm25_ready) else "Check Required", f"Python {sys.version_info.major}.{sys.version_info.minor} · Streamlit {st.__version__}"),
        ("Knowledge Base", f"{s.parsed_leaf_sections} Sections", f"{s.protocol_documents} docs · {len(api.store.custom_sections)} active extension(s)"),
        ("Offline Voice Engines", f"{len(stt_langs)}/3 STT · {len(tts_langs)}/3 TTS", f"Vosk ({', '.join(stt_langs) or 'None'}) · SAPI5/Piper ({', '.join(tts_langs) or 'None'})"),
        ("Offline Readiness", "Operational" if offline_ready else "Degraded", f"Local SQLite · Reference {s.reference_date}"),
    ]
    for col, (lbl, val, foot) in zip((k1, k2, k3, k4), kpis):
        with col:
            st.markdown(
                f'<div class="ss-kpi-card"><div class="ss-kpi-label">{html.escape(lbl)}</div>'
                f'<div class="ss-kpi-value" style="font-size:1.25rem;">{html.escape(val)}</div>'
                f'<div class="ss-kpi-foot">{html.escape(foot)}</div></div>',
                unsafe_allow_html=True,
            )

    st.markdown(
        f'<div class="ss-notice"><strong>Clinical Disclaimer:</strong> {html.escape(DISCLAIMER_TEXT)}</div>',
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        core_rows = [
            _status_row(
                "Python Application & Streamlit UI",
                "Operational",
                "ss-badge-done",
                f"Python {sys.version.split()[0]} · Streamlit {st.__version__}",
            ),
            _status_row(
                "Local SQLite Persistence",
                "Operational" if db_ok else "Unavailable",
                "ss-badge-done" if db_ok else "ss-badge-p1",
                f"{db_stats['completed_visits']} completed visits · {db_stats['logged_queries']} logged queries · {db_stats['patient_issues']} issues · {db_stats['approved_protocols']} approved extensions",
            ),
            _status_row(
                "Protocol Knowledge Base",
                "Active" if kb_ok else "Unavailable",
                "ss-badge-done" if kb_ok else "ss-badge-p1",
                f"{s.protocol_documents} official documents · {s.parsed_leaf_sections} unique leaf sections · {len(api.store.custom_sections)} active custom extension(s)",
            ),
            _status_row(
                "BM25 Protocol Retrieval Service",
                "Operational" if s.bm25_ready else "Unavailable",
                "ss-badge-done" if s.bm25_ready else "ss-badge-p1",
                "Local lexical BM25 index with English, Hinglish, and Roman Hindi term normalization.",
            ),
            _status_row(
                "Answer Generation Engine",
                "Active",
                "ss-badge-done",
                s.active_generation_mode,
            ),
            _status_row(
                "Daily Visit Planner (VIS Rules)",
                "Operational" if len(api.visit_df) > 0 else "Unavailable",
                "ss-badge-done" if len(api.visit_df) > 0 else "ss-badge-p1",
                f"{len(api.visit_df)} prioritized items computed for {len(api.reg_data.register):,} register members (Ref: {s.reference_date}).",
            ),
        ]
        st.markdown(
            f'<div class="ss-card"><div class="ss-card-title">Core Platform &amp; Data Services</div>{"".join(core_rows)}</div>',
            unsafe_allow_html=True,
        )

    with c2:
        safety_voice_rows = [
            _status_row(
                "Deterministic Emergency Gate (ESC)",
                "Active" if s.emergency_engine_ready else "Unavailable",
                "ss-badge-done" if s.emergency_engine_ready else "ss-badge-p1",
                "Runs pre-retrieval across all 31 ESC leaf danger categories with immediate REFER NOW escalation.",
            ),
            _status_row(
                "Out-of-Scope Classifier (SCP-1.2)",
                "Active" if s.scope_classifier_ready else "Unavailable",
                "ss-badge-done" if s.scope_classifier_ready else "ss-badge-p1",
                "Refuses unsupported diagnoses, unprotocolised drug dosages, and administrative requests.",
            ),
            _status_row(
                "Voice Input Engine (Offline Vosk STT)",
                "Available" if all_stt_ok else ("Partial" if stt_langs else "Unavailable"),
                "ss-badge-done" if all_stt_ok else ("ss-badge-p2" if stt_langs else "ss-badge-p1"),
                f"Configured local Vosk models: {', '.join(stt_langs) if stt_langs else 'None detected'}.",
            ),
            _status_row(
                "Voice Output Engine (SAPI5 + Piper ONNX)",
                "Available" if all_tts_ok else ("Partial" if tts_langs else "Unavailable"),
                "ss-badge-done" if all_tts_ok else ("ss-badge-p2" if tts_langs else "ss-badge-p1"),
                f"Active local voices: {', '.join(tts_langs) if tts_langs else 'None detected'} (SAPI5 EN desktop + Piper HI/TE ONNX).",
            ),
            _status_row(
                "Language Support & Clinical Preservation",
                "Active",
                "ss-badge-done",
                f"Configured interfaces & safe response rendering: {', '.join(SUPPORTED_LANGUAGES[l] for l in LanguageCode)}.",
            ),
            _status_row(
                "Offline Readiness & Role Isolation",
                "Operational" if offline_ready else "Check Required",
                "ss-badge-done" if offline_ready else "ss-badge-p2",
                "Zero external API dependencies for core clinical workflows; backend role scoping active for PATIENT, ASHA, and ADMIN.",
            ),
        ]

        # Surface neural models ONLY if actually installed and loaded locally
        if s.semantic_model_available:
            safety_voice_rows.append(
                _status_row(
                    "Local Semantic Embeddings",
                    "Active",
                    "ss-badge-done",
                    s.semantic_model_note,
                )
            )
        if s.llm_model_available:
            safety_voice_rows.append(
                _status_row(
                    "Local GGUF Language Model",
                    "Active",
                    "ss-badge-done",
                    s.llm_model_note,
                )
            )

        st.markdown(
            f'<div class="ss-card"><div class="ss-card-title">Safety, Language &amp; Offline Voice Services</div>{"".join(safety_voice_rows)}</div>',
            unsafe_allow_html=True,
        )
