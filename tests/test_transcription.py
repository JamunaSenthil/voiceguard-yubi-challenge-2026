"""Unit tests for Module 1: Voice Input, Transcription, Speaker Attribution, and Segmentation."""

from __future__ import annotations

import io
import json
import struct
import wave

from app.services.transcription import (
    parse_transcript_file,
    segment_transcript_text,
    transcribe_audio_bytes,
)


def test_segment_structured_transcript_timestamps_and_speakers():
    raw = (
        "[00:02] Voice Agent: Hello, how can I help?\n"
        "[00:08] Caller: I want to check my loan status.\n"
        "[00:15] System: Call recording active."
    )
    segments, duration = segment_transcript_text(raw)
    assert len(segments) == 3
    assert [s.speaker for s in segments] == ["Agent", "Customer", "System"]
    assert segments[0].start_time_sec == 2.0
    assert segments[1].start_time_sec == 8.0
    assert segments[2].start_time_sec == 15.0
    assert duration >= 15.0


def test_segment_unlabeled_text_fallback():
    raw = "Thank you for calling Horizon Bank. My account number is 12345678."
    segments, duration = segment_transcript_text(raw)
    assert len(segments) == 2
    assert segments[0].speaker == "Agent"
    assert segments[1].speaker == "Customer"
    assert duration > 0


def test_parse_json_and_csv_transcripts():
    json_bytes = json.dumps(
        {
            "segments": [
                {"speaker": "Agent", "start": 0, "end": 4, "text": "Welcome to Meridian."},
                {"speaker": "Customer", "start": 4, "end": 8, "text": "Hello!"},
            ]
        }
    ).encode("utf-8")
    res_json = parse_transcript_file("call.json", json_bytes)
    assert len(res_json.segments) == 2
    assert res_json.duration_seconds == 8.0

    csv_bytes = b"speaker,start_time_sec,end_time_sec,text\nAgent,0,3,Hi there\nCustomer,3,6,Thanks\n"
    res_csv = parse_transcript_file("call.csv", csv_bytes)
    assert len(res_csv.segments) == 2
    assert res_csv.segments[1].speaker == "Customer"


def test_wav_acoustic_fallback_does_not_fabricate_speech():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(struct.pack("<" + "h" * 16000, *([0] * 16000)))

    res = transcribe_audio_bytes("silence.wav", buf.getvalue())
    assert res.duration_seconds == 1.0
    assert res.stt_engine == "acoustic_metadata_only"
    assert res.stt_confidence == 0.0


def test_consensus_preserves_google_confidence_when_provided(monkeypatch):
    from types import SimpleNamespace
    from app.services import transcription as transcription_service

    class FakeAudioFile:
        def __init__(self, _audio_source):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class FakeRecognizer:
        def record(self, _source):
            return object()

        def recognize_sphinx(self, _audio_data):
            return "hello how can i help you today"

        def recognize_google(self, _audio_data, *, show_all):
            return {"alternative": [{"transcript": "hello how can i help you today", "confidence": 0.35}]}

    monkeypatch.setattr(
        transcription_service,
        "sr",
        SimpleNamespace(Recognizer=FakeRecognizer, AudioFile=FakeAudioFile),
    )
    monkeypatch.setattr(transcription_service.settings, "enable_google_stt", True)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(struct.pack("<h", 1000) * 16000)

    res = transcribe_audio_bytes("low_conf.wav", buf.getvalue())
    assert res.stt_engine == "speech_recognition_consensus"
    assert res.stt_cross_checked is True
    assert res.stt_confidence == 0.35
    assert "UNTRANSCRIBED AUDIO" in res.raw_transcript


def test_empty_wav_skips_speech_recognition():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)

    res = transcribe_audio_bytes("empty.wav", buf.getvalue())

    assert res.stt_engine == "acoustic_metadata_only"
    assert res.stt_confidence == 0.0


def test_consensus_preserves_google_confidence_when_provided(monkeypatch):
    from types import SimpleNamespace
    from app.services import transcription as transcription_service

    class FakeAudioFile:
        def __init__(self, _audio_source):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class FakeRecognizer:
        def record(self, _source):
            return object()

        def recognize_sphinx(self, _audio_data):
            return "hello how can i help you today"

        def recognize_google(self, _audio_data, *, show_all):
            return {"alternative": [{"transcript": "hello how can i help you today", "confidence": 0.35}]}

    monkeypatch.setattr(
        transcription_service,
        "sr",
        SimpleNamespace(Recognizer=FakeRecognizer, AudioFile=FakeAudioFile),
    )
    monkeypatch.setattr(transcription_service.settings, "enable_google_stt", True)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(struct.pack("<h", 1000) * 16000)

    res = transcribe_audio_bytes("low_conf.wav", buf.getvalue())
    assert res.stt_engine == "speech_recognition_consensus"
    assert res.stt_cross_checked is True
    assert res.stt_confidence == 0.35
