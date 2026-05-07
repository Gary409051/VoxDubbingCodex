import { useMemo } from "react";

import { useI18n } from "../../i18n/I18nProvider";
import type { StepThreeTranslationRow } from "../../lib/studioStepThree";

type Props = {
  rows: StepThreeTranslationRow[];
  selectedSegmentId: string | null;
};

function formatTimestamp(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds * 10) / 10);
  return `${rounded.toFixed(1)}s`;
}

export function StepThreeContextRail({ rows, selectedSegmentId }: Props) {
  const { t } = useI18n();

  const selectedRow = useMemo(
    () => rows.find((row) => row.segmentId === selectedSegmentId) ?? null,
    [rows, selectedSegmentId],
  );
  const selectedIndex = selectedRow ? rows.findIndex((row) => row.segmentId === selectedRow.segmentId) : -1;

  return (
    <div className="step-three-context-rail stack">
      <div className="panel stack compact">
        <p className="eyebrow">{t("stepThreeContextTitle")}</p>
        {selectedRow ? (
          <>
            <strong>
              {selectedRow.speakerId ? `${t("stepThreeSpeakerLabel")} ${selectedRow.speakerId}` : t("stepThreeUnknownSpeaker")}
            </strong>
            <span>
              {formatTimestamp(selectedRow.startSeconds)} - {formatTimestamp(selectedRow.endSeconds)}
            </span>
            <span>
              {selectedIndex >= 0 ? `${t("stepThreeSelectedLine")} ${selectedIndex + 1}` : t("stepThreeSelectedLine")}
            </span>
          </>
        ) : (
          <span>{t("stepThreeNoSegmentSelected")}</span>
        )}
      </div>

      <div className="panel stack compact step-three-checkpoint-card">
        <p className="eyebrow">{t("stepThreeCheckpointTitle")}</p>
        <span className="muted">{t("stepThreeCheckpointBody")}</span>
        <div className="summary-row">
          <span>{t("stepThreeCheckpointRows")}</span>
          <strong>{rows.length}</strong>
        </div>
        <div className="summary-row">
          <span>{t("stepThreeCheckpointSelected")}</span>
          <strong>{selectedRow ? selectedRow.segmentId : "—"}</strong>
        </div>
      </div>
    </div>
  );
}
