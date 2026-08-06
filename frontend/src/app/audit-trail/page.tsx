"use client"

import React, { useState } from "react"
import {
  FileText, Download, Filter, Search, Calendar, UserCheck,
  Bot, ShieldCheck, AlertTriangle, ShieldAlert, CheckCircle2, RefreshCw
} from "lucide-react"
import { cn } from "@/lib/utils"
import { AIConfidenceBadge } from "@/components/ai-field"
import { RoleMaskedText } from "@/components/role-masked-text"

interface AuditLogEntry {
  id: string
  created_at: string
  firm_id: string
  module: "voucher" | "gst_match" | "rag_answer" | "notice_reply"
  input_ref: string
  output_ref: string
  confidence_score: number
  model_version: string
  human_decision: "APPROVED" | "REJECTED" | "MODIFIED"
  decided_by_name: string
  decided_by_role: string
  sample_pii?: string
}

const STUB_AUDIT_LOGS: AuditLogEntry[] = [
  {
    id: "log-901",
    created_at: "2026-08-05 14:32:10",
    firm_id: "firm-sharma-ca",
    module: "notice_reply",
    input_ref: "notice:notice-001",
    output_ref: "signed_reply:notice-001",
    confidence_score: 0.94,
    model_version: "notice-draft-v1.0",
    human_decision: "APPROVED",
    decided_by_name: "CA Rajesh Sharma",
    decided_by_role: "partner",
    sample_pii: "PAN ABCDE1234F"
  },
  {
    id: "log-902",
    created_at: "2026-08-05 12:15:44",
    firm_id: "firm-sharma-ca",
    module: "voucher",
    input_ref: "bill:bill-789",
    output_ref: "voucher:v-456",
    confidence_score: 0.91,
    model_version: "vision-ocr-v2.1",
    human_decision: "APPROVED",
    decided_by_name: "Rohan Verma (Article)",
    decided_by_role: "article",
    sample_pii: "GSTIN 22AAAAA0000A1Z5"
  },
  {
    id: "log-903",
    created_at: "2026-08-05 10:05:00",
    firm_id: "firm-sharma-ca",
    module: "gst_match",
    input_ref: "gst_match:match-202",
    output_ref: "followup_draft:match-202",
    confidence_score: 0.72,
    model_version: "recon-fuzzy-v1.4",
    human_decision: "MODIFIED",
    decided_by_name: "Amit Kumar",
    decided_by_role: "staff",
    sample_pii: "Phone +91 98765 43210"
  },
  {
    id: "log-904",
    created_at: "2026-08-04 16:40:22",
    firm_id: "firm-sharma-ca",
    module: "rag_answer",
    input_ref: "rag_query:turnover_mismatch",
    output_ref: "rag_answer:snapshot_v2026.08.01",
    confidence_score: 0.88,
    model_version: "tax-rag-llama3.2-v1.0",
    human_decision: "APPROVED",
    decided_by_name: "CA Rajesh Sharma",
    decided_by_role: "partner"
  }
]

