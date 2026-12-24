import { CSSProperties, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { PlatformLogo } from '../ui/PlatformLogo';

const TABS = [
  { id: 'draft', label: 'Draft', meta: '8 min' },
  { id: 'evidence', label: 'Evidence', meta: '6' },
  { id: 'quality', label: 'Quality', meta: '96' },
  { id: 'seo', label: 'SEO', meta: '97' },
] as const;

type TabId = (typeof TABS)[number]['id'];

const EVIDENCE = [
  { n: '01', title: 'Publishing Reliability Review', host: 'industry field report', use: 'Claims 01, 04' },
  { n: '02', title: 'Editorial Standards Board', host: 'editorial guidance', use: 'Claims 02, 03' },
  { n: '03', title: 'Independent Systems Review', host: 'reliability practice', use: 'Claims 05, 06' },
  { n: '04', title: 'Digital Publishing Council', host: 'practice guide', use: 'Claim 07' },
  { n: '05', title: 'Content Operations Brief', host: 'operations brief', use: 'Claim 08' },
  { n: '06', title: 'Data Integrity Monitor', host: 'technical note', use: 'Claim 09' },
];

const QUALITY = [
  { label: 'Structure', value: 98 },
  { label: 'Evidence', value: 94 },
  { label: 'Originality', value: 91 },
  { label: 'Readability', value: 97 },
];

export function SampleArticle() {
  const [active, setActive] = useState<TabId>('draft');
  const [highlighted, setHighlighted] = useState<string | null>(null);
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const shellRef = useRef<HTMLDivElement>(null);

  const activate = (id: TabId, focus = false) => {
    setActive(id);
    if (id !== 'evidence') setHighlighted(null);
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

  const cite = (id: string) => {
    const key = id.padStart(2, '0');
    setActive('evidence');
    setHighlighted(key);
    requestAnimationFrame(() => {
      tabRefs.current.evidence?.focus();
      const node = shellRef.current?.querySelector(`[data-citation="${key}"]`);
      node?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    });
  };

  return (
    <div className="sample-shell" ref={shellRef}>
      <div className="sample-chrome">
        <div className="sample-dots"><i /><i /><i /></div>
        <span>STUDIO.AUTHOGRAPH / ARTICLE 04 / SAMPLE</span>
        <span className="sample-live"><i /> Published · 3 direct + Medium import</span>
      </div>
      <div className="sample-body">
        <div className="sample-main">
          <div className="sample-tabs" role="tablist" aria-label="Sample article workspace">
            {TABS.map((tab, index) => (
              <button
                key={tab.id}
                ref={(el) => { tabRefs.current[tab.id] = el; }}
                className={`sample-tab ${active === tab.id ? 'is-active' : ''}`}
                type="button"
                role="tab"
                id={`sample-tab-${tab.id}`}
                aria-controls={`sample-panel-${tab.id}`}
                aria-selected={active === tab.id}
                data-sample-tab={tab.id}
                tabIndex={active === tab.id ? 0 : -1}
                onClick={() => activate(tab.id)}
                onKeyDown={(event) => onTabKey(event, index)}
              >
                {tab.label} <span>{tab.meta}</span>
              </button>
            ))}
            <span className="sample-hint mono">Try the tabs</span>
          </div>

          <div className="sample-panels">
            <div className={`sample-panel ${active === 'draft' ? 'is-active' : ''}`} id="sample-panel-draft" role="tabpanel" aria-labelledby="sample-tab-draft" data-sample-panel="draft" hidden={active !== 'draft'}>
              <article className="sample-article">
                <div className="sample-article-top"><span>ENGINEERING</span><span>ARTICLE 04</span><span>8 MIN READ</span></div>
                <h3>Designing an idempotent publishing outbox</h3>
                <p className="sample-dek">A reliable post should never ship twice. Here is how a durable outbox turns publishing from an event into a fact.</p>
                <div className="sample-byline"><span className="sample-avatar">DA</span><span>Demo Author</span><span>·</span><span>Dec 14, 2026</span></div>
                <div className="sample-rule" />
                <p>Every publishing pipeline eventually meets the same failure: the request succeeded, but the response never arrived. Retrying is necessary. Retrying blindly is how duplicate posts happen. <button className="cite-ref" type="button" aria-label="Show source 1" onClick={() => cite('1')}>1</button></p>
                <p>A durable outbox separates the decision to publish from the act of publishing. One row per job, platform and content version becomes the single source of truth. <button className="cite-ref" type="button" aria-label="Show source 2" onClick={() => cite('2')}>2</button></p>
                <blockquote>“A successful publish is not an event. It is a durable fact.”</blockquote>
                <p>Claims need the same treatment. Stable citation IDs link each assertion to a source; URLs are checked for liveness before the article is allowed to ship. <button className="cite-ref" type="button" aria-label="Show source 3" onClick={() => cite('3')}>3</button></p>
              </article>
            </div>

            <div className={`sample-panel ${active === 'evidence' ? 'is-active' : ''}`} id="sample-panel-evidence" role="tabpanel" aria-labelledby="sample-tab-evidence" data-sample-panel="evidence" hidden={active !== 'evidence'}>
              <div className="evidence-list">
                <div className="evidence-head"><span>#</span><span>Source</span><span>Used by</span><span>Status</span></div>
                {EVIDENCE.map((source) => (
                  <div key={source.n} className={`evidence-row ${highlighted === source.n ? 'is-highlighted' : ''}`} data-citation={source.n}>
                    <span className="ev-num">{source.n}</span>
                    <div><strong>{source.title}</strong><span>{source.host}</span></div>
                    <span className="ev-use">{source.use}</span>
                    <span className="ev-status">Checked 4m ago</span>
                  </div>
                ))}
              </div>
              <div className="evidence-foot"><span className="mono">6 visible sources · all live</span><span className="mono">Stable citation IDs</span></div>
            </div>

            <div className={`sample-panel ${active === 'quality' ? 'is-active' : ''}`} id="sample-panel-quality" role="tabpanel" aria-labelledby="sample-tab-quality" data-sample-panel="quality" hidden={active !== 'quality'}>
              <div className="quality-top">
                <div className="quality-dial" style={{ '--score': 96 } as CSSProperties}><span>96</span><small>/100</small></div>
                <div><div className="mono">QUALITY REPORT / ARTICLE 04</div><h4>Editorial gates passed.</h4><p>Structure, evidence, originality and readability are all above the publish threshold. The report stays attached to the article.</p></div>
              </div>
              <div className="quality-grid">
                {QUALITY.map((metric) => (
                  <div className="quality-item" key={metric.label}>
                    <div><span>{metric.label}</span><b>{metric.value}</b></div>
                    <i><em style={{ width: `${metric.value}%` }} /></i>
                  </div>
                ))}
              </div>
              <div className="quality-checks"><span>✓ Word budget</span><span>✓ Bullets covered</span><span>✓ Claims cited</span><span>✓ Duplication clean</span><span>✓ Moderation passed</span></div>
            </div>

            <div className={`sample-panel ${active === 'seo' ? 'is-active' : ''}`} id="sample-panel-seo" role="tabpanel" aria-labelledby="sample-tab-seo" data-sample-panel="seo" hidden={active !== 'seo'}>
              <div className="seo-grid">
                <div className="seo-main">
                  <span className="mono">Slug</span>
                  <div className="seo-field">/blog/idempotent-publishing-outbox</div>
                  <span className="mono">Meta description</span>
                  <div className="seo-field seo-desc">A practical guide to building a durable publishing outbox that retries safely and never double-posts.</div>
                  <span className="mono">Primary keyword</span>
                  <div className="seo-keywords"><span>idempotent publishing</span><span>durable outbox</span><span>AI publishing</span></div>
                </div>
                <div className="seo-side">
                  <div className="seo-score">97<small>/100</small></div>
                  <div className="seo-checklist"><span>✓ Title length</span><span>✓ Meta length</span><span>✓ One H1</span><span>✓ Canonical ready</span></div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <aside className="sample-aside">
          <div className="sample-score">
            <div className="score-ring" style={{ '--score': 96 } as CSSProperties}><span>96</span><small>/100</small></div>
            <div><div className="mono muted">Quality report</div><strong>Ready to ship.</strong><p>12 / 12 gates passed. Last checked 4m ago.</p></div>
          </div>
          <div className="sample-kv"><span>Destinations</span><span>Dev.to + 2 direct</span></div>
          <div className="sample-kv"><span>Medium</span><span>Import ready</span></div>
          <div className="sample-kv"><span>Published</span><span>4m ago</span></div>
          <div className="sample-kv"><span>Word count</span><span>1,240</span></div>
          <div className="sample-destinations" aria-label="Publishing destinations"><span className="mini-platform"><PlatformLogo platform="devto" size={14} /></span><span className="mini-platform"><PlatformLogo platform="hashnode" size={14} /></span><span className="mini-platform"><PlatformLogo platform="medium" size={14} /></span><span className="mini-platform"><PlatformLogo platform="linkedin" size={14} /></span></div>
          <Link className="btn btn-solid sample-open" to="/studio">Open in studio <span className="orb">↗</span></Link>
        </aside>
      </div>
    </div>
  );
}
