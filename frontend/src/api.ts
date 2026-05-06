import type { Citation, SourceChunk } from "./types";

const BASE = "/api";

export interface UploadResult {
  message: string;
  chunk_count: number;
  filename: string;
}

export interface ChatResult {
  answer: string;
  citations: Citation[];
  source_chunks: SourceChunk[];
}

export interface ChatHistoryItem {
  role: "USER" | "CHATBOT";
  message: string;
}

export async function uploadDocument(file: File): Promise<UploadResult> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}/upload`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText || "Upload failed" }));
    throw new Error(err.detail ?? res.statusText ?? "Upload failed");
  }
  return res.json();
}

export async function sendQuery(query: string, chatHistory?: ChatHistoryItem[]): Promise<ChatResult> {
  const body: Record<string, any> = { query };
  if (chatHistory !== undefined) {
    body.chat_history = chatHistory;
  }
  const res = await fetch(`${BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Request failed" }));
    throw new Error(err.detail ?? "Request failed");
  }
  return res.json();
}

export async function resetDocument(): Promise<void> {
  const res = await fetch(`${BASE}/reset`, { method: "POST" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText || "Reset failed" }));
    throw new Error(err.detail ?? res.statusText ?? "Reset failed");
  }
}

export async function getStatus(): Promise<{ document_loaded: boolean }> {
  const res = await fetch(`${BASE}/status`);
  return res.json();
}
