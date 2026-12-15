import { useState, useEffect, useRef } from "react";
import axios from "axios";
import JSZip from "jszip";
import {
    CheckCircle, AlertCircle, RefreshCw, Archive, Edit3, Save, Share2,
    Sparkles, Search as SearchIcon, Globe, X, Loader2, Rocket, ExternalLink,
    Copy, Check, FileText, Image as ImageIcon,
} from "lucide-react";
import { MarkdownRenderer } from "./MarkdownRenderer";
import { PlatformLogo } from "./ui/PlatformLogo";
import { useAuth, getApiUrl } from "../contexts/AuthContext";
import { useNavigate } from "react-router-dom";

interface JobStatus {
  job_id: string;
  status: "queued" | "processing" | "completed" | "failed";
  blog_title?: string;
  download_url?: string;
  images?: string[];
  plan?: any;
  evidence?: any[];
  error?: string;
  meta_description?: string;
  keywords?: string;
  tone?: string;
  thoughts?: string[];
  intermediate_content?: string;
  is_public?: boolean;
  share_url?: string | null;
}

const TONES = [
    "Professional", "Conversational", "Witty", "Technical", "Storytelling", "Academic"
];

function safe_slug(title: string): string {
  const s = title.trim().toLowerCase();
  const slug = s.replace(/[^a-z0-9 _-]+/g, "").replace(/\s+/g, "_").trim();
  return slug || "blog";
}

