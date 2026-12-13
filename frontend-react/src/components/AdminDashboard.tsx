import { useState, useEffect } from 'react';
import axios from 'axios';
import { motion, AnimatePresence } from 'framer-motion';
import { 
    Users, FileText, MessageSquare, ShieldCheck, Zap, 
    Mail, Calendar, Search, ArrowLeft, Trash2, 
    TrendingUp, Coins, BarChart3, MoreVertical, UserX, UserCheck, ChevronRight,
    ExternalLink, Eye, X, Globe, Key, BookOpen, Linkedin, Receipt
} from 'lucide-react';
import { GlassCard } from './GlassCard';
import { getApiUrl } from '../contexts/AuthContext';
import { MarkdownRenderer } from './MarkdownRenderer';

// Custom Brand Icons
const HashnodeIcon = ({ size = "w-4 h-4" }: { size?: string }) => (
  <svg viewBox="0 0 24 24" className={`${size} fill-current`} xmlns="http://www.w3.org/2000/svg">
    <path d="M22.351 8.019l-6.37a5.63 5.63 0 00-7.962 0l-6.37 6.37a5.63 5.63 0 000 7.962l6.37 6.37a5.63 5.63 0 007.962 0l6.37-6.37a5.63 5.63 0 000-7.962zM12 15.953a3.953 3.953 0 110-7.906 3.953 3.953 0 010 7.906z" />
  </svg>
);

const MediumIcon = ({ size = "w-4 h-4" }: { size?: string }) => (
  <svg viewBox="0 0 24 24" className={`${size} fill-current`} xmlns="http://www.w3.org/2000/svg">
    <path d="M13.54 12a6.8 6.8 0 01-6.77 6.82A6.8 6.8 0 010 12a6.8 6.8 0 016.77-6.82A6.8 6.8 0 0113.54 12zM20.96 12c0 3.54-1.51 6.41-3.38 6.41s-3.38-2.87-3.38-6.41 1.51-6.41 3.38-6.41 3.38 2.87 3.38 6.41zM24 12c0 3.17-.53 5.75-1.19 5.75s-1.19-2.58-1.19-5.75.53-5.75 1.19-5.75S24 8.83 24 12z" />
  </svg>
);

interface UserData {
  id: number;
  email: string;
  full_name: string;
  profession: string;
  credits_left: number;
  is_premium: boolean;
  is_active: boolean;
  integrations?: Record<string, { connected: boolean }>;
  created_at: string;
}

interface FeedbackData {
  id: number;
  name: string;
  email: string;
  subject: string;
  message: string;
  created_at: string;
}

interface BlogData {
    id: number;
    job_id: string;
    title: string;
    topic: string;
    status: string;
    devto_url?: string;
    hashnode_url?: string;
    medium_url?: string;
    linkedin_url?: string;
    user_id: number;
    user_name: string;
    user_email: string;
    created_at: string;
}

const BLOG_STATUSES = ["queued", "processing", "completed", "failed", "abandoned"];

interface TransactionData {
    id: number;
    user_name: string;
    user_email: string;
    plan: string;
    amount: number;
    credits_added: number;
    razorpay_order_id: string;
    razorpay_payment_id: string;
    created_at: string;
}

interface Stats {
  total_users: number;
  total_blogs: number;
  total_feedback: number;
  total_revenue: number;
  devto_published: number;
  hashnode_published: number;
  medium_published: number;
  linkedin_published: number;
}

