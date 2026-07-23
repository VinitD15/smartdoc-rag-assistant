"use client";

import React, { useEffect, useRef, useState, useCallback } from "react";
import { Network, ZoomIn, ZoomOut, RotateCcw, Maximize2, Minimize2, Crosshair } from "lucide-react";

// ── Color palette ────────────────────────────────────────────────────────────
const PALETTE = [
  "#2563eb", "#7c3aed", "#059669", "#d97706",
  "#e11d48", "#0ea5e9", "#65a30d", "#9333ea",
  "#f97316", "#14b8a6",
];

// ── Simple force-directed layout ─────────────────────────────────────────────
function forceLayout(nodes, edges, width, height, iterations = 200) {
  const n = nodes.length;
  if (n === 0) return {};

  // Initial positions — spread on a circle to avoid cold-start collapse
  const positions = {};
  nodes.forEach((node, i) => {
    const angle = (i / n) * Math.PI * 2 - Math.PI / 2;
    const r = Math.min(width, height) * 0.32;
    positions[node.id] = {
      x: width / 2 + Math.cos(angle) * r,
      y: height / 2 + Math.sin(angle) * r,
      vx: 0,
      vy: 0,
    };
  });

  const edgeSet = new Set(
    edges.map((e) => `${e.from}__${e.to}`)
  );
  const isLinked = (a, b) =>
    edgeSet.has(`${a}__${b}`) || edgeSet.has(`${b}__${a}`);

  const REPULSE = 3500;
  const ATTRACT = 0.04;
  const IDEAL   = Math.max(80, Math.min(160, (Math.min(width, height) * 0.5) / Math.sqrt(n)));
  const DAMP    = 0.85;
  const PADDING = 50;

  for (let iter = 0; iter < iterations; iter++) {
    // Repulsion between every pair
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = nodes[i], b = nodes[j];
        const pa = positions[a.id], pb = positions[b.id];
        const dx = pa.x - pb.x, dy = pa.y - pb.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const force = REPULSE / (dist * dist);
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        pa.vx += fx; pa.vy += fy;
        pb.vx -= fx; pb.vy -= fy;
      }
    }

    // Attraction along edges
    edges.forEach((edge) => {
      const pa = positions[edge.from], pb = positions[edge.to];
      if (!pa || !pb) return;
      const dx = pb.x - pa.x, dy = pb.y - pa.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      const force = ATTRACT * (dist - IDEAL);
      const fx = (dx / dist) * force;
      const fy = (dy / dist) * force;
      pa.vx += fx; pa.vy += fy;
      pb.vx -= fx; pb.vy -= fy;
    });

    // Center gravity
    nodes.forEach((node) => {
      const p = positions[node.id];
      p.vx += (width / 2 - p.x) * 0.005;
      p.vy += (height / 2 - p.y) * 0.005;
    });

    // Integrate + damp + clamp
    nodes.forEach((node) => {
      const p = positions[node.id];
      p.vx *= DAMP; p.vy *= DAMP;
      p.x = Math.max(PADDING, Math.min(width - PADDING, p.x + p.vx));
      p.y = Math.max(PADDING, Math.min(height - PADDING, p.y + p.vy));
    });
  }

  return positions;
}

