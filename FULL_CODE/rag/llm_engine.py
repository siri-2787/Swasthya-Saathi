"""Local CPU LLM engine wrapping Qwen2.5-0.5B-Instruct GGUF via llama-cpp-python.

Zero network calls; fails gracefully if GGUF model or llama_cpp is unavailable.
"""

from __future__ import annotations

from pathlib import Path

from config import MODELS_DIR


class LocalLLMEngine:
    MODEL_SUBPATH = Path("Qwen__Qwen2.5-0.5B-Instruct-GGUF") / "qwen2.5-0.5b-instruct-q4_k_m.gguf"

    def __init__(self, models_dir: Path | None = None, n_ctx: int = 2048, n_threads: int = 4):
        self.models_dir = models_dir or MODELS_DIR
        self.model_path = self.models_dir / self.MODEL_SUBPATH
        self.n_ctx = n_ctx
        self.n_threads = n_threads
        self._llm = None
        self.available = False
        self.load_error: str | None = None
        self._init_llm()

    def _init_llm(self) -> None:
        if not self.model_path.exists():
            self.load_error = f"GGUF model file not found: {self.model_path}"
            return
        try:
            from llama_cpp import Llama

            self._llm = Llama(
                model_path=str(self.model_path),
                n_ctx=self.n_ctx,
                n_threads=self.n_threads,
                verbose=False,
            )
            self.available = True
        except Exception as exc:  # noqa: BLE001
            self.load_error = f"{type(exc).__name__}: {exc}"
            self.available = False

    def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 140) -> str:
        if not self.available or self._llm is None:
            raise RuntimeError(self.load_error or "Local LLM not available")
        resp = self._llm.create_chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=max_tokens,
            temperature=0.0,
            top_p=1.0,
        )
        return (resp["choices"][0]["message"]["content"] or "").strip()
