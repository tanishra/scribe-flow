import { useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import { CheckCircle, ChevronDown, FileText, Loader2, Search, XCircle } from 'lucide-react';
import { getApiUrl } from '../contexts/AuthContext';
import { parseApiDate } from '../lib/date';

interface BlogHistoryItem {
  job_id: string;
  status: 'queued' | 'processing' | 'completed' | 'failed' | 'abandoned';
  blog_title: string;
  download_url?: string;
  created_at?: string;
}

type ArchiveFilter = 'all' | 'completed' | 'failed' | 'in-progress';

const PAGE_SIZE = 6;
const FILTERS: { id: ArchiveFilter; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'completed', label: 'Completed' },
  { id: 'failed', label: 'Failed' },
  { id: 'in-progress', label: 'In progress' },
];

export function BlogHistory({ onSelect }: { onSelect: (jobId: string) => void }) {
  const [blogs, setBlogs] = useState<BlogHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<ArchiveFilter>('all');
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);
  const apiUrl = getApiUrl();

  useEffect(() => {
    axios.get(`${apiUrl}/api/v1/history`)
      .then((res) => setBlogs(res.data || []))
      .catch((error) => console.error('Failed to fetch history', error))
      .finally(() => setLoading(false));
  }, [apiUrl]);

  useEffect(() => {
    setVisibleCount(PAGE_SIZE);
  }, [filter, query]);

  const counts = useMemo(() => ({
    all: blogs.length,
    completed: blogs.filter((blog) => blog.status === 'completed').length,
    failed: blogs.filter((blog) => blog.status === 'failed' || blog.status === 'abandoned').length,
    'in-progress': blogs.filter((blog) => blog.status === 'processing' || blog.status === 'queued').length,
  }), [blogs]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return blogs.filter((blog) => {
      const matchesQuery = !q || (blog.blog_title || '').toLowerCase().includes(q);
      const matchesFilter =
        filter === 'all' ? true
          : filter === 'completed' ? blog.status === 'completed'
          : filter === 'failed' ? (blog.status === 'failed' || blog.status === 'abandoned')
          : (blog.status === 'processing' || blog.status === 'queued');
      return matchesQuery && matchesFilter;
    });
  }, [blogs, query, filter]);

  const visible = filtered.slice(0, visibleCount);
  const emptyCopy = query.trim()
    ? 'No articles match that search.'
    : filter === 'in-progress'
      ? 'No articles are in progress right now.'
      : filter === 'failed'
        ? 'No failed articles.'
        : filter === 'completed'
          ? 'No completed articles yet.'
          : 'No articles yet. Your generated articles will appear here.';

  const loadMore = () => setVisibleCount((count) => count + PAGE_SIZE);

  return (
    <div>
      <header className="studio-page-head">
        <div><h1 className="studio-title">Everything<br /><span className="dim">you've written.</span></h1></div>
        <p><strong>{blogs.length} articles</strong> in the archive. Open any completed article to inspect its plan, evidence, quality and publishing state.</p>
      </header>

      <div className="archive-toolbar">
        <div className="archive-filters" role="group" aria-label="Filter articles by status">
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`archive-filter ${filter === item.id ? 'is-active' : ''}`}
              aria-pressed={filter === item.id}
              onClick={() => setFilter(item.id)}
            >
              {item.label} <span>{counts[item.id]}</span>
            </button>
          ))}
        </div>
        <div className="archive-search">
          <Search size={15} className="archive-search-icon" aria-hidden="true" />
          <input value={query} onChange={(event) => setQuery(event.target.value)} className="input" placeholder="Search the archive…" aria-label="Search archive" />
        </div>
      </div>

      <div className="archive-summary">
        <span className="mono">Sorted by most recent</span>
      </div>

      {loading ? (
        <div className="loading-page"><Loader2 size={18} className="animate-spin" style={{ marginBottom: 10 }} /> Loading archive…</div>
      ) : filtered.length === 0 ? (
        <div className="empty-state"><FileText size={26} /><p>{emptyCopy}</p></div>
      ) : (
        <div className="history-list">
          {visible.map((blog, index) => (
            <button
              type="button"
              key={blog.job_id}
              className="history-row"
              onClick={() => blog.status === 'completed' && onSelect(blog.job_id)}
              style={{ width: '100%', textAlign: 'left', cursor: blog.status === 'completed' ? 'pointer' : 'default' }}
            >
              <span className="history-index">{String(index + 1).padStart(2, '0')}</span>
              <div style={{ minWidth: 0 }}><h3 className="history-title">{blog.blog_title || 'Untitled article'}</h3><p className="history-meta">{parseApiDate(blog.created_at)?.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) || `ID ${blog.job_id.slice(0, 8)}`}</p></div>
              <span className={`status-pill ${blog.status}`}><i />{blog.status === 'abandoned' ? 'cancelled' : blog.status}</span>
              <span className="history-action mono" style={{ color: blog.status === 'completed' ? 'var(--ivory)' : 'var(--muted)' }}>{blog.status === 'completed' ? 'Open article ↗' : blog.status === 'failed' ? <XCircle size={14} /> : <CheckCircle size={14} />}</span>
            </button>
          ))}
        </div>
      )}

      {!loading && visible.length < filtered.length && (
        <div className="archive-more">
          <button type="button" className="btn" onClick={loadMore}>
            <ChevronDown size={14} /> Load more articles
          </button>
          <span className="mono">{filtered.length - visible.length} remaining</span>
        </div>
      )}
    </div>
  );
}
