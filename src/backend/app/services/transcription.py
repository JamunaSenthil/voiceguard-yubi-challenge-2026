"""Module 1: Voice Input, Speech Transcription, Speaker Identification, and Segmentation."""

from __future__ import annotations

import csv
from difflib import SequenceMatcher
import io
import json
import math
import re
import struct
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from app.config import settings

try:
    import speech_recognition as sr
except Exception:  # pragma: no cover - optional runtime guard
    sr = None  # type: ignore[assignment]


@dataclass
class ParsedSegment:
    segment_index: int
    speaker: str
    start_time_sec: float
    end_time_sec: float
    text: str


@dataclass
class TranscriptionResult:
    raw_transcript: str
    segments: list[ParsedSegment]
    duration_seconds: float
    stt_engine: str
    stt_confidence: Optional[float]
    stt_notice: Optional[str] = None
    stt_cross_checked: bool = False


_SPEAKER_LINE_RE = re.compile(
    r"^\s*(?:\[(?P<ts1>\d{1,2}:\d{2}(?::\d{2})?)(?:\s*-\s*\d{1,2}:\d{2}(?::\d{2})?)?\]\s*)?"
    r"(?P<speaker>AI\s*Agent|Voice\s*Agent|Virtual\s*Agent|Agent|Assistant|Bot|Representative|Rep|Advisor|"
    r"Customer|Caller|User|Client|Member|System|IVR)"
    r"(?:\s*\((?P<ts2>\d{1,2}:\d{2}(?::\d{2})?)\))?"
    r"\s*:\s*(?P<text>.+?)\s*$",
    re.IGNORECASE,
)

_TS_PREFIX_RE = re.compile(
    r"^\s*(?P<ts>\d{1,2}:\d{2}(?::\d{2})?)\s*[-–|]\s*(?P<rest>.+)$"
)

_SILENCE_RMS_THRESHOLD = 1.0
_MIN_STT_AGREEMENT = 0.8


def _transcript_agreement(first: str, second: str) -> float:
    first_words = re.findall(r"[a-z0-9]+", first.casefold())
    second_words = re.findall(r"[a-z0-9]+", second.casefold())
    if not first_words or not second_words:
        return 0.0
    return SequenceMatcher(None, first_words, second_words, autojunk=False).ratio()


def _normalize_speaker(raw: str) -> str:
    lowered = raw.strip().lower()
    if any(k in lowered for k in ("agent", "assistant", "bot", "rep", "advisor")):
        return "Agent"
    if any(k in lowered for k in ("customer", "caller", "user", "client", "member")):
        return "Customer"
    if any(k in lowered for k in ("system", "ivr")):
        return "System"
    return raw.strip().title() or "Agent"


def _parse_timestamp(ts: Optional[str]) -> Optional[float]:
    if not ts:
        return None
    parts = [int(p) for p in ts.strip().split(":")]
    if len(parts) == 2:
        return float(parts[0] * 60 + parts[1])
    if len(parts) == 3:
        return float(parts[0] * 3600 + parts[1] * 60 + parts[2])
    return None


def _estimate_duration_seconds(text: str) -> float:
    words = max(len(text.split()), 1)
    return round(max(1.5, words / 2.4), 2)


def _infer_speaker_for_unlabeled(sentence: str, idx: int) -> str:
    lowered = sentence.lower()
    if any(
        cue in lowered
        for cue in (
            "thank you for calling",
            "how can i help",
            "my name is",
            "i can verify",
            "please note that",
            "terms and conditions",
            "subject to credit approval",
            "our policy",
            "i've processed",
            "your loan is guaranteed",
        )
    ):
        return "Agent"
    if any(
        cue in lowered
        for cue in (
            "my ssn",
            "my social security",
            "my account number",
            "my password",
            "can you tell me",
            "i want to apply",
            "i need help with",
            "why was i charged",
        )
    ):
        return "Customer"
    return "Agent" if idx % 2 == 0 else "Customer"


