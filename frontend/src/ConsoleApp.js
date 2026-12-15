import RuntimePage, {BenchmarkPage} from './components/RuntimePage';
import React, {useEffect, useState} from 'react';
import {apiGet} from './api/client';
import {useLocation} from 'react-router-dom';
import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { CssBaseline, ThemeProvider, createTheme } from '@mui/material';
import './Console.css';
import './Aurora.css';
import RoleLayout from './components/RoleLayout';
import ToastProvider from './components/ToastProvider';
import { SessionProvider, useSession } from './context/SessionContext';
import RolePicker from './pages/RolePicker';
import EnterpriseDashboardPage from './pages/enterprise/DashboardPage';
import EnterprisePromotionsPage from './pages/enterprise/PromotionsPage';
import EnterpriseCreatorsPage from './pages/enterprise/CreatorsPage';
import CampaignWorkspace from './pages/CampaignWorkspace';
import EnterpriseDemandPage from './pages/enterprise/DemandPage';
import EnterpriseStudioPage from './pages/enterprise/StudioPage';
import ProductComparisonPage from './pages/enterprise/ProductComparisonPage';
import ReportsPage from './pages/enterprise/ReportsPage';
import AnalyticsPage from './pages/enterprise/AnalyticsPage';
import CreatorProfilePage from './pages/creator/ProfilePage';
import CreatorContentPage from './pages/creator/ContentPage';
import CreatorDemandPage from './pages/creator/DemandPage';
import CreatorOffersPage from './pages/creator/OffersPage';
import AdminOverviewPage from './pages/admin/OverviewPage';
import MatchWorkbenchPage from './pages/admin/MatchWorkbenchPage';
import EvaluationPage from './pages/admin/EvaluationPage';

const theme = createTheme({
  palette: {
    mode: 'dark',
    primary: { main: '#8b5cf6', dark: '#6d28d9', light: '#c4b5fd' },
    secondary: { main: '#22d3ee' },
    background: { default: '#070b14', paper: '#101827' },
    text: { primary: '#f8fafc', secondary: '#94a3b8' },
    success: { main: '#34d399' },
    warning: { main: '#fbbf24' },
    error: { main: '#fb7185' },
  },
  shape: { borderRadius: 12 },
  typography: {
    fontFamily: '"Inter", "Segoe UI", sans-serif',
    button: { textTransform: 'none', fontWeight: 650 },
  },
});

function EnterpriseGate({id}) {
  const [allowed, setAllowed] = useState(null);
  const {pathname} = useLocation();
  useEffect(()=>{
    let current=true;
    const verify=()=>apiGet('/api/enterprise/enterprises',{quiet:true})
      .then(rows=>{if(current) setAllowed(rows.some(row=>row.id===id));})
      .catch(()=>{if(current) setAllowed(false);});
    verify();
    window.addEventListener('focus',verify);
    return ()=>{current=false;window.removeEventListener('focus',verify);};
  },[id,pathname]);
  if(allowed===null) return <p>Checking business access…</p>;
  return allowed?<Outlet/>:<Navigate to="/login" replace/>;
}

function ProtectedRole({ role }) {
  const { session } = useSession();
  if (!session) {
    return <Navigate to="/login" replace />;
  }
  if (session.role !== role) {
    return <Navigate to={`/${session.role}`} replace />;
  }
  return role==='enterprise'?<EnterpriseGate id={session.enterpriseId}/>:<Outlet />;
}

function DefaultRoute() {
  const { session } = useSession();
  return <Navigate to={session ? `/${session.role}` : '/login'} replace />;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/creator/collaborations" element={<CampaignWorkspace creator />} />
      <Route path="/" element={<RolePicker />} />
      <Route path="/login" element={<RolePicker />} />
      <Route element={<ProtectedRole role="enterprise" />}>
        <Route path="/enterprise" element={<RoleLayout role="enterprise" />}>
          <Route index element={<EnterpriseDashboardPage />} />
          <Route path="promotions" element={<EnterprisePromotionsPage />} />
          <Route path="creators" element={<EnterpriseCreatorsPage />} />
          <Route path="campaigns" element={<CampaignWorkspace />} />
          <Route path="demand" element={<EnterpriseDemandPage />} />
          <Route path="studio"  element={<EnterpriseStudioPage />} />
          <Route path="compare" element={<ProductComparisonPage />} />
          <Route path="analytics" element={<AnalyticsPage />} />
          <Route path="reports" element={<ReportsPage />} />
        </Route>
      </Route>
      <Route element={<ProtectedRole role="creator" />}>
        <Route path="/creator" element={<RoleLayout role="creator" />}>
          <Route index element={<CreatorProfilePage />} />
          <Route path="content" element={<CreatorContentPage />} />
          <Route path="demand" element={<CreatorDemandPage />} />
          <Route path="offers" element={<RuntimePage page={CreatorOffersPage} />} />
        </Route>
      </Route>
      <Route element={<ProtectedRole role="admin" />}>
        <Route path="/admin" element={<RoleLayout role="admin" />}>
          <Route index element={<RuntimePage page={AdminOverviewPage} />} />
          <Route path="workbench" element={<RuntimePage page={MatchWorkbenchPage} audience={EnterpriseStudioPage} />} />
          <Route path="evaluation" element={<RuntimePage page={EvaluationPage} audience={BenchmarkPage} />} />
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
