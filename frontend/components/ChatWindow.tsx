"use client";

import React, { useEffect, useRef } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Bot,
  User,
  ShieldCheck,
  Search,
  CheckCircle2,
  RefreshCw,
  Cpu,
  Layers,
  Sparkles,
  FileText,
  AlertTriangle,
} from "lucide-react";
import { ChatMessage, CitationItem, NodeExecutionStep } from "../types";

interface ChatWindowProps {
  messages: ChatMessage[];
  onOpenCitation: (citation: CitationItem) => void;
}

export default function ChatWindow({ messages, onOpenCitation }: ChatWindowProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const getNodeIcon = (nodeName: string) => {
    switch (nodeName) {
      case "analyzer":
        return <Cpu className="w-3.5 h-3.5 text-cyan-400" />;
      case "retriever":
        return <Search className="w-3.5 h-3.5 text-blue-400" />;
      case "grader":
        return <Layers className="w-3.5 h-3.5 text-amber-400" />;
      case "rewriter":
        return <RefreshCw className="w-3.5 h-3.5 text-purple-400 animate-spin" />;
      case "generator":
        return <Sparkles className="w-3.5 h-3.5 text-indigo-400" />;
      case "verifier":
        return <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />;
      default:
        return <CheckCircle2 className="w-3.5 h-3.5 text-slate-400" />;
    }
  };

  const renderNodeSteps = (steps: NodeExecutionStep[]) => {
    if (!steps || steps.length === 0) return null;

    return (
      <div className="flex flex-wrap items-center gap-1.5 mt-2 pt-2 border-t border-slate-800/80">
        <span className="text-[10px] uppercase font-bold tracking-wider text-slate-500 mr-1">CRAG Flow:</span>
        {steps.map((s, idx) => (
          <div
            key={idx}
            className="flex items-center space-x-1 px-2 py-0.5 rounded-md bg-dark-950/80 border border-slate-800 text-[11px] text-slate-300 font-mono"
            title={JSON.stringify(s.details, null, 2)}
          >
            {getNodeIcon(s.node_name)}
            <span className="capitalize">{s.node_name}</span>
            {s.duration_ms !== undefined && (
              <span className="text-slate-500 text-[10px]">({s.duration_ms}ms)</span>
            )}
          </div>
        ))}
      </div>
    );
  };

  const renderVerificationBadge = (msg: ChatMessage) => {
    if (!msg.verification || msg.role !== "assistant") return null;
    const v = msg.verification;
    const isFaithful = v.faithfulness_score >= 0.75 && v.is_grounded;

    return (
      <div className="mt-2.5 flex items-center justify-between px-3 py-1.5 rounded-xl bg-dark-950/90 border border-slate-800 text-xs">
        <div className="flex items-center space-x-2">
          <ShieldCheck className={`w-4 h-4 ${isFaithful ? "text-emerald-400" : "text-amber-400"}`} />
          <span className="text-slate-300 font-medium">Factual Grounding Audit</span>
        </div>
        <div className="flex items-center space-x-2">
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
              isFaithful
                ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                : "bg-amber-500/10 text-amber-400 border border-amber-500/30"
            }`}
          >
            {isFaithful ? "Verified Grounded" : "Partial Support"} ({(v.faithfulness_score * 100).toFixed(0)}%)
          </span>
        </div>
      </div>
    );
  };

  return (
    <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-6">
      {messages.length === 0 ? (
        <div className="flex flex-col items-center justify-center h-full py-16 text-center">
          <div className="p-4 rounded-2xl bg-brand-500/10 border border-brand-500/20 text-brand-400 shadow-xl mb-4">
            <Bot className="w-10 h-10" />
          </div>
          <h2 className="text-lg font-bold text-slate-100">Enterprise Multi-Agent CRAG System</h2>
          <p className="text-xs text-slate-400 max-w-md mt-1 leading-relaxed">
            Upload enterprise documents on the left, and query them with dynamic query reformulation,
            neural cross-encoder reranking, and automated hallucination verification.
          </p>
        </div>
      ) : (
        messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex items-start space-x-3.5 ${
              msg.role === "user" ? "justify-end" : "justify-start"
            }`}
          >
            {msg.role === "assistant" && (
              <div className="flex-shrink-0 p-2 rounded-xl bg-brand-600 text-white shadow-lg glow-primary">
                <Bot className="w-4 h-4" />
              </div>
            )}

            <div
              className={`relative max-w-3xl rounded-2xl p-4 md:p-5 shadow-md ${
                msg.role === "user"
                  ? "bg-brand-600/90 text-white rounded-tr-none border border-brand-500/40 ml-12"
                  : "glass-panel text-slate-100 rounded-tl-none border border-slate-700/60"
              }`}
            >
              {/* Message Content */}
              {msg.role === "user" ? (
                <p className="text-sm leading-relaxed whitespace-pre-wrap font-medium">{msg.content}</p>
              ) : (
                <div className="prose-dark text-sm">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {msg.content}
                  </ReactMarkdown>

                  {/* Verification Audit Badge */}
                  {renderVerificationBadge(msg)}

                  {/* Grounded Citation Badges */}
                  {msg.citations && msg.citations.length > 0 && (
                    <div className="mt-3 pt-3 border-t border-slate-800">
                      <p className="text-[11px] uppercase font-bold tracking-wider text-slate-400 mb-2 flex items-center">
                        <FileText className="w-3.5 h-3.5 mr-1 text-brand-400" />
                        Grounded Sources ({msg.citations.length}):
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {msg.citations.map((c, cIdx) => (
                          <button
                            key={cIdx}
                            onClick={() => onOpenCitation(c)}
                            className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-lg bg-dark-950/80 hover:bg-slate-800 border border-slate-800 hover:border-brand-500/50 text-xs text-slate-300 hover:text-white transition-all cursor-pointer shadow-sm group"
                          >
                            <span className="font-semibold text-brand-400 group-hover:underline truncate max-w-[160px]">
                              {c.document_name}
                            </span>
                            <span className="text-[10px] text-slate-500">p.{c.page || 1}</span>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Execution Node Trace */}
                  {renderNodeSteps(msg.node_steps)}
                </div>
              )}
            </div>

            {msg.role === "user" && (
              <div className="flex-shrink-0 p-2 rounded-xl bg-slate-800 text-slate-300 border border-slate-700 shadow-md">
                <User className="w-4 h-4" />
              </div>
            )}
          </div>
        ))
      )}
      <div ref={bottomRef} />
    </div>
  );
}
