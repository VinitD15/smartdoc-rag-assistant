"use client";

import { useEffect, useRef, useState } from "react";
import { Maximize2, Minimize2 } from "lucide-react";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend,
  AreaChart, Area,
} from "recharts";

const CANVAS_H = 750;

// ─── Palette ───────────────────────────────────────────────────────────────────
const PALETTE = [
  "#3b82f6", "#10b981", "#f59e0b", "#ef4444",
  "#8b5cf6", "#06b6d4", "#f97316", "#64748b",
];

// ─── Helpers ───────────────────────────────────────────────────────────────────

/** Normalise whatever the backend sends into [{name, value, unit}] */
function normalise(data) {
  if (!data) return [];
  if (Array.isArray(data)) {
    return data
      .filter(item => item && typeof item === 'object')  // Filter out nulls, non-objects
      .map((item) => ({
        name:  String(item.label ?? item.name ?? "—").trim(),
        value: (() => {
          const v = item.value;
          // Handle various value formats
          if (typeof v === 'number') return v;
          if (typeof v === 'string') {
            // Remove currency symbols, percentage signs, commas
            const clean = v.replace(/[$,%]/g, '').replace(/,/g, '').trim();
            const num = parseFloat(clean);
            return isNaN(num) ? 0 : num;
          }
          return 0;
        })(),
        unit:  item.unit ?? "",
      }))
      .filter(r => {
        // Filter out invalid entries: empty names or NaN/0 values should be kept strategically
        // But empty names are never useful
        if (!r.name || r.name === "—") return false;
        // Keep entries even if value is 0, as that's valid data
        return true;
      });
  }
  // plain object fallback  {"Revenue": 45}
  return Object.entries(data)
    .map(([k, v]) => ({
      name:  k.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()),
      value: typeof v === 'number' ? v : (parseFloat(v) || 0),
      unit:  "",
    }))
    .filter(r => r.name && r.name.trim());  // Filter out empty names
}

/** Pick the most appropriate chart type based on data shape */
function autoChart(rows) {
  const n = rows.length;
  const hasTime = rows.some((r) =>
    /\d{4}|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|q[1-4]|week|month|year/i.test(r.name)
  );
  if (hasTime) return "area";
  if (n <= 5)  return "pie";
  return "bar";
}

