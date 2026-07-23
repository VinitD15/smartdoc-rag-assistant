"use client";

import React, { useState, useEffect, useRef } from 'react';
import {
  Mic, Loader2, XCircle, RefreshCw, Volume2,
  Download, PlayCircle, Copy, Check, Search, AlertCircle,
} from 'lucide-react';

const API_BASE_URL = "http://localhost:8000";

const TOPIC_SUGGESTIONS = [
  "Introduction", "Methodology", "Results", "Conclusion",
  "Key Findings", "Limitations", "Background", "Summary",
];

// ── Voice pairs available
const VOICE_PAIRS = [
  {
    value: "american",
    flag:  "🇺🇸",
    label: "American",
    desc:  "Warm US English",
    host1: "Alex (Female)",
    host2: "Sam (Male)",
    engine: "Local AI",
  },
  {
    value: "british",
    flag:  "🇬🇧",
    label: "British",
    desc:  "Crisp UK English",
    host1: "Alex (Female)",
    host2: "Sam (Male)",
    engine: "Local AI",
  },
  {
    value: "indian",
    flag:  "🇮🇳",
    label: "Indian",
    desc:  "Indian English",
    host1: "Neerja (Female)",
    host2: "Prabhat (Male)",
    engine: "Online",
  },
  {
    value: "australian",
    flag:  "🇦🇺",
    label: "Australian",
    desc:  "Aussie English",
    host1: "Natasha (Female)",
    host2: "William (Male)",
    engine: "Online",
  },
];

