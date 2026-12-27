// Renders the calm, paper-and-ink search home screen following DESIGN.md typography and tokens.
// Lets users search Maharashtra GRs by number, title, or keyword and filter by department, year, or language.
// Shows recently opened GRs (or available demo resolutions when history is cleared) and a Help dialog.

import { useEffect, useState } from 'react';
import { ChevronDown, HelpCircle, Search, X } from 'lucide-react';
import { getFilterOptions, searchGrContent, searchGrs } from '../api';
import { t } from '../i18n';
import BrandMark from '../components/BrandMark';

const LANGUAGES = [
  { value: 'all', label: 'मराठी / English' },
  { value: 'mr', label: 'मराठी (Marathi)' },
  { value: 'en', label: 'English' },
];

export default function HomePage({ lang, recentGrIds, onOpenGr }) {
  const [query, setQuery] = useState('');
  const [department, setDepartment] = useState('All departments');
  const [year, setYear] = useState('Year');
  const [language, setLanguage] = useState('all');
  // state: start empty instead of MOCK_GRS, and add filter options
  const [results, setResults] = useState([]);
  const [options, setOptions] = useState({ departments: ['All departments'], years: ['Year'] });

  useEffect(() => {
    getFilterOptions().then(setOptions).catch(() => { });
  }, []);
  const [content, setContent] = useState({ key: '', items: [] });
  // results belong to one query + filter combination; anything else is stale
  const searchKey = JSON.stringify([query.trim(), department, year, language]);
  const contentMatches = content.key === searchKey ? content.items : [];
  // search inside GR text while typing, after a short pause
  useEffect(() => {
    if (!query.trim()) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      searchGrContent({ query, department, year, language }).then((items) => {
        // don't overwrite translated results from Enter with untranslated ones
        if (!cancelled) {
          setContent((prev) => (prev.key === searchKey && prev.translated ? prev : { key: searchKey, items }));
        }
      });
    }, 400);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, department, year, language, searchKey]);

  // show 10 content matches at first; start again at 10 for every new search
  const [more, setMore] = useState({ key: '', count: 10 });
  const visibleCount = more.key === searchKey ? more.count : 10;
  const [showHelp, setShowHelp] = useState(false);

  const hasActiveFilters =
    query.trim() !== '' ||
    department !== 'All departments' ||
    year !== 'Year' ||
    language !== 'all';

  useEffect(() => {
    let cancelled = false;
    searchGrs({ query, department, year, language }).then((items) => {
      if (!cancelled) {
        setResults(items);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [query, department, year, language]);

  useEffect(() => {
    if (!showHelp) return;
    const handleEsc = (e) => {
      if (e.key === 'Escape') setShowHelp(false);
    };
    window.addEventListener('keydown', handleEsc);
    return () => window.removeEventListener('keydown', handleEsc);
  }, [showHelp]);

  const handleSubmit = (e) => {
    e.preventDefault();
    searchGrs({ query, department, year, language }).then(setResults);
    if (query.trim()) {
      searchGrContent({ query, department, year, language, translate: true })
        .then((items) => setContent({ key: searchKey, items, translated: true }));
    }
  };

  const handleResetFilters = () => {
    setQuery('');
    setDepartment('All departments');
    setYear('Year');
    setLanguage('all');
  };

  // When no search filters are active, prioritize recently opened GRs (or fall back to all GRs if cleared)
  const displayedGrs = hasActiveFilters
    ? results
    : recentGrIds.length > 0
      ? recentGrIds
        .map((id) => results.find((gr) => gr.gr_id === id))
        .filter(Boolean)
      : results;

  // don't repeat GRs already listed as title matches
  const textOnly = contentMatches.filter((m) => !displayedGrs.some((g) => g.gr_id === m.gr_id));

  const wordMatches = textOnly.filter((m) => m.match_type === 'words');
  const related = textOnly.filter((m) => m.match_type === 'meaning');

  const sectionTitle = hasActiveFilters
    ? `${t(lang, 'matchingGrs')} (${displayedGrs.length})`
    : recentGrIds.length > 0
      ? t(lang, 'recentlyOpened')
      : t(lang, 'demoRecords');

  return (
    <div className="home-shell">
      <header className="home-header">
        <div className="brand-lockup">
          <span className="brand-square">
            <BrandMark size={18} />
          </span>
          <span className="brand-name">{t(lang, 'appName')}</span>
        </div>

        <button
          type="button"
          className="text-action-btn"
          onClick={() => setShowHelp(true)}
        >
          <HelpCircle size={16} />
          <span>{t(lang, 'help')}</span>
        </button>
      </header>

      <main className="home-main">
        <div className="hero-section">
          {/* Neutral paper eyebrow (no Neel since it is not clickable) */}
          <div className="hero-eyebrow">{t(lang, 'eyebrow')}</div>

          <h1 className="hero-title">
            {t(lang, 'heroTitleLine1')}
            <br />
            {t(lang, 'heroTitleLine2')}
          </h1>

          <p className="hero-subtitle">{t(lang, 'heroSubtitle')}</p>

          <form className="hero-search-bar" onSubmit={handleSubmit}>
            <Search className="hero-search-icon" size={18} />
            <input
              type="text"
              className="hero-search-input"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t(lang, 'searchPlaceholder')}
              aria-label={t(lang, 'searchPlaceholder')}
            />
            {query && (
              <button
                type="button"
                className="icon-control-btn"
                onClick={() => setQuery('')}
                aria-label={t(lang, 'clearSearch')}
              >
                <X size={16} />
              </button>
            )}
            <button type="submit" className="primary-btn">
              {t(lang, 'searchButton')}
            </button>
          </form>

          {/* Filter controls */}
          <div className="filter-row">
            <div className="filter-select-wrap">
              <select
                className="filter-select"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                aria-label={t(lang, 'allDepartments')}
              >
                {options.departments.map((dept) => (
                  <option key={dept} value={dept}>
                    {dept === 'All departments' ? t(lang, 'allDepartments') : dept}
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
                aria-label={t(lang, 'allYears')}
              >
                {options.years.map((y) => (
                  <option key={y} value={y}>
                    {y === 'Year' ? t(lang, 'allYears') : y}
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
                aria-label={t(lang, 'allLanguages')}
              >
                {LANGUAGES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.value === 'all' ? t(lang, 'allLanguages') : item.label}
                  </option>
                ))}
              </select>
              <ChevronDown className="filter-chevron" size={14} />
            </div>
          </div>
        </div>

        {/* GR Cards Grid */}
        <section className="cards-section">
          <div className="cards-section-header">
            <h2 className="cards-section-title">{sectionTitle}</h2>
            {hasActiveFilters ? (
              <button
                type="button"
                className="text-link-btn"
                onClick={handleResetFilters}
              >
                {t(lang, 'clearFilters')}
              </button>
            ) : (
              <span className="cards-section-meta">{t(lang, 'demoRecords')}</span>
            )}
          </div>

          {displayedGrs.length === 0 && textOnly.length > 0 ? null : displayedGrs.length === 0 ? (
            <div className="empty-state-card">
              <svg
                width="48"
                height="48"
                viewBox="0 0 48 48"
                fill="none"
                aria-hidden="true"
                className="empty-illustration"
              >
                <rect
                  x="10"
                  y="7"
                  width="24"
                  height="32"
                  rx="3"
                  stroke="currentColor"
                  strokeWidth="1.5"
                />
                <path
                  d="M16 17H28M16 23H25"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
                <circle
                  cx="33"
                  cy="33"
                  r="6"
                  fill="var(--surface)"
                  stroke="var(--accent-thin)"
                  strokeWidth="1.5"
                />
                <path
                  d="M37.5 37.5L41 41"
                  stroke="var(--accent-thin)"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
              </svg>
              <p className="empty-state-text">{t(lang, 'noResults')}</p>
              <button
                type="button"
                className="text-link-btn"
                onClick={handleResetFilters}
              >
                {t(lang, 'clearFilters')}
              </button>
            </div>
          ) : (
            <div className="gr-cards-grid">
              {displayedGrs.map((gr) => (
                <button
                  key={gr.gr_id}
                  type="button"
                  className="gr-card"
                  onClick={() => onOpenGr(gr.gr_id)}
                >
                  <div className="gr-card-top">
                    <span className="gr-card-dept">
                      {lang === 'mr' ? gr.department_mr : gr.department}
                    </span>
                    {gr.is_official && (
                      <span className="gr-card-tag">{t(lang, 'officialLabel')}</span>
                    )}
                  </div>
                  <h3 className="gr-card-title">{gr.short_title}</h3>
                  <p className="gr-card-subject">{gr.subject}</p>
                  <div className="gr-card-meta tabular-nums">
                    {t(lang, 'grNoPrefix')} {gr.gr_number} · {gr.display_date}
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>

        {wordMatches.length > 0 && (
          <section className="cards-section">
            <div className="cards-section-header">
              <h2 className="cards-section-title">
                {lang === 'mr' ? 'तुमचे शब्द असलेले जीआर' : 'Contains your words'}
              </h2>
            </div>
            <div className="gr-cards-grid">
              {wordMatches.slice(0, visibleCount).map((gr) => (
                <button key={gr.gr_id} type="button" className="gr-card" onClick={() => onOpenGr(gr.gr_id)}>
                  <h3 className="gr-card-title">{gr.short_title}</h3>
                  <p className="gr-card-subject">…{gr.snippet}…</p>
                  <div className="gr-card-meta tabular-nums">
                    {t(lang, 'grNoPrefix')} {gr.gr_number} · p. {gr.match_page}
                  </div>
                </button>
              ))}
            </div>
            {wordMatches.length > visibleCount && (
              <button
                type="button"
                className="text-link-btn"
                onClick={() => setMore({ key: searchKey, count: visibleCount + 10 })}
              >
                {lang === 'mr' ? 'आणखी दाखवा' : 'Show more'} 
              </button>
            )}
          </section>
        )}
        {related.length > 0 && (
          <section className="cards-section">
            <div className="cards-section-header">
              <h2 className="cards-section-title">
                {lang === 'mr' ? 'अर्थाने संबंधित' : 'Related by meaning'}
              </h2>
            </div>
            <div className="gr-cards-grid">
              {related.map((gr) => (
                <button key={gr.gr_id} type="button" className="gr-card" onClick={() => onOpenGr(gr.gr_id)}>
                  <h3 className="gr-card-title">{gr.short_title}</h3>
                  <p className="gr-card-subject">…{gr.snippet}…</p>
                  <div className="gr-card-meta tabular-nums">
                    {t(lang, 'grNoPrefix')} {gr.gr_number} · p. {gr.match_page}
                  </div>
                </button>
              ))}
            </div>
          </section>
        )}
      </main>

      {/* Help Dialog */}
      {showHelp && (
        <div
          className="settings-backdrop"
          onClick={() => setShowHelp(false)}
          role="dialog"
          aria-modal="true"
          aria-labelledby="help-modal-title"
        >
          <div className="help-modal" onClick={(e) => e.stopPropagation()}>
            <div className="settings-modal-header">
              <h2 id="help-modal-title" className="settings-modal-title">
                {t(lang, 'helpTitle')}
              </h2>
              <button
                type="button"
                className="icon-control-btn"
                onClick={() => setShowHelp(false)}
                aria-label={t(lang, 'close')}
              >
                <X size={18} />
              </button>
            </div>
            <div className="help-modal-body">
              <p>{t(lang, 'helpStep1')}</p>
              <p>{t(lang, 'helpStep2')}</p>
              <p>{t(lang, 'helpStep3')}</p>
              <p>{t(lang, 'helpStep4')}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}