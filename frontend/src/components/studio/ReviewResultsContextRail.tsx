import { useMemo } from "react";

import { useI18n } from "../../i18n/I18nProvider";
import type { ReviewResultsDraft } from "../../lib/studioReviewResults";

type Props = {
  draft: ReviewResultsDraft;
  previewReady: boolean;
  paymentReady: boolean;
  previewWatermarked: boolean;
  amountDueLabel: string;
  exportReady: boolean;
  fullResultUnlocked: boolean;
  onOpenPayment: () => void;
  selectedSegmentTtsReady: boolean;
  latestCheckpointTrail?: {
    label: string;
    status: "reopened" | "rebuilding" | "reflected";
  } | null;
};

function formatTimestamp(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds * 10) / 10);
  return `${rounded.toFixed(1)}s`;
}

export function ReviewResultsContextRail({
  draft,
  previewReady,
  paymentReady,
  previewWatermarked,
  amountDueLabel,
  exportReady,
  fullResultUnlocked,
  onOpenPayment,
  selectedSegmentTtsReady,
  latestCheckpointTrail,
}: Props) {
  const { t } = useI18n();
  const selectedSegment = useMemo(
    () => draft.previewSegments.find((segment) => segment.segmentId === draft.selectedSegmentId) ?? null,
    [draft.previewSegments, draft.selectedSegmentId],
  );

  return (
    <div className="review-results-context stack">
      <div className="panel stack compact">
        <p className="eyebrow">{t("reviewResultsSelectionTitle")}</p>
        {selectedSegment ? (
          <>
            <strong>{selectedSegment.segmentId}</strong>
            <span>{selectedSegment.translatedText || t("stepThreeEmptyLine")}</span>
            <span className="muted">
              {formatTimestamp(selectedSegment.startSeconds)} - {formatTimestamp(selectedSegment.endSeconds)}
            </span>
            <div className="summary-row">
              <span>{t("reviewResultsSelectionAudioLabel")}</span>
              <strong>{selectedSegmentTtsReady ? t("stateReady") : t("stateWaiting")}</strong>
            </div>
          </>
        ) : (
          <span>{t("reviewResultsNoSelection")}</span>
        )}
      </div>

      <div className="panel stack compact">
        <p className="eyebrow">{t("reviewResultsReadinessTitle")}</p>
        <div className="summary-row">
          <span>{t("reviewResultsUnlockAmountDue")}</span>
          <strong>{amountDueLabel}</strong>
        </div>
        <div className="summary-row">
          <span>{t("reviewResultsUnlockPreviewLabel")}</span>
          <strong>{previewWatermarked ? t("reviewResultsUnlockPreviewWatermarked") : t("reviewResultsUnlockPreviewControlled")}</strong>
        </div>
        <div className="summary-row">
          <span>{t("reviewResultsUnlockExportLabel")}</span>
          <strong>
            {fullResultUnlocked
              ? exportReady
                ? t("exportReadyShort")
                : t("stateWaiting")
              : t("reviewResultsUnlockExportLocked")}
          </strong>
        </div>
        <span className="muted">
          {fullResultUnlocked
            ? exportReady
              ? t("exportReadyHint")
              : t("exportPreparingHint")
            : paymentReady
              ? t("reviewResultsOpenPaymentHint")
              : previewReady
                ? t("paymentLockedHint")
                : t("previewFirstHint")}
        </span>
        {!fullResultUnlocked ? (
          <button type="button" className="button primary" onClick={onOpenPayment} disabled={!paymentReady}>
            {t("reviewResultsOpenPayment")}
          </button>
        ) : null}
      </div>

      {latestCheckpointTrail ? (
        <div className="panel stack compact">
          <p className="eyebrow">
            {latestCheckpointTrail.status === "reopened"
              ? t("reviewResultsCheckpointContextTitle")
              : latestCheckpointTrail.status === "rebuilding"
              ? t("reviewResultsCheckpointRebuildingTitle")
              : t("reviewResultsCheckpointReflectedTitle")}
          </p>
          <strong>{latestCheckpointTrail.label}</strong>
          <span className="muted">
            {latestCheckpointTrail.status === "reopened"
              ? t("reviewResultsCheckpointContextBody")
              : latestCheckpointTrail.status === "rebuilding"
              ? t("reviewResultsCheckpointRebuildingBody")
              : t("reviewResultsCheckpointReflectedBody")}
          </span>
        </div>
      ) : null}
    </div>
  );
}
