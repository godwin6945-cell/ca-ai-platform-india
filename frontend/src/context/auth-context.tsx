"use client"

import React, { createContext, useContext, useState, useEffect } from "react"

export type UserRole = "partner" | "article" | "staff" | "firm_admin" | "client"

export interface User {
  id: str
  email: string
  full_name?: string
  firm_id: string
  role: UserRole
}

interface AuthContextType {
  user: User | null
  token: string | null
  login: (token: string, user: User) => void
  logout: () => void
  isAuthenticated: boolean
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [token, setToken] = useState<string | null>(null)

  useEffect(() => {
    // Load cached session from localStorage if present
    const storedToken = localStorage.getItem("ca_ai_token")
    const storedUser = localStorage.getItem("ca_ai_user")
    if (storedToken && storedUser) {
      try {
        setToken(storedToken)
        setUser(JSON.parse(storedUser))
      } catch (e) {
        localStorage.removeItem("ca_ai_token")
        localStorage.removeItem("ca_ai_user")
      }
    } else {
      // Default fallback mock user as Partner for development testing
      const mockUser: User = {
        id: "usr-mock-001",
        email: "partner@cafirm.in",
        full_name: "CA Rajesh Sharma (Partner)",
        firm_id: "firm-mock-101",
        role: "partner"
      }
      setUser(mockUser)
    }
  }, [])

  const login = (newToken: string, newUser: User) => {
    setToken(newToken)
    setUser(newUser)
    localStorage.setItem("ca_ai_token", newToken)
    localStorage.setItem("ca_ai_user", JSON.stringify(newUser))
  }

  const logout = () => {
    setToken(null)
    setUser(null)
    localStorage.removeItem("ca_ai_token")
    localStorage.removeItem("ca_ai_user")
  }

  return (
    <AuthContext.Provider value={{ user, token, login, logout, isAuthenticated: !!user }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider")
  }
  return context
}
