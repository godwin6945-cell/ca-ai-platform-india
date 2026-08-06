"use client"

import React, { useState } from "react"
import {
  ShieldCheck, ShieldAlert, KeyRound, Building2, CheckCircle2,
  XCircle, Clock, RefreshCw, AlertTriangle, ArrowRight, Lock, Eye, AlertCircle
} from "lucide-react"
import { cn } from "@/lib/utils"
import { RoleMaskedText } from "@/components/role-masked-text"

interface AAConsent {
  id: string
  consent_artifact_id: string
  aa_provider_name: string
  data_principal_id: string
  company_name: string
  status: "ACTIVE" | "EXPIRED" | "REVOKED" | "PENDING"
  requested_data_types: string[]
  valid_until: string
  created_at: string
  revoked_at?: string
}

const STUB_CONSENTS: AAConsent[] = [
  {
    id: "c-101",
    consent_artifact_id: "aa_art_8f9a2b1c9021",
    aa_provider_name: "Setu Account Aggregator",
    data_principal_id: "CLIENT_PAN_ABCDE1234F",
    company_name: "Apex Tech Solutions Pvt Ltd",
    status: "ACTIVE",
    requested_data_types: ["PROFILE", "SUMMARY", "TRANSACTIONS"],
    valid_until: "2027-08-05",
    created_at: "2026-08-05"
  },
  {
    id: "c-102",
    consent_artifact_id: "aa_art_7e6d5c4b3a21",
    aa_provider_name: "Finvu AA Gateway",
    data_principal_id: "CLIENT_PAN_XYZPD9876Q",
    company_name: "Landmark Retail Enterprise",
    status: "REVOKED",
    requested_data_types: ["TRANSACTIONS"],
    valid_until: "2026-12-31",
    created_at: "2026-01-15",
    revoked_at: "2026-06-10"
  }
]

export default function ConsentManagementPage() {
  const [consents, setConsents] = useState<AAConsent[]>(STUB_CONSENTS)
  const [revokingId, setRevokingId] = useState<string | null>(null)
  const [sessionRole, setSessionRole] = useState<"client" | "partner" | "staff">("client")

  const handleRevoke = async (consentArtifactId: string) => {
    setRevokingId(consentArtifactId)
    await new Promise(r => setTimeout(r, 600))

    setConsents(prev =>
      prev.map(c =>
        c.consent_artifact_id === consentArtifactId
          ? { ...c, status: "REVOKED", revoked_at: new Date().toISOString().split("T")[0] }
          : c
      )
    )
    setRevokingId(null)
  }

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-100 flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-emerald-400" /> UI-7 End Client Consent Management
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Plain-language Account Aggregator (AA) consent framework · One-tap revocation control (FR-19 to FR-21)
          </p>
        </div>

        {/* Role Simulator */}
        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500 font-medium">Viewing as Role:</span>
          <select
            value={sessionRole}
            onChange={e => setSessionRole(e.target.value as any)}
            className="bg-slate-900 border border-slate-700 text-slate-200 rounded-lg px-2.5 py-1 font-semibold focus:outline-none"
          >
            <option value="client">End Client (Data Principal)</option>
            <option value="partner">Partner / Principal CA</option>
            <option value="staff">Staff Accountant</option>
          </select>
        </div>
      </div>

      {/* Plain-Language Framework Banner */}
      <div className="p-5 rounded-2xl bg-slate-950 border border-slate-800 space-y-3">
        <div className="flex items-center gap-2 font-bold text-sm text-slate-100">
          <Lock className="h-4 w-4 text-blue-400" /> How Account Aggregator (AA) Banking Access Works
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs text-slate-400">
          <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 space-y-1">
            <span className="font-semibold text-slate-200 block">1. Intermediary-Only</span>
            <span>No banking credentials are ever requested or stored. Data flows through RBI-regulated AA intermediaries (Setu/Finvu/Anumati).</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 space-y-1">
            <span className="font-semibold text-slate-200 block">2. Audit Traceability</span>
            <span>Every batch carries a unique consent_artifact_id. You maintain 100% ownership and control of your financial data.</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 space-y-1">
            <span className="font-semibold text-slate-200 block">3. Instant Revocation</span>
            <span>Clicking "Revoke Consent" immediately halts all automated data pulls and notifies your assigned Chartered Accountant.</span>
          </div>
        </div>
      </div>

      {/* Active & Historical Consents */}
      <div className="space-y-4">
        <h2 className="text-base font-bold text-slate-200 flex items-center gap-2">
          <Building2 className="h-5 w-5 text-blue-400" /> Authorized Client Banking Consents
        </h2>

        <div className="grid grid-cols-1 gap-4">
          {consents.map(c => {
            const isActive = c.status === "ACTIVE"
            const isRevoked = c.status === "REVOKED"

            return (
              <div
                key={c.id}
                className={cn(
                  "p-5 rounded-2xl border transition-all space-y-4",
                  isActive
                    ? "bg-slate-950 border-slate-800 hover:border-slate-700"
                    : "bg-slate-950/40 border-slate-900 opacity-80"
                )}
              >
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 border-b border-slate-800/80 pb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-bold text-sm text-slate-100">{c.company_name}</h3>
                      <span
                        className={cn(
                          "px-2.5 py-0.5 rounded-full text-[10px] font-semibold border",
                          isActive ? "bg-emerald-950/80 text-emerald-400 border-emerald-800" :
                          isRevoked ? "bg-red-950/80 text-red-400 border-red-800" :
                          "bg-amber-950/80 text-amber-400 border-amber-800"
                        )}
                      >
                        {c.status}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 mt-0.5">
                      AA Provider: <span className="text-slate-200 font-medium">{c.aa_provider_name}</span>
                    </p>
                  </div>

                  {/* One-Tap Revoke Action (UI-7) */}
                  {isActive ? (
                    <button
                      id={`revoke-btn-${c.id}`}
                      onClick={() => handleRevoke(c.consent_artifact_id)}
                      disabled={revokingId === c.consent_artifact_id}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-red-950/60 hover:bg-red-900/80 text-red-300 border border-red-800 text-xs font-semibold shadow-lg transition-all active:scale-95"
                    >
                      <XCircle className="h-4 w-4 text-red-400" />
                      {revokingId === c.consent_artifact_id ? "Revoking Access…" : "Revoke Consent"}
                    </button>
                  ) : (
                    <div className="flex items-center gap-1.5 text-xs text-red-400 bg-red-950/30 px-3 py-1.5 rounded-xl border border-red-900/40">
                      <XCircle className="h-3.5 w-3.5" />
                      Data pulls halted on {c.revoked_at || "revocation"}
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                  <div className="space-y-0.5">
                    <span className="text-slate-500 font-medium block">Consent Artifact ID</span>
                    <span className="text-slate-200 font-mono text-[11px]">{c.consent_artifact_id}</span>
                  </div>

                  <div className="space-y-0.5">
                    <span className="text-slate-500 font-medium block">Data Principal ID (UI-11)</span>
                    <RoleMaskedText text={c.data_principal_id} sensitiveType="PAN" userRole={sessionRole} />
                  </div>

                  <div className="space-y-0.5">
                    <span className="text-slate-500 font-medium block">Validity Expiry</span>
                    <span className="text-slate-200 font-medium">{c.valid_until}</span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px]">
                  <span className="text-slate-500 font-medium">Data Scope:</span>
                  {c.requested_data_types.map(dt => (
                    <span key={dt} className="px-2 py-0.5 rounded bg-slate-900 text-slate-300 border border-slate-800 font-mono">
                      {dt}
                    </span>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