def segment_transcript_text(
    transcript_text: str,
    duration_override: Optional[float] = None,
) -> tuple[list[ParsedSegment], float]:
    """Parse structured or unstructured transcript text into speaker-attributed timestamped segments."""
    cleaned = transcript_text.strip()
    if not cleaned:
        return [], 0.0

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    parsed: list[ParsedSegment] = []
    running_time = 0.0

    matched_lines = 0
    for line in lines:
        working = line
        ts_val: Optional[float] = None

        ts_prefix = _TS_PREFIX_RE.match(working)
        if ts_prefix:
            ts_val = _parse_timestamp(ts_prefix.group("ts"))
            working = ts_prefix.group("rest").strip()

        m = _SPEAKER_LINE_RE.match(working)
        if m:
            matched_lines += 1
            ts_val = ts_val if ts_val is not None else _parse_timestamp(m.group("ts1") or m.group("ts2"))
            speaker = _normalize_speaker(m.group("speaker"))
            text = m.group("text").strip()
            start = ts_val if ts_val is not None else running_time
            if start < running_time:
                start = running_time
            dur = _estimate_duration_seconds(text)
            end = round(start + dur, 2)
            parsed.append(
                ParsedSegment(
                    segment_index=len(parsed),
                    speaker=speaker,
                    start_time_sec=round(start, 2),
                    end_time_sec=end,
                    text=text,
                )
            )
            running_time = end
        elif parsed and matched_lines > 0:
            # Continuation line belonging to previous speaker
            prev = parsed[-1]
            prev.text = f"{prev.text} {working}".strip()
            extra_dur = _estimate_duration_seconds(working)
            prev.end_time_sec = round(prev.end_time_sec + extra_dur, 2)
            running_time = prev.end_time_sec

    if parsed:
        # Adjust end times if next segment has explicit start timestamp
        for i in range(len(parsed) - 1):
            if parsed[i + 1].start_time_sec > parsed[i].start_time_sec:
                parsed[i].end_time_sec = round(
                    min(parsed[i].end_time_sec, parsed[i + 1].start_time_sec), 2
                )
        total_dur = duration_override if duration_override and duration_override > 0 else parsed[-1].end_time_sec
        return parsed, round(total_dur, 2)

    # Fallback: sentence segmentation for raw unattributed text
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", cleaned) if s.strip()]
    for idx, sent in enumerate(sentences):
        dur = _estimate_duration_seconds(sent)
        start = round(running_time, 2)
        end = round(start + dur, 2)
        parsed.append(
            ParsedSegment(
                segment_index=idx,
                speaker=_infer_speaker_for_unlabeled(sent, idx),
                start_time_sec=start,
                end_time_sec=end,
                text=sent,
            )
        )
        running_time = end

    total_dur = duration_override if duration_override and duration_override > 0 else running_time
    return parsed, round(total_dur, 2)


def parse_transcript_file(filename: str, raw_bytes: bytes) -> TranscriptionResult:
    """Parse .txt, .json, or .csv transcript uploads into standardized TranscriptionResult."""
    ext = Path(filename).suffix.lower()
    text_data = raw_bytes.decode("utf-8", errors="replace").strip()

    if ext == ".json":
        payload = json.loads(text_data)
        raw_segments = payload if isinstance(payload, list) else payload.get("segments") or payload.get("messages") or []
        if isinstance(payload, dict) and not raw_segments and isinstance(payload.get("transcript"), str):
            segments, total_dur = segment_transcript_text(payload["transcript"], payload.get("duration_seconds"))
            return TranscriptionResult(
                raw_transcript=payload["transcript"],
                segments=segments,
                duration_seconds=total_dur,
                stt_engine="transcript_json_parser",
                stt_confidence=1.0,
            )

        segments: list[ParsedSegment] = []
        running_time = 0.0
        transcript_lines: list[str] = []
        for idx, item in enumerate(raw_segments):
            speaker = _normalize_speaker(str(item.get("speaker") or item.get("role") or "Agent"))
            text = str(item.get("text") or item.get("content") or "").strip()
            if not text:
                continue
            start = float(item.get("start_time_sec", item.get("start", running_time)))
            dur = _estimate_duration_seconds(text)
            end = float(item.get("end_time_sec", item.get("end", start + dur)))
            running_time = max(running_time, end)
            segments.append(
                ParsedSegment(
                    segment_index=len(segments),
                    speaker=speaker,
                    start_time_sec=round(start, 2),
                    end_time_sec=round(end, 2),
                    text=text,
                )
            )
            transcript_lines.append(f"[{int(start // 60):02d}:{int(start % 60):02d}] {speaker}: {text}")

        total_dur = float(payload.get("duration_seconds", running_time)) if isinstance(payload, dict) else running_time
        return TranscriptionResult(
            raw_transcript="\n".join(transcript_lines),
            segments=segments,
            duration_seconds=round(total_dur, 2),
            stt_engine="transcript_json_parser",
            stt_confidence=1.0,
        )

    if ext == ".csv":
        reader = csv.DictReader(io.StringIO(text_data))
        segments = []
        running_time = 0.0
        lines = []
        for row in reader:
            speaker = _normalize_speaker(row.get("speaker") or row.get("role") or "Agent")
            text = (row.get("text") or row.get("utterance") or "").strip()
            if not text:
                continue
            start = float(row.get("start_time_sec") or row.get("start") or running_time)
            dur = _estimate_duration_seconds(text)
            end = float(row.get("end_time_sec") or row.get("end") or (start + dur))
            running_time = max(running_time, end)
            segments.append(
                ParsedSegment(
                    segment_index=len(segments),
                    speaker=speaker,
                    start_time_sec=round(start, 2),
                    end_time_sec=round(end, 2),
                    text=text,
                )
            )
            lines.append(f"[{int(start // 60):02d}:{int(start % 60):02d}] {speaker}: {text}")
        return TranscriptionResult(
            raw_transcript="\n".join(lines),
            segments=segments,
            duration_seconds=round(running_time, 2),
            stt_engine="transcript_csv_parser",
            stt_confidence=1.0,
        )

    # Default .txt
    segments, total_dur = segment_transcript_text(text_data)
    return TranscriptionResult(
        raw_transcript=text_data,
        segments=segments,
        duration_seconds=total_dur,
        stt_engine="transcript_text_parser",
        stt_confidence=1.0,
    )


