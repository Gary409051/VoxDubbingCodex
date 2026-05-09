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

function reviewStatusLabel(status: StepFourExpressionRow["reviewStatus"], t: (key: any) => string) {
  if (status === "approved") return t("reviewApproved");
  if (status === "needs_work") return t("reviewNeedsWorkBadge");
  return t("reviewUnreviewed");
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
  const queueCounts = useMemo(
    () =>
      rows.reduce(
        (accumulator, row) => {
          accumulator.total += 1;
          accumulator[row.reviewStatus] += 1;
          return accumulator;
        },
        { total: 0, approved: 0, needs_work: 0, unreviewed: 0 } as Record<StepFourExpressionRow["reviewStatus"] | "total", number>,
      ),
    [rows],
  );
  const overrideState = selectedSpeaker
    ? selectedSpeaker.isUsingRecommended
      ? t("stepFourContextRecommendedActive")
      : t("stepFourContextOverrideActive")
    : null;

  return (
    <div className="step-four-context-rail stack">
      <div className="panel stack compact">
        <p className="eyebrow">{t("stepFourContextSpeakerTitle")}</p>
        {selectedSpeaker ? (
          <>
            <strong>{selectedSpeaker.label}</strong>
            <div className="summary-row">
              <span>{t("stepFourContextCurrentVoice")}</span>
              <strong>{selectedSpeaker.currentVoiceSource}</strong>
            </div>
            <div className="summary-row">
              <span>{t("stepFourContextRetention")}</span>
              <strong>{selectedSpeaker.currentVoiceRetention}</strong>
            </div>
            {overrideState ? (
              <div className="summary-row">
                <span>{t("stepFourContextRecommendedState")}</span>
                <strong>{overrideState}</strong>
              </div>
            ) : null}
          </>
        ) : (
          <span>{t("stepFourNoSpeakerSelected")}</span>
        )}
      </div>

      <div className="panel stack compact">
        <p className="eyebrow">{t("stepFourContextQueueTitle")}</p>
        <div className="summary-row">
          <span>{t("stepFourContextNeedsWork")}</span>
          <strong>{queueCounts.needs_work}</strong>
        </div>
        <div className="summary-row">
          <span>{t("stepFourContextUnreviewed")}</span>
          <strong>{queueCounts.unreviewed}</strong>
        </div>
        <div className="summary-row">
          <span>{t("stepFourContextApproved")}</span>
          <strong>{queueCounts.approved}</strong>
        </div>
      </div>

      <div className="panel stack compact">
        <p className="eyebrow">{t("stepFourContextSelectedTitle")}</p>
        {selectedRow ? (
          <>
            <strong>{selectedRow.segmentId}</strong>
            <div className="summary-row">
              <span>{t("stepFourContextReviewStatus")}</span>
              <strong>{reviewStatusLabel(selectedRow.reviewStatus, t)}</strong>
            </div>
            <div className="summary-row">
              <span>{t("stepFourContextDefaults")}</span>
              <strong>{selectedRow.recommendedEmotion || "—"} / {selectedRow.recommendedTone || "—"}</strong>
            </div>
            <div className="summary-row">
              <span>{t("stepFourContextAudioState")}</span>
              <strong>{ttsReady ? t("stepFourContextGeneratedReady") : t("stepFourContextGeneratedWaiting")}</strong>
            </div>
            <span className="muted">
              {formatTimestamp(selectedRow.startSeconds)} - {formatTimestamp(selectedRow.endSeconds)}
            </span>
          </>
        ) : (
          <span>{t("stepFourNoSegmentSelected")}</span>
        )}
      </div>
    </div>
  );
}
