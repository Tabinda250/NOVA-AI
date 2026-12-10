"use client";

import React, { useEffect, useRef } from "react";
import { ArrowUp, FileText, Loader2, Mic, MicOff, Paperclip, Square, X } from "lucide-react";
import type { DocumentItem } from "@/types";

interface ChatComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  isStreaming: boolean;
  isUploading: boolean;
  attachedDocs: DocumentItem[];
  onRemoveAttachedDoc: (docId: string) => void;
  onUploadFiles: (files: FileList) => void;
  isRecording: boolean;
  isTranscribing: boolean;
  onToggleVoiceInput: () => void;
  disabled?: boolean;
}

export function ChatComposer({
  value,
  onChange,
  onSend,
  onStop,
  isStreaming,
  isUploading,
  attachedDocs,
  onRemoveAttachedDoc,
  onUploadFiles,
  isRecording,
  isTranscribing,
  onToggleVoiceInput,
  disabled = false,
}: ChatComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [value]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!isStreaming && value.trim()) {
        onSend();
      }
    }
  };

  return (
    <div className="px-4 pb-4 pt-2 max-w-3xl mx-auto w-full">
      <div className="rounded-2xl bg-nova-surface border border-nova-border focus-within:border-indigo-500/45 transition-colors shadow-sm">
        {/* Attached Document Chips */}
        {attachedDocs.length > 0 && (
          <div className="flex flex-wrap gap-1.5 px-3.5 pt-3">
            {attachedDocs.map((doc) => (
              <span
                key={doc.id}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-nova-elevated border border-nova-border text-xs text-nova-text"
              >
                <FileText className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
                <span className="truncate max-w-[180px]">{doc.filename}</span>
                <button
                  type="button"
                  onClick={() => onRemoveAttachedDoc(doc.id)}
                  className="text-nova-muted hover:text-nova-text"
                  aria-label={`Remove ${doc.filename}`}
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))}
          </div>
        )}

        <textarea
          ref={textareaRef}
          rows={1}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          placeholder={
            isRecording
              ? "Listening... click the microphone button to stop and transcribe"
              : "Message NOVA AI... (Enter to send, Shift+Enter for new line)"
          }
          className="w-full resize-none bg-transparent px-4 pt-3.5 pb-2 text-sm text-nova-text placeholder:text-nova-muted focus:outline-none max-h-[180px]"
        />

        <div className="flex items-center justify-between px-3 pb-2.5 pt-1">
          <div className="flex items-center gap-1">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.txt,.docx"
              multiple
              className="hidden"
              onChange={(e) => {
                if (e.target.files?.length) {
                  onUploadFiles(e.target.files);
                  e.target.value = "";
                }
              }}
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={isUploading || isStreaming}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs text-nova-muted hover:text-nova-text hover:bg-nova-elevated disabled:opacity-50 transition-colors"
              title="Attach PDF, TXT, or DOCX"
              aria-label="Attach document"
            >
              {isUploading ? (
                <Loader2 className="w-4 h-4 animate-spin text-indigo-400" />
              ) : (
                <Paperclip className="w-4 h-4" />
              )}
              <span className="hidden sm:inline">Attach</span>
            </button>

            <button
              type="button"
              onClick={onToggleVoiceInput}
              disabled={isTranscribing || isStreaming}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs transition-colors ${
                isRecording
                  ? "bg-red-500/15 text-red-400 border border-red-500/30"
                  : "text-nova-muted hover:text-nova-text hover:bg-nova-elevated"
              }`}
              title={isRecording ? "Stop recording" : "Voice input"}
              aria-label={isRecording ? "Stop recording" : "Start voice input"}
            >
              {isTranscribing ? (
                <Loader2 className="w-4 h-4 animate-spin text-indigo-400" />
              ) : isRecording ? (
                <MicOff className="w-4 h-4" />
              ) : (
                <Mic className="w-4 h-4" />
              )}
              <span className="hidden sm:inline">
                {isTranscribing ? "Transcribing..." : isRecording ? "Stop" : "Voice"}
              </span>
            </button>
          </div>

          {isStreaming ? (
            <button
              type="button"
              onClick={onStop}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-nova-elevated hover:bg-red-500/15 border border-nova-border hover:border-red-500/30 text-xs font-medium text-nova-text transition-colors"
              title="Stop generating"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
              <span>Stop</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={onSend}
              disabled={!value.trim() || disabled}
              className="inline-flex items-center justify-center w-8 h-8 rounded-xl bg-indigo-500 hover:bg-indigo-400 disabled:bg-nova-elevated disabled:text-nova-muted text-white transition-colors"
              title="Send message"
              aria-label="Send message"
            >
              <ArrowUp className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>
      <p className="text-[11px] text-center text-nova-muted mt-2">
        NOVA AI can make mistakes. Verify critical information and keep sensitive keys server-side.
      </p>
    </div>
  );
}
