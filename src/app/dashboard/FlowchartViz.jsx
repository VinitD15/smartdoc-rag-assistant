"use client";
import React, { useState, useEffect, useRef, useCallback } from "react";
import {
  GitBranch, ZoomIn, ZoomOut, RotateCcw,
  MousePointer, Move, Maximize2, Minimize2,
} from "lucide-react";

// Constants
const NODE_W  = 196;
const NODE_H  = 70;
const SNAP    = 8;
const CANVAS_H = 750;

// Node palette 
const STYLES = {
  start:    { fill: "#d1fae5", stroke: "#059669", glow: "#10b98122", text: "#064e3b", badge: "#059669", tag: "START",    ring: "#34d399" },
  end:      { fill: "#fee2e2", stroke: "#dc2626", glow: "#ef444422", text: "#7f1d1d", badge: "#dc2626", tag: "END",      ring: "#f87171" },
  process:  { fill: "#dbeafe", stroke: "#2563eb", glow: "#3b82f622", text: "#1e3a8a", badge: "#2563eb", tag: "PROCESS",  ring: "#60a5fa" },
  decision: { fill: "#fef9c3", stroke: "#d97706", glow: "#f59e0b22", text: "#78350f", badge: "#d97706", tag: "DECISION", ring: "#fbbf24" },
  data:     { fill: "#f3e8ff", stroke: "#9333ea", glow: "#a855f722", text: "#581c87", badge: "#9333ea", tag: "DATA",     ring: "#c084fc" },
};

const LANE_COLORS = [
  { fill: "#eff6ff", stroke: "#3b82f6", label: "#2563eb", bg: "#dbeafe" },
  { fill: "#f0fdf4", stroke: "#22c55e", label: "#16a34a", bg: "#dcfce7" },
  { fill: "#fff7ed", stroke: "#f97316", label: "#ea580c", bg: "#fed7aa" },
  { fill: "#fdf4ff", stroke: "#a855f7", label: "#9333ea", bg: "#e9d5ff" },
  { fill: "#fff1f2", stroke: "#f43f5e", label: "#e11d48", bg: "#fecdd3" },
];

// Geometry helpers 
const snapV = v => Math.round(v / SNAP) * SNAP;

function getPorts(x, y, type) {
  if (type === "decision") {
    return {
      top:    { x, y: y - NODE_H / 2 - 12 },
      bottom: { x, y: y + NODE_H / 2 + 12 },
      left:   { x: x - NODE_W / 2 + 2, y },
      right:  { x: x + NODE_W / 2 - 2, y },
    };
  }
  if (type === "start" || type === "end") {
    const rx = NODE_W / 2 - 8, ry = NODE_H / 2 - 6;
    return {
      top:    { x, y: y - ry },
      bottom: { x, y: y + ry },
      left:   { x: x - rx, y },
      right:  { x: x + rx, y },
    };
  }
  if (type === "data") {
    return {
      top:    { x, y: y - NODE_H / 2 + 16 },
      bottom: { x, y: y + NODE_H / 2 },
      left:   { x: x - (NODE_W - 20) / 2, y },
      right:  { x: x + (NODE_W - 20) / 2, y },
    };
  }
  return {
    top:    { x, y: y - NODE_H / 2 },
    bottom: { x, y: y + NODE_H / 2 },
    left:   { x: x - NODE_W / 2, y },
    right:  { x: x + NODE_W / 2, y },
  };
}

function edgePath(fx, fy, tx, ty, fromType, toType) {
  const fp = getPorts(fx, fy, fromType);
  const tp = getPorts(tx, ty, toType);
  const dx = tx - fx, dy = ty - fy;
  let sx, sy, ex, ey;

  if (Math.abs(dy) >= Math.abs(dx)) {
    if (dy >= 0) { sx = fp.bottom.x; sy = fp.bottom.y; ex = tp.top.x;    ey = tp.top.y; }
    else          { sx = fp.top.x;    sy = fp.top.y;    ex = tp.bottom.x; ey = tp.bottom.y; }
  } else {
    if (dx >= 0) { sx = fp.right.x; sy = fp.right.y; ex = tp.left.x;  ey = tp.left.y; }
    else          { sx = fp.left.x;  sy = fp.left.y;  ex = tp.right.x; ey = tp.right.y; }
  }

  if (Math.abs(sx - ex) < 2 && Math.abs(sy - ey) > 4)
    return `M ${sx} ${sy} L ${ex} ${ey}`;
  const mid = sy + (ey - sy) * 0.5;
  return `M ${sx} ${sy} C ${sx} ${mid}, ${ex} ${mid}, ${ex} ${ey}`;
}

