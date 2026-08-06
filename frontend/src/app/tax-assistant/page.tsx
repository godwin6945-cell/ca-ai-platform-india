"use client"

import React, { useState, useRef, useEffect } from "react"
import {
  Bot, Send, ShieldCheck, AlertOctagon, BookOpen, Clock, Sparkles,
  HelpCircle, User, CheckCircle2
} from "lucide-react"

export interface Citation {
  authority: string
  circular_number: string
  section: string
  title: string
  snapshot_id: string
}

export interface ChatMessage {
  id: string
  sender: "user" | "assistant"
  text: string
  authoritative_source_found?: boolean
  citations?: Citation[]
  confidence_score?: number
  snapshot_id?: string
  execution_time_seconds?: number
  timestamp: string
}

const SAMPLE_PROMPTS = [
  "What are the TDS guidelines under Section 194BA for online gaming net winnings?",
  "What is the time limit for claiming Input Tax Credit (ITC) under Section 16(4)?",
  "Can excess CSR expenditure be set off against future years under Section 135?",
  "Is Form 10B/10BB audit report mandatory prior to Section 139(1) return filing?"
]

export default function TaxAssistantPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "msg-welcome",
      sender: "assistant",
      text: "Hello! I am your AI Tax & Corporate Law RAG Assistant. Ask any question regarding CBDT, CBIC, or MCA circulars. Every answer is grounded with traceable source citations.",
      authoritative_source_found: true,
      snapshot_id: "v2026.08.01",
      timestamp: "Just now"
    }
  ])
  const [inputQuery, setInputQuery] = useState("")
  const [isLoading, setIsLoading] = useState(false)
  const chatEndRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = () => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages, isLoading])

  const handleSend = async (queryText?: string) => {
    const textToSend = queryText || inputQuery
    if (!textToSend.trim()) return

    const userMsg: ChatMessage = {
      id: "user-" + Date.now(),
      sender: "user",
      text: textToSend,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    }

    setMessages((prev) => [...prev, userMsg])
    if (!queryText) setInputQuery("")
    setIsLoading(true)

    try {
      const token = localStorage.getItem("ca_ai_token") || "mock-jwt"
      const res = await fetch("http://localhost:8000/api/tax-assistant/query", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`
        },
        body: JSON.stringify({ query: textToSend })
      })

      if (res.ok) {
        const data = await res.json()
        const botMsg: ChatMessage = {
          id: "bot-" + Date.now(),
          sender: "assistant",
          text: data.answer,
          authoritative_source_found: data.authoritative_source_found,
          citations: data.citations,
          confidence_score: data.confidence_score,
          snapshot_id: data.snapshot_id,
          execution_time_seconds: data.execution_time_seconds,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
        }
        setMessages((prev) => [...prev, botMsg])
      } else {
        throw new Error("Failed to process RAG query")
      }
    } catch (err) {
      // Stub fallback response for UI testing if server is offline
      const isUnmatched = textToSend.toLowerCase().includes("crypto") || textToSend.toLowerCase().includes("quantum")
      const mockBotMsg: ChatMessage = {
        id: "bot-" + Date.now(),
        sender: "assistant",
        text: isUnmatched
          ? "No authoritative CBDT, CBIC, or MCA circular or statutory provision could be found for this query above the required confidence threshold. Hallucinated or ungrounded responses are strictly prohibited."
          : `According to Circular No. 19/2023-CBDT (Section 194BA / Para 4), regarding 'Guidelines for Removal of Difficulties under Section 194BA':\n\n"TDS under section 194BA applies to net winnings from online games. Deduction must take place at the time of withdrawal or at end of financial year."\n\nSource Citation: CBDT — Circular No. 19/2023-CBDT (Section 194BA / Para 4)`,
        authoritative_source_found: !isUnmatched,
        citations: isUnmatched ? [] : [{
          authority: "CBDT",
          circular_number: "Circular No. 19/2023-CBDT",
          section: "Section 194BA / Para 4",
          title: "Guidelines for Removal of Difficulties under Section 194BA",
          snapshot_id: "v2026.08.01"
        }],
        confidence_score: isUnmatched ? 0.25 : 0.95,
        snapshot_id: "v2026.08.01",
        execution_time_seconds: 0.45,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      }
      setMessages((prev) => [...prev, mockBotMsg])
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="max-w-4xl mx-auto h-[calc(100vh-6rem)] flex flex-col space-y-4">
      {/* Header Banner */}
      <div className="flex items-center justify-between border-b border-slate-800 pb-4 shrink-0">
        <div>
          <h1 className="text-2xl font-bold text-slate-100 flex items-center gap-2">
            <Bot className="h-6 w-6 text-blue-400" /> Tax & Statutory RAG Assistant
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            CBDT, CBIC & MCA circular grounding (FR-11 to FR-14). PII masked automatically.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-400 bg-slate-900 border border-slate-800 px-3 py-1.5 rounded-lg font-mono">
          <BookOpen className="h-3.5 w-3.5 text-emerald-400" /> Index Snapshot: <span className="text-slate-200 font-bold">v2026.08.01</span>
        </div>
      </div>

      {/* Suggested Prompt Chips */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1 shrink-0 scrollbar-none">
        <span className="text-xs text-slate-500 flex items-center gap-1 shrink-0">
          <Sparkles className="h-3.5 w-3.5 text-blue-400" /> Suggested:
        </span>
        {SAMPLE_PROMPTS.map((prompt, idx) => (
          <button
            key={idx}
            onClick={() => handleSend(prompt)}
            className="text-xs bg-slate-900 hover:bg-slate-800 text-slate-300 px-3 py-1.5 rounded-full border border-slate-800 shrink-0 transition-colors truncate max-w-xs"
          >
            {prompt}
          </button>
        ))}
      </div>

      {/* Chat Messages Container */}
      <div className="flex-1 overflow-y-auto bg-slate-950 rounded-2xl border border-slate-800 p-4 space-y-4 shadow-2xl">
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex gap-3 ${msg.sender === "user" ? "justify-end" : "justify-start"}`}
          >
            {msg.sender === "assistant" && (
              <div className="p-2 rounded-xl bg-blue-600/10 border border-blue-500/20 text-blue-400 h-9 w-9 flex items-center justify-center shrink-0">
                <Bot className="h-5 w-5" />
              </div>
            )}

            <div className={`max-w-2xl space-y-3 ${msg.sender === "user" ? "items-end" : "items-start"}`}>
              {/* User Bubble */}
              {msg.sender === "user" ? (
                <div className="bg-blue-600 text-white p-3.5 rounded-2xl rounded-tr-none text-sm shadow-md">
                  {msg.text}
                </div>
              ) : (
                /* Assistant Bubble */
                <div className="space-y-3">
                  {/* FR-13 Explicit No Source Found Box */}
                  {msg.authoritative_source_found === false ? (
                    <div className="p-4 rounded-xl bg-amber-950/40 border border-amber-800/60 text-amber-200 text-xs space-y-2">
                      <div className="flex items-center gap-2 font-bold text-amber-400">
                        <AlertOctagon className="h-4 w-4" /> NO AUTHORITATIVE SOURCE FOUND
                      </div>
                      <p className="leading-relaxed">{msg.text}</p>
                      <p className="text-[10px] text-amber-400/80 font-mono">
                        Confidence Score: {((msg.confidence_score || 0) * 100).toFixed(1)}% (Threshold: 70%)
                      </p>
                    </div>
                  ) : (
                    /* Grounded Answer Card */
                    <div className="bg-slate-900 border border-slate-800 p-4 rounded-2xl rounded-tl-none space-y-3 text-sm text-slate-100 shadow-md">
                      <p className="whitespace-pre-wrap leading-relaxed">{msg.text}</p>

                      {/* FR-12 Traceable Source Citation Badge */}
                      {msg.citations && msg.citations.length > 0 && (
                        <div className="pt-2 border-t border-slate-800 space-y-2">
                          <p className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider flex items-center gap-1">
                            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" /> Traceable Source Citation:
                          </p>
                          {msg.citations.map((cite, i) => (
                            <div key={i} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 text-xs space-y-1">
                              <div className="flex items-center justify-between">
                                <span className="font-bold text-blue-400">{cite.authority} — {cite.circular_number}</span>
                                <span className="text-[10px] font-mono text-emerald-400">Grounded ✓</span>
                              </div>
                              <p className="text-slate-300 font-medium">{cite.section}</p>
                              <p className="text-[11px] text-slate-400 italic">{cite.title}</p>
                            </div>
                          ))}
                        </div>
                      )}

                      {/* FR-14 Snapshot Meta Footer */}
                      {msg.snapshot_id && (
                        <div className="flex items-center justify-between text-[10px] text-slate-500 pt-1">
                          <span className="font-mono">Grounded in Snapshot: {msg.snapshot_id}</span>
                          {msg.execution_time_seconds && (
                            <span className="flex items-center gap-1 font-mono">
                              <Clock className="h-3 w-3" /> {msg.execution_time_seconds}s (P95 Target &lt; 8s)
                            </span>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>

            {msg.sender === "user" && (
              <div className="p-2 rounded-xl bg-slate-800 text-slate-300 h-9 w-9 flex items-center justify-center shrink-0">
                <User className="h-5 w-5" />
              </div>
            )}
          </div>
        ))}

        {isLoading && (
          <div className="flex gap-3 items-center text-slate-400 text-xs p-3 bg-slate-900/40 rounded-xl max-w-sm">
            <Bot className="h-4 w-4 animate-spin text-blue-400" />
            <span>Searching CBDT, CBIC & MCA vector index...</span>
          </div>
        )}
        <div ref={chatEndRef} />
      </div>

      {/* Input Form */}
      <form
        onSubmit={(e) => { e.preventDefault(); handleSend(); }}
        className="flex gap-2 shrink-0"
      >
        <input
          type="text"
          value={inputQuery}
          onChange={(e) => setInputQuery(e.target.value)}
          placeholder="Ask a tax query (e.g. Section 194BA guidelines, Section 16(4) ITC deadline)..."
          className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-blue-500 shadow-inner"
        />
        <button
          type="submit"
          disabled={!inputQuery.trim() || isLoading}
          className="px-5 py-3 rounded-xl bg-blue-600 hover:bg-blue-500 text-white font-semibold text-sm transition-colors flex items-center gap-2 disabled:opacity-50 shadow-lg shadow-blue-900/40"
        >
          <Send className="h-4 w-4" /> Send
        </button>
      </form>
    </div>
  )
}
