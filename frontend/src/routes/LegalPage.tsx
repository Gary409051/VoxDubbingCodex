import { useMemo } from "react";
import { useLocation } from "react-router-dom";

import { useI18n } from "../i18n/I18nProvider";

export function LegalPage() {
  const { t } = useI18n();
  const location = useLocation();
  const page = location.pathname.replace("/", "") || "terms";

  const content = useMemo(() => {
    if (page === "privacy") {
      return {
        title: t("privacyPageTitle"),
        intro: t("privacyPageIntro"),
        rules: [t("privacyPageRule1"), t("privacyPageRule2"), t("privacyPageRule3")],
      };
    }
    if (page === "disclaimer") {
      return {
        title: t("disclaimerPageTitle"),
        intro: t("disclaimerPageIntro"),
        rules: [t("disclaimerPageRule1"), t("disclaimerPageRule2"), t("disclaimerPageRule3")],
      };
    }
    return {
      title: t("termsPageTitle"),
      intro: t("termsPageIntro"),
      rules: [t("termsPageRule1"), t("termsPageRule2"), t("termsPageRule3")],
    };
  }, [page, t]);

  return (
    <section className="hero">
      <div className="panel stack">
        <p className="eyebrow">{t("brand")}</p>
        <h1>{content.title}</h1>
        <p className="muted">{content.intro}</p>
        <div className="stack">
          {content.rules.map((rule) => (
            <div className="callout info" key={rule}>
              <p>{rule}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
