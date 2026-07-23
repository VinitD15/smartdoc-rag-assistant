"use client";

import { useState, useRef, useEffect } from 'react';
import { Loader2, FileText, ArrowUp, ImageIcon, Copy, Check, BookOpen, Cpu, Sparkles } from 'lucide-react';
import FileViewer from '../../../components/FileViewer';

const API_BASE_URL = "http://127.0.0.1:8000";

const SUGGESTIONS = [
  "What is this document about?",
  "Explain the key findings in simple words",
  "Summarise the main points",
  "What are the important numbers or data?",
];

// ─── Inline markdown: **bold**, *italic*, `code` ───────────────────────────────
function renderInline(text) {
  const parts = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g);
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**'))
      return <strong key={i} style={{ fontWeight: 600 }}>{part.slice(2, -2)}</strong>;
    if (part.startsWith('*') && part.endsWith('*'))
      return <em key={i}>{part.slice(1, -1)}</em>;
    if (part.startsWith('`') && part.endsWith('`'))
      return (
        <code key={i} style={{
          fontFamily: 'monospace', fontSize: '12.5px',
          background: '#f1f5f9', borderRadius: '3px',
          padding: '1px 5px', color: '#334155',
        }}>{part.slice(1, -1)}</code>
      );
    return part;
  });
}

// ─── Block markdown renderer ───────────────────────────────────────────────────
function renderMarkdown(text) {
  if (!text) return null;
  const lines    = text.split('\n');
  const elements = [];
  let i = 0, key = 0;

  const pStyle  = { margin: '0 0 10px', lineHeight: 1.75, color: '#1e293b' };
  const h2Style = { fontSize: '15px', fontWeight: 700, color: '#0f172a', margin: '16px 0 6px', lineHeight: 1.4 };
  const h3Style = { fontSize: '14px', fontWeight: 600, color: '#1e293b', margin: '13px 0 5px', lineHeight: 1.4 };
  const h4Style = { fontSize: '13.5px', fontWeight: 600, color: '#334155', margin: '10px 0 4px', lineHeight: 1.4 };
  const ulStyle = { margin: '4px 0 12px', paddingLeft: '20px', display: 'flex', flexDirection: 'column', gap: '5px' };
  const olStyle = { margin: '4px 0 12px', paddingLeft: '20px', display: 'flex', flexDirection: 'column', gap: '5px' };
  const liStyle = { fontSize: '14px', lineHeight: 1.7, color: '#1e293b' };
  const hrStyle = { border: 'none', borderTop: '1px solid #e2e8f0', margin: '14px 0' };

  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith('# '))  { elements.push(<h2 key={key++} style={h2Style}>{renderInline(line.slice(2).trim())}</h2>); i++; continue; }
    if (line.startsWith('## ')) { elements.push(<h3 key={key++} style={h3Style}>{renderInline(line.slice(3).trim())}</h3>); i++; continue; }
    if (line.match(/^#{3,5} /)) { elements.push(<h4 key={key++} style={h4Style}>{renderInline(line.replace(/^#{3,5} /, '').trim())}</h4>); i++; continue; }
    if (line.match(/^[-*_]{3,}$/)) { elements.push(<hr key={key++} style={hrStyle} />); i++; continue; }

    if (line.match(/^[-*•] /)) {
      const items = [];
      while (i < lines.length && lines[i].match(/^[-*•] /)) {
        items.push(<li key={i} style={liStyle}>{renderInline(lines[i].replace(/^[-*•] /, ''))}</li>);
        i++;
      }
      elements.push(<ul key={key++} style={ulStyle}>{items}</ul>);
      continue;
    }

    if (line.match(/^\d+[\.\)] /)) {
      const items = [];
      while (i < lines.length && lines[i].match(/^\d+[\.\)] /)) {
        items.push(<li key={i} style={liStyle}>{renderInline(lines[i].replace(/^\d+[\.\)] /, ''))}</li>);
        i++;
      }
      elements.push(<ol key={key++} style={olStyle}>{items}</ol>);
      continue;
    }

    if (line.trim() === '') { i++; continue; }

    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() !== '' &&
      !lines[i].match(/^#{1,5} /) &&
      !lines[i].match(/^[-*•] /) &&
      !lines[i].match(/^\d+[\.\)] /) &&
      !lines[i].match(/^[-*_]{3,}$/)
    ) { paraLines.push(lines[i]); i++; }

    if (paraLines.length > 0)
      elements.push(<p key={key++} style={pStyle}>{renderInline(paraLines.join(' '))}</p>);
  }
  return <>{elements}</>;
}

