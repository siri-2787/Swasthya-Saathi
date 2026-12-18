"""Local hybrid protocol retriever (BM25 + multilingual-e5-small + NumPy cosine).

Completely offline: loads cached local models with local_files_only=True and
falls back gracefully to BM25 if the embedding model or runtime is unavailable.
"""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from config import MODELS_DIR
from emergency.normalizer import normalize_text
from .protocol_parser import ProtocolSection
from .protocol_store import ProtocolStore

# Domain Hinglish/Hindi -> English expansion for lexical BM25 retrieval
BM25_SYNONYMS: dict[str, str] = {
    "pehla": "1st first",
    "pehli": "1st first",
    "doosra": "2nd second",
    "dusra": "2nd second",
    "dusri": "2nd second",
    "teesra": "3rd third",
    "tisra": "3rd third",
    "chautha": "4th fourth",
    "chauthi": "4th fourth",
    "khali": "empty",
    "pet": "stomach abdomen",
    "nashta": "meal meals food",
    "khana": "meal meals food feeding",
    "nehlana": "bathe bathing bath",
    "nahana": "bathe bathing bath",
    "kam": "low less",
    "wajan": "weight birth",
    "chhoot": "missed delayed late",
    "chhoota": "missed delayed late",
    "chhooti": "missed delayed late",
    "maayke": "away delayed late",
    "baki": "due pending",
    "baaki": "due pending",
    "pichhle": "last previous",
    "mahine": "month months",
    "hafte": "week weeks",
    "saal": "year years",
    "din": "day days",
    "ghante": "hour hours",
    "tika": "vaccine immunisation",
    "tike": "vaccine immunisation",
    "sui": "injection",
    "goli": "tablet dose",
    "khuraak": "dose",
    "khilana": "give take",
    "pilana": "give drink",
    "pilate": "give",
    "dast": "diarrhoea",
    "ulti": "vomiting vomit",
    "bukhar": "fever",
    "khansi": "cough",
    "saans": "breathing breaths",
    "gin": "count counting",
    "tez": "fast high",
    "maane": "classified",
    "sujan": "oedema swelling",
    "pair": "feet foot",
    "dono": "both",
    "gaddha": "dent pit",
    "jaanch": "checkup test cut-offs",
    "garbh": "pregnancy",
    "garbhvati": "pregnant",
    "prasav": "delivery",
    "operation": "caesarean",
    "hospital": "institutional",
    "jachcha": "mother postnatal",
    "maa": "mother",
    "bachcha": "child baby newborn infant",
    "doodh": "breastfeeding breast milk",
    "khoon": "blood haemoglobin",
    "kami": "anaemia",
    "lal": "red ifa",
    "keede": "deworming albendazole",
    "wapas": "drop back",
    "chhodne": "drop back",
    "gaadi": "transport ambulance",
    "suvidha": "free services",
    "muft": "free",
    "marij": "patient",
    "baithe": "sedentary activity",
    "exercise": "activity physical",
    "chachi": "adult",
    "confirm": "diagnosis",
    "fasting": "fasting",
    "padosi": "endemic district",
    "hamare": "chandrapuri",
    "aage": "every",
    "poochhna": "ask check",
    "poochna": "ask check",
    "overdue": "overdue grace_days",
    "green": "green 12.5",
    "tape": "muac tape",
    "naap": "measure",
    "fipv": "fipv ipv",
    "penta": "penta pentavalent",
    "mr": "mr measles",
    "bcg": "bcg",
    "je": "je endemic",
    "td": "td",
    "ifa": "ifa iron folic",
    "calcium": "calcium",
    "ors": "ors",
    "zinc": "zinc",
    "vitamin": "vitamin",
    "pmsma": "pmsma",
    "jssk": "jssk",
    "hbnc": "hbnc",
    "anc": "anc",
    "hb": "hb haemoglobin cut-offs",
}

# Pure bare numbers (e.g. "8" in "8 mahine") cause spurious matches across unrelated
# durations ("8 weeks" vs "8 months"). Filter bare small integers unless unit-qualified.
_BARE_INT_RE = re.compile(r"^\d+$")
_ENTITY_BOOST = {
    "anc", "bcg", "hepb", "opv", "penta", "pentavalent", "rvv", "fipv", "pcv", "mr", "dpt",
    "td", "je", "hpv", "ors", "zinc", "muac", "ifa", "calcium", "albendazole",
    "pmsma", "jssk", "hbnc", "hbyc", "cbac", "bathe", "bathing", "empty", "stomach",
    "overdue", "vitamin", "endemic", "ask", "bleeding", "pads", "pregnancy", "pregnant",
}


