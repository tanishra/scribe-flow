import { Link } from 'react-router-dom';
import { ArrowUpRight, RefreshCw } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { PlatformLogo } from '../../components/ui/PlatformLogo';

const DESTINATIONS = [
  { key: 'devto' as const, name: 'Dev.to', detail: 'Native formatting for developer readers' },
  { key: 'hashnode' as const, name: 'Hashnode', detail: 'Developer publication' },
  { key: 'medium' as const, name: 'Medium', detail: 'Official import with a public share link' },
  { key: 'linkedin' as const, name: 'LinkedIn', detail: 'Social teaser + article' },
];

const OUTBOX_POINTS = [
  { title: 'Atomic claim', copy: 'One active attempt per destination.' },
  { title: 'Exponential backoff', copy: 'Automatic retries with a visible error.' },
  { title: 'Dead-letter retry', copy: 'Nothing disappears when a provider fails.' },
];

export function PublishingPage() {
  const { user } = useAuth();

  const connected = DESTINATIONS.filter((platform) => Boolean(user?.integrations?.[platform.key]?.connected)).length;

  return (
    <div className="publishing-page">
      <header className="publishing-head">
        <div>
          <h1 className="studio-title">One outbox.<br /><span className="dim">Four platforms.</span></h1>
          <p>Publish once, retry safely, and keep a record of every destination.</p>
        </div>
        <Link to="/studio/history" className="btn btn-sm">Open archive <span className="orb">↗</span></Link>
      </header>

      <div className="publishing-stats">
        <div className="publishing-stat"><span className="mono">Connected</span><strong>{connected} / 4</strong></div>
        <div className="publishing-stat"><span className="mono">Outbox</span><strong>Durable</strong></div>
        <div className="publishing-stat"><span className="mono">Retries</span><strong>∞</strong></div>
        <div className="publishing-stat"><span className="mono">Token health</span><strong>{connected === 4 ? 'ALL' : 'PARTIAL'}</strong></div>
      </div>

      <section className="publishing-section">
        <div className="publishing-section-head">
          <h2>Destinations</h2>
          <span className="mono">{connected} of 4 connected</span>
        </div>
        <div className="destination-list">
          {DESTINATIONS.map((platform) => {
            const isConnected = Boolean(user?.integrations?.[platform.key]?.connected);
            const mediumImport = platform.key === 'medium';
            return (
              <Link className="destination-row" to={`/studio/publishing/${platform.key}`} key={platform.key} aria-label={`${mediumImport ? 'Import guide for' : isConnected ? 'Manage' : 'Connect'} ${platform.name}`}>
                <span className="destination-mark"><PlatformLogo platform={platform.key} size={18} /></span>
                <div className="destination-info">
                  <h3>{platform.name}</h3>
                  <p>{platform.detail}</p>
                </div>
                <span className="destination-action">
                  {mediumImport ? 'Import guide' : isConnected ? 'Manage' : 'Connect'} <ArrowUpRight size={13} />
                </span>
              </Link>
            );
          })}
        </div>
      </section>

      <section className="publishing-section publishing-outbox">
        <div className="publishing-section-head">
          <h2>Outbox discipline</h2>
          <RefreshCw size={15} style={{ color: 'var(--muted)' }} />
        </div>
        <p className="outbox-lead">
          Publish once. Remember always. A publication row is created per job, platform and content version; retries back off and land in dead-letter state when exhausted.
        </p>
        <div className="outbox-principles">
          {OUTBOX_POINTS.map((point) => (
            <div key={point.title}>
              <strong>{point.title}</strong>
              <p>{point.copy}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
