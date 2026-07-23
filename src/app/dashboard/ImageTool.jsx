"use client";

import { useState } from 'react';
import { Image, Loader2, Download, RefreshCw, Sparkles, Shuffle, ChevronRight, X } from 'lucide-react';

const API_BASE_URL = "http://localhost:8000";

const STYLES = [
  { id: 'realistic',   label: 'Realistic',  icon: '📷', desc: 'True to life'   },
  { id: 'anime',       label: 'Anime',       icon: '✨', desc: 'Japanese style' },
  { id: 'digital-art', label: 'Digital Art', icon: '🎨', desc: 'Vibrant & bold' },
  { id: 'cinematic',   label: 'Cinematic',   icon: '🎬', desc: 'Film-like'      },
];

const EXAMPLE_PROMPTS = [
  "A cozy coffee shop on a rainy evening, warm lights glowing through the window",
  "A lone astronaut standing on Mars, watching a double sunset",
  "An ancient library with floating books and soft magical light",
  "A futuristic Tokyo street at night, neon signs reflected in puddles",
  "A dragon curled around a lighthouse during a storm",
  "Underwater city with bioluminescent coral and swimming people",
];

export default function ImageGenerator({ cachedImages, onImagesReady }) {
  const [prompt,       setPrompt]       = useState(cachedImages?.prompt || "");
  const [style,        setStyle]        = useState(cachedImages?.style || "realistic");
  const [isGenerating, setIsGenerating] = useState(cachedImages?.isGenerating || false);
  const [result,       setResult]       = useState(cachedImages?.result || null);
  const [error,        setError]        = useState(cachedImages?.error || null);
  const [history,      setHistory]      = useState(cachedImages?.history || []);

  const updateCache = (data) => {
    if (onImagesReady) {
      onImagesReady({
        prompt: data.prompt,
        style: data.style,
        isGenerating: data.isGenerating,
        result: data.result,
        error: data.error,
        history: data.history,
      });
    }
  };

  const generate = async (overridePrompt) => {
    const p = (overridePrompt || prompt).trim();
    if (!p) return;
    if (overridePrompt) setPrompt(overridePrompt);
    setIsGenerating(true);
    setError(null);
    setResult(null);
    updateCache({ prompt: p, style, isGenerating: true, result: null, error: null, history });
    try {
      const res  = await fetch(`${API_BASE_URL}/generate_image`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: p, style }),
      });
      const data = await res.json();
      if (data.success) {
        const newHistory = [{ ...data, prompt: p, style }, ...history].slice(0, 4);
        setResult(data);
        setHistory(newHistory);
        updateCache({ prompt: p, style, isGenerating: false, result: data, error: null, history: newHistory });
      } else {
        const errMsg = data.error || "Generation failed";
        setError(errMsg);
        updateCache({ prompt: p, style, isGenerating: false, result, error: errMsg, history });
      }
    } catch (err) {
      const errMsg = "Failed to connect to server";
      setError(errMsg);
      updateCache({ prompt: p, style, isGenerating: false, result, error: errMsg, history });
    } finally {
      setIsGenerating(false);
    }
  };

  const surprise = () => {
    const p = EXAMPLE_PROMPTS[Math.floor(Math.random() * EXAMPLE_PROMPTS.length)];
    setPrompt(p);
  };

  const hasResult = !isGenerating && result?.url;
  const charLimit = 400;

  return (
    <>
      <style>{`
        @keyframes spin    { to { transform: rotate(360deg); } }
        @keyframes fadeIn  { from { opacity:0; transform:scale(0.98); } to { opacity:1; transform:scale(1); } }
        @keyframes pulse   { 0%,100%{opacity:.4} 50%{opacity:1} }

        .ig-root { height:100%; overflow-y:auto; padding:24px; font-family:'Inter',system-ui,sans-serif; }
        .ig-inner { max-width:900px; margin:0 auto; display:flex; flex-direction:column; gap:20px; }

        /* ── Top bar ── */
        .ig-bar { display:flex; align-items:center; justify-content:space-between; padding-bottom:14px; border-bottom:1px solid #f0f0f0; }
        .ig-bar-left h2 { font-family:Georgia,serif; font-size:20px; font-weight:400; color:#0f172a; margin:0 0 2px; }
        .ig-bar-left p  { font-size:12px; color:#94a3b8; margin:0; }
        .ig-bar-right   { display:flex; align-items:center; gap:8px; }

        /* ── Buttons ── */
        .ig-btn {
          display:flex; align-items:center; gap:6px; padding:7px 14px; border-radius:7px;
          font-size:13px; font-weight:500; cursor:pointer; border:1px solid transparent;
          transition:all 0.15s; white-space:nowrap; text-decoration:none; font-family:inherit;
        }
        .ig-btn-primary { background:#1e293b; color:#fff; border-color:#1e293b; }
        .ig-btn-primary:hover:not(:disabled) { background:#334155; }
        .ig-btn-primary:disabled { opacity:.5; cursor:not-allowed; }
        .ig-btn-ghost { background:#fff; color:#475569; border-color:#e2e8f0; }
        .ig-btn-ghost:hover { background:#f8fafc; border-color:#cbd5e1; color:#0f172a; }
        .ig-btn-subtle { background:#f8fafc; color:#64748b; border-color:#e2e8f0; }
        .ig-btn-subtle:hover { background:#f1f5f9; color:#0f172a; }

        /* ── Cards ── */
        .ig-card { background:#fff; border:1px solid #e2e8f0; border-radius:10px; overflow:hidden; }
        .ig-card-header { display:flex; align-items:center; justify-content:space-between; padding:14px 20px; border-bottom:1px solid #f1f5f9; background:#fafafa; }
        .ig-card-header h3 { font-size:14px; font-weight:600; color:#0f172a; margin:0; }

        /* ── Main grid ── */
        .ig-grid { display:grid; grid-template-columns:1fr 1fr; gap:20px; }
        @media(max-width:680px) { .ig-grid { grid-template-columns:1fr; } }

        /* ── Prompt area ── */
        .prompt-wrap { position:relative; }
        .ig-textarea {
          width:100%; height:120px; box-sizing:border-box; padding:12px 14px;
          border:1px solid #e2e8f0; border-radius:8px; font-size:13.5px;
          color:#0f172a; font-family:inherit; resize:none; outline:none;
          transition:border-color 0.15s; background:#fff; line-height:1.6;
        }
        .ig-textarea:focus { border-color:#94a3b8; }
        .ig-textarea::placeholder { color:#cbd5e1; }
        .char-count {
          position:absolute; bottom:10px; right:12px;
          font-size:10px; color:#cbd5e1; pointer-events:none;
          transition:color 0.15s;
        }
        .char-count.warn { color:#f59e0b; }
        .char-count.over { color:#ef4444; }

        /* ── Label ── */
        .ig-label { display:block; font-size:11px; font-weight:600; color:#64748b; text-transform:uppercase; letter-spacing:.07em; margin-bottom:8px; }

        /* ── Style options ── */
        .ig-style-grid { display:grid; grid-template-columns:repeat(4,1fr); gap:8px; }
        .ig-option {
          padding:10px 8px; border-radius:8px; border:1px solid #e2e8f0;
          background:#fff; cursor:pointer; text-align:left; transition:all 0.15s;
        }
        .ig-option:hover { border-color:#cbd5e1; background:#f8fafc; }
        .ig-option.selected { border-color:#1e293b; background:#f8fafc; }
        .ig-option-icon  { font-size:16px; margin-bottom:3px; }
        .ig-option-label { font-size:12px; font-weight:600; color:#0f172a; }
        .ig-option-desc  { font-size:10px; color:#94a3b8; margin-top:1px; }

        /* ── Example prompts ── */
        .examples-list { display:flex; flex-direction:column; gap:6px; }
        .example-chip {
          display:flex; align-items:center; justify-content:space-between;
          padding:9px 12px; border-radius:8px; border:1px solid #f1f5f9;
          background:#fafafa; cursor:pointer; transition:all 0.15s; text-align:left;
          gap:8px;
        }
        .example-chip:hover { border-color:#e2e8f0; background:#f1f5f9; }
        .example-chip span { font-size:12px; color:#475569; line-height:1.4; flex:1; }
        .example-chip svg  { flex-shrink:0; color:#cbd5e1; }
        .example-chip:hover svg { color:#94a3b8; }

        /* ── Image panel ── */
        .ig-panel {
          border:1px solid #e2e8f0; border-radius:10px; overflow:hidden;
          background:#fafafa; position:relative; min-height:320px;
          display:flex; align-items:center; justify-content:center;
        }
        .ig-panel img { width:100%; height:100%; object-fit:cover; animation:fadeIn 0.4s ease; }

        .ig-overlay {
          position:absolute; inset:0; background:rgba(0,0,0,0.4);
          display:flex; align-items:center; justify-content:center;
          opacity:0; transition:opacity 0.2s;
        }
        .ig-panel:hover .ig-overlay { opacity:1; }
        .ig-overlay-link {
          display:flex; align-items:center; gap:8px;
          background:rgba(255,255,255,0.15); backdrop-filter:blur(6px);
          color:#fff; padding:10px 20px; border-radius:8px;
          font-size:13px; font-weight:500; text-decoration:none;
          border:1px solid rgba(255,255,255,0.25); transition:background 0.15s;
        }
        .ig-overlay-link:hover { background:rgba(255,255,255,0.28); }

        /* Loading skeleton */
        .ig-loading {
          position:absolute; inset:0; display:flex; flex-direction:column;
          align-items:center; justify-content:center; gap:14px; background:#f8fafc;
        }
        .skel-lines { width:60%; display:flex; flex-direction:column; gap:8px; }
        .skel-line { height:8px; border-radius:4px; background:#e2e8f0; animation:pulse 1.5s ease-in-out infinite; }

        /* Empty state */
        .ig-empty { display:flex; flex-direction:column; align-items:center; justify-content:center; gap:10px; text-align:center; padding:40px 20px; width:100%; }
        .ig-empty-icon { width:52px; height:52px; border:1px dashed #e2e8f0; border-radius:12px; display:flex; align-items:center; justify-content:center; margin-bottom:4px; }
        .ig-empty h3 { font-size:13.5px; font-weight:500; color:#64748b; margin:0; }
        .ig-empty p  { font-size:12px; color:#94a3b8; margin:0; max-width:180px; line-height:1.5; }

        /* ── Generate button ── */
        .gen-btn {
          width:100%; padding:13px; border-radius:9px; font-size:14px; font-weight:600;
          cursor:pointer; display:flex; align-items:center; justify-content:center; gap:8px;
          border:1px solid transparent; transition:background 0.15s; font-family:inherit;
          background:#1e293b; color:#fff;
        }
        .gen-btn:hover:not(:disabled) { background:#334155; }
        .gen-btn:disabled { opacity:.5; cursor:not-allowed; }

        /* ── Result info ── */
        .result-info {
          padding:12px 16px; background:#f8fafc; border-top:1px solid #f1f5f9;
          font-size:12px; color:#475569; line-height:1.6;
        }
        .result-info strong { color:#0f172a; font-weight:600; }

        /* ── History strip ── */
        .history-strip { display:flex; gap:10px; overflow-x:auto; padding-bottom:2px; }
        .history-strip::-webkit-scrollbar { height:3px; }
        .history-strip::-webkit-scrollbar-thumb { background:#e2e8f0; border-radius:4px; }
        .history-thumb {
          flex-shrink:0; width:72px; height:72px; border-radius:8px; overflow:hidden;
          border:2px solid #e2e8f0; cursor:pointer; transition:border-color 0.15s; position:relative;
        }
        .history-thumb:hover { border-color:#94a3b8; }
        .history-thumb img { width:100%; height:100%; object-fit:cover; }
        .history-thumb-style {
          position:absolute; bottom:3px; left:3px;
          background:rgba(0,0,0,0.55); color:#fff; font-size:8px;
          padding:1px 4px; border-radius:3px; backdrop-filter:blur(2px);
        }

        /* ── Error ── */
        .ig-error { padding:12px 16px; background:#fff5f5; border-top:1px solid #fecaca; font-size:12.5px; color:#dc2626; }

        /* ── Footer ── */
        .ig-footer { display:flex; align-items:center; justify-content:space-between; padding:10px 20px; border-top:1px solid #f1f5f9; background:#fafafa; }
        .ig-footer-stat  { font-size:11.5px; color:#94a3b8; }
        .ig-footer-right { font-size:11px; color:#cbd5e1; }

        .divider { border:none; border-top:1px solid #f1f5f9; margin:0 20px; }
        .pad { padding:16px 20px; }
        .pad-sm { padding:12px 20px; }
      `}</style>

      <div className="ig-root">
        <div className="ig-inner">

          {/* ── Top Bar ── */}
          <div className="ig-bar">
            <div className="ig-bar-left">
              <h2>Image Generator</h2>
              <p>Turn your ideas into visuals, instantly</p>
            </div>
            <div className="ig-bar-right">
              {hasResult && (
                <a href={result.url} target="_blank" rel="noopener noreferrer" className="ig-btn ig-btn-ghost">
                  <Download size={13} /> Download
                </a>
              )}
              <button className="ig-btn ig-btn-primary" onClick={() => generate()} disabled={isGenerating || !prompt.trim()}>
                {isGenerating
                  ? <><Loader2 size={13} style={{ animation:'spin 1s linear infinite' }} />Generating…</>
                  : <><Sparkles size={13} />{hasResult ? 'Regenerate' : 'Generate'}</>}
              </button>
            </div>
          </div>

          {/* ── Main grid: left controls + right preview ── */}
          <div className="ig-grid">

            {/* ── LEFT: Controls ── */}
            <div style={{ display:'flex', flexDirection:'column', gap:16 }}>

              {/* Prompt card */}
              <div className="ig-card">
                <div className="ig-card-header">
                  <h3>Your Prompt</h3>
                  <button className="ig-btn ig-btn-subtle" onClick={surprise} style={{ padding:'5px 10px', fontSize:12 }}>
                    <Shuffle size={12} /> Surprise me
                  </button>
                </div>
                <div className="pad">
                  <div className="prompt-wrap">
                    <textarea
                      className="ig-textarea"
                      value={prompt}
                      onChange={e => setPrompt(e.target.value.slice(0, charLimit))}
                      placeholder="Describe the image you want to create…"
                      onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) generate(); }}
                    />
                    <span className={`char-count ${prompt.length > charLimit * 0.9 ? 'warn' : ''} ${prompt.length >= charLimit ? 'over' : ''}`}>
                      {prompt.length}/{charLimit}
                    </span>
                  </div>
                  <div style={{ marginTop:6, fontSize:11, color:'#94a3b8' }}>
                    Tip: Be specific — mention lighting, mood, setting, and style
                  </div>
                </div>
              </div>

              {/* Style card */}
              <div className="ig-card">
                <div className="ig-card-header"><h3>Art Style</h3></div>
                <div className="pad">
                  <div className="ig-style-grid">
                    {STYLES.map(s => (
                      <button key={s.id}
                        onClick={() => {
                          setStyle(s.id);
                          updateCache({ prompt, style: s.id, isGenerating, result, error, history });
                        }}
                        className={`ig-option ${style === s.id ? 'selected' : ''}`}>
                        <div className="ig-option-icon">{s.icon}</div>
                        <div className="ig-option-label">{s.label}</div>
                        <div className="ig-option-desc">{s.desc}</div>
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Generate */}
              <button className="gen-btn" onClick={() => generate()} disabled={isGenerating || !prompt.trim()}>
                {isGenerating
                  ? <><Loader2 size={16} style={{ animation:'spin 1s linear infinite' }} />Generating your image…</>
                  : <><Sparkles size={16} />Generate Image</>}
              </button>

              {/* Example prompts */}
              <div className="ig-card">
                <div className="ig-card-header"><h3>Need inspiration?</h3></div>
                <div className="pad" style={{ paddingTop:12 }}>
                  <div className="examples-list">
                    {EXAMPLE_PROMPTS.slice(0, 4).map((ex, i) => (
                      <button key={i} className="example-chip" onClick={() => { setPrompt(ex); }}>
                        <span>{ex}</span>
                        <ChevronRight size={13} />
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            {/* ── RIGHT: Image + History ── */}
            <div style={{ display:'flex', flexDirection:'column', gap:16 }}>

              {/* Image preview card */}
              <div className="ig-card" style={{ flex:1 }}>
                <div className="ig-card-header">
                  <h3>{hasResult ? 'Generated Image' : 'Preview'}</h3>
                  {hasResult && (
                    <a href={result.url} target="_blank" rel="noopener noreferrer"
                      className="ig-btn ig-btn-ghost" style={{ padding:'5px 10px', fontSize:12 }}>
                      <Download size={12} /> Save
                    </a>
                  )}
                </div>

                <div className="ig-panel" style={{ borderRadius:0, border:'none', minHeight:280 }}>
                  {isGenerating ? (
                    <div className="ig-loading">
                      <Loader2 size={32} color="#94a3b8" style={{ animation:'spin 1s linear infinite' }} />
                      <div className="skel-lines">
                        {[100,80,90,70].map((w,i) => (
                          <div key={i} className="skel-line" style={{ width:`${w}%`, animationDelay:`${i*120}ms` }} />
                        ))}
                      </div>
                      <div style={{ fontSize:12, color:'#94a3b8' }}>Creating your image…</div>
                    </div>
                  ) : hasResult ? (
                    <>
                      <img src={result.url} alt={result.optimized_prompt || 'Generated'} />
                      <div className="ig-overlay">
                        <a href={result.url} target="_blank" rel="noopener noreferrer" className="ig-overlay-link">
                          <Download size={15} /> Download Image
                        </a>
                      </div>
                    </>
                  ) : (
                    <div className="ig-empty">
                      <div className="ig-empty-icon">
                        <Image size={22} color="#cbd5e1" strokeWidth={1.5} />
                      </div>
                      <h3>Your image will appear here</h3>
                      <p>Write a prompt on the left and hit Generate</p>
                    </div>
                  )}
                </div>

                {hasResult && result.optimized_prompt && (
                  <div className="result-info">
                    <strong>Optimized prompt: </strong>{result.optimized_prompt}
                  </div>
                )}

                {error && !isGenerating && (
                  <div className="ig-error">⚠ {error}</div>
                )}

                {hasResult && (
                  <div className="ig-footer">
                    <span className="ig-footer-stat">{style} · {result.optimized_prompt?.split(' ').length ?? 0} words</span>
                    <span className="ig-footer-right">Powered by AI</span>
                  </div>
                )}
              </div>

              {/* History */}
              {history.length > 0 && (
                <div className="ig-card">
                  <div className="ig-card-header"><h3>Recent</h3></div>
                  <div className="pad-sm">
                    <div className="history-strip">
                      {history.map((h, i) => (
                        <div key={i} className="history-thumb"
                          onClick={() => {
                            setResult(h);
                            setPrompt(h.prompt);
                            setStyle(h.style);
                            updateCache({ prompt: h.prompt, style: h.style, isGenerating: false, result: h, error: null, history });
                          }}
                          title={h.prompt}>
                          <img src={h.url} alt="" />
                          <span className="history-thumb-style">{h.style}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

            </div>
          </div>

        </div>
      </div>
    </>
  );
}