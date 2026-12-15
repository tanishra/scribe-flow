import { motion } from 'framer-motion';

export function LoadingScreen() {
  return (
    <div className="studio-loading">
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 18 }}>
        <motion.div animate={{ rotate: 360 }} transition={{ duration: 4.5, repeat: Infinity, ease: 'linear' }} style={{ width: 44, height: 44, borderRadius: '50%', border: '1px solid var(--line-strong)', borderTopColor: 'var(--ivory)' }} />
        <span>Opening the studio…</span>
      </div>
    </div>
  );
}
