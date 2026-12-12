import { useEffect, useState } from 'react';
import { ChevronDown, FileText, HelpCircle, Search, X } from 'lucide-react';
import { DEPARTMENTS, LANGUAGES, YEARS } from '../data/mockGrs';
import { searchGrs } from '../api';

export default function HomePage({ recentGrIds, onOpenGr }) {
  const [query, setQuery] = useState('');
  const [department, setDepartment] = useState('All departments');
  const [year, setYear] = useState('Year');
  const [language, setLanguage] = useState('all');
  const [results, setResults] = useState([]);
  const [loadedKey, setLoadedKey] = useState(null);
  const [showHelp, setShowHelp] = useState(false);

  const searchKey = `${query}|${department}|${year}|${language}`;
  const loading = loadedKey !== searchKey;

  const hasActiveFilters =
    query.trim() !== '' ||
    department !== 'All departments' ||
    year !== 'Year' ||
    language !== 'all';

  useEffect(() => {
    let cancelled = false;
    const key = `${query}|${department}|${year}|${language}`;
    searchGrs({ query, department, year, language }).then((items) => {
      if (!cancelled) {
        setResults(items);
        setLoadedKey(key);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [query, department, year, language]);

  const handleSubmit = (e) => {
    e.preventDefault();
    searchGrs({ query, department, year, language }).then(setResults);
  };

  const handleResetFilters = () => {
    setQuery('');
    setDepartment('All departments');
    setYear('Year');
    setLanguage('all');
  };

  const scrollToCards = () => {
    document.getElementById('gr-cards-section')?.scrollIntoView({ behavior: 'smooth' });
  };

  return (
    <div className="home-shell">
      {/* Top Header */}
      <header className="home-header">
        <div className="brand-lockup">
          <div className="brand-icon" aria-hidden="true">
            <FileText size={18} strokeWidth={2.1} />
          </div>
          <span className="brand-name">GR Assistant</span>
        </div>

        <nav className="home-nav">
          <button type="button" className="nav-pill-btn" onClick={scrollToCards}>
            Recent GRs
          </button>
          <button
            type="button"
            className="nav-text-btn"
            onClick={() => setShowHelp(true)}
          >
            Help
          </button>
        </nav>
      </header>

      {/* Center Hero & Search */}
      <main className="home-main">
        <div className="hero-section">
          <div className="hero-eyebrow">MAHARASHTRA · GOVERNMENT RESOLUTIONS</div>
          <h1 className="hero-title">
            Find any GR.
            <br />
            Ask it anything.
          </h1>
          <p className="hero-subtitle">
            Search government resolutions, read the original side by side, and get clear answers with page-level citations.
          </p>

          <form className="hero-search-bar" onSubmit={handleSubmit}>
            <Search className="hero-search-icon" size={19} />
            <input
              type="text"
              className="hero-search-input"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by GR number, title or keyword"
              aria-label="Search by GR number, title or keyword"
            />
            {query && (
              <button
                type="button"
                className="hero-clear-btn"
                onClick={() => setQuery('')}
                aria-label="Clear search"
              >
                <X size={16} />
              </button>
            )}
            <button type="submit" className="hero-search-submit">
              Search
            </button>
          </form>

          {/* Filter Pills */}
          <div className="filter-pills-row">
            <div className="filter-select-wrap">
              <select
                className="filter-select"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                aria-label="Filter by department"
              >
                {DEPARTMENTS.map((dept) => (
                  <option key={dept} value={dept}>
                    {dept}
                  </option>
                ))}
              </select>
              <ChevronDown className="filter-chevron" size={14} />
            </div>

            <div className="filter-select-wrap">
              <select
                className="filter-select"
                value={year}
                onChange={(e) => setYear(e.target.value)}
                aria-label="Filter by year"
              >
                {YEARS.map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </select>
              <ChevronDown className="filter-chevron" size={14} />
            </div>

            <div className="filter-select-wrap">
              <select
                className="filter-select"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                aria-label="Filter by language"
              >
                {LANGUAGES.map((lang) => (
                  <option key={lang.value} value={lang.value}>
                    {lang.label}
                  </option>
                ))}
              </select>
              <ChevronDown className="filter-chevron" size={14} />
            </div>
          </div>
        </div>

        {/* GR Cards Grid */}
        <section id="gr-cards-section" className="cards-section">
          <div className="cards-section-header">
            <span className="cards-section-title">
              {hasActiveFilters
                ? `Matching GRs (${results.length})`
                : 'Recently opened'}
            </span>
            {hasActiveFilters ? (
              <button
                type="button"
                className="cards-reset-link"
                onClick={handleResetFilters}
              >
                Clear filters
              </button>
            ) : (
              <span className="cards-section-meta">Demo records</span>
            )}
          </div>

          {loading ? (
            <div className="cards-empty">Searching resolutions…</div>
          ) : results.length === 0 ? (
            <div className="cards-empty">
              No matching GRs found.{' '}
              <button
                type="button"
                className="cards-reset-link"
                onClick={handleResetFilters}
              >
                Reset filters
              </button>
            </div>
          ) : (
            <div className="gr-cards-grid">
              {results.map((gr) => {
                const isRecent = recentGrIds.includes(gr.gr_id);
                return (
                  <button
                    key={gr.gr_id}
                    type="button"
                    className="gr-card"
                    onClick={() => onOpenGr(gr.gr_id)}
                  >
                    <div className="gr-card-top">
                      <span className="gr-card-dept">{gr.department}</span>
                      {gr.is_official ? (
                        <span className="gr-card-badge">Official GR</span>
                      ) : isRecent ? (
                        <span className="gr-card-badge is-subtle">Opened</span>
                      ) : null}
                    </div>
                    <h3 className="gr-card-title">{gr.short_title}</h3>
                    <p className="gr-card-subject">{gr.subject}</p>
                    <div className="gr-card-meta">
                      GR No. {gr.gr_number} · {gr.display_date}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>
      </main>

      {/* Help Modal */}
      {showHelp && (
        <div className="modal-backdrop" onClick={() => setShowHelp(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-row">
                <HelpCircle size={18} />
                <h3>About this GR Assistant Prototype</h3>
              </div>
              <button
                type="button"
                className="toolbar-icon-btn"
                onClick={() => setShowHelp(false)}
                aria-label="Close help"
              >
                <X size={16} />
              </button>
            </div>
            <div className="modal-body">
              <p>
                <strong>1. Search &amp; Select a GR:</strong> Search by GR number (e.g. <code>811212</code> or <code>EDU-2024</code>), title, or keyword, or pick one of the cards below.
              </p>
              <p>
                <strong>2. Read &amp; Ask Side by Side:</strong> The workspace shows the PDF on the left and the grounded Q&amp;A assistant on the right.
              </p>
              <p>
                <strong>3. Clickable Citations:</strong> Click any citation chip (like <code>p.1 · ¶2</code>) to jump to that page and highlight the cited passage directly on the PDF.
              </p>
              <p>
                <strong>4. Out-of-Scope Handling:</strong> Asking about details not present in the GR returns <em>&ldquo;Information not found in the provided GRs.&rdquo;</em>
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
