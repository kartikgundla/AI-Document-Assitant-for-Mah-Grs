import { useEffect, useRef, useState } from 'react';
import { ArrowUp, BookOpen, Sparkles } from 'lucide-react';
import AnswerCard from './AnswerCard';

export default function ChatPanel({
  activeGr,
  messages,
  isThinking,
  activeCitationKey,
  onSelectCitation,
  onSendQuestion,
  panelMode,
  onChangePanelMode,
  summaryPoints,
  onJumpToPage,
}) {
  const [input, setInput] = useState('');
  const threadEndRef = useRef(null);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isThinking, panelMode]);

  const handleSubmit = (e) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isThinking) return;
    setInput('');
    onSendQuestion(trimmed);
  };

  const handleSuggestion = (q) => {
    if (isThinking) return;
    if (panelMode !== 'chat') onChangePanelMode('chat');
    onSendQuestion(q);
  };

  return (
    <aside className="chat-pane">
      {/* Header */}
      <div className="chat-header">
        <div className="chat-header-top">
          <div>
            <h2 className="chat-title">Ask this GR</h2>
            <p className="chat-subtitle">
              {activeGr?.short_title} · {activeGr?.gr_number}
            </p>
          </div>
          <div className="chat-mode-switch" role="tablist">
            <button
              type="button"
              className={`mode-tab ${panelMode === 'chat' ? 'is-active' : ''}`}
              onClick={() => onChangePanelMode('chat')}
            >
              Chat
            </button>
            <button
              type="button"
              className={`mode-tab ${panelMode === 'summary' ? 'is-active' : ''}`}
              onClick={() => onChangePanelMode('summary')}
            >
              Summary
            </button>
          </div>
        </div>
      </div>

      {panelMode === 'summary' ? (
        <div className="summary-body">
          <div className="summary-banner">
            <Sparkles size={15} />
            <span>Page-linked key points extracted from this GR</span>
          </div>
          <ul className="summary-points-list">
            {summaryPoints.map((pt, idx) => (
              <li key={idx} className="summary-point-card">
                <p className="summary-point-text">{pt.text}</p>
                <button
                  type="button"
                  className="citation-pill"
                  onClick={() => onJumpToPage(pt.page)}
                >
                  <BookOpen size={12} />
                  <span>p.{pt.page}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <>
          {/* Chat Messages */}
          <div className="chat-thread">
            {messages.length === 0 ? (
              <div className="chat-empty-state">
                <p>
                  Ask anything about <strong>{activeGr?.short_title}</strong> in English or Marathi.
                </p>
                <p className="chat-empty-sub">
                  Answers cite the exact GR page and highlight the source passage on the PDF.
                </p>
              </div>
            ) : (
              messages.map((msg) => (
                <AnswerCard
                  key={msg.id}
                  message={msg}
                  activeCitationKey={activeCitationKey}
                  onSelectCitation={onSelectCitation}
                />
              ))
            )}

            {isThinking && (
              <div className="chat-row chat-row-assistant">
                <div className="chat-bubble-assistant is-thinking">
                  <span className="dot" />
                  <span className="dot" />
                  <span className="dot" />
                </div>
              </div>
            )}
            <div ref={threadEndRef} />
          </div>

          {/* Suggested Prompts */}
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

          {/* Input Box */}
          <form className="chat-composer-wrap" onSubmit={handleSubmit}>
            <div className="chat-composer">
              <input
                type="text"
                className="chat-input"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask a question about this GR"
                aria-label="Ask a question about this GR"
              />
              <button
                type="submit"
                className="chat-send-btn"
                disabled={!input.trim() || isThinking}
                aria-label="Send question"
              >
                <ArrowUp size={17} />
              </button>
            </div>
            <p className="chat-disclaimer">
              Answers should be grounded in the selected GR and cite the source page.
            </p>
          </form>
        </>
      )}
    </aside>
  );
}