def tokenize_for_bm25(text: str, keep_bare_numbers: bool = False) -> list[str]:
    norm = normalize_text(text)
    raw_tokens = re.findall(r"[a-z0-9]+(?:[.\-/][a-z0-9]+)*", norm)
    tokens: list[str] = []
    for idx, tok in enumerate(raw_tokens):
        if _BARE_INT_RE.match(tok) and not keep_bare_numbers:
            # Combine bare number with following unit when present (e.g., "8_mahine", "9_months")
            nxt = raw_tokens[idx + 1] if idx + 1 < len(raw_tokens) else ""
            if nxt in {"mahine", "month", "months", "weeks", "week", "days", "day", "saal", "year", "years", "dose", "doses"}:
                unit_canon = {"mahine": "months", "month": "months", "week": "weeks", "day": "days", "saal": "years", "year": "years", "dose": "doses"}.get(nxt, nxt)
                tokens.append(f"{tok}_{unit_canon}")
            else:
                tokens.append(tok)
            continue
        tokens.append(tok)
        if tok in _ENTITY_BOOST:
            tokens.append(tok)
        if "-" in tok or "/" in tok:
            parts = [p for p in re.split(r"[-/]", tok) if p]
            if len(parts) > 1:
                tokens.extend(parts)
        if tok in BM25_SYNONYMS:
            tokens.extend(BM25_SYNONYMS[tok].split())
    return tokens


@dataclass(frozen=True)
class RetrievalHit:
    section: ProtocolSection
    bm25_score: float
    semantic_score: float
    hybrid_score: float


class BM25Index:
    def __init__(self, sections: list[ProtocolSection], k1: float = 1.5, b: float = 0.75):
        self.sections = sections
        self.k1 = k1
        self.b = b
        self.docs_tokens: list[list[str]] = []
        for s in sections:
            weighted_text = f"{s.section_id} {s.title} {s.group_title}\n{s.section_id} {s.title}\n{s.content}"
            self.docs_tokens.append(tokenize_for_bm25(weighted_text))
        self.n = len(self.docs_tokens)
        self.avg_dl = sum(len(t) for t in self.docs_tokens) / max(1, self.n)
        self.df = Counter(tok for doc in self.docs_tokens for tok in set(doc))
        self.tf = [Counter(doc) for doc in self.docs_tokens]

    def idf(self, token: str) -> float:
        return math.log(1.0 + (self.n - self.df.get(token, 0) + 0.5) / (self.df.get(token, 0) + 0.5))

    def score_all(self, query: str) -> list[float]:
        q_toks = tokenize_for_bm25(query)
        scores = [0.0] * self.n
        for i, tf_doc in enumerate(self.tf):
            dl = len(self.docs_tokens[i])
            s = 0.0
            for t in q_toks:
                if t not in tf_doc:
                    continue
                idf = self.idf(t)
                num = tf_doc[t] * (self.k1 + 1.0)
                den = tf_doc[t] + self.k1 * (1.0 - self.b + self.b * dl / self.avg_dl)
                s += idf * (num / den)
            scores[i] = s
        return scores


