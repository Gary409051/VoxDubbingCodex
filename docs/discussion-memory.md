# VoxDubbingCodex Discussion Memory

This document captures the important technology, architecture, planning, and workflow decisions from the working discussion that shaped the current system.

It is intended to preserve context, avoid repeated rediscovery, and provide a stable reference for future implementation and UI work.

## 1. Product Direction

### Quality-first principle
- Natural dubbed speech is more important than exact duration matching.
- Post-TTS waveform manipulation should be minimized.
- Timing correction should happen upstream through better transcription, translation, segmentation, and TTS planning.
- `ALIGN` should behave as a light-touch fit-evaluation stage, not an aggressive retiming stage.

### Speech understanding is more than ASR
- The pipeline should not treat ASR as plain text extraction only.
- The speech front half should produce a structured understanding package:
  - transcript
  - utterances
  - words
  - speakers
  - timestamps
  - diagnostics
  - optional sentiment/event metadata

### Full-context processing
- Transcription should use the full source audio.
- Transcript correction should operate on the full conversation first, not isolated segments.
- Translation should operate on the full conversation first, not isolated segments.
- TTS should move toward dialogue-window or holistic synthesis where supported.

## 2. Current Provider Strategy

### Active provider choices
- Diarization: `pyannote`
- ASR / speech understanding: `assemblyai`
- TTS: `fish_audio`

### Provider-neutral architecture rule
- Raw provider outputs must not become downstream contracts.
- The system should normalize provider output into an internal canonical layer.
- Translation and TTS planning should consume canonical data, not provider-shaped payloads directly.

### Provider observations from experiments
- Fish Audio TTS is currently kept as the main dialogue-oriented TTS path.
- Fish Audio ASR and diarization were explored and partially integrated, but the public ASR API response shape did not consistently deliver the richer speaker-labeled structure hoped for.
- The project therefore rolled back to:
  - `pyannote` for diarization
  - `assemblyai` for ASR
  - `fish_audio` for TTS

## 2A. Current Technology Stack

### Speech and speaker stack
- Audio extraction / render / mix: `ffmpeg`
- Background separation: local separation path already supported in the pipeline
- Diarization: `pyannote`
- Full-audio ASR / speech understanding: `assemblyai`
- Canonical normalization and downstream orchestration: internal Python modules

### Expression analysis
- Expression analysis is currently a local heuristic / DSP-style analyzer, not a cloud emotion engine.
- It computes coarse acoustic features from waveform data, including:
  - RMS / energy
  - pause structure
  - voiced ratio
  - rough pitch estimate
  - speaking rate
- It is intentionally lightweight and low compute.
- Its role is to provide coarse performance hints for downstream planning, not authoritative emotion recognition.

### TTS stack
- Main TTS engine: `fish_audio`
- Dialogue-window synthesis is the preferred richer path.
- Segment-level synthesis remains available as fallback and comparison mode.

## 3. Canonical Metadata Layer

### Architectural purpose
The canonical metadata layer is the internal source of truth for a job.

It exists so that:
- provider outputs can be normalized once
- later stages can remain provider-neutral
- disagreement and uncertainty can be made explicit
- translation and TTS can consume a richer, more stable representation

### Main canonical concepts
- media
- speakers
- words
- utterances
- segments
- paragraphs
- conversation windows
- diagnostics

### Current role in the pipeline
- full-audio speech metadata is linked into canonical
- speaker reconciliation is attached into canonical
- enrichment adds speaker hints, review reasons, paragraph structure, and conversation windows
- translation and TTS planning both consume canonical context

## 4. Speech / Speaker Architecture

### Current front-half shape
- `AUDIO_EXTRACT`
- `SPEECH_ANALYZE`
- `DIARIZE`
- `SPEAKER_REFINE`
- `SEGMENT_OPTIMIZE`
- `CANONICAL_RECONCILE`
- downstream stages

### AssemblyAI role
AssemblyAI is used as the full-audio speech-understanding provider.

The project value comes from:
- full-audio transcript
- utterances
- word timing
- speaker-labeled utterance structure where available
- optional sentiment and related metadata

### pyannote role
Pyannote is used as the acoustic diarization engine.

Its output is treated as:
- a speaker-turn signal
- not the final dubbing segmentation

### Reconciliation rule
The system should not blindly trust only one speaker view.

Instead:
- pyannote speaker turns
- AssemblyAI speech structure

are compared and reconciled, with disagreement recorded explicitly.

## 4A. Speech Prompting / Metadata Philosophy

