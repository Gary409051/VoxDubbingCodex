# VoxDubbing Architecture Roadmap

## Status

This document records the currently approved project direction as of 2026-05-01.
It is the working source of truth for the next major architecture shift.

## Core Product Principles

1. Natural synthesized speech is more important than exact duration matching.
2. Post-TTS waveform manipulation should be minimized.
3. Emotion, energy, cadence, phrasing, and performance quality matter more than tight segment-fit.
4. Timing control should move upstream into planning before TTS, not be forced onto the final waveform after TTS.
5. "ASR" should be treated as a broader speech-understanding layer, not only plain text extraction.

## Direction Agreed

### Alignment

- `ALIGN` should be a light-touch fit-evaluation stage.
- It should preserve the synthesized waveform by default.
- It should report fit status and timing metadata instead of aggressively retiming the speech.

### Speech Understanding

- Full-audio transcription is preferred over segment-first ASR.
- AssemblyAI should be used as a full-audio speech-understanding provider where useful.
- pyannote remains valuable for acoustic diarization.
- AssemblyAI and pyannote should be reconciled instead of forcing an exclusive choice.

### Canonical Metadata Layer

- Raw provider outputs should not be the downstream contract.
- The repo should maintain an internal canonical metadata layer that:
  - normalizes provider outputs
  - reconciles disagreements
  - enriches speaker/transcript metadata
  - becomes the source of truth for translation, TTS planning, and evaluation

### Translation

- Translation should consume full-context metadata, not only isolated segment text.
- It should preserve segment identity and remain structurally compatible with downstream dubbing.

### TTS

- TTS should be guided by upstream planning rather than downstream waveform correction.
- Fish Audio is the most promising documented candidate for future multi-speaker dialogue TTS.
- MiniMax remains a useful current engine for expressive single-voice synthesis and cloning.
- LOVO AI is a planned alternative provider.

### Provider Flexibility

- AssemblyAI should not become a single point of dependency.
- Deepgram is the planned alternative speech-understanding provider.
- Fish Audio and LOVO AI are planned TTS alternatives.
- The architecture should remain provider-neutral between normalization/planning and engine-specific execution.

## Implementation Phases

### Phase 0: Evaluation Set

Completed.

Deliverables:
- fixed benchmark clips under `samples/eval/`
- manifest file with benchmark metadata

### Phase 1: Canonical Metadata Foundation

Goal:
- Define internal schemas for job understanding and use them as the project’s normalized speech-understanding representation.

Deliverables:
- canonical schema module
- canonical JSON artifact written per job
- initial normalization from current pipeline state

### Phase 2: Full-Audio Speech Understanding

Goal:
- Replace segment-first ASR assumptions with full-audio transcription and structured outputs.

Planned work:
- full-audio AssemblyAI transcript stage
- raw provider response artifacts
- prompt/keyterms experiment support
- normalized transcript/utterance/word capture

### Phase 3: Dual-Diarization and Reconciliation

Goal:
- Combine pyannote and provider-native speaker structure into a more reliable speaker layer.

Planned work:
- pyannote full-audio diarization
- provider/native speaker sequence capture
- reconciliation logic
- disagreement diagnostics

### Phase 4: Canonical Enrichment

Goal:
- Attach additional metadata needed by translation and TTS planning.

Planned work:
- paragraphs / chapters
- entities
- sentiment
- acoustic summaries
- voice-family hints
- review flags and diagnostics

### Phase 5: Full-Context Translation

Goal:
- Translate using the full transcript picture while preserving segment-level structure.

Planned work:
- full-context prompt format
- structured output preserving IDs and grouping
- translation notes and provenance

### Phase 6: TTS Planning Refactor

Goal:
- Move timing/style/emotion planning upstream of synthesis.

Planned work:
- provider-neutral TTS planning layer
- improved voice-family routing
- richer style / emotion mapping
- regeneration strategies for poor-fit lines

### Phase 7: Evaluation and Diagnostics

Goal:
- Make quality changes measurable and repeatable.

Planned work:
- per-job diagnostics artifacts
- evaluation reports
- fixed benchmark comparisons

## Immediate Milestone

The next active milestone is:

### Canonical Metadata v1

Requirements:
- stable internal schema
- current job state can be normalized into canonical JSON
- artifact is persisted with completed jobs
- future provider integrations must target this schema instead of inventing ad hoc downstream structures

## Notes

- The current alignment implementation has already been shifted toward fit evaluation and waveform preservation.
- Remaining quality work is expected to be mostly upstream.
- Future provider additions should preserve the canonical metadata and provider-neutral planning design.
