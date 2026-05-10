import { useI18n } from "../../i18n/I18nProvider";
import type { StepOneDraft } from "../../lib/studioStepOne";

type Props = {
  draft: StepOneDraft;
  selectedSpeakerId: string | null;
  selectedSegmentId: string | null;
};

export function StepOneContextRail({ draft, selectedSpeakerId, selectedSegmentId }: Props) {
  const { t } = useI18n();
  const speaker = draft.speakers.find((item) => item.speaker_id === selectedSpeakerId) ?? null;
  const segment = draft.segments.find((item) => item.segment_id === selectedSegmentId) ?? null;

  return (
    <div className="panel stack compact">
      <p className="eyebrow">{t("stepOneContextTitle")}</p>
      {speaker ? (
        <div className="stack compact">
          <strong>{speaker.label}</strong>
          <span>{speaker.segment_count} {t("studioContextSegments").toLowerCase()}</span>
          <span>{speaker.total_duration_seconds.toFixed(1)}s {t("stepOneTotalDuration").toLowerCase()}</span>
        </div>
      ) : (
        <span>{t("stepOneContextSpeakerEmpty")}</span>
      )}

      {segment ? (
        <div className="stack compact">
          <strong>{segment.speaker_label}</strong>
          <span>
            {segment.start_seconds.toFixed(1)}s - {segment.end_seconds.toFixed(1)}s
          </span>
          <span>{segment.overlap ? t("stepOneOverlapDetected") : t("stepOneNoOverlap")}</span>
          <span className="muted">{t("stepOneDownstreamNotice")}</span>
        </div>
      ) : (
        <span>{t("stepOneContextSegmentEmpty")}</span>
      )}
    </div>
  );
}
