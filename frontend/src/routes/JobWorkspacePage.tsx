import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import {
  applySourceVoiceToWorkspaceSpeaker,
  applySavedVoiceToWorkspaceSpeaker,
  completeCreditPackCheckout,
  confirmWorkspaceCheckout,
  getAccountWorkspace,
  getWorkspaceDiarizationPreview,
  getWorkspaceDiarizationReview,
  getCreditWallet,
  getWorkspaceJob,
  getWorkspaceJobDetail,
  getWorkspaceJobSettings,
  listCreditPacks,
  applyWorkspaceSegmentToFinalMix,
  completeWorkspaceCheckout,
  approveWorkspaceTranscriptReview,
  approveWorkspaceTranslationReview,
  approveWorkspaceVoiceReview,
  getWorkspaceTranscriptReview,
  getWorkspaceTranslationReview,
  getWorkspaceVoiceReview,
  getWorkspaceSegmentWorkbench,
  mergeWorkspaceSegment,
  regenerateWorkspaceSegment,
  saveWorkspaceTranscriptReview,
  saveWorkspaceTranslationReview,
  saveWorkspaceVoiceReview,
  saveWorkspaceSpeakerVoice,
  resetRecommendedVoiceToWorkspaceSpeaker,
  splitWorkspaceSegment,
  startCreditPackCheckout,
  updateWorkspaceDiarizationReview,
  updateWorkspaceJobSummary,
  updateWorkspaceJobSettings,
  updateWorkspaceSegmentReviewStatus,
  updateWorkspaceSegmentWorkbench,
  uploadVoiceSampleToWorkspaceSpeaker,
} from "../api/client";
import { StepOneContextRail } from "../components/studio/StepOneContextRail";
import { StepOneReviewPanel } from "../components/studio/StepOneReviewPanel";
import { StepFourContextRail } from "../components/studio/StepFourContextRail";
import {
  StepFourVoicePanel,
  type StepFourSavedVoiceOption,
  type StepFourSelectedSpeakerCard,
  type StepFourSpeakerOption,
} from "../components/studio/StepFourVoicePanel";
import { ReviewResultsContextRail } from "../components/studio/ReviewResultsContextRail";
import { ReviewResultsPanel } from "../components/studio/ReviewResultsPanel";
import { ReviewRefinementContextRail } from "../components/studio/ReviewRefinementContextRail";
import { StepSixUnlockContextRail } from "../components/studio/StepSixUnlockContextRail";
import { StepThreeContextRail } from "../components/studio/StepThreeContextRail";
import { StepThreeTranslationPanel } from "../components/studio/StepThreeTranslationPanel";
import { StepTwoContextRail } from "../components/studio/StepTwoContextRail";
import { StepTwoTranscriptPanel } from "../components/studio/StepTwoTranscriptPanel";
import { StudioWorkspaceShell } from "../components/studio/StudioWorkspaceShell";
import { useI18n } from "../i18n/I18nProvider";
import {
  addSpeakerDraft,
  buildStepOneDraft,
  mergeSpeakerBackward,
  mergeSpeakerForward,
  moveSegmentBoundary,
  reassignSegmentSpeaker,
  removeSpeakerAndReassignSegments,
  type StepOneDraft,
} from "../lib/studioStepOne";
import { buildReviewResultsDraft } from "../lib/studioReviewResults";
import { buildStepFourDraft, selectStepFourSegment, type StepFourDraft } from "../lib/studioStepFour";
import { buildStepThreeDraft, type StepThreeDraft } from "../lib/studioStepThree";
import { buildStepTwoDraft, type StepTwoDraft } from "../lib/studioStepTwo";
import { deriveStudioCurrentStep, type StudioStepId } from "../lib/studioWorkflow";
import { getSupportedTargetLanguageOptions, normalizeTargetLanguageCode } from "../lib/targetLanguages";
import type {
  CreditPackCheckoutView,
  CreditPackView,
  CreditWalletView,
  DiarizationPreview,
  DiarizationReviewUpdate,
  JobDetail,
  ApplySpeakerVoiceResponse,
  SavedVoiceView,
  SegmentWorkbenchHistoryEntry,
  SegmentWorkbenchView,
  TranscriptReviewView,
  TranslationReviewView,
  VoiceReviewView,
  WorkspaceJobSettings,
  WorkspaceJobView,
} from "../types";

function formatDuration(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds));
  const mins = Math.floor(rounded / 60);
  const secs = rounded % 60;
  return `${mins.toString().padStart(2, "0")}:${secs.toString().padStart(2, "0")}`;
}

