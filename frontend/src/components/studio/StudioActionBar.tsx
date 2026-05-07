import type { TranslationKey } from "../../i18n/translations";

type Props = {
  t: (key: TranslationKey) => string;
  backLabel?: string;
  saveLabel?: string;
  approveLabel?: string;
  saveDisabled?: boolean;
  approveDisabled?: boolean;
  onBack?: () => void;
  onSave?: () => void;
  onApprove?: () => void;
};

export function StudioActionBar({
  t,
  backLabel,
  saveLabel,
  approveLabel,
  saveDisabled = false,
  approveDisabled = false,
  onBack,
  onSave,
  onApprove,
}: Props) {
  return (
    <div className="studio-action-bar" role="toolbar" aria-label={t("studioActionsAriaLabel")}>
      <button type="button" className="button secondary" onClick={onBack}>
        {backLabel ?? t("studioBack")}
      </button>
      <button type="button" className="button secondary" onClick={onSave} disabled={saveDisabled}>
        {saveLabel ?? t("studioSaveDraft")}
      </button>
      <button type="button" className="button primary" onClick={onApprove} disabled={approveDisabled}>
        {approveLabel ?? t("studioApproveContinue")}
      </button>
    </div>
  );
}
