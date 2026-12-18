"""Offline Multilingual Text-to-Speech (TTS) Engine.

- English (en): Windows SAPI5 offline voices (Microsoft Zira / David)
- Hindi (hi): Piper offline neural ONNX voice (hi_IN-priyamvada-medium)
- Telugu (te): Piper offline neural ONNX voice (te_IN-padmavathi-medium)

Caches loaded Piper voices and synthesized WAV audio bytes in memory.
Zero external cloud calls. Never silently plays English when HI/TE is requested.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import tempfile
import warnings
import wave
from dataclasses import dataclass
from pathlib import Path

from config import PIPER_MODELS_DIR

_PIPER_VOICE_CACHE: dict[str, object] = {}
_AUDIO_CACHE: dict[tuple[str, str], bytes] = {}
_MAX_AUDIO_CACHE = 64


@dataclass(frozen=True)
class TTSResult:
    success: bool
    audio_bytes: bytes | None
    spoken_text: str
    voice_used: str | None
    offline: bool
    message: str


def sanitize_for_speech(text: str, language: str = "en") -> str:
    """Clean internal rule IDs, section codes, markdown, and URLs before speaking."""
    s = text or ""
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"\bESC-RULE-\d+\.\d+\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\bEXT-[A-Z]{2,4}\.\d+\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"[\(\[]\s*[A-Z]{2,4}-\d+\.\d+(?:\s*,\s*[A-Z]{2,4}-\d+\.\d+)*\s*[\)\]]", "", s)
    s = re.sub(r"\b[A-Z]{2,4}-\d+\.\d+\b", "", s)
    s = s.replace("°C", " degrees Celsius ").replace("°F", " degrees Fahrenheit ")
    s = s.replace("**", "").replace("*", "").replace("`", "").replace("|", ", ")
    s = re.sub(r"(\d+)\s*/\s*(\d+)", r"\1 by \2", s) if language == "en" else re.sub(r"(\d+)\s*/\s*(\d+)", r"\1 \2", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _find_piper_onnx(language: str, piper_dir: Path | None = None) -> Path | None:
    pdir = piper_dir or PIPER_MODELS_DIR
    if not pdir.exists():
        return None
    lang = str(language).lower()
    prefix = {"hi": "hi_in", "te": "te_in", "en": "en_"}.get(lang)
    if not prefix:
        return None
    for onnx_path in sorted(pdir.rglob("*.onnx")):
        if prefix in onnx_path.name.lower():
            json_path = Path(str(onnx_path) + ".json")
            if json_path.exists():
                return onnx_path
    return None


def _load_piper_voice(onnx_path: Path):
    key = str(onnx_path.resolve())
    if key in _PIPER_VOICE_CACHE:
        return _PIPER_VOICE_CACHE[key]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            from piper_tts.voice import PiperVoice  # type: ignore[import-not-found]
        except ImportError:
            from piper.voice import PiperVoice
    voice = PiperVoice.load(str(onnx_path))
    _PIPER_VOICE_CACHE[key] = voice
    return voice


def _get_sapi5_voices() -> tuple[bool, list[str], str | None]:
    try:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        voice = None
        voices = None
        try:
            voice = win32com.client.Dispatch("SAPI.SpVoice")
            voices = voice.GetVoices()
            names = [voices.Item(i).GetDescription() for i in range(voices.Count)]
            return len(names) > 0, names, None
        finally:
            voices = None
            voice = None
            pythoncom.CoUninitialize()
    except Exception as exc:  # noqa: BLE001
        return False, [], f"{type(exc).__name__}: {exc}"


def get_tts_status(piper_dir: Path | None = None) -> dict:
    """Inspect offline SAPI5 (EN) and Piper neural ONNX (HI/TE) voice availability."""
    sapi_ok, sapi_names, sapi_err = _get_sapi5_voices()
    has_en_sapi = any("english" in n.lower() for n in sapi_names)
    hi_onnx = _find_piper_onnx("hi", piper_dir)
    te_onnx = _find_piper_onnx("te", piper_dir)
    en_onnx = _find_piper_onnx("en", piper_dir)

    piper_pkg = False
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            import piper  # noqa: F401
        piper_pkg = True
    except Exception:  # noqa: BLE001
        try:
            import piper_tts  # noqa: F401
            piper_pkg = True
        except Exception:  # noqa: BLE001
            pass

    en_ok = has_en_sapi or (piper_pkg and en_onnx is not None)
    hi_ok = (piper_pkg and hi_onnx is not None) or any("hindi" in n.lower() for n in sapi_names)
    te_ok = (piper_pkg and te_onnx is not None) or any("telugu" in n.lower() for n in sapi_names)

    voices_desc = list(sapi_names)
    if piper_pkg and hi_onnx:
        voices_desc.append(f"Piper Neural: {hi_onnx.stem}")
    if piper_pkg and te_onnx:
        voices_desc.append(f"Piper Neural: {te_onnx.stem}")

    return {
        "available": en_ok or hi_ok or te_ok,
        "engine": "Windows SAPI5 (EN) + Piper Neural ONNX (HI/TE)",
        "voices": voices_desc,
        "piper_installed": piper_pkg,
        "piper_models": {
            "hi": str(hi_onnx) if hi_onnx else None,
            "te": str(te_onnx) if te_onnx else None,
            "en": str(en_onnx) if en_onnx else None,
        },
        "languages": {"en": en_ok, "hi": hi_ok, "te": te_ok},
        "error": sapi_err,
    }


def _synthesize_with_piper(onnx_path: Path, clean_text: str) -> bytes:
    voice = _load_piper_voice(onnx_path)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        voice.synthesize_wav(clean_text, wf)
    return buf.getvalue()


def _synthesize_with_sapi5(clean_text: str) -> tuple[bytes, str]:
    import pythoncom
    import win32com.client

    tmp_path = None
    pythoncom.CoInitialize()
    sp_voice = None
    voices = None
    stream = None
    try:
        sp_voice = win32com.client.Dispatch("SAPI.SpVoice")
        sp_voice.Rate = 0
        voices = sp_voice.GetVoices()
        chosen_name = voices.Item(0).GetDescription() if voices.Count else "SAPI5 Default"
        if voices.Count > 1:
            for i in range(voices.Count):
                desc = voices.Item(i).GetDescription()
                if "zira" in desc.lower() or "english" in desc.lower():
                    sp_voice.Voice = voices.Item(i)
                    chosen_name = desc
                    break

        fd, tmp_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        stream.Open(tmp_path, 3, False)
        sp_voice.AudioOutputStream = stream
        sp_voice.Speak(clean_text)
        stream.Close()

        with open(tmp_path, "rb") as f:
            return f.read(), chosen_name
    finally:
        stream = None
        voices = None
        sp_voice = None
        pythoncom.CoUninitialize()
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def synthesize_speech_wav(
    text: str,
    language: str = "en",
    fallback_english_text: str | None = None,
    allow_english_fallback: bool = False,
    piper_dir: Path | None = None,
) -> TTSResult:
    """Synthesize spoken WAV audio locally in English (SAPI5) or Hindi/Telugu (Piper ONNX)."""
    status = get_tts_status(piper_dir=piper_dir)
    lang = str(language).lower()
    lang_supported = status["languages"].get(lang, False)
    note_prefix = ""
    target_text = text
    effective_lang = lang

    if not lang_supported:
        if allow_english_fallback and fallback_english_text and status["languages"].get("en", False):
            target_text = fallback_english_text
            effective_lang = "en"
            note_prefix = (
                f"Explicit English fallback used (no local {lang.upper()} TTS voice available). "
            )
        else:
            lang_label = {"en": "English", "hi": "Hindi (hi-IN)", "te": "Telugu (te-IN)"}.get(lang, lang.upper())
            return TTSResult(
                success=False,
                audio_bytes=None,
                spoken_text="",
                voice_used=None,
                offline=True,
                message=(
                    f"No local {lang_label} TTS voice is available. "
                    "Cannot generate spoken audio in this language offline."
                ),
            )

    clean_text = sanitize_for_speech(target_text, language=effective_lang)
    if not clean_text:
        return TTSResult(
            success=False,
            audio_bytes=None,
            spoken_text="",
            voice_used=None,
            offline=True,
            message="Nothing speakable remained after removing metadata.",
        )

    cache_key = (effective_lang, hashlib.sha1(clean_text.encode("utf-8")).hexdigest())
    if cache_key in _AUDIO_CACHE:
        cached_bytes = _AUDIO_CACHE[cache_key]
        return TTSResult(
            success=True,
            audio_bytes=cached_bytes,
            spoken_text=clean_text,
            voice_used=f"Cached ({effective_lang.upper()})",
            offline=True,
            message=f"{note_prefix}Playing cached offline {effective_lang.upper()} audio.",
        )

    try:
        piper_onnx = _find_piper_onnx(effective_lang, piper_dir=piper_dir)
        if effective_lang in ("hi", "te") and piper_onnx is not None and status["piper_installed"]:
            wav_bytes = _synthesize_with_piper(piper_onnx, clean_text)
            voice_name = f"Piper Offline ({piper_onnx.stem})"
        elif effective_lang == "en" and any("english" in v.lower() for v in status["voices"]):
            wav_bytes, sapi_name = _synthesize_with_sapi5(clean_text)
            voice_name = f"SAPI5 Offline ({sapi_name})"
        elif piper_onnx is not None and status["piper_installed"]:
            wav_bytes = _synthesize_with_piper(piper_onnx, clean_text)
            voice_name = f"Piper Offline ({piper_onnx.stem})"
        else:
            return TTSResult(
                success=False,
                audio_bytes=None,
                spoken_text=clean_text,
                voice_used=None,
                offline=True,
                message=f"No compatible local TTS backend available for '{effective_lang}'.",
            )

        if len(_AUDIO_CACHE) >= _MAX_AUDIO_CACHE:
            _AUDIO_CACHE.pop(next(iter(_AUDIO_CACHE)))
        _AUDIO_CACHE[cache_key] = wav_bytes

        return TTSResult(
            success=True,
            audio_bytes=wav_bytes,
            spoken_text=clean_text,
            voice_used=voice_name,
            offline=True,
            message=f"{note_prefix}Synthesized offline ({voice_name}).",
        )
    except Exception as exc:  # noqa: BLE001
        return TTSResult(
            success=False,
            audio_bytes=None,
            spoken_text=clean_text,
            voice_used=None,
            offline=True,
            message=f"Offline TTS synthesis failed: {type(exc).__name__}: {exc}",
        )
