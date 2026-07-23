"use client";

import React from "react";
import { GitCompare, TrendingUp, Award, Minus, Maximize2, Minimize2 } from "lucide-react";

const COLORS = [
  { bg: "#2563eb", light: "#eff6ff", border: "#bfdbfe", text: "#1e40af" },
  { bg: "#7c3aed", light: "#f5f3ff", border: "#ddd6fe", text: "#5b21b6" },
  { bg: "#059669", light: "#ecfdf5", border: "#a7f3d0", text: "#065f46" },
  { bg: "#d97706", light: "#fffbeb", border: "#fde68a", text: "#92400e" },
  { bg: "#e11d48", light: "#fff1f2", border: "#fecdd3", text: "#9f1239" },
  { bg: "#0ea5e9", light: "#f0f9ff", border: "#bae6fd", text: "#075985" },
];

const EMPTY_STRINGS = new Set([
  "not specified", "n/a", "na", "none", "unknown", "not available",
  "not mentioned", "not stated", "unspecified", "—", "-", "–",
  "not mentioned in the text", "not mentioned in the text.",
  "not discussed", "not discussed in the text", "not discussed in the text.",
  "not provided", "not given", "not found", "no data", "no information",
  "information not available", "not applicable", "not present",
  "not present in the text", "not included", "not covered",
]);

function isEmpty(v) {
  if (v == null) return true;
  const s = String(v).trim().toLowerCase().replace(/\.+$/, "");
  return EMPTY_STRINGS.has(s) || s === "";
}

function getColor(i) { return COLORS[i % COLORS.length]; }

function toScore(value) {
  if (value == null) return null;
  if (typeof value === "number") return value;
  const n = parseFloat(value);
  if (Number.isFinite(n)) return n;
  const buckets = [
    [/(excellent|very high|outstanding|best)/i, 1.0],
    [/(high|strong|advanced|robust|good)/i, 0.78],
    [/(medium|moderate|average|fair|balanced)/i, 0.5],
    [/(low|weak|poor|limited|minimal)/i, 0.25],
    [/(none|absent|missing|not supported)/i, 0.05],
    [/(yes|present|available|included|supported)/i, 0.7],
  ];
  for (const [re, s] of buckets) if (re.test(String(value).toLowerCase())) return s;
  return null;
}

function getValueStyle(v) {
  if (!v || isEmpty(v) || String(v).length > 28) return null;
  const lower = String(v).toLowerCase();
  if (/(high|strong|yes|good|excellent|advanced|robust|supported)/i.test(lower))
    return { background: "#ecfdf5", border: "0.5px solid #a7f3d0", color: "#065f46" };
  if (/(low|weak|poor|limited|missing|not supported)/i.test(lower))
    return { background: "#fff1f2", border: "0.5px solid #fecdd3", color: "#9f1239" };
  return null;
}

function Pill({ text, tone }) {
  const tones = {
    blue: { bg: "#e0f2fe", border: "#bae6fd", text: "#075985" },
    violet: { bg: "#eef2ff", border: "#c7d2fe", text: "#4338ca" },
    slate: { bg: "#f8fafc", border: "#e2e8f0", text: "#475569" },
  };
  const t = tones[tone] || tones.slate;
  return (
    <span style={{
      display: "inline-flex",
      alignItems: "center",
      gap: 6,
      padding: "6px 10px",
      borderRadius: 999,
      background: t.bg,
      border: `1px solid ${t.border}`,
      color: t.text,
      fontSize: 12,
      fontWeight: 700,
      whiteSpace: "nowrap",
    }}>
      {text}
    </span>
  );
}

function ScoreBar({ label, score, color, max }) {
  const width = Math.min(100, (score / max) * 100);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <span style={{ fontSize: 13, fontWeight: 700, color: "#0f172a" }}>{label}</span>
        <span style={{ fontSize: 12, color: "#94a3b8" }}>Score {score.toFixed(2)}</span>
      </div>
      <div style={{ width: "100%", height: 8, background: "#e2e8f0", borderRadius: 999, overflow: "hidden" }}>
        <div style={{ width: `${width}%`, height: "100%", background: color, borderRadius: 999, boxShadow: `0 6px 18px ${color}33` }}></div>
      </div>
    </div>
  );
}

