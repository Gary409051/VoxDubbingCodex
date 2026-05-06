import { FormEvent, useEffect, useId, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { createWorkspaceJob } from "../../api/client";
import { useI18n } from "../../i18n/I18nProvider";
import type { JobMode } from "../../types";
import { ModeChoicePanel } from "./ModeChoicePanel";

interface JobEntryFlowProps {
  defaultTargetLanguage?: string;
  defaultMode?: JobMode;
  accountKey?: string;
  compact?: boolean;
}

export function JobEntryFlow({
  defaultTargetLanguage = "zh",
  defaultMode = "instant",
  accountKey = "",
  compact = false,
}: JobEntryFlowProps) {
  const { locale, t } = useI18n();
  const navigate = useNavigate();
  const fileInputId = useId();
  const targetLanguageId = useId();
  const [targetLanguage, setTargetLanguage] = useState(defaultTargetLanguage);
  const [mode, setMode] = useState<JobMode>(defaultMode);
  const [file, setFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [targetLanguageTouched, setTargetLanguageTouched] = useState(false);
  const [modeTouched, setModeTouched] = useState(false);

  useEffect(() => {
    if (!targetLanguageTouched) {
      setTargetLanguage(defaultTargetLanguage);
    }
  }, [defaultTargetLanguage, targetLanguageTouched]);

  useEffect(() => {
    if (!modeTouched) {
      setMode(defaultMode);
    }
  }, [defaultMode, modeTouched]);

  const canChooseMode = Boolean(file) && targetLanguage.trim().length > 0;
  const submitLabel = useMemo(
    () => (mode === "studio" ? t("entryStartStudio") : t("entryStartAutomation")),
    [mode, t],
  );

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setError(t("entryChooseFileError"));
      return;
    }
    if (!targetLanguage.trim()) {
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const job = await createWorkspaceJob({
        sourceLanguage: "auto",
        targetLanguage: targetLanguage.trim(),
        mode,
        uiLocale: locale,
        accountKey,
        file,
      });
      const search = job.access_token ? `?access_token=${encodeURIComponent(job.access_token)}` : "";
      navigate(`/jobs/${job.job_id}${search}`);
    } catch (submissionError) {
      setError(
        submissionError instanceof Error && submissionError.message.trim()
          ? submissionError.message
          : t("entryCreateError"),
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className={`panel stack intake-form ${compact ? "compact" : ""}`.trim()} onSubmit={handleSubmit}>
      <div className="upload-dropzone">
        <div className="upload-dropzone-copy">
          <label htmlFor={fileInputId}>
            <strong>{t("entryChooseSourceVideo")}</strong>
          </label>
          <p className="muted">{t("entryDropzoneHint")}</p>
        </div>
        <input
          id={fileInputId}
          type="file"
          accept="video/*"
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null);
            setError(null);
          }}
        />
      </div>

      {file ? (
        <div className="summary-strip">
          <span>{t("uploadFileReady")}</span>
          <strong>{file.name}</strong>
        </div>
      ) : null}

      <label className="stack" htmlFor={targetLanguageId}>
        <span>{t("uploadTargetLanguage")}</span>
        <input
          id={targetLanguageId}
          value={targetLanguage}
          onChange={(event) => {
            setTargetLanguageTouched(true);
            setTargetLanguage(event.target.value);
            setError(null);
          }}
        />
      </label>

      {canChooseMode ? (
        <>
          <ModeChoicePanel
            mode={mode}
            onModeChange={(nextMode) => {
              setModeTouched(true);
              setMode(nextMode);
            }}
          />
          <div className="button-row wrap">
            <button className="button primary" type="submit" disabled={submitting}>
              {submitting ? t("working") : submitLabel}
            </button>
          </div>
        </>
      ) : null}

      {error ? <p className="error-text">{error}</p> : null}
    </form>
  );
}
