export default function AnswerCard({ message, activeCitationKey, onSelectCitation }) {
  if (message.role === 'user') {
    return (
      <div className="chat-row chat-row-user">
        <div className="chat-bubble-user">{message.text}</div>
      </div>
    );
  }

  if (message.status === 'not_found') {
    return (
      <div className="chat-row chat-row-assistant">
        <div className="chat-bubble-assistant is-not-found">
          <p className="answer-paragraph">
            Information not found in the provided GRs.
          </p>
          <p className="answer-not-found-hint">
            Try asking about the institution, Academic Year extension, court reference, terms &amp; conditions, or digital signature in this resolution.
          </p>
        </div>
      </div>
    );
  }

  const paragraphs = (message.text || '').split('\n\n').filter(Boolean);

  return (
    <div className="chat-row chat-row-assistant">
      <div className="chat-bubble-assistant">
        {paragraphs.map((para, i) => (
          <p key={i} className="answer-paragraph">
            {para}
          </p>
        ))}

        {Array.isArray(message.citations) && message.citations.length > 0 && (
          <div className="citation-pills-row">
            {message.citations.map((cit, idx) => {
              const citKey = `${message.id}-${cit.page}-${idx}`;
              const isSelected = activeCitationKey === citKey;
              return (
                <button
                  key={citKey}
                  type="button"
                  className={`citation-pill ${isSelected ? 'is-active' : ''}`}
                  onClick={() => onSelectCitation(cit, citKey)}
                  title={`Jump to page ${cit.page}: "${cit.quote}"`}
                >
                  p.{cit.page} · ¶{cit.paragraph || idx + 1}
                </button>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
