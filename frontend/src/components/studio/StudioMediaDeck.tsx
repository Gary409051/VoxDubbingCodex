import { useRef } from "react";

import type { TranslationKey } from "../../i18n/translations";
import { StudioWaveform, type StudioWaveformLane, type StudioWaveformRange } from "./StudioWaveform";

type OriginalWaveformProps = {
  durationSeconds: number;
  points: number[];
  range: StudioWaveformRange;
  onRangeChange: (next: StudioWaveformRange) => void;
  onBoundaryChange?: (segmentId: string, edge: "start" | "end", nextValue: number) => void;
  speakerLanes: StudioWaveformLane[];
  segmentLanes: StudioWaveformLane[];
};

type Props = {
  showTtsPlayer: boolean;
  t: (key: TranslationKey) => string;
  originalWaveform?: OriginalWaveformProps;
  originalAudioUri?: string | null;
  generatedAudioUri?: string | null;
};

const defaultRange: StudioWaveformRange = { start: 4, end: 12 };
const defaultPoints = [0.18, 0.32, 0.48, 0.42, 0.78, 0.51, 0.36, 0.64, 0.88, 0.58, 0.28, 0.4];
const defaultSpeakerLanes: StudioWaveformLane[] = [
  { id: "speaker-1", left: 0, width: 56, color: "#6c8dff", label: "Speaker 1" },
  { id: "speaker-2", left: 56, width: 44, color: "#93adff", label: "Speaker 2" },
];
const defaultSegmentLanes: StudioWaveformLane[] = [
  { id: "segment-1", left: 16, width: 24, color: "#4dd4aa", label: "Segment 1", selected: true },
  { id: "segment-2", left: 52, width: 26, color: "#f0bc62", label: "Segment 2" },
];

export function StudioMediaDeck({
  showTtsPlayer,
  t,
  originalWaveform,
  originalAudioUri,
  generatedAudioUri,
}: Props) {
  const originalAudioRef = useRef<HTMLAudioElement | null>(null);
  const generatedAudioRef = useRef<HTMLAudioElement | null>(null);
  const waveform = originalWaveform ?? {
    durationSeconds: 30,
    points: defaultPoints,
    range: defaultRange,
    onRangeChange: () => undefined,
    onBoundaryChange: undefined,
    speakerLanes: defaultSpeakerLanes,
    segmentLanes: defaultSegmentLanes,
  };

  function handleAudioPlay(source: "original" | "generated") {
    if (source === "original") {
      generatedAudioRef.current?.pause();
      return;
    }
    originalAudioRef.current?.pause();
  }

  return (
    <section className="studio-media-deck" aria-label={t("studioMediaAriaLabel")}>
      <StudioWaveform
        title={t("studioOriginalAudio")}
        durationSeconds={waveform.durationSeconds}
        points={waveform.points}
        range={waveform.range}
        onRangeChange={waveform.onRangeChange}
        onBoundaryChange={waveform.onBoundaryChange}
        speakerLanes={waveform.speakerLanes}
        segmentLanes={waveform.segmentLanes}
      />

      <div className="studio-player-card panel stack">
        <div className="studio-player-header">
          <strong>{t("studioOriginalAudio")}</strong>
          <span className="muted">{t("studioExclusivePlaybackNote")}</span>
        </div>
        {originalAudioUri ? (
          <audio
            ref={originalAudioRef}
            aria-label={t("studioOriginalAudio")}
            className="studio-audio-player"
            controls
            preload="metadata"
            src={originalAudioUri}
            onPlay={() => handleAudioPlay("original")}
          />
        ) : (
          <p className="muted">{t("studioOriginalAudioPending")}</p>
        )}
      </div>

      {showTtsPlayer ? (
        <div className="studio-player-card panel stack">
          <div className="studio-player-header">
            <strong>{t("studioGeneratedAudio")}</strong>
            <span className="muted">{t("studioExclusivePlaybackNote")}</span>
          </div>
          {generatedAudioUri ? (
            <audio
              ref={generatedAudioRef}
              aria-label={t("studioGeneratedAudio")}
              className="studio-audio-player"
              controls
              preload="metadata"
              src={generatedAudioUri}
              onPlay={() => handleAudioPlay("generated")}
            />
          ) : (
            <p className="muted">{t("studioGeneratedAudioPending")}</p>
          )}
        </div>
      ) : null}
    </section>
  );
}