function wrapLabel(text, maxCh = 17) {
  const words = String(text || "").split(" ");
  const lines = [];
  let cur = "";
  for (const w of words) {
    const test = cur ? cur + " " + w : w;
    if (test.length > maxCh && cur) { lines.push(cur); cur = w; }
    else cur = test;
  }
  if (cur) lines.push(cur);
  return lines.slice(0, 3);
}

// Node shape components
function StartEndNode({ x, y, st, label, selected, onMouseDown }) {
  const rx = NODE_W / 2 - 7, ry = NODE_H / 2 - 6;
  return (
    <g onMouseDown={onMouseDown} style={{ cursor: "grab", userSelect: "none" }}>
      {selected && <ellipse cx={x} cy={y} rx={rx + 10} ry={ry + 10} fill={st.glow} />}
      <ellipse cx={x + 3} cy={y + 5} rx={rx} ry={ry} fill="rgba(0,0,0,0.12)" />
      <ellipse cx={x} cy={y} rx={rx} ry={ry}
        fill={selected ? st.stroke : st.fill}
        stroke={st.stroke} strokeWidth={selected ? 3 : 2.5} />
      <text x={x} y={y + 1} textAnchor="middle" dominantBaseline="middle"
        fontSize={13} fontWeight={800} fill={selected ? "#fff" : st.text}
        fontFamily="'Inter','DM Sans',system-ui,sans-serif"
        style={{ pointerEvents: "none", letterSpacing: "0.03em" }}>
        {label}
      </text>
      {selected && (
        <ellipse cx={x} cy={y} rx={rx + 5} ry={ry + 5}
          fill="none" stroke={st.ring} strokeWidth={2} strokeDasharray="6 4" />
      )}
    </g>
  );
}

function ProcessNode({ x, y, st, label, description, selected, onMouseDown }) {
  const lx = x - NODE_W / 2, ty = y - NODE_H / 2;
  const lines = wrapLabel(label);
  const lh = 15;
  return (
    <g onMouseDown={onMouseDown} style={{ cursor: "grab", userSelect: "none" }}>
      {selected && <rect x={lx - 7} y={ty - 7} width={NODE_W + 14} height={NODE_H + 14} rx={16} fill={st.glow} />}
      <rect x={lx + 3} y={ty + 5} width={NODE_W} height={NODE_H} rx={12} fill="rgba(0,0,0,0.11)" />
      <rect x={lx} y={ty} width={NODE_W} height={NODE_H} rx={12}
        fill={selected ? st.stroke : st.fill} stroke={st.stroke} strokeWidth={selected ? 3 : 2.5} />
      {!selected && (
        <>
          <rect x={lx} y={ty} width={NODE_W} height={22} rx={12} fill={st.badge} />
          <rect x={lx} y={ty + 12} width={NODE_W} height={10} fill={st.badge} />
          <text x={lx + 10} y={ty + 15} fontSize={8} fontWeight={800}
            fill="rgba(255,255,255,0.85)" letterSpacing={1.8}
            fontFamily="'Inter','DM Sans',system-ui,sans-serif"
            style={{ pointerEvents: "none" }}>
            {st.tag}
          </text>
        </>
      )}
      {lines.map((l, i) => (
        <text key={i}
          x={x}
          y={selected ? y + (lines.length > 1 ? -(lines.length - 1) * lh / 2 + i * lh : 1) : ty + 31 + i * lh}
          textAnchor="middle" fontSize={12} fontWeight={700}
          fill={selected ? "#fff" : st.text}
          fontFamily="'Inter','DM Sans',system-ui,sans-serif"
          style={{ pointerEvents: "none" }}>
          {l}
        </text>
      ))}
      {description && !selected && (
        <text x={x} y={ty + NODE_H - 8} textAnchor="middle" fontSize={9} fill="#64748b"
          fontFamily="'Inter','DM Sans',system-ui,sans-serif"
          style={{ pointerEvents: "none" }}>
          {String(description).length > 32
            ? String(description).slice(0, 31) + "…"
            : description}
        </text>
      )}
      {selected && (
        <rect x={lx - 4} y={ty - 4} width={NODE_W + 8} height={NODE_H + 8} rx={15}
          fill="none" stroke={st.ring} strokeWidth={2} strokeDasharray="6 3" />
      )}
    </g>
  );
}