### AssemblyAI role in prompting
- The project direction is to use AssemblyAI as a full-audio speech-understanding provider, not only a text extractor.
- Prompting should aim to improve transcript fidelity and preserve spoken-language features.
- Prompting should not be used to force unstable pseudo-structure that belongs in downstream canonical processing.

### Desired ASR metadata direction
The ideal speech-understanding layer should preserve as much useful upstream information as possible, including:
- transcript text
- utterances
- word timing
- speaker structure where reliable
- sentiment or event metadata where available
- uncertainty / diagnostics

### Architecture rule
- Use provider metadata when it is reliable.
- Derive acoustic performance hints locally when that is more stable.
- Preserve raw provider artifacts for later reprocessing and evaluation.

## 5. Segmentation Architecture

### Main conclusion from the discussion
Segmentation is a first-class problem.

Bad segmentation harms:
- transcript quality
- translation boundary quality
- TTS prosody
- dialogue batching
- UI review usefulness

### Previous weakness
The earlier pipeline effectively treated:
- diarization turns

as if they were:
- final dubbing segments

That caused:
- micro-segments
- awkward phrase cuts
- poor translation unit boundaries
- dialogue batching failures

### New segmentation direction
The project now distinguishes:

1. raw diarization turns  
2. speech structure from full-audio ASR  
3. optimized dubbing segments  
4. dialogue windows

### Current segmentation reform
A dedicated `SEGMENT_OPTIMIZE` stage was introduced.

Its current first-pass behavior:
- uses full-audio AssemblyAI speech structure when available
- builds phrase units from utterances and dense enough word timing
- preserves utterance boundaries more carefully
- merges truly tiny fragments conservatively
- rebuilds final working segments before downstream ASR projection and expression analysis

### Segmentation rules agreed in principle
The intended long-term segmentation policy is hybrid:
- acoustic evidence
  - strong pauses
  - speaker change
  - overlap
- linguistic evidence
  - punctuation
  - clause boundaries
  - semantic integrity
- dubbing constraints
  - useful duration windows
  - editability
  - rhythm / breath-group quality

### Desired target ranges
These are the qualitative targets discussed for dubbing-friendly segmentation:
- ideal segment duration roughly `1.5 - 5.0s`
- hard floor roughly `0.8s`
- hard ceiling roughly `7.0s`

### Remaining segmentation roadmap
The current optimizer is a strong first step, but not the final system.

Still desired:
- stronger clause-boundary scoring
- better pause-strength scoring
- semantic split penalties
- more explicit boundary scoring diagnostics
- UI review of optimized segments, not only diarization bands

## 5A. Segmentation Reform Status

### Implemented reform
The repo now includes a dedicated `SEGMENT_OPTIMIZE` stage.

This reform changed the pipeline from:
- diarization turns becoming final working segments too early

to:
- diarization turns acting as one signal
- full-audio speech structure helping rebuild dubbing-friendly segments before downstream stages

### Current first-pass optimizer behavior
- consume full-audio AssemblyAI speech metadata when available
- use utterance spans and sufficiently dense word timing to build phrase-like units
- avoid blindly trusting sparse micro-timestamps
- preserve utterance boundaries more carefully
- merge truly tiny fragments conservatively
- write an explicit segmentation artifact for inspection

### Why this matters
This reform is intended to reduce:
- micro-segments
- mid-phrase cuts
- bloated conversation translation prompts
- dialogue-window TTS coverage gaps
- downstream review confusion

## 6. Transcript Correction Strategy

### Current design
- transcript correction runs as a full-conversation pass first
- results are stored back per segment
- fallback iterative correction still exists

### Correction philosophy
Transcript correction should be conservative.

The discussion settled on:
- minimal edits
- preserve original structure and wording as much as possible
- only fix clear ASR errors
- preserve segment boundaries and speaker continuity

### Prompt direction
The system prompt for transcript correction was intentionally tightened to enforce:
- minimal edits
- no paraphrasing
- no style improvement
- context use only for disambiguation of clear ASR errors
- JSON-only output with internal validation

## 7. Translation Strategy

### Current design
- translation runs as a full-conversation structured pass first
- results are stored back per segment
- fallback iterative segment translation still exists

### Translation philosophy
Translation should:
- preserve meaning and intent
- remain natural and spoken
- use free translation where appropriate
- preserve or adapt disfluencies, repetitions, discourse markers, and incomplete spoken forms
- avoid over-normalizing into formal written language
- preserve segment IDs exactly

