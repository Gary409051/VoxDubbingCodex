import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import {
  completeCreditPackCheckout,
  getCreditWallet,
  getCurrentCreditPackCheckout,
  listCreditPacks,
  startCreditPackCheckout,
} from "../api/client";
import { useI18n } from "../i18n/I18nProvider";
import { setStoredAccountKey } from "../lib/accountSession";
import type { CreditPackCheckoutView, CreditPackView, CreditWalletView } from "../types";

function formatMoney(amount: number, currency: string, locale: string) {
  return new Intl.NumberFormat(locale, {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(amount);
}

export function WalletPage() {
  const { locale, t } = useI18n();
  const { accountKey = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const [wallet, setWallet] = useState<CreditWalletView | null>(null);
  const [creditPacks, setCreditPacks] = useState<CreditPackView[]>([]);
  const [activeCheckout, setActiveCheckout] = useState<CreditPackCheckoutView | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        setStoredAccountKey(accountKey);
        const [nextWallet, nextPacks, nextCheckout] = await Promise.all([
          getCreditWallet(accountKey, "USD"),
          listCreditPacks(),
          getCurrentCreditPackCheckout(accountKey),
        ]);
        if (!cancelled) {
          setWallet(nextWallet);
          setCreditPacks(nextPacks);
          setActiveCheckout(nextCheckout);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Failed to load wallet.");
        }
      }
    };
    if (accountKey) {
      void load();
    }
    return () => {
      cancelled = true;
    };
  }, [accountKey]);

  useEffect(() => {
    const checkoutState = searchParams.get("checkout");
    const paymentId = searchParams.get("payment_id");
    if (!checkoutState) {
      return;
    }
    if (checkoutState === "cancelled") {
      setMessage(t("checkoutCancelled"));
      const next = new URLSearchParams(searchParams);
      next.delete("checkout");
      next.delete("payment_id");
      next.delete("session_id");
      setSearchParams(next, { replace: true });
      return;
    }
    if (checkoutState === "success" && paymentId && !pending) {
      setPending(true);
      void completeCreditPackCheckout(accountKey, paymentId)
        .then((updatedWallet) => {
          setWallet(updatedWallet);
          setActiveCheckout(null);
          setMessage(t("walletTopUpSaved"));
        })
        .catch((checkoutError) => {
          setError(checkoutError instanceof Error ? checkoutError.message : "Failed to complete credit pack payment.");
        })
        .finally(() => {
          setPending(false);
          const next = new URLSearchParams(searchParams);
          next.delete("checkout");
          next.delete("payment_id");
          next.delete("session_id");
          setSearchParams(next, { replace: true });
        });
    }
  }, [accountKey, pending, searchParams, setSearchParams, t]);

  async function handleBuyPack(pack: CreditPackView) {
    setPending(true);
    setMessage(null);
    try {
      const checkout = await startCreditPackCheckout(accountKey, pack.pack_id);
      setActiveCheckout(checkout);
      setMessage(checkout.message);
    } catch (checkoutError) {
      setError(checkoutError instanceof Error ? checkoutError.message : "Failed to start credit pack checkout.");
    } finally {
      setPending(false);
    }
  }

  async function handleConfirmPendingCheckout() {
    if (!activeCheckout) return;
    setPending(true);
    setMessage(null);
    try {
      const updatedWallet = await completeCreditPackCheckout(accountKey, activeCheckout.payment_id);
      setWallet(updatedWallet);
      setActiveCheckout(null);
      setMessage(t("walletTopUpSaved"));
    } catch (checkoutError) {
      setError(checkoutError instanceof Error ? checkoutError.message : "Failed to complete credit pack payment.");
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="workspace-grid">
      <div className="panel stack">
        <h1>{t("walletTitle")}</h1>
        <div className="summary-row">
          <span>{t("accountKeyLabel")}</span>
          <strong>{accountKey}</strong>
        </div>
        <div className="summary-row">
          <span>{t("walletBalance")}</span>
          <strong>{wallet ? formatMoney(wallet.balance, wallet.currency, locale) : "—"}</strong>
        </div>
        {message ? <span className="success-text">{message}</span> : null}
        {error ? <span className="error-text">{error}</span> : null}

        <div className="stack">
          <strong>{t("creditPacksTitle")}</strong>
          {creditPacks.map((pack) => (
            <div className="summary-row" key={pack.pack_id}>
              <span>
                {pack.label} ({pack.credit_amount})
              </span>
              <button className="button secondary" onClick={() => void handleBuyPack(pack)} disabled={pending}>
                {pending ? "Working..." : `${t("buyPack")} ${formatMoney(pack.price, pack.currency, locale)}`}
              </button>
            </div>
          ))}
        </div>

        {activeCheckout?.checkout_url ? (
          <div className="stack">
            <a className="button secondary" href={activeCheckout.checkout_url} target="_blank" rel="noreferrer">
              {t("openCheckout")}
            </a>
            <button className="button secondary" onClick={() => void handleConfirmPendingCheckout()} disabled={pending}>
              {pending ? "Working..." : t("confirmPackPayment")}
            </button>
          </div>
        ) : null}
      </div>

      <aside className="panel stack">
        <h2>{t("walletHistory")}</h2>
        {wallet?.ledger_entries.length ? (
          wallet.ledger_entries.map((entry) => (
            <div className="summary-row" key={entry.entry_id}>
              <span>{entry.entry_type}</span>
              <strong>{formatMoney(entry.amount, wallet.currency, locale)}</strong>
            </div>
          ))
        ) : (
          <p className="muted">{t("walletNoActivity")}</p>
        )}
        <Link className="button secondary" to={`/accounts/${encodeURIComponent(accountKey)}`}>
          {t("accountOpen")}
        </Link>
        <Link className="button secondary" to="/jobs/new">
          {t("navNewJob")}
        </Link>
      </aside>
    </section>
  );
}
