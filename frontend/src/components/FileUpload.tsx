import { useEffect, useRef, useState } from "react";

interface Props {
  onUpload: (file: File) => Promise<void>;
  onReset: (afterReset?: () => void) => Promise<void>;
  documentLoaded: boolean;
  uploading: boolean;
  uploadError: string | null;
}

export function FileUpload({ onUpload, onReset, documentLoaded, uploading, uploadError }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  const openPicker = () => inputRef.current?.click();

  useEffect(() => {
    if (uploading) setLocalError(null);
  }, [uploading]);

  const handleFiles = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const file = files[0];
    setLocalError(null);
    if (!file.name.match(/\.(pdf|txt)$/i)) {
      setLocalError("Please upload a PDF or .txt file.");
      return;
    }
    await onUpload(file);
  };

  const error = localError ?? uploadError;

  return (
    <div className="flex items-center gap-3 min-w-0">
      <input
        ref={inputRef}
        type="file"
        accept=".pdf,.txt"
        className="hidden"
        onChange={(e) => {
          const input = e.currentTarget;
          handleFiles(input.files).finally(() => {
            input.value = "";
          });
        }}
      />
      <button
        onClick={() => {
          if (documentLoaded) {
            void onReset(openPicker);
          } else {
            openPicker();
          }
        }}
        disabled={uploading}
        className="flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium
                   bg-zinc-800 hover:bg-zinc-700 text-zinc-300 hover:text-white
                   border border-zinc-700 hover:border-zinc-500 transition-all
                   disabled:opacity-60 disabled:cursor-not-allowed"
        title={documentLoaded ? "Clear document and upload another" : "Upload a PDF or text document"}
      >
        {uploading ? (
          <>
            <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
            Processing…
          </>
        ) : documentLoaded ? (
          <>
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            Clear document
          </>
        ) : (
          <>
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
            </svg>
            Upload document
          </>
        )}
      </button>
      {error && <span className="text-xs text-red-400 truncate max-w-[260px]">{error}</span>}
    </div>
  );
}
