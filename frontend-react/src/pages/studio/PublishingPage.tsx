import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { ArrowUpRight, Globe2, RefreshCw, ShieldCheck } from 'lucide-react';
import { getApiUrl, useAuth } from '../../contexts/AuthContext';
import { PlatformLogo } from '../../components/ui/PlatformLogo';

type HistoryItem = { job_id: string; status: string; blog_title: string; created_at?: string };

const DESTINATIONS = [
  { key: 'devto' as const, name: 'Dev.to', detail: 'Native formatting for developer readers' },
  { key: 'hashnode' as const, name: 'Hashnode', detail: 'Developer publication' },
  { key: 'medium' as const, name: 'Medium', detail: 'Reader distribution' },
  { key: 'linkedin' as const, name: 'LinkedIn', detail: 'Social teaser + article' },
];

export function PublishingPage() {
  const { user } = useAuth();
  const [recent, setRecent] = useState<HistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const apiUrl = getApiUrl();

  useEffect(() => {
    axios.get(`${apiUrl}/api/v1/history`)
      .then((res) => setRecent((res.data || []).filter((item: HistoryItem) => item.status === 'completed').slice(0, 5)))
      .catch(() => setRecent([]))
      .finally(() => setLoading(false));
  }, [apiUrl]);

  const connected = DESTINATIONS.filter((platform) => Boolean(user?.integrations?.[platform.key]?.connected)).length;

  return (
    <div>
      <header className="studio-page-head">
        <div>
          <div className="mono studio-eyebrow">Publishing / outbox</div>
          <h1 className="studio-title">One outbox.<br /><span className="dim">Four platforms.</span></h1>
        </div>
        <p>Publish once, retry safely, and keep a record of every destination. Connect a platform in your profile to enable direct publishing.</p>
      </header>

      <div className="admin-kpis" style={{ marginBottom: 18 }}>
        <div className="kpi"><div className="mono">Connected</div><strong>{connected} / 4</strong><div className="helper-text" style={{ marginTop: 8 }}>destinations ready</div></div>
        <div className="kpi"><div className="mono">Outbox</div><strong>01</strong><div className="helper-text" style={{ marginTop: 8 }}>durable fact per post</div></div>
        <div className="kpi"><div className="mono">Retries</div><strong>∞</strong><div className="helper-text" style={{ marginTop: 8 }}>backoff to dead-letter</div></div>
        <div className="kpi"><div className="mono">Tokens</div><strong>{connected === 4 ? 'ALL' : 'PARTIAL'}</strong><div className="helper-text" style={{ marginTop: 8 }}>health status</div></div>
      </div>

      <div className="studio-grid">
        <div className="studio-stack">
          <section className="panel">
            <div className="panel-head"><span className="mono">Destinations</span><span className="mono">{connected} connected</span></div>
            <div className="publishing-grid" style={{ padding: 14 }}>
              {DESTINATIONS.map((platform) => {
                const isConnected = Boolean(user?.integrations?.[platform.key]?.connected);
                const mediumImport = platform.key === 'medium' && !isConnected;
                return (
                  <article className="publishing-card" key={platform.key}>
                    <div className="publishing-card-top">
                      <span className="publishing-mark"><PlatformLogo platform={platform.key} size={18} /></span>
                      <span className="status-pill"><i />{mediumImport ? 'Import flow' : isConnected ? 'Connected' : 'Not set up'}</span>
                    </div>
                    <h3>{platform.name}</h3>
                    <p>{platform.detail}</p>
                    <div className="publishing-card-foot">
                      <span>{isConnected ? 'Direct publishing' : mediumImport ? 'Official import' : 'Add credentials'}</span>
                      <Link to="/studio/profile" className="publishing-connected" style={{ color: 'var(--ivory)' }}>
                        {isConnected ? 'Manage' : 'Connect'} <ArrowUpRight size={12} />
                      </Link>
                    </div>
                  </article>
                );
              })}
            </div>
          </section>

          <section className="panel">
            <div className="panel-head"><span className="mono">Recently completed</span><span className="mono">Archive</span></div>
            {loading ? <div className="panel-body helper-text">Loading archive…</div> : recent.length === 0 ? (
              <div className="empty-state"><Globe2 size={24} /><p>No completed issues yet. Generate one from the studio, then publish it here.</p><Link to="/studio" className="btn btn-sm" style={{ marginTop: 16 }}>Open studio <span className="orb">↗</span></Link></div>
            ) : (
              <div>
                {recent.map((item, index) => (
                  <Link to={`/studio/jobs/${item.job_id}`} className="queue-row" key={item.job_id} style={{ alignItems: 'center' }}>
                    <div style={{ display: 'flex', gap: 12, alignItems: 'center', minWidth: 0 }}>
                      <span className="mono" style={{ color: 'var(--muted)' }}>{String(index + 1).padStart(2, '0')}</span>
                      <div><strong>{item.blog_title}</strong><span>Completed · open workspace to publish</span></div>
                    </div>
                    <span className="mono">↗</span>
                  </Link>
                ))}
              </div>
            )}
          </section>
        </div>

        <aside className="studio-stack">
          <section className="panel">
            <div className="panel-head"><span className="mono">Outbox discipline</span><RefreshCw size={13} /></div>
            <div className="panel-body">
              <h2 className="panel-title" style={{ marginTop: 0 }}>Publish once. Remember always.</h2>
              <p className="panel-copy">A publication row is created per job, platform and content version. Atomic claims prevent duplicate attempts; retries back off and land in dead-letter state when exhausted.</p>
              <div style={{ display: 'grid', gap: 9, marginTop: 18 }}>
                <div className="queue-row" style={{ padding: '10px 0', borderTop: '1px solid var(--line)' }}><strong>Atomic claim</strong><span className="mono">safe</span></div>
                <div className="queue-row" style={{ padding: '10px 0', borderTop: '1px solid var(--line)' }}><strong>Exponential backoff</strong><span className="mono">automatic</span></div>
                <div className="queue-row" style={{ padding: '10px 0', borderTop: '1px solid var(--line)' }}><strong>Dead-letter retry</strong><span className="mono">visible</span></div>
              </div>
            </div>
          </section>
          <section className="panel">
            <div className="panel-head"><span className="mono">Trust</span><ShieldCheck size={13} /></div>
            <div className="panel-body"><p className="panel-copy" style={{ marginTop: 0 }}>Credentials are encrypted and written once. Publishing status and delivery errors stay visible inside the issue workspace.</p><Link to="/studio/profile" className="btn btn-sm btn-block" style={{ marginTop: 16 }}>Manage integrations</Link></div>
          </section>
        </aside>
      </div>
    </div>
  );
}
