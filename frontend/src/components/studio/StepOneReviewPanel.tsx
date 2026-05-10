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
  onMergeSpeakerPrevious?: (speakerId: string) => void;
  onMergeSpeakerNext?: (speakerId: string) => void;
  onMoveSegmentBoundary?: (
    segmentId: string,
    edge: "start" | "end",
    direction: "earlier" | "later",
  ) => void;
  onReassignSegmentSpeaker?: (segmentId: string, speakerId: string) => void;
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
  onMergeSpeakerPrevious,
  onMergeSpeakerNext,
  onMoveSegmentBoundary,
  onReassignSegmentSpeaker,
  onExpectedSpeakerCountChange,
  onNotesChange,
}: Props) {
  const { t } = useI18n();
  const selectedSpeaker = draft.speakers.find((speaker) => speaker.speaker_id === selectedSpeakerId) ?? null;
  const selectedSegment = draft.segments.find((segment) => segment.segment_id === selectedSegmentId) ?? null;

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
              onClick={() => selectedSpeakerId && onMergeSpeakerPrevious?.(selectedSpeakerId)}
              disabled={!selectedSpeakerId}
            >
              {t("stepOneMergePrevious")}
            </button>
            <button
              type="button"
              className="button secondary"
              onClick={() => selectedSpeakerId && onMergeSpeakerNext?.(selectedSpeakerId)}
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

        {selectedSpeaker ? (
          <div className="step-one-focus-card">
            <div className="section-heading section-heading--compact">
              <div>
                <h3>{t("stepOneSpeakerFocusTitle")}</h3>
                <p className="muted">{t("stepOneSpeakerFocusBody")}</p>
              </div>
            </div>
            <div className="step-one-focus-grid">
              <div className="status-card">
                <span className="muted">{t("studioContextSegments")}</span>
                <strong>{selectedSpeaker.segment_count}</strong>
              </div>
              <div className="status-card">
                <span className="muted">{t("stepOneTotalDuration")}</span>
                <strong>{selectedSpeaker.total_duration_seconds.toFixed(1)}s</strong>
              </div>
            </div>
          </div>
        ) : null}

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

        {selectedSegment ? (
          <div className="step-one-focus-card stack">
            <div className="section-heading section-heading--compact">
              <div>
                <h3>{t("stepOneSegmentFocusTitle")}</h3>
                <p className="muted">{t("stepOneSegmentFocusBody")}</p>
              </div>
            </div>

            <div className="step-one-focus-grid">
              <div className="status-card">
                <span className="muted">{t("stepOneCurrentSpeaker")}</span>
                <strong>{selectedSegment.speaker_label}</strong>
              </div>
              <div className="status-card">
                <span className="muted">{t("studioWaveformPlaybackRange")}</span>
                <strong>
                  {selectedSegment.start_seconds.toFixed(1)}s - {selectedSegment.end_seconds.toFixed(1)}s
                </strong>
              </div>
            </div>

            <div className="step-one-boundary-grid">
              <div className="step-one-boundary-card">
                <strong>{t("stepOneBoundaryStart")}</strong>
                <div className="button-row wrap">
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => onMoveSegmentBoundary?.(selectedSegment.segment_id, "start", "earlier")}
                  >
                    {t("stepOneBoundaryEarlier")}
                  </button>
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => onMoveSegmentBoundary?.(selectedSegment.segment_id, "start", "later")}
                  >
                    {t("stepOneBoundaryLater")}
                  </button>
                </div>
              </div>
              <div className="step-one-boundary-card">
                <strong>{t("stepOneBoundaryEnd")}</strong>
                <div className="button-row wrap">
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => onMoveSegmentBoundary?.(selectedSegment.segment_id, "end", "earlier")}
                  >
                    {t("stepOneBoundaryEarlier")}
                  </button>
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => onMoveSegmentBoundary?.(selectedSegment.segment_id, "end", "later")}
                  >
                    {t("stepOneBoundaryLater")}
                  </button>
                </div>
              </div>
            </div>

            <div className="stack">
              <strong>{t("stepOneReassignSpeaker")}</strong>
              <div className="button-row wrap">
                {draft.speakers.map((speaker) => (
                  <button
                    key={speaker.speaker_id}
                    type="button"
                    className={`button secondary${speaker.speaker_id === selectedSegment.speaker_id ? " is-selected" : ""}`}
                    onClick={() => onReassignSegmentSpeaker?.(selectedSegment.segment_id, speaker.speaker_id)}
                  >
                    {speaker.label}
                  </button>
                ))}
              </div>
            </div>

            <p className="muted">{t("stepOneDownstreamNotice")}</p>
          </div>
        ) : null}

        <label className="stack step-one-notes">
          <span>{t("reviewNotes")}</span>
          <textarea value={draft.notes} onChange={(event) => onNotesChange?.(event.target.value)} />
        </label>
      </div>
    </section>
  );
}