export function BlogGenerator({ initialJobId, onReset, onNavigateToProfile, onRequireAuth }: { initialJobId?: string | null, onReset?: () => void, onNavigateToProfile?: () => void, onRequireAuth?: () => boolean }) {
  const [topic, setTopic] = useState("");
  const [tone, setTone] = useState("Professional");
  const [jobId, setJobId] = useState<string | null>(initialJobId || null);
  const [status, setStatus] = useState<JobStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"preview" | "plan" | "evidence" | "images" | "seo" | "publish" | "linkedin">("preview");
  const [isBundling, setIsBundling] = useState(false);
  const [isStarting, setIsStarting] = useState(false);
  
  // Streaming & Thinking State
  const [thoughts, setThoughts] = useState<string[]>([]);
  const [isThinkingOpen, setIsThinkingOpen] = useState(true);
  const [streamingContent, setStreamingContent] = useState("");
  const thoughtsEndRef = useRef<HTMLDivElement>(null);

  // Editor State
  const [isEditing, setIsEditing] = useState(false);
  const [editedContent, setContent] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  // Publishing State
  const [isPublishing, setIsPublishing] = useState(false);
  const [isPublishingHN, setIsPublishingHN] = useState(false);
  const [publishUrl, setPublishUrl] = useState<string | null>(null);
  const [publishUrlHN, setPublishUrlHN] = useState<string | null>(null);
  const [copiedLink, setCopiedLink] = useState(false);
  const [copiedShare, setCopiedShare] = useState(false);
  const [publishMessage, setPublishMessage] = useState<{type: 'success' | 'error', text: string} | null>(null);
  type PublicationStatus = {
    id: number;
    platform: string;
    status: string;
    url?: string | null;
    attempts: number;
    max_attempts: number;
    last_error?: string | null;
    next_attempt_at?: string | null;
  };
  const [publicationStatuses, setPublicationStatuses] = useState<PublicationStatus[]>([]);

  // LinkedIn State
  const [linkedinTeaser, setLinkedinTeaser] = useState("");
  const [isGeneratingTeaser, setIsGeneratingTeaser] = useState(false);
  const [isPublishingLI, setIsPublishingLI] = useState(false);
  const [linkedinUrl, setLinkedinUrl] = useState<string | null>(null);
  const [isEditingTeaser, setIsEditingTeaser] = useState(false);

  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [recentJobs, setRecentJobs] = useState<any[]>([]);
  const apiUrl = getApiUrl();
  const streamAbortRef = useRef<AbortController | null>(null);
  const lastEventIdRef = useRef(0);

  // Scroll to bottom of thoughts
  useEffect(() => {
    thoughtsEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [thoughts]);

  // Initial load or resume from the event log.
  useEffect(() => {
    if (initialJobId) {
      setJobId(initialJobId);
      setStatus(null);
      setThoughts([]);
      setStreamingContent("");
      lastEventIdRef.current = 0;
      startEventStream(initialJobId);
    }
  }, [initialJobId]);

  useEffect(() => {
    let active = true;
    axios.get(`${apiUrl}/api/v1/history`)
      .then((res) => {
        if (active) setRecentJobs((res.data || []).filter((item: any) => item.status === 'completed').slice(0, 3));
      })
      .catch(() => {});
    return () => { active = false; };
  }, [apiUrl, jobId]);

  useEffect(() => {
    return () => streamAbortRef.current?.abort();
  }, []);

  useEffect(() => {
    if (activeTab === "publish" && jobId) {
        loadPublicationStatus();
    }
    if (activeTab === "linkedin" && !linkedinTeaser && jobId) {
        generateLinkedinTeaser();
    }
  }, [activeTab]);

  const handleCancel = async () => {
    if (!jobId) return;
    try {
        await axios.post(`${apiUrl}/api/v1/cancel/${jobId}`);
        streamAbortRef.current?.abort();
        reset();
        refreshUser();
        showPublishMessage('success', "Generation cancelled and credit refunded.");
    } catch (e) {
        showPublishMessage('error', "Failed to cancel generation.");
    }
  };

  const startGeneration = async () => {
    if (!topic.trim() || isStarting) return;
    if (onRequireAuth && !onRequireAuth()) return;
    setIsStarting(true);
    setError(null);
    setStatus(null);
    setThoughts([]);
    setStreamingContent("");
    
    try {
      const idempotencyKey = typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
      const res = await axios.post(
        `${apiUrl}/api/v1/generate`,
        { topic, tone },
        { headers: { 'Idempotency-Key': idempotencyKey } },
      );
      const newJobId = res.data.job_id;
      setJobId(newJobId);
      lastEventIdRef.current = 0;
      refreshUser();

      // Start the cursor-based event stream from the beginning.
      startEventStream(newJobId, res.data.stream_token);
      
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to start generation.");
    } finally {
      setIsStarting(false);
    }
  };

  const pushThought = (message: string) => {
    if (message) {
      setThoughts(prev => [...prev, message]);
    }
  };

  const parseSseChunk = (chunk: string) => {
    let event = "message";
    let data = "";
    let id = "";
    for (const line of chunk.split(/\r?\n/)) {
      if (!line || line.startsWith(":")) continue;
      const separator = line.indexOf(":");
      const field = separator >= 0 ? line.slice(0, separator) : line;
      let value = separator >= 0 ? line.slice(separator + 1) : "";
      if (value.startsWith(" ")) value = value.slice(1);
      if (field === "event") event = value;
      else if (field === "data") data += (data ? "\n" : "") + value;
      else if (field === "id") id = value;
    }
    let parsed: any = {};
    try {
      parsed = data ? JSON.parse(data) : {};
    } catch {
      parsed = { message: data };
    }
    return { event, data: parsed, id };
  };

  const applyJobEvent = (id: string, eventType: string, data: any): boolean => {
    switch (eventType) {
      case "job_started":
      case "stage_started":
        pushThought(String(data?.message || ""));
        return false;
      case "thought":
        pushThought(typeof data === "string" ? data : String(data?.message || ""));
        return false;
      case "plan_created":
        if (data?.plan) {
          setStatus(prev => prev ? ({
            ...prev,
            plan: data.plan,
            blog_title: data.plan.blog_title,
            tone: data.plan.tone,
          }) : { job_id: id, status: "processing", plan: data.plan });
        }
        return false;
      case "evidence_found":
        setStatus(prev => prev ? ({ ...prev, evidence: data?.evidence || [] }) : prev);
        return false;
      case "section_completed":
        pushThought(String(data?.message || "Section completed."));
        return false;
      case "image_planned":
        if (Array.isArray(data?.images)) {
          setStatus(prev => prev ? ({
            ...prev,
            images: data.images.map((spec: any) => `/api/v1/assets/${id}/${spec.filename}`),
          }) : prev);
        }
        return false;
      case "content_updated":
        if (typeof data?.content === "string") {
          setStreamingContent(data.content);
          setContent(data.content);
        }
        return false;
      case "seo_ready":
        setStatus(prev => prev ? ({
          ...prev,
          meta_description: data?.meta_description,
          keywords: data?.keywords,
        }) : prev);
        return false;
      case "job_completed":
        setStatus(prev => prev ? ({ ...prev, status: "completed" }) : { job_id: id, status: "completed" });
        // The terminal event only carries the status. Pull the full record once
        // so sharing, visibility, quality and publication state stay in sync.
        pollStatus(id);
        return true;
      case "job_failed":
        setError(String(data?.error || "Generation failed."));
        setStatus(prev => prev ? ({ ...prev, status: "failed", error: data?.error }) : { job_id: id, status: "failed", error: data?.error });
        return true;
      case "job_cancelled":
        setStatus(prev => prev ? ({ ...prev, status: "failed" }) : { job_id: id, status: "failed" });
        return true;
      case "end":
        pollStatus(id);
        return true;
      case "error":
        pollStatus(id);
        return false;
      case "ping":
      default:
        return false;
    }
  };

  const startEventStream = async (id: string, streamToken?: string, after = 0) => {
    streamAbortRef.current?.abort();
    const controller = new AbortController();
    streamAbortRef.current = controller;
    let cursor = after;
    let retryDelay = 1000;

    setStatus(prev => prev ? prev : { job_id: id, status: "processing" });

    while (!controller.signal.aborted) {
      try {
        const params = new URLSearchParams({ after: String(cursor) });
        if (streamToken) params.set("token", streamToken);
        const response = await fetch(`${apiUrl}/api/v1/jobs/${id}/stream?${params.toString()}`, {
          method: "GET",
          headers: {
            Accept: "text/event-stream",
            ...(cursor ? { "Last-Event-ID": String(cursor) } : {}),
          },
          credentials: "include",
          cache: "no-store",
          signal: controller.signal,
        });

        if (response.status === 401) {
          await axios.post(`${apiUrl}/api/v1/auth/refresh`).catch(() => {});
          throw new Error("stream-auth");
        }
        if (!response.ok || !response.body) {
          throw new Error(`stream-${response.status}`);
        }

        retryDelay = 1000;
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (!controller.signal.aborted) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });

          let boundary = buffer.indexOf("\n\n");
          while (boundary >= 0) {
            const chunk = buffer.slice(0, boundary);
            buffer = buffer.slice(boundary + 2);
            const parsed = parseSseChunk(chunk);
            if (parsed.id) {
              const seq = Number(parsed.id);
              if (Number.isFinite(seq)) {
                cursor = seq;
                lastEventIdRef.current = seq;
              }
            }
            if (parsed.event && parsed.event !== "message") {
              if (applyJobEvent(id, parsed.event, parsed.data)) {
                controller.abort();
                return;
              }
            }
            boundary = buffer.indexOf("\n\n");
          }
        }

        if (controller.signal.aborted) return;
        // A connection that ends without a terminal event is retried from the
        // last event id; polling covers the gap.
        pollStatus(id);
      } catch (e) {
        if (controller.signal.aborted) return;
        pollStatus(id);
      }

      await new Promise(resolve => setTimeout(resolve, retryDelay));
      retryDelay = Math.min(retryDelay * 2, 8000);
    }
  };

  const pollStatus = async (id: string) => {
    try {
        const res = await axios.get(`${apiUrl}/api/v1/status/${id}`);
        const currentStatus = res.data;
        
        // Sync thoughts from DB (Progress)
        if (currentStatus.thoughts && currentStatus.thoughts.length > 0) {
            setThoughts(currentStatus.thoughts);
        }
        
        // Sync intermediate content from DB (Real-time Draft)
        if (currentStatus.intermediate_content && !isEditing) {
            setStreamingContent(currentStatus.intermediate_content);
            setContent(currentStatus.intermediate_content);
        }

        setStatus(currentStatus);
        
        if (currentStatus.status === "completed") {
            streamAbortRef.current?.abort();
            fetchMarkdownContent(currentStatus.download_url);
            return;
        }

        if (currentStatus.status === "failed") {
            streamAbortRef.current?.abort();
            return;
        }

        // If still processing and we are in polling mode, check again in 3s
        if (currentStatus.status === "processing" || currentStatus.status === "queued") {
            setTimeout(() => pollStatus(id), 3000);
        }
    } catch (e) {}
  };

  const fetchMarkdownContent = async (url?: string) => {
    if (!url) return;
    try {
        const res = await axios.get(`${apiUrl}${url}`);
        setContent(res.data);
        setStreamingContent(res.data);
    } catch (e) { }
  };

  const showPublishMessage = (type: 'success' | 'error', text: string) => {
    setPublishMessage({ type, text });
    setTimeout(() => setPublishMessage(null), 4000);
  };

  const handleSaveEdit = async () => {
    if (!jobId) return;
    setIsSaving(true);
    try {
        await axios.patch(`${apiUrl}/api/v1/blogs/${jobId}`, { content: editedContent });
        setIsEditing(false);
        showPublishMessage('success', "Changes saved successfully!");
    } catch (e) {
        showPublishMessage('error', "Failed to save changes.");
    } finally {
        setIsSaving(false);
    }
  };

  const generateLinkedinTeaser = async () => {
    if (!jobId) return;
    setIsGeneratingTeaser(true);
    setIsEditingTeaser(false);
    try {
        const res = await axios.get(`${apiUrl}/api/v1/publish/linkedin/teaser/${jobId}`);
        setLinkedinTeaser(res.data.teaser);
    } catch (e) {
        showPublishMessage('error', "Failed to generate LinkedIn teaser.");
    } finally {
        setIsGeneratingTeaser(false);
    }
  };

  const handlePublishLinkedin = async () => {
    if (!jobId || !linkedinTeaser) return;
    setIsPublishingLI(true);
    try {
        const res = await axios.post(`${apiUrl}/api/v1/publish/linkedin/${jobId}`, { teaser_text: linkedinTeaser });
        setLinkedinUrl(res.data.url || null);
        setIsEditingTeaser(false);
        if (res.data.url) {
          showPublishMessage('success', "Posted to LinkedIn!");
        } else {
          showPublishMessage('success', "LinkedIn publish queued.");
          await loadPublicationStatus();
        }
    } catch (e: any) {
        showPublishMessage('error', e.response?.data?.detail || "LinkedIn Publish Failed");
    } finally {
        setIsPublishingLI(false);
    }
  };

  const loadPublicationStatus = async () => {
    if (!jobId) return;
    try {
      const res = await axios.get(`${apiUrl}/api/v1/publish/status/${jobId}`);
      setPublicationStatuses(res.data);
    } catch {
      // Status is an enhancement; publishing errors are shown separately.
    }
  };

  const handleRetryPublication = async (publicationId: number) => {
    try {
      await axios.post(`${apiUrl}/api/v1/publish/publications/${publicationId}/retry`);
      await loadPublicationStatus();
      showPublishMessage('success', "Publishing retry queued.");
    } catch (e: any) {
      showPublishMessage('error', e.response?.data?.detail || "Could not retry publishing.");
    }
  };

  const handlePublishDevTo = async () => {
    if (!jobId) return;
    setIsPublishing(true);
    setPublishUrl(null);
    try {
        const res = await axios.post(`${apiUrl}/api/v1/publish/devto/${jobId}`);
        setPublishUrl(res.data.url || null);
        if (res.data.url) {
          showPublishMessage('success', res.data.message);
        } else {
          showPublishMessage('success', "Publishing queued. Check status below.");
          await loadPublicationStatus();
        }
    } catch (e: any) {
        showPublishMessage('error', e.response?.data?.detail || "Failed to publish to Dev.to");
    } finally {
        setIsPublishing(false);
    }
  };

  const handlePublishHashnode = async () => {
    if (!jobId) return;
    setIsPublishingHN(true);
    setPublishUrlHN(null);
    try {
        const res = await axios.post(`${apiUrl}/api/v1/publish/hashnode/${jobId}`);
        setPublishUrlHN(res.data.url || null);
        if (res.data.url) {
          showPublishMessage('success', res.data.message);
        } else {
          showPublishMessage('success', "Publishing queued. Check status below.");
          await loadPublicationStatus();
        }
    } catch (e: any) {
        showPublishMessage('error', e.response?.data?.detail || "Failed to publish to Hashnode");
    } finally {
        setIsPublishingHN(false);
    }
  };

  const handleShare = async (urlToCopy?: string) => {
    if (!jobId) return;
    try {
      await axios.post(`${apiUrl}/api/v1/blogs/${jobId}/share`);
    } catch (e) {
      showPublishMessage('error', "Could not create a public share link.");
      return;
    }
    const shareUrl = urlToCopy || `${window.location.origin}/share/${jobId}`;
    navigator.clipboard.writeText(shareUrl);
    if (urlToCopy) {
        setCopiedLink(true);
        setTimeout(() => setCopiedLink(false), 2000);
    } else {
        setCopiedShare(true);
        setTimeout(() => setCopiedShare(false), 2000);
    }
  };

  const downloadBundle = async () => {
    if (!status?.download_url || !status?.images) return;
    setIsBundling(true);
    const zip = new JSZip();
    const slug = safe_slug(status.blog_title || "blog");
    try {
      zip.file(`${slug}.md`, editedContent);
      const imgFolder = zip.folder("images");
      if (imgFolder) {
        for (const imgUrl of status.images) {
          const filename = imgUrl.split("/").pop()?.split("?")[0] || "image.png";
          const imgRes = await axios.get(`${apiUrl}${imgUrl}`, { responseType: 'blob' });
          imgFolder.file(filename, imgRes.data);
        }
      }
      const content = await zip.generateAsync({ type: "blob" });
      const url = URL.createObjectURL(content);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${slug}_bundle.zip`;
      a.click();
    } catch (e) {
        showPublishMessage('error', "Failed to create ZIP bundle.");
    } finally {
      setIsBundling(false);
    }
  };

  const reset = () => {
    streamAbortRef.current?.abort();
    lastEventIdRef.current = 0;
    setTopic(""); setJobId(null); setStatus(null); setError(null); setIsEditing(false); setPublishUrl(null); setPublishUrlHN(null);
    setLinkedinTeaser(""); setLinkedinUrl(null); setIsEditingTeaser(false); setThoughts([]); setStreamingContent("");
    if (onReset) onReset();
  };

  const getPublicShareUrl = () => {
    return `${window.location.origin}/share/${jobId}`;
  };

  // --- RENDER LOGIC ---
  const firstName = user?.full_name?.split(' ')[0] || 'Creator';
  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  const today = new Intl.DateTimeFormat('en-US', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' }).format(new Date()).toUpperCase();
  const tabLabels: Record<string, string> = { preview: 'Preview', plan: 'Plan', evidence: 'Evidence', images: 'Images', seo: 'SEO', publish: 'Publish', linkedin: 'LinkedIn' };
  const tabs = ['preview', 'plan', 'evidence', 'images', 'seo', 'publish', 'linkedin'] as const;

  if (!jobId) {
    return (
      <div>
        <header className="studio-page-head">
          <div>
            <div className="mono studio-eyebrow">{today} / Studio overview</div>
            <h1 className="studio-title">{greeting},<br /><span className="dim">{firstName}.</span></h1>
          </div>
          <p><strong>{user?.credits_left ?? 0} credits</strong> available. Start with one idea; the production spine takes care of the rest.</p>
        </header>

        <div className="studio-grid">
          <div className="studio-stack">
            <section className="panel prompt-card">
              <div className="panel-head"><span className="mono">New article / Draft</span><span className="mono">Credit cost 01</span></div>
              <div className="panel-body">
                <h2 className="panel-title">What will you publish today?</h2>
                <p className="panel-copy">A topic, a tone, and the full editorial pipeline.</p>
                <div className="prompt-field">
                  <textarea value={topic} onChange={(event) => setTopic(event.target.value)} placeholder="e.g. Designing an idempotent publishing outbox for multi-platform content…" aria-label="Article topic" />
                  <div className="prompt-controls">
                    <div className="prompt-controls-left">
                      <select className="control-select" value={tone} onChange={(event) => setTone(event.target.value)} aria-label="Writing tone">
                        {TONES.map((option) => <option key={option} value={option}>{option}</option>)}
                      </select>
                      <span className="chip is-active"><Globe size={11} /> Deep research</span>
                      <span className="chip">SEO on</span>
                    </div>
                    <button className="btn btn-solid" type="button" onClick={startGeneration} disabled={!topic.trim() || isStarting}>
                      {isStarting ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} {isStarting ? 'Starting…' : 'Generate article'} <span className="orb">↗</span>
                    </button>
                  </div>
                </div>
                <div className="prompt-suggestions">
                  {['The economics of durable AI workflows', 'How to evaluate a content pipeline', 'Designing calm observability'].map((suggestion) => <button key={suggestion} type="button" onClick={() => setTopic(suggestion)}>{suggestion}</button>)}
                </div>
                {error && <div className="auth-error" style={{ marginTop: 14 }}><AlertCircle size={14} style={{ display: 'inline', marginRight: 6 }} />{error}</div>}
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginTop: 18, flexWrap: 'wrap' }}>
                  <span className="mono" style={{ color: 'var(--muted)', marginRight: 3 }}>Destinations</span>
                  {([['devto', 'Dev.to'], ['hashnode', 'Hashnode'], ['medium', 'Medium'], ['linkedin', 'LinkedIn']] as const).map(([key, name]) => <span className="chip" key={name}><PlatformLogo platform={key} size={11} /> {name}</span>)}
                </div>
              </div>
            </section>

            <section className="panel">
              <div className="panel-head"><span className="mono">Pipeline / ready</span><span className="mono">Durable jobs</span></div>
              <div className="pipeline">
                <div className="pipeline-step is-active"><span className="mono">01 / Ready</span><strong>Plan</strong></div>
                <div className="pipeline-step"><span className="mono">02 / Queue</span><strong>Research</strong></div>
                <div className="pipeline-step"><span className="mono">03 / Queue</span><strong>Write</strong></div>
                <div className="pipeline-step"><span className="mono">04 / Queue</span><strong>Edit</strong></div>
                <div className="pipeline-step"><span className="mono">05 / Queue</span><strong>Publish</strong></div>
              </div>
            </section>

            <section className="panel">
              <div className="panel-head"><span className="mono">Recent stories</span><span className="mono">Archive / {recentJobs.length.toString().padStart(2, '0')}</span></div>
              {recentJobs.length > 0 ? recentJobs.map((story, index) => (
                <button type="button" className="story-row" key={story.job_id} onClick={() => navigate(`/studio/jobs/${story.job_id}`)} style={{ width: '100%', textAlign: 'left' }}>
                  <span className="story-num">{String(index + 1).padStart(2, '0')}</span>
                  <div><h3>{story.blog_title}</h3><p>Completed · {story.created_at ? new Date(story.created_at + 'Z').toLocaleDateString('en-IN', { dateStyle: 'medium' }) : `ID ${story.job_id.slice(0, 8)}`}</p></div>
                  <span className="story-score">↗</span>
                </button>
              )) : <div className="empty-state" style={{ padding: '36px 20px' }}><FileText size={22} /><p>Your completed issues will appear here.</p></div>}
            </section>
          </div>

          <aside className="studio-stack">
            <section className="panel credit-card">
              <div className="mono">Ledger balance</div>
              <div className="credit-number">{user?.credits_left ?? 0}<small>credits available · 1 held for active job</small></div>
              <div className="credit-rule" />
              <div className="credit-row"><span>Available</span><span>Server-authoritative</span></div>
            </section>

            <section className="panel">
              <div className="panel-head"><span className="mono">Publishing outbox</span><span className="mono">Durable</span></div>
              <div className="queue-list">
                <div className="queue-row"><div><strong style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}><PlatformLogo platform="devto" size={12} />Dev.to</strong><span>{user?.integrations?.devto?.connected ? 'Connected' : 'Setup needed'}</span></div><span className="mono">{user?.integrations?.devto?.connected ? 'Direct' : '—'}</span></div>
                <div className="queue-row"><div><strong style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}><PlatformLogo platform="hashnode" size={12} />Hashnode</strong><span>{user?.integrations?.hashnode?.connected ? 'Connected' : 'Setup needed'}</span></div><span className="mono">{user?.integrations?.hashnode?.connected ? 'Direct' : '—'}</span></div>
                <div className="queue-row"><div><strong style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}><PlatformLogo platform="medium" size={12} />Medium</strong><span>Official import flow</span></div><span className="mono">Import</span></div>
                <div className="queue-row"><div><strong style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}><PlatformLogo platform="linkedin" size={12} />LinkedIn</strong><span>{user?.integrations?.linkedin?.connected ? 'Connected' : 'Setup needed'}</span></div><span className="mono">{user?.integrations?.linkedin?.connected ? 'Direct' : '—'}</span></div>
              </div>
              <div style={{ padding: '0 18px 16px' }}><button type="button" className="btn btn-sm btn-block" onClick={() => navigate('/studio/publishing')}>Open publishing hub <span className="orb">↗</span></button></div>
            </section>

            <section className="panel">
              <div className="panel-head"><span className="mono">System health</span><span className="mono">Ready</span></div>
              <div className="health-grid">
                <div className="health-cell"><div className="mono">API</div><strong style={{ fontSize: 16 }}>Ready</strong></div>
                <div className="health-cell"><div className="mono">Queue</div><strong style={{ fontSize: 16 }}>Durable</strong></div>
                <div className="health-cell"><div className="mono">Outbox</div><strong style={{ fontSize: 16 }}>Idempotent</strong></div>
                <div className="health-cell"><div className="mono">Trace</div><strong style={{ fontSize: 16 }}>End-to-end</strong></div>
              </div>
            </section>

            <button type="button" className="btn btn-block" onClick={onNavigateToProfile}>Manage integrations <span className="orb">↗</span></button>
          </aside>
        </div>
      </div>
    );
  }

  if (status?.status === 'queued' || status?.status === 'processing' || (jobId && !status)) {
    return (
      <div>
        <header className="studio-page-head">
          <div><div className="mono studio-eyebrow">Studio / Live pipeline</div><h1 className="studio-title">Writing<br /><span className="dim">in progress.</span></h1></div>
          <p>{topic || 'Your issue is moving through the pipeline.'} <br /><strong>Cancel is safe</strong> — the credit is refunded.</p>
        </header>
        <div className="stream-grid">
          <section className="thoughts-log">
            <div className="panel-head"><span className="mono">Agent reasoning</span><button type="button" className="mono" onClick={() => setIsThinkingOpen((open) => !open)}>{isThinkingOpen ? 'Hide' : 'Show'}</button></div>
            {isThinkingOpen && <div className="thoughts-body">{thoughts.length === 0 ? <span>Initializing agents…</span> : thoughts.map((thought, index) => <div className="thought" key={`${index}-${thought.slice(0, 16)}`}><span>[{String(index + 1).padStart(2, '0')}]</span><p>{thought}</p></div>)}<div ref={thoughtsEndRef} /></div>}
            <div style={{ padding: 16, borderTop: '1px solid var(--line)' }}><button type="button" className="btn btn-block btn-danger" onClick={handleCancel}><X size={13} /> Cancel generation</button></div>
          </section>
          <section className="panel stream-card">
            <div className="panel-head"><span className="mono">Live draft / {status?.blog_title || 'Streaming'}</span><span className="mono" style={{ color: 'var(--ivory)' }}><span className="status-pill processing"><i />{status?.status || 'processing'}</span></span></div>
            <div style={{ padding: 24 }}>
              {streamingContent ? <div className="prose-editorial"><MarkdownRenderer content={streamingContent} /></div> : <div className="empty-state" style={{ minHeight: 320 }}><div className="processing-orbit"><i /></div><p>Researching and drafting content…</p></div>}
            </div>
          </section>
        </div>
      </div>
    );
  }

  if (status?.status === 'failed') {
    return (
      <div>
        <header className="studio-page-head"><div><div className="mono studio-eyebrow">Studio / Interrupted</div><h1 className="studio-title">The workflow<br /><span className="dim">stalled.</span></h1></div><p>The issue did not complete. Your credit has been handled by the backend; you can safely start again.</p></header>
        <div className="panel" style={{ maxWidth: 680, padding: 34 }}>
          <div className="processing-orbit" style={{ marginBottom: 22 }}><i /></div>
          <h2 className="panel-title" style={{ marginTop: 0 }}>Nothing is silently lost.</h2>
          <p className="panel-copy">{status?.error || error || 'The generation failed to complete. The event log keeps the last durable state.'}</p>
          <div style={{ display: 'flex', gap: 10, marginTop: 24 }}><button type="button" className="btn btn-solid" onClick={reset}><RefreshCw size={13} /> Start a new issue</button><button type="button" className="btn" onClick={() => navigate('/studio/history')}>Open archive</button></div>
        </div>
      </div>
    );
  }

  return (
    <div>
      <header className="studio-page-head">
        <div>
          <div className="mono studio-eyebrow">Studio / Workspace</div>
          <h1 className="studio-title" style={{ maxWidth: 900 }}>{status?.blog_title || 'Your finished issue.'}</h1>
          <div className="orientation-note" style={{ marginTop: 14 }}><CheckCircle size={13} /> Completed · {status?.tone || tone} tone · {editedContent.split(/\s+/).filter(Boolean).length.toLocaleString()} words</div>
        </div>
        <div className="workspace-actions">
          <button type="button" className="btn btn-sm" onClick={reset}><RefreshCw size={12} /> New</button>
          <button type="button" className="btn btn-sm" onClick={() => handleShare()}>{copiedShare ? <Check size={12} /> : <Share2 size={12} />} {copiedShare ? 'Copied' : 'Share'}</button>
          <button type="button" className={`btn btn-sm ${isEditing ? 'btn-solid' : ''}`} onClick={() => setIsEditing((editing) => !editing)}>{isEditing ? <X size={12} /> : <Edit3 size={12} />} {isEditing ? 'Cancel edit' : 'Edit'}</button>
          <button type="button" className="btn btn-sm" onClick={downloadBundle} disabled={isBundling}>{isBundling ? <Loader2 size={12} className="animate-spin" /> : <Archive size={12} />} ZIP</button>
        </div>
      </header>

      <div className="workspace-bar">
        <div className="workspace-tabs" role="tablist" aria-label="Article workspace">
          {tabs.map((tab) => <button key={tab} type="button" role="tab" aria-selected={activeTab === tab} className={`workspace-tab ${activeTab === tab ? 'is-active' : ''}`} onClick={() => { setActiveTab(tab); setIsEditing(false); }}>{tabLabels[tab]}</button>)}
        </div>
        <span className="status-pill completed"><i />{status?.is_public ? 'Public share enabled' : 'Private issue'}</span>
      </div>

      {publishMessage && <div className={`toast ${publishMessage.type === 'error' ? 'error' : ''}`} style={{ position: 'relative', top: 'auto', left: 'auto', transform: 'none', marginBottom: 14, width: '100%', borderRadius: 14 }}>{publishMessage.type === 'success' ? <CheckCircle size={15} /> : <AlertCircle size={15} />}{publishMessage.text}</div>}

      <section className="workspace-card">
        <div className="workspace-card-head">
          <span className="mono">Workspace / {tabLabels[activeTab]}</span>
          <span className="mono">{isEditing ? 'Editing' : 'Read-only'} · {status?.status}</span>
        </div>
        <div className="workspace-card-body">
          {activeTab === 'preview' && (
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 20 }}>
                <span className="mono" style={{ color: 'var(--muted)' }}>{status?.tone || tone} / {status?.is_public ? 'Public' : 'Private'}</span>
                {isEditing && <button type="button" className="btn btn-solid btn-sm" onClick={handleSaveEdit} disabled={isSaving}>{isSaving ? <Loader2 size={12} className="animate-spin" /> : <Save size={12} />} Save changes</button>}
              </div>
              {isEditing ? <textarea className="editor-textarea" value={editedContent} onChange={(event) => setContent(event.target.value)} /> : <div className="prose-editorial"><MarkdownRenderer content={editedContent} /></div>}
            </div>
          )}

          {activeTab === 'plan' && (
            <div>
              <div className="mono" style={{ color: 'var(--muted)', marginBottom: 18 }}>Strategic architecture</div>
              <div style={{ display: 'grid', gap: 10 }}>
                {status?.plan?.tasks?.map((task: any) => (
                  <div className="integration-card" key={task.id} style={{ marginBottom: 0 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'flex-start' }}><h3 style={{ fontFamily: 'var(--display)', fontWeight: 500, fontSize: 22, letterSpacing: '-.03em' }}>#{task.id} {task.title}</h3><span className="status-pill"><i />{task.target_words} words</span></div>
                    <p className="helper-text" style={{ marginTop: 9 }}>{task.goal}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeTab === 'evidence' && (
            <div>
              <div className="mono" style={{ color: 'var(--muted)', marginBottom: 18 }}>Cited research / {status?.evidence?.length || 0} sources</div>
              {status?.evidence?.length ? <div className="evidence-list"><div className="evidence-head"><span>#</span><span>Source</span><span>Published</span><span>Status</span></div>{status.evidence.map((item: any, index: number) => <div className="evidence-row" key={`${item.url}-${index}`}><span className="ev-num">{String(index + 1).padStart(2, '0')}</span><div><a href={item.url} target="_blank" rel="noopener noreferrer"><strong>{item.title}</strong></a><span>{item.source || 'Web'}</span></div><span className="ev-use">{item.published_at || 'Archive'}</span><span className="ev-status">Linked</span></div>)}</div> : <div className="empty-state"><SearchIcon size={24} /><p>No research evidence was cited for this article.</p></div>}
            </div>
          )}

          {activeTab === 'images' && (
            <div><div className="mono" style={{ color: 'var(--muted)', marginBottom: 18 }}>Visual gallery</div>{status?.images?.length ? <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 14 }}>{status.images.map((image: string, index: number) => <figure key={`${image}-${index}`} style={{ margin: 0, border: '1px solid var(--line)', borderRadius: 16, overflow: 'hidden', background: 'var(--bg)' }}><img src={`${apiUrl}${image}?t=${Date.now()}`} alt={`Generated visual ${index + 1}`} style={{ width: '100%', aspectRatio: '16 / 10', objectFit: 'cover' }} /></figure>)}</div> : <div className="empty-state"><ImageIcon size={24} /><p>No images were generated for this issue.</p></div>}</div>
          )}

          {activeTab === 'seo' && (
            <div style={{ display: 'grid', gap: 22, maxWidth: 820 }}>
              <div><div className="mono" style={{ color: 'var(--muted)', marginBottom: 9 }}>Meta description</div><div className="seo-field" style={{ padding: 16 }}>{status?.meta_description || 'Generating…'}</div></div>
              <div><div className="mono" style={{ color: 'var(--muted)', marginBottom: 9 }}>Primary keywords</div><div className="seo-keywords">{status?.keywords?.split(',').map((keyword) => <span key={keyword}>{keyword.trim()}</span>)}</div></div>
            </div>
          )}

          {activeTab === 'publish' && (
            <div>
              <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', gap: 20, marginBottom: 22 }}><div><div className="mono" style={{ color: 'var(--muted)' }}>Publishing hub</div><h2 className="panel-title" style={{ marginTop: 8 }}>Send it into the world.</h2></div><button type="button" className="btn btn-sm" onClick={loadPublicationStatus}><RefreshCw size={12} /> Refresh status</button></div>
              {publicationStatuses.length > 0 && <div className="panel" style={{ marginBottom: 18 }}><div className="panel-head"><span className="mono">Publication status</span><span className="mono">{publicationStatuses.length}</span></div>{publicationStatuses.map((publication) => <div className="queue-row" key={publication.id}><div><strong>{publication.platform} · {publication.status}</strong><span>Attempt {publication.attempts}/{publication.max_attempts}{publication.last_error ? ` · ${publication.last_error}` : ''}</span></div><div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>{publication.url && <a href={publication.url} target="_blank" rel="noopener noreferrer" className="platform-link" style={{ margin: 0, padding: 0, border: 0 }}>Open <ExternalLink size={11} /></a>}{(publication.status === 'dead_letter' || publication.status === 'retrying') && <button type="button" className="mono" onClick={() => handleRetryPublication(publication.id)}>Retry</button>}</div></div>)}</div>}
              <div className="publishing-grid">
                <article className="publishing-card"><div className="publishing-card-top"><span className="publishing-mark"><PlatformLogo platform="devto" size={18} /></span><span className={`status-pill ${user?.integrations?.devto?.connected ? 'completed' : ''}`}><i />{user?.integrations?.devto?.connected ? 'Connected' : 'Key missing'}</span></div><h3>Dev.to</h3><p>Native formatting built for developer readers.</p>{user?.integrations?.devto?.connected ? <><button type="button" className="btn btn-solid btn-block" style={{ marginTop: 18 }} onClick={handlePublishDevTo} disabled={isPublishing}>{isPublishing ? <Loader2 size={13} className="animate-spin" /> : <Rocket size={13} />} {publishUrl ? 'Re-publish' : 'Publish live'}</button>{publishUrl && <a href={publishUrl} target="_blank" rel="noopener noreferrer" className="helper-text" style={{ display: 'block', textAlign: 'center', marginTop: 10 }}>View post ↗</a>}</> : <button type="button" className="btn btn-block" style={{ marginTop: 18 }} onClick={onNavigateToProfile}>Add Dev.to key</button>}</article>
                <article className="publishing-card"><div className="publishing-card-top"><span className="publishing-mark"><PlatformLogo platform="hashnode" size={18} /></span><span className={`status-pill ${user?.integrations?.hashnode?.connected ? 'completed' : ''}`}><i />{user?.integrations?.hashnode?.connected ? 'Connected' : 'Setup missing'}</span></div><h3>Hashnode</h3><p>Developer publication with your own domain.</p>{user?.integrations?.hashnode?.connected ? <><button type="button" className="btn btn-solid btn-block" style={{ marginTop: 18 }} onClick={handlePublishHashnode} disabled={isPublishingHN}>{isPublishingHN ? <Loader2 size={13} className="animate-spin" /> : <Rocket size={13} />} Publish live</button>{publishUrlHN && <a href={publishUrlHN} target="_blank" rel="noopener noreferrer" className="helper-text" style={{ display: 'block', textAlign: 'center', marginTop: 10 }}>View post ↗</a>}</> : <button type="button" className="btn btn-block" style={{ marginTop: 18 }} onClick={onNavigateToProfile}>Set up Hashnode</button>}</article>
                <article className="publishing-card"><div className="publishing-card-top"><span className="publishing-mark"><PlatformLogo platform="medium" size={18} /></span><span className="status-pill"><i />Import flow</span></div><h3>Medium</h3><p>Medium restricts new API integrations. Use the official import flow with your public share URL.</p><div style={{ display: 'flex', gap: 8, marginTop: 16 }}><button type="button" className="btn btn-sm" onClick={() => handleShare(getPublicShareUrl())}>{copiedLink ? <Check size={12} /> : <Copy size={12} />} {copiedLink ? 'Copied' : 'Copy URL'}</button><a href="https://medium.com/p/import" target="_blank" rel="noopener noreferrer" className="btn btn-sm">Open importer <ExternalLink size={12} /></a></div></article>
                <article className="publishing-card"><div className="publishing-card-top"><span className="publishing-mark"><PlatformLogo platform="linkedin" size={18} /></span><span className={`status-pill ${user?.integrations?.linkedin?.connected ? 'completed' : ''}`}><i />{user?.integrations?.linkedin?.connected ? 'Connected' : 'Setup missing'}</span></div><h3>LinkedIn</h3><p>Publish a high-signal teaser, then send readers to the full article.</p><button type="button" className="btn btn-block" style={{ marginTop: 18 }} onClick={() => setActiveTab('linkedin')} disabled={!user?.integrations?.linkedin?.connected}>{user?.integrations?.linkedin?.connected ? 'Open LinkedIn teaser' : 'Connect LinkedIn'}</button></article>
              </div>
            </div>
          )}

          {activeTab === 'linkedin' && (
            <div style={{ maxWidth: 760 }}>
              <div className="mono" style={{ color: 'var(--muted)' }}>LinkedIn / Social teaser</div>
              <h2 className="panel-title">A high-signal teaser.</h2>
              <p className="panel-copy">Drive professional traffic to the full article. Regenerate the copy, edit it, or post when it reads right.</p>
              <div className="field" style={{ marginTop: 22 }}>
                <label>Teaser</label>
                {isEditingTeaser ? <textarea className="textarea" rows={7} value={linkedinTeaser} onChange={(event) => setLinkedinTeaser(event.target.value)} /> : <div className="seo-field" style={{ minHeight: 160, lineHeight: 1.7, whiteSpace: 'pre-wrap' }}>{isGeneratingTeaser ? 'Generating your teaser…' : linkedinTeaser || 'Generate a teaser to begin.'}</div>}
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 16 }}>
                <button type="button" className="btn" onClick={() => setIsEditingTeaser((editing) => !editing)}><Edit3 size={12} />{isEditingTeaser ? 'Done editing' : 'Edit teaser'}</button>
                <button type="button" className="btn" onClick={generateLinkedinTeaser} disabled={isGeneratingTeaser || isPublishingLI}>{isGeneratingTeaser ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />} Regenerate</button>
                {user?.integrations?.linkedin?.connected ? <button type="button" className="btn btn-solid" onClick={handlePublishLinkedin} disabled={isPublishingLI || isGeneratingTeaser || !linkedinTeaser}>{isPublishingLI ? <Loader2 size={12} className="animate-spin" /> : <Rocket size={12} />}{linkedinUrl ? 'Update post' : 'Post to LinkedIn'}</button> : <button type="button" className="btn" onClick={onNavigateToProfile}>Connect LinkedIn</button>}
              </div>
              {linkedinUrl && <a href={linkedinUrl} target="_blank" rel="noopener noreferrer" className="helper-text" style={{ display: 'inline-flex', gap: 6, marginTop: 16 }}>View post on LinkedIn <ExternalLink size={12} /></a>}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
