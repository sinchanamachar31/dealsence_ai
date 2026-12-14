import React from 'react';
import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { CssBaseline, ThemeProvider, createTheme } from '@mui/material';
import './Console.css';
import RoleLayout from './components/RoleLayout';
import ToastProvider from './components/ToastProvider';
import { SessionProvider, useSession } from './context/SessionContext';
import RolePicker from './pages/RolePicker';
import EnterpriseDashboardPage from './pages/enterprise/DashboardPage';
import EnterprisePromotionsPage from './pages/enterprise/PromotionsPage';
import EnterpriseCreatorsPage from './pages/enterprise/CreatorsPage';
import EnterpriseCampaignsPage from './pages/enterprise/CampaignsPage';
import CreatorProfilePage from './pages/creator/ProfilePage';
import CreatorContentPage from './pages/creator/ContentPage';
import CreatorDemandPage from './pages/creator/DemandPage';
import CreatorOffersPage from './pages/creator/OffersPage';
import AdminOverviewPage from './pages/admin/OverviewPage';
import MatchWorkbenchPage from './pages/admin/MatchWorkbenchPage';
import EvaluationPage from './pages/admin/EvaluationPage';

const theme = createTheme({
  palette: {
    mode: 'light',
    primary: { main: '#0e7490', dark: '#155e75', light: '#cffafe' },
    secondary: { main: '#334155' },
    background: { default: '#f4f7fa', paper: '#ffffff' },
    text: { primary: '#172b3a', secondary: '#526575' },
    success: { main: '#16805d' },
    warning: { main: '#a35b05' },
    error: { main: '#b42335' },
  },
  shape: { borderRadius: 12 },
  typography: {
    fontFamily: '"Inter", "Segoe UI", sans-serif',
    button: { textTransform: 'none', fontWeight: 650 },
  },
});

function ProtectedRole({ role }) {
  const { session } = useSession();
  if (!session) {
    return <Navigate to="/login" replace />;
  }
  if (session.role !== role) {
    return <Navigate to={`/${session.role}`} replace />;
  }
  return <Outlet />;
}

function DefaultRoute() {
  const { session } = useSession();
  return <Navigate to={session ? `/${session.role}` : '/login'} replace />;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<RolePicker />} />
      <Route element={<ProtectedRole role="enterprise" />}>
        <Route path="/enterprise" element={<RoleLayout role="enterprise" />}>
          <Route index element={<EnterpriseDashboardPage />} />
          <Route path="promotions" element={<EnterprisePromotionsPage />} />
          <Route path="creators" element={<EnterpriseCreatorsPage />} />
          <Route path="campaigns" element={<EnterpriseCampaignsPage />} />
        </Route>
      </Route>
      <Route element={<ProtectedRole role="creator" />}>
        <Route path="/creator" element={<RoleLayout role="creator" />}>
          <Route index element={<CreatorProfilePage />} />
          <Route path="content" element={<CreatorContentPage />} />
          <Route path="demand" element={<CreatorDemandPage />} />
          <Route path="offers" element={<CreatorOffersPage />} />
        </Route>
      </Route>
      <Route element={<ProtectedRole role="admin" />}>
        <Route path="/admin" element={<RoleLayout role="admin" />}>
          <Route index element={<AdminOverviewPage />} />
          <Route path="workbench" element={<MatchWorkbenchPage />} />
          <Route path="evaluation" element={<EvaluationPage />} />
        </Route>
      </Route>
      <Route path="*" element={<DefaultRoute />} />
    </Routes>
  );
}

export default function App() {
  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <ToastProvider>
        <SessionProvider>
          <BrowserRouter future={{ v7_relativeSplatPath: true, v7_startTransition: true }}>
            <AppRoutes />
          </BrowserRouter>
        </SessionProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}
