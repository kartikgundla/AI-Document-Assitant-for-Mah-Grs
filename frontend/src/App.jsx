// Root application component connecting the collapsible sidebar, Home/Workspace views, and Settings modal.
// Persists Theme (System/Light/Dark), Language (English/Marathi), Text Size, and Recent GR history in localStorage.
// Applies theme and text-size attributes directly onto the HTML root element so tokens update live.

import { useEffect, useState } from 'react';
import { flushSync } from 'react-dom';
import Sidebar from './components/Sidebar';
import SettingsModal from './components/SettingsModal';
import HomePage from './pages/HomePage';
import WorkspacePage from './pages/WorkspacePage';
import { MOCK_GRS } from './data/mockGrs';
import './App.css';

const DEFAULT_SETTINGS = {
  theme: 'system',
  language: 'en',
  textSize: 'default',
};

const DEFAULT_RECENTS = [
  '202612081144530308',
  'EDU-2024-CR-18',
  'TE-2023-CR-42',
];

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

function App() {
  const [view, setView] = useState('home');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const [settings, setSettings] = useState(loadSavedSettings);
  const [recentGrIds, setRecentGrIds] = useState(loadSavedRecents);
  const [openTabIds, setOpenTabIds] = useState(['202612081144530308']);
  const [activeGrId, setActiveGrId] = useState('202612081144530308');
  const [isSoftSwitching, setIsSoftSwitching] = useState(false);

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
        allGrs={MOCK_GRS}
        recentGrIds={recentGrIds}
        activeGrId={activeGrId}
        currentView={view}
        onGoHome={() => setView('home')}
        onOpenGr={handleOpenGr}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      <div className="app-main-stage">
        {view === 'workspace' ? (
          <WorkspacePage
            lang={settings.language}
            allGrs={MOCK_GRS}
            openTabIds={openTabIds}
            activeGrId={activeGrId}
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
