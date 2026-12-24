import { CSSProperties, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { HeroScene } from '../../components/marketing/HeroScene';
import { SampleArticle } from '../../components/marketing/SampleArticle';
import { StudioPreview } from '../../components/marketing/StudioPreview';
import { GitHubLogo, PlatformLogo } from '../../components/ui/PlatformLogo';

const METRICS = [
  { value: '30/30', label: 'Quality evaluation cases passing' },
  { value: '04', label: 'Publishing destinations' },
  { value: '01', label: 'Workspace from brief to publish' },
  { value: 'MIT', label: 'Open-source license · self-host free' },
];

const FEATURES = [
  ['01', 'Research with a memory.', 'The system decides when fresh research is needed. Stable citation IDs map claims to evidence, and cited sources are checked before publishing.'],
  ['02', 'An editor, not a text generator.', 'Word budgets, bullet coverage, duplication, intro/conclusion structure, claim audits, moderation and originality run as quality gates.'],
  ['03', 'Durable by construction.', 'Every job is saved before work begins, with automatic recovery if something interrupts it. Progress is saved as it happens, so a refresh never loses your place.'],
  ['04', 'Publish once. Remember always.', 'One outbox record per article, platform and version. Retries back off safely, failures stay visible, and every destination has its own guided setup page with encrypted, write-only credentials.'],
  ['05', 'Money you can reconstruct.', 'Every credit movement is recorded in an auditable ledger, protected by per-job holds, verified payments, audit trails and daily reconciliation.'],
  ['06', 'Telemetry with a point of view.', 'Redacted logs, end-to-end traces from request to delivery, live service metrics, calm dashboards and tested alert rules.'],
];

const STEPS = [
  ['ACT 01', 'Brief', 'Say what matters.', 'Topic and tone enter the studio. Accidental PII is redacted before the pipeline starts.'],
  ['ACT 02', 'Plan + research', 'Find the evidence.', 'The system chooses fresh research or your own material. A planner sets sections, bullets and word budgets.'],
  ['ACT 03', 'Write + edit', 'Make it read like one voice.', 'Each section builds on what came before. The editor repairs, trims, cites and measures the article.'],
  ['ACT 04', 'Share + publish', 'Send it into the world.', 'Review every tab, share a public page, or publish through a durable idempotent outbox.'],
];

const PLATFORMS = [
  { key: 'devto' as const, name: 'Dev.to', copy: 'Native formatting built for developer readers.', method: 'Direct publishing', detail: 'API key · Settings → Extensions', badge: 'API key', action: 'Open setup guide' },
  { key: 'hashnode' as const, name: 'Hashnode', copy: 'Developer reach on a publication that feels like yours.', method: 'Direct publishing', detail: 'Personal access token + publication ID · Pro required', badge: 'Token + ID', action: 'Open setup guide' },
  { key: 'medium' as const, name: 'Medium', copy: 'Canonical distribution for readers outside the codebase.', method: 'Official import flow', detail: 'Public article URL · canonical link added automatically', badge: 'No credentials', action: 'Open import guide' },
  { key: 'linkedin' as const, name: 'LinkedIn', copy: 'A high-signal teaser that links readers to the full article.', method: 'Social teaser + article', detail: 'Member access token + optional Person ID · tokens expire', badge: 'Access token', action: 'Open setup guide' },
];

const FAQS = [
  ['Is this another AI article generator?', 'No. The writing pipeline is one layer. The rest is the production spine: durable jobs, a complete history of every step, a credit ledger, payments, a publishing outbox, security boundaries and monitoring.'],
  ['Can I review every step before publishing?', 'Yes. The workspace keeps the plan, evidence, images, SEO, quality report and publishing status attached to the article. Sharing is always explicit.'],
  ['Where do I connect publishing accounts?', 'In Publishing, not Profile. Every destination has its own setup page with a guide and setup steps. Direct-publishing credentials are encrypted, write-only and masked, with a disconnect control. Profile stays focused on your identity, writing context, credits and active sessions.'],
  ['What happens if a publish attempt fails?', 'The outbox retries with backoff. After the maximum attempts it moves to dead-letter state so you can inspect the error and retry explicitly without duplicating a success.'],
  ['Which platforms can I publish to?', 'Dev.to, Hashnode and LinkedIn publish through the durable outbox; Medium uses the official import flow from a public share link. Hashnode requires a Pro publication for API publishing, and LinkedIn access tokens are pasted manually and can expire. Retries never create a second post on direct destinations.'],
];

const NAV = [
  ['#arc', 'The arc'],
  ['#studio', 'Studio'],
  ['#sample', 'Sample'],
  ['#publishing', 'Platforms'],
  ['#pricing', 'Plans'],
];

const SECTIONS = ['arc', 'system', 'studio', 'sample', 'publishing', 'method', 'trust', 'pricing', 'faq'];

function SplitHeading({ text, className = '', italicLast = false }: { text: string; className?: string; italicLast?: boolean }) {
  const ref = useRef<HTMLHeadingElement>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setVisible(true);
        observer.disconnect();
      }
    }, { threshold: 0.14, rootMargin: '0px 0px -5% 0px' });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  const words = text.split(' ');
  return (
    <h2 ref={ref} className={`${className} split-ready ${visible ? 'is-visible' : ''}`}>
      {words.map((word, index) => (
        <span key={`${word}-${index}`}>
          <span className="word">
            <span className="word-inner" style={{ '--wi': index } as CSSProperties}>
              {italicLast && index === words.length - 1 ? <em>{word}</em> : word}
            </span>
          </span>
          {index < words.length - 1 ? ' ' : null}
        </span>
      ))}
    </h2>
  );
}

