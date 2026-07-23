"use client";

import React, { useState, useEffect } from "react";
import mammoth from "mammoth";
import {
  FileText, AlertCircle, Download,
  Loader2, File as FileIcon, Table2,
} from "lucide-react";

const API_BASE_URL = "http://127.0.0.1:8000";

/* 
   EXCEL / CSV VIEWER  (needs: npm install xlsx)
 */
function ExcelViewer({ file }) {
  const [sheets,      setSheets]      = useState([]);
  const [activeSheet, setActiveSheet] = useState(0);
  const [loading,     setLoading]     = useState(true);
  const [error,       setError]       = useState(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const XLSX = (await import("xlsx")).default ?? await import("xlsx");
        const buf  = await file.arrayBuffer();
        const wb   = XLSX.read(buf, { type: "array" });
        const parsed = wb.SheetNames.map(name => ({
          name,
          rows: XLSX.utils.sheet_to_json(wb.Sheets[name], {
            header: 1, defval: "", blankrows: false,
          }),
        }));
        if (!cancelled) { setSheets(parsed); setLoading(false); }
      } catch {
        if (!cancelled) { setError("Could not parse this spreadsheet."); setLoading(false); }
      }
    })();
    return () => { cancelled = true; };
  }, [file]);

  if (loading) return (
    <Centered>
      <Loader2 size={28} color="#2563eb" style={{ animation: "spin 1s linear infinite" }} />
      <span style={{ fontSize: 13, color: "#64748b" }}>Reading spreadsheet…</span>
    </Centered>
  );
  if (error || !sheets.length) return (
    <Centered>
      <AlertCircle size={28} color="#ef4444" />
      <span style={{ fontSize: 13, color: "#ef4444" }}>{error ?? "Empty spreadsheet"}</span>
    </Centered>
  );

  const sheet   = sheets[activeSheet];
  const headers = sheet.rows[0] ?? [];
  const body    = sheet.rows.slice(1).filter(r => r.some(c => c !== ""));

  return (
    <>
      <style>{`
        @keyframes spin { to { transform: rotate(360deg); } }
        .xls-tab { padding:5px 13px;border-radius:6px;border:1px solid;font-size:12px;font-weight:600;cursor:pointer;white-space:nowrap;transition:all .14s; }
        .xls-tab.on { background:#0f172a;color:#fff;border-color:#0f172a; }
        .xls-tab:not(.on) { background:#fff;color:#64748b;border-color:#e2e8f0; }
        .xls-tab:not(.on):hover { background:#f8fafc;border-color:#94a3b8;color:#334155; }
        .xls-tr:hover td { background:#eff6ff !important; }
      `}</style>
      <div style={{ height:"100%",display:"flex",flexDirection:"column",fontFamily:"Inter,system-ui,sans-serif",background:"#f8fafc" }}>
        {sheets.length > 1 && (
          <div style={{ display:"flex",gap:5,padding:"8px 12px",background:"#fff",borderBottom:"1px solid #e2e8f0",overflowX:"auto",flexShrink:0,alignItems:"center" }}>
            <Table2 size={13} color="#94a3b8" style={{ flexShrink:0 }} />
            {sheets.map((s,i) => (
              <button key={i} onClick={() => setActiveSheet(i)}
                className={`xls-tab${i===activeSheet?" on":""}`}>{s.name}</button>
            ))}
          </div>
        )}
        <div style={{ flex:1,overflow:"auto",padding:"10px 12px" }}>
          {body.length === 0 ? (
            <Centered>
              <Table2 size={28} color="#cbd5e1" />
              <span style={{ fontSize:13,color:"#94a3b8" }}>This sheet has no data rows</span>
            </Centered>
          ) : (
            <table style={{ borderCollapse:"collapse",fontSize:12.5,background:"#fff",borderRadius:8,overflow:"hidden",boxShadow:"0 1px 6px rgba(0,0,0,.06)",minWidth:"100%" }}>
              <thead>
                <tr>
                  <th style={TH_NUM}>#</th>
                  {headers.map((h,ci) => <th key={ci} style={TH}>{String(h||`Col ${ci+1}`)}</th>)}
                </tr>
              </thead>
              <tbody>
                {body.map((row,ri) => (
                  <tr key={ri} className="xls-tr" style={{ background:ri%2===0?"#f8fafc":"#fff" }}>
                    <td style={TD_NUM}>{ri+1}</td>
                    {headers.map((_,ci) => <td key={ci} style={TD} title={String(row[ci]??"")}>{String(row[ci]??"")}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <div style={{ padding:"7px 14px",background:"#fff",borderTop:"1px solid #e2e8f0",flexShrink:0,display:"flex",alignItems:"center",justifyContent:"space-between",fontSize:11.5,color:"#94a3b8" }}>
          <span>{body.length.toLocaleString()} rows · {headers.length} columns</span>
          <span style={{ color:"#cbd5e1" }}>{sheet.name}</span>
        </div>
      </div>
    </>
  );
}

const TH     = { padding:"9px 14px",textAlign:"left",background:"#0f172a",color:"#f1f5f9",fontSize:11,fontWeight:700,letterSpacing:"0.05em",textTransform:"uppercase",whiteSpace:"nowrap",position:"sticky",top:0,zIndex:1 };
const TH_NUM = { ...TH, color:"#475569", width:44, textAlign:"center" };
const TD     = { padding:"8px 14px",borderBottom:"1px solid #f1f5f9",color:"#1e293b",maxWidth:220,overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap" };
const TD_NUM = { ...TD, color:"#cbd5e1", textAlign:"center", fontWeight:700, fontSize:11 };

/* 
   UNSUPPORTED (PPTX, etc.) — clean download card
 */
function UnsupportedViewer({ file, objectUrl }) {
  const ext = file?.name?.split(".")?.pop()?.toUpperCase() ?? "FILE";
  const map = {
    PPTX:{ bg:"#fff7ed", ico:"#f97316", label:"PowerPoint" },
    PPT: { bg:"#fff7ed", ico:"#f97316", label:"PowerPoint" },
    default:{ bg:"#eff6ff", ico:"#3b82f6", label:"File" },
  };
  const { bg, ico, label } = map[ext] ?? map.default;
  return (
    <div style={{ height:"100%",display:"flex",alignItems:"center",justifyContent:"center",background:"#f8fafc",padding:24 }}>
      <div style={{ background:"#fff",padding:"36px 32px",borderRadius:16,border:"1px solid #e2e8f0",boxShadow:"0 4px 24px rgba(0,0,0,.06)",maxWidth:340,width:"100%",textAlign:"center" }}>
        <div style={{ width:60,height:60,borderRadius:14,background:bg,display:"flex",alignItems:"center",justifyContent:"center",margin:"0 auto 16px" }}>
          <FileIcon size={28} color={ico} />
        </div>
        <span style={{ display:"inline-block",fontSize:10.5,fontWeight:800,color:ico,background:bg,border:`1px solid ${ico}33`,padding:"2px 10px",borderRadius:20,letterSpacing:"0.07em",marginBottom:12 }}>
          {ext} · {label}
        </span>
        <h3 style={{ fontSize:14,fontWeight:700,color:"#0f172a",margin:"0 0 8px",wordBreak:"break-all" }}>{file?.name}</h3>
        <p style={{ fontSize:12.5,color:"#94a3b8",margin:"0 0 20px",lineHeight:1.6 }}>
          This file type can't be previewed in the browser. Download it to open with the right app.
        </p>
        {objectUrl && (
          <a href={objectUrl} download={file?.name} style={{ display:"flex",alignItems:"center",justifyContent:"center",gap:8,width:"100%",padding:"11px 20px",borderRadius:9,background:"#1e293b",color:"#fff",fontSize:13.5,fontWeight:600,textDecoration:"none" }}
            onMouseEnter={e=>e.currentTarget.style.background="#334155"}
            onMouseLeave={e=>e.currentTarget.style.background="#1e293b"}>
            <Download size={16} /> Download to View
          </a>
        )}
      </div>
    </div>
  );
}

/*
   SMALL HELPERS
 */
function Centered({ children }) {
  return (
    <div style={{ height:"100%",width:"100%",display:"flex",flexDirection:"column",alignItems:"center",justifyContent:"center",gap:10,background:"#f8fafc" }}>
      {children}
    </div>
  );
}

/*
   MAIN EXPORT
 */
export default function FileViewer({ file }) {
  const [content,    setContent]    = useState(null);
  const [fileType,   setFileType]   = useState("loading");
  const [activeFile, setActiveFile] = useState(file);
  const [loading,    setLoading]    = useState(true);
  const [error,      setError]      = useState(null);

  /* 1. Session restore */
  useEffect(() => {
    const init = async () => {
      setLoading(true); setError(null);
      if (file) { setActiveFile(file); setLoading(false); return; }
      const storedId   = localStorage.getItem("documentId");
      const storedName = localStorage.getItem("fileName");
      if (storedId && storedName) {
        try {
          const res = await fetch(`${API_BASE_URL}/documents/${storedId}/download`);
          if (!res.ok) throw new Error();
          const blob = await res.blob();
          const ext  = storedName.split(".").pop().toLowerCase();
          const type = ext === "pdf" ? "application/pdf" : blob.type;
          setActiveFile(new File([blob], storedName, { type }));
        } catch {
          setError("Session expired. Please re-upload the document.");
          setFileType("error");
        }
      } else { setFileType("empty"); }
      setLoading(false);
    };
    init();
  }, [file]);

  /* 2. Process file */
  useEffect(() => {
    if (!activeFile) return;
    let blobUrl = null;
    const process = async () => {
      setLoading(true);
      const name = activeFile.name.toLowerCase();
      const ext  = name.split(".").pop();
      const mime = activeFile.type;

      // PDF
      if (mime === "application/pdf" || ext === "pdf") {
        blobUrl = URL.createObjectURL(new Blob([activeFile], { type: "application/pdf" }));
        setContent(blobUrl); setFileType("pdf"); setLoading(false); return;
      }
      // Image
      if (mime.startsWith("image/") || ["jpg","jpeg","png","gif","webp","svg"].includes(ext)) {
        blobUrl = URL.createObjectURL(activeFile);
        setContent(blobUrl); setFileType("image"); setLoading(false); return;
      }
      // Video
      if (mime.startsWith("video/") || ["mp4","webm","ogg","mov"].includes(ext)) {
        blobUrl = URL.createObjectURL(activeFile);
        setContent(blobUrl); setFileType("video"); setLoading(false); return;
      }
      // DOCX
      if (mime === "application/vnd.openxmlformats-officedocument.wordprocessingml.document" || ext === "docx") {
        try {
          const result = await mammoth.convertToHtml({ arrayBuffer: await activeFile.arrayBuffer() });
          setContent(result.value); setFileType("docx");
        } catch { setError("Failed to render Word document."); setFileType("error"); }
        setLoading(false); return;
      }
      // Excel / CSV → ExcelViewer handles its own parsing
      if (["xlsx","xls","csv"].includes(ext)
        || mime === "application/vnd.ms-excel"
        || mime === "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        || mime === "text/csv") {
        setContent(null); setFileType("excel"); setLoading(false); return;
      }
      // Plain text
      if (mime === "text/plain" || ["txt","md","json","log"].includes(ext)) {
        setContent(await activeFile.text()); setFileType("txt"); setLoading(false); return;
      }
      // Fallback — download prompt
      blobUrl = URL.createObjectURL(activeFile);
      setContent(blobUrl); setFileType("unsupported"); setLoading(false);
    };
    process().catch(() => { setError("Failed to render preview."); setFileType("error"); setLoading(false); });
    return () => { if (blobUrl) URL.revokeObjectURL(blobUrl); };
  }, [activeFile]);

  /* Render */
  if (loading) return (
    <Centered>
      <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
      <Loader2 size={30} color="#2563eb" style={{ animation: "spin 1s linear infinite" }} />
      <span style={{ fontSize: 13, color: "#64748b", fontFamily: "Inter,system-ui" }}>Loading preview…</span>
    </Centered>
  );
  if (fileType === "empty")  return <Centered><FileText size={40} strokeWidth={1.2} color="#cbd5e1" /><span style={{ fontSize:13,color:"#94a3b8",fontFamily:"Inter,system-ui" }}>No document loaded</span></Centered>;
  if (fileType === "error")  return <Centered><AlertCircle size={36} color="#ef4444" /><p style={{ fontSize:13,color:"#ef4444",margin:0,fontFamily:"Inter,system-ui",textAlign:"center",maxWidth:260 }}>{error}</p></Centered>;
  if (fileType === "pdf")    return <div style={{ width:"100%",height:"100%",background:"#475569" }}><iframe src={content} style={{ width:"100%",height:"100%",border:"none" }} title="PDF Preview" /></div>;
  if (fileType === "image")  return <div style={{ width:"100%",height:"100%",background:"#f1f5f9",display:"flex",alignItems:"center",justifyContent:"center",padding:16,overflow:"auto" }}><img src={content} alt="Preview" style={{ maxWidth:"100%",maxHeight:"100%",objectFit:"contain",borderRadius:8,boxShadow:"0 4px 24px rgba(0,0,0,.12)" }} /></div>;
  if (fileType === "video")  return <div style={{ width:"100%",height:"100%",background:"#000",display:"flex",alignItems:"center",justifyContent:"center" }}><video src={content} controls style={{ maxWidth:"100%",maxHeight:"100%" }} /></div>;
  if (fileType === "docx")   return <div style={{ width:"100%",height:"100%",background:"#f1f5f9",overflowY:"auto",padding:"24px 32px",display:"flex",justifyContent:"center" }}><div style={{ background:"#fff",padding:"48px 56px",maxWidth:780,width:"100%",boxShadow:"0 2px 16px rgba(0,0,0,.08)",borderRadius:4,fontFamily:"Georgia,serif",fontSize:15,color:"#1e293b",lineHeight:1.8,minHeight:600 }} dangerouslySetInnerHTML={{ __html:content }} /></div>;
  if (fileType === "excel")  return <ExcelViewer file={activeFile} />;
  if (fileType === "txt")    return <div style={{ width:"100%",height:"100%",background:"#f8fafc",overflowY:"auto",padding:20 }}><pre style={{ background:"#fff",border:"1px solid #e2e8f0",borderRadius:10,padding:"20px 24px",whiteSpace:"pre-wrap",wordBreak:"break-word",fontFamily:"monospace",fontSize:13,color:"#334155",lineHeight:1.75,boxShadow:"0 1px 6px rgba(0,0,0,.04)" }}>{content}</pre></div>;
  if (fileType === "unsupported") return <UnsupportedViewer file={activeFile} objectUrl={content} />;
  return null;
}