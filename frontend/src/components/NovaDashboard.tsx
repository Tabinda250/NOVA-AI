"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, ArrowDown, Pause, Play, Square, Volume2, X } from "lucide-react";
import { Sidebar } from "./Sidebar";
import { ChatHeader } from "./ChatHeader";
import { WelcomeScreen } from "./WelcomeScreen";
import { MessageBubble } from "./MessageBubble";
import { ChatComposer } from "./ChatComposer";
import { SettingsModal } from "./SettingsModal";
import { DocumentsModal } from "./DocumentsModal";
import { api, ApiError, getOrCreateGuestId } from "@/lib/api";
import { streamChatEndpoint } from "@/lib/sse";
import { API_BASE_URL } from "@/lib/config";
import type {
  Conversation,
  DocumentItem,
  Message,
  ModelInfo,
  ThemeMode,
  UserPreferences,
} from "@/types";

const DEFAULT_MODELS: ModelInfo[] = [
  {
    id: "openai/gpt-oss-120b",
    name: "GPT-OSS 120B (Groq)",
    description: "Groq free-tier flagship 120B reasoning & general assistant",
  },
  {
    id: "openai/gpt-oss-20b",
    name: "GPT-OSS 20B (Groq)",
    description: "Groq free-tier ultra-fast 20B everyday model",
  },
  {
    id: "qwen/qwen3.8-27b",
    name: "Qwen 3.8 27B (Groq)",
    description: "Groq free-tier 27B coding, math & multilingual model",
  },
];

const DEFAULT_PREFERENCES: UserPreferences = {
  theme: "dark",
  default_model: "openai/gpt-oss-120b",
  system_instructions: "",
  temperature: 0.7,
  response_style: "balanced",
  voice_name: "nova",
  auto_speak: false,
};

