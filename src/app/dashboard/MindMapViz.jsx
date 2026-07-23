"use client";
import React, { useState, useRef, useCallback, useMemo, useEffect } from "react";
import { Network, ZoomIn, ZoomOut, RotateCcw, Layers, Maximize2, Minimize2 } from "lucide-react";

const PALETTES = [
  { bg:"#2563eb",border:"#1d4ed8",light:"#eff6ff",muted:"#bfdbfe",text:"#1e40af",line:"#3b82f6" },
  { bg:"#7c3aed",border:"#6d28d9",light:"#f5f3ff",muted:"#ddd6fe",text:"#5b21b6",line:"#8b5cf6" },
  { bg:"#059669",border:"#047857",light:"#ecfdf5",muted:"#a7f3d0",text:"#065f46",line:"#10b981" },
  { bg:"#d97706",border:"#b45309",light:"#fffbeb",muted:"#fde68a",text:"#78350f",line:"#f59e0b" },
  { bg:"#dc2626",border:"#b91c1c",light:"#fef2f2",muted:"#fecaca",text:"#991b1b",line:"#ef4444" },
  { bg:"#0891b2",border:"#0e7490",light:"#ecfeff",muted:"#a5f3fc",text:"#155e75",line:"#06b6d4" },
  { bg:"#65a30d",border:"#4d7c0f",light:"#f7fee7",muted:"#d9f99d",text:"#365314",line:"#84cc16" },
  { bg:"#9333ea",border:"#7e22ce",light:"#faf5ff",muted:"#e9d5ff",text:"#581c87",line:"#a855f7" },
  { bg:"#0f766e",border:"#0d9488",light:"#f0fdfa",muted:"#99f6e4",text:"#134e4a",line:"#14b8a6" },
  { bg:"#c2410c",border:"#9a3412",light:"#fff7ed",muted:"#fed7aa",text:"#7c2d12",line:"#f97316" },
];

const THEME_CONFIG = {
  minimal: {
    label: "Minimal",
    palettes: PALETTES,
    shellBg: "#f8faff",
    canvasBg: ["#eef2ff", "#f8faff"],
    dotColor: "#c7d2fe",
    edgeColor: null,
    edgeGlow: false,
    fontFamily: "'Inter','DM Sans',system-ui,sans-serif",
    showDots: true,
  },
  "tech-modern": {
    label: "Tech Modern",
    palettes: [
      { bg:"#0ea5e9",border:"#0891b2",light:"#0b1224",muted:"#0f172a",text:"#e0f2fe",line:"#22d3ee" },
      { bg:"#7c3aed",border:"#6d28d9",light:"#0f172a",muted:"#111827",text:"#ede9fe",line:"#a855f7" },
    ],
    shellBg: "#070b16",
    canvasBg: ["#0b1224", "#0f172a"],
    dotColor: "#1f2937",
    edgeColor: "#22d3ee",
    edgeGlow: true,
    fontFamily: "'Sora','Inter',system-ui,sans-serif",
    showDots: false,
  },
  "friendly-illustrated": {
    label: "Friendly Illustrated",
    palettes: [
      { bg:"#fb923c",border:"#f97316",light:"#fff7ed",muted:"#ffedd5",text:"#9a3412",line:"#fdba74" },
      { bg:"#22c55e",border:"#16a34a",light:"#ecfdf3",muted:"#d1fae5",text:"#166534",line:"#86efac" },
      { bg:"#f97316",border:"#ea580c",light:"#fff7ed",muted:"#fed7aa",text:"#9a3412",line:"#fdba74" },
    ],
    shellBg: "#fff7ed",
    canvasBg: ["#fff7ed", "#fef3c7"],
    dotColor: "#fde68a",
    edgeColor: "#fb923c",
    edgeGlow: false,
    fontFamily: "'Fredoka','Inter',system-ui,sans-serif",
    showDots: true,
  },
  "classic-education": {
    label: "Classic Education",
    palettes: [
      { bg:"#8b5e34",border:"#6f4518",light:"#fdfcf7",muted:"#ede6d9",text:"#3f2d1c",line:"#b08968" },
      { bg:"#2f4858",border:"#1f2f3b",light:"#f6f5ef",muted:"#e6e2d9",text:"#1f2937",line:"#5f6c7b" },
    ],
    shellBg: "#fdfcf7",
    canvasBg: ["#fdfcf7", "#f2ede3"],
    dotColor: "#e2d7c3",
    edgeColor: "#8b5e34",
    edgeGlow: false,
    fontFamily: "'Literata','Inter',system-ui,sans-serif",
    showDots: true,
  },
  flowchart: {
    label: "Flowchart",
    palettes: [
      { bg:"#2563eb",border:"#1d4ed8",light:"#eff6ff",muted:"#dbeafe",text:"#1e3a8a",line:"#60a5fa" },
      { bg:"#22c55e",border:"#16a34a",light:"#ecfdf3",muted:"#d1fae5",text:"#14532d",line:"#4ade80" },
    ],
    shellBg: "#f3f6fb",
    canvasBg: ["#eef2ff", "#f8fafc"],
    dotColor: "#d9e2ec",
    edgeColor: "#2563eb",
    edgeGlow: false,
    fontFamily: "'Inter','DM Sans',system-ui,sans-serif",
    showDots: false,
  },
  "timeline-flow": {
    label: "Timeline",
    palettes: [
      { bg:"#9b87f5",border:"#7c6ad6",light:"#f5f3ff",muted:"#e4e2ff",text:"#2f2a5c",line:"#b4a7ff" },
      { bg:"#0ea5e9",border:"#0284c7",light:"#e0f2fe",muted:"#bae6fd",text:"#0b4f6c",line:"#38bdf8" },
    ],
    shellBg: "#f5f3ff",
    canvasBg: ["#eef2ff", "#f8fafc"],
    dotColor: "#e0e7ff",
    edgeColor: "#7c6ad6",
    edgeGlow: false,
    fontFamily: "'Inter','DM Sans',system-ui,sans-serif",
    showDots: false,
  },
};

