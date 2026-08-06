"use client"

import React, { useState, useMemo } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  CheckCircle2, AlertTriangle, XCircle, Search, Filter, RefreshCw,
  Mail, MessageSquare, Send, CheckSquare, Square, ChevronRight, X
} from "lucide-react"

export interface GstMatchRow {
  id: string
  status: "MATCHED" | "PARTIALLY_MATCHED" | "MISMATCHED"
  match_score: number
  discrepancy_details: Record<string, string>
  followup_status: "NOT_NEEDED" | "PENDING" | "DRAFTED" | "SENT"
  followup_draft?: {
    email_subject?: string
    email_body?: string
    whatsapp_text?: string
    recipient?: string
    gstin?: string
  }
  gstr2b?: {
    supplier_name: string
    gstin: str
    invoice_number: string
    invoice_date: string
    total_amount: number
  }
  purchase?: {
    supplier_name: string
    gstin: string
    voucher_number: string
    voucher_date: string
    total_amount: number
  }
}

// ─── Sample Stub Data for UI-2 ────────────────────────────────────────────────
const STUB_MATCHES: GstMatchRow[] = [
  {
    id: "match-001",
    status: "MATCHED",
    match_score: 1.0,
    discrepancy_details: {},
    followup_status: "NOT_NEEDED",
    gstr2b: {
      supplier_name: "Reliance Industries Ltd",
      gstin: "29AABCU9603R1ZX",
      invoice_number: "INV-2026-00423",
      invoice_date: "2026-07-15",
      total_amount: 118000.0
    },
    purchase: {
      supplier_name: "Reliance Industries Ltd",
      gstin: "29AABCU9603R1ZX",
      voucher_number: "INV/2026/00423",
      voucher_date: "2026-07-15",
      total_amount: 118000.0
    }
  },
  {
    id: "match-002",
    status: "PARTIALLY_MATCHED",
    match_score: 0.78,
    discrepancy_details: {
      total_amount: "GSTR-2B: ₹47,200.00 vs Purchase: ₹47,200.75 (Diff: ₹0.75)"
    },
    followup_status: "PENDING",
    followup_draft: {
      recipient: "Shree Ceramics",
      gstin: "27AAACS3840C1Z9",
      email_subject: "GST Reconciliation Discrepancy - Invoice #SC-2026-789",
      email_body: "Dear Shree Ceramics,\n\nWe noticed a ₹0.75 discrepancy in GST Reconciliation for Invoice #SC-2026-789.\n\nRegards,\nAccounts Team",
      whatsapp_text: "Hello Shree Ceramics, GST mismatch of ₹0.75 detected for Inv #SC-2026-789."
    },
    gstr2b: {
      supplier_name: "Shree Ceramics",
      gstin: "27AAACS3840C1Z9",
      invoice_number: "SC-2026-789",
      invoice_date: "2026-07-20",
      total_amount: 47200.0
    },
    purchase: {
      supplier_name: "Shree Ceramics",
      gstin: "27AAACS3840C1Z9",
      voucher_number: "SC-2026-789",
      voucher_date: "2026-07-20",
      total_amount: 47200.75
    }
  },
  {
    id: "match-003",
    status: "MISMATCHED",
    match_score: 0.42,
    discrepancy_details: {
      gstin: "GSTR-2B: 07AAAAA0000A1Z5 vs Purchase: 07AAAAA0000A1ZY"
    },
    followup_status: "PENDING",
    followup_draft: {
      recipient: "Apex Logistics",
      gstin: "07AAAAA0000A1Z5",
      email_subject: "GSTIN Discrepancy - Invoice #APX-9988",
      email_body: "Dear Apex Logistics,\n\nYour GSTIN on Invoice #APX-9988 does not match GSTR-2B record.\n\nRegards,\nAccounts Team",
      whatsapp_text: "Hello Apex Logistics, GSTIN typo detected on Inv #APX-9988."
    },
    gstr2b: {
      supplier_name: "Apex Logistics",
      gstin: "07AAAAA0000A1Z5",
      invoice_number: "APX-9988",
      invoice_date: "2026-07-22",
      total_amount: 17700.0
    },
    purchase: {
      supplier_name: "Apex Logistics",
      gstin: "07AAAAA0000A1ZY",
      voucher_number: "APX-9988",
      voucher_date: "2026-07-22",
      total_amount: 17700.0
    }
  },
  {
    id: "match-004",
    status: "MISMATCHED",
    match_score: 0.0,
    discrepancy_details: {
      missing: "Invoice present in GSTR-2B but missing in Tally Purchase Register"
    },
    followup_status: "PENDING",
    followup_draft: {
      recipient: "Southern Steel Corp",
      gstin: "33BBBCC1111B1Z2",
      email_subject: "Missing Purchase Voucher - Invoice #SSC-4411",
      email_body: "Dear Southern Steel Corp,\n\nInvoice #SSC-4411 appears in GSTR-2B but is missing in purchase ledger.\n\nRegards,\nAccounts Team",
      whatsapp_text: "Hello Southern Steel Corp, Inv #SSC-4411 found in GSTR-2B but missing in books."
    },
    gstr2b: {
      supplier_name: "Southern Steel Corp",
      gstin: "33BBBCC1111B1Z2",
      invoice_number: "SSC-4411",
      invoice_date: "2026-07-25",
      total_amount: 59000.0
    },
    purchase: undefined
  }
]

