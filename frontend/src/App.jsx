// Root application component connecting the collapsible sidebar, Home/Workspace views, and Settings modal.
// Persists Theme (System/Light/Dark), Language (English/Marathi), Text Size, and Recent GR history in localStorage.
// Applies theme and text-size attributes directly onto the HTML root element so tokens update live.

import { useEffect, useState } from 'react';
import { flushSync } from 'react-dom';
import Sidebar from './components/Sidebar';
import SettingsModal from './components/SettingsModal';
import HomePage from './pages/HomePage';
import WorkspacePage from './pages/WorkspacePage';
import { listGrs } from './api';
import './App.css';

const DEFAULT_SETTINGS = {
  theme: 'system',
  language: 'en',
  textSize: 'default',
};

const DEFAULT_RECENTS = [];

function loadSavedSettings() {
  try {
    const raw = localStorage.getItem('gr_assistant_settings');
    if (raw) {
      return { ...DEFAULT_SETTINGS, ...JSON.parse(raw) };
    }
  } catch {
    // Ignore storage errors
  }
  return DEFAULT_SETTINGS;
}

function loadSavedRecents() {
  try {
    const raw = localStorage.getItem('gr_assistant_recent_grs');
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) return parsed;
    }
  } catch {
    // Ignore storage errors
  }
  return DEFAULT_RECENTS;
}

function loadSaved(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function App() {
  const [view, setView] = useState(() => loadSaved('gr_assistant_session', {}).view || 'home');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const [settings, setSettings] = useState(loadSavedSettings);
  const [recentGrIds, setRecentGrIds] = useState(loadSavedRecents);
  const [openTabIds, setOpenTabIds] = useState(() => loadSaved('gr_assistant_session', {}).openTabIds || []);
  const [activeGrId, setActiveGrId] = useState(() => loadSaved('gr_assistant_session', {}).activeGrId || null);
  const [messagesByGr, setMessagesByGr] = useState(() => loadSaved('gr_assistant_chats', {}));
  const [isSoftSwitching, setIsSoftSwitching] = useState(false);

  const [allGrs, setAllGrs] = useState([]);
  const [loadError, setLoadError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    listGrs()
      .then((items) => {
        if (cancelled) return;
        setAllGrs(items);
        setRecentGrIds((prev) => prev.filter((id) => items.some((g) => g.gr_id === id)));
      })
      .catch(() => {
        if (!cancelled) setLoadError('Cannot reach the backend. Start it with: uvicorn main:app --reload --port 8000');
      });
    return () => { cancelled = true; };
  }, []);
  // Sync theme, language, and text-size attributes to <html> and persist settings
  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute('data-theme', settings.theme);
    root.setAttribute('data-text-size', settings.textSize);
    root.setAttribute('lang', settings.language);
    try {
      localStorage.setItem('gr_assistant_settings', JSON.stringify(settings));
    } catch {
      // Ignore storage errors
    }
  }, [settings]);

  useEffect(() => {
    try {
      localStorage.setItem('gr_assistant_recent_grs', JSON.stringify(recentGrIds));
    } catch {
      // Ignore storage errors
    }
  }, [recentGrIds]);

  useEffect(() => {
    try {
      localStorage.setItem('gr_assistant_session', JSON.stringify({ view, openTabIds, activeGrId }));
    } catch {
      // Ignore storage errors
    }
  }, [view, openTabIds, activeGrId]);

  useEffect(() => {
    try {
      localStorage.setItem('gr_assistant_chats', JSON.stringify(messagesByGr));
    } catch {
      // Ignore storage errors
    }
  }, [messagesByGr]);

  const handleUpdateSetting = (key, value) => {
    const isSoftTransition = key === 'theme' || key === 'language';
    const reducedMotion =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    const applyUpdate = () => {
      const next = { ...settings, [key]: value };
      const root = document.documentElement;
      root.setAttribute('data-theme', next.theme);
      root.setAttribute('data-text-size', next.textSize);
      root.setAttribute('lang', next.language);
      setSettings(next);
    };

    if (
      isSoftTransition &&
      !reducedMotion &&
      typeof document.startViewTransition === 'function'
    ) {
      document.startViewTransition(() => {
        flushSync(applyUpdate);
      });
      return;
    }

    applyUpdate();
    if (isSoftTransition && !reducedMotion) {
      setIsSoftSwitching(true);
      setTimeout(() => setIsSoftSwitching(false), 260);
    }
  };

  const handleClearHistory = () => {
    setRecentGrIds([]);
    setMessagesByGr({});
  };

  const handleOpenGr = (grId) => {
    setOpenTabIds((prev) => (prev.includes(grId) ? prev : [...prev, grId]));
    setRecentGrIds((prev) => [grId, ...prev.filter((id) => id !== grId)]);
    setActiveGrId(grId);
    setView('workspace');
  };

  const handleCloseTab = (grId) => {
    setOpenTabIds((prev) => {
      if (prev.length <= 1) return prev;
      const next = prev.filter((id) => id !== grId);
      if (activeGrId === grId) {
        setActiveGrId(next[next.length - 1]);
      }
      return next;
    });
  };

  return (
    <div className={`app-frame ${isSoftSwitching ? 'is-soft-switching' : ''}`}>
      <Sidebar
        lang={settings.language}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        allGrs={allGrs}
        recentGrIds={recentGrIds}
        activeGrId={activeGrId}
        currentView={view}
        onGoHome={() => setView('home')}
        onOpenGr={handleOpenGr}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      <div className="app-main-stage">
        {loadError && <div className="pdf-status-card">{loadError}</div>}
        {view === 'workspace' && allGrs.length > 0 ? (
          <WorkspacePage
            lang={settings.language}
            allGrs={allGrs}
            openTabIds={openTabIds}
            activeGrId={activeGrId}
            messagesByGr={messagesByGr}
            setMessagesByGr={setMessagesByGr}
            onSelectTab={setActiveGrId}
            onCloseTab={handleCloseTab}
            onOpenGrFromSearch={handleOpenGr}
          />
        ) : (
          <HomePage
            lang={settings.language}
            recentGrIds={recentGrIds}
            onOpenGr={handleOpenGr}
          />
        )}
      </div>

      <SettingsModal
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        settings={settings}
        onUpdateSetting={handleUpdateSetting}
        recentCount={recentGrIds.length}
        onClearHistory={handleClearHistory}
      />
    </div>
  );
}

export default App;
