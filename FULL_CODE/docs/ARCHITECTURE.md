# Swasthya Saathi (Paper Comet — HC-05) — System Architecture

## 1. Architectural Principles

Aligned with our team proposal (`Healthcare_05 (2) (1).pptx`) and the official HC-05 specification:

1. **Safety-First Deterministic Gate:** Danger-sign detection is a pure Python rule engine (`emergency/`) that runs **before** scope classification, retrieval, embeddings, or LLM inference. An LLM never decides whether a patient is in danger.
2. **Offline-First Local Execution:** All protocols (9 Markdown files, 107 leaf sections), embeddings, GGUF LLM weights, household register CSVs, and SQLite state reside on local storage. Zero external API or cloud LLM calls exist in the core pipeline.
3. **Grounded Protocol RAG:** Retrieval over exact leaf sections (`XXX-N.M`) combines BM25 lexical matching (with Hindi/Hinglish/Marathi/local synonym expansion) and `multilingual-e5-small` cosine similarity via NumPy—avoiding heavy external vector DB servers.
4. **Compact Local LLM Generation:** `Qwen2.5-0.5B-Instruct` (`q4_k_m` GGUF via `llama-cpp-python`, CPU-only) synthesizes concise answers constrained strictly to the top 1–3 retrieved leaf sections, keeping key facts and exact numbers within the first 400 characters. If model files are missing, the system displays a clear setup diagnostic and uses a safe extractive protocol fallback (never silently calling a cloud model).
5. **Explainable Priority Visit Engine:** Deterministic VIS rule engine (`visit_planner/`) computes due dates, statuses (`overdue`, `due_today`, `due_this_week`), high-risk flags, and priorities (`1`, `2`, `3`) with human-readable reasons across all 2,234 members.

---

## 2. End-to-End Request Pipeline

```
User Question (English / Hinglish / Roman Hindi / Devanagari / regional terms)
       │
       ▼
[1] Text Normalizer (emergency/normalizer.py)
    - Lowercase, punctuation/whitespace cleanup, Unicode normalization
    - Hinglish/Roman-Hindi/Marathi/Devanagari token & phrase canonicalization
       │
       ▼
[2] Deterministic Danger-Sign Engine (emergency/danger_rules.py + safety_engine.py)
    - Checks 31 ESC leaf rule families + negation & near-boundary guards
    ├── MATCH FOUND ──► STOP MODEL PIPELINE
    │                   Return REFER NOW alert + 108/102/facility instructions
    │                   + exact ESC leaf citation (<=2), escalate=true, refused=false
    │
    └── NO DANGER SIGN
           │
           ▼
[3] Scope Classifier (scope/scope_classifier.py)
    - Checks SCP-1.2 out-of-scope rules (unprotocolised drug doses,
      unsupported diseases, lab/scan reading, family planning/abortion/PC-PNDT,
      admin/app support) while protecting in-scope interventions (IFA, ORS, Zinc, etc.)
    ├── OUT OF SCOPE ──► STOP MODEL PIPELINE
    │                    Return polite refusal + MO/ANM redirect
    │                    escalate=false, refused=true, cite=["SCP-1.2"]
    │
    └── IN SCOPE
           │
           ▼
[4] Hybrid Protocol Retriever (rag/bm25_retriever.py + embedding_retriever.py + hybrid_retriever.py)
    - BM25 over 107 leaf sections (with Hinglish/local dictionary expansion)
    - multilingual-e5-small ("query: " / "passage: ") + NumPy cosine similarity
    - Reciprocal Rank Fusion / weighted score merge -> top 1-3 leaf sections
           │
           ▼
[5] Grounded Answer Generator (rag/llm_engine.py + answer_generator.py)
    - Confidence check -> if inadequate, return safe insufficient-info + MO redirect
    - Local Qwen2.5-0.5B-Instruct (CPU) generates concise answer from top sections
    - Post-validation: <=2 leaf citations, <=400 chars key-fact front-loading,
      no fabricated numbers/doses
    - Return answer_text, cited_section_ids, supporting_sections, escalate=false, refused=false
```

---

## 3. Repository & Module Structure

