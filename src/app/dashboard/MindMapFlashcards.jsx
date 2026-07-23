"use client";

import React, { useState } from "react";
import { ChevronLeft, ChevronRight, RotateCw } from "lucide-react";

const PALETTES = [
  { bg: "#2563eb", border: "#1d4ed8", light: "#eff6ff", text: "#1e40af" },
  { bg: "#7c3aed", border: "#6d28d9", light: "#f5f3ff", text: "#5b21b6" },
  { bg: "#059669", border: "#047857", light: "#ecfdf5", text: "#065f46" },
  { bg: "#d97706", border: "#b45309", light: "#fffbeb", text: "#78350f" },
  { bg: "#dc2626", border: "#b91c1c", light: "#fef2f2", text: "#991b1b" },
  { bg: "#0891b2", border: "#0e7490", light: "#ecfeff", text: "#155e75" },
  { bg: "#65a30d", border: "#4d7c0f", light: "#f7fee7", text: "#365314" },
  { bg: "#9333ea", border: "#7e22ce", light: "#faf5ff", text: "#581c87" },
];

/**
 * Generate flashcards from mindmap branch data.
 * Each branch becomes a flashcard with its name as the question
 * and its children as the answer/details.
 */
function extractFlashcards(branches = []) {
  const flashcards = [];

  branches.forEach((branch, bi) => {
    const branchName = String(branch?.label ?? branch?.name ?? `Branch ${bi + 1}`).trim();
    const children = Array.isArray(branch?.children) ? branch.children : [];

    // Create flashcard for the branch itself
    const details = children
      .map((child) => {
        const childName = String(child?.label ?? child?.name ?? "").trim();
        if (!childName) return null;

        // Check for grandchildren
        const grandchildren = Array.isArray(child?.children) ? child.children : [];
        if (grandchildren.length === 0) {
          return childName;
        }

        // If has grandchildren, format as "child (detail1, detail2)"
        const gcDetails = grandchildren
          .map((gc) => String(gc?.label ?? gc?.name ?? "").trim())
          .filter(Boolean)
          .slice(0, 2)
          .join(", ");

        return gcDetails ? `${childName} (${gcDetails})` : childName;
      })
      .filter(Boolean);

    flashcards.push({
      id: `card-${bi}`,
      question: branchName,
      answer: details.length > 0 ? details.join("\n") : "No details",
      color: PALETTES[bi % PALETTES.length],
      cardIndex: flashcards.length,
    });
  });

  return flashcards;
}

