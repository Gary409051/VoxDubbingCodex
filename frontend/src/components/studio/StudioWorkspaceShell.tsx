import type { ReactNode } from "react";

import type { TranslationKey } from "../../i18n/translations";
import { deriveStudioCurrentStep } from "../../lib/studioWorkflow";
import type { WorkspaceJobView } from "../../types";
import { StudioActionBar } from "./StudioActionBar";
import { StudioContextRail } from "./StudioContextRail";
import { StudioMediaDeck } from "./StudioMediaDeck";
import { StudioStepRail } from "./StudioStepRail";

type Props = {
  job: WorkspaceJobView;
  children: ReactNode;
  showTtsPlayer: boolean;
  t: (key: TranslationKey) => string;
};

export function StudioWorkspaceShell({ job, children, showTtsPlayer, t }: Props) {
  const currentStep = deriveStudioCurrentStep(job);

  return (
    <section className="studio-shell-v2">
      <StudioMediaDeck showTtsPlayer={showTtsPlayer} t={t} />
      <div className="studio-body">
        <StudioStepRail currentStep={currentStep} job={job} t={t} />
        <div className="studio-main">{children}</div>
        <StudioContextRail job={job} t={t} />
      </div>
      <StudioActionBar t={t} />
    </section>
  );
}
