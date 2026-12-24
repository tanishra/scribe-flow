import { FormEvent, useEffect, useState } from 'react';
import { Link, Navigate, useParams } from 'react-router-dom';
import axios from 'axios';
import { ArrowLeft, ArrowUpRight, CheckCircle, ExternalLink, Info, Loader2, ShieldCheck } from 'lucide-react';
import { getApiUrl, useAuth } from '../../contexts/AuthContext';
import { PlatformLogo } from '../../components/ui/PlatformLogo';
import { parseApiDate } from '../../lib/date';

type Provider = 'devto' | 'hashnode' | 'medium' | 'linkedin';

interface PlatformConfig {
  name: string;
  kind: string;
  description: string;
  connectLabel: string;
  guideUrl?: string;
  guideLabel?: string;
  note?: string;
  steps: string[];
}

const PLATFORMS: Record<Provider, PlatformConfig> = {
  devto: {
    name: 'Dev.to',
    kind: 'Direct publishing',
    description: 'Publish finished articles directly to Dev.to with native formatting.',
    connectLabel: 'Connect Dev.to',
    guideUrl: 'https://dev.to/settings/extensions',
    guideLabel: 'Open Dev.to settings',
    note: 'Create a separate key for AuthoGraph and revoke it from the same Extensions page if it is ever exposed.',
    steps: [
      'Open Dev.to Settings → Extensions and scroll to DEV Community API Keys.',
      'Enter a description such as AuthoGraph, click Generate API Key, then expand the new key and copy it.',
      'Paste it below and save. You can revoke it any time from the same Extensions page.',
    ],
  },
  hashnode: {
    name: 'Hashnode',
    kind: 'Direct publishing',
    description: 'Publish directly to your Hashnode publication with your own domain.',
    connectLabel: 'Connect Hashnode',
    guideUrl: 'https://hashnode.com/settings/developer',
    guideLabel: 'Open Hashnode developer settings',
    note: 'Hashnode’s GraphQL API now requires an active Hashnode Pro plan on the publication for publishing.',
    steps: [
      'Open Hashnode Account Settings → Developer and generate a Personal Access Token.',
      'Copy your publication ID from your dashboard URL: hashnode.com/[ID]/dashboard.',
      'Paste the token and publication ID below, then save. You can replace the token any time.',
    ],
  },
  medium: {
    name: 'Medium',
    kind: 'Official import flow',
    description: 'Medium restricts new API integrations. Import any public article with Medium’s official tool.',
    connectLabel: 'Import to Medium',
    guideUrl: 'https://help.medium.com/hc/en-us/articles/214550207-Importing-a-post-to-Medium',
    guideLabel: 'How Medium import works',
    note: 'Medium’s import tool backdates the story and adds a canonical link to your original article automatically.',
    steps: [
      'Open a completed article in your Archive, enable sharing, and copy its public URL.',
      'On Medium’s desktop site, open Stories → Import a story, paste the URL, and click Import.',
      'Review the draft, fix any formatting, then click Publish. Only import content you have the right to republish.',
    ],
  },
  linkedin: {
    name: 'LinkedIn',
    kind: 'Social teaser + article',
    description: 'Publish a high-signal teaser that sends readers to the full article.',
    connectLabel: 'Connect LinkedIn',
    guideUrl: 'https://www.linkedin.com/developers/apps',
    guideLabel: 'Open LinkedIn developer portal',
    note: 'Access tokens expire. If posting fails with an authentication error, paste a fresh token.',
    steps: [
      'Create an app in the LinkedIn Developer Portal and add two products: Sign In with LinkedIn using OpenID Connect and Share on LinkedIn.',
      'Generate a member access token with the openid, profile and w_member_social scopes.',
      'Paste the token below. The Person ID is normally fetched automatically; paste urn:li:person:… only if needed.',
    ],
  },
};

const PROVIDER_KEYS: Provider[] = ['devto', 'hashnode', 'medium', 'linkedin'];