const VW = 1400, VH = 750;
const CANVAS_H = 750;

const EMPTY_BRANCHES = []; // Stable empty array to prevent new ref every render

const NODE_CFG = {
  root:       { hw:125, baseHH:30, lineH:19, fs:14, fw:900, mc:20, ml:2 },
  branch:     { hw:115, baseHH:24, lineH:17, fs:12, fw:800, mc:22, ml:3 },
  child:      { hw:105, baseHH:20, lineH:16, fs:11, fw:700, mc:25, ml:3 },
  grandchild: { hw: 92, baseHH:18, lineH:15, fs:10, fw:600, mc:27, ml:3 },
};
const LINE_PAD = 8;

const safeStr = v => String(v ?? "").trim();
const GENERIC_RE = [/^topic\s*\d+$/i,/^branch\s*[a-z\d]*$/i,/^node\s*\d+$/i,/^item\s*\d+$/i,/^sub[-\s]?point/i,/^see document/i,/^refer to/i,/there is no/i,/i cannot/i,/i'm unable/i,/no text passage/i,/does not contain/i,/cannot find/i,/not enough/i,/^n\/a$/i,/^tbd$/i,/^please\b/i,/^provide\b/i,/^containing\b/i,/^minimum\b/i,/^write a note/i];
const isRealLabel = lbl => { if (!lbl || lbl.trim().length < 3) return false; const w = lbl.trim().split(/\s+/); if (w.length < 2 && lbl.trim().length < 6) return false; return !GENERIC_RE.some(r => r.test(lbl.trim())); };
const sanitizeTitle = t => (!t || !isRealLabel(t) || t.length > 160) ? "Document Mind Map" : t;

function wrapText(text, maxC = 22, maxL = 3) {
  const safe = safeStr(text); if (!safe) return [""];
  const words = safe.split(" "); const lines = []; let cur = "";
  for (const w of words) {
    const test = cur ? `${cur} ${w}` : w;
    if (test.length > maxC && cur) {
      lines.push(cur); cur = w;
      if (lines.length >= maxL - 1) {
        const rem = words.slice(words.indexOf(w)).join(" ");
        lines.push(rem.length > maxC + 4 ? rem.slice(0, maxC + 1) + "…" : rem);
        return lines;
      }
    } else cur = test;
  }
  if (cur && lines.length < maxL) lines.push(cur);
  return lines.slice(0, maxL);
}

function getHH(kind, lines) {
  const c = NODE_CFG[kind] || NODE_CFG.grandchild;
  return c.baseHH + Math.max(0, lines.length - 1) * LINE_PAD;
}

function rr(x, y, w, h, r) {
  const l = x - w/2, t = y - h/2, rv = Math.max(0, Math.min(r, w/2, h/2));
  return `M ${l+rv} ${t} L ${l+w-rv} ${t} Q ${l+w} ${t} ${l+w} ${t+rv} L ${l+w} ${t+h-rv} Q ${l+w} ${t+h} ${l+w-rv} ${t+h} L ${l+rv} ${t+h} Q ${l} ${t+h} ${l} ${t+h-rv} L ${l} ${t+rv} Q ${l} ${t} ${l+rv} ${t} Z`;
}

function bz(x1,y1,x2,y2){ const dx=x2-x1,dy=y2-y1,t=0.42; return `M ${x1} ${y1} C ${x1+dx*t} ${y1+dy*t}, ${x2-dx*t} ${y2-dy*t}, ${x2} ${y2}`; }

function flattenNodes(branches) {
  const nodes = [], edges = [], nodeDataMap = {};
  nodes.push({ id:"root", kind:"root", label:"", x:0, y:0, bi:-1, pal:null, hasKids:false });
  branches.forEach((branch, bi) => {
    const pal = PALETTES[bi % PALETTES.length];
    const bl  = safeStr(branch?.label ?? branch?.name);
    const bx  = branch?.x ? branch.x - VW/2 : 0;
    const by  = branch?.y ? branch.y - VH/2 : 0;
    const bid = String(branch?.id ?? `b${bi}`);
    const kids = Array.isArray(branch?.children) ? branch.children : [];
    nodes.push({ id:bid, kind:"branch", label:bl, x:bx, y:by, bi, pal, hasKids:kids.length>0 });
    // Store raw node data for expandable content
    nodeDataMap[bid] = { summary: branch?.summary || "", description: branch?.description || "", contentAvailable: branch?.contentAvailable ?? false };
    edges.push({ id:`e-root-${bid}`, from:"root", to:bid, bi, depth:1 });
    kids.forEach((child, ci) => {
      const cl  = safeStr(child?.label ?? child?.name ?? (typeof child==="string"?child:""));
      const cx  = child?.x ? child.x - VW/2 : bx;
      const cy  = child?.y ? child.y - VH/2 : by;
      const cid = String(child?.id ?? `b${bi}c${ci}`);
      const gks = Array.isArray(child?.children) ? child.children : [];
      nodes.push({ id:cid, kind:"child", label:cl, x:cx, y:cy, bi, pal, hasKids:gks.length>0 });
      // Store raw node data for expandable content
      nodeDataMap[cid] = { summary: child?.summary || "", description: child?.description || "", contentAvailable: child?.contentAvailable ?? false };
      edges.push({ id:`e-${bid}-${cid}`, from:bid, to:cid, bi, depth:2 });
      gks.forEach((gc, gi) => {
        const gl  = safeStr(gc?.label ?? gc?.name ?? (typeof gc==="string"?gc:""));
        const gx  = gc?.x ? gc.x - VW/2 : cx;
        const gy  = gc?.y ? gc.y - VH/2 : cy;
        const gid = String(gc?.id ?? `b${bi}c${ci}g${gi}`);
        nodes.push({ id:gid, kind:"grandchild", label:gl, x:gx, y:gy, bi, pal, hasKids:false });
        // Store raw node data for expandable content
        nodeDataMap[gid] = { summary: gc?.summary || "", description: gc?.description || "", contentAvailable: gc?.contentAvailable ?? false };
        edges.push({ id:`e-${cid}-${gid}`, from:cid, to:gid, bi, depth:3 });
      });
    });
  });
  // Mark root hasKids
  const hasSrcSet = new Set(edges.map(e => e.from));
  nodes.forEach(n => { if (hasSrcSet.has(n.id) && n.kind === "root") n.hasKids = true; });
  return { nodes, edges, nodeDataMap };
}

function buildFlowLayout(nodes, edges, orientation = "vertical") {
  if (!nodes.length) return {};
  const pos = {};
  const childrenMap = edges.reduce((acc, e) => {
    acc[e.from] = acc[e.from] || [];
    acc[e.from].push(e.to);
    return acc;
  }, {});

  const branches = nodes.filter(n => n.kind === "branch");
  const startPrimary = -((branches.length - 1) / 2) * (orientation === "vertical" ? 180 : 240);
  const rootOffset = orientation === "vertical" ? { x: 0, y: -220 } : { x: -260, y: 0 };
  pos["root"] = rootOffset;

  branches.forEach((b, i) => {
    const bx = orientation === "vertical" ? 0 : startPrimary + i * 240;
    const by = orientation === "vertical" ? startPrimary + i * 180 : 40;
    pos[b.id] = { x: bx, y: by };

    const childIds = childrenMap[b.id] || [];
    childIds.forEach((cid, ci) => {
      const offset = (ci - (childIds.length - 1) / 2) * 90;
      const cx = orientation === "vertical" ? 240 : bx + offset;
      const cy = orientation === "vertical" ? by + offset : 220;
      pos[cid] = { x: cx, y: cy };

      const gcIds = childrenMap[cid] || [];
      gcIds.forEach((gid, gi) => {
        const goffset = (gi - (gcIds.length - 1) / 2) * 70;
        const gx = orientation === "vertical" ? 480 : cx + goffset;
        const gy = orientation === "vertical" ? cy + goffset : 360;
        pos[gid] = { x: gx, y: gy };
      });
    });
  });

  return pos;
}

function MindNode({ node, pos, selected, hovered, collapsed, onDown, onEnter, onLeave, onClick, rootLabel, nodeData, zoom, themeConfig, gradientId }) {
  const isRoot = node.kind === "root";
  const isSel  = selected === node.id;
  const isHov  = hovered === node.id;
  const isCol  = collapsed.has(node.id);
  const paletteSet = themeConfig.palettes || PALETTES;
  const paletteIndex = node.bi >= 0 ? node.bi % paletteSet.length : 0;
  const pal    = node.pal || paletteSet[paletteIndex] || paletteSet[0];
  const cfg    = NODE_CFG[node.kind] || NODE_CFG.grandchild;
  const label  = isRoot ? rootLabel : node.label;
  // Auto-adjust wrapping based on node size and zoom: more chars/lines when zoomed in.
  const approxCharsByWidth = Math.max(18, Math.floor((cfg.hw * 2 - 28) / 7));
  let dynMaxC = Math.min(64, Math.max(cfg.mc, approxCharsByWidth));
  if (zoom > 1.15) dynMaxC = Math.min(72, Math.round(dynMaxC * (0.9 + (zoom - 1.15) * 0.8)));
  else if (zoom < 0.85) dynMaxC = Math.max(18, Math.round(dynMaxC * (0.95 - (0.85 - zoom) * 0.5)));

  let dynMaxL = cfg.ml;
  if (zoom > 1.1) dynMaxL = Math.min(5, cfg.ml + 1);
  if (isRoot) dynMaxL = Math.max(dynMaxL, 4);

  const lines  = wrapText(label, dynMaxC, dynMaxL);
  const hh     = getHH(node.kind, lines);
  const hw     = cfg.hw;
  const w = hw*2, h = hh*2, r = Math.min(hh, hw*0.55);
  const lh = cfg.lineH, tH = lines.length * lh;
  const { x, y } = pos;
  const hasContent = nodeData && nodeData.contentAvailable;

  const fontFamily = themeConfig.fontFamily || "'Inter','DM Sans',system-ui,sans-serif";

  if (isRoot) {
    const rootStroke = isSel ? pal.light || "#93c5fd" : pal.border || "#1e40af";
    const rootShadow = themeConfig.edgeGlow ? "drop-shadow(0 0 24px rgba(34,211,238,0.55))" : "drop-shadow(0 4px 16px rgba(37,99,235,0.45))";
    return (
      <g style={{cursor:"grab",userSelect:"none"}} onMouseDown={e=>{e.stopPropagation();onDown(e,node.id);}} onMouseEnter={()=>onEnter(node.id)} onMouseLeave={onLeave} onClick={e=>{e.stopPropagation();onClick(node.id);}}>
        <path d={rr(x,y,w+28,h+28,r+14)} fill={pal.bg} opacity={0.12}/>
        <path d={rr(x+3,y+7,w,h,r)} fill={`rgba(30,58,138,${themeConfig.edgeGlow?0.35:0.22})`} style={{filter:"blur(9px)"}}/>
        <path d={rr(x,y,w,h,r)} fill={`url(#${gradientId})`} stroke={rootStroke} strokeWidth={isSel?3.5:2.5} style={{filter:rootShadow}}/>
        <path d={`M ${x-hw+r} ${y-hh+5} L ${x+hw-r} ${y-hh+5}`} stroke="rgba(255,255,255,0.28)" strokeWidth={1.5} strokeLinecap="round"/>
        {lines.map((l,i)=><text key={i} x={x} y={y-tH/2+i*lh+lh*0.7} textAnchor="middle" dominantBaseline="middle" fontSize={cfg.fs} fontWeight={cfg.fw} fill="#fff" fontFamily={fontFamily} style={{pointerEvents:"none"}}>{l}</text>)}
        {isSel&&<path d={rr(x,y,w+10,h+10,r+5)} fill="none" stroke="#93c5fd" strokeWidth={2} strokeDasharray="6 4"/>}
      </g>
    );
  }

  const isBranch  = node.kind === "branch";
  const bodyFill  = isBranch ? pal.bg : isSel ? pal.bg : isHov ? pal.muted : pal.light;
  const bodyStr   = isSel ? pal.bg : isBranch ? pal.border : pal.muted;
  const textCol   = (isBranch || isSel) ? "#fff" : pal.text;
  const sw        = isSel ? 2.5 : isBranch ? 2 : 1.5;

  return (
    <g style={{cursor:"grab",userSelect:"none"}} onMouseDown={e=>{e.stopPropagation();onDown(e,node.id);}} onMouseEnter={()=>onEnter(node.id)} onMouseLeave={onLeave} onClick={e=>{e.stopPropagation();onClick(node.id);}}>
      {(isSel||isHov)&&<path d={rr(x,y,w+18,h+18,r+9)} fill={pal.bg} opacity={0.12}/>}
      <path d={rr(x+2,y+5,w,h,r)} fill={`rgba(0,0,0,${isBranch?0.20:0.09})`} style={{filter:`blur(${isBranch?8:4}px)`}}/>
      <path d={rr(x,y,w,h,r)} fill={bodyFill} stroke={bodyStr} strokeWidth={sw}/>
      {isBranch&&<path d={`M ${x-hw+r} ${y-hh+4} L ${x+hw-r} ${y-hh+4}`} stroke="rgba(255,255,255,0.22)" strokeWidth={1.5} strokeLinecap="round"/>}
      {lines.map((l,i)=><text key={i} x={x} y={y-tH/2+i*lh+(isBranch&&!isSel?lh+2:lh*0.7)} textAnchor="middle" dominantBaseline="middle" fontSize={cfg.fs} fontWeight={cfg.fw} fill={textCol} fontFamily={fontFamily} style={{pointerEvents:"none"}}>{l}</text>)}
      {hasContent&&<circle cx={x+hw+3} cy={y-hh+3} r={6.5} fill="#fbbf24" stroke="#f59e0b" strokeWidth={1.5} style={{pointerEvents:"none"}}><title>Expanded content available</title></circle>}
      {node.hasKids&&<g style={{pointerEvents:"none"}}><circle cx={x+hw-2} cy={y-hh+2} r={8} fill={isCol?pal.bg:"#fff"} stroke={pal.border} strokeWidth={1.5}/><text x={x+hw-2} y={y-hh+2} textAnchor="middle" dominantBaseline="middle" fontSize={11} fontWeight={900} fill={isCol?"#fff":pal.text} style={{pointerEvents:"none"}}>{isCol?"+":"−"}</text></g>}
      {isSel&&<path d={rr(x,y,w+8,h+8,r+4)} fill="none" stroke={pal.line} strokeWidth={2} strokeDasharray="5 3"/>}
    </g>
  );
}

export default function MindMapViz({ data }) {
  const [positions, setPositions] = useState({});
  const [selected,  setSelected]  = useState(null);
  const [collapsed, setCollapsed] = useState(new Set());
  const [hovered,   setHovered]   = useState(null);
  const [zoom,      setZoom]      = useState(0.70);
  const [pan,       setPan]       = useState({ x: 0, y: 0 });
  const [isFull,    setIsFull]    = useState(false);

  const theme = data?.theme || "minimal";
  const themeConfig = THEME_CONFIG[theme] || THEME_CONFIG.minimal;
  const isFlowLayout = theme === "flowchart" || theme === "timeline-flow";
  const flowOrientation = theme === "timeline-flow" ? "horizontal" : "vertical";

  const containerRef = useRef(null);
  const dragRef = useRef(null);
  const panRef  = useRef(null);
  const bgRef   = useRef(false);
  const posRef  = useRef({}); 
  const zoomRef = useRef(0.70);
  const panRefVal = useRef({ x: 0, y: 0 }); 
  const fitRef  = useRef(false);  

  const rawBranches = useMemo(() => data?.branches || EMPTY_BRANCHES, [data?.branches]);
  const branches    = useMemo(() => rawBranches.filter(b => isRealLabel(safeStr(b?.label ?? b?.name))), [rawBranches]);
  const rootLabel   = sanitizeTitle(data?.central_node?.label || data?.title);

  const { nodes, edges, nodeDataMap } = useMemo(() => flattenNodes(branches), [branches]);

  const initialPositions = useMemo(() => {
    if (!nodes.length) return {};
    if (isFlowLayout) return buildFlowLayout(nodes, edges, flowOrientation);
    const p = {};
    nodes.forEach(n => { p[n.id] = { x: n.x, y: n.y }; });
    return p;
  }, [nodes, edges, isFlowLayout, flowOrientation]);

  useEffect(() => {
    if (!nodes.length) return;
    setPositions(initialPositions);
    posRef.current = initialPositions;
    fitRef.current = false; 
  }, [nodes, initialPositions]);

  // Keep position ref in sync for drag calculations
  useEffect(() => {
    posRef.current = positions;
  }, [positions]);

  useEffect(() => {
    zoomRef.current = zoom;
  }, [zoom]);

  useEffect(() => {
    panRefVal.current = pan;
  }, [pan]);

  const hidden = useMemo(() => {
    const h = new Set();
    collapsed.forEach(id => {
      const q = [id]; while (q.length) { const c = q.shift(); edges.forEach(e => { if (e.from===c && !h.has(e.to)) { h.add(e.to); q.push(e.to); } }); }
    });
    return h;
  }, [collapsed, edges]);

  const visNodes = useMemo(() => nodes.filter(n => !hidden.has(n.id)), [nodes, hidden]);
  const visEdges = useMemo(() => edges.filter(e => !hidden.has(e.from) && !hidden.has(e.to)), [edges, hidden]);
  const getPos   = id => positions[id] || { x: 0, y: 0 };

  // Map of node -> direct children for descendant dragging
  const childMap = useMemo(() => {
    const m = {};
    edges.forEach(e => {
      if (!m[e.from]) m[e.from] = [];
      m[e.from].push(e.to);
    });
    return m;
  }, [edges]);

  const collectDescendants = useCallback((id) => {
    const out = [];
    const stack = [id];
    while (stack.length) {
      const cur = stack.pop();
      const kids = childMap[cur] || [];
      kids.forEach(k => {
        out.push(k);
        stack.push(k);
      });
    }
    return out;
  }, [childMap]);

  const onDown = useCallback((e, id) => {
    e.preventDefault(); e.stopPropagation();
    bgRef.current = false;
    const p = posRef.current[id] || { x: 0, y: 0 };
    const descendants = collectDescendants(id);
    const originPositions = {};
    [id, ...descendants].forEach(nid => { originPositions[nid] = posRef.current[nid] || { x: 0, y: 0 }; });
    dragRef.current = { id, sx: e.clientX, sy: e.clientY, originPositions, descendants };
    setSelected(id);
  }, [collectDescendants]); // collectDescendants stable via deps

  const onSvgDown = useCallback(e => {
    bgRef.current = true;
    panRef.current = { sx: e.clientX, sy: e.clientY, opx: panRefVal.current.x, opy: panRefVal.current.y };
  }, []); // ← No dependencies needed, using refs

  const onMove = useCallback(e => {
    if (dragRef.current) {
      const { sx, sy, originPositions, descendants, id } = dragRef.current;
      const dx = (e.clientX - sx) / zoomRef.current;
      const dy = (e.clientY - sy) / zoomRef.current;
      setPositions(p => {
        const next = { ...p };
        [id, ...descendants].forEach(nid => {
          const base = originPositions[nid] || { x: 0, y: 0 };
          next[nid] = { x: base.x + dx, y: base.y + dy };
        });
        return next;
      });
      return;
    }
    if (panRef.current) {
      const { sx, sy, opx, opy } = panRef.current;
      setPan({ x: opx + (e.clientX-sx), y: opy + (e.clientY-sy) });
    }
  }, []); // ← No dependencies needed, using refs

  const onUp = useCallback(() => {
    if (bgRef.current && !dragRef.current) setSelected(null);
    dragRef.current = null; panRef.current = null; bgRef.current = false;
  }, []);

  const onLeave = useCallback(() => { dragRef.current = null; panRef.current = null; bgRef.current = false; }, []);
  const onWheel = useCallback(e => { e.preventDefault(); setZoom(z => Math.min(3, Math.max(0.12, z*(1-e.deltaY*0.0009)))); }, []);
  const resetView = () => { setZoom(0.70); setPan({ x:0, y:0 }); };
  const toggleCollapse = useCallback(id => { setCollapsed(prev => { const n = new Set(prev); n.has(id)?n.delete(id):n.add(id); return n; }); }, []);
  const onNodeClick = useCallback(id => { const nd = nodes.find(n=>n.id===id); if (nd?.hasKids) toggleCollapse(id); setSelected(id); }, [nodes, toggleCollapse]);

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

  const selNode = selected && !hidden.has(selected) ? nodes.find(n => n.id === selected) : null;

  if (!branches.length) {
    return (
      <div style={{display:"flex",alignItems:"center",justifyContent:"center",minHeight:400,background:"#f8faff",borderRadius:18,color:"#94a3b8",flexDirection:"column",gap:16,border:"1px solid #e2e8f0",padding:40,textAlign:"center"}}>
        <div style={{width:64,height:64,borderRadius:"50%",background:"linear-gradient(135deg,#eff6ff,#f5f3ff)",display:"flex",alignItems:"center",justifyContent:"center",border:"2px solid #bfdbfe"}}><Network size={28} color="#93c5fd"/></div>
        <div><p style={{margin:"0 0 8px",fontSize:16,fontWeight:800,color:"#334155"}}>Mind map could not be generated</p><p style={{margin:0,fontSize:13,color:"#94a3b8",maxWidth:360,lineHeight:1.7}}>Try a more specific question, e.g. "mindmap of photosynthesis" or "mindmap of chapter 2".</p></div>
      </div>
    );
  }

  const ox = VW/2 + pan.x, oy = VH/2 + pan.y;

  const dotId = `mmDot-${theme}`;
  const bgId  = `mmBG-${theme}`;
  const rgId  = `mmRG-${theme}`;
  const [bgStart, bgEnd] = themeConfig.canvasBg || ["#eef2ff", "#f8faff"];
  const dotColor = themeConfig.dotColor || "#c7d2fe";

  // Auto-fit mindmap so all nodes are visible when data loads
  useEffect(() => {
    if (!nodes.length || !Object.keys(positions).length || fitRef.current) return;

    const pad = 110;
    const bounds = nodes.map(n => {
      const cfg = NODE_CFG[n.kind] || NODE_CFG.grandchild;
      const label = n.kind === "root" ? rootLabel : n.label;
      const lines = wrapText(label, cfg.mc, cfg.ml);
      const hh = getHH(n.kind, lines);
      const hw = cfg.hw;
      const pos = positions[n.id] || { x: 0, y: 0 };
      return { minX: pos.x - hw, maxX: pos.x + hw, minY: pos.y - hh, maxY: pos.y + hh };
    });

    const minX = Math.min(...bounds.map(b => b.minX));
    const maxX = Math.max(...bounds.map(b => b.maxX));
    const minY = Math.min(...bounds.map(b => b.minY));
    const maxY = Math.max(...bounds.map(b => b.maxY));

    const contentW = Math.max(1, maxX - minX);
    const contentH = Math.max(1, maxY - minY);
    const scale    = Math.min(3, Math.max(0.12, Math.min((VW - pad * 2) / contentW, (VH - pad * 2) / contentH)));

    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    setZoom(scale);
    setPan({ x: -cx * scale, y: -cy * scale });
    fitRef.current = true;
  }, [nodes, positions, rootLabel]);

  return (
    <div ref={containerRef} style={{position:"relative",width:"100%",fontFamily:themeConfig.fontFamily || "'Inter','DM Sans',system-ui,sans-serif",background:themeConfig.shellBg || "#f8faff",borderRadius:20,border:themeConfig.shellBorder || "1px solid #e2e8f0",boxShadow:themeConfig.shellShadow || "0 4px 32px rgba(37,99,235,0.07)",overflow:"hidden",userSelect:"none"}}>

      {/* Header */}
      <div style={{display:"flex",alignItems:"center",gap:10,padding:"12px 18px",borderBottom:"1px solid #e8edf5",background:"rgba(255,255,255,0.98)",backdropFilter:"blur(14px)"}}>
        <div style={{width:36,height:36,borderRadius:10,flexShrink:0,background:"linear-gradient(135deg,#7c3aed,#2563eb)",display:"flex",alignItems:"center",justifyContent:"center",boxShadow:"0 2px 8px rgba(124,58,237,0.35)"}}><Network size={18} color="#fff"/></div>
        <div style={{flex:1,minWidth:0}}>
          <div style={{fontWeight:900,fontSize:15,color:"#0f172a",overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap"}}>{rootLabel}</div>
          <div style={{fontSize:12,color:"#94a3b8",marginTop:2}}>{branches.length} branches · {nodes.length-1} topics · ✋ drag any node to rearrange</div>
        </div>
        <div style={{fontSize:11,fontWeight:700,color:themeConfig.edgeColor || "#2563eb",background:"rgba(99,102,241,0.08)",border:`1px solid ${themeConfig.edgeColor || "#cbd5e1"}`,padding:"6px 10px",borderRadius:10,whiteSpace:"nowrap"}}>
          Theme: {themeConfig.label || "Minimal"}
        </div>
        <div style={{display:"flex",gap:4}}>
          {[{t:"Zoom in",i:<ZoomIn size={14}/>,f:()=>setZoom(z=>Math.min(3,z+0.14))},{t:"Zoom out",i:<ZoomOut size={14}/>,f:()=>setZoom(z=>Math.max(0.12,z-0.14))},{t:"Reset",i:<RotateCcw size={14}/>,f:resetView}].map(({t,i,f})=>(
            <button key={t} onClick={f} title={t} style={{width:32,height:32,border:"1px solid #e2e8f0",borderRadius:9,background:"#fff",cursor:"pointer",color:"#64748b",display:"flex",alignItems:"center",justifyContent:"center",transition:"all 0.15s"}} onMouseEnter={e=>{e.currentTarget.style.background="#eff6ff";e.currentTarget.style.color="#2563eb";}} onMouseLeave={e=>{e.currentTarget.style.background="#fff";e.currentTarget.style.color="#64748b";}}>{i}</button>
          ))}
        </div>
        <div style={{fontSize:12,fontWeight:700,color:"#2563eb",background:"#eff6ff",border:"1px solid #bfdbfe",padding:"4px 10px",borderRadius:8,minWidth:46,textAlign:"center"}}>{Math.round(zoom*100)}%</div>
        <button onClick={toggleFullscreen} title={isFull?"Exit fullscreen":"Enter fullscreen"} style={{width:32,height:32,border:"1px solid #e2e8f0",borderRadius:9,background:"#fff",cursor:"pointer",color:"#64748b",display:"flex",alignItems:"center",justifyContent:"center",transition:"all 0.15s"}} onMouseEnter={e=>{e.currentTarget.style.background="#eff6ff";e.currentTarget.style.color="#2563eb";}} onMouseLeave={e=>{e.currentTarget.style.background="#fff";e.currentTarget.style.color="#64748b";}}>
          {isFull ? <Minimize2 size={13}/> : <Maximize2 size={13}/>}
        </button>
      </div>

      {/* Hint */}
      <div style={{padding:"5px 18px",background:"#fefce8",borderBottom:"1px solid #fde68a",fontSize:11.5,color:"#92400e",display:"flex",gap:18,alignItems:"center"}}>
        <span>✋ <strong>Drag</strong> any node to move it</span>
        <span>🖱 <strong>Scroll</strong> to zoom · <strong>Drag background</strong> to pan</span>
        <span>🔵 <strong>Click branch</strong> to expand/collapse</span>
      </div>

      {/* SVG */}
      <svg width="100%" viewBox={`0 0 ${VW} ${VH}`} height={CANVAS_H} style={{display:"block",cursor:"grab"}} onMouseDown={onSvgDown} onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={onLeave} onWheel={onWheel}>
        <defs>
          <pattern id={dotId} x="0" y="0" width="32" height="32" patternUnits="userSpaceOnUse"><circle cx={1.2} cy={1.2} r={1} fill={dotColor} opacity="0.35"/></pattern>
          <linearGradient id={rgId} x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stopColor={(themeConfig.palettes?.[0] || {}).bg || "#1e3a8a"}/><stop offset="50%" stopColor={(themeConfig.palettes?.[1] || themeConfig.palettes?.[0] || {}).line || "#2563eb"}/><stop offset="100%" stopColor={(themeConfig.palettes?.[0] || {}).border || "#7c3aed"}/></linearGradient>
          <radialGradient id={bgId} cx="50%" cy="45%" r="65%"><stop offset="0%" stopColor={bgStart} stopOpacity="0.65"/><stop offset="100%" stopColor={bgEnd} stopOpacity="1"/></radialGradient>
        </defs>
        <rect width={VW} height={VH} fill={`url(#${bgId})`}/>
        {themeConfig.showDots !== false && <rect width={VW} height={VH} fill={`url(#${dotId})`}/>}
        <g transform={`translate(${ox},${oy}) scale(${zoom})`}>
          {/* Edges */}
          {visEdges.map(edge => {
            const fn = nodes.find(n=>n.id===edge.from), tn = nodes.find(n=>n.id===edge.to);
            if (!fn||!tn) return null;
            const fp = getPos(edge.from), tp = getPos(edge.to);
            const pal = fn.pal || (themeConfig.palettes || PALETTES)[0];
            const col = themeConfig.edgeColor || (fn.id==="root" ? "#c7d2fe" : pal.line);
            const sw  = edge.depth===1?3.4:edge.depth===2?2.2:1.4;
            const op  = edge.depth===1?0.78:edge.depth===2?0.56:0.40;
            const isH = hovered===edge.from||hovered===edge.to;
            const pathD = (isFlowLayout) ? `M ${fp.x} ${fp.y} L ${tp.x} ${tp.y}` : bz(fp.x,fp.y,tp.x,tp.y);
            return <path key={edge.id} d={pathD} fill="none" stroke={col} strokeWidth={isH?sw+1.2:sw} strokeLinecap="round" opacity={isH?Math.min(op+0.28,1):op} style={{transition:"all 0.12s",filter:themeConfig.edgeGlow?`drop-shadow(0 0 10px ${col}66)`:"none"}} strokeDasharray={themeConfig.edgeGlow?"2 2":undefined}/>;
          })}
          {/* Nodes */}
          {visNodes.map(node => (
            <MindNode key={node.id} node={node} pos={getPos(node.id)} selected={selected} hovered={hovered} collapsed={collapsed} onDown={onDown} onEnter={setHovered} onLeave={()=>setHovered(null)} onClick={onNodeClick} rootLabel={rootLabel} nodeData={nodeDataMap[node.id]} zoom={zoom} themeConfig={themeConfig} gradientId={rgId}/>
          ))}
        </g>
      </svg>

      {/* Tooltip with expandable content */}
      {selNode && selNode.kind!=="root" && (() => {
        const pal = selNode.pal || PALETTES[0];
        const kl  = {branch:"BRANCH",child:"TOPIC",grandchild:"DETAIL"}[selNode.kind]||"NODE";
        const nodeData = nodeDataMap[selNode.id] || {};
        const hasSummary = nodeData.summary && nodeData.summary.length > 0;
        const hasDesc = nodeData.description && nodeData.description.length > 0;
        const labelView = ellipsize(selNode.label, 140);
        const summaryView = ellipsize(nodeData.summary || "", 220);
        return (
          <div style={{position:"absolute",bottom:80,left:"50%",transform:"translateX(-50%)",zIndex:50,background:"#fff",border:`2px solid ${pal.border}`,borderRadius:18,padding:"14px 20px",minWidth:280,maxWidth:520,boxShadow:"0 16px 56px rgba(0,0,0,0.13)",overflow:"hidden"}}>
            <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",marginBottom:10}}>
              <span style={{background:pal.bg,color:"#fff",fontSize:10.5,fontWeight:800,padding:"3px 10px",borderRadius:20,letterSpacing:"0.08em"}}>{kl}</span>
              <button onClick={()=>setSelected(null)} style={{background:"#f1f5f9",border:"none",cursor:"pointer",width:24,height:24,borderRadius:"50%",color:"#94a3b8",fontSize:16,fontWeight:700,display:"flex",alignItems:"center",justifyContent:"center"}}>×</button>
            </div>
            <div style={{fontWeight:700,color:pal.text,fontSize:14,lineHeight:1.65,wordBreak:"break-word"}} title={labelView.truncated ? selNode.label : undefined}>{labelView.short}</div>
            {hasSummary && <p style={{fontSize:12,color:"#475569",margin:"10px 0 0",lineHeight:1.5,background:pal.light,padding:"8px 12px",borderRadius:10,borderLeft:`3px solid ${pal.line}`,maxWidth:520}} title={summaryView.truncated ? nodeData.summary : undefined}>{summaryView.short}</p>}
            {hasDesc && <p style={{fontSize:11.5,color:"#334155",margin:"10px 0 0",lineHeight:1.6,fontStyle:"italic",padding:"10px 12px",background:"#f8f9fa",borderRadius:10,borderLeft:`3px solid #cbd5e1`,maxWidth:520}}>{nodeData.description}</p>}
            {nodeData.contentAvailable && !hasDesc && <p style={{fontSize:11,color:pal.text,margin:"8px 0 0",fontWeight:600,padding:"6px 10px",background:pal.light,borderRadius:8,display:"inline-block"}}>📄 Expandable content available</p>}
            {selNode.hasKids&&<p style={{fontSize:12,color:"#94a3b8",margin:"8px 0 0"}}>{collapsed.has(selNode.id)?"▶ Collapsed — click to expand":"Click to collapse sub-topics"}</p>}
            <p style={{fontSize:11,color:"#cbd5e1",margin:"8px 0 0",fontFamily:"monospace"}}>✋ Drag this node to reposition</p>
          </div>
        );
      })()}

      {/* Legend */}
      <div style={{display:"flex",flexWrap:"wrap",gap:7,padding:"10px 18px 12px",borderTop:"1px solid #e8edf5",background:"rgba(255,255,255,0.97)",backdropFilter:"blur(8px)",alignItems:"center"}}>
        <Layers size={13} color="#94a3b8" style={{flexShrink:0}}/>
        {branches.map((b,i) => {
          const pal  = PALETTES[i%PALETTES.length];
          const bid  = String(b?.id ?? `b${i}`);
          const isC  = collapsed.has(bid);
          const lbl  = safeStr(b?.label ?? b?.name) || `Branch ${i+1}`;
          return (
            <button key={bid} onClick={()=>toggleCollapse(bid)} title={lbl} style={{display:"flex",alignItems:"center",gap:6,fontSize:11.5,fontWeight:600,color:isC?"#fff":pal.text,background:isC?pal.bg:pal.light,border:`1.5px solid ${isC?pal.border:pal.muted}`,padding:"3px 10px",borderRadius:20,cursor:"pointer",transition:"all 0.15s",maxWidth:200}} onMouseEnter={e=>{if(!isC)e.currentTarget.style.background=pal.muted;}} onMouseLeave={e=>{if(!isC)e.currentTarget.style.background=pal.light;}}>
              <div style={{width:7,height:7,borderRadius:"50%",flexShrink:0,background:isC?"#fff":pal.bg}}/>
              <span style={{overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap"}}>{lbl.length>28?lbl.slice(0,26)+"…":lbl}</span>
            </button>
          );
        })}
        <div style={{marginLeft:"auto",fontSize:11,color:"#cbd5e1",fontStyle:"italic",flexShrink:0}}>Drag nodes · click to toggle</div>
      </div>
    </div>
  );
}

function ellipsize(text, maxC = 140) {
  const t = safeStr(text);
  if (!t) return { short: "", truncated: false };
  if (t.length <= maxC) return { short: t, truncated: false };
  return { short: `${t.slice(0, maxC - 1)}…`, truncated: true };
}