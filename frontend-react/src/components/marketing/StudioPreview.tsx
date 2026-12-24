import { useRef, useState } from 'react';
import {
  Globe,
  HelpCircle,
  History,
  LayoutDashboard,
  Monitor,
  PanelLeftClose,
  Plus,
  Search,
  Smartphone,
  Sparkles,
  User,
} from 'lucide-react';
import { PlatformLogo, type PlatformKey } from '../ui/PlatformLogo';

const TABS = [
  { id: 'overview', label: 'Overview', meta: 'Write' },
  { id: 'archive', label: 'Archive', meta: 'Read' },
  { id: 'publishing', label: 'Publishing', meta: 'Ship' },
  { id: 'profile', label: 'Profile', meta: 'You' },
] as const;

type PreviewTab = (typeof TABS)[number]['id'];

const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'archive', label: 'Archive', icon: History },
  { id: 'publishing', label: 'Publishing', icon: Plus },
  { id: 'profile', label: 'Profile', icon: User },
] as const;

const ARCHIVE_ROWS = [
  { title: 'Designing an idempotent publishing outbox', date: '24 Dec 2026, 3:30 PM', status: 'completed', label: 'Completed' },
  { title: 'The economics of durable AI workflows', date: '23 Dec 2026, 11:10 AM', status: 'completed', label: 'Completed' },
  { title: 'Designing calm observability', date: '22 Dec 2026, 6:45 PM', status: 'processing', label: 'Processing' },
  { title: 'How to evaluate a content pipeline', date: '21 Dec 2026, 9:20 AM', status: 'failed', label: 'Failed' },
  { title: 'Beyond prompting: harness engineering', date: '20 Dec 2026, 4:05 PM', status: 'queued', label: 'Queued' },
] as const;

const DESTINATIONS: { key: PlatformKey; name: string; detail: string; action: string; connected: boolean }[] = [
  { key: 'devto', name: 'Dev.to', detail: 'Native formatting for developer readers', action: 'Manage', connected: true },
  { key: 'hashnode', name: 'Hashnode', detail: 'Developer publication', action: 'Connect', connected: false },
  { key: 'medium', name: 'Medium', detail: 'Official import with a public share link', action: 'Import guide', connected: false },
  { key: 'linkedin', name: 'LinkedIn', detail: 'Social teaser + article', action: 'Manage', connected: true },
];

const SUGGESTIONS = [
  'The economics of durable AI workflows',
  'How to evaluate a content pipeline',
  'Designing calm observability',
];

