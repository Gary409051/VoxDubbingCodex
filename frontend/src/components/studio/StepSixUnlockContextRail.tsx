import { useI18n } from "../../i18n/I18nProvider";

type Props = {
  amountDueLabel: string;
  paymentStatus: string;
  unlockStatus: string;
  exportReady: boolean;
  fullResultUnlocked: boolean;
  checkoutReference?: string | null;
};

export function StepSixUnlockContextRail({
  amountDueLabel,
  paymentStatus,
  unlockStatus,
  exportReady,
  fullResultUnlocked,
  checkoutReference,
}: Props) {
  const { t } = useI18n();

  return (
    <div className="stack">
      <div className="panel stack compact">
        <p className="eyebrow">{t("studioUnlockContextTitle")}</p>
        <div className="summary-row">
          <span>{t("paymentStatus")}</span>
          <strong>{paymentStatus}</strong>
        </div>
        <div className="summary-row">
          <span>{t("unlockStatus")}</span>
          <strong>{unlockStatus}</strong>
        </div>
        <div className="summary-row">
          <span>{t("quoteAmountDue")}</span>
          <strong>{amountDueLabel}</strong>
        </div>
        <div className="summary-row">
          <span>{t("reviewResultsUnlockExportLabel")}</span>
          <strong>
            {fullResultUnlocked
              ? exportReady
                ? t("exportReadyShort")
                : t("stateWaiting")
              : t("reviewResultsUnlockExportLocked")}
          </strong>
        </div>
        {checkoutReference ? (
          <div className="summary-row">
            <span>{t("checkoutReference")}</span>
            <strong>{checkoutReference}</strong>
          </div>
        ) : null}
        <p className="muted">
          {fullResultUnlocked
            ? exportReady
              ? t("exportReadyHint")
              : t("exportPreparingHint")
            : t("studioUnlockContextBody")}
        </p>
      </div>
    </div>
  );
}
