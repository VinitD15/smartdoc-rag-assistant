"use client";

import { useState, useEffect } from 'react';
import {
  MessageSquare, AlignLeft, GalleryThumbnails,
  BarChart2, Mic2, Image, PanelLeft, X, FileText
} from 'lucide-react';

import { UploadZone } from './shared';
import WorkspaceTool    from './tools/WorkspaceTool';
import SummaryTool      from './tools/SummaryTool';
import PPTTool          from './tools/PPTTool';
import AnalyticsTool    from './tools/AnalyticsTool';
import PodcastGenerator from './PodcastGenerator';
import ImageTool        from './ImageTool';

const API_BASE_URL = "http://127.0.0.1:8000";

const NAV = [
  { id: 'overview',  label: 'Chat',       icon: MessageSquare    },
  { id: 'summary',   label: 'Summary',    icon: AlignLeft        },
  { id: 'ppt',       label: 'Slides',     icon: GalleryThumbnails},
  { id: 'analytics', label: 'Analytics',  icon: BarChart2        },
  { id: 'podcast',   label: 'Podcast',    icon: Mic2             },
  { id: 'image',     label: 'Images',     icon: Image            },
];

const makeWelcome = (docName) => [{
  id:   'welcome-' + Math.random().toString(36).slice(2),
  role: 'ai',
  text: '**' + (docName || 'Document') + '** loaded!\n\n**What I can do:**\n- Answer questions from the document\n- Generate images and diagrams\n- Switch to **AI mode** (top-right) for general questions',
}];

