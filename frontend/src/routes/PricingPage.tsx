import { Link, useLocation } from "react-router-dom";

import { useI18n } from "../i18n/I18nProvider";
import { readSafeReturnTo } from "../lib/returnTo";

function formatMoney(amount: number, currency: string, locale: string) {
  return new Intl.NumberFormat(locale, {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(amount);
}

export function PricingPage() {
  const location = useLocation();
  const { locale, t } = useI18n();
  const returnTo = readSafeReturnTo(location.search);
  const currency = "USD";
  const basePrice = formatMoney(1.79, currency, locale);
  const clonePrice = formatMoney(3.99, currency, locale);
  const starterPay = formatMoney(15, currency, locale);
  const starterCredits = formatMoney(16.5, currency, locale);
  const creatorPay = formatMoney(49, currency, locale);
  const creatorCredits = formatMoney(56, currency, locale);
  const studioPay = formatMoney(99, currency, locale);
  const studioCredits = formatMoney(118, currency, locale);

  return (
    <div className="stack pricing-page">
      <section className="hero">
        <div className="pricing-hero">
          {returnTo ? (
            <Link className="context-return-link" to={returnTo}>
              {t("backToCurrentJob")}
            </Link>
          ) : null}
          <div className="stack compact">
            <p className="eyebrow">{t("pricingHeroEyebrow")}</p>
            <h1>{t("pricingHeroTitle")}</h1>
            <p className="muted">{t("pricingHeroSubtitle")}</p>
          </div>
          <div className="actions">
            <Link to="/jobs/new" className="button primary">
              {t("pricingHeroPrimaryCta")}
            </Link>
            <a className="button secondary" href="#pricing-details">
              {t("pricingHeroSecondaryCta")}
            </a>
          </div>
          <div className="pricing-highlight-grid">
            <div className="pricing-highlight-card">
              <span className="eyebrow">{t("pricingHighlightBaseLabel")}</span>
              <strong>{basePrice}</strong>
              <span className="muted">{t("pricingHighlightBaseBody")}</span>
            </div>
            <div className="pricing-highlight-card">
              <span className="eyebrow">{t("pricingHighlightCloneLabel")}</span>
              <strong>{clonePrice}</strong>
              <span className="muted">{t("pricingHighlightCloneBody")}</span>
            </div>
            <div className="pricing-highlight-card">
              <span className="eyebrow">{t("pricingHighlightPreviewLabel")}</span>
              <strong>{t("pricingHighlightPreviewValue")}</strong>
              <span className="muted">{t("pricingHighlightPreviewBody")}</span>
            </div>
          </div>
        </div>
      </section>

      <section className="panel stack" id="pricing-details">
        <div className="stack compact">
          <h2>{t("pricingHowTitle")}</h2>
          <p className="muted">{t("pricingHowBody")}</p>
        </div>
        <div className="table-scroll">
          <table className="pricing-table">
            <thead>
              <tr>
                <th>{t("pricingTableItem")}</th>
                <th>{t("pricingTablePrice")}</th>
                <th>{t("pricingTableNotes")}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>{t("pricingTableStandardItem")}</td>
                <td>{`${basePrice} ${t("pricingPerDubbedMinute")}`}</td>
                <td>{t("pricingTableStandardNote")}</td>
              </tr>
              <tr>
                <td>{t("pricingTableCloneItem")}</td>
                <td>{`${clonePrice} ${t("pricingPerSpeaker")}`}</td>
                <td>{t("pricingTableCloneNote")}</td>
              </tr>
              <tr>
                <td>{t("pricingTablePreviewItem")}</td>
                <td>{t("pricingTablePreviewPrice")}</td>
                <td>{t("pricingTablePreviewNote")}</td>
              </tr>
              <tr>
                <td>{t("pricingTableCreditsItem")}</td>
                <td>{t("pricingTableCreditsPrice")}</td>
                <td>{t("pricingTableCreditsNote")}</td>
              </tr>
              <tr>
                <td>{t("pricingTableEnterpriseItem")}</td>
                <td>{t("pricingTableEnterprisePrice")}</td>
                <td>{t("pricingTableEnterpriseNote")}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="pricing-grid">
        <div className="panel stack">
          <div className="stack compact">
            <h2>{t("pricingCreditsTitle")}</h2>
            <p className="muted">{t("pricingCreditsBody")}</p>
          </div>
          <div className="pricing-pack-grid">
            <div className="pricing-pack-card">
              <strong>{t("pricingPackStarterTitle")}</strong>
              <p className="muted">{t("pricingPackStarterFit")}</p>
              <div className="summary-row">
                <span>{t("pricingPackPay")}</span>
                <strong>{starterPay}</strong>
              </div>
              <div className="summary-row">
                <span>{t("pricingPackReceive")}</span>
                <strong>{starterCredits}</strong>
              </div>
            </div>
            <div className="pricing-pack-card featured">
              <strong>{t("pricingPackCreatorTitle")}</strong>
              <p className="muted">{t("pricingPackCreatorFit")}</p>
              <div className="summary-row">
                <span>{t("pricingPackPay")}</span>
                <strong>{creatorPay}</strong>
              </div>
              <div className="summary-row">
                <span>{t("pricingPackReceive")}</span>
                <strong>{creatorCredits}</strong>
              </div>
            </div>
            <div className="pricing-pack-card">
              <strong>{t("pricingPackStudioTitle")}</strong>
              <p className="muted">{t("pricingPackStudioFit")}</p>
              <div className="summary-row">
                <span>{t("pricingPackPay")}</span>
                <strong>{studioPay}</strong>
              </div>
              <div className="summary-row">
                <span>{t("pricingPackReceive")}</span>
                <strong>{studioCredits}</strong>
              </div>
            </div>
          </div>
          <p className="muted">{t("pricingCreditsFootnote")}</p>
        </div>

        <div className="panel stack">
          <div className="stack compact">
            <h2>{t("pricingIncludedTitle")}</h2>
            <p className="muted">{t("pricingIncludedBody")}</p>
          </div>
          <div className="table-scroll">
            <table className="pricing-table compact">
              <thead>
                <tr>
                  <th>{t("pricingIncludedCapability")}</th>
                  <th>{t("pricingIncludedStandard")}</th>
                  <th>{t("pricingIncludedClone")}</th>
                  <th>{t("pricingIncludedCredits")}</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>{t("pricingIncludedSelective")}</td>
                  <td>{t("pricingYes")}</td>
                  <td>{t("pricingYes")}</td>
                  <td>{t("pricingYes")}</td>
                </tr>
                <tr>
                  <td>{t("pricingIncludedMatching")}</td>
                  <td>{t("pricingYes")}</td>
                  <td>{t("pricingYes")}</td>
                  <td>{t("pricingYes")}</td>
                </tr>
                <tr>
                  <td>{t("pricingIncludedPreview")}</td>
                  <td>{t("pricingYes")}</td>
                  <td>{t("pricingYes")}</td>
                  <td>{t("pricingYes")}</td>
                </tr>
                <tr>
                  <td>{t("pricingIncludedUnlock")}</td>
                  <td>{t("pricingYes")}</td>
                  <td>{t("pricingYes")}</td>
                  <td>{t("pricingYes")}</td>
                </tr>
                <tr>
                  <td>{t("pricingIncludedCloneVoice")}</td>
                  <td>{t("pricingNo")}</td>
                  <td>{t("pricingYes")}</td>
                  <td>{t("pricingYes")}</td>
                </tr>
                <tr>
                  <td>{t("pricingIncludedStoreCredits")}</td>
                  <td>{t("pricingNo")}</td>
                  <td>{t("pricingNo")}</td>
                  <td>{t("pricingYes")}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="pricing-grid">
        <div className="panel stack">
          <div className="stack compact">
            <h2>{t("pricingCloneTitle")}</h2>
            <p className="muted">{t("pricingCloneBody")}</p>
          </div>
          <div className="callout info">
            <strong>{`${t("pricingCloneChargeLabel")} ${clonePrice} ${t("pricingPerSpeaker")}`}</strong>
          </div>
          <ul className="pricing-list">
            <li>{t("pricingCloneBullet1")}</li>
            <li>{t("pricingCloneBullet2")}</li>
            <li>{t("pricingCloneBullet3")}</li>
          </ul>
        </div>

        <div className="panel stack">
          <div className="stack compact">
            <h2>{t("pricingEnterpriseTitle")}</h2>
            <p className="muted">{t("pricingEnterpriseBody")}</p>
          </div>
          <ul className="pricing-list">
            <li>{t("pricingEnterpriseBullet1")}</li>
            <li>{t("pricingEnterpriseBullet2")}</li>
            <li>{t("pricingEnterpriseBullet3")}</li>
          </ul>
          <div className="actions">
            <Link to="/jobs/new" className="button secondary">
              {t("pricingEnterpriseCta")}
            </Link>
          </div>
        </div>
      </section>

      <section className="panel stack">
        <div className="stack compact">
          <h2>{t("pricingFaqTitle")}</h2>
          <p className="muted">{t("pricingFaqBody")}</p>
        </div>
        <div className="faq-grid">
          <div className="faq-card">
            <strong>{t("pricingFaq1Q")}</strong>
            <p className="muted">{t("pricingFaq1A")}</p>
          </div>
          <div className="faq-card">
            <strong>{t("pricingFaq2Q")}</strong>
            <p className="muted">{t("pricingFaq2A")}</p>
          </div>
          <div className="faq-card">
            <strong>{t("pricingFaq3Q")}</strong>
            <p className="muted">{t("pricingFaq3A")}</p>
          </div>
          <div className="faq-card">
            <strong>{t("pricingFaq4Q")}</strong>
            <p className="muted">{t("pricingFaq4A")}</p>
          </div>
          <div className="faq-card">
            <strong>{t("pricingFaq5Q")}</strong>
            <p className="muted">{t("pricingFaq5A")}</p>
          </div>
          <div className="faq-card">
            <strong>{t("pricingFaq6Q")}</strong>
            <p className="muted">{t("pricingFaq6A")}</p>
          </div>
        </div>
        <p className="muted">{t("pricingFootnote")}</p>
      </section>
    </div>
  );
}
