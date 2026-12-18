"""Offline Speech-to-Text (STT) engine using Vosk (EN-IN, HI, TE) + opt-in fallback.

- Checks FULL_CODE/models/vosk/ (and project-root models/) for language-specific Vosk models.
- Converts arbitrary WAV audio into 16 kHz mono 16-bit PCM in pure Python for Vosk.
- Caches loaded Vosk models in memory.
- Never pretends online recognition is offline recognition; online fallback requires explicit opt-in.
"""

from __future__ import annotations

import io
import json
import struct
import wave
from dataclasses import dataclass
from pathlib import Path

from config import MODELS_DIR, VOSK_MODELS_DIR

_VOSK_MODEL_CACHE: dict[str, object] = {}

_LANG_LOCALE = {
    "en": "en-IN",
    "hi": "hi-IN",
    "te": "te-IN",
}

_LANG_MODEL_PATTERNS = {
    "en": ("vosk-model-small-en-in", "vosk-model-small-en", "en-in", "en-us"),
    "hi": ("vosk-model-small-hi", "-hi-"),
    "te": ("vosk-model-small-te", "-te-"),
}


@dataclass(frozen=True)
class STTResult:
    success: bool
    text: str
    mode: str  # "offline_vosk" | "online_optional" | "unavailable" | "error"
    offline: bool
    message: str


def _is_valid_vosk_dir(path: Path) -> bool:
    return path.is_dir() and ((path / "conf").exists() or (path / "am").exists() or (path / "graph").exists())


def _find_vosk_model(language: str = "en", models_dir: Path | None = None) -> Path | None:
    search_roots = [models_dir] if models_dir is not None else [VOSK_MODELS_DIR, MODELS_DIR]
    lang = str(language).lower()
    patterns = _LANG_MODEL_PATTERNS.get(lang, _LANG_MODEL_PATTERNS["en"])

    candidates: list[Path] = []
    for root in search_roots:
        if not root or not root.exists():
            continue
        for child in sorted(root.iterdir()):
            if _is_valid_vosk_dir(child) and "vosk" in child.name.lower():
                candidates.append(child)

    for pat in patterns:
        for c in candidates:
            if pat in c.name.lower():
                return c
    return None


def _load_vosk_model(model_path: Path):
    key = str(model_path.resolve())
    if key in _VOSK_MODEL_CACHE:
        return _VOSK_MODEL_CACHE[key]
    import vosk

    vosk.SetLogLevel(-1)
    model = vosk.Model(str(model_path))
    _VOSK_MODEL_CACHE[key] = model
    return model


