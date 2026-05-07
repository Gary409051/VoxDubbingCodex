import type { TranslationKey } from "../../i18n/translations";
import type { WorkspaceJobView } from "../../types";

type Props = {
  job: WorkspaceJobView;
  t: (key: TranslationKey) => string;
};

export function StudioContextRail({ job, t }: Props) {
  return (
    <aside className="studio-context-rail">
      <div className="panel stack compact">
        <p className="eyebrow">{t("studioContextTitle")}</p>
        <strong>{job.target_language.toUpperCase()}</strong>
        <span>{`${t("studioContextSegments")}: ${job.segment_count}`}</span>
        <span>{`${t("studioContextSpeakers")}: ${job.speaker_count}`}</span>
      </div>
    </aside>
  );
}
