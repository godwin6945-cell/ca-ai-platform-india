"use client"

import React, { useState, useCallback } from "react"
import { cn } from "@/lib/utils"
import { AIFieldWrapper } from "@/components/ai-field"
import {
  CheckCircle2, XCircle, AlertTriangle, FileText, Loader2,
  ChevronDown, ChevronUp, Edit3, RotateCcw
} from "lucide-react"

// ─── Types ────────────────────────────────────────────────────────────────────

export type BillStatus =
  | "pending_ocr" | "ocr_complete" | "ocr_failed" | "draft_ready"
  | "approved" | "rejected" | "posting" | "posted" | "post_failed"

interface OcrField {
  key: string
  value: any
  confidence: number
  is_human_corrected: boolean
}

export interface BillRecord {
  id: string
  status: BillStatus
  original_filename?: string
  source: "direct_upload" | "whatsapp"
  low_confidence_fields: string[]
  ocr_fields: OcrField[]
  draft_voucher?: Record<string, any>
  human_corrections?: Record<string, string>
  rejection_reason?: string
  approved_at?: string
}

interface BillCardProps {
  bill: BillRecord
  confidenceThreshold?: number
  onApprove: (billId: string, corrections: Record<string, string>) => Promise<void>
  onReject: (billId: string, reason: string) => Promise<void>
}

// ─── Field display name map ────────────────────────────────────────────────────

const FIELD_LABELS: Record<string, string> = {
  gstin:          "GSTIN",
  vendor_name:    "Vendor Name",
  invoice_number: "Invoice No.",
  invoice_date:   "Invoice Date",
  total_amount:   "Total Amount",
  taxable_amount: "Taxable Amount",
  cgst:           "CGST",
  sgst:           "SGST",
  igst:           "IGST",
  line_items:     "Line Items",
}

// ─── Sub-components ─────────────────────────────────────────────────────────────

function StatusPill({ status }: { status: BillStatus }) {
  const map: Record<BillStatus, { label: string; cls: string }> = {
    pending_ocr:  { label: "Processing…", cls: "bg-slate-800 text-slate-400 border-slate-700" },
    ocr_complete: { label: "OCR Done",    cls: "bg-blue-950 text-blue-400 border-blue-800" },
    ocr_failed:   { label: "OCR Failed",  cls: "bg-red-950 text-red-400 border-red-800" },
    draft_ready:  { label: "Needs Review",cls: "bg-amber-950 text-amber-400 border-amber-800" },
    approved:     { label: "Approved",    cls: "bg-emerald-950 text-emerald-400 border-emerald-800" },
    rejected:     { label: "Rejected",    cls: "bg-red-950 text-red-400 border-red-800" },
    posting:      { label: "Posting…",    cls: "bg-blue-950 text-blue-400 border-blue-800" },
    posted:       { label: "Posted ✓",   cls: "bg-emerald-950 text-emerald-400 border-emerald-800" },
    post_failed:  { label: "Post Failed", cls: "bg-red-950 text-red-400 border-red-800" },
  }
  const { label, cls } = map[status] || { label: status, cls: "" }
  return (
    <span className={cn("text-[11px] font-semibold px-2 py-0.5 rounded-full border", cls)}>
      {label}
    </span>
  )
}