export default function Dashboard() {
  const [currentFile, setCurrentFile] = useState(null);
  const [documentId,  setDocumentId]  = useState(null);
  const [fileName,    setFileName]    = useState('');
  const [sidebar,     setSidebar]     = useState(true);
  const [active,      setActive]      = useState('overview');
  const [uploading,   setUploading]   = useState(false);

  // ── Lifted chat state — persists across ALL tab switches ──────────────────
  const [ragMessages, setRagMessages] = useState([]);
  const [aiMessages,  setAiMessages]  = useState([]);

  // ── Lifted summary state — persists across tab switches ───────────────────
  // summaryCache: { [documentId]: { content, type, generatedAt } }
  // This prevents SummaryTool from re-generating every time you switch tabs.
  const [summaryCache, setSummaryCache] = useState({});

  // ── Lifted analytics cache — persists across tab switches ──────────────────
  // analyticsCache: { [documentId]: [{ id, query, data, timestamp }, ...] }
  // This shows analytics history when switching back to Analytics tab.
  const [analyticsCache, setAnalyticsCache] = useState({});

  // ── Lifted PPT cache — persists across tab switches ─────────────────────────
  // pptCache: { [documentId]: { pptData, isGenerating, activeTopic, error } }
  // This prevents PPT from being lost when switching away from Slides tab.
  const [pptCache, setPptCache] = useState({});

  // ── Lifted Podcast cache — persists across tab switches ─────────────────────
  // podcastCache: { [documentId]: { script, audioUrl, activeTopic, error } }
  // This prevents Podcast from being lost when switching away from Podcast tab.
  const [podcastCache, setPodcastCache] = useState({});
  // ── Lifted Image cache — persists across tab switches ──────────────────────────────
  // imageCache: { [documentId]: { prompt, style, result, history, error } }
  // This prevents generated images from being lost when switching away from Images tab.
  const [imageCache, setImageCache] = useState({});
  // ── Upload confirmation state for clearing old data ───────────────────────
  const [showUploadWarning, setShowUploadWarning] = useState(false);
  const [pendingFile, setPendingFile] = useState(null);

  /* Auto-collapse sidebar on small screens */
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 768px)');
    const handler = (e) => { if (e.matches) setSidebar(false); };
    if (mq.matches) setSidebar(false);
    mq.addEventListener('change', handler);
    return () => mq.removeEventListener('change', handler);
  }, []);

  useEffect(() => {
    (async () => {
      const id   = localStorage.getItem('documentId');
      const name = localStorage.getItem('fileName');
      const type = localStorage.getItem('fileType') || 'application/pdf';
      if (!id || !name) return;
      try {
        const s = await fetch(`${API_BASE_URL}/documents/${id}/status`);
        if (!s.ok) throw new Error();
        const r = await fetch(`${API_BASE_URL}/documents/${id}/download`);
        if (!r.ok) throw new Error();
        const blobFile = new File([await r.blob()], name, { type });
        setDocumentId(id); setFileName(name); setCurrentFile(blobFile);
        setRagMessages(prev => prev.length ? prev : makeWelcome(name));
        setAiMessages(prev  => prev.length ? prev : makeWelcome(name));
      } catch {
        ['documentId','fileName','fileType'].forEach(k => localStorage.removeItem(k));
      }
    })();
  }, []);

  const handleUpload = async (file) => {
    // If we already have a document, show warning dialog instead of immediately uploading
    if (documentId && fileName) {
      setPendingFile(file);
      setShowUploadWarning(true);
      return;
    }
    
    // No current document, proceed directly to upload
    await _performUpload(file);
  };

  const _performUpload = async (file) => {
    setUploading(true);
    const fd = new FormData(); fd.append('file', file);
    try {
      const res  = await fetch(`${API_BASE_URL}/upload`, { method: 'POST', body: fd });
      if (!res.ok) { const e = await res.json(); throw new Error(e.detail); }
      const data = await res.json();
      if (!data.document_id) throw new Error('No ID');
      setDocumentId(data.document_id); setCurrentFile(file); setFileName(file.name);
      localStorage.setItem('fileName', file.name);
      localStorage.setItem('fileType', file.type);
      localStorage.setItem('documentId', data.document_id);
      // Reset all state for the new document
      setRagMessages(makeWelcome(file.name));
      setAiMessages(makeWelcome(file.name));
      setSummaryCache({});  // Clear summary cache for new document
      setAnalyticsCache({}); // Clear analytics cache for new document
      setPptCache({});       // Clear PPT cache for new document
      setPodcastCache({});   // Clear Podcast cache for new document
      setImageCache({});     // Clear Image cache for new document
      setActive('overview');
      setShowUploadWarning(false);
      setPendingFile(null);
    } catch (e) { alert(`Upload failed: ${e.message}`); }
    finally { setUploading(false); }
  };

  const handleUploadConfirm = async (clearOld = true) => {
    setShowUploadWarning(false);
    if (clearOld) {
      // User confirmed new upload — clear old data
      setSummaryCache({});
      setAnalyticsCache({});
      setPptCache({});
      setPodcastCache({});
      setImageCache({});
      localStorage.clear();
    }
    if (pendingFile) {
      await _performUpload(pendingFile);
      setPendingFile(null);
    }
  };

  const reset = () => {
    setCurrentFile(null); setDocumentId(null);
    setFileName(''); setActive('overview');
    setRagMessages([]); setAiMessages([]);
    setSummaryCache({});
    setAnalyticsCache({});
    setPptCache({});
    setPodcastCache({});
    setImageCache({});
    setShowUploadWarning(false);
    setPendingFile(null);
    localStorage.clear();
  };

  // Helper to update analytics cache for the current document
  const addAnalyticsResult = (docId, query, data) => {
    const resultId = Date.now().toString();
    setAnalyticsCache(prev => ({
      ...prev,
      [docId]: [
        { id: resultId, query, data, timestamp: new Date().toISOString() },
        ...(prev[docId] || [])
      ].slice(0, 12)  // Keep last 12 results per document
    }));
  };

  // Helper to update summary cache for the current document
  const setSummaryForDoc = (docId, data) => {
    setSummaryCache(prev => ({ ...prev, [docId]: data }));
  };

  // Helper to update PPT cache for the current document
  const setPPTForDoc = (docId, data) => {
    setPptCache(prev => ({ ...prev, [docId]: data }));
  };

  // Helper to update Podcast cache for the current document
  const setPodcastForDoc = (docId, data) => {
    setPodcastCache(prev => ({ ...prev, [docId]: data }));
  };

  // Helper to update Image cache for the current document
  const setImagesForDoc = (docId, data) => {
    setImageCache(prev => ({ ...prev, [docId]: data }));
  };

  if (!documentId) return <UploadZone onUpload={handleUpload} isUploading={uploading} />;

  const currentSummary = summaryCache[documentId] || null;

  return (
    <>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600&display=swap');

        *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

        .app {
          display: flex;
          height: 100vh;
          width: 100%;
          font-family: 'Inter', sans-serif;
          background: #fff;
          overflow: hidden;
        }

        /* ─── SIDEBAR ─── */
        .sb {
          width: 210px;
          min-width: 210px;
          background: #111113;
          display: flex;
          flex-direction: column;
          transition: width .22s cubic-bezier(.4,0,.2,1),
                      min-width .22s cubic-bezier(.4,0,.2,1);
          overflow: hidden;
          flex-shrink: 0;
          z-index: 10;
        }

        .sb.slim { width: 50px; min-width: 50px; }

        @media (max-width: 480px) {
          .sb.slim { width: 0; min-width: 0; }
        }

        /* header */
        .sb-head {
          height: 46px;
          display: flex;
          align-items: center;
          padding: 0 13px;
          gap: 10px;
          border-bottom: 1px solid #1e1e20;
          flex-shrink: 0;
        }

        .sb-wordmark {
          display: flex;
          align-items: center;
          gap: 9px;
          flex: 1;
          min-width: 0;
          overflow: hidden;
        }

        .sb-dot {
          width: 7px; height: 7px;
          border-radius: 50%;
          background: #e5e5e5;
          flex-shrink: 0;
        }

        .sb-name {
          font-size: 12.5px;
          font-weight: 500;
          color: #e5e5e5;
          letter-spacing: -0.2px;
          white-space: nowrap;
          overflow: hidden;
          transition: opacity .15s;
        }
        .sb.slim .sb-name { opacity: 0; pointer-events: none; }

        /* nav */
        .sb-nav {
          flex: 1;
          padding: 6px;
          display: flex;
          flex-direction: column;
          gap: 1px;
          overflow-y: auto;
          overflow-x: hidden;
        }

        .sb-item {
          height: 33px;
          display: flex;
          align-items: center;
          gap: 9px;
          padding: 0 8px;
          border-radius: 6px;
          cursor: pointer;
          border: none;
          background: transparent;
          width: 100%;
          text-align: left;
          overflow: hidden;
          white-space: nowrap;
          transition: background .1s;
          flex-shrink: 0;
        }

        .sb.slim .sb-item { justify-content: center; padding: 0; }

        .sb-item:hover { background: #1e1e20; }
        .sb-item.on { background: #1e1e20; }
        .sb-item.on .sb-ico { color: #fff; }
        .sb-item.on .sb-lbl { color: #fff; }

        .sb-ico { color: #555; flex-shrink: 0; transition: color .1s; }
        .sb-item:hover .sb-ico { color: #aaa; }

        .sb-lbl {
          font-size: 12.5px;
          font-weight: 400;
          color: #777;
          letter-spacing: -0.1px;
          transition: opacity .15s, color .1s;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }
        .sb-item:hover .sb-lbl { color: #ccc; }
        .sb.slim .sb-lbl { opacity: 0; pointer-events: none; width: 0; }

        /* file card */
        .sb-foot {
          border-top: 1px solid #1e1e20;
          padding: 8px 6px;
          flex-shrink: 0;
        }

        .sb-file {
          display: flex;
          align-items: center;
          gap: 8px;
          padding: 7px 8px;
          border-radius: 6px;
          background: #1a1a1c;
          overflow: hidden;
          min-width: 0;
        }

        .sb-file-ico {
          width: 18px; height: 18px;
          border-radius: 4px;
          background: #2a2a2c;
          display: flex; align-items: center; justify-content: center;
          flex-shrink: 0;
        }

        .sb-file-name {
          font-size: 11px;
          color: #555;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
          flex: 1;
          min-width: 0;
          transition: opacity .15s;
        }
        .sb.slim .sb-file-name { opacity: 0; pointer-events: none; width: 0; flex: 0; }

        .sb-file-x {
          background: none;
          border: none;
          cursor: pointer;
          color: #444;
          display: flex;
          align-items: center;
          padding: 0;
          flex-shrink: 0;
          transition: color .1s, opacity .15s;
        }
        .sb-file-x:hover { color: #e5e5e5; }
        .sb.slim .sb-file-x { opacity: 0; pointer-events: none; }

        /* ─── MAIN ─── */
        .main {
          flex: 1;
          min-width: 0;
          display: flex;
          flex-direction: column;
          background: #fff;
          overflow: hidden;
          min-height: 0;
        }

        /* topbar */
        .bar {
          height: 46px;
          display: flex;
          align-items: center;
          padding: 0 16px;
          gap: 10px;
          border-bottom: 1px solid #f0f0f0;
          flex-shrink: 0;
        }

        .bar-toggle {
          width: 26px; height: 26px;
          border-radius: 5px;
          border: 1px solid #e8e8e8;
          background: transparent;
          cursor: pointer;
          color: #999;
          display: flex; align-items: center; justify-content: center;
          transition: background .1s, color .1s;
          flex-shrink: 0;
        }
        .bar-toggle:hover { background: #f5f5f5; color: #333; }

        .bar-sep { width: 1px; height: 14px; background: #eee; flex-shrink: 0; }

        .bar-label {
          font-size: 13px;
          font-weight: 500;
          color: #111;
          letter-spacing: -0.3px;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        /* content */
        .content {
          flex: 1;
          padding: 14px;
          display: flex;
          flex-direction: column;
          overflow: hidden;
          min-height: 0;
        }

        @media (max-width: 640px) {
          .content { padding: 10px; }
          .bar { padding: 0 12px; }
        }
      `}</style>

      <div className="app">

        {/* ── Sidebar ── */}
        <aside className={`sb${sidebar ? '' : ' slim'}`}>
          <div className="sb-head">
            <div className="sb-wordmark">
              <div className="sb-dot" />
              <span className="sb-name">Smart Document</span>
            </div>
          </div>

          <nav className="sb-nav">
            {NAV.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                className={`sb-item${active === id ? ' on' : ''}`}
                onClick={() => setActive(id)}
                title={label}
              >
                <Icon size={14} className="sb-ico" strokeWidth={1.8} />
                <span className="sb-lbl">{label}</span>
              </button>
            ))}
          </nav>

          <div className="sb-foot">
            <div className="sb-file">
              <div className="sb-file-ico">
                <FileText size={10} color="#666" />
              </div>
              <span className="sb-file-name" title={fileName}>{fileName}</span>
              <button className="sb-file-x" onClick={reset} title="Close">
                <X size={11} />
              </button>
            </div>
          </div>
        </aside>

        {/* ── Main ── */}
        <div className="main">
          <header className="bar">
            <button className="bar-toggle" onClick={() => setSidebar(s => !s)}>
              <PanelLeft size={13} />
            </button>
            <div className="bar-sep" />
            <span className="bar-label">
              {NAV.find(n => n.id === active)?.label}
            </span>
          </header>

          <main className="content">
            {/*
              IMPORTANT: All tools are rendered but hidden when not active.
              This keeps their state alive (no remount = no re-animation, no re-generation).
              Only WorkspaceTool uses this pattern since it has heavy lifted state.
              For tools that fetch data (SummaryTool, AnalyticsTool), we pass cached state.
            */}

            {/* Chat — always mounted to preserve message history */}
            <div style={{ display: active === 'overview' ? 'contents' : 'none' }}>
              <WorkspaceTool
                documentId={documentId}
                currentFile={currentFile}
                ragMessages={ragMessages}
                setRagMessages={setRagMessages}
                aiMessages={aiMessages}
                setAiMessages={setAiMessages}
              />
            </div>

            {/* Summary — always mounted, passes cached summary to prevent re-generation */}
            <div style={{ display: active === 'summary' ? 'contents' : 'none' }}>
              <SummaryTool
                documentId={documentId}
                fileName={fileName}
                cachedSummary={currentSummary}
                onSummaryReady={(data) => setSummaryForDoc(documentId, data)}
              />
            </div>

            {/* PPT — always mounted, passes cached PPT to prevent re-generation */}
            <div style={{ display: active === 'ppt' ? 'contents' : 'none' }}>
              <PPTTool
                documentId={documentId}
                fileName={fileName}
                cachedPPT={pptCache[documentId] || null}
                onPPTReady={(data) => setPPTForDoc(documentId, data)}
              />
            </div>

            {active === 'analytics' && (
              <AnalyticsTool  
                documentId={documentId}
                cachedResults={analyticsCache[documentId] || []}
                onResultAdded={(query, data) => addAnalyticsResult(documentId, query, data)}
              />
            )}

            {/* Podcast — always mounted, passes cached Podcast to prevent re-generation */}
            <div style={{ display: active === 'podcast' ? 'contents' : 'none' }}>
              <PodcastGenerator
                documentId={documentId}
                cachedPodcast={podcastCache[documentId] || null}
                onPodcastReady={(data) => setPodcastForDoc(documentId, data)}
              />
            </div>

            {active === 'image'     && (
              <div style={{ display: active === 'image' ? 'contents' : 'none' }}>
                <ImageTool
                  cachedImages={imageCache[documentId] || null}
                  onImagesReady={(data) => setImagesForDoc(documentId, data)}
                />
              </div>
            )}
          </main>
        </div>

        {/* ── Upload Warning Dialog ── */}
        {showUploadWarning && (
          <div style={{
            position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
            background: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center',
            justifyContent: 'center', zIndex: 1000,
          }}>
            <div style={{
              background: '#fff', borderRadius: 12, padding: '24px',
              maxWidth: 400, boxShadow: '0 20px 60px rgba(0,0,0,0.3)',
            }}>
              <h2 style={{ fontSize: 18, fontWeight: 600, margin: '0 0 12px', color: '#0f172a' }}>
                Upload new file?
              </h2>
              <p style={{ fontSize: 14, color: '#64748b', margin: '0 0 20px', lineHeight: 1.5 }}>
                Your current file's analytics and summaries will be cleared. This cannot be undone.
              </p>
              <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
                <button
                  onClick={() => {
                    setShowUploadWarning(false);
                    setPendingFile(null);
                  }}
                  style={{
                    padding: '8px 16px', borderRadius: 6, border: '1px solid #e2e8f0',
                    background: '#f8fafc', color: '#0f172a', cursor: 'pointer',
                    fontSize: 13, fontWeight: 500, transition: 'all 0.15s',
                  }}
                  onMouseEnter={(e) => e.target.style.background = '#f1f5f9'}
                  onMouseLeave={(e) => e.target.style.background = '#f8fafc'}
                >
                  Cancel
                </button>
                <button
                  onClick={() => handleUploadConfirm(true)}
                  style={{
                    padding: '8px 16px', borderRadius: 6, border: 'none',
                    background: '#1e293b', color: '#fff', cursor: 'pointer',
                    fontSize: 13, fontWeight: 500, transition: 'all 0.15s',
                  }}
                  onMouseEnter={(e) => e.target.style.background = '#334155'}
                  onMouseLeave={(e) => e.target.style.background = '#1e293b'}
                >
                  Upload & Clear
                </button>
              </div>
            </div>
          </div>
        )}

      </div>
    </>
  );
}