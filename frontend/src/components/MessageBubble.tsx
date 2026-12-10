"use client";

import React, { useState } from "react";
import {
  Check,
  Copy,
  FileText,
  RotateCcw,
  Square,
  ThumbsDown,
  ThumbsUp,
  Volume2,
} from "lucide-react";
import { MarkdownRenderer } from "./MarkdownRenderer";
import { NovaLogo } from "./NovaLogo";
import type { Message, MessageFeedback } from "@/types";

interface MessageBubbleProps {
  message: Message;
  isLastAssistant: boolean;
  isStreaming: boolean;
  isSpeakingThis: boolean;
  onCopy: (content: string) => Promise<void>;
  onRegenerate: () => void;
  onFeedback: (messageId: string, feedback: MessageFeedback) => void;
  onToggleSpeak: (message: Message) => void;
}

export function MessageBubble({
  message,
  isLastAssistant,
  isStreaming,
  isSpeakingThis,
  onCopy,
  onRegenerate,
  onFeedback,
  onToggleSpeak,
}: MessageBubbleProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await onCopy(message.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] sm:max-w-[75%] space-y-2">
          {message.attachments_meta && message.attachments_meta.length > 0 && (
            <div className="flex flex-wrap justify-end gap-1.5">
              {message.attachments_meta.map((att) => (
                <span
                  key={att.document_id}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-nova-surface border border-nova-border text-xs text-nova-muted"
                >
                  <FileText className="w-3.5 h-3.5 text-indigo-400" />
                  <span className="truncate max-w-[180px]">{att.filename}</span>
                </span>
              ))}
            </div>
          )}
          <div className="px-4 py-3 rounded-2xl rounded-tr-sm bg-nova-elevated border border-nova-border text-sm text-nova-text whitespace-pre-wrap leading-relaxed">
            {message.content}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-3.5 group">
      <div className="pt-0.5 shrink-0">
        <NovaLogo size="sm" showWordmark={false} />
      </div>

      <div className="flex-1 min-w-0 space-y-2">
        {message.content ? (
          <MarkdownRenderer content={message.content} />
        ) : (
          <div className="flex items-center gap-1.5 py-2 text-xs text-nova-muted" aria-label="Generating response">
            <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-pulse" />
            <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-pulse [animation-delay:150ms]" />
            <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-pulse [animation-delay:300ms]" />
            <span className="ml-1">Thinking...</span>
          </div>
        )}

        {!isStreaming && message.content && (
          <div className="flex items-center gap-1 pt-0.5 text-nova-muted">
            <button
              type="button"
              onClick={() => void handleCopy()}
              className="inline-flex items-center gap-1 px-2 py-1 rounded-md hover:bg-nova-elevated hover:text-nova-text text-xs transition-colors"
              title="Copy response"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
              <span>{copied ? "Copied" : "Copy"}</span>
            </button>

            {isLastAssistant && (
              <button
                type="button"
                onClick={onRegenerate}
                className="inline-flex items-center gap-1 px-2 py-1 rounded-md hover:bg-nova-elevated hover:text-nova-text text-xs transition-colors"
                title="Regenerate response"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Regenerate</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => onToggleSpeak(message)}
              className={`inline-flex items-center gap-1 px-2 py-1 rounded-md hover:bg-nova-elevated text-xs transition-colors ${
                isSpeakingThis ? "text-indigo-400" : "hover:text-nova-text"
              }`}
              title={isSpeakingThis ? "Stop reading aloud" : "Read aloud"}
            >
              {isSpeakingThis ? <Square className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5" />}
              <span>{isSpeakingThis ? "Stop" : "Speak"}</span>
            </button>

            <div className="flex items-center gap-0.5 ml-1 border-l border-nova-border pl-1.5">
              <button
                type="button"
                onClick={() =>
                  onFeedback(message.id, message.feedback === "up" ? null : "up")
                }
                className={`p-1.5 rounded-md hover:bg-nova-elevated transition-colors ${
                  message.feedback === "up" ? "text-emerald-400" : "hover:text-nova-text"
                }`}
                title="Helpful"
                aria-label="Thumbs up"
              >
                <ThumbsUp className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() =>
                  onFeedback(message.id, message.feedback === "down" ? null : "down")
                }
                className={`p-1.5 rounded-md hover:bg-nova-elevated transition-colors ${
                  message.feedback === "down" ? "text-red-400" : "hover:text-nova-text"
                }`}
                title="Not helpful"
                aria-label="Thumbs down"
              >
                <ThumbsDown className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