### Prompt direction
The conversation-level translation prompt was updated to emphasize:
- full-conversation context for continuity and disambiguation
- natural spoken-language dubbing output
- free rather than overly literal translation when appropriate
- preservation or adaptation of disfluencies, repetitions, discourse markers, and broken spoken structure
- JSON-only output with explicit internal self-checks

### Dubbing-specific translation requirements
Each segment translation should carry:
- `translated_text`
- `timing_strategy`
- `pause_strategy`
- `punctuation_notes`
- `phrase_count_hint`
- `notes`

## 8. TTS Strategy

### Current design
- Fish Audio is used as the TTS engine
- dialogue synthesis mode is supported
- segment mode still exists

### TTS planning philosophy
- better voice and style decisions should happen before synthesis
- canonical speaker hints and expression hints should guide TTS planning
- raw TTS should remain authoritative as much as possible
- downstream retiming should stay minimal

### Dialogue TTS direction
- Dialogue-window TTS is the intended richer synthesis path.
- Segment-level TTS still exists as fallback and for comparison.

### Voice planning principle
- Better TTS quality should come from upstream planning rather than post-synthesis stretching.
- Speaker hints, acoustic hints, and translation rhythm hints should be used before synthesis.
- Voice selection should increasingly be driven by speaker profile and canonical hints rather than blind rotation.

## 9. Diarization Review UX Direction

### Product decision
Human review should be optional but first-class.

The UI should allow:
- automatic first-pass diarization
- user review on waveform/timeline
- optional speaker count confirmation
- coarse speaker anchor regions
- iterative refine-and-review loops

### Important UX rule
Do not make users annotate everything.

The intended lightweight review model is:
- expected speaker count
- one or a few coarse sample regions per speaker
- optional tags / notes

### Backend design already started
The backend now supports:
- diarization preview artifacts
- diarization review artifacts
- diarization refined artifacts
- review endpoints
- refine trigger endpoints
- smoke-test UI review loop

### Review refinement principle
User-provided sample regions should behave as meaningful anchor/boundary guidance, not vague labels only.

## 10. Smoke-Test UI Workflow

The agreed workflow is:

1. user uploads a video clip  
2. audio extraction and separation with background  
3. initial diarization  
4. wait for user confirmation or user adjustment  
5. if adjusted, run diarization refine  
6. loop review/refine as needed  
7. continue the rest of the pipeline

The current test UI approximates this workflow and exists to support fast smoke testing before a polished frontend is built.

## 11. Current Known Engineering Lessons

### Segment health matters globally
Tiny or awkward segments can break:
- transcript correction quality
- translation prompt size and coherence
- dialogue batching
- TTS coverage
- completion bookkeeping

### Full-audio speech metadata is valuable
Using full-audio ASR structure early produces better downstream opportunities than segment-first ASR.

### Sparse word timing must be handled carefully
If ASR provides only sparse word timing inside a larger utterance, segmentation should not over-trust the sparse timing and accidentally collapse or distort good units.

### Provider outputs can be incomplete or inconsistent
The architecture should stay resilient:
- normalize what is reliable
- preserve raw artifacts
- do not over-assume undocumented fields

## 12. Current Implementation Priorities Going Forward

### Architecture / planning status
The broad multi-phase reform direction has already been partially implemented:
- canonical metadata foundation: in place
- full-audio speech understanding: in place
- reconciliation and enrichment: in place
- full-conversation correction / translation: in place
- dialogue-oriented TTS path: in place
- segmentation reform: started and now materially implemented

The remaining work is now mostly quality refinement rather than first-time scaffolding.

### Segmentation
Continue improving `SEGMENT_OPTIMIZE`:
- better candidate boundary scoring
- better semantic protection
- richer diagnostics
- better review integration

### Review UI
Move from JSON-heavy testing UI toward:
- waveform drag selection
- anchor creation from visual interactions
- review of optimized segments rather than raw diarization alone

### Translation / TTS quality
Now that the full-conversation path is in place:
- continue tuning prompts
- continue improving rhythm-aware translation
- continue improving dialogue-window synthesis behavior

### Review workflow
Continue evolving the review loop toward:
- optimized segments instead of only diarization bands
- drag-based anchor selection in the UI
- lower-friction human guidance for difficult clips

## 13. Summary

The main architecture direction established by the discussion is:

- full-audio speech understanding first
- provider-neutral canonical metadata layer
- diarization as an input signal, not final segmentation
- dedicated segmentation optimization before downstream text/audio stages
- full-conversation correction and translation
- dialogue-oriented TTS planning and synthesis
- optional but powerful human-in-the-loop review

This is the working memory of the system direction and should be kept current as the implementation evolves.
