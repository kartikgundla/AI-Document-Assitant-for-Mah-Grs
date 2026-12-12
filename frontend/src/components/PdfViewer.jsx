import { useEffect, useRef, useState } from 'react';
import * as pdfjsLib from 'pdfjs-dist';
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import { ChevronLeft, ChevronRight, Minus, Plus, Upload, X } from 'lucide-react';

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

export default function PdfViewer({
  openTabs,
  activeGr,
  currentPage,
  onPageChange,
  onSelectTab,
  onCloseTab,
  activeCitation,
  onClearCitation,
  customPdfUrl,
  onUploadLocalPdf,
}) {
  const [pdfDoc, setPdfDoc] = useState(null);
  const [loadedSource, setLoadedSource] = useState(null);
  const [numPages, setNumPages] = useState(activeGr?.num_pages || 1);
  const [zoom, setZoom] = useState(1.0);
  const [pageDims, setPageDims] = useState({ width: 595, height: 842 });
  const [pdfError, setPdfError] = useState(null);

  const canvasRef = useRef(null);
  const scrollAreaRef = useRef(null);
  const highlightRef = useRef(null);
  const fileInputRef = useRef(null);

  const pdfSource = customPdfUrl || activeGr?.pdf_path;
  const activeError = pdfError?.source === pdfSource ? pdfError.message : null;
  const loadingPdf = !activeError && loadedSource !== pdfSource;

  // Load PDF document when source changes
  useEffect(() => {
    if (!pdfSource) return;
    let cancelled = false;
    const controller = new AbortController();

    fetch(pdfSource, { signal: controller.signal })
      .then((res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status} loading ${pdfSource}`);
        }
        return res.arrayBuffer();
      })
      .then((buffer) => {
        if (cancelled) return null;
        return pdfjsLib.getDocument({ data: new Uint8Array(buffer) }).promise;
      })
      .then((doc) => {
        if (!doc) return;
        if (cancelled) {
          doc.destroy().catch(() => {});
          return;
        }
        setPdfDoc(doc);
        setNumPages(doc.numPages);
        setLoadedSource(pdfSource);
        setPdfError(null);
      })
      .catch((err) => {
        if (cancelled || err?.name === 'AbortError') return;
        console.error('Failed to load PDF:', err);
        setPdfError({
          source: pdfSource,
          message: `Could not load PDF file (${err?.message || 'unknown error'}).`,
        });
        setLoadedSource(pdfSource);
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [pdfSource]);

  // Render active page onto canvas
  useEffect(() => {
    if (!pdfDoc || !canvasRef.current) return;
    let cancelled = false;
    let renderTask = null;

    const safePage = Math.max(1, Math.min(currentPage, pdfDoc.numPages));
    pdfDoc.getPage(safePage).then((page) => {
      if (cancelled) return;
      const baseScale = zoom * 1.15;
      const viewport = page.getViewport({ scale: baseScale });
      const dpr = window.devicePixelRatio || 1;
      const canvas = canvasRef.current;
      if (!canvas) return;

      canvas.width = Math.floor(viewport.width * dpr);
      canvas.height = Math.floor(viewport.height * dpr);
      canvas.style.width = `${viewport.width}px`;
      canvas.style.height = `${viewport.height}px`;

      setPageDims({
        width: viewport.width,
        height: viewport.height,
        scale: baseScale,
      });

      const ctx = canvas.getContext('2d');
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      renderTask = page.render({
        canvasContext: ctx,
        viewport,
      });
      renderTask.promise.catch((err) => {
        if (err?.name !== 'RenderingCancelledException') {
          console.error('Render error:', err);
        }
      });
    });

    return () => {
      cancelled = true;
      if (renderTask) {
        renderTask.cancel();
      }
    };
  }, [pdfDoc, currentPage, zoom]);

  // Scroll highlighted box into view when citation changes
  useEffect(() => {
    if (
      activeCitation &&
      activeCitation.page === currentPage &&
      highlightRef.current
    ) {
      highlightRef.current.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      });
    }
  }, [activeCitation, currentPage, pageDims.width]);

  const showHighlight =
    activeCitation &&
    activeCitation.page === currentPage &&
    Array.isArray(activeCitation.highlight) &&
    activeCitation.highlight.length > 0;

  const renderScale = pageDims.scale || zoom * 1.15;

  const handleFilePick = (e) => {
    const file = e.target.files?.[0];
    if (file && onUploadLocalPdf) {
      onUploadLocalPdf(file);
    }
    e.target.value = '';
  };

  return (
    <div className="pdf-pane">
      {/* Open GR tabs */}
      <div className="pdf-tabs-bar">
        <div className="pdf-tabs-list">
          {openTabs.map((tab) => {
            const isActive = tab.gr_id === activeGr?.gr_id;
            return (
              <div
                key={tab.gr_id}
                className={`pdf-tab ${isActive ? 'is-active' : ''}`}
                onClick={() => onSelectTab(tab.gr_id)}
                role="tab"
                aria-selected={isActive}
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') onSelectTab(tab.gr_id);
                }}
              >
                <span className="pdf-tab-title">{tab.short_title}</span>
                {openTabs.length > 1 && (
                  <button
                    type="button"
                    className="pdf-tab-close"
                    aria-label={`Close ${tab.short_title}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      onCloseTab(tab.gr_id);
                    }}
                  >
                    <X size={13} />
                  </button>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Pagination & Zoom Toolbar */}
      <div className="pdf-toolbar">
        <div className="pdf-toolbar-group">
          <button
            type="button"
            className="toolbar-icon-btn"
            onClick={() => onPageChange(Math.max(1, currentPage - 1))}
            disabled={currentPage <= 1}
            aria-label="Previous page"
          >
            <ChevronLeft size={16} />
          </button>
          <span className="toolbar-page-label">
            Page <strong>{currentPage}</strong> of {numPages}
          </span>
          <button
            type="button"
            className="toolbar-icon-btn"
            onClick={() => onPageChange(Math.min(numPages, currentPage + 1))}
            disabled={currentPage >= numPages}
            aria-label="Next page"
          >
            <ChevronRight size={16} />
          </button>
        </div>

        <div className="pdf-toolbar-divider" />

        <div className="pdf-toolbar-group">
          <button
            type="button"
            className="toolbar-icon-btn"
            onClick={() => setZoom((z) => Math.max(0.6, +(z - 0.1).toFixed(2)))}
            disabled={zoom <= 0.6}
            aria-label="Zoom out"
          >
            <Minus size={15} />
          </button>
          <span className="toolbar-zoom-label">{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            className="toolbar-icon-btn"
            onClick={() => setZoom((z) => Math.min(1.8, +(z + 0.1).toFixed(2)))}
            disabled={zoom >= 1.8}
            aria-label="Zoom in"
          >
            <Plus size={15} />
          </button>
        </div>

        <div className="pdf-toolbar-right">
          {showHighlight && (
            <button
              type="button"
              className="toolbar-clear-highlight"
              onClick={onClearCitation}
              title="Clear active highlight"
            >
              Cited · p.{activeCitation.page}
              <X size={12} />
            </button>
          )}
          <input
            ref={fileInputRef}
            type="file"
            accept="application/pdf"
            hidden
            onChange={handleFilePick}
          />
          <button
            type="button"
            className="toolbar-upload-btn"
            onClick={() => fileInputRef.current?.click()}
            title="Preview your own local PDF in this viewer"
          >
            <Upload size={13} />
            <span>Load PDF</span>
          </button>
        </div>
      </div>

      {/* PDF Canvas Area */}
      <div className="pdf-scroll-area" ref={scrollAreaRef}>
        {activeError ? (
          <div className="pdf-status-card">{activeError}</div>
        ) : (
          <div
            className="pdf-page-frame"
            style={{
              width: pageDims.width,
              height: pageDims.height,
            }}
          >
            {loadingPdf && <div className="pdf-loading-overlay">Rendering PDF…</div>}
            <canvas ref={canvasRef} className="pdf-canvas" />

            {/* PyMuPDF-compatible highlight boxes (top-left origin in PDF points) */}
            {showHighlight &&
              activeCitation.highlight.map((box, idx) => {
                const left = box.x0 * renderScale;
                const top = box.y0 * renderScale;
                const width = Math.max(16, (box.x1 - box.x0) * renderScale);
                const height = Math.max(14, (box.y1 - box.y0) * renderScale);

                return (
                  <div
                    key={`${activeCitation.page}-${idx}`}
                    ref={idx === 0 ? highlightRef : null}
                    className="pdf-highlight-box"
                    style={{ left, top, width, height }}
                    title={activeCitation.quote}
                  >
                    {idx === 0 && (
                      <span className="pdf-cited-badge">
                        Cited · p.{activeCitation.page}
                      </span>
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
