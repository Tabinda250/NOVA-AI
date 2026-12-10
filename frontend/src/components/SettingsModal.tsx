"use client";

import React, { useEffect, useState } from "react";
import { Keyboard, Loader2, Moon, Sliders, Sun, Volume2, X } from "lucide-react";
import type { ModelInfo, ResponseStyle, ThemeMode, UserPreferences, VoiceName } from "@/types";

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  preferences: UserPreferences;
  models: ModelInfo[];
  onSave: (updated: UserPreferences) => Promise<void>;
}

type SettingsTab = "general" | "ai" | "voice" | "shortcuts";

const RESPONSE_STYLES: { id: ResponseStyle; label: string; hint: string }[] = [
  { id: "balanced", label: "Balanced", hint: "Clear and thorough without unnecessary filler" },
  { id: "concise", label: "Concise", hint: "Short, direct answers focused on the essentials" },
  { id: "detailed", label: "Detailed", hint: "Comprehensive explanations with examples" },
  { id: "technical", label: "Technical", hint: "Precise engineering terminology and code focus" },
];

const VOICES: VoiceName[] = ["nova", "alloy", "echo", "fable", "onyx", "shimmer"];

export function SettingsModal({
  isOpen,
  onClose,
  preferences,
  models,
  onSave,
}: SettingsModalProps) {
  const [tab, setTab] = useState<SettingsTab>("general");
  const [draft, setDraft] = useState<UserPreferences>(preferences);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setDraft(preferences);
  }, [preferences, isOpen]);

  if (!isOpen) return null;

  const handleSave = async () => {
    setSaving(true);
    try {
      await onSave(draft);
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/65 backdrop-blur-sm">
      <div className="w-full max-w-2xl rounded-2xl bg-nova-surface border border-nova-border shadow-2xl overflow-hidden flex flex-col max-h-[88vh]">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-nova-border">
          <h2 className="text-base font-semibold text-nova-text">Preferences & Personalization</h2>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-nova-muted hover:text-nova-text hover:bg-nova-elevated transition-colors"
            aria-label="Close settings"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex flex-col sm:flex-row flex-1 min-h-0">
          {/* Tabs */}
          <nav className="sm:w-48 border-b sm:border-b-0 sm:border-r border-nova-border p-2.5 flex sm:flex-col gap-1 overflow-x-auto shrink-0">
            {[
              { id: "general" as const, label: "Appearance", icon: Sun },
              { id: "ai" as const, label: "AI & Instructions", icon: Sliders },
              { id: "voice" as const, label: "Voice & Audio", icon: Volume2 },
              { id: "shortcuts" as const, label: "Shortcuts", icon: Keyboard },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setTab(item.id)}
                  className={`flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium whitespace-nowrap transition-colors ${
                    tab === item.id
                      ? "bg-nova-elevated text-nova-text"
                      : "text-nova-muted hover:text-nova-text hover:bg-nova-elevated/50"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Content */}
          <div className="flex-1 overflow-y-auto p-5 space-y-5">
            {tab === "general" && (
              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-nova-text mb-2">Theme</label>
                  <div className="grid grid-cols-2 gap-2.5">
                    {(["dark", "light"] as ThemeMode[]).map((mode) => (
                      <button
                        key={mode}
                        type="button"
                        onClick={() => setDraft({ ...draft, theme: mode })}
                        className={`flex items-center gap-2.5 p-3 rounded-xl border text-xs font-medium transition-colors ${
                          draft.theme === mode
                            ? "border-indigo-500 bg-indigo-500/10 text-nova-text"
                            : "border-nova-border bg-nova-bg text-nova-muted hover:text-nova-text"
                        }`}
                      >
                        {mode === "dark" ? (
                          <Moon className="w-4 h-4 text-indigo-400" />
                        ) : (
                          <Sun className="w-4 h-4 text-amber-400" />
                        )}
                        <span className="capitalize">{mode} Mode</span>
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-nova-text mb-1.5" htmlFor="pref-model">
                    Default AI Model
                  </label>
                  <select
                    id="pref-model"
                    value={draft.default_model}
                    onChange={(e) => setDraft({ ...draft, default_model: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-nova-bg border border-nova-border text-xs text-nova-text focus:outline-none focus:border-indigo-500/50"
                  >
                    {models.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.name} ({m.id})
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            )}

            {tab === "ai" && (
              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-nova-text mb-1.5" htmlFor="pref-sys">
                    Custom System Instructions
                  </label>
                  <textarea
                    id="pref-sys"
                    rows={4}
                    value={draft.system_instructions}
                    onChange={(e) => setDraft({ ...draft, system_instructions: e.target.value })}
                    placeholder="e.g., Always explain architectural trade-offs concisely and use TypeScript examples."
                    className="w-full px-3 py-2.5 rounded-xl bg-nova-bg border border-nova-border text-xs text-nova-text placeholder:text-nova-muted focus:outline-none focus:border-indigo-500/50"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-nova-text mb-2">
                    Response Style
                  </label>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {RESPONSE_STYLES.map((style) => (
                      <button
                        key={style.id}
                        type="button"
                        onClick={() => setDraft({ ...draft, response_style: style.id })}
                        className={`text-left p-2.5 rounded-xl border transition-colors ${
                          draft.response_style === style.id
                            ? "border-indigo-500 bg-indigo-500/10"
                            : "border-nova-border bg-nova-bg hover:bg-nova-elevated"
                        }`}
                      >
                        <div className="text-xs font-medium text-nova-text">{style.label}</div>
                        <div className="text-[11px] text-nova-muted mt-0.5">{style.hint}</div>
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <span className="font-medium text-nova-text">Creativity (Temperature)</span>
                    <span className="font-mono text-nova-muted">{draft.temperature.toFixed(1)}</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.1"
                    value={draft.temperature}
                    onChange={(e) => setDraft({ ...draft, temperature: parseFloat(e.target.value) })}
                    className="w-full accent-indigo-500"
                  />
                </div>
              </div>
            )}

            {tab === "voice" && (
              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-nova-text mb-1.5" htmlFor="pref-voice">
                    Text-to-Speech Voice
                  </label>
                  <select
                    id="pref-voice"
                    value={draft.voice_name}
                    onChange={(e) => setDraft({ ...draft, voice_name: e.target.value as VoiceName })}
                    className="w-full px-3 py-2 rounded-xl bg-nova-bg border border-nova-border text-xs text-nova-text focus:outline-none focus:border-indigo-500/50 capitalize"
                  >
                    {VOICES.map((voice) => (
                      <option key={voice} value={voice}>
                        {voice}
                      </option>
                    ))}
                  </select>
                </div>

                <label className="flex items-center justify-between p-3 rounded-xl bg-nova-bg border border-nova-border cursor-pointer">
                  <div>
                    <div className="text-xs font-medium text-nova-text">Auto-speak responses</div>
                    <div className="text-[11px] text-nova-muted">
                      Automatically read assistant replies aloud when streaming finishes
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={draft.auto_speak}
                    onChange={(e) => setDraft({ ...draft, auto_speak: e.target.checked })}
                    className="w-4 h-4 accent-indigo-500"
                  />
                </label>
              </div>
            )}

            {tab === "shortcuts" && (
              <div className="space-y-2 text-xs">
                {[
                  { action: "New conversation", keys: "Ctrl + Shift + O" },
                  { action: "Search conversations", keys: "Ctrl + K" },
                  { action: "Toggle sidebar", keys: "Ctrl + B" },
                  { action: "Open settings", keys: "Ctrl + ," },
                  { action: "Send message", keys: "Enter" },
                  { action: "New line in message", keys: "Shift + Enter" },
                ].map((item) => (
                  <div
                    key={item.action}
                    className="flex items-center justify-between py-2 px-3 rounded-lg bg-nova-bg border border-nova-border"
                  >
                    <span className="text-nova-text">{item.action}</span>
                    <kbd className="px-2 py-0.5 rounded bg-nova-surface border border-nova-border font-mono text-[11px] text-nova-muted">
                      {item.keys}
                    </kbd>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between px-5 py-3.5 border-t border-nova-border bg-nova-bg/40">
          <span className="text-[11px] text-nova-muted">
            Preferences save automatically to your NOVA workspace.
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-1.5 rounded-lg text-xs text-nova-muted hover:text-nova-text hover:bg-nova-elevated transition-colors"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => void handleSave()}
              disabled={saving}
              className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-indigo-500 hover:bg-indigo-400 disabled:opacity-60 text-xs font-medium text-white transition-colors"
            >
              {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              <span>Save Changes</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
