import { lazy, ReactNode, Suspense } from 'react';
import { GoogleOAuthProvider } from '@react-oauth/google';
import { Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { LoadingScreen } from './components/LoadingScreen';
import { ErrorBoundary } from './components/ErrorBoundary';
import { MaintenanceBanner } from './components/ui/MaintenanceBanner';
import { NotFoundPage } from './pages/NotFoundPage';
import { ServerUnavailablePage } from './pages/ServerUnavailablePage';

const LandingPage = lazy(() => import('./pages/marketing/LandingPage').then((m) => ({ default: m.LandingPage })));
const LoginPage = lazy(() => import('./components/LoginPage').then((m) => ({ default: m.LoginPage })));
const OnboardingWizard = lazy(() => import('./components/OnboardingWizard').then((m) => ({ default: m.OnboardingWizard })));
const StudioLayout = lazy(() => import('./layouts/StudioLayout').then((m) => ({ default: m.StudioLayout })));
const BlogGenerator = lazy(() => import('./components/BlogGenerator').then((m) => ({ default: m.BlogGenerator })));
const BlogHistory = lazy(() => import('./components/BlogHistory').then((m) => ({ default: m.BlogHistory })));
const ProfilePage = lazy(() => import('./components/ProfilePage').then((m) => ({ default: m.ProfilePage })));
const AdminDashboard = lazy(() => import('./components/AdminDashboard').then((m) => ({ default: m.AdminDashboard })));
const PublicBlogViewer = lazy(() => import('./components/PublicBlogViewer').then((m) => ({ default: m.PublicBlogViewer })));
const PublishingPage = lazy(() => import('./pages/studio/PublishingPage').then((m) => ({ default: m.PublishingPage })));
const ConnectionPage = lazy(() => import('./pages/studio/ConnectionPage').then((m) => ({ default: m.ConnectionPage })));

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || '';

function Protected({ children }: { children: ReactNode }) {
  const { user, isLoading, serverIssue } = useAuth();
  const location = useLocation();
  if (isLoading) return <LoadingScreen />;
  if (serverIssue) return <ServerUnavailablePage />;
  if (!user) {
    const next = `${location.pathname}${location.search}`;
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />;
  }
  if (!user.onboarding_completed && location.pathname !== '/onboarding') {
    return <Navigate to="/onboarding" replace />;
  }
  return <>{children}</>;
}

function OnboardingRoute() {
  const { user, isLoading, serverIssue } = useAuth();
  const navigate = useNavigate();
  if (isLoading) return <LoadingScreen />;
  if (serverIssue) return <ServerUnavailablePage />;
  if (!user) return <Navigate to="/login?next=%2Fonboarding" replace />;
  if (user.onboarding_completed) return <Navigate to="/studio" replace />;
  return <OnboardingWizard onComplete={() => navigate('/studio', { replace: true })} />;
}

function StudioHome() {
  const navigate = useNavigate();
  return <BlogGenerator onNavigateToConnection={(platform) => navigate(`/studio/publishing/${platform}`)} onRequireAuth={() => true} />;
}

function StudioJob() {
  const { jobId } = useParams();
  const navigate = useNavigate();
  return <BlogGenerator initialJobId={jobId} onNavigateToConnection={(platform) => navigate(`/studio/publishing/${platform}`)} onRequireAuth={() => true} onReset={() => navigate('/studio')} />;
}

function HistoryPage() {
  const navigate = useNavigate();
  return <BlogHistory onSelect={(id) => navigate(`/studio/jobs/${id}`)} />;
}

function ProfileRoute() {
  const navigate = useNavigate();
  return <ProfilePage onBack={() => navigate('/studio')} />;
}

function AdminRoute() {
  const { user } = useAuth();
  const navigate = useNavigate();
  if (!user?.is_admin) return <Navigate to="/studio" replace />;
  return <AdminDashboard onBack={() => navigate('/studio')} />;
}

function AppRoutes() {
  return (
    <Suspense fallback={<LoadingScreen />}>
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/onboarding" element={<OnboardingRoute />} />
      <Route path="/studio" element={<Protected><StudioLayout /></Protected>}>
        <Route index element={<StudioHome />} />
        <Route path="history" element={<HistoryPage />} />
        <Route path="jobs/:jobId" element={<StudioJob />} />
        <Route path="publishing" element={<PublishingPage />} />
        <Route path="publishing/:platform" element={<ConnectionPage />} />
        <Route path="profile" element={<ProfileRoute />} />
        <Route path="admin" element={<AdminRoute />} />
      </Route>
      <Route path="/share/:jobId" element={<PublicBlogViewer />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
    </Suspense>
  );
}

export default function App() {
  const app = (
    <AuthProvider>
      <AppRoutes />
    </AuthProvider>
  );

  return (
    <ErrorBoundary>
      <MaintenanceBanner />
      {GOOGLE_CLIENT_ID ? (
        <GoogleOAuthProvider clientId={GOOGLE_CLIENT_ID}>{app}</GoogleOAuthProvider>
      ) : app}
    </ErrorBoundary>
  );
}
