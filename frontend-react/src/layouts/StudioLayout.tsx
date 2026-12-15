import { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useAuth, getApiUrl } from '../contexts/AuthContext';
import { SupportModal } from '../components/SupportModal';
import { PricingDialog } from '../components/ui/PricingDialog';
import { AlertCircle, CheckCircle, HelpCircle, History, LayoutDashboard, LogOut, Menu, Plus, ShieldCheck, User, X } from 'lucide-react';
import axios from 'axios';

const NAV = [
  { to: '/studio', label: 'Overview', icon: LayoutDashboard, end: true, num: '01' },
  { to: '/studio/history', label: 'Archive', icon: History, end: false, num: '02' },
  { to: '/studio/publishing', label: 'Publishing', icon: Plus, end: false, num: '04' },
  { to: '/studio/profile', label: 'Profile', icon: User, end: false, num: '↗' },
];
const MOBILE_NAV = NAV;

function titleFor(pathname: string) {
  if (pathname.includes('history')) return 'Archive';
  if (pathname.includes('publishing')) return 'Publishing';
  if (pathname.includes('profile')) return 'Profile';
  if (pathname.includes('admin')) return 'Admin';
  if (pathname.includes('jobs')) return 'Workspace';
  return 'Overview';
}

export function StudioLayout() {
  const { user, logout, refreshUser } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [supportOpen, setSupportOpen] = useState(false);
  const [pricingOpen, setPricingOpen] = useState(false);
  const [notification, setNotification] = useState<{ type: 'success' | 'error'; message: string } | null>(null);
  const [topbarScrolled, setTopbarScrolled] = useState(false);
  const apiUrl = getApiUrl();

  useEffect(() => {
    setMenuOpen(false);
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, [location.pathname]);

  useEffect(() => {
    const onScroll = () => setTopbarScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (!notification) return;
    const timer = window.setTimeout(() => setNotification(null), 4200);
    return () => window.clearTimeout(timer);
  }, [notification]);

  const showNotification = (type: 'success' | 'error', message: string) => setNotification({ type, message });

  const handleUpgrade = async (plan: 'basic' | 'pro') => {
    try {
      const res = await axios.post(`${apiUrl}/api/v1/payment/create-order`, { plan });
      const order = res.data;
      const options = {
        key: order.key,
        amount: order.amount,
        currency: order.currency || 'INR',
        name: 'AuthoGraph',
        description: `${order.credits} article credits`,
        order_id: order.order_id,
        handler: async (response: any) => {
          try {
            await axios.post(`${apiUrl}/api/v1/payment/verify`, {
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
            });
            await refreshUser();
            setPricingOpen(false);
            showNotification('success', 'Payment successful. Credits added.');
          } catch (error: any) {
            showNotification('error', error.response?.data?.detail || 'Payment verification failed.');
          }
        },
        prefill: { name: user?.full_name || '', email: user?.email || '' },
        theme: { color: '#11110F' },
      };
      const Razorpay = (window as any).Razorpay;
      if (!Razorpay) {
        showNotification('error', 'Payment checkout is unavailable right now.');
        return;
      }
      new Razorpay(options).open();
    } catch {
      showNotification('error', 'Could not initiate payment.');
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/');
  };

  if (!user) return null;

  return (
    <div className="studio-shell">
      {menuOpen && <button className="studio-sidebar-scrim" aria-label="Close menu" onClick={() => setMenuOpen(false)} />}
      <aside className={`studio-sidebar ${menuOpen ? 'is-open' : ''}`}>
        <Link to="/studio" className="studio-logo"><span className="brand-orb" />AuthoGraph</Link>
        <div className="studio-nav-label">Studio</div>
        {NAV.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => `studio-nav-link ${isActive ? 'is-active' : ''}`}>
            <span style={{ display: 'flex', alignItems: 'center', gap: 9 }}><item.icon size={14} />{item.label}</span><span className="nav-count">{item.num}</span>
          </NavLink>
        ))}
        {user.is_admin && (
          <>
            <div className="studio-nav-label">Admin</div>
            <NavLink to="/studio/admin" className={({ isActive }) => `studio-nav-link ${isActive ? 'is-active' : ''}`}>
              <span style={{ display: 'flex', alignItems: 'center', gap: 9 }}><ShieldCheck size={14} />Admin</span><span className="nav-count">↗</span>
            </NavLink>
          </>
        )}
        <div className="studio-nav-label">Account</div>
        <button className="studio-nav-link" type="button" onClick={() => setSupportOpen(true)}><span style={{ display: 'flex', alignItems: 'center', gap: 9 }}><HelpCircle size={14} />Support</span><span className="nav-count">↗</span></button>
        <div className="studio-sidebar-user">
          <div className="studio-avatar">{user.profile_image ? <img src={`${apiUrl}${user.profile_image}?t=${Date.now()}`} alt="" /> : (user.full_name || user.email || 'A').slice(0, 1).toUpperCase()}</div>
          <div style={{ minWidth: 0 }}><strong>{user.full_name || 'Creator'}</strong><span>{user.credits_left} credits · {user.is_premium ? 'Pro' : 'Studio'}</span></div>
        </div>
        <div className="studio-sidebar-actions">
          <button type="button" onClick={() => setPricingOpen(true)} title="Get credits"><Plus size={14} /></button>
          <button type="button" onClick={handleLogout} title="Log out"><LogOut size={14} /></button>
          <button type="button" className="sm:hidden" onClick={() => setMenuOpen(false)} title="Close menu"><X size={14} /></button>
        </div>
      </aside>

      <div className="studio-main">
        <div className="studio-mobile-top">
          <Link to="/studio" className="studio-logo"><span className="brand-orb" />AuthoGraph</Link>
          <div className="studio-mobile-actions">
            <button className="studio-icon-btn" type="button" onClick={() => setPricingOpen(true)} aria-label="Credits"><span className="studio-credit-pill">{user.credits_left} cr</span></button>
            <button className="studio-icon-btn" type="button" onClick={() => setMenuOpen(true)} aria-label="Open menu"><Menu size={17} /></button>
          </div>
        </div>
        <div className="studio-topbar-wrap">
          <div className={`studio-topbar ${topbarScrolled ? 'is-scrolled' : ''}`}>
            <div className="studio-crumb"><span>STUDIO.AUTHOGRAPH</span><span style={{ opacity: .4 }}>/</span><strong>{titleFor(location.pathname)}</strong></div>
            <div className="studio-topbar-actions">
              <button className="studio-icon-btn" type="button" onClick={() => setSupportOpen(true)} aria-label="Support"><HelpCircle size={15} /></button>
              <button className="studio-credit-pill" type="button" onClick={() => setPricingOpen(true)}>{user.credits_left} credits</button>
              <Link to="/studio" className="btn btn-solid btn-sm"><Plus size={13} /> New article</Link>
            </div>
          </div>
        </div>
        <main className="studio-content"><Outlet /></main>
      </div>

      <nav className="studio-tabbar" aria-label="Studio">
        {MOBILE_NAV.map((item) => <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => `studio-tab ${isActive ? 'is-active' : ''}`}><item.icon size={16} /><span>{item.label}</span></NavLink>)}
      </nav>

      {notification && <div className={`toast ${notification.type === 'error' ? 'error' : ''}`} role="status">{notification.type === 'success' ? <CheckCircle size={15} /> : <AlertCircle size={15} />}{notification.message}</div>}
      <SupportModal isOpen={supportOpen} onClose={() => setSupportOpen(false)} />
      <PricingDialog open={pricingOpen} onClose={() => setPricingOpen(false)} onUpgrade={handleUpgrade} />
    </div>
  );
}
