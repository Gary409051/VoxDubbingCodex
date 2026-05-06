import { useEffect, useState } from "react";

import { getAccountWorkspace } from "../api/client";
import { JobEntryFlow } from "../components/intake/JobEntryFlow";
import { useI18n } from "../i18n/I18nProvider";
import { getStoredAccountKey } from "../lib/accountSession";
import type { JobMode } from "../types";

export function NewJobPage() {
  const { t } = useI18n();
  const [targetLanguage, setTargetLanguage] = useState("zh");
  const [mode, setMode] = useState<JobMode>("instant");
  const [accountKey, setAccountKey] = useState("");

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

  return (
    <section className="intake-shell">
      <div className="intake-main stack">
        <div className="intake-intro">
          <p className="eyebrow">{t("uploadTitle")}</p>
          <h1>{t("uploadPageTitle")}</h1>
          <p className="muted">{t("uploadPageSubtitle")}</p>
        </div>
        <JobEntryFlow
          compact
          defaultTargetLanguage={targetLanguage}
          defaultMode={mode}
          accountKey={accountKey}
        />
      </div>
    </section>
  );
}
