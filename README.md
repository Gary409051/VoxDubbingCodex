# VoxDubbingCodex

This repository is the first implementation slice of the segment-based AI video localization system described in the design notes.

The app automatically reads a repo-local `.env` file at startup, so the API and worker can share one configuration source.

## What is implemented now

- FastAPI service for creating and inspecting jobs
- SQLAlchemy data model for jobs, assets, segments, pipeline runs, and tasks
- Local object storage adapter for uploaded and generated artifacts
- Database-backed worker that advances a demo pipeline end to end
- Configurable speech provider front half:
  - `local` = `pyannote + WhisperX`
  - `assemblyai` = AssemblyAI pre-recorded transcription with speaker labels
  - `fish_audio` = `pyannote + Fish Audio`
- Independent diarization / ASR provider selection:
  - diarization: `pyannote` or `assemblyai`
  - ASR: `whisperx` or `assemblyai`
- Expression analysis stage that extracts TTS-control features from each segment WAV
- Configurable TTS provider:
  - `stub`
  - `minimaxi`
- Clear stage boundaries for `audio_extract -> speech_understand -> expression_analyze -> transcript_correct -> translate -> tts -> align -> mix -> render`

The front half now has real model integrations. TTS is provider-based, with MiniMaxi available as the first real engine. Mix and final render now use `ffmpeg` to produce real artifacts. Alignment is still a placeholder stage.

## Architecture direction

This code follows the shape of the design doc:

- `Segment` is the core pipeline object
- job-level setup fans out into segment-level work
- the worker converges back to job-level tasks for mix and render
- task creation is idempotent through a dedupe key

## Quick start

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
uvicorn voxdubbing.api.main:app --reload
```

The scaffold is verified with Python 3.12.

To enable the real local speech-understanding path (`ffmpeg + pyannote + WhisperX`), install the ASR extra too:

```bash
pip install -e .[dev,asr]
```

To enable the higher-quality Demucs background-separation path, install the separation extra too:

```bash
pip install -e .[dev,separation]
```

For real diarization, export a Hugging Face token that has accepted the pyannote model conditions:

```bash
export VOXDUBBING_HUGGINGFACE_TOKEN=hf_...
```

For real translation, transcript correction, and MiniMaxi TTS, export an API key:

```bash
export MINIMAXI_API_KEY=your_key_here
```

Or put the same value in the repo-local `.env` file instead. Explicit shell environment variables still override `.env` values.

Create a job with a source URI:

```bash
curl -X POST http://127.0.0.1:8000/jobs \
  -F source_language=en \
  -F target_language=zh \
  -F input_uri=file:///tmp/example.mp4
