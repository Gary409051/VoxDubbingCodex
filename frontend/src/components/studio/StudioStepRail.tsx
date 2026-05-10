import { STUDIO_STEPS, deriveStudioStepState, type StudioStepId, type StudioStepState } from "../../lib/studioWorkflow";
import type { TranslationKey } from "../../i18n/translations";
import type { WorkspaceJobView } from "../../types";

type Props = {
  currentStep: StudioStepId;
  job: WorkspaceJobView;
  t: (key: TranslationKey) => string;
  stepStateOverrides?: Partial<Record<StudioStepId, StudioStepState>>;
  checkpointTrail?: {
    step: Exclude<StudioStepId, "review" | "unlock">;
    status: "reopened" | "rebuilding" | "reflected";
  } | null;
};

export function StudioStepRail({ currentStep, job, t, stepStateOverrides, checkpointTrail }: Props) {
  return (
    <aside className="studio-step-rail" aria-label={t("studioStepsAriaLabel")}>
      {STUDIO_STEPS.map((step) => {
        const state = stepStateOverrides?.[step.id] ?? deriveStudioStepState(job, step.id);
        const trailStatus =
          checkpointTrail && checkpointTrail.step === step.id ? checkpointTrail.status : null;

        return (
          <div
            key={step.id}
            className={`studio-step ${currentStep === step.id ? "active" : ""} ${state}`}
          >
            <div className="studio-step-index-group">
              <span className="studio-step-kicker">{t(step.kickerKey)}</span>
              <span className="studio-step-index" aria-hidden="true">
                {step.index}
              </span>
            </div>
            <div className="studio-step-copy">
              <strong>{t(step.titleKey)}</strong>
              <span>{t(step.labelKey)}</span>
              {trailStatus ? (
                <span className={`studio-step-trail ${trailStatus}`}>
                  {trailStatus === "reopened"
                    ? t("studioStepTrailReopened")
                    : trailStatus === "rebuilding"
                    ? t("studioStepTrailRebuilding")
                    : t("studioStepTrailReflected")}
                </span>
              ) : null}
            </div>
          </div>
        );
      })}
    </aside>
  );
}
