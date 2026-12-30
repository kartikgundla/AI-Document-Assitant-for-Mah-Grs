// Renders the right-hand Q&A and page-linked Summary panel inside the Workspace screen.
// Supports optimistic message sending (<100ms), delayed loaders (>300ms), and suggested questions.
// Connects clickable citation chips directly to the PDF viewer and supports English/Marathi UI text.

import { useEffect, useRef, useState } from 'react';
import { ArrowUp, BookOpen } from 'lucide-react';
import AnswerCard from './AnswerCard';
import { t } from '../i18n';

export default function ChatPanel({
  lang,
  activeGr,
  messages,
  isThinking,
  activeCitationKey,
  onSelectCitation,
  registerChipRef,
  onSendQuestion,
  panelMode,
  onChangePanelMode,
  summaryPoints,
  onJumpToPage,
  onRetry,
}) {
  const [input, setInput] = useState('');
  const [showLoader, setShowLoader] = useState(false);
  const threadEndRef = useRef(null);
  const inputRef = useRef(null);

  // Per DESIGN.md: do not show a loader for responses faster than ~300ms
  useEffect(() => {
    if (!isThinking) {
      const hideTimer = setTimeout(() => setShowLoader(false), 0);
      return () => clearTimeout(hideTimer);
    }
    const timer = setTimeout(() => setShowLoader(true), 300);
    return () => clearTimeout(timer);
  }, [isThinking]);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, showLoader, panelMode]);

  const handleSubmit = (e) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isThinking) return;
    // Optimistic UI: clear input immediately and keep focus in the box
    setInput('');
    inputRef.current?.focus();
    onSendQuestion(trimmed);
  };

  const handleSuggestion = (q) => {
    if (isThinking) return;
    if (panelMode !== 'chat') onChangePanelMode('chat');
    inputRef.current?.focus();
    onSendQuestion(q);
  };

  return (
    <aside className="chat-pane" aria-label={t(lang, 'askThisGr')}>
      <div className="chat-header">
        <div className="chat-header-top">
          <div>
            <h2 className="chat-title">{t(lang, 'askThisGr')}</h2>
            <p className="chat-subtitle tabular-nums">
              {activeGr?.short_title} · {activeGr?.gr_number}
            </p>
          </div>
          <div className="segmented-control" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={panelMode === 'chat'}
              className={`segment-btn ${panelMode === 'chat' ? 'is-selected' : ''}`}
              onClick={() => onChangePanelMode('chat')}
            >
              {t(lang, 'chatTab')}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={panelMode === 'summary'}
              className={`segment-btn ${panelMode === 'summary' ? 'is-selected' : ''}`}
              onClick={() => onChangePanelMode('summary')}
            >
              {t(lang, 'summaryTab')}
            </button>
          </div>
        </div>
      </div>

      {panelMode === 'summary' ? (
        <div className="summary-body">
          <p className="summary-banner">{t(lang, 'summaryBanner')}</p>
          <ul className="summary-points-list">
            {summaryPoints.map((pt, idx) => (
              <li key={idx} className="summary-point-card">
                <p className="summary-point-text">{pt.text}</p>
                <button
                  type="button"
                  className="citation-chip"
                  onClick={() => onJumpToPage(pt.page)}
                >
                  <BookOpen size={13} />
                  <span>p.{pt.page}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <>
          <div className="chat-thread">
            {messages.length === 0 ? (
              <div className="chat-fresh-start">
                {activeGr?.suggested_questions?.length > 0 && (
                  <div className="chat-suggestions">
                    {activeGr.suggested_questions.slice(0, 3).map((q) => (
                      <button
                        key={q}
                        type="button"
                        className="suggestion-chip"
                        onClick={() => handleSuggestion(q)}
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                )}
                <div className="chat-empty-state">
                  <p>
                    {t(lang, 'emptyChatLead', { title: activeGr?.short_title })}
                  </p>
                  <p className="chat-empty-sub">{t(lang, 'emptyChatSub')}</p>
                </div>
              </div>
            ) : (
              <>
                {messages.map((msg) => (
                  <AnswerCard
                    key={msg.id}
                    lang={lang}
                    message={msg}
                    activeCitationKey={activeCitationKey}
                    onSelectCitation={onSelectCitation}
                    registerChipRef={registerChipRef}
                    onRetry={onRetry}
                  />
                ))}

                {showLoader && (
                  <div className="chat-row chat-row-assistant">
                    <div className="chat-bubble-assistant is-thinking" aria-live="polite">
                      <span className="dot" />
                      <span className="dot" />
                      <span className="dot" />
                    </div>
                  </div>
                )}

                {!isThinking && activeGr?.suggested_questions?.length > 0 && (
                  <div className="chat-suggestions">
                    {activeGr.suggested_questions.slice(0, 3).map((q) => (
                      <button
                        key={q}
                        type="button"
                        className="suggestion-chip"
                        onClick={() => handleSuggestion(q)}
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                )}
              </>
            )}
            <div ref={threadEndRef} />
          </div>

          <form className="chat-composer-wrap" onSubmit={handleSubmit}>
            <div className="chat-composer">
              <input
                ref={inputRef}
                type="text"
                className="chat-input"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder={t(lang, 'askPlaceholder')}
                aria-label={t(lang, 'askPlaceholder')}
              />
              <button
                type="submit"
                className="chat-send-btn"
                disabled={!input.trim() || isThinking}
                aria-label={t(lang, 'sendQuestion')}
              >
                <ArrowUp size={17} />
              </button>
            </div>
            <p className="chat-disclaimer">{t(lang, 'groundingNote')}</p>
          </form>
        </>
      )}
    </aside>
  );
}
