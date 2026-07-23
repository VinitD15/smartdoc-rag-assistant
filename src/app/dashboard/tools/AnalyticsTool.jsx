"use client";

import React, { useState, useRef, useEffect, useCallback } from 'react';
import {
  Sparkles, Loader2, AlertCircle, GitBranch, Network, Clock,
  GitCompare, List, BarChart3, Maximize2, Minimize2,
  History, X, ChevronRight, Search, Layout
} from 'lucide-react';
import { TimelineViz, ComparisonViz, ProcessViz, GraphViz } from '../visualizations';
import ChartWidget  from '../ChartWidget';
import FlowchartViz from '../FlowchartViz';
import MindMapViz   from '../MindMapViz';
import MindMapFlashcards from '../MindMapFlashcards';

const API_BASE_URL = "http://127.0.0.1:8000";

const QUICK_PROMPTS = [
  { q: "create a flowchart",  icon: GitBranch,  label: "Flowchart",   color: "#1e293b", bg: "#f8fafc", border: "#e2e8f0", desc: "Visual flow of the document's main process or logic" },
  { q: "create a mind map",   icon: Network,    label: "Mind Map",    color: "#1e293b", bg: "#f8fafc", border: "#e2e8f0", desc: "Branching map of key concepts and their relationships" },
  { q: "create a relationship graph", icon: Network, label: "Graph", color: "#1e293b", bg: "#f8fafc", border: "#e2e8f0", desc: "Entity and relationship network from the document" },
  { q: "create a timeline",   icon: Clock,      label: "Timeline",    color: "#1e293b", bg: "#f8fafc", border: "#e2e8f0", desc: "Chronological view of events or milestones" },
  { q: "compare approaches",  icon: GitCompare, label: "Comparison",  color: "#1e293b", bg: "#f8fafc", border: "#e2e8f0", desc: "Side-by-side breakdown of methods or options" },
  { q: "show process steps",  icon: List,       label: "Process",     color: "#1e293b", bg: "#f8fafc", border: "#e2e8f0", desc: "Step-by-step breakdown of a workflow or procedure" },
  { q: "extract metrics",     icon: BarChart3,  label: "Metrics",     color: "#1e293b", bg: "#f8fafc", border: "#e2e8f0", desc: "Charts and numbers extracted from the document" },
];

const VIZ_META = {
  flowchart:  { label: "Flowchart",  color: "#1e293b" },
  mindmap:    { label: "Mind Map",   color: "#1e293b" },
  graph:      { label: "Graph",      color: "#1e293b" },
  timeline:   { label: "Timeline",   color: "#1e293b" },
  comparison: { label: "Comparison", color: "#1e293b" },
  process:    { label: "Process",    color: "#1e293b" },
  metrics:    { label: "Metrics",    color: "#1e293b" },
};

const MAX_HISTORY = 8;

// FIX: stable monotonic ID — avoids duplicate Date.now() on rapid successive calls
let _uid = Date.now();
const nextId = () => String(++_uid);

// FIX: Class-based error boundary so a crashing viz can't take down the whole panel
class VizErrorBoundary extends React.Component {
  constructor(props) { super(props); this.state = { error: null }; }
  static getDerivedStateFromError(error) { return { error }; }
  componentDidCatch(err, info) { console.error("VizErrorBoundary caught:", err, info); }
  componentDidUpdate(prev) {
    // Reset when the query changes so a new result gets a fresh render
    if (prev.queryKey !== this.props.queryKey) this.setState({ error: null });
  }
  render() {
    if (this.state.error) {
      return (
        <div className="an-error">
          <AlertCircle size={32} color="#ef4444" />
          <p>Visualization failed to render.<br />
            <span style={{ fontSize: 11, color: '#94a3b8' }}>{this.state.error.message}</span>
          </p>
        </div>
      );
    }
    return this.props.children;
  }
}

