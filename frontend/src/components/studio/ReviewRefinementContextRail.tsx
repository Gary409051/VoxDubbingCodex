import { useI18n } from "../../i18n/I18nProvider";
import type { SegmentWorkbenchView } from "../../types";

type Props = {
  workbench: SegmentWorkbenchView | null;
  queueIndex: number;
  queueLength: number;
  flaggedReasonLabels: string[];
  checkpointTrail?: {
    label: string;
    status: "reopened" | "rebuilding" | "reflected";
  } | null;
};

export function ReviewRefinementContextRail({
  workbench,
  queueIndex,
  queueLength,
  flaggedReasonLabels,
  checkpointTrail,
}: Props) {
  const { t } = useI18n();

  if (!workbench) {
    return (
      <div className="review-refinement-context stack">
        <strong>{t("reviewRefinementTitle")}</strong>
        <p className="muted">{t("reviewRefinementLoading")}</p>
      </div>
    );
  }

  return (
    <div className="review-refinement-context stack">
      <div className="section-heading">
        <div>
          <p className="eyebrow">{t("reviewRefinementKicker")}</p>
          <h3>{t("reviewRefinementTitle")}</h3>
          <p className="muted">{t("reviewRefinementBody")}</p>
        </div>
      </div>

      <div className="summary-row">
        <span>{t("reviewRefinementSegment")}</span>
        <strong>{workbench.segment_id}</strong>
      </div>
      <div className="summary-row">
        <span>{t("queuePosition")}</span>
        <strong>{queueIndex >= 0 ? `${queueIndex + 1} / ${queueLength}` : "—"}</strong>
      </div>
      <div className="summary-row">
        <span>{t("reviewStatus")}</span>
        <strong>{workbench.review_status}</strong>
      </div>
      <div className="summary-row">
        <span>{t("stepTwoSpeakerLabel")}</span>
        <strong>{workbench.speaker_label ?? "—"}</strong>
      </div>

      <div className="stack">
        <strong>{t("reviewRefinementFlaggedReasons")}</strong>
        {flaggedReasonLabels.length ? (
          <div className="button-row wrap">
            {flaggedReasonLabels.map((reason) => (
              <span className="review-badge needs_work" key={reason}>
                {reason}
              </span>
            ))}
          </div>
        ) : (
          <p className="muted">{t("reviewRefinementNoFlags")}</p>
        )}
      </div>

      {checkpointTrail ? (
        <p className="review-lineage-note muted">
          <strong>{checkpointTrail.label}.</strong>{" "}
          <span>
            {checkpointTrail.status === "reopened"
              ? t("reviewRefinementLineageReopened")
              : checkpointTrail.status === "rebuilding"
              ? t("reviewRefinementLineageRebuilding")
              : t("reviewRefinementLineageReflected")}
          </span>
        </p>
      ) : null}
    </div>
  );
}
