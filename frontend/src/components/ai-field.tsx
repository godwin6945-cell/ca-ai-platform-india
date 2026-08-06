"use client"

/**
 * Shared AI vs Human content visual distinction.
 * Required by Prompt 4 spec: "AI-extracted content must be visually distinguished
 * from human-entered/corrected content at all times."
 * All later screens MUST reuse this component/class.
 */

import React from "react"
import { cn } from "@/lib/utils"
import { Bot, UserCheck } from "lucide-react"

interface AIFieldBadgeProps {
  confidence: number
  threshold?: number
}

/** Confidence badge shown on every extracted field */
export function AIConfidenceBadge({ confidence, threshold = 0.85 }: AIFieldBadgeProps) {
  const pct = Math.round(confidence * 100)
  const isLow = confidence < threshold

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold border",
        isLow
          ? "bg-amber-950/60 text-amber-400 border-amber-700"
          : "bg-emerald-950/60 text-emerald-400 border-emerald-800"
      )}
      title={`AI confidence: ${pct}%${isLow ? " — below threshold, review required" : ""}`}
    >
      <Bot className="h-2.5 w-2.5" />
      {pct}%
    </span>
  )
}

/** Tag shown when a field value was corrected by a human */
export function HumanCorrectedBadge() {
  return (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-blue-950/60 text-blue-400 border border-blue-700">
      <UserCheck className="h-2.5 w-2.5" />
      Corrected
    </span>
  )
}

/**
 * Wrapper that visually distinguishes AI-extracted from human-corrected values.
 * Apply to every field on every screen.
 */
interface AIFieldWrapperProps {
  confidence: number
  isHumanCorrected?: boolean
  threshold?: number
  children: React.ReactNode
  className?: string
}

export function AIFieldWrapper({
  confidence,
  isHumanCorrected = false,
  threshold = 0.85,
  children,
  className,
}: AIFieldWrapperProps) {
  const isLow = !isHumanCorrected && confidence < threshold
  return (
    <div
      className={cn(
        "relative rounded-lg border transition-colors",
        isHumanCorrected
          ? "border-blue-600/40 bg-blue-950/20"
          : isLow
          ? "border-amber-600/40 bg-amber-950/20"
          : "border-slate-700/50 bg-transparent",
        className
      )}
    >
      {children}
      <div className="absolute top-1.5 right-1.5 flex gap-1">
        {isHumanCorrected ? (
          <HumanCorrectedBadge />
        ) : (
          <AIConfidenceBadge confidence={confidence} threshold={threshold} />
        )}
      </div>
    </div>
  )
}
