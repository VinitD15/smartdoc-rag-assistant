"use client";

import { useState, useEffect } from 'react';
import { FileText, Loader2, RefreshCw, Copy, Check, Download, Search, File as FileIcon } from 'lucide-react';
import jsPDF from 'jspdf';
import { Document, Packer, Paragraph, HeadingLevel, AlignmentType } from 'docx';
import { saveAs } from 'file-saver';

const API_BASE_URL = "http://127.0.0.1:8000";

/* ─────────────────────────────────────────────
   Inline Markdown Renderer
───────────────────────────────────────────── */
function MarkdownSummary({ text }) {
  if (!text) return null;
  const lines = text.split('\n');
  const elements = [];
  let i = 0;

  const parseInline = (str) => {
    const parts = [];
    const regex = /(\*\*\*(.+?)\*\*\*|\*\*(.+?)\*\*|\*(.+?)\*|`([^`]+)`)/g;
    let last = 0, m;
    while ((m = regex.exec(str)) !== null) {
      if (m.index > last) parts.push(str.slice(last, m.index));
      if (m[1].startsWith('***'))     parts.push(<strong key={m.index}><em>{m[2]}</em></strong>);
      else if (m[1].startsWith('**')) parts.push(<strong key={m.index}>{m[3]}</strong>);
      else if (m[1].startsWith('*'))  parts.push(<em key={m.index}>{m[4]}</em>);
      else if (m[1].startsWith('`'))  parts.push(<code key={m.index} className="md-code-inline">{m[5]}</code>);
      last = m.index + m[0].length;
    }
    if (last < str.length) parts.push(str.slice(last));
    return parts.length ? parts : str;
  };

  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith('```')) {
      const lang = line.slice(3).trim();
      const codeLines = [];
      i++;
      while (i < lines.length && !lines[i].startsWith('```')) { codeLines.push(lines[i]); i++; }
      elements.push(
        <div key={i} className="md-code-block">
          {lang && <span className="md-code-lang">{lang}</span>}
          <pre><code>{codeLines.join('\n')}</code></pre>
        </div>
      );
      i++; continue;
    }
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(line.trim())) { elements.push(<hr key={i} className="md-hr" />); i++; continue; }
    const h3 = line.match(/^###\s+(.*)/);
    const h2 = line.match(/^##\s+(.*)/);
    const h1 = line.match(/^#\s+(.*)/);
    if (h1) { elements.push(<h1 key={i} className="md-h1">{parseInline(h1[1])}</h1>); i++; continue; }
    if (h2) { elements.push(<h2 key={i} className="md-h2">{parseInline(h2[1])}</h2>); i++; continue; }
    if (h3) { elements.push(<h3 key={i} className="md-h3">{parseInline(h3[1])}</h3>); i++; continue; }
    if (line.startsWith('> ')) {
      const quoteLines = [];
      while (i < lines.length && lines[i].startsWith('> ')) { quoteLines.push(lines[i].slice(2)); i++; }
      elements.push(<blockquote key={i} className="md-blockquote">{quoteLines.map((l, j) => <p key={j}>{parseInline(l)}</p>)}</blockquote>);
      continue;
    }
    if (/^[-*+]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^[-*+]\s+/.test(lines[i])) { items.push(<li key={i}>{parseInline(lines[i].replace(/^[-*+]\s+/, ''))}</li>); i++; }
      elements.push(<ul key={i} className="md-ul">{items}</ul>);
      continue;
    }
    if (/^\d+\.\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i])) { items.push(<li key={i}>{parseInline(lines[i].replace(/^\d+\.\s+/, ''))}</li>); i++; }
      elements.push(<ol key={i} className="md-ol">{items}</ol>);
      continue;
    }
    if (line.trim() === '') { i++; continue; }
    const paraLines = [];
    while (i < lines.length && lines[i].trim() !== '' && !/^[#>*+`-]/.test(lines[i]) && !/^\d+\./.test(lines[i])) { paraLines.push(lines[i]); i++; }
    if (paraLines.length) elements.push(<p key={i} className="md-p">{parseInline(paraLines.join(' '))}</p>);
    else i++;
  }
  return <div className="md-root">{elements}</div>;
}

