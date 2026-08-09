import { useEffect, useState } from 'react';
import Sidebar from './components/Sidebar';
import Dashboard from './pages/Dashboard';
import Tickets from './pages/Tickets';

type AdminRoute = '/approvals' | '/tickets';

function currentRoute(): AdminRoute {
  return window.location.pathname === '/tickets' ? '/tickets' : '/approvals';
}

function App() {
  const [route, setRoute] = useState<AdminRoute>(currentRoute);

  useEffect(() => {
    if (window.location.pathname === '/') {
      window.history.replaceState({}, '', '/approvals');
    }
    const onPopState = () => setRoute(currentRoute());
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const navigate = (next: AdminRoute) => {
    window.history.pushState({}, '', next);
    setRoute(next);
  };

  return (
    <div className="app-container">
      <Sidebar activeRoute={route} onNavigate={navigate} />
      <main className="main-content">
        {route === '/tickets' ? <Tickets /> : <Dashboard />}
      </main>
    </div>
  );
}

export default App;
