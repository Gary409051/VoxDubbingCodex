import { useMemo } from "react";

import { useI18n } from "../../i18n/I18nProvider";
import type { StepTwoTranscriptRow } from "../../lib/studioStepTwo";

type Props = {
  rows: StepTwoTranscriptRow[];
  selectedSegmentId: string | null;
};

function formatTimestamp(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds * 10) / 10);
  return `${rounded.toFixed(1)}s`;
}

function reviewStatusLabel(status: StepTwoTranscriptRow["reviewStatus"], t: (key: any) => string) {
  if (status === "approved") return t("reviewApproved");
  if (status === "needs_work") return t("reviewNeedsWorkBadge");
  return t("reviewUnreviewed");
}

export function StepTwoContextRail({ rows, selectedSegmentId }: Props) {
  const { t } = useI18n();

  const selectedRow = useMemo(
    () => rows.find((row) => row.segmentId === selectedSegmentId) ?? null,
    [rows, selectedSegmentId],
  );
  const selectedIndex = selectedRow ? rows.findIndex((row) => row.segmentId === selectedRow.segmentId) : -1;
  const queueCounts = useMemo(
    () =>
      rows.reduce(
        (accumulator, row) => {
          accumulator.total += 1;
          accumulator[row.reviewStatus] += 1;
          return accumulator;
        },
        { total: 0, approved: 0, needs_work: 0, unreviewed: 0 } as Record<StepTwoTranscriptRow["reviewStatus"] | "total", number>,
      ),
    [rows],
  );

  return (
    <div className="step-two-context-rail stack">
      <div className="panel stack compact">
        <p className="eyebrow">{t("stepTwoContextQueueTitle")}</p>
        <div className="summary-row">
          <span>{t("stepTwoContextNeedsWork")}</span>
          <strong>{queueCounts.needs_work}</strong>
        </div>
        <div className="summary-row">
          <span>{t("stepTwoContextUnreviewed")}</span>
          <strong>{queueCounts.unreviewed}</strong>
        </div>
        <div className="summary-row">
          <span>{t("stepTwoContextApproved")}</span>
          <strong>{queueCounts.approved}</strong>
        </div>
      </div>

      <div className="panel stack compact">
        <p className="eyebrow">{t("stepTwoContextSelectedTitle")}</p>
        {selectedRow ? (
          <>
            <strong>{selectedRow.segmentId}</strong>
            <div className="summary-row">
              <span>{t("stepTwoSelectedLine")}</span>
              <strong>{selectedIndex >= 0 ? selectedIndex + 1 : "—"}</strong>
            </div>
            <div className="summary-row">
              <span>{t("stepTwoSpeakerLabel")}</span>
              <strong>
                {selectedRow.speakerId ? `${t("stepTwoSpeakerLabel")} ${selectedRow.speakerId}` : t("stepTwoUnknownSpeaker")}
              </strong>
            </div>
            <div className="summary-row">
              <span>{t("stepTwoEditorTiming")}</span>
              <strong>
                {formatTimestamp(selectedRow.startSeconds)} - {formatTimestamp(selectedRow.endSeconds)}
              </strong>
            </div>
            <div className="summary-row">
              <span>{t("stepTwoContextReviewStatus")}</span>
              <strong>{reviewStatusLabel(selectedRow.reviewStatus, t)}</strong>
            </div>
          </>
        ) : (
          <span>{t("stepTwoNoSegmentSelected")}</span>
        )}
      </div>
    </div>
  );
}
