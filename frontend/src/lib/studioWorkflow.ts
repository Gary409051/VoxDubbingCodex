import type { TranslationKey } from "../i18n/translations";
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
  kickerKey: TranslationKey;
  labelKey: TranslationKey;
  titleKey: TranslationKey;
};

export const STUDIO_STEPS: StudioStepDefinition[] = [
  { id: "diarization", index: 1, kickerKey: "studioStep1Kicker", labelKey: "studioStep1Label", titleKey: "studioStep1Title" },
  { id: "transcription", index: 2, kickerKey: "studioStep2Kicker", labelKey: "studioStep2Label", titleKey: "studioStep2Title" },
  { id: "translation", index: 3, kickerKey: "studioStep3Kicker", labelKey: "studioStep3Label", titleKey: "studioStep3Title" },
  { id: "voices", index: 4, kickerKey: "studioStep4Kicker", labelKey: "studioStep4Label", titleKey: "studioStep4Title" },
  { id: "review", index: 5, kickerKey: "studioStep5Kicker", labelKey: "studioStep5Label", titleKey: "studioStep5Title" },
  { id: "unlock", index: 6, kickerKey: "studioStep6Kicker", labelKey: "studioStep6Label", titleKey: "studioStep6Title" },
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
  const currentStep = deriveStageStep(currentStage);

  if (job.unlock.unlock_status === "UNLOCKED") return "unlock";
  if (job.progress.requires_review && currentStep) return currentStep;
  if (previewReady) return "review";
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