// ── Main component ───────────────────────────────────────────────────────────
export default function GraphViz({ data }) {
  const nodes = data?.nodes || [];
  const edges = data?.edges || [];

  const [zoom,    setZoom]    = useState(1);
  const [pan,     setPan]     = useState({ x: 0, y: 0 });
  const [dragging,setDragging]= useState(false);
  const [dragStart,setDragStart]= useState({ x: 0, y: 0 });
  const [positions,setPositions]= useState({});
  const [hovered, setHovered] = useState(null);
  const [focused, setFocused] = useState(false);
  const [isFull,  setIsFull]  = useState(false);
  const containerRef = useRef(null);
  const svgRef = useRef(null);

  const W = 900, H = 540;
  const CANVAS_H = 750;
  const PAN_STEP = 28;

  // Run layout when nodes/edges change
  useEffect(() => {
    if (!nodes.length) return;
    const pos = forceLayout(nodes, edges, W, H, 300);
    setPositions(pos);
  }, [nodes.length, edges.length]);

  // Interaction handlers
  const onMouseDown = useCallback((e) => {
    setDragging(true);
    setDragStart({ x: e.clientX - pan.x, y: e.clientY - pan.y });
  }, [pan.x, pan.y]);

  const onMouseMove = useCallback((e) => {
    if (!dragging) return;
    setPan({ x: e.clientX - dragStart.x, y: e.clientY - dragStart.y });
  }, [dragging, dragStart.x, dragStart.y]);

  const onMouseUp = useCallback(() => {
    setDragging(false);
  }, []);

  const onWheel = useCallback((e) => {
    e.preventDefault();
    const factor = 1 - e.deltaY * 0.001; // smooth zoom
    setZoom((z) => Math.min(3, Math.max(0.3, z * factor)));
  }, []);

  const onKeyDown = useCallback((e) => {
    if (e.key === "+" || e.key === "=") { setZoom((z) => Math.min(3, z + 0.1)); e.preventDefault(); }
    if (e.key === "-" || e.key === "_") { setZoom((z) => Math.max(0.3, z - 0.1)); e.preventDefault(); }
    if (e.key === "ArrowUp") { setPan((p) => ({ ...p, y: p.y + PAN_STEP })); e.preventDefault(); }
    if (e.key === "ArrowDown") { setPan((p) => ({ ...p, y: p.y - PAN_STEP })); e.preventDefault(); }
    if (e.key === "ArrowLeft") { setPan((p) => ({ ...p, x: p.x + PAN_STEP })); e.preventDefault(); }
    if (e.key === "ArrowRight") { setPan((p) => ({ ...p, x: p.x - PAN_STEP })); e.preventDefault(); }
    if (e.key === "0") { setZoom(1); setPan({ x: 0, y: 0 }); }
  }, [PAN_STEP]);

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

  // Assign stable colors by node id
  const nodeColor = useCallback((id) => {
    let hash = 0;
    for (let i = 0; i < id.length; i++) hash = (hash * 31 + id.charCodeAt(i)) >>> 0;
    return PALETTE[hash % PALETTE.length];
  }, []);

  if (!nodes.length) {
    return (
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
      }}>
        <div style={{ textAlign: "center" }}>
          <Network size={40} color="#cbd5e1" className="mx-auto mb-3" />
          <p style={{ margin: 0, fontSize: 14 }}>No graph data</p>
        </div>
      </div>
    );
  }

  const isReady = Object.keys(positions).length > 0;

  // Node radius scales down for many nodes
  const nodeR = Math.max(18, Math.min(28, 36 - nodes.length * 0.4));
  const fontSize = Math.max(9, Math.min(12, nodeR * 0.55));

  return (
    <div
      ref={containerRef}
      tabIndex={0}
      onKeyDown={onKeyDown}
      aria-label="Interactive relationship graph. Use mouse drag to pan, scroll to zoom, arrows to pan, plus/minus to zoom, zero to reset."
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      style={{
        width: "100%",
        background: "#fff",
        border: "1px solid #e2e8f0",
        borderRadius: 18,
        overflow: "hidden",
        boxShadow: focused
          ? "0 18px 60px rgba(15,23,42,0.08), 0 0 0 3px #dbeafe"
          : "0 18px 60px rgba(15,23,42,0.08)",
        display: "flex",
        flexDirection: "column",
        outline: "none",
      }}
    >
      {/* Header */}
      <div style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "14px 16px",
        borderBottom: "1px solid #eef2f7",
        background: "#fafafa",
        gap: 12,
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
          <div style={{
            width: 34,
            height: 34,
            borderRadius: 10,
            background: "linear-gradient(135deg,#1d4ed8,#7c3aed)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            boxShadow: "0 8px 20px rgba(59,130,246,0.18)",
            color: "#fff",
            flexShrink: 0,
          }}>
            <Network size={16} />
          </div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontSize: 15, fontWeight: 700, color: "#0f172a", lineHeight: 1.4 }}>Relationship Graph</div>
            <div style={{ fontSize: 12, color: "#94a3b8" }}>{nodes.length} nodes · {edges.length} edges</div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {[{ t: "Zoom in", icon: <ZoomIn size={13} />, fn: () => setZoom(z => Math.min(3, z + 0.15)) },
            { t: "Zoom out", icon: <ZoomOut size={13} />, fn: () => setZoom(z => Math.max(0.3, z - 0.15)) },
            { t: "Reset", icon: <RotateCcw size={13} />, fn: () => { setZoom(1); setPan({ x: 0, y: 0 }); } },
            { t: "Center", icon: <Crosshair size={13} />, fn: () => { setPan({ x: 0, y: 0 }); }, },
          ].map(({ t, icon, fn }) => (
            <button key={t} title={t} onClick={fn}
              style={{
                width: 32, height: 32,
                border: "1px solid #e2e8f0",
                borderRadius: 8,
                background: "#fff",
                color: "#475569",
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                transition: "all 0.15s",
              }}
              onMouseEnter={e => { e.currentTarget.style.background = "#f8fafc"; e.currentTarget.style.color = "#0f172a"; e.currentTarget.style.borderColor = "#cbd5e1"; }}
              onMouseLeave={e => { e.currentTarget.style.background = "#fff"; e.currentTarget.style.color = "#475569"; e.currentTarget.style.borderColor = "#e2e8f0"; }}
            >{icon}</button>
          ))}
          <span style={{ fontSize: 11, color: "#94a3b8", minWidth: 42, textAlign: "right" }}>{Math.round(zoom * 100)}%</span>
          <button title={isFull ? "Exit fullscreen" : "Enter fullscreen"} onClick={toggleFullscreen}
            style={{
              width: 32, height: 32,
              border: "1px solid #e2e8f0",
              borderRadius: 8,
              background: "#fff",
              color: "#475569",
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              transition: "all 0.15s",
            }}
            onMouseEnter={e => { e.currentTarget.style.background = "#f8fafc"; e.currentTarget.style.color = "#0f172a"; e.currentTarget.style.borderColor = "#cbd5e1"; }}
            onMouseLeave={e => { e.currentTarget.style.background = "#fff"; e.currentTarget.style.color = "#475569"; e.currentTarget.style.borderColor = "#e2e8f0"; }}
          >{isFull ? <Minimize2 size={13} /> : <Maximize2 size={13} />}</button>
        </div>
      </div>

      {/* Canvas */}
      <div
        style={{ position: "relative", overflow: "hidden", height: CANVAS_H, cursor: dragging ? "grabbing" : "grab", background: "#f8fafc" }}
        onMouseDown={onMouseDown}
        onMouseMove={onMouseMove}
        onMouseUp={onMouseUp}
        onMouseLeave={onMouseUp}
        onWheel={onWheel}
        role="application"
        aria-label="Graph canvas"
      >
        <svg
          ref={svgRef}
          width="100%" height="100%"
          viewBox={`0 0 ${W} ${H}`}
          style={{
            transform: `translate(${pan.x}px,${pan.y}px) scale(${zoom})`,
            transformOrigin: "center center",
            transition: dragging ? "none" : "transform 0.1s",
          }}
        >
          <defs>
            <pattern id="bg-grid" width="32" height="32" patternUnits="userSpaceOnUse">
              <path d="M 32 0 L 0 0 0 32" fill="none" stroke="#e2e8f0" strokeWidth="0.6" />
            </pattern>
          </defs>
          <rect x="-400" y="-400" width="1800" height="1400" fill="url(#bg-grid)" />
          <defs>
            <marker id="arrow" markerWidth="8" markerHeight="8"
              refX="6" refY="3" orient="auto">
              <path d="M0,0 L0,6 L8,3 z" fill="#94a3b8" />
            </marker>
          </defs>

          {/* Edges */}
          {isReady && edges.map((edge, i) => {
            const a = positions[edge.from];
            const b = positions[edge.to];
            if (!a || !b) return null;

            const dx = b.x - a.x, dy = b.y - a.y;
            const len = Math.sqrt(dx * dx + dy * dy) || 1;
            const pad = nodeR + 4;
            const x1 = a.x + (dx / len) * pad;
            const y1 = a.y + (dy / len) * pad;
            const x2 = b.x - (dx / len) * pad;
            const y2 = b.y - (dy / len) * pad;
            const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;

            const isHighlighted = hovered === edge.from || hovered === edge.to;

            return (
              <g key={`e-${i}`}>
                <line
                  x1={x1} y1={y1} x2={x2} y2={y2}
                  stroke={isHighlighted ? "#2563eb" : "#cbd5e1"}
                  strokeWidth={isHighlighted ? 2 : 1.2}
                  strokeOpacity={hovered && !isHighlighted ? 0.25 : 1}
                  markerEnd="url(#arrow)"
                />
                {edge.label && (
                  <text x={mx} y={my - 5}
                    textAnchor="middle"
                    fontSize={10}
                    fill={isHighlighted ? "#2563eb" : "#94a3b8"}
                    fontWeight={isHighlighted ? "600" : "400"}
                    className="select-none pointer-events-none"
                    style={{ paintOrder: "stroke", stroke: "#f8fafc", strokeWidth: 3 }}
                  >
                    {edge.label.length > 18 ? edge.label.slice(0, 17) + "…" : edge.label}
                  </text>
                )}
              </g>
            );
          })}

          {/* Nodes */}
          {isReady && nodes.map((node) => {
            const p = positions[node.id];
            if (!p) return null;
            const color = nodeColor(String(node.id));
            const label = String(node.label || node.id);
            const isHov = hovered === node.id;

            const words = label.split(" ");
            const line1 = words.slice(0, Math.ceil(words.length / 2)).join(" ");
            const line2 = words.length > 1 ? words.slice(Math.ceil(words.length / 2)).join(" ") : null;

            return (
              <g key={node.id}
                onMouseEnter={() => setHovered(node.id)}
                onMouseLeave={() => setHovered(null)}
                style={{ cursor: "pointer" }}
                aria-label={`Node ${label}`}
              >
                {isHov && (
                  <circle cx={p.x} cy={p.y} r={nodeR + 6}
                    fill={color} fillOpacity={0.15} />
                )}
                <circle
                  cx={p.x} cy={p.y} r={nodeR}
                  fill={color} fillOpacity={isHov ? 0.22 : 0.12}
                  stroke={color} strokeWidth={isHov ? 2.5 : 1.8}
                />
                {line2 ? (
                  <>
                    <text x={p.x} y={p.y - 2}
                      textAnchor="middle" dominantBaseline="middle"
                      fontSize={fontSize} fontWeight="600"
                      fill={color}
                      className="select-none pointer-events-none"
                      style={{ paintOrder: "stroke", stroke: "#fff", strokeWidth: 3 }}
                    >
                      {line1.length > 12 ? line1.slice(0, 11) + "…" : line1}
                    </text>
                    <text x={p.x} y={p.y + fontSize + 1}
                      textAnchor="middle" dominantBaseline="middle"
                      fontSize={fontSize} fontWeight="600"
                      fill={color}
                      className="select-none pointer-events-none"
                      style={{ paintOrder: "stroke", stroke: "#fff", strokeWidth: 3 }}
                    >
                      {line2.length > 12 ? line2.slice(0, 11) + "…" : line2}
                    </text>
                  </>
                ) : (
                  <text x={p.x} y={p.y}
                    textAnchor="middle" dominantBaseline="middle"
                    fontSize={fontSize} fontWeight="600"
                    fill={color}
                    className="select-none pointer-events-none"
                    style={{ paintOrder: "stroke", stroke: "#fff", strokeWidth: 3 }}
                  >
                    {label.length > 14 ? label.slice(0, 13) + "…" : label}
                  </text>
                )}

                {isHov && label.length > 13 && (
                  <g>
                    <rect
                      x={p.x - label.length * 3.4}
                      y={p.y - nodeR - 24}
                      width={label.length * 6.8}
                      height={20}
                      rx={5}
                      fill="#0f172a"
                      fillOpacity={0.88}
                    />
                    <text
                      x={p.x} y={p.y - nodeR - 10}
                      textAnchor="middle" dominantBaseline="middle"
                      fontSize={10} fill="#fff"
                      className="select-none pointer-events-none"
                    >
                      {label}
                    </text>
                  </g>
                )}
              </g>
            );
          })}
        </svg>

        {!isReady && (
          <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center" }}>
            <span style={{ fontSize: 12, color: "#94a3b8", animation: "pulse 1.5s ease-in-out infinite" }}>Computing layout…</span>
          </div>
        )}
      </div>

      <div style={{
        padding: "10px 14px",
        borderTop: "1px solid #f1f5f9",
        background: "#fafafa",
        fontSize: 11.5,
        color: "#94a3b8",
      }}>
        Scroll to zoom · drag to pan · hover to highlight · arrows to pan · +/- to zoom · 0 to reset
      </div>
    </div>
  );
}