export function StudioPreview() {
  const [active, setActive] = useState<PreviewTab>('overview');
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const activate = (id: PreviewTab, focus = false) => {
    setActive(id);
    if (focus) tabRefs.current[id]?.focus();
  };

  const onTabKey = (event: React.KeyboardEvent, index: number) => {
    let next = index;
    if (event.key === 'ArrowRight') next = (index + 1) % TABS.length;
    else if (event.key === 'ArrowLeft') next = (index - 1 + TABS.length) % TABS.length;
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = TABS.length - 1;
    else return;
    event.preventDefault();
    activate(TABS[next].id, true);
  };

  const panelProps = (id: PreviewTab) => ({
    id: `studio-preview-panel-${id}`,
    role: 'tabpanel' as const,
    'aria-labelledby': `studio-preview-tab-${id}`,
    hidden: active !== id,
  });

  return (
    <div className="studio-preview">
      <div className="studio-preview-tabs" role="tablist" aria-label="Studio preview">
        {TABS.map((tab, index) => (
          <button
            key={tab.id}
            ref={(element) => { tabRefs.current[tab.id] = element; }}
            className={`studio-preview-tab ${active === tab.id ? 'is-active' : ''}`}
            type="button"
            role="tab"
            id={`studio-preview-tab-${tab.id}`}
            aria-controls={`studio-preview-panel-${tab.id}`}
            aria-selected={active === tab.id}
            tabIndex={active === tab.id ? 0 : -1}
            onClick={() => activate(tab.id)}
            onKeyDown={(event) => onTabKey(event, index)}
          >
            {tab.label} <span>{tab.meta}</span>
          </button>
        ))}
        <span className="studio-preview-hint mono">Switch views</span>
      </div>

      <div className="studio-preview-body">
        <div className="studio-preview-glow" aria-hidden="true" />
        <div className="studio-preview-shell">
          <div className="studio-preview-bar">
            <div className="product-dots"><i /><i /><i /></div>
            <span>STUDIO.AUTHOGRAPH / {active.toUpperCase()}</span>
            <span>INTERACTIVE PREVIEW</span>
          </div>

          <div className="studio-preview-screen">
            <aside className="sp-side" aria-hidden="true">
              <div className="sp-side-head">
                <span className="sp-logo"><i className="sp-logo-orb" />AuthoGraph</span>
                <PanelLeftClose size={12} />
              </div>
              <span className="sp-side-label">Studio</span>
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <span key={item.id} className={`sp-nav ${active === item.id ? 'is-active' : ''}`}>
                    <Icon size={12} />{item.label}
                  </span>
                );
              })}
              <span className="sp-side-label">Account</span>
              <span className="sp-nav"><HelpCircle size={12} />Support</span>
              <div className="sp-side-user">
                <span className="sp-avatar">AS</span>
                <div><strong>Aarav Sen</strong><span>3 credits · Studio</span></div>
              </div>
            </aside>

            <div className="sp-main">
              <div className={`sp-panel sp-overview ${active === 'overview' ? 'is-active' : ''}`} {...panelProps('overview')}>
                <div className="sp-overview-head">
                  <h3 className="sp-greeting">Good evening,<br /><span>Aarav.</span></h3>
                  <p className="sp-sub">Start with a topic. AuthoGraph plans, researches, writes and edits the rest.</p>
                </div>
                <div className="sp-composer">
                  <p className="sp-placeholder">What do you want to write about?</p>
                  <div className="sp-composer-bar">
                    <div className="sp-tools">
                      <span className="sp-control">Professional</span>
                      <span className="sp-chip is-on"><Globe size={9} /> Deep research</span>
                      <span className="sp-chip">SEO on</span>
                    </div>
                    <span className="sp-generate"><Sparkles size={10} /> Generate article <span>↗</span></span>
                  </div>
                </div>
                <div className="sp-composer-meta"><span>1 credit per article</span><span>3 credits available</span></div>
                <div className="sp-suggestions">
                  {SUGGESTIONS.map((suggestion) => <span key={suggestion}>{suggestion}</span>)}
                </div>
                <div className="sp-recent">
                  <div className="sp-recent-head"><span className="mono">Recent articles</span><span>View archive ↗</span></div>
                  <div className="sp-story">
                    <div>
                      <strong>Beyond Prompting: How Harness Engineering and Graph Engineering Are Rewriting AI Architecture</strong>
                      <span className="mono">Completed · 23 Dec 2026</span>
                    </div>
                    <span className="sp-arrow">↗</span>
                  </div>
                </div>
                <div className="sp-destinations">
                  {DESTINATIONS.map((destination) => (
                    <span key={destination.key} className={destination.connected ? 'is-connected' : ''}>
                      <PlatformLogo platform={destination.key} size={11} />{destination.name}
                    </span>
                  ))}
                  <span className="sp-manage">Manage ↗</span>
                </div>
              </div>

              <div className={`sp-panel sp-archive ${active === 'archive' ? 'is-active' : ''}`} {...panelProps('archive')}>
                <div className="sp-page-head">
                  <div>
                    <span className="sp-crumb mono">Archive / All articles</span>
                    <h3>Everything<br /><span>you&rsquo;ve written.</span></h3>
                  </div>
                  <p><strong>14 articles</strong> in the archive. Open any completed article to inspect its plan, evidence, quality and publishing state.</p>
                </div>
                <div className="sp-archive-bar">
                  <div className="sp-filters">
                    <span className="is-active">All <b>14</b></span>
                    <span>Completed <b>7</b></span>
                    <span>Failed <b>4</b></span>
                    <span>In progress <b>3</b></span>
                  </div>
                  <span className="sp-search"><Search size={11} /> Search the archive…</span>
                </div>
                <div className="sp-list-head mono">Sorted by most recent</div>
                <div className="sp-article-list">
                  {ARCHIVE_ROWS.map((row, index) => (
                    <div className="sp-article-row" key={row.title}>
                      <span className="sp-index mono">{String(index + 1).padStart(2, '0')}</span>
                      <div className="sp-article-copy">
                        <strong>{row.title}</strong>
                        <span className="mono">{row.date}</span>
                      </div>
                      <span className={`sp-status is-${row.status}`}><i />{row.label}</span>
                      <span className="sp-row-action mono">{row.status === 'completed' ? 'Open article ↗' : row.status === 'failed' ? 'Needs attention' : 'In progress'}</span>
                    </div>
                  ))}
                </div>
                <div className="sp-load-more">
                  <span className="sp-load-btn">Load more articles</span>
                  <span className="mono">8 remaining</span>
                </div>
              </div>

              <div className={`sp-panel sp-publishing ${active === 'publishing' ? 'is-active' : ''}`} {...panelProps('publishing')}>
                <div className="sp-page-head">
                  <div>
                    <span className="sp-crumb mono">Publishing</span>
                    <h3>One outbox.<br /><span>Four platforms.</span></h3>
                    <p>Publish once, retry safely, and keep a record of every destination.</p>
                  </div>
                  <span className="sp-head-action">Open archive ↗</span>
                </div>
                <div className="sp-stats">
                  <div><span className="mono">Connected</span><strong>2 / 4</strong></div>
                  <div><span className="mono">Outbox</span><strong>Durable</strong></div>
                  <div><span className="mono">Retries</span><strong>∞</strong></div>
                  <div><span className="mono">Token health</span><strong>Partial</strong></div>
                </div>
                <div className="sp-section-head"><h4>Destinations</h4><span className="mono">2 of 4 connected</span></div>
                <div className="sp-dest-list">
                  {DESTINATIONS.map((destination) => (
                    <div className={`sp-dest-row ${destination.connected ? 'is-connected' : ''}`} key={destination.key}>
                      <span className="sp-dest-mark"><PlatformLogo platform={destination.key} size={13} /></span>
                      <div><strong>{destination.name}</strong><span>{destination.detail}</span></div>
                      <span className="sp-dest-action mono">{destination.action} ↗</span>
                    </div>
                  ))}
                </div>
                <div className="sp-outbox">
                  <div className="sp-section-head"><h4>Outbox discipline</h4><span className="sp-refresh">⟳</span></div>
                  <p>Publish once. Remember always. A publication row is created per job, platform and content version; retries back off and land in dead-letter state when exhausted.</p>
                  <div className="sp-outbox-points">
                    <div><strong>Atomic claim</strong><span>One active attempt per destination.</span></div>
                    <div><strong>Exponential backoff</strong><span>Automatic retries with a visible error.</span></div>
                    <div><strong>Dead-letter retry</strong><span>Nothing disappears when a provider fails.</span></div>
                  </div>
                </div>
              </div>

              <div className={`sp-panel sp-profile ${active === 'profile' ? 'is-active' : ''}`} {...panelProps('profile')}>
                <div className="sp-page-head">
                  <div>
                    <span className="sp-crumb mono">Profile</span>
                    <h3>Your studio,<br /><span>your settings.</span></h3>
                    <p>Your identity, writing context and active sessions.</p>
                  </div>
                  <span className="sp-head-action">← Back to studio</span>
                </div>
                <div className="sp-identity">
                  <span className="sp-profile-avatar"><User size={19} /></span>
                  <div className="sp-identity-copy">
                    <strong>Aarav Sen</strong>
                    <span>Writer · Studio</span>
                    <small className="mono">WRITER@EXAMPLE.COM</small>
                  </div>
                  <div className="sp-credits"><span className="mono">Credits</span><strong>3</strong></div>
                </div>
                <div className="sp-form">
                  <div className="sp-section-head"><h4>Personal details</h4><span className="mono">WRITER@EXAMPLE.COM</span></div>
                  <div className="sp-form-grid">
                    <div className="sp-field"><span>Full name</span><div>Aarav Sen</div></div>
                    <div className="sp-field"><span>Profession</span><div>Writer</div></div>
                  </div>
                  <div className="sp-field"><span>Bio / context</span><div className="sp-bio">Writing about systems, craft and the work between the lines.</div></div>
                  <div className="sp-form-actions">
                    <span>Update how your name and writing context appear across the studio.</span>
                    <strong>Save changes</strong>
                  </div>
                </div>
                <div className="sp-sessions">
                  <div className="sp-section-head"><h4>Active sessions</h4><span className="mono">2 devices</span></div>
                  <div className="sp-session">
                    <span className="sp-session-icon"><Monitor size={12} /></span>
                    <div><strong>Chrome · macOS</strong><span className="mono">127.0.0.1 · last used today</span></div>
                    <span className="sp-current"><i />This device</span>
                  </div>
                  <div className="sp-session">
                    <span className="sp-session-icon"><Smartphone size={12} /></span>
                    <div><strong>Safari · iPhone</strong><span className="mono">127.0.0.1 · last used 22 Dec</span></div>
                    <span className="sp-revoke">Revoke</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
