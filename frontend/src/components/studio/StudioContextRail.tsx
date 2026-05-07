import type { ReactNode } from "react";

import type { TranslationKey } from "../../i18n/translations";
import type { WorkspaceJobView } from "../../types";

type Props = {
  job: WorkspaceJobView;
  t: (key: TranslationKey) => string;
  children?: ReactNode;
};

export function StudioContextRail({ job, t, children }: Props) {
  if (children) {
    return <aside className="studio-context-rail">{children}</aside>;
  }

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