export default function AuditTrailPage() {
  const [logs, setLogs] = useState<AuditLogEntry[]>(STUB_AUDIT_LOGS)
  const [selectedModule, setSelectedModule] = useState<string>("all")
  const [selectedDecision, setSelectedDecision] = useState<string>("all")
  const [searchQuery, setSearchQuery] = useState<string>("")
  const [exporting, setExporting] = useState(false)

  // Simulated session role toggle for UI testing
  const [currentRole, setCurrentRole] = useState<"partner" | "firm_admin" | "article">("partner")

  const isAccessDenied = currentRole === "article"

  const filteredLogs = logs.filter(log => {
    if (selectedModule !== "all" && log.module !== selectedModule) return false
    if (selectedDecision !== "all" && log.human_decision !== selectedDecision) return false
    if (searchQuery) {
      const q = searchQuery.toLowerCase()
      return (
        log.input_ref.toLowerCase().includes(q) ||
        log.output_ref.toLowerCase().includes(q) ||
        log.decided_by_name.toLowerCase().includes(q)
      )
    }
    return true
  })

  const handleExportCSV = async () => {
    setExporting(true)
    await new Promise(r => setTimeout(r, 800))
    
    // Build CSV string
    const headers = "Audit Log ID,Timestamp,Module,Input Ref,Output Ref,Confidence,Model Version,Decision,Decided By\n"
    const rows = filteredLogs.map(l =>
      `"${l.id}","${l.created_at}","${l.module}","${l.input_ref}","${l.output_ref}",${l.confidence_score},"${l.model_version}","${l.human_decision}","${l.decided_by_name}"`
    ).join("\n")

    const blob = new Blob([headers + rows], { type: "text/csv" })
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement("a")
    a.href = url
    a.download = `audit_log_${new Date().toISOString().split("T")[0]}.csv`
    a.click()
    window.URL.revokeObjectURL(url)
    setExporting(false)
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-100 flex items-center gap-2">
            <FileText className="h-6 w-6 text-blue-400" /> UI-6 Audit Trail Workspace
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Searchable, filterable & exportable log over immutable audit trail (Prompt 2 / Prompt 8)
          </p>
        </div>

        <div className="flex items-center gap-3">
          {/* Role Simulator */}
          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-500 font-medium">Session Role:</span>
            <select
              value={currentRole}
              onChange={e => setCurrentRole(e.target.value as any)}
              className="bg-slate-900 border border-slate-700 text-slate-200 rounded-lg px-2.5 py-1 font-semibold focus:outline-none"
            >
              <option value="partner">Partner / Principal CA (Full Access)</option>
              <option value="firm_admin">Firm Admin (Full Access)</option>
              <option value="article">Article / Intern (Restricted)</option>
            </select>
          </div>

          {!isAccessDenied && (
            <button
              onClick={handleExportCSV}
              disabled={exporting}
              className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-600 text-white text-xs font-semibold shadow-lg shadow-emerald-900/30 transition-all"
            >
              <Download className="h-4 w-4" /> {exporting ? "Exporting CSV…" : "Export to CSV"}
            </button>
          )}
        </div>
      </div>

      {/* Access Denied Banner for Restricted Roles */}
      {isAccessDenied ? (
        <div className="p-8 rounded-2xl bg-red-950/20 border border-red-900/50 text-center space-y-3">
          <ShieldAlert className="h-12 w-12 text-red-400 mx-auto" />
          <h2 className="text-lg font-bold text-slate-100">Access Denied (403 Forbidden)</h2>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            The Audit Trail Workspace is restricted to Partner / Principal CA and Firm Admin roles.
            Your current role (<span className="text-red-400 font-semibold">Article / Intern</span>) is blocked.
          </p>
        </div>
      ) : (
        <>
          {/* Filters Bar */}
          <div className="p-4 rounded-2xl bg-slate-950 border border-slate-800 grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <label className="text-slate-500 font-medium block mb-1">Module Filter</label>
              <select
                value={selectedModule}
                onChange={e => setSelectedModule(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 text-slate-200 rounded-lg px-2.5 py-1.5 focus:outline-none"
              >
                <option value="all">All Modules</option>
                <option value="voucher">Voucher OCR (Module A)</option>
                <option value="gst_match">GST Reconciliation (Module B)</option>
                <option value="rag_answer">Tax Assistant RAG (Module C)</option>
                <option value="notice_reply">Notice Drafting (Module D)</option>
              </select>
            </div>

            <div>
              <label className="text-slate-500 font-medium block mb-1">Human Decision</label>
              <select
                value={selectedDecision}
                onChange={e => setSelectedDecision(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 text-slate-200 rounded-lg px-2.5 py-1.5 focus:outline-none"
              >
                <option value="all">All Decisions</option>
                <option value="APPROVED">Approved</option>
                <option value="MODIFIED">Modified</option>
                <option value="REJECTED">Rejected</option>
              </select>
            </div>

            <div className="sm:col-span-2">
              <label className="text-slate-500 font-medium block mb-1">Search Ref / User</label>
              <div className="relative">
                <Search className="h-3.5 w-3.5 text-slate-500 absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={e => setSearchQuery(e.target.value)}
                  placeholder="Search input ref, output ref, or user name..."
                  className="w-full bg-slate-900 border border-slate-700 text-slate-200 rounded-lg pl-9 pr-3 py-1.5 focus:outline-none focus:border-blue-500"
                />
              </div>
            </div>
          </div>

          {/* Audit Logs Table */}
          <div className="bg-slate-950 border border-slate-800 rounded-2xl overflow-hidden">
            <table className="w-full text-left text-xs text-slate-300">
              <thead className="bg-slate-900/80 text-slate-400 border-b border-slate-800 uppercase tracking-wider text-[10px] font-semibold">
                <tr>
                  <th className="px-5 py-3.5">Timestamp</th>
                  <th className="px-5 py-3.5">Module</th>
                  <th className="px-5 py-3.5">Input / Output Ref</th>
                  <th className="px-5 py-3.5">UI-9 Inline Confidence</th>
                  <th className="px-5 py-3.5">UI-11 Role PII Display</th>
                  <th className="px-5 py-3.5">Human Decision</th>
                  <th className="px-5 py-3.5">Decided By</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                {filteredLogs.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-5 py-8 text-center text-slate-500">
                      No audit log records match the selected filters.
                    </td>
                  </tr>
                ) : (
                  filteredLogs.map(l => (
                    <tr key={l.id} className="hover:bg-slate-900/40 transition-colors">
                      <td className="px-5 py-3.5 text-slate-400 whitespace-nowrap">{l.created_at}</td>
                      <td className="px-5 py-3.5">
                        <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-slate-900 text-slate-300 border border-slate-700 uppercase font-sans">
                          {l.module}
                        </span>
                      </td>
                      <td className="px-5 py-3.5 text-slate-200">
                        <div>{l.input_ref}</div>
                        <div className="text-[10px] text-slate-500">{l.output_ref}</div>
                      </td>
                      <td className="px-5 py-3.5">
                        {/* UI-9: Inline confidence score, never hover-only */}
                        <AIConfidenceBadge confidence={l.confidence_score} threshold={0.85} />
                      </td>
                      <td className="px-5 py-3.5">
                        {/* UI-11: Role-based display PII masking */}
                        {l.sample_pii ? (
                          <RoleMaskedText text={l.sample_pii} userRole={currentRole} />
                        ) : (
                          <span className="text-slate-600">—</span>
                        )}
                      </td>
                      <td className="px-5 py-3.5">
                        <span className={cn(
                          "px-2 py-0.5 rounded text-[10px] font-semibold font-sans",
                          l.human_decision === "APPROVED" ? "bg-emerald-950 text-emerald-400 border border-emerald-800" :
                          l.human_decision === "MODIFIED" ? "bg-blue-950 text-blue-400 border border-blue-800" :
                          "bg-red-950 text-red-400 border border-red-800"
                        )}>
                          {l.human_decision}
                        </span>
                      </td>
                      <td className="px-5 py-3.5 text-slate-300 font-sans font-medium">
                        {l.decided_by_name}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
