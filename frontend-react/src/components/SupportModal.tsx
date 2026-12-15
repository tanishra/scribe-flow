import { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { X, Send, Loader2, CheckCircle } from 'lucide-react';
import axios from 'axios';
import { useAuth, getApiUrl } from '../contexts/AuthContext';

export function SupportModal({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
  const { user } = useAuth();
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [data, setData] = useState({ name: user?.full_name || '', email: user?.email || '', subject: 'Feedback', message: '' });
  const apiUrl = getApiUrl();

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setLoading(true);
    try {
      await axios.post(`${apiUrl}/api/v1/support/send`, data);
      setSuccess(true);
      window.setTimeout(() => { setSuccess(false); setData({ ...data, message: '' }); onClose(); }, 2600);
    } catch {
      alert('Failed to send message. Please try again later.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div className="dialog-overlay" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={(event) => { if (event.currentTarget === event.target) onClose(); }}>
          <motion.div className="dialog-panel" initial={{ opacity: 0, y: 16, scale: .98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 12, scale: .98 }} transition={{ duration: .28, ease: [0.16, 1, 0.3, 1] }} role="dialog" aria-modal="true" aria-labelledby="support-title">
            <div className="dialog-head">
              <div><div className="mono" style={{ color: 'var(--muted)' }}>Support / Studio</div><h2 id="support-title" className="studio-title" style={{ fontSize: 'clamp(30px,3.6vw,42px)', marginTop: 8 }}>How can we help?</h2></div>
              <button className="dialog-close" type="button" onClick={onClose} aria-label="Close support"><X size={17} /></button>
            </div>
            <div className="dialog-body">
              {success ? (
                <div className="empty-state" style={{ padding: '34px 0' }}><CheckCircle size={32} /><h3 style={{ fontFamily: 'var(--display)', fontSize: 26, color: 'var(--ivory)', margin: '10px 0 6px' }}>Message sent.</h3><p>We have received your note and will get back to you soon.</p></div>
              ) : (
                <form onSubmit={handleSubmit} className="auth-form">
                  <div className="form-grid">
                    <div className="field"><label>Name</label><input required value={data.name} onChange={(event) => setData({ ...data, name: event.target.value })} className="input" /></div>
                    <div className="field"><label>Email</label><input required type="email" value={data.email} onChange={(event) => setData({ ...data, email: event.target.value })} className="input" /></div>
                  </div>
                  <div className="field"><label>Subject</label><select value={data.subject} onChange={(event) => setData({ ...data, subject: event.target.value })} className="select"><option value="Feedback">General feedback</option><option value="Issue">Technical issue</option><option value="Payment">Payment help</option><option value="Other">Other</option></select></div>
                  <div className="field"><label>Message</label><textarea required rows={4} value={data.message} onChange={(event) => setData({ ...data, message: event.target.value })} placeholder="Tell us what's on your mind…" className="textarea" /></div>
                  <button type="submit" disabled={loading} className="btn btn-solid btn-block">{loading ? <Loader2 size={15} className="animate-spin" /> : <Send size={14} />} Send message</button>
                </form>
              )}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