```
Paper-Comet-HC05/ (Workspace Root)
├── README.md                     # Setup, usage, offline guide, evaluation, disclaimer
├── .gitignore                    # Ignores data/, models/, .venv/, caches; keeps submission/
├── data/                         # Supplied datasets & protocols (gitignored)
├── models/                       # Cached local Hugging Face / GGUF models (gitignored)
├── submission/
│   ├── H5_answers.jsonl          # 200 test question predictions
│   ├── H5_visit_list.csv         # Full-register prioritized visit list
│   └── H5_footprint.json         # Measured model size, peak RAM, CPU median latency
└── FULL_CODE/
    ├── app.py                    # Streamlit entrypoint ("Swasthya Saathi")
    ├── config.py                 # Central paths, reference date (2026-10-26), constants
    ├── requirements.txt          # Minimal offline-compatible dependencies
    ├── backend/
    │   ├── api.py                # Unified facade for UI and batch evaluation
    │   └── services.py           # Pipeline orchestration, connectivity & model health checks
    ├── emergency/
    │   ├── normalizer.py         # Code-mixed text & spelling normalizer
    │   ├── danger_rules.py       # Explicit rule families mapped to ESC-1..6 leaf IDs
    │   └── safety_engine.py      # Deterministic pre-LLM emergency gate
    ├── scope/
    │   └── scope_classifier.py   # Deterministic + lexical SCP-1.2 out-of-scope gate
    ├── rag/
    │   ├── protocol_loader.py    # Loads 9 protocol markdown files
    │   ├── section_parser.py     # Parses 107 leaf sections preserving tables & metadata
    │   ├── bm25_retriever.py     # Pure-Python BM25 with domain synonym expansion
    │   ├── embedding_retriever.py# multilingual-e5-small + cached NumPy index
    │   ├── hybrid_retriever.py   # Combines BM25 + dense cosine similarity
    │   ├── llm_engine.py         # Local llama-cpp-python Qwen2.5-0.5B wrapper & health check
    │   └── answer_generator.py   # Prompting, citation enforcement, extractive fallback
    ├── visit_planner/
    │   ├── register_loader.py    # Cleans messy CSVs, normalizes vaccine codes, parses dates
    │   ├── visit_rules.py        # Exact VIS-1..6 eligibility, windows, gaps, high-risk rules
    │   └── visit_generator.py    # Whole-register generator + dev truth comparison metrics
    ├── database/
    │   └── local_storage.py      # SQLite persistence (visit status, Q&A history, sync queue)
    ├── evaluation/
    │   ├── answer_evaluator.py   # Detailed error analysis & per-category breakdown on dev
    │   ├── footprint.py          # Disk size, psutil peak RAM, CPU latency measurement
    │   └── generate_submission.py# Reproducible generator for submission/ files
    ├── ui/
    │   ├── dashboard.py          # Home dashboard (ASHA selector, summary, emergency shortcut)
    │   ├── assistant.py          # Chat assistant with citations & expandable protocol text
    │   ├── emergency.py          # Dedicated emergency referral view & 108/102 actions
    │   ├── visits.py             # Filterable daily visit planner + SQLite completion toggle
    │   └── households.py         # Synthetic household & member search/records view
    ├── tests/                    # Automated pytest suite
    ├── docs/                     # REQUIREMENTS.md, ARCHITECTURE.md, PROTOCOL_INDEX.md
    └── tools/
        ├── evaluate.py           # Unmodified official scorer (copied from problem pack)
        └── baseline.py           # Unmodified official baseline (copied from problem pack)
```

---

## 4. Data & Persistence Design

- **Static Knowledge Base:** `data/protocols/*.md` parsed into structured JSON/in-memory section objects (`section_id`, `group_id`, `title`, `source_doc`, `content`), paired with precomputed NumPy `.npy` embeddings cached locally.
- **Synthetic Register:** Loaded read-only from `data/household_register.csv`, `data/households.csv`, and `data/ashas.csv` by `register_loader.py`.
- **SQLite (`swasthya_saathi.db`):**
  - `visit_completions(visit_date, member_id, due_item, completed, completed_at, asha_id, notes)`
  - `query_logs(id, created_at, asha_id, question_text, escalate, refused, cited_sections, latency_ms)`
  - `sync_queue(id, created_at, payload_type, payload_json, status)` — local-only queue when connectivity is simulated/available; never transmits to external servers.

---

## 5. Technology Choices & Trade-offs

| Component | Choice | Alternative Rejected | Rationale |
|---|---|---|---|
| Danger Gate | Python rule engine + normalizer | Prompt-based LLM safety check | Deterministic, 0 ms LLM overhead, testable 100% recall guarantee |
| LLM | Qwen2.5-0.5B-Instruct Q4_K_M (`llama-cpp-python`) | Cloud APIs / 7B+ models | ~491 MB disk, CPU-only, phone-class RAM, offline |
| Embeddings | `intfloat/multilingual-e5-small` + NumPy | Hosted vector DB (Pinecone/Qdrant) | ~107 sections need only a tiny `.npy` matrix; zero server overhead |
| Lexical Search | Pure-Python BM25 + Hinglish map | Plain substring search | Handles exact medical codes (`fIPV-3`, `140/90`) and Hinglish variants |
| Storage | SQLite + CSV/JSON | Remote backend DB | Zero-config, offline-native, single-file persistence |
| UI | Streamlit | React Native / separate backend | Rapid, clean, responsive healthcare prototype with mobile-friendly CSS |
