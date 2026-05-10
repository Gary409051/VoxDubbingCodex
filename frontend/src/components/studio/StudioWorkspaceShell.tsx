import type { ReactNode } from "react";

import type { TranslationKey } from "../../i18n/translations";
import type { StudioStepId, StudioStepState } from "../../lib/studioWorkflow";
import type { WorkspaceJobView } from "../../types";
import { StudioActionBar } from "./StudioActionBar";
import { StudioContextRail } from "./StudioContextRail";
import { StudioMediaDeck } from "./StudioMediaDeck";
import { StudioStepRail } from "./StudioStepRail";

type Props = {
  job: WorkspaceJobView;
  currentStep: StudioStepId;
  children: ReactNode;
  showTtsPlayer: boolean;
  t: (key: TranslationKey) => string;
  stepStateOverrides?: Partial<Record<StudioStepId, StudioStepState>>;
  checkpointTrail?: {
    step: Exclude<StudioStepId, "review" | "unlock">;
    status: "reopened" | "rebuilding" | "reflected";
  } | null;
  contextRail?: ReactNode;
  statusBanner?: ReactNode;
  originalAudioUri?: string | null;
  generatedAudioUri?: string | null;
  originalWaveform?: {
    durationSeconds: number;
    points: number[];
    range: { start: number; end: number };
    onRangeChange: (next: { start: number; end: number }) => void;
    onBoundaryChange?: (segmentId: string, edge: "start" | "end", nextValue: number) => void;
    speakerLanes: Array<{ id: string; left: number; width: number; color: string; label: string }>;
    segmentLanes: Array<{ id: string; left: number; width: number; color: string; label: string; selected?: boolean }>;
  };
  actionBar?: {
    backLabel?: string;
    saveLabel?: string;
    approveLabel?: string;
    saveDisabled?: boolean;
    approveDisabled?: boolean;
    onBack?: () => void;
    onSave?: () => void;
    onApprove?: () => void;
  };
};

export function StudioWorkspaceShell({
  job,
  currentStep,
  children,
  showTtsPlayer,
  t,
  stepStateOverrides,
  checkpointTrail,
  contextRail,
  statusBanner,
  originalAudioUri,
  generatedAudioUri,
  originalWaveform,
  actionBar,
}: Props) {
  const hasActionBar = Boolean(actionBar?.onBack || actionBar?.onSave || actionBar?.onApprove);

  return (
    <section className={`studio-shell-v2${hasActionBar ? " has-action-bar" : ""}`}>
      <StudioMediaDeck
        showTtsPlayer={showTtsPlayer}
        t={t}
        originalWaveform={originalWaveform}
        originalAudioUri={originalAudioUri}
        generatedAudioUri={generatedAudioUri}
      />
      <div className="studio-body">
        <StudioStepRail
          currentStep={currentStep}
          job={job}
          t={t}
          stepStateOverrides={stepStateOverrides}
          checkpointTrail={checkpointTrail}
        />
        <div className="studio-main">
          {statusBanner}
          {children}
        </div>
        <StudioContextRail job={job} t={t}>{contextRail}</StudioContextRail>
      </div>
      <StudioActionBar t={t} {...actionBar} />
    </section>
  );
}
