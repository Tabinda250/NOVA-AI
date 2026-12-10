"use client";

import React, { useState } from "react";
import {
  Check,
  FileText,
  MessageSquarePlus,
  Moon,
  PanelLeftClose,
  Pencil,
  Pin,
  PinOff,
  Search,
  Settings,
  Sparkles,
  Sun,
  Trash2,
  X,
} from "lucide-react";
import { NovaLogo } from "./NovaLogo";
import { groupConversationsByDate } from "@/lib/dateGroups";
import type { Conversation, ThemeMode } from "@/types";

interface SidebarProps {
  conversations: Conversation[];
  activeConversationId: string | null;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
  isMobileOpen: boolean;
  onCloseMobile: () => void;
  onNewChat: () => void;
  onSelectConversation: (id: string) => void;
  onRenameConversation: (id: string, title: string) => Promise<void>;
  onTogglePinConversation: (id: string, pinned: boolean) => Promise<void>;
  onDeleteConversation: (id: string) => Promise<void>;
  onOpenDocuments: () => void;
  documentsCount: number;
  onOpenSettings: () => void;
  theme: ThemeMode;
  onToggleTheme: () => void;
  searchInputRef: React.RefObject<HTMLInputElement | null>;
}

export function Sidebar({
  conversations,
  activeConversationId,
  searchQuery,
  onSearchChange,
  isCollapsed,
  onToggleCollapse,
  isMobileOpen,
  onCloseMobile,
  onNewChat,
  onSelectConversation,
  onRenameConversation,
  onTogglePinConversation,
  onDeleteConversation,
  onOpenDocuments,
  documentsCount,
  onOpenSettings,
  theme,
  onToggleTheme,
  searchInputRef,
}: SidebarProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const groups = groupConversationsByDate(conversations);

  const startRename = (conv: Conversation) => {
    setEditingId(conv.id);
    setEditingTitle(conv.title);
    setConfirmDeleteId(null);
  };

  const commitRename = async (id: string) => {
    const trimmed = editingTitle.trim();
    setEditingId(null);
    if (!trimmed) return;
    await onRenameConversation(id, trimmed);
  };

  const sidebarContent = (
    <aside className="flex flex-col h-full w-[272px] bg-nova-surface border-r border-nova-border select-none">
      {/* Top Branding + Collapse */}
      <div className="flex items-center justify-between px-4 h-14 border-b border-nova-border shrink-0">
        <NovaLogo size="md" />
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden md:inline-flex items-center justify-center w-8 h-8 rounded-lg text-nova-muted hover:text-nova-text hover:bg-nova-elevated transition-colors"
            title="Collapse sidebar (Ctrl+B)"
            aria-label="Collapse sidebar"
          >
            <PanelLeftClose className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={onCloseMobile}
            className="md:hidden inline-flex items-center justify-center w-8 h-8 rounded-lg text-nova-muted hover:text-nova-text hover:bg-nova-elevated transition-colors"
            aria-label="Close sidebar"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* New Chat + Search */}
      <div className="p-3 space-y-2.5 shrink-0">
        <button
          type="button"
          onClick={() => {
            onNewChat();
            onCloseMobile();
          }}
          className="w-full flex items-center justify-between px-3 py-2 rounded-xl bg-nova-elevated hover:bg-indigo-500/10 border border-nova-border hover:border-indigo-500/30 text-sm font-medium text-nova-text transition-colors"
        >
          <span className="inline-flex items-center gap-2">
            <MessageSquarePlus className="w-4 h-4 text-indigo-400" />
            New Chat
          </span>
          <kbd className="text-[10px] font-mono text-nova-muted px-1.5 py-0.5 rounded bg-nova-surface border border-nova-border">
            Ctrl+Shift+O
          </kbd>
        </button>

        <div className="relative">
          <Search className="w-3.5 h-3.5 text-nova-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            ref={searchInputRef}
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search conversations..."
            aria-label="Search conversations"
            className="w-full pl-8 pr-7 py-1.5 rounded-lg bg-nova-bg border border-nova-border text-xs text-nova-text placeholder:text-nova-muted focus:outline-none focus:border-indigo-500/50 transition-colors"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => onSearchChange("")}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-nova-muted hover:text-nova-text"
              aria-label="Clear search"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Conversation History */}
      <div className="flex-1 overflow-y-auto px-2.5 py-1 space-y-4">
        {groups.length === 0 ? (
          <div className="px-3 py-6 text-center text-xs text-nova-muted">
            {searchQuery.trim()
              ? "No conversations match your search."
              : "No conversations yet. Start a new chat above."}
          </div>
        ) : (
          groups.map((group) => (
            <div key={group.label} className="space-y-1">
              <div className="px-2.5 py-1 text-[11px] font-medium uppercase tracking-wider text-nova-muted/80">
                {group.label}
              </div>
              {group.items.map((conv) => {
                const isActive = conv.id === activeConversationId;
                const isEditing = editingId === conv.id;
                const isConfirmingDelete = confirmDeleteId === conv.id;

                return (
                  <div
                    key={conv.id}
                    className={`group relative flex items-center gap-1.5 px-2.5 py-2 rounded-lg text-sm transition-colors ${
                      isActive
                        ? "bg-nova-elevated text-nova-text border border-nova-border"
                        : "text-nova-muted hover:text-nova-text hover:bg-nova-elevated/60 border border-transparent"
                    }`}
                  >
                    {isEditing ? (
                      <form
                        className="flex-1 flex items-center gap-1"
                        onSubmit={(e) => {
                          e.preventDefault();
                          void commitRename(conv.id);
                        }}
                      >
                        <input
                          autoFocus
                          value={editingTitle}
                          onChange={(e) => setEditingTitle(e.target.value)}
                          onBlur={() => void commitRename(conv.id)}
                          onKeyDown={(e) => {
                            if (e.key === "Escape") setEditingId(null);
                          }}
                          className="w-full bg-nova-bg border border-indigo-500/50 rounded px-2 py-0.5 text-xs text-nova-text focus:outline-none"
                        />
                        <button
                          type="submit"
                          className="p-1 text-emerald-400 hover:text-emerald-300"
                          aria-label="Save title"
                        >
                          <Check className="w-3.5 h-3.5" />
                        </button>
                      </form>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={() => {
                            onSelectConversation(conv.id);
                            onCloseMobile();
                          }}
                          className="flex-1 text-left truncate text-[13px] leading-snug"
                          title={conv.title}
                        >
                          {conv.title || "Untitled conversation"}
                        </button>

                        {isConfirmingDelete ? (
                          <div className="flex items-center gap-1 shrink-0">
                            <button
                              type="button"
                              onClick={() => {
                                setConfirmDeleteId(null);
                                void onDeleteConversation(conv.id);
                              }}
                              className="px-1.5 py-0.5 rounded bg-red-500/20 text-red-400 hover:bg-red-500/30 text-[11px] font-medium"
                            >
                              Delete
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(null)}
                              className="p-0.5 text-nova-muted hover:text-nova-text"
                              aria-label="Cancel delete"
                            >
                              <X className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ) : (
                          <div className="hidden group-hover:flex items-center gap-0.5 shrink-0">
                            <button
                              type="button"
                              onClick={() => void onTogglePinConversation(conv.id, !conv.is_pinned)}
                              className="p-1 rounded hover:bg-nova-bg text-nova-muted hover:text-nova-text"
                              title={conv.is_pinned ? "Unpin" : "Pin"}
                              aria-label={conv.is_pinned ? "Unpin conversation" : "Pin conversation"}
                            >
                              {conv.is_pinned ? (
                                <PinOff className="w-3.5 h-3.5" />
                              ) : (
                                <Pin className="w-3.5 h-3.5" />
                              )}
                            </button>
                            <button
                              type="button"
                              onClick={() => startRename(conv)}
                              className="p-1 rounded hover:bg-nova-bg text-nova-muted hover:text-nova-text"
                              title="Rename"
                              aria-label="Rename conversation"
                            >
                              <Pencil className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(conv.id)}
                              className="p-1 rounded hover:bg-nova-bg text-nova-muted hover:text-red-400"
                              title="Delete"
                              aria-label="Delete conversation"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          ))
        )}
      </div>

      {/* Bottom Utilities + User Profile */}
      <div className="p-3 border-t border-nova-border space-y-2 shrink-0">
        <button
          type="button"
          onClick={() => {
            onOpenDocuments();
            onCloseMobile();
          }}
          className="w-full flex items-center justify-between px-3 py-2 rounded-lg text-xs font-medium text-nova-muted hover:text-nova-text hover:bg-nova-elevated transition-colors"
        >
          <span className="inline-flex items-center gap-2">
            <FileText className="w-4 h-4" />
            Documents & Knowledge
          </span>
          {documentsCount > 0 && (
            <span className="px-1.5 py-0.5 rounded-full text-[10px] bg-indigo-500/15 text-indigo-400">
              {documentsCount}
            </span>
          )}
        </button>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onToggleTheme}
            className="flex-1 flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg text-xs text-nova-muted hover:text-nova-text hover:bg-nova-elevated transition-colors"
            title="Toggle theme"
          >
            {theme === "dark" ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
            <span>{theme === "dark" ? "Light" : "Dark"}</span>
          </button>
          <button
            type="button"
            onClick={() => {
              onOpenSettings();
              onCloseMobile();
            }}
            className="flex-1 flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg text-xs text-nova-muted hover:text-nova-text hover:bg-nova-elevated transition-colors"
            title="Settings (Ctrl+,)"
          >
            <Settings className="w-3.5 h-3.5" />
            <span>Settings</span>
          </button>
        </div>

        {/* Workspace Footer */}
        <div className="flex items-center gap-2.5 pt-1.5 border-t border-nova-border">
          <div className="w-8 h-8 rounded-full bg-indigo-500/20 border border-indigo-500/30 flex items-center justify-center text-indigo-300 shrink-0">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <div className="min-w-0">
            <div className="text-xs font-medium text-nova-text truncate">NOVA Workspace</div>
            <div className="text-[11px] text-nova-muted truncate">Direct guest access</div>
          </div>
        </div>
      </div>
    </aside>
  );

  return (
    <>
      {/* Desktop Collapsible Sidebar */}
      {!isCollapsed && <div className="hidden md:block h-full shrink-0">{sidebarContent}</div>}

      {/* Mobile Slide-Over Drawer */}
      {isMobileOpen && (
        <div className="md:hidden fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 h-full">{sidebarContent}</div>
        </div>
      )}
    </>
  );
}
