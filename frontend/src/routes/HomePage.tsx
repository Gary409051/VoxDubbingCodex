import { JobEntryFlow } from "../components/intake/JobEntryFlow";
import { useI18n } from "../i18n/I18nProvider";

export function HomePage() {
  const { t } = useI18n();

  return (
    <section className="intake-shell">
      <div className="intake-main stack">
        <div className="intake-intro">
          <p className="eyebrow">{t("brand")}</p>
          <h1>{t("homeTitle")}</h1>
          <p className="muted">{t("homeSubtitle")}</p>
        </div>
        <JobEntryFlow />
      </div>
    </section>
  );
}
