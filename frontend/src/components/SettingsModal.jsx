// Renders the Claude-style Settings overlay dialog with category navigation and four preferences.
// Lets the user switch theme (System, Light, Dark), language (English, Marathi), and text size.
// Also provides a Clear GR history button with inline confirmation feedback and Escape-key closing.

import { useEffect, useState } from 'react';
import { Trash2, X } from 'lucide-react';
import { t } from '../i18n';

export default function SettingsModal({
  isOpen,
  onClose,
  settings,
  onUpdateSetting,
  recentCount,
  onClearHistory,
}) {
  const [historyClearedMsg, setHistoryClearedMsg] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const lang = settings.language;

  const handleClear = () => {
    onClearHistory();
    setHistoryClearedMsg(true);
  };

  return (
    <div
      className="settings-backdrop"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-labelledby="settings-modal-title"
    >
      <div className="settings-modal" onClick={(e) => e.stopPropagation()}>
        <div className="settings-modal-header">
          <h2 id="settings-modal-title" className="settings-modal-title">
            {t(lang, 'settingsTitle')}
          </h2>
          <button
            type="button"
            className="icon-control-btn"
            onClick={onClose}
            aria-label={t(lang, 'close')}
          >
            <X size={18} />
          </button>
        </div>

        <div className="settings-modal-body">
          {/* Four preferences in a clean single-column layout */}
          <div className="settings-content">
            {/* 1. Theme Switch */}
            <div className="settings-row">
              <div className="settings-row-info">
                <div className="settings-row-title">
                  {t(lang, 'settingsAppearanceTitle')}
                </div>
                <div className="settings-row-desc">
                  {t(lang, 'settingsAppearanceDesc')}
                </div>
              </div>
              <div className="segmented-control" role="radiogroup" aria-label={t(lang, 'settingsAppearanceTitle')}>
                {[
                  { value: 'system', label: t(lang, 'themeSystem') },
                  { value: 'light', label: t(lang, 'themeLight') },
                  { value: 'dark', label: t(lang, 'themeDark') },
                ].map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    role="radio"
                    aria-checked={settings.theme === opt.value}
                    className={`segment-btn ${
                      settings.theme === opt.value ? 'is-selected' : ''
                    }`}
                    onClick={() => onUpdateSetting('theme', opt.value)}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            {/* 2. Interface Language */}
            <div className="settings-row">
              <div className="settings-row-info">
                <div className="settings-row-title">
                  {t(lang, 'settingsLanguageTitle')}
                </div>
                <div className="settings-row-desc">
                  {t(lang, 'settingsLanguageDesc')}
                </div>
              </div>
              <div className="segmented-control" role="radiogroup" aria-label={t(lang, 'settingsLanguageTitle')}>
                {[
                  { value: 'en', label: t(lang, 'langEn') },
                  { value: 'mr', label: t(lang, 'langMr') },
                ].map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    role="radio"
                    aria-checked={settings.language === opt.value}
                    className={`segment-btn ${
                      settings.language === opt.value ? 'is-selected' : ''
                    }`}
                    onClick={() => onUpdateSetting('language', opt.value)}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            {/* 3. Text Size */}
            <div className="settings-row">
              <div className="settings-row-info">
                <div className="settings-row-title">
                  {t(lang, 'settingsTextSizeTitle')}
                </div>
                <div className="settings-row-desc">
                  {t(lang, 'settingsTextSizeDesc')}
                </div>
              </div>
              <div className="segmented-control" role="radiogroup" aria-label={t(lang, 'settingsTextSizeTitle')}>
                {[
                  { value: 'small', label: t(lang, 'sizeSmall') },
                  { value: 'default', label: t(lang, 'sizeDefault') },
                  { value: 'large', label: t(lang, 'sizeLarge') },
                ].map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    role="radio"
                    aria-checked={settings.textSize === opt.value}
                    className={`segment-btn ${
                      settings.textSize === opt.value ? 'is-selected' : ''
                    }`}
                    onClick={() => onUpdateSetting('textSize', opt.value)}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            {/* 4. Clear GR History */}
            <div className="settings-row is-last">
              <div className="settings-row-info">
                <div className="settings-row-title">
                  {t(lang, 'settingsHistoryTitle')}
                </div>
                <div className="settings-row-desc">
                  {t(lang, 'settingsHistoryDesc')}
                </div>
                {historyClearedMsg && recentCount === 0 && (
                  <p className="settings-status-note">
                    {t(lang, 'historyCleared')}
                  </p>
                )}
              </div>
              <button
                type="button"
                className="danger-control-btn"
                onClick={handleClear}
                disabled={recentCount === 0}
              >
                <Trash2 size={15} />
                <span>{t(lang, 'clearHistoryBtn')}</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
