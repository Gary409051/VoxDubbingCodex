import { STUDIO_STEPS, deriveStudioStepState, type StudioStepId } from "../../lib/studioWorkflow";
import type { WorkspaceJobView } from "../../types";

type Props = {
  currentStep: StudioStepId;
  job: WorkspaceJobView;
  t: (key: string) => string;
};

export function StudioStepRail({ currentStep, job, t }: Props) {
  return (
    <aside className="studio-step-rail" aria-label="Studio steps">
      {STUDIO_STEPS.map((step) => {
        const state = deriveStudioStepState(job, step.id);

        return (
          <div
            key={step.id}
            className={`studio-step ${currentStep === step.id ? "active" : ""} ${state}`}
          >
            <div className="studio-step-index-group">
              <span className="studio-step-kicker">{`Step ${step.index}`}</span>
              <span className="studio-step-index" aria-hidden="true">
                {step.index}
              </span>
            </div>
            <div className="studio-step-copy">
              <strong>{t(step.titleKey)}</strong>
              <span>{t(step.labelKey)}</span>
            </div>
          </div>
        );
      })}
    </aside>
  );
}
