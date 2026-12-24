import { useEffect, useRef, useState } from 'react';
import { useAuth, getApiUrl } from '../contexts/AuthContext';
import { Camera, Mail, Monitor, Save, Smartphone, Trash2, User } from 'lucide-react';
import axios from 'axios';
import { parseApiDate } from '../lib/date';

interface UserSession {
  id: string;
  user_agent?: string | null;
  ip?: string | null;
  created_at: string;
  last_used_at: string;
  expires_at: string;
  current: boolean;
}

export function ProfilePage({ onBack }: { onBack: () => void }) {
  const { user, refreshUser } = useAuth();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const apiUrl = getApiUrl();
  const [sessions, setSessions] = useState<UserSession[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [data, setData] = useState({ full_name: '', profession: '', bio: '' });
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSessions = async () => {
    setSessionsLoading(true);
    try { const res = await axios.get(`${apiUrl}/api/v1/auth/sessions`); setSessions(res.data); }
    catch { setSessions([]); }
    finally { setSessionsLoading(false); }
  };

  const handleRevokeSession = async (sessionId: string) => {
    try { await axios.delete(`${apiUrl}/api/v1/auth/sessions/${sessionId}`); await loadSessions(); }
    catch { setError('Could not revoke that session.'); }
  };

  useEffect(() => { if (user) loadSessions(); }, [user?.id]);
  useEffect(() => {
    if (!user) return;
    setData({
      full_name: user.full_name || '',
      profession: user.profession || '',
      bio: user.bio || '',
    });
  }, [user]);

  const handleUpdate = async () => {
    setLoading(true); setError(null);
    try {
      await axios.patch(`${apiUrl}/api/v1/auth/profile`, {
        full_name: data.full_name,
        profession: data.profession,
        bio: data.bio,
      });
      await refreshUser();
      setSuccess(true);
      setTimeout(() => setSuccess(false), 3000);
    } catch (e: any) { setError(e.response?.data?.detail || 'Failed to update profile.'); }
    finally { setLoading(false); }
  };

  const handleImageUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true); setError(null);
    const formData = new FormData(); formData.append('file', file);
    try { await axios.post(`${apiUrl}/api/v1/auth/profile-image`, formData, { headers: { 'Content-Type': 'multipart/form-data' } }); await refreshUser(); }
    catch { setError('Failed to upload image.'); }
    finally { setUploading(false); }
  };

  if (!user) return null;

  return (
    <div className="profile-page">
      <header className="profile-head">
        <div>
          <h1 className="studio-title">Your studio,<br /><span className="dim">your settings.</span></h1>
          <p className="profile-lead">Your identity, writing context and active sessions.</p>
        </div>
        <button type="button" className="profile-back" onClick={onBack}>← Back to studio</button>
      </header>

      <section className="profile-identity">
        <div className="profile-avatar-wrap">
          <div className="profile-avatar">{user.profile_image ? <img src={`${apiUrl}${user.profile_image}?t=${Date.now()}`} alt="" /> : <User size={36} />}</div>
          <button type="button" className="profile-avatar-edit" onClick={() => fileInputRef.current?.click()} aria-label="Change avatar"><Camera size={13} /></button>
          <input ref={fileInputRef} type="file" accept="image/*" onChange={handleImageUpload} style={{ display: 'none' }} />
          {uploading && <div className="helper-text" style={{ marginTop: 8 }}>Uploading…</div>}
        </div>
        <div className="profile-identity-copy">
          <h2 className="profile-name">{user.full_name || 'Creator'}</h2>
          <p className="profile-role">{user.profession || 'Writer'} · {user.is_premium ? 'Pro' : 'Studio'}</p>
          <p className="profile-email"><Mail size={12} /> {user.email}</p>
        </div>
        <div className="profile-credit-inline">
          <span className="mono">Credits</span>
          <strong>{user.credits_left}</strong>
        </div>
      </section>

      <section className="profile-section">
        <div className="profile-section-head">
          <h2>Personal details</h2>
          <span className="mono">{user.email}</span>
        </div>
        {error && <div className="auth-error" style={{ marginTop: 18 }}>{error}</div>}
        {success && <div className="connection-notice" style={{ marginTop: 18 }}>Profile updated.</div>}
        <div className="profile-form">
          <div className="form-grid">
            <div className="field"><label>Full name</label><input value={data.full_name} onChange={(event) => setData({ ...data, full_name: event.target.value })} className="input" /></div>
            <div className="field"><label>Profession</label><input value={data.profession} onChange={(event) => setData({ ...data, profession: event.target.value })} className="input" /></div>
          </div>
          <div className="field"><label>Bio / context</label><textarea value={data.bio} onChange={(event) => setData({ ...data, bio: event.target.value })} rows={4} className="textarea" placeholder="How do you write? What should the studio know?" /></div>
          <div className="profile-form-actions">
            <span className="helper-text">Update how your name and writing context appear across the studio.</span>
            <button type="button" className="btn btn-solid" onClick={handleUpdate} disabled={loading}>{loading ? 'Saving…' : <><Save size={13} /> Save changes</>}</button>
          </div>
        </div>
      </section>

      <section className="profile-section">
        <div className="profile-section-head">
          <h2>Active sessions</h2>
          <span className="mono">{sessions.length} {sessions.length === 1 ? 'device' : 'devices'}</span>
        </div>
        {sessionsLoading && <p className="helper-text profile-empty">Loading sessions…</p>}
        {!sessionsLoading && sessions.length === 0 && <p className="helper-text profile-empty">No active sessions.</p>}
        {sessions.length > 0 && (
          <div className="profile-session-list">
            {sessions.map((session) => {
              const mobile = /mobile|iphone|android/i.test(session.user_agent || '');
              return (
                <div className="profile-session" key={session.id}>
                  <span className="profile-session-icon">{mobile ? <Smartphone size={16} /> : <Monitor size={16} />}</span>
                  <div className="profile-session-info">
                    <strong>{session.user_agent || 'Unknown device'}</strong>
                    <p>{session.ip || 'Unknown IP'} · last used {parseApiDate(session.last_used_at)?.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) || 'unknown'}</p>
                  </div>
                  {session.current ? (
                    <span className="profile-session-current"><i />This device</span>
                  ) : (
                    <button type="button" className="studio-icon-btn" onClick={() => handleRevokeSession(session.id)} aria-label="Revoke session"><Trash2 size={14} /></button>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
