"use client";

import React from "react";
import { Code2, FileSearch, Lightbulb, PenLine } from "lucide-react";
import { NovaLogo } from "./NovaLogo";
import { getTimeGreeting } from "@/lib/dateGroups";

interface WelcomeScreenProps {
  onSelectPrompt: (prompt: string) => void;
}

const SUGGESTED_PROMPTS = [
  {
    icon: Code2,
    title: "Architect & debug code",
    prompt: "Review this system design and suggest improvements for latency, security, and maintainability.",
  },
  {
    icon: FileSearch,
    title: "Analyze uploaded documents",
    prompt: "Summarize the key findings, risks, and action items from my uploaded documents.",
  },
  {
    icon: PenLine,
    title: "Draft concise writing",
    prompt: "Help me write a clear, executive-ready project update with milestones and blockers.",
  },
  {
    icon: Lightbulb,
    title: "Explore complex topics",
    prompt: "Explain how retrieval-augmented generation works and when to tune chunk size vs. overlap.",
  },
];

export function WelcomeScreen({ onSelectPrompt }: WelcomeScreenProps) {
  const greeting = getTimeGreeting();

  return (
    <div className="flex-1 flex flex-col items-center justify-center px-4 py-10 max-w-3xl mx-auto w-full">
      <div className="mb-6 flex flex-col items-center text-center space-y-3">
        <NovaLogo size="lg" showWordmark={false} />
        <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-nova-text">
          {greeting}. Welcome to NOVA AI
        </h1>
        <p className="text-sm text-nova-muted max-w-md">
          Ask anything, attach documents for grounded answers, or speak directly with voice input.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full">
        {SUGGESTED_PROMPTS.map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.title}
              type="button"
              onClick={() => onSelectPrompt(item.prompt)}
              className="group text-left p-4 rounded-xl bg-nova-surface hover:bg-nova-elevated border border-nova-border hover:border-indigo-500/35 transition-all"
            >
              <div className="flex items-center gap-2 text-xs font-medium text-nova-text mb-1.5">
                <Icon className="w-4 h-4 text-indigo-400 shrink-0" />
                <span>{item.title}</span>
              </div>
              <p className="text-xs text-nova-muted line-clamp-2 leading-relaxed">{item.prompt}</p>
            </button>
          );
        })}
      </div>
    </div>
  );
}
