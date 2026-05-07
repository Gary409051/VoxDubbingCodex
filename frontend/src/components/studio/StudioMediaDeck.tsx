import type { TranslationKey } from "../../i18n/translations";

type Props = {
  showTtsPlayer: boolean;
  t: (key: TranslationKey) => string;
};

export function StudioMediaDeck({ showTtsPlayer, t }: Props) {
  return (
    <section className="studio-media-deck" aria-label={t("studioMediaAriaLabel")}>
      <div className="studio-player-card panel stack">
        <div className="studio-player-header">
          <strong>{t("studioOriginalAudio")}</strong>
          <span className="muted">{t("studioWaveformPlaceholder")}</span>
        </div>
        <div className="waveform-placeholder" aria-hidden="true" />
      </div>

      {showTtsPlayer ? (
        <div className="studio-player-card panel stack">
          <div className="studio-player-header">
            <strong>{t("studioGeneratedAudio")}</strong>
            <span className="muted">{t("studioExclusivePlaybackNote")}</span>
          </div>
          <div className="waveform-placeholder secondary" aria-hidden="true" />
        </div>
      ) : null}
    </section>
  );
}
