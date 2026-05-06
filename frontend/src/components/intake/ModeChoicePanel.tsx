import type { JobMode } from "../../types";
import { useI18n } from "../../i18n/I18nProvider";

interface ModeChoicePanelProps {
  mode: JobMode;
  onModeChange: (mode: JobMode) => void;
}

export function ModeChoicePanel({ mode, onModeChange }: ModeChoicePanelProps) {
  const { t } = useI18n();

  return (
    <div className="stack">
      <p className="eyebrow">{t("entryModeChoiceEyebrow")}</p>
      <h2>{t("entryModeChoiceTitle")}</h2>
      <p className="muted">{t("entryModeChoiceBody")}</p>
      <div className="mode-grid">
        <button
          className={`mode-card ${mode === "instant" ? "active" : ""}`}
          type="button"
          onClick={() => onModeChange("instant")}
        >
          <strong>{t("entryModeInstantTitle")}</strong>
          <span>{t("entryModeInstantBody")}</span>
        </button>
        <button
          className={`mode-card ${mode === "studio" ? "active" : ""}`}
          type="button"
          onClick={() => onModeChange("studio")}
        >
          <strong>{t("entryModeStudioTitle")}</strong>
          <span>{t("entryModeStudioBody")}</span>
        </button>
      </div>
    </div>
  );
}
