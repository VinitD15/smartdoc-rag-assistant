"use client";

/**
 * TimelineViz — v1
 * Matches Smart Document AI dashboard UI
 * Features: vertical scroll timeline, zoom, event cards, insights panel
 */

import React, { useState, useRef, useCallback, useEffect } from "react";
import { Clock, ZoomIn, ZoomOut, RotateCcw, ChevronDown, ChevronUp, AlignLeft, Maximize2, Minimize2 } from "lucide-react";

// ─── Color palette (cycles through events) ───────────────────────────────────
const COLORS = [
  { bg: "#dbeafe", border: "#2563eb", dot: "#2563eb", text: "#1e3a8a", badge: "#eff6ff" },
  { bg: "#dcfce7", border: "#16a34a", dot: "#16a34a", text: "#14532d", badge: "#f0fdf4" },
  { bg: "#fef9c3", border: "#ca8a04", dot: "#ca8a04", text: "#713f12", badge: "#fefce8" },
  { bg: "#f3e8ff", border: "#9333ea", dot: "#9333ea", text: "#581c87", badge: "#faf5ff" },
  { bg: "#fee2e2", border: "#dc2626", dot: "#dc2626", text: "#7f1d1d", badge: "#fff1f2" },
  { bg: "#ccfbf1", border: "#0d9488", dot: "#0d9488", text: "#134e4a", badge: "#f0fdfa" },
  { bg: "#fed7aa", border: "#ea580c", dot: "#ea580c", text: "#7c2d12", badge: "#fff7ed" },
  { bg: "#e0e7ff", border: "#4f46e5", dot: "#4f46e5", text: "#312e81", badge: "#eef2ff" },
];

// ─── Helpers ──────────────────────────────────────────────────────────────────
function truncate(str, max) {
  if (!str) return "";
  return str.length > max ? str.slice(0, max - 1) + "…" : str;
}

