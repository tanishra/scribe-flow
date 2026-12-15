import { ReactNode } from 'react';

interface StatePageProps {
  kicker: string;
  code: string;
  title: ReactNode;
  copy: string;
  actions: ReactNode;
  meta?: string;
}

export function StatePage({ kicker, code, title, copy, actions, meta }: StatePageProps) {
  return (
    <div className="state-page">
      <div className="state-rings" aria-hidden="true"><i /><i /><i /></div>
      <div className="state-code mono" aria-hidden="true">{code}</div>
      <div className="state-inner">
        <div className="mono state-kicker">{kicker}</div>
        <h1 className="state-title">{title}</h1>
        <p className="state-copy">{copy}</p>
        <div className="state-actions">{actions}</div>
        {meta && <div className="mono state-meta">{meta}</div>}
      </div>
    </div>
  );
}
