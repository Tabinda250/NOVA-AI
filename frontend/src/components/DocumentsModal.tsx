"use client";

import React, { useRef, useState } from "react";
import { FileText, Loader2, Trash2, Upload, X } from "lucide-react";
import { formatFileSize } from "@/lib/dateGroups";
import type { DocumentItem } from "@/types";

interface DocumentsModalProps {
  isOpen: boolean;
  onClose: () => void;
  documents: DocumentItem[];
  isUploading: boolean;
  onUploadFiles: (files: FileList) => Promise<void>;
  onDeleteDocument: (docId: string) => Promise<void>;
}

export function DocumentsModal({
  isOpen,
  onClose,
  documents,
  isUploading,
  onUploadFiles,
  onDeleteDocument,
}: DocumentsModalProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/65 backdrop-blur-sm">
      <div className="w-full max-w-xl rounded-2xl bg-nova-surface border border-nova-border shadow-2xl overflow-hidden flex flex-col max-h-[85vh]">
        <div className="flex items-center justify-between px-5 py-4 border-b border-nova-border">
          <div>
            <h2 className="text-base font-semibold text-nova-text">Documents & Knowledge</h2>
            <p className="text-xs text-nova-muted">
              Upload PDF, TXT, or DOCX files. Indexed privately for your workspace.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-nova-muted hover:text-nova-text hover:bg-nova-elevated transition-colors"
            aria-label="Close documents"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 overflow-y-auto">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              if (e.dataTransfer.files?.length) {
                void onUploadFiles(e.dataTransfer.files);
              }
            }}
            className={`p-6 rounded-xl border border-dashed text-center space-y-2 transition-colors ${
              dragging
                ? "border-indigo-400 bg-indigo-500/10"
                : "border-nova-border bg-nova-bg hover:border-indigo-500/40"
            }`}
          >
            <input
              ref={inputRef}
              type="file"
              accept=".pdf,.txt,.docx"
              multiple
              className="hidden"
              onChange={(e) => {
                if (e.target.files?.length) {
                  void onUploadFiles(e.target.files);
                  e.target.value = "";
                }
              }}
            />
            <div className="flex justify-center">
              {isUploading ? (
                <Loader2 className="w-6 h-6 animate-spin text-indigo-400" />
              ) : (
                <Upload className="w-6 h-6 text-indigo-400" />
              )}
            </div>
            <div className="text-xs text-nova-text font-medium">
              {isUploading ? "Extracting and indexing document..." : "Drag and drop files here"}
            </div>
            <p className="text-[11px] text-nova-muted">Supports .pdf, .txt, and .docx (up to 20 MB)</p>
            <button
              type="button"
              disabled={isUploading}
              onClick={() => inputRef.current?.click()}
              className="mt-1 px-3.5 py-1.5 rounded-lg bg-nova-elevated hover:bg-indigo-500/15 border border-nova-border text-xs font-medium text-nova-text transition-colors"
            >
              Choose Files
            </button>
          </div>

          <div className="space-y-2">
            <div className="text-xs font-medium text-nova-muted">
              Your Indexed Documents ({documents.length})
            </div>
            {documents.length === 0 ? (
              <p className="text-xs text-nova-muted py-4 text-center">
                No documents uploaded yet.
              </p>
            ) : (
              documents.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl bg-nova-bg border border-nova-border"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FileText className="w-4 h-4 text-indigo-400 shrink-0" />
                    <div className="min-w-0">
                      <div className="text-xs font-medium text-nova-text truncate">
                        {doc.filename}
                      </div>
                      <div className="text-[11px] text-nova-muted">
                        {formatFileSize(doc.file_size)} • {doc.chunk_count} chunks •{" "}
                        <span
                          className={
                            doc.status === "ready"
                              ? "text-emerald-400"
                              : doc.status === "failed"
                                ? "text-red-400"
                                : "text-amber-400"
                          }
                        >
                          {doc.status}
                        </span>
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void onDeleteDocument(doc.id)}
                    className="p-1.5 rounded-lg text-nova-muted hover:text-red-400 hover:bg-nova-elevated transition-colors"
                    title="Delete document"
                    aria-label={`Delete ${doc.filename}`}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