function isProvider(value: string | undefined): value is Provider {
  return Boolean(value && PROVIDER_KEYS.includes(value as Provider));
}

function apiErrorMessage(error: any, fallback: string) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((item: any) => item?.msg || String(item)).join(' ');
  return fallback;
}

export function ConnectionPage() {
  const { platform } = useParams<{ platform: string }>();
  const provider = isProvider(platform) ? platform : null;
  const config = provider ? PLATFORMS[provider] : null;
  const { user, refreshUser } = useAuth();
  const apiUrl = getApiUrl();

  const [secret, setSecret] = useState('');
  const [publicationId, setPublicationId] = useState('');
  const [urn, setUrn] = useState('');
  const [saving, setSaving] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setSecret('');
    setPublicationId('');
    setUrn('');
    setError(null);
    setNotice(null);
  }, [provider]);

  if (!provider || !config) {
    return <Navigate to="/studio/publishing" replace />;
  }

  const status = user?.integrations?.[provider];
  const connected = Boolean(status?.connected);
  const lastUpdated = parseApiDate(status?.last_updated)?.toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });

  const canSave =
    provider === 'hashnode'
      ? Boolean(secret.trim() && publicationId.trim())
      : Boolean(secret.trim());

  const handleSave = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const payload: Record<string, string> = { secret: secret.trim() };
      if (provider === 'hashnode') payload.publication_id = publicationId.trim();
      if (provider === 'linkedin' && urn.trim()) payload.urn = urn.trim();
      await axios.patch(`${apiUrl}/api/v1/auth/integrations/${provider}`, payload);
      await refreshUser();
      setSecret('');
      setPublicationId('');
      setUrn('');
      setNotice(`${config.name} connected.`);
    } catch (e: any) {
      setError(apiErrorMessage(e, `Failed to connect ${config.name}.`));
    } finally {
      setSaving(false);
    }
  };

  const handleDisconnect = async () => {
    if (!window.confirm(`Disconnect ${config.name}? You can reconnect any time.`)) return;
    setDisconnecting(true);
    setError(null);
    setNotice(null);
    try {
      await axios.delete(`${apiUrl}/api/v1/auth/integrations/${provider}`);
      await refreshUser();
      setSecret('');
      setPublicationId('');
      setUrn('');
      setNotice(`${config.name} disconnected.`);
    } catch (e: any) {
      setError(apiErrorMessage(e, `Failed to disconnect ${config.name}.`));
    } finally {
      setDisconnecting(false);
    }
  };

  return (
    <div className="connection-page">
      <Link to="/studio/publishing" className="connection-back">
        <ArrowLeft size={13} /> Publishing
      </Link>

      <header className="connection-head">
        <div className="connection-identity">
          <span className="connection-mark"><PlatformLogo platform={provider} size={26} /></span>
          <div>
            <div className="mono connection-eyebrow">{config.kind}</div>
            <h1 className="studio-title">{config.name}<br /><span className="dim">{provider === 'medium' ? 'Import flow.' : connected ? 'Connected.' : 'Connect account.'}</span></h1>
          </div>
        </div>
        <div className="connection-meta">
          <span className={`connection-status ${connected ? 'is-connected' : ''}`}><i />{provider === 'medium' ? 'No credentials needed' : connected ? 'Connected' : 'Not connected'}</span>
          {connected && lastUpdated && <span className="mono">Updated {lastUpdated}</span>}
          {connected && status?.masked_hint && <span className="mono">Key {status.masked_hint}</span>}
        </div>
      </header>

      <p className="connection-intro">{config.description}</p>
      {config.note && <div className="connection-note"><Info size={15} /><p>{config.note}</p></div>}

      {error && <div className="auth-error connection-alert">{error}</div>}
      {notice && <div className="connection-notice"><CheckCircle size={15} /> {notice}</div>}

      <section className="connection-section">
        <div className="connection-section-head">
          <h2>Setup guide</h2>
          {config.guideUrl && (
            <a href={config.guideUrl} target="_blank" rel="noopener noreferrer">
              {config.guideLabel || 'Open settings'} <ExternalLink size={12} />
            </a>
          )}
        </div>
        <ol className="connection-steps">
          {config.steps.map((step, index) => (
            <li key={step}>
              <span className="mono">{String(index + 1).padStart(2, '0')}</span>
              <p>{step}</p>
            </li>
          ))}
        </ol>
      </section>

      {provider === 'medium' ? (
        <section className="connection-section">
          <div className="connection-section-head"><h2>Import to Medium</h2></div>
          <p className="connection-medium-copy">
            Open one of your completed articles, enable public sharing, then use Medium’s official Import Story tool with the share link.
          </p>
          <div className="connection-actions">
            <Link to="/studio/history" className="btn btn-solid">Open Archive <span className="orb">↗</span></Link>
            <a href="https://medium.com/p/import" target="_blank" rel="noopener noreferrer" className="btn">Open Medium importer <span className="orb"><ArrowUpRight size={11} /></span></a>
          </div>
        </section>
      ) : (
        <section className="connection-section">
          <div className="connection-section-head">
            <h2>Credentials</h2>
            {connected && <span className="mono">Write-only and encrypted</span>}
          </div>

          <form className="connection-form" onSubmit={handleSave}>
            <div className={`connection-fields ${provider === 'devto' || provider === 'linkedin' ? 'is-single' : ''}`}>
              {provider === 'devto' && (
                <div className="field">
                  <label htmlFor="connection-secret">API key</label>
                  <input
                    id="connection-secret"
                    type="password"
                    autoComplete="off"
                    className="input"
                    value={secret}
                    onChange={(event) => setSecret(event.target.value)}
                    placeholder={connected ? 'Enter a new key to replace' : 'Enter Dev.to API key'}
                  />
                </div>
              )}
              {provider === 'hashnode' && (
                <>
                  <div className="field">
                    <label htmlFor="connection-secret">Personal access token</label>
                    <input
                      id="connection-secret"
                      type="password"
                      autoComplete="off"
                      className="input"
                      value={secret}
                      onChange={(event) => setSecret(event.target.value)}
                      placeholder={connected ? 'Enter a new token to replace' : 'Personal access token'}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="connection-publication">Publication ID</label>
                    <input
                      id="connection-publication"
                      type="text"
                      className="input"
                      value={publicationId}
                      onChange={(event) => setPublicationId(event.target.value)}
                      placeholder="From hashnode.com/[ID]/dashboard"
                    />
                  </div>
                </>
              )}
              {provider === 'linkedin' && (
                <>
                  <div className="field">
                    <label htmlFor="connection-secret">Access token</label>
                    <input
                      id="connection-secret"
                      type="password"
                      autoComplete="new-password"
                      className="input"
                      value={secret}
                      onChange={(event) => setSecret(event.target.value)}
                      placeholder={connected ? 'Enter a new token to replace' : 'Paste access token'}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="connection-urn">Person ID <span className="connection-optional">optional</span></label>
                    <input
                      id="connection-urn"
                      type="text"
                      className="input"
                      value={urn}
                      onChange={(event) => setUrn(event.target.value)}
                      placeholder="Auto-fetched if omitted"
                    />
                  </div>
                </>
              )}
            </div>

            <div className="connection-actions">
              <button className="btn btn-solid" type="submit" disabled={!canSave || saving}>
                {saving ? <Loader2 size={13} className="animate-spin" /> : null}
                {saving ? 'Saving…' : connected ? 'Replace credentials' : config.connectLabel}
              </button>
              {connected && (
                <button className="btn btn-danger" type="button" onClick={handleDisconnect} disabled={disconnecting}>
                  {disconnecting ? 'Disconnecting…' : 'Disconnect'}
                </button>
              )}
            </div>
          </form>

          <div className="connection-safety">
            <ShieldCheck size={17} />
            <p>Your credentials are encrypted at rest, write-only, and never shown again. Existing connections only display a masked hint.</p>
          </div>
        </section>
      )}
    </div>
  );
}
