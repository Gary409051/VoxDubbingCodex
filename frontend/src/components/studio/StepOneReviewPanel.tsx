import { useI18n } from "../../i18n/I18nProvider";
import type { StepOneDraft } from "../../lib/studioStepOne";

type Props = {
  draft: StepOneDraft;
  selectedSpeakerId: string | null;
  selectedSegmentId: string | null;
  onSelectSpeaker?: (speakerId: string) => void;
  onSelectSegment?: (segmentId: string) => void;
  onAddSpeaker?: () => void;
  onDeleteSpeaker?: (speakerId: string) => void;
  onMergeSpeaker?: (speakerId: string) => void;
  onExpectedSpeakerCountChange?: (value: number | null) => void;
  onNotesChange?: (value: string) => void;
};

export function StepOneReviewPanel({
  draft,
  selectedSpeakerId,
  selectedSegmentId,
  onSelectSpeaker,
  onSelectSegment,
  onAddSpeaker,
  onDeleteSpeaker,
  onMergeSpeaker,
  onExpectedSpeakerCountChange,
  onNotesChange,
}: Props) {
  const { t } = useI18n();

  return (
    <section className="step-one-layout">
      <div className="step-one-roster panel stack">
        <div className="section-heading">
          <div>
            <h2>{t("studioStep1Title")}</h2>
            <p className="muted">{t("stepOneIntro")}</p>
          </div>
          <button type="button" className="button secondary" onClick={onAddSpeaker}>
            {t("stepOneAddSpeaker")}
          </button>
        </div>

        <div className="step-one-speaker-list">
          {draft.speakers.map((speaker) => (
            <button
              key={speaker.speaker_id}
              type="button"
              className={`studio-speaker-row ${selectedSpeakerId === speaker.speaker_id ? "selected" : ""}`}
              onClick={() => onSelectSpeaker?.(speaker.speaker_id)}
            >
              <span className="speaker-chip" style={{ background: speaker.color }} />
              <span className="studio-speaker-row-copy">
                <strong>{speaker.label}</strong>
                <span className="muted">
                  {speaker.segment_count} {t("studioContextSegments").toLowerCase()}
                </span>
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className="step-one-editor panel stack">
        <div className="step-one-toolbar">
          <label className="stack">
            <span>{t("expectedSpeakers")}</span>
            <input
              className="inline-input"
              type="number"
              value={draft.expectedSpeakerCount ?? ""}
              onChange={(event) =>
                onExpectedSpeakerCountChange?.(event.target.value ? Number(event.target.value) : null)
              }
            />
          </label>

          <div className="button-row wrap step-one-action-row">
            <button
              type="button"
              className="button secondary"
              onClick={() => selectedSpeakerId && onMergeSpeaker?.(selectedSpeakerId)}
              disabled={!selectedSpeakerId}
            >
              {t("stepOneMergeNext")}
            </button>
            <button
              type="button"
              className="button secondary"
              onClick={() => selectedSpeakerId && onDeleteSpeaker?.(selectedSpeakerId)}
              disabled={!selectedSpeakerId}
            >
              {t("stepOneDeleteSpeaker")}
            </button>
          </div>
        </div>

        <div className="step-one-segment-list stack">
          <div className="section-heading">
            <div>
              <h3>{t("studioWaveformSegmentLane")}</h3>
              <p className="muted">{t("stepOneSegmentHint")}</p>
            </div>
          </div>
          {draft.segments.map((segment) => (
            <button
              key={segment.segment_id}
              type="button"
              className={`studio-segment-row ${selectedSegmentId === segment.segment_id ? "selected" : ""}`}
              onClick={() => onSelectSegment?.(segment.segment_id)}
            >
              <span className="speaker-chip" style={{ background: segment.color }} />
              <span className="studio-segment-row-copy">
                <strong>{segment.speaker_label}</strong>
                <span className="muted">
                  {segment.start_seconds.toFixed(1)}s - {segment.end_seconds.toFixed(1)}s
                </span>
              </span>
            </button>
          ))}
        </div>

        <label className="stack step-one-notes">
          <span>{t("reviewNotes")}</span>
          <textarea value={draft.notes} onChange={(event) => onNotesChange?.(event.target.value)} />
        </label>
      </div>
    </section>
  );
}
