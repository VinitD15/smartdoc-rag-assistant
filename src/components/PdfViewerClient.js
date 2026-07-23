"use client";

import React from "react";

export default function PdfViewerClient({ fileUrl }) {
  // Safety check: if no URL, return nothing
  if (!fileUrl) return null;

  return (
    <div className="w-full h-full bg-gray-700 rounded-lg overflow-hidden shadow-lg border border-gray-600">
      <iframe
        src={`${fileUrl}#toolbar=0`}
        className="w-full h-full"
        title="PDF Preview"
        style={{ border: "none" }}
      />
    </div>
  );
}