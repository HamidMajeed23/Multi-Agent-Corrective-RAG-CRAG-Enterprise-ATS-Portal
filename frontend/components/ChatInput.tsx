"use client";

import React, { useState, useRef, useEffect } from "react";
import { Send, Square, Sparkles } from "lucide-react";

interface ChatInputProps {
  onSendMessage: (message: string) => void;
  onStopStreaming?: () => void;
  isStreaming: boolean;
  disabled?: boolean;
}

export default function ChatInput({
  onSendMessage,
  onStopStreaming,
  isStreaming,
  disabled = false,
}: ChatInputProps) {
  const [input, setInput] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const suggestions = [
    "What are the key technical concepts discussed in the documents?",
    "Compare the methodology and findings across the uploaded files.",
    "Explain the hybrid retrieval architecture with BM25 and vector search.",
    "What are the main risks, limitations, and future steps mentioned?",
  ];

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 160)}px`;
    }
  }, [input]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || disabled || isStreaming) return;
    onSendMessage(input.trim());
    setInput("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  return (
    <div className="w-full flex flex-col space-y-2">
      {/* Suggestions */}
      <div className="flex items-center space-x-1.5 overflow-x-auto pb-1 text-xs no-scrollbar">
        <Sparkles className="w-3.5 h-3.5 text-brand-400 flex-shrink-0" />
        <span className="text-slate-500 flex-shrink-0 text-[11px] font-medium mr-1">Suggested:</span>
        {suggestions.map((s, idx) => (
          <button
            key={idx}
            type="button"
            onClick={() => onSendMessage(s)}
            disabled={disabled || isStreaming}
            className="flex-shrink-0 px-2.5 py-1 rounded-full bg-dark-900/80 hover:bg-dark-800 border border-slate-800 hover:border-brand-500/40 text-[11px] text-slate-400 hover:text-slate-200 transition-all truncate max-w-[280px]"
          >
            {s}
          </button>
        ))}
      </div>

      {/* Input Box */}
      <form onSubmit={handleSubmit} className="relative flex items-end">
        <div className="relative w-full rounded-2xl bg-dark-900/90 border border-slate-700/80 focus-within:border-brand-500/70 focus-within:ring-1 focus-within:ring-brand-500/40 shadow-xl transition-all">
          <textarea
            ref={textareaRef}
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={disabled}
            placeholder="Ask anything about your documents, request comparisons, or chat..."
            className="w-full bg-transparent px-4 py-3.5 pr-14 text-sm text-slate-100 placeholder-slate-500 focus:outline-none resize-none max-h-40 min-h-[48px]"
          />

          <div className="absolute right-2.5 bottom-2.5">
            {isStreaming ? (
              <button
                type="button"
                onClick={onStopStreaming}
                className="p-2 rounded-xl bg-rose-500/20 text-rose-400 hover:bg-rose-500/30 border border-rose-500/30 transition-all flex items-center justify-center"
                title="Stop generation"
              >
                <Square className="w-4 h-4 fill-current" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim() || disabled}
                className={`p-2 rounded-xl transition-all flex items-center justify-center ${
                  input.trim() && !disabled
                    ? "bg-brand-600 hover:bg-brand-500 text-white shadow-md glow-primary cursor-pointer"
                    : "bg-slate-800/80 text-slate-500 cursor-not-allowed"
                }`}
              >
                <Send className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </form>
    </div>
  );
}
