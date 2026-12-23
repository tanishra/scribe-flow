import { useEffect, useState } from 'react';
import axios from 'axios';
import { useParams, Link } from 'react-router-dom';
import { Loader2, AlertCircle, ArrowLeft } from 'lucide-react';
import { MarkdownRenderer } from './MarkdownRenderer';
import { getApiUrl } from '../contexts/AuthContext';

export function PublicBlogViewer() {
  const { jobId } = useParams<{ jobId: string }>();
  const [blog, setBlog] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const apiUrl = getApiUrl();

  useEffect(() => {
    if (!jobId) return;
    axios.get(`${apiUrl}/api/v1/public/blogs/${jobId}`)
      .then((res) => setBlog(res.data))
      .catch(() => setError('This article could not be found or is not public.'))
      .finally(() => setLoading(false));
  }, [apiUrl, jobId]);

  if (loading) {
    return <div className="reader"><div className="loading-page"><Loader2 size={18} className="animate-spin" style={{ marginBottom: 10 }} /> Opening article…</div></div>;
  }
  if (error || !blog) {
    return (
      <div className="reader">
        <nav className="reader-nav"><Link to="/" className="brand"><span className="brand-orb" />AuthoGraph</Link><Link to="/studio" className="btn btn-sm">Open studio <span className="orb">↗</span></Link></nav>
        <main className="reader-main"><div className="empty-state"><AlertCircle size={28} /><p>{error || 'Article not found.'}</p><Link to="/" className="btn" style={{ marginTop: 18 }}><ArrowLeft size={13} /> Back to AuthoGraph</Link></div></main>
      </div>
    );
  }

  const published = blog.created_at ? new Date(blog.created_at + (String(blog.created_at).endsWith('Z') ? '' : 'Z')).toLocaleDateString('en-IN', { dateStyle: 'long' }) : null;
  const rawContent = String(blog.content || '');
  const leading = rawContent.match(/^\s*#\s+([^\n]+)\r?\n+/);
  const articleContent = leading && leading[1].trim().toLowerCase() === String(blog.title || '').trim().toLowerCase() ? rawContent.slice(leading[0].length) : rawContent;

  return (
    <div className="reader">
      <nav className="reader-nav">
        <Link to="/" className="brand"><span className="brand-orb" />AuthoGraph</Link>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}><span className="mono" style={{ color: 'var(--muted)' }}>Public article</span><Link to="/studio" className="btn btn-sm">Write your own <span className="orb">↗</span></Link></div>
      </nav>
      <main className="reader-main">
        <div className="mono" style={{ color: 'var(--muted)', marginBottom: 20 }}>AuthoGraph / Article</div>
        <h1 className="reader-title">{blog.title}</h1>
        {blog.meta_description && <p className="reader-dek">{blog.meta_description}</p>}
        <div className="reader-meta"><span>Researched &amp; edited with AuthoGraph</span>{published && <><span>·</span><span>{published}</span></>}<span>·</span><span>Public article</span></div>
        <article className="reader-article"><MarkdownRenderer content={articleContent} /></article>
        <div className="reader-cta"><p>Crafted with AuthoGraph · one idea, every layer visible</p><Link to="/studio" className="btn btn-solid">Start your own article <span className="orb">↗</span></Link></div>
      </main>
    </div>
  );
}
