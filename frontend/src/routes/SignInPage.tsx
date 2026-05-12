import { FormEvent, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { getAccountWorkspace } from "../api/client";
import { setStoredAccountKey } from "../lib/accountSession";
import { useI18n } from "../i18n/I18nProvider";
import { readSafeReturnTo } from "../lib/returnTo";

export function SignInPage() {
  const { t } = useI18n();
  const location = useLocation();
  const navigate = useNavigate();
  const [accountKey, setAccountKey] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const returnTo = readSafeReturnTo(location.search);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalized = accountKey.trim();
    if (!normalized) {
      setError(t("signInAccountKeyRequired"));
      return;
    }
    setPending(true);
    setError(null);
    try {
      const account = await getAccountWorkspace(normalized);
      setStoredAccountKey(account.profile.account_key);
      navigate(returnTo ?? `/accounts/${encodeURIComponent(account.profile.account_key)}`);
    } catch (signInError) {
      setError(signInError instanceof Error ? signInError.message : t("signInFailed"));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="workspace-grid">
      <form className="panel stack" onSubmit={handleSubmit}>
        <h1>{t("signInTitle")}</h1>
        <p className="muted">{t("signInIntro")}</p>
        <label className="stack">
          <span>{t("accountKeyLabel")}</span>
          <input
            value={accountKey}
            onChange={(event) => setAccountKey(event.target.value)}
            placeholder={t("accountKeyPlaceholder")}
          />
        </label>
        {error ? <p className="error-text">{error}</p> : null}
        <div className="button-row wrap">
          <button className="button primary" type="submit" disabled={pending}>
            {pending ? t("working") : t("navSignIn")}
          </button>
          {returnTo ? (
            <Link className="button secondary" to={returnTo}>
              {t("backToCurrentJob")}
            </Link>
          ) : null}
          <Link className="button secondary" to="/jobs/new">
            {t("continueAnonymous")}
          </Link>
        </div>
      </form>

      <aside className="panel stack">
        <h2>{t("signInWhatYouGetTitle")}</h2>
        <div className="checklist-list">
          <div className="checklist-item current">
            <span className="checklist-icon" aria-hidden="true">•</span>
            <div className="checklist-copy">
              <p>{t("signInBenefitWallet")}</p>
            </div>
          </div>
          <div className="checklist-item current">
            <span className="checklist-icon" aria-hidden="true">•</span>
            <div className="checklist-copy">
              <p>{t("signInBenefitVoices")}</p>
            </div>
          </div>
          <div className="checklist-item current">
            <span className="checklist-icon" aria-hidden="true">•</span>
            <div className="checklist-copy">
              <p>{t("signInBenefitHistory")}</p>
            </div>
          </div>
        </div>
      </aside>
    </section>
  );
}
