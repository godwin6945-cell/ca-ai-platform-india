"use client"

import React from "react"
import { EyeOff } from "lucide-react"

/**
 * UI-11 Role-Based Display-Layer PII Masking Component.
 *
 * Enforces display-layer PII masking keyed on user role.
 * If the current user role is NOT "partner" or "firm_admin" (e.g. "article" or "staff"),
 * sensitive PII values (PAN, GSTIN, Aadhaar, Phone, Bank Account) are displayed masked
 * even if the underlying API storage record returns unmasked raw data.
 */

interface RoleMaskedTextProps {
  text: string
  sensitiveType?: "PAN" | "GSTIN" | "AADHAAR" | "PHONE" | "BANK" | "GENERAL"
  userRole: string
  className?: string
}

export function maskValueByRole(
  text: string,
  userRole: string,
  sensitiveType: "PAN" | "GSTIN" | "AADHAAR" | "PHONE" | "BANK" | "GENERAL" = "GENERAL"
): { maskedText: string; isMasked: boolean } {
  const normalizedRole = (userRole || "").toLowerCase().trim()
  const privilegedRoles = ["partner", "firm_admin"]

  // Partners and Firm Admins can view unmasked PII
  if (privilegedRoles.includes(normalizedRole)) {
    return { maskedText: text, isMasked: false }
  }

  if (!text) return { maskedText: text, isMasked: false }

  // Non-privileged roles (article / staff / client) see masked values
  let masked = text
  switch (sensitiveType) {
    case "PAN":
      // Show first 2 and last 1 char: AB***1234*
      if (text.length === 10) {
        masked = `${text.slice(0, 2)}*****${text.slice(7)}`
      } else {
        masked = "<PAN REDACTED>"
      }
      break
    case "GSTIN":
      // Show state code & last 3: 22*****0000*1Z5
      if (text.length === 15) {
        masked = `${text.slice(0, 2)}*********${text.slice(11)}`
      } else {
        masked = "<GSTIN REDACTED>"
      }
      break
    case "AADHAAR":
      masked = "XXXX-XXXX-" + (text.slice(-4) || "XXXX")
      break
    case "PHONE":
      masked = "+91 ***** " + (text.slice(-4) || "XXXX")
      break
    case "BANK":
      masked = "A/C *******" + (text.slice(-4) || "XXXX")
      break
    default:
      masked = text.replace(/[A-Z0-9]{4,}/g, "****")
      break
  }

  return { maskedText: masked, isMasked: true }
}

export function RoleMaskedText({
  text,
  sensitiveType = "GENERAL",
  userRole,
  className = ""
}: RoleMaskedTextProps) {
  const { maskedText, isMasked } = maskValueByRole(text, userRole, sensitiveType)

  return (
    <span className={`inline-flex items-center gap-1 ${className}`}>
      <span>{maskedText}</span>
      {isMasked && (
        <span
          className="inline-flex items-center text-[10px] text-amber-400 bg-amber-950/40 px-1 py-0.5 rounded border border-amber-800/50"
          title="PII masked for your role (UI-11 display protection). Partner sign-off required to unmask."
        >
          <EyeOff className="h-2.5 w-2.5" /> Masked
        </span>
      )}
    </span>
  )
}
