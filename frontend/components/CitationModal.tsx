"use client";

import React from "react";
import { X, FileText, Bookmark, Sparkles, Copy, Check } from "lucide-react";
import { CitationItem } from "../types";

interface CitationModalProps {
  citation: CitationItem | null;
  onClose: () => void;
}

export default function CitationModal({ citation, onClose }: CitationModalProps) {
  const [copied, setCopied] = React.useState(false);

  if (!citation) return null;

  const handleCopy = () => {
    navigator.clipboard.writeText(citation.text_snippet);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-md animate-in fade-in duration-150">
      <div
        className="relative w-full max-w-2xl bg-dark-900 border border-slate-700/80 rounded-2xl shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-800 bg-dark-850/80">
          <div className="flex items-center space-x-3">
            <div className="p-2 rounded-lg bg-brand-500/10 border border-brand-500/30 text-brand-400">
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-white">Source Verification Snippet</h3>
              <p className="text-xs text-slate-400 truncate max-w-md">
                {citation.document_name} • Page {citation.page || 1} • Chunk #{citation.chunk_index}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="p-6 space-y-4 max-h-[70vh] overflow-y-auto">
          {citation.score !== undefined && (
            <div className="flex items-center justify-between p-3 rounded-xl bg-dark-950 border border-slate-800">
              <div className="flex items-center space-x-2">
                <Sparkles className="w-4 h-4 text-emerald-400" />
                <span className="text-xs font-medium text-slate-300">Retrieval & Rerank Relevance</span>
              </div>
              <span className="text-xs font-bold text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2.5 py-0.5 rounded-full">
                {(citation.score * 100).toFixed(1)}% Match
              </span>
            </div>
          )}

          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Extracted Document Passage
              </span>
              <button
                onClick={handleCopy}
                className="flex items-center space-x-1 text-xs text-brand-400 hover:text-brand-300 transition-colors"
              >
                {copied ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-emerald-400" />
                    <span className="text-emerald-400">Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="w-3.5 h-3.5" />
                    <span>Copy Text</span>
                  </>
                )}
              </button>
            </div>
            <div className="p-4 rounded-xl bg-dark-950/80 border border-slate-800 font-mono text-xs text-slate-300 leading-relaxed whitespace-pre-wrap select-text">
              {citation.text_snippet}
            </div>
          </div>

          {citation.metadata && Object.keys(citation.metadata).length > 0 && (
            <div>
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2 block">
                Metadata Attributes
              </span>
              <div className="p-3 rounded-xl bg-dark-850/50 border border-slate-800/80 text-[11px] text-slate-400 space-y-1 font-mono">
                {Object.entries(citation.metadata).map(([k, v]) => (
                  <div key={k} className="flex justify-between">
                    <span className="text-slate-500">{k}:</span>
                    <span className="text-slate-300 truncate max-w-xs">{JSON.stringify(v)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Modal Footer */}
        <div className="px-6 py-3 border-t border-slate-800 bg-dark-850/50 flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
