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

export function StudioMediaDeck({ showTtsPlayer, t, originalWaveform }: Props) {
  const waveform = originalWaveform ?? {
    durationSeconds: 30,
    points: defaultPoints,
    range: defaultRange,
    onRangeChange: () => undefined,
    onBoundaryChange: undefined,
    speakerLanes: defaultSpeakerLanes,
    segmentLanes: defaultSegmentLanes,
  };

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

      {showTtsPlayer ? (
        <div className="studio-player-card panel stack">
          <div className="studio-player-header">
            <strong>{t("studioGeneratedAudio")}</strong>
            <span className="muted">{t("studioExclusivePlaybackNote")}</span>
          </div>
          <div className="waveform-placeholder secondary" aria-hidden="true" />
        </div>
      ) : null}
    </section>
  );
}
