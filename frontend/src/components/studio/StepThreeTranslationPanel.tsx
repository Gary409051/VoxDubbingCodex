import { useMemo } from "react";

import { useI18n } from "../../i18n/I18nProvider";
import type { StepThreeTranslationRow } from "../../lib/studioStepThree";

type Props = {
  rows: StepThreeTranslationRow[];
  selectedSegmentId: string | null;
  editorText: string;
  onSelectSegment: (segmentId: string) => void;
  onEditorTextChange: (value: string) => void;
};

function formatTimestamp(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds * 10) / 10);
  return `${rounded.toFixed(1)}s`;
}

function reviewStatusClass(status: StepThreeTranslationRow["reviewStatus"]) {
  if (status === "approved") return "approved";
  if (status === "needs_work") return "needs_work";
  return "unreviewed";
}

export function StepThreeTranslationPanel({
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
    <section className="step-three-layout">
      <div className="step-three-reading panel stack">
        <div className="section-heading">
          <div>
            <p className="eyebrow">{t("studioStep3Kicker")}</p>
            <h2>{t("studioStep3Title")}</h2>
            <p className="muted">{t("stepThreePanelIntro")}</p>
          </div>
        </div>

        <div className="section-heading section-heading--compact">
          <div>
            <h3>{t("stepThreeReadingTitle")}</h3>
            <p className="muted">{t("stepThreeReadingBody")}</p>
          </div>
        </div>

        <div className="step-three-reading-list" aria-label={t("stepThreeReadingListAriaLabel")}>
          {rows.map((row) => {
            const isSelected = row.segmentId === selectedRow?.segmentId;

            return (
              <button
                key={row.segmentId}
                type="button"
                className={`step-three-reading-row ${isSelected ? "selected" : ""}`}
                onClick={() => onSelectSegment(row.segmentId)}
              >
                <span className="step-three-reading-row-copy">
                  <strong>{row.displayText || t("stepThreeEmptyLine")}</strong>
                  <span className="step-three-reading-source">{row.sourceText || t("stepThreeNoSourceLine")}</span>
                  <span className="step-three-reading-meta">
                    <span>{row.speakerId ? `${t("stepThreeSpeakerLabel")} ${row.speakerId}` : t("stepThreeUnknownSpeaker")}</span>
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

      <div className="step-three-editor panel stack">
        <div className="section-heading">
          <div>
            <p className="eyebrow">{selectedRow ? selectedRow.segmentId : t("stepThreeNoSegmentSelected")}</p>
            <h3>{t("stepThreeEditorTitle")}</h3>
            <p className="muted">{t("stepThreeEditorBody")}</p>
          </div>
        </div>

        {selectedRow ? (
          <>
            <div
              className="step-three-editor-focus"
              role="group"
              aria-label={t("stepThreeEditorFocusAriaLabel")}
            >
              <strong>{selectedRow.displayText || t("stepThreeEmptyLine")}</strong>
              <span className="step-three-reading-source">
                {selectedRow.sourceText || t("stepThreeNoSourceLine")}
              </span>
              <span className="step-three-reading-meta">
                <span>
                  {selectedRow.speakerId
                    ? `${t("stepThreeSpeakerLabel")} ${selectedRow.speakerId}`
                    : t("stepThreeUnknownSpeaker")}
                </span>
                <span>
                  {formatTimestamp(selectedRow.startSeconds)} - {formatTimestamp(selectedRow.endSeconds)}
                </span>
              </span>
            </div>

            <div className="step-three-editor-summary">
              <div className="summary-row">
                <span>{t("stepThreeEditorSegment")}</span>
                <strong>{selectedRow.segmentId}</strong>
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
            </div>

            <label className="stack">
              <span>{t("stepThreeTranslationLabel")}</span>
              <textarea
                aria-label={t("stepThreeTranslationLabel")}
                className="step-three-editor-textarea"
                value={editorText}
                onChange={(event) => onEditorTextChange(event.target.value)}
              />
            </label>
          </>
        ) : (
          <p className="muted">{t("stepThreeNoSegmentSelected")}</p>
        )}
      </div>
    </section>
  );
}
