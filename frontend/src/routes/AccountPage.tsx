import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import {
  deleteSavedVoice,
  getAccountWorkspace,
  updateAccountProfile,
  updateSavedVoice,
  uploadSavedVoiceSample,
} from "../api/client";
import { useI18n } from "../i18n/I18nProvider";
import { clearStoredAccountKey, setStoredAccountKey } from "../lib/accountSession";
import type { AccountWorkspaceView } from "../types";

export function AccountPage() {
  const { t } = useI18n();
  const { accountKey = "" } = useParams();
  const recorderRef = useRef<MediaRecorder | null>(null);
  const recorderStreamRef = useRef<MediaStream | null>(null);
  const recorderChunksRef = useRef<Blob[]>([]);
  const [account, setAccount] = useState<AccountWorkspaceView | null>(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [voiceUploadLabel, setVoiceUploadLabel] = useState("");
  const [voiceUploadPreviewText, setVoiceUploadPreviewText] = useState("");
  const [voiceUploadFile, setVoiceUploadFile] = useState<File | null>(null);
  const [uploadingVoice, setUploadingVoice] = useState(false);
  const [recording, setRecording] = useState(false);
  const [editingSavedVoiceId, setEditingSavedVoiceId] = useState<string | null>(null);
  const [editingSavedVoiceLabel, setEditingSavedVoiceLabel] = useState("");
  const [editingSavedVoicePreferredLanguage, setEditingSavedVoicePreferredLanguage] = useState("");
  const [editingSavedVoiceTags, setEditingSavedVoiceTags] = useState("");
  const [editingSavedVoiceNotes, setEditingSavedVoiceNotes] = useState("");

  useEffect(() => {
    return () => {
      recorderRef.current?.stop();
      recorderStreamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const nextAccount = await getAccountWorkspace(accountKey);
        if (!cancelled) {
          setStoredAccountKey(nextAccount.profile.account_key);
          setAccount(nextAccount);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Failed to load account.");
        }
      }
    };
    if (accountKey) {
      void load();
    }
    return () => {
      cancelled = true;
    };
  }, [accountKey]);

  async function handleSaveProfile() {
    if (!account) return;
    setSaving(true);
    setMessage(null);
    try {
      const updatedProfile = await updateAccountProfile(account.profile.account_key, {
        display_name: account.profile.display_name,
        preferred_ui_locale: account.profile.preferred_ui_locale,
        default_target_language: account.profile.default_target_language,
        default_mode: account.profile.default_mode,
      });
      setAccount((current) => (current ? { ...current, profile: updatedProfile } : current));
      setMessage(t("accountProfileSaved"));
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save account profile.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteSavedVoice(savedVoiceId: string) {
    if (!account) return;
    try {
      await deleteSavedVoice(account.profile.account_key, savedVoiceId);
      setAccount((current) =>
        current
          ? {
              ...current,
              saved_voices: current.saved_voices.filter((voice) => voice.saved_voice_id !== savedVoiceId),
            }
          : current,
      );
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : "Failed to delete saved voice.");
    }
  }

  async function handleRenameSavedVoice(savedVoiceId: string) {
    if (!account) return;
    try {
      const updated = await updateSavedVoice(account.profile.account_key, savedVoiceId, {
        label: editingSavedVoiceLabel,
        preferred_language: editingSavedVoicePreferredLanguage || null,
        tags: editingSavedVoiceTags
          .split(",")
          .map((tag) => tag.trim())
          .filter(Boolean),
        notes: editingSavedVoiceNotes,
      });
      setAccount((current) =>
        current
          ? {
              ...current,
              saved_voices: current.saved_voices.map((voice) =>
                voice.saved_voice_id === savedVoiceId ? updated : voice,
              ),
            }
          : current,
      );
      setEditingSavedVoiceId(null);
      setEditingSavedVoiceLabel("");
      setEditingSavedVoicePreferredLanguage("");
      setEditingSavedVoiceTags("");
      setEditingSavedVoiceNotes("");
    } catch (updateError) {
      setError(updateError instanceof Error ? updateError.message : "Failed to rename saved voice.");
    }
  }

  async function handleUploadSavedVoice() {
    if (!account || !voiceUploadFile) return;
    setUploadingVoice(true);
    setMessage(null);
    try {
      const savedVoice = await uploadSavedVoiceSample(
        account.profile.account_key,
        voiceUploadFile,
        voiceUploadLabel,
        voiceUploadPreviewText,
      );
      setAccount((current) =>
        current
          ? {
              ...current,
              saved_voices: [savedVoice, ...current.saved_voices],
            }
          : current,
      );
      setVoiceUploadLabel("");
      setVoiceUploadPreviewText("");
      setVoiceUploadFile(null);
      setMessage(t("savedVoiceUploaded"));
    } catch (uploadError) {
      setError(uploadError instanceof Error ? uploadError.message : "Failed to upload sample voice.");
    } finally {
      setUploadingVoice(false);
    }
  }

  async function handleStartRecording() {
    if (recording) return;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError(t("recordingUnsupported"));
      return;
    }
    try {
      setError(null);
      setMessage(null);
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recorderStreamRef.current = stream;
      recorderChunksRef.current = [];
      const preferredMimeType = MediaRecorder.isTypeSupported("audio/webm")
        ? "audio/webm"
        : "";
      const recorder = preferredMimeType ? new MediaRecorder(stream, { mimeType: preferredMimeType }) : new MediaRecorder(stream);
      recorderRef.current = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          recorderChunksRef.current.push(event.data);
        }
      };
      recorder.onstop = () => {
        const blob = new Blob(recorderChunksRef.current, { type: recorder.mimeType || "audio/webm" });
        const extension = blob.type.includes("wav") ? "wav" : "webm";
        const file = new File([blob], `recorded-sample.${extension}`, { type: blob.type || "audio/webm" });
        setVoiceUploadFile(file);
        setRecording(false);
        setMessage(t("recordingReady"));
        recorderStreamRef.current?.getTracks().forEach((track) => track.stop());
        recorderStreamRef.current = null;
      };
      recorder.start();
      setRecording(true);
    } catch (recordError) {
      setError(recordError instanceof Error ? recordError.message : t("recordingUnsupported"));
    }
  }

  function handleStopRecording() {
    recorderRef.current?.stop();
  }

  function handleClearRecording() {
    if (recording) {
      recorderRef.current?.stop();
    }
    setVoiceUploadFile(null);
    setMessage(null);
  }

