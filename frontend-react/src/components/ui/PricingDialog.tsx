import { X, Sparkles } from 'lucide-react';
import { GitHubLogo } from './PlatformLogo';

export function PricingDialog({ open, onClose, onUpgrade }: { open: boolean; onClose: () => void; onUpgrade: (plan: 'basic' | 'pro') => void }) {
  if (!open) return null;
  return (
    <div className="dialog-overlay" role="dialog" aria-modal="true" aria-labelledby="pricing-title" onMouseDown={(event) => { if (event.currentTarget === event.target) onClose(); }}>
      <div className="dialog-panel" style={{ width: 'min(980px,100%)' }}>
        <div className="dialog-head">
          <div><div className="mono" style={{ color: 'var(--muted)' }}>Credits / Creator packs</div><h2 id="pricing-title" className="studio-title" style={{ fontSize: 'clamp(34px,4vw,52px)', marginTop: 8 }}>Power your next article.</h2></div>
          <button className="dialog-close" type="button" onClick={onClose} aria-label="Close pricing"><X size={17} /></button>
        </div>
        <div className="dialog-body">
          <div className="pricing-grid" style={{ marginTop: 0 }}>
            <div className="price">
              <div className="price-top"><span>Creator Pack</span><span>20 credits</span></div>
              <h3>A steady voice.</h3>
              <div className="amount">₹999 <small>· 20 credits</small></div>
              <ul><li>20 article credits</li><li>No recurring billing</li><li>Buy more anytime</li><li>Verified checkout</li></ul>
              <button className="btn btn-block" onClick={() => onUpgrade('basic')}>Buy 20 credits <span className="orb">↗</span></button>
            </div>
            <div className="price featured">
              <div className="price-top"><span>Power User</span><span>Best value</span></div>
              <h3>Publish every week.</h3>
              <div className="amount">₹1,999 <small>· 50 credits</small></div>
              <ul><li>50 article credits</li><li>Better value per credit</li><li>No recurring billing</li><li>Verified checkout</li></ul>
              <button className="btn btn-block" onClick={() => onUpgrade('pro')}>Buy 50 credits <span className="orb">↗</span></button>
            </div>
            <div className="price self-host">
              <div className="price-top"><span>Self-host</span><span>Open source</span></div>
              <h3>Run it yourself.</h3>
              <div className="amount">Free <small>· MIT license</small></div>
              <ul><li>Clone &amp; self-host</li><li>Use your own infrastructure</li><li>Bring your own provider keys</li><li>Full source code</li></ul>
              <a className="btn btn-block" href="https://github.com/tanishra/scribe-flow" target="_blank" rel="noopener noreferrer">View on GitHub <span className="orb"><GitHubLogo size={11} /></span></a>
            </div>
          </div>
          <div className="helper-text" style={{ display: 'flex', gap: 8, alignItems: 'center', marginTop: 18 }}><Sparkles size={14} /> Credits are only deducted when an article generation starts.</div>
        </div>
      </div>
    </div>
  );
}
