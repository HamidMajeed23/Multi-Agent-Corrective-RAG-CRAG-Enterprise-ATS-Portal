export type DocumentStatus = "PENDING" | "PROCESSING" | "INDEXED" | "FAILED";

export interface DocumentItem {
  id: string;
  filename: string;
  file_type: string;
  file_size: number;
  status: DocumentStatus;
  total_chunks: number;
  metadata_json: Record<string, any>;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChunkItem {
  id: string;
  document_id: string;
  chunk_index: number;
  content: string;
  tokens_count: number;
  vector_id?: string | null;
  metadata_json: Record<string, any>;
  created_at: string;
}

export interface CitationItem {
  id: string;
  document_id: string;
  document_name: string;
  chunk_index: number;
  page?: number;
  text_snippet: string;
  score?: number;
  metadata?: Record<string, any>;
}

export interface NodeExecutionStep {
  node_name: "analyzer" | "retriever" | "grader" | "rewriter" | "generator" | "verifier" | "direct_answer" | string;
  status: "started" | "completed" | "failed" | "skipped";
  duration_ms?: number;
  details?: Record<string, any>;
  timestamp: string;
}

export interface VerificationData {
  is_grounded: boolean;
  hallucination_score: number;
  faithfulness_score: number;
  unsupported_claims?: string[];
  corrected_answer?: string | null;
  reasoning?: string;
}

export interface ChatMessage {
  id: string;
  session_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  citations: CitationItem[];
  node_steps: NodeExecutionStep[];
  verification?: VerificationData;
  created_at: string;
  isStreaming?: boolean;
}

export interface ChatSession {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages_count: number;
}

export interface HealthCheckData {
  status: string;
  timestamp: string;
  version: string;
  services: {
    database?: { status: string; latency_ms?: number; details?: any };
    vector_store?: { status: string; latency_ms?: number; details?: any };
    redis?: { status: string; latency_ms?: number; details?: any };
  };
}
