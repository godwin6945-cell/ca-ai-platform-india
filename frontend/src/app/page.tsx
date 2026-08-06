import React from "react"
import { CheckCircle2, ShieldCheck, Cpu, HardDrive } from "lucide-react"

export default function DashboardPage() {
  return (
    <div className="max-w-6xl mx-auto space-y-8">
      {/* Header Banner */}
      <div className="flex items-center justify-between border-b border-slate-800 pb-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">CA Firm AI Workspace</h1>
          <p className="text-sm text-slate-400 mt-1">
            Review, verify, and approve AI-generated entries before ledger posting.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium bg-blue-950 text-blue-400 border border-blue-800">
            <ShieldCheck className="h-3.5 w-3.5" /> DPDP Compliant (India Region)
          </span>
        </div>
      </div>

      {/* Overview Metric Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="p-5 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium uppercase tracking-wider">Pending Bill Reviews</span>
            <Cpu className="h-4 w-4 text-blue-400" />
          </div>
          <p className="text-2xl font-bold text-slate-100">0</p>
          <p className="text-xs text-slate-500">Waiting for Article/CA approval</p>
        </div>

        <div className="p-5 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium uppercase tracking-wider">GST Mismatches (2B vs 3B)</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="text-2xl font-bold text-slate-100">0</p>
          <p className="text-xs text-slate-500">All reconciliation clean</p>
        </div>

        <div className="p-5 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium uppercase tracking-wider">Local Tally Client</span>
            <HardDrive className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="text-lg font-semibold text-emerald-400">Connected</p>
          <p className="text-xs text-slate-500">Localhost:9000 (XML Gateway)</p>
        </div>
      </div>

      {/* Skeleton / Stub Placeholder Area */}
      <div className="p-8 rounded-xl bg-slate-950 border border-slate-800 text-center space-y-3">
        <div className="inline-flex p-3 rounded-full bg-slate-900 border border-slate-800 text-blue-400 mb-2">
          <ShieldCheck className="h-8 w-8" />
        </div>
        <h3 className="text-lg font-semibold text-slate-200">Foundation Ready</h3>
        <p className="text-sm text-slate-400 max-w-xl mx-auto">
          Monorepo skeleton is configured with Next.js App Router, Tailwind CSS, TanStack Query, and stub navigation for Bill Review, GST Mismatches, Tax Assistant, Notice Drafting, Firm Admin, and Audit Trail.
        </p>
      </div>
    </div>
  )
}
