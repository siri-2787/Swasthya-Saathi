"""Backend services for Swasthya Saathi (pipeline orchestration & honest system status)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from config import DATA_DIR, MODELS_DIR, PROTOCOLS_DIR, REFERENCE_DATE
from database.local_storage import LocalStorage
from rag.answer_generator import HealthAssistantPipeline
from rag.protocol_store import ProtocolStore
from visit_planner.register_loader import RegisterData, load_register_data
from visit_planner.visit_generator import generate_visit_list


@dataclass(frozen=True)
class SystemStatus:
    protocol_documents: int
    parsed_leaf_sections: int
    unique_section_ids: int
    emergency_engine_ready: bool
    scope_classifier_ready: bool
    bm25_ready: bool
    semantic_model_available: bool
    semantic_model_note: str
    llm_model_available: bool
    llm_model_note: str
    active_generation_mode: str
    requires_external_api: bool
    reference_date: str
    data_dir_exists: bool
    models_dir_exists: bool

    def to_dict(self) -> dict:
        return asdict(self)


def get_system_status(pipeline: HealthAssistantPipeline | None = None) -> SystemStatus:
    pipe = pipeline or HealthAssistantPipeline(use_llm=True)
    val = pipe.store.validation
    sem_ok = pipe.retriever.semantic_available
    sem_note = (
        "Loaded intfloat/multilingual-e5-small locally"
        if sem_ok
        else (pipe.retriever.semantic.load_error if pipe.retriever.semantic else "Disabled")
    )
    llm_ok = pipe.llm_engine is not None and pipe.llm_engine.available
    llm_note = (
        "Loaded Qwen2.5-0.5B-Instruct GGUF locally"
        if llm_ok
        else (pipe.llm_engine.load_error if pipe.llm_engine else "Disabled")
    )

    if llm_ok and sem_ok:
        mode = "Hybrid (BM25 + multilingual-e5-small) + Local Qwen2.5-0.5B-Instruct"
    elif sem_ok:
        mode = "Hybrid (BM25 + multilingual-e5-small) + Deterministic Extractive Protocol Grounding"
    elif llm_ok:
        mode = "BM25 Lexical Retrieval + Local Qwen2.5-0.5B-Instruct"
    else:
        mode = "Offline BM25 Lexical Retrieval + Deterministic Grounded Protocol Extraction"

    return SystemStatus(
        protocol_documents=int(val["total_documents"]),
        parsed_leaf_sections=int(val["total_leaf_sections"]),
        unique_section_ids=int(val["unique_ids"]),
        emergency_engine_ready=True,
        scope_classifier_ready=True,
        bm25_ready=True,
        semantic_model_available=sem_ok,
        semantic_model_note=str(sem_note),
        llm_model_available=llm_ok,
        llm_model_note=str(llm_note),
        active_generation_mode=mode,
        requires_external_api=False,
        reference_date=REFERENCE_DATE.isoformat(),
        data_dir_exists=DATA_DIR.exists() and PROTOCOLS_DIR.exists(),
        models_dir_exists=MODELS_DIR.exists(),
    )