// ─── Typewriter effect ─────────────────────────────────────────────────────────
// FIX: On remount (tab switch), completed messages show instantly without re-animating.
// Only animate while isStreaming=true (message is actively receiving new tokens).
function TypewriterText({ text, isStreaming }) {
  // If not streaming on mount, show text immediately (tab switch / existing message)
  const [displayed, setDisplayed] = useState(() => isStreaming ? '' : text);
  const indexRef  = useRef(isStreaming ? 0 : text.length);
  const frameRef  = useRef(null);
  const prevTextRef = useRef(text);

  useEffect(() => {
    // Not streaming → always show full text immediately (covers tab-switch remounts)
    if (!isStreaming) {
      cancelAnimationFrame(frameRef.current);
      setDisplayed(text);
      indexRef.current = text.length;
      prevTextRef.current = text;
      return;
    }

    // Streaming: if text was reset (new message), reset animation state
    if (text.length < prevTextRef.current.length) {
      indexRef.current = 0;
      setDisplayed('');
    }
    prevTextRef.current = text;

    const tick = () => {
      if (indexRef.current >= text.length) return;
      indexRef.current = Math.min(indexRef.current + 4, text.length);
      setDisplayed(text.slice(0, indexRef.current));
      if (indexRef.current < text.length) frameRef.current = requestAnimationFrame(tick);
    };
    cancelAnimationFrame(frameRef.current);
    frameRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameRef.current);
  }, [text, isStreaming]);

  // Only show cursor while actively streaming
  const showCursor = isStreaming;
  return (
    <div className="md-body">
      {renderMarkdown(displayed)}
      {showCursor && (
        <span style={{
          display: 'inline-block', width: '2px', height: '14px',
          background: '#94a3b8', borderRadius: '1px', marginLeft: '2px',
          verticalAlign: 'text-bottom', animation: 'cursorBlink 0.8s ease-in-out infinite',
        }} />
      )}
    </div>
  );
}

// ─── Copy button ────────────────────────────────────────────────────────────────
function CopyButton({ text }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      const el = document.createElement('textarea');
      el.value = text;
      document.body.appendChild(el);
      el.select();
      document.execCommand('copy');
      document.body.removeChild(el);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };
  return (
    <button
      className={`copy-btn${copied ? ' copied' : ''}`}
      onClick={copy}
      title={copied ? 'Copied!' : 'Copy response'}
      type="button"
    >
      {copied ? <Check size={11} strokeWidth={2.5} /> : <Copy size={11} strokeWidth={2} />}
      <span>{copied ? 'Copied!' : 'Copy'}</span>
    </button>
  );
}

// ─── Voice icon ────────────────────────────────────────────────────────────────
function VoiceIcon({ active }) {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      {active ? (
        <>
          <line x1="4"  y1="9"  x2="4"  y2="15" />
          <line x1="8"  y1="5"  x2="8"  y2="19" />
          <line x1="12" y1="3"  x2="12" y2="21" />
          <line x1="16" y1="5"  x2="16" y2="19" />
          <line x1="20" y1="9"  x2="20" y2="15" />
        </>
      ) : (
        <>
          <rect x="9" y="2" width="6" height="11" rx="3" />
          <path d="M5 10a7 7 0 0 0 14 0" />
          <line x1="12" y1="19" x2="12" y2="22" />
          <line x1="8"  y1="22" x2="16" y2="22" />
        </>
      )}
    </svg>
  );
}

// ─── Mode toggle: Doc ↔ AI ─────────────────────────────────────────────────────
function ModeToggle({ freeMode, onChange }) {
  return (
    <div className="mode-toggle-wrap" title={freeMode ? 'AI Mode: answers anything' : 'Document Mode: answers only from your document'}>
      <button
        className={`mode-btn${!freeMode ? ' active' : ''}`}
        onClick={() => onChange(false)}
        type="button"
      >
        <BookOpen size={12} strokeWidth={2} />
        <span>Doc</span>
      </button>
      <button
        className={`mode-btn${freeMode ? ' active' : ''}`}
        onClick={() => onChange(true)}
        type="button"
      >
        <Cpu size={12} strokeWidth={2} />
        <span>AI</span>
      </button>
    </div>
  );
}