function DecisionNode({ x, y, st, label, selected, onMouseDown }) {
  const hw   = NODE_W / 2 - 2, hh = NODE_H / 2 + 14;
  const pts  = `${x},${y - hh} ${x + hw},${y} ${x},${y + hh} ${x - hw},${y}`;
  const shad = `${x + 3},${y - hh + 3} ${x + hw + 3},${y + 3} ${x + 3},${y + hh + 3} ${x - hw + 3},${y + 3}`;
  const lines = wrapLabel(label, 13);
  const lh    = 14;
  return (
    <g onMouseDown={onMouseDown} style={{ cursor: "grab", userSelect: "none" }}>
      {selected && (
        <polygon points={pts} fill={st.glow}
          transform={`scale(1.1) translate(${-x * 0.1} ${-y * 0.1})`} />
      )}
      <polygon points={shad} fill="rgba(0,0,0,0.09)" />
      <polygon points={pts}
        fill={selected ? st.stroke : st.fill}
        stroke={st.stroke} strokeWidth={selected ? 3 : 2.5} />
      {lines.map((l, i) => (
        <text key={i}
          x={x} y={y + (lines.length > 1 ? -lh / 2 + i * lh + 2 : 3)}
          textAnchor="middle" dominantBaseline="middle"
          fontSize={11.5} fontWeight={700}
          fill={selected ? "#fff" : st.text}
          fontFamily="'Inter','DM Sans',system-ui,sans-serif"
          style={{ pointerEvents: "none" }}>
          {l}
        </text>
      ))}
    </g>
  );
}

function DataNode({ x, y, st, label, selected, onMouseDown }) {
  const w = NODE_W - 18, h = NODE_H, lx = x - w / 2, ty = y - h / 2, cap = 15;
  const lines = wrapLabel(label);
  return (
    <g onMouseDown={onMouseDown} style={{ cursor: "grab", userSelect: "none" }}>
      {selected && (
        <rect x={lx - 7} y={ty + cap - 7} width={w + 14} height={h - cap + 14}
          rx={6} fill={st.glow} />
      )}
      <rect x={lx + 3} y={ty + cap + 4} width={w} height={h - cap}
        fill="rgba(0,0,0,0.09)" />
      <rect x={lx} y={ty + cap} width={w} height={h - cap}
        fill={selected ? st.stroke : st.fill}
        stroke={st.stroke} strokeWidth={selected ? 3 : 2.5} />
      <ellipse cx={x} cy={ty + h} rx={w / 2} ry={cap}
        fill={selected ? st.stroke : st.fill}
        stroke={st.stroke} strokeWidth={selected ? 3 : 2.5} />
      <ellipse cx={x} cy={ty + cap} rx={w / 2} ry={cap}
        fill={st.badge} stroke={st.stroke} strokeWidth={selected ? 3 : 2.5} />
      {lines.map((l, i) => (
        <text key={i}
          x={x} y={y + 8 + (lines.length > 1 ? -8 + i * 14 : 0)}
          textAnchor="middle" fontSize={11.5} fontWeight={700}
          fill={selected ? "#fff" : st.text}
          fontFamily="'Inter','DM Sans',system-ui,sans-serif"
          style={{ pointerEvents: "none" }}>
          {l}
        </text>
      ))}
    </g>
  );
}

function FlowNode({ node, pos, selected, onMouseDown }) {
  const st   = STYLES[node.type] || STYLES.process;
  const { x, y } = pos;
  const type = node.type || "process";
  const props = { x, y, st, label: node.label, description: node.description, selected, onMouseDown };
  if (type === "start" || type === "end") return <StartEndNode {...props} />;
  if (type === "decision")               return <DecisionNode {...props} />;
  if (type === "data")                   return <DataNode {...props} />;
  return <ProcessNode {...props} />;
}

