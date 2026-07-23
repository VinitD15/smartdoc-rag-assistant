"use client";
import React, { useState, useRef, useEffect } from "react";
import { useRouter } from "next/navigation";
import {
  Upload,
  FileText,
  MessageSquare,
  ImageIcon,
  Video,
  Presentation,
  Search,
  Zap,
  BookOpen,
  Coffee,
  ArrowRight,
  Loader2,
  CheckCircle2,
} from "lucide-react";

export default function Home() {
  return (
    <div className="min-h-screen bg-[#F3F4F6] text-[#1F2933] antialiased selection:bg-[#DDE7EE]">
      <Navbar />
      <main className="relative z-10 max-w-6xl mx-auto px-6 pt-28 pb-16 space-y-16">
        <Hero />
        <ToolsGrid />
        <HowItWorks />
        <Features />
      </main>
      <Footer />
    </div>
  );
}

function Navbar() {
  return (
    <nav className="fixed top-0 w-full z-50 bg-[#F3F4F6]/90 backdrop-blur border-b border-black/10">
      <div className="max-w-6xl mx-auto px-6 h-16 flex justify-between items-center">
        <div className="flex items-center gap-3 font-semibold tracking-tight">
          <div className="w-9 h-9 rounded-md bg-[#334155] text-white flex items-center justify-center font-serif font-bold text-lg">
            S
          </div>
          <span className="text-lg font-serif">Smart Document</span>
        </div>
        <div className="text-sm font-medium text-slate-500"></div>
      </div>
    </nav>
  );
}

