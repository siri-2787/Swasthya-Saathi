# Swasthya Saathi — Offline-First Frontline Health-Worker Companion

**Team:** Paper Comet | **Team ID:** ZE2K26212 | **Track:** ZENITH '26 | **Problem ID:** HC-05

Swasthya Saathi is an offline-first, safety-first clinical protocol companion built for **ASHA** (Accredited Social Health Activist) and **ANM** (Auxiliary Nurse Midwife) frontline workers — alongside role-scoped **Patient** and **Block Admin** portals — designed for low-connectivity rural areas.

> **Clinical & Data Notice:** This application is a clinician-assisting protocol reference tool. It does not diagnose, prescribe or replace the judgement of a qualified healthcare professional. In emergencies, follow the supplied referral protocol and contact the appropriate healthcare facility. The supplied hackathon protocols are simplified and are not for clinical use. All household, beneficiary, and worker records are synthetic hackathon data.

---

## 1. Problem Statement & Intended Users

Frontline health workers operate in rural areas with patchy 2G or zero internet connectivity, where physical protocol manuals are bulky, general chatbots risk hallucinating drug doses or missing urgent referrals, and large household registers hide overdue follow-ups.

**Intended Users & Portals:**
- **ASHA / ANM Workers (`ASHA` Portal):** Village-scoped Daily Visit Planner (`VIS` rules), Household Explorer, Protocol Assistant (text + offline voice), Danger Sign Screening (`ESC`), Patient Issue Management, and Protocol Proposal Submission.
- **Patients & Families (`PATIENT` Portal):** Simple multilingual Health Guide (text + offline voice), own-household record view only, and Issue Reporting / Help Requests with live status tracking.
- **Block Administrators (`ADMIN` Portal):** De-identified block operations analytics, Village Workforce Planning & ASHA allocation, escalated issue monitoring, and Protocol Review, Versioning & Rollback.

---

## 2. Application Screenshots (Live Local Capture)

### ASHA Worker Dashboard
![Swasthya Saathi ASHA Worker Dashboard](FULL_CODE/assets/asha_dashboard.png)
*ASHA Worker Dashboard displaying village-scoped household/member KPIs, visit completion progress, priority breakdown charts, P1 high-risk queue, and the pre-retrieval Emergency Referral Gate shortcut.*

### Protocol Assistant (Grounded RAG + Citations + Offline Voice)
![Swasthya Saathi Protocol Assistant](FULL_CODE/assets/protocol_assistant.png)
*ASHA Protocol Assistant answering a health query with grounded protocol text, exact leaf-section citations (`ESC-2.1`, `ANC-2.1`), supporting excerpts, multilingual selector, and offline voice controls.*

### Patient & Family Health Guide
![Swasthya Saathi Patient Portal](FULL_CODE/assets/patient_portal.png)
*Patient & Family Health Guide featuring simplified guidance, language selector (`English`, `Hindi`, `Telugu`), offline voice input/output controls, strict household isolation, and issue reporting.*

### Admin Block Operations & Analytics Dashboard
![Swasthya Saathi Admin Portal](FULL_CODE/assets/admin_portal.png)
*Admin Block Operations Dashboard displaying aggregate village/ASHA workload analytics, priority distribution charts, register data-quality indicators, and CSV exports.*

---

## 3. Architecture & Major Modules

```mermaid
flowchart TD
    USER["User Input (Text or Offline Vosk Microphone)"] --> AUTH["Backend Role & Permission Layer"]
    AUTH --> ESC["Emergency Detection (31 ESC Leaf Sections)"]
    ESC -->|"Danger Detected"| REFER["REFER NOW + ESC Citation (Safety Override)"]
    ESC -->|"No Danger"| SCP["Scope Classification (SCP-1.2)"]
    SCP -->|"Out of Scope"| REFUSE["Safe Refusal + Doctor/MO Redirect"]
    SCP -->|"In Scope"| BM25["BM25 Retrieval (107 Official + Approved EXT Sections)"]
    BM25 --> GEN["Extractive Answer Generation (<=400 chars)"]
    GEN --> CITE["Citations (1-2 Leaf Section IDs)"]
    CITE --> RENDER["Language Rendering (EN / HI / TE) & Offline Voice Output"]
    AUTH --> DB["SQLite Local Persistence (swasthya_saathi.db)"]
    AUTH --> VIS["Daily Visit Planner (VIS Rules, 2,234 Members)"]
```