function formatMoney(amount: number, currency: string, locale: string) {
  return new Intl.NumberFormat(locale, {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(amount);
}

function formatDisplayToken(value: string | null | undefined) {
  return String(value ?? "")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (match) => match.toUpperCase()) || "—";
}

function formatLanguageLabel(languageCode: string | null | undefined, locale: string, t: (key: any) => string) {
  const raw = String(languageCode ?? "").trim();
  if (!raw) return "—";
  if (raw.toLowerCase() === "auto") return t("languageAutoDetect");
  const supportedLocale = locale === "zh-Hans" ? "zh-Hans" : "en";
  const label = getSupportedTargetLanguageOptions(supportedLocale)
    .find((option) => option.code === normalizeTargetLanguageCode(raw))
    ?.label;
  return label ?? formatDisplayToken(raw);
}

function deriveCreditsStatusLabel(job: WorkspaceJobView, t: (key: any) => string) {
  if (job.quote.credits_applied <= 0) return t("creditsStatusNotUsed");
  if (job.unlock.payment_status === "FAILED") return t("creditsStatusReleased");
  if (job.unlock.payment_status === "PROCESSING") return t("creditsStatusReserved");
  if (!job.unlock.full_result_locked || job.unlock.payment_status === "PAID") return t("creditsStatusApplied");
  return t("creditsStatusPending");
}

function deriveAmountDueStatusLabel(job: WorkspaceJobView, t: (key: any) => string) {
  if (job.quote.amount_due <= 0) return t("amountDueStatusNotRequired");
  if (!job.unlock.full_result_locked || job.unlock.payment_status === "PAID") return t("amountDueStatusPaid");
  if (job.unlock.payment_status === "FAILED") return t("amountDueStatusFailed");
  if (job.unlock.payment_status === "PROCESSING") return t("amountDueStatusProcessing");
  return t("amountDueStatusPending");
}

function checklistState(done: boolean, current: boolean) {
  if (done) return "complete";
  if (current) return "current";
  return "pending";
}

function deriveCheckoutSettlementMode(totalCharge: number, creditsApplied: number) {
  if (totalCharge <= 0 || creditsApplied >= totalCharge) return "wallet_only";
  if (creditsApplied > 0) return "wallet_plus_stripe";
  return "stripe_only";
}

const AUTOMATION_PIPELINE_STAGES = [
  "AUDIO_EXTRACT",
  "SPEECH_ANALYZE",
  "DIARIZE",
  "SPEAKER_REFINE",
  "SEGMENT_OPTIMIZE",
  "CANONICAL_RECONCILE",
  "ASR",
  "EXPRESSION_ANALYZE",
  "TRANSCRIPT_CORRECT",
  "TRANSLATE",
  "VOICE_ONBOARD",
  "TTS",
  "ALIGN",
  "MIX",
  "RENDER",
] as const;

function automationProgressPercent(job: WorkspaceJobView) {
  const completed = new Set((job.progress.completed_stages ?? []).map((stage) => String(stage).toUpperCase()));
  const totalStages = AUTOMATION_PIPELINE_STAGES.length;
  if (job.preview.status === "READY" || job.status === "DONE") return 100;
  const currentStage = String(job.progress.current_stage ?? "").toUpperCase();
  const currentStageWeight = currentStage && AUTOMATION_PIPELINE_STAGES.includes(currentStage as (typeof AUTOMATION_PIPELINE_STAGES)[number]) ? 0.5 : 0;
  const rawPercent = ((completed.size + currentStageWeight) / totalStages) * 100;
  return Math.max(0, Math.min(99, Math.round(rawPercent)));
}

function savedVoiceSourceLabel(sourceType: string, t: (key: any) => string) {
  if (sourceType === "uploaded_sample") return t("savedVoiceSourceUploaded");
  if (sourceType === "source_speaker") return t("savedVoiceSourceSpeaker");
  return t("savedVoiceSourceUnknown");
}

function currentVoiceRetentionLabel(
  voiceProfile: Record<string, unknown> | null | undefined,
  isAnonymous: boolean,
  t: (key: any) => string,
) {
  const voiceOrigin = String(voiceProfile?.voice_origin ?? "").toLowerCase();
  if (voiceOrigin === "account_saved_voice") return t("voiceRetentionSaved");
  if (
    voiceOrigin.includes("catalog") ||
    voiceOrigin === "fish_audio_manual_reference" ||
    voiceOrigin === "fish_audio_catalog"
  ) {
    return t("voiceRetentionCatalog");
  }
  if (voiceOrigin.includes("clone")) {
    return isAnonymous ? t("voiceRetentionTemporary") : t("voiceRetentionJobLocal");
  }
  return t("voiceRetentionUnknown");
}

function currentVoiceRetentionNote(
  voiceProfile: Record<string, unknown> | null | undefined,
  isAnonymous: boolean,
  t: (key: any) => string,
) {
  const voiceOrigin = String(voiceProfile?.voice_origin ?? "").toLowerCase();
  if (voiceOrigin === "account_saved_voice") return t("voiceSavedNotice");
  if (voiceOrigin.includes("clone")) {
    return isAnonymous ? t("voiceTemporaryNotice") : t("voiceJobLocalNotice");
  }
  return "";
}

function currentVoiceSourceLabel(
  voiceProfile: Record<string, unknown> | null | undefined,
  isAnonymous: boolean,
  t: (key: any) => string,
) {
  const voiceOrigin = String(voiceProfile?.voice_origin ?? "").toLowerCase();
  const sourceType = String(voiceProfile?.source_type ?? "").toLowerCase();
  if (voiceOrigin === "account_saved_voice") return t("voiceSourceAccount");
  if (
    voiceOrigin.includes("catalog") ||
    voiceOrigin === "fish_audio_manual_reference" ||
    voiceOrigin === "fish_audio_catalog"
  ) {
    return t("voiceSourceCatalog");
  }
  if (sourceType === "source_speaker") return t("useSourceSpeaker");
  if (sourceType === "uploaded_sample") {
    return isAnonymous ? t("voiceSourceTemporary") : t("voiceSourceJobClone");
  }
  if (voiceOrigin.includes("clone")) {
    return isAnonymous ? t("voiceSourceTemporary") : t("voiceSourceJobClone");
  }
  return t("voiceSourceCurrent");
}

function recommendationStrategyLabel(
  assignment: Record<string, unknown> | null | undefined,
  t: (key: any) => string,
) {
  const strategy = String(assignment?.assignment_strategy ?? "").toLowerCase();
  if (strategy === "fish-model-casting") return t("recommendationStrategyFishCast");
  if (strategy === "fish-reference-catalog") return t("recommendationStrategyFishReference");
  if (strategy === "canonical-speaker-hints") return t("recommendationStrategySpeakerHints");
  return strategy || "—";
}

function recommendationReasonText(assignment: Record<string, unknown> | null | undefined) {
  if (!assignment) return "";
  const reasons: string[] = [];
  const fishModelTitle = String(assignment.fish_model_title ?? "").trim();
  const voiceFamilyHint = String(assignment.voice_family_hint ?? "").trim();
  const deliveryHint = String(assignment.delivery_hint ?? "").trim();
  const pitchBandHint = String(assignment.pitch_band_hint ?? "").trim();
  if (fishModelTitle) reasons.push(fishModelTitle);
  if (voiceFamilyHint) reasons.push(voiceFamilyHint);
  if (deliveryHint) reasons.push(deliveryHint);
  if (pitchBandHint) reasons.push(pitchBandHint);
  return reasons.join(" · ");
}

function resolvedExpressionValue(
  draftValue: string | null | undefined,
  expressionSummary: Record<string, unknown> | null | undefined,
  key: string,
) {
  const manual = String(draftValue ?? "").trim();
  if (manual) return manual;
  return String(expressionSummary?.[key] ?? "").trim();
}

function resolvedWorkbenchText(draftValue: string | null | undefined, currentValue: string | null | undefined) {
  const manual = String(draftValue ?? "").trim();
  if (manual) return manual;
  return String(currentValue ?? "").trim();
}

function reviewLabel(status: "unreviewed" | "approved" | "needs_work", t: (key: any) => string) {
  if (status === "approved") return t("reviewApproved");
  if (status === "needs_work") return t("reviewNeedsWorkBadge");
  return t("reviewUnreviewed");
}

function reviewModeLabel(
  filter: "all" | "approved" | "needs_work" | "unreviewed",
  t: (key: any) => string,
) {
  if (filter === "needs_work") return t("reviewModeNeedsWork");
  if (filter === "unreviewed") return t("reviewModeUnreviewed");
  return t("reviewModeAll");
}

function sameVoiceProfile(
  left: Record<string, unknown> | null | undefined,
  right: Record<string, unknown> | null | undefined,
) {
  const fields = ["voice_id", "voice_origin", "saved_voice_id", "saved_voice_origin", "source_type"];
  return fields.every((field) => String(left?.[field] ?? "") === String(right?.[field] ?? ""));
}

function isTypingTarget(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false;
  const tagName = target.tagName.toLowerCase();
  return (
    tagName === "input" ||
    tagName === "textarea" ||
    tagName === "select" ||
    tagName === "button" ||
    target.isContentEditable
  );
}

function buildStepOneReviewPayload(draft: StepOneDraft): DiarizationReviewUpdate {
  return {
    expected_speaker_count: draft.expectedSpeakerCount,
    user_confirmed: false,
    speaker_hints: draft.speakers.map((speaker) => {
      const sampleSegment = draft.segments.find((segment) => segment.speaker_id === speaker.speaker_id);
      return {
        speaker_ref: speaker.speaker_id,
        label: speaker.label,
        voice_type_hint: null,
        sample_region: {
          start_seconds: sampleSegment?.start_seconds ?? 0,
          end_seconds: sampleSegment?.end_seconds ?? 0,
        },
      };
    }),
    boundary_hints: draft.segments.map((segment) => ({
      segment_id: segment.segment_id,
      speaker_id: segment.speaker_id,
      start_seconds: segment.start_seconds,
      end_seconds: segment.end_seconds,
      overlap: segment.overlap,
    })),
    optional_tags: {},
    notes: draft.notes,
  };
}

type StudioCheckpointTransitionState = {
  holdingStep: Exclude<StudioStepId, "review" | "unlock">;
  nextStep: StudioStepId;
  title: string;
  body: string;
};

type StudioCheckpointTrailState = {
  step: Exclude<StudioStepId, "review" | "unlock">;
  status: "reopened" | "rebuilding" | "reflected";
};

function isStudioTransitionReadyForNextReview(
  transition: StudioCheckpointTransitionState,
  workflowStep: StudioStepId | null,
  requiresReview: boolean,
) {
  if (transition.nextStep === "review") {
    return workflowStep === "review";
  }
  return workflowStep === transition.nextStep && requiresReview;
}

function studioCheckpointLabel(
  step: Exclude<StudioStepId, "review" | "unlock">,
  t: (key: any) => string,
) {
  if (step === "diarization") return t("studioCheckpointLabelDiarization");
  if (step === "transcription") return t("studioCheckpointLabelTranscription");
  if (step === "translation") return t("studioCheckpointLabelTranslation");
  return t("studioCheckpointLabelVoices");
}

function studioReopenedCheckpointTitle(
  step: Exclude<StudioStepId, "review" | "unlock">,
  t: (key: any) => string,
) {
  if (step === "diarization") return t("reviewResultsReopenedStep1Title");
  if (step === "transcription") return t("reviewResultsReopenedStep2Title");
  if (step === "translation") return t("reviewResultsReopenedStep3Title");
  return t("reviewResultsReopenedStep4Title");
}

export function JobWorkspacePage() {
  const { t } = useI18n();
  const [searchParams, setSearchParams] = useSearchParams();
  const jobId = window.location.pathname.split("/").pop() ?? "";
  const [job, setJob] = useState<WorkspaceJobView | null>(null);
  const [detail, setDetail] = useState<JobDetail | null>(null);
  const [diarizationPreview, setDiarizationPreview] = useState<DiarizationPreview | null>(null);
  const [diarizationReview, setDiarizationReview] = useState<DiarizationReviewUpdate | null>(null);
  const [stepOneDraft, setStepOneDraft] = useState<StepOneDraft | null>(null);
  const [stepOneSaving, setStepOneSaving] = useState(false);
  const [stepFourDraft, setStepFourDraft] = useState<StepFourDraft | null>(null);
  const [stepFourSaving, setStepFourSaving] = useState(false);
  const [voiceReview, setVoiceReview] = useState<VoiceReviewView | null>(null);
  const [stepThreeDraft, setStepThreeDraft] = useState<StepThreeDraft | null>(null);
  const [stepThreeSaving, setStepThreeSaving] = useState(false);
  const [translationReview, setTranslationReview] = useState<TranslationReviewView | null>(null);
  const [stepTwoDraft, setStepTwoDraft] = useState<StepTwoDraft | null>(null);
  const [stepTwoSaving, setStepTwoSaving] = useState(false);
  const [transcriptReview, setTranscriptReview] = useState<TranscriptReviewView | null>(null);
  const [playbackRange, setPlaybackRange] = useState({ start: 0, end: 0 });
  const [selectedStepOneSpeakerId, setSelectedStepOneSpeakerId] = useState<string | null>(null);
  const [selectedStepOneSegmentId, setSelectedStepOneSegmentId] = useState<string | null>(null);
  const [selectedStepFourSegmentId, setSelectedStepFourSegmentId] = useState<string | null>(null);
  const [selectedStepFourSpeakerId, setSelectedStepFourSpeakerId] = useState<string | null>(null);
  const [selectedStepThreeSegmentId, setSelectedStepThreeSegmentId] = useState<string | null>(null);
  const [selectedStepTwoSegmentId, setSelectedStepTwoSegmentId] = useState<string | null>(null);
  const [selectedReviewSegmentId, setSelectedReviewSegmentId] = useState<string | null>(null);
  const [jobSettings, setJobSettings] = useState<WorkspaceJobSettings | null>(null);
  const [workbench, setWorkbench] = useState<SegmentWorkbenchView | null>(null);
  const [wallet, setWallet] = useState<CreditWalletView | null>(null);
  const [savedVoices, setSavedVoices] = useState<SavedVoiceView[]>([]);
  const [creditPacks, setCreditPacks] = useState<CreditPackView[]>([]);
  const [activePackCheckout, setActivePackCheckout] = useState<CreditPackCheckoutView | null>(null);
  const [selectedWorkbenchSegmentId, setSelectedWorkbenchSegmentId] = useState<string | null>(null);
  const [selectedHistoryEntryId, setSelectedHistoryEntryId] = useState<string | null>(null);
  const [savingReview, setSavingReview] = useState(false);
  const [savingScope, setSavingScope] = useState(false);
  const [savingWorkbench, setSavingWorkbench] = useState(false);
  const [regeneratingWorkbench, setRegeneratingWorkbench] = useState<string | null>(null);
  const [applyingWorkbench, setApplyingWorkbench] = useState(false);
  const [editingSegments, setEditingSegments] = useState(false);
  const [reviewSavedMessage, setReviewSavedMessage] = useState<string | null>(null);
  const [scopeSavedMessage, setScopeSavedMessage] = useState<string | null>(null);
  const [workbenchSavedMessage, setWorkbenchSavedMessage] = useState<string | null>(null);
  const [workbenchRunMessage, setWorkbenchRunMessage] = useState<string | null>(null);
  const [checkoutMessage, setCheckoutMessage] = useState<string | null>(null);
  const [checkoutReference, setCheckoutReference] = useState<string | null>(null);
  const [checkoutUrl, setCheckoutUrl] = useState<string | null>(null);
  const [checkoutPending, setCheckoutPending] = useState(false);
  const [walletPending, setWalletPending] = useState(false);
  const [walletMessage, setWalletMessage] = useState<string | null>(null);
  const [speakerVoiceMessage, setSpeakerVoiceMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [jobAliasDraft, setJobAliasDraft] = useState("");
  const [jobAliasEditing, setJobAliasEditing] = useState(false);
  const [jobAliasSaving, setJobAliasSaving] = useState(false);
  const [scriptReviewFilter, setScriptReviewFilter] = useState<"all" | "approved" | "needs_work" | "unreviewed">("all");
  const [splitBoundaryInput, setSplitBoundaryInput] = useState("");
  const [speakerVoiceSelections, setSpeakerVoiceSelections] = useState<Record<string, string>>({});
  const [speakerVoiceSourceFilters, setSpeakerVoiceSourceFilters] = useState<Record<string, string>>({});
  const [speakerVoiceLanguageFilters, setSpeakerVoiceLanguageFilters] = useState<Record<string, string>>({});
  const [speakerUploadFiles, setSpeakerUploadFiles] = useState<Record<string, File | null>>({});
  const [speakerUploadLabels, setSpeakerUploadLabels] = useState<Record<string, string>>({});
  const [speakerUploadPreviewTexts, setSpeakerUploadPreviewTexts] = useState<Record<string, string>>({});
  const [recordingSpeakerId, setRecordingSpeakerId] = useState<string | null>(null);
  const [reviewStepOverride, setReviewStepOverride] = useState<Exclude<StudioStepId, "review" | "unlock"> | null>(null);
  const [checkpointTransition, setCheckpointTransition] = useState<StudioCheckpointTransitionState | null>(null);
  const [checkpointTrail, setCheckpointTrail] = useState<StudioCheckpointTrailState | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const mediaChunksRef = useRef<Blob[]>([]);
  const accessToken = searchParams.get("access_token");
  const activeTab = searchParams.get("tab") ?? "overview";
  const isLegacyAutomationTab = activeTab === "overview" || activeTab === "preview";
  const workflowStudioStep = job?.mode === "studio" ? deriveStudioCurrentStep(job) : null;
  const shouldHoldCheckpointStep =
    checkpointTransition
    && !isStudioTransitionReadyForNextReview(
      checkpointTransition,
      workflowStudioStep,
      Boolean(job?.progress.requires_review),
    );
  const currentStudioStep =
    shouldHoldCheckpointStep
      ? checkpointTransition.holdingStep
      : workflowStudioStep === "review" && reviewStepOverride
      ? reviewStepOverride
      : workflowStudioStep;
  const stepOneProcessingResume =
    !checkpointTransition
    && currentStudioStep === "diarization"
    && job?.progress.current_stage === "SPEAKER_REFINE"
    && !job.progress.requires_review;

  useEffect(() => {
    let cancelled = false;

    const load = async () => {
      try {
        const nextJob = await getWorkspaceJob(jobId, accessToken);
        if (!cancelled) {
          setJob(nextJob);
          setError(null);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Failed to load job workspace.");
        }
      }
    };

    void load();
    const intervalId = window.setInterval(() => {
      void load();
    }, 3000);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [accessToken, jobId]);

  useEffect(() => {
    if (workflowStudioStep !== "review" && reviewStepOverride) {
      setReviewStepOverride(null);
    }
  }, [reviewStepOverride, workflowStudioStep]);

  useEffect(() => {
    if (!job || job.mode === "studio" || isLegacyAutomationTab) {
      return;
    }
    const next = new URLSearchParams(searchParams);
    next.set("tab", "preview");
    setSearchParams(next, { replace: true });
  }, [isLegacyAutomationTab, job, searchParams, setSearchParams]);

  useEffect(() => {
    if (
      checkpointTransition
      && isStudioTransitionReadyForNextReview(
        checkpointTransition,
        workflowStudioStep,
        Boolean(job?.progress.requires_review),
      )
    ) {
      setCheckpointTrail((current) =>
        current && current.step === checkpointTransition.holdingStep
          ? { step: checkpointTransition.holdingStep, status: "reflected" }
          : current,
      );
      setCheckpointTransition(null);
    }
  }, [checkpointTransition, job?.progress.requires_review, workflowStudioStep]);

  useEffect(() => {
    if (workflowStudioStep !== "review") {
      return;
    }
    if (!detail) {
      setSelectedReviewSegmentId(null);
      return;
    }
    const nextDraft = buildReviewResultsDraft(detail.segments);
    setSelectedReviewSegmentId((current) => current ?? nextDraft.selectedSegmentId);
  }, [detail, workflowStudioStep]);

  useEffect(() => {
    let cancelled = false;
    const loadWallet = async () => {
      if (!job?.account_key) {
        setWallet(null);
        return;
      }
      try {
        const nextWallet = await getCreditWallet(job.account_key, job.quote.currency);
        if (!cancelled) {
          setWallet(nextWallet);
        }
      } catch (walletError) {
        if (!cancelled) {
          setWallet(null);
          setError(walletError instanceof Error ? walletError.message : "Failed to load wallet.");
        }
      }
    };
    void loadWallet();
    return () => {
      cancelled = true;
    };
  }, [job?.account_key, job?.quote.currency]);

  useEffect(() => {
    let cancelled = false;
    const loadAccountAssets = async () => {
      if (!job?.account_key) {
        setSavedVoices([]);
        return;
      }
      try {
        const accountWorkspace = await getAccountWorkspace(job.account_key);
        if (!cancelled) {
          setSavedVoices(accountWorkspace.saved_voices);
        }
      } catch (accountError) {
        if (!cancelled) {
          setSavedVoices([]);
          setError(accountError instanceof Error ? accountError.message : "Failed to load saved voices.");
        }
      }
    };
    void loadAccountAssets();
    return () => {
      cancelled = true;
    };
  }, [job?.account_key]);

  useEffect(() => {
    if (!job) {
      return;
    }
    const checkoutState = searchParams.get("checkout");
    if (!checkoutState) {
      return;
    }
    if (checkoutState === "cancelled") {
      setCheckoutMessage(t("checkoutCancelled"));
      const next = new URLSearchParams(searchParams);
      next.delete("checkout");
      next.delete("session_id");
      setSearchParams(next, { replace: true });
      return;
    }
    if (
      checkoutState === "success"
      && job.unlock.payment_status === "PROCESSING"
      && job.unlock.full_result_locked
      && !checkoutPending
    ) {
      setCheckoutMessage(t("paymentVerifying"));
      void handleCompleteCheckout().finally(() => {
        const next = new URLSearchParams(searchParams);
        next.delete("checkout");
        next.delete("session_id");
        setSearchParams(next, { replace: true });
      });
      return;
    }
    if (checkoutState === "success" && !job.unlock.full_result_locked) {
      setCheckoutMessage(t("paymentConfirmed"));
      const next = new URLSearchParams(searchParams);
      next.delete("checkout");
      next.delete("session_id");
      setSearchParams(next, { replace: true });
    }
  }, [checkoutPending, job, searchParams, setSearchParams, t]);

  useEffect(() => {
    if (jobAliasEditing) {
      return;
    }
    setJobAliasDraft(job?.job_alias ?? "");
  }, [job?.job_alias, jobAliasEditing]);

  useEffect(() => {
    let cancelled = false;
    const loadCreditPacks = async () => {
      try {
        const packs = await listCreditPacks();
        if (!cancelled) {
          setCreditPacks(packs);
        }
      } catch (packError) {
        if (!cancelled) {
          setError(packError instanceof Error ? packError.message : "Failed to load credit packs.");
        }
      }
    };
    void loadCreditPacks();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    const loadTabData = async () => {
      try {
        if (activeTab === "overview" && job?.mode === "studio") {
          const [nextDetail, nextPreview, nextReview] = await Promise.all([
            getWorkspaceJobDetail(jobId, accessToken),
            getWorkspaceDiarizationPreview(jobId, accessToken),
            getWorkspaceDiarizationReview(jobId, accessToken),
          ]);
          if (!cancelled) {
            setDetail(nextDetail);
            setDiarizationPreview(nextPreview);
            setDiarizationReview(nextReview);
          }
        } else if (activeTab === "preview" && job?.mode === "studio") {
          const [nextDetail, nextPreview] = await Promise.all([
            getWorkspaceJobDetail(jobId, accessToken),
            getWorkspaceDiarizationPreview(jobId, accessToken),
          ]);
          if (!cancelled) {
            setDetail(nextDetail);
            setDiarizationPreview(nextPreview);
          }
        } else if (activeTab === "overview" || activeTab === "preview") {
          const nextDetail = await getWorkspaceJobDetail(jobId, accessToken);
          if (!cancelled) {
            setDetail(nextDetail);
          }
        } else if (activeTab === "script" || activeTab === "workbench") {
          const [nextDetail, nextSettings] = await Promise.all([
            getWorkspaceJobDetail(jobId, accessToken),
            getWorkspaceJobSettings(jobId, accessToken),
          ]);
          if (!cancelled) {
            setDetail(nextDetail);
            setJobSettings(nextSettings);
            const requestedSegmentId = searchParams.get("segment_id");
            const fallbackSegmentId = requestedSegmentId ?? nextDetail.segments[0]?.segment_id ?? null;
            setSelectedWorkbenchSegmentId(fallbackSegmentId);
          }
        } else if (activeTab === "speakers") {
          const [nextPreview, nextReview, nextDetail] = await Promise.all([
            getWorkspaceDiarizationPreview(jobId, accessToken),
            getWorkspaceDiarizationReview(jobId, accessToken),
            getWorkspaceJobDetail(jobId, accessToken),
          ]);
          if (!cancelled) {
            setDiarizationPreview(nextPreview);
            setDiarizationReview(nextReview);
            setDetail(nextDetail);
          }
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Failed to load workspace tab.");
        }
      }
    };
    void loadTabData();
    return () => {
      cancelled = true;
    };
  }, [accessToken, activeTab, job?.mode, jobId, searchParams]);

  useEffect(() => {
    let cancelled = false;
    const loadWorkbench = async () => {
      if (activeTab !== "workbench" || !selectedWorkbenchSegmentId) {
        return;
      }
      try {
        const nextWorkbench = await getWorkspaceSegmentWorkbench(jobId, selectedWorkbenchSegmentId, accessToken);
        if (!cancelled) {
          setWorkbench(nextWorkbench);
          setSelectedHistoryEntryId(nextWorkbench.history[0]?.entry_id ?? null);
          const midpoint = (nextWorkbench.start_seconds + nextWorkbench.end_seconds) / 2;
          setSplitBoundaryInput(midpoint.toFixed(3));
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Failed to load segment workbench.");
        }
      }
    };
    void loadWorkbench();
    return () => {
      cancelled = true;
    };
  }, [accessToken, activeTab, jobId, selectedWorkbenchSegmentId]);

  useEffect(() => {
    if (!diarizationPreview || job?.mode !== "studio") {
      return;
    }

    const nextDraft = buildStepOneDraft(diarizationPreview);
    setStepOneDraft(nextDraft);
    setSelectedStepOneSpeakerId((current) => current ?? nextDraft.speakers[0]?.speaker_id ?? null);
    setSelectedStepOneSegmentId((current) => current ?? nextDraft.segments[0]?.segment_id ?? null);
    setPlaybackRange({
      start: nextDraft.segments[0]?.start_seconds ?? 0,
      end: nextDraft.segments[0]?.end_seconds ?? Math.min(15, nextDraft.durationSeconds),
    });
  }, [diarizationPreview, job?.mode]);

  useEffect(() => {
    if (currentStudioStep !== "transcription" || !detail) {
      return;
    }

    const nextDraft = buildStepTwoDraft(detail.segments);
    const nextSelectedSegmentId = selectedStepTwoSegmentId ?? nextDraft.selectedSegmentId;
    const selectedRow = nextDraft.rows.find((row) => row.segmentId === nextSelectedSegmentId) ?? nextDraft.rows[0] ?? null;

    setStepTwoDraft({
      ...nextDraft,
      selectedSegmentId: selectedRow?.segmentId ?? null,
      editorText: selectedRow?.displayText ?? "",
      isDirty: false,
    });
    setSelectedStepTwoSegmentId(selectedRow?.segmentId ?? null);
    if (selectedRow) {
      setPlaybackRange({
        start: selectedRow.startSeconds,
        end: selectedRow.endSeconds,
      });
    }
  }, [currentStudioStep, detail, selectedStepTwoSegmentId]);

  useEffect(() => {
    if (currentStudioStep !== "translation" || !detail) {
      return;
    }

    const nextDraft = buildStepThreeDraft(detail.segments);
    const nextSelectedSegmentId = selectedStepThreeSegmentId ?? nextDraft.selectedSegmentId;
    const selectedRow = nextDraft.rows.find((row) => row.segmentId === nextSelectedSegmentId) ?? nextDraft.rows[0] ?? null;

    setStepThreeDraft({
      ...nextDraft,
      selectedSegmentId: selectedRow?.segmentId ?? null,
      editorText: selectedRow?.displayText ?? "",
      isDirty: false,
    });
    setSelectedStepThreeSegmentId(selectedRow?.segmentId ?? null);
    if (selectedRow) {
      setPlaybackRange({
        start: selectedRow.startSeconds,
        end: selectedRow.endSeconds,
      });
    }
  }, [currentStudioStep, detail, selectedStepThreeSegmentId]);

  useEffect(() => {
    if (currentStudioStep !== "voices" || !detail) {
      return;
    }

    const nextDraft = buildStepFourDraft(detail.segments);
    const nextSelectedSegmentId = selectedStepFourSegmentId ?? nextDraft.selectedSegmentId;
    const selectedRow = nextDraft.rows.find((row) => row.segmentId === nextSelectedSegmentId) ?? nextDraft.rows[0] ?? null;
    const selectedSpeakerId = selectedRow?.speakerId ?? detail.speakers[0]?.speaker_id ?? null;

    setStepFourDraft({
      ...nextDraft,
      selectedSegmentId: selectedRow?.segmentId ?? null,
      emotionHint: selectedRow?.recommendedEmotion ?? "",
      toneHint: selectedRow?.recommendedTone ?? "",
      isDirty: false,
    });
    setSelectedStepFourSegmentId(selectedRow?.segmentId ?? null);
    setSelectedStepFourSpeakerId(selectedSpeakerId);
    if (selectedRow) {
      setPlaybackRange({
        start: selectedRow.startSeconds,
        end: selectedRow.endSeconds,
      });
    }
  }, [currentStudioStep, detail, selectedStepFourSegmentId]);

  useEffect(() => {
    let cancelled = false;

    const loadTranscriptReview = async () => {
      if (currentStudioStep !== "transcription") {
        setTranscriptReview(null);
        return;
      }

      try {
        const nextReview = await getWorkspaceTranscriptReview(jobId, accessToken);
        if (cancelled) {
          return;
        }

        setTranscriptReview(nextReview);
        setStepTwoDraft((current) => {
          if (!current) return current;
          const rows = current.rows.map((row) => {
            const reviewLine = nextReview.lines.find((line) => line.segment_id === row.segmentId);
            return reviewLine ? { ...row, displayText: reviewLine.draft_text ?? row.displayText } : row;
          });
          const selectedSegmentId = selectedStepTwoSegmentId ?? rows[0]?.segmentId ?? null;
          const selectedRow = rows.find((row) => row.segmentId === selectedSegmentId) ?? rows[0] ?? null;
          return {
            ...current,
            rows,
            selectedSegmentId,
            editorText: selectedRow?.displayText ?? "",
            isDirty: false,
          };
        });
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Failed to load transcript draft.");
        }
      }
    };

    void loadTranscriptReview();
    return () => {
      cancelled = true;
    };
  }, [accessToken, currentStudioStep, jobId, selectedStepTwoSegmentId]);

  useEffect(() => {
    let cancelled = false;

    const loadTranslationReview = async () => {
      if (currentStudioStep !== "translation") {
        setTranslationReview(null);
        return;
      }

      try {
        const nextReview = await getWorkspaceTranslationReview(jobId, accessToken);
        if (cancelled) {
          return;
        }

        setTranslationReview(nextReview);
        setStepThreeDraft((current) => {
          if (!current) return current;
          const rows = current.rows.map((row) => {
            const reviewLine = nextReview.lines.find((line) => line.segment_id === row.segmentId);
            return reviewLine ? { ...row, displayText: reviewLine.draft_text ?? row.displayText } : row;
          });
          const selectedSegmentId = selectedStepThreeSegmentId ?? rows[0]?.segmentId ?? null;
          const selectedRow = rows.find((row) => row.segmentId === selectedSegmentId) ?? rows[0] ?? null;
          return {
            ...current,
            rows,
            selectedSegmentId,
            editorText: selectedRow?.displayText ?? "",
            isDirty: false,
          };
        });
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Failed to load translation draft.");
        }
      }
    };

    void loadTranslationReview();
    return () => {
      cancelled = true;
    };
  }, [accessToken, currentStudioStep, jobId, selectedStepThreeSegmentId]);

  useEffect(() => {
    let cancelled = false;

    const loadVoiceReview = async () => {
      if (currentStudioStep !== "voices") {
        setVoiceReview(null);
        return;
      }

      try {
        const nextReview = await getWorkspaceVoiceReview(jobId, accessToken);
        if (cancelled) {
          return;
        }

        setVoiceReview(nextReview);
        setStepFourDraft((current) => {
          if (!current) return current;
          const rows = current.rows.map((row) => {
            const reviewSegment = nextReview.segments.find((segment) => segment.segment_id === row.segmentId);
            const expressionSummary = reviewSegment?.draft_expression_summary ?? reviewSegment?.expression_summary_current;
            return reviewSegment
              ? {
                  ...row,
                  recommendedEmotion: String(expressionSummary?.emotion_hint ?? row.recommendedEmotion).trim(),
                  recommendedTone: String(expressionSummary?.tone_hint ?? row.recommendedTone).trim(),
                }
              : row;
          });
          const selectedSegmentId = selectedStepFourSegmentId ?? rows[0]?.segmentId ?? null;
          const selectedRow = rows.find((row) => row.segmentId === selectedSegmentId) ?? rows[0] ?? null;
          return {
            ...current,
            rows,
            selectedSegmentId,
            emotionHint: selectedRow?.recommendedEmotion ?? "",
            toneHint: selectedRow?.recommendedTone ?? "",
            isDirty: false,
          };
        });
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Failed to load Step 4 voice controls.");
        }
      }
    };

    void loadVoiceReview();
    return () => {
      cancelled = true;
    };
  }, [accessToken, currentStudioStep, jobId, selectedStepFourSegmentId]);

  useEffect(() => {
    if (!job || !stepOneDraft?.isDirty || job.mode !== "studio") {
      return;
    }

    const timeoutId = window.setTimeout(async () => {
      setStepOneSaving(true);
      try {
        const updated = await updateWorkspaceDiarizationReview(
          job.job_id,
          buildStepOneReviewPayload(stepOneDraft),
          job.access_token ?? undefined,
        );
        setDiarizationReview(updated);
        setStepOneDraft((current) => (current ? { ...current, isDirty: false } : current));
      } catch (saveError) {
        setError(saveError instanceof Error ? saveError.message : "Failed to autosave Step 1 draft.");
      } finally {
        setStepOneSaving(false);
      }
    }, 500);

    return () => window.clearTimeout(timeoutId);
  }, [job, stepOneDraft]);

  useEffect(() => {
    if (
      !job
      || currentStudioStep !== "transcription"
      || !stepTwoDraft?.isDirty
      || !selectedStepTwoSegmentId
      || !transcriptReview
    ) {
      return;
    }

    const draftText = stepTwoDraft.editorText;
    const timeoutId = window.setTimeout(async () => {
      setStepTwoSaving(true);
      try {
        const updated = await saveWorkspaceTranscriptReview(
          job.job_id,
          {
            lines: [{ segment_id: selectedStepTwoSegmentId, draft_text: draftText }],
          },
          job.access_token ?? undefined,
        );
        setTranscriptReview(updated);
        setStepTwoDraft((current) => {
          if (!current || current.selectedSegmentId !== selectedStepTwoSegmentId) {
            return current;
          }
          return {
            ...current,
            rows: current.rows.map((row) =>
              row.segmentId === selectedStepTwoSegmentId ? { ...row, displayText: draftText } : row,
            ),
            editorText: draftText,
            isDirty: false,
          };
        });
      } catch (saveError) {
        setError(saveError instanceof Error ? saveError.message : "Failed to autosave Step 2 draft.");
      } finally {
        setStepTwoSaving(false);
      }
    }, 500);

    return () => window.clearTimeout(timeoutId);
  }, [currentStudioStep, job, selectedStepTwoSegmentId, stepTwoDraft, transcriptReview]);

  useEffect(() => {
    if (
      !job
      || currentStudioStep !== "translation"
      || !stepThreeDraft?.isDirty
      || !selectedStepThreeSegmentId
      || !translationReview
    ) {
      return;
    }

    const draftText = stepThreeDraft.editorText;
    const timeoutId = window.setTimeout(async () => {
      setStepThreeSaving(true);
      try {
        const updated = await saveWorkspaceTranslationReview(
          job.job_id,
          {
            lines: [{ segment_id: selectedStepThreeSegmentId, draft_text: draftText }],
          },
          job.access_token ?? undefined,
        );
        setTranslationReview(updated);
        setStepThreeDraft((current) => {
          if (!current || current.selectedSegmentId !== selectedStepThreeSegmentId) {
            return current;
          }
          return {
            ...current,
            rows: current.rows.map((row) =>
              row.segmentId === selectedStepThreeSegmentId ? { ...row, displayText: draftText } : row,
            ),
            editorText: draftText,
            isDirty: false,
          };
        });
      } catch (saveError) {
        setError(saveError instanceof Error ? saveError.message : "Failed to autosave Step 3 draft.");
      } finally {
        setStepThreeSaving(false);
      }
    }, 500);

    return () => window.clearTimeout(timeoutId);
  }, [currentStudioStep, job, selectedStepThreeSegmentId, stepThreeDraft, translationReview]);

  useEffect(() => {
    if (
      !job
      || currentStudioStep !== "voices"
      || !stepFourDraft?.isDirty
      || !selectedStepFourSegmentId
      || !voiceReview
    ) {
      return;
    }

    const draftEmotion = stepFourDraft.emotionHint;
    const draftTone = stepFourDraft.toneHint;
    const timeoutId = window.setTimeout(async () => {
      setStepFourSaving(true);
      try {
        const updated = await saveWorkspaceVoiceReview(
          job.job_id,
          {
            speakers: [],
            segments: [
              {
                segment_id: selectedStepFourSegmentId,
                draft_expression_summary: {
                  emotion_hint: draftEmotion,
                  tone_hint: draftTone,
                },
              },
            ],
          },
          job.access_token ?? undefined,
        );
        setVoiceReview(updated);
        setStepFourDraft((current) => {
          if (!current || current.selectedSegmentId !== selectedStepFourSegmentId) {
            return current;
          }
          return {
            ...current,
            rows: current.rows.map((row) =>
              row.segmentId === selectedStepFourSegmentId
                ? { ...row, recommendedEmotion: draftEmotion, recommendedTone: draftTone }
                : row,
            ),
            emotionHint: draftEmotion,
            toneHint: draftTone,
            isDirty: false,
          };
        });
      } catch (saveError) {
        setError(saveError instanceof Error ? saveError.message : "Failed to autosave Step 4 draft.");
      } finally {
        setStepFourSaving(false);
      }
    }, 500);

    return () => window.clearTimeout(timeoutId);
  }, [currentStudioStep, job, selectedStepFourSegmentId, stepFourDraft, voiceReview]);

  const expiryLabel = useMemo(() => {
    if (!job?.expires_at) return "—";
    return new Date(job.expires_at).toLocaleString();
  }, [job?.expires_at]);

  function setTab(tab: string) {
    const next = new URLSearchParams(searchParams);
    next.set("tab", tab);
    setSearchParams(next);
  }

  function updateStepOneDraft(updater: (current: StepOneDraft) => StepOneDraft) {
    setStepOneDraft((current) => (current ? updater(current) : current));
  }

  function handleAddStepOneSpeaker() {
    updateStepOneDraft((current) => {
      const nextIndex = current.speakers.length + 1;
      return addSpeakerDraft(current, {
        speaker_id: `speaker-draft-${nextIndex}`,
        label: `Speaker ${nextIndex}`,
        color: "#93adff",
        segment_count: 0,
        total_duration_seconds: 0,
        metadata: { draft: true },
      });
    });
  }

  function handleDeleteStepOneSpeaker(speakerId: string) {
    updateStepOneDraft((current) => removeSpeakerAndReassignSegments(current, speakerId));
  }

  function handleMergeStepOneSpeaker(speakerId: string) {
    updateStepOneDraft((current) => mergeSpeakerForward(current, speakerId));
  }

  function handleMergeStepOneSpeakerPrevious(speakerId: string) {
    updateStepOneDraft((current) => mergeSpeakerBackward(current, speakerId));
  }

  function handleStepOneRangeChange(nextRange: { start: number; end: number }) {
    setPlaybackRange(nextRange);
    if (!selectedStepOneSegmentId) {
      return;
    }
    updateStepOneDraft((current) => {
      const withStart = moveSegmentBoundary(current, selectedStepOneSegmentId, "start", nextRange.start);
      return moveSegmentBoundary(withStart, selectedStepOneSegmentId, "end", nextRange.end);
    });
  }

  function handleStepOneBoundaryChange(segmentId: string, edge: "start" | "end", nextValue: number) {
    if (!stepOneDraft) {
      return;
    }

    const nextDraft = moveSegmentBoundary(stepOneDraft, segmentId, edge, nextValue);
    setStepOneDraft(nextDraft);

    if (segmentId === selectedStepOneSegmentId) {
      const segment = nextDraft.segments.find((item) => item.segment_id === segmentId);
      if (segment) {
        setPlaybackRange({
          start: segment.start_seconds,
          end: segment.end_seconds,
        });
      }
    }
  }

  function handleStepOneBoundaryNudge(
    segmentId: string,
    edge: "start" | "end",
    direction: "earlier" | "later",
  ) {
    if (!stepOneDraft) return;
    const segment = stepOneDraft.segments.find((item) => item.segment_id === segmentId);
    if (!segment) return;
    const baseValue = edge === "start" ? segment.start_seconds : segment.end_seconds;
    const delta = direction === "earlier" ? -0.5 : 0.5;
    handleStepOneBoundaryChange(segmentId, edge, Number((baseValue + delta).toFixed(1)));
  }

  function handleReassignStepOneSegmentSpeaker(segmentId: string, speakerId: string) {
    updateStepOneDraft((current) => reassignSegmentSpeaker(current, segmentId, speakerId));
  }

  function handleSelectStepTwoSegment(segmentId: string) {
    const row = stepTwoDraft?.rows.find((item) => item.segmentId === segmentId) ?? null;
    setSelectedStepTwoSegmentId(segmentId);
    if (row) {
      setPlaybackRange({
        start: row.startSeconds,
        end: row.endSeconds,
      });
    }
    setStepTwoDraft((current) => {
      if (!current || !row) return current;
      return {
        ...current,
        selectedSegmentId: segmentId,
        editorText: row.displayText,
      };
    });
  }

  function handleSelectStepThreeSegment(segmentId: string) {
    const row = stepThreeDraft?.rows.find((item) => item.segmentId === segmentId) ?? null;
    setSelectedStepThreeSegmentId(segmentId);
    if (row) {
      setPlaybackRange({
        start: row.startSeconds,
        end: row.endSeconds,
      });
    }
    setStepThreeDraft((current) => {
      if (!current || !row) return current;
      return {
        ...current,
        selectedSegmentId: segmentId,
        editorText: row.displayText,
      };
    });
  }

  function handleSelectStepFourSegment(segmentId: string) {
    const row = stepFourDraft?.rows.find((item) => item.segmentId === segmentId) ?? null;
    setSelectedStepFourSegmentId(segmentId);
    if (row) {
      setPlaybackRange({
        start: row.startSeconds,
        end: row.endSeconds,
      });
    }
    setStepFourDraft((current) => (current ? selectStepFourSegment(current, segmentId) : current));
    if (row?.speakerId) {
      setSelectedStepFourSpeakerId(row.speakerId);
    }
  }

  function handleStepTwoEditorChange(nextValue: string) {
    setStepTwoDraft((current) => {
      if (!current || !current.selectedSegmentId) {
        return current;
      }

      return {
        ...current,
        rows: current.rows.map((row) =>
          row.segmentId === current.selectedSegmentId ? { ...row, displayText: nextValue } : row,
        ),
        editorText: nextValue,
        isDirty: true,
      };
    });
  }

  function handleStepThreeEditorChange(nextValue: string) {
    setStepThreeDraft((current) => {
      if (!current || !current.selectedSegmentId) {
        return current;
      }

      return {
        ...current,
        rows: current.rows.map((row) =>
          row.segmentId === current.selectedSegmentId ? { ...row, displayText: nextValue } : row,
        ),
        editorText: nextValue,
        isDirty: true,
      };
    });
  }

  function handleStepFourEmotionChange(nextValue: string) {
    setStepFourDraft((current) => {
      if (!current || !current.selectedSegmentId) {
        return current;
      }

      return {
        ...current,
        emotionHint: nextValue,
        isDirty: true,
      };
    });
  }

  function handleStepFourToneChange(nextValue: string) {
    setStepFourDraft((current) => {
      if (!current || !current.selectedSegmentId) {
        return current;
      }

      return {
        ...current,
        toneHint: nextValue,
        isDirty: true,
      };
    });
  }

  async function persistStepTwoDraft() {
    if (
      !job
      || !stepTwoDraft
      || !stepTwoDraft.selectedSegmentId
      || !transcriptReview
    ) {
      return;
    }

    setStepTwoSaving(true);
    try {
      const updated = await saveWorkspaceTranscriptReview(
        job.job_id,
        {
          lines: [{ segment_id: stepTwoDraft.selectedSegmentId, draft_text: stepTwoDraft.editorText }],
        },
        job.access_token ?? undefined,
      );
      setTranscriptReview(updated);
      setStepTwoDraft((current) => {
        if (!current || current.selectedSegmentId !== stepTwoDraft.selectedSegmentId) {
          return current;
        }
        return {
          ...current,
          rows: current.rows.map((row) =>
            row.segmentId === stepTwoDraft.selectedSegmentId
              ? { ...row, displayText: stepTwoDraft.editorText }
              : row,
          ),
          isDirty: false,
        };
      });
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save Step 2 draft.");
    } finally {
      setStepTwoSaving(false);
    }
  }

  async function persistStepThreeDraft() {
    if (
      !job
      || !stepThreeDraft
      || !stepThreeDraft.selectedSegmentId
      || !translationReview
    ) {
      return;
    }

    setStepThreeSaving(true);
    try {
      const updated = await saveWorkspaceTranslationReview(
        job.job_id,
        {
          lines: [{ segment_id: stepThreeDraft.selectedSegmentId, draft_text: stepThreeDraft.editorText }],
        },
        job.access_token ?? undefined,
      );
      setTranslationReview(updated);
      setStepThreeDraft((current) => {
        if (!current || current.selectedSegmentId !== stepThreeDraft.selectedSegmentId) {
          return current;
        }
        return {
          ...current,
          rows: current.rows.map((row) =>
            row.segmentId === stepThreeDraft.selectedSegmentId
              ? { ...row, displayText: stepThreeDraft.editorText }
              : row,
          ),
          isDirty: false,
        };
      });
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save Step 3 draft.");
    } finally {
      setStepThreeSaving(false);
    }
  }

  async function persistStepFourDraft() {
    if (
      !job
      || !stepFourDraft
      || !stepFourDraft.selectedSegmentId
      || !voiceReview
    ) {
      return;
    }

    setStepFourSaving(true);
    try {
      const updated = await saveWorkspaceVoiceReview(
        job.job_id,
        {
          speakers: [],
          segments: [
            {
              segment_id: stepFourDraft.selectedSegmentId,
              draft_expression_summary: {
                emotion_hint: stepFourDraft.emotionHint,
                tone_hint: stepFourDraft.toneHint,
              },
            },
          ],
        },
        job.access_token ?? undefined,
      );
      setVoiceReview(updated);
      setStepFourDraft((current) => {
        if (!current || current.selectedSegmentId !== stepFourDraft.selectedSegmentId) {
          return current;
        }
        return {
          ...current,
          rows: current.rows.map((row) =>
            row.segmentId === stepFourDraft.selectedSegmentId
              ? { ...row, recommendedEmotion: stepFourDraft.emotionHint, recommendedTone: stepFourDraft.toneHint }
              : row,
          ),
          isDirty: false,
        };
      });
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save Step 4 draft.");
    } finally {
      setStepFourSaving(false);
    }
  }

  async function handleSaveStepOneDraft() {
    if (!job || !stepOneDraft) return;
    setStepOneSaving(true);
    try {
      const updated = await updateWorkspaceDiarizationReview(
        job.job_id,
        buildStepOneReviewPayload(stepOneDraft),
        job.access_token ?? undefined,
      );
      setDiarizationReview(updated);
      setStepOneDraft((current) => (current ? { ...current, isDirty: false } : current));
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save Step 1 draft.");
    } finally {
      setStepOneSaving(false);
    }
  }

  function resetDownstreamCheckpointState(step: Exclude<StudioStepId, "review" | "unlock">) {
    if (step === "diarization") {
      setTranscriptReview(null);
      setStepTwoDraft(null);
      setSelectedStepTwoSegmentId(null);
      setTranslationReview(null);
      setStepThreeDraft(null);
      setSelectedStepThreeSegmentId(null);
      setVoiceReview(null);
      setStepFourDraft(null);
      setSelectedStepFourSegmentId(null);
      setSelectedStepFourSpeakerId(null);
      return;
    }
    if (step === "transcription") {
      setTranslationReview(null);
      setStepThreeDraft(null);
      setSelectedStepThreeSegmentId(null);
      setVoiceReview(null);
      setStepFourDraft(null);
      setSelectedStepFourSegmentId(null);
      setSelectedStepFourSpeakerId(null);
      return;
    }
    if (step === "translation") {
      setVoiceReview(null);
      setStepFourDraft(null);
      setSelectedStepFourSegmentId(null);
      setSelectedStepFourSpeakerId(null);
    }
  }

  function buildCheckpointTransitionState(step: Exclude<StudioStepId, "review" | "unlock">): StudioCheckpointTransitionState {
    if (step === "diarization") {
      return {
        holdingStep: "diarization",
        nextStep: "transcription",
        title: t("studioTransitionStep1Title"),
        body: t("studioTransitionStep1Body"),
      };
    }
    if (step === "transcription") {
      return {
        holdingStep: "transcription",
        nextStep: "translation",
        title: t("studioTransitionStep2Title"),
        body: t("studioTransitionStep2Body"),
      };
    }
    if (step === "translation") {
      return {
        holdingStep: "translation",
        nextStep: "voices",
        title: t("studioTransitionStep3Title"),
        body: t("studioTransitionStep3Body"),
      };
    }
    return {
      holdingStep: "voices",
      nextStep: "review",
      title: t("studioTransitionStep4Title"),
      body: t("studioTransitionStep4Body"),
    };
  }

  async function refreshStudioCheckpointAfterApproval(step: Exclude<StudioStepId, "review" | "unlock">) {
    const [refreshedJob, refreshedDetail] = await Promise.all([
      getWorkspaceJob(jobId, accessToken),
      getWorkspaceJobDetail(jobId, accessToken),
    ]);
    setJob(refreshedJob);
    setDetail(refreshedDetail);
    setReviewStepOverride(null);
    resetDownstreamCheckpointState(step);
    setCheckpointTrail({ step, status: "rebuilding" });
    setCheckpointTransition(buildCheckpointTransitionState(step));
  }

  async function handleApproveStepOne() {
    if (!job || !stepOneDraft) return;
    setStepOneSaving(true);
    try {
      const updated = await updateWorkspaceDiarizationReview(
        job.job_id,
        {
          ...buildStepOneReviewPayload(stepOneDraft),
          user_confirmed: true,
        },
        job.access_token ?? undefined,
      );
      setDiarizationReview(updated);
      setStepOneDraft((current) => (current ? { ...current, isDirty: false } : current));
      await refreshStudioCheckpointAfterApproval("diarization");
    } catch (approveError) {
      setError(approveError instanceof Error ? approveError.message : "Failed to approve Step 1.");
    } finally {
      setStepOneSaving(false);
    }
  }

  async function handleApproveStepTwo() {
    await persistStepTwoDraft();
    try {
      await approveWorkspaceTranscriptReview(jobId, accessToken);
      await refreshStudioCheckpointAfterApproval("transcription");
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : "Failed to refresh Step 2 state.");
    }
  }

  async function handleApproveStepThree() {
    await persistStepThreeDraft();
    try {
      await approveWorkspaceTranslationReview(jobId, accessToken);
      await refreshStudioCheckpointAfterApproval("translation");
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : "Failed to refresh Step 3 state.");
    }
  }

  async function handleApproveStepFour() {
    await persistStepFourDraft();
    try {
      await approveWorkspaceVoiceReview(jobId, accessToken);
      await refreshStudioCheckpointAfterApproval("voices");
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : "Failed to refresh Step 4 state.");
    }
  }

  function selectQueueSegment(segmentId: string, tabOverride?: "script" | "workbench") {
    const next = new URLSearchParams(searchParams);
    next.set("segment_id", segmentId);
    if (tabOverride) {
      next.set("tab", tabOverride);
    }
    setSearchParams(next);
    setSelectedWorkbenchSegmentId(segmentId);
  }

  function openWorkbench(segmentId: string) {
    setSelectedReviewSegmentId(segmentId);
    selectQueueSegment(segmentId, "workbench");
  }

  function restoreHistoryDraft(entry: SegmentWorkbenchHistoryEntry) {
    setWorkbench((current) =>
      current
        ? {
            ...current,
            draft: { ...entry.draft },
          }
        : current,
    );
  }

  function handleResetExpressionDefaults() {
    setWorkbench((current) =>
      current
        ? {
            ...current,
            draft: {
              ...current.draft,
              tts_emotion_hint: "",
              tts_tone_hint: "",
            },
          }
        : current,
    );
  }

  function handleResetCorrectedText() {
    setWorkbench((current) =>
      current
        ? {
            ...current,
            draft: {
              ...current.draft,
              corrected_text: "",
            },
          }
        : current,
    );
  }

  function handleResetTranslatedText() {
    setWorkbench((current) =>
      current
        ? {
            ...current,
            draft: {
              ...current.draft,
              translated_text: "",
            },
          }
        : current,
    );
  }

  async function handleSaveReview() {
    if (!diarizationReview) return;
    setSavingReview(true);
    setReviewSavedMessage(null);
    try {
      const updated = await updateWorkspaceDiarizationReview(jobId, diarizationReview, accessToken);
      setDiarizationReview(updated);
      setReviewSavedMessage(t("reviewSaved"));
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save review.");
    } finally {
      setSavingReview(false);
    }
  }

  async function handleSaveScope() {
    if (!jobSettings) return;
    setSavingScope(true);
    setScopeSavedMessage(null);
    try {
      const updated = await updateWorkspaceJobSettings(jobId, jobSettings, accessToken);
      setJobSettings(updated);
      setScopeSavedMessage(t("scopeSaved"));
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save scope.");
    } finally {
      setSavingScope(false);
    }
  }

  async function handleSaveJobAlias() {
    if (!job) return;
    setJobAliasSaving(true);
    try {
      const updated = await updateWorkspaceJobSummary(jobId, { job_alias: jobAliasDraft }, accessToken);
      setJob(updated);
      setJobAliasDraft(updated.job_alias ?? "");
      setJobAliasEditing(false);
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save job alias.");
    } finally {
      setJobAliasSaving(false);
    }
  }

  async function handleConfirmCheckout() {
    setCheckoutPending(true);
    setCheckoutMessage(null);
    try {
      const result = await confirmWorkspaceCheckout(jobId, { use_credits: true }, accessToken);
      setCheckoutMessage(result.message || t("checkoutAwaiting"));
      setCheckoutReference(result.checkout_reference);
      setCheckoutUrl(result.checkout_url);
      if (result.checkout_url) {
        window.location.assign(result.checkout_url);
        return;
      }
      const [refreshedJob, refreshedDetail] = await Promise.all([
        getWorkspaceJob(jobId, accessToken),
        getWorkspaceJobDetail(jobId, accessToken),
      ]);
      setJob(refreshedJob);
      setDetail(refreshedDetail);
    } catch (checkoutError) {
      setError(checkoutError instanceof Error ? checkoutError.message : "Failed to confirm checkout.");
    } finally {
      setCheckoutPending(false);
    }
  }

  async function handleCompleteCheckout() {
    setCheckoutPending(true);
    setCheckoutMessage(null);
    try {
      const result = await completeWorkspaceCheckout(jobId, accessToken);
      setCheckoutMessage(result.message || t("unlockReady"));
      setCheckoutReference(result.checkout_reference);
      setCheckoutUrl(result.checkout_url);
      const [refreshedJob, refreshedDetail] = await Promise.all([
        getWorkspaceJob(jobId, accessToken),
        getWorkspaceJobDetail(jobId, accessToken),
      ]);
      setJob(refreshedJob);
      setDetail(refreshedDetail);
    } catch (checkoutError) {
      setError(checkoutError instanceof Error ? checkoutError.message : "Failed to confirm payment.");
    } finally {
      setCheckoutPending(false);
    }
  }

  async function handleStartCreditPackCheckout(pack: CreditPackView) {
    if (!job?.account_key) return;
    setWalletPending(true);
    setWalletMessage(null);
    try {
      const checkout = await startCreditPackCheckout(job.account_key, pack.pack_id);
      setActivePackCheckout(checkout);
      setWalletMessage(checkout.message || t("packCheckoutSaved"));
    } catch (walletError) {
      setError(walletError instanceof Error ? walletError.message : "Failed to start credit pack checkout.");
    } finally {
      setWalletPending(false);
    }
  }

  async function handleCompleteCreditPackCheckout() {
    if (!job?.account_key || !activePackCheckout) return;
    setWalletPending(true);
    setWalletMessage(null);
    try {
      const updatedWallet = await completeCreditPackCheckout(job.account_key, activePackCheckout.payment_id);
      setWallet(updatedWallet);
      setActivePackCheckout(null);
      setWalletMessage(t("walletTopUpSaved"));
      const refreshedJob = await getWorkspaceJob(jobId, accessToken);
      setJob(refreshedJob);
    } catch (walletError) {
      setError(walletError instanceof Error ? walletError.message : "Failed to complete credit pack payment.");
    } finally {
      setWalletPending(false);
    }
  }

  async function handleSaveWorkbench() {
    if (!workbench) return;
    setSavingWorkbench(true);
    setWorkbenchSavedMessage(null);
    try {
      const updated = await updateWorkspaceSegmentWorkbench(jobId, workbench.segment_id, workbench.draft, accessToken);
      setWorkbench(updated);
      setWorkbenchSavedMessage(t("draftSaved"));
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save workbench draft.");
    } finally {
      setSavingWorkbench(false);
    }
  }

  async function handleSaveSpeakerVoice(speakerId: string, speakerLabel: string) {
    setSpeakerVoiceMessage(null);
    try {
      const savedVoice = await saveWorkspaceSpeakerVoice(jobId, speakerId, speakerLabel, accessToken);
      setSavedVoices((current) => {
        const next = current.filter((voice) => voice.saved_voice_id !== savedVoice.saved_voice_id);
        return [savedVoice, ...next];
      });
      setSpeakerVoiceSelections((current) => ({ ...current, [speakerId]: savedVoice.saved_voice_id }));
      setSpeakerVoiceMessage(t("savedVoiceSaved"));
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save speaker voice.");
    }
  }

  async function handleApplySavedVoice(speakerId: string) {
    const savedVoiceId = speakerVoiceSelections[speakerId];
    if (!savedVoiceId) return;
    setSpeakerVoiceMessage(null);
    try {
      const response = await applySavedVoiceToWorkspaceSpeaker(jobId, speakerId, savedVoiceId, accessToken);
      await refreshJobSpeakerState();
      setSpeakerVoiceMessage(response.message || t("savedVoiceApplied"));
    } catch (applyError) {
      setError(applyError instanceof Error ? applyError.message : "Failed to apply saved voice.");
    }
  }

  async function refreshJobSpeakerState() {
    const [nextJob, nextDetail] = await Promise.all([
      getWorkspaceJob(jobId, accessToken),
      getWorkspaceJobDetail(jobId, accessToken),
    ]);
    setJob(nextJob);
    setDetail(nextDetail);
  }

  function clearSpeakerUploadState(speakerId: string) {
    setSpeakerUploadFiles((current) => ({ ...current, [speakerId]: null }));
    setSpeakerUploadLabels((current) => ({ ...current, [speakerId]: "" }));
    setSpeakerUploadPreviewTexts((current) => ({ ...current, [speakerId]: "" }));
  }

  async function handleApplySourceVoice(speakerId: string) {
    setSpeakerVoiceMessage(null);
    try {
      const response = await applySourceVoiceToWorkspaceSpeaker(jobId, speakerId, accessToken);
      await refreshJobSpeakerState();
      setSpeakerVoiceMessage(response.message || t("savedVoiceApplied"));
    } catch (applyError) {
      setError(applyError instanceof Error ? applyError.message : "Failed to apply source speaker voice.");
    }
  }

  async function handleResetRecommendedVoice(speakerId: string) {
    setSpeakerVoiceMessage(null);
    try {
      const response = await resetRecommendedVoiceToWorkspaceSpeaker(jobId, speakerId, accessToken);
      await refreshJobSpeakerState();
      setSpeakerVoiceMessage(response.message || t("currentVoiceRecommended"));
    } catch (applyError) {
      setError(applyError instanceof Error ? applyError.message : "Failed to reset recommended voice.");
    }
  }

  async function handleUploadAndApplySample(speakerId: string, speakerLabel: string) {
    const uploadFile = speakerUploadFiles[speakerId];
    if (!uploadFile) return;
    setSpeakerVoiceMessage(null);
    try {
      const response: ApplySpeakerVoiceResponse = await uploadVoiceSampleToWorkspaceSpeaker(
        jobId,
        speakerId,
        uploadFile,
        speakerUploadLabels[speakerId] || speakerLabel,
        speakerUploadPreviewTexts[speakerId] || "",
        accessToken,
      );
      await refreshJobSpeakerState();
      clearSpeakerUploadState(speakerId);
      setSpeakerVoiceMessage(response.message || t("savedVoiceApplied"));
    } catch (applyError) {
      setError(applyError instanceof Error ? applyError.message : "Failed to upload voice sample.");
    }
  }

  async function handleStartSpeakerRecording(speakerId: string) {
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError(t("recordingUnsupported"));
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;
      mediaStreamRef.current = stream;
      mediaChunksRef.current = [];
      setRecordingSpeakerId(speakerId);
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          mediaChunksRef.current.push(event.data);
        }
      };
      recorder.onstop = () => {
        const blob = new Blob(mediaChunksRef.current, { type: recorder.mimeType || "audio/webm" });
        const extension = recorder.mimeType.includes("ogg") ? "ogg" : recorder.mimeType.includes("mp4") ? "m4a" : "webm";
        const file = new File([blob], `${speakerId}-sample.${extension}`, { type: recorder.mimeType || "audio/webm" });
        setSpeakerUploadFiles((current) => ({ ...current, [speakerId]: file }));
        mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
        mediaRecorderRef.current = null;
        mediaStreamRef.current = null;
        mediaChunksRef.current = [];
        setRecordingSpeakerId((current) => (current === speakerId ? null : current));
        setSpeakerVoiceMessage(t("recordingReady"));
      };
      recorder.start();
    } catch (recordingError) {
      setRecordingSpeakerId(null);
      setError(recordingError instanceof Error ? recordingError.message : t("recordingUnsupported"));
    }
  }

  function handleStopSpeakerRecording() {
    mediaRecorderRef.current?.stop();
  }

  async function handleRegenerateWorkbench(startStage: "transcript" | "translation" | "tts") {
    if (!workbench) return;
    setRegeneratingWorkbench(startStage);
    setWorkbenchRunMessage(null);
    try {
      await updateWorkspaceSegmentWorkbench(jobId, workbench.segment_id, workbench.draft, accessToken);
      const response = await regenerateWorkspaceSegment(jobId, workbench.segment_id, startStage, accessToken);
      setWorkbenchRunMessage(`${response.queued_stage} queued`);
      const refreshed = await getWorkspaceSegmentWorkbench(jobId, workbench.segment_id, accessToken);
      setWorkbench(refreshed);
    } catch (runError) {
      setError(runError instanceof Error ? runError.message : "Failed to regenerate segment preview.");
    } finally {
      setRegeneratingWorkbench(null);
    }
  }

  async function handleApplyWorkbenchToFinalMix() {
    if (!workbench) return false;
    setApplyingWorkbench(true);
    setWorkbenchRunMessage(null);
    try {
      await updateWorkspaceSegmentWorkbench(jobId, workbench.segment_id, workbench.draft, accessToken);
      const response = await applyWorkspaceSegmentToFinalMix(jobId, workbench.segment_id, accessToken);
      setWorkbenchRunMessage(response.message);
      const [refreshedWorkbench, refreshedJob] = await Promise.all([
        getWorkspaceSegmentWorkbench(jobId, workbench.segment_id, accessToken),
        getWorkspaceJob(jobId, accessToken),
      ]);
      setWorkbench(refreshedWorkbench);
      setJob(refreshedJob);
      return true;
    } catch (applyError) {
      setError(applyError instanceof Error ? applyError.message : "Failed to apply segment to final mix.");
      return false;
    } finally {
      setApplyingWorkbench(false);
    }
  }

  async function handleApplyWorkbenchToFinalMixAndNext() {
    const success = await handleApplyWorkbenchToFinalMix();
    if (success) {
      moveToNextWorkbenchSegment();
    }
  }

  async function handleUpdateReviewStatus(
    segmentId: string,
    reviewStatus: "unreviewed" | "approved" | "needs_work",
  ) {
    try {
      const updated = await updateWorkspaceSegmentReviewStatus(jobId, segmentId, reviewStatus, accessToken);
      setWorkbench((current) => (current && current.segment_id === segmentId ? updated : current));
      setDetail((current) =>
        current
          ? {
              ...current,
              segments: current.segments.map((segment) =>
                segment.segment_id === segmentId ? { ...segment, review_status: reviewStatus } : segment,
              ),
            }
          : current,
      );
      return true;
    } catch (statusError) {
      setError(statusError instanceof Error ? statusError.message : "Failed to update review status.");
      return false;
    }
  }

  async function handleUpdateReviewStatusAndNext(
    reviewStatus: "approved" | "needs_work",
  ) {
    if (!workbench) return;
    const success = await handleUpdateReviewStatus(workbench.segment_id, reviewStatus);
    if (success) {
      moveToNextWorkbenchSegment();
    }
  }

  async function reloadDetailAndWorkbench(nextSegmentId?: string) {
    const [nextDetail, nextJobSettings] = await Promise.all([
      getWorkspaceJobDetail(jobId, accessToken),
      getWorkspaceJobSettings(jobId, accessToken),
    ]);
    setDetail(nextDetail);
    setJobSettings(nextJobSettings);
    const resolvedSegmentId = nextSegmentId ?? selectedWorkbenchSegmentId ?? nextDetail.segments[0]?.segment_id ?? null;
    setSelectedWorkbenchSegmentId(resolvedSegmentId);
    if (resolvedSegmentId) {
      const refreshedWorkbench = await getWorkspaceSegmentWorkbench(jobId, resolvedSegmentId, accessToken);
      setWorkbench(refreshedWorkbench);
      setSelectedHistoryEntryId(refreshedWorkbench.history[0]?.entry_id ?? null);
      const midpoint = (refreshedWorkbench.start_seconds + refreshedWorkbench.end_seconds) / 2;
      setSplitBoundaryInput(midpoint.toFixed(3));
    } else {
      setWorkbench(null);
      setSelectedHistoryEntryId(null);
    }
  }

  async function handleSplitSegment() {
    if (!workbench) return;
    setEditingSegments(true);
    setWorkbenchRunMessage(null);
    try {
      const boundary = Number(splitBoundaryInput);
      const response = await splitWorkspaceSegment(jobId, workbench.segment_id, boundary, accessToken);
      setWorkbenchRunMessage(response.message);
      await reloadDetailAndWorkbench(response.primary_segment_id);
      const next = new URLSearchParams(searchParams);
      next.set("segment_id", response.primary_segment_id);
      setSearchParams(next);
    } catch (splitError) {
      setError(splitError instanceof Error ? splitError.message : "Failed to split segment.");
    } finally {
      setEditingSegments(false);
    }
  }

  async function handleMergeSegment(direction: "previous" | "next") {
    if (!workbench) return;
    setEditingSegments(true);
    setWorkbenchRunMessage(null);
    try {
      const response = await mergeWorkspaceSegment(jobId, workbench.segment_id, direction, accessToken);
      setWorkbenchRunMessage(response.message);
      await reloadDetailAndWorkbench(response.primary_segment_id);
      const next = new URLSearchParams(searchParams);
      next.set("segment_id", response.primary_segment_id);
      setSearchParams(next);
    } catch (mergeError) {
      setError(mergeError instanceof Error ? mergeError.message : "Failed to merge segment.");
    } finally {
      setEditingSegments(false);
    }
  }

  function toggleSegmentScope(segmentId: string, mode: "dub" | "keep") {
    setJobSettings((current) => {
      if (!current) return current;
      const dubbed = new Set(current.dubbed_segment_ids);
      const keepOriginal = new Set(current.keep_original_segment_ids);
      if (mode === "dub") {
        if (dubbed.has(segmentId)) {
          dubbed.delete(segmentId);
        } else {
          dubbed.add(segmentId);
          keepOriginal.delete(segmentId);
        }
      } else {
        if (keepOriginal.has(segmentId)) {
          keepOriginal.delete(segmentId);
        } else {
          keepOriginal.add(segmentId);
          dubbed.delete(segmentId);
        }
      }
      return {
        ...current,
        dub_scope_mode: dubbed.size > 0 || keepOriginal.size > 0 ? "selected" : "all",
        dubbed_segment_ids: [...dubbed],
        keep_original_segment_ids: [...keepOriginal],
      };
    });
  }
  const reviewCounts =
    detail?.segments.reduce(
      (counts, segment) => {
        counts[segment.review_status] += 1;
        return counts;
      },
      { unreviewed: 0, approved: 0, needs_work: 0 } as Record<"unreviewed" | "approved" | "needs_work", number>,
    ) ?? null;
  const reviewCompletionPercent = reviewCounts
    ? Math.round((reviewCounts.approved / Math.max(1, reviewCounts.unreviewed + reviewCounts.approved + reviewCounts.needs_work)) * 100)
    : 0;
  const remainingReviewItems = reviewCounts ? reviewCounts.needs_work + reviewCounts.unreviewed : 0;
  const previewReady = job?.preview.status === "READY" && Boolean(job.preview.uri);
  const reviewComplete = remainingReviewItems === 0;
  const paymentReady = previewReady && reviewComplete;
  const paymentSettled = job?.unlock.payment_status === "PAID";
  const fullResultUnlocked = job ? !job.unlock.full_result_locked : false;
  const finalVideoAsset = detail?.assets.find((asset) => asset.kind === "FINAL_VIDEO") ?? null;
  const exportReady = Boolean(finalVideoAsset);
  const checkoutSettlementMode = job ? deriveCheckoutSettlementMode(job.quote.total_charge, job.quote.credits_applied) : "stripe_only";
  const checkoutActionLabel =
    checkoutSettlementMode === "wallet_only"
      ? t("confirmAndUnlock")
      : checkoutSettlementMode === "wallet_plus_stripe"
        ? t("confirmAndPayRemainder")
        : t("payAndUnlock");
  const jobAliasDisplay = job?.job_alias?.trim() ? job.job_alias.trim() : job ? `${t("jobAliasFallbackPrefix")} ${job.job_id.slice(0, 8)}` : "—";
  const createdAtLabel = job ? new Date(job.created_at).toLocaleString() : "—";
  const sourceLanguageLabel = job ? formatLanguageLabel(job.source_language, job.ui_locale, t) : "—";
  const targetLanguageLabel = job ? formatLanguageLabel(job.target_language, job.ui_locale, t) : "—";
  const originalVideoDurationLabel =
    job?.original_video_duration_seconds != null ? formatDuration(job.original_video_duration_seconds) : "—";
  const creditsStatusLabel = job ? deriveCreditsStatusLabel(job, t) : "—";
  const amountDueStatusLabel = job ? deriveAmountDueStatusLabel(job, t) : "—";
  const completionChecklist = [
    {
      key: "preview",
      title: t("checklistPreviewTitle"),
      detail: previewReady ? t("checklistPreviewDone") : t("checklistPreviewPending"),
      state: checklistState(previewReady, !previewReady),
    },
    {
      key: "review",
      title: t("checklistReviewTitle"),
      detail: reviewComplete ? t("checklistReviewDone") : t("checklistReviewPending"),
      state: checklistState(reviewComplete, previewReady && !reviewComplete),
    },
    {
      key: "payment",
      title: t("checklistPaymentTitle"),
      detail: paymentSettled ? t("checklistPaymentDone") : t("checklistPaymentPending"),
      state: checklistState(paymentSettled, previewReady && reviewComplete && !paymentSettled),
    },
    {
      key: "unlock",
      title: t("checklistUnlockTitle"),
      detail: fullResultUnlocked ? t("checklistUnlockDone") : t("checklistUnlockPending"),
      state: checklistState(fullResultUnlocked, paymentSettled && !fullResultUnlocked),
    },
  ] as const;
  const filteredSegments =
    detail?.segments.filter((segment) => scriptReviewFilter === "all" || segment.review_status === scriptReviewFilter) ?? [];
  const reviewResultsDraft = detail ? buildReviewResultsDraft(detail.segments) : null;
  const effectiveReviewResultsDraft = reviewResultsDraft
    ? {
        ...reviewResultsDraft,
        selectedSegmentId: selectedReviewSegmentId ?? reviewResultsDraft.selectedSegmentId,
      }
    : null;
  const selectedReviewSegment =
    detail && effectiveReviewResultsDraft?.selectedSegmentId
      ? detail.segments.find((segment) => segment.segment_id === effectiveReviewResultsDraft.selectedSegmentId) ?? null
      : null;
  const selectedQueueSegmentId = (() => {
    const requestedSegmentId = searchParams.get("segment_id");
    if (requestedSegmentId && filteredSegments.some((segment) => segment.segment_id === requestedSegmentId)) {
      return requestedSegmentId;
    }
    return filteredSegments[0]?.segment_id ?? null;
  })();
  const queueIndex = selectedQueueSegmentId
    ? filteredSegments.findIndex((segment) => segment.segment_id === selectedQueueSegmentId)
    : -1;
  const hasQueuePrevious = queueIndex > 0;
  const hasQueueNext = queueIndex >= 0 && queueIndex < filteredSegments.length - 1;
  const selectedHistoryEntry =
    workbench?.history.find((entry) => entry.entry_id === selectedHistoryEntryId) ?? workbench?.history[0] ?? null;
  const orderedSegments = detail?.segments ?? [];
  const workbenchIndex = workbench ? orderedSegments.findIndex((segment) => segment.segment_id === workbench.segment_id) : -1;
  const hasPreviousSegment = workbenchIndex > 0;
  const hasNextSegment = workbenchIndex >= 0 && workbenchIndex < orderedSegments.length - 1;

  function moveQueueSelection(direction: "previous" | "next") {
    if (!filteredSegments.length) return;
    if (selectedQueueSegmentId === null) {
      selectQueueSegment(filteredSegments[0].segment_id, activeTab === "workbench" ? "workbench" : "script");
      return;
    }
    const currentIndex = filteredSegments.findIndex((segment) => segment.segment_id === selectedQueueSegmentId);
    const nextIndex =
      direction === "previous"
        ? Math.max(0, currentIndex - 1)
        : Math.min(filteredSegments.length - 1, Math.max(0, currentIndex + 1));
    const nextSegmentId = filteredSegments[nextIndex]?.segment_id;
    if (nextSegmentId) {
      selectQueueSegment(nextSegmentId, activeTab === "workbench" ? "workbench" : "script");
    }
  }

  function getRelativeQueueSegmentId(
    currentSegmentId: string | null,
    direction: "previous" | "next",
  ) {
    if (!filteredSegments.length || !currentSegmentId) return null;
    const currentIndex = filteredSegments.findIndex((segment) => segment.segment_id === currentSegmentId);
    if (currentIndex < 0) return null;
    const nextIndex =
      direction === "previous"
        ? Math.max(0, currentIndex - 1)
        : Math.min(filteredSegments.length - 1, currentIndex + 1);
    if (nextIndex === currentIndex) return null;
    return filteredSegments[nextIndex]?.segment_id ?? null;
  }

  function getFirstSegmentIdByReviewStatus(reviewStatus: "needs_work" | "unreviewed") {
    return detail?.segments.find((segment) => segment.review_status === reviewStatus)?.segment_id ?? null;
  }

  function openReviewQueue(reviewStatus: "needs_work" | "unreviewed") {
    const nextSegmentId = getFirstSegmentIdByReviewStatus(reviewStatus);
    if (!nextSegmentId) return;
    setScriptReviewFilter(reviewStatus);
    selectQueueSegment(nextSegmentId, "workbench");
  }

  function resumeReview() {
    if (reviewCounts?.needs_work) {
      openReviewQueue("needs_work");
      return;
    }
    if (reviewCounts?.unreviewed) {
      openReviewQueue("unreviewed");
    }
  }

  function moveToNextWorkbenchSegment() {
    const nextSegmentId = getRelativeQueueSegmentId(workbench?.segment_id ?? selectedQueueSegmentId, "next");
    if (nextSegmentId) {
      selectQueueSegment(nextSegmentId, "workbench");
    }
  }

  function handleSelectReviewSegment(segmentId: string) {
    const segment = detail?.segments.find((item) => item.segment_id === segmentId);
    if (!segment) return;
    setSelectedReviewSegmentId(segmentId);
    setPlaybackRange({
      start: segment.start_seconds,
      end: segment.end_seconds,
    });
  }

  function handleRefineFlaggedSegments() {
    const segmentId = effectiveReviewResultsDraft?.flaggedSegments[0]?.segmentId;
    if (!segmentId) return;
    openWorkbench(segmentId);
  }

  function handleJumpBackToStudioStep(stepId: Exclude<StudioStepId, "review" | "unlock">) {
    setReviewStepOverride(stepId);
    setCheckpointTrail({ step: stepId, status: "reopened" });
  }

  function handleReturnToReviewResults() {
    setReviewStepOverride(null);
    if (workbench?.segment_id) {
      setSelectedReviewSegmentId(workbench.segment_id);
    }
    if (activeTab === "workbench") {
      setTab("overview");
    }
  }

  function handleOpenPaymentFromReview() {
    setReviewStepOverride(null);
    setTab("preview");
  }

  useEffect(() => {
    if ((activeTab !== "script" && activeTab !== "workbench") || !filteredSegments.length) {
      return;
    }
    const requestedSegmentId = searchParams.get("segment_id");
    if (requestedSegmentId && filteredSegments.some((segment) => segment.segment_id === requestedSegmentId)) {
      return;
    }
    selectQueueSegment(filteredSegments[0].segment_id, activeTab === "workbench" ? "workbench" : "script");
  }, [activeTab, filteredSegments, searchParams]);

  useEffect(() => {
    if (activeTab !== "script" && activeTab !== "workbench") {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (isTypingTarget(event.target)) return;
      if (event.key === "j" || event.key === "J" || event.key === "ArrowDown") {
        event.preventDefault();
        moveQueueSelection("next");
        return;
      }
      if (event.key === "k" || event.key === "K" || event.key === "ArrowUp") {
        event.preventDefault();
        moveQueueSelection("previous");
        return;
      }
      if ((event.key === "Enter" || event.key === "o" || event.key === "O") && selectedQueueSegmentId) {
        event.preventDefault();
        openWorkbench(selectedQueueSegmentId);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeTab, selectedQueueSegmentId, filteredSegments, searchParams]);

  useEffect(() => {
    return () => {
      mediaRecorderRef.current?.stop();
      mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    if (
      !selectedReviewSegment
      || (currentStudioStep !== "review" && !(job?.mode === "studio" && activeTab === "preview"))
    ) {
      return;
    }
    setPlaybackRange({
      start: selectedReviewSegment.start_seconds,
      end: selectedReviewSegment.end_seconds,
    });
  }, [
    currentStudioStep,
    selectedReviewSegment?.segment_id,
    selectedReviewSegment?.start_seconds,
    selectedReviewSegment?.end_seconds,
  ]);

  if (error) {
    return <section className="panel"><p className="error-text">{error}</p></section>;
  }
  if (!job) {
    return <section className="panel"><p className="muted">Loading workspace...</p></section>;
  }

  const showStudioShell = job.mode === "studio";
  const automationProgress = !showStudioShell ? automationProgressPercent(job) : null;
  const studioUnlockFocus =
    showStudioShell
    && activeTab === "preview"
    && !reviewStepOverride
    && !checkpointTransition
    && previewReady
    && (paymentReady || fullResultUnlocked);
  const shellStudioStep = studioUnlockFocus ? "unlock" : (currentStudioStep ?? "diarization");
  const studioStepStateOverrides = studioUnlockFocus
    ? {
        review: "complete" as const,
        unlock: fullResultUnlocked
          ? "complete" as const
          : job.unlock.payment_status === "PROCESSING"
            ? "processing" as const
            : "ready" as const,
      }
    : undefined;
  const showTtsPlayer =
    currentStudioStep === "voices"
    || workflowStudioStep === "review"
    || workflowStudioStep === "unlock"
    || activeTab === "preview"
    || activeTab === "workbench"
    || selectedWorkbenchSegmentId !== null;
  const isStudioReviewWorkbench =
    showStudioShell
    && workflowStudioStep === "review"
    && activeTab === "workbench";
  const showWorkbenchTab =
    !showStudioShell
    || workflowStudioStep === "review"
    || workflowStudioStep === "unlock"
    || activeTab === "workbench";
  const selectedStepOneSpeaker =
    stepOneDraft?.speakers.find((speaker) => speaker.speaker_id === selectedStepOneSpeakerId) ?? null;
  const selectedStepOneSegment =
    stepOneDraft?.segments.find((segment) => segment.segment_id === selectedStepOneSegmentId) ?? null;
  const selectedStepFourRow =
    stepFourDraft?.rows.find((row) => row.segmentId === selectedStepFourSegmentId) ?? null;
  const reviewOverrideAction =
    workflowStudioStep === "review" && reviewStepOverride
      ? {
          backLabel: t("reviewResultsReturn"),
          onBack: handleReturnToReviewResults,
        }
      : {};
  const selectedRefinementFlagReasons = workbench
    ? effectiveReviewResultsDraft?.flaggedSegments
        .find((segment) => segment.segmentId === workbench.segment_id)
        ?.reasons.map((reason) =>
          reason === "needs_work" ? t("reviewResultsReasonNeedsWork") : t("reviewResultsReasonMissingTts"),
        ) ?? []
    : [];
  const speakerColorById = new Map(
    (diarizationPreview?.speakers ?? []).map((speaker) => [speaker.speaker_id, speaker.color] as const),
  );
  const stepOneWaveform = showStudioShell && currentStudioStep === "diarization" && stepOneDraft && diarizationPreview
    ? {
        durationSeconds: stepOneDraft.durationSeconds,
        points: diarizationPreview.waveform.points,
        range: playbackRange,
        onRangeChange: handleStepOneRangeChange,
        onBoundaryChange: handleStepOneBoundaryChange,
        speakerLanes: stepOneDraft.speakers.map((speaker) => {
          const ownedSegments = stepOneDraft.segments.filter((segment) => segment.speaker_id === speaker.speaker_id);
          if (ownedSegments.length === 0) {
            return {
              id: speaker.speaker_id,
              left: 0,
              width: 6,
              color: speaker.color,
              label: speaker.label,
            };
          }
          const firstStart = Math.min(...ownedSegments.map((segment) => segment.start_seconds));
          const lastEnd = Math.max(...ownedSegments.map((segment) => segment.end_seconds));
          return {
            id: speaker.speaker_id,
            left: stepOneDraft.durationSeconds > 0 ? (firstStart / stepOneDraft.durationSeconds) * 100 : 0,
            width:
              stepOneDraft.durationSeconds > 0
                ? Math.max(3, ((lastEnd - firstStart) / stepOneDraft.durationSeconds) * 100)
                : 3,
            color: speaker.color,
            label: speaker.label,
          };
        }),
        segmentLanes: stepOneDraft.segments.map((segment) => ({
          id: segment.segment_id,
          left: stepOneDraft.durationSeconds > 0 ? (segment.start_seconds / stepOneDraft.durationSeconds) * 100 : 0,
          width:
            stepOneDraft.durationSeconds > 0
              ? Math.max(3, ((segment.end_seconds - segment.start_seconds) / stepOneDraft.durationSeconds) * 100)
              : 3,
          color: segment.color,
          label: segment.speaker_label,
          selected: segment.segment_id === selectedStepOneSegmentId,
        })),
      }
    : undefined;
  const stepTwoWaveform = showStudioShell && currentStudioStep === "transcription" && stepTwoDraft && diarizationPreview
    ? {
        durationSeconds: diarizationPreview.duration_seconds,
        points: diarizationPreview.waveform.points,
        range: playbackRange,
        onRangeChange: setPlaybackRange,
        speakerLanes: Array.from(
          stepTwoDraft.rows.reduce((accumulator, row) => {
            if (!row.speakerId) return accumulator;
            const current = accumulator.get(row.speakerId);
            if (!current) {
              accumulator.set(row.speakerId, {
                id: row.speakerId,
                left: diarizationPreview.duration_seconds > 0 ? (row.startSeconds / diarizationPreview.duration_seconds) * 100 : 0,
                width:
                  diarizationPreview.duration_seconds > 0
                    ? Math.max(3, ((row.endSeconds - row.startSeconds) / diarizationPreview.duration_seconds) * 100)
                    : 3,
                color: speakerColorById.get(row.speakerId) ?? "#6c8dff",
                label: row.speakerId,
              });
              return accumulator;
            }

            const nextStart = Math.min((current.left / 100) * diarizationPreview.duration_seconds, row.startSeconds);
            const nextEnd = Math.max(
              ((current.left + current.width) / 100) * diarizationPreview.duration_seconds,
              row.endSeconds,
            );
            accumulator.set(row.speakerId, {
              ...current,
              left: diarizationPreview.duration_seconds > 0 ? (nextStart / diarizationPreview.duration_seconds) * 100 : 0,
              width:
                diarizationPreview.duration_seconds > 0
                  ? Math.max(3, ((nextEnd - nextStart) / diarizationPreview.duration_seconds) * 100)
                  : 3,
            });
            return accumulator;
          }, new Map<string, { id: string; left: number; width: number; color: string; label: string }>()),
        ).map(([, lane]) => lane),
        segmentLanes: stepTwoDraft.rows.map((row) => ({
          id: row.segmentId,
          left: diarizationPreview.duration_seconds > 0 ? (row.startSeconds / diarizationPreview.duration_seconds) * 100 : 0,
          width:
            diarizationPreview.duration_seconds > 0
              ? Math.max(3, ((row.endSeconds - row.startSeconds) / diarizationPreview.duration_seconds) * 100)
              : 3,
          color: speakerColorById.get(row.speakerId ?? "") ?? "#6c8dff",
          label: row.segmentId,
          selected: row.segmentId === selectedStepTwoSegmentId,
        })),
      }
    : undefined;
  const stepThreeWaveform = showStudioShell && currentStudioStep === "translation" && stepThreeDraft && diarizationPreview
    ? {
        durationSeconds: diarizationPreview.duration_seconds,
        points: diarizationPreview.waveform.points,
        range: playbackRange,
        onRangeChange: setPlaybackRange,
        speakerLanes: Array.from(
          stepThreeDraft.rows.reduce((accumulator, row) => {
            if (!row.speakerId) return accumulator;
            const current = accumulator.get(row.speakerId);
            if (!current) {
              accumulator.set(row.speakerId, {
                id: row.speakerId,
                left: diarizationPreview.duration_seconds > 0 ? (row.startSeconds / diarizationPreview.duration_seconds) * 100 : 0,
                width:
                  diarizationPreview.duration_seconds > 0
                    ? Math.max(3, ((row.endSeconds - row.startSeconds) / diarizationPreview.duration_seconds) * 100)
                    : 3,
                color: speakerColorById.get(row.speakerId) ?? "#6c8dff",
                label: row.speakerId,
              });
              return accumulator;
            }

            const nextStart = Math.min((current.left / 100) * diarizationPreview.duration_seconds, row.startSeconds);
            const nextEnd = Math.max(
              ((current.left + current.width) / 100) * diarizationPreview.duration_seconds,
              row.endSeconds,
            );
            accumulator.set(row.speakerId, {
              ...current,
              left: diarizationPreview.duration_seconds > 0 ? (nextStart / diarizationPreview.duration_seconds) * 100 : 0,
              width:
                diarizationPreview.duration_seconds > 0
                  ? Math.max(3, ((nextEnd - nextStart) / diarizationPreview.duration_seconds) * 100)
                  : 3,
            });
            return accumulator;
          }, new Map<string, { id: string; left: number; width: number; color: string; label: string }>()),
        ).map(([, lane]) => lane),
        segmentLanes: stepThreeDraft.rows.map((row) => ({
          id: row.segmentId,
          left: diarizationPreview.duration_seconds > 0 ? (row.startSeconds / diarizationPreview.duration_seconds) * 100 : 0,
          width:
            diarizationPreview.duration_seconds > 0
              ? Math.max(3, ((row.endSeconds - row.startSeconds) / diarizationPreview.duration_seconds) * 100)
              : 3,
          color: speakerColorById.get(row.speakerId ?? "") ?? "#6c8dff",
          label: row.segmentId,
          selected: row.segmentId === selectedStepThreeSegmentId,
        })),
      }
    : undefined;
  const stepFourWaveform = showStudioShell && currentStudioStep === "voices" && stepFourDraft && diarizationPreview
    ? {
        durationSeconds: diarizationPreview.duration_seconds,
        points: diarizationPreview.waveform.points,
        range: playbackRange,
        onRangeChange: setPlaybackRange,
        speakerLanes: Array.from(
          stepFourDraft.rows.reduce((accumulator, row) => {
            if (!row.speakerId) return accumulator;
            const current = accumulator.get(row.speakerId);
            if (!current) {
              accumulator.set(row.speakerId, {
                id: row.speakerId,
                left: diarizationPreview.duration_seconds > 0 ? (row.startSeconds / diarizationPreview.duration_seconds) * 100 : 0,
                width:
                  diarizationPreview.duration_seconds > 0
                    ? Math.max(3, ((row.endSeconds - row.startSeconds) / diarizationPreview.duration_seconds) * 100)
                    : 3,
                color: speakerColorById.get(row.speakerId) ?? "#6c8dff",
                label: row.speakerId,
              });
              return accumulator;
            }

            const nextStart = Math.min((current.left / 100) * diarizationPreview.duration_seconds, row.startSeconds);
            const nextEnd = Math.max(
              ((current.left + current.width) / 100) * diarizationPreview.duration_seconds,
              row.endSeconds,
            );
            accumulator.set(row.speakerId, {
              ...current,
              left: diarizationPreview.duration_seconds > 0 ? (nextStart / diarizationPreview.duration_seconds) * 100 : 0,
              width:
                diarizationPreview.duration_seconds > 0
                  ? Math.max(3, ((nextEnd - nextStart) / diarizationPreview.duration_seconds) * 100)
                  : 3,
            });
            return accumulator;
          }, new Map<string, { id: string; left: number; width: number; color: string; label: string }>()),
        ).map(([, lane]) => lane),
        segmentLanes: stepFourDraft.rows.map((row) => ({
          id: row.segmentId,
          left: diarizationPreview.duration_seconds > 0 ? (row.startSeconds / diarizationPreview.duration_seconds) * 100 : 0,
          width:
            diarizationPreview.duration_seconds > 0
              ? Math.max(3, ((row.endSeconds - row.startSeconds) / diarizationPreview.duration_seconds) * 100)
              : 3,
          color: speakerColorById.get(row.speakerId ?? "") ?? "#6c8dff",
          label: row.segmentId,
          selected: row.segmentId === selectedStepFourSegmentId,
        })),
      }
    : undefined;
  const reviewWaveform =
    showStudioShell
    && (currentStudioStep === "review" || shellStudioStep === "unlock")
    && effectiveReviewResultsDraft
    && diarizationPreview
    && detail
      ? {
          durationSeconds: diarizationPreview.duration_seconds,
          points: diarizationPreview.waveform.points,
          range: playbackRange,
          onRangeChange: setPlaybackRange,
          speakerLanes: Array.from(
            detail.segments.reduce((accumulator, segment) => {
              if (!segment.speaker_id) return accumulator;
              const current = accumulator.get(segment.speaker_id);
              const speakerLabel =
                diarizationPreview.speakers.find((speaker) => speaker.speaker_id === segment.speaker_id)?.label
                ?? segment.speaker_id;
              if (!current) {
                accumulator.set(segment.speaker_id, {
                  id: segment.speaker_id,
                  left: diarizationPreview.duration_seconds > 0 ? (segment.start_seconds / diarizationPreview.duration_seconds) * 100 : 0,
                  width:
                    diarizationPreview.duration_seconds > 0
                      ? Math.max(3, ((segment.end_seconds - segment.start_seconds) / diarizationPreview.duration_seconds) * 100)
                      : 3,
                  color: speakerColorById.get(segment.speaker_id) ?? "#6c8dff",
                  label: speakerLabel,
                });
                return accumulator;
              }

              const nextStart = Math.min((current.left / 100) * diarizationPreview.duration_seconds, segment.start_seconds);
              const nextEnd = Math.max(
                ((current.left + current.width) / 100) * diarizationPreview.duration_seconds,
                segment.end_seconds,
              );
              accumulator.set(segment.speaker_id, {
                ...current,
                left: diarizationPreview.duration_seconds > 0 ? (nextStart / diarizationPreview.duration_seconds) * 100 : 0,
                width:
                  diarizationPreview.duration_seconds > 0
                    ? Math.max(3, ((nextEnd - nextStart) / diarizationPreview.duration_seconds) * 100)
                    : 3,
              });
              return accumulator;
            }, new Map<string, { id: string; left: number; width: number; color: string; label: string }>()),
          ).map(([, lane]) => lane),
          segmentLanes: detail.segments.map((segment) => ({
            id: segment.segment_id,
            left: diarizationPreview.duration_seconds > 0 ? (segment.start_seconds / diarizationPreview.duration_seconds) * 100 : 0,
            width:
              diarizationPreview.duration_seconds > 0
                ? Math.max(3, ((segment.end_seconds - segment.start_seconds) / diarizationPreview.duration_seconds) * 100)
                : 3,
            color: speakerColorById.get(segment.speaker_id ?? "") ?? "#6c8dff",
            label: segment.segment_id,
            selected: segment.segment_id === effectiveReviewResultsDraft.selectedSegmentId,
          })),
        }
      : undefined;
  const studioWaveform = stepOneWaveform ?? stepTwoWaveform ?? stepThreeWaveform ?? stepFourWaveform ?? reviewWaveform;

  const stepFourSpeakerOptions: StepFourSpeakerOption[] = (detail?.speakers ?? []).map((speaker) => {
    const currentVoiceProfile = speaker.voice_profile ?? null;
    const recommendedVoiceProfile = speaker.recommended_voice_profile ?? null;
    const voiceAssignment = speaker.voice_assignment ?? null;
    const ownedRows = (stepFourDraft?.rows ?? []).filter((row) => row.speakerId === speaker.speaker_id);
    const totalDurationSeconds = ownedRows.reduce((sum, row) => sum + (row.endSeconds - row.startSeconds), 0);

    return {
      speakerId: speaker.speaker_id,
      label: speaker.label,
      color: speakerColorById.get(speaker.speaker_id) ?? "#6c8dff",
      segmentCount: ownedRows.length,
      totalDurationLabel: formatDuration(totalDurationSeconds),
      currentVoiceId: String(currentVoiceProfile?.voice_id ?? "—"),
      currentVoiceSource: currentVoiceSourceLabel(currentVoiceProfile, job.is_anonymous, t),
      currentVoiceRetention: currentVoiceRetentionLabel(currentVoiceProfile, job.is_anonymous, t),
      currentVoiceNote: currentVoiceRetentionNote(currentVoiceProfile, job.is_anonymous, t) || null,
      recommendedVoiceId: recommendedVoiceProfile ? String(recommendedVoiceProfile.voice_id ?? "—") : null,
      recommendedVoiceSource: recommendedVoiceProfile
        ? currentVoiceSourceLabel(recommendedVoiceProfile, job.is_anonymous, t)
        : null,
      recommendationSource: voiceAssignment ? recommendationStrategyLabel(voiceAssignment, t) : null,
      recommendationReason: recommendationReasonText(voiceAssignment) || null,
      isUsingRecommended: sameVoiceProfile(currentVoiceProfile, recommendedVoiceProfile),
    };
  });

  const stepFourSelectedSpeakerBase =
    stepFourSpeakerOptions.find((speaker) => speaker.speakerId === selectedStepFourSpeakerId) ?? null;
  const stepFourSelectedSpeaker: StepFourSelectedSpeakerCard | null = stepFourSelectedSpeakerBase
    ? (() => {
        const sourceFilter = speakerVoiceSourceFilters[stepFourSelectedSpeakerBase.speakerId] ?? "all";
        const languageFilter = speakerVoiceLanguageFilters[stepFourSelectedSpeakerBase.speakerId] ?? "all";
        const availableVoiceLanguages = Array.from(
          new Set(
            savedVoices
              .map((voice) => (voice.preferred_language ?? "").trim())
              .filter((value) => value.length > 0),
          ),
        ).sort();
        const filteredSavedVoices: StepFourSavedVoiceOption[] = savedVoices
          .filter((voice) => sourceFilter === "all" || voice.source_type === sourceFilter)
          .filter(
            (voice) =>
              languageFilter === "all"
              || (voice.preferred_language ?? "").trim().toLowerCase() === languageFilter.toLowerCase(),
          )
          .sort((left, right) => {
            const leftLanguageMatch =
              (left.preferred_language ?? "").trim().toLowerCase() === job.target_language.toLowerCase() ? 1 : 0;
            const rightLanguageMatch =
              (right.preferred_language ?? "").trim().toLowerCase() === job.target_language.toLowerCase() ? 1 : 0;
            if (leftLanguageMatch !== rightLanguageMatch) return rightLanguageMatch - leftLanguageMatch;
            const leftSpeakerMatch = left.source_speaker_id === stepFourSelectedSpeakerBase.speakerId ? 1 : 0;
            const rightSpeakerMatch = right.source_speaker_id === stepFourSelectedSpeakerBase.speakerId ? 1 : 0;
            if (leftSpeakerMatch !== rightSpeakerMatch) return rightSpeakerMatch - leftSpeakerMatch;
            return left.label.localeCompare(right.label);
          })
          .map((voice) => ({
            savedVoiceId: voice.saved_voice_id,
            label: voice.label,
            sourceLabel: savedVoiceSourceLabel(voice.source_type, t),
            preferredLanguage: voice.preferred_language,
            tags: voice.tags,
            previewText: voice.preview_text,
            referenceAudioUri: voice.reference_audio_uri,
            isSelected: speakerVoiceSelections[stepFourSelectedSpeakerBase.speakerId] === voice.saved_voice_id,
            isBestMatch:
              (voice.preferred_language ?? "").trim().toLowerCase() === job.target_language.toLowerCase()
              || voice.source_speaker_id === stepFourSelectedSpeakerBase.speakerId,
          }));

        return {
          ...stepFourSelectedSpeakerBase,
          uploadLabel: speakerUploadLabels[stepFourSelectedSpeakerBase.speakerId] ?? stepFourSelectedSpeakerBase.label,
          uploadPreviewText: speakerUploadPreviewTexts[stepFourSelectedSpeakerBase.speakerId] ?? "",
          uploadFileName: speakerUploadFiles[stepFourSelectedSpeakerBase.speakerId]?.name ?? null,
          isRecording: recordingSpeakerId === stepFourSelectedSpeakerBase.speakerId,
          canResetRecommended: Boolean(
            stepFourSelectedSpeakerBase.recommendedVoiceId && !stepFourSelectedSpeakerBase.isUsingRecommended,
          ),
          canSaveToAccount: Boolean(job.account_key),
          selectedSavedVoiceId: speakerVoiceSelections[stepFourSelectedSpeakerBase.speakerId] ?? "",
          sourceFilter,
          languageFilter,
          availableVoiceLanguages,
          filteredSavedVoices,
        };
      })()
    : null;

  const workspaceTabs = (
    <div className="workspace-tabs">
      <button className={`tab ${activeTab === "overview" ? "active" : ""}`} onClick={() => setTab("overview")}>{t("workspaceOverview")}</button>
      {showStudioShell ? (
        <>
          <button className={`tab ${activeTab === "speakers" ? "active" : ""}`} onClick={() => setTab("speakers")}>{t("workspaceSpeakers")}</button>
          <button className={`tab ${activeTab === "script" ? "active" : ""}`} onClick={() => setTab("script")}>{t("workspaceScript")}</button>
          {showWorkbenchTab ? (
            <button className={`tab ${activeTab === "workbench" ? "active" : ""}`} onClick={() => setTab("workbench")}>{t("workspaceWorkbench")}</button>
          ) : null}
        </>
      ) : null}
      <button className={`tab ${activeTab === "preview" ? "active" : ""}`} onClick={() => setTab("preview")}>{t("workspacePreview")}</button>
    </div>
  );
  const automationIsProcessing = !showStudioShell
    && (String(job.progress.current_status ?? "").toUpperCase() === "PROCESSING" || job.status === "PROCESSING");
  const automationProgressPanel = !showStudioShell ? (
    <div className="automation-progress-panel">
      <div className="summary-row">
        <span>{t("pipelineProgressLabel")}</span>
        <strong>{automationProgress}%</strong>
      </div>
      <div className={`automation-progress-track${automationIsProcessing ? " processing" : ""}`}>
        <progress
          className={`automation-progress-bar${automationIsProcessing ? " processing" : ""}`}
          aria-label={t("pipelineProgressLabel")}
          max={100}
          value={automationProgress ?? 0}
        />
      </div>
      <div className="automation-progress-meta">
        <p className="muted">{job.progress.current_action ?? t("automationProgressWaiting")}</p>
        {automationIsProcessing ? (
          <span className="automation-live-pill">{t("automationProgressActive")}</span>
        ) : null}
      </div>
    </div>
  ) : null;

  const workspaceBody = (
    <section className="workspace-shell stack">
      {showStudioShell ? (
        <div className="workspace-hero panel">
          <div className="workspace-header">
            <div className="workspace-title-group">
              <p className="eyebrow">{t("workspaceTitle")}</p>
              <h1>{t("workspaceStudioHeading")}</h1>
              <p className="muted">
                {job.job_id} · {formatDisplayToken(job.mode)} · {formatDisplayToken(job.status)}
              </p>
            </div>
            <div className="workspace-meta-grid">
              <div className="status-card">
                <span className="muted">{t("reviewCompletion")}</span>
                <strong>{reviewCompletionPercent}%</strong>
              </div>
              <div className="status-card">
                <span className="muted">{t("previewReadyShort")}</span>
                <strong>{previewReady ? t("stateReady") : t("stateWaiting")}</strong>
              </div>
              <div className="status-card">
                <span className="muted">{t("quoteAmountDue")}</span>
                <strong>{formatMoney(job.quote.amount_due, job.quote.currency, job.ui_locale)}</strong>
              </div>
            </div>
          </div>
          {workspaceTabs}
        </div>
      ) : (
        <div className="panel">
          <div className="workspace-header">
            <div>
              <p className="eyebrow">{t("workspaceTitle")}</p>
              <h1>{job.job_id}</h1>
            </div>
            {workspaceTabs}
          </div>
          {automationProgressPanel}
        </div>
      )}

      <div className={`workspace-grid${showStudioShell ? " workspace-grid--studio" : ""}`}>
        <div className={`panel stack${showStudioShell ? " workspace-main-panel" : ""}`}>
          {activeTab === "overview" ? (
            showStudioShell ? (
              currentStudioStep === "diarization" && stepOneDraft ? (
                <StepOneReviewPanel
                  draft={stepOneDraft}
                  selectedSpeakerId={selectedStepOneSpeakerId}
                  selectedSegmentId={selectedStepOneSegmentId}
                  onSelectSpeaker={setSelectedStepOneSpeakerId}
                  onSelectSegment={(segmentId) => {
                    setSelectedStepOneSegmentId(segmentId);
                    const segment = stepOneDraft.segments.find((item) => item.segment_id === segmentId);
                    if (segment) {
                      setPlaybackRange({
                        start: segment.start_seconds,
                        end: segment.end_seconds,
                      });
                    }
                  }}
                  onAddSpeaker={handleAddStepOneSpeaker}
                  onDeleteSpeaker={handleDeleteStepOneSpeaker}
                  onMergeSpeakerPrevious={handleMergeStepOneSpeakerPrevious}
                  onMergeSpeakerNext={handleMergeStepOneSpeaker}
                  onMoveSegmentBoundary={handleStepOneBoundaryNudge}
                  onReassignSegmentSpeaker={handleReassignStepOneSegmentSpeaker}
                  onExpectedSpeakerCountChange={(value) =>
                    updateStepOneDraft((current) => ({ ...current, expectedSpeakerCount: value, isDirty: true }))
                  }
                  onNotesChange={(value) =>
                    updateStepOneDraft((current) => ({ ...current, notes: value, isDirty: true }))
                  }
                />
              ) : currentStudioStep === "transcription" && stepTwoDraft ? (
                <StepTwoTranscriptPanel
                  rows={stepTwoDraft.rows}
                  selectedSegmentId={selectedStepTwoSegmentId}
                  editorText={stepTwoDraft.editorText}
                  onSelectSegment={handleSelectStepTwoSegment}
                  onEditorTextChange={handleStepTwoEditorChange}
                />
              ) : currentStudioStep === "translation" && stepThreeDraft ? (
                <StepThreeTranslationPanel
                  rows={stepThreeDraft.rows}
                  selectedSegmentId={selectedStepThreeSegmentId}
                  editorText={stepThreeDraft.editorText}
                  onSelectSegment={handleSelectStepThreeSegment}
                  onEditorTextChange={handleStepThreeEditorChange}
                />
              ) : currentStudioStep === "voices" && stepFourDraft ? (
                <StepFourVoicePanel
                  speakers={stepFourSpeakerOptions}
                  selectedSpeakerId={selectedStepFourSpeakerId}
                  selectedSpeaker={stepFourSelectedSpeaker}
                  onSelectSpeaker={setSelectedStepFourSpeakerId}
                  onUseSourceSpeaker={(speakerId) => {
                    void handleApplySourceVoice(speakerId);
                  }}
                  onResetRecommendedVoice={(speakerId) => {
                    void handleResetRecommendedVoice(speakerId);
                  }}
                  onSaveSpeakerVoice={(speakerId) => {
                    const speaker = stepFourSpeakerOptions.find((item) => item.speakerId === speakerId);
                    void handleSaveSpeakerVoice(speakerId, speaker?.label ?? speakerId);
                  }}
                  onSavedVoiceSelect={(speakerId, savedVoiceId) => {
                    setSelectedStepFourSpeakerId(speakerId);
                    setSpeakerVoiceSelections((current) => ({ ...current, [speakerId]: savedVoiceId }));
                  }}
                  onSavedVoiceSourceFilterChange={(speakerId, value) => {
                    setSpeakerVoiceSourceFilters((current) => ({ ...current, [speakerId]: value }));
                  }}
                  onSavedVoiceLanguageFilterChange={(speakerId, value) => {
                    setSpeakerVoiceLanguageFilters((current) => ({ ...current, [speakerId]: value }));
                  }}
                  onApplySavedVoice={(speakerId) => {
                    void handleApplySavedVoice(speakerId);
                  }}
                  onUploadLabelChange={(speakerId, value) => {
                    setSpeakerUploadLabels((current) => ({ ...current, [speakerId]: value }));
                  }}
                  onUploadPreviewTextChange={(speakerId, value) => {
                    setSpeakerUploadPreviewTexts((current) => ({ ...current, [speakerId]: value }));
                  }}
                  onUploadFileChange={(speakerId, file) => {
                    setSpeakerUploadFiles((current) => ({ ...current, [speakerId]: file }));
                  }}
                  onUploadAndApplySample={(speakerId) => {
                    const speaker = stepFourSpeakerOptions.find((item) => item.speakerId === speakerId);
                    void handleUploadAndApplySample(speakerId, speaker?.label ?? speakerId);
                  }}
                  onStartRecording={(speakerId) => {
                    void handleStartSpeakerRecording(speakerId);
                  }}
                  onStopRecording={() => {
                    handleStopSpeakerRecording();
                  }}
                  onClearRecording={(speakerId) => {
                    clearSpeakerUploadState(speakerId);
                  }}
                  rows={stepFourDraft.rows}
                  selectedSegmentId={selectedStepFourSegmentId}
                  emotionHint={stepFourDraft.emotionHint}
                  toneHint={stepFourDraft.toneHint}
                  onSelectSegment={handleSelectStepFourSegment}
                  onEmotionHintChange={handleStepFourEmotionChange}
                  onToneHintChange={handleStepFourToneChange}
                />
              ) : workflowStudioStep === "review" && effectiveReviewResultsDraft ? (
                <ReviewResultsPanel
                  draft={effectiveReviewResultsDraft}
                  previewReady={previewReady}
                  previewUri={job.preview.uri}
                  previewWatermarked={job.preview.is_watermarked}
                  paymentReady={paymentReady}
                  flaggedCheckpointTrail={
                    checkpointTrail
                      ? {
                          label: studioCheckpointLabel(checkpointTrail.step, t),
                          status: checkpointTrail.status,
                        }
                      : null
                  }
                  onSelectSegment={handleSelectReviewSegment}
                  onRefineSegment={openWorkbench}
                  onRefineFlaggedSegments={handleRefineFlaggedSegments}
                  onJumpToStep={handleJumpBackToStudioStep}
                  onOpenPayment={handleOpenPaymentFromReview}
                />
              ) : (
              <>
                <div className="section-heading">
                  <div>
                    <h2>{t("workspaceOverview")}</h2>
                    <p className="muted">{t("workspaceOverviewBody")}</p>
                  </div>
                </div>
                <div className="status-grid status-grid--four">
                  <div className="status-card">
                    <span className="muted">{t("jobStatusLabel")}</span>
                    <strong>{formatDisplayToken(job.status)}</strong>
                  </div>
                  <div className="status-card">
                    <span className="muted">{t("workspaceCurrentAction")}</span>
                    <strong>{formatDisplayToken(job.progress.current_action ?? "waiting")}</strong>
                  </div>
                  <div className="status-card">
                    <span className="muted">{t("segmentCount")}</span>
                    <strong>{job.segment_count}</strong>
                  </div>
                  <div className="status-card">
                    <span className="muted">{t("estimatedDubbedDuration")}</span>
                    <strong>{formatDuration(job.estimated_dubbed_duration_seconds)}</strong>
                  </div>
                </div>
                <div className="overview-grid">
                  <div className="stack">
                    <div className="section-heading">
                      <div>
                        <h3>{t("workspaceQuote")}</h3>
                        <p className="muted">{t("workspaceQuoteBody")}</p>
                      </div>
                    </div>
                    <div className="summary-table">
                      <div className="summary-row">
                        <span>{t("quoteStageLabel")}</span>
                        <strong>{job.quote.pricing_stage === "refined" ? t("quoteStageRefined") : t("quoteStageEstimated")}</strong>
                      </div>
                      <div className="summary-row">
                        <span>{t("quoteDubbedDuration")}</span>
                        <strong>{formatDuration(job.quote.dubbed_duration_seconds)}</strong>
                      </div>
                      <div className="summary-row">
                        <span>{t("quoteDubbingCharge")}</span>
                        <strong>{formatMoney(job.quote.dubbing_charge, job.quote.currency, job.ui_locale)}</strong>
                      </div>
                      <div className="summary-row">
                        <span>{t("quoteCloningCharge")}</span>
                        <strong>{formatMoney(job.quote.cloning_charge, job.quote.currency, job.ui_locale)}</strong>
                      </div>
                      <div className="summary-row">
                        <span>{t("quoteCreditsApplied")}</span>
                        <strong>{formatMoney(job.quote.credits_applied, job.quote.currency, job.ui_locale)}</strong>
                      </div>
                      <div className="summary-row">
                        <span>{t("quoteAmountDue")}</span>
                        <strong>{formatMoney(job.quote.amount_due, job.quote.currency, job.ui_locale)}</strong>
                      </div>
                    </div>
                  </div>
                  {reviewCounts ? (
                    <div className="stack">
                      <div className="section-heading">
                        <div>
                          <h3>{t("reviewSummary")}</h3>
                          <p className="muted">{t("workspaceReviewBody")}</p>
                        </div>
                      </div>
                      <div className="status-grid">
                        <div className="status-card">
                          <span className="muted">{t("reviewCompletion")}</span>
                          <strong>{reviewCompletionPercent}%</strong>
                        </div>
                        <div className="status-card">
                          <span className="muted">{t("remainingReviewItems")}</span>
                          <strong>{reviewCounts.needs_work + reviewCounts.unreviewed}</strong>
                        </div>
                        <div className="status-card">
                          <span className="muted">{t("reviewNeedsWorkBadge")}</span>
                          <strong>{reviewCounts.needs_work}</strong>
                        </div>
                        <div className="status-card">
                          <span className="muted">{t("reviewUnreviewed")}</span>
                          <strong>{reviewCounts.unreviewed}</strong>
                        </div>
                      </div>
                      <div className="button-row wrap">
                        <button
                          className="button secondary"
                          onClick={resumeReview}
                          disabled={reviewCounts.needs_work + reviewCounts.unreviewed === 0}
                        >
                          {t("resumeReview")}
                        </button>
                        <button
                          className="button secondary"
                          onClick={() => openReviewQueue("needs_work")}
                          disabled={reviewCounts.needs_work === 0}
                        >
                          {t("openNextNeedsWork")}
                        </button>
                        <button
                          className="button secondary"
                          onClick={() => openReviewQueue("unreviewed")}
                          disabled={reviewCounts.unreviewed === 0}
                        >
                          {t("openNextUnreviewed")}
                        </button>
                      </div>
                    </div>
                  ) : null}
                </div>
                <div className="checklist-panel">
                  <strong>{t("completionChecklist")}</strong>
                  <div className="checklist-list">
                    {completionChecklist.map((item) => (
                      <div className={`checklist-item ${item.state}`} key={item.key}>
                        <span className="checklist-icon" aria-hidden="true">
                          {item.state === "complete" ? "✓" : item.state === "current" ? "•" : "○"}
                        </span>
                        <div className="checklist-copy">
                          <strong>{item.title}</strong>
                          <p className="muted">{item.detail}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </>
              )
            ) : (
              <>
                <h2>{t("workspaceOverview")}</h2>
                <div className="summary-row">
                  <span>Status</span>
                  <strong>{job.status}</strong>
                </div>
                <div className="summary-row">
                  <span>Current action</span>
                  <strong>{job.progress.current_action ?? "Waiting"}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("segmentCount")}</span>
                  <strong>{job.segment_count}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("estimatedDubbedDuration")}</span>
                  <strong>{formatDuration(job.estimated_dubbed_duration_seconds)}</strong>
                </div>
                <h3>{t("workspaceQuote")}</h3>
                <div className="summary-row">
                  <span>{t("quoteStageLabel")}</span>
                  <strong>{job.quote.pricing_stage === "refined" ? t("quoteStageRefined") : t("quoteStageEstimated")}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("quoteDubbedDuration")}</span>
                  <strong>{formatDuration(job.quote.dubbed_duration_seconds)}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("quoteAvailableCredits")}</span>
                  <strong>{formatMoney(job.quote.available_credits, job.quote.currency, job.ui_locale)}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("quoteDubbingCharge")}</span>
                  <strong>{formatMoney(job.quote.dubbing_charge, job.quote.currency, job.ui_locale)}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("quoteCreditsApplied")}</span>
                  <strong>{formatMoney(job.quote.credits_applied, job.quote.currency, job.ui_locale)}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("quoteCloningCharge")}</span>
                  <strong>{formatMoney(job.quote.cloning_charge, job.quote.currency, job.ui_locale)}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("quoteTotalCharge")}</span>
                  <strong>{formatMoney(job.quote.total_charge, job.quote.currency, job.ui_locale)}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("quoteAvailableCredits")}</span>
                  <strong>{formatMoney(job.quote.available_credits, job.quote.currency, job.ui_locale)}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("quoteCreditsApplied")}</span>
                  <strong>{formatMoney(job.quote.credits_applied, job.quote.currency, job.ui_locale)}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("quoteAmountDue")}</span>
                  <strong>{formatMoney(job.quote.amount_due, job.quote.currency, job.ui_locale)}</strong>
                </div>
                {showStudioShell && reviewCounts ? (
                  <>
                    <h3>{t("reviewSummary")}</h3>
                    <div className="summary-row">
                      <span>{t("reviewCompletion")}</span>
                      <strong>{reviewCompletionPercent}%</strong>
                    </div>
                    <div className="summary-row">
                      <span>{t("remainingReviewItems")}</span>
                      <strong>{reviewCounts.needs_work + reviewCounts.unreviewed}</strong>
                    </div>
                    <div className="summary-row">
                      <span>{t("reviewNeedsWorkBadge")}</span>
                      <strong>{reviewCounts.needs_work}</strong>
                    </div>
                    <div className="summary-row">
                      <span>{t("reviewUnreviewed")}</span>
                      <strong>{reviewCounts.unreviewed}</strong>
                    </div>
                    <div className="button-row wrap">
                      <button
                        className="button secondary"
                        onClick={resumeReview}
                        disabled={reviewCounts.needs_work + reviewCounts.unreviewed === 0}
                      >
                        {t("resumeReview")}
                      </button>
                      <button
                        className="button secondary"
                        onClick={() => openReviewQueue("needs_work")}
                        disabled={reviewCounts.needs_work === 0}
                      >
                        {t("openNextNeedsWork")}
                      </button>
                      <button
                        className="button secondary"
                        onClick={() => openReviewQueue("unreviewed")}
                        disabled={reviewCounts.unreviewed === 0}
                      >
                        {t("openNextUnreviewed")}
                      </button>
                    </div>
                  </>
                ) : null}
              </>
            )
          ) : null}

          {activeTab === "speakers" ? (
            <>
              <h2>{t("speakersTitle")}</h2>
              <div className="summary-row">
                <span>{t("expectedSpeakers")}</span>
                <input
                  className="inline-input"
                  type="number"
                  value={diarizationReview?.expected_speaker_count ?? ""}
                  onChange={(event) =>
                    setDiarizationReview((current) =>
                      current
                        ? {
                            ...current,
                            expected_speaker_count: event.target.value ? Number(event.target.value) : null,
                          }
                        : current,
                    )
                  }
                />
              </div>
              <label className="stack">
                <span>{t("reviewNotes")}</span>
                <textarea
                  value={diarizationReview?.notes ?? ""}
                  onChange={(event) =>
                    setDiarizationReview((current) => (current ? { ...current, notes: event.target.value } : current))
                  }
                />
              </label>
              <div className="button-row">
                <button className="button primary" onClick={handleSaveReview} disabled={savingReview || !diarizationReview}>
                  {savingReview ? "Saving..." : t("saveReview")}
                </button>
                {reviewSavedMessage ? <span className="success-text">{reviewSavedMessage}</span> : null}
              </div>
              {diarizationPreview ? (
                <>
                  <h3>{t("speakerTimeline")}</h3>
                  <div className="waveform-strip">
                    {diarizationPreview.waveform.points.slice(0, 120).map((point, index) => (
                      <span key={index} className="wave-bar" style={{ height: `${Math.max(8, point * 100)}%` }} />
                    ))}
                    <div className="timeline-overlays">
                      {diarizationPreview.segments.map((segment) => {
                        const left = diarizationPreview.duration_seconds > 0
                          ? `${(segment.start_seconds / diarizationPreview.duration_seconds) * 100}%`
                          : "0%";
                        const width = diarizationPreview.duration_seconds > 0
                          ? `${Math.max(2, ((segment.end_seconds - segment.start_seconds) / diarizationPreview.duration_seconds) * 100)}%`
                          : "2%";
                        return (
                          <div
                            key={segment.segment_id}
                            className="timeline-segment"
                            style={{ left, width, background: segment.color }}
                            title={`${segment.speaker_label}: ${segment.start_seconds.toFixed(2)} - ${segment.end_seconds.toFixed(2)}`}
                          />
                        );
                      })}
                    </div>
                  </div>
                  <div className="speaker-card-list">
                    {diarizationPreview.speakers.map((speaker) => {
                      const detailSpeaker = detail?.speakers.find((item) => item.speaker_id === speaker.speaker_id);
                      const currentVoiceProfile = detailSpeaker?.voice_profile ?? null;
                      const recommendedVoiceProfile = detailSpeaker?.recommended_voice_profile ?? null;
                      const voiceAssignment = detailSpeaker?.voice_assignment ?? null;
                      const isUsingRecommendedVoice = sameVoiceProfile(currentVoiceProfile, recommendedVoiceProfile);
                      const currentVoiceId = String(currentVoiceProfile?.voice_id ?? "—");
                      const currentVoiceRetention = currentVoiceRetentionLabel(currentVoiceProfile, job.is_anonymous, t);
                      const currentVoiceNote = currentVoiceRetentionNote(currentVoiceProfile, job.is_anonymous, t);
                      const currentVoiceSource = currentVoiceSourceLabel(currentVoiceProfile, job.is_anonymous, t);
                      const recommendedVoiceSource = currentVoiceSourceLabel(recommendedVoiceProfile, job.is_anonymous, t);
                      const recommendationReason = recommendationReasonText(voiceAssignment);
                      const uploadFile = speakerUploadFiles[speaker.speaker_id] ?? null;
                      const uploadLabel = speakerUploadLabels[speaker.speaker_id] ?? speaker.label;
                      const uploadPreviewText = speakerUploadPreviewTexts[speaker.speaker_id] ?? "";
                      const isRecording = recordingSpeakerId === speaker.speaker_id;
                      const voiceSourceFilter = speakerVoiceSourceFilters[speaker.speaker_id] ?? "all";
                      const voiceLanguageFilter = speakerVoiceLanguageFilters[speaker.speaker_id] ?? "all";
                      const availableVoiceLanguages = Array.from(
                        new Set(
                          savedVoices
                            .map((voice) => (voice.preferred_language ?? "").trim())
                            .filter((value) => value.length > 0),
                        ),
                      ).sort();
                      const filteredSavedVoices = savedVoices
                        .filter((voice) => voiceSourceFilter === "all" || voice.source_type === voiceSourceFilter)
                        .filter(
                          (voice) =>
                            voiceLanguageFilter === "all"
                            || (voice.preferred_language ?? "").trim().toLowerCase() === voiceLanguageFilter.toLowerCase(),
                        )
                        .sort((left, right) => {
                          const leftLanguageMatch =
                            (left.preferred_language ?? "").trim().toLowerCase() === job.target_language.toLowerCase() ? 1 : 0;
                          const rightLanguageMatch =
                            (right.preferred_language ?? "").trim().toLowerCase() === job.target_language.toLowerCase() ? 1 : 0;
                          if (leftLanguageMatch !== rightLanguageMatch) return rightLanguageMatch - leftLanguageMatch;
                          const leftSpeakerMatch = left.source_speaker_id === speaker.speaker_id ? 1 : 0;
                          const rightSpeakerMatch = right.source_speaker_id === speaker.speaker_id ? 1 : 0;
                          if (leftSpeakerMatch !== rightSpeakerMatch) return rightSpeakerMatch - leftSpeakerMatch;
                          return left.label.localeCompare(right.label);
                        });
                      const selectedSavedVoice = savedVoices.find(
                        (voice) => voice.saved_voice_id === (speakerVoiceSelections[speaker.speaker_id] ?? ""),
                      );
                      return (
                      <article key={speaker.speaker_id} className="speaker-card">
                        <div className="speaker-color" style={{ background: speaker.color }} />
                        <div className="stack">
                          <div className="speaker-header-row">
                            <div className="stack compact">
                              <strong>{speaker.label}</strong>
                              <p className="muted">
                                {speaker.segment_count} segments · {formatDuration(speaker.total_duration_seconds)}
                              </p>
                              <p className="muted">Voice: {currentVoiceId}</p>
                            </div>
                            <div className="badge-row">
                              <span className="review-badge approved">
                                {isUsingRecommendedVoice ? t("currentVoiceRecommended") : t("recommendedVoice")}
                              </span>
                              <span className="review-badge unreviewed">{currentVoiceRetention}</span>
                              <span className="review-badge approved">{currentVoiceSource}</span>
                            </div>
                          </div>
                          {currentVoiceNote ? <p className="muted">{currentVoiceNote}</p> : null}
                          {recommendedVoiceProfile ? (
                            <div className="speaker-library-panel stack">
                              <div className="summary-row">
                                <span>{t("recommendedVoice")}</span>
                                <span>
                                  {String(recommendedVoiceProfile.voice_id ?? "—")} · {recommendedVoiceSource}
                                </span>
                              </div>
                              <div className="summary-row">
                                <span>{t("recommendationSource")}</span>
                                <span>{recommendationStrategyLabel(voiceAssignment, t)}</span>
                              </div>
                              {recommendationReason ? (
                                <div className="summary-row">
                                  <span>{t("recommendationReason")}</span>
                                  <span>{recommendationReason}</span>
                                </div>
                              ) : null}
                              {!isUsingRecommendedVoice ? (
                                <p className="muted">{t("currentVoiceOverride")}</p>
                              ) : null}
                            </div>
                          ) : null}
                          <div className="speaker-source-panel stack">
                            <strong>{t("voiceSourceChooser")}</strong>
                            <div className="button-row wrap">
                              <button
                                className="button secondary"
                                onClick={() => void handleApplySourceVoice(speaker.speaker_id)}
                                >
                                  {t("useSourceSpeaker")}
                                </button>
                              {recommendedVoiceProfile && !isUsingRecommendedVoice ? (
                                <button
                                  className="button secondary"
                                  onClick={() => void handleResetRecommendedVoice(speaker.speaker_id)}
                                >
                                  {t("resetRecommendedVoice")}
                                </button>
                              ) : null}
                              {job.account_key ? (
                                <button
                                  className="button secondary"
                                  onClick={() => void handleSaveSpeakerVoice(speaker.speaker_id, speaker.label)}
                                >
                                  {t("saveSpeakerVoice")}
                                </button>
                              ) : null}
                            </div>
                            <p className="muted">{t("voiceSourceUploadHint")}</p>
                            <p className="muted">
                              {job.is_anonymous ? t("voiceSourceRetentionHintAnonymous") : t("voiceSourceRetentionHintAccount")}
                            </p>
                            <label className="stack">
                              <span>{t("voiceSampleLabel")}</span>
                              <input
                                className="full-input"
                                type="text"
                                value={uploadLabel}
                                onChange={(event) =>
                                  setSpeakerUploadLabels((current) => ({
                                    ...current,
                                    [speaker.speaker_id]: event.target.value,
                                  }))
                                }
                              />
                            </label>
                            <label className="stack">
                              <span>{t("voiceSamplePreviewText")}</span>
                              <input
                                className="full-input"
                                type="text"
                                value={uploadPreviewText}
                                onChange={(event) =>
                                  setSpeakerUploadPreviewTexts((current) => ({
                                    ...current,
                                    [speaker.speaker_id]: event.target.value,
                                  }))
                                }
                              />
                            </label>
                            <label className="stack">
                              <span>{t("voiceSampleFile")}</span>
                              <input
                                className="full-input"
                                type="file"
                                accept="audio/*"
                                onChange={(event) =>
                                  setSpeakerUploadFiles((current) => ({
                                    ...current,
                                    [speaker.speaker_id]: event.target.files?.[0] ?? null,
                                  }))
                                }
                              />
                            </label>
                            <div className="button-row wrap">
                              <button
                                className="button secondary"
                                onClick={() => void handleUploadAndApplySample(speaker.speaker_id, speaker.label)}
                                disabled={!uploadFile}
                              >
                                {t("uploadAndApplySample")}
                              </button>
                              {!isRecording ? (
                                <button
                                  className="button secondary"
                                  onClick={() => void handleStartSpeakerRecording(speaker.speaker_id)}
                                >
                                  {t("startRecording")}
                                </button>
                              ) : (
                                <button className="button secondary" onClick={handleStopSpeakerRecording}>
                                  {t("stopRecording")}
                                </button>
                              )}
                              <button
                                className="button secondary"
                                onClick={() => clearSpeakerUploadState(speaker.speaker_id)}
                                disabled={!uploadFile && !uploadPreviewText && uploadLabel === speaker.label}
                              >
                                {t("clearRecording")}
                              </button>
                            </div>
                            {uploadFile ? <p className="muted">{uploadFile.name}</p> : null}
                          </div>
                          {job.account_key ? (
                            <div className="speaker-library-panel stack">
                              <div className="button-row wrap">
                                <strong>{t("voiceLibraryTitle")}</strong>
                              </div>
                              <p className="muted">{t("savedVoiceChooserHint")}</p>
                              <div className="voice-filter-grid">
                                <label className="stack">
                                  <span>{t("savedVoiceFilterSource")}</span>
                                  <select
                                    className="full-input"
                                    value={voiceSourceFilter}
                                    onChange={(event) =>
                                      setSpeakerVoiceSourceFilters((current) => ({
                                        ...current,
                                        [speaker.speaker_id]: event.target.value,
                                      }))
                                    }
                                  >
                                    <option value="all">{t("savedVoiceFilterAllSources")}</option>
                                    <option value="source_speaker">{t("savedVoiceSourceSpeaker")}</option>
                                    <option value="uploaded_sample">{t("savedVoiceSourceUploaded")}</option>
                                  </select>
                                </label>
                                <label className="stack">
                                  <span>{t("savedVoiceFilterLanguage")}</span>
                                  <select
                                    className="full-input"
                                    value={voiceLanguageFilter}
                                    onChange={(event) =>
                                      setSpeakerVoiceLanguageFilters((current) => ({
                                        ...current,
                                        [speaker.speaker_id]: event.target.value,
                                      }))
                                    }
                                  >
                                    <option value="all">{t("savedVoiceFilterAllLanguages")}</option>
                                    {availableVoiceLanguages.map((language) => (
                                      <option key={language} value={language}>
                                        {language}
                                      </option>
                                    ))}
                                  </select>
                                </label>
                              </div>
                              {filteredSavedVoices.length ? (
                                <div className="saved-voice-picker">
                                  {filteredSavedVoices.map((voice) => {
                                    const isSelected = speakerVoiceSelections[speaker.speaker_id] === voice.saved_voice_id;
                                    const isBestMatch =
                                      (voice.preferred_language ?? "").trim().toLowerCase() === job.target_language.toLowerCase()
                                      || voice.source_speaker_id === speaker.speaker_id;
                                    return (
                                      <button
                                        key={voice.saved_voice_id}
                                        type="button"
                                        className={`saved-voice-option ${isSelected ? "selected" : ""}`}
                                        onClick={() =>
                                          setSpeakerVoiceSelections((current) => ({
                                            ...current,
                                            [speaker.speaker_id]: voice.saved_voice_id,
                                          }))
                                        }
                                      >
                                        <div className="speaker-header-row">
                                          <strong>{voice.label}</strong>
                                          <div className="badge-row">
                                            <span className="review-badge approved">
                                              {savedVoiceSourceLabel(voice.source_type, t)}
                                            </span>
                                            {isBestMatch ? (
                                              <span className="review-badge approved">{t("savedVoiceBestMatch")}</span>
                                            ) : null}
                                            {isSelected ? (
                                              <span className="review-badge unreviewed">{t("savedVoiceSelected")}</span>
                                            ) : null}
                                          </div>
                                        </div>
                                        <div className="summary-row">
                                          <span>{voice.voice_origin}</span>
                                          <span>
                                            {voice.reference_duration_seconds
                                              ? `${voice.reference_duration_seconds.toFixed(1)}s`
                                              : "—"}
                                          </span>
                                        </div>
                                        {voice.preferred_language ? (
                                          <div className="summary-row">
                                            <span>{t("savedVoicePreferredLanguage")}</span>
                                            <span>{voice.preferred_language}</span>
                                          </div>
                                        ) : null}
                                        {voice.tags.length ? <p className="muted">{voice.tags.join(", ")}</p> : null}
                                        {voice.preview_text ? <p className="muted">{voice.preview_text}</p> : null}
                                        {voice.reference_audio_uri ? <audio controls src={voice.reference_audio_uri} /> : null}
                                      </button>
                                    );
                                  })}
                                </div>
                              ) : (
                                <p className="muted">{t("savedVoiceNoMatches")}</p>
                              )}
                              <div className="button-row wrap">
                                <button
                                  className="button secondary"
                                  onClick={() => void handleApplySavedVoice(speaker.speaker_id)}
                                  disabled={!speakerVoiceSelections[speaker.speaker_id]}
                                >
                                  {t("applySavedVoice")}
                                </button>
                                <Link
                                  className="button secondary"
                                  to={`/accounts/${encodeURIComponent(job.account_key)}`}
                                >
                                  {t("openVoiceLibrary")}
                                </Link>
                              </div>
                              {selectedSavedVoice ? (
                                <div className="saved-voice-card stack">
                                  <div className="summary-row">
                                    <strong>{selectedSavedVoice.label}</strong>
                                    <span>{savedVoiceSourceLabel(selectedSavedVoice.source_type, t)}</span>
                                  </div>
                                  <div className="summary-row">
                                    <span>{selectedSavedVoice.voice_origin}</span>
                                    <span>{selectedSavedVoice.reference_duration_seconds ? `${selectedSavedVoice.reference_duration_seconds.toFixed(1)}s` : "—"}</span>
                                  </div>
                                  {selectedSavedVoice.preferred_language ? (
                                    <div className="summary-row">
                                      <span>{t("savedVoicePreferredLanguage")}</span>
                                      <span>{selectedSavedVoice.preferred_language}</span>
                                    </div>
                                  ) : null}
                                  {selectedSavedVoice.tags.length ? (
                                    <p className="muted">{selectedSavedVoice.tags.join(", ")}</p>
                                  ) : null}
                                  {selectedSavedVoice.preview_text ? <p className="muted">{selectedSavedVoice.preview_text}</p> : null}
                                  {selectedSavedVoice.notes ? <p className="muted">{selectedSavedVoice.notes}</p> : null}
                                  {selectedSavedVoice.reference_audio_uri ? <audio controls src={selectedSavedVoice.reference_audio_uri} /> : null}
                                </div>
                              ) : null}
                            </div>
                          ) : null}
                        </div>
                      </article>
                    )})}
                  </div>
                  {speakerVoiceMessage ? <span className="success-text">{speakerVoiceMessage}</span> : null}
                </>
              ) : (
                <p className="muted">Loading speaker review…</p>
              )}
            </>
          ) : null}

          {activeTab === "script" ? (
            <>
              <h2>{t("scriptTitle")}</h2>
              {detail ? (
                <>
                  <div className="button-row">
                    <button
                      className={`button ${jobSettings?.dub_scope_mode === "all" ? "secondary" : ""}`}
                      onClick={() =>
                        setJobSettings((current) =>
                          current
                            ? { ...current, dub_scope_mode: "all", dubbed_segment_ids: [], keep_original_segment_ids: [] }
                            : current,
                        )
                      }
                    >
                      {t("dubAll")}
                    </button>
                    <button
                      className={`button ${jobSettings?.dub_scope_mode === "selected" ? "secondary" : ""}`}
                      onClick={() =>
                        setJobSettings((current) =>
                          current
                            ? { ...current, dub_scope_mode: "selected" }
                            : current,
                        )
                      }
                    >
                      {t("selectedOnly")}
                    </button>
                    <button className="button primary" onClick={handleSaveScope} disabled={savingScope || !jobSettings}>
                      {savingScope ? "Saving..." : t("saveScope")}
                    </button>
                    {scopeSavedMessage ? <span className="success-text">{scopeSavedMessage}</span> : null}
                  </div>
                  {reviewCounts ? (
                    <div className="review-summary">
                      <strong>{t("reviewSummary")}</strong>
                      <span>{t("reviewUnreviewed")}: {reviewCounts.unreviewed}</span>
                      <span>{t("reviewApproved")}: {reviewCounts.approved}</span>
                      <span>{t("reviewNeedsWorkBadge")}: {reviewCounts.needs_work}</span>
                      <span>{t("reviewCompletion")}: {reviewCompletionPercent}%</span>
                    </div>
                  ) : null}
                  <div className="button-row wrap">
                    <button className={`button ${scriptReviewFilter === "all" ? "secondary" : ""}`} onClick={() => setScriptReviewFilter("all")}>{t("filterAll")}</button>
                    <button className={`button ${scriptReviewFilter === "unreviewed" ? "secondary" : ""}`} onClick={() => setScriptReviewFilter("unreviewed")}>{t("filterUnreviewed")}</button>
                    <button className={`button ${scriptReviewFilter === "approved" ? "secondary" : ""}`} onClick={() => setScriptReviewFilter("approved")}>{t("filterApproved")}</button>
                    <button className={`button ${scriptReviewFilter === "needs_work" ? "secondary" : ""}`} onClick={() => setScriptReviewFilter("needs_work")}>{t("filterNeedsWork")}</button>
                  </div>
                  <div className="button-row wrap">
                    <button
                      className="button secondary"
                      onClick={() => openReviewQueue("needs_work")}
                      disabled={!reviewCounts || reviewCounts.needs_work === 0}
                    >
                      {t("openNextNeedsWork")}
                    </button>
                    <button
                      className="button secondary"
                      onClick={() => openReviewQueue("unreviewed")}
                      disabled={!reviewCounts || reviewCounts.unreviewed === 0}
                    >
                      {t("openNextUnreviewed")}
                    </button>
                  </div>
                  {scriptReviewFilter !== "all" ? (
                    <div className="queue-nav">
                      <strong>{t("reviewMode")}</strong>
                      <span>{reviewModeLabel(scriptReviewFilter, t)}</span>
                      <button className="button secondary" onClick={() => setScriptReviewFilter("all")}>
                        {t("clearReviewMode")}
                      </button>
                    </div>
                  ) : null}
                  {reviewCounts && remainingReviewItems === 0 ? (
                    <div className="queue-nav">
                      <strong>{t("allReviewComplete")}</strong>
                      <span>{t("allReviewCompleteHint")}</span>
                    </div>
                  ) : null}
                  {filteredSegments.length ? (
                    <div className="queue-nav">
                      <strong>{t("queueNavigation")}</strong>
                      <button className="button" onClick={() => moveQueueSelection("previous")} disabled={!hasQueuePrevious}>
                        {t("previousSegment")}
                      </button>
                      <button className="button" onClick={() => moveQueueSelection("next")} disabled={!hasQueueNext}>
                        {t("nextSegment")}
                      </button>
                      <button
                        className="button secondary"
                        onClick={() => selectedQueueSegmentId && openWorkbench(selectedQueueSegmentId)}
                        disabled={!selectedQueueSegmentId}
                      >
                        {t("openSelectedSegment")}
                      </button>
                      <span className="muted">{t("queueKeyboardHint")}</span>
                    </div>
                  ) : null}
                  <div className="segment-list">
                  {filteredSegments.map((segment) => (
                    <article
                      key={segment.segment_id}
                      className={`segment-card ${selectedQueueSegmentId === segment.segment_id ? "selected" : ""}`}
                      onClick={() => selectQueueSegment(segment.segment_id, "script")}
                    >
                      <div className="summary-row">
                        <strong>{segment.segment_id.slice(0, 8)}</strong>
                        <span>
                          {formatDuration(segment.start_seconds)} - {formatDuration(segment.end_seconds)}
                        </span>
                      </div>
                      <div className="summary-row">
                        <span>{t("reviewStatus")}</span>
                        <span className={`review-badge ${segment.review_status}`}>{reviewLabel(segment.review_status, t)}</span>
                      </div>
                      <p><strong>{t("sourceText")}:</strong> {segment.source_text ?? segment.source_text_raw ?? "—"}</p>
                      <p><strong>{t("translatedText")}:</strong> {segment.translated_text ?? "—"}</p>
                      <div className="button-row">
                        <button
                          className={`button ${jobSettings?.dubbed_segment_ids.includes(segment.segment_id) ? "secondary" : ""}`}
                          onClick={() => toggleSegmentScope(segment.segment_id, "dub")}
                        >
                          {t("dubThis")}
                        </button>
                        <button
                          className={`button ${jobSettings?.keep_original_segment_ids.includes(segment.segment_id) ? "secondary" : ""}`}
                          onClick={() => toggleSegmentScope(segment.segment_id, "keep")}
                        >
                          {t("keepOriginal")}
                        </button>
                        <button className="button" onClick={() => openWorkbench(segment.segment_id)}>
                          {t("openWorkbench")}
                        </button>
                        <button className="button secondary" onClick={() => void handleUpdateReviewStatus(segment.segment_id, "approved")}>
                          {t("reviewApprove")}
                        </button>
                        <button className="button secondary" onClick={() => void handleUpdateReviewStatus(segment.segment_id, "needs_work")}>
                          {t("reviewNeedsWork")}
                        </button>
                      </div>
                    </article>
                  ))}
                  </div>
                </>
              ) : (
                <p className="muted">Loading script…</p>
              )}
            </>
          ) : null}

          {activeTab === "workbench" ? (
            <>
              {isStudioReviewWorkbench ? (
                <div className="review-refinement-banner stack">
                  <div className="section-heading">
                    <div>
                      <p className="eyebrow">{t("reviewRefinementKicker")}</p>
                      <h2>{t("reviewRefinementTitle")}</h2>
                      <p className="muted">{t("reviewRefinementBody")}</p>
                    </div>
                  </div>
                  <div className="button-row wrap">
                    <button className="button secondary" onClick={handleReturnToReviewResults}>
                      {t("reviewResultsReturn")}
                    </button>
                  </div>
                </div>
              ) : (
                <h2>{t("workbenchTitle")}</h2>
              )}
              {detail?.segments?.length ? (
                <>
                  <label className="stack">
                    <span>{t("segmentCount")}</span>
                    <select
                      className="full-input"
                      value={selectedQueueSegmentId ?? ""}
                      onChange={(event) => {
                        const nextSegmentId = event.target.value;
                        selectQueueSegment(nextSegmentId, "workbench");
                      }}
                    >
                      {detail.segments.map((segment) => (
                        <option key={segment.segment_id} value={segment.segment_id}>
                          {segment.segment_id.slice(0, 8)} · {formatDuration(segment.start_seconds)}-{formatDuration(segment.end_seconds)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="queue-nav">
                    <strong>{t("reviewMode")}</strong>
                    <span>{reviewModeLabel(scriptReviewFilter, t)}</span>
                    {scriptReviewFilter !== "all" ? (
                      <button className="button secondary" onClick={() => setScriptReviewFilter("all")}>
                        {t("clearReviewMode")}
                      </button>
                    ) : null}
                    {reviewCounts && remainingReviewItems === 0 ? (
                      <span>{t("allReviewComplete")}</span>
                    ) : null}
                  </div>
                  {workbench ? (
                    <div className="workbench-layout">
                      {(() => {
                        const activeCorrectedText = resolvedWorkbenchText(
                          workbench.draft.corrected_text,
                          workbench.corrected_text_current,
                        );
                        const activeTranslatedText = resolvedWorkbenchText(
                          workbench.draft.translated_text,
                          workbench.translated_text_current,
                        );
                        const correctedTextMode = workbench.draft.corrected_text.trim()
                          ? t("expressionManual")
                          : t("expressionAuto");
                        const translatedTextMode = workbench.draft.translated_text.trim()
                          ? t("expressionManual")
                          : t("expressionAuto");
                        const recommendedEmotion = String(workbench.expression_summary?.emotion_hint ?? "").trim();
                        const recommendedTone = String(workbench.expression_summary?.tone_hint ?? "").trim();
                        const activeEmotion = resolvedExpressionValue(
                          workbench.draft.tts_emotion_hint,
                          workbench.expression_summary,
                          "emotion_hint",
                        );
                        const activeTone = resolvedExpressionValue(
                          workbench.draft.tts_tone_hint,
                          workbench.expression_summary,
                          "tone_hint",
                        );
                        const expressionMode =
                          workbench.draft.tts_emotion_hint.trim() || workbench.draft.tts_tone_hint.trim()
                            ? t("expressionManual")
                            : t("expressionAuto");
                        return (
                          <div className="stack">
                            <div className="speaker-library-panel stack">
                              <div className="summary-row">
                                <span>{t("correctedTextSource")}</span>
                                <strong>{correctedTextMode}</strong>
                              </div>
                              <div className="summary-row">
                                <span>{t("activeCorrectedText")}</span>
                                <span>{activeCorrectedText || "—"}</span>
                              </div>
                              <div className="button-row wrap">
                                <button className="button secondary" onClick={handleResetCorrectedText}>
                                  {t("resetCorrectedText")}
                                </button>
                              </div>
                            </div>
                            <div className="speaker-library-panel stack">
                              <div className="summary-row">
                                <span>{t("translatedTextSource")}</span>
                                <strong>{translatedTextMode}</strong>
                              </div>
                              <div className="summary-row">
                                <span>{t("activeTranslatedText")}</span>
                                <span>{activeTranslatedText || "—"}</span>
                              </div>
                              <div className="button-row wrap">
                                <button className="button secondary" onClick={handleResetTranslatedText}>
                                  {t("resetTranslatedText")}
                                </button>
                              </div>
                            </div>
                            <div className="speaker-library-panel stack">
                              <div className="summary-row">
                                <span>{t("expressionControlSource")}</span>
                                <strong>{expressionMode}</strong>
                              </div>
                              <div className="summary-row">
                                <span>{t("activeExpressionControls")}</span>
                                <span>
                                  {activeEmotion || "—"} / {activeTone || "—"}
                                </span>
                              </div>
                              <div className="summary-row">
                                <span>{t("expressionDefaults")}</span>
                                <span>
                                  {recommendedEmotion || "—"} / {recommendedTone || "—"}
                                </span>
                              </div>
                              <div className="button-row wrap">
                                <button className="button secondary" onClick={handleResetExpressionDefaults}>
                                  {t("resetExpressionDefaults")}
                                </button>
                              </div>
                            </div>
                          </div>
                        );
                      })()}
                      <div className="stack">
                        <div className="summary-row">
                          <span>Status</span>
                          <strong>{workbench.status}</strong>
                        </div>
                        <div className="summary-row">
                          <span>Speaker</span>
                          <strong>{workbench.speaker_label ?? "—"}</strong>
                        </div>
                        <div className="summary-row">
                          <span>Timing</span>
                          <strong>
                            {formatDuration(workbench.start_seconds)} - {formatDuration(workbench.end_seconds)}
                          </strong>
                        </div>
                        <div className="summary-row">
                          <span>{t("queuePosition")}</span>
                          <strong>
                            {queueIndex >= 0 ? `${queueIndex + 1} / ${filteredSegments.length}` : "—"}
                          </strong>
                        </div>

                        <label className="stack">
                          <span>{t("sourceText")}</span>
                          <textarea value={workbench.source_text_raw ?? ""} readOnly />
                        </label>

                        <label className="stack">
                          <span>{t("correctedText")}</span>
                          <textarea
                            value={workbench.draft.corrected_text}
                            onChange={(event) =>
                              setWorkbench((current) =>
                                current
                                  ? { ...current, draft: { ...current.draft, corrected_text: event.target.value } }
                                  : current,
                              )
                            }
                            placeholder={workbench.corrected_text_current ?? ""}
                          />
                        </label>

                        <label className="stack">
                          <span>{t("translatedText")}</span>
                          <textarea
                            value={workbench.draft.translated_text}
                            onChange={(event) =>
                              setWorkbench((current) =>
                                current
                                  ? { ...current, draft: { ...current.draft, translated_text: event.target.value } }
                                  : current,
                              )
                            }
                            placeholder={workbench.translated_text_current ?? ""}
                          />
                        </label>

                        <div className="workbench-fields">
                          <label className="stack">
                            <span>{t("emotionHint")}</span>
                            <input
                              className="inline-input"
                              type="text"
                              value={workbench.draft.tts_emotion_hint}
                              onChange={(event) =>
                                setWorkbench((current) =>
                                  current
                                    ? { ...current, draft: { ...current.draft, tts_emotion_hint: event.target.value } }
                                    : current,
                                )
                              }
                            />
                          </label>
                          <label className="stack">
                            <span>{t("toneHint")}</span>
                            <input
                              className="inline-input"
                              type="text"
                              value={workbench.draft.tts_tone_hint}
                              onChange={(event) =>
                                setWorkbench((current) =>
                                  current
                                    ? { ...current, draft: { ...current.draft, tts_tone_hint: event.target.value } }
                                    : current,
                                )
                              }
                            />
                          </label>
                        </div>

                        <label className="stack">
                          <span>{t("reviewNotes")}</span>
                          <textarea
                            value={workbench.draft.notes}
                            onChange={(event) =>
                              setWorkbench((current) =>
                                current
                                  ? { ...current, draft: { ...current.draft, notes: event.target.value } }
                                  : current,
                              )
                            }
                          />
                        </label>

                        <div className="button-row wrap">
                          <button className="button primary" onClick={handleSaveWorkbench} disabled={savingWorkbench}>
                            {savingWorkbench ? "Saving..." : t("saveDraft")}
                          </button>
                          <button
                            className="button"
                            onClick={() => void handleRegenerateWorkbench("transcript")}
                            disabled={regeneratingWorkbench !== null}
                          >
                            {regeneratingWorkbench === "transcript" ? "Running..." : t("regenerateFromTranscript")}
                          </button>
                          <button
                            className="button"
                            onClick={() => void handleRegenerateWorkbench("translation")}
                            disabled={regeneratingWorkbench !== null}
                          >
                            {regeneratingWorkbench === "translation" ? "Running..." : t("regenerateFromTranslation")}
                          </button>
                          <button
                            className="button"
                            onClick={() => void handleRegenerateWorkbench("tts")}
                            disabled={regeneratingWorkbench !== null}
                          >
                            {regeneratingWorkbench === "tts" ? "Running..." : t("regenerateDub")}
                          </button>
                          <button
                            className="button secondary"
                            onClick={() => void handleApplyWorkbenchToFinalMix()}
                            disabled={applyingWorkbench}
                          >
                            {applyingWorkbench ? "Applying..." : t("applyToFinalMix")}
                          </button>
                          <button
                            className="button secondary"
                            onClick={() => void handleApplyWorkbenchToFinalMixAndNext()}
                            disabled={applyingWorkbench || !hasQueueNext}
                          >
                            {applyingWorkbench ? "Applying..." : t("applyAndNext")}
                          </button>
                        </div>
                        <div className="split-panel">
                          <h3>{t("splitControls")}</h3>
                          <div className="workbench-fields">
                            <label className="stack">
                              <span>{t("splitAtSeconds")}</span>
                              <input
                                className="inline-input"
                                type="number"
                                step="0.001"
                                value={splitBoundaryInput}
                                onChange={(event) => setSplitBoundaryInput(event.target.value)}
                              />
                            </label>
                          </div>
                          <div className="button-row wrap">
                            <button className="button" onClick={() => void handleSplitSegment()} disabled={editingSegments}>
                              {t("splitSegment")}
                            </button>
                            <button className="button" onClick={() => void handleMergeSegment("previous")} disabled={editingSegments || !hasPreviousSegment}>
                              {t("mergePrevious")}
                            </button>
                            <button className="button" onClick={() => void handleMergeSegment("next")} disabled={editingSegments || !hasNextSegment}>
                              {t("mergeNext")}
                            </button>
                          </div>
                        </div>
                        {workbenchSavedMessage ? <span className="success-text">{workbenchSavedMessage}</span> : null}
                        {workbenchRunMessage ? <span className="muted">{workbenchRunMessage}</span> : null}
                      </div>

                      <div className="stack">
                        <h3>{t("currentOutput")}</h3>
                        <div className="summary-row">
                          <span>{t("appliedToFinalMix")}</span>
                          <strong>{workbench.approved_for_final_mix ? "Yes" : "No"}</strong>
                        </div>
                        <div className="summary-row">
                          <span>{t("reviewStatus")}</span>
                          <strong className={`review-badge ${workbench.review_status}`}>{reviewLabel(workbench.review_status, t)}</strong>
                        </div>
                        {filteredSegments.length ? (
                          <div className="queue-nav">
                            <strong>{t("queueNavigation")}</strong>
                            <button className="button" onClick={() => moveQueueSelection("previous")} disabled={!hasQueuePrevious}>
                              {t("previousSegment")}
                            </button>
                            <button className="button" onClick={() => moveQueueSelection("next")} disabled={!hasQueueNext}>
                              {t("nextSegment")}
                            </button>
                            <span className="muted">{t("queueKeyboardHint")}</span>
                          </div>
                        ) : null}
                        <div className="button-row wrap">
                          <button className="button secondary" onClick={() => void handleUpdateReviewStatus(workbench.segment_id, "approved")}>
                            {t("reviewApprove")}
                          </button>
                          <button className="button secondary" onClick={() => void handleUpdateReviewStatusAndNext("approved")} disabled={!hasQueueNext}>
                            {t("reviewApproveAndNext")}
                          </button>
                          <button className="button secondary" onClick={() => void handleUpdateReviewStatus(workbench.segment_id, "needs_work")}>
                            {t("reviewNeedsWork")}
                          </button>
                          <button className="button secondary" onClick={() => void handleUpdateReviewStatusAndNext("needs_work")} disabled={!hasQueueNext}>
                            {t("reviewNeedsWorkAndNext")}
                          </button>
                        </div>
                        <div className="summary-row">
                          <span>Corrected</span>
                          <strong>{workbench.corrected_text_current ?? "—"}</strong>
                        </div>
                        <div className="summary-row">
                          <span>Translated</span>
                          <strong>{workbench.translated_text_current ?? "—"}</strong>
                        </div>
                        <div className="stack">
                          <span>{t("sourceAudio")}</span>
                          {workbench.source_audio.uri ? <audio controls src={workbench.source_audio.uri} /> : <p className="muted">Not ready yet.</p>}
                        </div>
                        <div className="stack">
                          <span>{t("currentDub")}</span>
                          {workbench.tts_audio.uri ? <audio controls src={workbench.tts_audio.uri} /> : <p className="muted">Not ready yet.</p>}
                        </div>
                        <div className="stack">
                          <span>{t("alignedPreview")}</span>
                          {workbench.aligned_audio.uri ? <audio controls src={workbench.aligned_audio.uri} /> : <p className="muted">Run regeneration to prepare a refreshed line preview.</p>}
                        </div>

                        <div className="stack history-panel">
                          <div className="summary-row">
                            <h3>{t("versionHistory")}</h3>
                            {selectedHistoryEntry ? (
                              <button className="button" onClick={() => restoreHistoryDraft(selectedHistoryEntry)}>
                                {t("restoreDraft")}
                              </button>
                            ) : null}
                          </div>
                          {workbench.history.length ? (
                            <>
                              <div className="history-list">
                                {workbench.history.map((entry) => (
                                  <button
                                    key={entry.entry_id}
                                    className={`history-item ${selectedHistoryEntry?.entry_id === entry.entry_id ? "active" : ""}`}
                                    onClick={() => setSelectedHistoryEntryId(entry.entry_id)}
                                  >
                                    <strong>{entry.label}</strong>
                                    <span>{new Date(entry.created_at).toLocaleString()}</span>
                                  </button>
                                ))}
                              </div>

                              {selectedHistoryEntry ? (
                                <div className="stack compare-panel">
                                  <h4>{t("abCompare")}</h4>
                                  <div className="compare-grid">
                                    <div className="compare-card">
                                      <strong>{t("compareCurrent")}</strong>
                                      <p><strong>Draft corrected:</strong> {workbench.draft.corrected_text || "—"}</p>
                                      <p><strong>Draft translated:</strong> {workbench.draft.translated_text || "—"}</p>
                                      <p><strong>Current corrected:</strong> {workbench.corrected_text_current ?? "—"}</p>
                                      <p><strong>Current translated:</strong> {workbench.translated_text_current ?? "—"}</p>
                                      <div className="stack">
                                        <span>{t("alignedPreview")}</span>
                                        {workbench.aligned_audio.uri ? <audio controls src={workbench.aligned_audio.uri} /> : <p className="muted">No current aligned preview yet.</p>}
                                      </div>
                                    </div>
                                    <div className="compare-card">
                                      <strong>{t("compareSnapshot")}</strong>
                                      <p><strong>Draft corrected:</strong> {selectedHistoryEntry.draft.corrected_text || "—"}</p>
                                      <p><strong>Draft translated:</strong> {selectedHistoryEntry.draft.translated_text || "—"}</p>
                                      <p><strong>Snapshot corrected:</strong> {selectedHistoryEntry.corrected_text_current ?? "—"}</p>
                                      <p><strong>Snapshot translated:</strong> {selectedHistoryEntry.translated_text_current ?? "—"}</p>
                                      <div className="stack">
                                        <span>{t("alignedPreview")}</span>
                                        {selectedHistoryEntry.aligned_audio.uri ? <audio controls src={selectedHistoryEntry.aligned_audio.uri} /> : <p className="muted">No aligned audio saved for this snapshot.</p>}
                                      </div>
                                    </div>
                                  </div>
                                </div>
                              ) : null}
                            </>
                          ) : (
                            <p className="muted">No saved versions yet.</p>
                          )}
                        </div>
                      </div>
                    </div>
                  ) : (
                    <p className="muted">Loading segment workbench…</p>
                  )}
                </>
              ) : (
                <p className="muted">No segments available yet.</p>
              )}
            </>
          ) : null}

          {activeTab === "preview" ? (
            <>
              <div className="section-heading">
                <div>
                  <h2>{t("workspacePreview")}</h2>
                  <p className="muted">{t("workspacePreviewBody")}</p>
                </div>
              </div>
              {showStudioShell ? (
                <div className="checklist-panel">
                  <strong>{t("completionChecklist")}</strong>
                  <div className="checklist-list">
                    {completionChecklist.map((item) => (
                      <div className={`checklist-item ${item.state}`} key={item.key}>
                        <span className="checklist-icon" aria-hidden="true">
                          {item.state === "complete" ? "✓" : item.state === "current" ? "•" : "○"}
                        </span>
                        <div className="checklist-copy">
                          <strong>{item.title}</strong>
                          <p className="muted">{item.detail}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}
              <div className="summary-row">
                <span>{t("previewStatusLabel")}</span>
                <strong>{job.preview.status}</strong>
              </div>
              <div className="summary-row">
                <span>{t("paymentStatus")}</span>
                <strong>{job.unlock.payment_status}</strong>
              </div>
              <div className="summary-row">
                <span>{t("unlockStatus")}</span>
                <strong>{job.unlock.unlock_status}</strong>
              </div>
              <div className="summary-row">
                <span>{t("quoteAmountDue")}</span>
                <strong>{formatMoney(job.quote.amount_due, job.quote.currency, job.ui_locale)}</strong>
              </div>
              {!previewReady ? (
                <div className="callout info">
                  <strong>{t("nextBestAction")}</strong>
                  <p className="muted">{t("previewFirstHint")}</p>
                </div>
              ) : null}
              {showStudioShell && previewReady && !reviewComplete ? (
                <div className="callout warning">
                  <strong>{t("nextBestAction")}</strong>
                  <p className="muted">{t("reviewBeforeUnlockHint")}</p>
                  <div className="button-row wrap">
                    <button className="button secondary" onClick={resumeReview}>
                      {t("resumeReview")}
                    </button>
                    {reviewCounts?.needs_work ? (
                      <button className="button secondary" onClick={() => openReviewQueue("needs_work")}>
                        {t("openNextNeedsWork")}
                      </button>
                    ) : null}
                    {reviewCounts?.unreviewed ? (
                      <button className="button secondary" onClick={() => openReviewQueue("unreviewed")}>
                        {t("openNextUnreviewed")}
                      </button>
                    ) : null}
                  </div>
                </div>
              ) : null}
              {previewReady && reviewComplete && job.unlock.full_result_locked ? (
                <div className="callout success">
                  <strong>{t("readyToUnlock")}</strong>
                  <p className="muted">{t("readyToUnlockHint")}</p>
                </div>
              ) : null}
              {previewReady ? (
                <>
                  <video className="preview-video" controls src={job.preview.uri ?? undefined} />
                  {job.preview.is_watermarked ? (
                    <p className="muted">{t("previewWatermarkedHint")}</p>
                  ) : null}
                </>
              ) : (
                <p className="muted">{t("previewPreparing")}</p>
              )}
              {!job.unlock.full_result_locked ? (
                <div className={`callout ${exportReady ? "success" : "info"}`}>
                  <strong>{exportReady ? t("exportReadyTitle") : t("exportPreparingTitle")}</strong>
                  <p className="muted">{exportReady ? t("exportReadyHint") : t("exportPreparingHint")}</p>
                  <p className="muted">
                    {job.is_anonymous ? t("anonymousExportRetentionNote") : t("registeredExportRetentionNote")}
                  </p>
                  {job.is_anonymous ? (
                    <div className="summary-row">
                      <span>{t("workspaceExpires")}</span>
                      <strong>{expiryLabel}</strong>
                    </div>
                  ) : null}
                  {finalVideoAsset ? (
                    <div className="button-row wrap">
                      <a className="button primary" href={finalVideoAsset.uri} download>
                        {t("downloadFinalVideo")}
                      </a>
                    </div>
                  ) : null}
                  {checkoutMessage ? <span className="success-text">{checkoutMessage}</span> : null}
                </div>
              ) : (
                <div className="stack">
                  <p className="muted">{t("paymentLockedHint")}</p>
                  <div className="payment-breakdown-card">
                    <div className="summary-row">
                      <span>{t("quoteTotalCharge")}</span>
                      <strong>{formatMoney(job.quote.total_charge, job.quote.currency, job.ui_locale)}</strong>
                    </div>
                    <div className="summary-row">
                      <span>{t("quoteCreditsApplied")}</span>
                      <strong>{formatMoney(job.quote.credits_applied, job.quote.currency, job.ui_locale)}</strong>
                    </div>
                    <div className="summary-row">
                      <span>{t("quoteAmountDue")}</span>
                      <strong>{formatMoney(job.quote.amount_due, job.quote.currency, job.ui_locale)}</strong>
                    </div>
                  </div>
                  <div className="payment-action-row">
                    <div className="payment-action-copy">
                      <span className="muted">
                        {checkoutSettlementMode === "wallet_plus_stripe" ? t("quoteAmountDue") : t("quoteTotalCharge")}
                      </span>
                      <strong>
                        {formatMoney(
                          checkoutSettlementMode === "wallet_plus_stripe" ? job.quote.amount_due : job.quote.total_charge,
                          job.quote.currency,
                          job.ui_locale,
                        )}
                      </strong>
                    </div>
                    <button
                      className="button primary"
                      onClick={() => void handleConfirmCheckout()}
                      disabled={checkoutPending || !previewReady}
                    >
                      {checkoutPending ? t("working") : checkoutActionLabel}
                    </button>
                  </div>
                  {checkoutMessage ? <span className="success-text">{checkoutMessage}</span> : null}
                </div>
              )}
            </>
          ) : null}
        </div>

        <aside className={`panel stack${showStudioShell ? " workspace-sidebar" : ""}`}>
          {showStudioShell ? (
            <div className="section-heading">
              <div>
                <p className="eyebrow">{t("workspaceSummaryEyebrow")}</p>
                <h2>{t("workspaceSummaryTitle")}</h2>
              </div>
            </div>
          ) : (
            <h2>Job summary</h2>
          )}
          <div className="checklist-panel">
            <strong>{t("shipStatus")}</strong>
            <div className="status-grid">
              {showStudioShell ? (
                <div className="status-card">
                  <span className="muted">{t("reviewRemainingShort")}</span>
                  <strong>{remainingReviewItems}</strong>
                </div>
              ) : null}
              <div className="status-card">
                <span className="muted">{t("previewReadyShort")}</span>
                <strong>{previewReady ? t("stateReady") : t("stateWaiting")}</strong>
              </div>
              <div className="status-card">
                <span className="muted">{t("exportReadyShort")}</span>
                <strong>{fullResultUnlocked && exportReady ? t("stateReady") : t("stateWaiting")}</strong>
              </div>
            </div>
            {!fullResultUnlocked ? (
              <div className="button-row wrap">
                {showStudioShell ? (
                  <button className="button secondary" onClick={resumeReview} disabled={remainingReviewItems === 0}>
                    {t("resumeReview")}
                  </button>
                ) : null}
                <button className="button secondary" onClick={() => setTab("preview")}>
                  {t("workspacePreview")}
                </button>
              </div>
            ) : finalVideoAsset ? (
              <div className="button-row wrap">
                <a className="button secondary" href={finalVideoAsset.uri} download>
                  {t("downloadFinalVideo")}
                </a>
              </div>
            ) : null}
          </div>
          <div className="summary-section">
            <div className="summary-section-title">{t("jobIdentitySectionTitle")}</div>
            <div className="summary-row summary-row-start">
              <span>{t("jobAliasLabel")}</span>
              {jobAliasEditing ? (
                <div className="summary-alias-editor">
                  <input
                    className="input"
                    aria-label={t("jobAliasLabel")}
                    value={jobAliasDraft}
                    onChange={(event) => setJobAliasDraft(event.target.value)}
                    disabled={jobAliasSaving}
                  />
                  <div className="summary-inline-actions">
                    <button className="button secondary" onClick={() => void handleSaveJobAlias()} disabled={jobAliasSaving}>
                      {jobAliasSaving ? t("working") : t("saveAlias")}
                    </button>
                    <button
                      className="button ghost"
                      onClick={() => {
                        setJobAliasDraft(job?.job_alias ?? "");
                        setJobAliasEditing(false);
                      }}
                      disabled={jobAliasSaving}
                    >
                      {t("cancelAlias")}
                    </button>
                  </div>
                </div>
              ) : (
                <div className="summary-value-stack summary-value-stack-end">
                  <strong>{jobAliasDisplay}</strong>
                  <button className="button ghost summary-inline-button" onClick={() => setJobAliasEditing(true)}>
                    {t("editAlias")}
                  </button>
                </div>
              )}
            </div>
            {job.account_key ? (
              <div className="summary-row">
                <span>{t("accountKeyLabel")}</span>
                <strong>{job.account_key}</strong>
              </div>
            ) : null}
          </div>
          <div className="summary-section">
            <div className="summary-section-title">{t("jobLifecycleSectionTitle")}</div>
            <div className="summary-row">
              <span>{t("jobStatusLabel")}</span>
              <strong>{formatDisplayToken(job.status)}</strong>
            </div>
            <div className="summary-row">
              <span>{t("jobCreatedAt")}</span>
              <strong>{createdAtLabel}</strong>
            </div>
            <div className="summary-row">
              <span>{t("uploadMode")}</span>
              <strong>{formatDisplayToken(job.mode)}</strong>
            </div>
            <div className="summary-row">
              <span>{t("workspaceExpires")}</span>
              <strong>{expiryLabel}</strong>
            </div>
          </div>
          <div className="summary-section">
            <div className="summary-section-title">{t("jobLanguageDurationSectionTitle")}</div>
            <div className="summary-row">
              <span>{t("sourceLanguageLabel")}</span>
              <strong>{sourceLanguageLabel}</strong>
            </div>
            <div className="summary-row">
              <span>{t("targetLanguageLabel")}</span>
              <strong>{targetLanguageLabel}</strong>
            </div>
            <div className="summary-row">
              <span>{t("originalVideoDurationLabel")}</span>
              <strong>{originalVideoDurationLabel}</strong>
            </div>
            <div className="summary-row">
              <span>{t("dubbedVoiceDurationLabel")}</span>
              <strong>{formatDuration(job.quote.dubbed_duration_seconds)}</strong>
            </div>
          </div>
          <div className="summary-section">
            <div className="summary-section-title">{t("jobBillingSectionTitle")}</div>
            <div className="summary-row">
              <span>{t("quoteTotalCharge")}</span>
              <strong>{formatMoney(job.quote.total_charge, job.quote.currency, job.ui_locale)}</strong>
            </div>
            <div className="summary-row summary-row-start">
              <span>{t("quoteCreditsApplied")}</span>
              <div className="summary-value-stack summary-value-stack-end">
                <strong>{formatMoney(job.quote.credits_applied, job.quote.currency, job.ui_locale)}</strong>
                <span className="muted">{creditsStatusLabel}</span>
              </div>
            </div>
            <div className="summary-row summary-row-start">
              <span>{t("quoteAmountDue")}</span>
              <div className="summary-value-stack summary-value-stack-end">
                <strong>{formatMoney(job.quote.amount_due, job.quote.currency, job.ui_locale)}</strong>
                <span className="muted">{amountDueStatusLabel}</span>
              </div>
            </div>
          </div>
          {job.account_key ? (
            <>
              <h3>{t("walletTitle")}</h3>
              <div className="summary-row">
                <span>{t("walletBalance")}</span>
                <strong>
                  {wallet ? formatMoney(wallet.balance, wallet.currency, job.ui_locale) : "—"}
                </strong>
              </div>
              <Link className="button secondary" to={`/accounts/${encodeURIComponent(job.account_key)}/wallet`}>
                {t("openWallet")}
              </Link>
              <div className="stack">
                <strong>{t("creditPacksTitle")}</strong>
                {creditPacks.map((pack) => (
                  <div className="summary-row" key={pack.pack_id}>
                    <span>
                      {pack.label} ({pack.credit_amount})
                    </span>
                    <button
                      className="button secondary"
                      onClick={() => void handleStartCreditPackCheckout(pack)}
                      disabled={walletPending}
                    >
                      {walletPending ? "Working..." : `${t("buyPack")} ${formatMoney(pack.price, pack.currency, job.ui_locale)}`}
                    </button>
                  </div>
                ))}
                {activePackCheckout?.checkout_url ? (
                  <div className="stack">
                    <a className="button secondary" href={activePackCheckout.checkout_url} target="_blank" rel="noreferrer">
                      {t("openCheckout")}
                    </a>
                    <button className="button secondary" onClick={() => void handleCompleteCreditPackCheckout()} disabled={walletPending}>
                      {walletPending ? "Working..." : t("confirmPackPayment")}
                    </button>
                  </div>
                ) : null}
                {walletMessage ? <span className="success-text">{walletMessage}</span> : null}
              </div>
              {wallet?.ledger_entries.length ? (
                <div className="stack">
                  <strong>{t("walletHistory")}</strong>
                  {wallet.ledger_entries.slice(0, 5).map((entry) => (
                    <div className="summary-row" key={entry.entry_id}>
                      <span>{entry.entry_type}</span>
                      <strong>{formatMoney(entry.amount, wallet.currency, job.ui_locale)}</strong>
                    </div>
                  ))}
                </div>
              ) : null}
            </>
          ) : null}
          <p className="muted">{job.unlock.full_result_locked ? t("workspaceLocked") : t("unlockReady")}</p>
        </aside>
      </div>
    </section>
  );

  if (!showStudioShell) {
    return workspaceBody;
  }

  const studioStatusBanner = checkpointTransition ? (
    <div className="studio-processing-banner panel stack" role="status" aria-live="polite">
      <p className="eyebrow">{t("studioTransitionKicker")}</p>
      <strong>{checkpointTransition.title}</strong>
      <p className="muted">{checkpointTransition.body}</p>
    </div>
  ) : workflowStudioStep === "review" && reviewStepOverride && checkpointTrail?.status === "reopened" && checkpointTrail.step === reviewStepOverride ? (
    <div className="studio-processing-banner panel stack" role="status" aria-live="polite">
      <p className="eyebrow">{t("reviewResultsReopenedKicker")}</p>
      <strong>{studioReopenedCheckpointTitle(reviewStepOverride, t)}</strong>
      <p className="muted">{t("reviewResultsReopenedBody")}</p>
    </div>
  ) : workflowStudioStep === "review" && !reviewStepOverride && checkpointTrail?.status === "reflected" ? (
    <div className="studio-processing-banner panel stack" role="status" aria-live="polite">
      <p className="eyebrow">{t("reviewResultsCheckpointReflectedTitle")}</p>
      <strong>{t("reviewResultsReflectedBannerTitle")}</strong>
      <p>{studioCheckpointLabel(checkpointTrail.step, t)}</p>
      <p className="muted">{t("reviewResultsReflectedBannerBody")}</p>
    </div>
  ) : stepOneProcessingResume ? (
    <div className="studio-processing-banner panel stack" role="status" aria-live="polite">
      <p className="eyebrow">{t("studioTransitionKicker")}</p>
      <strong>{t("studioTransitionStep1Title")}</strong>
      <p className="muted">{t("studioTransitionStep1Body")}</p>
    </div>
  ) : studioUnlockFocus && !fullResultUnlocked ? (
    <div className="studio-processing-banner panel stack" role="status" aria-live="polite">
      <p className="eyebrow">{t("studioStep6Kicker")}</p>
      <strong>{t("studioUnlockBannerTitle")}</strong>
      <p className="muted">{t("studioUnlockBannerBody")}</p>
    </div>
  ) : null;

  return (
    <StudioWorkspaceShell
      job={job}
      currentStep={shellStudioStep}
      showTtsPlayer={showTtsPlayer}
      t={t}
      stepStateOverrides={studioStepStateOverrides}
      originalAudioUri={diarizationPreview?.source_audio_uri ?? null}
      generatedAudioUri={selectedStepFourRow?.ttsAudioUri ?? selectedReviewSegment?.tts_audio_uri ?? workbench?.tts_audio.uri ?? null}
      originalWaveform={studioWaveform}
      statusBanner={studioStatusBanner}
      checkpointTrail={checkpointTrail}
      contextRail={
        currentStudioStep === "diarization" && stepOneDraft ? (
          <StepOneContextRail
            draft={stepOneDraft}
            selectedSpeakerId={selectedStepOneSpeakerId}
            selectedSegmentId={selectedStepOneSegmentId}
          />
        ) : currentStudioStep === "transcription" && stepTwoDraft ? (
          <StepTwoContextRail rows={stepTwoDraft.rows} selectedSegmentId={selectedStepTwoSegmentId} />
        ) : currentStudioStep === "translation" && stepThreeDraft ? (
          <StepThreeContextRail rows={stepThreeDraft.rows} selectedSegmentId={selectedStepThreeSegmentId} />
        ) : currentStudioStep === "voices" && stepFourDraft ? (
          <StepFourContextRail
            speakers={stepFourSpeakerOptions}
            selectedSpeakerId={selectedStepFourSpeakerId}
            rows={stepFourDraft.rows}
            selectedSegmentId={selectedStepFourSegmentId}
            ttsReady={Boolean(selectedStepFourRow?.ttsAudioUri)}
          />
        ) : studioUnlockFocus ? (
          <StepSixUnlockContextRail
            amountDueLabel={formatMoney(job.quote.amount_due, job.quote.currency, job.ui_locale)}
            paymentStatus={job.unlock.payment_status}
            unlockStatus={job.unlock.unlock_status}
            exportReady={exportReady}
            fullResultUnlocked={fullResultUnlocked}
            checkoutReference={checkoutReference}
          />
        ) : workflowStudioStep === "review" && effectiveReviewResultsDraft ? (
          isStudioReviewWorkbench ? (
            <ReviewRefinementContextRail
              workbench={workbench}
              queueIndex={queueIndex}
              queueLength={filteredSegments.length}
              flaggedReasonLabels={selectedRefinementFlagReasons}
              checkpointTrail={
                checkpointTrail
                  ? {
                      label: studioCheckpointLabel(checkpointTrail.step, t),
                      status: checkpointTrail.status,
                  }
                : null
            }
          />
          ) : (
              <ReviewResultsContextRail
                draft={effectiveReviewResultsDraft}
            previewReady={previewReady}
            paymentReady={previewReady && reviewComplete}
            previewWatermarked={job.preview.is_watermarked}
            amountDueLabel={formatMoney(job.quote.amount_due, job.quote.currency, job.ui_locale)}
            exportReady={exportReady}
            fullResultUnlocked={fullResultUnlocked}
            onOpenPayment={handleOpenPaymentFromReview}
            selectedSegmentTtsReady={Boolean(selectedReviewSegment?.tts_audio_uri)}
            latestCheckpointTrail={
              checkpointTrail
                ? {
                    label: studioCheckpointLabel(checkpointTrail.step, t),
                    status: checkpointTrail.status,
                  }
                : null
            }
          />
          )
        ) : undefined
      }
      actionBar={
        checkpointTransition || stepOneProcessingResume
          ? undefined
          : isStudioReviewWorkbench
          ? {
              backLabel: t("reviewResultsReturn"),
              onBack: handleReturnToReviewResults,
            }
          :
        currentStudioStep === "diarization"
          ? {
              ...reviewOverrideAction,
              saveDisabled: !stepOneDraft || stepOneSaving,
              approveDisabled: !stepOneDraft || stepOneSaving,
              saveLabel: stepOneSaving ? t("working") : t("studioSaveDraft"),
              approveLabel: stepOneSaving ? t("working") : t("studioApproveContinue"),
              onSave: () => {
                void handleSaveStepOneDraft();
              },
              onApprove: () => {
                void handleApproveStepOne();
              },
            }
            : currentStudioStep === "transcription"
            ? {
                ...reviewOverrideAction,
                saveDisabled: !stepTwoDraft || !transcriptReview || stepTwoSaving,
                approveDisabled: !stepTwoDraft || !transcriptReview || stepTwoSaving,
                saveLabel: stepTwoSaving ? t("working") : t("studioSaveDraft"),
                approveLabel: stepTwoSaving ? t("working") : t("studioApproveContinue"),
                onSave: () => {
                  void persistStepTwoDraft();
                },
                onApprove: () => {
                  void handleApproveStepTwo();
                },
              }
            : currentStudioStep === "translation"
              ? {
                  ...reviewOverrideAction,
                  saveDisabled: !stepThreeDraft || !translationReview || stepThreeSaving,
                  approveDisabled: !stepThreeDraft || !translationReview || stepThreeSaving,
                  saveLabel: stepThreeSaving ? t("working") : t("studioSaveDraft"),
                  approveLabel: stepThreeSaving ? t("working") : t("studioApproveContinue"),
                  onSave: () => {
                    void persistStepThreeDraft();
                  },
                  onApprove: () => {
                    void handleApproveStepThree();
                  },
                }
              : currentStudioStep === "voices"
                ? {
                    ...reviewOverrideAction,
                    saveDisabled: !stepFourDraft || !voiceReview || stepFourSaving,
                    approveDisabled: !stepFourDraft || !voiceReview || stepFourSaving,
                    saveLabel: stepFourSaving ? t("working") : t("studioSaveDraft"),
                    approveLabel: stepFourSaving ? t("working") : t("studioApproveContinue"),
                    onSave: () => {
                      void persistStepFourDraft();
                    },
                    onApprove: () => {
                      void handleApproveStepFour();
                    },
                  }
          : undefined
      }
    >
      {workspaceBody}
    </StudioWorkspaceShell>
  );
}
