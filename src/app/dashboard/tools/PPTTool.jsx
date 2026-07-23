"use client";

import { useState } from 'react';
import { Presentation, Loader2, Download, RefreshCw, ChevronRight, Search } from 'lucide-react';
import PptxGenJS from "pptxgenjs";

const API_BASE_URL = "http://127.0.0.1:8000";

/* ─────────────────────────────────────────────
   Slide Preview Card
───────────────────────────────────────────── */
function PPTSlide({ slide, index }) {
  const [expanded, setExpanded] = useState(false);
  const content = Array.isArray(slide.content) ? slide.content : [slide.content].filter(Boolean);

  return (
    <div className="ppt-slide">
      <div className="ppt-slide-num">{String(index + 1).padStart(2, '0')}</div>
      <h3 className="ppt-slide-title">{slide.title}</h3>
      <ul className="ppt-slide-list">
        {(expanded ? content : content.slice(0, 3)).map((pt, i) => (
          <li key={i} className="ppt-slide-item">
            <ChevronRight size={11} className="ppt-slide-chevron" />
            <span>{pt}</span>
          </li>
        ))}
      </ul>
      {content.length > 3 && (
        <button className="ppt-slide-more" onClick={() => setExpanded(e => !e)}>
          {expanded ? 'Show less' : `+${content.length - 3} more points`}
        </button>
      )}
      {slide.notes && (
        <div className="ppt-slide-notes">
          <span className="ppt-slide-notes-label">Notes</span>
          <p>{slide.notes}</p>
        </div>
      )}
    </div>
  );
}