def _wav_to_16k_mono_pcm(wav_bytes: bytes) -> tuple[bytes, int]:
    """Convert WAV bytes (any sample rate / channels / 16-bit PCM) to 16 kHz mono 16-bit PCM."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())

    if sampwidth != 2:
        raise ValueError(f"Unsupported WAV sample width {sampwidth * 8}-bit; expected 16-bit PCM.")

    samples = struct.unpack(f"<{len(frames) // 2}h", frames)
    if n_channels > 1:
        mono = [
            sum(samples[i + ch] for ch in range(n_channels)) // n_channels
            for i in range(0, len(samples), n_channels)
        ]
    else:
        mono = list(samples)

    target_rate = 16000
    if framerate != target_rate and len(mono) > 1:
        ratio = framerate / target_rate
        out_len = max(1, int(len(mono) / ratio))
        resampled = []
        for i in range(out_len):
            src_pos = i * ratio
            idx = int(src_pos)
            frac = src_pos - idx
            s0 = mono[min(idx, len(mono) - 1)]
            s1 = mono[min(idx + 1, len(mono) - 1)]
            resampled.append(int(s0 + frac * (s1 - s0)))
        mono = resampled

    pcm_bytes = struct.pack(f"<{len(mono)}h", *mono) if mono else b""
    return pcm_bytes, target_rate


def get_stt_status(models_dir: Path | None = None) -> dict:
    vosk_pkg = False
    sr_pkg = False
    try:
        import vosk  # noqa: F401
        vosk_pkg = True
    except Exception:  # noqa: BLE001
        pass
    try:
        import speech_recognition  # noqa: F401
        sr_pkg = True
    except Exception:  # noqa: BLE001
        pass

    lang_paths = {
        lang: (_find_vosk_model(lang, models_dir) if vosk_pkg else None)
        for lang in ("en", "hi", "te")
    }
    lang_ready = {lang: (p is not None) for lang, p in lang_paths.items()}

    return {
        "offline_stt_available": any(lang_ready.values()),
        "vosk_installed": vosk_pkg,
        "languages": lang_ready,
        "vosk_model_paths": {k: (str(v) if v else None) for k, v in lang_paths.items()},
        "speech_recognition_installed": sr_pkg,
        "optional_online_available": sr_pkg,
    }


def transcribe_wav_bytes(
    wav_bytes: bytes,
    language: str = "en",
    allow_online_fallback: bool = False,
    models_dir: Path | None = None,
) -> STTResult:
    """Transcribe WAV audio bytes into editable text using offline Vosk or opt-in online STT."""
    if not wav_bytes or len(wav_bytes) < 64:
        return STTResult(
            success=False,
            text="",
            mode="error",
            offline=True,
            message="No audio recorded or recording was empty. Please speak clearly and try again.",
        )

    lang = str(language).lower()
    status = get_stt_status(models_dir)
    lang_code = _LANG_LOCALE.get(lang, "en-IN")
    model_path = status["vosk_model_paths"].get(lang)

    # 1. Offline Vosk path for the selected language
    if status["vosk_installed"] and model_path:
        try:
            import vosk

            pcm_16k, sr_rate = _wav_to_16k_mono_pcm(wav_bytes)
            model = _load_vosk_model(Path(model_path))
            rec = vosk.KaldiRecognizer(model, sr_rate)
            step = 8000
            for i in range(0, len(pcm_16k), step):
                rec.AcceptWaveform(pcm_16k[i : i + step])
            res = json.loads(rec.FinalResult())
            txt = (res.get("text") or "").strip()
            if not txt:
                return STTResult(
                    success=False,
                    text="",
                    mode="offline_vosk",
                    offline=True,
                    message="Silence or unclear speech detected. Please speak again or type your question.",
                )
            return STTResult(
                success=True,
                text=txt,
                mode="offline_vosk",
                offline=True,
                message=f"Transcribed offline ({Path(model_path).name}). Please review and edit before sending.",
            )
        except Exception as exc:  # noqa: BLE001
            return STTResult(
                success=False,
                text="",
                mode="error",
                offline=True,
                message=f"Offline Vosk transcription error: {type(exc).__name__}: {exc}",
            )

    # 2. Offline model missing for this language -> require explicit opt-in for optional online mode
    if not allow_online_fallback:
        return STTResult(
            success=False,
            text="",
            mode="unavailable",
            offline=True,
            message=(
                f"Offline Vosk model for '{lang.upper()}' is not installed locally. "
                "Type your question directly, or enable 'Allow Optional Online Speech Recognition' (requires internet)."
            ),
        )

    if not status["speech_recognition_installed"]:
        return STTResult(
            success=False,
            text="",
            mode="unavailable",
            offline=False,
            message="SpeechRecognition package is not installed.",
        )

    try:
        import speech_recognition as sr

        recognizer = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
            audio = recognizer.record(source)
        txt = recognizer.recognize_google(audio, language=lang_code).strip()
        if not txt:
            return STTResult(
                success=False,
                text="",
                mode="online_optional",
                offline=False,
                message="No speech recognized. Please try again or type your question.",
            )
        return STTResult(
            success=True,
            text=txt,
            mode="online_optional",
            offline=False,
            message=f"Transcribed via optional online mode ({lang_code}). Please review and edit before sending.",
        )
    except Exception as exc:  # noqa: BLE001
        err_name = type(exc).__name__
        if err_name == "UnknownValueError":
            msg = "Could not understand audio (silence or background noise). Please try again or type your question."
        elif err_name == "RequestError":
            msg = "Optional online speech recognition failed (no internet or service unreachable)."
        else:
            msg = f"Speech recognition failed: {err_name}: {exc}"
        return STTResult(
            success=False,
            text="",
            mode="error",
            offline=False,
            message=msg,
        )
