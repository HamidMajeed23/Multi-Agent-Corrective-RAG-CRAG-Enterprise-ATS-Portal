"use client";

import React, { useEffect, useState, useRef } from "react";
import Link from "next/link";
import {
  Bot,
  Plus,
  Trash2,
  Database,
  Search,
  MessageSquare,
  ArrowLeft,
} from "lucide-react";
import DocumentUpload from "../../components/DocumentUpload";
import DocumentList from "../../components/DocumentList";
import ChatWindow from "../../components/ChatWindow";
import ChatInput from "../../components/ChatInput";
import CitationModal from "../../components/CitationModal";
import {
  ChatMessage,
  ChatSession,
  CitationItem,
  DocumentItem,
  HealthCheckData,
  NodeExecutionStep,
  VerificationData,
} from "../../types";
import {
  fetchDocuments,
  fetchHealth,
  fetchSessions,
  fetchSessionMessages,
  deleteChatSession,
  streamChatQuery,
} from "../../services/api";

export default function CRAGCpmCockpitPage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [activeCitation, setActiveCitation] = useState<CitationItem | null>(null);
  const [healthData, setHealthData] = useState<HealthCheckData | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    loadHealth();
    loadDocuments();
    loadSessions();

    const interval = setInterval(() => {
      loadHealth();
    }, 30000);
    return () => clearInterval(interval);
  }, []);

  const loadHealth = async () => {
    try {
      const data = await fetchHealth();
      setHealthData(data);
    } catch (e) {
      console.warn("Could not fetch health status:", e);
    }
  };

  const loadDocuments = async () => {
    try {
      const data = await fetchDocuments();
      setDocuments(data.documents);
    } catch (e) {
      console.error("Failed to load documents:", e);
    }
  };

  const loadSessions = async () => {
    try {
      const sessionList = await fetchSessions();
      setSessions(sessionList);
    } catch (e) {
      console.error("Failed to load sessions:", e);
    }
  };

  const handleSelectSession = async (sessionId: string) => {
    setCurrentSessionId(sessionId);
    try {
      const history = await fetchSessionMessages(sessionId);
      setMessages(history);
    } catch (e) {
      console.error("Failed to load session messages:", e);
    }
  };

  const handleNewChat = () => {
    setCurrentSessionId(null);
    setMessages([]);
  };

  const handleDeleteSession = async (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await deleteChatSession(sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      if (currentSessionId === sessionId) {
        handleNewChat();
      }
    } catch (err: any) {
      alert(`Could not delete session: ${err.message}`);
    }
  };

  const handleDocumentUploaded = (newDoc: DocumentItem) => {
    setDocuments((prev) => [newDoc, ...prev]);
  };

  const handleDocumentDeleted = (deletedId: string) => {
    setDocuments((prev) => prev.filter((d) => d.id !== deletedId));
    setSelectedDocIds((prev) => prev.filter((id) => id !== deletedId));
  };

  const handleToggleSelectDoc = (id: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSelectAllDocs = () => {
    setSelectedDocIds(documents.map((d) => d.id));
  };

  const handleClearSelectedDocs = () => {
    setSelectedDocIds([]);
  };

  const handleSendMessage = async (text: string) => {
    if (isStreaming) return;

    const userMessageId = "user-" + Date.now();
    const assistantMessageId = "asst-" + Date.now();

    const userMsg: ChatMessage = {
      id: userMessageId,
      session_id: currentSessionId || "",
      role: "user",
      content: text,
      citations: [],
      node_steps: [],
      created_at: new Date().toISOString(),
    };

    const initialAssistantMsg: ChatMessage = {
      id: assistantMessageId,
      session_id: currentSessionId || "",
      role: "assistant",
      content: "",
      citations: [],
      node_steps: [],
      created_at: new Date().toISOString(),
      isStreaming: true,
    };

    setMessages((prev) => [...prev, userMsg, initialAssistantMsg]);
    setIsStreaming(true);

    abortControllerRef.current = new AbortController();

    await streamChatQuery(
      text,
      currentSessionId,
      selectedDocIds.length > 0 ? selectedDocIds : null,
      {
        onNodeUpdate: (step: NodeExecutionStep) => {
          setMessages((prev) =>
            prev.map((msg) => {
              if (msg.id === assistantMessageId) {
                const existing = msg.node_steps.filter((s) => s.node_name !== step.node_name);
                return { ...msg, node_steps: [...existing, step] };
              }
              return msg;
            })
          );
        },
        onToken: (token: string) => {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? { ...msg, content: msg.content + token }
                : msg
            )
          );
        },
        onCitation: (citation: CitationItem) => {
          setMessages((prev) =>
            prev.map((msg) => {
              if (msg.id === assistantMessageId) {
                const exists = msg.citations.some((c) => c.id === citation.id);
                return exists ? msg : { ...msg, citations: [...msg.citations, citation] };
              }
              return msg;
            })
          );
        },
        onVerification: (verification: VerificationData) => {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId ? { ...msg, verification } : msg
            )
          );
        },
        onDone: (payload) => {
          if (!currentSessionId && payload.session_id) {
            setCurrentSessionId(payload.session_id);
            loadSessions();
          }
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId ? { ...msg, isStreaming: false } : msg
            )
          );
          setIsStreaming(false);
        },
        onError: (errorMsg) => {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? { ...msg, content: msg.content + `\n\n*(Error: ${errorMsg})*`, isStreaming: false }
                : msg
            )
          );
          setIsStreaming(false);
        },
      },
      abortControllerRef.current.signal
    );
  };

  const handleStopStreaming = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      setIsStreaming(false);
    }
  };

  return (
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-dark-950">
      <header className="h-14 flex-shrink-0 border-b border-slate-800/80 bg-dark-900/80 backdrop-blur-md px-5 flex items-center justify-between z-10">
        <div className="flex items-center space-x-3">
          <div className="p-1.5 rounded-lg bg-brand-600 text-white shadow-md glow-primary">
            <Bot className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-sm font-bold text-slate-100 flex items-center space-x-2">
              <span>Corrective RAG (CRAG)</span>
              <span className="px-2 py-0.5 rounded-full text-[10px] bg-brand-500/10 text-brand-300 border border-brand-500/30">
                Multi-Agent Enterprise
              </span>
            </h1>
          </div>
        </div>

        <div className="flex items-center space-x-3 text-xs">
          {healthData && (
            <div className="hidden md:flex items-center space-x-2">
              <div className="flex items-center space-x-1 px-2.5 py-1 rounded-full bg-dark-850 border border-slate-800 text-[11px] text-slate-300">
                <Database className="w-3 h-3 text-emerald-400" />
                <span>PostgreSQL: {healthData.services.database?.status || "OK"}</span>
              </div>
              <div className="flex items-center space-x-1 px-2.5 py-1 rounded-full bg-dark-850 border border-slate-800 text-[11px] text-slate-300">
                <Search className="w-3 h-3 text-cyan-400" />
                <span>Qdrant: {healthData.services.vector_store?.status || "OK"}</span>
              </div>
            </div>
          )}

          <Link
            href="/ats"
            className="flex items-center space-x-1.5 px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium text-xs transition-all"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to ATS</span>
          </Link>

          <button
            onClick={handleNewChat}
            className="flex items-center space-x-1.5 px-3 py-1.5 rounded-xl bg-brand-600 hover:bg-brand-500 text-white font-medium text-xs shadow-md glow-primary transition-all cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Chat</span>
          </button>
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
        <aside className="w-80 lg:w-96 flex-shrink-0 border-r border-slate-800/80 bg-dark-900/40 p-4 flex flex-col space-y-4 overflow-y-auto">
          <DocumentUpload onUploadSuccess={handleDocumentUploaded} />

          <div className="flex-1">
            <DocumentList
              documents={documents}
              selectedDocIds={selectedDocIds}
              onToggleSelect={handleToggleSelectDoc}
              onSelectAll={handleSelectAllDocs}
              onClearSelection={handleClearSelectedDocs}
              onDocumentDeleted={handleDocumentDeleted}
            />
          </div>

          {sessions.length > 0 && (
            <div className="pt-3 border-t border-slate-800/80">
              <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider block mb-2">
                Previous Sessions
              </span>
              <div className="space-y-1 max-h-36 overflow-y-auto pr-1">
                {sessions.map((s) => (
                  <div
                    key={s.id}
                    onClick={() => handleSelectSession(s.id)}
                    className={`group flex items-center justify-between p-2 rounded-lg text-xs cursor-pointer transition-all ${
                      currentSessionId === s.id
                        ? "bg-slate-800 text-white font-medium border border-slate-700"
                        : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50"
                    }`}
                  >
                    <div className="flex items-center space-x-2 truncate">
                      <MessageSquare className="w-3.5 h-3.5 flex-shrink-0 text-brand-400" />
                      <span className="truncate">{s.title}</span>
                    </div>
                    <button
                      onClick={(e) => handleDeleteSession(s.id, e)}
                      className="opacity-0 group-hover:opacity-100 p-1 text-slate-500 hover:text-rose-400 transition-all"
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </aside>

        <main className="flex-1 flex flex-col h-full bg-dark-950 relative overflow-hidden">
          {selectedDocIds.length > 0 && (
            <div className="px-6 py-2 bg-brand-500/10 border-b border-brand-500/20 flex items-center justify-between text-xs text-brand-300">
              <span>
                Search filtered to <strong>{selectedDocIds.length}</strong> selected document(s)
              </span>
              <button
                onClick={handleClearSelectedDocs}
                className="text-brand-400 hover:text-white underline text-[11px]"
              >
                Clear filter (Search all)
              </button>
            </div>
          )}

          <ChatWindow messages={messages} onOpenCitation={(c) => setActiveCitation(c)} />

          <div className="p-4 md:p-6 pt-2 border-t border-slate-800/60 bg-dark-950/80 backdrop-blur-md">
            <div className="max-w-4xl mx-auto">
              <ChatInput
                onSendMessage={handleSendMessage}
                onStopStreaming={handleStopStreaming}
                isStreaming={isStreaming}
              />
            </div>
          </div>
        </main>
      </div>

      <CitationModal citation={activeCitation} onClose={() => setActiveCitation(null)} />
    </div>
  );
}
