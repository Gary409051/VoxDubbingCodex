import { useMemo } from "react";

import { useI18n } from "../../i18n/I18nProvider";
import type { StepTwoTranscriptRow } from "../../lib/studioStepTwo";

type Props = {
  rows: StepTwoTranscriptRow[];
  selectedSegmentId: string | null;
  editorText: string;
  onSelectSegment: (segmentId: string) => void;
  onEditorTextChange: (value: string) => void;
};

function formatTimestamp(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds * 10) / 10);
  return `${rounded.toFixed(1)}s`;
}

function reviewStatusClass(status: StepTwoTranscriptRow["reviewStatus"]) {
  if (status === "approved") return "approved";
  if (status === "needs_work") return "needs_work";
  return "unreviewed";
}

export function StepTwoTranscriptPanel({
  rows,
  selectedSegmentId,
  editorText,
  onSelectSegment,
  onEditorTextChange,
}: Props) {
  const { t } = useI18n();

  const selectedRow = useMemo(
    () => rows.find((row) => row.segmentId === selectedSegmentId) ?? null,
    [rows, selectedSegmentId],
  );

  return (
    <section className="step-two-layout">
      <div className="step-two-reading panel stack">
        <div className="section-heading">
          <div>
            <p className="eyebrow">{t("studioStep2Kicker")}</p>
            <h2>{t("studioStep2Title")}</h2>
            <p className="muted">{t("stepTwoPanelIntro")}</p>
          </div>
        </div>

        <div className="section-heading section-heading--compact">
          <div>
            <h3>{t("stepTwoReadingTitle")}</h3>
            <p className="muted">{t("stepTwoReadingBody")}</p>
          </div>
        </div>

        <div className="step-two-reading-list" aria-label={t("stepTwoReadingListAriaLabel")}>
          {rows.map((row) => {
            const isSelected = row.segmentId === selectedRow?.segmentId;

            return (
              <button
                key={row.segmentId}
                type="button"
                className={`step-two-reading-row ${isSelected ? "selected" : ""}`}
                onClick={() => onSelectSegment(row.segmentId)}
              >
                <span className="step-two-reading-row-copy">
                  <strong>{row.displayText || t("stepTwoEmptyLine")}</strong>
                  <span className="step-two-reading-meta">
                    <span>{row.speakerId ? `${t("stepTwoSpeakerLabel")} ${row.speakerId}` : t("stepTwoUnknownSpeaker")}</span>
                    <span>
                      {formatTimestamp(row.startSeconds)} - {formatTimestamp(row.endSeconds)}
                    </span>
                  </span>
                </span>
                <span className={`review-badge ${reviewStatusClass(row.reviewStatus)}`}>
                  {row.reviewStatus === "approved"
                    ? t("reviewApproved")
                    : row.reviewStatus === "needs_work"
                      ? t("reviewNeedsWorkBadge")
                      : t("reviewUnreviewed")}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="step-two-editor panel stack">
        <div className="section-heading">
          <div>
            <p className="eyebrow">{selectedRow ? selectedRow.segmentId : t("stepTwoNoSegmentSelected")}</p>
            <h3>{t("stepTwoEditorTitle")}</h3>
            <p className="muted">{t("stepTwoEditorBody")}</p>
          </div>
        </div>

        {selectedRow ? (
          <>
            <div
              className="step-two-editor-focus"
              role="group"
              aria-label={t("stepTwoEditorFocusAriaLabel")}
            >
              <strong>{selectedRow.displayText || t("stepTwoEmptyLine")}</strong>
              <span className="step-two-reading-meta">
                <span>
                  {selectedRow.speakerId
                    ? `${t("stepTwoSpeakerLabel")} ${selectedRow.speakerId}`
                    : t("stepTwoUnknownSpeaker")}
                </span>
                <span>
                  {formatTimestamp(selectedRow.startSeconds)} - {formatTimestamp(selectedRow.endSeconds)}
                </span>
              </span>
            </div>

            <div className="step-two-editor-summary">
              <div className="summary-row">
                <span>{t("stepTwoEditorSegment")}</span>
                <strong>{selectedRow.segmentId}</strong>
              </div>
              <div className="summary-row">
                <span>{t("stepTwoEditorTiming")}</span>
                <strong>
                  {formatTimestamp(selectedRow.startSeconds)} - {formatTimestamp(selectedRow.endSeconds)}
                </strong>
              </div>
            </div>

            <label className="stack">
              <span>{t("stepTwoTranscriptLabel")}</span>
              <textarea
                className="step-two-editor-textarea"
                value={editorText}
                onChange={(event) => onEditorTextChange(event.target.value)}
              />
            </label>
          </>
        ) : (
          <p className="muted">{t("stepTwoNoSegmentSelected")}</p>
        )}
      </div>
    </section>
  );
}