export default function PodcastGenerator({ documentId, cachedPodcast, onPodcastReady }) {
  const activeDocRef = useRef(documentId);

  const [isGenerating, setIsGenerating] = useState(false);
  const [script,       setScript]       = useState(cachedPodcast?.script || null);
  const [error,        setError]        = useState(cachedPodcast?.error || null);
  const [audioUrl,     setAudioUrl]     = useState(cachedPodcast?.audioUrl || null);
  const [copied,       setCopied]       = useState(false);
  const [topicInput,   setTopicInput]   = useState(cachedPodcast?.topicInput || "");
  const [activeTopic,  setActiveTopic]  = useState(cachedPodcast?.activeTopic || "");
  const [docStatus,    setDocStatus]    = useState(null);
  const [activeDocId,  setActiveDocId]  = useState(documentId);

  const [duration,   setDuration]   = useState(cachedPodcast?.duration || 5);
  const [style,      setStyle]      = useState(cachedPodcast?.style || "conversational");
  const [voicePair,  setVoicePair]  = useState(cachedPodcast?.voicePair || "american");
  const [activeVoicePairLabel, setActiveVoicePairLabel] = useState(cachedPodcast?.activeVoicePairLabel || "🇺🇸 American");

  const updateCache = (data) => {
    if (onPodcastReady) {
      onPodcastReady({
        script: data.script,
        audioUrl: data.audioUrl,
        error: data.error,
        topicInput: data.topicInput,
        activeTopic: data.activeTopic,
        duration: data.duration,
        style: data.style,
        voicePair: data.voicePair,
        activeVoicePairLabel: data.activeVoicePairLabel,
      });
    }
  };

  useEffect(() => {
    if (documentId && documentId !== activeDocRef.current) {
      activeDocRef.current = documentId;
      setActiveDocId(documentId);
      setScript(null);
      setAudioUrl(null);
      setError(null);
      setActiveTopic("");
      setTopicInput("");
      setDocStatus(null);
    }
  }, [documentId]);

  useEffect(() => {
    if (!documentId) return;
    const checkStatus = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/documents/${documentId}/status`);
        if (res.ok) {
          const data = await res.json();
          setDocStatus(data.status);
        }
      } catch { /* ignore */ }
    };
    checkStatus();
    const interval = setInterval(async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/documents/${documentId}/status`);
        if (res.ok) {
          const data = await res.json();
          setDocStatus(data.status);
          if (data.status === 'completed' || data.status === 'failed') clearInterval(interval);
        }
      } catch { clearInterval(interval); }
    }, 3000);
    return () => clearInterval(interval);
  }, [documentId]);

  const handleGenerate = async (topicOverride) => {
    const currentDocId = activeDocRef.current;
    if (!currentDocId) { alert("Please upload a document first"); return; }
    if (docStatus === 'processing') { alert("Document is still being processed. Please wait."); return; }

    const topic = (topicOverride !== undefined ? topicOverride : topicInput).trim();
    const selectedPair = VOICE_PAIRS.find(p => p.value === voicePair);
    const voicePairLabel = selectedPair ? `${selectedPair.flag} ${selectedPair.label}` : voicePair;

    setIsGenerating(true);
    setError(null);
    setScript(null);
    setAudioUrl(null);
    setActiveTopic(topic);
    setActiveVoicePairLabel(voicePairLabel);
    updateCache({
      script: null,
      audioUrl: null,
      error: null,
      topicInput,
      activeTopic: topic,
      duration,
      style,
      voicePair,
      activeVoicePairLabel: voicePairLabel,
    });

    try {
      const response = await fetch(`${API_BASE_URL}/generate_podcast`, {
        method:  "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          document_id:      currentDocId,
          duration_minutes: duration,
          style,
          voice_type:       "default",
          voice_pair:       voicePair,      // ← send voice pair to backend
          topic:            topic || null,
        }),
      });

      if (response.status === 202) {
        setError("Document is still being processed. Please wait a moment and try again.");
        updateCache({
          script,
          audioUrl,
          error: "Document is still being processed. Please wait a moment and try again.",
          topicInput,
          activeTopic: topic,
          duration,
          style,
          voicePair,
          activeVoicePairLabel: voicePairLabel,
        });
        return;
      }
      if (!response.ok) {
        const txt = await response.text();
        let msg;
        try { msg = JSON.parse(txt).detail || `Server error: ${response.status}`; }
        catch { msg = `Server error: ${response.status} — ${txt.slice(0, 200)}`; }
        throw new Error(msg);
      }

      const data = await response.json();
      if (data.success && data.script) {
        setScript(data.script);
        setActiveDocId(currentDocId);
        let audioUrlValue = null;
        if (data.audio_url) {
          audioUrlValue = data.audio_url.startsWith('http')
            ? data.audio_url
            : `${API_BASE_URL}${data.audio_url}`;
          setAudioUrl(audioUrlValue);
        }
        updateCache({
          script: data.script,
          audioUrl: audioUrlValue,
          error: null,
          topicInput,
          activeTopic: topic,
          duration,
          style,
          voicePair,
          activeVoicePairLabel: voicePairLabel,
        });
      } else {
        throw new Error(data.message || data.error || "No script generated");
      }
    } catch (err) {
      const errorMsg = err.message || "Failed to generate podcast";
      setError(errorMsg);
      updateCache({
        script,
        audioUrl,
        error: errorMsg,
        topicInput,
        activeTopic: topic,
        duration,
        style,
        voicePair,
        activeVoicePairLabel: voicePairLabel,
      });
    } finally {
      setIsGenerating(false);
    }
  };

  const handleReset = () => {
    setScript(null); setAudioUrl(null); setError(null);
    setActiveTopic(""); setTopicInput("");
    updateCache({
      script: null,
      audioUrl: null,
      error: null,
      topicInput: "",
      activeTopic: "",
      duration,
      style,
      voicePair,
      activeVoicePairLabel,
    });
  };

  const copyScript = () => {
    if (!script?.segments) return;
    const text = script.segments
      .map(seg => `${seg.speaker === 'host1' ? 'Alex' : 'Sam'}: ${seg.text}`)
      .join('\n\n');
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const downloadScript = () => {
    if (!script?.segments) return;
    const text = [
      `PODCAST: ${script.title || 'Deep Dive'}`,
      activeTopic ? `TOPIC: ${activeTopic}` : '',
      `VOICES: ${activeVoicePairLabel}`,
      `SEGMENTS: ${script.segments.length}  |  WORDS: ${script.word_count || 0}`,
      '─'.repeat(60), '',
      ...script.segments.map(seg =>
        `${seg.speaker === 'host1' ? 'HOST 1 (Alex)' : 'HOST 2 (Sam)'}: ${seg.text}`
      ),
    ].filter(Boolean).join('\n\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
    a.download = `${(script.title || 'podcast').replace(/\s+/g, '_')}_script.txt`;
    a.click();
  };

  const isDocProcessing = docStatus === 'processing';
  const isDocFailed     = docStatus === 'failed';
  const canGenerate     = !!activeDocRef.current && !isDocProcessing && !isDocFailed;

  return (
    <>
      <style>{`
        @keyframes spin    { to { transform: rotate(360deg); } }
        @keyframes bounce  { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-6px); } }
        @keyframes shimmer { 0%,100% { opacity: 0.4; } 50% { opacity: 1; } }
        @keyframes pulse-border { 0%,100% { border-color: #fbbf24; } 50% { border-color: #f59e0b; } }

        .pod-root  { height: 100%; min-height: 0; display: flex; flex-direction: column; font-family: 'Inter', system-ui, sans-serif; overflow: hidden; }
        .pod-inner { flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 0; overflow: hidden; }

        .pod-bar { display: flex; align-items: flex-start; justify-content: space-between; padding: 0 0 14px; flex-shrink: 0; border-bottom: 1px solid #f0f0f0; gap: 12px; }
        .pod-bar-left { flex: 1; min-width: 0; }
        .pod-bar-left h2 { font-family: Georgia, serif; font-size: 20px; font-weight: 400; color: #0f172a; margin: 0 0 8px; }
        .pod-topic-row { display: flex; align-items: center; gap: 8px; max-width: 500px; }
        .pod-topic-wrap { flex: 1; position: relative; display: flex; align-items: center; }
        .pod-topic-icon { position: absolute; left: 10px; color: #94a3b8; pointer-events: none; display: flex; align-items: center; }
        .pod-topic-input { width: 100%; padding: 7px 12px 7px 32px; border: 1px solid #e2e8f0; border-radius: 7px; font-size: 13px; font-family: inherit; color: #1e293b; background: #fff; outline: none; transition: border-color 0.15s; box-sizing: border-box; }
        .pod-topic-input:focus { border-color: #94a3b8; }
        .pod-topic-input::placeholder { color: #94a3b8; }
        .pod-topic-input:disabled { opacity: 0.5; }
        .pod-bar-right { display: flex; align-items: center; gap: 8px; flex-shrink: 0; padding-top: 2px; }

        .pod-btn { display: flex; align-items: center; gap: 6px; padding: 7px 14px; border-radius: 7px; font-size: 13px; font-weight: 500; cursor: pointer; border: 1px solid transparent; transition: all 0.15s; white-space: nowrap; }
        .pod-btn-primary { background: #1e293b; color: #fff; border-color: #1e293b; }
        .pod-btn-primary:hover:not(:disabled) { background: #334155; border-color: #334155; }
        .pod-btn-primary:disabled { opacity: 0.5; cursor: not-allowed; }
        .pod-btn-ghost { background: #fff; color: #475569; border-color: #e2e8f0; }
        .pod-btn-ghost:hover { background: #f8fafc; border-color: #cbd5e1; color: #0f172a; }
        .pod-btn-success { background: #f0fdf4; color: #16a34a; border-color: #bbf7d0; }

        .pod-body { flex: 1; min-height: 0; background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; margin-top: 14px; }
        .pod-scroll { flex: 1; overflow-y: auto; min-height: 0; scrollbar-width: thin; scrollbar-color: #e2e8f0 transparent; }
        .pod-scroll::-webkit-scrollbar { width: 4px; }
        .pod-scroll::-webkit-scrollbar-thumb { background: #e2e8f0; border-radius: 4px; }

        .pod-status-banner { padding: 10px 16px; font-size: 12.5px; display: flex; align-items: center; gap: 8px; border-bottom: 1px solid transparent; }
        .pod-status-processing { background: #fffbeb; border-color: #fef3c7; color: #92400e; animation: pulse-border 2s infinite; }
        .pod-status-failed { background: #fff5f5; border-color: #fecaca; color: #991b1b; }
        .pod-status-ready { background: #f0fdf4; border-color: #bbf7d0; color: #166534; }

        .pod-setup { padding: 20px; display: flex; flex-direction: column; gap: 20px; }
        .pod-section-label { display: block; font-size: 11.5px; font-weight: 600; color: #64748b; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 8px; }
        .pod-grid-2 { display: grid; grid-template-columns: repeat(2,1fr); gap: 8px; }
        .pod-grid-3 { display: grid; grid-template-columns: repeat(3,1fr); gap: 8px; }
        .pod-grid-4 { display: grid; grid-template-columns: repeat(4,1fr); gap: 8px; }
        .pod-option { padding: 12px; border-radius: 8px; border: 1px solid #e2e8f0; background: #fff; cursor: pointer; text-align: left; transition: all 0.15s; }
        .pod-option:hover { border-color: #cbd5e1; background: #f8fafc; }
        .pod-option.selected { border-color: #1e293b; background: #f8fafc; box-shadow: 0 0 0 2px rgba(30,41,59,0.08); }
        .pod-option-flag { font-size: 20px; margin-bottom: 4px; }
        .pod-option-label { font-size: 13px; font-weight: 600; color: #0f172a; }
        .pod-option-desc  { font-size: 11px; color: #94a3b8; margin-top: 2px; }
        .pod-option-engine { display: inline-block; font-size: 10px; padding: 1px 5px; border-radius: 3px; margin-top: 3px; background: #f1f5f9; color: #64748b; }
        .pod-option-engine.online { background: #fef9c3; color: #854d0e; }
        .pod-voice-hosts { display: flex; gap: 4px; margin-top: 4px; flex-wrap: wrap; }
        .pod-voice-host-tag { font-size: 10px; color: #64748b; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 3px; padding: 1px 4px; }

        .pod-host-card { padding: 12px; border-radius: 8px; border: 1px solid #e2e8f0; background: #fafafa; }
        .pod-host-name { font-size: 13px; font-weight: 600; color: #0f172a; }
        .pod-host-role { font-size: 11px; color: #94a3b8; margin-top: 2px; }
        .pod-avatar { width: 26px; height: 26px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700; color: #fff; flex-shrink: 0; }
        .pod-avatar-1 { background: #1e293b; }
        .pod-avatar-2 { background: #64748b; }
        .pod-slider { width: 100%; height: 4px; border-radius: 4px; appearance: none; background: #e2e8f0; cursor: pointer; outline: none; accent-color: #1e293b; }
        .pod-slider-labels { display: flex; justify-content: space-between; font-size: 11px; color: #94a3b8; margin-top: 6px; }
        .pod-generate-btn { width: 100%; padding: 12px; border-radius: 9px; font-size: 14px; font-weight: 600; cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 8px; border: none; background: #1e293b; color: #fff; transition: background 0.15s; }
        .pod-generate-btn:hover:not(:disabled) { background: #334155; }
        .pod-generate-btn:disabled { opacity: 0.5; cursor: not-allowed; }
        .pod-nodoc { text-align: center; font-size: 12.5px; color: #ef4444; font-weight: 500; }
        .pod-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
        .pod-chip { padding: 4px 10px; border-radius: 20px; background: #f8fafc; border: 1px solid #e2e8f0; font-size: 12px; color: #475569; cursor: pointer; transition: all 0.12s; }
        .pod-chip:hover { background: #f1f5f9; border-color: #cbd5e1; color: #0f172a; }

        .pod-loading { padding: 48px 20px; text-align: center; display: flex; flex-direction: column; align-items: center; gap: 16px; }
        .pod-loading h3 { font-size: 17px; font-weight: 600; color: #0f172a; margin: 0; }
        .pod-loading p  { font-size: 13px; color: #64748b; margin: 0; }
        .pod-dots { display: flex; align-items: center; justify-content: center; gap: 6px; }
        .pod-dot  { width: 7px; height: 7px; border-radius: 50%; background: #334155; }
        .pod-skeleton { height: 11px; border-radius: 6px; background: #f1f5f9; margin-bottom: 8px; animation: shimmer 1.5s ease-in-out infinite; }

        .pod-result-header { display: flex; align-items: flex-start; justify-content: space-between; padding: 16px 20px; border-bottom: 1px solid #f1f5f9; background: #fafafa; }
        .pod-result-title  { font-size: 14px; font-weight: 600; color: #0f172a; margin: 0 0 2px; }
        .pod-result-sub    { font-size: 12px; color: #94a3b8; }
        .pod-badge-row { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px; }
        .pod-badge { display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border-radius: 20px; background: #f1f5f9; border: 1px solid #e2e8f0; font-size: 11.5px; color: #475569; font-weight: 500; }
        .pod-badge.topic-badge { background: #eff6ff; border-color: #bfdbfe; color: #1e40af; }

        .pod-audio-wrap  { padding: 14px 20px; border-bottom: 1px solid #f1f5f9; background: #fafafa; }
        .pod-audio-label { display: flex; align-items: center; gap: 6px; font-size: 11.5px; font-weight: 600; color: #64748b; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 10px; }
        audio { width: 100%; height: 36px; }
        .pod-audio-note { padding: 10px 20px; background: #fffbeb; border-bottom: 1px solid #fef3c7; font-size: 12px; color: #92400e; }

        .pod-segments { padding: 16px 20px; display: flex; flex-direction: column; gap: 10px; }
        .pod-segment  { padding: 14px 16px; border-radius: 8px; border-left: 3px solid; }
        .pod-segment-host1 { background: #f8fafc; border-color: #334155; }
        .pod-segment-host2 { background: #f8fafc; border-color: #94a3b8; }
        .pod-seg-top  { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
        .pod-seg-spkr { display: flex; align-items: center; gap: 8px; }
        .pod-seg-name { font-size: 12px; font-weight: 600; color: #0f172a; }
        .pod-seg-idx  { font-size: 11px; color: #cbd5e1; }
        .pod-seg-text { font-size: 13.5px; color: #334155; line-height: 1.65; margin: 0; }

        .pod-footer { display: flex; gap: 10px; padding: 12px 20px; border-top: 1px solid #f1f5f9; background: #fafafa; flex-shrink: 0; }
        .pod-footer-stat  { font-size: 11.5px; color: #94a3b8; }
        .pod-footer-right { font-size: 11px; color: #cbd5e1; letter-spacing: 0.02em; }
        .pod-footer-row   { display: flex; align-items: center; justify-content: space-between; width: 100%; }
        .pod-footer-btns  { display: flex; gap: 8px; }
        .pod-footer-btn { display: flex; align-items: center; gap: 6px; padding: 6px 14px; border-radius: 7px; font-size: 13px; font-weight: 500; cursor: pointer; border: 1px solid #e2e8f0; background: #fff; color: #475569; transition: all 0.15s; }
        .pod-footer-btn:hover { background: #f8fafc; border-color: #cbd5e1; }
        .pod-footer-btn-primary { background: #1e293b; color: #fff; border-color: #1e293b; }
        .pod-footer-btn-primary:hover { background: #334155; }

        .pod-error { background: #fff5f5; border: 1px solid #fecaca; border-radius: 10px; padding: 20px; display: flex; gap: 14px; margin: 14px; }
        .pod-error-icon { flex-shrink: 0; width: 36px; height: 36px; background: #fee2e2; border-radius: 8px; display: flex; align-items: center; justify-content: center; }
        .pod-error h3 { font-size: 14px; font-weight: 600; color: #991b1b; margin: 0 0 6px; }
        .pod-error p  { font-size: 13px; color: #ef4444; margin: 0 0 14px; }
        .pod-error-btn { display: flex; align-items: center; gap: 6px; padding: 7px 14px; border-radius: 7px; font-size: 13px; font-weight: 500; cursor: pointer; border: none; background: #1e293b; color: #fff; }

        .pod-online-note { margin-top: 6px; padding: 8px 12px; background: #fef9c3; border: 1px solid #fde68a; border-radius: 6px; font-size: 11.5px; color: #92400e; }
      `}</style>

      <div className="pod-root">
        <div className="pod-inner">

          {/* ── Top Bar ── */}
          <div className="pod-bar">
            <div className="pod-bar-left">
              <h2>Podcast Generator</h2>
              <div className="pod-topic-row">
                <div className="pod-topic-wrap">
                  <span className="pod-topic-icon"><Search size={13} /></span>
                  <input
                    className="pod-topic-input"
                    placeholder="Topic focus, e.g. 'Coorg', 'Results', 'Chapter 3'…"
                    value={topicInput}
                    onChange={e => setTopicInput(e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter' && canGenerate) { e.preventDefault(); handleGenerate(); } }}
                    disabled={isGenerating || !canGenerate}
                  />
                </div>
              </div>
            </div>

            <div className="pod-bar-right">
              {script && !isGenerating && (
                <>
                  <button className={`pod-btn ${copied ? 'pod-btn-success' : 'pod-btn-ghost'}`} onClick={copyScript}>
                    {copied ? <><Check size={13} />Copied</> : <><Copy size={13} />Copy</>}
                  </button>
                  <button className="pod-btn pod-btn-ghost" onClick={downloadScript}>
                    <Download size={13} />Download
                  </button>
                </>
              )}
              <button
                className="pod-btn pod-btn-primary"
                onClick={() => handleGenerate()}
                disabled={isGenerating || !canGenerate}
              >
                {isGenerating
                  ? <><Loader2 size={13} style={{ animation: 'spin 1s linear infinite' }} />Generating…</>
                  : <><Mic size={13} />{script ? 'Regenerate' : 'Generate'}</>}
              </button>
            </div>
          </div>

          {/* ── Body ── */}
          <div className="pod-body">
            <div className="pod-scroll">

              {/* Status banners */}
              {isDocProcessing && (
                <div className="pod-status-banner pod-status-processing">
                  <Loader2 size={13} style={{ animation: 'spin 1s linear infinite' }} />
                  Document is processing… podcast will be available once complete.
                </div>
              )}
              {isDocFailed && (
                <div className="pod-status-banner pod-status-failed">
                  <AlertCircle size={13} />
                  Document processing failed. Please re-upload the file.
                </div>
              )}
              {docStatus === 'completed' && !script && !isGenerating && !error && (
                <div className="pod-status-banner pod-status-ready">
                  <Check size={13} />
                  Document ready — configure your podcast below and click Generate.
                </div>
              )}

              {/* ── Setup ── */}
              {!isGenerating && !script && !error && (
                <div className="pod-setup">

                  {/* ── Voice Pair ── */}
                  <div>
                    <span className="pod-section-label" style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                      <Volume2 size={11} /> Host Voices
                    </span>
                    <div className="pod-grid-4">
                      {VOICE_PAIRS.map(vp => (
                        <button
                          key={vp.value}
                          onClick={() => setVoicePair(vp.value)}
                          className={`pod-option ${voicePair === vp.value ? 'selected' : ''}`}
                        >
                          <div className="pod-option-flag">{vp.flag}</div>
                          <div className="pod-option-label">{vp.label}</div>
                          <div className="pod-option-desc">{vp.desc}</div>
                          <div className="pod-voice-hosts">
                            <span className="pod-voice-host-tag">{vp.host1}</span>
                            <span className="pod-voice-host-tag">{vp.host2}</span>
                          </div>
                          <span className={`pod-option-engine ${vp.engine === 'Online' ? 'online' : ''}`}>
                            {vp.engine}
                          </span>
                        </button>
                      ))}
                    </div>
                    {(voicePair === 'indian' || voicePair === 'australian') && (
                      <div className="pod-online-note">
                        ⚡ {voicePair === 'indian' ? 'Indian' : 'Australian'} voices use Microsoft Edge-TTS (requires internet).
                        Make sure <code>pip install edge-tts</code> is installed in your venv.
                      </div>
                    )}
                  </div>

                  {/* ── Hosts preview ── */}
                  <div>
                    <span className="pod-section-label">Host Roles</span>
                    <div className="pod-grid-2">
                      {[
                        { key: '1', name: 'Alex', role: 'Curious & Inquisitive' },
                        { key: '2', name: 'Sam',  role: 'Knowledgeable & Expert' },
                      ].map(h => (
                        <div key={h.key} className="pod-host-card">
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <div className={`pod-avatar pod-avatar-${h.key}`}>{h.name[0]}</div>
                            <div>
                              <div className="pod-host-name">{h.name}</div>
                              <div className="pod-host-role">{h.role}</div>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* ── Topic chips ── */}
                  <div>
                    <span className="pod-section-label">Quick Topic Focus</span>
                    <div className="pod-chips">
                      {TOPIC_SUGGESTIONS.map(t => (
                        <button
                          key={t} className="pod-chip"
                          onClick={() => { setTopicInput(t); handleGenerate(t); }}
                          disabled={!canGenerate}
                        >
                          {t}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* ── Style ── */}
                  <div>
                    <span className="pod-section-label">Conversation Style</span>
                    <div className="pod-grid-3">
                      {[
                        { value: 'conversational', label: 'Casual Chat',  icon: '💬', desc: 'Relaxed & natural' },
                        { value: 'educational',    label: 'Educational',  icon: '📚', desc: 'Informative deep-dive' },
                        { value: 'interview',      label: 'Interview',    icon: '🎤', desc: 'Q&A format' },
                      ].map(s => (
                        <button key={s.value} onClick={() => setStyle(s.value)}
                          className={`pod-option ${style === s.value ? 'selected' : ''}`}>
                          <div className="pod-option-flag">{s.icon}</div>
                          <div className="pod-option-label">{s.label}</div>
                          <div className="pod-option-desc">{s.desc}</div>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* ── Duration ── */}
                  <div>
                    <span className="pod-section-label">Duration — {duration} minutes</span>
                    <input type="range" min="3" max="15" value={duration}
                      onChange={e => setDuration(parseInt(e.target.value))}
                      className="pod-slider" />
                    <div className="pod-slider-labels">
                      <span>3 min</span><span>Quick</span><span>Detailed</span><span>15 min</span>
                    </div>
                  </div>

                  {/* ── CTA ── */}
                  <button onClick={() => handleGenerate()} disabled={isGenerating || !canGenerate} className="pod-generate-btn">
                    <Mic size={16} />
                    {isDocProcessing ? 'Waiting for document…' : 'Generate Podcast'}
                  </button>
                  {!activeDocRef.current && <p className="pod-nodoc">Please upload a document first</p>}
                  {isDocFailed && <p className="pod-nodoc">Document processing failed — please re-upload</p>}
                </div>
              )}

              {/* ── Loading ── */}
              {isGenerating && (
                <div className="pod-loading">
                  <Loader2 size={44} color="#334155" style={{ animation: 'spin 1s linear infinite' }} />
                  <h3>Creating Your Podcast…</h3>
                  <p>
                    {activeTopic
                      ? `Focusing on "${activeTopic}" with ${activeVoicePairLabel} voices…`
                      : `Analyzing document, writing script, synthesizing ${activeVoicePairLabel} voices…`}
                  </p>
                  <div className="pod-dots">
                    {[0, 120, 240].map(d => (
                      <div key={d} className="pod-dot" style={{ animation: `bounce 1s infinite ${d}ms` }} />
                    ))}
                  </div>
                  <div style={{ width: '100%', maxWidth: 400 }}>
                    {[80, 60, 72, 90, 55, 68].map((w, idx) => (
                      <div key={idx} className="pod-skeleton"
                        style={{ width: `${w}%`, animationDelay: `${idx * 70}ms` }} />
                    ))}
                  </div>
                </div>
              )}

              {/* ── Result ── */}
              {script && !isGenerating && !error && (
                <>
                  <div className="pod-result-header">
                    <div>
                      <p className="pod-result-title">{script.title || 'Podcast Ready'}</p>
                      <p className="pod-result-sub">
                        {script.segments?.length || 0} segments
                        {script.estimated_duration ? ` · ~${Math.ceil(script.estimated_duration / 60)} min` : ''}
                        {script.word_count ? ` · ${script.word_count} words` : ''}
                      </p>
                      <div className="pod-badge-row">
                        <span className="pod-badge">{activeVoicePairLabel}</span>
                        {activeTopic && (
                          <span className="pod-badge topic-badge">
                            <Search size={11} /> {activeTopic}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>

                  {audioUrl ? (
                    <div className="pod-audio-wrap">
                      <div className="pod-audio-label">
                        <PlayCircle size={13} /> Listen Now
                      </div>
                      <audio controls src={audioUrl}>
                        Your browser does not support the audio element.
                      </audio>
                    </div>
                  ) : (
                    <div className="pod-audio-note">
                      Audio synthesis skipped — showing text script only.
                    </div>
                  )}

                  <div className="pod-segments">
                    {(script.segments || []).map((seg, i) => (
                      <div key={i}
                        className={`pod-segment ${seg.speaker === 'host1' ? 'pod-segment-host1' : 'pod-segment-host2'}`}>
                        <div className="pod-seg-top">
                          <div className="pod-seg-spkr">
                            <div className={`pod-avatar ${seg.speaker === 'host1' ? 'pod-avatar-1' : 'pod-avatar-2'}`}>
                              {seg.speaker === 'host1' ? 'A' : 'S'}
                            </div>
                            <span className="pod-seg-name">
                              {seg.speaker === 'host1' ? 'Alex' : 'Sam'}
                            </span>
                          </div>
                          <span className="pod-seg-idx">{i + 1} / {script.segments.length}</span>
                        </div>
                        <p className="pod-seg-text">{seg.text}</p>
                      </div>
                    ))}
                  </div>
                </>
              )}

              {/* ── Error ── */}
              {error && !isGenerating && (
                <div className="pod-error">
                  <div className="pod-error-icon">
                    <XCircle size={18} color="#dc2626" />
                  </div>
                  <div style={{ flex: 1 }}>
                    <h3>Generation Failed</h3>
                    <p>{error}</p>
                    <button className="pod-error-btn" onClick={handleReset}>
                      <RefreshCw size={13} /> Try Again
                    </button>
                  </div>
                </div>
              )}

            </div>

            {/* ── Footer ── */}
            {script && !isGenerating && !error && (
              <div className="pod-footer">
                <div className="pod-footer-row">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                    <span className="pod-footer-stat">{script.word_count || 0} words</span>
                    <span className="pod-footer-right">Powered by Groq + {activeVoicePairLabel}</span>
                  </div>
                  <div className="pod-footer-btns">
                    <button className="pod-footer-btn" onClick={handleReset}>
                      <RefreshCw size={13} /> New Podcast
                    </button>
                    <button
                      className="pod-footer-btn pod-footer-btn-primary"
                      onClick={() => handleGenerate()}
                      disabled={!canGenerate}
                    >
                      <Mic size={13} /> Regenerate
                    </button>
                  </div>
                </div>
              </div>
            )}

          </div>
        </div>
      </div>
    </>
  );
}