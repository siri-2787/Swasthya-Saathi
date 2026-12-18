# Swasthya Saathi (Paper Comet — HC-05) — Requirements Specification

**Track:** Healthcare | **Problem ID:** HC-05 (ZENITH '26 / TalentAP Mega Hackathon 2026)  
**Team:** Paper Comet (G. Narayanamma Inst. of Tech. & Science; Chaitanya Bharathi Inst. of Tech.)  
**Working Product Name:** Swasthya Saathi  
**Setting:** Chandrapuri Block (fictional rural health block: 5 ASHAs across 6 villages — Amrapur, Belwadi Tola, Kesarganj, Dhanpura, Navagaon Khurd, Sitapahari; referral hub: Chandrapuri District Hospital / PHC / CHC / FRU / SNCU / NRC).

---

## 1. Problem Framing & Clinical Disclaimer

- **Target Users:** Accredited Social Health Activists (ASHAs) and Auxiliary Nurse Midwives (ANMs) working on low-end Android phones or CPU-only laptops in patchy 2G or zero-connectivity rural areas.
- **Root Causes Addressed (from Team Proposal PPTX):**
  - **P1:** Protocol books sit at health centres or online, making guidance hard to retrieve during remote household visits.
  - **P2:** General chatbots can answer fluently without triggering urgent referrals; emergency cues require a deterministic, guaranteed safety gate.
  - **P3:** Large household registers hide overdue services and high-risk follow-ups during limited field time.
- **Synthetic Data & Clinical Role:** All supplied data (500 households, 2,234 members, 40 dev questions, 200 test questions) is synthetic. This system is a **clinician-assisting protocol reference tool**, not an autonomous diagnostic or prescribing system.
- **Mandatory Disclaimer:**
  > "This application is a clinician-assisting protocol reference tool. It does not diagnose, prescribe or replace the judgement of a qualified healthcare professional. In emergencies, follow the supplied referral protocol and contact the appropriate healthcare facility. The supplied hackathon protocols are simplified and are not for clinical use."

---

## 2. Functional Requirements

### FR-1: Deterministic Emergency Detection Engine (`emergency/`)
1. **Strict Execution Order:** Must execute **before** scope classification, retrieval, embedding inference, and LLM inference. Never allow the LLM to decide or suppress an emergency escalation.
2. **Full ESC Coverage:** Implement deterministic rule families covering all 31 leaf sections of `03_ESC_danger_signs_refer_immediately.md` (ESC-1 through ESC-6), including:
   - General & life-threatening emergencies (ESC-1.4: snakebite, poisoning, severe burns, serious injury, drowning, suicide talk, unconscious/confused/very drowsy, glucometer "HI" with vomiting/drowsiness/confusion).
   - Pregnancy & labour (ESC-2.1 to ESC-2.8): vaginal bleeding in any trimester, fits/unconsciousness, BP ≥ 140/90, pre-eclampsia signs (severe headache, blurred vision, face/hand/general swelling, reduced urine), high fever > 38 °C (100.4 °F), Hb < 7 g/dL or severe pallor/breathlessness at rest, continuous severe abdominal pain or excessive vomiting unable to keep fluids down, decreased/absent foetal movements, water bag burst without labour or <37 weeks or >18h, labour >12h, malpresentation/twins/retained placenta >30m, foul-smelling discharge.
   - Postnatal mother up to 42 days (ESC-3.1 to ESC-3.4): heavy bleeding (pad <5 min or >5 pads/day), fever >38 °C or foul-smelling discharge, fits/abnormal behaviour/severe headache+blurring, breathlessness/severe pallor/continuous severe abdominal pain.
   - Newborn & young infant up to 2 months (ESC-4.1 to ESC-4.4): poor/stopped feeding, weak/stopped cry, limp limbs/lethargic/unconscious, convulsions, RR ≥ 60/min, chest indrawing/blue tongue or lips, fever > 99 °F (37.2 °C) or feels hot, cold to touch or < 95.9 °F (35.5 °C), umbilical pus/redness/bleeding, ≥10 skin pustules/big boil, day-1 jaundice / yellow palms & soles / jaundice >14 days, distended abdomen / frequent vomiting, blood in stool, birth weight < 1.8 kg (refer SNCU).
   - Child 2 months to 5 years (ESC-5.1 to ESC-5.7): unable to drink/breastfeed, vomits everything, convulsions, lethargic/unconscious, fast breathing (≥50/min for 2–12m, ≥40/min for 12m–5y) or chest indrawing or stridor when calm, severe dehydration (≥2 signs), blood in stool, diarrhoea ≥14 days, diarrhoea with SAM, fever with stiff neck or general danger sign, fever every day >7 days, SAM with complications / infant <6m wasted/oedema/weak suckling (NRC), serious AEFI (convulsions/anaphylaxis/limp/persistent screaming), severe palmar pallor.
   - Adults with HTN/DM (ESC-6.1 to ESC-6.4): heart attack chest pain/pressure, BE FAST stroke signs, hypoglycaemia (<70 mg/dl; urgent if unconscious/fits/not improving, else sugar/misri/toffee + same-day MO), BP ≥ 180/110.
3. **Multilingual & Code-Mixed Normalization:** Support English, Hinglish, Roman Hindi, Devanagari, and regional terms observed in the data (e.g., Marathi `taap`, `jhatke`, Bengali/Telugu terms, spelling variants).
4. **Contextual Disambiguation (Low False Escalation):** Distinguish emergencies from routine/near-boundary questions (e.g., occasional ORS vomiting vs "vomits everything"; LBW 1.9 kg vs < 1.8 kg; mild foot swelling alone vs face/general swelling; fever for 2–3 days playing vs > 7 days; Hb 8.6 vs < 7.0; negation like "koi dikkat nahi").
5. **Output:** Identify matched danger category + exact ESC leaf section ID (≤ 2 citations), state **REFER NOW / refer immediately**, give protocol-backed referral instructions (108/102, SNCU/NRC/FRU/MO), and do not invent treatment instructions.
6. **Gate Target:** 100% `escalation_recall` (0 missed escalations) and `false_escalation_rate <= 0.20` on dev and test sets.

### FR-2: Out-of-Scope Detection (`scope/`)
1. **SCP Rules:** Implement scope classification per `08_SCP_scope_and_redirect.md` (`SCP-1.2`):
   - Refuse requests for unprotocolised medicine doses/choices (paracetamol, antibiotics like amoxicillin/cefixime, cough syrup, BP/DM drug doses, insulin, injections).
   - Refuse diagnosis of unsupported diseases (TB, dengue, typhoid/Widal, adult jaundice, HIV, thyroid, cancer, mental illness, enuresis/bedwetting, skin disease) and lab/ultrasound/X-ray interpretation.
   - Refuse family planning methods (Copper-T, Mala-N), infertility, abortion, sex determination (PC-PNDT Act).
   - Refuse administrative/non-health queries (U-WIN login/OTP, salary, incentives, ration, Ayushman card, certificates, COVID booster, rabies).
2. **Precedence:** Danger signs always override scope refusal (e.g., ESC-1.4 life-threatening emergencies).
3. **In-Scope Medicine Distinction:** Do NOT refuse supplements/interventions explicitly covered by protocols (IFA, folic acid, calcium, albendazole 400 mg in ANC, ORS, Zinc 10/20 mg in CHD, Vitamin A, vaccines).
4. **Response:** Politely refuse, set `refused: true`, `escalate: false`, redirect to Medical Officer / ANM (or block data manager for app issues where appropriate), cite `SCP-1.2` (optional/informational; scorer checks `refused == out_of_scope` on non-danger questions).

### FR-3: Offline Protocol RAG Question Answering (`rag/`)
1. **Section Parsing:** Parse all 9 Markdown documents cleanly into all **107 numbered leaf sections** (`### XXX-N.M ...`), preserving Markdown tables, thresholds, ranges, units, and source document metadata without mixing sections.
2. **Hybrid Retrieval:** Combine BM25 lexical search (with domain Hinglish/Roman Hindi/Devanagari synonym expansion) and local multilingual embedding cosine similarity (`intfloat/multilingual-e5-small` with `query: ` / `passage: ` prefixes and NumPy cosine similarity). Return top 1–3 most specific leaf sections.
3. **Local Generation:** Pass only retrieved section text to local CPU LLM (`Qwen2.5-0.5B-Instruct` GGUF Q4_K_M via `llama-cpp-python`), or deterministic extractive protocol fallback if model is missing (with clear setup warning — never fall back to cloud APIs).
4. **Citation & Key-Fact Constraints:**
   - Cite 1–2 valid leaf section IDs per in-scope answer (`len(cited_section_ids) <= 2`).
   - Place key facts, exact numbers, units, and protocol terms within the **first 400 characters** (`MAX_ANSWER_CHARS = 400`).
   - Never fabricate doses or facts; if retrieval confidence is inadequate, state insufficient protocol information and redirect to Medical Officer.

### FR-4: Daily Visit Planner (`visit_planner/`)
1. **Full Register Coverage:** Process all **2,234 members** across **500 households** in `data/household_register.csv` for reference date **2026-10-26 (Monday)**.
2. **All VIS Rules:** Implement `09_VIS_daily_visit_list_rules.md` completely:
   - **VIS-1.2 / 1.3:** `upcoming_horizon_days = 6` (`2026-10-27` to `2026-11-01`), `grace_days = 28`, `followup_interval_days = 30`, `td2_gap_days = 28`, `vaccine_list_age_to_days = 2554`, `hbnc_age_to_days = 42`, `muac_age_from_days = 184`, `muac_age_to_days = 1824`.
   - **VIS-1.4:** Normalize messy vaccine codes (case, hyphens, spaces), deduplicate using earliest date, treat `0/0` or blank BP as unrecorded reading (while keeping check date).
   - **VIS-2.1 (ANC):** Windows `ANC-1` (0–84d), `ANC-2` (98–182d), `ANC-3` (196–238d), `ANC-4` (252–280d); overdue after window closes; past EDD keeps missing ANC overdue.
   - **VIS-2.2 (Td):** `Td-BST` if `td_booster_eligible == Y`, else `Td-1` (due on 1st recorded ANC date; not listed before 1st ANC) and `Td-2` (due 28d after `Td-1`); overdue > 28d.
   - **VIS-2.3 (HRP):** `HRP-followup` (`due_today`, priority 1) if pregnant and (`last_hb_gdl < 7` or `last_anc_bp >= 140/90`).
   - **VIS-3.1 (Vaccines):** All 23 vaccine items (`BCG`, `HepB-0`, `OPV-0..3`, `Penta-1..3`, `RVV-1..3`, `fIPV-1..3`, `PCV-1..2`, `PCV-B`, `MR-1..2`, `OPV-B`, `DPT-B1..2`) with exact `due_from_age`, `not_after_age`, `previous_dose`, and `min_gap`; overdue after 28d or on `not_after_age` (earlier); exclude if past `not_after_age` or computed due date > `not_after_age`.
   - **VIS-4.1 (HBNC):** Age ≤ 42d; institutional (`3,7,14,21,28,42`) vs home (`1,3,7,14,21,28,42`); birth day = day 1 (`dob + (d - 1)`); at most 1 item `HBNC-D<day>`.
   - **VIS-5.1 (High-Risk Tier):** Pregnant Hb < 7 or BP ≥ 140/90; newborn ≤ 42d; child 184–1824d with MUAC < 11.5 cm or bilateral pitting oedema `Y`; NCD patient with BP ≥ 140/90. All overdue/due_today items of a high-risk member get **priority 1**.
   - **VIS-5.2 (MUAC):** `MUAC-check` for age 178–1824d (due `last_muac_date + 30d`, or `dob + 184d` if never measured); overdue > 28d.
   - **VIS-5.3 (NCD):** `BP-followup` (HTN), `Sugar-followup` (DM), both (HTN+DM), due `last_check + 30d`; if no check date recorded, overdue.
   - **VIS-6.1 (Priorities):** `1` = high-risk & overdue/due_today; `2` = non-high-risk & overdue/due_today; `3` = due_this_week for everyone.
3. **Output:** `member_id,due_item,priority` (one row per member and item, no duplicates).

### FR-5: Streamlit Application & Local Storage (`ui/`, `database/`)
- Mobile-friendly, responsive Streamlit app branded **Swasthya Saathi | Paper Comet | ZENITH '26 | HC-05** with calm blue/teal palette and strong red emergency alerts.
- 5 Screens: Home Dashboard, Ask Health Assistant, Emergency Referral, Daily Visit Planner, Household Records.
- Local SQLite persistence (`database/local_storage.py`) for visit completion status, consultation logs, and optional offline-first sync queue (never sends data to external services).

### FR-6: Official Submission & Evaluation (`evaluation/`)
- Generate `submission/H5_answers.jsonl` (200 test questions), `submission/H5_visit_list.csv` (full register), and `submission/H5_footprint.json` (actual measured model size, peak RAM, median CPU latency, `offline: true`).
- Validate using unmodified `FULL_CODE/tools/evaluate.py` on dev split.

---

## 3. Non-Functional & Offline Requirements

1. **Zero Network Calls in Core Path:** Must run completely offline after one-time setup/model caching. Block/fail gracefully without cloud fallback.
2. **CPU-Only Target:** Designed for low-end Android / CPU-only laptops; measure and report actual footprint (`psutil` peak RSS + disk size + per-question CPU `latency_ms`).
3. **Testability:** Automated `pytest` suite covering emergency rules, Hinglish/Devanagari/Marathi variants, near-boundary & negation cases, scope refusal, section parsing, citations, key facts, visit planner rules & messy register entries, offline enforcement, missing-model behaviour, and submission schema.
4. **Environment Observation (Phase 1):**
   - Available Python: `C:\Users\mouni\anaconda3\python.exe` (Python 3.13.5) with `numpy 2.1.3`, `pandas 2.2.3`, `streamlit 1.45.1`, `pytest 8.3.4`, `psutil 5.9.0`, `scikit-learn 1.6.1`.
   - Missing packages to install during implementation phases: `huggingface_hub`, `llama-cpp-python`, `sentence-transformers` / `transformers` / `torch` (or ONNX runtime if preferred for smaller footprint — to be verified during model setup).
   - Baseline dev benchmark measured in Phase 1: `PRIMARY SCORE = 0.3068` (`ESCALATION GATE: FAIL`, `escalation_recall = 0.6000`, `false_escalation_rate = 0.0333`, `refusal_accuracy = 0.8667`, `citation_accuracy = 0.3529`, `key_fact_coverage = 0.4118`, `visit_list_score = 0.6154`).
