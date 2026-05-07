import { useMemo } from "react";

import { useI18n } from "../../i18n/I18nProvider";
import type { StepTwoTranscriptRow } from "../../lib/studioStepTwo";

type Props = {
  rows: StepTwoTranscriptRow[];
  selectedSegmentId: string | null;
};

function formatTimestamp(seconds: number) {
  const rounded = Math.max(0, Math.round(seconds * 10) / 10);
  return `${rounded.toFixed(1)}s`;
}

export function StepTwoContextRail({ rows, selectedSegmentId }: Props) {
  const { t } = useI18n();

  const selectedRow = useMemo(
    () => rows.find((row) => row.segmentId === selectedSegmentId) ?? null,
    [rows, selectedSegmentId],
  );
  const selectedIndex = selectedRow ? rows.findIndex((row) => row.segmentId === selectedRow.segmentId) : -1;

  return (
    <div className="step-two-context-rail stack">
      <div className="panel stack compact">
        <p className="eyebrow">{t("stepTwoContextTitle")}</p>
        {selectedRow ? (
          <>
            <strong>
              {selectedRow.speakerId ? `${t("stepTwoSpeakerLabel")} ${selectedRow.speakerId}` : t("stepTwoUnknownSpeaker")}
            </strong>
            <span>
              {formatTimestamp(selectedRow.startSeconds)} - {formatTimestamp(selectedRow.endSeconds)}
            </span>
            <span>
              {selectedIndex >= 0 ? `${t("stepTwoSelectedLine")} ${selectedIndex + 1}` : t("stepTwoSelectedLine")}
            </span>
          </>
        ) : (
          <span>{t("stepTwoNoSegmentSelected")}</span>
        )}
      </div>

      <div className="panel stack compact step-two-checkpoint-card">
        <p className="eyebrow">{t("stepTwoCheckpointTitle")}</p>
        <span className="muted">{t("stepTwoCheckpointBody")}</span>
        <div className="summary-row">
          <span>{t("stepTwoCheckpointRows")}</span>
          <strong>{rows.length}</strong>
        </div>
        <div className="summary-row">
          <span>{t("stepTwoCheckpointSelected")}</span>
          <strong>{selectedRow ? selectedRow.segmentId : "—"}</strong>
        </div>
      </div>
    </div>
  );
}
