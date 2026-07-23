import React, { useRef, useState, useCallback, useEffect } from 'react';

// Layout constants 
const NODE_W   = 200;
const NODE_H   = 70;
const CYL_CAP  = 14;

// Arrow path builder
function buildEdgePath(x1, y1, x2, y2, fromShape, toShape) {
  const dx = x2 - x1;
  const dy = y2 - y1;

  // Helper: half-dimensions per shape type
  function exitOffset(shape, dx, dy) {
    const isVertical = Math.abs(dy) >= Math.abs(dx);
    if (shape === 'pill')    return isVertical ? { ox: 0,       oy: dy > 0 ? 28  : -28  } : { ox: dx > 0 ? 55 : -55, oy: 0 };
    if (shape === 'diamond') return isVertical ? { ox: 0,       oy: dy > 0 ? 42  : -42  } : { ox: dx > 0 ? 50 : -50, oy: 0 };
    /* rect / cylinder */    return isVertical ? { ox: 0,       oy: dy > 0 ? NODE_H/2 : -NODE_H/2 } : { ox: dx > 0 ? NODE_W/2 : -NODE_W/2, oy: 0 };
  }

  const sOff = exitOffset(fromShape, dx, dy);
  const tOff = exitOffset(toShape, -dx, -dy);

  const sx = x1 + sOff.ox, sy = y1 + sOff.oy;
  const tx = x2 + tOff.ox, ty = y2 + tOff.oy;

  const isVertical = Math.abs(dy) >= Math.abs(dx);
  if (isVertical) {
    // Straight vertical or slight curve
    if (Math.abs(sx - tx) < 10) {
      return `M ${sx} ${sy} L ${tx} ${ty}`;
    }
    // Bent path for branch offsets
    const my = (sy + ty) / 2;
    return `M ${sx} ${sy} C ${sx} ${my}, ${tx} ${my}, ${tx} ${ty}`;
  } else {
    // Horizontal with S-curve
    const mx = (sx + tx) / 2;
    return `M ${sx} ${sy} C ${mx} ${sy}, ${mx} ${ty}, ${tx} ${ty}`;
  }
}

// Individual shape renderers

function PillShape({ x, y, fill, stroke, text, label, description }) {
  const rx = 55, ry = 22;
  return (
    <g filter="url(#shadow)">
      <ellipse cx={x} cy={y} rx={rx} ry={ry}
               fill={fill} stroke={stroke} strokeWidth={2.5} />
      <text x={x} y={y + 5} textAnchor="middle" fontSize={13} fontWeight="700"
            fill={text || stroke} fontFamily="'Segoe UI', system-ui, sans-serif">
        {label}
      </text>
    </g>
  );
}

function RectShape({ x, y, fill, stroke, text, label, description }) {
  const w = NODE_W, h = NODE_H;
  const lx = x - w / 2, ty = y - h / 2;
  return (
    <g filter="url(#shadow)">
      <rect x={lx} y={ty} width={w} height={h} rx={10}
            fill={fill} stroke={stroke} strokeWidth={2} />
      {/* Top accent bar */}
      <rect x={lx} y={ty} width={w} height={6} rx={10}
            fill={stroke} />
      <rect x={lx} y={ty + 4} width={w} height={4}
            fill={stroke} />
      {/* Type label */}
      <text x={lx + 10} y={ty + 17} fontSize={8} fontWeight="600" letterSpacing="1"
            fill={stroke} fontFamily="'Segoe UI', system-ui, sans-serif"
            textTransform="uppercase" opacity={0.8}>
        ⚙ PROCESS
      </text>
      <text x={x} y={y + 6} textAnchor="middle" fontSize={12} fontWeight="700"
            fill={text || '#1E293B'} fontFamily="'Segoe UI', system-ui, sans-serif">
        {label}
      </text>
      {description && (
        <text x={x} y={y + 20} textAnchor="middle" fontSize={9} fill="#64748B"
              fontFamily="'Segoe UI', system-ui, sans-serif">
          {description}
        </text>
      )}
    </g>
  );
}

