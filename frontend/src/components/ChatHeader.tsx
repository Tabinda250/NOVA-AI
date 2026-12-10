"use client";

import React, { useState } from "react";
import {
  ChevronDown,
  Download,
  FileText,
  Menu,
  PanelLeftOpen,
  Sparkles,
} from "lucide-react";
import type { Conversation, ModelInfo } from "@/types";

interface ChatHeaderProps {
  activeConversation: Conversation | null;
  models: ModelInfo[];
  selectedModel: string;
  onSelectModel: (modelId: string) => void;
  isSidebarCollapsed: boolean;
  onExpandSidebar: () => void;
  onOpenMobileSidebar: () => void;
  onOpenDocuments: () => void;
  documentsCount: number;
  onExport: (format: "markdown" | "json") => void;
  backendOnline: boolean | null;
}

export function ChatHeader({
  activeConversation,
  models,
  selectedModel,
  onSelectModel,
  isSidebarCollapsed,
  onExpandSidebar,
  onOpenMobileSidebar,
  onOpenDocuments,
  documentsCount,
  onExport,
  backendOnline,
}: ChatHeaderProps) {
  const [modelMenuOpen, setModelMenuOpen] = useState(false);
  const [exportMenuOpen, setExportMenuOpen] = useState(false);

  const activeModelObj = models.find((m) => m.id === selectedModel) ?? {
    id: selectedModel,
    name: selectedModel,
    description: "",
  };

  return (
    <header className="h-14 px-4 border-b border-nova-border bg-nova-bg/80 backdrop-blur-md flex items-center justify-between gap-3 shrink-0 z-20">
      <div className="flex items-center gap-2 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileSidebar}
          className="md:hidden inline-flex items-center justify-center w-8 h-8 rounded-lg text-nova-muted hover:text-nova-text hover:bg-nova-elevated transition-colors"
          aria-label="Open navigation"
        >
          <Menu className="w-4 h-4" />
        </button>

        {isSidebarCollapsed && (
          <button
            type="button"
            onClick={onExpandSidebar}
            className="hidden md:inline-flex items-center justify-center w-8 h-8 rounded-lg text-nova-muted hover:text-nova-text hover:bg-nova-elevated transition-colors"
            title="Expand sidebar (Ctrl+B)"
            aria-label="Expand sidebar"
          >
            <PanelLeftOpen className="w-4 h-4" />
          </button>
        )}

        {/* Model Selector */}
        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setModelMenuOpen((v) => !v);
              setExportMenuOpen(false);
            }}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg hover:bg-nova-elevated border border-transparent hover:border-nova-border text-sm font-medium text-nova-text transition-colors"
          >
            <Sparkles className="w-3.5 h-3.5 text-indigo-400" />
            <span>{activeModelObj.name}</span>
            <ChevronDown className="w-3.5 h-3.5 text-nova-muted" />
          </button>

          {modelMenuOpen && (
            <>
              <div
                className="fixed inset-0 z-20"
                onClick={() => setModelMenuOpen(false)}
                aria-hidden="true"
              />
              <div className="absolute left-0 mt-1.5 w-64 rounded-xl bg-nova-surface border border-nova-border shadow-xl p-1.5 z-30">
                <div className="px-2.5 py-1 text-[11px] font-medium uppercase tracking-wider text-nova-muted">
                  AI Model
                </div>
                {models.map((model) => (
                  <button
                    key={model.id}
                    type="button"
                    onClick={() => {
                      onSelectModel(model.id);
                      setModelMenuOpen(false);
                    }}
                    className={`w-full text-left px-2.5 py-2 rounded-lg transition-colors ${
                      model.id === selectedModel
                        ? "bg-indigo-500/15 text-nova-text"
                        : "hover:bg-nova-elevated text-nova-text"
                    }`}
                  >
                    <div className="text-xs font-medium">{model.name}</div>
                    {model.description && (
                      <div className="text-[11px] text-nova-muted mt-0.5">{model.description}</div>
                    )}
                  </button>
                ))}
              </div>
            </>
          )}
        </div>

        {activeConversation && (
          <span className="hidden sm:inline-block text-xs text-nova-muted truncate max-w-[260px] border-l border-nova-border pl-2.5">
            {activeConversation.title}
          </span>
        )}
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-2 shrink-0">
        {backendOnline === false && (
          <span
            className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] bg-amber-500/10 text-amber-400 border border-amber-500/20"
            title="Start the FastAPI backend on port 8000 to enable live AI & persistence."
          >
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
            API Offline
          </span>
        )}

        <button
          type="button"
          onClick={onOpenDocuments}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-nova-surface hover:bg-nova-elevated border border-nova-border text-xs font-medium text-nova-text transition-colors"
          title="Manage uploaded documents"
        >
          <FileText className="w-3.5 h-3.5 text-nova-muted" />
          <span className="hidden sm:inline">Docs</span>
          {documentsCount > 0 && (
            <span className="text-[11px] text-indigo-400 font-semibold">{documentsCount}</span>
          )}
        </button>

        {activeConversation && (
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setExportMenuOpen((v) => !v);
                setModelMenuOpen(false);
              }}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-nova-surface hover:bg-nova-elevated border border-nova-border text-xs font-medium text-nova-text transition-colors"
              title="Export conversation"
            >
              <Download className="w-3.5 h-3.5 text-nova-muted" />
              <span className="hidden sm:inline">Export</span>
            </button>

            {exportMenuOpen && (
              <>
                <div
                  className="fixed inset-0 z-20"
                  onClick={() => setExportMenuOpen(false)}
                  aria-hidden="true"
                />
                <div className="absolute right-0 mt-1.5 w-44 rounded-xl bg-nova-surface border border-nova-border shadow-xl p-1.5 z-30">
                  <button
                    type="button"
                    onClick={() => {
                      setExportMenuOpen(false);
                      onExport("markdown");
                    }}
                    className="w-full text-left px-2.5 py-1.5 rounded-lg text-xs text-nova-text hover:bg-nova-elevated"
                  >
                    Export as Markdown (.md)
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setExportMenuOpen(false);
                      onExport("json");
                    }}
                    className="w-full text-left px-2.5 py-1.5 rounded-lg text-xs text-nova-text hover:bg-nova-elevated"
                  >
                    Export as JSON (.json)
                  </button>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </header>
  );
}
