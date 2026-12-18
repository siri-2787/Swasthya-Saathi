"""Reusable Streamlit voice input (STT) and voice output (TTS) widgets."""

from __future__ import annotations

import streamlit as st

from voice.stt_engine import get_stt_status, transcribe_wav_bytes
from voice.tts_engine import synthesize_speech_wav


def render_voice_input_controls(key_prefix: str, lang_code: str) -> str | None:
    """Render microphone capture with review/edit, Send to Assistant, and Record Again."""
    stt_status = get_stt_status()
    lang_offline_ok = bool(stt_status.get("languages", {}).get(str(lang_code).lower(), False))

    draft_key = f"{key_prefix}_voice_draft"
    ready_key = f"{key_prefix}_voice_ready"
    nonce_key = f"{key_prefix}_audio_nonce"
    last_audio_key = f"{key_prefix}_last_audio_hash"
    err_key = f"{key_prefix}_voice_err"
    pending_send_key = f"{key_prefix}_voice_pending_send"

    for k, default in (
        (draft_key, ""),
        (ready_key, False),
        (nonce_key, 0),
        (err_key, ""),
        (pending_send_key, ""),
    ):
        if k not in st.session_state:
            st.session_state[k] = default

    nonce = st.session_state[nonce_key]
    review_box_key = f"{key_prefix}_voice_review_box_{nonce}"

    def _on_send(box_key: str, cur_nonce: int) -> None:
        txt = str(st.session_state.get(box_key, st.session_state.get(draft_key, ""))).strip()
        if not txt:
            st.session_state[err_key] = "Transcription is empty. Please type a question or record again."
            return
        st.session_state[pending_send_key] = txt
        st.session_state[draft_key] = ""
        st.session_state[ready_key] = False
        st.session_state[err_key] = ""
        st.session_state[last_audio_key] = None
        st.session_state[nonce_key] = cur_nonce + 1

    def _on_retry(cur_nonce: int) -> None:
        st.session_state[draft_key] = ""
        st.session_state[ready_key] = False
        st.session_state[err_key] = ""
        st.session_state[last_audio_key] = None
        st.session_state[pending_send_key] = ""
        st.session_state[nonce_key] = cur_nonce + 1

    with st.expander("Voice Input (Microphone — Record, Review & Send)", expanded=bool(st.session_state[ready_key])):
        c1, c2 = st.columns([3, 2])
        with c1:
            audio_val = st.audio_input(
                f"Click the microphone to record ({lang_code.upper()})",
                key=f"{key_prefix}_audio_input_{nonce}",
            )
        with c2:
            if lang_offline_ok:
                st.success(f"Offline Vosk STT ready ({lang_code.upper()}).")
                allow_online = False
            else:
                st.caption(f"Offline Vosk model for {lang_code.upper()} is not installed locally.")
                allow_online = st.checkbox(
                    "Allow Optional Online Speech Recognition (requires internet)",
                    value=False,
                    key=f"{key_prefix}_allow_online_stt",
                )

        if audio_val is not None:
            raw_bytes = audio_val.getvalue()
            audio_sig = hash(raw_bytes)
            if st.session_state.get(last_audio_key) != audio_sig:
                st.session_state[last_audio_key] = audio_sig
                stt_res = transcribe_wav_bytes(
                    raw_bytes,
                    language=lang_code,
                    allow_online_fallback=allow_online,
                )
                if stt_res.success:
                    st.session_state[draft_key] = stt_res.text
                    st.session_state[ready_key] = True
                    st.session_state[err_key] = ""
                    st.success(stt_res.message)
                else:
                    st.session_state[ready_key] = False
                    st.session_state[err_key] = stt_res.message

        if st.session_state[err_key]:
            st.warning(st.session_state[err_key])

        if st.session_state[ready_key] or st.session_state[draft_key].strip():
            edited_text = st.text_area(
                "Review & edit transcribed question before sending:",
                value=st.session_state[draft_key],
                height=78,
                key=review_box_key,
            )
            st.session_state[draft_key] = edited_text

            b1, b2 = st.columns(2)
            with b1:
                st.button(
                    "Send to Assistant",
                    key=f"{key_prefix}_voice_send_btn_{nonce}",
                    type="primary",
                    use_container_width=True,
                    on_click=_on_send,
                    args=(review_box_key, nonce),
                )
            with b2:
                st.button(
                    "Record Again",
                    key=f"{key_prefix}_voice_retry_btn_{nonce}",
                    use_container_width=True,
                    on_click=_on_retry,
                    args=(nonce,),
                )

    queued = str(st.session_state.get(pending_send_key, "")).strip()
    if queued:
        st.session_state[pending_send_key] = ""
        return queued
    return None


def render_listen_control(
    key_prefix: str,
    rendered_text: str,
    english_text: str,
    lang_code: str,
) -> None:
    """Render a Listen button in the selected language with replay/stop audio controls."""
    lang_label = {"en": "English", "hi": "Hindi", "te": "Telugu"}.get(str(lang_code).lower(), lang_code.upper())
    audio_state_key = f"{key_prefix}_tts_result"
    c_btn, c_fb = st.columns([1.4, 2.6])
    with c_btn:
        if st.button(f"Listen ({lang_label})", key=f"{key_prefix}_listen_btn", use_container_width=True):
            res = synthesize_speech_wav(
                rendered_text,
                language=lang_code,
                fallback_english_text=english_text,
                allow_english_fallback=False,
            )
            st.session_state[audio_state_key] = res

    res = st.session_state.get(audio_state_key)
    if res is not None:
        if res.success and res.audio_bytes:
            st.audio(res.audio_bytes, format="audio/wav")
            st.caption(f"Voice Output ({lang_label}): {res.message}")
        else:
            st.warning(res.message)
            with c_fb:
                if st.button(
                    "Listen in English (Fallback)",
                    key=f"{key_prefix}_listen_en_fb_btn",
                ):
                    fb_res = synthesize_speech_wav(
                        rendered_text,
                        language=lang_code,
                        fallback_english_text=english_text,
                        allow_english_fallback=True,
                    )
                    st.session_state[audio_state_key] = fb_res
                    st.rerun()