function useReducedMotion() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function LandingPage() {
  const reduce = useReducedMotion();
  const pageRef = useRef<HTMLElement>(null);
  const navRef = useRef<HTMLElement>(null);
  const storyRef = useRef<HTMLElement>(null);
  const dotsRef = useRef<HTMLElement>(null);
  const footerWrapRef = useRef<HTMLDivElement>(null);
  const footerMarkRef = useRef<HTMLDivElement>(null);
  const [stage, setStage] = useState(0);
  const [activeSection, setActiveSection] = useState('');
  const [menuOpen, setMenuOpen] = useState(false);
  const [openFaq, setOpenFaq] = useState<number | null>(null);
  const [footerVisible, setFooterVisible] = useState(false);
  const [railProgress, setRailProgress] = useState({ left: 0, width: 30 });
  const railRef = useRef<HTMLDivElement>(null);
  const railDrag = useRef({ down: false, startX: 0, startLeft: 0 });

  useEffect(() => {
    document.body.style.overflow = menuOpen ? 'hidden' : '';
    return () => { document.body.style.overflow = ''; };
  }, [menuOpen]);

  useEffect(() => {
    const nav = navRef.current;
    const story = storyRef.current;
    const dots = dotsRef.current;
    if (!nav || !story) return;
    let active = '';
    const update = () => {
      const y = window.scrollY;
      const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const intro = Math.min(1, Math.max(0, y / Math.max(320, window.innerHeight * 0.5)));
      const page = Math.min(1, Math.max(0, y / max));
      nav.style.setProperty('--nav-p', Math.min(1, intro * 0.82 + page * 0.18).toFixed(4));
      nav.classList.toggle('is-scrolled', y > 36);

      const staticHero = reduce || window.innerWidth <= 900;
      const scrollable = Math.max(1, story.offsetHeight - window.innerHeight);
      const progress = staticHero ? 0 : Math.min(1, Math.max(0, (y - story.offsetTop) / scrollable));
      story.style.setProperty('--hero-p', progress.toFixed(4));
      const nextStage = staticHero ? 0 : progress < 0.2 ? 0 : progress < 0.48 ? 1 : progress < 0.76 ? 2 : 3;
      setStage((prev) => (prev === nextStage ? prev : nextStage));
      const heroEnd = story.offsetTop + story.offsetHeight - window.innerHeight;
      dots?.classList.toggle('is-hero-hidden', !staticHero && y < heroEnd - 12);

      let current = '';
      SECTIONS.forEach((id) => {
        const element = document.getElementById(id);
        if (element && element.offsetTop - window.innerHeight * 0.42 <= y) current = id;
      });
      if (current !== active) {
        active = current;
        setActiveSection(current);
      }
    };
    let raf = 0;
    const onScroll = () => {
      if (raf) return;
      raf = requestAnimationFrame(() => { update(); raf = 0; });
    };
    update();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => {
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
      cancelAnimationFrame(raf);
    };
  }, [reduce]);

  useEffect(() => {
    const root = pageRef.current;
    if (!root) return;
    const elements = Array.from(root.querySelectorAll<HTMLElement>('[data-reveal]'));
    if (reduce) {
      elements.forEach((el) => el.classList.add('is-visible'));
      return;
    }
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12, rootMargin: '0px 0px -5% 0px' });
    elements.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [reduce, stage]);

  useEffect(() => {
    const root = pageRef.current;
    if (!root || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return;
    const nodes = Array.from(root.querySelectorAll<HTMLElement>('[data-spotlight]'));
    const handlers: Array<() => void> = [];
    nodes.forEach((node) => {
      const move = (event: PointerEvent) => {
        const rect = node.getBoundingClientRect();
        node.style.setProperty('--mx', `${event.clientX - rect.left}px`);
        node.style.setProperty('--my', `${event.clientY - rect.top}px`);
      };
      node.addEventListener('pointermove', move, { passive: true });
      handlers.push(() => node.removeEventListener('pointermove', move));
    });
    return () => handlers.forEach((off) => off());
  }, []);

  useEffect(() => {
    const wrap = footerWrapRef.current;
    const mark = footerMarkRef.current;
    if (!wrap || !mark) return;
    const fit = () => {
      const style = window.getComputedStyle(wrap);
      const available = wrap.clientWidth - parseFloat(style.paddingLeft || '0') - parseFloat(style.paddingRight || '0');
      if (available <= 0) return;
      mark.style.fontSize = '100px';
      const outline = mark.querySelector('.fw-outline') as HTMLElement | null;
      const base = outline?.getBoundingClientRect().width || mark.getBoundingClientRect().width;
      if (!base) return;
      mark.style.fontSize = `${Math.max(36, (100 * available) / base * 0.998).toFixed(2)}px`;
    };
    fit();
    const resize = new ResizeObserver(fit);
    resize.observe(wrap);
    document.fonts?.ready.then(fit).catch(() => {});
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setFooterVisible(true);
        observer.disconnect();
      }
    }, { threshold: 0.12 });
    observer.observe(wrap);
    return () => { resize.disconnect(); observer.disconnect(); };
  }, []);

  const closeMenu = () => setMenuOpen(false);

  const onFooterMove = (event: React.PointerEvent<HTMLDivElement>) => {
    const fill = footerWrapRef.current?.querySelector('.fw-fill') as HTMLElement | null;
    if (!fill || !footerWrapRef.current) return;
    const rect = fill.getBoundingClientRect();
    footerWrapRef.current.style.setProperty('--fx', `${event.clientX - rect.left}px`);
    footerWrapRef.current.style.setProperty('--fy', `${event.clientY - rect.top}px`);
  };

  const updateRail = () => {
    const rail = railRef.current;
    if (!rail) return;
    const max = Math.max(1, rail.scrollWidth - rail.clientWidth);
    const width = Math.max(8, (rail.clientWidth / Math.max(1, rail.scrollWidth)) * 100);
    const left = (rail.scrollLeft / max) * (100 - width);
    setRailProgress({ left, width });
  };
  const railStep = () => {
    const rail = railRef.current;
    if (!rail) return 340;
    const first = rail.querySelector<HTMLElement>('.rail-card');
    return (first?.getBoundingClientRect().width || 340) + 18;
  };

  useEffect(() => {
    updateRail();
    const onResize = () => updateRail();
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  const onRailDown = (event: React.PointerEvent<HTMLDivElement>) => {
    if (event.pointerType === 'touch' || event.button !== 0 || !railRef.current) return;
    railDrag.current = { down: true, startX: event.clientX, startLeft: railRef.current.scrollLeft };
    railRef.current.classList.add('is-dragging');
    railRef.current.setPointerCapture(event.pointerId);
  };
  const onRailMove = (event: React.PointerEvent<HTMLDivElement>) => {
    if (!railDrag.current.down || !railRef.current) return;
    railRef.current.scrollLeft = railDrag.current.startLeft - (event.clientX - railDrag.current.startX);
  };
  const onRailUp = () => {
    railDrag.current.down = false;
    railRef.current?.classList.remove('is-dragging');
  };

  return (
    <div className="marketing-root">
      <header className={`nav ${activeSection ? 'has-active' : ''}`} data-nav ref={navRef}>
        <div className="nav-inner">
          <a className="brand" href="#top"><span className="brand-orb" /> AuthoGraph</a>
          <nav className={`nav-links ${menuOpen ? 'is-open' : ''}`} id="nav-menu" aria-label="Primary">
            {NAV.map(([href, label]) => (
              <a key={href} href={href} className={activeSection && href === `#${activeSection}` ? 'is-active' : ''} onClick={closeMenu}>{label}</a>
            ))}
            <Link to="/studio" className="btn btn-solid nav-mobile-cta" onClick={closeMenu}>Open studio <span className="orb">↗</span></Link>
          </nav>
          <div className="nav-right">
            <a className="nav-github" href="https://github.com/tanishra/scribe-flow" target="_blank" rel="noopener noreferrer" aria-label="View AuthoGraph on GitHub" title="View AuthoGraph on GitHub"><GitHubLogo size={16} /></a>
            <Link to="/studio" className="btn btn-solid">Open studio <span className="orb">↗</span></Link>
            <button className="menu-btn" type="button" aria-label={menuOpen ? 'Close menu' : 'Open menu'} aria-expanded={menuOpen} onClick={() => setMenuOpen((open) => !open)}><span /><span /><span /></button>
          </div>
        </div>
      </header>

      <nav className="section-dots" aria-label="Section shortcuts" ref={dotsRef}>
        {SECTIONS.filter((id) => id !== 'faq').map((id) => (
          <a key={id} href={`#${id}`} className={activeSection === id ? 'is-active' : ''}>
            <span>{{ arc: 'The arc', system: 'Capabilities', studio: 'Studio', sample: 'Sample', publishing: 'Platforms', method: 'Method', trust: 'Trust', pricing: 'Plans' }[id]}</span><i />
          </a>
        ))}
      </nav>

      <main id="top" ref={pageRef}>
        <section className="hero-story" id="hero" data-hero-story ref={storyRef}>
          <div className="hero">
            <HeroScene />
            <div className="wrap hero-content">
              <div className="hero-beats">
                <article className={`hero-beat ${stage === 0 ? 'is-active' : ''}`} data-hero-beat="0" aria-hidden={stage !== 0}>
                  <div className="hero-kicker mono">AuthoGraph — Editorial infrastructure</div>
                  <h1 aria-label="Ideas, engineered into authority.">
                    <span className="line" aria-hidden="true"><span style={{ '--i': 0 } as CSSProperties}>Ideas,</span></span>
                    <span className="line" aria-hidden="true"><span className="dim" style={{ '--i': 1 } as CSSProperties}>engineered</span></span>
                    <span className="line" aria-hidden="true"><span style={{ '--i': 2 } as CSSProperties}><em>into authority.</em></span></span>
                  </h1>
                  <div className="hero-side"><p>One topic becomes a researched, edited, measured, publishable article — carried by a production spine built for real work.</p><div className="hero-actions"><Link to="/studio" className="btn btn-solid" tabIndex={stage === 0 ? 0 : -1}>Start writing <span className="orb">↗</span></Link><a href="#studio" className="btn" tabIndex={stage === 0 ? 0 : -1}>See the studio</a></div></div>
                </article>

                <article className={`hero-beat ${stage === 1 ? 'is-active' : ''}`} data-hero-beat="1" aria-hidden={stage !== 1}>
                  <div className="hero-kicker mono">Evidence, not vibes</div>
                  <h2 className="hero-beat-title">Every claim<br />has a source.</h2>
                  <p className="hero-beat-copy">The system decides when fresh research is needed. Stable citation IDs map every claim to evidence, and cited sources are checked before publishing.</p>
                </article>

                <article className={`hero-beat ${stage === 2 ? 'is-active' : ''}`} data-hero-beat="2" aria-hidden={stage !== 2}>
                  <div className="hero-kicker mono">The edit</div>
                  <h2 className="hero-beat-title">Measured,<br />not guessed.</h2>
                  <p className="hero-beat-copy">Word budgets, structure, duplication, citations, moderation and originality are checked in code and by model. The quality report stays attached to the article.</p>
                  <div className="hero-scorecard">
                    <div className="hero-score-row"><span>Structure</span><i><b style={{ width: '98%' }} /></i><em>98</em></div>
                    <div className="hero-score-row"><span>Evidence</span><i><b style={{ width: '94%' }} /></i><em>94</em></div>
                    <div className="hero-score-row"><span>Originality</span><i><b style={{ width: '91%' }} /></i><em>91</em></div>
                    <div className="hero-score-foot"><span className="mono">Quality report</span><strong>96 / 100</strong></div>
                  </div>
                </article>

                <article className={`hero-beat ${stage === 3 ? 'is-active' : ''}`} data-hero-beat="3" aria-hidden={stage !== 3}>
                  <div className="hero-kicker mono">The publish</div>
                  <h2 className="hero-beat-title">One idea.<br />Every platform.</h2>
                  <p className="hero-beat-copy">Share privately, export the bundle, or publish to Dev.to, Hashnode and LinkedIn through a durable outbox — with an official import path for Medium.</p>
                  <div className="hero-platforms">{PLATFORMS.map((platform) => <span key={platform.key}><PlatformLogo platform={platform.key} size={12} />{platform.name}</span>)}</div>
                  <div className="hero-actions"><Link to="/studio" className="btn btn-solid" tabIndex={stage === 3 ? 0 : -1}>Open the studio <span className="orb">↗</span></Link><a href="#publishing" className="btn" tabIndex={stage === 3 ? 0 : -1}>See the platforms</a></div>
                </article>
              </div>
            </div>
            <div className="hero-foot"><div className="wrap"><span className="scroll-cue">Scroll to advance <i /></span></div></div>
            <div className="hero-progress" aria-hidden="true"><i /></div>
          </div>
        </section>

        <section className="metrics"><div className="wrap">{METRICS.map((metric, index) => <div className="metric" data-reveal key={metric.label} style={{ '--delay': `${index * 80}ms` } as CSSProperties}><strong>{metric.value}</strong><span>{metric.label}</span></div>)}</div></section>

        <section className="section" id="arc"><div className="wrap section-grid"><div className="section-index mono" data-reveal>The arc</div><div><div className="section-head"><SplitHeading text="The part after the prompt is the product." /><p data-reveal>Most tools give you a draft. AuthoGraph gives you the editorial arc — evidence, revision, measurement, and a publishing memory.</p></div><div className="manifesto"><div className="big" data-reveal>A quiet interface for a loud engineering problem.</div><div className="copy" data-reveal><p>Under the matte black surface sits a system with real boundaries: durable jobs, a complete history of every step, a credit ledger, a publishing outbox that never double-posts, encrypted credentials, and traces that connect every layer.</p><p>You write one idea. The system remembers every step it took to turn it into something worth reading.</p></div></div></div></div></section>

        <section className="section" id="system"><div className="wrap section-grid"><div className="section-index mono" data-reveal>Capabilities</div><div><div className="section-head"><SplitHeading text="Six systems. One continuous story." /></div><div className="feature-list">{FEATURES.map(([n, title, copy]) => <div className="feature-row" data-reveal data-spotlight key={n}><div className="n">{n}</div><h3>{title}</h3><p>{copy}</p><div className="fx">↗</div></div>)}</div></div></div></section>

        <section className="section" id="studio">
          <div className="wrap section-grid">
            <div className="section-index mono" data-reveal>The studio</div>
            <div>
              <div className="section-head">
                <SplitHeading text="A workspace that feels like a film still." />
                <p data-reveal>A chat-first overview. A searchable archive. Publishing guides with write-only credentials. A profile that stays about you.</p>
              </div>
              <div data-reveal><StudioPreview /></div>
              <div style={{ marginTop: 22 }} data-reveal><Link className="btn" to="/studio">Open the studio <span className="orb">↗</span></Link></div>
            </div>
          </div>
        </section>

        <section className="section" id="sample"><div className="wrap section-grid"><div className="section-index mono" data-reveal>Sample</div><div><div className="section-head"><SplitHeading text="The draft is only the beginning." /><p data-reveal>Open a finished article by tab. The article, its evidence, the quality report and the SEO payload all stay attached — no mystery, no copy-paste.</p></div><div data-reveal><SampleArticle /></div></div></div></section>

        <section className="section" id="publishing">
          <div className="wrap section-grid">
            <div className="section-index mono" data-reveal>Platforms</div>
            <div>
              <div className="section-head">
                <SplitHeading text="One outbox. Four platforms." />
                <p data-reveal>Connect the platforms your readers already use. Dev.to, Hashnode and LinkedIn publish through a durable outbox; Medium uses its official import flow. Every destination has a guided setup page, and credentials stay encrypted and write-only.</p>
              </div>
              <div className="platform-panel" data-reveal>
                <div className="platform-panel-head">
                  <span className="mono">Four destinations</span>
                  <span className="platform-health"><i /> Write-only credentials</span>
                </div>
                <div className="platform-grid">
                  {PLATFORMS.map((platform) => (
                    <Link className="platform-card" data-spotlight key={platform.name} to={`/studio/publishing/${platform.key}`} aria-label={`${platform.name} — open setup guide`}>
                      <div className="platform-top">
                        <span className="platform-mark"><PlatformLogo platform={platform.key} size={22} /></span>
                        <span className="platform-badge"><i />{platform.badge}</span>
                      </div>
                      <h3>{platform.name}</h3>
                      <p>{platform.copy}</p>
                      <div className="platform-meta"><span>{platform.method}</span><span>{platform.detail}</span></div>
                      <span className="platform-link">{platform.action} <span>↗</span></span>
                    </Link>
                  ))}
                </div>
                <div className="outbox-strip">
                  <div className="outbox-mark" aria-hidden="true">↗</div>
                  <div><span className="mono">Durable outbox / one fact per post</span><strong>Publish once. Retry safely. Never double-post.</strong></div>
                  <div className="outbox-chips"><span>Atomic claim</span><span>Exponential backoff</span><span>Dead-letter retry</span></div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="section" id="method"><div className="wrap"><div className="rail-head"><div className="section-head"><div className="mono" style={{ color: 'var(--muted)', marginBottom: 20 }} data-reveal>The method</div><SplitHeading text="From brief to byline." /></div><div className="rail-head-side" data-reveal><span className="mono rail-hint">Drag or swipe / 04 acts</span><div className="rail-controls"><button className="rail-btn" type="button" aria-label="Previous act" onClick={() => railRef.current?.scrollBy({ left: -railStep(), behavior: 'smooth' })}>←</button><button className="rail-btn" type="button" aria-label="Next act" onClick={() => railRef.current?.scrollBy({ left: railStep(), behavior: 'smooth' })}>→</button></div></div></div><div className="rail" data-rail ref={railRef} onScroll={updateRail} onPointerDown={onRailDown} onPointerMove={onRailMove} onPointerUp={onRailUp} onPointerCancel={onRailUp}>{STEPS.map(([n, label, title, copy]) => <article className="rail-card" data-reveal data-spotlight key={n}><div className="num"><span>{n}</span><span>{label}</span></div><div><h3>{title}</h3><p>{copy}</p></div><div className="line" /></article>)}</div><div className="rail-foot"><div className="rail-progress"><i style={{ left: `${railProgress.left}%`, width: `${railProgress.width}%` }} /></div><span className="rail-count">01 — 04</span></div></div></section>

        <div className="credits-band" aria-hidden="true"><div className="credits-skew"><div className="credits-track"><span>Research <em>—</em> Write <em>—</em> Edit <em>—</em> Measure <em>—</em> Publish <em>—</em> Research <em>—</em> Write <em>—</em> Edit <em>—</em> Measure <em>—</em> Publish <em>—</em></span><span>Research <em>—</em> Write <em>—</em> Edit <em>—</em> Measure <em>—</em> Publish <em>—</em> Research <em>—</em> Write <em>—</em> Edit <em>—</em> Measure <em>—</em> Publish <em>—</em></span></div></div></div>

        <section className="section" id="trust"><div className="wrap section-grid"><div className="section-index mono" data-reveal>Trust</div><div className="trust-panel" data-reveal data-spotlight><div className="mono" style={{ color: 'var(--muted)' }}>Built for serious surfaces</div><div className="section-head" style={{ marginTop: 18 }}><SplitHeading text="Beauty with a spine." /></div><div className="trust-grid"><div className="trust-block"><div className="mono">Security</div><h3>Private by default.</h3><p>Secure sign-in sessions, automatic session token rotation, write-only encrypted publishing credentials with a setup page per destination, ownership checks on every article, sanitized rendering, strict browser security policies, validated uploads and scoped rate limits.</p><div className="stat">HARDENED BY DEFAULT / 17 SECURITY TESTS</div></div><div className="trust-block"><div className="mono">Observability</div><h3>One trace onward.</h3><p>Redacted logs, end-to-end traces from request to delivery, live service metrics, calm dashboards and 9 tested alert rules.</p><div className="stat">END-TO-END TRACES / 9 TESTED ALERT RULES</div></div><div className="trust-block"><div className="mono">Reliability</div><h3>Nothing silently lost.</h3><p>Durable jobs, complete step history, credit ledger, verified payments, publishing outbox, routine restore drills and 308 automated tests.</p><div className="stat">308 TESTS / 30/30 EVALS / 0 MISMATCHES</div></div></div></div></div></section>

        <section className="section" id="pricing">
          <div className="wrap section-grid">
            <div className="section-index mono" data-reveal>Plans</div>
            <div>
              <div className="section-head">
                <SplitHeading text="Credits for the work you ship." />
                <p data-reveal>Start with three credits. Top up when an idea deserves the full pipeline — or self-host the open-source project on your own infrastructure.</p>
              </div>
              <div className="pricing-grid pricing-grid--four">
                <div className="price" data-reveal data-spotlight>
                  <div className="price-top"><span>Starter</span><span>Free</span></div>
                  <h3>One idea at a time.</h3>
                  <div className="amount">₹0</div>
                  <ul><li>3 starting credits</li><li>Full pipeline access</li><li>Public sharing &amp; downloads</li><li>Guided publishing setup</li></ul>
                  <Link className="btn" to="/studio">Start writing</Link>
                </div>
                <div className="price featured" data-reveal data-spotlight>
                  <div className="price-top"><span>Creator Pack</span><span>Popular</span></div>
                  <h3>A steady voice.</h3>
                  <div className="amount">₹999 <small>· 20 credits</small></div>
                  <ul><li>20 article credits</li><li>No recurring billing</li><li>Buy more anytime</li><li>Verified checkout</li></ul>
                  <Link className="btn" to="/studio">Get Creator Pack <span className="orb">↗</span></Link>
                </div>
                <div className="price" data-reveal data-spotlight>
                  <div className="price-top"><span>Power User</span><span>Best value</span></div>
                  <h3>Publish every week.</h3>
                  <div className="amount">₹1,999 <small>· 50 credits</small></div>
                  <ul><li>50 article credits</li><li>Better value per credit</li><li>No recurring billing</li><li>Verified checkout</li></ul>
                  <Link className="btn" to="/studio">Get Power User <span className="orb">↗</span></Link>
                </div>
                <div className="price self-host" data-reveal data-spotlight>
                  <div className="price-top"><span>Self-host</span><span>Open source</span></div>
                  <h3>Run it yourself.</h3>
                  <div className="amount">Free <small>· MIT license</small></div>
                  <ul><li>Clone &amp; self-host</li><li>Use your own infrastructure</li><li>Bring your own provider keys</li><li>Full source code</li></ul>
                  <a className="btn" href="https://github.com/tanishra/scribe-flow" target="_blank" rel="noopener noreferrer">View on GitHub <span className="orb"><GitHubLogo size={11} /></span></a>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="section" id="faq"><div className="wrap section-grid"><div className="section-index mono" data-reveal>FAQ</div><div><div className="section-head"><SplitHeading text="Before the first take." /></div><div className="faq" data-reveal>{FAQS.map(([question, answer], index) => { const open = openFaq === index; return <div className={`faq-item ${open ? 'is-open' : ''}`} key={question}><button type="button" aria-expanded={open} onClick={() => setOpenFaq(open ? null : index)}>{question}<span>{open ? '×' : '+'}</span></button><div className="faq-body"><p>{answer}</p></div></div>; })}</div></div></div></section>

        <section className="cta">
          <div className="cta-rings" aria-hidden="true"><i /><i /><i /></div>
          <div className="wrap">
            <div className="mono" data-reveal>Your next idea is waiting</div>
            <SplitHeading text="Give it a proper spine." italicLast />
            <p data-reveal>Open the studio. Write one piece. Inspect every layer behind it.</p>
            <Link className="btn btn-solid" to="/studio" data-reveal>Open the studio <span className="orb">↗</span></Link>
          </div>
        </section>
      </main>

      <footer className="footer" id="footer">
        <div className="wrap footer-meta"><span>© 2026 AuthoGraph</span><a className="to-top" href="#top"><span>Back to top</span><i>↑</i></a></div>
        <div className={`footer-wordmark-wrap ${reduce ? 'is-visible' : ''} ${footerVisible ? 'is-visible wm-animate' : 'wm-animate'}`} aria-hidden="true" ref={footerWrapRef} onPointerMove={onFooterMove}>
          <div className="footer-wordmark" ref={footerMarkRef}><span className="fw-layer fw-outline">AuthoGraph</span><span className="fw-layer fw-fill">AuthoGraph</span></div>
        </div>
        <div className="footer-signoff"><span>Ideas, engineered into authority.</span></div>
      </footer>
    </div>
  );
}
