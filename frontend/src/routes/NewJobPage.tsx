import { FormEvent, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { createWorkspaceJob, getAccountWorkspace } from "../api/client";
import { useI18n } from "../i18n/I18nProvider";
import { getStoredAccountKey } from "../lib/accountSession";
import type { JobMode } from "../types";

export function NewJobPage() {
  const { locale, t } = useI18n();
  const navigate = useNavigate();
  const [targetLanguage, setTargetLanguage] = useState("zh");
  const [mode, setMode] = useState<JobMode>("instant");
  const [accountKey, setAccountKey] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const estimatedLabel = useMemo(() => (mode === "studio" ? "Studio Control" : "Instant Dub"), [mode]);

  useEffect(() => {
    let cancelled = false;
    const storedAccountKey = getStoredAccountKey();
    if (!storedAccountKey) {
      return;
    }
    setAccountKey(storedAccountKey);
    void getAccountWorkspace(storedAccountKey)
      .then((account) => {
        if (cancelled) return;
        setTargetLanguage(account.profile.default_target_language || "zh");
        setMode(account.profile.default_mode);
      })
      .catch(() => {
        if (!cancelled) {
          setAccountKey(storedAccountKey);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setError("Please choose a video file.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const job = await createWorkspaceJob({
        sourceLanguage: "auto",
        targetLanguage,
        mode,
        uiLocale: locale,
        accountKey,
        file,
      });
      const search = job.access_token ? `?access_token=${encodeURIComponent(job.access_token)}` : "";
      navigate(`/jobs/${job.job_id}${search}`);
    } catch (submissionError) {
      setError(submissionError instanceof Error ? submissionError.message : "Failed to create job.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="workspace-grid">
      <form className="panel stack" onSubmit={handleSubmit}>
        <h1>{t("uploadTitle")}</h1>
        <label className="stack">
          <span>{t("uploadSourceLanguage")}</span>
          <input value="auto" readOnly />
        </label>
        <label className="stack">
          <span>{t("uploadTargetLanguage")}</span>
          <input value={targetLanguage} onChange={(event) => setTargetLanguage(event.target.value)} />
        </label>
        <label className="stack">
          <span>{t("uploadMode")}</span>
          <select value={mode} onChange={(event) => setMode(event.target.value as JobMode)}>
            <option value="instant">{t("uploadInstant")}</option>
            <option value="studio">{t("uploadStudio")}</option>
          </select>
        </label>
        <label className="stack">
          <span>{t("accountKeyLabel")}</span>
          <input
            value={accountKey}
            onChange={(event) => setAccountKey(event.target.value)}
            placeholder={t("accountKeyPlaceholder")}
          />
        </label>
        {accountKey.trim() ? (
          <div className="button-row wrap">
            <span className="muted">{t("uploadUsingSavedAccount")}: {accountKey.trim()}</span>
            <button className="button secondary" type="button" onClick={() => setAccountKey("")}>
              {t("useAnonymousInstead")}
            </button>
            <Link className="button secondary" to={`/accounts/${encodeURIComponent(accountKey.trim())}`}>
              {t("navAccount")}
            </Link>
          </div>
        ) : null}
        <label className="stack">
          <span>{t("uploadFileLabel")}</span>
          <input type="file" accept="video/*" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
        </label>
        <div className="checklist-panel">
          <strong>{t("uploadConsentTitle")}</strong>
          <div className="checklist-list">
            <div className="checklist-item current">
              <span className="checklist-icon" aria-hidden="true">•</span>
              <div className="checklist-copy">
                <p>{t("uploadConsentRights")}</p>
              </div>
            </div>
            <div className="checklist-item current">
              <span className="checklist-icon" aria-hidden="true">•</span>
              <div className="checklist-copy">
                <p>{t("uploadConsentDeletion")}</p>
              </div>
            </div>
            <div className="checklist-item current">
              <span className="checklist-icon" aria-hidden="true">•</span>
              <div className="checklist-copy">
                <p>{t("uploadConsentCloning")}</p>
              </div>
            </div>
            <div className="checklist-item current">
              <span className="checklist-icon" aria-hidden="true">•</span>
              <div className="checklist-copy">
                <p>{t("uploadConsentLegal")}</p>
              </div>
            </div>
          </div>
        </div>
        {error ? <p className="error-text">{error}</p> : null}
        <button className="button primary" type="submit" disabled={submitting}>
          {submitting ? "Creating..." : t("uploadSubmit")}
        </button>
      </form>

      <aside className="panel stack">
        <h2>Job summary</h2>
        <div className="summary-row">
          <span>Mode</span>
          <strong>{estimatedLabel}</strong>
        </div>
        <div className="summary-row">
          <span>{t("uploadTargetLanguage")}</span>
          <strong>{targetLanguage}</strong>
        </div>
        <div className="summary-row">
          <span>{t("workspaceExpires")}</span>
          <strong>{accountKey.trim() ? t("retentionRegistered") : "24h"}</strong>
        </div>
        <p className="muted">
          {t("workspaceLocked")}
        </p>
      </aside>
    </section>
  );
}
