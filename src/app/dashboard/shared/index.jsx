"use client";

// ── MarkdownSummary ────────────────────────────────────────────────────────────
function inlineFormat(text) {
  return text
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g,     '<em>$1</em>')
    .replace(/`(.+?)`/g,       '<code style="background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:12px;">$1</code>');
}

export function MarkdownSummary({ text }) {
  if (!text) return null;
  const lines = text.split('\n');
  const output = [];
  let listBuf = [], key = 0;
  const flushList = () => {
    if (!listBuf.length) return;
    output.push(
      <ul key={key++} style={{ margin: '0 0 16px 0', paddingLeft: '20px' }}>
        {listBuf.map((item, i) => (
          <li key={i} style={{ fontSize: '14px', color: '#374151', marginBottom: '8px', lineHeight: '1.65' }}
            dangerouslySetInnerHTML={{ __html: inlineFormat(item) }} />
        ))}
      </ul>
    );
    listBuf = [];
  };
  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) { flushList(); continue; }
    if (line.startsWith('## '))   { flushList(); output.push(<h2 key={key++} style={{ fontSize: '17px', fontWeight: 700, color: '#111827', margin: '24px 0 10px', paddingBottom: '8px', borderBottom: '2px solid #e5e7eb' }}>{line.replace(/^##\s+/, '')}</h2>); continue; }
    if (line.startsWith('### '))  { flushList(); output.push(<h3 key={key++} style={{ fontSize: '15px', fontWeight: 600, color: '#374151', margin: '18px 0 8px' }}>{line.replace(/^###\s+/, '')}</h3>); continue; }
    if (line.startsWith('#### ')) { flushList(); output.push(<h4 key={key++} style={{ fontSize: '13px', fontWeight: 600, color: '#6b7280', margin: '14px 0 6px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>{line.replace(/^####\s+/, '')}</h4>); continue; }
    if (line.startsWith('- ') || line.startsWith('* ')) { listBuf.push(line.replace(/^[-*]\s+/, '')); continue; }
    flushList();
    output.push(<p key={key++} style={{ fontSize: '14px', color: '#374151', margin: '0 0 12px', lineHeight: '1.7' }} dangerouslySetInnerHTML={{ __html: inlineFormat(line) }} />);
  }
  flushList();
  return <div style={{ fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif' }}>{output}</div>;
}

// ── SidebarItem ────────────────────────────────────────────────────────────────
export function SidebarItem({ icon, label, active, onClick, collapsed }) {
  return (
    <button onClick={onClick} className={`flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all duration-200 group w-full mb-1 ${active ? 'bg-white shadow-sm text-slate-900 font-medium' : 'text-slate-500 hover:bg-slate-200/50 hover:text-slate-700'} ${collapsed ? 'justify-center' : ''}`}>
      <span className={`${active ? 'text-blue-600' : 'text-slate-400 group-hover:text-slate-600'}`}>{icon}</span>
      {!collapsed && <span className="text-[14px]">{label}</span>}
    </button>
  );
}

// ── PPTSlide ───────────────────────────────────────────────────────────────────
import { useState } from 'react';
import { Copy, Check } from 'lucide-react';

export function PPTSlide({ slide }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    const t = Array.isArray(slide.content) ? slide.content.join('\n') : (slide.content || "");
    navigator.clipboard.writeText(`${slide.title}\n\n${t}`);
    setCopied(true); setTimeout(() => setCopied(false), 2000);
  };
  return (
    <div className="bg-white border-2 border-slate-200 rounded-xl p-6 shadow-sm hover:shadow-md relative group">
      <button onClick={copy} className="absolute top-4 right-4 p-2 text-slate-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg opacity-0 group-hover:opacity-100 transition-all">
        {copied ? <Check size={16} className="text-green-500" /> : <Copy size={16} />}
      </button>
      <div className="text-xs font-semibold text-blue-600 mb-1">SLIDE {slide.slide_number}</div>
      <h3 className="text-lg font-bold text-slate-800 pr-8 mb-4">{slide.title}</h3>
      <div className="space-y-2 mb-4">
        {Array.isArray(slide.content)
          ? slide.content.map((pt, i) => <div key={i} className="flex gap-2 text-sm text-slate-600"><span className="text-blue-500 mt-1">•</span><span>{pt}</span></div>)
          : <div className="flex gap-2 text-sm text-slate-600"><span className="text-blue-500 mt-1">•</span><span>{slide.content || "No content."}</span></div>}
      </div>
      {slide.notes && <div className="mt-4 pt-4 border-t border-slate-100"><div className="text-xs font-semibold text-slate-400 mb-1">NOTES</div><p className="text-xs text-slate-500 italic">{slide.notes}</p></div>}
    </div>
  );
}

// ── ChatMessage ────────────────────────────────────────────────────────────────
import { User, Bot, Loader2, ImageIcon } from 'lucide-react';

const API_BASE_URL = "http://127.0.0.1:8000";

export function ChatMessage({ role, text, isThinking, images }) {
  return (
    <div className={`flex w-full mb-6 ${role === 'user' ? 'justify-end' : 'justify-start'}`}>
      <div className={`flex max-w-[90%] md:max-w-[80%] ${role === 'user' ? 'flex-row-reverse' : 'flex-row'} gap-3`}>
        <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 border shadow-sm ${role === 'user' ? 'bg-slate-800 border-slate-800 text-white' : 'bg-white border-slate-100 text-blue-600'}`}>
          {role === 'user' ? <User size={14} /> : <Bot size={16} />}
        </div>
        <div className={`px-5 py-3.5 text-[15px] leading-relaxed shadow-sm ${role === 'user' ? 'bg-slate-800 text-white rounded-2xl rounded-tr-sm' : 'bg-white border border-slate-100 text-slate-700 rounded-2xl rounded-tl-sm'}`}>
          {isThinking ? (
            <div className="flex items-center gap-2 text-slate-400">
              <Loader2 size={14} className="animate-spin" />
              <span className="font-medium text-xs uppercase tracking-wide">Processing...</span>
            </div>
          ) : (
            <>
              <div className="whitespace-pre-wrap font-sans">{text}</div>
              {images?.length > 0 && (
                <div className="mt-4 pt-4 border-t border-slate-100">
                  <div className="text-xs font-semibold text-slate-400 mb-3 flex items-center gap-1"><ImageIcon size={12} />DOCUMENT FIGURES ({images.length})</div>
                  <div className="grid grid-cols-2 gap-2">
                    {images.map((img, i) => (
                      <div key={i} className="group relative rounded-lg overflow-hidden border border-slate-200 bg-slate-50 hover:border-blue-300 transition-all">
                        <img src={`${API_BASE_URL}${img.url}`} alt={`Page ${img.page}`} className="w-full h-32 object-cover group-hover:scale-105 transition-transform" onError={e => { e.target.parentElement.style.display = 'none'; }} />
                        <div className="absolute bottom-0 left-0 right-0 bg-gradient-to-t from-black/60 to-transparent px-2 py-1.5"><span className="text-white text-xs font-medium">Page {img.page}</span></div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

// ── UploadZone ─────────────────────────────────────────────────────────────────
import { useRef } from 'react';
import { UploadCloud, FileText, Presentation, BarChart3, File } from 'lucide-react';

export function UploadZone({ onUpload, isUploading }) {
  const fileRef = useRef(null);
  const [drag, setDrag] = useState(false);
  const handleDrag = (e) => { e.preventDefault(); e.stopPropagation(); setDrag(e.type === "dragenter" || e.type === "dragover"); };
  const handleDrop = (e) => { e.preventDefault(); e.stopPropagation(); setDrag(false); if (e.dataTransfer.files?.[0]) onUpload(e.dataTransfer.files[0]); };
  return (
    <div className="flex flex-col items-center justify-center w-full h-full bg-slate-50 p-8">
      <div className="max-w-md w-full text-center">
        <h1 className="text-3xl font-bold text-slate-800 mb-2">Smart Document AI</h1>
        <p className="text-slate-500 mb-8">Upload any document to start analyzing</p>
        <div className={`relative flex flex-col items-center justify-center w-full h-64 rounded-2xl border-2 border-dashed transition-all bg-white ${drag ? 'border-blue-500 bg-blue-50/50' : 'border-slate-300 hover:border-slate-400'}`}
          onDragEnter={handleDrag} onDragLeave={handleDrag} onDragOver={handleDrag} onDrop={handleDrop}>
          {isUploading ? (
            <div className="flex flex-col items-center animate-pulse"><Loader2 size={48} className="text-blue-500 animate-spin mb-4" /><p className="font-semibold text-slate-700">Processing...</p></div>
          ) : (
            <>
              <div className="p-4 bg-blue-50 rounded-full mb-4 text-blue-600"><UploadCloud size={32} /></div>
              <p className="text-sm font-semibold text-slate-700 mb-2">Click to upload or drag & drop</p>
              <p className="text-xs text-slate-500">PDF, DOCX, PPTX, Excel, Images, Video</p>
              <input ref={fileRef} type="file" className="absolute inset-0 w-full h-full opacity-0 cursor-pointer" onChange={e => { if (e.target.files?.[0]) onUpload(e.target.files[0]); }} />
            </>
          )}
        </div>
        <div className="mt-8 flex flex-wrap gap-4 justify-center">
          {[{ icon: <FileText size={14} className="text-red-500" />, l: 'PDF' }, { icon: <Presentation size={14} className="text-orange-500" />, l: 'PPTX' }, { icon: <BarChart3 size={14} className="text-green-500" />, l: 'XLSX' }, { icon: <File size={14} className="text-blue-500" />, l: 'DOCX' }].map(({ icon, l }) => (
            <div key={l} className="flex items-center gap-2 text-xs text-slate-500 bg-white px-3 py-2 rounded-full border border-slate-200">{icon}{l}</div>
          ))}
        </div>
      </div>
    </div>
  );
}
