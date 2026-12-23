import { useEffect, useRef, useState } from 'react';
import { useAuth, getApiUrl } from '../contexts/AuthContext';
import { AlertCircle, Camera, Key, Mail, Monitor, Save, ShieldCheck, Smartphone, Trash2, User } from 'lucide-react';
import axios from 'axios';
import { PlatformLogo } from './ui/PlatformLogo';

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
  const [data, setData] = useState({ full_name: '', gender: '', profession: '', source: '', bio: '', devto_api_key: '', hashnode_api_key: '', hashnode_publication_id: '', linkedin_access_token: '', linkedin_urn: '' });
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showHashnodeGuide, setShowHashnodeGuide] = useState(false);
  const [showLinkedinGuide, setShowLinkedinGuide] = useState(false);
  const [showDevtoGuide, setShowDevtoGuide] = useState(false);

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
      full_name: user.full_name || '', gender: user.gender || '', profession: user.profession || '', source: user.source || '', bio: user.bio || '',
      devto_api_key: '', hashnode_api_key: '', hashnode_publication_id: '', linkedin_access_token: '', linkedin_urn: '',
    });
  }, [user]);

  const handleUpdate = async () => {
    setLoading(true); setError(null);
    try {
      const payload: Record<string, string> = { full_name: data.full_name, gender: data.gender, profession: data.profession, source: data.source, bio: data.bio };
      for (const key of ['devto_api_key', 'hashnode_api_key', 'hashnode_publication_id', 'linkedin_access_token', 'linkedin_urn'] as const) {
        const value = data[key].trim();
        if (value) payload[key] = value;
      }
      await axios.patch(`${apiUrl}/api/v1/auth/profile`, payload);
      await refreshUser();
      setData((prev) => ({ ...prev, devto_api_key: '', hashnode_api_key: '', hashnode_publication_id: '', linkedin_access_token: '', linkedin_urn: '' }));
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
  const isConnected = (key: string) => Boolean(user.integrations?.[key]?.connected);

  return (
    <div>
      <header className="studio-page-head">
        <div><div className="mono studio-eyebrow">Account / Profile</div><h1 className="studio-title">Your studio,<br /><span className="dim">your settings.</span></h1></div>
        <p>Identity, writing context, integrations and active sessions — all in one place.</p>
      </header>

      <div className="profile-grid">
        <div className="studio-stack">
          <section className="panel profile-card profile-card-center">
            <div className="profile-avatar-wrap">
              <div className="profile-avatar">{user.profile_image ? <img src={`${apiUrl}${user.profile_image}?t=${Date.now()}`} alt="" /> : <User size={40} />}</div>
              <button type="button" className="profile-avatar-edit" onClick={() => fileInputRef.current?.click()} aria-label="Change avatar"><Camera size={14} /></button>
              <input ref={fileInputRef} type="file" accept="image/*" onChange={handleImageUpload} style={{ display: 'none' }} />
              {uploading && <div className="helper-text" style={{ marginTop: 8 }}>Uploading…</div>}
            </div>
            <h2 className="profile-name">{user.full_name || 'Creator'}</h2>
            <p className="profile-role">{user.profession || 'Writer'} · {user.is_premium ? 'Pro' : 'Studio'}</p>
            <div className="profile-balance"><span>Credit balance</span><strong>{user.credits_left}</strong></div>
            <div className="profile-balance"><span>Email</span><span className="mono" style={{ color: 'var(--muted)', fontSize: 8 }}><Mail size={11} /> {user.email}</span></div>
            <button type="button" className="btn btn-block" style={{ marginTop: 18 }} onClick={onBack}>← Back to studio</button>
          </section>

          <section className="panel profile-card">
            <div className="profile-section-title"><ShieldCheck size={17} /> Active sessions {sessionsLoading && <span className="mono" style={{ color: 'var(--muted)' }}>…</span>}</div>
            {sessions.map((session) => {
              const mobile = /mobile|iphone|android/i.test(session.user_agent || '');
              return (
                <div className="session-row" key={session.id}>
                  <div className="session-row-top">
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>{mobile ? <Smartphone size={13} /> : <Monitor size={13} />}<span style={{ fontSize: 11, color: 'var(--ivory-2)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{session.user_agent || 'Unknown device'}</span></div>
                    {session.current ? <span className="status-pill completed"><i />This device</span> : <button type="button" className="studio-icon-btn" onClick={() => handleRevokeSession(session.id)} aria-label="Revoke session"><Trash2 size={13} /></button>}
                  </div>
                  <p>{session.ip || 'Unknown IP'} · last used {new Date(session.last_used_at).toLocaleString()}</p>
                </div>
              );
            })}
            {!sessionsLoading && sessions.length === 0 && <p className="helper-text">No active sessions.</p>}
          </section>
        </div>

        <section className="panel">
          <div className="panel-head"><span className="mono">Profile / Personal details</span><span className="mono">{user.email}</span></div>
          <div className="panel-body">
            {error && <div className="auth-error" style={{ marginBottom: 16 }}>{error}</div>}
            {success && <div className="auth-error" style={{ borderColor: 'var(--line-strong)', color: 'var(--ivory-2)', background: 'rgba(236,230,218,.04)', marginBottom: 16 }}>Profile updated.</div>}
            <div className="form-grid">
              <div className="field"><label>Full name</label><input value={data.full_name} onChange={(event) => setData({ ...data, full_name: event.target.value })} className="input" /></div>
              <div className="field"><label>Profession</label><input value={data.profession} onChange={(event) => setData({ ...data, profession: event.target.value })} className="input" /></div>
            </div>
            <div className="field" style={{ marginTop: 16 }}><label>Bio / context</label><textarea value={data.bio} onChange={(event) => setData({ ...data, bio: event.target.value })} rows={4} className="textarea" placeholder="How do you write? What should the studio know?" /></div>

            <div className="profile-section">
              <div className="profile-section-title"><Key size={17} /> Integrations vault</div>
              <div className="integration-card">
                <div className="integration-head"><div className="integration-title"><span className="integration-mark"><PlatformLogo platform="linkedin" size={16} /></span><div><h4>LinkedIn</h4><p>Social teaser · direct publishing</p></div></div><div style={{ display: 'flex', gap: 8, alignItems: 'center' }}><button type="button" className="mono" style={{ color: 'var(--muted)' }} onClick={() => setShowLinkedinGuide((v) => !v)}>{showLinkedinGuide ? 'Hide guide' : 'Setup guide'}</button><span className={`status-pill ${isConnected('linkedin') ? 'completed' : ''}`}><i />{isConnected('linkedin') ? 'Connected' : 'Disconnected'}</span></div></div>
                {showLinkedinGuide && <div className="integration-guide">Create a LinkedIn app, request <strong>Sign In with LinkedIn using OpenID Connect</strong> and <strong>Share on LinkedIn</strong>, then generate a token with <code>openid</code>, <code>profile</code> and <code>w_member_social</code>. Paste it below. Your Person ID can be fetched automatically.</div>}
                <div className="form-grid"><div className="field"><label>Access token</label><input type="password" autoComplete="new-password" value={data.linkedin_access_token} onChange={(event) => setData({ ...data, linkedin_access_token: event.target.value })} className="input" placeholder={isConnected('linkedin') ? 'Enter a new token to replace' : 'Paste access token'} /></div><div className="field"><label>Person ID</label><input type="text" value={data.linkedin_urn} onChange={(event) => setData({ ...data, linkedin_urn: event.target.value })} className="input" placeholder="Auto-fetched if omitted" /></div></div>
              </div>

              <div className="integration-card">
                <div className="integration-head"><div className="integration-title"><span className="integration-mark"><PlatformLogo platform="devto" size={16} /></span><div><h4>Dev.to</h4><p>Developer publishing · direct publishing</p></div></div><div style={{ display: 'flex', gap: 8, alignItems: 'center' }}><button type="button" className="mono" style={{ color: 'var(--muted)' }} onClick={() => setShowDevtoGuide((v) => !v)}>{showDevtoGuide ? 'Hide guide' : 'How to find?'}</button><span className={`status-pill ${isConnected('devto') ? 'completed' : ''}`}><i />{isConnected('devto') ? 'Connected' : 'Disconnected'}</span></div></div>
                {showDevtoGuide && <div className="integration-guide">Go to <a href="https://dev.to/settings/extensions" target="_blank" rel="noopener noreferrer">Dev.to Settings → Extensions</a>, generate a DEV Community API key, and paste it below.</div>}
                <div className="field"><label>API key</label><input type="password" autoComplete="off" value={data.devto_api_key} onChange={(event) => setData({ ...data, devto_api_key: event.target.value })} className="input" placeholder={isConnected('devto') ? 'Enter a new key to replace' : 'Enter Dev.to API key'} /></div>
              </div>

              <div className="integration-card">
                <div className="integration-head"><div className="integration-title"><span className="integration-mark"><PlatformLogo platform="hashnode" size={16} /></span><div><h4>Hashnode</h4><p>Developer publication · direct publishing</p></div></div><div style={{ display: 'flex', gap: 8, alignItems: 'center' }}><button type="button" className="mono" style={{ color: 'var(--muted)' }} onClick={() => setShowHashnodeGuide((v) => !v)}>{showHashnodeGuide ? 'Hide guide' : 'How to find?'}</button><span className={`status-pill ${isConnected('hashnode') ? 'completed' : ''}`}><i />{isConnected('hashnode') ? 'Connected' : 'Disconnected'}</span></div></div>
                {showHashnodeGuide && <div className="integration-guide">Create a personal access token in <a href="https://hashnode.com/settings/developer" target="_blank" rel="noopener noreferrer">Hashnode → Developer</a>. Your publication ID is the segment in your dashboard URL: <code>hashnode.com/[ID]/dashboard</code>.</div>}
                <div className="form-grid"><div className="field"><label>Personal access token</label><input type="password" autoComplete="off" value={data.hashnode_api_key} onChange={(event) => setData({ ...data, hashnode_api_key: event.target.value })} className="input" placeholder={isConnected('hashnode') ? 'Enter a new token to replace' : 'Personal access token'} /></div><div className="field"><label>Publication ID</label><input type="text" value={data.hashnode_publication_id} onChange={(event) => setData({ ...data, hashnode_publication_id: event.target.value })} className="input" placeholder="Publication ID" /></div></div>
              </div>

              <div className="integration-card" style={{ marginBottom: 0 }}>
                <div className="integration-head"><div className="integration-title"><span className="integration-mark"><PlatformLogo platform="medium" size={16} /></span><div><h4>Medium</h4><p>Official import flow</p></div></div><span className="status-pill"><i />URL import</span></div>
                <p className="helper-text">Medium restricts new API integrations. Create a public share link from any article, then use Medium's official Import Story tool. No credentials are required.</p>
              </div>
            </div>

            <div className="form-actions"><span className="helper-text">Secrets are write-only. Existing values are never shown.</span><button type="button" className="btn btn-solid" onClick={handleUpdate} disabled={loading}>{loading ? 'Saving…' : <><Save size={13} /> Save all changes</>}</button></div>
          </div>
        </section>
      </div>
    </div>
  );
}