export default function AnalyticsTool({ documentId, cachedResults = [], onResultAdded }) {
  const [query,         setQuery]        = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  // Initialize results with cached results
  const [results,      setResults]      = useState(() => 
    cachedResults.map(r => ({ id: r.id, query: r.query, data: r.data }))
  );
  const [activeTab,    setActiveTab]    = useState(() => 
    cachedResults.length > 0 ? cachedResults[0].id : null
  );
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [history,      setHistory]      = useState([]);   // [{id, text}]
  const [showHistory,  setShowHistory]  = useState(false);
  // New: Track flashcard view mode for mindmap visualizations
  const [mindmapViewMode, setMindmapViewMode] = useState("mindmap"); // "mindmap" or "flashcards"
  const inputRef   = useRef(null);
  const historyRef = useRef(null);

  useEffect(() => {
    const handler = (e) => {
      if (historyRef.current && !historyRef.current.contains(e.target)) setShowHistory(false);
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const generate = useCallback(async (customQuery) => {
    const q = ((customQuery || query) + "").trim();
    if (!q) { if (inputRef.current) inputRef.current.focus(); return; }
    if (!documentId) return alert("Upload a file first");
    setIsGenerating(true);
    try {
      const res = await fetch(`${API_BASE_URL}/analytics`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: q, document_id: documentId }),
      });
      if (!res.ok) throw new Error(`Server responded with ${res.status}`);
      const data = await res.json();
      console.log("RAW DATA:", JSON.stringify(data, null, 2));
      const id = nextId();
      // Add to local results
      setResults(prev => [{ id, query: q, data }, ...prev].slice(0, 6));
      setActiveTab(id);
      // Notify parent to cache this result
      if (onResultAdded) {
        onResultAdded(q, data);
      }
      // Update history
      setHistory(prev => {
        const deduped = prev.filter(h => h.text !== q);
        return [{ id: nextId(), text: q }, ...deduped].slice(0, MAX_HISTORY);
      });
      setQuery("");
    } catch (err) {
      const id = nextId();
      const errorData = { error: err?.message || "Failed to generate. Try a different query.", visualization_type: "error" };
      setResults(prev => [{
        id, query: q,
        data: errorData
      }, ...prev].slice(0, 6));
      setActiveTab(id);
      if (onResultAdded) {
        onResultAdded(q, errorData);
      }
    } finally {
      setIsGenerating(false);
    }
  }, [query, documentId, onResultAdded]);

  const closeTab = (id, e) => {
    e.stopPropagation();
    setResults(prev => {
      const updated = prev.filter(r => r.id !== id);
      if (activeTab === id) setActiveTab(updated[0] ? updated[0].id : null);
      return updated;
    });
  };

  // FIX: delete by stable item ID, not array index
  const deleteHistory = (e, itemId) => {
    e.stopPropagation();
    setHistory(prev => prev.filter(h => h.id !== itemId));
  };

  const activeResult = results.find(r => r.id === activeTab) || null;
  // FIX: optional chaining throughout — safe even if data has unexpected shape
  const vt   = activeResult?.data?.visualization_type ?? null;
  const meta = vt ? (VIZ_META[vt] || null) : null;

  const statParts = [];
  if (activeResult?.data) {
    if (activeResult.data?.nodes)    statParts.push(`${activeResult.data.nodes.length} nodes · ${(activeResult.data.edges || []).length} edges`);
    if (activeResult.data?.branches) statParts.push(`${activeResult.data.branches.length} branches`);
  }

  // FIX: wrapped in VizErrorBoundary — one crashing component can't crash the whole panel
  const renderViz = (data) => {
    if (!data) return null;
    // FIX: optional chaining — data?.error is safe even if data shape is unexpected
    if (data?.error) return (
      <div className="an-error">
        <AlertCircle size={32} color="#ef4444" />
        <p>{data.error}</p>
      </div>
    );
    
    // FIX: Handle undefined visualization_type with fallback
    let v = data.visualization_type;
    if (!v || v === undefined) {
      console.warn("⚠️ Missing visualization_type in data:", data);
      v = "dashboard"; // Fallback to dashboard if missing
    }
    
    let viz = null;
    
    // Special handling for mindmap: can show as mindmap or flashcards
    if (v === 'mindmap') {
      if (mindmapViewMode === 'flashcards') {
        viz = <MindMapFlashcards data={data} title={activeResult?.query || "Flashcards"} />;
      } else {
        viz = <MindMapViz data={data} />;
      }
    }
    else if (v === 'flowchart')                viz = <FlowchartViz  data={data} />;
    else if (v === 'graph')               viz = <GraphViz      data={data} />;
    else if (v === 'timeline')            viz = <TimelineViz   data={data} />;
    else if (v === 'comparison')          viz = <ComparisonViz data={data} />;
    else if (v === 'process')             viz = <ProcessViz    data={data} />;
    else if (v === 'metrics' && data.metrics) viz = <ChartWidget data={data.metrics} title="Document Metrics" insights={data.insights} />;
    else if (v === 'dashboard')           viz = <ChartWidget data={data.metrics || data} title={activeResult?.query || "Analytics"} insights={data.insights} />;
    else {
      console.error("❌ Unknown visualization type:", v, "Data:", data);
      return (
        <div className="an-error">
          <AlertCircle size={32} color="#ef4444" />
          <p>Unknown visualization type: {String(v)}<br/>
            <span style={{ fontSize: 11, color: '#94a3b8' }}>Data structure: {JSON.stringify(Object.keys(data)).slice(0, 50)}</span>
          </p>
        </div>
      );
    }

    return (
      <VizErrorBoundary queryKey={activeResult?.id}>
        {viz}
      </VizErrorBoundary>
    );
  };

  return (
    <>
      <style>{`
        .an-root { height:100%;min-height:0;display:flex;flex-direction:column;font-family:'Inter',system-ui,sans-serif;overflow:hidden; }
        .an-bar { display:flex;align-items:center;justify-content:space-between;padding:0 0 14px;flex-shrink:0;border-bottom:1px solid #f0f0f0;margin-bottom:14px; }
        .an-bar-left h2 { font-family:Georgia,serif;font-size:20px;font-weight:400;color:#0f172a;margin:0 0 2px; }
        .an-bar-left p  { font-size:12px;color:#94a3b8;margin:0; }
        .an-bar-right   { display:flex;align-items:center;gap:8px; }
        .an-btn { display:flex;align-items:center;gap:6px;padding:7px 14px;border-radius:7px;font-size:13px;font-weight:500;cursor:pointer;border:1px solid transparent;transition:background 0.15s,border-color 0.15s;white-space:nowrap; }
        .an-btn-primary { background:#1e293b;color:#fff;border-color:#1e293b; }
        .an-btn-primary:hover:not(:disabled) { background:#334155;border-color:#334155; }
        .an-btn-primary:disabled { opacity:0.5;cursor:not-allowed; }
        .an-btn-icon { display:flex;align-items:center;justify-content:center;width:32px;height:32px;border-radius:7px;cursor:pointer;border:1px solid #e2e8f0;background:#fff;color:#64748b;transition:background 0.15s,color 0.15s; }
        .an-btn-icon:hover { background:#f8fafc;color:#0f172a; }
        .an-search-row { display:flex;gap:8px;margin-bottom:10px;flex-shrink:0; }
        .an-input-wrap { flex:1;position:relative; }
        .an-input-icon { position:absolute;left:12px;top:50%;transform:translateY(-50%);color:#94a3b8;pointer-events:none; }
        .an-input { width:100%;padding:9px 14px 9px 36px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;font-size:13px;color:#0f172a;outline:none;transition:border-color 0.15s,box-shadow 0.15s;font-family:inherit;box-sizing:border-box; }
        .an-input:focus { border-color:#94a3b8;box-shadow:0 0 0 3px rgba(148,163,184,0.15);background:#fff; }
        .an-input::placeholder { color:#94a3b8; }
        .an-input:disabled { opacity:0.6; }
        .an-history-wrap { position:relative; }
        .an-history-dropdown { position:absolute;top:calc(100% + 6px);right:0;width:280px;background:#fff;border:1px solid #e2e8f0;border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,0.08);z-index:50;overflow:hidden; }
        .an-history-header { padding:10px 14px;font-size:11px;font-weight:600;letter-spacing:0.07em;text-transform:uppercase;color:#94a3b8;border-bottom:1px solid #f1f5f9; }
        .an-history-item { display:flex;align-items:center;gap:8px;padding:9px 14px;font-size:13px;color:#334155;cursor:pointer;transition:background 0.1s;border:none;background:none;width:100%;text-align:left; }
        .an-history-item:hover { background:#f8fafc; }
        .an-history-item-text { flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap; }
        .an-history-del { flex-shrink:0;color:#cbd5e1;background:none;border:none;cursor:pointer;display:flex;padding:2px;border-radius:4px;transition:color 0.1s;line-height:0; }
        .an-history-del:hover { color:#ef4444; }
        .an-history-empty { padding:20px 14px;font-size:13px;color:#94a3b8;text-align:center; }
        .an-chips { display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px;flex-shrink:0; }
        .an-chip { display:flex;align-items:center;gap:5px;padding:5px 11px;border-radius:6px;border:1px solid;font-size:12px;font-weight:500;cursor:pointer;transition:all 0.15s;background:none;position:relative; }
        .an-chip:hover { background:#f1f5f9 !important;border-color:#cbd5e1 !important; }
        .an-chip:hover .an-chip-tip { opacity:1;pointer-events:auto;transform:translateX(-50%) translateY(0); }
        .an-chip-tip { position:absolute;bottom:calc(100% + 8px);left:50%;transform:translateX(-50%) translateY(4px);background:#0f172a;color:#fff;font-size:11.5px;font-weight:400;line-height:1.4;padding:6px 10px;border-radius:6px;opacity:0;pointer-events:none;transition:opacity 0.15s,transform 0.15s;z-index:20;width:180px;text-align:center;white-space:normal; }
        .an-chip-tip::after { content:'';position:absolute;top:100%;left:50%;transform:translateX(-50%);border:5px solid transparent;border-top-color:#0f172a; }
        .an-body { flex:1;min-height:0;background:#fff;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;display:flex;flex-direction:column; }
        .an-tabs { display:flex;align-items:center;gap:2px;padding:8px 12px 0;border-bottom:1px solid #f1f5f9;background:#fafafa;overflow-x:auto;flex-shrink:0;scrollbar-width:none; }
        .an-tabs::-webkit-scrollbar { display:none; }
        .an-tab { display:flex;align-items:center;gap:6px;padding:6px 12px;border-radius:7px 7px 0 0;font-size:12.5px;font-weight:500;cursor:pointer;border:1px solid transparent;border-bottom:none;white-space:nowrap;max-width:160px;transition:background 0.1s,color 0.1s;background:none;color:#64748b;position:relative;top:1px; }
        .an-tab:hover { background:#f1f5f9;color:#334155; }
        .an-tab.active { background:#fff;color:#0f172a;font-weight:600;border-color:#e2e8f0;border-bottom-color:#fff; }
        .an-tab-label { overflow:hidden;text-overflow:ellipsis;flex:1; }
        .an-tab-close { display:flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:4px;cursor:pointer;color:#94a3b8;flex-shrink:0;line-height:0;transition:background 0.1s,color 0.1s; }
        .an-tab-close:hover { background:#fee2e2;color:#ef4444; }
        .an-content { flex:1;overflow-y:auto;min-height:0;scrollbar-width:thin;scrollbar-color:#e2e8f0 transparent; }
        .an-content::-webkit-scrollbar { width:4px; }
        .an-content::-webkit-scrollbar-thumb { background:#e2e8f0;border-radius:4px; }
        .an-result-header { display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid #f1f5f9;flex-shrink:0; }
        .an-result-left  { display:flex;align-items:center;gap:10px;min-width:0; }
        .an-result-right { display:flex;align-items:center;gap:10px;flex-shrink:0; }
        .an-result-badge { font-size:11px;font-weight:600;letter-spacing:0.06em;padding:2px 8px;border-radius:5px;border:1px solid;flex-shrink:0; }
        .an-result-title { font-size:14px;font-weight:600;color:#0f172a;margin:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap; }
        .an-result-stat  { font-size:12px;color:#94a3b8; }
        .an-viz { padding:20px;min-height:440px; }
        .an-skeleton-wrap { padding:20px; }
        .an-skeleton      { height:14px;border-radius:6px;background:#f1f5f9;margin-bottom:10px;animation:shimmer 1.5s ease-in-out infinite; }
        .an-skeleton-hero { height:48px;border-radius:8px;background:#f1f5f9;margin-bottom:16px;animation:shimmer 1.5s ease-in-out infinite; }
        .an-skeleton-viz  { height:400px;border-radius:10px;background:#f1f5f9;margin-top:16px;animation:shimmer 1.5s ease-in-out infinite; }
        @keyframes shimmer { 0%,100%{opacity:0.5} 50%{opacity:1} }
        @keyframes spin    { to{transform:rotate(360deg)} }
        .an-empty { min-height:400px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;padding:40px 24px;text-align:center; }
        .an-empty-icon { width:52px;height:52px;border:1px dashed #e2e8f0;border-radius:14px;display:flex;align-items:center;justify-content:center;margin-bottom:8px; }
        .an-empty h3 { font-size:15px;font-weight:600;color:#334155;margin:0; }
        .an-empty p  { font-size:13px;color:#94a3b8;margin:0 0 16px;max-width:320px;line-height:1.55; }
        .an-empty-grid { display:grid;grid-template-columns:repeat(3,1fr);gap:10px;width:100%;max-width:640px; }
        .an-empty-card { border:1px solid;border-radius:9px;padding:14px;text-align:left;cursor:pointer;background:#fff;transition:all 0.15s; }
        .an-empty-card:hover { border-color:#94a3b8 !important;box-shadow:0 4px 14px rgba(0,0,0,0.04);transform:translateY(-2px); }
        .an-empty-card-icon  { margin-bottom:8px;color:#64748b;transition:color 0.15s; }
        .an-empty-card:hover .an-empty-card-icon { color:#1e293b; }
        .an-empty-card-label { font-size:12.5px;font-weight:600;display:block;margin-bottom:3px;color:#1e293b; }
        .an-empty-card-desc  { font-size:11.5px;color:#94a3b8;line-height:1.4; }
        .an-insights { margin:0 20px 20px;padding:14px 16px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px; }
        .an-insights-label { font-size:11px;font-weight:600;letter-spacing:0.07em;text-transform:uppercase;color:#64748b;margin:0 0 6px; }
        .an-insights p { font-size:13px;color:#334155;margin:0;line-height:1.6; }
        .an-error { display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:60px 20px;text-align:center;min-height:300px; }
        .an-error p { font-size:13px;color:#ef4444;max-width:320px;line-height:1.5; }
        .an-footer { display:flex;align-items:center;justify-content:space-between;padding:10px 16px;border-top:1px solid #f1f5f9;background:#fafafa;flex-shrink:0; }
        .an-footer-stat  { font-size:11.5px;color:#94a3b8; }
        .an-footer-right { font-size:11px;color:#cbd5e1;letter-spacing:0.02em; }
        .an-fs-overlay { position:fixed;inset:0;z-index:99;background:rgba(15,23,42,0.5);backdrop-filter:blur(2px); }
        .an-fs-panel { position:fixed;inset:24px;z-index:100;background:#fff;border-radius:14px;box-shadow:0 24px 80px rgba(0,0,0,0.18);display:flex;flex-direction:column;overflow:hidden; }
        .an-fs-bar { display:flex;align-items:center;justify-content:space-between;padding:16px 20px;border-bottom:1px solid #f1f5f9;flex-shrink:0; }
        .an-fs-bar-left { display:flex;align-items:center;gap:10px; }
        .an-fs-title { font-size:15px;font-weight:600;color:#0f172a; }
        .an-fs-body { flex:1;overflow:auto;padding:24px; }
      `}</style>

      <div className="an-root">
        <div className="an-bar">
          <div className="an-bar-left">
            <h2>Smart Analytics</h2>
            <p>Flowcharts, mind maps, timelines &amp; more</p>
          </div>
          <div className="an-bar-right">
            <div className="an-history-wrap" ref={historyRef}>
              <button className="an-btn-icon" title="Recent queries" onClick={() => setShowHistory(v => !v)}>
                <History size={15} />
              </button>
              {showHistory && (
                <div className="an-history-dropdown">
                  <div className="an-history-header">Recent queries</div>
                  {history.length === 0 ? (
                    <div className="an-history-empty">No queries yet</div>
                  ) : history.map((h) => (
                    // FIX: key={h.id} — stable object ID, never index
                    <button key={h.id} className="an-history-item"
                      onClick={() => { setQuery(h.text); setShowHistory(false); if (inputRef.current) inputRef.current.focus(); }}>
                      <ChevronRight size={12} style={{ color: '#94a3b8', flexShrink: 0 }} />
                      <span className="an-history-item-text">{h.text}</span>
                      <span className="an-history-del" role="button" tabIndex={0}
                        onClick={(e) => deleteHistory(e, h.id)}
                        onKeyDown={(e) => { if (e.key === 'Enter') { e.stopPropagation(); deleteHistory(e, h.id); } }}>
                        <X size={12} />
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
            <button className="an-btn an-btn-primary" onClick={() => generate()} disabled={isGenerating}>
              {isGenerating
                ? <><Loader2 size={14} style={{ animation: 'spin 1s linear infinite' }} />Generating&hellip;</>
                : <><Sparkles size={14} />Generate</>}
            </button>
          </div>
        </div>

        <div className="an-search-row">
          <div className="an-input-wrap">
            <Search size={14} className="an-input-icon" />
            <input ref={inputRef} className="an-input" value={query}
              onChange={e => setQuery(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && generate()}
              placeholder="Describe what you want to visualize..."
              disabled={isGenerating} />
          </div>
        </div>

        <div className="an-chips">
          {QUICK_PROMPTS.map(({ q, icon: Icon, label, color, bg, border, desc }) => (
            <button key={label} className="an-chip"
              style={{ color, backgroundColor: bg, borderColor: border }}
              onClick={() => { setQuery(q); if (inputRef.current) inputRef.current.focus(); }}>
              <Icon size={12} />{label}
              <span className="an-chip-tip">{desc}</span>
            </button>
          ))}
        </div>

        <div className="an-body">
          {results.length > 0 && !isGenerating && (
            <div className="an-tabs">
              {results.map(r => {
                const m = r.data?.visualization_type ? VIZ_META[r.data.visualization_type] : null;
                const tabLabel = m ? m.label : (r.data?.visualization_type) || 'Result';
                return (
                  <button key={r.id}
                    className={`an-tab${r.id === activeTab ? ' active' : ''}`}
                    onClick={() => setActiveTab(r.id)}>
                    <span className="an-tab-label">{tabLabel}</span>
                    <span className="an-tab-close" role="button" tabIndex={0}
                      onClick={(e) => closeTab(r.id, e)}
                      onKeyDown={(e) => e.key === 'Enter' && closeTab(r.id, e)}>
                      <X size={10} />
                    </span>
                  </button>
                );
              })}
            </div>
          )}

          <div className="an-content">
            {isGenerating ? (
              <div className="an-skeleton-wrap">
                <div className="an-skeleton-hero" />
                {[90, 70, 80, 60, 75].map((w, i) => (
                  <div key={i} className="an-skeleton" style={{ width: `${w}%`, animationDelay: `${i * 70}ms` }} />
                ))}
                <div className="an-skeleton-viz" />
              </div>

            ) : activeResult ? (
              <>
                {/* FIX: optional chaining — safe even if data has unexpected shape */}
                {!activeResult.data?.error && meta && (
                  <div className="an-result-header">
                    <div className="an-result-left">
                      <span className="an-result-badge"
                        style={{ color: meta.color, backgroundColor: '#f1f5f9', borderColor: '#e2e8f0' }}>
                        {meta.label}
                      </span>
                      <span className="an-result-title">{activeResult.data?.title || activeResult.query}</span>
                    </div>
                    <div className="an-result-right">
                      {statParts.length > 0 && <span className="an-result-stat">{statParts.join(' · ')}</span>}
                      {activeResult.data?.visualization_type === "mindmap" && (
                        <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                          <button 
                            className="an-btn-icon" 
                            title="View as Mind Map"
                            onClick={() => setMindmapViewMode("mindmap")}
                            style={{ 
                              borderBottom: mindmapViewMode === "mindmap" ? "2px solid #1e293b" : "2px solid transparent",
                              color: mindmapViewMode === "mindmap" ? "#1e293b" : "#cbd5e1"
                            }}
                          >
                            <Network size={14} />
                          </button>
                          <button 
                            className="an-btn-icon" 
                            title="View as Flashcards"
                            onClick={() => setMindmapViewMode("flashcards")}
                            style={{ 
                              borderBottom: mindmapViewMode === "flashcards" ? "2px solid #1e293b" : "2px solid transparent",
                              color: mindmapViewMode === "flashcards" ? "#1e293b" : "#cbd5e1"
                            }}
                          >
                            <Layout size={14} />
                          </button>
                        </div>
                      )}
                      <button className="an-btn-icon" title="Expand visualization" onClick={() => setIsFullscreen(true)}>
                        <Maximize2 size={14} />
                      </button>
                    </div>
                  </div>
                )}
                <div className="an-viz">{renderViz(activeResult.data)}</div>
                {/* FIX: optional chaining */}
                {activeResult.data?.insights && !activeResult.data?.error && (
                  <div className="an-insights">
                    <p className="an-insights-label">Insights</p>
                    <p>{activeResult.data?.insights}</p>
                  </div>
                )}
              </>

            ) : (
              <div className="an-empty">
                <div className="an-empty-icon">
                  <Sparkles size={22} color="#cbd5e1" strokeWidth={1.5} />
                </div>
                <h3>What would you like to visualize?</h3>
                <p>Pick a template below or type your own query. Each generates an interactive visualization from your document.</p>
                <div className="an-empty-grid">
                  {QUICK_PROMPTS.map(({ q, icon: Icon, label, color, bg, border, desc }) => (
                    <button key={label} className="an-empty-card"
                      style={{ borderColor: border, backgroundColor: bg }}
                      onClick={() => { setQuery(q); if (inputRef.current) inputRef.current.focus(); }}>
                      <div className="an-empty-card-icon"><Icon size={18} /></div>
                      <span className="an-empty-card-label">{label}</span>
                      <span className="an-empty-card-desc">{desc}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          {activeResult && !isGenerating && !activeResult.data?.error && (
            <div className="an-footer">
              <span className="an-footer-stat">{meta ? meta.label : vt} visualization</span>
              <span className="an-footer-right">Powered by Ollama</span>
            </div>
          )}
        </div>
      </div>

      {isFullscreen && activeResult && (
        <>
          <div className="an-fs-overlay" onClick={() => setIsFullscreen(false)} />
          <div className="an-fs-panel">
            <div className="an-fs-bar">
              <div className="an-fs-bar-left">
                {meta && (
                  <span className="an-result-badge"
                    style={{ color: meta.color, backgroundColor: '#f1f5f9', borderColor: '#e2e8f0' }}>
                    {meta.label}
                  </span>
                )}
                <span className="an-fs-title">{activeResult.data?.title || activeResult.query}</span>
              </div>
              <button className="an-btn-icon" onClick={() => setIsFullscreen(false)}>
                <Minimize2 size={15} />
              </button>
            </div>
            <div className="an-fs-body">
              <VizErrorBoundary queryKey={activeResult.id}>
                {renderViz(activeResult.data)}
              </VizErrorBoundary>
            </div>
          </div>
        </>
      )}
    </>
  );
}