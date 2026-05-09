import { useMemo } from "react";

import { useI18n } from "../../i18n/I18nProvider";
import type { StepFourExpressionRow } from "../../lib/studioStepFour";

export type StepFourSavedVoiceOption = {
  savedVoiceId: string;
  label: string;
  sourceLabel: string;
  preferredLanguage: string | null;
  tags: string[];
  previewText: string | null;
  referenceAudioUri: string | null;
  isSelected: boolean;
  isBestMatch: boolean;
};

export type StepFourSpeakerOption = {
  speakerId: string;
  label: string;
  color: string;
  segmentCount: number;
  totalDurationLabel: string;
  currentVoiceId: string;
  currentVoiceSource: string;
  currentVoiceRetention: string;
  currentVoiceNote: string | null;
  recommendedVoiceId: string | null;
  recommendedVoiceSource: string | null;
  recommendationSource: string | null;
  recommendationReason: string | null;
  isUsingRecommended: boolean;
};

export type StepFourSelectedSpeakerCard = StepFourSpeakerOption & {
  uploadLabel: string;
  uploadPreviewText: string;
  uploadFileName: string | null;
  isRecording: boolean;
  canResetRecommended: boolean;
  canSaveToAccount: boolean;
  selectedSavedVoiceId: string;
  sourceFilter: string;
  languageFilter: string;
  availableVoiceLanguages: string[];
  filteredSavedVoices: StepFourSavedVoiceOption[];
};

type Props = {
  speakers: StepFourSpeakerOption[];
  selectedSpeakerId: string | null;
  selectedSpeaker: StepFourSelectedSpeakerCard | null;
  onSelectSpeaker: (speakerId: string) => void;
  onUseSourceSpeaker: (speakerId: string) => void;
  onResetRecommendedVoice: (speakerId: string) => void;
  onSaveSpeakerVoice: (speakerId: string) => void;
  onSavedVoiceSelect: (speakerId: string, savedVoiceId: string) => void;
  onSavedVoiceSourceFilterChange: (speakerId: string, value: string) => void;
  onSavedVoiceLanguageFilterChange: (speakerId: string, value: string) => void;
  onApplySavedVoice: (speakerId: string) => void;
  onUploadLabelChange: (speakerId: string, value: string) => void;
  onUploadPreviewTextChange: (speakerId: string, value: string) => void;
  onUploadFileChange: (speakerId: string, file: File | null) => void;
  onUploadAndApplySample: (speakerId: string) => void;
  onStartRecording: (speakerId: string) => void;
  onStopRecording: (speakerId: string) => void;
  onClearRecording: (speakerId: string) => void;
  rows: StepFourExpressionRow[];
  selectedSegmentId: string | null;
  emotionHint: string;
  toneHint: string;
  onSelectSegment: (segmentId: string) => void;
  onEmotionHintChange: (value: string) => void;
  onToneHintChange: (value: string) => void;
};

function formatTimestamp(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds * 10) / 10);
  return `${rounded.toFixed(1)}s`;
}

function reviewStatusClass(status: StepFourExpressionRow["reviewStatus"]) {
  if (status === "approved") return "approved";
  if (status === "needs_work") return "needs_work";
  return "unreviewed";
}