// ─── Diagram bubble ────────────────────────────────────────────────────────────
function DiagramBubble({ query, data, isGenerating, error }) {
  const containerRef = useRef(null);

  useEffect(() => {
    if (!data || !containerRef.current) return;
    const container = containerRef.current;
    container.innerHTML = '';

    if (data.svg) {
      container.innerHTML = data.svg;
      const svg = container.querySelector('svg');
      if (svg) { svg.style.width = '100%'; svg.style.height = 'auto'; svg.style.maxHeight = '420px'; }
      return;
    }
    if (data.chart_data || data.data) {
      const raw = data.chart_data || data.data;
      container.innerHTML = `<pre style="font-size:11px;color:#64748b;overflow:auto;max-height:300px;padding:8px;">${JSON.stringify(raw, null, 2)}</pre>`;
      return;
    }
    container.innerHTML = `<div style="padding:16px;font-size:13px;color:#475569;">
      <strong>${data.visualization_type || 'Diagram'}</strong> generated.<br/>
      <span style="color:#94a3b8;font-size:12px;">Switch to the Analytics tab for the full interactive view.</span>
    </div>`;
  }, [data]);

  return (
    <div className="gen-diagram-bubble">
      {isGenerating ? (
        <div className="gen-img-loading">
          <div className="gen-img-spinner" />
          <div className="gen-img-loading-text">
            <span className="gen-img-label">Building diagram from document…</span>
            <span className="gen-img-sublabel">Analyzing content & generating visualization</span>
          </div>
        </div>
      ) : error ? (
        <div className="gen-img-error"><ImageIcon size={18} color="#f87171" /><span>{error}</span></div>
      ) : (
        <div className="gen-diagram-body">
          <div className="gen-diagram-header">
            <span className="gen-diagram-label">
              {data?.visualization_type
                ? data.visualization_type.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())
                : 'Diagram'}
            </span>
            <span className="gen-diagram-sublabel">Generated from document</span>
          </div>
          <div ref={containerRef} className="gen-diagram-content" />
          {data && (
            <div className="gen-diagram-footer">
              <span style={{ fontSize: '11px', color: '#94a3b8' }}>
                Full interactive view → <strong>Analytics</strong> tab
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ─── Generated image bubble ────────────────────────────────────────────────────
function GeneratedImageBubble({ prompt, imageUrl, isGenerating, error }) {
  const [imgLoaded, setImgLoaded] = useState(false);
  const [imgError,  setImgError]  = useState(false);

  return (
    <div className="gen-img-bubble">
      {isGenerating ? (
        <div className="gen-img-loading">
          <div className="gen-img-spinner" />
          <div className="gen-img-loading-text">
            <span className="gen-img-label">Generating image from document…</span>
            <span className="gen-img-sublabel">Building prompt from document content</span>
          </div>
        </div>
      ) : error ? (
        <div className="gen-img-error"><ImageIcon size={18} color="#f87171" /><span>{error}</span></div>
      ) : imageUrl && !imgError ? (
        <div className="gen-img-result">
          {!imgLoaded && <div className="gen-img-skeleton" />}
          <img
            src={imageUrl}
            alt={prompt}
            className={`gen-img-photo${imgLoaded ? ' loaded' : ''}`}
            onLoad={() => setImgLoaded(true)}
            onError={() => setImgError(true)}
          />
          {imgLoaded && (
            <div className="gen-img-footer">
              <span className="gen-img-prompt-label">"{prompt}"</span>
              <a href={imageUrl} download="generated.jpg" target="_blank" rel="noreferrer" className="gen-img-download">
                ↓ Download
              </a>
            </div>
          )}
        </div>
      ) : (
        <div className="gen-img-error"><ImageIcon size={18} color="#f87171" /><span>Image could not be loaded.</span></div>
      )}
    </div>
  );
}

// ─── Chat bubble ──────────────────────────────────────────────────────────────
function ChatBubble({ role, text, isThinking, isStreaming, images, generatedImage, generatedDiagram }) {
  const isAI = role === 'ai';
  return (
    <div className={`msg-container ${isAI ? 'msg-ai' : 'msg-user'}`}>
      <span className="msg-label">{isAI ? 'Assistant' : 'You'}</span>

      {generatedDiagram && (
        <DiagramBubble
          query={generatedDiagram.query}
          data={generatedDiagram.data}
          isGenerating={generatedDiagram.isGenerating}
          error={generatedDiagram.error}
        />
      )}

      {generatedImage && !generatedDiagram && (
        <GeneratedImageBubble
          prompt={generatedImage.prompt}
          imageUrl={generatedImage.url}
          isGenerating={generatedImage.isGenerating}
          error={generatedImage.error}
        />
      )}

      {!generatedImage && !generatedDiagram && (
        <div className={`msg-bubble ${isAI ? 'bubble-ai' : 'bubble-user'}`}>
          {isThinking ? (
            <div className="thinking-dots">
              {[0, 0.2, 0.4].map((delay, idx) => (
                <span key={idx} style={{ animationDelay: `${delay}s` }} />
              ))}
            </div>
          ) : (
            <>
              {isAI
                ? <TypewriterText text={text} isStreaming={!!isStreaming} />
                : <span style={{ whiteSpace: 'pre-wrap' }}>{text}</span>
              }

              {/* Referenced page images */}
              {images?.length > 0 && (
                <div className="msg-images">
                  <p className="msg-images-title">Referenced Figures</p>
                  <div className="msg-images-grid">
                    {images.map((img, i) => (
                      <div key={i} className="msg-image-card">
                        <img
                          src={`${API_BASE_URL}${img.url}`}
                          alt={`Page ${img.page}`}
                          onError={e => { e.target.parentElement.style.display = 'none'; }}
                        />
                        <span className="msg-image-badge">Page {img.page}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Copy button — only on completed AI messages with text */}
              {isAI && !isStreaming && !isThinking && text && (
                <div className="msg-actions">
                  <CopyButton text={text} />
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

// ─── Empty state (no messages yet) ────────────────────────────────────────────
function EmptyState({ fileName, onSuggestion }) {
  return (
    <div className="empty-state">
      <div className="empty-icon">
        <Sparkles size={22} color="#94a3b8" strokeWidth={1.5} />
      </div>
      <p className="empty-title">Ready to answer your questions</p>
      <p className="empty-sub">
        Ask anything about <strong>{fileName || 'your document'}</strong> — finance, data, text, or switch to AI mode for general questions.
      </p>
      <div className="empty-chips">
        {SUGGESTIONS.map(s => (
          <button key={s} className="empty-chip" onClick={() => onSuggestion(s)}>
            {s}
          </button>
        ))}
      </div>
    </div>
  );
}

// ─── Main component ────────────────────────────────────────────────────────────
export default function WorkspaceTool({
  documentId, currentFile,
  ragMessages, setRagMessages,
  aiMessages,  setAiMessages,
}) {
  const [input,       setInput]       = useState("");
  const [isLoading,   setIsLoading]   = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [freeMode,    setFreeMode]    = useState(false);

  const messages    = freeMode ? aiMessages    : ragMessages;
  const setMessages = freeMode ? setAiMessages : setRagMessages;

  const messagesEndRef = useRef(null);
  const inputRef       = useRef(null);
  const textareaRef    = useRef(null);
  const recognitionRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // ── Fetch referenced page images ─────────────────────────────────────────
  const fetchDocImages = async (answerText, docId) => {
    try {
      const res = await fetch(`${API_BASE_URL}/document_images/${docId}`);
      if (!res.ok) return [];
      const data = await res.json();
      if (!data.images?.length) return [];
      const pageMatches    = [...answerText.matchAll(/page\s*(\d+)/gi)];
      const mentionedPages = [...new Set(pageMatches.map(m => parseInt(m[1])))];
      if (mentionedPages.length > 0)
        return data.images.filter(img => mentionedPages.includes(img.page)).slice(0, 4);
      return data.images.slice(0, 2);
    } catch { return []; }
  };

  // ── Send message ──────────────────────────────────────────────────────────
  const sendMessage = async (text) => {
    const userText = (text || input).trim();
    if (!userText || isLoading) return;
    setInput("");
    if (textareaRef.current) textareaRef.current.style.height = 'auto';
    setIsLoading(true);

    const uid = crypto.randomUUID();
    const aid = crypto.randomUUID();

    setMessages(prev => [
      ...prev,
      { id: uid, role: 'user', text: userText },
      { id: aid, role: 'ai',   text: '', isThinking: true },
    ]);

    try {
      const res = await fetch(`${API_BASE_URL}/chat`, {
        method:  "POST",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify({
          query:       userText,
          document_id: documentId,
          strict_mode: !freeMode,
          free_mode:   freeMode,
        }),
      });

      const contentType = res.headers.get("content-type") || "";

      if (contentType.includes("application/json")) {
        const data = await res.json();

        if (data.type === "diagram") {
          setMessages(prev => prev.map(m =>
            m.id === aid ? {
              ...m, isThinking: false,
              generatedDiagram: { query: userText, isGenerating: false, data: data.data, error: data.error || null }
            } : m
          ));
        } else if (data.type === "image") {
          setMessages(prev => prev.map(m =>
            m.id === aid ? {
              ...m, isThinking: false,
              generatedImage: { prompt: data.optimized_prompt || userText, isGenerating: false, url: data.url, error: data.error || null }
            } : m
          ));
        } else if (data.type === "error") {
          setMessages(prev => prev.map(m =>
            m.id === aid ? { ...m, isThinking: false, isStreaming: false, text: data.error || "Something went wrong." } : m
          ));
        }
        setIsLoading(false);
        return;
      }

      if (!res.body) throw new Error("No stream");
      const reader  = res.body.getReader();
      const decoder = new TextDecoder();
      let ans       = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        ans += decoder.decode(value, { stream: true });
        setMessages(prev => prev.map(m =>
          m.id === aid ? { ...m, text: ans, isThinking: false, isStreaming: true } : m
        ));
      }

      const imgs = documentId ? await fetchDocImages(ans, documentId) : [];
      // Mark isStreaming: false so TypewriterText knows animation is done
      setMessages(prev => prev.map(m =>
        m.id === aid ? { ...m, images: imgs, isStreaming: false } : m
      ));

    } catch (err) {
      setMessages(prev => prev.map(m =>
        m.id === aid ? { ...m, isThinking: false, isStreaming: false, text: "Sorry, something went wrong. Please try again." } : m
      ));
    } finally {
      setIsLoading(false);
      inputRef.current?.focus();
    }
  };

  // ── Speech-to-text ────────────────────────────────────────────────────────
  const startListening = () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { alert('Speech recognition not supported. Please use Chrome or Edge.'); return; }
    const rec = new SR();
    rec.lang = 'en-US';
    rec.interimResults = true;
    rec.continuous     = false;
    recognitionRef.current = rec;
    rec.onstart  = () => setIsListening(true);
    rec.onend    = () => setIsListening(false);
    rec.onerror  = () => setIsListening(false);
    rec.onresult = (e) => {
      const transcript = Array.from(e.results).map(r => r[0].transcript).join('');
      setInput(transcript);
      if (textareaRef.current) {
        textareaRef.current.style.height = 'auto';
        textareaRef.current.style.height = textareaRef.current.scrollHeight + 'px';
      }
    };
    rec.start();
  };

  const stopListening = () => { recognitionRef.current?.stop(); setIsListening(false); };
  const toggleListen  = () => isListening ? stopListening() : startListening();

  // Only show empty state if no user messages yet
  const hasUserMessage = messages.some(m => m.role === 'user');
  const charCount      = input.length;

  return (
    <>
      <style>{`
        .ws-wrap {
          display: grid; height: 100%; min-height: 0;
          background: #fff; border-radius: 12px; overflow: hidden;
          border: 1px solid #e2e8f0;
          box-shadow: 0 1px 4px rgba(0,0,0,0.04);
          font-family: 'Inter', system-ui, sans-serif;
        }
        @media (min-width: 1024px) { .ws-wrap { grid-template-columns: 55% 45%; } }

        /* ── Doc panel ── */
        .ws-doc {
          display: none; flex-direction: column;
          border-right: 1px solid #e2e8f0; background: #f8fafc; min-height: 0;
        }
        @media (min-width: 1024px) { .ws-doc { display: flex; } }
        .ws-doc-bar {
          padding: 10px 16px; border-bottom: 1px solid #e2e8f0;
          display: flex; align-items: center; gap: 8px;
          background: #fff; flex-shrink: 0;
        }
        .ws-doc-name { font-size: 12.5px; color: #64748b; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .ws-doc-body { flex: 1; overflow: hidden; min-height: 0; }
        .ws-doc-placeholder { height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; }
        .ws-doc-placeholder span { font-size: 13px; color: #94a3b8; }

        /* ── Chat panel ── */
        .ws-chat { display: flex; flex-direction: column; background: #f8fafc; min-height: 0; overflow: hidden; }

        .ws-chat-heading {
          padding: 11px 16px; flex-shrink: 0;
          background: #fff; border-bottom: 1px solid #e2e8f0;
          display: flex; align-items: center; justify-content: space-between; gap: 12px;
        }
        .ws-chat-heading-text { min-width: 0; }
        .ws-chat-heading h2 { font-size: 14px; font-weight: 600; color: #0f172a; margin: 0 0 1px; letter-spacing: -0.2px; }
        .ws-chat-heading p { font-size: 11px; color: #94a3b8; margin: 0; }

        /* ── Mode toggle ── */
        .mode-toggle-wrap {
          display: flex; align-items: center;
          background: #f1f5f9; border-radius: 8px;
          padding: 3px; gap: 2px; flex-shrink: 0;
          border: 1px solid #e2e8f0;
        }
        .mode-btn {
          display: flex; align-items: center; gap: 4px;
          padding: 4px 10px; border-radius: 5px;
          border: none; background: transparent; cursor: pointer;
          font-size: 11.5px; font-weight: 500; color: #94a3b8;
          transition: all 0.15s;
        }
        .mode-btn.active {
          background: #fff; color: #0f172a;
          box-shadow: 0 1px 3px rgba(0,0,0,0.10);
        }
        .mode-btn:hover:not(.active) { color: #475569; }

        /* ── AI mode banner ── */
        .ai-mode-banner {
          display: flex; align-items: center; gap: 6px;
          padding: 6px 16px; background: #f0fdf4; border-bottom: 1px solid #bbf7d0;
          font-size: 11.5px; color: #15803d; font-weight: 500; flex-shrink: 0;
        }

        /* ── Messages ── */
        .ws-msgs { flex: 1; overflow-y: auto; min-height: 0; padding: 16px 20px; scrollbar-width: thin; scrollbar-color: #e2e8f0 transparent; }
        .ws-msgs::-webkit-scrollbar { width: 4px; }
        .ws-msgs::-webkit-scrollbar-thumb { background: #e2e8f0; border-radius: 4px; }

        .msg-container { display: flex; flex-direction: column; margin-bottom: 18px; }
        .msg-ai   { align-items: flex-start; }
        .msg-user { align-items: flex-end; }
        .msg-label { font-size: 10.5px; font-weight: 600; color: #94a3b8; margin-bottom: 4px; letter-spacing: 0.04em; text-transform: uppercase; }
        .msg-bubble { max-width: 92%; padding: 11px 15px; border-radius: 12px; font-size: 14px; line-height: 1.65; }
        .bubble-user { background: #1e293b; color: #fff; border-bottom-right-radius: 3px; }
        .bubble-ai { background: #fff; color: #0f172a; border: 1px solid #e2e8f0; border-bottom-left-radius: 3px; width: 100%; max-width: 100%; }

        .md-body { width: 100%; }
        .md-body p:last-child { margin-bottom: 0; }
        .md-body ul { list-style-type: disc; }
        .md-body ol { list-style-type: decimal; }
        .md-body li { padding-left: 2px; }
        .md-body li + li { margin-top: 2px; }

        /* ── Copy button ── */
        .msg-actions { display: flex; gap: 6px; margin-top: 10px; padding-top: 10px; border-top: 1px solid #f1f5f9; }
        .copy-btn {
          display: flex; align-items: center; gap: 4px;
          padding: 4px 10px; border-radius: 5px;
          border: 1px solid #e2e8f0; background: #f8fafc;
          font-size: 11px; color: #64748b; cursor: pointer;
          transition: all 0.15s;
        }
        .copy-btn:hover { background: #f1f5f9; color: #334155; border-color: #cbd5e1; }
        .copy-btn.copied { background: #f0fdf4; color: #16a34a; border-color: #bbf7d0; }

        /* ── Diagram bubble ── */
        .gen-diagram-bubble { width: 100%; max-width: 460px; border-radius: 12px; overflow: hidden; border: 1px solid #e2e8f0; background: #fff; border-bottom-left-radius: 3px; }
        .gen-diagram-header { display: flex; align-items: center; justify-content: space-between; padding: 10px 14px; border-bottom: 1px solid #f1f5f9; background: #f8fafc; }
        .gen-diagram-label { font-size: 12px; font-weight: 600; color: #334155; text-transform: capitalize; }
        .gen-diagram-sublabel { font-size: 11px; color: #79889c; }
        .gen-diagram-body { width: 100%; }
        .gen-diagram-content { padding: 12px; overflow: auto; max-height: 420px; display: flex; align-items: center; justify-content: center; }
        .gen-diagram-content svg { max-width: 100%; height: auto; }
        .gen-diagram-footer { padding: 8px 14px; border-top: 1px solid #f1f5f9; background: #fafafa; }

        /* ── Image bubble ── */
        .gen-img-bubble { width: 100%; max-width: 340px; border-radius: 12px; overflow: hidden; border: 1px solid #e2e8f0; background: #fff; border-bottom-left-radius: 3px; }
        .gen-img-loading { display: flex; align-items: center; gap: 12px; padding: 16px; }
        .gen-img-spinner { width: 18px; height: 18px; border-radius: 50%; border: 2px solid #e2e8f0; border-top-color: #475569; animation: spin 0.8s linear infinite; flex-shrink: 0; }
        .gen-img-loading-text { display: flex; flex-direction: column; gap: 2px; }
        .gen-img-label  { font-size: 13px; color: #0f172a; font-weight: 500; }
        .gen-img-sublabel { font-size: 11px; color: #94a3b8; }
        .gen-img-error { display: flex; align-items: center; gap: 8px; padding: 14px 16px; font-size: 13px; color: #ef4444; }
        .gen-img-skeleton { width: 100%; height: 220px; background: linear-gradient(90deg, #f1f5f9 25%, #e2e8f0 50%, #f1f5f9 75%); background-size: 200% 100%; animation: shimmer 1.4s ease-in-out infinite; }
        @keyframes shimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
        .gen-img-photo { width: 100%; display: block; max-height: 320px; object-fit: cover; opacity: 0; transition: opacity 0.3s ease; }
        .gen-img-photo.loaded { opacity: 1; }
        .gen-img-result { position: relative; }
        .gen-img-footer { display: flex; align-items: center; justify-content: space-between; padding: 8px 12px; gap: 8px; border-top: 1px solid #f1f5f9; background: #fafafa; }
        .gen-img-prompt-label { font-size: 11px; color: #94a3b8; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex: 1; }
        .gen-img-download { font-size: 11px; font-weight: 500; color: #475569; text-decoration: none; flex-shrink: 0; padding: 3px 8px; border-radius: 4px; border: 1px solid #e2e8f0; background: #fff; transition: all 0.15s; }
        .gen-img-download:hover { background: #f1f5f9; color: #0f172a; }

        /* ── Doc images ── */
        .msg-images { margin-top: 14px; padding-top: 14px; border-top: 1px solid #f1f5f9; }
        .msg-images-title { font-size: 10px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; color: #94a3b8; margin-bottom: 8px; }
        .msg-images-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
        .msg-image-card { border-radius: 8px; overflow: hidden; border: 1px solid #e2e8f0; position: relative; }
        .msg-image-card img { width: 100%; height: 95px; object-fit: cover; display: block; }
        .msg-image-badge { position: absolute; bottom: 5px; right: 5px; font-size: 10px; font-weight: 600; background: rgba(15,23,42,0.7); color: #fff; padding: 2px 6px; border-radius: 3px; }

        /* ── Empty state ── */
        .empty-state { display: flex; flex-direction: column; align-items: center; justify-content: center; flex: 1; padding: 24px 20px; text-align: center; gap: 10px; }
        .empty-icon { width: 44px; height: 44px; border-radius: 12px; background: #f8fafc; border: 1px solid #e2e8f0; display: flex; align-items: center; justify-content: center; margin-bottom: 4px; }
        .empty-title { font-size: 14px; font-weight: 600; color: #0f172a; margin: 0; }
        .empty-sub { font-size: 12.5px; color: #94a3b8; line-height: 1.5; margin: 0; max-width: 280px; }
        .empty-sub strong { color: #64748b; font-weight: 500; }
        .empty-chips { display: flex; flex-direction: column; gap: 6px; width: 100%; max-width: 320px; margin-top: 6px; }
        .empty-chip { background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 8px 14px; font-size: 12.5px; color: #475569; text-align: left; cursor: pointer; line-height: 1.4; transition: border-color 0.15s, color 0.15s, background 0.15s; display: flex; align-items: center; gap: 8px; }
        .empty-chip::before { content: '→'; color: #cbd5e1; font-size: 12px; flex-shrink: 0; }
        .empty-chip:hover { border-color: #94a3b8; color: #0f172a; background: #f8fafc; }
        .empty-chip:hover::before { color: #64748b; }

        /* ── Input area ── */
        .ws-input-wrap { padding: 8px 14px 14px; flex-shrink: 0; background: #f8fafc; border-top: 1px solid #e2e8f0; }
        .ws-input-box { display: flex; align-items: flex-end; gap: 7px; background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 8px 8px 8px 13px; transition: border-color 0.15s, box-shadow 0.15s; }
        .ws-input-box:focus-within { border-color: #475569; box-shadow: 0 0 0 3px rgba(71,85,105,0.07); }
        .ws-textarea { flex: 1; background: transparent; border: none; outline: none; font-size: 13.5px; color: #0f172a; resize: none; line-height: 1.5; max-height: 130px; overflow-y: auto; font-family: 'Inter', system-ui, sans-serif; }
        .ws-textarea::placeholder { color: #94a3b8; }

        .ws-mic-btn { width: 32px; height: 32px; border-radius: 7px; border: 1px solid #e2e8f0; background: #f8fafc; color: #64748b; cursor: pointer; display: flex; align-items: center; justify-content: center; flex-shrink: 0; transition: all 0.15s; }
        .ws-mic-btn:hover { background: #f1f5f9; border-color: #94a3b8; color: #334155; }
        .ws-mic-btn.active { background: #fef2f2; border-color: #fca5a5; color: #ef4444; animation: micPulse 1.2s ease-in-out infinite; }
        @keyframes micPulse { 0%, 100% { box-shadow: 0 0 0 0 rgba(239,68,68,0.3); } 50% { box-shadow: 0 0 0 5px rgba(239,68,68,0); } }

        .ws-send-btn { width: 32px; height: 32px; border-radius: 7px; border: none; background: #1e293b; color: #fff; cursor: pointer; display: flex; align-items: center; justify-content: center; flex-shrink: 0; transition: background 0.15s; }
        .ws-send-btn:hover:not(:disabled) { background: #334155; }
        .ws-send-btn:disabled { background: #e2e8f0; color: #94a3b8; cursor: not-allowed; }

        .ws-input-footer { display: flex; justify-content: flex-end; padding: 4px 2px 0; }
        .ws-char-count { font-size: 10.5px; color: #cbd5e1; transition: color 0.2s; }
        .ws-char-count.warn { color: #f59e0b; }

        /* ── Animations ── */
        .thinking-dots { display: flex; gap: 4px; align-items: center; height: 20px; }
        .thinking-dots span { display: inline-block; width: 5px; height: 5px; border-radius: 50%; background: #94a3b8; animation: blink 1.4s ease-in-out infinite both; }
        @keyframes blink { 0%, 80%, 100% { opacity: 0.3; transform: scale(0.8); } 40% { opacity: 1; transform: scale(1); } }
        @keyframes cursorBlink { 0%, 100% { opacity: 1; } 50% { opacity: 0; } }
        @keyframes spin { to { transform: rotate(360deg); } }
      `}</style>

      <div className="ws-wrap">

        {/* ── Doc preview ── */}
        <div className="ws-doc">
          <div className="ws-doc-bar">
            <FileText size={13} color="#94a3b8" />
            <span className="ws-doc-name">{currentFile?.name ?? 'No document loaded'}</span>
          </div>
          <div className="ws-doc-body">
            {currentFile
              ? <FileViewer file={currentFile} />
              : (
                <div className="ws-doc-placeholder">
                  <FileText size={36} strokeWidth={1.2} color="#cbd5e1" />
                  <span>Document preview will appear here</span>
                </div>
              )}
          </div>
        </div>

        {/* ── Chat ── */}
        <div className="ws-chat">

          {/* Header */}
          <div className="ws-chat-heading">
            <div className="ws-chat-heading-text">
              <h2>Ask your document</h2>
              <p>
                {freeMode
                  ? 'AI mode — answers anything'
                  : 'Doc mode — answers from your document'}
              </p>
            </div>
            <ModeToggle freeMode={freeMode} onChange={setFreeMode} />
          </div>

          {/* AI mode banner */}
          {freeMode && (
            <div className="ai-mode-banner">
              <Cpu size={12} />
              AI Mode — I can answer general questions too
            </div>
          )}

          {/* Messages or empty state */}
          <div className="ws-msgs">
            {!hasUserMessage
              ? <EmptyState fileName={currentFile?.name} onSuggestion={sendMessage} />
              : messages.map(msg => (
                  <ChatBubble
                    key={msg.id}
                    role={msg.role}
                    text={msg.text}
                    isThinking={msg.isThinking}
                    isStreaming={msg.isStreaming}
                    images={msg.images}
                    generatedImage={msg.generatedImage}
                    generatedDiagram={msg.generatedDiagram}
                  />
                ))
            }
            <div ref={messagesEndRef} />
          </div>

          {/* Input */}
          <div className="ws-input-wrap">
            <div className="ws-input-box">
              <textarea
                ref={textareaRef}
                className="ws-textarea"
                rows={1}
                value={input}
                placeholder={
                  isListening
                    ? "Listening…"
                    : freeMode
                      ? "Ask anything — doc, general knowledge, translate…"
                      : "Ask about your document, request a chart or image…"
                }
                disabled={isLoading}
                onChange={e => {
                  setInput(e.target.value);
                  e.target.style.height = 'auto';
                  e.target.style.height = e.target.scrollHeight + 'px';
                }}
                onKeyDown={e => {
                  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
                }}
              />

              <button
                className={`ws-mic-btn${isListening ? ' active' : ''}`}
                onClick={toggleListen}
                title={isListening ? 'Stop listening' : 'Speak (Hindi / English)'}
                type="button"
              >
                <VoiceIcon active={isListening} />
              </button>

              <button
                className="ws-send-btn"
                onClick={() => sendMessage()}
                disabled={isLoading || !input.trim()}
              >
                {isLoading
                  ? <Loader2 size={14} style={{ animation: 'spin 1s linear infinite' }} />
                  : <ArrowUp size={14} strokeWidth={2.5} />
                }
              </button>
            </div>

            {charCount > 0 && (
              <div className="ws-input-footer">
                <span className={`ws-char-count${charCount > 400 ? ' warn' : ''}`}>
                  {charCount} chars
                </span>
              </div>
            )}
          </div>

        </div>
      </div>
    </>
  );
}