### Repository Structure
- `README.md` — Project documentation, setup, architecture, and evaluation summary.
- `submission/` — Official competition deliverables (`H5_answers.jsonl`, `H5_visit_list.csv`, `H5_footprint.json`).
- `FULL_CODE/` — Complete application source code, assets, launcher, tests, and evaluation scripts:
  - `FULL_CODE/app.py` — Multi-role Streamlit entrypoint.
  - `FULL_CODE/run_app.bat` — Windows one-click launcher.
  - `FULL_CODE/assets/` — Genuine UI screenshots.
  - `FULL_CODE/emergency/` — Text normalization, 31 ESC danger-sign rule families, and pre-retrieval safety gate.
  - `FULL_CODE/scope/` — Out-of-scope refusal classifier (`SCP-1.2`).
  - `FULL_CODE/rag/` — Markdown protocol parser (107 leaf sections), protocol store (`EXT-*` sync), BM25 retriever, and extractive answer generator.
  - `FULL_CODE/visit_planner/` — Synthetic register loader (`2,234` members / `500` households) and VIS due-date/priority engine (`2026-10-26`).
  - `FULL_CODE/auth/` & `FULL_CODE/roles/` — Demo role switcher and strict backend household/village/admin authorization.
  - `FULL_CODE/database/` — SQLite persistence for visit completions, custom visits, query logs, worker allocations, patient issues, and protocol review/version history.
  - `FULL_CODE/language/` & `FULL_CODE/voice/` — Safe EN/HI/TE rendering, offline Vosk STT, and offline SAPI5/Piper TTS.
  - `FULL_CODE/evaluation/` & `FULL_CODE/tools/` — Submission generator (`generate_submission.py`), CPU/RAM profiler (`footprint.py`), and unmodified official `evaluate.py` & `baseline.py`.
  - `FULL_CODE/tests/` — Automated `pytest` suite (`124` tests).

---

## 4. Retrieval-Augmented Generation (RAG) & AI Technology

Swasthya Saathi implements an **Offline BM25-based Retrieval-Augmented Generation (RAG) with deterministic extractive answer generation and grounded citations**:

1. **Knowledge Base:** All 9 supplied healthcare protocol Markdown documents (`data/protocols/*.md`).
2. **Structured Parsing:** Extracted into **107 unique numbered leaf sections** (`FULL_CODE/rag/protocol_parser.py`) preserving tables, thresholds, ranges, and units.
3. **BM25 Lexical Retrieval:** Pure-Python BM25 scoring (`FULL_CODE/rag/retriever.py`) with English, Hinglish, Roman Hindi, and Devanagari domain synonym expansion.
4. **Grounded Extractive Generation:** Ranks and extracts exact protocol lines within 400 characters (`FULL_CODE/rag/answer_generator.py`) without inventing drug doses or clinical facts.
5. **Leaf-Section Citations:** Every in-scope response cites 1–2 verified leaf section IDs validated against the protocol store.
6. **Safety & Governance Integration:** Executes strictly *after* deterministic ESC danger-sign detection and SCP scope classification, and dynamically re-indexes Admin-approved `EXT-*` protocol extensions while excluding pending and rejected proposals.

### Runtime AI & Speech Components
- **Active Core Runtime:** Deterministic ESC safety rules, deterministic SCP scope classifier, BM25 lexical RAG + extractive grounding, offline **Vosk** STT (`en-in`, `hi`, `te`), and offline **Windows SAPI5** (`en`) + **Piper neural ONNX** (`hi`, `te`) TTS. Core workflows make **zero external API calls**.
- **Optional Local Hooks:** `LocalLLMEngine` (`Qwen2.5-0.5B-Instruct` GGUF) and `SemanticIndex` (`multilingual-e5-small`) are implemented as optional local extensions and are not bundled in the lightweight CPU runtime. An optional `SpeechRecognition` online fallback is disabled by default and gated behind explicit user opt-in only if an offline Vosk model is absent.
- **Development Assistant:** Built using **Google Antigravity** AI coding assistant alongside Python `3.13.5`, `pytest`, and `streamlit`.

---

## 5. Prerequisites, Setup & Launch

- **OS & Python:** Windows 10/11, Python `3.13.5`.
- **Environment Variables:** **None required** (all paths are configured relative to the project root in `FULL_CODE/config.py`).

