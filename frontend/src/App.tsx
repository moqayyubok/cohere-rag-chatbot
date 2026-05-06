import { useCallback, useEffect, useState } from "react";
import { getStatus, resetDocument, sendQuery, type ChatHistoryItem, uploadDocument } from "./api";
import { ChatWindow } from "./components/ChatWindow";
import { CitationPanel } from "./components/CitationPanel";
import { FileUpload } from "./components/FileUpload";
import type { Message, SourceChunk } from "./types";

let msgId = 0;
const uid = () => String(++msgId);

export default function App() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [documentLoaded, setDocumentLoaded] = useState(false);
  const [docName, setDocName] = useState("");
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [apiDown, setApiDown] = useState(false);
  const [isDragging, setIsDragging] = useState(false);

  // Citation panel state
  const [activeCitation, setActiveCitation] = useState<{ chunk: SourceChunk; num: number } | null>(
    null,
  );

  // ------------------------------------------------------------------
  // Upload
  // ------------------------------------------------------------------
  const handleUpload = useCallback(async (file: File) => {
    setUploading(true);
    setUploadError(null);
    try {
      const result = await uploadDocument(file);
      setDocumentLoaded(true);
      setDocName(result.filename);
      setMessages([]);
      setActiveCitation(null);
      setMessages([
        {
          id: uid(),
          role: "assistant",
          content: `Document "${result.filename}" loaded. ${result.chunk_count} chunks indexed and ready. Ask me anything about it.`,
        },
      ]);
    } catch (err) {
      setUploadError((err as Error).message);
    } finally {
      setUploading(false);
    }
  }, []);

  // ------------------------------------------------------------------
  // Reset
  // ------------------------------------------------------------------
  const handleReset = useCallback(async (afterReset?: () => void) => {
    setUploadError(null);
    try {
      await resetDocument();
      setDocumentLoaded(false);
      setDocName("");
      setMessages([]);
      setActiveCitation(null);
      afterReset?.();
    } catch (err) {
      setUploadError((err as Error).message);
    }
  }, []);

  useEffect(() => {
    getStatus()
      .then(() => setApiDown(false))
      .catch(() => setApiDown(true));
  }, []);

  useEffect(() => {
    const hasFiles = (event: DragEvent) =>
      Array.from(event.dataTransfer?.types ?? []).includes("Files");

    const handleDragOver = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      setIsDragging(true);
    };

    const handleDragLeave = (event: DragEvent) => {
      if (event.relatedTarget === null) {
        setIsDragging(false);
      }
    };

    const handleDrop = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      setIsDragging(false);
      const file = event.dataTransfer?.files[0];
      if (!file) return;
      if (!file.name.match(/\.(pdf|txt)$/i)) {
        setUploadError("Please upload a PDF or .txt file.");
        return;
      }
      void handleUpload(file);
    };

    window.addEventListener("dragover", handleDragOver);
    window.addEventListener("dragleave", handleDragLeave);
    window.addEventListener("drop", handleDrop);

    return () => {
      window.removeEventListener("dragover", handleDragOver);
      window.removeEventListener("dragleave", handleDragLeave);
      window.removeEventListener("drop", handleDrop);
    };
  }, [handleUpload]);

  // ------------------------------------------------------------------
  // Send query
  // ------------------------------------------------------------------
  const handleSend = useCallback(async () => {
    const query = input.trim();
    if (!query || loading) return;

    setInput("");
    setActiveCitation(null);

    // Build chat history from messages:
    // - skip assistant messages with no source_chunks/citations (system greetings/errors)
    // - map role: user→USER, assistant→CHATBOT
    const chatHistory: ChatHistoryItem[] = messages
      .filter((msg) => {
        if (msg.role === "assistant") {
          return msg.source_chunks !== undefined || msg.citations !== undefined;
        }
        return true;
      })
      .map((msg) => ({
        role: msg.role === "user" ? "USER" : "CHATBOT",
        message: msg.content,
      }));

    const userMsg: Message = { id: uid(), role: "user", content: query };
    setMessages((prev) => [...prev, userMsg]);
    setLoading(true);

    try {
      const result = await sendQuery(query, chatHistory);
      setMessages((prev) => [
        ...prev,
        {
          id: uid(),
          role: "assistant",
          content: result.answer,
          citations: result.citations,
          source_chunks: result.source_chunks,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: uid(),
          role: "assistant",
          content: `Error: ${(err as Error).message}`,
          isError: true,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }, [input, loading, messages]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="flex h-screen bg-zinc-950 text-zinc-100 overflow-hidden">
      {/* ------------------------------------------------------------------ */}
      {/* Main column                                                          */}
      {/* ------------------------------------------------------------------ */}
      <div className="flex flex-col flex-1 min-w-0">
        {/* Header */}
        <header className="shrink-0 flex items-center gap-3 px-4 py-3 border-b border-zinc-800/80 bg-zinc-950/90 backdrop-blur-sm">
          <FileUpload
            onUpload={handleUpload}
            onReset={handleReset}
            documentLoaded={documentLoaded}
            uploading={uploading}
            uploadError={uploadError}
          />

          {/* Title / doc name */}
          <div className="flex-1 flex items-center gap-2 min-w-0">
            <span className="font-semibold text-zinc-200 text-sm hidden sm:inline">
              Cohere RAG
            </span>
            {docName && (
              <>
                <span className="text-zinc-600 hidden sm:inline">/</span>
                <span className="text-xs text-zinc-500 truncate max-w-[200px]">{docName}</span>
              </>
            )}
          </div>

          {/* Cohere badge */}
          <div className="flex items-center gap-1.5 shrink-0">
            <span className="text-xs text-zinc-600 hidden md:inline">Powered by</span>
            <span className="text-xs font-semibold text-indigo-400 bg-indigo-950/60 border border-indigo-800/50 px-2 py-0.5 rounded-full">
              Cohere
            </span>
          </div>
        </header>

        {apiDown && (
          <div className="shrink-0 border-b border-red-900/60 bg-red-950/50 px-4 py-2 text-sm text-red-300">
            Backend unreachable — is uvicorn running on :8000?
          </div>
        )}

        {/* Chat area */}
        <ChatWindow
          messages={messages}
          loading={loading}
          documentLoaded={documentLoaded}
          onCitationClick={(chunk, num) => setActiveCitation({ chunk, num })}
        />

        {/* Input bar */}
        <div className="shrink-0 border-t border-zinc-800/80 p-4 bg-zinc-950/90 backdrop-blur-sm">
          <div className="max-w-3xl mx-auto flex items-end gap-3">
            <div className="flex-1 relative">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                rows={1}
                placeholder={
                  documentLoaded
                    ? "Ask a question about your document…"
                    : "Upload a document to get started"
                }
                disabled={loading || !documentLoaded}
                className="w-full resize-none rounded-xl bg-zinc-800 border border-zinc-700
                           text-zinc-100 placeholder-zinc-500 px-4 py-3 pr-12
                           focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/50
                           disabled:opacity-40 disabled:cursor-not-allowed
                           text-sm leading-relaxed min-h-[48px] max-h-40 overflow-y-auto
                           transition-colors"
                style={{ fieldSizing: "content" } as React.CSSProperties}
              />
            </div>
            <button
              onClick={handleSend}
              disabled={loading || !documentLoaded || !input.trim()}
              className="shrink-0 w-11 h-11 rounded-xl bg-indigo-600 hover:bg-indigo-500
                         disabled:bg-zinc-700 disabled:cursor-not-allowed
                         flex items-center justify-center transition-colors"
              aria-label="Send"
            >
              {loading ? (
                <svg className="w-4 h-4 animate-spin text-white" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
              ) : (
                <svg className="w-4 h-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                    d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                </svg>
              )}
            </button>
          </div>
          <p className="text-center text-zinc-700 text-xs mt-2">
            Enter to send · Shift+Enter for new line
          </p>
        </div>
      </div>

      {/* ------------------------------------------------------------------ */}
      {/* Citation panel (slides in from right)                                */}
      {/* ------------------------------------------------------------------ */}
      {activeCitation && (
        <CitationPanel
          chunk={activeCitation.chunk}
          chunkNumber={activeCitation.num}
          onClose={() => setActiveCitation(null)}
        />
      )}

      {isDragging && (
        <div className="fixed inset-0 z-50 flex items-center justify-center border-4 border-dashed border-indigo-400 bg-indigo-950/70 text-xl font-semibold text-indigo-100">
          Drop PDF or .txt here
        </div>
      )}
    </div>
  );
}
