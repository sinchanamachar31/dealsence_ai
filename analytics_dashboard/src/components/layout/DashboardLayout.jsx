import { useEffect, useState } from 'react';
import Sidebar from './Sidebar';
import Header from './Header';
import './DashboardLayout.css';

export default function DashboardLayout({
  activeSection,
  onSelectSection,
  pageTitle,
  searchQuery,
  onSearchChange,
  showSearch = true,
  adminProfile,
  notificationPrefs,
  onProfileClick,
  children,
}) {
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  useEffect(() => {
    if (!isSidebarOpen) {
      return undefined;
    }

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setIsSidebarOpen(false);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isSidebarOpen]);

  return (
    <div className="dashboard-layout">
      {isSidebarOpen && (
        <div
          className="dashboard-layout__backdrop"
          onClick={() => setIsSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <Sidebar
        activeItem={activeSection || 'overview'}
        onSelectItem={onSelectSection}
        isOpen={isSidebarOpen}
        onClose={() => setIsSidebarOpen(false)}
      />

      <div className="dashboard-layout__content">
        <Header
          title={pageTitle}
          searchQuery={searchQuery}
          onSearchChange={onSearchChange}
          showSearch={showSearch}
          onMenuToggle={() => setIsSidebarOpen((prev) => !prev)}
          isSidebarOpen={isSidebarOpen}
          adminProfile={adminProfile}
          notificationPrefs={notificationPrefs}
          onProfileClick={onProfileClick}
        />

        <main className="dashboard-layout__main">
          <div className="dashboard-layout__container">{children}</div>
        </main>
      </div>
    </div>
  );
}
