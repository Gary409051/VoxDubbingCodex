import { useMemo } from "react";

import { useI18n } from "../../i18n/I18nProvider";
import type { StepThreeTranslationRow } from "../../lib/studioStepThree";

type Props = {
  rows: StepThreeTranslationRow[];
  selectedSegmentId: string | null;
};

function formatTimestamp(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds * 10) / 10);
  return `${rounded.toFixed(1)}s`;
}

function reviewStatusLabel(status: StepThreeTranslationRow["reviewStatus"], t: (key: any) => string) {
  if (status === "approved") return t("reviewApproved");
  if (status === "needs_work") return t("reviewNeedsWorkBadge");
  return t("reviewUnreviewed");
}

export function StepThreeContextRail({ rows, selectedSegmentId }: Props) {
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
        { total: 0, approved: 0, needs_work: 0, unreviewed: 0 } as Record<StepThreeTranslationRow["reviewStatus"] | "total", number>,
      ),
    [rows],
  );

  return (
    <div className="step-three-context-rail stack">
      <div className="panel stack compact">
        <p className="eyebrow">{t("stepThreeContextQueueTitle")}</p>
        <div className="summary-row">
          <span>{t("stepThreeContextNeedsWork")}</span>
          <strong>{queueCounts.needs_work}</strong>
        </div>
        <div className="summary-row">
          <span>{t("stepThreeContextUnreviewed")}</span>
          <strong>{queueCounts.unreviewed}</strong>
        </div>
        <div className="summary-row">
          <span>{t("stepThreeContextApproved")}</span>
          <strong>{queueCounts.approved}</strong>
        </div>
      </div>

      <div className="panel stack compact">
        <p className="eyebrow">{t("stepThreeContextSelectedTitle")}</p>
        {selectedRow ? (
          <>
            <strong>{selectedRow.segmentId}</strong>
            <div className="summary-row">
              <span>{t("stepThreeSelectedLine")}</span>
              <strong>{selectedIndex >= 0 ? selectedIndex + 1 : "—"}</strong>
            </div>
            <div className="summary-row">
              <span>{t("stepThreeSpeakerLabel")}</span>
              <strong>
                {selectedRow.speakerId ? `${t("stepThreeSpeakerLabel")} ${selectedRow.speakerId}` : t("stepThreeUnknownSpeaker")}
              </strong>
            </div>
            <div className="summary-row">
              <span>{t("stepThreeEditorTiming")}</span>
              <strong>
                {formatTimestamp(selectedRow.startSeconds)} - {formatTimestamp(selectedRow.endSeconds)}
              </strong>
            </div>
            <div className="summary-row">
              <span>{t("stepThreeSourceLabel")}</span>
              <strong>{selectedRow.sourceText || t("stepThreeNoSourceLine")}</strong>
            </div>
            <div className="summary-row">
              <span>{t("stepThreeContextReviewStatus")}</span>
              <strong>{reviewStatusLabel(selectedRow.reviewStatus, t)}</strong>
            </div>
          </>
        ) : (
          <span>{t("stepThreeNoSegmentSelected")}</span>
        )}
      </div>
    </div>
  );
}