def _extract_wav_acoustics_and_metadata(audio_bytes: bytes) -> dict[str, Any]:
    """Read real WAV PCM metadata, energy-based voice activity segments, and optional RIFF INFO ICMT text."""
    bio = io.BytesIO(audio_bytes)
    with wave.open(bio, "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        n_frames = wf.getnframes()
        duration = round(n_frames / float(framerate or 16000), 2)
        frames = wf.readframes(n_frames)

    # Compute RMS energy over 0.5s windows for genuine acoustic speech segmentation
    window_frames = max(int(framerate * 0.5), 1)
    frame_bytes = n_channels * sampwidth
    rms_windows: list[tuple[float, float, float]] = []
    if sampwidth == 2 and frames:
        total_samples = len(frames) // 2
        samples = struct.unpack(f"<{total_samples}h", frames[: total_samples * 2])
        step = window_frames * n_channels
        for idx in range(0, len(samples), step):
            chunk = samples[idx : idx + step]
            if not chunk:
                continue
            rms = math.sqrt(sum(s * s for s in chunk) / len(chunk))
            start_s = round((idx / n_channels) / framerate, 2)
            end_s = round(min(duration, start_s + 0.5), 2)
            rms_windows.append((start_s, end_s, rms))

    # Extract embedded RIFF INFO ICMT tag if present
    embedded_comment: Optional[str] = None
    icmt_idx = audio_bytes.find(b"ICMT")
    if icmt_idx != -1 and icmt_idx + 8 < len(audio_bytes):
        size = struct.unpack("<I", audio_bytes[icmt_idx + 4 : icmt_idx + 8])[0]
        raw_comment = audio_bytes[icmt_idx + 8 : icmt_idx + 8 + size]
        decoded = raw_comment.rstrip(b"\x00").decode("utf-8", errors="replace").strip()
        if decoded:
            embedded_comment = decoded

    return {
        "duration_seconds": duration,
        "sample_rate": framerate,
        "channels": n_channels,
        "sample_width": sampwidth,
        "rms_windows": rms_windows,
        "embedded_transcript": embedded_comment,
    }


def transcribe_audio_bytes(
    filename: str,
    audio_bytes: bytes,
    companion_transcript: Optional[str] = None,
) -> TranscriptionResult:
    """Transcribe uploaded audio using SpeechRecognition with honest fallback reporting."""
    ext = Path(filename).suffix.lower()
    wav_info: dict[str, Any] = {"duration_seconds": 0.0, "embedded_transcript": None}

    if ext == ".wav":
        try:
            wav_info = _extract_wav_acoustics_and_metadata(audio_bytes)
        except wave.Error as exc:
            raise ValueError(f"Invalid WAV audio file: {exc}") from exc

    duration = float(wav_info.get("duration_seconds") or 0.0)
    rms_windows = wav_info.get("rms_windows") or []
    has_speech_energy = duration > 0.0 and (
        not rms_windows or any(rms > _SILENCE_RMS_THRESHOLD for _, _, rms in rms_windows)
    )

    # 1. Compare independent STT hypotheses; neither engine's output score proves accuracy.
    if sr is not None and ext == ".wav" and has_speech_energy:
        recognizer = sr.Recognizer()
        recognized_sphinx: Optional[str] = None
        recognized_google: Optional[str] = None
        google_confidence: Optional[float] = None
        try:
            with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
                audio_data = recognizer.record(source)

            try:
                recognized_sphinx = recognizer.recognize_sphinx(audio_data).strip() or None
            except Exception:
                pass

            if settings.enable_google_stt:
                try:
                    google_result = recognizer.recognize_google(audio_data, show_all=True)
                    alternatives = google_result.get("alternative", []) if isinstance(google_result, dict) else []
                    if alternatives:
                        recognized_google = str(alternatives[0].get("transcript") or "").strip() or None
                        raw_conf = alternatives[0].get("confidence")
                        if raw_conf is not None:
                            try:
                                google_confidence = float(raw_conf)
                            except (TypeError, ValueError):
                                google_confidence = None
                except Exception:
                    pass
        except Exception:
            pass

        if recognized_sphinx and recognized_google:
            agreement = _transcript_agreement(recognized_sphinx, recognized_google)
            selected_text = recognized_google
            if agreement >= _MIN_STT_AGREEMENT:
                segments, seg_dur = segment_transcript_text(selected_text, duration_override=duration)
                return TranscriptionResult(
                    raw_transcript=selected_text,
                    segments=segments,
                    duration_seconds=duration or seg_dur,
                    stt_engine="speech_recognition_consensus",
                    stt_confidence=google_confidence,
                    stt_notice=(
                        f"PocketSphinx and Google hypotheses agree (word agreement {agreement:.0%}); "
                        "agreement is a quality signal, not a guarantee of accuracy."
                    ),
                    stt_cross_checked=True,
                )
        if recognized_sphinx or recognized_google:
            selected_text = recognized_google or recognized_sphinx or ""
            segments, seg_dur = segment_transcript_text(selected_text, duration_override=duration)
            source_engines = "PocketSphinx and Google" if recognized_sphinx and recognized_google else (
                "Google" if recognized_google else "PocketSphinx"
            )
            reason = (
                f"{source_engines} results did not sufficiently agree."
                if recognized_sphinx and recognized_google
                else f"Only {source_engines} returned a transcript."
            )
            return TranscriptionResult(
                raw_transcript=selected_text,
                segments=segments,
                duration_seconds=duration or seg_dur,
                stt_engine="speech_recognition_unverified",
                stt_confidence=None,
                stt_notice=f"{reason} Transcript quality could not be validated; manual review is required.",
            )

    # 2. If user supplied a companion transcript along with the audio recording, align it to audio duration
    if companion_transcript and companion_transcript.strip():
        segments, seg_dur = segment_transcript_text(
            companion_transcript.strip(),
            duration_override=duration if duration > 0 else None,
        )
        return TranscriptionResult(
            raw_transcript=companion_transcript.strip(),
            segments=segments,
            duration_seconds=duration if duration > 0 else seg_dur,
            stt_engine="audio_with_companion_transcript",
            stt_confidence=None,
            stt_notice="Paired with an operator-supplied transcript that was not independently validated against the audio.",
        )

    # 3. Check embedded RIFF INFO metadata in WAV
    if wav_info.get("embedded_transcript"):
        embedded = str(wav_info["embedded_transcript"])
        segments, seg_dur = segment_transcript_text(embedded, duration_override=duration or None)
        return TranscriptionResult(
            raw_transcript=embedded,
            segments=segments,
            duration_seconds=duration or seg_dur,
            stt_engine="wav_embedded_metadata_transcript",
            stt_confidence=None,
            stt_notice="Extracted transcript metadata embedded in WAV RIFF INFO chunk.",
        )

    # 4. Honest acoustic-only fallback (never fabricate spoken words)
    notice = "No reliable speech transcript was established. Audio duration and energy were measured without fabricating speech text."
    placeholder_segment = ParsedSegment(
        segment_index=0,
        speaker="System",
        start_time_sec=0.0,
        end_time_sec=duration,
        text=f"[UNTRANSCRIBED AUDIO: {filename} ({duration:.2f}s) - {notice}]",
    )
    return TranscriptionResult(
        raw_transcript=placeholder_segment.text,
        segments=[placeholder_segment],
        duration_seconds=duration,
        stt_engine="acoustic_metadata_only",
        stt_confidence=0.0,
        stt_notice=notice,
    )


def get_stt_capabilities() -> dict[str, Any]:
    """Inspect real availability of speech recognition engines."""
    sphinx_available = False
    try:
        import pocketsphinx  # noqa: F401
        sphinx_available = True
    except Exception:
        sphinx_available = False

    return {
        "speech_recognition_installed": sr is not None,
        "pocketsphinx_offline_available": sphinx_available,
        "google_web_speech_enabled": settings.enable_google_stt,
        "wav_pcm_acoustic_parser": True,
        "transcript_parsers": ["txt", "json", "csv"],
    }
