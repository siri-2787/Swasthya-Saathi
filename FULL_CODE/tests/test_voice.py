"""Tests for offline Multilingual Voice Output (TTS) and Offline Voice Input (STT / Vosk)."""

from __future__ import annotations

import io
import sys
import wave
from pathlib import Path
from unittest.mock import MagicMock

FULL_CODE = Path(__file__).resolve().parents[1]
if str(FULL_CODE) not in sys.path:
    sys.path.insert(0, str(FULL_CODE))

from voice.stt_engine import get_stt_status, transcribe_wav_bytes
from voice.tts_engine import get_tts_status, sanitize_for_speech, synthesize_speech_wav


def _make_dummy_wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 1600)
    return buf.getvalue()


def test_sanitize_for_speech_removes_internal_ids_and_urls():
    raw = "REFER NOW (ESC-2.1): Call 108. Matched ESC-RULE-2.1. See https://example.com **bold**."
    clean = sanitize_for_speech(raw)
    assert "ESC-2.1" not in clean
    assert "ESC-RULE-2.1" not in clean
    assert "https://" not in clean
    assert "**" not in clean
    assert "Call 108" in clean


def test_tts_status_reports_en_hi_te_offline():
    status = get_tts_status()
    assert status["available"] is True
    assert status["piper_installed"] is True
    assert status["languages"]["en"] is True
    assert status["languages"]["hi"] is True
    assert status["languages"]["te"] is True


def test_tts_offline_en_hi_te_and_caching():
    res_en = synthesize_speech_wav("Refer immediately to the hospital (ESC-2.1).", language="en")
    assert res_en.success is True
    assert res_en.offline is True
    assert res_en.audio_bytes is not None and res_en.audio_bytes[:4] == b"RIFF"
    assert res_en.voice_used is not None and "SAPI5" in res_en.voice_used

    hi_phrase = "तुरंत अस्पताल ले जाएं"
    res_hi = synthesize_speech_wav(hi_phrase, language="hi")
    assert res_hi.success is True
    assert res_hi.offline is True
    assert res_hi.audio_bytes is not None and res_hi.audio_bytes[:4] == b"RIFF"
    assert res_hi.voice_used is not None and "Piper Offline" in res_hi.voice_used

    # Second identical synthesis should hit in-memory WAV cache
    res_hi_cached = synthesize_speech_wav(hi_phrase, language="hi")
    assert res_hi_cached.success is True
    assert res_hi_cached.voice_used == "Cached (HI)"
    assert res_hi_cached.audio_bytes == res_hi.audio_bytes

    res_te = synthesize_speech_wav("వెంటనే ఆసుపత్రికి వెళ్లండి", language="te")
    assert res_te.success is True
    assert res_te.offline is True
    assert res_te.audio_bytes is not None and res_te.audio_bytes[:4] == b"RIFF"
    assert res_te.voice_used is not None and "Piper Offline" in res_te.voice_used


def test_tts_missing_model_does_not_silently_play_english_and_allows_explicit_fallback(
    monkeypatch, tmp_path: Path
):
    # Empty piper_dir simulates HI/TE voice models missing
    res_hi = synthesize_speech_wav(
        "तुरंत रेफर करें",
        language="hi",
        fallback_english_text="Refer now",
        allow_english_fallback=False,
        piper_dir=tmp_path,
    )
    assert res_hi.success is False
    assert res_hi.audio_bytes is None
    assert "Hindi" in res_hi.message

    res_te = synthesize_speech_wav(
        "తక్షణమే రిఫర్ చేయండి",
        language="te",
        fallback_english_text="Refer now",
        allow_english_fallback=False,
        piper_dir=tmp_path,
    )
    assert res_te.success is False
    assert res_te.audio_bytes is None
    assert "Telugu" in res_te.message

    # Explicit user-opted English fallback plays English with clear disclosure
    res_hi_fb = synthesize_speech_wav(
        "तुरंत रेफर करें",
        language="hi",
        fallback_english_text="Refer now to hospital",
        allow_english_fallback=True,
        piper_dir=tmp_path,
    )
    assert res_hi_fb.success is True
    assert res_hi_fb.audio_bytes is not None
    assert "Explicit English fallback" in res_hi_fb.message

    # Simulate TTS completely unavailable
    monkeypatch.setattr(
        "voice.tts_engine.get_tts_status",
        lambda piper_dir=None: {
            "available": False,
            "piper_installed": False,
            "voices": [],
            "languages": {"en": False, "hi": False, "te": False},
            "error": "Mocked unavailable",
        },
    )
    res_unavail = synthesize_speech_wav("Hello", language="en")
    assert res_unavail.success is False
    assert res_unavail.audio_bytes is None


def test_stt_offline_vosk_status_and_en_hi_te_roundtrip():
    status = get_stt_status()
    assert status["vosk_installed"] is True
    assert status["languages"] == {"en": True, "hi": True, "te": True}

    cases = [
        ("en", "Pregnant woman has vaginal bleeding refer immediately to hospital"),
        ("hi", "गर्भवती महिला को खून आ रहा है तुरंत अस्पताल जाएं"),
        ("te", "వెంటనే ఆసుపత్రికి వెళ్లండి"),
    ]
    for lang, phrase in cases:
        tts_res = synthesize_speech_wav(phrase, language=lang)
        assert tts_res.success and tts_res.audio_bytes
        stt_res = transcribe_wav_bytes(tts_res.audio_bytes, language=lang, allow_online_fallback=False)
        assert stt_res.success is True, f"STT failed for {lang}: {stt_res.message}"
        assert stt_res.mode == "offline_vosk"
        assert stt_res.offline is True
        assert len(stt_res.text.strip()) > 0


def test_stt_empty_and_missing_model_without_opt_in(tmp_path: Path):
    empty_res = transcribe_wav_bytes(b"", language="en")
    assert empty_res.success is False

    wav = _make_dummy_wav_bytes()
    no_opt_in = transcribe_wav_bytes(wav, language="en", allow_online_fallback=False, models_dir=tmp_path)
    assert no_opt_in.success is False
    assert no_opt_in.mode == "unavailable"
    assert no_opt_in.offline is True


def test_stt_online_fallback_only_when_opted_in(monkeypatch, tmp_path: Path):
    wav = _make_dummy_wav_bytes()
    mock_rec = MagicMock()
    mock_rec.record.return_value = MagicMock()
    mock_rec.recognize_google.return_value = "chautha ANC checkup kab hota hai"

    import speech_recognition as sr

    monkeypatch.setattr(sr, "Recognizer", lambda: mock_rec)
    res = transcribe_wav_bytes(wav, language="hi", allow_online_fallback=True, models_dir=tmp_path)
    assert res.success is True
    assert "chautha ANC" in res.text
    assert res.mode == "online_optional"
    assert res.offline is False
