from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from voxdubbing.infrastructure.assemblyai import AssemblyAISpeechResult
from voxdubbing.infrastructure.settings import Settings


_TERMINAL_PUNCTUATION = (".", "?", "!", "。", "？", "！")
_SOFT_PUNCTUATION = (",", ";", ":", "，", "；", "：")
_WEAK_ENDING_TOKENS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "but",
    "for",
    "from",
    "in",
    "of",
    "on",
    "or",
    "than",
    "that",
    "the",
    "to",
    "with",
}
_WEAK_STARTING_TOKENS = {
    "and",
    "that",
    "which",
    "who",
    "whom",
    "whose",
    "where",
    "after",
    "before",
    "until",
    "unless",
    "but",
    "or",
    "so",
    "then",
    "because",
    "if",
    "when",
    "while",
}
_DISCOURSE_START_TOKENS = {
    "but",
    "however",
    "so",
    "then",
    "well",
    "now",
    "please",
    "because",
    "if",
    "when",
    "though",
    "不过",
    "但是",
    "但",
    "可是",
    "所以",
    "然后",
    "那么",
    "于是",
    "请",
    "你",
    "我",
}
_CLAUSE_END_TOKENS = {
    "okay",
    "ok",
    "yeah",
    "yes",
    "no",
    "吗",
    "呢",
    "吧",
    "啊",
    "呀",
    "了",
    "哦",
    "喔",
}
_INTERJECTION_TOKENS = {
    "ah",
    "oh",
    "wow",
    "yay",
    "yeah",
    "ha",
    "haha",
    "哈哈",
    "耶",
    "耶过",
}


@dataclass(frozen=True)
class SegmentationInputSegment:
    speaker_id: str | None
    speaker_label: str | None
    start_seconds: float
    end_seconds: float
    overlap: bool
    metadata: dict[str, Any]


@dataclass(frozen=True)
class OptimizedSegment:
    speaker_id: str | None
    speaker_label: str | None
    start_seconds: float
    end_seconds: float
    overlap: bool
    metadata: dict[str, Any]


@dataclass(frozen=True)
class SegmentationOptimizationResult:
    segments: list[OptimizedSegment]
    report: dict[str, Any]


@dataclass(frozen=True)
class _PhraseUnit:
    speaker_label: str | None
    utterance_index: int
    start_seconds: float
    end_seconds: float
    text: str
    words: list[dict[str, Any]]
    boundary_reason: str


