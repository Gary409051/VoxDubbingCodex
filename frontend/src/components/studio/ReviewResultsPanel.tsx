import { useI18n } from "../../i18n/I18nProvider";
import type { ReviewResultsDraft } from "../../lib/studioReviewResults";
import type { StudioStepId } from "../../lib/studioWorkflow";

type Props = {
  draft: ReviewResultsDraft;
  previewReady: boolean;
  previewUri: string | null;
  previewWatermarked: boolean;
  paymentReady: boolean;
  flaggedCheckpointTrail?: {
    label: string;
    status: "reopened" | "rebuilding" | "reflected";
  } | null;
  onSelectSegment: (segmentId: string) => void;
  onRefineSegment: (segmentId: string) => void;
  onRefineFlaggedSegments: () => void;
  onJumpToStep: (stepId: Exclude<StudioStepId, "review" | "unlock">) => void;
  onOpenPayment: () => void;
};

function formatTimestamp(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds * 10) / 10);
  return `${rounded.toFixed(1)}s`;
}

export function ReviewResultsPanel({
  draft,
  previewReady,
  previewUri,
  previewWatermarked,
  paymentReady,
  flaggedCheckpointTrail,
  onSelectSegment,
  onRefineSegment,
  onRefineFlaggedSegments,
  onJumpToStep,
  onOpenPayment,
}: Props) {
  const { t } = useI18n();

  return (
    <section className="review-results-layout stack">
      <div className="panel stack">
        <div className="section-heading">
          <div>
            <p className="eyebrow">{t("studioStep5Kicker")}</p>
            <h2>{t("studioStep5Title")}</h2>
            <p className="muted">{t("reviewResultsIntro")}</p>
          </div>
        </div>

        {previewReady && previewUri ? (
          <div className="stack">
            <video className="preview-video" controls src={previewUri} />
            {previewWatermarked ? <p className="muted">{t("previewWatermarkedHint")}</p> : null}
          </div>
        ) : (
          <p className="muted">{t("previewPreparing")}</p>
        )}

        <div className="review-results-summary-grid">
          <div className="status-card">
            <span className="muted">{t("reviewResultsSummaryPreviewRanges")}</span>
            <strong>{draft.previewSegments.length}</strong>
          </div>
          <div className="status-card">
            <span className="muted">{t("reviewResultsSummaryFlagged")}</span>
            <strong>{draft.flaggedSegments.length}</strong>
          </div>
          <div className="status-card">
            <span className="muted">{t("reviewResultsSummaryUnlock")}</span>
            <strong>{paymentReady ? t("unlockReady") : t("previewFirstHint")}</strong>
          </div>
        </div>
      </div>

      <div className="review-results-grid">
        <div className="panel stack">
          <div className="section-heading">
            <div>
              <h3>{t("reviewResultsPreviewRangesTitle")}</h3>
              <p className="muted">{t("reviewResultsPreviewRangesBody")}</p>
            </div>
          </div>
          <div className="review-range-list">
            {draft.previewSegments.map((segment) => (
              <button
                key={segment.segmentId}
                type="button"
                className={`review-range-card ${draft.selectedSegmentId === segment.segmentId ? "selected" : ""}`}
                onClick={() => onSelectSegment(segment.segmentId)}
              >
                <strong>{segment.translatedText || t("stepThreeEmptyLine")}</strong>
                <span className="muted">{segment.sourceText || t("stepThreeNoSourceLine")}</span>
                <span className="muted">
                  {formatTimestamp(segment.startSeconds)} - {formatTimestamp(segment.endSeconds)}
                </span>
              </button>
            ))}
          </div>
        </div>

        <div className="panel stack">
        <div className="section-heading">
          <div>
            <h3>{t("reviewResultsFlaggedTitle")}</h3>
            <p className="muted">{t("reviewResultsFlaggedBody")}</p>
          </div>
          {draft.flaggedSegments.length ? (
            <button type="button" className="button secondary" onClick={onRefineFlaggedSegments}>
              {t("reviewResultsRefineAll")}
            </button>
          ) : null}
        </div>
          {flaggedCheckpointTrail ? (
            <p className="review-lineage-note muted">
              <strong>{flaggedCheckpointTrail.label}.</strong>{" "}
              <span>
                {flaggedCheckpointTrail.status === "reopened"
                  ? t("reviewResultsFlaggedLineageReopened")
                  : flaggedCheckpointTrail.status === "rebuilding"
                  ? t("reviewResultsFlaggedLineageRebuilding")
                  : t("reviewResultsFlaggedLineageReflected")}
              </span>
            </p>
          ) : null}
          {draft.flaggedSegments.length ? (
            <div className="review-flagged-list">
              {draft.flaggedSegments.map((segment) => (
                <article key={segment.segmentId} className="review-flagged-card stack">
                  <div className="summary-row">
                    <strong>{segment.segmentId}</strong>
                    <span className="review-badge needs_work">{t("reviewNeedsWorkBadge")}</span>
                  </div>
                  <span>{segment.translatedText || t("stepThreeEmptyLine")}</span>
                  <span className="muted">{segment.sourceText || t("stepThreeNoSourceLine")}</span>
                  <span className="muted">
                    {segment.reasons.map((reason) => t(reason === "needs_work" ? "reviewResultsReasonNeedsWork" : "reviewResultsReasonMissingTts")).join(" · ")}
                  </span>
                  <div className="button-row wrap">
                    <button type="button" className="button secondary" onClick={() => onSelectSegment(segment.segmentId)}>
                      {t("reviewResultsInspectButton")} {segment.segmentId}
                    </button>
                    <button type="button" className="button secondary" onClick={() => onRefineSegment(segment.segmentId)}>
                      {t("reviewResultsRefineButton")} {segment.segmentId}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <p className="muted">{t("reviewResultsNoFlags")}</p>
          )}
        </div>
      </div>

      <div className="review-results-actions panel stack">
        <div className="section-heading">
          <div>
            <h3>{t("reviewResultsNextActionsTitle")}</h3>
            <p className="muted">{t("reviewResultsNextActionsBody")}</p>
          </div>
        </div>
        <div className="button-row wrap">
          <button type="button" className="button secondary" onClick={() => onJumpToStep("diarization")}>
            {t("reviewResultsJumpDiarization")}
          </button>
          <button type="button" className="button secondary" onClick={() => onJumpToStep("transcription")}>
            {t("reviewResultsJumpTranscription")}
          </button>
          <button type="button" className="button secondary" onClick={() => onJumpToStep("translation")}>
            {t("reviewResultsJumpTranslation")}
          </button>
          <button type="button" className="button secondary" onClick={() => onJumpToStep("voices")}>
            {t("reviewResultsJumpVoices")}
          </button>
          <button type="button" className="button primary" onClick={onOpenPayment}>
            {t("reviewResultsOpenPayment")}
          </button>
        </div>
      </div>
    </section>
  );
}