export default function ComparisonViz({ data }) {
  const items = Array.isArray(data?.items) ? data.items : [];
  const CANVAS_H = 750;

  if (!items.length) {
    return (
      <div style={{
        background: "#fff",
        border: "1px solid #e2e8f0",
        borderRadius: 16,
        padding: 32,
        textAlign: "center",
        color: "#94a3b8",
        boxShadow: "0 10px 40px rgba(15,23,42,0.05)",
        fontSize: 14,
      }}>
        No comparison data available.
      </div>
    );
  }

  const rawDims = Array.isArray(data?.dimensions) ? data.dimensions.filter(Boolean) : [];
  const fromKeys = items.reduce((acc, item) => {
    Object.keys(item.values || {}).forEach((k) => acc.add(k));
    return acc;
  }, new Set());
  const dimensions = rawDims.length ? rawDims : Array.from(fromKeys);

  const [isFull, setIsFull] = React.useState(false);
  const containerRef = React.useRef(null);

  const [activeDim, setActiveDim] = React.useState(dimensions[0] || null);
  React.useEffect(() => {
    if (dimensions.length && (!activeDim || !dimensions.includes(activeDim))) {
      setActiveDim(dimensions[0]);
    }
  }, [dimensions]);

  const toggleFullscreen = React.useCallback(async () => {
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

  React.useEffect(() => {
    const onFsChange = () => setIsFull(Boolean(document.fullscreenElement));
    const onKey = e => { if (e.key === "Escape" && document.fullscreenElement) document.exitFullscreen?.(); };
    document.addEventListener("fullscreenchange", onFsChange);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("fullscreenchange", onFsChange);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  const confidence = typeof data?.confidence === "number" ? Math.round(data.confidence * 100) : null;

  const scores = items.map((item, i) => ({
    name: item.name,
    score: toScore(item.values?.[activeDim]),
    color: getColor(i),
  }));
  const validScores = scores.filter((s) => s.score !== null);
  const showBars = validScores.length >= 2;
  const maxScore = showBars ? Math.max(...validScores.map((s) => s.score), 0.001) : 1;

  const itemsWithDesc = items.filter((it) => it.description && !isEmpty(it.description));

  return (
    <div ref={containerRef} style={{
      background: "#fff",
      border: "1px solid #e2e8f0",
      borderRadius: 18,
      boxShadow: "0 18px 60px rgba(15,23,42,0.08)",
      padding: 18,
      minHeight: CANVAS_H,
      display: "flex",
      flexDirection: "column",
      gap: 14,
    }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div style={{
          width: 36,
          height: 36,
          borderRadius: 12,
          background: "linear-gradient(135deg,#0ea5e9,#6366f1)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          color: "#fff",
          boxShadow: "0 10px 28px rgba(99,102,241,0.18)",
        }}>
          <GitCompare size={16} />
        </div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 16, fontWeight: 800, color: "#0f172a", lineHeight: 1.4 }}>
            {data.title || "Comparison"}
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 4 }}>
            <Pill text={`${items.length} items`} tone="blue" />
            <Pill text={`${dimensions.length} dimensions`} tone="violet" />
            {confidence !== null && <Pill text={`Confidence ${confidence}%`} tone="slate" />}
          </div>
        </div>
        {data.insights && !isEmpty(data.insights) && (
          <div style={{
            padding: "10px 12px",
            background: "#fffbeb",
            border: "1px solid #fde68a",
            borderRadius: 12,
            color: "#92400e",
            fontSize: 13,
            maxWidth: 380,
            lineHeight: 1.5,
            boxShadow: "0 8px 24px rgba(217,119,6,0.08)",
          }}>
            <strong style={{ marginRight: 6 }}>💡 Insight</strong>{data.insights}
          </div>
        )}
        <button onClick={toggleFullscreen} title={isFull ? "Exit fullscreen" : "Enter fullscreen"} style={{
          width: 34,
          height: 34,
          borderRadius: 10,
          border: "1px solid #e2e8f0",
          background: "#fff",
          color: "#475569",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          cursor: "pointer",
          transition: "all 0.15s",
        }}
          onMouseEnter={e => { e.currentTarget.style.background = "#eef2ff"; e.currentTarget.style.color = "#2563eb"; e.currentTarget.style.borderColor = "#c7d2fe"; }}
          onMouseLeave={e => { e.currentTarget.style.background = "#fff"; e.currentTarget.style.color = "#475569"; e.currentTarget.style.borderColor = "#e2e8f0"; }}
        >{isFull ? <Minimize2 size={14} /> : <Maximize2 size={14} />}</button>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
        {items.map((item, i) => {
          const c = getColor(i);
          return (
            <div key={i} style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              padding: "8px 12px",
              borderRadius: 999,
              background: c.light,
              border: `1px solid ${c.border}`,
              color: c.text,
              fontSize: 12,
              fontWeight: 700,
            }}>
              <span style={{ width: 10, height: 10, borderRadius: "50%", background: c.bg }} />
              {item.name}
            </div>
          );
        })}
      </div>

      {dimensions.length > 1 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {dimensions.map((dim, idx) => {
            const active = dim === activeDim;
            return (
              <button key={idx} onClick={() => setActiveDim(dim)}
                style={{
                  padding: "8px 12px",
                  borderRadius: 10,
                  border: active ? "1px solid #2563eb" : "1px solid #e2e8f0",
                  background: active ? "linear-gradient(135deg,#2563eb,#7c3aed)" : "#fff",
                  color: active ? "#fff" : "#475569",
                  fontSize: 12,
                  fontWeight: 700,
                  boxShadow: active ? "0 10px 26px rgba(59,130,246,0.25)" : "none",
                  cursor: "pointer",
                  transition: "all 0.15s",
                }}
              >
                {dim}
              </button>
            );
          })}
        </div>
      )}

      <div style={{ border: "1px solid #e2e8f0", borderRadius: 14, overflow: "hidden", boxShadow: "0 10px 28px rgba(15,23,42,0.05)" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", tableLayout: "fixed", fontSize: 13 }}>
          <colgroup>
            <col style={{ width: "160px" }} />
            {items.map((_, i) => <col key={i} />)}
          </colgroup>
          <thead>
            <tr style={{ background: "#f8fafc", borderBottom: "1px solid #e2e8f0" }}>
              <th style={{ textAlign: "left", padding: "12px 14px", color: "#94a3b8", fontSize: 11, letterSpacing: 0.5, textTransform: "uppercase" }}>Dimension</th>
              {items.map((item, i) => (
                <th key={i} style={{ padding: "12px 14px", textAlign: "center", color: getColor(i).bg, fontWeight: 800, fontSize: 13 }}>
                  {item.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {dimensions.map((dim, rowIdx) => {
              const isActive = dim === activeDim;
              return (
                <tr key={rowIdx} onClick={() => setActiveDim(dim)}
                  style={{
                    background: isActive ? "#eef2ff" : rowIdx % 2 === 0 ? "#fff" : "#f8fafc",
                    borderBottom: "1px solid #f1f5f9",
                    cursor: "pointer",
                    transition: "background 0.12s ease",
                  }}
                  onMouseEnter={(e) => { if (!isActive) e.currentTarget.style.background = "#f1f5f9"; }}
                  onMouseLeave={(e) => { if (!isActive) e.currentTarget.style.background = rowIdx % 2 === 0 ? "#fff" : "#f8fafc"; }}
                >
                  <td style={{ padding: "12px 14px", verticalAlign: "top" }}>
                    <div style={{ display: "flex", alignItems: "flex-start", gap: 8 }}>
                      {isActive && <span style={{ marginTop: 4, width: 6, height: 6, borderRadius: "50%", background: "#2563eb" }} />}
                      <span style={{ fontSize: 12, fontWeight: 700, color: isActive ? "#1d4ed8" : "#475569", lineHeight: 1.45, wordBreak: "break-word" }}>{dim}</span>
                    </div>
                  </td>
                  {items.map((item, colIdx) => {
                    const val = item.values?.[dim];
                    const display = isEmpty(val) ? null : String(val);
                    const style = display ? getValueStyle(display) : null;
                    return (
                      <td key={colIdx} style={{ padding: "12px 14px", verticalAlign: "top" }}>
                        {display ? (
                          style ? (
                            <span style={{
                              display: "inline-block",
                              padding: "6px 8px",
                              borderRadius: 10,
                              fontSize: 12,
                              fontWeight: 700,
                              ...style,
                            }}>
                              {display}
                            </span>
                          ) : (
                            <span style={{ fontSize: 12, color: "#475569", lineHeight: 1.6 }}>{display}</span>
                          )
                        ) : (
                          <span style={{ color: "#cbd5e1", fontSize: 13 }}>—</span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {showBars && (
        <div style={{
          border: "1px solid #e2e8f0",
          borderRadius: 14,
          padding: 16,
          background: "#fff",
          boxShadow: "0 10px 28px rgba(15,23,42,0.05)",
        }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
            <TrendingUp size={14} color="#2563eb" />
            <span style={{ fontSize: 12, fontWeight: 700, color: "#1f2937" }}>Score comparison — {activeDim}</span>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {scores.map((s, idx) => {
              const c = s.color;
              const pct = s.score !== null ? Math.max(6, (s.score / maxScore) * 100) : 0;
              const isTop = s.score !== null && s.score === maxScore;
              return (
                <div key={idx} style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span style={{ width: 120, fontSize: 12, fontWeight: 700, color: c.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s.name}</span>
                  <div style={{ flex: 1, height: 26, background: "#e2e8f0", borderRadius: 999, overflow: "hidden" }}>
                    {s.score !== null ? (
                      <div style={{
                        width: `${pct}%`,
                        height: "100%",
                        background: c.bg,
                        borderRadius: 999,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "flex-end",
                        paddingRight: 10,
                        color: "#fff",
                        fontSize: 11,
                        fontWeight: 800,
                      }}>
                        {Number.isInteger(s.score) ? s.score : s.score.toFixed(2)}
                      </div>
                    ) : (
                      <div style={{ height: "100%", display: "flex", alignItems: "center", gap: 6, paddingLeft: 10 }}>
                        <Minus size={11} color="#cbd5e1" />
                        <span style={{ fontSize: 11, color: "#94a3b8" }}>no score</span>
                      </div>
                    )}
                  </div>
                  {isTop && (
                    <span style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 6,
                      padding: "6px 10px",
                      borderRadius: 999,
                      background: "#ecfdf3",
                      border: "1px solid #bbf7d0",
                      color: "#047857",
                      fontSize: 11,
                      fontWeight: 800,
                      whiteSpace: "nowrap",
                    }}>
                      <Award size={10} /> Top
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {itemsWithDesc.length > 0 && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(240px,1fr))", gap: 12 }}>
          {itemsWithDesc.map((item, i) => {
            const origIdx = items.indexOf(item);
            const c = getColor(origIdx);
            return (
              <div key={i} style={{
                borderRadius: 14,
                border: `1px solid ${c.border}`,
                background: c.light,
                padding: 14,
                boxShadow: "0 10px 28px rgba(15,23,42,0.05)",
              }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
                  <div style={{
                    width: 30,
                    height: 30,
                    borderRadius: "50%",
                    background: c.bg,
                    color: "#fff",
                    fontSize: 11,
                    fontWeight: 800,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}>
                    {item.name?.slice(0, 2).toUpperCase()}
                  </div>
                  <span style={{ fontSize: 13, fontWeight: 800, color: c.text }}>{item.name}</span>
                </div>
                <p style={{ fontSize: 12, color: "#475569", lineHeight: 1.6, margin: 0 }}>{item.description}</p>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export { ComparisonViz };