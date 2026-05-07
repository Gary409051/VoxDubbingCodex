import type { WorkspaceJobView } from "../types";

export type StudioStepId =
  | "diarization"
  | "transcription"
  | "translation"
  | "voices"
  | "review"
  | "unlock";

export type StudioStepState = "locked" | "ready" | "processing" | "complete" | "attention";

export type StudioStepDefinition = {
  id: StudioStepId;
  index: number;
  labelKey: string;
  titleKey: string;
};

export const STUDIO_STEPS: StudioStepDefinition[] = [
  { id: "diarization", index: 1, labelKey: "studioStep1Label", titleKey: "studioStep1Title" },
  { id: "transcription", index: 2, labelKey: "studioStep2Label", titleKey: "studioStep2Title" },
  { id: "translation", index: 3, labelKey: "studioStep3Label", titleKey: "studioStep3Title" },
  { id: "voices", index: 4, labelKey: "studioStep4Label", titleKey: "studioStep4Title" },
  { id: "review", index: 5, labelKey: "studioStep5Label", titleKey: "studioStep5Title" },
  { id: "unlock", index: 6, labelKey: "studioStep6Label", titleKey: "studioStep6Title" },
];

function stageIncludes(stageText: string, values: string[]) {
  return values.some((value) => stageText.includes(value));
}

function deriveStageStep(stageText: string): StudioStepId | null {
  if (!stageText) return null;
  if (stageIncludes(stageText, ["SPEAKER_REFINE"])) return "diarization";
  if (stageIncludes(stageText, ["VOICE_ONBOARD", "TTS"])) return "voices";
  if (stageIncludes(stageText, ["TRANSCRIPT_CORRECT", "ASR"])) return "transcription";
  if (stageIncludes(stageText, ["TRANSLATE"])) return "translation";
  if (stageIncludes(stageText, ["VOICE", "TTS", "DUB"])) return "voices";
  if (stageIncludes(stageText, ["TRANSLATE", "TRANSLATION"])) return "translation";
  if (stageIncludes(stageText, ["ASR", "TRANSCRIBE", "TRANSCRIPTION", "TRANSCR"])) return "transcription";
  if (stageIncludes(stageText, ["DIARIZE", "DIARIZATION", "SEGMENT"])) return "diarization";
  return null;
}

export function deriveStudioCurrentStep(job: WorkspaceJobView): StudioStepId {
  const currentStage = String(job.progress.current_stage ?? "").toUpperCase();
  const pendingStage = String(job.progress.pending_stage ?? "").toUpperCase();
  const completedStages = job.progress.completed_stages.map((stage) => stage.toUpperCase());
  const previewReady = job.preview.status === "READY" && Boolean(job.preview.uri);

  if (job.unlock.unlock_status === "UNLOCKED") return "unlock";
  if (previewReady) return "review";

  const currentStep = deriveStageStep(currentStage);
  if (currentStep) return currentStep;

  const pendingStep = deriveStageStep(pendingStage);
  if (pendingStep) return pendingStep;

  for (let index = completedStages.length - 1; index >= 0; index -= 1) {
    const completedStep = deriveStageStep(completedStages[index]);
    if (completedStep) return completedStep;
  }

  return "diarization";
}

export function deriveStudioStepState(job: WorkspaceJobView, stepId: StudioStepId): StudioStepState {
  const currentStep = deriveStudioCurrentStep(job);
  const currentIndex = STUDIO_STEPS.findIndex((step) => step.id === currentStep);
  const stepIndex = STUDIO_STEPS.findIndex((step) => step.id === stepId);

  if (stepIndex < currentIndex) return "complete";
  if (stepIndex > currentIndex) return "locked";

  if (stepId === "unlock" && job.unlock.unlock_status === "UNLOCKED") return "complete";
  if (job.progress.requires_review) return "attention";
  if (job.progress.current_status === "PROCESSING") return "processing";
  return "ready";
}