export default function MindMapFlashcards({ data, title }) {
  const branches = data?.branches || [];
  const flashcards = extractFlashcards(branches);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isFlipped, setIsFlipped] = useState(false);

  if (flashcards.length === 0) {
    return (
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          height: 400,
          color: "#94a3b8",
          gap: 12,
        }}
      >
        <svg
          width="48"
          height="48"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
        >
          <path d="M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z" />
          <line x1="8" y1="9" x2="16" y2="9" />
          <line x1="8" y1="13" x2="16" y2="13" />
        </svg>
        <p style={{ fontSize: 14, margin: 0 }}>No flashcards available</p>
      </div>
    );
  }

  const current = flashcards[currentIndex];
  const pal = current.color;

  const handlePrev = () => {
    setCurrentIndex((i) => (i > 0 ? i - 1 : flashcards.length - 1));
    setIsFlipped(false);
  };

  const handleNext = () => {
    setCurrentIndex((i) => (i < flashcards.length - 1 ? i + 1 : 0));
    setIsFlipped(false);
  };

  const handleFlip = () => {
    setIsFlipped(!isFlipped);
  };

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 24,
        padding: "20px",
        fontFamily: "inherit",
      }}
    >
      {/* Progress indicator */}
      <div
        style={{
          fontSize: 12,
          color: "#94a3b8",
          textAlign: "center",
        }}
      >
        <p style={{ margin: 0, fontWeight: 600 }}>
          Card {currentIndex + 1} of {flashcards.length}
        </p>
      </div>

      {/* Flashcard */}
      <div
        onClick={handleFlip}
        style={{
          width: "100%",
          maxWidth: 500,
          aspectRatio: "4 / 3",
          background: isFlipped ? pal.light : pal.bg,
          border: `2px solid ${pal.border}`,
          borderRadius: 12,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          padding: 24,
          cursor: "pointer",
          transition: "all 0.4s cubic-bezier(0.4, 0, 0.2, 1)",
          boxShadow: `0 8px 24px ${pal.bg}33`,
          position: "relative",
          overflow: "hidden",
        }}
      >
        {/* Decorative background */}
        <div
          style={{
            position: "absolute",
            top: "-50%",
            right: "-50%",
            width: "200%",
            height: "200%",
            background: isFlipped
              ? `radial-gradient(circle, ${pal.border}22 0%, transparent 70%)`
              : `radial-gradient(circle, ${pal.border}11 0%, transparent 70%)`,
            pointerEvents: "none",
          }}
        />

        {/* Content */}
        <div
          style={{
            position: "relative",
            zIndex: 1,
            textAlign: "center",
            maxHeight: "100%",
            overflow: "hidden",
          }}
        >
          <p
            style={{
              margin: "0 0 8px",
              fontSize: 12,
              fontWeight: 500,
              color: isFlipped ? pal.text : "rgba(255,255,255,0.7)",
              textTransform: "uppercase",
              letterSpacing: "0.05em",
            }}
          >
            {isFlipped ? "Answer" : "Question"}
          </p>
          <div
            style={{
              fontSize: isFlipped ? 13 : 20,
              fontWeight: isFlipped ? 500 : 700,
              color: isFlipped ? pal.text : "#fff",
              lineHeight: "1.5",
              maxHeight: 200,
              overflowY: "auto",
              whiteSpace: "pre-wrap",
              wordWrap: "break-word",
            }}
          >
            {isFlipped ? current.answer : current.question}
          </div>
        </div>

        {/* Flip hint */}
        <div
          style={{
            position: "absolute",
            bottom: 12,
            right: 12,
            fontSize: 10,
            color: isFlipped
              ? pal.text
              : "rgba(255,255,255,0.6)",
            opacity: 0.7,
          }}
        >
          Click to flip
        </div>
      </div>

      {/* Navigation buttons */}
      <div
        style={{
          display: "flex",
          gap: 12,
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <button
          onClick={handlePrev}
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            width: 40,
            height: 40,
            borderRadius: 8,
            border: "1px solid #e2e8f0",
            background: "#f8fafc",
            cursor: "pointer",
            transition: "all 0.15s",
            color: "#64748b",
          }}
          onMouseEnter={(e) => {
            e.target.style.background = "#f1f5f9";
            e.target.style.color = "#0f172a";
          }}
          onMouseLeave={(e) => {
            e.target.style.background = "#f8fafc";
            e.target.style.color = "#64748b";
          }}
          title="Previous card"
        >
          <ChevronLeft size={18} />
        </button>

        {/* Reset button */}
        <button
          onClick={() => {
            setCurrentIndex(0);
            setIsFlipped(false);
          }}
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            width: 40,
            height: 40,
            borderRadius: 8,
            border: "1px solid #e2e8f0",
            background: "#f8fafc",
            cursor: "pointer",
            transition: "all 0.15s",
            color: "#64748b",
          }}
          onMouseEnter={(e) => {
            e.target.style.background = "#f1f5f9";
            e.target.style.color = "#0f172a";
          }}
          onMouseLeave={(e) => {
            e.target.style.background = "#f8fafc";
            e.target.style.color = "#64748b";
          }}
          title="Reset to first card"
        >
          <RotateCw size={18} />
        </button>

        <button
          onClick={handleNext}
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            width: 40,
            height: 40,
            borderRadius: 8,
            border: "1px solid #e2e8f0",
            background: "#f8fafc",
            cursor: "pointer",
            transition: "all 0.15s",
            color: "#64748b",
          }}
          onMouseEnter={(e) => {
            e.target.style.background = "#f1f5f9";
            e.target.style.color = "#0f172a";
          }}
          onMouseLeave={(e) => {
            e.target.style.background = "#f8fafc";
            e.target.style.color = "#64748b";
          }}
          title="Next card"
        >
          <ChevronRight size={18} />
        </button>
      </div>

      {/* Keyboard shortcuts hint */}
      <p
        style={{
          fontSize: 11,
          color: "#cbd5e1",
          margin: 0,
          textAlign: "center",
        }}
      >
        Click card to flip · ← → to navigate
      </p>
    </div>
  );
}
