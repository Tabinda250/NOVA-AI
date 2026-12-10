"use client";

import React from "react";

interface NovaLogoProps {
  size?: "sm" | "md" | "lg";
  showWordmark?: boolean;
}

export function NovaLogo({ size = "md", showWordmark = true }: NovaLogoProps) {
  const iconDims = size === "sm" ? "w-6 h-6" : size === "lg" ? "w-10 h-10" : "w-7 h-7";
  const textSize = size === "sm" ? "text-sm" : size === "lg" ? "text-xl" : "text-[15px]";

  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <div
        className={`${iconDims} rounded-lg bg-gradient-to-br from-indigo-500/20 via-slate-500/10 to-transparent border border-nova-border flex items-center justify-center shrink-0`}
        aria-hidden="true"
      >
        <svg viewBox="0 0 24 24" className="w-4 h-4 text-indigo-400" fill="none">
          <path
            d="M12 2.5L14.6 9.4L21.5 12L14.6 14.6L12 21.5L9.4 14.6L2.5 12L9.4 9.4L12 2.5Z"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinejoin="round"
          />
          <circle cx="12" cy="12" r="2.2" fill="currentColor" />
        </svg>
      </div>
      {showWordmark && (
        <span className={`${textSize} font-semibold tracking-tight text-nova-text`}>
          NOVA <span className="font-normal text-nova-muted">AI</span>
        </span>
      )}
    </div>
  );
}
