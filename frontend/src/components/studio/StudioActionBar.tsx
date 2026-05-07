import type { TranslationKey } from "../../i18n/translations";

type Props = {
  t: (key: TranslationKey) => string;
};

export function StudioActionBar({ t }: Props) {
  return (
    <div className="studio-action-bar" role="toolbar" aria-label={t("studioActionsAriaLabel")}>
      <button type="button" className="button secondary">
        {t("studioBack")}
      </button>
      <button type="button" className="button secondary">
        {t("studioSaveDraft")}
      </button>
      <button type="button" className="button primary">
        {t("studioApproveContinue")}
      </button>
    </div>
  );
}