export default function GstMismatchesPage() {
  const [searchTerm, setSearchTerm] = useState("")
  const [statusFilter, setStatusFilter] = useState<string>("ALL")
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const [activeFollowupModal, setActiveFollowupModal] = useState<GstMatchRow | null>(null)
  const [isSending, setIsSending] = useState(false)

  // Filtered rows
  const filteredRows = useMemo(() => {
    return STUB_MATCHES.filter((row) => {
      const matchesStatus = statusFilter === "ALL" || row.status === statusFilter
      const name = (row.gstr2b?.supplier_name || row.purchase?.supplier_name || "").toLowerCase()
      const inv = (row.gstr2b?.invoice_number || row.purchase?.voucher_number || "").toLowerCase()
      const gstin = (row.gstr2b?.gstin || row.purchase?.gstin || "").toLowerCase()
      const matchesSearch =
        !searchTerm ||
        name.includes(searchTerm.toLowerCase()) ||
        inv.includes(searchTerm.toLowerCase()) ||
        gstin.includes(searchTerm.toLowerCase())
      return matchesStatus && matchesSearch
    })
  }, [searchTerm, statusFilter])

  const toggleSelectAll = () => {
    if (selectedIds.size === filteredRows.length) {
      setSelectedIds(new Set())
    } else {
      setSelectedIds(new Set(filteredRows.map((r) => r.id)))
    }
  }

  const toggleSelectRow = (id: string) => {
    const next = new Set(selectedIds)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setSelectedIds(next)
  }

  const handleBulkFollowup = () => {
    const firstSelected = STUB_MATCHES.find((r) => selectedIds.has(r.id) && r.followup_draft)
    if (firstSelected) {
      setActiveFollowupModal(firstSelected)
    }
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 border-b border-slate-800 pb-5">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">GSTR-2B vs Purchase Register Reconciliation</h1>
          <p className="text-sm text-slate-400 mt-1">
            Automated fuzzy-matching queue for Staff Accountants (FR-8, FR-9, FR-10).
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button className="flex items-center gap-2 px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-semibold transition-colors">
            <RefreshCw className="h-4 w-4" /> Re-run Reconciliation
          </button>
        </div>
      </div>

      {/* Filter & Search Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-4 bg-slate-950 p-4 rounded-xl border border-slate-800">
        <div className="relative w-full sm:w-80">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            placeholder="Search Supplier, GSTIN, Invoice #..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full bg-slate-900 border border-slate-800 rounded-lg pl-9 pr-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-blue-500"
          />
        </div>

        <div className="flex items-center gap-3 w-full sm:w-auto">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Filter className="h-3.5 w-3.5" /> Filter Status:
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="bg-slate-900 border border-slate-800 text-xs text-slate-200 rounded-lg px-3 py-2 focus:outline-none focus:border-blue-500"
          >
            <option value="ALL">All Records</option>
            <option value="MATCHED">Matched Only</option>
            <option value="PARTIALLY_MATCHED">Partially Matched</option>
            <option value="MISMATCHED">Mismatched Only</option>
          </select>
        </div>
      </div>

      {/* Bulk Action Bar */}
      {selectedIds.size > 0 && (
        <div className="flex items-center justify-between p-3.5 rounded-xl bg-blue-950/60 border border-blue-800 text-blue-300 text-xs">
          <div className="flex items-center gap-2 font-medium">
            <CheckSquare className="h-4 w-4 text-blue-400" />
            <span>{selectedIds.size} row(s) selected for action</span>
          </div>
          <button
            onClick={handleBulkFollowup}
            className="flex items-center gap-2 px-3 py-1.5 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs transition-colors"
          >
            <Mail className="h-3.5 w-3.5" /> Review Vendor Follow-up Drafts (FR-9)
          </button>
        </div>
      )}

      {/* Desktop-First Data Grid (TanStack Table Style) */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 overflow-x-auto shadow-2xl">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-900 border-b border-slate-800 text-slate-400 font-semibold uppercase tracking-wider">
            <tr>
              <th className="p-3 w-10 text-center">
                <input
                  type="checkbox"
                  checked={selectedIds.size === filteredRows.length && filteredRows.length > 0}
                  onChange={toggleSelectAll}
                  className="rounded border-slate-700 bg-slate-900"
                />
              </th>
              <th className="p-3">Status</th>
              <th className="p-3">Supplier Name & GSTIN</th>
              <th className="p-3">GSTR-2B Invoice / Date</th>
              <th className="p-3">Books Voucher / Date</th>
              <th className="p-3 text-right">GSTR-2B Amount</th>
              <th className="p-3 text-right">Books Amount</th>
              <th className="p-3">Discrepancy Details</th>
              <th className="p-3 text-center">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60 text-slate-200">
            {filteredRows.map((row) => {
              const isSelected = selectedIds.has(row.id)
              return (
                <tr
                  key={row.id}
                  className={`hover:bg-slate-900/60 transition-colors ${
                    isSelected ? "bg-blue-950/20" : ""
                  }`}
                >
                  <td className="p-3 text-center">
                    <input
                      type="checkbox"
                      checked={isSelected}
                      onChange={() => toggleSelectRow(row.id)}
                      className="rounded border-slate-700 bg-slate-900"
                    />
                  </td>
                  <td className="p-3 whitespace-nowrap">
                    {row.status === "MATCHED" && (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-950 text-emerald-400 border border-emerald-800">
                        <CheckCircle2 className="h-3 w-3" /> Matched ({Math.round(row.match_score * 100)}%)
                      </span>
                    )}
                    {row.status === "PARTIALLY_MATCHED" && (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-amber-950 text-amber-400 border border-amber-800">
                        <AlertTriangle className="h-3 w-3" /> Partial ({Math.round(row.match_score * 100)}%)
                      </span>
                    )}
                    {row.status === "MISMATCHED" && (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-red-950 text-red-400 border border-red-800">
                        <XCircle className="h-3 w-3" /> Mismatch
                      </span>
                    )}
                  </td>
                  <td className="p-3">
                    <p className="font-semibold text-slate-100 truncate max-w-[200px]">
                      {row.gstr2b?.supplier_name || row.purchase?.supplier_name || "—"}
                    </p>
                    <p className="font-mono text-[10px] text-slate-400">
                      {row.gstr2b?.gstin || row.purchase?.gstin || "—"}
                    </p>
                  </td>
                  <td className="p-3">
                    <p className="font-medium text-slate-200">{row.gstr2b?.invoice_number || "—"}</p>
                    <p className="text-[10px] text-slate-400">{row.gstr2b?.invoice_date || "—"}</p>
                  </td>
                  <td className="p-3">
                    <p className="font-medium text-slate-200">{row.purchase?.voucher_number || "Missing"}</p>
                    <p className="text-[10px] text-slate-400">{row.purchase?.voucher_date || "—"}</p>
                  </td>
                  <td className="p-3 text-right font-mono font-medium">
                    {row.gstr2b ? `₹${row.gstr2b.total_amount.toLocaleString("en-IN")}` : "—"}
                  </td>
                  <td className="p-3 text-right font-mono font-medium">
                    {row.purchase ? `₹${row.purchase.total_amount.toLocaleString("en-IN")}` : "₹0.00"}
                  </td>
                  <td className="p-3 text-slate-400 max-w-[240px]">
                    {Object.keys(row.discrepancy_details).length > 0 ? (
                      <ul className="list-disc list-inside space-y-0.5 text-[11px] text-amber-300">
                        {Object.entries(row.discrepancy_details).map(([k, v]) => (
                          <li key={k} className="truncate">{v}</li>
                        ))}
                      </ul>
                    ) : (
                      <span className="text-emerald-400 text-[11px]">No discrepancies</span>
                    )}
                  </td>
                  <td className="p-3 text-center">
                    {row.followup_draft && (
                      <button
                        onClick={() => setActiveFollowupModal(row)}
                        className="px-2.5 py-1 rounded bg-slate-900 hover:bg-slate-800 text-blue-400 text-[11px] border border-slate-700 transition-colors inline-flex items-center gap-1"
                      >
                        <Mail className="h-3 w-3" /> Draft
                      </button>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {/* FR-9 Follow-up Draft Review Modal / Drawer (Explicit User Action Required, Never Auto-Send) */}
      {activeFollowupModal && activeFollowupModal.followup_draft && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl bg-slate-900 border border-slate-800 p-6 space-y-5 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2 text-slate-100 font-bold">
                <Mail className="h-5 w-5 text-blue-400" /> Review Vendor Follow-up Draft (FR-9)
              </div>
              <button
                onClick={() => setActiveFollowupModal(null)}
                className="text-slate-400 hover:text-slate-200"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="p-3 rounded-lg bg-amber-950/40 border border-amber-800/40 text-amber-300 text-xs">
              <p className="font-semibold">HUMAN APPROVAL MANDATORY</p>
              <p className="mt-0.5">This draft will only be dispatched after explicit review and approval. Auto-sending is disabled.</p>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="text-slate-400 font-medium">Recipient Vendor:</label>
                <p className="text-slate-100 font-semibold mt-0.5">{activeFollowupModal.followup_draft.recipient}</p>
              </div>

              <div>
                <label className="text-slate-400 font-medium">Email Subject & Body:</label>
                <div className="mt-1 p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-2">
                  <p className="font-semibold text-slate-200">{activeFollowupModal.followup_draft.email_subject}</p>
                  <p className="whitespace-pre-wrap text-slate-300 font-mono text-[11px]">
                    {activeFollowupModal.followup_draft.email_body}
                  </p>
                </div>
              </div>

              <div>
                <label className="text-slate-400 font-medium">WhatsApp Notification Message:</label>
                <div className="mt-1 p-3 rounded-lg bg-slate-950 border border-slate-800 text-slate-300 font-mono text-[11px]">
                  {activeFollowupModal.followup_draft.whatsapp_text}
                </div>
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-800">
              <button
                onClick={() => setActiveFollowupModal(null)}
                className="px-4 py-2 rounded-lg border border-slate-700 text-slate-300 text-xs hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  setIsSending(true)
                  setTimeout(() => {
                    setIsSending(false)
                    setActiveFollowupModal(null)
                  }, 800)
                }}
                className="flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs transition-colors"
              >
                <Send className="h-3.5 w-3.5" /> {isSending ? "Sending..." : "Approve & Dispatch Follow-up"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
