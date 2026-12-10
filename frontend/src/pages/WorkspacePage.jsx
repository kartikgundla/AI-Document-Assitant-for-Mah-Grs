import { useEffect, useRef, useState } from 'react';
import {
  AlignLeft,
  Download,
  FileText,
  Home,
  MessageSquare,
  Search,
} from 'lucide-react';
import PdfViewer from '../components/PdfViewer';
import ChatPanel from '../components/ChatPanel';
import { askGrQuestion, searchGrs, summarizeGr } from '../api';

export default function WorkspacePage({
  allGrs,
  openTabIds,
  activeGrId,
  onSelectTab,
  onCloseTab,
  onOpenGrFromSearch,
  onGoHome,
}) {
  const activeGr = allGrs.find((g) => g.gr_id === activeGrId) || allGrs[0];
  const openTabs = openTabIds
    .map((id) => allGrs.find((g) => g.gr_id === id))
    .filter(Boolean);

  // Per-GR chat messages, active page, active citation, and optional local PDF overrides
  const [messagesByGr, setMessagesByGr] = useState(() => {
    const initial = {};
    for (const gr of allGrs) {
      initial[gr.gr_id] = gr.initial_messages || [];
    }
    return initial;
  });
  const [pageByGr, setPageByGr] = useState(() => {
    const initial = {};
    for (const gr of allGrs) {
      const cited = (gr.initial_messages || []).find(
        (m) => m.role === 'assistant' && m.citations?.length > 0,
      );
      if (cited) initial[gr.gr_id] = cited.citations[0].page;
    }
    return initial;
  });
  const [citationByGr, setCitationByGr] = useState(() => {
    const initial = {};
    for (const gr of allGrs) {
      const cited = (gr.initial_messages || []).find(
        (m) => m.role === 'assistant' && m.citations?.length > 0,
      );
      if (cited) initial[gr.gr_id] = cited.citations[0];
    }
    return initial;
  });
  const [citationKeyByGr, setCitationKeyByGr] = useState(() => {
    const initial = {};
    for (const gr of allGrs) {
      const cited = (gr.initial_messages || []).find(
        (m) => m.role === 'assistant' && m.citations?.length > 0,
      );
      if (cited) {
        initial[gr.gr_id] = `${cited.id}-${cited.citations[0].page}-0`;
      }
    }
    return initial;
  });
  const [customPdfByGr, setCustomPdfByGr] = useState({});
  const [summaryByGr, setSummaryByGr] = useState({});

  const [isThinking, setIsThinking] = useState(false);
  const [panelMode, setPanelMode] = useState('chat');

  // Header quick-search state
  const [quickQuery, setQuickQuery] = useState('');
  const [quickOpen, setQuickOpen] = useState(false);
  const [quickResults, setQuickResults] = useState([]);
  const quickSearchRef = useRef(null);

  const currentPage = pageByGr[activeGr.gr_id] || 1;
  const activeCitation = citationByGr[activeGr.gr_id] || null;
  const activeCitationKey = citationKeyByGr[activeGr.gr_id] || null;
  const messages = messagesByGr[activeGr.gr_id] || [];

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

  // Close quick-search dropdown on outside click
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (quickSearchRef.current && !quickSearchRef.current.contains(e.target)) {
        setQuickOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Load summary when switching to Summary tab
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
      text: res.answer,
      citations: res.citations || [],
    };

    setMessagesByGr((prev) => ({
      ...prev,
      [grId]: [...(prev[grId] || []), assistantMsg],
    }));
    setIsThinking(false);

    if (res.status === 'ok' && res.citations?.length > 0) {
      const firstCit = res.citations[0];
      setPageByGr((prev) => ({ ...prev, [grId]: firstCit.page }));
      setCitationByGr((prev) => ({ ...prev, [grId]: firstCit }));
      setCitationKeyByGr((prev) => ({
        ...prev,
        [grId]: `${assistantId}-${firstCit.page}-0`,
      }));
    }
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
      {/* Top Bar */}
      <header className="workspace-header">
        <div className="workspace-header-left">
          <button
            type="button"
            className="brand-icon-btn"
            onClick={onGoHome}
            title="Back to GR Search"
            aria-label="Back to GR Search"
          >
            <FileText size={18} strokeWidth={2.1} />
          </button>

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
              placeholder="Search another GR"
              aria-label="Search another GR"
            />

            {quickOpen && (
              <div className="quick-search-dropdown">
                {quickResults.length === 0 ? (
                  <div className="quick-search-empty">No matching GRs</div>
                ) : (
                  quickResults.map((item) => (
                    <button
                      key={item.gr_id}
                      type="button"
                      className={`quick-search-item ${item.gr_id === activeGr.gr_id ? 'is-current' : ''}`}
                      onClick={() => {
                        onOpenGrFromSearch(item.gr_id);
                        setQuickOpen(false);
                        setQuickQuery('');
                      }}
                    >
                      <span className="quick-item-title">{item.short_title}</span>
                      <span className="quick-item-meta">
                        {item.gr_number} · {item.display_date}
                      </span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>
        </div>

        <button
          type="button"
          className="download-pdf-btn"
          onClick={handleDownloadPdf}
        >
          <span>Download PDF</span>
          <Download size={14} />
        </button>
      </header>

      {/* Main Body: Icon Rail + PDF Viewer + Chat */}
      <div className="workspace-body">
        <aside className="workspace-rail" aria-label="Workspace navigation">
          <button
            type="button"
            className="rail-btn"
            onClick={onGoHome}
            title="Home & Search"
            aria-label="Home & Search"
          >
            <Home size={18} />
          </button>
          <button
            type="button"
            className={`rail-btn ${panelMode === 'chat' ? 'is-active' : ''}`}
            onClick={() => setPanelMode('chat')}
            title="PDF & Q&A"
            aria-label="PDF & Q&A"
          >
            <FileText size={18} />
          </button>
          <button
            type="button"
            className={`rail-btn ${panelMode === 'summary' ? 'is-active' : ''}`}
            onClick={() => setPanelMode('summary')}
            title="GR Summary"
            aria-label="GR Summary"
          >
            <AlignLeft size={18} />
          </button>
          <button
            type="button"
            className="rail-btn"
            onClick={() => setPanelMode('chat')}
            title="Ask this GR"
            aria-label="Ask this GR"
          >
            <MessageSquare size={18} />
          </button>
        </aside>

        <div className="workspace-split">
          <PdfViewer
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
          />

          <ChatPanel
            activeGr={activeGr}
            messages={messages}
            isThinking={isThinking}
            activeCitationKey={activeCitationKey}
            onSelectCitation={handleSelectCitation}
            onSendQuestion={handleSendQuestion}
            panelMode={panelMode}
            onChangePanelMode={setPanelMode}
            summaryPoints={summaryByGr[activeGr.gr_id] || activeGr.summary_points || []}
            onJumpToPage={(pageNum) => {
              handlePageChange(pageNum);
              handleClearCitation();
            }}
          />
        </div>
      </div>
    </div>
  );
}
