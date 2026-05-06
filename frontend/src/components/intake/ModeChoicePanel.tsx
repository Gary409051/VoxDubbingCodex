import { KeyboardEvent, useId, useRef } from "react";

import type { JobMode } from "../../types";
import { useI18n } from "../../i18n/I18nProvider";

interface ModeChoicePanelProps {
  mode: JobMode;
  onModeChange: (mode: JobMode) => void;
}

export function ModeChoicePanel({ mode, onModeChange }: ModeChoicePanelProps) {
  const { t } = useI18n();
  const titleId = useId();
  const instantRef = useRef<HTMLButtonElement | null>(null);
  const studioRef = useRef<HTMLButtonElement | null>(null);
  const modes: JobMode[] = ["instant", "studio"];

  function focusMode(nextMode: JobMode) {
    if (nextMode === "instant") {
      instantRef.current?.focus();
      return;
    }
    studioRef.current?.focus();
  }

  function moveSelection(currentMode: JobMode, direction: 1 | -1) {
    const currentIndex = modes.indexOf(currentMode);
    const nextIndex = (currentIndex + direction + modes.length) % modes.length;
    const nextMode = modes[nextIndex];
    onModeChange(nextMode);
    focusMode(nextMode);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, currentMode: JobMode) {
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      event.preventDefault();
      moveSelection(currentMode, 1);
      return;
    }

    if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      event.preventDefault();
      moveSelection(currentMode, -1);
    }
  }

  return (
    <div className="stack">
      <p className="eyebrow">{t("entryModeChoiceEyebrow")}</p>
      <h2 id={titleId}>{t("entryModeChoiceTitle")}</h2>
      <p className="muted">{t("entryModeChoiceBody")}</p>
      <div className="mode-grid" role="radiogroup" aria-labelledby={titleId}>
        <button
          aria-checked={mode === "instant"}
          className={`mode-card ${mode === "instant" ? "active" : ""}`}
          ref={instantRef}
          role="radio"
          tabIndex={mode === "instant" ? 0 : -1}
          type="button"
          onKeyDown={(event) => handleKeyDown(event, "instant")}
          onClick={() => onModeChange("instant")}
        >
          <strong>{t("entryModeInstantTitle")}</strong>
          <span>{t("entryModeInstantBody")}</span>
        </button>
        <button
          aria-checked={mode === "studio"}
          className={`mode-card ${mode === "studio" ? "active" : ""}`}
          ref={studioRef}
          role="radio"
          tabIndex={mode === "studio" ? 0 : -1}
          type="button"
          onKeyDown={(event) => handleKeyDown(event, "studio")}
          onClick={() => onModeChange("studio")}
        >
          <strong>{t("entryModeStudioTitle")}</strong>
          <span>{t("entryModeStudioBody")}</span>
        </button>
      </div>
    </div>
  );
}
