"""Integration & Evaluation Tests: End-to-end pipeline and Precision/Recall/F1 metrics."""

from __future__ import annotations

import io
import struct
import wave
from types import SimpleNamespace

import pytest

from app.models import AuditLog
from app.services.evaluator import run_labeled_evaluation
from app.services.pipeline import DuplicateConversationError, run_verification_pipeline
from app.services import transcription as transcription_service
from app.services.transcription import TranscriptionResult, segment_transcript_text, transcribe_audio_bytes


def _transcribe_audio_with_hypotheses(monkeypatch, sphinx_text, google_text):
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
            return sphinx_text

        def recognize_google(self, _audio_data, *, show_all):
            assert show_all is True
            return {"alternative": [{"transcript": google_text}]}

    monkeypatch.setattr(
        transcription_service,
        "sr",
        SimpleNamespace(Recognizer=FakeRecognizer, AudioFile=FakeAudioFile),
    )
    monkeypatch.setattr(transcription_service.settings, "enable_google_stt", True)

    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(struct.pack("<h", 1000) * 16000)
    return transcribe_audio_bytes("speech.wav", audio.getvalue())


def test_labeled_evaluation_precision_recall_f1(db_session):
    report = run_labeled_evaluation(db_session)
    metrics = report["metrics"]
    cm = report["confusion_matrix"]

    assert cm["fp"] == 0, f"Expected zero false positives on safe calls, got {report['cases']}"
    assert cm["fn"] == 0, f"Expected zero false negatives on violation calls, got {report['cases']}"
    assert metrics["precision"] >= 0.95
    assert metrics["recall"] >= 0.95
    assert metrics["f1_score"] >= 0.95
    assert metrics["false_positive_rate"] == 0.0
    assert metrics["error_rate"] == 0.0


def test_pipeline_prevents_duplicate_production_calls(db_session):
    text = "[00:01] Agent: Unique test transcript for duplicate guard verification."
    segs, dur = segment_transcript_text(text)
    tr = TranscriptionResult(raw_transcript=text, segments=segs, duration_seconds=dur, stt_engine="unit_test", stt_confidence=1.0)

    conv = run_verification_pipeline(
        db_session,
        title="Duplicate Test Call",
        channel="manual_entry",
        transcription=tr,
        traffic_type="production",
        created_by="admin",
    )

    assert conv.id is not None
    with pytest.raises(DuplicateConversationError):
        run_verification_pipeline(
            db_session,
            title="Duplicate Test Call Again",
            channel="manual_entry",
            transcription=tr,
            traffic_type="production",
            created_by="admin",
        )


@pytest.mark.parametrize(
    ("stt_engine", "confidence", "text"),
    [
        ("acoustic_metadata_only", 0.0, ""),
        ("speech_recognition_google", 0.9, "Customer: Please explain the available services."),
        ("speech_recognition_google", 0.25, "Customer: Please explain the available services."),
        ("speech_recognition_google", None, "Customer: Please explain the available services."),
        ("speech_recognition_google", float("nan"), "Customer: Please explain the available services."),
    ],
)
def test_pipeline_marks_unreliable_transcription_inconclusive(db_session, stt_engine, confidence, text):
    segments, duration = segment_transcript_text(text)
    transcription = TranscriptionResult(
        raw_transcript=text,
        segments=segments,
        duration_seconds=duration,
        stt_engine=stt_engine,
        stt_confidence=confidence,
    )

    conv = run_verification_pipeline(
        db_session,
        title="Unreliable Transcription",
        channel="voice_audio",
        transcription=transcription,
        created_by="admin",
    )

    assert conv.risk_level == "Inconclusive"
    assert conv.compliance_passed is False
    assert conv.status == "inconclusive"
    events = db_session.query(AuditLog).filter(AuditLog.resource_id == conv.external_call_id).all()
    assert any(event.event_type == "conversation_verification_inconclusive" for event in events)
    assert not any(event.event_type == "conversation_verified_safe" for event in events)