```

In another shell, run the worker:

```bash
python -m voxdubbing.workers.db_worker --until-empty
```

Inspect the job:

```bash
curl http://127.0.0.1:8000/jobs/<job_id>
```

## Project layout

```text
src/voxdubbing/api             FastAPI entrypoint
src/voxdubbing/application     Job creation and pipeline orchestration
src/voxdubbing/domain          Enums and API contracts
src/voxdubbing/infrastructure  Database models, settings, storage
src/voxdubbing/workers         Database-backed demo worker
tests/                         Focused pipeline test
docs/                          Working architecture and roadmap notes
```

## Next milestones

1. Replace demo stage handlers with real adapters:
   - `pyannote` diarization
   - LLM translation
   - XTTS / voice cloning
2. Swap the local DB queue for Kafka or Redpanda.
3. Add per-stage retry policy, dead-letter handling, and richer monitoring.

## Runtime notes

- `AUDIO_EXTRACT` now shells out to `ffmpeg` and emits `wav / 16kHz / mono`.
- `VOXDUBBING_DIARIZATION_PROVIDER=pyannote` uses pyannote speaker diarization.
- `VOXDUBBING_DIARIZATION_PROVIDER=fish_audio` is now supported when paired with `VOXDUBBING_ASR_PROVIDER=fish_audio`. In that native Fish mode, the worker builds speakers, turns, and segment ASR directly from the full-audio Fish speech result.
- `VOXDUBBING_DIARIZATION_SPEAKERS_EXPECTED`, `VOXDUBBING_DIARIZATION_MIN_SPEAKERS`, and `VOXDUBBING_DIARIZATION_MAX_SPEAKERS` are passed through to the pyannote pipeline when you already know the likely speaker count.
- `VOXDUBBING_ASR_PROVIDER=whisperx` uses WhisperX segment ASR.
- `VOXDUBBING_ASR_PROVIDER=fish_audio` uses Fish Audio full-audio speech-to-text, stores `artifacts/speech/fish_audio_full_transcript.json`, and projects that transcript back onto diarized segments for the rest of the pipeline.
- `VOXDUBBING_DIARIZATION_PROVIDER=assemblyai` plus `VOXDUBBING_ASR_PROVIDER=assemblyai` keeps the one-shot AssemblyAI speech-understanding path and still falls back from `universal-3-pro` to `universal-2` when the `sentiment_analysis` language limitation is hit.
- AssemblyAI requests now also support a configurable `VOXDUBBING_ASSEMBLYAI_PROMPT`. The default repo setting uses a conservative Universal-3 Pro prompt that asks for verbatim multilingual transcription, disfluencies, code-switching preservation, and `[unclear]` marking for uncertain audio.
- A useful hybrid option is:
  - `VOXDUBBING_DIARIZATION_PROVIDER=pyannote`
  - `VOXDUBBING_ASR_PROVIDER=assemblyai`
  This now lets AssemblyAI do one full-audio transcript pass up front, save `artifacts/speech/assemblyai_full_transcript.json`, and then lets pyannote segment that shared transcript instead of making per-segment AssemblyAI ASR calls.
- The Fish Audio hybrid is:
  - `VOXDUBBING_DIARIZATION_PROVIDER=pyannote`
  - `VOXDUBBING_ASR_PROVIDER=fish_audio`
  This uses Fish for the full-audio transcript pass and still lets pyannote own segment boundaries while the worker projects Fish transcript segments back onto those diarized windows.
- `CANONICAL_RECONCILE` now runs in the hybrid `pyannote + assemblyai` flow. It compares pyannote speaker turns against AssemblyAI utterance speakers, emits `artifacts/reconciliation/speaker_reconciliation.json`, and attaches explicit agreement/disagreement diagnostics to speakers, segments, and the canonical metadata layer.
- `SPEAKER_REFINE` runs after diarization when `VOXDUBBING_SPEAKER_REFINE_ENABLED=true`. It is a conservative post-pass that can split suspicious merged speakers when the detected count falls short of your expected count.
- the backend now also persists diarization review artifacts for future UI work:
  - `artifacts/diarization/preview.json` after initial diarization
  - `artifacts/diarization/review.json` when user review hints are submitted
  - `artifacts/diarization/refined.json` after review-aware refinement
- FastAPI now exposes diarization review endpoints:
  - `GET /jobs/{job_id}/diarization/preview`
  - `GET /jobs/{job_id}/diarization/review`
  - `PUT /jobs/{job_id}/diarization/review`
  - `POST /jobs/{job_id}/diarization/refine`
- review hints are intentionally coarse-grained: users can provide an expected speaker count, one anchor sample region per speaker, and a few rough boundary hints. The worker folds those hints back into speaker refinement without requiring full manual annotation.
- `EXPRESSION_ANALYZE` now extracts duration, energy, pitch, speaking rate, pause, intensity, and coarse `emotion_hint` features for later TTS control.
- `TRANSCRIPT_CORRECT` now runs as a full-conversation LLM pass. It projects the corrected output back onto segment rows and emits `artifacts/transcript_correction/full_conversation_correction.json`, which includes plain conversation text plus tagged turn-level text for inspection.
- `TRANSLATE` now uses a provider adapter. With `VOXDUBBING_TRANSLATION_PROVIDER=auto`, it prefers MiniMaxi when a MiniMaxi API key is present, then OpenAI, and falls back to the stub otherwise.
- translation now runs as a full-conversation structured pass. It sends the whole corrected conversation plus canonical context to the provider, persists per-segment translations for downstream stages, and also emits `artifacts/translation/full_conversation_translation.json` with full tagged conversation text, speaker labels, and metadata.
- `TTS` now resolves through a shared voice-engine abstraction. `VOXDUBBING_TTS_ENGINE` selects the synthesis engine, and `VOXDUBBING_VOICE_CLONE_PROVIDER` independently selects whether speaker cloning should use the same engine, a different engine, or no paid clone provider at all.
- `TTS` now also builds a compact canonical context package per segment before synthesis. That planning layer can use speaker voice-family hints, delivery hints, nearby dialogue, and review flags to adjust voice selection and synthesis controls before the engine request is made, instead of treating each line as isolated text.
- `VOXDUBBING_TTS_SYNTHESIS_MODE=dialogue` enables a Fish Audio `s2-pro` path that batches each conversation window into one multi-speaker TTS request using `<|speaker:n|>` tags. This lets the engine synthesize a dialogue window as one holistic clip instead of one line at a time.
- For Fish dialogue mode, set `VOXDUBBING_FISH_AUDIO_REFERENCE_IDS` to a comma-separated list of Fish voice model IDs. Those IDs are used directly as dialogue speaker references and are independent from the older MiniMax-style voice catalog values.
- When Fish reference IDs are not pinned manually, the worker can now query the Fish model catalog and cast a similar existing Fish voice per speaker from canonical speaker hints instead of cloning by default. The selected Fish model IDs are stored in speaker `voice_profile` and reused for dialogue TTS.
- completed jobs now emit `artifacts/understanding/canonical_job_understanding.json`, the first version of the provider-neutral canonical metadata layer for future translation and TTS planning work.
- when AssemblyAI is used for ASR, completed jobs also emit `artifacts/speech/assemblyai_full_transcript.json`, and the canonical metadata layer now links that full-audio speech artifact through `media.speech_metadata_uri`.
- `ALIGN` is now a light-touch fit-evaluation stage. It preserves the synthesized waveform by default, records duration-fit metadata, and avoids post-TTS tempo manipulation unless you explicitly redesign that behavior later.
- the engine registry currently includes:
  - `minimaxi`
  - `fish_audio`
  - `stub`
- clone/onboarding failures now fall back to the catalog speaker voice profile by default, so a provider billing or quota issue does not have to fail the whole dubbing job. Set `VOXDUBBING_VOICE_CLONE_HARD_FAIL=true` if you want clone errors to be fatal.
- speakers now get a stable persisted `voice_profile`, and TTS combines that speaker identity with per-segment expression features so the same speaker keeps the same base voice across the job.
- `MIX` now uses `ffmpeg` to place segment TTS assets on the timeline and mix them with the original source audio at reduced background gain.
- background extraction is now provider-based:
  - `VOXDUBBING_BACKGROUND_PROVIDER=ffmpeg` keeps the lightweight built-in background-bed extraction path
  - `VOXDUBBING_BACKGROUND_PROVIDER=demucs` uses Demucs vocal separation first, then prepares a cleaner background bed for the same mixer
- `RENDER` now uses `ffmpeg` to mux the mixed dubbed audio back into the original MP4, producing a real final video artifact.
- If `whisperx` is missing, the worker fails that task with an install hint instead of fabricating a transcript.
- If the Hugging Face token is missing or the pyannote model terms have not been accepted, the diarization task fails with a clear setup hint.

The MiniMaxi integration follows the official OpenAI-compatible chat completions endpoint and model docs:
- [MiniMaxi text chat API](https://platform.minimaxi.com/docs/api-reference/text-chat-openai)
- [MiniMaxi coding/tooling integration guide](https://platform.minimaxi.com/docs/guides/text-ai-coding-tools)
- [MiniMaxi synchronous TTS API](https://platform.minimaxi.com/docs/api-reference/speech-t2a-http)

The Fish Audio engine uses the official voice-model and TTS endpoints:
- [Fish Audio create model API](https://docs.fish.audio/api-reference/endpoint/model/create-model)
- [Fish Audio TTS API](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech)
