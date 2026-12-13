// Renders the Claude-style collapsible left sidebar shared across Home and Workspace views.
// Houses the Search navigation button, a collapsible Recent GRs list, and the Settings trigger.
// Uses transform and opacity transitions so opening, collapsing, and switching feel calm and fast.

import { useState } from 'react';
import {
  ChevronDown,
  Clock,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
} from 'lucide-react';
import BrandMark from './BrandMark';
import { t } from '../i18n';

export default function Sidebar({
  lang,
  collapsed,
  onToggleCollapse,
  allGrs,
  recentGrIds,
  activeGrId,
  currentView,
  onGoHome,
  onOpenGr,
  onOpenSettings,
}) {
  const [recentExpanded, setRecentExpanded] = useState(true);

  const recentGrs = recentGrIds
    .map((id) => allGrs.find((gr) => gr.gr_id === id))
    .filter(Boolean);

  return (
    <aside
      className={`app-sidebar ${collapsed ? 'is-collapsed' : 'is-expanded'}`}
      aria-label="Primary navigation"
    >
      {/* Top row: brand + collapse toggle */}
      <div className="sidebar-top">
        {!collapsed && (
          <button
            type="button"
            className="sidebar-brand-btn"
            onClick={onGoHome}
          >
            <span className="brand-square">
              <BrandMark size={18} />
            </span>
            <span className="sidebar-brand-label">{t(lang, 'appName')}</span>
          </button>
        )}

        <button
          type="button"
          className="sidebar-icon-btn"
          onClick={onToggleCollapse}
          title={collapsed ? t(lang, 'expandSidebar') : t(lang, 'collapseSidebar')}
          aria-label={collapsed ? t(lang, 'expandSidebar') : t(lang, 'collapseSidebar')}
          aria-expanded={!collapsed}
        >
          {collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
        </button>
      </div>

      {/* Primary Search button */}
      <div className="sidebar-actions">
        <button
          type="button"
          className={`sidebar-nav-btn ${currentView === 'home' ? 'is-active' : ''}`}
          onClick={onGoHome}
          title={t(lang, 'searchNav')}
        >
          <Search size={17} />
          {!collapsed && <span>{t(lang, 'searchNav')}</span>}
        </button>
      </div>

      {/* Collapsible Recent GRs menu */}
      <div className="sidebar-recent-section">
        {collapsed ? (
          <button
            type="button"
            className="sidebar-nav-btn"
            onClick={() => {
              onToggleCollapse();
              setRecentExpanded(true);
            }}
            title={t(lang, 'recentGrs')}
            aria-label={t(lang, 'recentGrs')}
          >
            <Clock size={17} />
          </button>
        ) : (
          <>
            <button
              type="button"
              className="sidebar-collapse-trigger"
              onClick={() => setRecentExpanded((prev) => !prev)}
              aria-expanded={recentExpanded}
            >
              <span className="sidebar-section-heading">
                <Clock size={14} />
                <span>{t(lang, 'recentGrs')}</span>
              </span>
              <ChevronDown
                size={15}
                className={`sidebar-chevron ${recentExpanded ? 'is-open' : ''}`}
              />
            </button>

            <div
              className={`sidebar-recent-list-wrap ${
                recentExpanded ? 'is-open' : 'is-closed'
              }`}
            >
              {recentGrs.length === 0 ? (
                <p className="sidebar-empty-recent">{t(lang, 'noRecentGrs')}</p>
              ) : (
                <ul className="sidebar-recent-list">
                  {recentGrs.map((gr) => {
                    const isActive =
                      currentView === 'workspace' && gr.gr_id === activeGrId;
                    return (
                      <li key={gr.gr_id}>
                        <button
                          type="button"
                          className={`sidebar-recent-item ${
                            isActive ? 'is-active' : ''
                          }`}
                          onClick={() => onOpenGr(gr.gr_id)}
                        >
                          <span className="sidebar-recent-title">
                            {gr.short_title}
                          </span>
                          <span className="sidebar-recent-meta tabular-nums">
                            {gr.gr_number} · {gr.display_date}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </>
        )}
      </div>

      {/* Bottom Settings button (Claude-style placement) */}
      <div className="sidebar-footer">
        <button
          type="button"
          className="sidebar-nav-btn sidebar-settings-btn"
          onClick={onOpenSettings}
          title={t(lang, 'settings')}
          aria-label={t(lang, 'settings')}
        >
          <Settings size={17} />
          {!collapsed && <span>{t(lang, 'settings')}</span>}
        </button>
      </div>
    </aside>
  );
}