// ─── Event Card (alternating left/right) ──────────────────────────────────────
function EventCard({ event, index, col, expanded, onToggle, side }) {
  const isLeft = side === "left";
  return (
    <div
      style={{
        display: "flex",
        flexDirection: isLeft ? "row-reverse" : "row",
        alignItems: "flex-start",
        gap: 0,
        marginBottom: 8,
        width: "100%",
      }}
    >
      {/* Card */}
      <div
        onClick={onToggle}
        style={{
          flex: "0 0 calc(50% - 36px)",
          background: "#fff",
          border: `2px solid ${col.border}`,
          borderRadius: 14,
          padding: "12px 16px",
          cursor: "pointer",
          boxShadow: "0 2px 12px rgba(0,0,0,0.06)",
          transition: "box-shadow 0.15s, transform 0.15s",
          position: "relative",
          userSelect: "none",
        }}
        onMouseEnter={e => {
          e.currentTarget.style.boxShadow = `0 6px 24px ${col.border}33`;
          e.currentTarget.style.transform = "translateY(-1px)";
        }}
        onMouseLeave={e => {
          e.currentTarget.style.boxShadow = "0 2px 12px rgba(0,0,0,0.06)";
          e.currentTarget.style.transform = "translateY(0)";
        }}
      >
        {/* Date badge */}
        <div style={{
          display: "inline-flex", alignItems: "center", gap: 5,
          background: col.bg, border: `1.5px solid ${col.border}`,
          borderRadius: 20, padding: "3px 10px", marginBottom: 8,
        }}>
          <Clock size={10} color={col.dot} />
          <span style={{ fontSize: 11, fontWeight: 800, color: col.text, letterSpacing: "0.04em" }}>
            {event.date}
          </span>
        </div>

        {/* Label */}
        <div style={{ fontWeight: 800, fontSize: 13.5, color: "#0f172a", marginBottom: 4, lineHeight: 1.4 }}>
          {event.label}
        </div>

        {/* Description */}
        {event.description && (
          <div style={{
            fontSize: 12.5, color: "#475569", lineHeight: 1.6,
            maxHeight: expanded ? "none" : "3.2em",
            overflow: "hidden",
          }}>
            {event.description}
          </div>
        )}

        {/* Expand toggle */}
        {event.description && event.description.length > 80 && (
          <div style={{
            display: "flex", alignItems: "center", gap: 4, marginTop: 6,
            fontSize: 11, fontWeight: 700, color: col.text,
          }}>
            {expanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
            {expanded ? "Less" : "More"}
          </div>
        )}

        {/* Connector arrow pointing to spine */}
        <div style={{
          position: "absolute",
          top: 20,
          ...(isLeft ? { right: -10 } : { left: -10 }),
          width: 0,
          height: 0,
          borderTop: "8px solid transparent",
          borderBottom: "8px solid transparent",
          ...(isLeft
            ? { borderLeft: `10px solid ${col.border}` }
            : { borderRight: `10px solid ${col.border}` }),
        }} />
      </div>

      {/* Spine gap (36px each side = 72px total spine area) */}
      <div style={{ flex: "0 0 72px" }} />

      {/* Spacer for opposite card */}
      <div style={{ flex: "0 0 calc(50% - 36px)" }} />
    </div>
  );
}

// ─── Main Component ───────────────────────────────────────────────────────────
export default function TimelineViz({ data }) {
  const [expandedIdx, setExpandedIdx] = useState(null);
  const [zoom,        setZoom]        = useState(1.0);
  const [showInsights,setShowInsights]= useState(true);
  const [isFull,      setIsFull]      = useState(false);
  const CANVAS_H = 750;

  const outerRef     = useRef(null);
  const containerRef = useRef(null);
  const confidencePct = typeof data?.confidence === "number"
    ? Math.round(data.confidence * 100)
    : null;
  const validationMessage = data?.validation_error;
  const usedFallback = data && data.success === false;

  const toggleExpand = useCallback(idx => {
    setExpandedIdx(prev => prev === idx ? null : idx);
  }, []);

  const toggleFullscreen = useCallback(async () => {
    const el = outerRef.current;
    if (!el) return;
    try {
      if (!document.fullscreenElement && el.requestFullscreen) {
        await el.requestFullscreen();
      } else if (document.exitFullscreen) {
        await document.exitFullscreen();
      }
    } catch (err) {
      console.warn("Fullscreen toggle failed", err);
    }
  }, []);

  useEffect(() => {
    const onFsChange = () => setIsFull(Boolean(document.fullscreenElement));
    const onKey = e => { if (e.key === "Escape" && document.fullscreenElement) document.exitFullscreen?.(); };
    document.addEventListener("fullscreenchange", onFsChange);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("fullscreenchange", onFsChange);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  if (!data?.events?.length) {
    return (
      <div style={{
        display: "flex", alignItems: "center", justifyContent: "center",
        minHeight: "100%", background: "#fff", borderRadius: 10,
        color: "#94a3b8", flexDirection: "column", gap: 12,
        border: "1px solid #e2e8f0", padding: "40px 24px",
      }}>
        <div style={{
          width: 56, height: 56, borderRadius: 10,
          background: "#f1f5f9",
          display: "flex", alignItems: "center", justifyContent: "center",
          border: "1px solid #e2e8f0",
        }}>
          <Clock size={24} color="#cbd5e1" strokeWidth={1.5} />
        </div>
        <div style={{ textAlign: "center", maxWidth: 320 }}>
          <p style={{ margin: "0 0 6px", fontSize: 15, fontWeight: 600, color: "#334155" }}>
            No timeline data found
          </p>
          <p style={{ margin: 0, fontSize: 13, color: "#94a3b8", lineHeight: 1.6 }}>
            This document may not contain clear dates or chronological events.
          </p>
        </div>
      </div>
    );
  }

  const events = data.events || [];

  return (
    <div ref={outerRef} style={{
      position: "relative", width: "100%", minHeight: CANVAS_H,
      fontFamily: "'Inter', system-ui, sans-serif",
      background: "#fff", borderRadius: 10,
      border: "1px solid #e2e8f0",
      boxShadow: "0 2px 8px rgba(0,0,0,0.04)",
      overflow: "hidden",
      display: "flex",
      flexDirection: "column",
    }}>

      {/* ── Header (matches Analytics) ──────────────────────────────────── */}
      <div style={{
        display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16,
        padding: "16px 16px",
        borderBottom: "1px solid #f1f5f9",
        background: "#fafafa",
        flexShrink: 0,
      }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <h2 style={{
            fontFamily: "Georgia, serif",
            fontSize: 20, fontWeight: 400, color: "#0f172a",
            margin: "0 0 2px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
          }}>
            {data.title || "Document Timeline"}
          </h2>
          <p style={{ fontSize: 12, color: "#94a3b8", margin: 0 }}>
            {events.length} events · chronological order
          </p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 6 }}>
            {confidencePct !== null && (
              <span style={{
                display: "inline-flex", alignItems: "center", gap: 6,
                background: "#ecfeff", color: "#0f172a", border: "1px solid #bae6fd",
                borderRadius: 999, padding: "4px 10px", fontSize: 11, fontWeight: 700,
              }}>
                Confidence {confidencePct}%
              </span>
            )}
            {usedFallback && (
              <span style={{
                display: "inline-flex", alignItems: "center", gap: 6,
                background: "#fff7ed", color: "#9a3412", border: "1px solid #fed7aa",
                borderRadius: 999, padding: "4px 10px", fontSize: 11, fontWeight: 700,
              }}>
                Fallback extraction
              </span>
            )}
            {validationMessage && (
              <span style={{
                display: "inline-flex", alignItems: "center", gap: 6,
                background: "#fef2f2", color: "#b91c1c", border: "1px solid #fecdd3",
                borderRadius: 999, padding: "4px 10px", fontSize: 11, fontWeight: 700,
              }}>
                {truncate(validationMessage, 120)}
              </span>
            )}
          </div>
        </div>

        {/* Controls (zoom, insights) */}
        <div style={{ display: "flex", gap: 6, alignItems: "center", flexShrink: 0 }}>
          {[
            { title: "Zoom in",  icon: <ZoomIn  size={13} />, fn: () => setZoom(z => Math.min(1.6, z + 0.12)) },
            { title: "Zoom out", icon: <ZoomOut size={13} />, fn: () => setZoom(z => Math.max(0.6, z - 0.12)) },
            { title: "Reset zoom",    icon: <RotateCcw size={13} />, fn: () => setZoom(1.0) },
          ].map(({ title, icon, fn }) => (
            <button key={title} onClick={fn} title={title} style={{
              width: 32, height: 32, border: "1px solid #e2e8f0", borderRadius: 7,
              background: "#fff", cursor: "pointer", color: "#64748b",
              display: "flex", alignItems: "center", justifyContent: "center", transition: "all 0.15s",
            }}
              onMouseEnter={e => { e.currentTarget.style.background = "#f8fafc"; e.currentTarget.style.color = "#0f172a"; e.currentTarget.style.borderColor = "#cbd5e1"; }}
              onMouseLeave={e => { e.currentTarget.style.background = "#fff"; e.currentTarget.style.color = "#64748b"; e.currentTarget.style.borderColor = "#e2e8f0"; }}
            >{icon}</button>
          ))}

          <button
            onClick={toggleFullscreen}
            title={isFull ? "Exit fullscreen" : "Enter fullscreen"}
            style={{
              width: 32, height: 32, border: "1px solid #e2e8f0", borderRadius: 7,
              background: "#fff", cursor: "pointer", color: "#64748b",
              display: "flex", alignItems: "center", justifyContent: "center", transition: "all 0.15s",
            }}
            onMouseEnter={e => { e.currentTarget.style.background = "#f8fafc"; e.currentTarget.style.color = "#0f172a"; e.currentTarget.style.borderColor = "#cbd5e1"; }}
            onMouseLeave={e => { e.currentTarget.style.background = "#fff"; e.currentTarget.style.color = "#64748b"; e.currentTarget.style.borderColor = "#e2e8f0"; }}
          >{isFull ? <Minimize2 size={13} /> : <Maximize2 size={13} />}</button>
          
          <button
            onClick={() => setShowInsights(v => !v)}
            title="Toggle insights"
            style={{
              display: "flex", alignItems: "center", gap: 6, padding: "6px 12px",
              background: showInsights ? "#fef9c3" : "#f8fafc",
              border: `1px solid ${showInsights ? "#cab001" : "#e2e8f0"}`,
              borderRadius: 7, cursor: "pointer", fontSize: 12, fontWeight: 500,
              color: showInsights ? "#854d0e" : "#64748b", transition: "all 0.15s",
            }}
          >
            <AlignLeft size={12} />
            Insights
          </button>
        </div>
      </div>

      {/* ── Insights strip ────────────────────────────────────────────────── */}
      {showInsights && data.insights && (
        <div style={{
          padding: "12px 16px",
          borderBottom: "1px solid #e2e8f0",
          background: "#f8fafc",
          display: "flex", alignItems: "flex-start", gap: 10,
        }}>
          <p style={{ margin: 0, fontSize: 13, color: "#334155", lineHeight: 1.6 }}>
            <strong style={{ color: "#0f172a" }}>Insights:</strong> {data.insights}
          </p>
        </div>
      )}

      {/* ── Timeline body ─────────────────────────────────────────────────── */}
      <div
        ref={containerRef}
        style={{
          flex: 1, minHeight: 0,
          padding: "24px 16px",
          overflowY: "auto",
          overflowX: "hidden",
          position: "relative",
          transform: `scale(${zoom})`,
          transformOrigin: "center top",
        }}
      >
        {/* Central spine */}
        <div style={{
          position: "absolute",
          left: "50%",
          top: 28, bottom: 20,
          width: 3,
          background: "linear-gradient(180deg,#e2e8f0 0%,#c7d2fe 40%,#ddd6fe 70%,#e2e8f0 100%)",
          transform: "translateX(-50%)",
          borderRadius: 4,
          zIndex: 0,
        }} />

        {/* Start cap */}
        <div style={{
          position: "absolute",
          left: "50%", top: 18,
          transform: "translateX(-50%)",
          width: 16, height: 16, borderRadius: "50%",
          background: "#2563eb", border: "3px solid #eff6ff",
          boxShadow: "0 0 0 4px #bfdbfe44",
          zIndex: 2,
        }} />

        {/* Events */}
        <div style={{ position: "relative", zIndex: 1 }}>
          {events.map((event, idx) => {
            const col = COLORS[idx % COLORS.length];
            const side = idx % 2 === 0 ? "right" : "left";
            const isExpanded = expandedIdx === idx;

            return (
              <div key={idx} style={{ position: "relative", marginBottom: 4 }}>
                {/* Timeline dot */}
                <div style={{
                  position: "absolute",
                  left: "50%", top: 20,
                  transform: "translateX(-50%)",
                  width: 18, height: 18, borderRadius: "50%",
                  background: col.dot,
                  border: "3px solid #fff",
                  boxShadow: `0 0 0 3px ${col.border}44, 0 2px 8px ${col.border}33`,
                  zIndex: 2,
                  transition: "transform 0.15s",
                }} />

                {/* Card + spacer layout */}
                <div style={{
                  display: "flex",
                  alignItems: "flex-start",
                  paddingTop: 10,
                }}>
                  {/* Left slot */}
                  <div style={{ flex: "0 0 calc(50% - 26px)", paddingRight: 16 }}>
                    {side === "left" && (
                      <div
                        onClick={() => toggleExpand(idx)}
                        style={{
                          background: "#fff",
                          border: `2px solid ${col.border}`,
                          borderRadius: 14,
                          padding: "12px 16px",
                          cursor: "pointer",
                          boxShadow: "0 2px 10px rgba(0,0,0,0.06)",
                          transition: "all 0.15s",
                          position: "relative",
                        }}
                        onMouseEnter={e => {
                          e.currentTarget.style.boxShadow = `0 6px 20px ${col.border}33`;
                          e.currentTarget.style.transform = "translateY(-1px)";
                        }}
                        onMouseLeave={e => {
                          e.currentTarget.style.boxShadow = "0 2px 10px rgba(0,0,0,0.06)";
                          e.currentTarget.style.transform = "translateY(0)";
                        }}
                      >
                        <div style={{
                          display: "inline-flex", alignItems: "center", gap: 5,
                          background: col.bg, border: `1.5px solid ${col.border}`,
                          borderRadius: 20, padding: "3px 10px", marginBottom: 8,
                        }}>
                          <Clock size={10} color={col.dot} />
                          <span style={{ fontSize: 11, fontWeight: 800, color: col.text }}>
                            {event.date}
                          </span>
                        </div>
                        <div style={{ fontWeight: 800, fontSize: 13.5, color: "#0f172a", marginBottom: 4, lineHeight: 1.4 }}>
                          {event.label}
                        </div>
                        {event.description && (
                          <div style={{
                            fontSize: 12.5, color: "#475569", lineHeight: 1.6,
                            maxHeight: isExpanded ? "none" : "4em",
                            overflow: "hidden",
                          }}>
                            {event.description}
                          </div>
                        )}
                        {event.description && event.description.length > 80 && (
                          <div style={{ display: "flex", alignItems: "center", gap: 4, marginTop: 6, fontSize: 11, fontWeight: 700, color: col.text }}>
                            {isExpanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                            {isExpanded ? "Less" : "More"}
                          </div>
                        )}
                        {/* Right-pointing arrow */}
                        <div style={{
                          position: "absolute", right: -10, top: 20,
                          borderTop: "8px solid transparent", borderBottom: "8px solid transparent",
                          borderLeft: `10px solid ${col.border}`,
                        }} />
                      </div>
                    )}
                  </div>

                  {/* Spine space (52px) */}
                  <div style={{ flex: "0 0 52px" }} />

                  {/* Right slot */}
                  <div style={{ flex: "0 0 calc(50% - 26px)", paddingLeft: 16 }}>
                    {side === "right" && (
                      <div
                        onClick={() => toggleExpand(idx)}
                        style={{
                          background: "#fff",
                          border: `2px solid ${col.border}`,
                          borderRadius: 14,
                          padding: "12px 16px",
                          cursor: "pointer",
                          boxShadow: "0 2px 10px rgba(0,0,0,0.06)",
                          transition: "all 0.15s",
                          position: "relative",
                        }}
                        onMouseEnter={e => {
                          e.currentTarget.style.boxShadow = `0 6px 20px ${col.border}33`;
                          e.currentTarget.style.transform = "translateY(-1px)";
                        }}
                        onMouseLeave={e => {
                          e.currentTarget.style.boxShadow = "0 2px 10px rgba(0,0,0,0.06)";
                          e.currentTarget.style.transform = "translateY(0)";
                        }}
                      >
                        <div style={{
                          display: "inline-flex", alignItems: "center", gap: 5,
                          background: col.bg, border: `1.5px solid ${col.border}`,
                          borderRadius: 20, padding: "3px 10px", marginBottom: 8,
                        }}>
                          <Clock size={10} color={col.dot} />
                          <span style={{ fontSize: 11, fontWeight: 800, color: col.text }}>
                            {event.date}
                          </span>
                        </div>
                        <div style={{ fontWeight: 800, fontSize: 13.5, color: "#0f172a", marginBottom: 4, lineHeight: 1.4 }}>
                          {event.label}
                        </div>
                        {event.description && (
                          <div style={{
                            fontSize: 12.5, color: "#475569", lineHeight: 1.6,
                            maxHeight: isExpanded ? "none" : "4em",
                            overflow: "hidden",
                          }}>
                            {event.description}
                          </div>
                        )}
                        {event.description && event.description.length > 80 && (
                          <div style={{ display: "flex", alignItems: "center", gap: 4, marginTop: 6, fontSize: 11, fontWeight: 700, color: col.text }}>
                            {isExpanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                            {isExpanded ? "Less" : "More"}
                          </div>
                        )}
                        {/* Left-pointing arrow */}
                        <div style={{
                          position: "absolute", left: -10, top: 20,
                          borderTop: "8px solid transparent", borderBottom: "8px solid transparent",
                          borderRight: `10px solid ${col.border}`,
                        }} />
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* End cap */}
        <div style={{
          position: "relative", display: "flex", justifyContent: "center", marginTop: 16,
        }}>
          <div style={{
            width: 20, height: 20, borderRadius: "50%",
            background: "#e11d48", border: "3px solid #fff",
            boxShadow: "0 0 0 4px #fecdd344",
          }} />
        </div>
      </div>

      {/* ── Footer: date range + count ─────────────────────────────────────── */}
      <div style={{
        display: "flex", alignItems: "center", gap: 12, padding: "9px 16px",
        borderTop: "1px solid #eef2f7", background: "rgba(255,255,255,0.95)",
        backdropFilter: "blur(8px)", flexWrap: "wrap",
      }}>
        {events.length >= 2 && (
          <>
            <div style={{
              display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: "#475569",
            }}>
              <div style={{ width: 10, height: 10, borderRadius: "50%", background: "#2563eb" }} />
              <strong style={{ color: "#0f172a" }}>Start:</strong> {events[0].date}
            </div>
            <div style={{ color: "#cbd5e1", fontSize: 12 }}>→</div>
            <div style={{
              display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: "#475569",
            }}>
              <div style={{ width: 10, height: 10, borderRadius: "50%", background: "#e11d48" }} />
              <strong style={{ color: "#0f172a" }}>End:</strong> {events[events.length - 1].date}
            </div>
          </>
        )}
        <div style={{ marginLeft: "auto", fontSize: 11.5, color: "#94a3b8", fontStyle: "italic" }}>
          Click any event card to expand details
        </div>
      </div>
    </div>
  );
}