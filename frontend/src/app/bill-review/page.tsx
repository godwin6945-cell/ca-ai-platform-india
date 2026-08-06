"use client"

import React, { useState, useCallback } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { BillCard, BillRecord } from "@/components/bill-card"
import { Upload, Loader2, Plus, RefreshCw, Smartphone } from "lucide-react"
import { useAuth } from "@/context/auth-context"

// ─── Stub data (replaces real API calls until backend is wired) ───────────────

const STUB_BILLS: BillRecord[] = [
  {
    id: "bill-001",
    status: "draft_ready",
    original_filename: "vendor_invoice_reliance.jpg",
    source: "direct_upload",
    low_confidence_fields: ["cgst", "sgst", "line_items"],
    human_corrections: {},
    ocr_fields: [
      { key: "gstin",          value: "29AABCU9603R1ZX",         confidence: 0.95, is_human_corrected: false },
      { key: "vendor_name",    value: "Reliance Industries Ltd",  confidence: 0.91, is_human_corrected: false },
      { key: "invoice_number", value: "INV-2026-00423",           confidence: 0.88, is_human_corrected: false },
      { key: "invoice_date",   value: "2026-07-15",               confidence: 0.93, is_human_corrected: false },
      { key: "total_amount",   value: "₹1,18,000.00",             confidence: 0.89, is_human_corrected: false },
      { key: "taxable_amount", value: "₹1,00,000.00",             confidence: 0.84, is_human_corrected: false },
      { key: "cgst",           value: "₹9,000.00",                confidence: 0.78, is_human_corrected: false },
      { key: "sgst",           value: "₹9,000.00",                confidence: 0.76, is_human_corrected: false },
      { key: "igst",           value: "₹0.00",                    confidence: 0.92, is_human_corrected: false },
      { key: "line_items",     value: "Industrial Chemicals ×10", confidence: 0.72, is_human_corrected: false },
    ],
    draft_voucher: {
      idempotency_key: "idem-abc-001-202607151234",
      voucher_type: "Purchase",
      date: "2026-07-15",
      narration: "Purchase from Reliance Industries Ltd — Invoice INV-2026-00423 (AI draft, pending CA approval)",
    },
  },
  {
    id: "bill-002",
    status: "draft_ready",
    original_filename: "whatsapp_bill_jul2026.jpeg",
    source: "whatsapp",
    low_confidence_fields: ["invoice_number"],
    human_corrections: {},
    ocr_fields: [
      { key: "gstin",          value: "27AAACS3840C1Z9",  confidence: 0.97, is_human_corrected: false },
      { key: "vendor_name",    value: "Shree Ceramics",   confidence: 0.96, is_human_corrected: false },
      { key: "invoice_number", value: "SC-00?-789",       confidence: 0.62, is_human_corrected: false },
      { key: "invoice_date",   value: "2026-07-20",       confidence: 0.98, is_human_corrected: false },
      { key: "total_amount",   value: "₹47,200.00",       confidence: 0.99, is_human_corrected: false },
      { key: "cgst",           value: "₹2,000.00",        confidence: 0.93, is_human_corrected: false },
      { key: "sgst",           value: "₹2,000.00",        confidence: 0.93, is_human_corrected: false },
      { key: "igst",           value: "₹0.00",            confidence: 0.99, is_human_corrected: false },
    ],
    draft_voucher: {
      idempotency_key: "idem-abc-002-202607201856",
      voucher_type: "Purchase",
      date: "2026-07-20",
      narration: "Purchase from Shree Ceramics (AI draft)",
    },
  },
  {
    id: "bill-003",
    status: "pending_ocr",
    original_filename: "bulk_chemicals_aug.pdf",
    source: "direct_upload",
    low_confidence_fields: [],
    human_corrections: {},
    ocr_fields: [],
    draft_voucher: undefined,
  },
]

// ─── Stub API functions ────────────────────────────────────────────────────────

async function fetchBills(): Promise<BillRecord[]> {
  return new Promise((res) => setTimeout(() => res(STUB_BILLS), 400))
}

async function approveBillApi(billId: string, corrections: Record<string, string>): Promise<void> {
  return new Promise((res) => setTimeout(res, 800))
}

async function rejectBillApi(billId: string, reason: string): Promise<void> {
  return new Promise((res) => setTimeout(res, 600))
}

// ─── Upload Button ─────────────────────────────────────────────────────────────