class SegmentOptimizer:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._hard_min_seconds = max(settings.diarization_min_segment_seconds, 0.8)
        self._ideal_min_seconds = max(self._hard_min_seconds, 1.5)
        self._ideal_max_seconds = 5.0
        configured_max = max(settings.diarization_max_segment_seconds, self._ideal_max_seconds)
        self._hard_max_seconds = min(configured_max, 7.0)
        self._preferred_split_ceiling = min(self._hard_max_seconds, 4.75)

    def optimize(
        self,
        *,
        current_segments: list[SegmentationInputSegment],
        speech_result: AssemblyAISpeechResult | None,
        source_duration_seconds: float,
    ) -> SegmentationOptimizationResult:
        if not current_segments:
            return SegmentationOptimizationResult(segments=[], report={"mode": "empty"})

        phrase_units = self._build_phrase_units(speech_result)
        if phrase_units:
            segments = self._build_from_phrase_units(
                current_segments=current_segments,
                phrase_units=phrase_units,
                source_duration_seconds=source_duration_seconds,
            )
            mode = "speech-guided"
        else:
            segments = self._build_from_existing_segments(current_segments)
            mode = "segment-fallback"

        report = {
            "mode": mode,
            "input_segment_count": len(current_segments),
            "output_segment_count": len(segments),
            "speech_utterance_count": len(speech_result.utterances) if speech_result is not None else 0,
            "micro_segment_count": sum(
                1
                for segment in segments
                if (segment.end_seconds - segment.start_seconds) < self._hard_min_seconds
            ),
            "overlong_segment_count": sum(
                1
                for segment in segments
                if (segment.end_seconds - segment.start_seconds) > self._hard_max_seconds
            ),
        }
        return SegmentationOptimizationResult(segments=segments, report=report)

    def _build_phrase_units(self, speech_result: AssemblyAISpeechResult | None) -> list[_PhraseUnit]:
        if speech_result is None:
            return []
        utterances = sorted(speech_result.utterances, key=lambda item: (item.start_seconds, item.end_seconds))
        phrase_units: list[_PhraseUnit] = []
        for utterance_index, utterance in enumerate(utterances):
            utterance_units = self._split_utterance_into_units(utterance, utterance_index)
            if utterance_units:
                last_unit = utterance_units[-1]
                if last_unit.boundary_reason not in {"strong_pause", "terminal_punctuation"}:
                    utterance_units[-1] = _PhraseUnit(
                        speaker_label=last_unit.speaker_label,
                        utterance_index=last_unit.utterance_index,
                        start_seconds=last_unit.start_seconds,
                        end_seconds=last_unit.end_seconds,
                        text=last_unit.text,
                        words=last_unit.words,
                        boundary_reason="utterance",
                    )
            phrase_units.extend(utterance_units)
        phrase_units = self._coalesce_phrase_units(phrase_units)
        phrase_units = self._split_long_phrase_units(phrase_units)
        return self._coalesce_phrase_units(phrase_units)

    def _split_utterance_into_units(self, utterance, utterance_index: int) -> list[_PhraseUnit]:
        words = list(utterance.words or [])
        utterance_text = str(utterance.text or "").strip()
        if not words:
            text = str(utterance.text or "").strip()
            if not text:
                return []
            return [
                _PhraseUnit(
                    speaker_label=getattr(utterance, "speaker_label", None),
                    utterance_index=utterance_index,
                    start_seconds=utterance.start_seconds,
                    end_seconds=utterance.end_seconds,
                    text=text,
                    words=[],
                    boundary_reason="utterance",
                )
            ]

        normalized_words = [self._normalize_word(word) for word in words]
        normalized_words = [word for word in normalized_words if word is not None]
        if not normalized_words:
            if not utterance_text:
                return []
            return [
                _PhraseUnit(
                    speaker_label=getattr(utterance, "speaker_label", None),
                    utterance_index=utterance_index,
                    start_seconds=utterance.start_seconds,
                    end_seconds=utterance.end_seconds,
                    text=utterance_text,
                    words=[],
                    boundary_reason="utterance",
                )
            ]
        if len(normalized_words) <= 1 and len(utterance_text.split()) > 1:
            return [
                _PhraseUnit(
                    speaker_label=getattr(utterance, "speaker_label", None),
                    utterance_index=utterance_index,
                    start_seconds=utterance.start_seconds,
                    end_seconds=utterance.end_seconds,
                    text=utterance_text,
                    words=normalized_words,
                    boundary_reason="utterance",
                )
            ]

        phrase_units: list[_PhraseUnit] = []
        chunk_words: list[dict[str, Any]] = [normalized_words[0]]
        chunk_reason = "word-run"
        for index in range(1, len(normalized_words)):
            previous = normalized_words[index - 1]
            current = normalized_words[index]
            gap = max(0.0, float(current["start_seconds"]) - float(previous["end_seconds"]))
            current_duration = float(previous["end_seconds"]) - float(chunk_words[0]["start_seconds"])
            previous_text = str(previous.get("text") or previous.get("word") or "").strip()
            split_reason = self._boundary_reason(
                gap_seconds=gap,
                previous_text=previous_text,
                current_duration_seconds=current_duration,
                current_word_count=len(chunk_words),
            )
            if split_reason is not None and chunk_words:
                phrase_units.append(
                    self._build_phrase_unit(
                        chunk_words,
                        split_reason,
                        speaker_label=getattr(utterance, "speaker_label", None),
                        utterance_index=utterance_index,
                    )
                )
                chunk_words = [current]
                chunk_reason = split_reason
                continue
            chunk_words.append(current)

        if chunk_words:
            phrase_units.append(
                self._build_phrase_unit(
                    chunk_words,
                    chunk_reason,
                    speaker_label=getattr(utterance, "speaker_label", None),
                    utterance_index=utterance_index,
                )
            )
        return phrase_units

    def _boundary_reason(
        self,
        *,
        gap_seconds: float,
        previous_text: str,
        current_duration_seconds: float,
        current_word_count: int,
    ) -> str | None:
        previous_token = self._edge_token(previous_text, from_end=True)
        if gap_seconds >= 0.55:
            return "strong_pause"
        if previous_token in _WEAK_ENDING_TOKENS:
            return None
        if (
            previous_text.endswith(_TERMINAL_PUNCTUATION)
            and current_duration_seconds >= 1.1
            and current_word_count >= 4
        ):
            return "terminal_punctuation"
        if (
            gap_seconds >= 0.3
            and previous_text.endswith(_SOFT_PUNCTUATION)
            and current_duration_seconds >= 1.25
            and current_word_count >= 4
        ):
            return "soft_pause_punctuation"
        if (
            current_duration_seconds >= self._ideal_max_seconds
            and current_word_count >= 5
            and (previous_text.endswith(_SOFT_PUNCTUATION) or previous_text.endswith(_TERMINAL_PUNCTUATION))
        ):
            return "duration_limit"
        return None

    def _build_phrase_unit(
        self,
        words: list[dict[str, Any]],
        boundary_reason: str,
        *,
        speaker_label: str | None,
        utterance_index: int,
    ) -> _PhraseUnit:
        text = " ".join(
            str(word.get("text") or word.get("word") or "").strip()
            for word in words
            if str(word.get("text") or word.get("word") or "").strip()
        ).strip()
        if text:
            text = re.sub(r"\s+([,.;:?!])", r"\1", text)
        return _PhraseUnit(
            speaker_label=speaker_label,
            utterance_index=utterance_index,
            start_seconds=float(words[0]["start_seconds"]),
            end_seconds=float(words[-1]["end_seconds"]),
            text=text,
            words=words,
            boundary_reason=boundary_reason,
        )

    def _coalesce_phrase_units(self, phrase_units: list[_PhraseUnit]) -> list[_PhraseUnit]:
        if not phrase_units:
            return []
        merged = sorted(phrase_units, key=lambda item: (item.start_seconds, item.end_seconds))
        changed = True
        while changed:
            changed = False
            for index in range(len(merged) - 1):
                left = merged[index]
                right = merged[index + 1]
                if self._prefer_tail_merge_with_following(merged, index):
                    continue
                if not self._should_merge_phrase_units(left, right):
                    continue
                merged[index : index + 2] = [self._merge_phrase_units(left, right)]
                changed = True
                break
        return merged

    def _prefer_tail_merge_with_following(self, phrase_units: list[_PhraseUnit], index: int) -> bool:
        if index + 2 >= len(phrase_units):
            return False
        left = phrase_units[index]
        right = phrase_units[index + 1]
        following = phrase_units[index + 2]
        right_duration = right.end_seconds - right.start_seconds
        if right_duration > 0.6 or self._word_count(right) > 2:
            return False
        if left.boundary_reason != "internal_clause_split":
            return False
        return self._looks_like_continuation_bridge(right, following)

    def _split_long_phrase_units(self, phrase_units: list[_PhraseUnit]) -> list[_PhraseUnit]:
        refined: list[_PhraseUnit] = []
        for unit in phrase_units:
            refined.extend(self._recursively_split_phrase_unit(unit))
        return refined

    def _recursively_split_phrase_unit(self, unit: _PhraseUnit) -> list[_PhraseUnit]:
        duration = unit.end_seconds - unit.start_seconds
        if len(unit.words) < 2:
            return [unit]
        if (
            duration <= self._preferred_split_ceiling
            and not self._has_detachable_tail(unit)
            and not self._has_emphatic_restart_boundary(unit)
        ):
            return [unit]

        split_index = self._select_internal_split_index(unit)
        if split_index is None:
            return [unit]

        left, right = self._split_phrase_unit_at(unit, split_index)
        return [
            *self._recursively_split_phrase_unit(left),
            *self._recursively_split_phrase_unit(right),
        ]

    def _has_detachable_tail(self, unit: _PhraseUnit) -> bool:
        if len(unit.words) < 4:
            return False
        tail_duration = float(unit.words[-1]["end_seconds"]) - float(unit.words[-1]["start_seconds"])
        if tail_duration > 0.55:
            return False
        previous_token = self._edge_token(
            str(unit.words[-2].get("text") or unit.words[-2].get("word") or ""),
            from_end=True,
        )
        return previous_token in _CLAUSE_END_TOKENS

    def _has_emphatic_restart_boundary(self, unit: _PhraseUnit) -> bool:
        if len(unit.words) < 3:
            return False
        for index in range(1, len(unit.words)):
            left_duration = float(unit.words[index - 1]["end_seconds"]) - unit.start_seconds
            next_text = str(unit.words[index].get("text") or unit.words[index].get("word") or "").strip()
            if left_duration >= 1.0 and self._starts_with_interjection(next_text):
                return True
        return False

    def _select_internal_split_index(self, unit: _PhraseUnit) -> int | None:
        word_durations = [
            max(0.01, float(word["end_seconds"]) - float(word["start_seconds"]))
            for word in unit.words
        ]
        median_duration = sorted(word_durations)[len(word_durations) // 2] if word_durations else 0.2
        total_duration = unit.end_seconds - unit.start_seconds
        target_balance = min(4.0, total_duration / 2.0)
        best_index: int | None = None
        best_score = float("-inf")

        for index in range(1, len(unit.words)):
            previous_word = unit.words[index - 1]
            current_word = unit.words[index]
            left_duration = float(previous_word["end_seconds"]) - unit.start_seconds
            right_duration = unit.end_seconds - float(current_word["start_seconds"])
            left_word_count = index
            right_word_count = len(unit.words) - index
            gap_seconds = max(0.0, float(current_word["start_seconds"]) - float(previous_word["end_seconds"]))
            previous_text = str(previous_word.get("text") or previous_word.get("word") or "").strip()
            current_text = str(current_word.get("text") or current_word.get("word") or "").strip()
            detachable_tail = (
                right_duration <= 0.6
                and right_word_count <= 2
                and self._edge_token(previous_text, from_end=True) in _CLAUSE_END_TOKENS
            )
            if not detachable_tail and (left_duration < 0.85 or right_duration < 0.85):
                continue
            if left_word_count < 2:
                continue

            score = 0.0
            boundary_cue_score = 0.0
            score -= max(0.0, left_duration - self._hard_max_seconds) * 3.5
            score -= max(0.0, right_duration - self._hard_max_seconds) * 3.5
            score -= abs(min(left_duration, self._ideal_max_seconds) - target_balance) * 0.55
            score -= abs(min(right_duration, self._ideal_max_seconds) - target_balance) * 0.55
            score += min(gap_seconds, 0.8) * 4.0
            boundary_cue_score += min(gap_seconds, 0.8) * 4.0

            previous_duration = float(previous_word["end_seconds"]) - float(previous_word["start_seconds"])
            current_duration = float(current_word["end_seconds"]) - float(current_word["start_seconds"])
            if previous_duration >= median_duration * 1.45:
                score += 1.25
            if current_duration >= median_duration * 1.45:
                score += 1.1
            if self._edge_token(previous_text, from_end=True) in _CLAUSE_END_TOKENS:
                score += 1.8
                boundary_cue_score += 1.8
            if self._starts_with_discourse_marker(current_text):
                score += 2.2
                boundary_cue_score += 2.2
            if self._starts_with_interjection(current_text):
                score += 2.4
                boundary_cue_score += 2.4
            if self._starts_with_weak_token(current_text):
                score -= 1.6
            if self._ends_with_weak_token(previous_text):
                score -= 1.6
            if detachable_tail:
                score += 2.8
                boundary_cue_score += 2.8

            if boundary_cue_score < 1.5:
                continue

            if score > best_score:
                best_score = score
                best_index = index

        if best_index is not None and best_score >= 0.5:
            return best_index
        return None

    def _split_phrase_unit_at(self, unit: _PhraseUnit, split_index: int) -> tuple[_PhraseUnit, _PhraseUnit]:
        left_words = unit.words[:split_index]
        right_words = unit.words[split_index:]
        return (
            self._build_phrase_unit(
                left_words,
                "internal_clause_split",
                speaker_label=unit.speaker_label,
                utterance_index=unit.utterance_index,
            ),
            self._build_phrase_unit(
                right_words,
                unit.boundary_reason,
                speaker_label=unit.speaker_label,
                utterance_index=unit.utterance_index,
            ),
        )

    def _should_merge_phrase_units(self, left: _PhraseUnit, right: _PhraseUnit) -> bool:
        continuation_bridge = self._looks_like_continuation_bridge(left, right)
        if (
            left.speaker_label
            and right.speaker_label
            and left.speaker_label != right.speaker_label
            and not continuation_bridge
        ):
            return False
        gap_seconds = max(0.0, right.start_seconds - left.end_seconds)
        left_duration = left.end_seconds - left.start_seconds
        right_duration = right.end_seconds - right.start_seconds
        combined_duration = right.end_seconds - left.start_seconds
        if combined_duration > self._hard_max_seconds:
            return False

        weak_continuation = self._ends_with_weak_token(left.text) or self._starts_with_weak_token(right.text)
        right_starts_relative_clause = self._starts_with_relative_clause_token(right.text)
        dependent_tail_shape = self._looks_like_dependent_tail(
            left=left,
            right=right,
            gap_seconds=gap_seconds,
            left_duration=left_duration,
            right_duration=right_duration,
            combined_duration=combined_duration,
        )
        protected_internal_boundary = (
            left.boundary_reason == "internal_clause_split"
            or right.boundary_reason == "internal_clause_split"
        )
        gap_limit = min(max(self._settings.diarization_merge_gap_seconds, 0.35), 0.45)
        if weak_continuation:
            gap_limit = max(gap_limit, 0.95)
        if right_starts_relative_clause:
            gap_limit = max(gap_limit, 1.25)
        if dependent_tail_shape:
            gap_limit = max(gap_limit, 1.35)
        if gap_seconds > gap_limit:
            return False

        if (
            left.boundary_reason == "strong_pause"
            and not weak_continuation
            and not right_starts_relative_clause
            and not dependent_tail_shape
            and left_duration >= self._hard_min_seconds
        ):
            return False

        if weak_continuation:
            return True
        if right_starts_relative_clause and not left.text.endswith(_TERMINAL_PUNCTUATION):
            return True
        if dependent_tail_shape:
            return True
        if continuation_bridge:
            return True
        if protected_internal_boundary:
            return False
        if left_duration < self._ideal_min_seconds or right_duration < self._hard_min_seconds:
            return True
        if self._word_count(left) < 4 or self._word_count(right) < 3:
            return True
        if left.utterance_index == right.utterance_index and not left.text.endswith(_TERMINAL_PUNCTUATION):
            return True
        return False

    def _merge_phrase_units(self, left: _PhraseUnit, right: _PhraseUnit) -> _PhraseUnit:
        text = " ".join(part for part in [left.text.strip(), right.text.strip()] if part).strip()
        if text:
            text = re.sub(r"\s+([,.;:?!])", r"\1", text)
        return _PhraseUnit(
            speaker_label=left.speaker_label or right.speaker_label,
            utterance_index=left.utterance_index,
            start_seconds=min(left.start_seconds, right.start_seconds),
            end_seconds=max(left.end_seconds, right.end_seconds),
            text=text,
            words=[*left.words, *right.words],
            boundary_reason=right.boundary_reason,
        )

    def _build_from_phrase_units(
        self,
        *,
        current_segments: list[SegmentationInputSegment],
        phrase_units: list[_PhraseUnit],
        source_duration_seconds: float,
    ) -> list[OptimizedSegment]:
        optimized: list[OptimizedSegment] = []
        for unit in phrase_units:
            if not unit.text.strip():
                continue
            speaker_assignment = self._assign_speaker(unit, current_segments)
            if speaker_assignment is None:
                continue
            optimized.append(
                OptimizedSegment(
                    speaker_id=speaker_assignment["speaker_id"],
                    speaker_label=speaker_assignment["speaker_label"],
                    start_seconds=round(max(0.0, unit.start_seconds), 3),
                    end_seconds=round(min(source_duration_seconds, unit.end_seconds), 3),
                    overlap=bool(speaker_assignment["overlap"]),
                    metadata={
                        "segmentation_origin": "speech_unit",
                        "boundary_reason": unit.boundary_reason,
                        "source_unit_text": unit.text,
                    },
                )
            )
        optimized = self._merge_small_segments(optimized)
        optimized = self._merge_adjacent_same_speaker_segments(optimized)
        return optimized or self._build_from_existing_segments(current_segments)

    def _build_from_existing_segments(
        self,
        current_segments: list[SegmentationInputSegment],
    ) -> list[OptimizedSegment]:
        optimized = [
            OptimizedSegment(
                speaker_id=segment.speaker_id,
                speaker_label=segment.speaker_label,
                start_seconds=round(segment.start_seconds, 3),
                end_seconds=round(segment.end_seconds, 3),
                overlap=segment.overlap,
                metadata={
                    **dict(segment.metadata or {}),
                    "segmentation_origin": "diarization_turn",
                },
            )
            for segment in current_segments
        ]
        optimized = self._merge_small_segments(optimized)
        optimized = self._merge_adjacent_same_speaker_segments(optimized)
        return optimized

    def _assign_speaker(
        self,
        unit: _PhraseUnit,
        current_segments: list[SegmentationInputSegment],
    ) -> dict[str, Any] | None:
        best_speaker: dict[str, Any] | None = None
        overlap_count = 0
        support_by_speaker: dict[str | None, dict[str, Any]] = {}
        for segment in current_segments:
            overlap = min(unit.end_seconds, segment.end_seconds) - max(unit.start_seconds, segment.start_seconds)
            if overlap <= 0:
                continue
            overlap_count += 1
            weighted_overlap = overlap * (0.45 if segment.overlap else 1.0)
            support = support_by_speaker.setdefault(
                segment.speaker_id,
                {
                    "speaker_id": segment.speaker_id,
                    "speaker_label": segment.speaker_label,
                    "weighted_overlap": 0.0,
                    "raw_overlap": 0.0,
                    "non_overlap_support": 0.0,
                    "overlap_segments": 0,
                    "segment_count": 0,
                },
            )
            support["weighted_overlap"] += weighted_overlap
            support["raw_overlap"] += overlap
            support["segment_count"] += 1
            if segment.overlap:
                support["overlap_segments"] += 1
            else:
                support["non_overlap_support"] += overlap

        if not support_by_speaker:
            return None
        ranked_support = sorted(
            support_by_speaker.values(),
            key=lambda item: (
                item["weighted_overlap"],
                item["non_overlap_support"],
                item["raw_overlap"],
                -item["overlap_segments"],
            ),
            reverse=True,
        )
        best_speaker = ranked_support[0]
        return {
            "speaker_id": best_speaker["speaker_id"],
            "speaker_label": best_speaker["speaker_label"],
            "overlap": best_speaker["overlap_segments"] > 0 or overlap_count > 1,
        }

    def _merge_small_segments(self, segments: list[OptimizedSegment]) -> list[OptimizedSegment]:
        if not segments:
            return []
        merged = list(segments)
        changed = True
        while changed:
            changed = False
            for index, segment in enumerate(list(merged)):
                duration = segment.end_seconds - segment.start_seconds
                if duration >= self._hard_min_seconds:
                    continue
                boundary_reason = str(segment.metadata.get("boundary_reason") or "")
                if boundary_reason in {"utterance", "terminal_punctuation", "strong_pause"} and duration >= 0.5:
                    continue
                merge_index = self._best_merge_neighbor_index(merged, index)
                if merge_index is None:
                    continue
                neighbor = merged[merge_index]
                new_segment = self._merge_pair(segment, neighbor)
                low_index = min(index, merge_index)
                high_index = max(index, merge_index)
                merged = merged[:low_index] + [new_segment] + merged[low_index + 1 : high_index] + merged[high_index + 1 :]
                changed = True
                break
        return merged

    def _best_merge_neighbor_index(self, segments: list[OptimizedSegment], index: int) -> int | None:
        segment = segments[index]
        candidates: list[tuple[int, tuple[int, float, float]]] = []
        for neighbor_index in (index - 1, index + 1):
            if neighbor_index < 0 or neighbor_index >= len(segments):
                continue
            neighbor = segments[neighbor_index]
            if neighbor.speaker_id != segment.speaker_id:
                continue
            gap = max(
                0.0,
                max(segment.start_seconds, neighbor.start_seconds) - min(segment.end_seconds, neighbor.end_seconds),
            )
            combined_duration = max(segment.end_seconds, neighbor.end_seconds) - min(segment.start_seconds, neighbor.start_seconds)
            score = (
                0 if combined_duration <= self._hard_max_seconds else 1,
                gap,
                combined_duration,
            )
            candidates.append((neighbor_index, score))
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[1])
        return candidates[0][0]

    def _merge_adjacent_same_speaker_segments(self, segments: list[OptimizedSegment]) -> list[OptimizedSegment]:
        if not segments:
            return []
        merged: list[OptimizedSegment] = [segments[0]]
        for segment in segments[1:]:
            previous = merged[-1]
            gap = max(0.0, segment.start_seconds - previous.end_seconds)
            combined_duration = segment.end_seconds - previous.start_seconds
            previous_reason = str(previous.metadata.get("boundary_reason") or "")
            if (
                previous.speaker_id == segment.speaker_id
                and gap <= min(self._settings.diarization_merge_gap_seconds, 0.35)
                and combined_duration <= self._hard_max_seconds
                and previous_reason not in {"utterance", "terminal_punctuation", "strong_pause", "internal_clause_split"}
            ):
                merged[-1] = self._merge_pair(previous, segment)
                continue
            merged.append(segment)
        return merged

    def _merge_pair(self, left: OptimizedSegment, right: OptimizedSegment) -> OptimizedSegment:
        ordered = sorted([left, right], key=lambda item: (item.start_seconds, item.end_seconds))
        first, second = ordered
        return OptimizedSegment(
            speaker_id=first.speaker_id,
            speaker_label=first.speaker_label,
            start_seconds=first.start_seconds,
            end_seconds=second.end_seconds,
            overlap=first.overlap or second.overlap,
            metadata={
                **dict(first.metadata),
                "segmentation_origin": "merged",
                "merged_boundary_reasons": [
                    first.metadata.get("boundary_reason"),
                    second.metadata.get("boundary_reason"),
                ],
            },
        )

    def _normalize_word(self, word: dict[str, Any]) -> dict[str, Any] | None:
        if word.get("start_seconds") is not None and word.get("end_seconds") is not None:
            start_seconds = float(word["start_seconds"])
            end_seconds = float(word["end_seconds"])
        else:
            start = word.get("start")
            end = word.get("end")
            if start is None or end is None:
                return None
            start_seconds = float(start) / 1000.0 if float(start) > 100 else float(start)
            end_seconds = float(end) / 1000.0 if float(end) > 100 else float(end)
        if end_seconds <= start_seconds:
            return None
        return {
            **word,
            "start_seconds": round(start_seconds, 3),
            "end_seconds": round(end_seconds, 3),
        }

    def _word_count(self, unit: _PhraseUnit) -> int:
        if unit.words:
            return len(unit.words)
        return len([part for part in unit.text.split() if part.strip()])

    def _ends_with_weak_token(self, text: str) -> bool:
        token = self._edge_token(text, from_end=True)
        return token in _WEAK_ENDING_TOKENS

    def _starts_with_weak_token(self, text: str) -> bool:
        token = self._edge_token(text, from_end=False)
        return token in _WEAK_STARTING_TOKENS

    def _starts_with_relative_clause_token(self, text: str) -> bool:
        token = self._edge_token(text, from_end=False)
        return token in {"that", "which", "who", "whom", "whose", "where"}

    def _looks_like_dependent_tail(
        self,
        *,
        left: _PhraseUnit,
        right: _PhraseUnit,
        gap_seconds: float,
        left_duration: float,
        right_duration: float,
        combined_duration: float,
    ) -> bool:
        if left.text.endswith(_TERMINAL_PUNCTUATION):
            return False
        if gap_seconds > 1.35:
            return False
        if combined_duration > min(self._hard_max_seconds, self._ideal_max_seconds + 0.75):
            return False
        if self._word_count(left) < 4:
            return False
        right_word_count = self._word_count(right)
        if right_duration <= 1.8 and right_word_count <= 5:
            return True
        if right_duration <= self._hard_min_seconds and right_word_count <= 6:
            return True
        if right_duration <= 2.2 and right_word_count <= 3:
            return True
        return False

    def _looks_like_continuation_bridge(self, left: _PhraseUnit, right: _PhraseUnit) -> bool:
        gap_seconds = max(0.0, right.start_seconds - left.end_seconds)
        if gap_seconds > 0.18:
            return False
        left_duration = left.end_seconds - left.start_seconds
        right_duration = right.end_seconds - right.start_seconds
        left_word_count = self._word_count(left)
        right_word_count = self._word_count(right)
        if left_duration <= 0.8 and left_word_count <= 2:
            return True
        if right_duration <= 2.6 and right_word_count <= 8 and self._starts_with_discourse_marker(right.text):
            return True
        return False

    def _edge_token(self, text: str, *, from_end: bool) -> str:
        tokens = re.findall(r"[A-Za-z0-9']+|[\u4e00-\u9fff]+", text.lower())
        if not tokens:
            return ""
        return tokens[-1] if from_end else tokens[0]

    def _starts_with_discourse_marker(self, text: str) -> bool:
        token = self._edge_token(text, from_end=False)
        return token in _DISCOURSE_START_TOKENS

    def _starts_with_interjection(self, text: str) -> bool:
        token = self._edge_token(text, from_end=False)
        return token in _INTERJECTION_TOKENS
