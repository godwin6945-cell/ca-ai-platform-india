"use client"

import React, { useState } from "react"
import {
  Server, Shield, Users, Lock, CheckCircle2, RefreshCw, Plus,
  UserPlus, Edit2, ShieldAlert, Key, Building2, Check, AlertCircle, Loader2
} from "lucide-react"
import { cn } from "@/lib/utils"
import { RoleMaskedText } from "@/components/role-masked-text"

interface FirmUser {
  id: string
  email: string
  full_name: string
  role: "partner" | "article" | "staff" | "firm_admin" | "client"
  created_at: string
}

interface ClientCompanyRls {
  client_company_id: string
  name: string
  tally_company_ref: string
  firm_id: string
  rls_policy_status: string
  isolation_scope: string
}

const INITIAL_USERS: FirmUser[] = [
  { id: "u-1", email: "partner@sharma-ca.in", full_name: "CA Rajesh Sharma", role: "partner", created_at: "2026-01-10" },
  { id: "u-2", email: "admin@sharma-ca.in", full_name: "Priya Mehta", role: "firm_admin", created_at: "2026-01-15" },
  { id: "u-3", email: "staff1@sharma-ca.in", full_name: "Amit Kumar", role: "staff", created_at: "2026-02-01" },
  { id: "u-4", email: "article1@sharma-ca.in", full_name: "Rohan Verma (Article)", role: "article", created_at: "2026-03-01" }
]

const CLIENT_COMPANIES_RLS: ClientCompanyRls[] = [
  {
    client_company_id: "cc-101",
    name: "Apex Tech Solutions Pvt Ltd",
    tally_company_ref: "Apex_Tech_2025_26",
    firm_id: "firm-sharma-ca",
    rls_policy_status: "ACTIVE_ENFORCED_AT_POSTGRES_LAYER",
    isolation_scope: "firm_id = 'firm-sharma-ca' AND client_company_id = 'cc-101'"
  },
  {
    client_company_id: "cc-102",
    name: "Landmark Retail Enterprise",
    tally_company_ref: "Landmark_Retail_Tally",
    firm_id: "firm-sharma-ca",
    rls_policy_status: "ACTIVE_ENFORCED_AT_POSTGRES_LAYER",
    isolation_scope: "firm_id = 'firm-sharma-ca' AND client_company_id = 'cc-102'"
  }
]