function UploadButton() {
  const [uploading, setUploading] = useState(false)

  const handleChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    await new Promise((res) => setTimeout(res, 1200)) // stub
    setUploading(false)
    e.target.value = ""
  }

  return (
    <label
      htmlFor="bill-upload"
      className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-sm font-semibold cursor-pointer active:scale-95 transition-transform shadow-lg shadow-blue-900/30"
    >
      {uploading ? (
        <Loader2 className="h-4 w-4 animate-spin" />
      ) : (
        <Upload className="h-4 w-4" />
      )}
      Upload Bill
      <input
        id="bill-upload"
        type="file"
        accept="image/jpeg,image/png,application/pdf"
        className="hidden"
        onChange={handleChange}
      />
    </label>
  )
}

// ─── Page ──────────────────────────────────────────────────────────────────────

export default function BillReviewPage() {
  const { user } = useAuth()
  const qc = useQueryClient()

  const { data: bills = [], isLoading, refetch } = useQuery({
    queryKey: ["bills"],
    queryFn: fetchBills,
    refetchInterval: 8000,   // Poll every 8s for status updates (NFR-Perf-1)
  })

  const [localBills, setLocalBills] = useState<BillRecord[]>([])
  const allBills = bills.length ? bills : STUB_BILLS

  const handleApprove = useCallback(async (billId: string, corrections: Record<string, string>) => {
    await approveBillApi(billId, corrections)
    qc.invalidateQueries({ queryKey: ["bills"] })
  }, [qc])

  const handleReject = useCallback(async (billId: string, reason: string) => {
    await rejectBillApi(billId, reason)
    qc.invalidateQueries({ queryKey: ["bills"] })
  }, [qc])

  const pendingCount  = allBills.filter((b) => b.status === "draft_ready").length
  const processingCount = allBills.filter((b) => b.status === "pending_ocr").length

  return (
    <div className="max-w-2xl mx-auto space-y-6 pb-10">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 pt-1">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Bill Review</h1>
          <p className="text-sm text-slate-400 mt-1">
            {pendingCount > 0
              ? `${pendingCount} bill${pendingCount > 1 ? "s" : ""} awaiting your review`
              : "All bills reviewed"}
            {processingCount > 0 && ` · ${processingCount} processing`}
          </p>
        </div>
        <div className="flex gap-2 shrink-0">
          <button
            onClick={() => refetch()}
            className="p-2.5 rounded-xl border border-slate-700 text-slate-400 hover:text-slate-200 active:scale-90 transition-transform"
            aria-label="Refresh bill list"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
          <UploadButton />
        </div>
      </div>

      {/* Mobile UX tip */}
      <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-blue-950/40 border border-blue-800/40 text-[11px] text-blue-400">
        <Smartphone className="h-3.5 w-3.5 shrink-0" />
        <span>Optimised for one-handed mobile use. Approve or reject with a single tap.</span>
      </div>

      {/* Legend for AI vs Human */}
      <div className="flex flex-wrap gap-3 text-[11px] text-slate-400">
        <span className="flex items-center gap-1.5 px-2 py-1 rounded bg-slate-900 border border-slate-800">
          <span className="w-2 h-2 rounded-full bg-emerald-500"></span> AI Extracted (high confidence)
        </span>
        <span className="flex items-center gap-1.5 px-2 py-1 rounded bg-slate-900 border border-slate-800">
          <span className="w-2 h-2 rounded-full bg-amber-500"></span> Needs Review (low confidence)
        </span>
        <span className="flex items-center gap-1.5 px-2 py-1 rounded bg-slate-900 border border-slate-800">
          <span className="w-2 h-2 rounded-full bg-blue-500"></span> Human Corrected
        </span>
      </div>

      {/* Bill Cards */}
      {isLoading ? (
        <div className="flex items-center justify-center py-16 text-slate-400 gap-2">
          <Loader2 className="h-5 w-5 animate-spin" />
          <span className="text-sm">Loading bills…</span>
        </div>
      ) : (
        <div className="space-y-4">
          {allBills.map((bill) => (
            <BillCard
              key={bill.id}
              bill={bill}
              confidenceThreshold={0.85}
              onApprove={handleApprove}
              onReject={handleReject}
            />
          ))}
          {allBills.length === 0 && (
            <div className="py-16 text-center text-slate-500 text-sm">
              No bills to review. Upload one above.
            </div>
          )}
        </div>
      )}
    </div>
  )
}
