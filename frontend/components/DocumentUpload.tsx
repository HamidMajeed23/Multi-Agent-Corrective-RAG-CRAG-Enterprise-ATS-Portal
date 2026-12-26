"use client";

import React, { useState, useRef } from "react";
import { UploadCloud, AlertCircle, Loader2, CheckCircle2 } from "lucide-react";
import { uploadDocument, fetchDocuments } from "../services/api";
import { DocumentItem } from "../types";

type UploadStage = "idle" | "uploading" | "processing" | "indexed" | "error";

interface DocumentUploadProps {
  onUploadSuccess: (doc: DocumentItem) => void;
}

export default function DocumentUpload({ onUploadSuccess }: DocumentUploadProps) {
  const [isDragging, setIsDragging] = useState(false);
  const [stage, setStage] = useState<UploadStage>("idle");
  const [stageLabel, setStageLabel] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const pollUntilIndexed = async (docId: string, filename: string): Promise<DocumentItem | null> => {
    setStage("processing");
    setStageLabel(`Processing '${filename}'…`);
    for (let i = 0; i < 30; i++) {
      await new Promise((r) => setTimeout(r, 800));
      try {
        const { documents } = await fetchDocuments();
        const found = documents.find((d) => d.id === docId);
        if (!found) continue;
        if (found.status === "INDEXED") return found;
        if (found.status === "FAILED") {
          throw new Error("Document indexing failed on the server.");
        }
        setStageLabel(`Processing '${filename}'… (${found.status})`);
      } catch (err: any) {
        if (err.message?.includes("indexing failed")) throw err;
      }
    }
    return null;
  };

  const handleFile = async (file: File) => {
    const validExtensions = [".pdf", ".docx", ".doc", ".txt", ".md", ".csv", ".json", ".log"];
    const ext = "." + file.name.split(".").pop()?.toLowerCase();

    if (!validExtensions.includes(ext)) {
      setErrorMessage(`Invalid file format. Supported: ${validExtensions.join(", ")}`);
      return;
    }

    setErrorMessage(null);
    setStage("uploading");
    setStageLabel(`Uploading '${file.name}'…`);

    try {
      const newDoc = await uploadDocument(file);
      setStage("processing");
      setStageLabel(`Processing '${file.name}'…`);

      let finalDoc = newDoc;
      if (newDoc.status !== "INDEXED") {
        const polled = await pollUntilIndexed(newDoc.id, file.name);
        if (polled) finalDoc = polled;
      }

      setStage("indexed");
      setStageLabel(`Indexed ✓ ${file.name}`);
      onUploadSuccess(finalDoc);
      setTimeout(() => {
        setStage("idle");
        setStageLabel(null);
      }, 1500);
    } catch (err: any) {
      setStage("error");
      setErrorMessage(err.message || "Failed to index document");
      setStageLabel(null);
    }
  };

  const onDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const onDragLeave = () => setIsDragging(false);

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleFile(e.dataTransfer.files[0]);
    }
  };

  const busy = stage === "uploading" || stage === "processing";

  return (
    <div className="w-full">
      <div
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
        onClick={() => !busy && fileInputRef.current?.click()}
        className={`relative border-2 border-dashed rounded-xl p-5 text-center cursor-pointer transition-all duration-200 ${
          isDragging
            ? "border-brand-500 bg-brand-500/10 scale-[1.01]"
            : "border-slate-700/70 hover:border-slate-500 bg-dark-900/60 hover:bg-dark-850"
        } ${busy ? "opacity-75 cursor-not-allowed" : ""}`}
      >
        <input
          type="file"
          ref={fileInputRef}
          className="hidden"
          accept=".pdf,.docx,.doc,.txt,.md,.csv,.json,.log"
          onChange={(e) => {
            if (e.target.files && e.target.files.length > 0) {
              handleFile(e.target.files[0]);
            }
          }}
        />

        <div className="flex flex-col items-center justify-center space-y-2">
          {busy ? (
            <div className="flex flex-col items-center space-y-2 py-2">
              <Loader2 className="w-8 h-8 text-brand-400 animate-spin" />
              <p className="text-xs text-brand-300 font-medium animate-pulse">{stageLabel}</p>
              <ol className="flex items-center gap-2 text-[10px] text-slate-400 mt-1">
                <li className={stage === "uploading" ? "text-brand-300 font-semibold" : "text-emerald-400"}>
                  1. Upload
                </li>
                <li>→</li>
                <li className={stage === "processing" ? "text-amber-300 font-semibold" : stage === "uploading" ? "" : "text-emerald-400"}>
                  2. Processing
                </li>
                <li>→</li>
                <li>3. Indexed ✓</li>
              </ol>
            </div>
          ) : stage === "indexed" ? (
            <div className="flex flex-col items-center space-y-2 py-2">
              <CheckCircle2 className="w-8 h-8 text-emerald-400" />
              <p className="text-xs text-emerald-300 font-medium">{stageLabel}</p>
            </div>
          ) : (
            <>
              <div className="p-3 rounded-full bg-slate-800/80 border border-slate-700 text-brand-400 shadow-inner">
                <UploadCloud className="w-6 h-6" />
              </div>
              <div>
                <p className="text-sm font-semibold text-slate-200">
                  Click to upload or drag & drop
                </p>
                <p className="text-xs text-slate-400 mt-0.5">
                  PDF, DOCX, TXT, CSV, Markdown (up to 50MB)
                </p>
                <p className="text-[10px] text-slate-500 mt-1">
                  Workflow: Upload → Processing → Indexed ✓
                </p>
              </div>
            </>
          )}
        </div>
      </div>

      {errorMessage && (
        <div className="mt-2.5 p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 flex items-start space-x-2 text-rose-300 text-xs">
          <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
          <span>{errorMessage}</span>
        </div>
      )}
    </div>
  );
}