class SemanticIndex:
    """Local embedding index using intfloat/multilingual-e5-small + NumPy cosine."""

    MODEL_DIR_NAME = "intfloat__multilingual-e5-small"
    CACHE_FILE_NAME = "protocol_e5_embeddings.npz"

    def __init__(self, sections: list[ProtocolSection], models_dir: Path | None = None):
        self.sections = sections
        self.models_dir = models_dir or MODELS_DIR
        self.model_path = self.models_dir / self.MODEL_DIR_NAME
        self.cache_path = self.models_dir / self.CACHE_FILE_NAME
        self.available = False
        self.load_error: str | None = None
        self._model = None
        self._embeddings: np.ndarray | None = None
        self._init_model()

    def _init_model(self) -> None:
        if not self.model_path.exists():
            self.load_error = f"Embedding model directory not found: {self.model_path}"
            return
        try:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(
                str(self.model_path),
                device="cpu",
                local_files_only=True,
            )
            self._load_or_build_cache()
            self.available = self._embeddings is not None
        except Exception as exc:  # noqa: BLE001
            self.load_error = f"{type(exc).__name__}: {exc}"
            self.available = False

    def _load_or_build_cache(self) -> None:
        expected_ids = [s.section_id for s in self.sections]
        if self.cache_path.exists():
            try:
                data = np.load(self.cache_path, allow_pickle=False)
                cached_ids = list(data["section_ids"])
                if cached_ids == expected_ids:
                    self._embeddings = data["embeddings"].astype(np.float32)
                    return
            except Exception:  # noqa: BLE001
                pass

        passages = [
            f"passage: {s.section_id} {s.title} ({s.group_title})\n{s.content}"
            for s in self.sections
        ]
        emb = self._model.encode(
            passages,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        ).astype(np.float32)
        self._embeddings = emb
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(
            self.cache_path,
            section_ids=np.array(expected_ids),
            embeddings=emb,
        )

    def score_all(self, query: str) -> list[float]:
        if not self.available or self._model is None or self._embeddings is None:
            return [0.0] * len(self.sections)
        q_emb = self._model.encode(
            [f"query: {query}"],
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        ).astype(np.float32)[0]
        sims = self._embeddings @ q_emb
        return [float(x) for x in sims]


class HybridRetriever:
    """Combines BM25 lexical scores and local E5 semantic cosine scores."""

    def __init__(
        self,
        store: ProtocolStore | None = None,
        models_dir: Path | None = None,
        enable_semantic: bool = True,
    ):
        self.store = store or ProtocolStore()
        self.models_dir = models_dir
        self.enable_semantic = enable_semantic
        self.sections = self.store.sections
        self.bm25 = BM25Index(self.sections)
        self.semantic = SemanticIndex(self.sections, models_dir=models_dir) if enable_semantic else None

    def rebuild_index(self) -> None:
        """Rebuild BM25 (and semantic if active) after Admin approves or rolls back a protocol."""
        self.sections = self.store.sections
        self.bm25 = BM25Index(self.sections)
        if self.enable_semantic and self.semantic is not None and self.semantic.available:
            self.semantic = SemanticIndex(self.sections, models_dir=self.models_dir)

    @property
    def semantic_available(self) -> bool:
        return bool(self.semantic and self.semantic.available)

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        exclude_esc: bool = False,
        mode: str = "hybrid",
    ) -> list[RetrievalHit]:
        bm_raw = self.bm25.score_all(query)
        sem_raw = self.semantic.score_all(query) if (self.semantic and self.semantic.available and mode != "bm25") else [0.0] * len(self.sections)

        max_bm = max(bm_raw) if max(bm_raw) > 0 else 1.0
        min_sem = min(sem_raw)
        span_sem = (max(sem_raw) - min_sem) if (max(sem_raw) - min_sem) > 1e-6 else 1.0

        # RRF ranks
        bm_order = sorted(range(len(self.sections)), key=lambda i: bm_raw[i], reverse=True)
        sem_order = sorted(range(len(self.sections)), key=lambda i: sem_raw[i], reverse=True)
        bm_rank = {idx: r for r, idx in enumerate(bm_order, 1)}
        sem_rank = {idx: r for r, idx in enumerate(sem_order, 1)}

        hits: list[RetrievalHit] = []
        for i, sec in enumerate(self.sections):
            if exclude_esc and sec.doc_code in {"ESC", "SCP"}:
                continue
            bm_norm = bm_raw[i] / max_bm
            sem_norm = (sem_raw[i] - min_sem) / span_sem if self.semantic_available else 0.0

            if mode == "bm25" or not self.semantic_available:
                hyb = bm_raw[i]
            elif mode == "semantic":
                hyb = sem_raw[i]
            else:
                rrf = (1.0 / (20 + bm_rank[i])) + (1.0 / (20 + sem_rank[i]))
                hyb = 0.55 * bm_norm + 0.45 * sem_norm + 0.35 * rrf

            hits.append(
                RetrievalHit(
                    section=sec,
                    bm25_score=round(bm_raw[i], 4),
                    semantic_score=round(sem_raw[i], 4),
                    hybrid_score=round(hyb, 4),
                )
            )

        hits.sort(key=lambda h: h.hybrid_score, reverse=True)
        return hits[:top_k]

    def is_confident(self, hits: list[RetrievalHit]) -> bool:
        if not hits:
            return False
        top = hits[0]
        if self.semantic_available:
            return top.bm25_score >= 1.5 or top.semantic_score >= 0.72
        return top.bm25_score >= 2.0
