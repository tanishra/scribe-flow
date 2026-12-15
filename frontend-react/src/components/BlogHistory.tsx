import { useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import { CheckCircle, FileText, Loader2, Search, XCircle } from 'lucide-react';
import { getApiUrl } from '../contexts/AuthContext';

const parseApiDate = (value?: string) => {
  if (!value) return null;
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/.test(value);
  const parsed = new Date(hasZone ? value : `${value}Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
};

interface BlogHistoryItem {
  job_id: string;
  status: 'queued' | 'processing' | 'completed' | 'failed' | 'abandoned';
  blog_title: string;
  download_url?: string;
  created_at?: string;
}

export function BlogHistory({ onSelect }: { onSelect: (jobId: string) => void }) {
  const [blogs, setBlogs] = useState<BlogHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const apiUrl = getApiUrl();

  useEffect(() => {
    axios.get(`${apiUrl}/api/v1/history`)
      .then((res) => setBlogs(res.data || []))
      .catch((error) => console.error('Failed to fetch history', error))
      .finally(() => setLoading(false));
  }, [apiUrl]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? blogs.filter((blog) => (blog.blog_title || '').toLowerCase().includes(q)) : blogs;
  }, [blogs, query]);

  return (
    <div>
      <header className="studio-page-head">
        <div><div className="mono studio-eyebrow">Archive / All issues</div><h1 className="studio-title">Everything<br /><span className="dim">you've written.</span></h1></div>
        <p><strong>{blogs.length} issues</strong> in the archive. Open any completed issue to inspect its plan, evidence, quality and publishing state.</p>
      </header>

      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'center', marginBottom: 22, flexWrap: 'wrap' }}>
        <div className="mono" style={{ color: 'var(--muted)' }}>Sorted by most recent</div>
        <div style={{ position: 'relative', width: 'min(320px,100%)' }}>
          <Search size={14} style={{ position: 'absolute', left: 12, top: 11, color: 'var(--muted)' }} />
          <input value={query} onChange={(event) => setQuery(event.target.value)} className="input" style={{ paddingLeft: 34 }} placeholder="Search the archive…" aria-label="Search archive" />
        </div>
      </div>

      {loading ? (
        <div className="loading-page"><Loader2 size={18} className="animate-spin" style={{ marginBottom: 10 }} /> Loading archive…</div>
      ) : filtered.length === 0 ? (
        <div className="empty-state"><FileText size={26} /><p>{query ? 'No issues match that search.' : 'No issues yet. Your generated articles will appear here.'}</p></div>
      ) : (
        <div className="history-list">
          {filtered.map((blog, index) => (
            <button
              type="button"
              key={blog.job_id}
              className="history-row"
              onClick={() => blog.status === 'completed' && onSelect(blog.job_id)}
              style={{ width: '100%', textAlign: 'left', cursor: blog.status === 'completed' ? 'pointer' : 'default' }}
            >
              <span className="history-index">{String(index + 1).padStart(2, '0')}</span>
              <div style={{ minWidth: 0 }}><h3 className="history-title">{blog.blog_title || 'Untitled issue'}</h3><p className="history-meta">{parseApiDate(blog.created_at)?.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) || `ID ${blog.job_id.slice(0, 8)}`}</p></div>
              <span className={`status-pill ${blog.status}`}><i />{blog.status === 'abandoned' ? 'cancelled' : blog.status}</span>
              <span className="history-action mono" style={{ color: blog.status === 'completed' ? 'var(--ivory)' : 'var(--muted)' }}>{blog.status === 'completed' ? 'Open issue ↗' : blog.status === 'failed' ? <XCircle size={14} /> : <CheckCircle size={14} />}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