export function StepFourVoicePanel({
  speakers,
  selectedSpeakerId,
  selectedSpeaker,
  onSelectSpeaker,
  onUseSourceSpeaker,
  onResetRecommendedVoice,
  onSaveSpeakerVoice,
  onSavedVoiceSelect,
  onSavedVoiceSourceFilterChange,
  onSavedVoiceLanguageFilterChange,
  onApplySavedVoice,
  onUploadLabelChange,
  onUploadPreviewTextChange,
  onUploadFileChange,
  onUploadAndApplySample,
  onStartRecording,
  onStopRecording,
  onClearRecording,
  rows,
  selectedSegmentId,
  emotionHint,
  toneHint,
  onSelectSegment,
  onEmotionHintChange,
  onToneHintChange,
}: Props) {
  const { t } = useI18n();
  const selectedRow = useMemo(
    () => rows.find((row) => row.segmentId === selectedSegmentId) ?? null,
    [rows, selectedSegmentId],
  );

  return (
    <section className="step-four-layout stack">
      <div className="step-four-speaker-shell panel stack">
        <div className="section-heading">
          <div>
            <p className="eyebrow">{t("studioStep4Kicker")}</p>
            <h2>{t("studioStep4Title")}</h2>
            <p className="muted">{t("stepFourPanelIntro")}</p>
          </div>
        </div>

        <div className="step-four-speaker-roster">
          {speakers.map((speaker) => (
            <button
              key={speaker.speakerId}
              type="button"
              className={`studio-speaker-row ${selectedSpeakerId === speaker.speakerId ? "selected" : ""}`}
              onClick={() => onSelectSpeaker(speaker.speakerId)}
            >
              <span className="speaker-chip" style={{ background: speaker.color }} />
              <span className="studio-speaker-row-copy">
                <strong>{speaker.label}</strong>
                <span className="muted">
                  {speaker.segmentCount} {t("studioContextSegments").toLowerCase()} · {speaker.totalDurationLabel}
                </span>
              </span>
            </button>
          ))}
        </div>

        {selectedSpeaker ? (
          <div className="step-four-speaker-detail-grid">
            <section className="step-four-detail-card stack">
              <div className="section-heading">
                <div>
                  <h3>{t("stepFourVoiceAssignmentTitle")}</h3>
                  <p className="muted">{t("stepFourVoiceAssignmentBody")}</p>
                </div>
              </div>
              <div className="summary-row">
                <span>{t("voiceSourceCurrent")}</span>
                <strong>{selectedSpeaker.currentVoiceId}</strong>
              </div>
              <div className="summary-row">
                <span>{t("voiceSourceChooser")}</span>
                <strong>{selectedSpeaker.currentVoiceSource}</strong>
              </div>
              <div className="summary-row">
                <span>{t("voiceRetentionUnknown")}</span>
                <strong>{selectedSpeaker.currentVoiceRetention}</strong>
              </div>
              {selectedSpeaker.currentVoiceNote ? <p className="muted">{selectedSpeaker.currentVoiceNote}</p> : null}
              <div className="button-row wrap">
                <button className="button secondary" onClick={() => onUseSourceSpeaker(selectedSpeaker.speakerId)}>
                  {t("useSourceSpeaker")}
                </button>
                {selectedSpeaker.canResetRecommended ? (
                  <button className="button secondary" onClick={() => onResetRecommendedVoice(selectedSpeaker.speakerId)}>
                    {t("resetRecommendedVoice")}
                  </button>
                ) : null}
                {selectedSpeaker.canSaveToAccount ? (
                  <button className="button secondary" onClick={() => onSaveSpeakerVoice(selectedSpeaker.speakerId)}>
                    {t("saveSpeakerVoice")}
                  </button>
                ) : null}
              </div>
            </section>

            {selectedSpeaker.recommendedVoiceId ? (
              <section className="step-four-detail-card stack">
                <div className="summary-row">
                  <span>{t("recommendedVoice")}</span>
                  <strong>
                    {selectedSpeaker.recommendedVoiceId} · {selectedSpeaker.recommendedVoiceSource ?? "—"}
                  </strong>
                </div>
                {selectedSpeaker.recommendationSource ? (
                  <div className="summary-row">
                    <span>{t("recommendationSource")}</span>
                    <span>{selectedSpeaker.recommendationSource}</span>
                  </div>
                ) : null}
                {selectedSpeaker.recommendationReason ? (
                  <div className="summary-row">
                    <span>{t("recommendationReason")}</span>
                    <span>{selectedSpeaker.recommendationReason}</span>
                  </div>
                ) : null}
              </section>
            ) : null}

            {selectedSpeaker.canSaveToAccount ? (
              <section className="step-four-detail-card stack">
                <div className="section-heading">
                  <div>
                    <h3>{t("stepFourSavedVoicesTitle")}</h3>
                    <p className="muted">{t("stepFourSavedVoicesBody")}</p>
                  </div>
                </div>
                <div className="voice-filter-grid">
                  <label className="stack">
                    <span>{t("savedVoiceFilterSource")}</span>
                    <select
                      className="inline-input"
                      value={selectedSpeaker.sourceFilter}
                      onChange={(event) => onSavedVoiceSourceFilterChange(selectedSpeaker.speakerId, event.target.value)}
                    >
                      <option value="all">{t("savedVoiceFilterAllSources")}</option>
                      <option value="source_speaker">{t("savedVoiceSourceSpeaker")}</option>
                      <option value="uploaded_sample">{t("savedVoiceSourceUploaded")}</option>
                    </select>
                  </label>
                  <label className="stack">
                    <span>{t("savedVoiceFilterLanguage")}</span>
                    <select
                      className="inline-input"
                      value={selectedSpeaker.languageFilter}
                      onChange={(event) => onSavedVoiceLanguageFilterChange(selectedSpeaker.speakerId, event.target.value)}
                    >
                      <option value="all">{t("savedVoiceFilterAllLanguages")}</option>
                      {selectedSpeaker.availableVoiceLanguages.map((language) => (
                        <option key={language} value={language}>
                          {language}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>

                <div className="saved-voice-picker">
                  {selectedSpeaker.filteredSavedVoices.map((voice) => (
                    <button
                      key={voice.savedVoiceId}
                      type="button"
                      className={`saved-voice-option ${voice.isSelected ? "selected" : ""}`}
                      onClick={() => onSavedVoiceSelect(selectedSpeaker.speakerId, voice.savedVoiceId)}
                    >
                      <strong>{voice.label}</strong>
                      <span className="muted">
                        {voice.sourceLabel}
                        {voice.preferredLanguage ? ` · ${voice.preferredLanguage}` : ""}
                      </span>
                      {voice.previewText ? <span>{voice.previewText}</span> : null}
                      {voice.isBestMatch ? <span className="review-badge approved">{t("savedVoiceBestMatch")}</span> : null}
                    </button>
                  ))}
                </div>

                <div className="button-row wrap">
                  <button className="button secondary" onClick={() => onApplySavedVoice(selectedSpeaker.speakerId)}>
                    {t("applySavedVoice")}
                  </button>
                </div>
              </section>
            ) : null}

            <section className="step-four-detail-card stack">
              <div className="section-heading">
                <div>
                  <h3>{t("stepFourSampleSourceTitle")}</h3>
                  <p className="muted">{t("stepFourSampleSourceBody")}</p>
                </div>
              </div>
              <label className="stack">
                <span>{t("voiceSampleLabel")}</span>
                <input
                  className="full-input"
                  type="text"
                  value={selectedSpeaker.uploadLabel}
                  onChange={(event) => onUploadLabelChange(selectedSpeaker.speakerId, event.target.value)}
                />
              </label>
              <label className="stack">
                <span>{t("voiceSamplePreviewText")}</span>
                <input
                  className="full-input"
                  type="text"
                  value={selectedSpeaker.uploadPreviewText}
                  onChange={(event) => onUploadPreviewTextChange(selectedSpeaker.speakerId, event.target.value)}
                />
              </label>
              <label className="stack">
                <span>{t("voiceSampleFile")}</span>
                <input
                  type="file"
                  accept="audio/*"
                  onChange={(event) => onUploadFileChange(selectedSpeaker.speakerId, event.target.files?.[0] ?? null)}
                />
                {selectedSpeaker.uploadFileName ? <span className="muted">{selectedSpeaker.uploadFileName}</span> : null}
              </label>

              <div className="button-row wrap">
                <button className="button secondary" onClick={() => onUploadAndApplySample(selectedSpeaker.speakerId)}>
                  {t("uploadAndApplySample")}
                </button>
                {selectedSpeaker.isRecording ? (
                  <button className="button secondary" onClick={() => onStopRecording(selectedSpeaker.speakerId)}>
                    {t("stopRecording")}
                  </button>
                ) : (
                  <button className="button secondary" onClick={() => onStartRecording(selectedSpeaker.speakerId)}>
                    {t("startRecording")}
                  </button>
                )}
                <button className="button secondary" onClick={() => onClearRecording(selectedSpeaker.speakerId)}>
                  {t("clearRecording")}
                </button>
              </div>
            </section>
{/*
  The library and sample-source sections intentionally stay separate so voice reuse,
  fresh cloning, and speaker-level defaults read like distinct decisions instead of one long form.
*/}
          </div>
        ) : null}
      </div>

      <div className="step-four-expression-layout">
        <div className="step-four-expression-reading panel stack">
          <div className="section-heading">
            <div>
              <h3>{t("stepFourExpressionTitle")}</h3>
              <p className="muted">{t("stepFourExpressionIntro")}</p>
            </div>
          </div>
          <div className="step-four-expression-list">
            {rows.map((row) => (
              <button
                key={row.segmentId}
                type="button"
                className={`step-three-reading-row ${selectedSegmentId === row.segmentId ? "selected" : ""}`}
                onClick={() => onSelectSegment(row.segmentId)}
              >
                <span className="step-three-reading-row-copy">
                  <strong>{row.translatedText || t("stepThreeEmptyLine")}</strong>
                  <span className="step-three-reading-source">{row.sourceText || t("stepThreeNoSourceLine")}</span>
                  <span className="step-three-reading-meta">
                    <span>{row.speakerId ? `${t("stepThreeSpeakerLabel")} ${row.speakerId}` : t("stepThreeUnknownSpeaker")}</span>
                    <span>
                      {formatTimestamp(row.startSeconds)} - {formatTimestamp(row.endSeconds)}
                    </span>
                  </span>
                </span>
                <span className={`review-badge ${reviewStatusClass(row.reviewStatus)}`}>
                  {row.reviewStatus === "approved"
                    ? t("reviewApproved")
                    : row.reviewStatus === "needs_work"
                      ? t("reviewNeedsWorkBadge")
                      : t("reviewUnreviewed")}
                </span>
              </button>
            ))}
          </div>
        </div>

        <div className="step-four-expression-editor panel stack">
          <div className="section-heading">
            <div>
              <h3>{t("stepFourSegmentControlsTitle")}</h3>
              <p className="muted">{t("stepFourSegmentControlsBody")}</p>
            </div>
          </div>

          {selectedRow ? (
            <>
              <div
                className="step-four-expression-focus"
                role="group"
                aria-label={t("stepFourExpressionFocusAriaLabel")}
              >
                <strong>{selectedRow.translatedText || t("stepThreeEmptyLine")}</strong>
                <span className="step-three-reading-source">
                  {selectedRow.sourceText || t("stepThreeNoSourceLine")}
                </span>
                <span className="step-three-reading-meta">
                  <span>{selectedRow.speakerId ? `${t("stepThreeSpeakerLabel")} ${selectedRow.speakerId}` : t("stepThreeUnknownSpeaker")}</span>
                  <span>
                    {formatTimestamp(selectedRow.startSeconds)} - {formatTimestamp(selectedRow.endSeconds)}
                  </span>
                </span>
              </div>

              <div className="step-three-editor-summary">
                <div className="summary-row">
                  <span>{t("stepThreeEditorSegment")}</span>
                  <strong>{selectedRow.segmentId}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("stepThreeSourceLabel")}</span>
                  <strong>{selectedRow.sourceText || t("stepThreeNoSourceLine")}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("translatedText")}</span>
                  <strong>{selectedRow.translatedText || t("stepThreeEmptyLine")}</strong>
                </div>
                <div className="summary-row">
                  <span>{t("expressionDefaults")}</span>
                  <strong>{selectedRow.recommendedEmotion || "—"} / {selectedRow.recommendedTone || "—"}</strong>
                </div>
              </div>

              <div className="workbench-fields">
                <label className="stack">
                  <span>{t("emotionHint")}</span>
                  <input
                    aria-label={t("emotionHint")}
                    className="inline-input"
                    type="text"
                    value={emotionHint}
                    onChange={(event) => onEmotionHintChange(event.target.value)}
                  />
                </label>
                <label className="stack">
                  <span>{t("toneHint")}</span>
                  <input
                    aria-label={t("toneHint")}
                    className="inline-input"
                    type="text"
                    value={toneHint}
                    onChange={(event) => onToneHintChange(event.target.value)}
                  />
                </label>
              </div>
            </>
          ) : (
            <p className="muted">{t("stepFourNoSegmentSelected")}</p>
          )}
        </div>
      </div>
    </section>
  );
}
