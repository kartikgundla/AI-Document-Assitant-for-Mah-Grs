// Coordinates the split PDF-left and Chat-right workspace for an opened Government Resolution.
// Holds per-GR conversation state, active page, citation highlights, and quick GR search in the top bar.
// Handles Escape key interactions to clear citation focus and return keyboard focus to the clicked chip.

import { useEffect, useRef, useState } from 'react';
import { Download, FileText, Search } from 'lucide-react';
import PdfViewer from '../components/PdfViewer';
import ChatPanel from '../components/ChatPanel';
import { askGrQuestion, searchGrs, summarizeGr } from '../api';
import { t } from '../i18n';

export default function WorkspacePage({
  lang,
  allGrs,
  openTabIds,
  activeGrId,
  messagesByGr,
  setMessagesByGr,
  onSelectTab,
  onCloseTab,
  onOpenGrFromSearch,
}) {
  const activeGr = allGrs.find((g) => g.gr_id === activeGrId) || allGrs[0];
  const openTabs = openTabIds
    .map((id) => allGrs.find((g) => g.gr_id === id))
    .filter(Boolean);

  const [pageByGr, setPageByGr] = useState({});
  const [citationByGr, setCitationByGr] = useState({});
  const [citationKeyByGr, setCitationKeyByGr] = useState({});
  const [customPdfByGr, setCustomPdfByGr] = useState({});
  const [summaryByGr, setSummaryByGr] = useState({});

  const [isThinking, setIsThinking] = useState(false);
  const [panelMode, setPanelMode] = useState('chat');
  const [mobilePdfOpen, setMobilePdfOpen] = useState(false);

  const [quickQuery, setQuickQuery] = useState('');
  const [quickOpen, setQuickOpen] = useState(false);
  const [quickResults, setQuickResults] = useState([]);
  const quickSearchRef = useRef(null);
  const chipRefs = useRef({});
  const lastClickedChipKey = useRef(null);

  const currentPage = pageByGr[activeGr.gr_id] || 1;
  const activeCitation = citationByGr[activeGr.gr_id] || null;
  const activeCitationKey = citationKeyByGr[activeGr.gr_id] || null;
  const messages = messagesByGr[activeGr.gr_id] || [];

  const registerChipRef = (key, el) => {
    if (el) chipRefs.current[key] = el;
  };

  // Esc closes mobile PDF drawer / clears active citation and returns focus to the chip
  useEffect(() => {
    const handleEsc = (e) => {
      if (e.key !== 'Escape') return;
      if (quickOpen) {
        setQuickOpen(false);
        return;
      }
      if (mobilePdfOpen) {
        setMobilePdfOpen(false);
      }
      if (citationByGr[activeGr.gr_id]) {
        setCitationByGr((prev) => ({ ...prev, [activeGr.gr_id]: null }));
        setCitationKeyByGr((prev) => ({ ...prev, [activeGr.gr_id]: null }));
      }
      const key = lastClickedChipKey.current;
      if (key && chipRefs.current[key]) {
        chipRefs.current[key].focus();
      }
    };
    window.addEventListener('keydown', handleEsc);
    return () => window.removeEventListener('keydown', handleEsc);
  }, [activeGr.gr_id, citationByGr, mobilePdfOpen, quickOpen]);

  // Quick search filter
  useEffect(() => {
    if (!quickOpen) return;
    let cancelled = false;
    searchGrs({ query: quickQuery }).then((res) => {
      if (!cancelled) setQuickResults(res);
    });
    return () => {
      cancelled = true;
    };
  }, [quickQuery, quickOpen]);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (quickSearchRef.current && !quickSearchRef.current.contains(e.target)) {
        setQuickOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    if (panelMode !== 'summary') return;
    if (summaryByGr[activeGr.gr_id]) return;
    summarizeGr(activeGr.gr_id).then((res) => {
      setSummaryByGr((prev) => ({ ...prev, [activeGr.gr_id]: res.points || [] }));
    });
  }, [panelMode, activeGr.gr_id, summaryByGr]);

  const handlePageChange = (newPage) => {
    setPageByGr((prev) => ({ ...prev, [activeGr.gr_id]: newPage }));
  };

  const handleSelectCitation = (cit, citKey) => {
    lastClickedChipKey.current = citKey;
    setMobilePdfOpen(true);
    setPageByGr((prev) => ({ ...prev, [activeGr.gr_id]: cit.page }));
    setCitationByGr((prev) => ({ ...prev, [activeGr.gr_id]: cit }));
    setCitationKeyByGr((prev) => ({ ...prev, [activeGr.gr_id]: citKey }));
  };

  const handleClearCitation = () => {
    setCitationByGr((prev) => ({ ...prev, [activeGr.gr_id]: null }));
    setCitationKeyByGr((prev) => ({ ...prev, [activeGr.gr_id]: null }));
  };

  const handleSendQuestion = async (questionText) => {
    const grId = activeGr.gr_id;
    const userMsg = {
      id: `u-${Date.now()}`,
      role: 'user',
      text: questionText,
    };

    setMessagesByGr((prev) => ({
      ...prev,
      [grId]: [...(prev[grId] || []), userMsg],
    }));
    setIsThinking(true);

    const res = await askGrQuestion({ question: questionText, grId });
    const assistantId = `a-${Date.now()}`;

    const assistantMsg = {
      id: assistantId,
      role: 'assistant',
      status: res.status,
      language: res.language,
      text: res.status === 'error' ? res.message : res.answer,   // <- only this line changed
      citations: res.citations || [],
      question: questionText,
      userId: userMsg.id,
    };

    setMessagesByGr((prev) => ({
      ...prev,
      [grId]: [...(prev[grId] || []), assistantMsg],
    }));
    setIsThinking(false);

    if (res.status === 'ok' && res.citations?.length > 0) {
      const firstCit = res.citations[0];
      const key = `${assistantId}-${firstCit.page}-0`;
      lastClickedChipKey.current = key;
      setPageByGr((prev) => ({ ...prev, [grId]: firstCit.page }));
      setCitationByGr((prev) => ({ ...prev, [grId]: firstCit }));
      setCitationKeyByGr((prev) => ({ ...prev, [grId]: key }));
    }
  };

  const handleRetry = (failed) => {
      if (isThinking) return;
      const grId = activeGr.gr_id;
      // remove the failed question and its error, or the question appears twice
      setMessagesByGr((prev) => ({
        ...prev,
        [grId]: (prev[grId] || []).filter((m) => m.id !== failed.id && m.id !== failed.userId),
      }));
      handleSendQuestion(failed.question);
  };

  const handleUploadLocalPdf = (file) => {
    const url = URL.createObjectURL(file);
    setCustomPdfByGr((prev) => ({ ...prev, [activeGr.gr_id]: url }));
    setPageByGr((prev) => ({ ...prev, [activeGr.gr_id]: 1 }));
    setCitationByGr((prev) => ({ ...prev, [activeGr.gr_id]: null }));
  };

  const handleDownloadPdf = () => {
    const href = customPdfByGr[activeGr.gr_id] || activeGr.pdf_path;
    const link = document.createElement('a');
    link.href = href;
    link.download = `${activeGr.gr_id}.pdf`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="workspace-shell">
      <header className="workspace-header">
        <div className="workspace-header-left">
          <div className="quick-search-wrap" ref={quickSearchRef}>
            <Search className="quick-search-icon" size={15} />
            <input
              type="text"
              className="quick-search-input"
              value={quickQuery}
              onFocus={() => setQuickOpen(true)}
              onChange={(e) => {
                setQuickQuery(e.target.value);
                setQuickOpen(true);
              }}
              placeholder={t(lang, 'searchAnotherGr')}
              aria-label={t(lang, 'searchAnotherGr')}
            />

            {quickOpen && (
              <div className="quick-search-dropdown">
                {quickResults.length === 0 ? (
                  <div className="quick-search-empty">{t(lang, 'noResults')}</div>
                ) : (
                  quickResults.map((item) => (
                    <button
                      key={item.gr_id}
                      type="button"
                      className={`quick-search-item ${item.gr_id === activeGr.gr_id ? 'is-current' : ''
                        }`}
                      onClick={() => {
                        onOpenGrFromSearch(item.gr_id);
                        setQuickOpen(false);
                        setQuickQuery('');
                      }}
                    >
                      <span className="quick-item-title">{item.short_title}</span>
                      <span className="quick-item-meta tabular-nums">
                        {item.gr_number} · {item.display_date}
                      </span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>
        </div>

        <div className="workspace-header-actions">
          <button
            type="button"
            className="secondary-btn mobile-pdf-toggle"
            onClick={() => setMobilePdfOpen((prev) => !prev)}
          >
            <FileText size={15} />
            <span>PDF</span>
          </button>
          <button
            type="button"
            className="secondary-btn"
            onClick={handleDownloadPdf}
          >
            <Download size={15} />
            <span>{t(lang, 'downloadPdf')}</span>
          </button>
        </div>
      </header>

      <div className="workspace-split">
        <PdfViewer
          lang={lang}
          openTabs={openTabs}
          activeGr={activeGr}
          currentPage={currentPage}
          onPageChange={handlePageChange}
          onSelectTab={onSelectTab}
          onCloseTab={onCloseTab}
          activeCitation={activeCitation}
          onClearCitation={handleClearCitation}
          customPdfUrl={customPdfByGr[activeGr.gr_id]}
          onUploadLocalPdf={handleUploadLocalPdf}
          isMobileOpen={mobilePdfOpen}
          onCloseMobilePanel={() => setMobilePdfOpen(false)}
        />

        <ChatPanel
          lang={lang}
          activeGr={activeGr}
          messages={messages}
          isThinking={isThinking}
          activeCitationKey={activeCitationKey}
          onSelectCitation={handleSelectCitation}
          registerChipRef={registerChipRef}
          onSendQuestion={handleSendQuestion}
          panelMode={panelMode}
          onChangePanelMode={setPanelMode}
          onRetry={handleRetry}
          summaryPoints={summaryByGr[activeGr.gr_id] || activeGr.summary_points || []}
          onJumpToPage={(pageNum) => {
            setMobilePdfOpen(true);
            handlePageChange(pageNum);
            handleClearCitation();
          }}
        />
      </div>
    </div>
  );
}