function EditableField({
  field,
  correction,
  threshold,
  onCorrect,
}: {
  field: OcrField
  correction?: string
  threshold: number
  onCorrect: (key: string, val: string) => void
}) {
  const isLow = field.confidence < threshold
  const isCorrected = correction !== undefined
  const displayVal = isCorrected ? correction : (
    typeof field.value === "object" ? JSON.stringify(field.value) : String(field.value ?? "")
  )
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(displayVal)

  const commit = () => {
    onCorrect(field.key, draft)
    setEditing(false)
  }

  return (
    <AIFieldWrapper
      confidence={field.confidence}
      isHumanCorrected={isCorrected}
      threshold={threshold}
      className="p-3 mb-2"
    >
      <div className="pr-14">
        <p className="text-[11px] text-slate-500 font-medium uppercase tracking-wider mb-1">
          {FIELD_LABELS[field.key] || field.key}
        </p>
        {editing ? (
          <div className="flex gap-2 items-center">
            <input
              className="flex-1 bg-slate-900 border border-blue-500 rounded px-2 py-1 text-sm text-slate-100 focus:outline-none"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && commit()}
              autoFocus
            />
            <button
              onClick={commit}
              className="text-[11px] bg-blue-600 text-white px-2 py-1 rounded hover:bg-blue-500"
            >
              Save
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <p className="text-sm text-slate-100 font-medium truncate">{displayVal || "—"}</p>
            {/* Low-confidence fields are editable; touch-friendly tap target */}
            {(isLow || isCorrected) && (
              <button
                onClick={() => { setDraft(displayVal); setEditing(true) }}
                className="p-1 rounded text-slate-400 hover:text-blue-400 active:scale-90 transition-transform"
                title="Edit field"
                aria-label={`Edit ${FIELD_LABELS[field.key] || field.key}`}
              >
                <Edit3 className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        )}
      </div>
    </AIFieldWrapper>
  )
}

// ─── Main Bill Card ─────────────────────────────────────────────────────────────

export function BillCard({
  bill,
  confidenceThreshold = 0.85,
  onApprove,
  onReject,
}: BillCardProps) {
  const [corrections, setCorrections] = useState<Record<string, string>>(bill.human_corrections || {})
  const [rejecting, setRejecting] = useState(false)
  const [rejectReason, setRejectReason] = useState("")
  const [expanded, setExpanded] = useState(true)
  const [loading, setLoading] = useState<"approve" | "reject" | null>(null)

  const hasLowConf = bill.low_confidence_fields.length > 0
  const isActionable = bill.status === "draft_ready" || bill.status === "ocr_complete"

  const handleCorrect = useCallback((key: string, val: string) => {
    setCorrections((prev) => ({ ...prev, [key]: val }))
  }, [])

  const handleApprove = async () => {
    setLoading("approve")
    try { await onApprove(bill.id, corrections) }
    finally { setLoading(null) }
  }

  const handleReject = async () => {
    if (!rejectReason.trim()) return
    setLoading("reject")
    try { await onReject(bill.id, rejectReason) }
    finally { setLoading(null); setRejecting(false) }
  }

  return (
    <article className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-lg w-full max-w-lg mx-auto">
      {/* Card Header */}
      <div className="px-4 pt-4 pb-3 flex items-start justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <div className="p-2 rounded-lg bg-slate-800 text-blue-400 shrink-0">
            <FileText className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-slate-100 truncate">
              {bill.original_filename || `Bill ${bill.id.slice(0, 8)}`}
            </p>
            <p className="text-[11px] text-slate-500 mt-0.5">
              Source: {bill.source === "whatsapp" ? "📲 WhatsApp" : "📁 Upload"}
            </p>
          </div>
        </div>
        <div className="flex flex-col items-end gap-1.5 shrink-0">
          <StatusPill status={bill.status} />
          {hasLowConf && (
            <span className="text-[10px] text-amber-400 flex items-center gap-1">
              <AlertTriangle className="h-3 w-3" />
              {bill.low_confidence_fields.length} field{bill.low_confidence_fields.length > 1 ? "s" : ""} need review
            </span>
          )}
        </div>
      </div>

      {/* Toggle Fields */}
      <button
        onClick={() => setExpanded((p) => !p)}
        className="w-full flex items-center justify-between px-4 py-2 text-[11px] text-slate-400 hover:text-slate-200 border-t border-slate-800 bg-slate-950/40 transition-colors"
        aria-expanded={expanded}
      >
        <span>{expanded ? "Hide" : "Show"} extracted fields</span>
        {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
      </button>

      {/* Fields (collapsed/expanded — no hover-only interaction) */}
      {expanded && (
        <div className="px-4 pt-2 pb-1 space-y-0.5 max-h-[55vh] overflow-y-auto">
          {bill.status === "pending_ocr" && (
            <div className="flex items-center gap-2 py-6 justify-center text-slate-400">
              <Loader2 className="h-5 w-5 animate-spin" />
              <span className="text-sm">Processing bill with AI…</span>
            </div>
          )}
          {bill.ocr_fields.map((field) => (
            <EditableField
              key={field.key}
              field={field}
              correction={corrections[field.key]}
              threshold={confidenceThreshold}
              onCorrect={handleCorrect}
            />
          ))}
        </div>
      )}

      {/* Draft Voucher Summary */}
      {bill.draft_voucher && expanded && (
        <div className="mx-4 mb-3 p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs text-slate-400 space-y-1">
          <p className="font-semibold text-slate-300">Draft Voucher Preview</p>
          <p>Type: <span className="text-slate-200">{bill.draft_voucher.voucher_type}</span></p>
          <p>Date: <span className="text-slate-200">{bill.draft_voucher.date || "—"}</span></p>
          <p className="truncate">Note: <span className="text-slate-200">{bill.draft_voucher.narration}</span></p>
          <p className="text-[10px] text-emerald-500 font-mono mt-1">
            Idempotency Key: {bill.draft_voucher.idempotency_key?.slice(0, 16)}…
          </p>
        </div>
      )}

      {/* Rejection Reason Input */}
      {rejecting && (
        <div className="px-4 pb-3 space-y-2">
          <textarea
            className="w-full bg-slate-950 border border-red-700/50 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-red-500 resize-none"
            rows={2}
            placeholder="Reason for rejection (required)…"
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            autoFocus
          />
          <div className="flex gap-2">
            <button
              onClick={handleReject}
              disabled={!rejectReason.trim() || loading === "reject"}
              className="flex-1 flex items-center justify-center gap-2 py-2.5 rounded-xl bg-red-700 hover:bg-red-600 disabled:opacity-50 text-white text-sm font-semibold active:scale-95 transition-transform"
            >
              {loading === "reject" ? <Loader2 className="h-4 w-4 animate-spin" /> : <XCircle className="h-4 w-4" />}
              Confirm Reject
            </button>
            <button
              onClick={() => setRejecting(false)}
              className="px-4 py-2.5 rounded-xl border border-slate-700 text-slate-400 text-sm hover:text-slate-200"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* ── Action Row — thumb-reachable, no hover-only interactions ── */}
      {isActionable && !rejecting && (
        <div className="px-4 pb-4 pt-2 flex gap-3 border-t border-slate-800">
          {/* Reject — full-width button, no right-click / hover needed */}
          <button
            id={`reject-btn-${bill.id}`}
            onClick={() => setRejecting(true)}
            disabled={!!loading}
            className="flex-1 flex items-center justify-center gap-2 py-3 rounded-xl border border-red-800/60 text-red-400 text-sm font-semibold hover:bg-red-950/40 active:scale-95 transition-transform disabled:opacity-40"
            aria-label="Reject bill"
          >
            <XCircle className="h-4 w-4" />
            Reject
          </button>

          {/* Approve — prominent, thumb-reachable */}
          <button
            id={`approve-btn-${bill.id}`}
            onClick={handleApprove}
            disabled={!!loading}
            className="flex-[2] flex items-center justify-center gap-2 py-3 rounded-xl bg-emerald-700 hover:bg-emerald-600 text-white text-sm font-semibold shadow-lg shadow-emerald-900/40 active:scale-95 transition-transform disabled:opacity-40"
            aria-label="Approve bill and send to Tally"
          >
            {loading === "approve"
              ? <Loader2 className="h-4 w-4 animate-spin" />
              : <CheckCircle2 className="h-4 w-4" />}
            Approve & Send to Tally
          </button>
        </div>
      )}

      {/* Rejected state display */}
      {bill.status === "rejected" && (
        <div className="px-4 pb-4 pt-2 border-t border-slate-800">
          <p className="text-[11px] text-red-400">
            Rejected: <span className="text-slate-300">{bill.rejection_reason || "No reason given"}</span>
          </p>
        </div>
      )}
    </article>
  )
}