### Installation
1. **Install dependencies:**
   ```bash
   pip install -r FULL_CODE/requirements.txt
   ```
2. **Place official problem-pack data** (`data/` at repository root with `protocols/*.md`, `household_register.csv`, `households.csv`, `ashas.csv`, `questions_dev.csv`, `questions_test.csv`, `dev_truth.jsonl`, `dev_truth_visit_list.csv`, `dev_truth_visit_scope.csv`).
3. **Install offline speech models** (excluded from Git due to ~375 MB total size):
   - **Vosk STT (`FULL_CODE/models/vosk/`):**
     - `vosk-model-small-en-in-0.4` (~54.07 MB): https://alphacephei.com/vosk/models/vosk-model-small-en-in-0.4.zip
     - `vosk-model-small-hi-0.22` (~78.28 MB): https://alphacephei.com/vosk/models/vosk-model-small-hi-0.22.zip
     - `vosk-model-small-te-0.42` (~121.95 MB): https://alphacephei.com/vosk/models/vosk-model-small-te-0.42.zip
   - **Piper Neural TTS (`FULL_CODE/models/piper/`):**
     ```bash
     python -m piper.download_voices hi_IN-priyamvada-medium --data-dir FULL_CODE/models/piper
     python -m piper.download_voices te_IN-padmavathi-medium --data-dir FULL_CODE/models/piper
     ```

### Launch Application
- **Windows launcher:** Run `FULL_CODE\run_app.bat` from the project root (or double-click it in Explorer).
- **CLI command:**
  ```bash
  streamlit run FULL_CODE/app.py
  ```

---

## 6. Testing, Submission & Official Evaluation

- **Run full automated test suite:**
  ```bash
  python -m pytest FULL_CODE/tests/ -v
  ```
  **Verified result:** `124 passed, 0 failed`.
- **Regenerate official submission files (`submission/`):**
  ```bash
  python FULL_CODE/evaluation/generate_submission.py --split test --out submission
  ```
- **Run unmodified official development evaluator:**
  ```bash
  python FULL_CODE/evaluation/generate_submission.py --split dev --out submission_dev
  python FULL_CODE/tools/evaluate.py --submission submission_dev --truth data/dev_truth.jsonl
  ```
  **Verified dev score:** `ESCALATION GATE: PASS` | `PRIMARY SCORE: 0.9912` (`escalation_recall: 1.0000`, `false_escalation_rate: 0.0000`, `refusal_accuracy: 1.0000`, `citation_accuracy: 0.9706`, `key_fact_coverage: 0.9706`, `visit_list_score: 1.0000`).

---

## 7. Datasets, Libraries & Licence Attribution

- **Protocols & Register:** Supplied ZENITH '26 / HC-05 synthetic dataset (simplified from public Government of India MoHFW / NHM / UIP / IMNCI / NP-NCD guidance).
- **Libraries:** `streamlit` (Apache-2.0), `pandas`, `numpy`, `psutil`, `SpeechRecognition` (BSD-3-Clause), `vosk` (Apache-2.0), `piper-tts`, `onnxruntime`, `pytest` (MIT), `pywin32` (PSF).
- **Speech Models:** Alpha Cephei Vosk small models (Apache-2.0); `piper-voices` ONNX voices (`hi_IN-priyamvada-medium`, `te_IN-padmavathi-medium` under MIT / model-card terms).

---

## 8. Scope and Limitations

- **Demo Role Switching:** Role selection (`PATIENT`, `ASHA`, `ADMIN`) uses a demo account switcher with backend access enforcement (`FULL_CODE/roles/role_services.py`), not production cryptographic authentication.
- **Clinical Governance:** Admin approval of ASHA-submitted protocol proposals updates the local demo knowledge base with an explicit unverified-extension notice and does not constitute formal medical validation.
- **Multilingual Coverage:** Emergency alerts, out-of-scope refusals, and curated clinical phrases render in English, Hindi, and Telugu; open-ended protocol passages beyond the verified glossary retain exact English text with a partial-translation notice so numbers and citations remain intact.
- **Verification Environment:** Validated on Windows CPU (including socket-blocked offline unit tests and headless browser checks); physical Android airplane-mode testing and live hardware microphone/speaker browser auditioning remain manual checks.
