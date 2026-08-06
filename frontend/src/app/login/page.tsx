"use client"

import React, { useState } from "react"
import { useAuth, UserRole } from "@/context/auth-context"
import { ShieldCheck, Lock, Mail, Building, LogIn } from "lucide-react"

export default function LoginPage() {
  const { login } = useAuth()
  const [email, setEmail] = useState("partner@sharmaca.in")
  const [password, setPassword] = useState("password123")
  const [firmName, setFirmName] = useState("Sharma & Associates CA")
  const [role, setRole] = useState<UserRole>("partner")
  const [fullName, setFullName] = useState("CA Rajesh Sharma")

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    // Simulated JWT login response
    const mockToken = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.mock_jwt_token"
    login(mockToken, {
      id: "usr-" + Math.random().toString(36).substring(2, 7),
      email,
      full_name: fullName,
      firm_id: "firm-101",
      role
    })
    window.location.href = "/"
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-950 p-4">
      <div className="w-full max-w-md p-8 rounded-2xl bg-slate-900 border border-slate-800 space-y-6 shadow-2xl">
        <div className="text-center space-y-2">
          <div className="inline-flex p-3 rounded-xl bg-blue-600/10 border border-blue-500/20 text-blue-400 mb-1">
            <ShieldCheck className="h-8 w-8" />
          </div>
          <h1 className="text-xl font-bold text-slate-100">CA AI Platform Login</h1>
          <p className="text-xs text-slate-400">DPDP Act 2023 Multi-Tenant Workstation</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Full Name</label>
            <div className="relative">
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">CA Firm Name</label>
            <div className="relative">
              <input
                type="text"
                value={firmName}
                onChange={(e) => setFirmName(e.target.value)}
                required
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Email Address</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-blue-500"
            />
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-blue-500"
            />
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Select Role</label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as UserRole)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-blue-500"
            >
              <option value="partner">Partner / Principal CA</option>
              <option value="article">Article / Intern</option>
              <option value="staff">Staff Accountant</option>
              <option value="firm_admin">Firm Admin</option>
            </select>
          </div>

          <button
            type="submit"
            className="w-full bg-blue-600 hover:bg-blue-500 text-white font-medium py-2.5 rounded-lg text-sm transition-colors flex items-center justify-center gap-2 mt-2"
          >
            <LogIn className="h-4 w-4" /> Authenticate & Access Workspace
          </button>
        </form>

        <p className="text-[11px] text-center text-slate-500">
          Enforces PostgreSQL RLS with <code className="text-blue-400 font-mono">app.current_firm_id</code> session context.
        </p>
      </div>
    </div>
  )
}
