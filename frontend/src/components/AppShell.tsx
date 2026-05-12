import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { Link, useLocation } from "react-router-dom";

import { useI18n } from "../i18n/I18nProvider";
import { clearStoredAccountKey, getStoredAccountKey, onStoredAccountKeyChange } from "../lib/accountSession";
import { deriveReturnTo, withReturnTo } from "../lib/returnTo";

export function AppShell({ children }: { children: React.ReactNode }) {
  const { locale, setLocale, t } = useI18n();
  const location = useLocation();
  const [accountKey, setAccountKey] = useState(() => getStoredAccountKey());
  const topbarRef = useRef<HTMLElement | null>(null);
  const [topbarHeight, setTopbarHeight] = useState(0);
  const returnTo = deriveReturnTo(location.pathname, location.search);

  useEffect(() => onStoredAccountKeyChange(() => setAccountKey(getStoredAccountKey())), []);

  useLayoutEffect(() => {
    const topbarElement = topbarRef.current;
    if (!topbarElement) return;

    const measureTopbar = () => {
      const nextHeight = Math.round(topbarElement.getBoundingClientRect().height);
      setTopbarHeight((currentHeight) => (currentHeight === nextHeight ? currentHeight : nextHeight));
    };

    measureTopbar();
    window.addEventListener("resize", measureTopbar);

    if (typeof ResizeObserver === "undefined") {
      return () => window.removeEventListener("resize", measureTopbar);
    }

    const resizeObserver = new ResizeObserver(() => measureTopbar());
    resizeObserver.observe(topbarElement);

    return () => {
      window.removeEventListener("resize", measureTopbar);
      resizeObserver.disconnect();
    };
  }, []);

  const shellStyle = {
    "--shell-topbar-height": `${topbarHeight}px`,
  } as CSSProperties;

  return (
    <div className="app-shell" style={shellStyle}>
      <header className="topbar" ref={topbarRef}>
        <div className="topbar-primary">
          <Link to="/" className="brand-lockup">
            <span className="brand-mark" aria-hidden="true">
              VD
            </span>
            <span className="brand-copy">
              <strong>{t("brand")}</strong>
              <span>{t("appTagline")}</span>
            </span>
          </Link>
          <nav className="primary-nav" aria-label="Primary">
            <Link to="/">{t("navHome")}</Link>
            <Link to={withReturnTo("/pricing", returnTo)}>{t("navPricing")}</Link>
          </nav>
        </div>
        <div className="topbar-actions">
          <label className="locale-switcher">
            <span className="locale-switcher-label">UI</span>
            <select value={locale} onChange={(event) => setLocale(event.target.value as typeof locale)}>
              <option value="en">English</option>
              <option value="zh-Hans">简体中文</option>
            </select>
          </label>
          {accountKey ? (
            <>
              <Link className="account-pill" to={`/accounts/${encodeURIComponent(accountKey)}`}>
                <span className="account-pill-label">{t("navAccount")}</span>
                <strong>{accountKey}</strong>
              </Link>
              <button className="button secondary" type="button" onClick={() => clearStoredAccountKey()}>
                {t("navSignOut")}
              </button>
            </>
          ) : (
            <Link className="button secondary topbar-link" to={withReturnTo("/signin", returnTo)}>
              {t("navSignIn")}
            </Link>
          )}
        </div>
      </header>
      <main className="page-shell">{children}</main>
      <footer className="page-footer" role="contentinfo">
        <p className="footer-copy">{t("footerStudioNote")}</p>
        <div className="footer-links">
          <Link to="/terms">{t("navTerms")}</Link>
          <Link to="/privacy">{t("navPrivacy")}</Link>
          <Link to="/disclaimer">{t("navDisclaimer")}</Link>
        </div>
      </footer>
    </div>
  );
}
