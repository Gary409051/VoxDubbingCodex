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
  if (!onBack && !onSave && !onApprove) {
    return null;
  }

  return (
    <div className="studio-action-bar" role="toolbar" aria-label={t("studioActionsAriaLabel")}>
      {onBack ? (
        <button type="button" className="button secondary" onClick={onBack}>
          {backLabel ?? t("studioBack")}
        </button>
      ) : null}
      {onSave ? (
        <button type="button" className="button secondary" onClick={onSave} disabled={saveDisabled}>
          {saveLabel ?? t("studioSaveDraft")}
        </button>
      ) : null}
      {onApprove ? (
        <button type="button" className="button primary" onClick={onApprove} disabled={approveDisabled}>
          {approveLabel ?? t("studioApproveContinue")}
        </button>
      ) : null}
    </div>
  );
}