function DiamondShape({ x, y, fill, stroke, text, label, description }) {
  const hw = NODE_W / 2 - 4;
  const hh = NODE_H / 2 + 8;
  const pts = `${x},${y - hh} ${x + hw},${y} ${x},${y + hh} ${x - hw},${y}`;
  return (
    <g filter="url(#shadow)">
      <polygon points={pts} fill={fill} stroke={stroke} strokeWidth={2} />
      <text x={x} y={y - 4} textAnchor="middle" fontSize={11} fontWeight="700"
            fill={text || stroke} fontFamily="'Segoe UI', system-ui, sans-serif">
        {label}
      </text>
      {description && (
        <text x={x} y={y + 10} textAnchor="middle" fontSize={9} fill="#92400E"
              fontFamily="'Segoe UI', system-ui, sans-serif">
          {description}
        </text>
      )}
    </g>
  );
}

function CylinderShape({ x, y, fill, stroke, text, label, description }) {
  const w  = NODE_W - 10;
  const h  = NODE_H;
  const lx = x - w / 2;
  const ty = y - h / 2;
  const rx = w / 2, ry = CYL_CAP;
  return (
    <g filter="url(#shadow)">
      {/* Body */}
      <rect x={lx} y={ty + ry} width={w} height={h - ry} rx={0}
            fill={fill} stroke={stroke} strokeWidth={2} />
      {/* Bottom cap */}
      <ellipse cx={x} cy={ty + h} rx={rx} ry={ry}
               fill={fill} stroke={stroke} strokeWidth={2} />
      {/* Top cap (colored) */}
      <ellipse cx={x} cy={ty + ry} rx={rx} ry={ry}
               fill={stroke} stroke={stroke} strokeWidth={2} />
      <text x={x} y={y + 10} textAnchor="middle" fontSize={11} fontWeight="700"
            fill="#fff" fontFamily="'Segoe UI', system-ui, sans-serif">
        {label}
      </text>
    </g>
  );
}

function FlowNode({ node }) {
  const { shape, x, y, fill, stroke, text, label, description } = node;
  const props = { x, y, fill, stroke, text: text || node.bot, label, description };
  switch (shape) {
    case 'pill':     return <PillShape     {...props} />;
    case 'diamond':  return <DiamondShape  {...props} />;
    case 'cylinder': return <CylinderShape {...props} />;
    default:         return <RectShape     {...props} />;
  }
}

// Swim-lane group container
function GroupBox({ group }) {
  const { x, y, w, h, fill, stroke, label, label_bg } = group;
  const badgeBg = label_bg || stroke;
  const textLen = label.length;
  const badgeW  = textLen * 7.2 + 20;
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} rx={14}
            fill={fill} stroke={stroke} strokeWidth={1.5}
            strokeDasharray="10 5" opacity={0.9} />
      {/* Label badge */}
      <rect x={x + 14} y={y - 13} width={badgeW} height={26}
            rx={7} fill={badgeBg} />
      <text x={x + 14 + badgeW / 2} y={y + 7}
            textAnchor="middle" fontSize={11} fontWeight="700" fill="#fff"
            fontFamily="'Segoe UI', system-ui, sans-serif">
        {label}
      </text>
    </g>
  );
}

//  Edge / Arrow 
function FlowEdge({ edge, nodeMap }) {
  const from = nodeMap[edge.from];
  const to   = nodeMap[edge.to];
  if (!from || !to) return null;

  const d     = buildEdgePath(from.x, from.y, to.x, to.y, from.shape || 'rect', to.shape || 'rect');
  const label = edge.label || '';
  const mx    = (from.x + to.x) / 2;
  const my    = (from.y + to.y) / 2;

  // Dashed style for "retry" / back edges (going upward)
  const isBackEdge   = to.y < from.y;
  const strokeStyle  = isBackEdge ? "8 4" : "none";
  const arrowColor   = label === 'Yes' ? '#16A34A'
                     : label === 'No'  ? '#DC2626'
                     : '#64748B';
  const markerId = label === 'Yes' ? 'arrow-yes'
                 : label === 'No'  ? 'arrow-no'
                 : 'arrow-default';

  return (
    <g>
      <path d={d} fill="none" stroke={arrowColor} strokeWidth={2}
            strokeDasharray={strokeStyle}
            markerEnd={`url(#${markerId})`} />
      {label && (
        <g>
          <rect x={mx - label.length * 4 - 6} y={my - 11}
                width={label.length * 8 + 12} height={20}
                rx={10} fill={arrowColor} />
          <text x={mx} y={my + 4} textAnchor="middle" fontSize={10}
                fill="#fff" fontWeight="700"
                fontFamily="'Segoe UI', system-ui, sans-serif">
            {label}
          </text>
        </g>
      )}
    </g>
  );
}