export function AdminDashboard({ onBack }: { onBack: () => void }) {
  const [stats, setStats] = useState<Stats | null>(null);
  const [users, setUsers] = useState<UserData[]>([]);
  const [blogs, setBlogs] = useState<BlogData[]>([]);
  const [transactions, setTransactions] = useState<TransactionData[]>([]);
  const [feedback, setFeedback] = useState<FeedbackData[]>([]);
  const [growthData, setGrowthData] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'users' | 'blogs' | 'transactions' | 'feedback' | 'analytics'>('users');
  const [searchTerm, setSearchTerm] = useState('');
  
  // Blog Detail Modal
  const [selectedBlog, setSelectedBlog] = useState<{blog: BlogData, content: string} | null>(null);
  const [loadingBlog, setLoadingBlog] = useState(false);

  const apiUrl = getApiUrl();

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      const [sRes, uRes, fRes, bRes, gRes, tRes] = await Promise.all([
        axios.get(`${apiUrl}/api/v1/admin/stats`),
        axios.get(`${apiUrl}/api/v1/admin/users`),
        axios.get(`${apiUrl}/api/v1/admin/feedback`),
        axios.get(`${apiUrl}/api/v1/admin/blogs`),
        axios.get(`${apiUrl}/api/v1/admin/analytics/growth`),
        axios.get(`${apiUrl}/api/v1/admin/transactions`)
      ]);
      setStats(sRes.data);
      setUsers(uRes.data);
      setFeedback(fRes.data);
      setBlogs(bRes.data);
      setGrowthData(gRes.data);
      setTransactions(tRes.data);
    } catch (e) {
      console.error("Failed to fetch admin data", e);
    } finally {
      setLoading(false);
    }
  };

  const fetchBlogDetail = async (jobId: string) => {
    setLoadingBlog(true);
    try {
        const res = await axios.get(`${apiUrl}/api/v1/admin/blogs/${jobId}`);
        setSelectedBlog(res.data);
    } catch (e) {
        alert("Failed to load blog content");
    } finally {
        setLoadingBlog(false);
    }
  };

  const handleUpdateCredits = async (userId: number, currentCredits: number) => {
    const newVal = prompt("Enter new credit amount:", currentCredits.toString());
    if (newVal === null) return;
    try {
        await axios.post(`${apiUrl}/api/v1/admin/users/${userId}/credits?credits=${newVal}`);
        fetchData();
    } catch (e) { alert("Failed to update credits"); }
  };

  const handleToggleStatus = async (userId: number, email: string, currentStatus: boolean) => {
    const action = currentStatus ? "DEACTIVATE" : "ACTIVATE";
    if (!confirm(`Are you sure you want to ${action} user ${email}?`)) return;
    try {
        await axios.delete(`${apiUrl}/api/v1/admin/users/${userId}`);
        fetchData();
    } catch (e) { alert("Failed to change user status"); }
  };

  const handleUpdateBlogStatus = async (jobId: string, newStatus: string) => {
    try {
        await axios.patch(`${apiUrl}/api/v1/admin/blogs/${jobId}/status?status=${newStatus}`);
        fetchData();
    } catch (e) { alert("Failed to update blog status"); }
  };

  const filteredUsers = users.filter(u => 
    u.email?.toLowerCase().includes(searchTerm.toLowerCase()) || 
    u.full_name?.toLowerCase().includes(searchTerm.toLowerCase())
  );

  if (loading) return <div className="py-20 text-center text-blue-500 animate-pulse font-bold tracking-widest uppercase">Initializing Admin Engine...</div>;

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-8">
      <div className="flex items-center justify-between">
        <button onClick={onBack} className="flex items-center gap-2 text-slate-400 hover:text-white transition-colors group">
          <ArrowLeft className="w-4 h-4 group-hover:-translate-x-1 transition-transform" />
          Back to Dashboard
        </button>
        <div className="text-right">
            <h2 className="text-2xl font-black text-white flex items-center justify-end gap-3 tracking-tighter">
                <ShieldCheck className="w-6 h-6 text-blue-500" />
                SYSTEM CONTROL
            </h2>
            <p className="text-[10px] text-slate-500 font-bold uppercase tracking-[0.2em] mt-1">Platform Integrity & Insights</p>
        </div>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Total Creators', value: stats?.total_users, icon: Users, color: 'text-blue-400' },
          { label: 'Intel Jobs', value: stats?.total_blogs, icon: FileText, color: 'text-green-400' },
          { label: 'Revenue', value: `₹${stats?.total_revenue}`, icon: Coins, color: 'text-yellow-400' },
          { label: 'DEV / HN / MED / LI', value: `${stats?.devto_published} / ${stats?.hashnode_published} / ${stats?.medium_published} / ${stats?.linkedin_published}`, icon: Globe, color: 'text-purple-400' },
        ].map((s, i) => (
          <GlassCard key={i} className="p-6">
            <div className="flex flex-col gap-4">
              <div className={`w-10 h-10 rounded-xl bg-white/5 flex items-center justify-center ${s.color}`}>
                <s.icon className="w-5 h-5" />
              </div>
              <div>
                <p className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-1">{s.label}</p>
                <p className="text-2xl font-black text-white">{s.value}</p>
              </div>
            </div>
          </GlassCard>
        ))}
      </div>

      {/* Tab Navigation */}
      <div className="flex flex-wrap gap-2 p-1 bg-white/5 border border-white/10 rounded-2xl w-fit">
        {[
            { id: 'users', label: 'Users', icon: Users },
            { id: 'blogs', label: 'Global Feed', icon: FileText },
            { id: 'transactions', label: 'Revenue', icon: Receipt },
            { id: 'feedback', label: 'Support', icon: MessageSquare },
            { id: 'analytics', label: 'Growth', icon: BarChart3 },
        ].map((tab) => (
            <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as any)}
                className={`flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-bold transition-all ${
                    activeTab === tab.id 
                    ? "bg-blue-600 text-white shadow-lg shadow-blue-600/20" 
                    : "text-slate-400 hover:text-white hover:bg-white/5"
                }`}
            >
                <tab.icon className="w-4 h-4" />
                {tab.label}
            </button>
        ))}
      </div>

      <AnimatePresence mode="wait">
        <motion.div
            key={activeTab}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
        >
            <GlassCard className="overflow-hidden min-h-[50vh]">
                {activeTab === 'users' && (
                    <>
                        <div className="p-4 border-b border-white/5 flex justify-end">
                            <div className="relative w-full md:w-72">
                                <Search className="absolute left-3 top-2.5 w-4 h-4 text-slate-500" />
                                <input 
                                    placeholder="Search directory..."
                                    value={searchTerm}
                                    onChange={(e) => setSearchTerm(e.target.value)}
                                    className="w-full bg-black/20 border border-white/10 rounded-xl py-2 pl-10 pr-4 text-sm text-white focus:outline-none focus:ring-2 focus:ring-blue-500/50"
                                />
                            </div>
                        </div>
                        <div className="overflow-x-auto">
                            <table className="w-full text-left border-collapse">
                                <thead>
                                    <tr className="text-slate-500 text-[10px] uppercase tracking-[0.2em] bg-white/5">
                                        <th className="p-4 font-bold">Creator</th>
                                        <th className="p-4 font-bold">Integrations</th>
                                        <th className="p-4 font-bold">Credits</th>
                                        <th className="p-4 font-bold">Joined</th>
                                        <th className="p-4 font-bold text-center">Security</th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y divide-white/5">
                                    {filteredUsers.map((u) => (
                                        <tr key={u.id} className={`hover:bg-white/[0.02] transition-colors ${!u.is_active ? 'opacity-50' : ''}`}>
                                            <td className="p-4">
                                                <div className="flex items-center gap-3">
                                                    <div className={`w-10 h-10 rounded-full flex items-center justify-center font-bold border ${u.is_active ? 'bg-blue-500/10 text-blue-400 border-blue-500/20' : 'bg-slate-500/10 text-slate-500 border-slate-500/20'}`}>
                                                        {u.email.charAt(0).toUpperCase()}
                                                    </div>
                                                    <div>
                                                        <p className="text-sm font-bold text-white flex items-center gap-2">
                                                            {u.full_name || 'Anonymous'}
                                                            {!u.is_active && <span className="text-[8px] bg-red-500/20 text-red-400 px-1 rounded">DISABLED</span>}
                                                        </p>
                                                        <p className="text-[10px] text-slate-500">{u.email}</p>
                                                    </div>
                                                </div>
                                            </td>
                                            <td className="p-4">
                                                <div className="flex gap-2 text-white">
                                                    {u.integrations?.devto?.connected && <span className="w-6 h-6 bg-black rounded flex items-center justify-center text-[8px] font-black border border-white/10" title="Dev.to Connected">DEV</span>}
                                                    {u.integrations?.hashnode?.connected && <span className="w-6 h-6 bg-[#2942FF] rounded flex items-center justify-center border border-white/10" title="Hashnode Connected"><HashnodeIcon size="w-3 h-3" /></span>}
                                                    {u.integrations?.linkedin?.connected && <span className="w-6 h-6 bg-[#0077B5] rounded flex items-center justify-center border border-white/10" title="LinkedIn Connected"><Linkedin size="w-3 h-3" /></span>}
                                                    {!u.integrations?.devto?.connected && !u.integrations?.hashnode?.connected && !u.integrations?.linkedin?.connected && <span className="text-[10px] text-slate-600 font-bold uppercase tracking-widest">None</span>}
                                                </div>
                                            </td>
                                            <td className="p-4">
                                                <button 
                                                    onClick={() => handleUpdateCredits(u.id, u.credits_left)}
                                                    className="flex items-center gap-2 hover:bg-white/5 px-2 py-1 rounded-lg transition-all group"
                                                >
                                                    <span className="text-sm font-mono text-blue-400 font-bold">{u.credits_left}</span>
                                                    <Coins className="w-3 h-3 text-slate-600 group-hover:text-yellow-500" />
                                                </button>
                                            </td>
                                            <td className="p-4 text-xs text-slate-500 font-medium">
                                                {new Date(u.created_at + "Z").toLocaleDateString('en-IN')}
                                            </td>
                                            <td className="p-4 text-center">
                                                <button 
                                                    onClick={() => handleToggleStatus(u.id, u.email, u.is_active)}
                                                    className={`p-2 rounded-lg transition-all ${u.is_active ? 'text-slate-600 hover:text-red-400 hover:bg-red-500/10' : 'text-green-500 bg-green-500/10'}`}
                                                    title={u.is_active ? "Deactivate Account" : "Activate Account"}
                                                >
                                                    {u.is_active ? <UserX className="w-4 h-4" /> : <UserCheck className="w-4 h-4" />}
                                                </button>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    </>
                )}

                {activeTab === 'blogs' && (
                    <div className="overflow-x-auto">
                        <table className="w-full text-left border-collapse">
                            <thead>
                                <tr className="text-slate-500 text-[10px] uppercase tracking-[0.2em] bg-white/5">
                                    <th className="p-4 font-bold">Article Title</th>
                                    <th className="p-4 font-bold">Author</th>
                                    <th className="p-4 font-bold">Live Status</th>
                                    <th className="p-4 font-bold text-center">Status</th>
                                    <th className="p-4 font-bold text-right pr-8 whitespace-nowrap">Generated At (IST)</th>
                                    <th className="p-4 font-bold text-right pr-8">Actions</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-white/5">
                                {blogs.map((b) => (
                                    <tr key={b.id} className="hover:bg-white/[0.02] transition-colors">
                                        <td className="p-4 max-w-sm">
                                            <p className="text-sm font-bold text-white truncate">{b.title || b.topic}</p>
                                            <p className="text-[10px] text-slate-500 truncate italic">Topic: {b.topic}</p>
                                        </td>
                                        <td className="p-4">
                                            <p className="text-xs font-bold text-blue-400">{b.user_name}</p>
                                            <p className="text-[9px] text-slate-600 font-mono uppercase tracking-tight">{b.user_email}</p>
                                        </td>
                                        <td className="p-4">
                                            <div className="flex gap-2 text-white">
                                                {b.devto_url ? <a href={b.devto_url} target="_blank" className="w-6 h-6 bg-black rounded flex items-center justify-center text-[8px] font-black hover:bg-blue-600 transition-colors" title="View on Dev.to">DEV</a> : <span className="w-6 h-6 rounded border border-white/5 opacity-20"></span>}
                                                {b.hashnode_url ? <a href={b.hashnode_url} target="_blank" className="w-6 h-6 bg-[#2942FF] rounded flex items-center justify-center hover:bg-blue-600 transition-colors" title="View on Hashnode"><HashnodeIcon size="w-3 h-3" /></a> : <span className="w-6 h-6 rounded border border-white/5 opacity-20"></span>}
                                                {b.medium_url ? <a href={b.medium_url} target="_blank" className="w-6 h-6 bg-black rounded flex items-center justify-center hover:bg-blue-600 transition-colors" title="View on Medium"><MediumIcon size="w-3 h-3" /></a> : <span className="w-6 h-6 rounded border border-white/5 opacity-20"></span>}
                                                {b.linkedin_url ? <a href={b.linkedin_url} target="_blank" className="w-6 h-6 bg-[#0077B5] rounded flex items-center justify-center hover:bg-blue-600 transition-colors" title="View on LinkedIn"><Linkedin size="w-3 h-3" /></a> : <span className="w-6 h-6 rounded border border-white/5 opacity-20"></span>}
                                            </div>
                                        </td>
                                        <td className="p-4 text-center">
                                            <select 
                                                value={b.status} 
                                                onChange={(e) => handleUpdateBlogStatus(b.job_id, e.target.value)}
                                                className={`px-2 py-1 rounded-md text-[9px] font-black uppercase border bg-black/40 focus:outline-none focus:ring-1 focus:ring-blue-500/50 cursor-pointer transition-all ${
                                                    b.status === 'completed' ? 'text-green-400 border-green-500/20' :
                                                    b.status === 'failed' ? 'text-red-400 border-red-500/20' :
                                                    b.status === 'abandoned' ? 'text-slate-400 border-white/10' :
                                                    'text-blue-400 border-blue-500/20'
                                                }`}
                                            >
                                                {BLOG_STATUSES.map(status => (
                                                    <option key={status} value={status} className="bg-slate-900">{status}</option>
                                                ))}
                                            </select>
                                        </td>
                                        <td className="p-4 text-[10px] text-slate-500 font-mono text-right pr-8 whitespace-nowrap">
                                            {new Date(b.created_at + "Z").toLocaleString('en-IN', { 
                                                timeZone: 'Asia/Kolkata',
                                                dateStyle: 'medium', 
                                                timeStyle: 'short' 
                                            })}
                                        </td>
                                        <td className="p-4 text-right pr-8">
                                            <button 
                                                onClick={() => fetchBlogDetail(b.job_id)}
                                                className="p-2 text-slate-400 hover:text-white hover:bg-white/5 rounded-lg transition-all"
                                                title="View Full Content"
                                            >
                                                <Eye className="w-4 h-4" />
                                            </button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}

                {activeTab === 'transactions' && (
                    <div className="overflow-x-auto">
                        <table className="w-full text-left border-collapse">
                            <thead>
                                <tr className="text-slate-500 text-[10px] uppercase tracking-[0.2em] bg-white/5">
                                    <th className="p-4 font-bold">Creator</th>
                                    <th className="p-4 font-bold">Plan</th>
                                    <th className="p-4 font-bold text-center">Amount</th>
                                    <th className="p-4 font-bold text-center">Credits</th>
                                    <th className="p-4 font-bold">Reference (Order/Pay ID)</th>
                                    <th className="p-4 font-bold text-right pr-8 whitespace-nowrap">Time (IST)</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-white/5">
                                {transactions.map((t) => (
                                    <tr key={t.id} className="hover:bg-white/[0.02] transition-colors">
                                        <td className="p-4">
                                            <p className="text-sm font-bold text-white">{t.user_name}</p>
                                            <p className="text-[10px] text-slate-500">{t.user_email}</p>
                                        </td>
                                        <td className="p-4">
                                            <span className={`px-2 py-1 rounded-md text-[9px] font-black uppercase border ${
                                                t.plan === 'pro' ? 'bg-purple-500/10 text-purple-400 border-purple-500/20' :
                                                t.plan === 'basic' ? 'bg-blue-500/10 text-blue-400 border-blue-500/20' :
                                                'bg-slate-500/10 text-slate-400 border-slate-500/20'
                                            }`}>
                                                {t.plan}
                                            </span>
                                        </td>
                                        <td className="p-4 text-center">
                                            <p className="text-sm font-bold text-green-400">₹{t.amount / 100}</p>
                                        </td>
                                        <td className="p-4 text-center">
                                            <p className="text-sm font-black text-white">+{t.credits_added}</p>
                                        </td>
                                        <td className="p-4">
                                            <p className="text-[9px] text-slate-500 font-mono">ORD: {t.razorpay_order_id}</p>
                                            <p className="text-[9px] text-slate-500 font-mono">PAY: {t.razorpay_payment_id}</p>
                                        </td>
                                        <td className="p-4 text-[10px] text-slate-500 font-mono text-right pr-8 whitespace-nowrap">
                                            {new Date(t.created_at + "Z").toLocaleString('en-IN', { 
                                                timeZone: 'Asia/Kolkata',
                                                dateStyle: 'medium', 
                                                timeStyle: 'short' 
                                            })}
                                        </td>
                                    </tr>
                                ))}
                                {transactions.length === 0 && (
                                    <tr><td colSpan={6} className="p-20 text-center text-slate-500 italic">No revenue transactions recorded yet.</td></tr>
                                )}
                            </tbody>
                        </table>
                    </div>
                )}

                {activeTab === 'feedback' && (
                    <div className="p-6 space-y-6 max-w-4xl">
                        {feedback.length === 0 ? (
                            <div className="text-center py-20">
                                <MessageSquare className="w-12 h-12 text-slate-700 mx-auto mb-4" />
                                <p className="text-slate-500 italic">No support messages received yet.</p>
                            </div>
                        ) : (
                            feedback.map((f) => (
                                <div key={f.id} className="p-6 rounded-2xl bg-white/5 border border-white/10 flex flex-col gap-4 group hover:border-blue-500/30 transition-all">
                                    <div className="flex justify-between items-start">
                                        <div className="flex gap-4">
                                            <div className="p-3 bg-blue-500/10 rounded-xl text-blue-400 group-hover:bg-blue-500 group-hover:text-white transition-all">
                                                <Mail className="w-5 h-5" />
                                            </div>
                                            <div>
                                                <h4 className="font-bold text-white group-hover:text-blue-400 transition-colors">{f.subject}</h4>
                                                <p className="text-[10px] text-slate-500 font-bold uppercase tracking-widest mt-1">{f.name} • {f.email}</p>
                                            </div>
                                        </div>
                                        <p className="text-[10px] font-black text-slate-700 uppercase tracking-widest">{new Date(f.created_at + "Z").toLocaleDateString('en-IN')}</p>
                                    </div>
                                    <div className="bg-black/40 p-5 rounded-2xl text-sm text-slate-300 border border-white/5 leading-relaxed italic relative">
                                        "{f.message}"
                                    </div>
                                    <div className="flex justify-end">
                                        <a 
                                            href={`mailto:${f.email}?subject=Re: ${f.subject}`} 
                                            className="flex items-center gap-2 text-blue-400 text-[10px] font-black uppercase tracking-widest hover:text-white transition-colors"
                                        >
                                            Reply to Message <ChevronRight className="w-3 h-3" />
                                        </a>
                                    </div>
                                </div>
                            ))
                        )}
                    </div>
                )}

                {activeTab === 'analytics' && (
                    <div className="p-12">
                        <div className="flex items-center gap-3 mb-12">
                            <div className="p-3 bg-green-500/20 rounded-2xl text-green-400">
                                <TrendingUp className="w-6 h-6" />
                            </div>
                            <div>
                                <h3 className="text-2xl font-black text-white tracking-tighter">Growth Metrics</h3>
                                <p className="text-[10px] text-slate-500 font-bold uppercase tracking-widest mt-1">User acquisition over the last 7 days</p>
                            </div>
                        </div>
                        
                        <div className="flex items-end gap-4 h-80 border-b border-l border-white/10 px-8 pb-8 relative mt-12">
                            {/* Grid Lines */}
                            <div className="absolute inset-0 flex flex-col justify-between pointer-events-none opacity-5 px-8 pb-8">
                                {[1,2,3,4].map(i => <div key={i} className="w-full border-t border-white"></div>)}
                            </div>

                            {growthData.map((d, i) => {
                                const maxVal = Math.max(...growthData.map(x => x.users)) || 1;
                                const barHeight = (d.users / maxVal) * 100;
                                
                                return (
                                    <div key={i} className="flex-1 flex flex-col items-center gap-3 group z-10">
                                        <div className="text-[9px] font-black transition-all transform group-hover:-translate-y-1 text-center whitespace-nowrap mb-1">
                                            {d.daily_new > 0 ? (
                                                <span className="text-green-400 bg-green-500/10 px-1.5 py-0.5 rounded-full">+{d.daily_new}</span>
                                            ) : (
                                                <span className="text-slate-600">--</span>
                                            )}
                                            <div className="text-blue-400 mt-1 text-[10px]">Total: {d.users}</div>
                                        </div>
                                        <motion.div 
                                            initial={{ height: 0 }}
                                            animate={{ height: `${Math.max(barHeight, d.users > 0 ? 10 : 0)}%` }}
                                            className="w-full max-w-[50px] bg-gradient-to-t from-blue-600 via-blue-500 to-cyan-400 rounded-t-xl relative shadow-lg shadow-blue-500/20 group-hover:from-blue-500 group-hover:to-cyan-300 transition-colors"
                                        >
                                            <div className="absolute inset-0 bg-white/20 opacity-0 group-hover:opacity-100 transition-opacity rounded-t-xl"></div>
                                        </motion.div>
                                        <div className="text-[9px] text-slate-500 font-black tracking-widest rotate-[-45deg] origin-top-left mt-2">{d.date}</div>
                                    </div>
                                );
                            })}
                        </div>
                        <div className="mt-24 flex justify-center gap-8">
                            <div className="flex items-center gap-2">
                                <div className="w-3 h-3 rounded-full bg-blue-500"></div>
                                <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">Cumulative Growth</span>
                            </div>
                            <div className="flex items-center gap-2">
                                <div className="w-3 h-3 rounded-full bg-green-500/50 border border-green-500"></div>
                                <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">New Signups</span>
                            </div>
                        </div>
                    </div>
                )}
            </GlassCard>
        </motion.div>
      </AnimatePresence>

      {/* Blog Content Modal */}
      <AnimatePresence>
        {selectedBlog && (
            <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/80 backdrop-blur-md overflow-hidden">
                <motion.div 
                    initial={{ opacity: 0, scale: 0.9 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.9 }}
                    className="w-full max-w-5xl h-full max-h-[90vh] flex flex-col"
                >
                    <GlassCard className="relative flex flex-col p-0 border-blue-500/20 shadow-2xl h-full overflow-hidden">
                        <div className="p-6 border-b border-white/5 flex items-center justify-between bg-white/[0.02] flex-shrink-0">
                            <div>
                                <h3 className="text-xl font-bold text-white line-clamp-1">{selectedBlog.blog.title}</h3>
                                <p className="text-xs text-slate-500 mt-1 uppercase font-black tracking-widest">By {selectedBlog.blog.user_name} • {selectedBlog.blog.user_email}</p>
                            </div>
                            <button onClick={() => setSelectedBlog(null)} className="p-2 hover:bg-white/10 rounded-full transition-colors text-slate-400 hover:text-white">
                                <X className="w-6 h-6" />
                            </button>
                        </div>
                        <div className="flex-1 overflow-y-auto p-8 custom-scrollbar">
                            <div className="max-w-3xl mx-auto pb-12">
                                <MarkdownRenderer content={selectedBlog.content} />
                            </div>
                        </div>
                        <div className="p-4 border-t border-white/5 bg-white/[0.02] flex justify-end gap-4 flex-shrink-0 text-white">
                            {selectedBlog.blog.devto_url && <a href={selectedBlog.blog.devto_url} target="_blank" className="flex items-center gap-2 px-4 py-2 bg-black rounded-xl text-xs font-bold hover:bg-slate-900 border border-white/10">View on Dev.to <ExternalLink className="w-3 h-3" /></a>}
                            {selectedBlog.blog.hashnode_url && <a href={selectedBlog.blog.hashnode_url} target="_blank" className="flex items-center gap-2 px-4 py-2 bg-[#2942FF] rounded-xl text-xs font-bold hover:bg-blue-700 border border-white/10">View on Hashnode <HashnodeIcon size="w-3 h-3" /></a>}
                            {selectedBlog.blog.medium_url && <a href={selectedBlog.blog.medium_url} target="_blank" className="flex items-center gap-2 px-4 py-2 bg-black rounded-xl text-xs font-bold hover:bg-slate-900 border border-white/10">View on Medium <MediumIcon size="w-3 h-3" /></a>}
                            {selectedBlog.blog.linkedin_url && <a href={selectedBlog.blog.linkedin_url} target="_blank" className="flex items-center gap-2 px-4 py-2 bg-[#0077B5] rounded-xl text-xs font-bold hover:bg-blue-700 border border-white/10">View on LinkedIn <Linkedin size="w-3 h-3" /></a>}
                            <button onClick={() => setSelectedBlog(null)} className="px-6 py-2 bg-white/5 hover:bg-white/10 text-white text-xs font-bold rounded-xl border border-white/10 transition-all">Close Viewer</button>
                        </div>
                    </GlassCard>
                </motion.div>
            </div>
        )}
      </AnimatePresence>
    </div>
  );
}
