import React from "react"
import Providers from "@/providers/query-provider"
import { AuthProvider } from "@/context/auth-context"
import { Sidebar } from "@/components/sidebar"
import "@/app/globals.css"

export const metadata = {
  title: "AI Platform for India's CAs",
  description: "Tally Prime–integrated, hybrid-cloud AI automation suite for Indian CA firms",
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className="dark">
      <body className="bg-slate-950 text-slate-50 min-h-screen flex antialiased">
        <Providers>
          <AuthProvider>
            <Sidebar />
            <main className="flex-1 overflow-y-auto p-8 bg-slate-900/50">
              {children}
            </main>
          </AuthProvider>
        </Providers>
      </body>
    </html>
  )
}
