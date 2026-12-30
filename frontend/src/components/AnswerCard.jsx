// Renders a single user question or grounded assistant answer card inside the chat thread.
// Uses Noto Serif for readable answer prose, green badges strictly for verified GR checks, and Neel chips for clickable citations.
// Hovering a citation chip previews the cited passage, and clicking jumps to the page and highlights it.

import { CheckCircle2, Info } from 'lucide-react';
import { t } from '../i18n';
import { RotateCcw } from 'lucide-react';

export default function AnswrCard({
  lang,
  message,
  activeCitationKey,
  onSelectCitation,
  registerChipRef,
  onRetry,
}) {
  if (message.role === 'user') {
    return (
      <div className="chat-row chat-row-user">
        <div className="chat-bubble-user">{message.text}</div>
      </div>
    );
  }

  if (message.status === 'error') {
    return (
      <div className="chat-row chat-row-assistant">
        <div className="chat-bubble-assistant is-error" role="alert">
          <strong>{t(lang, 'errorTitle')}</strong>
          <p className="answer-not-found-hint">{message.text}</p>
          {message.question && (
            <button type="button" className="secondary-btn" onClick={() => onRetry(message)}>
              <RotateCcw size={14} />
              <span>{t(lang, 'retryBtn')}</span>
            </button>
          )}
        </div>
      </div>
    );
  }

  if (message.status === 'not_found') {
    return (
      <div className="chat-row chat-row-assistant">
        <div className="chat-bubble-assistant is-not-found">
          <div className="caution-badge">
            <Info size={14} />
            <span>{t(message.language || lang, 'notFoundTitle')}</span>
          </div>
          <p className="answer-not-found-hint">{t(message.language || lang, 'notFoundHint')}</p>
        </div>
      </div>
    );
  }

  const paragraphs = (message.text || '').split('\n\n').filter(Boolean);
  const hasVerified =
    Array.isArray(message.citations) &&
    message.citations.some((c) => c.verified);

  return (
    <div className="chat-row chat-row-assistant">
      <div className="chat-bubble-assistant">
        {hasVerified && (
          <div className="verified-badge">
            <CheckCircle2 size={14} />
            <span>{t(lang, 'verifiedBadge')}</span>
          </div>
        )}

        <div className="answer-prose">
          {paragraphs.map((para, i) => (
            <p key={i} className="answer-paragraph">
              {para}
            </p>
          ))}
        </div>

        {Array.isArray(message.citations) && message.citations.length > 0 && (
          <div className="citation-chips-row">
            {message.citations.map((cit, idx) => {
              const citKey = `${message.id}-${cit.page}-${idx}`;
              const isSelected = activeCitationKey === citKey;
              return (
                <div key={citKey} className="citation-chip-wrap">
                  <button
                    ref={(el) => registerChipRef?.(citKey, el)}
                    type="button"
                    className={`citation-chip ${isSelected ? 'is-active' : ''}`}
                    onClick={() => onSelectCitation(cit, citKey)}
                    aria-pressed={isSelected}
                  >
                    p.{cit.page}
                  </button>
                  {cit.quote && (
                    <div className="citation-preview-popover" role="tooltip">
                      <span className="citation-preview-page tabular-nums">
                        p.{cit.page}
                      </span>
                      <p className="citation-preview-quote">{cit.quote}</p>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
