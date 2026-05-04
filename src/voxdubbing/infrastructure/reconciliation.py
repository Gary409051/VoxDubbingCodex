from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from voxdubbing.infrastructure.assemblyai import AssemblyAISpeechResult
from voxdubbing.infrastructure.models import Segment, Speaker


@dataclass(frozen=True)
class SpeakerReconciliationResult:
    pyannote_to_assembly_label: dict[str, str]
    assembly_to_pyannote_label: dict[str, str]
    speaker_diagnostics_by_id: dict[str, dict[str, Any]]
    segment_diagnostics_by_id: dict[str, dict[str, Any]]
    summary: dict[str, Any]


def reconcile_speaker_views(
    *,
    speakers: list[Speaker],
    segments: list[Segment],
    speech_result: AssemblyAISpeechResult,
) -> SpeakerReconciliationResult:
    speaker_by_id = {speaker.speaker_id: speaker for speaker in speakers}
    pyannote_label_votes: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    segment_overlap_cache: dict[str, list[tuple[str, float, str]]] = {}

    for segment in segments:
        speaker = speaker_by_id.get(segment.speaker_id or "")
        pyannote_label = _pyannote_label_for_segment(segment, speaker)
        overlaps: list[tuple[str, float, str]] = []
        for utterance in speech_result.utterances:
            if not utterance.speaker_label:
                continue
            overlap_seconds = min(segment.end_seconds, utterance.end_seconds) - max(
                segment.start_seconds,
                utterance.start_seconds,
            )
            if overlap_seconds <= 0:
                continue
            overlaps.append((utterance.speaker_label, overlap_seconds, utterance.text))
            if pyannote_label:
                pyannote_label_votes[pyannote_label][utterance.speaker_label] += overlap_seconds
        segment_overlap_cache[segment.segment_id] = overlaps

    pyannote_to_assembly_label = {
        pyannote_label: _dominant_label(votes)
        for pyannote_label, votes in pyannote_label_votes.items()
        if _dominant_label(votes) is not None
    }

    assembly_to_pyannote_votes: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for pyannote_label, votes in pyannote_label_votes.items():
        for assembly_label, duration in votes.items():
            assembly_to_pyannote_votes[assembly_label][pyannote_label] += duration
    assembly_to_pyannote_label = {
        assembly_label: _dominant_label(votes)
        for assembly_label, votes in assembly_to_pyannote_votes.items()
        if _dominant_label(votes) is not None
    }

    speaker_diagnostics_by_id: dict[str, dict[str, Any]] = {}
    for speaker in speakers:
        pyannote_label = speaker.label
        votes = dict(pyannote_label_votes.get(pyannote_label, {}))
        dominant_assembly = pyannote_to_assembly_label.get(pyannote_label)
        total_overlap = round(sum(votes.values()), 3)
        dominant_overlap = round(votes.get(dominant_assembly, 0.0), 3) if dominant_assembly else 0.0
        speaker_diagnostics_by_id[speaker.speaker_id] = {
            "pyannote_label": pyannote_label,
            "assemblyai_label": dominant_assembly,
            "assemblyai_label_votes_seconds": {label: round(value, 3) for label, value in votes.items()},
            "segment_count": sum(1 for segment in segments if segment.speaker_id == speaker.speaker_id),
            "overlap_seconds_total": total_overlap,
            "agreement_confidence": round(dominant_overlap / total_overlap, 3) if total_overlap > 0 else 0.0,
            "status": "mapped" if dominant_assembly else "unmapped",
        }

    segment_diagnostics_by_id: dict[str, dict[str, Any]] = {}
    status_counts: dict[str, int] = defaultdict(int)
    for segment in segments:
        speaker = speaker_by_id.get(segment.speaker_id or "")
        pyannote_label = _pyannote_label_for_segment(segment, speaker)
        overlaps = segment_overlap_cache.get(segment.segment_id, [])
        votes: dict[str, float] = defaultdict(float)
        overlap_texts: list[str] = []
        for assembly_label, overlap_seconds, utterance_text in overlaps:
            votes[assembly_label] += overlap_seconds
            if utterance_text:
                overlap_texts.append(utterance_text)
        dominant_assembly = _dominant_label(votes)
        expected_assembly = pyannote_to_assembly_label.get(pyannote_label or "")
        top_share = 0.0
        total_overlap = sum(votes.values())
        if dominant_assembly and total_overlap > 0:
            top_share = votes[dominant_assembly] / total_overlap
        if not overlaps:
            status = "no_overlap"
        elif len(votes) > 1 and top_share < 0.67:
            status = "ambiguous"
        elif expected_assembly and dominant_assembly == expected_assembly:
            status = "aligned"
        elif expected_assembly and dominant_assembly != expected_assembly:
            status = "conflicted"
        elif dominant_assembly:
            status = "mapped_locally"
        else:
            status = "unmapped"
        status_counts[status] += 1
        segment_diagnostics_by_id[segment.segment_id] = {
            "pyannote_label": pyannote_label,
            "assemblyai_expected_label": expected_assembly,
            "assemblyai_dominant_label": dominant_assembly,
            "assemblyai_label_votes_seconds": {label: round(value, 3) for label, value in votes.items()},
            "assemblyai_overlap_utterance_count": len(overlaps),
            "assemblyai_overlap_seconds_total": round(total_overlap, 3),
            "agreement_confidence": round(top_share, 3),
            "status": status,
            "assemblyai_overlap_text_preview": " ".join(overlap_texts[:2]).strip(),
        }

    summary = {
        "segment_status_counts": dict(status_counts),
        "pyannote_speaker_count": len({speaker.label for speaker in speakers}),
        "assemblyai_speaker_count": len({utterance.speaker_label for utterance in speech_result.utterances if utterance.speaker_label}),
        "mapped_speaker_count": len(pyannote_to_assembly_label),
        "unmapped_pyannote_labels": [
            speaker.label for speaker in speakers if speaker.label not in pyannote_to_assembly_label
        ],
    }
    return SpeakerReconciliationResult(
        pyannote_to_assembly_label=pyannote_to_assembly_label,
        assembly_to_pyannote_label=assembly_to_pyannote_label,
        speaker_diagnostics_by_id=speaker_diagnostics_by_id,
        segment_diagnostics_by_id=segment_diagnostics_by_id,
        summary=summary,
    )


def _dominant_label(votes: dict[str, float]) -> str | None:
    if not votes:
        return None
    return max(votes.items(), key=lambda item: item[1])[0]


def _pyannote_label_for_segment(segment: Segment, speaker: Speaker | None) -> str | None:
    if speaker is not None and speaker.label:
        return speaker.label
    label = segment.metadata_json.get("speaker_label")
    return str(label) if label else None
