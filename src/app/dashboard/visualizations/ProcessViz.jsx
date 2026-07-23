"use client";

import React, { useEffect, useRef, useState, useCallback } from "react";
import { List, Maximize2, Minimize2 } from "lucide-react";

export default function ProcessViz({ data }) {
  const [isFull, setIsFull] = useState(false);
  const CANVAS_H = 750;
  const containerRef = useRef(null);

  const toggleFullscreen = useCallback(async () => {
    const el = containerRef.current;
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

  const hasPhases = Boolean(data?.phases?.length);

  const colors = [
    { bg: "#e0f2fe", text: "#075985", accent: "#38bdf8" },
    { bg: "#eef2ff", text: "#4338ca", accent: "#7c3aed" },
    { bg: "#ecfdf3", text: "#065f46", accent: "#10b981" },
    { bg: "#fffbeb", text: "#92400e", accent: "#f59e0b" },
    { bg: "#fff1f2", text: "#9f1239", accent: "#f43f5e" },
  ];

  return (
    <div ref={containerRef} style={{
      position: "relative",
      background: "#fff",
      border: "1px solid #e2e8f0",
      borderRadius: 18,
      boxShadow: "0 18px 60px rgba(15,23,42,0.08)",
      padding: 18,
      minHeight: CANVAS_H,
      maxHeight: CANVAS_H,
      overflowY: "auto",
      display: "flex",
      flexDirection: "column",
      gap: 14,
    }}>
      <button onClick={toggleFullscreen} title={isFull ? "Exit fullscreen" : "Enter fullscreen"} style={{
        position: "sticky",
        top: 6,
        alignSelf: "flex-end",
        width: 32,
        height: 32,
        borderRadius: 10,
        border: "1px solid #e2e8f0",
        background: "#fff",
        color: "#475569",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        cursor: "pointer",
        transition: "all 0.15s",
        zIndex: 2,
      }}
        onMouseEnter={e => { e.currentTarget.style.background = "#eef2ff"; e.currentTarget.style.color = "#2563eb"; e.currentTarget.style.borderColor = "#cbd5e1"; }}
        onMouseLeave={e => { e.currentTarget.style.background = "#fff"; e.currentTarget.style.color = "#475569"; e.currentTarget.style.borderColor = "#e2e8f0"; }}
      >{isFull ? <Minimize2 size={14} /> : <Maximize2 size={14} />}</button>

      {!hasPhases && (
        <div style={{
          background: "#fff",
          border: "1px solid #e2e8f0",
          borderRadius: 16,
          padding: 32,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          color: "#94a3b8",
          boxShadow: "0 10px 40px rgba(15,23,42,0.05)",
          width: "100%",
        }}>
          <div style={{ textAlign: "center" }}>
            <List size={40} color="#cbd5e1" className="mx-auto mb-2" />
            <p style={{ margin: 0, fontSize: 14 }}>No process data</p>
          </div>
        </div>
      )}

      {hasPhases && data.phases.map((phase, i) => {
        const c = colors[i % colors.length];
        return (
          <div key={i} style={{
            border: `1px solid ${c.bg}`,
            background: c.bg,
            color: c.text,
            borderRadius: 14,
            padding: 16,
            boxShadow: "0 12px 28px rgba(15,23,42,0.08)",
          }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 10 }}>
              <div style={{
                width: 40,
                height: 40,
                borderRadius: 12,
                background: "#fff",
                color: c.text,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontWeight: 800,
                boxShadow: "0 8px 20px rgba(15,23,42,0.08)",
              }}>{i + 1}</div>
              <div style={{ fontSize: 15, fontWeight: 800, lineHeight: 1.4 }}>{phase.name}</div>
            </div>

            {phase.steps?.length > 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 8, paddingLeft: 6 }}>
                {phase.steps.map((step, j) => (
                  <div key={j} style={{
                    display: "flex",
                    alignItems: "flex-start",
                    gap: 10,
                    padding: "10px 12px",
                    background: "#fff",
                    borderRadius: 12,
                    boxShadow: "0 8px 22px rgba(15,23,42,0.06)",
                  }}>
                    <div style={{
                      width: 26,
                      height: 26,
                      borderRadius: "50%",
                      background: c.accent,
                      color: "#fff",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontSize: 11,
                      fontWeight: 800,
                      marginTop: 2,
                      flexShrink: 0,
                    }}>{j + 1}</div>
                    <p style={{ margin: 0, color: "#0f172a", fontSize: 13, lineHeight: 1.6 }}>{step}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