/* ─────────────────────────────────────────────
   Main Component
───────────────────────────────────────────── */
export default function SummaryTool({ documentId, fileName, cachedSummary, onSummaryReady }) {
  const [summaryText,  setSummaryText]  = useState(cachedSummary?.content || "");
  const [summaryTopic, setSummaryTopic] = useState(cachedSummary?.topic   || "");
  const [topicInput,   setTopicInput]   = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [copied,       setCopied]       = useState(false);
  const [showDownloadMenu, setShowDownloadMenu] = useState(false);

  useEffect(() => {
    if (cachedSummary?.content) {
      setSummaryText(cachedSummary.content);
      setSummaryTopic(cachedSummary.topic || "");
    }
  }, [cachedSummary]);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (!e.target.closest('[data-dropdown="download-menu"]')) {
        setShowDownloadMenu(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const generate = async (topicOverride) => {
    if (!documentId) return alert("Upload a file first");
    const topic = (topicOverride !== undefined ? topicOverride : topicInput).trim();
    setIsGenerating(true);
    setSummaryText("");
    setSummaryTopic(topic);
    try {
      const res = await fetch(`${API_BASE_URL}/summary`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          document_id:  documentId,
          summary_type: 'full',
          length_pages: 3,
          topic:        topic || null,
        }),
      });
      if (!res.ok) throw new Error(res.statusText);
      const data = await res.json();
      if (data.success && data.summary) {
        setSummaryText(data.summary);
        if (onSummaryReady) {
          onSummaryReady({ content: data.summary, topic, generatedAt: Date.now() });
        }
      } else {
        throw new Error("No summary returned");
      }
    } catch {
      setSummaryText("Failed to generate summary. Please try again.");
    } finally {
      setIsGenerating(false);
    }
  };

  const copy = () => {
    navigator.clipboard.writeText(summaryText);
    setCopied(true); setTimeout(() => setCopied(false), 2000);
  };

  const download = () => {
    if (!summaryText) return;
    const topicSuffix = summaryTopic ? `_${summaryTopic.slice(0, 30).replace(/\s+/g, '_')}` : '';
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([summaryText], { type: 'text/plain' }));
    a.download = `${fileName}${topicSuffix}_Summary.txt`;
    a.click();
  };

  const downloadPDF = () => {
    if (!summaryText) return;
    const doc = new jsPDF({
      orientation: 'portrait',
      unit: 'mm',
      format: 'a4',
    });

    const pageWidth = doc.internal.pageSize.getWidth();
    const pageHeight = doc.internal.pageSize.getHeight();
    const margin = 15;
    const lineHeight = 5.5;
    let yPosition = margin;

    // ── Title ──
    doc.setFontSize(18);
    doc.setTextColor(15, 23, 42);
    doc.text("Document Summary", margin, yPosition);
    yPosition += 8;

    // ── Metadata ──
    doc.setFontSize(10);
    doc.setTextColor(51, 65, 85);
    doc.text(`Document: ${fileName}`, margin, yPosition);
    yPosition += 5;
    doc.text(`Generated: ${new Date().toLocaleString()}`, margin, yPosition);
    if (summaryTopic) {
      yPosition += 5;
      doc.text(`Topic: ${summaryTopic}`, margin, yPosition);
    }

    yPosition += 8;
    doc.setDrawColor(226, 232, 240);
    doc.line(margin, yPosition, pageWidth - margin, yPosition);
    yPosition += 5;

    // ── Content ──
    doc.setFontSize(11);
    doc.setTextColor(51, 65, 85);
    
    const lines = summaryText.split('\n');
    lines.forEach((line) => {
      if (yPosition > pageHeight - margin - 5) {
        doc.addPage();
        yPosition = margin;
      }
      
      if (line.trim()) {
        const splitText = doc.splitTextToSize(line, pageWidth - margin * 2);
        splitText.forEach((text) => {
          if (yPosition > pageHeight - margin - 5) {
            doc.addPage();
            yPosition = margin;
          }
          doc.text(text, margin, yPosition);
          yPosition += lineHeight;
        });
      } else {
        yPosition += 3;
      }
    });

    const topicSuffix = summaryTopic ? `_${summaryTopic.slice(0, 30).replace(/\s+/g, '_')}` : '';
    doc.save(`${fileName}${topicSuffix}_Summary.pdf`);
  };

  const downloadWord = async () => {
    if (!summaryText) return;
    
    const sections = [];
    
    // Title
    sections.push(
      new Paragraph({
        text: "Document Summary",
        heading: HeadingLevel.HEADING_1,
        alignment: AlignmentType.CENTER,
        spacing: { after: 400 },
      })
    );

    // Metadata
    sections.push(
      new Paragraph({
        text: `Document: ${fileName}`,
        spacing: { after: 200 },
      })
    );

    sections.push(
      new Paragraph({
        text: `Generated: ${new Date().toLocaleString()}`,
        spacing: { after: 200 },
      })
    );

    if (summaryTopic) {
      sections.push(
        new Paragraph({
          text: `Topic: ${summaryTopic}`,
          spacing: { after: 400 },
        })
      );
    } else {
      sections.push(new Paragraph({ text: "", spacing: { after: 400 } }));
    }

    // Content
    const lines = summaryText.split('\n');
    lines.forEach((line) => {
      if (line.trim()) {
        sections.push(
          new Paragraph({
            text: line,
            spacing: { after: 200 },
          })
        );
      } else {
        sections.push(new Paragraph({ text: "", spacing: { after: 100 } }));
      }
    });

    const doc = new Document({
      sections: [{ children: sections }],
    });

    const blob = await Packer.toBlob(doc);
    const topicSuffix = summaryTopic ? `_${summaryTopic.slice(0, 30).replace(/\s+/g, '_')}` : '';
    saveAs(blob, `${fileName}${topicSuffix}_Summary.docx`);
  };

  const wordCount = summaryText.split(/\s+/).filter(Boolean).length;

  const TOPIC_SUGGESTIONS = [
    "Introduction", "Results", "Conclusion",
    "History",
  ];

  return (
    <>
      <style>{`
        .sum-root {
          height: 100%; min-height: 0;
          display: flex; flex-direction: column;
          font-family: 'Inter', system-ui, sans-serif;
          overflow: hidden;
        }

        /* ── Top bar ── */
        .sum-bar {
          display: flex; align-items: flex-start; justify-content: space-between;
          padding: 0 0 14px; flex-shrink: 0;
          border-bottom: 1px solid #f0f0f0;
          gap: 12px;
        }
        .sum-bar-left { flex: 1; min-width: 0; }
        .sum-bar-left h2 {
          font-family: Georgia, serif; font-size: 20px;
          font-weight: 400; color: #0f172a; margin: 0 0 8px;
        }
        .sum-topic-row { display: flex; align-items: center; gap: 8px; max-width: 480px; }
        .sum-topic-wrap { flex: 1; position: relative; display: flex; align-items: center; }
        .sum-topic-icon {
          position: absolute; left: 10px; color: #94a3b8;
          pointer-events: none; display: flex; align-items: center;
        }
        .sum-topic-input {
          width: 100%; padding: 7px 12px 7px 32px;
          border: 1px solid #e2e8f0; border-radius: 7px;
          font-size: 13px; font-family: inherit; color: #1e293b;
          background: #fff; outline: none; transition: border-color 0.15s;
        }
        .sum-topic-input:focus { border-color: #94a3b8; }
        .sum-topic-input::placeholder { color: #94a3b8; }
        .sum-topic-input:disabled { opacity: 0.5; }

        .sum-bar-right { display: flex; align-items: center; gap: 8px; flex-shrink: 0; padding-top: 2px; }

        /* ── Buttons ── */
        .sum-btn {
          display: flex; align-items: center; gap: 6px;
          padding: 7px 14px; border-radius: 7px;
          font-size: 13px; font-weight: 500; cursor: pointer;
          border: 1px solid transparent;
          transition: background 0.15s, color 0.15s, border-color 0.15s;
          white-space: nowrap;
        }
        .sum-btn-primary { background: #1e293b; color: #fff; border-color: #1e293b; }
        .sum-btn-primary:hover:not(:disabled) { background: #334155; border-color: #334155; }
        .sum-btn-primary:disabled { opacity: 0.5; cursor: not-allowed; }
        .sum-btn-ghost { background: #fff; color: #475569; border-color: #e2e8f0; }
        .sum-btn-ghost:hover { background: #f8fafc; border-color: #cbd5e1; color: #0f172a; }
        .sum-btn-success { background: #f0fdf4; color: #16a34a; border-color: #bbf7d0; }

        /* ── Body ── */
        .sum-body {
          flex: 1; min-height: 0; background: #fff;
          border: 1px solid #e2e8f0; border-radius: 10px;
          overflow: hidden; display: flex; flex-direction: column;
          margin-top: 14px;
        }
        .sum-content {
          flex: 1; overflow-y: auto; min-height: 0;
          scrollbar-width: thin; scrollbar-color: #e2e8f0 transparent;
        }
        .sum-content::-webkit-scrollbar { width: 4px; }
        .sum-content::-webkit-scrollbar-thumb { background: #e2e8f0; border-radius: 4px; }

        /* Topic badge */
        .sum-topic-badge {
          display: inline-flex; align-items: center; gap: 5px;
          margin: 16px 28px 0; padding: 5px 10px; border-radius: 20px;
          background: #f1f5f9; border: 1px solid #e2e8f0;
          font-size: 11.5px; color: #475569; font-weight: 500;
        }

        /* ── Loading ── */
        .sum-loading { padding: 28px; }
        .sum-loading-row { display: flex; align-items: center; gap: 10px; margin-bottom: 24px; }
        .sum-loading-row span { font-size: 13px; color: #64748b; }
        .sum-skeleton {
          height: 12px; border-radius: 6px; background: #f1f5f9;
          margin-bottom: 10px; animation: shimmer 1.5s ease-in-out infinite;
        }
        @keyframes shimmer { 0%,100% { opacity: 0.5; } 50% { opacity: 1; } }

        /* ── Empty state ── */
        .sum-empty {
          flex: 1; display: flex; flex-direction: column;
          align-items: center; justify-content: center;
          gap: 12px; padding: 60px 20px; color: #94a3b8; text-align: center;
        }
        .sum-empty-icon {
          width: 48px; height: 48px; border: 1px dashed #e2e8f0; border-radius: 12px;
          display: flex; align-items: center; justify-content: center; margin-bottom: 4px;
        }
        .sum-empty h3 { font-size: 14px; font-weight: 500; color: #64748b; margin: 0; }
        .sum-empty p { font-size: 13px; color: #94a3b8; margin: 0; max-width: 280px; line-height: 1.5; }
        .sum-empty-chips {
          display: flex; flex-wrap: wrap; gap: 6px;
          justify-content: center; max-width: 340px; margin-top: 4px;
        }
        .sum-empty-chip {
          padding: 4px 10px; border-radius: 20px;
          background: #f8fafc; border: 1px solid #e2e8f0;
          font-size: 12px; color: #475569; cursor: pointer;
          transition: background 0.12s, border-color 0.12s;
        }
        .sum-empty-chip:hover { background: #f1f5f9; border-color: #cbd5e1; color: #0f172a; }
        .sum-empty-cta {
          margin-top: 8px; padding: 8px 18px; background: #1e293b; color: #fff;
          border: none; border-radius: 7px; font-size: 13px; font-weight: 500;
          cursor: pointer; transition: background 0.15s;
        }
        .sum-empty-cta:hover { background: #334155; }

        /* ── Footer ── */
        .sum-footer {
          display: flex; align-items: center; justify-content: space-between;
          padding: 10px 16px; border-top: 1px solid #f1f5f9;
          background: #fafafa; flex-shrink: 0;
        }
        .sum-footer-stat { font-size: 11.5px; color: #94a3b8; }
        .sum-footer-right { font-size: 11px; color: #cbd5e1; letter-spacing: 0.02em; }

        @keyframes spin { to { transform: rotate(360deg); } }

        /* ── Markdown ── */
        .md-root { padding: 24px 28px; color: #1e293b; font-size: 14px; line-height: 1.75; }
        .md-h1 { font-family: Georgia, serif; font-size: 22px; font-weight: 600; color: #0f172a; margin: 0 0 16px; padding-bottom: 8px; border-bottom: 2px solid #f1f5f9; }
        .md-h2 { font-size: 16px; font-weight: 600; color: #0f172a; margin: 28px 0 10px; display: flex; align-items: center; gap: 8px; }
        .md-h2::before { content: ''; display: inline-block; width: 3px; height: 16px; background: #334155; border-radius: 2px; flex-shrink: 0; }
        .md-h3 { font-size: 13.5px; font-weight: 600; color: #334155; margin: 20px 0 8px; text-transform: uppercase; letter-spacing: 0.06em; }
        .md-p { margin: 0 0 14px; color: #334155; }
        .md-ul { margin: 0 0 16px; padding-left: 0; list-style: none; }
        .md-ul li { position: relative; padding: 5px 0 5px 20px; color: #334155; border-bottom: 1px solid #f8fafc; }
        .md-ul li::before { content: '▸'; position: absolute; left: 0; color: #94a3b8; font-size: 10px; top: 7px; }
        .md-ol { margin: 0 0 16px; padding-left: 20px; }
        .md-ol li { padding: 4px 0; color: #334155; }
        .md-ol li::marker { color: #94a3b8; font-weight: 600; }
        .md-code-inline { font-family: monospace; font-size: 12.5px; background: #f1f5f9; color: #0f172a; padding: 1px 6px; border-radius: 4px; border: 1px solid #e2e8f0; }
        .md-code-block { background: #0f172a; border-radius: 8px; margin: 16px 0; overflow: hidden; }
        .md-code-lang { display: block; font-size: 11px; color: #64748b; padding: 8px 14px 0; font-family: monospace; letter-spacing: 0.05em; text-transform: uppercase; }
        .md-code-block pre { margin: 0; padding: 12px 14px 14px; overflow-x: auto; }
        .md-code-block code { font-family: monospace; font-size: 13px; color: #e2e8f0; line-height: 1.6; }
        .md-blockquote { margin: 16px 0; padding: 12px 16px; border-left: 3px solid #334155; background: #f8fafc; border-radius: 0 6px 6px 0; }
        .md-blockquote p { margin: 0; color: #475569; font-style: italic; font-size: 13.5px; }
        .md-hr { border: none; border-top: 1px solid #f1f5f9; margin: 24px 0; }
      `}</style>

      <div className="sum-root">

        {/* ── Top bar ── */}
        <div className="sum-bar">
          <div className="sum-bar-left">
            <h2>Summary</h2>
            <div className="sum-topic-row">
              <div className="sum-topic-wrap">
                <span className="sum-topic-icon"><Search size={13} /></span>
                <input
                  className="sum-topic-input"
                  placeholder="Optional: summarize a specific topic (e.g. AI, Chapter 2, results…)"
                  value={topicInput}
                  onChange={e => setTopicInput(e.target.value)}
                  onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); generate(); } }}
                  disabled={isGenerating}
                />
              </div>
            </div>
          </div>

          <div className="sum-bar-right">
            {summaryText && !isGenerating && (
              <>
                <button className={`sum-btn ${copied ? 'sum-btn-success' : 'sum-btn-ghost'}`} onClick={copy}>
                  {copied ? <><Check size={14} />Copied</> : <><Copy size={14} />Copy</>}
                </button>
                <div style={{ position: 'relative' }} data-dropdown="download-menu">
                  <button className="sum-btn sum-btn-ghost" onClick={() => setShowDownloadMenu(!showDownloadMenu)}>
                    <Download size={14} />Download <span style={{ fontSize: '11px', marginLeft: '2px' }}>▼</span>
                  </button>
                  {showDownloadMenu && (
                    <div style={{
                      position: 'absolute', top: '100%', right: 0, marginTop: '6px',
                      background: '#fff', border: '1px solid #e2e8f0', borderRadius: '7px',
                      boxShadow: '0 4px 12px rgba(0,0,0,0.1)', zIndex: 10, minWidth: '140px'
                    }}>
                      <button onClick={() => { download(); setShowDownloadMenu(false); }} style={{
                        display: 'block', width: '100%', padding: '9px 12px', textAlign: 'left',
                        border: 'none', background: 'transparent', cursor: 'pointer',
                        fontSize: '13px', color: '#1e293b', transition: 'background 0.1s',
                        borderBottom: '1px solid #f1f5f9'
                      }} onMouseEnter={e => e.target.style.background = '#f8fafc'} onMouseLeave={e => e.target.style.background = 'transparent'}>
                        📄 Text (.txt)
                      </button>
                      <button onClick={() => { downloadPDF(); setShowDownloadMenu(false); }} style={{
                        display: 'block', width: '100%', padding: '9px 12px', textAlign: 'left',
                        border: 'none', background: 'transparent', cursor: 'pointer',
                        fontSize: '13px', color: '#1e293b', transition: 'background 0.1s',
                        borderBottom: '1px solid #f1f5f9'
                      }} onMouseEnter={e => e.target.style.background = '#f8fafc'} onMouseLeave={e => e.target.style.background = 'transparent'}>
                        📕 PDF (.pdf)
                      </button>
                      <button onClick={() => { downloadWord(); setShowDownloadMenu(false); }} style={{
                        display: 'block', width: '100%', padding: '9px 12px', textAlign: 'left',
                        border: 'none', background: 'transparent', cursor: 'pointer',
                        fontSize: '13px', color: '#1e293b', transition: 'background 0.1s'
                      }} onMouseEnter={e => e.target.style.background = '#f8fafc'} onMouseLeave={e => e.target.style.background = 'transparent'}>
                        📘 Word (.docx)
                      </button>
                    </div>
                  )}
                </div>
              </>
            )}
            <button className="sum-btn sum-btn-primary" onClick={() => generate()} disabled={isGenerating}>
              {isGenerating
                ? <><Loader2 size={14} style={{ animation: 'spin 1s linear infinite' }} />Generating…</>
                : <><RefreshCw size={14} />{summaryText ? 'Regenerate' : 'Generate'}</>}
            </button>
          </div>
        </div>

        {/* ── Body ── */}
        <div className="sum-body">
          <div className="sum-content">
            {isGenerating ? (
              <div className="sum-loading">
                <div className="sum-loading-row">
                  <Loader2 size={16} color="#94a3b8" style={{ animation: 'spin 1s linear infinite', flexShrink: 0 }} />
                  <span>
                    {topicInput.trim()
                      ? `Summarising "${topicInput.trim()}" from your document…`
                      : 'Reading through your document…'}
                  </span>
                </div>
                {[85, 60, 75, 90, 50, 70, 80, 55, 65, 78, 45, 68].map((w, idx) => (
                  <div key={idx} className="sum-skeleton" style={{ width: `${w}%`, animationDelay: `${idx * 60}ms` }} />
                ))}
              </div>
            ) : summaryText ? (
              <>
                {summaryTopic && (
                  <div className="sum-topic-badge">
                    <Search size={11} />
                    Topic: <strong>{summaryTopic}</strong>
                  </div>
                )}
                <MarkdownSummary text={summaryText} />
              </>
            ) : (
              <div className="sum-empty">
                <div className="sum-empty-icon">
                  <FileText size={20} color="#cbd5e1" strokeWidth={1.5} />
                </div>
                <h3>No summary yet</h3>
                <p>Click Generate for a full summary, or type a topic above to focus on a specific area.</p>
                <div className="sum-empty-chips">
                  {TOPIC_SUGGESTIONS.map(t => (
                    <button key={t} className="sum-empty-chip" onClick={() => { setTopicInput(t); generate(t); }}>
                      {t}
                    </button>
                  ))}
                </div>
                <button className="sum-empty-cta" onClick={() => generate("")}>
                  Generate full summary
                </button>
              </div>
            )}
          </div>

          {summaryText && !isGenerating && (
            <div className="sum-footer">
              <span className="sum-footer-stat">{wordCount} words</span>
              <span className="sum-footer-right">Powered by Groq</span>
            </div>
          )}
        </div>

      </div>
    </>
  );
}