//  Main Component
export default function FlowchartViz({ data }) {
  const [positions, setPositions] = useState({});
  const [selected,  setSelected]  = useState(null);
  const [zoom,      setZoom]      = useState(0.80);
  const [pan,       setPan]       = useState({ x: 50, y: 40 });
  const [mode,      setMode]      = useState("select");
  const [isFull,    setIsFull]    = useState(false);

  const containerRef = useRef(null);
  const svgRef       = useRef(null);
  const dragRef      = useRef(null);
  const panRef       = useRef(null);
  const bgClick      = useRef(false);
  const fitRef       = useRef(false);

  useEffect(() => {
    if (!data?.nodes) return;
    const p = {};
    data.nodes.forEach(n => { p[String(n.id)] = { x: n.x ?? 500, y: n.y ?? 200 }; });
    setPositions(p);
    fitRef.current = false;
  }, [data]);

  if (!data?.nodes?.length) {
    return (
      <div style={{
        display: "flex", alignItems: "center", justifyContent: "center",
        height: 380, background: "#f8faff", borderRadius: 18,
        color: "#94a3b8", flexDirection: "column", gap: 12,
        border: "1px solid #e2e8f0",
      }}>
        <div style={{
          width: 56, height: 56, borderRadius: "50%",
          background: "linear-gradient(135deg,#eff6ff,#f5f3ff)",
          display: "flex", alignItems: "center", justifyContent: "center",
          border: "2px solid #bfdbfe",
        }}>
          <GitBranch size={24} color="#93c5fd" />
        </div>
        <div style={{ textAlign: "center" }}>
          <p style={{ margin: "0 0 6px", fontSize: 15, fontWeight: 800, color: "#334155" }}>
            No flowchart data
          </p>
          <p style={{ margin: 0, fontSize: 13, color: "#94a3b8" }}>
            Try asking: "create a flowchart of…"
          </p>
        </div>
      </div>
    );
  }

  const nodeMap = Object.fromEntries(data.nodes.map(n => [String(n.id), n]));


  const edges  = data.edges  || [];
  const groups = data.groups || [];

  const getPos = id => positions[String(id)] || { x: 500, y: 200 };

  //  Drag node
  const onNodeDown = useCallback((e, nodeId) => {
    e.preventDefault(); e.stopPropagation();
    bgClick.current = false;
    const p = getPos(nodeId);
    dragRef.current = { nodeId, sx: e.clientX, sy: e.clientY, ox: p.x, oy: p.y };
    setSelected(nodeId);
  }, [positions]);

  //  Pan canvas 
  const onSvgDown = useCallback(e => {
    bgClick.current = true;
    if (mode === "pan" || e.button === 1 || e.shiftKey) {
      panRef.current = { sx: e.clientX, sy: e.clientY, opx: pan.x, opy: pan.y };
    }
  }, [mode, pan]);

  const onMove = useCallback(e => {
    if (dragRef.current) {
      const { nodeId, sx, sy, ox, oy } = dragRef.current;
      setPositions(p => ({
        ...p,
        [nodeId]: {
          x: snapV(ox + (e.clientX - sx) / zoom),
          y: snapV(oy + (e.clientY - sy) / zoom),
        },
      }));
      return;
    }
    if (panRef.current) {
      setPan({
        x: panRef.current.opx + (e.clientX - panRef.current.sx),
        y: panRef.current.opy + (e.clientY - panRef.current.sy),
      });
    }
  }, [zoom]);

  const onUp = useCallback(() => {
    if (bgClick.current && !dragRef.current) setSelected(null);
    dragRef.current = null;
    panRef.current  = null;
    bgClick.current = false;
  }, []);

  const onLeave = useCallback(() => {
    dragRef.current = null;
    panRef.current  = null;
    bgClick.current = false;
  }, []);

  const onWheel = useCallback(e => {
    e.preventDefault();
    setZoom(z => Math.min(3, Math.max(0.18, z * (1 - e.deltaY * 0.001))));
  }, []);

  const resetView = () => { setZoom(0.80); setPan({ x: 50, y: 40 }); };

  // Auto-fit nodes once per dataset
  const fitToContent = useCallback(() => {
    if (!Object.keys(positions).length || fitRef.current) return;
    const host = containerRef.current || svgRef.current;
    if (!host) return;
    const containerW = host.clientWidth || 1200;
    const containerH = CANVAS_H;
    const pad        = 80;

    const values = Object.entries(positions).map(([id, pos]) => {
      const node  = data?.nodes?.find(n => String(n.id) === id);
      const type  = node?.type;
      const halfW = type === "data"     ? (NODE_W - 18) / 2 : NODE_W / 2;
      const halfH = type === "decision" ? NODE_H / 2 + 14   : NODE_H / 2;
      return {
        minX: pos.x - halfW, maxX: pos.x + halfW,
        minY: pos.y - halfH, maxY: pos.y + halfH,
      };
    });

    if (!values.length) return;
    const minX = Math.min(...values.map(v => v.minX));
    const maxX = Math.max(...values.map(v => v.maxX));
    const minY = Math.min(...values.map(v => v.minY));
    const maxY = Math.max(...values.map(v => v.maxY));

    const contentW = Math.max(1, maxX - minX);
    const contentH = Math.max(1, maxY - minY);
    const scale    = Math.min(3, Math.max(0.18,
      Math.min((containerW - pad * 2) / contentW, (containerH - pad * 2) / contentH)
    ));

    setZoom(scale);
    setPan({
      x: containerW / 2 - ((minX + maxX) / 2) * scale,
      y: containerH / 2 - ((minY + maxY) / 2) * scale,
    });
    fitRef.current = true;
  }, [positions, data]);

  useEffect(() => { fitToContent(); }, [fitToContent]);

  // Fullscreen
  const toggleFullscreen = useCallback(async () => {
    const el = containerRef.current;
    if (!el) return;
    try {
      if (!document.fullscreenElement && el.requestFullscreen) {
        await el.requestFullscreen();
        fitRef.current = false;
        setTimeout(() => fitToContent(), 50);
      } else if (document.exitFullscreen) {
        await document.exitFullscreen();
      }
    } catch (err) {
      console.warn("Fullscreen toggle failed", err);
    }
  }, [fitToContent]);

  useEffect(() => {
    const onFsChange = () => setIsFull(Boolean(document.fullscreenElement));
    const onKey = e => {
      if (e.key === "Escape" && document.fullscreenElement) {
        document.exitFullscreen?.();
      }
    };
    document.addEventListener("fullscreenchange", onFsChange);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("fullscreenchange", onFsChange);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  const edgeColor = lbl =>
    lbl?.toLowerCase() === "yes" ? "#16a34a" :
    lbl?.toLowerCase() === "no"  ? "#dc2626" : "#94a3b8";

  const markerId = lbl =>
    lbl?.toLowerCase() === "yes" ? "arr-yes" :
    lbl?.toLowerCase() === "no"  ? "arr-no"  : "arr-def";

  const selNode = selected ? nodeMap[selected] : null;
  const selSt   = selNode  ? (STYLES[selNode.type] || STYLES.process) : null;

  const allPos  = Object.values(positions);
  const cw = allPos.length ? Math.max(1200, Math.max(...allPos.map(p => p.x)) + 280) : 1200;
  const ch = allPos.length ? Math.max(800,  Math.max(...allPos.map(p => p.y)) + 280) : 800;

  return (
    <div ref={containerRef} style={{
      position: "relative", width: "100%",
      fontFamily: "'Inter','DM Sans',system-ui,sans-serif",
      background: "#fafbff",
      borderRadius: 16, border: "1px solid #e2e8f0",
      boxShadow: "0 2px 16px rgba(37,99,235,0.06)",
      overflow: "hidden", userSelect: "none",
    }}>

      {/* Header */}
      <div style={{
        display: "flex", alignItems: "center", gap: 10,
        padding: "10px 16px", borderBottom: "1px solid #eef2f7",
        background: "rgba(255,255,255,0.97)", backdropFilter: "blur(12px)",
      }}>
        <div style={{
          width: 32, height: 32, borderRadius: 9, flexShrink: 0,
          background: "linear-gradient(135deg,#2563eb,#7c3aed)",
          display: "flex", alignItems: "center", justifyContent: "center",
          boxShadow: "0 2px 8px rgba(37,99,235,0.30)",
        }}>
          <GitBranch size={16} color="#fff" />
        </div>

        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{
            fontWeight: 800, fontSize: 14, color: "#0f172a",
            overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
          }}>
            {data.title || "Process Flowchart"}
          </div>
          <div style={{ fontSize: 11.5, color: "#94a3b8", marginTop: 1 }}>
            {data.nodes.length} nodes · {edges.length} edges
            {groups.length > 0 && ` · ${groups.length} phases`}
            {data.confidence != null && (
              <span style={{
                marginLeft: 8, padding: "1px 7px", borderRadius: 99,
                background: data.confidence >= 0.7 ? "#dcfce7" : "#fef9c3",
                color:      data.confidence >= 0.7 ? "#166534" : "#854d0e",
                fontSize: 10.5, fontWeight: 700,
              }}>
                {Math.round(data.confidence * 100)}% confidence
              </span>
            )}
          </div>
        </div>

        {/* Mode toggle */}
        <div style={{
          display: "flex", background: "#f1f5f9", borderRadius: 9,
          padding: 3, gap: 2, border: "1px solid #e2e8f0",
        }}>
          {[
            { m: "select", icon: <MousePointer size={13} />, title: "Select & drag nodes" },
            { m: "pan",    icon: <Move size={13} />,         title: "Pan canvas" },
          ].map(({ m, icon, title }) => (
            <button key={m} onClick={() => setMode(m)} title={title} style={{
              padding: "5px 9px", borderRadius: 7, border: "none", cursor: "pointer",
              background: mode === m ? "#fff" : "transparent",
              color:      mode === m ? "#2563eb" : "#64748b",
              boxShadow:  mode === m ? "0 1px 4px rgba(0,0,0,0.10)" : "none",
              display: "flex", alignItems: "center", fontSize: 12, fontWeight: 600,
              transition: "all 0.15s",
            }}>{icon}</button>
          ))}
        </div>

        <div style={{ width: 1, height: 24, background: "#e2e8f0", flexShrink: 0 }} />

        {/* Zoom controls */}
        {[
          { title: "Zoom in",  icon: <ZoomIn  size={13} />, fn: () => setZoom(z => Math.min(3, z + 0.14)) },
          { title: "Zoom out", icon: <ZoomOut size={13} />, fn: () => setZoom(z => Math.max(0.18, z - 0.14)) },
          { title: "Reset",    icon: <RotateCcw size={13} />, fn: resetView },
        ].map(({ title, icon, fn }) => (
          <button key={title} onClick={fn} title={title} style={{
            width: 30, height: 30, border: "1px solid #e2e8f0", borderRadius: 8,
            background: "#fff", cursor: "pointer", color: "#64748b",
            display: "flex", alignItems: "center", justifyContent: "center",
            transition: "all 0.15s",
          }}
            onMouseEnter={e => { e.currentTarget.style.background = "#eff6ff"; e.currentTarget.style.color = "#2563eb"; e.currentTarget.style.borderColor = "#bfdbfe"; }}
            onMouseLeave={e => { e.currentTarget.style.background = "#fff";    e.currentTarget.style.color = "#64748b"; e.currentTarget.style.borderColor = "#e2e8f0"; }}
          >{icon}</button>
        ))}

        <div style={{
          fontSize: 11.5, fontWeight: 700, color: "#2563eb",
          background: "#eff6ff", border: "1px solid #bfdbfe",
          padding: "4px 10px", borderRadius: 7, minWidth: 44, textAlign: "center",
        }}>
          {Math.round(zoom * 100)}%
        </div>

        <button onClick={toggleFullscreen}
          title={isFull ? "Exit fullscreen" : "Enter fullscreen"}
          style={{
            width: 32, height: 32, border: "1px solid #e2e8f0", borderRadius: 9,
            background: "#fff", cursor: "pointer", color: "#64748b",
            display: "flex", alignItems: "center", justifyContent: "center",
            transition: "all 0.15s", marginLeft: 8,
          }}
          onMouseEnter={e => { e.currentTarget.style.background = "#eff6ff"; e.currentTarget.style.color = "#2563eb"; e.currentTarget.style.borderColor = "#bfdbfe"; }}
          onMouseLeave={e => { e.currentTarget.style.background = "#fff";    e.currentTarget.style.color = "#64748b"; e.currentTarget.style.borderColor = "#e2e8f0"; }}
        >
          {isFull ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
        </button>
      </div>

      {/* Hint bar  */}
      <div style={{
        padding: "5px 16px", background: "#fefce8", borderBottom: "1px solid #fde68a",
        fontSize: 11.5, color: "#92400e", display: "flex", gap: 18, alignItems: "center",
        flexWrap: "wrap",
      }}>
        <span>💡 <strong>Drag</strong> nodes to rearrange</span>
        <span>🖱 <strong>Scroll</strong> to zoom</span>
        <span>⇧ <strong>Shift+drag</strong> to pan</span>
        <span>🔵 <strong>Click</strong> node for details</span>
        <div style={{ marginLeft: "auto", display: "flex", gap: 10, alignItems: "center", color: "#475569", flexWrap: "wrap" }}>
          {Object.entries(STYLES).map(([type, st]) => (
            <div key={type} style={{ display: "flex", alignItems: "center", gap: 5 }}>
              <div style={{
                width: 11, height: 11,
                background: st.fill, border: `2px solid ${st.stroke}`,
                borderRadius: type === "start" || type === "end" ? "50%"
                  : type === "decision" ? 0 : 4,
                transform: type === "decision" ? "rotate(45deg)" : "none",
              }} />
              <span style={{ fontWeight: 600, fontSize: 11, textTransform: "capitalize" }}>
                {type}
              </span>
            </div>
          ))}
          <div style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 11 }}>
            <span style={{ color: "#16a34a", fontWeight: 700 }}>— Yes</span>
            <span style={{ color: "#dc2626", fontWeight: 700 }}>— No</span>
          </div>
        </div>
      </div>

      {/* SVG Canvas */}
      <svg
        ref={svgRef}
        width="100%" height={CANVAS_H}
        style={{ display: "block", cursor: mode === "pan" ? "grab" : "default" }}
        onMouseDown={onSvgDown} onMouseMove={onMove}
        onMouseUp={onUp} onMouseLeave={onLeave}
        onWheel={onWheel}
      >
        <defs>
          <pattern id="fc-grid" x="0" y="0" width="32" height="32" patternUnits="userSpaceOnUse">
            <circle cx={1} cy={1} r={0.9} fill="#c7d2fe" opacity="0.45" />
          </pattern>
          <linearGradient id="fc-bg" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%"   stopColor="#f0f4ff" />
            <stop offset="100%" stopColor="#f7f0ff" />
          </linearGradient>
          {[
            { id: "arr-def", c: "#94a3b8" },
            { id: "arr-yes", c: "#16a34a" },
            { id: "arr-no",  c: "#dc2626" },
          ].map(({ id, c }) => (
            <marker key={id} id={id} markerWidth={11} markerHeight={8}
              refX={10} refY={4} orient="auto">
              <polygon points="0 0,11 4,0 8" fill={c} />
            </marker>
          ))}
        </defs>

        <rect width="100%" height="100%" fill="url(#fc-bg)" />
        <rect width="100%" height="100%" fill="url(#fc-grid)" />

        <g transform={`translate(${pan.x},${pan.y}) scale(${zoom})`}>

          {/* Swim lanes */}
          {groups.map((g, gi) => {
            const nids = (g.node_ids || []).map(String);
            const pts  = nids.map(id => getPos(id)).filter(Boolean);
            if (!pts.length) return null;
            const xs  = pts.map(p => p.x), ys = pts.map(p => p.y);
            const PAD = 52;
            const gx  = Math.min(...xs) - NODE_W / 2 - PAD;
            const gy  = Math.min(...ys) - NODE_H / 2 - PAD - 20;
            const gw  = Math.max(...xs) - Math.min(...xs) + NODE_W + PAD * 2;
            const gh  = Math.max(...ys) - Math.min(...ys) + NODE_H + PAD * 2 + 20;
            const col = LANE_COLORS[gi % LANE_COLORS.length];
            const lw  = Math.max(80, (g.label?.length || 5) * 7.5 + 28);
            return (
              <g key={g.id || gi}>
                <rect x={gx} y={gy} width={gw} height={gh} rx={18}
                  fill={col.fill} stroke={col.stroke} strokeWidth={1.8}
                  strokeDasharray="12 8" opacity={0.70} />
                <rect x={gx + 16} y={gy - 14} width={lw} height={28} rx={14} fill={col.stroke} />
                <text x={gx + 26} y={gy + 3} fontSize={10.5} fontWeight={800}
                  fill="#fff" fontFamily="'Inter','DM Sans',system-ui,sans-serif"
                  letterSpacing="0.08em" style={{ textTransform: "uppercase" }}>
                  {g.label}
                </text>
              </g>
            );
          })}

          {/* Edges */}
          {edges.map((edge, i) => {
            const from = nodeMap[String(edge.from)];
            const to   = nodeMap[String(edge.to)];
            if (!from || !to) return null;
            const fp  = getPos(edge.from), tp = getPos(edge.to);
            const lbl = edge.label || "";
            const col = edgeColor(lbl);
            const d   = edgePath(fp.x, fp.y, tp.x, tp.y, from.type, to.type);
            const mid = markerId(lbl);
            const isBack = tp.y < fp.y - 20;
            const mx = (fp.x + tp.x) / 2, my = (fp.y + tp.y) / 2;
            const lw  = lbl.length * 7.5 + 20;
            return (
              <g key={i}>
                <path d={d} fill="none" stroke={col} strokeWidth={9}
                  strokeLinecap="round" opacity={0.06} />
                <path d={d} fill="none" stroke={col} strokeWidth={2.5}
                  strokeLinecap="round"
                  strokeDasharray={isBack ? "10 5" : "none"}
                  markerEnd={`url(#${mid})`} />
                {lbl && (
                  <g>
                    <rect x={mx - lw / 2} y={my - 12} width={lw} height={24}
                      rx={12} fill={col} />
                    <text x={mx} y={my + 4} textAnchor="middle"
                      fontSize={10.5} fontWeight={800} fill="#fff"
                      fontFamily="'Inter','DM Sans',system-ui,sans-serif">
                      {lbl}
                    </text>
                  </g>
                )}
              </g>
            );
          })}

          {/* Nodes */}
          {data.nodes.map(node => {
            const nid = String(node.id);
            return (
              <FlowNode key={nid} node={node} pos={getPos(nid)}
                selected={selected === nid}
                onMouseDown={e => onNodeDown(e, nid)} />
            );
          })}
        </g>
      </svg>

      {/* Selected node panel  */}
      {selNode && selSt && (() => {
        const p = getPos(selected);
        return (
          <div style={{
            position: "absolute", right: 18, bottom: 18,
            zIndex: 40, background: "#fff", border: `2px solid ${selSt.stroke}`,
            borderRadius: 18, padding: "14px 20px", minWidth: 240, maxWidth: 340,
            boxShadow: "0 16px 48px rgba(0,0,0,0.14)", width: "min(340px, 32vw)",
            pointerEvents: "auto",
          }}>
          <div style={{
            display: "flex", alignItems: "center",
            justifyContent: "space-between", marginBottom: 10,
          }}>
            <span style={{
              background: selSt.badge, color: "#fff", fontSize: 10.5,
              fontWeight: 800, padding: "3px 12px", borderRadius: 20,
              letterSpacing: "0.08em",
            }}>{selSt.tag}</span>
            <button onClick={() => setSelected(null)} style={{
              background: "#f1f5f9", border: "none", cursor: "pointer",
              width: 24, height: 24, borderRadius: "50%", color: "#94a3b8",
              fontSize: 16, fontWeight: 700,
              display: "flex", alignItems: "center", justifyContent: "center",
            }}>×</button>
          </div>
          <div style={{ fontWeight: 800, color: selSt.text, fontSize: 14.5, marginBottom: 4 }}>
            {selNode.label}
          </div>
          {selNode.description && (
            <p style={{ fontSize: 13, color: "#64748b", margin: 0, lineHeight: 1.55 }}>
              {selNode.description}
            </p>
          )}
          <p style={{ fontSize: 11, color: "#cbd5e1", margin: "10px 0 0", fontFamily: "monospace" }}>
            pos ({Math.round(p.x)}, {Math.round(p.y)})
          </p>
        </div>
        );
      })()}

    </div>
  );
}