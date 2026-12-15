import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth, getApiUrl } from '../contexts/AuthContext';
import { Mail, ShieldCheck, ArrowRight, Loader2 } from 'lucide-react';
import { GoogleLogin } from '@react-oauth/google';
import axios from 'axios';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || '';

function apiErrorMessage(error: any, fallback: string) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((item: any) => item?.msg || String(item)).join(' ');
  return fallback;
}

export function LoginPage() {
  const { login, user } = useAuth();
  const [email, setEmail] = useState('');
  const [otp, setOtp] = useState('');
  const [step, setStep] = useState<'email' | 'otp'>('email');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [emailTouched, setEmailTouched] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const requestedNext = new URLSearchParams(location.search).get('next') || '/studio';
  const next = requestedNext.startsWith('/') && !requestedNext.startsWith('//') ? requestedNext : '/studio';
  const apiUrl = getApiUrl();

  useEffect(() => {
    if (user) navigate(next, { replace: true });
  }, [user, navigate, next]);

  const normalizedEmail = email.trim();
  const emailIsValid = EMAIL_RE.test(normalizedEmail);

  const validateEmail = () => {
    setEmailTouched(true);
    if (!normalizedEmail) {
      setError('Enter your email address.');
      return false;
    }
    if (!EMAIL_RE.test(normalizedEmail)) {
      setError('Enter a valid email address, for example name@example.com.');
      return false;
    }
    setError('');
    return true;
  };

  const handleSendOTP = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validateEmail()) return;
    setLoading(true);
    setError('');
    try {
      await axios.post(`${apiUrl}/api/v1/auth/send-otp`, { identifier: normalizedEmail });
      setEmail(normalizedEmail);
      setStep('otp');
    } catch (err: any) {
      setError(apiErrorMessage(err, 'Failed to send OTP. Try again.'));
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOTP = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!/^\d{6}$/.test(otp)) {
      setError('Enter the 6-digit code from your email.');
      return;
    }
    setLoading(true);
    setError('');
    try {
      await axios.post(`${apiUrl}/api/v1/auth/verify-otp`, { identifier: normalizedEmail, code: otp });
      await login();
      navigate(next, { replace: true });
    } catch (err: any) {
      setError(apiErrorMessage(err, 'Invalid or expired OTP.'));
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleSuccess = async (response: any) => {
    setLoading(true);
    setError('');
    try {
      await axios.post(`${apiUrl}/api/v1/auth/google-login`, { token: response.credential });
      await login();
      navigate(next, { replace: true });
    } catch (err: any) {
      setError(apiErrorMessage(err, 'Google Login failed.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <section className="auth-story">
        <Link className="auth-brand" to="/"><span className="brand-orb" /> AuthoGraph</Link>
        <div className="auth-story-body">
          <div className="mono" style={{ color: 'var(--muted)', marginBottom: 22 }}>Studio access / Workspace</div>
          <h1 className="auth-story-title">Ideas,<br /><span>engineered</span><br /><em>into authority.</em></h1>
          <p className="auth-story-copy">One idea becomes a researched, edited, measured, publishable article — carried by a production spine built for real work.</p>
        </div>
        <div>
          <div className="auth-story-quote">“A successful publish is not an event. It is a durable fact.”</div>
        </div>
      </section>

      <section className="auth-panel-wrap">
        <div className="auth-panel">
          <div className="auth-panel-head">
            <div className="auth-panel-icon"><ShieldCheck size={22} /></div>
            <h1>Welcome back.</h1>
            <p>Secure access to your writing studio.</p>
          </div>

          {error && <div className="auth-error" role="alert" aria-live="polite">{error}</div>}

          {step === 'email' ? (
            <div className="auth-form" style={{ marginTop: error ? 14 : 0 }}>
              {GOOGLE_CLIENT_ID ? (
                <>
                  <div className="auth-google">
                    <GoogleLogin
                      onSuccess={handleGoogleSuccess}
                      onError={() => setError('Google Sign-In failed')}
                      useOneTap
                      theme="filled_black"
                      shape="pill"
                      text="continue_with"
                      width="250px"
                    />
                  </div>
                  <div className="auth-divider">or continue with email</div>
                </>
              ) : (
                <>
                  <div className="auth-note">Google sign-in is not configured in this build. Use email below.</div>
                  <div className="auth-divider">continue with email</div>
                </>
              )}
              <form onSubmit={handleSendOTP} className="auth-form">
                <div className="field">
                  <label htmlFor="auth-email">Email address</label>
                  <div style={{ position: 'relative' }}>
                    <Mail size={15} style={{ position: 'absolute', left: 13, top: 12, color: 'var(--muted)' }} />
                    <input id="auth-email" required type="email" autoComplete="email" autoCapitalize="none" spellCheck={false} placeholder="name@example.com" className="input" style={{ paddingLeft: 38 }} value={email} aria-invalid={emailTouched && !emailIsValid} onChange={(e) => { setEmail(e.target.value); if (error) setError(''); }} onBlur={() => { if (email.trim()) validateEmail(); }} />
                  </div>
                </div>
                <button type="submit" disabled={loading} className="btn btn-solid btn-block">
                  {loading ? <Loader2 size={15} className="animate-spin" /> : 'Continue with OTP'} <ArrowRight size={15} />
                </button>
              </form>
            </div>
          ) : (
            <form onSubmit={handleVerifyOTP} className="auth-form" style={{ marginTop: 8 }}>
              <div className="field">
                <label htmlFor="auth-otp">Verification code</label>
                <input id="auth-otp" required type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" placeholder="000000" maxLength={6} className="input" style={{ textAlign: 'center', fontSize: 24, letterSpacing: '.35em' }} value={otp} aria-invalid={otp.length > 0 && otp.length !== 6} onChange={(e) => { setOtp(e.target.value.replace(/\D/g, '').slice(0, 6)); if (error) setError(''); }} />
                <p className="helper-text" style={{ textAlign: 'center', marginTop: 6 }}>We sent a 6-digit code to {email}</p>
              </div>
              <button type="submit" disabled={loading || otp.length !== 6} className="btn btn-solid btn-block">
                {loading ? <Loader2 size={15} className="animate-spin" /> : 'Verify & enter studio'}
              </button>
              <button type="button" className="btn btn-block" onClick={() => { setStep('email'); setOtp(''); setError(''); }}>Change email</button>
            </form>
          )}
          <div className="auth-back"><Link to="/">← Back to AuthoGraph</Link></div>
        </div>
      </section>
    </div>
  );
}