// Zoom controls
function ZoomControls({ zoom, onZoomIn, onZoomOut, onReset }) {
  const btn = {
    width: 32, height: 32, background: 'white',
    border: '1px solid #E2E8F0', borderRadius: 8,
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    cursor: 'pointer', fontSize: 18, color: '#334155',
    boxShadow: '0 1px 4px rgba(0,0,0,0.1)',
    userSelect: 'none',
  };
  return (
    <div style={{
      position: 'absolute', top: 16, right: 16,
      display: 'flex', flexDirection: 'column', gap: 6, zIndex: 10,
    }}>
      <div style={btn} onClick={onZoomIn} title="Zoom in">+</div>
      <div style={btn} onClick={onZoomOut} title="Zoom out">−</div>
      <div style={{ ...btn, fontSize: 13 }} onClick={onReset} title="Reset">⊙</div>
    </div>
  );
}

//  Main component
export default function FlowchartRenderer({ data }) {
  const svgRef      = useRef(null);
  const [zoom, setZoom] = useState(1);

  const handleZoomIn  = () => setZoom(z => Math.min(z + 0.15, 2.5));
  const handleZoomOut = () => setZoom(z => Math.max(z - 0.15, 0.3));
  const handleReset   = () => setZoom(1);

  const handleDownload = useCallback(() => {
    if (!svgRef.current) return;
    const svg    = new XMLSerializer().serializeToString(svgRef.current);
    const blob   = new Blob([svg], { type: 'image/svg+xml' });
    const url    = URL.createObjectURL(blob);
    const a      = document.createElement('a');
    a.href       = url;
    a.download   = `${(data?.title || 'flowchart').replace(/\s+/g, '_')}.svg`;
    a.click();
    URL.revokeObjectURL(url);
  }, [data]);

  if (!data || !data.nodes || !data.edges) {
    return (
      <div style={{
        padding: 48, textAlign: 'center', color: '#94A3B8',
        fontFamily: 'system-ui', fontSize: 15,
      }}>
        No flowchart data available.
      </div>
    );
  }

  const { title, nodes, edges, groups = [], canvas_w = 1100, canvas_h = 900 } = data;
  const nodeMap = Object.fromEntries(nodes.map(n => [n.id, n]));
  const nodeCount = nodes.length;
  const connCount = edges.length;

  return (
    <div style={{ fontFamily: "'Segoe UI', system-ui, sans-serif", background: '#F1F5F9' }}>

      {/* ── Header ── */}
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        padding: '10px 18px',
        background: '#1E293B',
        borderBottom: '1px solid #334155',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {/* Green dot icon */}
          <div style={{
            width: 28, height: 28, borderRadius: 8,
            background: 'linear-gradient(135deg,#22C55E,#16A34A)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: 14,
          }}>🔀</div>
          <span style={{ color: '#F1F5F9', fontWeight: 700, fontSize: 14 }}>
            {title || 'Process Flowchart'}
          </span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <span style={{ color: '#94A3B8', fontSize: 12 }}>
            {nodeCount} nodes · {connCount} connections
          </span>
          <button onClick={handleDownload} style={{
            padding: '5px 14px', background: '#3B82F6', color: '#fff',
            border: 'none', borderRadius: 7, cursor: 'pointer',
            fontSize: 12, fontWeight: 600,
          }}>
            ↓ SVG
          </button>
        </div>
      </div>

      {/* ── Canvas ── */}
      <div style={{ position: 'relative', overflowX: 'auto', overflowY: 'auto', maxHeight: '78vh' }}>
        <ZoomControls zoom={zoom}
          onZoomIn={handleZoomIn} onZoomOut={handleZoomOut} onReset={handleReset} />

        <div style={{
          transform: `scale(${zoom})`,
          transformOrigin: 'top left',
          width: canvas_w,
          height: canvas_h,
        }}>
          <svg
            ref={svgRef}
            width={canvas_w}
            height={canvas_h}
            viewBox={`0 0 ${canvas_w} ${canvas_h}`}
            xmlns="http://www.w3.org/2000/svg"
            style={{ display: 'block' }}
          >
            <defs>
              {/* Dot-grid background */}
              <pattern id="dotgrid" x="0" y="0" width="28" height="28" patternUnits="userSpaceOnUse">
                <circle cx="1.5" cy="1.5" r="1.5" fill="#CBD5E1" opacity="0.6" />
              </pattern>

              {/* Drop shadow filter */}
              <filter id="shadow" x="-20%" y="-20%" width="140%" height="140%">
                <feDropShadow dx="0" dy="2" stdDeviation="3" floodColor="#00000018" />
              </filter>

              {/* Arrow markers — different colors for Yes/No/default */}
              {[
                { id: 'arrow-default', color: '#64748B' },
                { id: 'arrow-yes',     color: '#16A34A' },
                { id: 'arrow-no',      color: '#DC2626' },
              ].map(({ id, color }) => (
                <marker key={id} id={id} markerWidth="10" markerHeight="7"
                        refX="9" refY="3.5" orient="auto">
                  <polygon points="0 0, 10 3.5, 0 7" fill={color} />
                </marker>
              ))}
            </defs>

            {/* Background */}
            <rect width={canvas_w} height={canvas_h} fill="#EFF6FF" />
            <rect width={canvas_w} height={canvas_h} fill="url(#dotgrid)" />

            {/* Layer 1: Group containers */}
            <g id="groups">
              {groups.map(g => <GroupBox key={g.id} group={g} />)}
            </g>

            {/* Layer 2: Edges */}
            <g id="edges">
              {edges.map((e, i) => (
                <FlowEdge key={i} edge={e} nodeMap={nodeMap} />
              ))}
            </g>

            {/* Layer 3: Nodes */}
            <g id="nodes">
              {nodes.map(n => <FlowNode key={n.id} node={n} />)}
            </g>
          </svg>
        </div>
      </div>

      {/* ── Legend ── */}
      <div style={{
        display: 'flex', gap: 18, padding: '8px 18px', flexWrap: 'wrap',
        background: '#F8FAFC', borderTop: '1px solid #E2E8F0', fontSize: 11,
        color: '#64748B',
      }}>
        {[
          { color: '#0D9488', shape: 'pill',     label: 'Start / End' },
          { color: '#1D4ED8', shape: 'rect',     label: 'Process' },
          { color: '#CA8A04', shape: 'diamond',  label: 'Decision' },
          { color: '#DC2626', shape: 'cylinder', label: 'Data / Storage' },
        ].map(({ color, shape, label }) => (
          <div key={shape} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <div style={{
              width: 14, height: 14, flexShrink: 0, background: color,
              borderRadius: shape === 'pill' ? 7 : shape === 'diamond' ? 0 : 3,
              transform: shape === 'diamond' ? 'rotate(45deg)' : 'none',
            }} />
            <span>{label}</span>
          </div>
        ))}
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <div style={{
            width: 18, height: 12, border: '1.5px dashed #0EA5E9',
            borderRadius: 3, background: '#F0F9FF', flexShrink: 0,
          }} />
          <span>Phase / Swim Lane</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 'auto' }}>
          <span style={{ color: '#16A34A', fontWeight: 700 }}>— Yes</span>
          <span style={{ color: '#DC2626', fontWeight: 700 }}>— No</span>
          <span style={{ color: '#64748B', fontWeight: 700 }}>- - Retry</span>
        </div>
      </div>
    </div>
  );
}