/* ─────────────────────────────────────────────
   Main Component
───────────────────────────────────────────── */
export default function PPTTool({ documentId, fileName, cachedPPT, onPPTReady }) {
  const [pptData,      setPptData]      = useState(cachedPPT?.pptData || null);
  const [isGenerating, setIsGenerating] = useState(cachedPPT?.isGenerating || false);
  const [topicInput,   setTopicInput]   = useState(cachedPPT?.topicInput || "");
  const [activeTopic,  setActiveTopic]  = useState(cachedPPT?.activeTopic || "");

  const updateCache = (data) => {
    if (onPPTReady) {
      onPPTReady({
        pptData: data.pptData,
        isGenerating: data.isGenerating,
        topicInput: data.topicInput,
        activeTopic: data.activeTopic,
      });
    }
  };

  const generate = async (topicOverride) => {
    if (!documentId) return alert("Upload a file first");
    const topic = (topicOverride !== undefined ? topicOverride : topicInput).trim();
    setIsGenerating(true);
    setPptData(null);
    setActiveTopic(topic);
    updateCache({ pptData: null, isGenerating: true, topicInput, activeTopic: topic });
    try {
      const res = await fetch(`${API_BASE_URL}/generate_ppt`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          document_id: documentId,
          num_slides:  8,
          topic:       topic || null,
        }),
      });
      if (!res.ok) throw new Error("PPT generation failed");
      const data = await res.json();
      if (data.slides?.length > 0) {
        setPptData(data);
        updateCache({ pptData: data, isGenerating: false, topicInput, activeTopic: topic });
      } else {
        throw new Error("No slides generated");
      }
    } catch (error) {
      console.error("PPT generation error:", error);
      alert("Failed to generate PowerPoint. Please try again.");
      setPptData(null);
      updateCache({ pptData: null, isGenerating: false, topicInput, activeTopic });
    } finally {
      setIsGenerating(false);
    }
  };

  const handleTopicKey = (e) => {
    if (e.key === 'Enter') { e.preventDefault(); generate(); }
  };

  const download = async () => {
    if (!pptData?.slides) return;

    const ACCENT   = "1E293B";
    const DARK     = "0F172A";
    const MID      = "334155";
    const LIGHT_BG = "F8FAFC";
    const WHITE    = "FFFFFF";
    const ACCENT2  = "3B82F6"; // blue accent for topic decks

    const isTopic  = !!pptData.topic;
    const heroColor = isTopic ? "1D4ED8" : DARK;

    const pres = new PptxGenJS();
    pres.layout = "LAYOUT_WIDE";
    pres.theme  = { headFontFace: "Inter", bodyFontFace: "Inter" };

    // ── Title slide ──
    const title = pres.addSlide();
    title.background = { color: heroColor };
    title.addShape(pres.ShapeType.rect, { x: 0, y: 4.8, w: 13.33, h: 0.05, fill: { color: WHITE, transparency: 60 } });
    title.addText(pptData.title || "Presentation", {
      x: 1, y: 1.2, w: 11.33, h: 2,
      fontSize: 38, bold: true, color: WHITE, align: "center",
    });
    if (pptData.subtitle) {
      title.addText(pptData.subtitle, {
        x: 1, y: 3.0, w: 11.33, fontSize: 15, color: "CBD5E1", align: "center",
      });
    }
    if (isTopic) {
      title.addText(`Topic: ${pptData.topic}`, {
        x: 1, y: 3.6, w: 11.33, fontSize: 13, color: "93C5FD", align: "center", italic: true,
      });
    }
    title.addText(`${pptData.slides.length} slides`, {
      x: 1, y: 4.2, w: 11.33, fontSize: 13, color: "64748B", align: "center",
    });

    // ── Content slides ──
    pptData.slides.forEach((slideData, idx) => {
      const slide = pres.addSlide();
      slide.background = { color: LIGHT_BG };

      // Left accent bar
      slide.addShape(pres.ShapeType.rect, {
        x: 0, y: 0, w: 0.07, h: 5.63,
        fill: { color: isTopic ? ACCENT2 : ACCENT },
      });

      // Slide number
      slide.addText(`${String(idx + 1).padStart(2, '0')} / ${pptData.slides.length}`, {
        x: 11.5, y: 0.2, w: 1.6, fontSize: 10, color: "94A3B8", align: "right",
      });

      // Title
      slide.addText(slideData.title, {
        x: 0.4, y: 0.28, w: 11, h: 0.8,
        fontSize: 24, bold: true, color: DARK,
      });

      // Divider
      slide.addShape(pres.ShapeType.rect, {
        x: 0.4, y: 1.12, w: 11, h: 0.02,
        fill: { color: "E2E8F0" },
      });

      // Bullets
      const bullets = Array.isArray(slideData.content)
        ? slideData.content
        : [slideData.content].filter(Boolean);

      bullets.forEach((pt, i) => {
        slide.addText(`▸  ${pt}`, {
          x: 0.5, y: 1.28 + i * 0.68, w: 12.1, h: 0.62,
          fontSize: 14, color: MID, bullet: false,
          paraSpaceAfter: 2,
        });
      });

      if (slideData.notes) slide.addNotes(slideData.notes);
    });

    // ── End slide ──
    const end = pres.addSlide();
    end.background = { color: isTopic ? "1D4ED8" : ACCENT };
    end.addText("Thank You", {
      x: 1, y: 2, w: 11.33, fontSize: 44, bold: true, color: WHITE, align: "center",
    });
    if (isTopic) {
      end.addText(`Presented: ${pptData.topic}`, {
        x: 1, y: 3.2, w: 11.33, fontSize: 16, color: "BFDBFE", align: "center", italic: true,
      });
    }

    const safeName = (pptData.topic || fileName || "Presentation")
      .slice(0, 40).replace(/[^\w\s-]/g, '').trim().replace(/\s+/g, '_');
    pres.writeFile({ fileName: `${safeName}_Slides.pptx` });
  };

  const slideCount = pptData?.slides?.length ?? 0;

  const TOPIC_CHIPS = [
    "Introduction", "Methodology", "Results", "Conclusion",
    "AI", "Data Analysis", "Key Findings", "Recommendations",
  ];

  return (
    <>
      <style>{`
        .ppt-root {
          height: 100%; min-height: 0;
          display: flex; flex-direction: column;
          font-family: 'Inter', system-ui, sans-serif;
          overflow: hidden;
        }

        /* ── Top bar ── */
        .ppt-bar {
          display: flex; align-items: flex-start; justify-content: space-between;
          padding: 0 0 14px; flex-shrink: 0;
          border-bottom: 1px solid #f0f0f0; margin-bottom: 14px;
          gap: 12px;
        }
        .ppt-bar-left { flex: 1; min-width: 0; }
        .ppt-bar-left h2 {
          font-family: Georgia, serif; font-size: 20px;
          font-weight: 400; color: #0f172a; margin: 0 0 8px;
        }
        .ppt-topic-row { display: flex; align-items: center; gap: 8px; max-width: 480px; }
        .ppt-topic-wrap { flex: 1; position: relative; display: flex; align-items: center; }
        .ppt-topic-icon {
          position: absolute; left: 10px; color: #94a3b8; pointer-events: none;
          display: flex; align-items: center;
        }
        .ppt-topic-input {
          width: 100%; padding: 7px 12px 7px 32px;
          border: 1px solid #e2e8f0; border-radius: 7px;
          font-size: 13px; font-family: inherit; color: #1e293b;
          background: #fff; outline: none; transition: border-color 0.15s;
        }
        .ppt-topic-input:focus { border-color: #94a3b8; }
        .ppt-topic-input::placeholder { color: #94a3b8; }
        .ppt-topic-input:disabled { opacity: 0.5; cursor: not-allowed; }
        .ppt-bar-right { display: flex; align-items: center; gap: 8px; flex-shrink: 0; padding-top: 2px; }

        /* ── Buttons ── */
        .ppt-btn {
          display: flex; align-items: center; gap: 6px;
          padding: 7px 14px; border-radius: 7px;
          font-size: 13px; font-weight: 500; cursor: pointer;
          border: 1px solid transparent;
          transition: background 0.15s, border-color 0.15s;
          white-space: nowrap;
        }
        .ppt-btn-primary { background: #1e293b; color: #fff; border-color: #1e293b; }
        .ppt-btn-primary:hover:not(:disabled) { background: #334155; border-color: #334155; }
        .ppt-btn-primary:disabled { opacity: 0.5; cursor: not-allowed; }
        .ppt-btn-ghost { background: #fff; color: #475569; border-color: #e2e8f0; }
        .ppt-btn-ghost:hover { background: #f8fafc; border-color: #cbd5e1; color: #0f172a; }

        /* ── Body ── */
        .ppt-body {
          flex: 1; min-height: 0; background: #fff;
          border: 1px solid #e2e8f0; border-radius: 10px;
          overflow: hidden; display: flex; flex-direction: column;
        }
        .ppt-content {
          flex: 1; overflow-y: auto; min-height: 0; padding: 20px;
          scrollbar-width: thin; scrollbar-color: #e2e8f0 transparent;
        }
        .ppt-content::-webkit-scrollbar { width: 4px; }
        .ppt-content::-webkit-scrollbar-thumb { background: #e2e8f0; border-radius: 4px; }

        /* ── Loading ── */
        .ppt-loading {
          display: flex; flex-direction: column; gap: 8px;
        }
        .ppt-loading-msg {
          display: flex; align-items: center; gap: 10px;
          margin-bottom: 16px; font-size: 13px; color: #64748b;
        }
        .ppt-skeleton {
          width: 100%; border-radius: 8px;
          background: #f1f5f9; margin-bottom: 0;
          animation: shimmer 1.5s ease-in-out infinite;
        }
        .ppt-skeleton-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
        @keyframes shimmer { 0%,100% { opacity: 0.5; } 50% { opacity: 1; } }
        @keyframes spin { to { transform: rotate(360deg); } }

        /* ── Empty ── */
        .ppt-empty {
          height: 100%; display: flex; flex-direction: column;
          align-items: center; justify-content: center;
          gap: 12px; color: #94a3b8; text-align: center; padding: 40px 20px;
        }
        .ppt-empty-icon {
          width: 52px; height: 52px; border: 1px dashed #e2e8f0; border-radius: 12px;
          display: flex; align-items: center; justify-content: center; margin-bottom: 4px;
        }
        .ppt-empty h3 { font-size: 14px; font-weight: 500; color: #64748b; margin: 0; }
        .ppt-empty p { font-size: 13px; color: #94a3b8; margin: 0; max-width: 280px; line-height: 1.5; }
        .ppt-empty-chips {
          display: flex; flex-wrap: wrap; gap: 6px; justify-content: center;
          max-width: 360px; margin-top: 4px;
        }
        .ppt-empty-chip {
          padding: 4px 10px; border-radius: 20px;
          background: #f8fafc; border: 1px solid #e2e8f0;
          font-size: 12px; color: #475569; cursor: pointer;
          transition: background 0.12s, border-color 0.12s;
        }
        .ppt-empty-chip:hover { background: #f1f5f9; border-color: #cbd5e1; color: #0f172a; }
        .ppt-empty-cta {
          margin-top: 4px; padding: 8px 18px; background: #1e293b; color: #fff;
          border: none; border-radius: 7px; font-size: 13px; font-weight: 500;
          cursor: pointer; transition: background 0.15s;
        }
        .ppt-empty-cta:hover { background: #334155; }

        /* ── Hero ── */
        .ppt-hero {
          border-radius: 10px; padding: 24px 28px; margin-bottom: 16px;
          color: #fff; position: relative; overflow: hidden;
          background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        }
        .ppt-hero.topic-hero {
          background: linear-gradient(135deg, #1d4ed8 0%, #1e3a8a 100%);
        }
        .ppt-hero::after {
          content: ''; position: absolute; right: -20px; top: -20px;
          width: 160px; height: 160px; border-radius: 50%;
          background: rgba(255,255,255,0.05);
        }
        .ppt-hero h1 { font-size: 20px; font-weight: 700; margin: 0 0 4px; position: relative; }
        .ppt-hero-sub { font-size: 12.5px; opacity: 0.65; margin: 0 0 6px; position: relative; }
        .ppt-hero-badge {
          display: inline-flex; align-items: center; gap: 5px;
          background: rgba(255,255,255,0.15); border: 1px solid rgba(255,255,255,0.2);
          border-radius: 20px; padding: 3px 10px;
          font-size: 11.5px; color: #fff; position: relative;
        }

        /* ── Topic badge (above grid) ── */
        .ppt-topic-badge {
          display: inline-flex; align-items: center; gap: 5px;
          margin-bottom: 12px; padding: 5px 10px; border-radius: 20px;
          background: #eff6ff; border: 1px solid #bfdbfe;
          font-size: 11.5px; color: #1d4ed8; font-weight: 500;
        }

        /* ── Footer ── */
        .ppt-footer {
          display: flex; align-items: center; justify-content: space-between;
          padding: 10px 16px; border-top: 1px solid #f1f5f9;
          background: #fafafa; flex-shrink: 0;
        }
        .ppt-footer-stat { font-size: 11.5px; color: #94a3b8; }
        .ppt-footer-right { font-size: 11px; color: #cbd5e1; letter-spacing: 0.02em; }

        /* ── Slide Grid ── */
        .ppt-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
        @media (max-width: 640px) { .ppt-grid { grid-template-columns: 1fr; } }

        /* ── Slide Card ── */
        .ppt-slide {
          background: #fff; border: 1px solid #e2e8f0; border-radius: 10px;
          padding: 16px; position: relative;
          transition: box-shadow 0.15s, border-color 0.15s;
        }
        .ppt-slide:hover { box-shadow: 0 4px 16px rgba(0,0,0,0.06); border-color: #94a3b8; }
        .ppt-slide-num {
          display: inline-block; font-size: 10px; font-weight: 700;
          letter-spacing: 0.08em; color: #1e293b; background: #f1f5f9;
          border: 1px solid #e2e8f0; border-radius: 5px; padding: 2px 7px; margin-bottom: 8px;
        }
        .ppt-slide-title { font-size: 14px; font-weight: 600; color: #0f172a; margin: 0 0 10px; line-height: 1.4; }
        .ppt-slide-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 5px; }
        .ppt-slide-item { display: flex; align-items: flex-start; gap: 6px; font-size: 12.5px; color: #475569; line-height: 1.5; }
        .ppt-slide-chevron { flex-shrink: 0; margin-top: 3px; color: #64748b; }
        .ppt-slide-more {
          margin-top: 8px; font-size: 11.5px; color: #1e293b;
          background: none; border: none; cursor: pointer; padding: 0; font-weight: 500;
        }
        .ppt-slide-more:hover { text-decoration: underline; }
        .ppt-slide-notes {
          margin-top: 12px; padding: 10px 12px;
          background: #fafafa; border: 1px solid #f1f5f9; border-radius: 6px;
        }
        .ppt-slide-notes-label {
          display: block; font-size: 10px; font-weight: 600;
          letter-spacing: 0.08em; text-transform: uppercase;
          color: #94a3b8; margin-bottom: 4px;
        }
        .ppt-slide-notes p { font-size: 12px; color: #64748b; margin: 0; line-height: 1.5; font-style: italic; }
      `}</style>

      <div className="ppt-root">

        {/* ── Top bar ── */}
        <div className="ppt-bar">
          <div className="ppt-bar-left">
            <h2>PPT Generator</h2>
            <div className="ppt-topic-row">
              <div className="ppt-topic-wrap">
                <span className="ppt-topic-icon"><Search size={13} /></span>
                <input
                  className="ppt-topic-input"
                  placeholder="Optional: slides about a specific topic (e.g. AI, Chapter 3, results…)"
                  value={topicInput}
                  onChange={e => setTopicInput(e.target.value)}
                  onKeyDown={handleTopicKey}
                  disabled={isGenerating}
                />
              </div>
            </div>
          </div>

          <div className="ppt-bar-right">
            {pptData && !isGenerating && (
              <button className="ppt-btn ppt-btn-ghost" onClick={download}>
                <Download size={14} />Export .pptx
              </button>
            )}
            <button className="ppt-btn ppt-btn-primary" onClick={() => generate()} disabled={isGenerating}>
              {isGenerating
                ? <><Loader2 size={14} style={{ animation: 'spin 1s linear infinite' }} />Generating…</>
                : <><RefreshCw size={14} />{pptData ? 'Regenerate' : 'Generate'}</>}
            </button>
          </div>
        </div>

        {/* ── Body ── */}
        <div className="ppt-body">
          <div className="ppt-content">
            {isGenerating ? (
              <div className="ppt-loading">
                <div className="ppt-loading-msg">
                  <Loader2 size={16} color="#94a3b8" style={{ animation: 'spin 1s linear infinite', flexShrink: 0 }} />
                  <span>
                    {activeTopic
                      ? `Building slides about "${activeTopic}"…`
                      : 'Analysing document and building slides…'}
                  </span>
                </div>
                <div className="ppt-skeleton" style={{ height: 88, marginBottom: 14 }} />
                <div className="ppt-skeleton-grid">
                  {Array.from({ length: 6 }).map((_, i) => (
                    <div key={i} className="ppt-skeleton"
                      style={{ height: 110, animationDelay: `${i * 80}ms` }} />
                  ))}
                </div>
              </div>
            ) : pptData ? (
              <div>
                {/* Hero */}
                <div className={`ppt-hero${pptData.topic ? ' topic-hero' : ''}`}>
                  <h1>{pptData.title || "Presentation"}</h1>
                  {pptData.subtitle && <p className="ppt-hero-sub">{pptData.subtitle}</p>}
                  {pptData.topic && (
                    <span className="ppt-hero-badge">
                      <Search size={11} />Topic: {pptData.topic}
                    </span>
                  )}
                </div>

                {/* Topic badge */}
                {pptData.topic && (
                  <div className="ppt-topic-badge">
                    <Search size={11} />
                    Focused on: <strong>{pptData.topic}</strong> · {slideCount} slides
                  </div>
                )}

                {/* Grid */}
                <div className="ppt-grid">
                  {pptData.slides.map((slide, i) => (
                    <PPTSlide key={i} slide={slide} index={i} />
                  ))}
                </div>
              </div>
            ) : (
              <div className="ppt-empty">
                <div className="ppt-empty-icon">
                  <Presentation size={22} color="#cbd5e1" strokeWidth={1.5} />
                </div>
                <h3>No presentation yet</h3>
                <p>Click Generate for a full deck, or type a topic above to create focused slides on a specific area.</p>
                <div className="ppt-empty-chips">
                  {TOPIC_CHIPS.map((t) => (
                    <button key={t} className="ppt-empty-chip" onClick={() => { setTopicInput(t); generate(t); }}>
                      {t}
                    </button>
                  ))}
                </div>
                <button className="ppt-empty-cta" style={{ marginTop: 8 }} onClick={() => generate("")}>
                  Generate full deck
                </button>
              </div>
            )}
          </div>

          {pptData && !isGenerating && (
            <div className="ppt-footer">
              <span className="ppt-footer-stat">
                {slideCount} slides{pptData.topic ? ` · "${pptData.topic}"` : ''}
              </span>
              <span className="ppt-footer-right">Powered by Groq</span>
            </div>
          )}
        </div>

      </div>
    </>
  );
}