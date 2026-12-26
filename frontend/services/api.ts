import {
  CitationItem,
  DocumentItem,
  HealthCheckData,
  NodeExecutionStep,
  VerificationData,
  ChatMessage,
  ChatSession,
} from "../types";

// In browser, use relative URL `/api/v1` to leverage Next.js proxy rewrite (avoids all CORS & port issues)
function getAuthHeaders(extra: Record<string, string> = {}): Record<string, string> {
  if (typeof window === "undefined") return extra;
  const token =
    sessionStorage.getItem("ats_token") ||
    localStorage.getItem("ats_token") ||
    sessionStorage.getItem("token") ||
    localStorage.getItem("token") ||
    localStorage.getItem("access_token");
  return token ? { ...extra, Authorization: `Bearer ${token}` } : extra;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8001/api/v1";

export async function fetchHealth(): Promise<HealthCheckData> {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) throw new Error("Health check failed");
  return res.json();
}

export async function fetchDocuments(): Promise<{ total: number; documents: DocumentItem[] }> {
  const res = await fetch(`${API_BASE}/documents`, { headers: getAuthHeaders() });
  if (!res.ok) throw new Error("Failed to fetch documents");
  return res.json();
}

export async function uploadDocument(file: File): Promise<DocumentItem> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch(`${API_BASE}/documents/upload`, {
    method: "POST",
    headers: getAuthHeaders(),
    body: formData,
  });

  if (!res.ok) {
    const errData = await res.json().catch(() => ({ detail: "Upload failed" }));
    throw new Error(errData.detail || `Upload failed with status ${res.status}`);
  }
  return res.json();
}

export async function deleteDocument(docId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/documents/${docId}`, {
    method: "DELETE",
    headers: getAuthHeaders(),
  });
  if (!res.ok && res.status !== 204) {
    throw new Error("Failed to delete document");
  }
}

export async function fetchSessions(): Promise<ChatSession[]> {
  const res = await fetch(`${API_BASE}/chat/sessions`, { headers: getAuthHeaders() });
  if (!res.ok) throw new Error("Failed to fetch chat sessions");
  return res.json();
}

export async function fetchSessionMessages(sessionId: string): Promise<ChatMessage[]> {
  const res = await fetch(`${API_BASE}/chat/sessions/${sessionId}/messages`, { headers: getAuthHeaders() });
  if (!res.ok) throw new Error("Failed to fetch session messages");
  return res.json();
}

export async function deleteChatSession(sessionId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/chat/sessions/${sessionId}`, {
    method: "DELETE",
    headers: getAuthHeaders(),
  });
  if (!res.ok && res.status !== 204) {
    throw new Error("Failed to delete chat session");
  }
}

export interface StreamChatCallbacks {
  onNodeUpdate?: (step: NodeExecutionStep) => void;
  onToken?: (token: string) => void;
  onCitation?: (citation: CitationItem) => void;
  onVerification?: (verification: VerificationData) => void;
  onDone?: (payload: { message_id: string; session_id: string; created_at: string }) => void;
  onError?: (error: string) => void;
}

export async function streamChatQuery(
  message: string,
  sessionId: string | null,
  documentIds: string[] | null,
  callbacks: StreamChatCallbacks,
  signal?: AbortSignal
): Promise<void> {
  try {
    const response = await fetch(`${API_BASE}/chat/stream`, {
      method: "POST",
      headers: getAuthHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        message,
        session_id: sessionId,
        document_ids: documentIds && documentIds.length > 0 ? documentIds : null,
      }),
      signal,
    });

    if (!response.ok || !response.body) {
      throw new Error(`Server returned status ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n\n");
      buffer = lines.pop() || "";

      for (const block of lines) {
        if (!block.trim()) continue;
        const blockLines = block.split("\n");
        let currentEvent = "";
        let currentData = "";

        for (const line of blockLines) {
          if (line.startsWith("event: ")) {
            currentEvent = line.replace("event: ", "").trim();
          } else if (line.startsWith("data: ")) {
            currentData = line.replace("data: ", "").trim();
          }
        }

        if (!currentEvent || !currentData) continue;

        try {
          const parsed = JSON.parse(currentData);

          if (currentEvent === "node_update" && callbacks.onNodeUpdate) {
            callbacks.onNodeUpdate(parsed);
          } else if (currentEvent === "token" && callbacks.onToken) {
            callbacks.onToken(parsed.token);
          } else if (currentEvent === "citation" && callbacks.onCitation) {
            callbacks.onCitation(parsed);
          } else if (currentEvent === "verification" && callbacks.onVerification) {
            callbacks.onVerification(parsed);
          } else if (currentEvent === "done" && callbacks.onDone) {
            callbacks.onDone(parsed);
          } else if (currentEvent === "error" && callbacks.onError) {
            callbacks.onError(parsed.error || "Unknown stream error");
          }
        } catch (e) {
          console.error("Error parsing SSE block:", e, currentData);
        }
      }
    }
  } catch (err: any) {
    if (err.name === "AbortError") {
      console.log("Chat stream aborted by user.");
    } else {
      callbacks.onError?.(err.message || "Network error occurred");
    }
  }
}
