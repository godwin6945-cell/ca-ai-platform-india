"use client"

import React from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useAuth, UserRole } from "@/context/auth-context"
import {
  FileText,
  AlertTriangle,
  Bot,
  FileCheck,
  Building2,
  History,
  ShieldCheck,
  HardDrive,
  UserCheck
} from "lucide-react"

interface NavItem {
  label: string
  href: string
  icon: any
  allowedRoles: UserRole[]
}

const NAV_ITEMS: NavItem[] = [
  { label: "Bill Review", href: "/bill-review", icon: FileText, allowedRoles: ["partner", "article", "staff", "firm_admin"] },
  { label: "GST Mismatches", href: "/gst-mismatches", icon: AlertTriangle, allowedRoles: ["partner", "staff", "firm_admin"] },
  { label: "Tax Assistant", href: "/tax-assistant", icon: Bot, allowedRoles: ["partner", "staff", "firm_admin"] },
  { label: "Notice Drafting", href: "/notice-drafting", icon: FileCheck, allowedRoles: ["partner", "staff"] },
  { label: "Firm Admin", href: "/firm-admin", icon: Building2, allowedRoles: ["partner", "firm_admin"] },
  { label: "Audit Trail", href: "/audit-trail", icon: History, allowedRoles: ["partner", "firm_admin"] },
]

export function Sidebar() {
  const pathname = usePathname()
  const { user, login } = useAuth()

  const currentRole: UserRole = user?.role || "partner"

  const filteredNavItems = NAV_ITEMS.filter((item) =>
    item.allowedRoles.includes(currentRole)
  )

  const handleRoleSwitch = (newRole: UserRole) => {
    if (user) {
      login(user.id, { ...user, role: newRole })
    }
  }

  return (
    <aside className="w-64 bg-slate-950 text-slate-100 border-r border-slate-800 flex flex-col h-screen sticky top-0">
      {/* Header */}
      <div className="p-5 border-b border-slate-800 flex items-center gap-3">
        <div className="bg-blue-600 p-2 rounded-lg text-white">
          <ShieldCheck className="h-6 w-6" />
        </div>
        <div>
          <h1 className="font-bold text-sm leading-tight text-slate-100">CA AI Platform</h1>
          <p className="text-xs text-slate-400 font-mono">India Region (ap-south-1)</p>
        </div>
      </div>

      {/* Role Switcher (Dev / Demo Helper) */}
      <div className="mx-4 my-3 p-2.5 rounded-lg bg-slate-900 border border-slate-800 space-y-1">
        <div className="flex items-center justify-between text-[11px] text-slate-400">
          <span className="flex items-center gap-1 font-medium text-slate-300">
            <UserCheck className="h-3 w-3 text-blue-400" /> Active Role:
          </span>
          <span className="font-mono text-blue-400 uppercase font-bold text-[10px]">{currentRole}</span>
        </div>
        <select
          value={currentRole}
          onChange={(e) => handleRoleSwitch(e.target.value as UserRole)}
          className="w-full bg-slate-950 border border-slate-800 text-xs text-slate-200 rounded px-2 py-1 focus:outline-none focus:border-blue-500"
        >
          <option value="partner">Partner / Principal CA</option>
          <option value="article">Article / Intern</option>
          <option value="staff">Staff Accountant</option>
          <option value="firm_admin">Firm Admin</option>
        </select>
      </div>

      {/* Tally Connector Status Pill */}
      <div className="mx-4 mb-4 p-2.5 rounded-lg bg-slate-900 border border-slate-800 flex items-center justify-between text-xs">
        <div className="flex items-center gap-2">
          <HardDrive className="h-4 w-4 text-emerald-400" />
          <span className="text-slate-300">Tally Sync Client</span>
        </div>
        <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-medium bg-emerald-950 text-emerald-400 border border-emerald-800">
          Ready
        </span>
      </div>

      {/* Navigation Links with Role Guard Filtering */}
      <nav className="flex-1 px-3 space-y-1 overflow-y-auto">
        {filteredNavItems.map((item) => {
          const Icon = item.icon
          const isActive = pathname === item.href
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-colors ${
                isActive
                  ? "bg-blue-600/10 text-blue-400 border border-blue-500/20"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-900"
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{item.label}</span>
            </Link>
          )
        })}
      </nav>

      {/* User Info & Compliance Note */}
      <div className="p-4 border-t border-slate-800 text-[11px] text-slate-500 space-y-1">
        <p className="font-semibold text-slate-300 truncate">{user?.full_name || "CA User"}</p>
        <p className="text-[10px] text-slate-400 truncate">{user?.email}</p>
        <p className="pt-2 text-[10px] text-emerald-400 font-semibold">DPDP Act 2023 RLS Active</p>
      </div>
    </aside>
  )
}
