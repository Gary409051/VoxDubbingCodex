import { useMemo } from "react";

import { useI18n } from "../../i18n/I18nProvider";
import type { StepFourExpressionRow } from "../../lib/studioStepFour";
import type { StepFourSpeakerOption } from "./StepFourVoicePanel";

type Props = {
  speakers: StepFourSpeakerOption[];
  selectedSpeakerId: string | null;
  rows: StepFourExpressionRow[];
  selectedSegmentId: string | null;
  ttsReady: boolean;
};

function formatTimestamp(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds * 10) / 10);
  return `${rounded.toFixed(1)}s`;
}

export function StepFourContextRail({
  speakers,
  selectedSpeakerId,
  rows,
  selectedSegmentId,
  ttsReady,
}: Props) {
  const { t } = useI18n();
  const selectedSpeaker = useMemo(
    () => speakers.find((speaker) => speaker.speakerId === selectedSpeakerId) ?? null,
    [speakers, selectedSpeakerId],
  );
  const selectedRow = useMemo(
    () => rows.find((row) => row.segmentId === selectedSegmentId) ?? null,
    [rows, selectedSegmentId],
  );

  return (
    <div className="step-four-context-rail stack">
      <div className="panel stack compact">
        <p className="eyebrow">{t("stepFourContextTitle")}</p>
        {selectedSpeaker ? (
          <>
            <strong>{selectedSpeaker.label}</strong>
            <span>{selectedSpeaker.currentVoiceSource}</span>
            <span>{selectedSpeaker.currentVoiceRetention}</span>
          </>
        ) : (
          <span>{t("stepFourNoSpeakerSelected")}</span>
        )}
      </div>

      <div className="panel stack compact">
        <p className="eyebrow">{t("stepFourSegmentControlsTitle")}</p>
        {selectedRow ? (
          <>
            <strong>{selectedRow.segmentId}</strong>
            <span>
              {formatTimestamp(selectedRow.startSeconds)} - {formatTimestamp(selectedRow.endSeconds)}
            </span>
            <span>{selectedRow.recommendedEmotion || "—"} / {selectedRow.recommendedTone || "—"}</span>
          </>
        ) : (
          <span>{t("stepFourNoSegmentSelected")}</span>
        )}
      </div>

      <div className="panel stack compact">
        <p className="eyebrow">{t("studioGeneratedAudio")}</p>
        <span>{ttsReady ? t("stateReady") : t("stateWaiting")}</span>
        <span className="muted">{ttsReady ? t("stepFourGeneratedAudioReady") : t("stepFourGeneratedAudioWaiting")}</span>
      </div>
    </div>
  );
}