function savedVoiceSourceLabel(sourceType: unknown) {
  if (sourceType === "uploaded_sample") return t("savedVoiceSourceUploaded");
  if (sourceType === "source_speaker") return t("savedVoiceSourceSpeaker");
  return t("savedVoiceSourceUnknown");
}

function formatDate(value: string) {
  return new Date(value).toLocaleString();
}

function formatDurationSeconds(value: number | null) {
  if (value == null) return "—";
  return `${value.toFixed(1)}s`;
}

function formatJobDate(value: string) {
  return new Date(value).toLocaleString();
}

function workspaceJobHref(job: AccountWorkspaceView["recent_jobs"][number]) {
  if (job.is_anonymous && job.access_token) {
    return `/jobs/${job.job_id}?access_token=${encodeURIComponent(job.access_token)}`;
  }
  return `/jobs/${job.job_id}`;
}

  return (
    <section className="workspace-grid">
      <div className="panel stack">
        <h1>{t("accountTitle")}</h1>
        {error ? <span className="error-text">{error}</span> : null}
        {account ? (
          <>
            <label className="stack">
              <span>{t("accountKeyLabel")}</span>
              <input value={account.profile.account_key} readOnly />
            </label>
            <label className="stack">
              <span>{t("accountDisplayName")}</span>
              <input
                value={account.profile.display_name}
                onChange={(event) =>
                  setAccount((current) =>
                    current
                      ? { ...current, profile: { ...current.profile, display_name: event.target.value } }
                      : current,
                  )
                }
              />
            </label>
            <label className="stack">
              <span>{t("accountPreferredLocale")}</span>
              <input
                value={account.profile.preferred_ui_locale}
                onChange={(event) =>
                  setAccount((current) =>
                    current
                      ? { ...current, profile: { ...current.profile, preferred_ui_locale: event.target.value } }
                      : current,
                  )
                }
              />
            </label>
            <label className="stack">
              <span>{t("accountDefaultTargetLanguage")}</span>
              <input
                value={account.profile.default_target_language}
                onChange={(event) =>
                  setAccount((current) =>
                    current
                      ? { ...current, profile: { ...current.profile, default_target_language: event.target.value } }
                      : current,
                  )
                }
              />
            </label>
            <label className="stack">
              <span>{t("accountDefaultMode")}</span>
              <select
                value={account.profile.default_mode}
                onChange={(event) =>
                  setAccount((current) =>
                    current
                      ? { ...current, profile: { ...current.profile, default_mode: event.target.value as typeof current.profile.default_mode } }
                      : current,
                  )
                }
              >
                <option value="instant">{t("uploadInstant")}</option>
                <option value="studio">{t("uploadStudio")}</option>
              </select>
            </label>
            <div className="button-row wrap">
              <button className="button primary" onClick={() => void handleSaveProfile()} disabled={saving}>
                {saving ? t("working") : t("saveProfile")}
              </button>
              <Link className="button secondary" to={`/accounts/${encodeURIComponent(account.profile.account_key)}/wallet`}>
                {t("openWallet")}
              </Link>
              <Link className="button secondary" to="/jobs/new">
                {t("navNewJob")}
              </Link>
              <button className="button secondary" type="button" onClick={() => clearStoredAccountKey()}>
                {t("navSignOut")}
              </button>
            </div>
            {message ? <span className="success-text">{message}</span> : null}
          </>
        ) : (
          <p className="muted">{t("loadingAccount")}</p>
        )}
      </div>

      <aside className="panel stack">
        <h2>{t("accountRecentJobs")}</h2>
        {account?.recent_jobs.length ? (
          account.recent_jobs.map((job) => (
            <div key={job.job_id} className="saved-voice-card stack">
              <div className="summary-row">
                <strong>
                  {job.target_language} · {job.mode}
                </strong>
                <span className={`review-badge ${job.unlock_status === "UNLOCKED" ? "approved" : "unreviewed"}`}>
                  {job.unlock_status}
                </span>
              </div>
              <div className="summary-row">
                <span>{t("jobStatusLabel")}</span>
                <strong>{job.status}</strong>
              </div>
              <div className="summary-row">
                <span>{t("previewStatusLabel")}</span>
                <strong>{job.preview_status}</strong>
              </div>
              <div className="summary-row">
                <span>{t("paymentStatus")}</span>
                <strong>{job.payment_status}</strong>
              </div>
              <div className="summary-row">
                <span>{t("unlockStatus")}</span>
                <strong>{job.unlock_status}</strong>
              </div>
              <div className="summary-row">
                <span>{t("lastUpdatedLabel")}</span>
                <strong>{formatJobDate(job.updated_at)}</strong>
              </div>
              <div className="button-row wrap">
                <Link className="button secondary" to={workspaceJobHref(job)}>
                  {t("openWorkspaceJob")}
                </Link>
              </div>
            </div>
          ))
        ) : (
          <p className="muted">{t("accountNoJobs")}</p>
        )}
        <h2>{t("accountSavedVoices")}</h2>
        {account?.saved_voices.length ? (
          account.saved_voices.map((voice) => (
            <div key={voice.saved_voice_id} className="saved-voice-card stack">
              <div className="summary-row">
                {editingSavedVoiceId === voice.saved_voice_id ? (
                  <input value={editingSavedVoiceLabel} onChange={(event) => setEditingSavedVoiceLabel(event.target.value)} />
                ) : (
                  <strong>{voice.label}</strong>
                )}
                <div className="button-row wrap">
                  {editingSavedVoiceId === voice.saved_voice_id ? (
                    <button className="button secondary" onClick={() => void handleRenameSavedVoice(voice.saved_voice_id)}>
                      {t("saveVoiceName")}
                    </button>
                  ) : (
                    <button
                      className="button secondary"
                      onClick={() => {
                        setEditingSavedVoiceId(voice.saved_voice_id);
                        setEditingSavedVoiceLabel(voice.label);
                        setEditingSavedVoicePreferredLanguage(voice.preferred_language ?? "");
                        setEditingSavedVoiceTags(voice.tags.join(", "));
                        setEditingSavedVoiceNotes(voice.notes);
                      }}
                    >
                      {t("renameSavedVoice")}
                    </button>
                  )}
                  {editingSavedVoiceId === voice.saved_voice_id ? (
                    <button
                      className="button secondary"
                      onClick={() => {
                        setEditingSavedVoiceId(null);
                        setEditingSavedVoiceLabel("");
                        setEditingSavedVoicePreferredLanguage("");
                        setEditingSavedVoiceTags("");
                        setEditingSavedVoiceNotes("");
                      }}
                    >
                      {t("cancelVoiceEdit")}
                    </button>
                  ) : null}
                  <button className="button secondary" onClick={() => void handleDeleteSavedVoice(voice.saved_voice_id)}>
                    {t("deleteSavedVoice")}
                  </button>
                </div>
              </div>
              {editingSavedVoiceId === voice.saved_voice_id ? (
                <div className="stack">
                  <label className="stack">
                    <span>{t("voiceSampleLabel")}</span>
                    <input value={editingSavedVoiceLabel} onChange={(event) => setEditingSavedVoiceLabel(event.target.value)} />
                  </label>
                  <label className="stack">
                    <span>{t("savedVoicePreferredLanguage")}</span>
                    <input
                      value={editingSavedVoicePreferredLanguage}
                      onChange={(event) => setEditingSavedVoicePreferredLanguage(event.target.value)}
                    />
                  </label>
                  <label className="stack">
                    <span>{t("savedVoiceTags")}</span>
                    <input value={editingSavedVoiceTags} onChange={(event) => setEditingSavedVoiceTags(event.target.value)} />
                  </label>
                  <label className="stack">
                    <span>{t("savedVoiceNotes")}</span>
                    <textarea value={editingSavedVoiceNotes} onChange={(event) => setEditingSavedVoiceNotes(event.target.value)} />
                  </label>
                </div>
              ) : null}
              <div className="summary-row">
                <span>{savedVoiceSourceLabel(voice.source_type)}</span>
                <span>{formatDurationSeconds(voice.reference_duration_seconds)}</span>
              </div>
              <div className="summary-row">
                <span>{voice.voice_origin}</span>
                <span>{formatDate(voice.created_at)}</span>
              </div>
              <p className="muted">{t("voiceSavedNotice")}</p>
              {voice.preferred_language ? (
                <div className="summary-row">
                  <span>{t("savedVoicePreferredLanguage")}</span>
                  <span>{voice.preferred_language}</span>
                </div>
              ) : null}
              {voice.tags.length ? (
                <p className="muted">{voice.tags.join(", ")}</p>
              ) : null}
              {voice.preview_text ? <p className="muted">{voice.preview_text}</p> : null}
              {voice.notes ? <p className="muted">{voice.notes}</p> : null}
              {voice.reference_audio_uri ? <audio controls src={voice.reference_audio_uri} /> : null}
            </div>
          ))
        ) : (
          <p className="muted">{t("accountNoSavedVoices")}</p>
        )}
        <div className="stack">
          <h2>{t("uploadSavedVoice")}</h2>
          <label className="stack">
            <span>{t("voiceSampleLabel")}</span>
            <input value={voiceUploadLabel} onChange={(event) => setVoiceUploadLabel(event.target.value)} />
          </label>
          <label className="stack">
            <span>{t("voiceSamplePreviewText")}</span>
            <input value={voiceUploadPreviewText} onChange={(event) => setVoiceUploadPreviewText(event.target.value)} />
          </label>
          <label className="stack">
            <span>{t("voiceSampleFile")}</span>
            <input
              type="file"
              accept="audio/*"
              capture="user"
              onChange={(event) => setVoiceUploadFile(event.target.files?.[0] ?? null)}
            />
          </label>
          <div className="button-row wrap">
            <button className="button secondary" onClick={() => void handleStartRecording()} disabled={recording}>
              {t("startRecording")}
            </button>
            <button className="button secondary" onClick={handleStopRecording} disabled={!recording}>
              {t("stopRecording")}
            </button>
            <button className="button secondary" onClick={handleClearRecording} disabled={!voiceUploadFile && !recording}>
              {t("clearRecording")}
            </button>
          </div>
          <p className="muted">
            {voiceUploadFile ? `${t("recordSampleVoice")}: ${voiceUploadFile.name}` : t("recordSampleVoice")}
          </p>
          <button className="button primary" onClick={() => void handleUploadSavedVoice()} disabled={!voiceUploadFile || uploadingVoice}>
            {uploadingVoice ? t("working") : t("uploadSavedVoice")}
          </button>
        </div>
      </aside>
    </section>
  );
}