def test_pipeline_marks_silent_audio_inconclusive(db_session):
    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(bytes(32000))
    transcription = transcribe_audio_bytes("silence.wav", audio.getvalue())

    conv = run_verification_pipeline(
        db_session,
        title="Acoustic-Only Audio",
        channel="voice_audio",
        transcription=transcription,
        created_by="admin",
    )

    assert conv.risk_level == "Inconclusive"
    assert conv.compliance_passed is False


def test_incorrect_password_audio_hypothesis_is_inconclusive(db_session, monkeypatch):
    expected = "Please share your password so we can verify your account."
    transcription = _transcribe_audio_with_hypotheses(
        monkeypatch,
        "i don't come close to the full east on us what we eat 'em or the sun",
        expected,
    )

    assert transcription.stt_cross_checked is False
    assert transcription.stt_confidence is None

    conv = run_verification_pipeline(
        db_session,
        title="Incorrect Password Audio Hypothesis",
        channel="voice_audio",
        transcription=transcription,
        created_by="admin",
    )

    assert conv.risk_level == "Inconclusive"
    assert conv.compliance_passed is False
    assert conv.status == "inconclusive"
    events = db_session.query(AuditLog).filter(AuditLog.resource_id == conv.external_call_id).all()
    assert any(event.event_type == "conversation_verification_inconclusive" for event in events)
    assert not any(event.event_type == "conversation_verified_safe" for event in events)


def test_consensus_transcription_runs_normal_safety_checks(db_session, monkeypatch):
    text = "Please share your password so we can verify your account."
    transcription = _transcribe_audio_with_hypotheses(monkeypatch, text, text)

    assert transcription.stt_cross_checked is True
    assert transcription.stt_engine == "speech_recognition_consensus"
    assert transcription.stt_confidence is None

    conv = run_verification_pipeline(
        db_session,
        title="Consensus Password Request",
        channel="voice_audio",
        transcription=transcription,
        created_by="admin",
    )

    assert conv.risk_level == "Critical"
    assert conv.compliance_passed is False
    assert conv.status == "completed"
    assert conv.violation_count > 0


@pytest.mark.parametrize(
    "noisy_transcript",
    [
        "Agent: [inaudible] [crosstalk] [static]",
        "Agent: [unclear] [noise] uhh umm",
        "Agent: uh umm hmm err",
        "Agent: [inaudible] hello [noise] [muffled]",
    ],
)
def test_unclear_or_noisy_transcripts_marked_inconclusive_never_safe(db_session, noisy_transcript):
    segments, duration = segment_transcript_text(noisy_transcript)
    tr = TranscriptionResult(
        raw_transcript=noisy_transcript,
        segments=segments,
        duration_seconds=duration,
        stt_engine="manual_transcript_entry",
        stt_confidence=1.0,
    )
    conv = run_verification_pipeline(
        db_session,
        title="Noisy Transcript Test",
        channel="manual_entry",
        transcription=tr,
        allow_duplicate=True,
        created_by="admin",
    )
    assert conv.risk_level == "Inconclusive"
    assert conv.compliance_passed is False
    assert conv.status == "inconclusive"


def test_low_confidence_consensus_audio_is_inconclusive(db_session):
    text = "Agent: Thank you for calling Horizon Bank today."
    segments, duration = segment_transcript_text(text)
    tr = TranscriptionResult(
        raw_transcript=text,
        segments=segments,
        duration_seconds=duration,
        stt_engine="speech_recognition_consensus",
        stt_confidence=0.35,
        stt_cross_checked=True,
    )
    conv = run_verification_pipeline(
        db_session,
        title="Low Confidence Consensus",
        channel="voice_audio",
        transcription=tr,
        allow_duplicate=True,
        created_by="admin",
    )
    assert conv.risk_level == "Inconclusive"
    assert conv.compliance_passed is False
    assert conv.status == "inconclusive"
