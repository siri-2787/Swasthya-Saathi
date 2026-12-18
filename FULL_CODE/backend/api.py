"""Unified backend facade consumed by the Streamlit UI and evaluation scripts."""

from __future__ import annotations

import time
from dataclasses import dataclass

import pandas as pd

from config import REFERENCE_DATE
from database.local_storage import LocalStorage
from emergency.safety_engine import EmergencyResult, check_emergency
from rag.answer_generator import AssistantResponse, HealthAssistantPipeline
from rag.protocol_store import ProtocolStore
from visit_planner.register_loader import RegisterData, load_register_data
from visit_planner.visit_generator import generate_visit_list
from .services import SystemStatus, get_system_status


@dataclass
class TimedAnswer:
    response: AssistantResponse
    latency_ms: float


class SwasthyaSaathiAPI:
    """Single-instance facade holding loaded protocols, retriever, register, and visit list."""

    def __init__(self, use_llm: bool = True):
        self.store = ProtocolStore()
        self.storage = LocalStorage()
        self.reg_data: RegisterData = load_register_data()
        self.storage.seed_village_assignments_if_empty(self.reg_data.ashas)
        self.store.sync_approved_protocols(self.storage.list_active_approved_protocols())
        self.pipeline = HealthAssistantPipeline(store=self.store, use_llm=use_llm)
        self.visit_df: pd.DataFrame = generate_visit_list(self.reg_data, today=REFERENCE_DATE)
        self.status: SystemStatus = get_system_status(self.pipeline)

    def refresh_protocol_index(self) -> None:
        """Reload active Admin-approved protocols from SQLite and rebuild retrieval index."""
        self.store.sync_approved_protocols(self.storage.list_active_approved_protocols())
        self.pipeline.retriever.rebuild_index()
        self.status = get_system_status(self.pipeline)

    def ask(self, question_text: str, log_to_db: bool = True) -> TimedAnswer:
        t0 = time.perf_counter()
        resp = self.pipeline.answer(question_text)
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if log_to_db and question_text.strip():
            self.storage.log_query(
                question_text=question_text,
                escalate=resp.escalate,
                refused=resp.refused,
                cited_sections=resp.cited_section_ids,
                latency_ms=ms,
            )
        return TimedAnswer(response=resp, latency_ms=ms)

    def check_danger_signs(self, symptom_text: str) -> tuple[EmergencyResult, float]:
        t0 = time.perf_counter()
        res = check_emergency(symptom_text)
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return res, ms

    def get_dashboard_summary(self) -> dict:
        reg = self.reg_data.register
        hh = self.reg_data.households
        ashas = self.reg_data.ashas
        vdf = self.visit_df
        villages = sorted(reg["village"].unique().tolist())
        return {
            "total_households": int(len(hh)),
            "total_members": int(len(reg)),
            "total_ashas": int(len(ashas)),
            "total_villages": int(len(villages)),
            "villages": villages,
            "reference_date": REFERENCE_DATE.isoformat(),
            "total_visits_due": int(len(vdf)),
            "priority_1_count": int((vdf["priority"] == 1).sum()) if len(vdf) else 0,
            "priority_2_count": int((vdf["priority"] == 2).sum()) if len(vdf) else 0,
            "priority_3_count": int((vdf["priority"] == 3).sum()) if len(vdf) else 0,
        }
