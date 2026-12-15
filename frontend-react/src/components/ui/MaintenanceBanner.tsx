export function MaintenanceBanner() {
  return (
    <div className="status-banner" role="status" aria-live="polite">
      <span className="status-banner-dot" aria-hidden="true" />
      <span className="status-banner-label">Status</span>
      <span className="status-banner-long">We&rsquo;re experiencing a few technical issues. The studio will be back shortly.</span>
      <span className="status-banner-short">Technical issues &mdash; we&rsquo;ll be right back.</span>
      <span className="status-banner-tag">Degraded</span>
    </div>
  );
}
