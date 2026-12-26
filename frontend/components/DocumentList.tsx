"use client";

import React, { useState } from "react";
import {
  FileText,
  Trash2,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Layers,
  HardDrive,
  Filter,
} from "lucide-react";
import { DocumentItem } from "../types";
import { deleteDocument } from "../services/api";

interface DocumentListProps {
  documents: DocumentItem[];
  selectedDocIds: string[];
  onToggleSelect: (id: string) => void;
  onSelectAll: () => void;
  onClearSelection: () => void;
  onDocumentDeleted: (id: string) => void;
}

export default function DocumentList({
  documents,
  selectedDocIds,
  onToggleSelect,
  onSelectAll,
  onClearSelection,
  onDocumentDeleted,
}: DocumentListProps) {
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const formatFileSize = (bytes: number): string => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  const handleDelete = async (id: string, name: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm(`Are you sure you want to delete '${name}' and purge its vector embeddings?`)) {
      return;
    }

    try {
      setDeletingId(id);
      await deleteDocument(id);
      onDocumentDeleted(id);
    } catch (err: any) {
      alert(`Delete failed: ${err.message}`);
    } finally {
      setDeletingId(null);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "INDEXED":
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
            <CheckCircle2 className="w-2.5 h-2.5 mr-1" /> Indexed
          </span>
        );
      case "PROCESSING":
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-500/15 text-amber-300 border border-amber-500/30 animate-pulse">
            <Clock className="w-2.5 h-2.5 mr-1 animate-spin" /> Processing
          </span>
        );
      case "FAILED":
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-rose-500/15 text-rose-300 border border-rose-500/30">
            <AlertTriangle className="w-2.5 h-2.5 mr-1" /> Failed
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-500/15 text-slate-300">
            {status}
          </span>
        );
    }
  };

  return (
    <div className="w-full flex flex-col h-full">
      <div className="flex items-center justify-between pb-2 mb-2 border-b border-slate-800/80">
        <div className="flex items-center space-x-1.5">
          <Layers className="w-4 h-4 text-brand-400" />
          <span className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
            Knowledge Base ({documents.length})
          </span>
        </div>
        {documents.length > 0 && (
          <div className="flex items-center space-x-2 text-[11px]">
            {selectedDocIds.length > 0 ? (
              <button
                onClick={onClearSelection}
                className="text-slate-400 hover:text-slate-200 transition-colors"
              >
                Clear ({selectedDocIds.length})
              </button>
            ) : (
              <button
                onClick={onSelectAll}
                className="text-brand-400 hover:text-brand-300 transition-colors"
              >
                Select All
              </button>
            )}
          </div>
        )}
      </div>

      {documents.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-8 text-center px-4 rounded-xl border border-slate-800/60 bg-dark-900/30">
          <FileText className="w-8 h-8 text-slate-600 mb-2" />
          <p className="text-xs font-medium text-slate-400">No documents indexed yet.</p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            Upload PDFs, DOCX, or TXT files above to query.
          </p>
        </div>
      ) : (
        <div className="space-y-2 overflow-y-auto max-h-[340px] pr-1">
          {documents.map((doc) => {
            const isSelected = selectedDocIds.includes(doc.id);
            return (
              <div
                key={doc.id}
                onClick={() => onToggleSelect(doc.id)}
                className={`group relative flex items-start justify-between p-3 rounded-xl border transition-all duration-150 cursor-pointer ${
                  isSelected
                    ? "bg-brand-500/10 border-brand-500/50 shadow-sm"
                    : "bg-dark-900/60 hover:bg-dark-850 border-slate-800/80 hover:border-slate-700"
                }`}
              >
                <div className="flex items-start space-x-2.5 min-w-0 pr-2">
                  <input
                    type="checkbox"
                    checked={isSelected}
                    onChange={() => onToggleSelect(doc.id)}
                    onClick={(e) => e.stopPropagation()}
                    className="mt-1 rounded bg-slate-800 border-slate-700 text-brand-500 focus:ring-0 focus:ring-offset-0 cursor-pointer"
                  />
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-slate-200 truncate group-hover:text-white" title={doc.filename}>
                      {doc.filename}
                    </p>
                    <div className="flex items-center space-x-2 mt-1 text-[11px] text-slate-400">
                      <span>{formatFileSize(doc.file_size)}</span>
                      <span>•</span>
                      <span>{doc.total_chunks} chunks</span>
                      <span>•</span>
                      <span>{getStatusBadge(doc.status)}</span>
                    </div>
                  </div>
                </div>

                <button
                  onClick={(e) => handleDelete(doc.id, doc.filename, e)}
                  disabled={deletingId === doc.id}
                  className="opacity-0 group-hover:opacity-100 p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-500/10 transition-all"
                  title="Delete document & vectors"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
