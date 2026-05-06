import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { useI18n } from "../i18n/I18nProvider";
import { clearStoredAccountKey, getStoredAccountKey, onStoredAccountKeyChange } from "../lib/accountSession";

export function AppShell({ children }: { children: React.ReactNode }) {
  const { locale, setLocale, t } = useI18n();
  const [accountKey, setAccountKey] = useState(() => getStoredAccountKey());

  useEffect(() => onStoredAccountKeyChange(() => setAccountKey(getStoredAccountKey())), []);

  return (
    <div className="app-shell">
      <header className="topbar">
        <Link to="/" className="brand">
          {t("brand")}
        </Link>
        <div className="topbar-actions">
          <label className="locale-switcher">
            <span>UI</span>
            <select value={locale} onChange={(event) => setLocale(event.target.value as typeof locale)}>
              <option value="en">English</option>
              <option value="zh-Hans">简体中文</option>
            </select>
          </label>
          <Link to="/jobs/new">{t("navNewJob")}</Link>
          <Link to="/pricing">{t("navPricing")}</Link>
          <Link to="/terms">{t("navTerms")}</Link>
          <Link to="/privacy">{t("navPrivacy")}</Link>
          <Link to="/disclaimer">{t("navDisclaimer")}</Link>
          {accountKey ? (
            <>
              <Link to={`/accounts/${encodeURIComponent(accountKey)}`}>{t("navAccount")}</Link>
              <button className="button secondary" type="button" onClick={() => clearStoredAccountKey()}>
                {t("navSignOut")}
              </button>
            </>
          ) : (
            <Link to="/signin">{t("navSignIn")}</Link>
          )}
        </div>
      </header>
      <main className="page-shell">{children}</main>
      <footer className="page-footer">
        <div className="footer-links">
          <Link to="/pricing">{t("navPricing")}</Link>
          <Link to="/terms">{t("navTerms")}</Link>
          <Link to="/privacy">{t("navPrivacy")}</Link>
          <Link to="/disclaimer">{t("navDisclaimer")}</Link>
        </div>
      </footer>
    </div>
  );
}
