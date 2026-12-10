import { useState } from 'react';
import HomePage from './pages/HomePage';
import WorkspacePage from './pages/WorkspacePage';
import { MOCK_GRS } from './data/mockGrs';
import './App.css';

function App() {
  const [view, setView] = useState('home');
  const [recentGrIds, setRecentGrIds] = useState([
    '202612081144530308',
    'EDU-2024-CR-18',
    'TE-2023-CR-42',
  ]);
  const [openTabIds, setOpenTabIds] = useState(['202612081144530308']);
  const [activeGrId, setActiveGrId] = useState('202612081144530308');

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

  if (view === 'workspace') {
    return (
      <WorkspacePage
        allGrs={MOCK_GRS}
        openTabIds={openTabIds}
        activeGrId={activeGrId}
        onSelectTab={setActiveGrId}
        onCloseTab={handleCloseTab}
        onOpenGrFromSearch={handleOpenGr}
        onGoHome={() => setView('home')}
      />
    );
  }

  return <HomePage recentGrIds={recentGrIds} onOpenGr={handleOpenGr} />;
}

export default App;
