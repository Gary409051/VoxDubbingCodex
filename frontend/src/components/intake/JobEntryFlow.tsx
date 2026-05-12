import { DragEvent, FormEvent, useEffect, useId, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { createWorkspaceJob } from "../../api/client";
import { useI18n } from "../../i18n/I18nProvider";
import { getSupportedTargetLanguageOptions, normalizeTargetLanguageCode } from "../../lib/targetLanguages";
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
  const [targetLanguage, setTargetLanguage] = useState(() => normalizeTargetLanguageCode(defaultTargetLanguage));
  const [mode, setMode] = useState<JobMode>(defaultMode);
  const [file, setFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [targetLanguageTouched, setTargetLanguageTouched] = useState(false);
  const [modeTouched, setModeTouched] = useState(false);
  const targetLanguageOptions = useMemo(() => getSupportedTargetLanguageOptions(locale), [locale]);

  useEffect(() => {
    if (!targetLanguageTouched) {
      setTargetLanguage(normalizeTargetLanguageCode(defaultTargetLanguage));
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

  function setSelectedFile(nextFile: File | null) {
    setFile(nextFile);
    setError(null);
  }

  function handleDropzoneDragOver(event: DragEvent<HTMLDivElement>) {
    if (!event.dataTransfer.types.includes("Files")) {
      return;
    }
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    setDragActive(true);
  }

  function handleDropzoneDragLeave(event: DragEvent<HTMLDivElement>) {
    if (event.currentTarget.contains(event.relatedTarget as Node | null)) {
      return;
    }
    setDragActive(false);
  }

  function handleDropzoneDrop(event: DragEvent<HTMLDivElement>) {
    if (!event.dataTransfer.files.length) {
      return;
    }
    event.preventDefault();
    setDragActive(false);
    setSelectedFile(event.dataTransfer.files[0] ?? null);
  }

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
      const nextParams = new URLSearchParams();
      if (job.access_token) {
        nextParams.set("access_token", job.access_token);
      }
      if (mode === "instant") {
        nextParams.set("tab", "preview");
      }
      const search = nextParams.toString() ? `?${nextParams.toString()}` : "";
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
      <div
        className={`upload-dropzone ${dragActive ? "drag-active" : ""}`.trim()}
        onDragOver={handleDropzoneDragOver}
        onDragLeave={handleDropzoneDragLeave}
        onDrop={handleDropzoneDrop}
      >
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
            setSelectedFile(event.target.files?.[0] ?? null);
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
        <select
          id={targetLanguageId}
          value={targetLanguage}
          onChange={(event) => {
            setTargetLanguageTouched(true);
            setTargetLanguage(event.target.value);
            setError(null);
          }}
        >
          <option value="" disabled>
            {t("entrySelectTargetLanguage")}
          </option>
          {targetLanguageOptions.map((language) => (
            <option key={language.code} value={language.code}>
              {language.label}
            </option>
          ))}
        </select>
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
