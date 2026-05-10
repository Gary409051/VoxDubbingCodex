export type StudioWaveformRange = {
  start: number;
  end: number;
};

export type StudioWaveformLane = {
  id: string;
  left: number;
  width: number;
  color: string;
  label: string;
  selected?: boolean;
};

type Props = {
  title: string;
  durationSeconds: number;
  points: number[];
  range: StudioWaveformRange;
  onRangeChange: (next: StudioWaveformRange) => void;
  onBoundaryChange?: (segmentId: string, edge: "start" | "end", nextValue: number) => void;
  speakerLanes: StudioWaveformLane[];
  segmentLanes: StudioWaveformLane[];
};

function clamp(value: number, min: number, max: number) {
  return Math.min(Math.max(value, min), max);
}

export function StudioWaveform({
  title,
  durationSeconds,
  points,
  range,
  onRangeChange,
  onBoundaryChange,
  speakerLanes,
  segmentLanes,
}: Props) {
  return (
    <section className="studio-waveform-card panel stack">
      <div className="studio-player-header">
        <strong>{title}</strong>
        <span className="muted">
          {range.start.toFixed(1)}s to {range.end.toFixed(1)}s
        </span>
      </div>

      <div className="studio-waveform-stage">
        <div className="studio-waveform-bars" aria-label={title}>
          {points.length ? (
            points.map((point, index) => (
              <span
                key={index}
                className="studio-wave-bar"
                style={{ height: `${Math.max(12, point * 100)}%` }}
              />
            ))
          ) : (
            <div className="studio-waveform-empty muted">No waveform yet</div>
          )}
        </div>

        <div className="studio-waveform-overlay">
          <div className="studio-waveform-lane" aria-label={`${title} speakers`}>
            <span className="studio-waveform-lane-label">Speakers</span>
            <div className="studio-waveform-lane-track">
              {speakerLanes.map((lane) => (
                <span
                  key={lane.id}
                  className="studio-waveform-lane-chip speaker"
                  style={{ left: `${lane.left}%`, width: `${lane.width}%`, background: lane.color }}
                >
                  {lane.label}
                </span>
              ))}
            </div>
          </div>

          <div className="studio-waveform-lane" aria-label={`${title} segments`}>
            <span className="studio-waveform-lane-label">Segments</span>
            <div className="studio-waveform-lane-track">
              {segmentLanes.map((lane) => {
                const startSeconds = Number(((lane.left / 100) * durationSeconds).toFixed(1));
                const endSeconds = Number((((lane.left + lane.width) / 100) * durationSeconds).toFixed(1));

                return (
                  <button
                    key={lane.id}
                    type="button"
                    className={`studio-waveform-lane-chip segment ${lane.selected ? "selected" : ""}`}
                    style={{ left: `${lane.left}%`, width: `${lane.width}%`, background: lane.color }}
                    onClick={() =>
                      onRangeChange({
                        start: startSeconds,
                        end: endSeconds,
                      })
                    }
                  >
                    {lane.label}
                  </button>
                );
              })}
            </div>
            {onBoundaryChange
              ? segmentLanes
                  .filter((lane) => lane.selected)
                  .map((lane) => (
                    <div key={`${lane.id}-boundary-controls`} className="studio-segment-handle-row">
                      <button
                        type="button"
                        className="button secondary"
                        onClick={() =>
                          onBoundaryChange(
                            lane.id,
                            "start",
                            Number((((lane.left / 100) * durationSeconds) - 0.5).toFixed(1)),
                          )
                        }
                      >
                        Move {lane.label} start earlier
                      </button>
                      <button
                        type="button"
                        className="button secondary"
                        onClick={() =>
                          onBoundaryChange(
                            lane.id,
                            "start",
                            Number((((lane.left / 100) * durationSeconds) + 0.5).toFixed(1)),
                          )
                        }
                      >
                        Move {lane.label} start later
                      </button>
                      <button
                        type="button"
                        className="button secondary"
                        onClick={() =>
                          onBoundaryChange(
                            lane.id,
                            "end",
                            Number(((((lane.left + lane.width) / 100) * durationSeconds) - 0.5).toFixed(1)),
                          )
                        }
                      >
                        Move {lane.label} end earlier
                      </button>
                      <button
                        type="button"
                        className="button secondary"
                        onClick={() =>
                          onBoundaryChange(
                            lane.id,
                            "end",
                            Number(((((lane.left + lane.width) / 100) * durationSeconds) + 0.5).toFixed(1)),
                          )
                        }
                      >
                        Move {lane.label} end later
                      </button>
                    </div>
                  ))
              : null}
          </div>
        </div>
      </div>

      <div className="button-row wrap studio-waveform-range-controls">
        <button
          type="button"
          className="button secondary"
          onClick={() =>
            onRangeChange({
              start: clamp(Number((range.start - 1).toFixed(1)), 0, range.end),
              end: range.end,
            })
          }
        >
          Set range start
        </button>
        <button
          type="button"
          className="button secondary"
          onClick={() =>
            onRangeChange({
              start: range.start,
              end: clamp(Number((range.end + 1).toFixed(1)), range.start, durationSeconds),
            })
          }
        >
          Set range end
        </button>
      </div>
    </section>
  );
}