export default function FirmAdminPage() {
  const [users, setUsers] = useState<FirmUser[]>(INITIAL_USERS)
  const [userRoleFilter, setUserRoleFilter] = useState<string>("all")
  const [activeTab, setActiveTab] = useState<"connector" | "users" | "rls">("connector")
  
  // Simulated session role toggle for UI testing
  const [currentRole, setCurrentRole] = useState<"firm_admin" | "partner" | "article">("firm_admin")

  // Add User Form State
  const [showAddModal, setShowAddModal] = useState(false)
  const [newEmail, setNewEmail] = useState("")
  const [newName, setNewName] = useState("")
  const [newRole, setNewRole] = useState<"partner" | "article" | "staff" | "firm_admin">("staff")
  const [creating, setCreating] = useState(false)

  const isAccessDenied = currentRole === "article"

  const handleAddUser = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newEmail || !newName) return
    setCreating(true)
    await new Promise(r => setTimeout(r, 600))
    const created: FirmUser = {
      id: `u-${Date.now()}`,
      email: newEmail,
      full_name: newName,
      role: newRole,
      created_at: new Date().toISOString().split("T")[0]
    }
    setUsers(prev => [...prev, created])
    setNewEmail("")
    setNewName("")
    setCreating(false)
    setShowAddModal(false)
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-100 flex items-center gap-2">
            <Shield className="h-6 w-6 text-blue-400" /> UI-5 Firm Admin Console
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Connector pairing, role management & PostgreSQL RLS data-isolation view
          </p>
        </div>

        {/* Role Simulator */}
        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500 font-medium">Session Role:</span>
          <select
            value={currentRole}
            onChange={e => setCurrentRole(e.target.value as any)}
            className="bg-slate-900 border border-slate-700 text-slate-200 rounded-lg px-2.5 py-1 font-semibold focus:outline-none"
          >
            <option value="firm_admin">Firm Admin (Full Access)</option>
            <option value="partner">Partner / Principal CA</option>
            <option value="article">Article / Intern (Restricted)</option>
          </select>
        </div>
      </div>

      {/* Access Denied Banner for Restricted Roles */}
      {isAccessDenied ? (
        <div className="p-8 rounded-2xl bg-red-950/20 border border-red-900/50 text-center space-y-3">
          <ShieldAlert className="h-12 w-12 text-red-400 mx-auto" />
          <h2 className="text-lg font-bold text-slate-100">Access Denied (403 Forbidden)</h2>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            The Firm Admin Console is restricted to Firm Admin and Partner / Principal CA roles.
            Your current role (<span className="text-red-400 font-semibold">Article / Intern</span>) does not have access permissions.
          </p>
        </div>
      ) : (
        <>
          {/* Navigation Tabs */}
          <div className="flex gap-2 border-b border-slate-800">
            <button
              onClick={() => setActiveTab("connector")}
              className={cn(
                "px-4 py-2 text-xs font-semibold rounded-t-lg border-b-2 transition-colors flex items-center gap-2",
                activeTab === "connector"
                  ? "border-blue-500 text-blue-400 bg-slate-900/50"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              )}
            >
              <Server className="h-4 w-4" /> Connector Pairing
            </button>
            <button
              onClick={() => setActiveTab("users")}
              className={cn(
                "px-4 py-2 text-xs font-semibold rounded-t-lg border-b-2 transition-colors flex items-center gap-2",
                activeTab === "users"
                  ? "border-blue-500 text-blue-400 bg-slate-900/50"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              )}
            >
              <Users className="h-4 w-4" /> User & Role Management ({users.length})
            </button>
            <button
              onClick={() => setActiveTab("rls")}
              className={cn(
                "px-4 py-2 text-xs font-semibold rounded-t-lg border-b-2 transition-colors flex items-center gap-2",
                activeTab === "rls"
                  ? "border-blue-500 text-blue-400 bg-slate-900/50"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              )}
            >
              <Lock className="h-4 w-4" /> RLS Tenant Isolation Confirmation
            </button>
          </div>

          {/* TAB 1: Connector Pairing View */}
          {activeTab === "connector" && (
            <div className="space-y-4">
              <div className="p-6 rounded-2xl bg-slate-950 border border-slate-800 space-y-6">
                <div className="flex items-center justify-between border-b border-slate-800 pb-4">
                  <div className="flex items-center gap-3">
                    <div className="p-2.5 rounded-xl bg-emerald-950/60 border border-emerald-800 text-emerald-400">
                      <Server className="h-6 w-6" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="font-bold text-slate-100 text-base">Tally Desktop Sync Client</h3>
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-950 text-emerald-400 border border-emerald-800">
                          PAIRED & ONLINE
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 mt-0.5">
                        Local HTTP Gateway · Signed Windows Executable (.exe)
                      </p>
                    </div>
                  </div>
                  <button className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-slate-300 text-xs hover:bg-slate-800 transition-colors">
                    <RefreshCw className="h-3.5 w-3.5" /> Re-sync Gateway
                  </button>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                  <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 space-y-1">
                    <span className="text-slate-500 font-medium block">Local Endpoint</span>
                    <span className="text-slate-200 font-mono font-semibold">http://localhost:9000</span>
                    <span className="text-[10px] text-emerald-400 block pt-1">✓ Localhost-only bound (NFR-Security-4)</span>
                  </div>
                  <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 space-y-1">
                    <span className="text-slate-500 font-medium block">Paired Token</span>
                    <span className="text-slate-200 font-mono font-semibold">tally_pair_tok_8f9a2b...</span>
                    <span className="text-[10px] text-blue-400 block pt-1">✓ 256-bit AES Paired Auth Token</span>
                  </div>
                  <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 space-y-1">
                    <span className="text-slate-500 font-medium block">Tally Version</span>
                    <span className="text-slate-200 font-semibold">TallyPrime Release 4.1</span>
                    <span className="text-[10px] text-slate-400 block pt-1">Company: M/S Sharma & Co.</span>
                  </div>
                </div>

                <div className="p-4 rounded-xl bg-blue-950/20 border border-blue-900/40 text-xs text-blue-300 flex items-start gap-2">
                  <CheckCircle2 className="h-4 w-4 text-blue-400 mt-0.5 shrink-0" />
                  <div>
                    <span className="font-semibold block">Never Auto-Posts Policy Active</span>
                    <span>All vouchers generated by AI remain in draft queue until human sign-off. Connector refusal logic active for remote hosts.</span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: User Role Management */}
          {activeTab === "users" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <p className="text-xs text-slate-400">
                  Assign user roles from Prompt 2 role set: Partner / Principal CA, Article / Intern, Staff Accountant, Firm Admin.
                </p>
                <button
                  onClick={() => setShowAddModal(true)}
                  className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold shadow-lg shadow-blue-900/30 transition-all"
                >
                  <UserPlus className="h-4 w-4" /> Add User
                </button>
              </div>

              {/* Users Table */}
              <div className="bg-slate-950 border border-slate-800 rounded-2xl overflow-hidden">
                <table className="w-full text-left text-xs text-slate-300">
                  <thead className="bg-slate-900/80 text-slate-400 border-b border-slate-800 uppercase tracking-wider text-[10px] font-semibold">
                    <tr>
                      <th className="px-5 py-3.5">Full Name</th>
                      <th className="px-5 py-3.5">Email</th>
                      <th className="px-5 py-3.5">Role</th>
                      <th className="px-5 py-3.5">UI-11 Display PII Test</th>
                      <th className="px-5 py-3.5">Created Date</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                    {users.map(u => (
                      <tr key={u.id} className="hover:bg-slate-900/40 transition-colors">
                        <td className="px-5 py-3.5 font-sans font-semibold text-slate-200">{u.full_name}</td>
                        <td className="px-5 py-3.5 text-slate-300">{u.email}</td>
                        <td className="px-5 py-3.5">
                          <span className={cn(
                            "px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider border font-sans",
                            u.role === "partner" ? "bg-amber-950/60 text-amber-400 border-amber-800" :
                            u.role === "firm_admin" ? "bg-purple-950/60 text-purple-400 border-purple-800" :
                            u.role === "staff" ? "bg-blue-950/60 text-blue-400 border-blue-800" :
                            "bg-slate-800 text-slate-400 border-slate-700"
                          )}>
                            {u.role}
                          </span>
                        </td>
                        <td className="px-5 py-3.5">
                          {/* UI-11 Display-layer role PII test */}
                          <RoleMaskedText text="ABCDE1234F" sensitiveType="PAN" userRole={u.role} />
                        </td>
                        <td className="px-5 py-3.5 text-slate-400">{u.created_at}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Add User Modal */}
              {showAddModal && (
                <div className="fixed inset-0 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4 z-50">
                  <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full p-6 space-y-4 shadow-2xl">
                    <h3 className="text-base font-bold text-slate-100 flex items-center gap-2">
                      <UserPlus className="h-5 w-5 text-blue-400" /> Create New Firm User
                    </h3>
                    <form onSubmit={handleAddUser} className="space-y-3 text-xs">
                      <div>
                        <label className="text-slate-400 block mb-1 font-medium">Full Name</label>
                        <input
                          type="text"
                          required
                          value={newName}
                          onChange={e => setNewName(e.target.value)}
                          placeholder="e.g. Suresh Patel"
                          className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-slate-200 focus:outline-none focus:border-blue-500"
                        />
                      </div>
                      <div>
                        <label className="text-slate-400 block mb-1 font-medium">Email Address</label>
                        <input
                          type="email"
                          required
                          value={newEmail}
                          onChange={e => setNewEmail(e.target.value)}
                          placeholder="suresh@firm-ca.in"
                          className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-slate-200 focus:outline-none focus:border-blue-500"
                        />
                      </div>
                      <div>
                        <label className="text-slate-400 block mb-1 font-medium">Assigned Role</label>
                        <select
                          value={newRole}
                          onChange={e => setNewRole(e.target.value as any)}
                          className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-slate-200 focus:outline-none"
                        >
                          <option value="staff">Staff Accountant (GST & Notice Drafts)</option>
                          <option value="article">Article / Intern (Voucher Review Only)</option>
                          <option value="partner">Partner / Principal CA (Sign-off Authority)</option>
                          <option value="firm_admin">Firm Admin (System Settings)</option>
                        </select>
                      </div>

                      <div className="flex gap-2 pt-3">
                        <button
                          type="button"
                          onClick={() => setShowAddModal(false)}
                          className="w-1/2 py-2 rounded-xl border border-slate-700 text-slate-300 font-semibold hover:bg-slate-800"
                        >
                          Cancel
                        </button>
                        <button
                          type="submit"
                          disabled={creating}
                          className="w-1/2 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white font-semibold flex items-center justify-center gap-1.5"
                        >
                          {creating ? <Loader2 className="h-4 w-4 animate-spin" /> : "Save User"}
                        </button>
                      </div>
                    </form>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 3: Per-Client-Company Data Isolation View */}
          {activeTab === "rls" && (
            <div className="space-y-4">
              <div className="p-4 rounded-xl bg-emerald-950/20 border border-emerald-900/40 text-xs text-emerald-300 flex items-start gap-2">
                <Shield className="h-4 w-4 text-emerald-400 mt-0.5 shrink-0" />
                <div>
                  <span className="font-semibold block">PostgreSQL Row-Level Security (RLS) Active</span>
                  <span>
                    Tenant isolation is enforced structurally at the database layer (NFR-Security-2).
                    Cross-tenant query attempts trigger an immediate security alert and logged security event.
                  </span>
                </div>
              </div>

              <div className="bg-slate-950 border border-slate-800 rounded-2xl overflow-hidden">
                <table className="w-full text-left text-xs text-slate-300">
                  <thead className="bg-slate-900/80 text-slate-400 border-b border-slate-800 uppercase tracking-wider text-[10px] font-semibold">
                    <tr>
                      <th className="px-5 py-3.5">Client Company Name</th>
                      <th className="px-5 py-3.5">Tally Reference</th>
                      <th className="px-5 py-3.5">RLS Policy Status</th>
                      <th className="px-5 py-3.5">Postgres Session Isolation Scope</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                    {CLIENT_COMPANIES_RLS.map(c => (
                      <tr key={c.client_company_id} className="hover:bg-slate-900/40 transition-colors">
                        <td className="px-5 py-3.5 font-sans font-semibold text-slate-200">{c.name}</td>
                        <td className="px-5 py-3.5 text-slate-300">{c.tally_company_ref}</td>
                        <td className="px-5 py-3.5">
                          <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-950 text-emerald-400 border border-emerald-800 font-sans">
                            {c.rls_policy_status}
                          </span>
                        </td>
                        <td className="px-5 py-3.5 text-slate-400">{c.isolation_scope}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