export function NovaDashboard() {
  const [preferences, setPreferences] = useState<UserPreferences>(DEFAULT_PREFERENCES);
  const [models, setModels] = useState<ModelInfo[]>(DEFAULT_MODELS);
  const [selectedModel, setSelectedModel] = useState<string>(DEFAULT_PREFERENCES.default_model);

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [searchQuery, setSearchQuery] = useState("");

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [attachedDocs, setAttachedDocs] = useState<DocumentItem[]>([]);

  const [composerValue, setComposerValue] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [speakingMessageId, setSpeakingMessageId] = useState<string | null>(null);
  const [isAudioPaused, setIsAudioPaused] = useState(false);
  const [audioProgress, setAudioProgress] = useState(0);
  const [audioDuration, setAudioDuration] = useState(0);

  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isDocumentsOpen, setIsDocumentsOpen] = useState(false);

  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [bannerError, setBannerError] = useState<string | null>(null);
  const [showScrollBottom, setShowScrollBottom] = useState(false);

  const abortControllerRef = useRef<AbortController | null>(null);
  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const audioPlayerRef = useRef<HTMLAudioElement | null>(null);
  const activeConversationIdRef = useRef<string | null>(null);

  useEffect(() => {
    activeConversationIdRef.current = activeConversationId;
  }, [activeConversationId]);

  const applyThemeToDom = useCallback((theme: ThemeMode) => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    window.localStorage.setItem("nova_theme", theme);
  }, []);

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("nova_theme");
    if (savedTheme === "light" || savedTheme === "dark") {
      setPreferences((prev) => ({ ...prev, theme: savedTheme }));
      applyThemeToDom(savedTheme);
    } else {
      applyThemeToDom("dark");
    }
  }, [applyThemeToDom]);

  const loadWorkspaceData = useCallback(async () => {
    try {
      await api.health();
      setBackendOnline(true);
    } catch {
      setBackendOnline(false);
      return;
    }

    let availableModels = DEFAULT_MODELS;
    let activeDefaultModel = DEFAULT_PREFERENCES.default_model;
    try {
      const modelRes = await api.listModels();
      if (modelRes.models.length > 0) {
        availableModels = modelRes.models;
        activeDefaultModel = modelRes.default_model;
        setModels(modelRes.models);
      }
    } catch {
      // keep fallback display models
    }

    try {
      const [prefs, convs, docs] = await Promise.all([
        api.getPreferences().catch(() => ({ ...DEFAULT_PREFERENCES, default_model: activeDefaultModel })),
        api.listConversations().catch(() => []),
        api.listDocuments().catch(() => []),
      ]);
      const validIds = new Set(availableModels.map((m) => m.id));
      const resolvedModel = validIds.has(prefs.default_model)
        ? prefs.default_model
        : activeDefaultModel;
      setPreferences({ ...prefs, default_model: resolvedModel });
      setSelectedModel(resolvedModel);
      applyThemeToDom(prefs.theme);
      setConversations(convs);
      setDocuments(docs);
    } catch {
      // workspace stays ready with local defaults
    }
  }, [applyThemeToDom]);

  useEffect(() => {
    void loadWorkspaceData();
  }, [loadWorkspaceData]);

  // Search conversations via backend
  useEffect(() => {
    if (!backendOnline) return;
    const timer = setTimeout(() => {
      void api
        .listConversations(searchQuery)
        .then(setConversations)
        .catch(() => {
          // keep current list on transient failure
        });
    }, 180);
    return () => clearTimeout(timer);
  }, [searchQuery, backendOnline]);

  // Global keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const isMod = e.ctrlKey || e.metaKey;
      if (!isMod) return;

      if (e.key.toLowerCase() === "b") {
        e.preventDefault();
        setIsSidebarCollapsed((v) => !v);
      } else if (e.key.toLowerCase() === "k") {
        e.preventDefault();
        setIsSidebarCollapsed(false);
        setTimeout(() => searchInputRef.current?.focus(), 40);
      } else if (e.shiftKey && e.key.toLowerCase() === "o") {
        e.preventDefault();
        setActiveConversationId(null);
        setMessages([]);
        setAttachedDocs([]);
      } else if (e.key === ",") {
        e.preventDefault();
        setIsSettingsOpen(true);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  const scrollToBottom = useCallback((behavior: ScrollBehavior = "smooth") => {
    const el = scrollContainerRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior });
  }, []);

  const handleScroll = () => {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    setShowScrollBottom(distanceFromBottom > 120);
  };

  const handleSelectConversation = async (id: string) => {
    if (isStreaming) {
      abortControllerRef.current?.abort();
      setIsStreaming(false);
    }
    setBannerError(null);
    setActiveConversationId(id);
    try {
      const detail = await api.getConversation(id);
      setMessages(detail.messages);
      setSelectedModel(detail.model);
      setTimeout(() => scrollToBottom("auto"), 30);
    } catch (err) {
      setBannerError(err instanceof ApiError ? err.detail : "Failed to load conversation.");
    }
  };

  const handleNewChat = () => {
    if (isStreaming) {
      abortControllerRef.current?.abort();
      setIsStreaming(false);
    }
    setActiveConversationId(null);
    setMessages([]);
    setAttachedDocs([]);
    setBannerError(null);
  };

  const stopAudioPlayback = () => {
    if (audioPlayerRef.current) {
      audioPlayerRef.current.pause();
      audioPlayerRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeakingMessageId(null);
    setIsAudioPaused(false);
    setAudioProgress(0);
    setAudioDuration(0);
  };

  const togglePauseAudio = () => {
    const player = audioPlayerRef.current;
    if (player) {
      if (player.paused) {
        void player.play();
        setIsAudioPaused(false);
      } else {
        player.pause();
        setIsAudioPaused(true);
      }
      return;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window && window.speechSynthesis.speaking) {
      if (window.speechSynthesis.paused) {
        window.speechSynthesis.resume();
        setIsAudioPaused(false);
      } else {
        window.speechSynthesis.pause();
        setIsAudioPaused(true);
      }
    }
  };

  const speakWithBrowserFallback = (message: Message) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      return false;
    }
    const cleanText = message.content.replace(/```[\s\S]*?```/g, "Code block omitted.").trim();
    if (!cleanText) return false;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(cleanText);
    utterance.onend = () => stopAudioPlayback();
    utterance.onerror = () => stopAudioPlayback();
    setSpeakingMessageId(message.id);
    setIsAudioPaused(false);
    window.speechSynthesis.speak(utterance);
    return true;
  };

  const handleToggleSpeak = async (message: Message) => {
    if (speakingMessageId === message.id) {
      stopAudioPlayback();
      return;
    }
    stopAudioPlayback();
    setSpeakingMessageId(message.id);
    setIsAudioPaused(false);
    try {
      const audioBlob = await api.synthesizeSpeech(message.content, preferences.voice_name);
      const url = URL.createObjectURL(audioBlob);
      const audio = new Audio(url);
      audioPlayerRef.current = audio;
      audio.onloadedmetadata = () => {
        setAudioDuration(Number.isFinite(audio.duration) ? audio.duration : 0);
      };
      audio.ontimeupdate = () => {
        setAudioProgress(audio.currentTime);
      };
      audio.onended = () => {
        URL.revokeObjectURL(url);
        stopAudioPlayback();
      };
      audio.onerror = () => {
        URL.revokeObjectURL(url);
        stopAudioPlayback();
      };
      await audio.play();
    } catch (err) {
      if (err instanceof ApiError && err.status === 503 && speakWithBrowserFallback(message)) {
        return;
      }
      stopAudioPlayback();
      setBannerError(err instanceof ApiError ? err.detail : "Text-to-speech failed.");
    }
  };

  const sendMessageContent = async (rawContent: string) => {
    const content = rawContent.trim();
    if (!content || isStreaming) return;

    setBannerError(null);
    let conversationId = activeConversationIdRef.current;

    try {
      if (!conversationId) {
        const created = await api.createConversation({
          title: content.slice(0, 48),
          model: selectedModel,
        });
        conversationId = created.id;
        setActiveConversationId(created.id);
        setConversations((prev) => [created, ...prev]);
      }
    } catch (err) {
      setBannerError(err instanceof ApiError ? err.detail : "Could not create conversation.");
      return;
    }

    const tempUserId = `temp-user-${Date.now()}`;
    const tempAssistantId = `temp-assistant-${Date.now()}`;
    const currentAttachments = [...attachedDocs];

    setComposerValue("");
    setAttachedDocs([]);
    setMessages((prev) => [
      ...prev,
      {
        id: tempUserId,
        conversation_id: conversationId,
        role: "user",
        content,
        attachments_meta: currentAttachments.map((d) => ({
          document_id: d.id,
          filename: d.filename,
          mime_type: d.mime_type,
        })),
        created_at: new Date().toISOString(),
      },
      {
        id: tempAssistantId,
        conversation_id: conversationId,
        role: "assistant",
        content: "",
        model: selectedModel,
        created_at: new Date().toISOString(),
        isStreaming: true,
      },
    ]);
    setTimeout(() => scrollToBottom("smooth"), 20);

    const controller = new AbortController();
    abortControllerRef.current = controller;
    setIsStreaming(true);

    let finalAssistantText = "";
    let finalAssistantId = tempAssistantId;

    try {
      await streamChatEndpoint(
        `/conversations/${conversationId}/messages/stream`,
        {
          content,
          model: selectedModel,
          document_ids: currentAttachments.map((d) => d.id),
        },
        {
          onStart: ({ user_message_id, assistant_message_id }) => {
            if (assistant_message_id) finalAssistantId = assistant_message_id;
            setMessages((prev) =>
              prev.map((m) => {
                if (m.id === tempUserId && user_message_id) return { ...m, id: user_message_id };
                if (m.id === tempAssistantId && assistant_message_id)
                  return { ...m, id: assistant_message_id };
                return m;
              }),
            );
          },
          onToken: (delta) => {
            finalAssistantText += delta;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === finalAssistantId || m.id === tempAssistantId
                  ? { ...m, content: m.content + delta }
                  : m,
              ),
            );
            scrollToBottom("auto");
          },
          onTitle: (title) => {
            setConversations((prev) =>
              prev.map((c) => (c.id === conversationId ? { ...c, title } : c)),
            );
          },
          onDone: ({ message_id }) => {
            if (message_id) finalAssistantId = message_id;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === finalAssistantId || m.id === tempAssistantId
                  ? { ...m, id: finalAssistantId, isStreaming: false }
                  : m,
              ),
            );
          },
          onError: (errMsg) => {
            setBannerError(errMsg);
          },
        },
        controller.signal,
      );

      // Refresh conversation ordering
      void api.listConversations(searchQuery).then(setConversations).catch(() => {});

      if (preferences.auto_speak && finalAssistantText.trim()) {
        void handleToggleSpeak({
          id: finalAssistantId,
          conversation_id: conversationId,
          role: "assistant",
          content: finalAssistantText,
          created_at: new Date().toISOString(),
        });
      }
    } catch (err) {
      setBannerError(err instanceof ApiError ? err.detail : "Failed to stream AI response.");
      setMessages((prev) =>
        prev.filter((m) => !(m.id === tempAssistantId && m.content.trim() === "")),
      );
    } finally {
      setIsStreaming(false);
      abortControllerRef.current = null;
    }
  };

  const handleRegenerate = async () => {
    const convId = activeConversationIdRef.current;
    if (!convId || isStreaming) return;

    setBannerError(null);
    const tempAssistantId = `temp-regen-${Date.now()}`;
    setMessages((prev) => {
      const trimmed =
        prev.length > 0 && prev[prev.length - 1].role === "assistant"
          ? prev.slice(0, -1)
          : prev;
      return [
        ...trimmed,
        {
          id: tempAssistantId,
          conversation_id: convId,
          role: "assistant",
          content: "",
          model: selectedModel,
          created_at: new Date().toISOString(),
          isStreaming: true,
        },
      ];
    });

    const controller = new AbortController();
    abortControllerRef.current = controller;
    setIsStreaming(true);

    try {
      await streamChatEndpoint(
        `/conversations/${convId}/regenerate`,
        { model: selectedModel },
        {
          onToken: (delta) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === tempAssistantId ? { ...m, content: m.content + delta } : m)),
            );
            scrollToBottom("auto");
          },
          onDone: ({ message_id }) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? { ...m, id: message_id ?? m.id, isStreaming: false }
                  : m,
              ),
            );
          },
          onError: (errMsg) => setBannerError(errMsg),
        },
        controller.signal,
      );
    } catch (err) {
      setBannerError(err instanceof ApiError ? err.detail : "Regenerate failed.");
    } finally {
      setIsStreaming(false);
      abortControllerRef.current = null;
    }
  };

  const handleUploadFiles = async (files: FileList) => {
    setBannerError(null);
    setIsUploading(true);
    try {
      for (const file of Array.from(files)) {
        const uploaded = await api.uploadDocument(file, activeConversationIdRef.current);
        setDocuments((prev) => [uploaded, ...prev]);
        setAttachedDocs((prev) => [...prev, uploaded]);
      }
    } catch (err) {
      setBannerError(err instanceof ApiError ? err.detail : "File upload failed.");
    } finally {
      setIsUploading(false);
    }
  };

  const handleToggleVoiceInput = async () => {
    if (isRecording) {
      mediaRecorderRef.current?.stop();
      setIsRecording(false);
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      audioChunksRef.current = [];

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunksRef.current.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunksRef.current, { type: "audio/webm" });
        if (blob.size === 0) return;
        setIsTranscribing(true);
        try {
          const { text } = await api.transcribeAudio(blob);
          setComposerValue((prev) => (prev ? `${prev} ${text}` : text));
        } catch (err) {
          setBannerError(err instanceof ApiError ? err.detail : "Speech transcription failed.");
        } finally {
          setIsTranscribing(false);
        }
      };

      mediaRecorderRef.current = recorder;
      recorder.start();
      setIsRecording(true);
    } catch {
      setBannerError("Microphone permission denied or unavailable.");
    }
  };

  const handleExport = async (format: "markdown" | "json") => {
    if (!activeConversationId) return;
    try {
      const headers = new Headers({
        "X-Nova-Guest-Id": getOrCreateGuestId(),
      });
      const res = await fetch(`${API_BASE_URL}/conversations/${activeConversationId}/export?format=${format}`, {
        headers,
        credentials: "include",
      });
      if (!res.ok) throw new Error("Export failed");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `nova-chat-${activeConversationId}.${format === "markdown" ? "md" : "json"}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch {
      setBannerError("Failed to export conversation.");
    }
  };

  const handleSavePreferences = async (updated: UserPreferences) => {
    setPreferences(updated);
    setSelectedModel(updated.default_model);
    applyThemeToDom(updated.theme);
    try {
      const saved = await api.updatePreferences(updated);
      setPreferences(saved);
    } catch (err) {
      setBannerError(err instanceof ApiError ? err.detail : "Failed to save preferences.");
    }
  };

  const activeConversation = useMemo(
    () => conversations.find((c) => c.id === activeConversationId) ?? null,
    [conversations, activeConversationId],
  );

  const lastAssistantId = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === "assistant") return messages[i].id;
    }
    return null;
  }, [messages]);

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-nova-bg text-nova-text">
      <Sidebar
        conversations={conversations}
        activeConversationId={activeConversationId}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        isCollapsed={isSidebarCollapsed}
        onToggleCollapse={() => setIsSidebarCollapsed((v) => !v)}
        isMobileOpen={isMobileSidebarOpen}
        onCloseMobile={() => setIsMobileSidebarOpen(false)}
        onNewChat={handleNewChat}
        onSelectConversation={(id) => void handleSelectConversation(id)}
        onRenameConversation={async (id, title) => {
          const updated = await api.updateConversation(id, { title });
          setConversations((prev) => prev.map((c) => (c.id === id ? updated : c)));
        }}
        onTogglePinConversation={async (id, is_pinned) => {
          const updated = await api.updateConversation(id, { is_pinned });
          setConversations((prev) => prev.map((c) => (c.id === id ? updated : c)));
        }}
        onDeleteConversation={async (id) => {
          await api.deleteConversation(id);
          setConversations((prev) => prev.filter((c) => c.id !== id));
          if (activeConversationId === id) {
            handleNewChat();
          }
        }}
        onOpenDocuments={() => setIsDocumentsOpen(true)}
        documentsCount={documents.length}
        onOpenSettings={() => setIsSettingsOpen(true)}
        theme={preferences.theme}
        onToggleTheme={() => {
          const nextTheme: ThemeMode = preferences.theme === "dark" ? "light" : "dark";
          void handleSavePreferences({ ...preferences, theme: nextTheme });
        }}
        searchInputRef={searchInputRef}
      />

      {/* Main Content */}
      <main className="flex-1 flex flex-col min-w-0 h-full relative">
        <ChatHeader
          activeConversation={activeConversation}
          models={models}
          selectedModel={selectedModel}
          onSelectModel={(modelId) => {
            setSelectedModel(modelId);
            if (activeConversationId) {
              void api
                .updateConversation(activeConversationId, { model: modelId })
                .then((updated) =>
                  setConversations((prev) => prev.map((c) => (c.id === updated.id ? updated : c))),
                )
                .catch(() => {});
            }
          }}
          isSidebarCollapsed={isSidebarCollapsed}
          onExpandSidebar={() => setIsSidebarCollapsed(false)}
          onOpenMobileSidebar={() => setIsMobileSidebarOpen(true)}
          onOpenDocuments={() => setIsDocumentsOpen(true)}
          documentsCount={documents.length}
          onExport={(format) => void handleExport(format)}
          backendOnline={backendOnline}
        />

        {bannerError && (
          <div className="mx-4 mt-2 px-3.5 py-2 rounded-xl bg-red-500/10 border border-red-500/25 flex items-center justify-between gap-2 text-xs text-red-400">
            <span className="inline-flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              {bannerError}
            </span>
            <button
              type="button"
              onClick={() => setBannerError(null)}
              className="p-0.5 hover:text-red-300"
              aria-label="Dismiss error"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Messages or Welcome */}
        <div
          ref={scrollContainerRef}
          onScroll={handleScroll}
          className="flex-1 overflow-y-auto relative"
        >
          {messages.length === 0 ? (
            <div className="min-h-full flex flex-col">
              <WelcomeScreen
                onSelectPrompt={(prompt) => {
                  void sendMessageContent(prompt);
                }}
              />
            </div>
          ) : (
            <div className="max-w-3xl mx-auto px-4 py-6 space-y-6">
              {messages.map((message) => (
                <MessageBubble
                  key={message.id}
                  message={message}
                  isLastAssistant={message.id === lastAssistantId}
                  isStreaming={isStreaming && Boolean(message.isStreaming)}
                  isSpeakingThis={speakingMessageId === message.id}
                  onCopy={async (text) => {
                    await navigator.clipboard.writeText(text);
                  }}
                  onRegenerate={() => void handleRegenerate()}
                  onFeedback={(msgId, feedback) => {
                    setMessages((prev) =>
                      prev.map((m) => (m.id === msgId ? { ...m, feedback } : m)),
                    );
                    void api.setMessageFeedback(msgId, feedback).catch(() => {});
                  }}
                  onToggleSpeak={(msg) => void handleToggleSpeak(msg)}
                />
              ))}
            </div>
          )}
        </div>

        {/* Floating Scroll to Bottom */}
        {showScrollBottom && messages.length > 0 && (
          <button
            type="button"
            onClick={() => scrollToBottom("smooth")}
            className="absolute bottom-32 left-1/2 -translate-x-1/2 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-nova-surface border border-nova-border shadow-lg text-xs text-nova-text hover:bg-nova-elevated transition-colors"
            aria-label="Scroll to bottom"
          >
            <ArrowDown className="w-3.5 h-3.5" />
            <span>Scroll to bottom</span>
          </button>
        )}

        {speakingMessageId && (
          <div className="px-4 pt-1 max-w-3xl mx-auto w-full">
            <div className="flex items-center justify-between gap-3 px-3.5 py-2 rounded-xl bg-nova-surface border border-nova-border text-xs">
              <div className="flex items-center gap-2 min-w-0">
                <Volume2 className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
                <span className="text-nova-text font-medium capitalize">
                  Voice: {preferences.voice_name}
                </span>
                <span className="text-nova-muted font-mono text-[11px]">
                  {Math.floor(audioProgress)}s
                  {audioDuration > 0 ? ` / ${Math.floor(audioDuration)}s` : ""}
                </span>
              </div>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={togglePauseAudio}
                  className="p-1.5 rounded-lg hover:bg-nova-elevated text-nova-text transition-colors"
                  aria-label={isAudioPaused ? "Resume speech" : "Pause speech"}
                >
                  {isAudioPaused ? <Play className="w-3.5 h-3.5" /> : <Pause className="w-3.5 h-3.5" />}
                </button>
                <button
                  type="button"
                  onClick={stopAudioPlayback}
                  className="p-1.5 rounded-lg hover:bg-nova-elevated text-nova-muted hover:text-red-400 transition-colors"
                  aria-label="Stop speech"
                >
                  <Square className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>
        )}

        <ChatComposer
          value={composerValue}
          onChange={setComposerValue}
          onSend={() => void sendMessageContent(composerValue)}
          onStop={() => {
            abortControllerRef.current?.abort();
            setIsStreaming(false);
          }}
          isStreaming={isStreaming}
          isUploading={isUploading}
          attachedDocs={attachedDocs}
          onRemoveAttachedDoc={(id) =>
            setAttachedDocs((prev) => prev.filter((doc) => doc.id !== id))
          }
          onUploadFiles={(files) => void handleUploadFiles(files)}
          isRecording={isRecording}
          isTranscribing={isTranscribing}
          onToggleVoiceInput={() => void handleToggleVoiceInput()}
        />
      </main>

      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        preferences={preferences}
        models={models}
        onSave={handleSavePreferences}
      />

      <DocumentsModal
        isOpen={isDocumentsOpen}
        onClose={() => setIsDocumentsOpen(false)}
        documents={documents}
        isUploading={isUploading}
        onUploadFiles={handleUploadFiles}
        onDeleteDocument={async (docId) => {
          await api.deleteDocument(docId);
          setDocuments((prev) => prev.filter((d) => d.id !== docId));
          setAttachedDocs((prev) => prev.filter((d) => d.id !== docId));
        }}
      />
    </div>
  );
}