function Hero() {
  const [file, setFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");
  const inputRef = useRef(null);
  const router = useRouter();

  const handleAnalyze = async () => {
    if (!file) return;
    setIsUploading(true);
    setUploadStatus("Uploading to AI Engine...");
    const formData = new FormData();
    formData.append("file", file);
    try {
      const response = await fetch("http://127.0.0.1:8000/upload", {
        method: "POST",
        body: formData,
      });
      if (!response.ok) throw new Error("Backend connection failed");
      const data = await response.json();
      if (!data.success || !data.document_id) throw new Error("Upload failed - no document ID received");
      setUploadStatus(`Success! Processing ${data.filename}...`);
      localStorage.setItem("documentId", data.document_id);
      localStorage.setItem("fileName", data.filename);
      localStorage.setItem("fileType", data.file_type);
      const fileUrl = URL.createObjectURL(file);
      localStorage.setItem("fileUrl", fileUrl);
      console.log("✓ Session saved:", { documentId: data.document_id, fileName: data.filename, fileType: data.file_type });
      
      // Wait for processing to complete
      const processingComplete = await waitForProcessing(data.document_id);
      if (processingComplete) {
        setUploadStatus("✓ All done! Taking you to your document...");
        setTimeout(() => { router.push("/dashboard"); }, 800);
      }
    } catch (error) {
      console.error("Upload Error:", error);
      setUploadStatus(`Error: ${error.message}`);
      setIsUploading(false);
    }
  };

  const waitForProcessing = async (docId) => {
    let attempts = 0;
    const maxAttempts = 60;
    while (attempts < maxAttempts) {
      try {
        const statusRes = await fetch(`http://127.0.0.1:8000/documents/${docId}/status`);
        if (!statusRes.ok) {
          throw new Error(`Status check failed: ${statusRes.status}`);
        }
        const statusData = await statusRes.json();
        if (statusData.status === "completed") { 
          setUploadStatus("✓ Processing complete! Redirecting..."); 
          return true;
        }
        else if (statusData.status === "failed") {
          throw new Error(statusData.error || "Processing failed");
        }
        setUploadStatus(`Processing... (${attempts}s)`);
        await new Promise(resolve => setTimeout(resolve, 1000));
        attempts++;
      } catch (error) {
        console.warn("Status check failed:", error);
        attempts++;
        if (attempts >= maxAttempts) {
          throw new Error("Document processing timed out after 60 seconds");
        }
        await new Promise(resolve => setTimeout(resolve, 1000));
      }
    }
    throw new Error("Document processing timed out");
  };

  return (
    <section className="grid md:grid-cols-2 gap-12 items-start">
      {/* Full screen loading overlay during upload/processing */}
      {isUploading && (
        <div className="fixed inset-0 bg-black/40 z-50 flex flex-col items-center justify-center backdrop-blur-sm">
          <div className="bg-white rounded-2xl p-8 max-w-md w-full mx-4 shadow-2xl">
            <div className="flex items-center justify-center mb-6">
              {uploadStatus.includes("Error") ? (
                <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center">
                  <div className="text-3xl">❌</div>
                </div>
              ) : uploadStatus.includes("✓") ? (
                <div className="w-16 h-16 bg-green-100 rounded-full flex items-center justify-center">
                  <CheckCircle2 size={40} className="text-green-600" />
                </div>
              ) : (
                <div className="w-16 h-16 bg-blue-100 rounded-full flex items-center justify-center">
                  <Loader2 size={40} className="text-blue-600 animate-spin" />
                </div>
              )}
            </div>
            <p className="text-center font-semibold text-lg mb-2">{uploadStatus.includes("✓") || uploadStatus.includes("Error") ? "Status" : "Processing"}</p>
            <p className="text-center text-gray-600">{uploadStatus}</p>
            {uploadStatus && uploadStatus.includes("Processing...") && (
              <div className="mt-4 flex gap-1 justify-center">
                <div className="w-2 h-2 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: "0s" }} />
                <div className="w-2 h-2 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: "0.2s" }} />
                <div className="w-2 h-2 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: "0.4s" }} />
              </div>
            )}
          </div>
        </div>
      )}
      
      <div className="space-y-8 mt-8">
        <h1 className="text-4xl md:text-5xl font-serif leading-tight">
          Don't just read.
          <br />
          <span className="italic text-[#475569]">Make sense of it.</span>
        </h1>
        <p className="text-lg text-gray-600 leading-relaxed">
          Upload any PDF, DOCX, PPTX, Excel and instantly generate summaries,
          presentations, or visualizations.
        </p>
        <div className="flex gap-4 pt-4">
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <CheckCircle2 size={16} className="text-green-600"/> AI Vision
          </div>
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <CheckCircle2 size={16} className="text-green-600"/> Secure
          </div>
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <CheckCircle2 size={16} className="text-green-600"/> Local Processing
          </div>
        </div>
      </div>

      <div className="relative w-full max-w-md mx-auto">
        <div className={`relative bg-white border rounded-2xl p-8 min-h-[320px] flex flex-col items-center justify-center text-center shadow-sm transition-all ${file ? "border-indigo-300 ring-2 ring-indigo-100" : "border-black/10"}`}>
          <input
            type="file"
            ref={inputRef}
            accept=".pdf,.docx,.txt,.pptx,.xlsx,.csv,.jpg,.jpeg,.png,.gif,.mp4,.avi,.mov"
            className="hidden"
            onChange={(e) => { if (e.target.files && e.target.files[0]) { setFile(e.target.files[0]); setUploadStatus(""); } }}
          />
          {!file ? (
            <>
              <button
                onClick={() => inputRef.current?.click()}
                className="w-24 h-24 rounded-full bg-gray-50 border border-dashed border-gray-300 flex items-center justify-center mb-6 hover:bg-gray-100 transition-all"
              >
                <Upload size={36} className="text-gray-400" />
              </button>
              <h3 className="text-lg font-medium text-gray-700 mb-2">Upload your document</h3>
              <p className="text-sm text-gray-500 font-mono">PDF, DOCX, PPTX, and Excel</p>
            </>
          ) : (
            <>
              <div className="w-16 h-16 bg-blue-50 text-blue-600 rounded-2xl flex items-center justify-center mb-4">
                <FileText size={30} />
              </div>
              <h3 className="font-semibold truncate px-4 max-w-full text-slate-800">{file.name}</h3>
              <p className="text-xs text-slate-400 mt-1 uppercase">{file.name.split('.').pop()} File</p>
              {uploadStatus && (
                <p className={`text-sm mt-4 font-medium ${uploadStatus.includes("Error") ? "text-red-500" : uploadStatus.includes("✓") ? "text-green-600" : "text-blue-600 animate-pulse"}`}>
                  {uploadStatus}
                </p>
              )}
              <button
                onClick={handleAnalyze}
                disabled={isUploading}
                className={`mt-6 w-full py-3 rounded-xl font-medium flex items-center justify-center gap-2 transition-all ${isUploading ? "bg-gray-100 text-gray-400 cursor-not-allowed" : "bg-[#1e1b2e] text-white hover:bg-[#2d2a3d] shadow-md hover:shadow-lg"}`}
              >
                {isUploading ? (<><Loader2 size={18} className="animate-spin" /> Processing...</>) : (<>Analyze Document <ArrowRight size={18} /></>)}
              </button>
              {!isUploading && (
                <button onClick={() => { setFile(null); setUploadStatus(""); }} className="mt-3 text-sm text-gray-400 hover:text-red-500">
                  Remove file
                </button>
              )}
            </>
          )}
        </div>
      </div>
    </section>
  );
}

function ToolsGrid() {
  const tools = [
    { title: "Quick Summaries", icon: <FileText size={28} />, color: "bg-blue-50 text-blue-600", desc: "Intelligent document analysis" },
    { title: "Ask Anything", icon: <MessageSquare size={28} />, color: "bg-green-50 text-green-600", desc: "AI-powered Q&A" },
    { title: "Images", icon: <ImageIcon size={28} />, color: "bg-purple-50 text-purple-600", desc: "Vision AI analysis" },
    { title: "Presentations", icon: <Presentation size={28} />, color: "bg-orange-50 text-orange-600", desc: "Auto-generate slides" },
    { title: "Analytics", icon: <Video size={28} />, color: "bg-pink-50 text-pink-600", desc: "Charts & visualizations" },
  ];

  return (
    <section className="py-6">
      <h2 className="text-2xl font-semibold text-center mb-8 font-serif">What You Can Generate</h2>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-6">
        {tools.map((item, idx) => (
          <div key={idx} className="p-6 rounded-3xl bg-white border border-slate-100 text-center hover:-translate-y-1 hover:shadow-md transition-all duration-300 cursor-default group">
            <div className={`w-14 h-14 ${item.color} rounded-2xl flex items-center justify-center mx-auto mb-4 group-hover:scale-110 transition-transform`}>
              {item.icon}
            </div>
            <h4 className="font-bold text-sm mb-1">{item.title}</h4>
            <p className="text-xs text-gray-500">{item.desc}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

function HowItWorks() {
  return (
    <section className="space-y-10">
      <h2 className="text-3xl font-serif">How It Works</h2>
      <div className="grid md:grid-cols-3 gap-8">
        <Step num="01" title="Upload" desc="Any document type supported" />
        <Step num="02" title="AI Analysis" desc="Vision AI + text understanding" />
        <Step num="03" title="Generate" desc="Summaries, slides, analytics" />
      </div>
    </section>
  );
}

function Features() {
  return (
    <section className="space-y-10">
      <h2 className="text-3xl font-serif">Powerful Features</h2>
      <div className="grid md:grid-cols-2 gap-6">
        <Feature icon={<Search />} title="Smart Search" desc="RAG-powered answers" bg="bg-[#EFF6FF]" />
        <Feature icon={<Zap />} title="Fast Processing" desc="Optimized for speed" bg="bg-[#F3E8FF]" />
        <Feature icon={<BookOpen />} title="Multi-Format" desc="4 file types supported" bg="bg-[#FFF1F2]" />
        <Feature icon={<Coffee />} title="Vision AI" desc="Image understanding" bg="bg-[#ECFCCB]" />
      </div>
    </section>
  );
}

function Footer() {
  const quotes = [
    { text: "The more that you read, the more things you will know.", author: "Dr. Seuss" },
    { text: "Knowledge is power.", author: "Francis Bacon" },
    { text: "An investment in knowledge pays the best interest.", author: "Benjamin Franklin" },
    { text: "The mind is not a vessel to be filled, but a fire to be kindled.", author: "Plutarch" },
    { text: "Reading is to the mind what exercise is to the body.", author: "Joseph Addison" },
    { text: "Data is the new oil.", author: "Clive Humby" },
    { text: "Without data, you're just another person with an opinion.", author: "W. Edwards Deming" },
    { text: "The goal is to turn data into information, and information into insight.", author: "Carly Fiorina" },
    { text: "Intelligence is the ability to adapt to change.", author: "Stephen Hawking" },
    { text: "Not all readers are leaders, but all leaders are readers.", author: "Harry S. Truman" },
  ];

  const [quote, setQuote] = useState(null);

  useEffect(() => {
    setQuote(quotes[Math.floor(Math.random() * quotes.length)]);
  }, []);

  return (
    <footer className="border-t border-black/5 py-10 text-center bg-[#F3F4F6]">
      {quote && (
        <>
          <p className="text-sm text-slate-600 italic mb-1">"{quote.text}"</p>
          <p className="text-xs text-slate-400 font-mono mb-4">— {quote.author}</p>
        </>
      )}
     
    </footer>
  );
}

function Step({ num, title, desc }) {
  return (
    <div className="border-l-4 border-gray-200 pl-6 hover:border-gray-400 transition-colors">
      <span className="font-mono text-xs text-gray-400 mb-1 block">{num}</span>
      <h3 className="font-medium text-lg mb-1">{title}</h3>
      <p className="text-sm text-gray-500">{desc}</p>
    </div>
  );
}

function Feature({ icon, title, desc, bg }) {
  return (
    <div className={`border border-black/5 p-6 rounded-2xl flex items-center gap-4 ${bg} hover:-translate-y-0.5 hover:shadow-sm transition-all duration-300`}>
      <div className="text-slate-700 bg-white p-3 rounded-xl shadow-sm">{icon}</div>
      <div>
        <h3 className="font-medium">{title}</h3>
        <p className="text-sm text-gray-500">{desc}</p>
      </div>
    </div>
  );
}