/** Format large numbers cleanly */
function fmt(v) {
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(1)}M`;
  if (v >= 1_000)     return `${(v / 1_000).toFixed(1)}k`;
  return v.toLocaleString();
}

// ─── Custom Tooltip ────────────────────────────────────────────────────────────
function Tip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  const { value, unit } = payload[0].payload;
  return (
    <div style={{
      background: "#0f172a", color: "#f8fafc",
      border: "none", borderRadius: 8,
      padding: "10px 14px", fontSize: 13,
      boxShadow: "0 8px 24px rgba(0,0,0,0.2)",
    }}>
      <p style={{ margin: "0 0 4px", color: "#94a3b8", fontSize: 11 }}>{label || payload[0].payload.name}</p>
      <p style={{ margin: 0, fontWeight: 700, fontSize: 16 }}>
        {fmt(value)}{unit ? <span style={{ fontWeight: 400, color: "#94a3b8", marginLeft: 4 }}>{unit}</span> : null}
      </p>
    </div>
  );
}

// ─── Pie centre label ──────────────────────────────────────────────────────────
function PieInnerLabel({ cx, cy, midAngle, innerRadius, outerRadius, percent }) {
  if (percent < 0.06) return null;
  const RAD = Math.PI / 180;
  const r   = innerRadius + (outerRadius - innerRadius) * 0.55;
  return (
    <text
      x={cx + r * Math.cos(-midAngle * RAD)}
      y={cy + r * Math.sin(-midAngle * RAD)}
      fill="#fff" textAnchor="middle" dominantBaseline="central"
      style={{ fontSize: 12, fontWeight: 700 }}
    >
      {`${(percent * 100).toFixed(0)}%`}
    </text>
  );
}

// ─── Tab button ────────────────────────────────────────────────────────────────
function Tab({ active, onClick, children }) {
  return (
    <button
      onClick={onClick}
      style={{
        padding: "6px 14px", borderRadius: 6, border: "none",
        cursor: "pointer", fontSize: 12, fontWeight: 600,
        letterSpacing: "0.03em",
        background: active ? "#3b82f6" : "transparent",
        color:      active ? "#fff"    : "#94a3b8",
        transition: "all 0.15s",
      }}
    >
      {children}
    </button>
  );
}

// ─── MAIN COMPONENT ────────────────────────────────────────────────────────────
export default function ChartWidget({ data, title, insights, analytics }) {
  const rows = normalise(data);

  const [isFull, setIsFull] = useState(false);
  const containerRef = useRef(null);

  // If backend passed analytics, use them; otherwise derive quick stats from rows
  const derivedAnalytics = (() => {
    if (analytics && typeof analytics === "object") return analytics;
    const values = rows.map(r => r.value);
    if (!values.length) return { count: 0, sum: 0, mean: 0, median: 0, min: 0, max: 0, stdev: 0 };
    const sorted = [...values].sort((a, b) => a - b);
    const n = sorted.length;
    const total = values.reduce((s, v) => s + v, 0);
    const mean = total / n;
    const mid = Math.floor(n / 2);
    const median = n % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
    const stdev = n < 2 ? 0 : Math.sqrt(sorted.reduce((s, v) => s + Math.pow(v - mean, 2), 0) / (n - 1));
    return {
      count: n,
      sum: Number(total.toFixed(2)),
      mean: Number(mean.toFixed(2)),
      median: Number(median.toFixed(2)),
      min: sorted[0],
      max: sorted[sorted.length - 1],
      stdev: Number(stdev.toFixed(2)),
    };
  })();

  const toggleFullscreen = async () => {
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
  };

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

  const [view, setView] = useState(() => autoChart(rows));

  // ── Empty state ──
  if (rows.length === 0) {
    return (
      <div style={{
        display: "flex", flexDirection: "column", alignItems: "center",
        justifyContent: "center", height: 260, gap: 10,
        color: "#94a3b8", fontFamily: "inherit",
      }}>
        <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
          <rect x="3" y="12" width="4" height="9" rx="1" />
          <rect x="10" y="6" width="4" height="15" rx="1" />
          <rect x="17" y="9" width="4" height="12" rx="1" />
        </svg>
        <p style={{ margin: 0, fontSize: 14 }}>No metrics data available</p>
      </div>
    );
  }

  const total  = rows.reduce((s, r) => s + r.value, 0);
  const maxVal = Math.max(...rows.map((r) => r.value));
  const topRow = rows.reduce((a, b) => (a.value > b.value ? a : b));

  return (
    <div ref={containerRef} style={{ fontFamily: "inherit", display: "flex", flexDirection: "column", gap: 0, minHeight: CANVAS_H }}>

      {/* ── Header row ─────────────────────────────────────────────────────── */}
      <div style={{
        display: "flex", alignItems: "flex-start",
        justifyContent: "space-between", marginBottom: 20,
      }}>
        {/* Title + quick summary */}
        <div>
          <h3 style={{ margin: "0 0 4px", fontSize: 17, fontWeight: 700, color: "#0f172a" }}>
            {title || "Metrics"}
          </h3>
          <p style={{ margin: 0, fontSize: 12, color: "#94a3b8" }}>
            {rows.length} data point{rows.length !== 1 ? "s" : ""} · largest: <strong style={{ color: "#0f172a" }}>{topRow.name}</strong>
          </p>
        </div>

        {/* View tabs */}
        <div style={{
          display: "flex", gap: 2,
          background: "#f1f5f9", borderRadius: 8, padding: 3,
        }}>
          <Tab active={view === "bar"}   onClick={() => setView("bar")}>Bar</Tab>
          <Tab active={view === "pie"}   onClick={() => setView("pie")}>Pie</Tab>
          <Tab active={view === "area"}  onClick={() => setView("area")}>Trend</Tab>
          <Tab active={view === "table"} onClick={() => setView("table")}>Table</Tab>
        </div>

        <button
          onClick={toggleFullscreen}
          title={isFull ? "Exit fullscreen" : "Enter fullscreen"}
          style={{
            width: 32, height: 32,
            borderRadius: 8,
            border: "1px solid #e2e8f0",
            background: "#fff",
            color: "#64748b",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            cursor: "pointer",
            marginLeft: 10,
            transition: "all 0.15s",
          }}
          onMouseEnter={e => { e.currentTarget.style.background = "#eef2ff"; e.currentTarget.style.color = "#2563eb"; e.currentTarget.style.borderColor = "#cbd5e1"; }}
          onMouseLeave={e => { e.currentTarget.style.background = "#fff"; e.currentTarget.style.color = "#64748b"; e.currentTarget.style.borderColor = "#e2e8f0"; }}
        >{isFull ? <Minimize2 size={14} /> : <Maximize2 size={14} />}</button>
      </div>

      {/* ── Quick stat pills ────────────────────────────────────────────────── */}
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 20 }}>
        {[
          { label: "Total", value: fmt(derivedAnalytics.sum) },
          { label: "Mean", value: fmt(derivedAnalytics.mean) },
          { label: "Median", value: fmt(derivedAnalytics.median) },
          { label: "Min", value: fmt(derivedAnalytics.min) },
          { label: "Max", value: fmt(derivedAnalytics.max) },
          { label: "Items", value: derivedAnalytics.count },
        ].map(({ label, value }) => (
          <div key={label} style={{
            background: "#f8fafc", border: "1px solid #e2e8f0",
            borderRadius: 8, padding: "8px 16px", textAlign: "center", minWidth: 80,
          }}>
            <p style={{ margin: "0 0 2px", fontSize: 11, color: "#94a3b8", fontWeight: 600, letterSpacing: "0.05em", textTransform: "uppercase" }}>{label}</p>
            <p style={{ margin: 0, fontSize: 18, fontWeight: 700, color: "#0f172a" }}>{value}</p>
          </div>
        ))}
      </div>

      {/* ── Chart ──────────────────────────────────────────────────────────── */}
      <div style={{ background: "#fafafa", borderRadius: 10, border: "1px solid #f1f5f9", padding: "20px 16px 10px" }}>

        {/* Bar */}
        {view === "bar" && (
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={rows} margin={{ top: 4, right: 8, left: 0, bottom: 48 }} barCategoryGap="30%">
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis
                dataKey="name" tick={{ fontSize: 11, fill: "#94a3b8" }}
                angle={-35} textAnchor="end" interval={0}
                axisLine={false} tickLine={false}
              />
              <YAxis
                tick={{ fontSize: 11, fill: "#94a3b8" }}
                axisLine={false} tickLine={false}
                tickFormatter={fmt} width={44}
              />
              <Tooltip content={<Tip />} cursor={{ fill: "#f1f5f9" }} />
              <Bar dataKey="value" radius={[5, 5, 0, 0]} maxBarSize={56}>
                {rows.map((_, i) => (
                  <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        )}

        {/* Pie */}
        {view === "pie" && (
          <ResponsiveContainer width="100%" height={260}>
            <PieChart>
              <Pie
                data={rows} dataKey="value" nameKey="name"
                cx="50%" cy="50%" outerRadius={105} innerRadius={52}
                labelLine={false} label={PieInnerLabel}
              >
                {rows.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}
              </Pie>
              <Tooltip content={<Tip />} />
              <Legend
                iconType="circle" iconSize={9}
                formatter={(v) => <span style={{ fontSize: 12, color: "#475569" }}>{v}</span>}
              />
            </PieChart>
          </ResponsiveContainer>
        )}

        {/* Area / Trend */}
        {view === "area" && (
          <ResponsiveContainer width="100%" height={260}>
            <AreaChart data={rows} margin={{ top: 4, right: 8, left: 0, bottom: 48 }}>
              <defs>
                <linearGradient id="grad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%"  stopColor="#3b82f6" stopOpacity={0.2} />
                  <stop offset="95%" stopColor="#3b82f6" stopOpacity={0}   />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis
                dataKey="name" tick={{ fontSize: 11, fill: "#94a3b8" }}
                angle={-35} textAnchor="end" interval={0}
                axisLine={false} tickLine={false}
              />
              <YAxis
                tick={{ fontSize: 11, fill: "#94a3b8" }}
                axisLine={false} tickLine={false}
                tickFormatter={fmt} width={44}
              />
              <Tooltip content={<Tip />} />
              <Area
                type="monotone" dataKey="value"
                stroke="#3b82f6" strokeWidth={2.5}
                fill="url(#grad)"
                dot={{ fill: "#3b82f6", r: 4, strokeWidth: 0 }}
                activeDot={{ r: 6, fill: "#0f172a" }}
              />
            </AreaChart>
          </ResponsiveContainer>
        )}

        {/* Table */}
        {view === "table" && (
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <thead>
                <tr>
                  {["#", "Metric", "Value", "Share"].map((h, i) => (
                    <th key={h} style={{
                      padding: "8px 12px",
                      textAlign: i >= 2 ? "right" : "left",
                      color: "#64748b", fontWeight: 600,
                      fontSize: 11, textTransform: "uppercase",
                      letterSpacing: "0.06em",
                      borderBottom: "2px solid #e2e8f0",
                    }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, i) => {
                  const pct = total > 0 ? (row.value / total) * 100 : 0;
                  return (
                    <tr key={i} style={{ borderBottom: "1px solid #f8fafc" }}>
                      {/* Rank */}
                      <td style={{ padding: "10px 12px", color: "#cbd5e1", fontSize: 12, fontWeight: 700, width: 32 }}>
                        {i + 1}
                      </td>
                      {/* Name */}
                      <td style={{ padding: "10px 12px", color: "#0f172a", fontWeight: 500 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                          <div style={{ width: 8, height: 8, borderRadius: "50%", flexShrink: 0, background: PALETTE[i % PALETTE.length] }} />
                          {row.name}
                        </div>
                      </td>
                      {/* Value */}
                      <td style={{ padding: "10px 12px", textAlign: "right", fontWeight: 700, color: "#0f172a" }}>
                        {fmt(row.value)}
                        {row.unit && <span style={{ color: "#94a3b8", fontWeight: 400, marginLeft: 4, fontSize: 11 }}>{row.unit}</span>}
                      </td>
                      {/* Share bar + % */}
                      <td style={{ padding: "10px 12px", textAlign: "right" }}>
                        <div style={{ display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 8 }}>
                          <div style={{ width: 64, height: 6, background: "#e2e8f0", borderRadius: 3, overflow: "hidden" }}>
                            <div style={{
                              width: `${(row.value / maxVal) * 100}%`, height: "100%",
                              background: PALETTE[i % PALETTE.length], borderRadius: 3,
                              transition: "width 0.4s ease",
                            }} />
                          </div>
                          <span style={{ fontSize: 12, color: "#64748b", minWidth: 38, textAlign: "right" }}>
                            {pct.toFixed(1)}%
                          </span>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
              {/* Totals row */}
              <tfoot>
                <tr style={{ borderTop: "2px solid #e2e8f0" }}>
                  <td colSpan={2} style={{ padding: "10px 12px", fontWeight: 700, color: "#64748b", fontSize: 12, textTransform: "uppercase", letterSpacing: "0.05em" }}>Total</td>
                  <td style={{ padding: "10px 12px", textAlign: "right", fontWeight: 700, color: "#0f172a" }}>{fmt(total)}</td>
                  <td style={{ padding: "10px 12px", textAlign: "right", color: "#94a3b8", fontSize: 12 }}>100%</td>
                </tr>
              </tfoot>
            </table>
          </div>
        )}
      </div>

      {/* ── Insights ─────────────────────────────────────────────────────────── */}
      {(insights || derivedAnalytics.count > 0) && (
        <div style={{
          marginTop: 14, padding: "12px 16px",
          background: "#eff6ff", border: "1px solid #bfdbfe",
          borderRadius: 8, fontSize: 13, color: "#1e40af", lineHeight: 1.65,
        }}>
          <span style={{ fontWeight: 700 }}>💡 Insight: </span>
          {insights || `Top value ${fmt(maxVal)}; mean ${fmt(derivedAnalytics.mean)} across ${derivedAnalytics.count} items.`}
          {derivedAnalytics.stdev ? (
            <span style={{ marginLeft: 6, color: "#475569" }}>
              (Spread: σ={fmt(derivedAnalytics.stdev)})
            </span>
          ) : null}
        </div>
      )}
    </div>
  );
}