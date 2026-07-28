import type { MouseEvent } from 'react';
import { ShieldCheck, Ticket, LogOut } from 'lucide-react';

type AdminRoute = '/approvals' | '/tickets';

interface SidebarProps {
  activeRoute: AdminRoute;
  onNavigate: (route: AdminRoute) => void;
}

const Sidebar = ({ activeRoute, onNavigate }: SidebarProps) => {
  const navigate = (event: MouseEvent<HTMLAnchorElement>, route: AdminRoute) => {
    event.preventDefault();
    onNavigate(route);
  };

  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <ShieldCheck size={24} color="var(--primary)" />
        <span>Admin Portal</span>
      </div>
      
      <nav className="sidebar-nav">
        <a
          href="/approvals"
          className={`nav-item ${activeRoute === '/approvals' ? 'active' : ''}`}
          aria-current={activeRoute === '/approvals' ? 'page' : undefined}
          onClick={(event) => navigate(event, '/approvals')}
        >
          <ShieldCheck size={18} />
          Pending Approvals
        </a>
        
        <a
          href="/tickets"
          className={`nav-item ${activeRoute === '/tickets' ? 'active' : ''}`}
          aria-current={activeRoute === '/tickets' ? 'page' : undefined}
          onClick={(event) => navigate(event, '/tickets')}
        >
          <Ticket size={18} />
          Support Tickets
        </a>
      </nav>
      
      <div style={{ padding: '1.5rem', borderTop: '1px solid var(--panel-border)' }}>
        <button 
          className="nav-item" 
          style={{ width: '100%', background: 'transparent', border: 'none', cursor: 'pointer' }}
          onClick={() => alert("Logged out")}
        >
          <LogOut size={18} />
          Sign Out
        </button>
      </div>
    </aside>
  );
};

export default Sidebar;
