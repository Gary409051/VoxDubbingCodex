import { Link } from "react-router-dom";

import { useI18n } from "../i18n/I18nProvider";

export function HomePage() {
  const { t } = useI18n();

  return (
    <section className="hero">
      <div className="hero-card">
        <p className="eyebrow">{t("brand")}</p>
        <h1>{t("homeTitle")}</h1>
        <p>{t("homeSubtitle")}</p>
        <div className="actions">
          <Link to="/jobs/new" className="button primary">
            {t("homePrimaryCta")}
          </Link>
          <Link to="/pricing" className="button secondary">
            {t("homeSecondaryCta")}
          </Link>
        </div>
      </div>
    </section>
  );
}
