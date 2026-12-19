'use client'

import { useState, useRef, useEffect, useCallback, useMemo } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  SparklesIcon,
  PaperAirplaneIcon,
  ArrowPathIcon,
  ChevronDownIcon,
  ChevronUpIcon,
  ExclamationCircleIcon,
  XMarkIcon
} from '@heroicons/react/24/outline'

interface Planet {
  name: string; sign: string; deg: number; house: string; retrograde?: boolean
}
interface BirthChart {
  ok: boolean; name?: string; birth?: string; city?: string
  sun?: string; moon?: string; asc?: string
  planets?: Planet[]; error?: string
}
interface Message {
  id: string; role: 'user' | 'assistant'; content: string; ts: Date
}

import { API_URL as API } from '@/lib/api'
import { useAuth } from '@/contexts/AuthContext'
import { logActivity } from './CommandHistory'

// ── Zodiac sign → glyph ────────────────────────────────────
const GLYPHS: Record<string, string> = {
  Ari:'♈', Tau:'♉', Gem:'♊', Can:'♋', Leo:'♌', Vir:'♍',
  Lib:'♎', Sco:'♏', Sag:'♐', Cap:'♑', Aqu:'♒', Pis:'♓',
}
const glyph = (s: string) => GLYPHS[s?.slice(0, 3)] ?? '✦'

// ── Planet name → compact label ────────────────────────────
const PLANET_GLYPHS: Record<string, string> = {
  Sun:'☉', Moon:'☽', Mercury:'☿', Venus:'♀', Mars:'♂',
  Jupiter:'♃', Saturn:'♄', Uranus:'♅', Neptune:'♆', Pluto:'♇',
  Chiron:'⚷', 'Mean Node':'☊', 'True Node':'☊',
}
const planetGlyph = (n: string) => PLANET_GLYPHS[n] ?? '●'

// ── Auth header helper ─────────────────────────────────────
function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = typeof localStorage !== 'undefined' ? localStorage.getItem('arvos_token') : null
  const h: Record<string, string> = { ...extra }
  if (token) h['Authorization'] = `Bearer ${token}`
  return h
}

interface AstrologyModeProps {
  /** Called after the first message of a new astrology conversation is saved to the DB */
  onConvSaved?: () => void
}

// ─────────────────────────────────────────────────────────────
export default function AstrologyMode({ onConvSaved }: AstrologyModeProps = {}) {
  const { user } = useAuth()

  // ── Birth form state ──────────────────────────────────────
  const [name,   setName]   = useState('')
  const [dob,    setDob]    = useState('')
  const [tob,    setTob]    = useState('')
  const [city,   setCity]   = useState('')
  const [nation, setNation] = useState('IN')
  const [formError, setFormError] = useState('')

  // ── Chart state ───────────────────────────────────────────
  const [chart,        setChart]        = useState<BirthChart | null>(null)
  const [chartLoading, setChartLoading] = useState(false)
  // Collapsible chart panel — starts expanded, user can collapse
  const [chartCollapsed, setChartCollapsed] = useState(false)

  // ── Chat state ────────────────────────────────────────────
  const [messages, setMessages] = useState<Message[]>([])
  const [input,    setInput]    = useState('')
  const [sending,  setSending]  = useState(false)

  // convId is scoped to the logged-in user so it is never shared with guest
  // sessions. It is regenerated whenever the user identity changes.
  const userId = user?.id ?? 'guest'
  const convId = useMemo(
    () => `astro-${userId}-${Date.now()}`,
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [userId]
  )

  // Track whether we have already notified the parent that this conv was saved
  const convSavedRef = useRef(false)
  useEffect(() => { convSavedRef.current = false }, [convId])

  const bottomRef   = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const chatScrollRef = useRef<HTMLDivElement>(null)

  // Auto-scroll chat to bottom on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // ── Generate birth chart ──────────────────────────────────
  const generateChart = async () => {
    setFormError('')
    if (!name.trim() || !dob || !tob || !city.trim()) {
      setFormError('Please fill in name, date of birth, time of birth and city.')
      return
    }
    const [year, month, day] = dob.split('-').map(Number)
    const [hour, minute]     = tob.split(':').map(Number)

    setChartLoading(true)
    const t0 = Date.now()
    try {
      const res = await fetch(`${API}/api/astrology/chart`, {
        method: 'POST',
        // Auth header keeps the recorded activity under the logged-in user
        // instead of the guest scope.
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ name: name.trim(), year, month, day, hour, minute, city: city.trim(), nation })
      })
      const data: BirthChart = await res.json()
      if (!data.ok) {
        setFormError(data.error || 'Chart calculation failed.')
        logActivity('astrology', `Birth chart: ${name.trim()}`, data.error || `HTTP ${res.status}`, 'browser', (Date.now() - t0) / 1000, false)
      } else {
        setChart(data)
        logActivity('astrology', `Birth chart: ${name.trim()} (${city.trim()})`, `Chart ready — Sun ${data.sun}, Moon ${data.moon}, Asc ${data.asc}`, 'browser', (Date.now() - t0) / 1000, true)
        setChartCollapsed(false)   // show chart when first generated
        setMessages([{
          id: 'intro', role: 'assistant',
          content:
            `✨ Birth chart ready for **${data.name}**!\n\n` +
            `☀️ Sun in **${data.sun}** · 🌙 Moon in **${data.moon}** · ⬆️ Ascendant in **${data.asc}**\n\n` +
            `Ask me anything — personality, relationships, career, transits, predictions or compatibility!`,
          ts: new Date()
        }])
      }
    } catch (err: any) {
      setFormError('Could not connect to backend. Is the server running?')
      logActivity('astrology', `Birth chart: ${name.trim()}`, err?.message || 'Backend unreachable', 'browser', (Date.now() - t0) / 1000, false)
    } finally {
      setChartLoading(false)
    }
  }

  // ── Send chat message ─────────────────────────────────────
  const sendMessage = useCallback(async (text: string) => {
    if (!text.trim() || sending) return
    const userMsg: Message = {
      id: Date.now().toString(), role: 'user',
      content: text.trim(), ts: new Date()
    }
    setMessages(prev => [...prev, userMsg])
    setInput('')
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }
    setSending(true)

    const asstId = `a-${Date.now()}`
    setMessages(prev => [...prev, { id: asstId, role: 'assistant', content: '', ts: new Date() }])

    try {
      const res = await fetch(`${API}/api/astrology/chat`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          message: text.trim(),
          chart_data: chart || undefined,
          conversation_id: convId
        })
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const reader  = res.body!.getReader()
      const decoder = new TextDecoder()
      let full = '', buf = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buf += decoder.decode(value, { stream: true })
        const lines = buf.split('\n'); buf = lines.pop() ?? ''
        for (const line of lines) {
          const t = line.trim()
          if (!t.startsWith('data:')) continue
          const raw = t.slice(5).trim()
          if (!raw) continue
          try {
            const d = JSON.parse(raw)
            if (d.content) {
              full += d.content
              setMessages(prev => prev.map(m => m.id === asstId ? { ...m, content: full } : m))
            }
          } catch { /* partial chunk */ }
        }
      }
      // Notify parent to refresh the history sidebar — only once per conversation
      if (!convSavedRef.current) {
        convSavedRef.current = true
        onConvSaved?.()
      }
    } catch (err: any) {
      setMessages(prev => prev.map(m =>
        m.id === asstId ? { ...m, content: `Error: ${err.message}` } : m
      ))
      logActivity('astrology', `Astrology chat: ${text.trim().slice(0, 80)}`, err?.message || 'Backend unreachable', 'browser', 0, false)
    } finally {
      setSending(false)
    }
  }, [chart, sending, convId])

  const handleKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(input) }
  }

  // ── Quick prompts (only shown when chart is ready) ────────
  const QUICK_PROMPTS = [
    'What does my Sun sign reveal about my personality?',
    'Interpret my Moon sign for emotional patterns',
    'What career suits my birth chart?',
    'Tell me about my love life based on Venus',
    'What are my biggest challenges this year?',
    'Am I compatible with a Scorpio?',
  ]

  // ─────────────────────────────────────────────────────────
  // LAYOUT: The outer div is h-full flex flex-col.
  //   Row A: header            — flex-shrink-0 (fixed height)
  //   Row B: birth form        — flex-shrink-0 (only visible before chart)
  //   Row C: chart panel       — flex-shrink-0 (collapsible, bounded height)
  //   Row D: chat messages     — flex-1 min-h-0 overflow-y-auto (fills remaining space)
  //   Row E: quick prompts     — flex-shrink-0 (optional, small)
  //   Row F: input bar         — flex-shrink-0 (always pinned at bottom)
  // ─────────────────────────────────────────────────────────
  return (
    <div className="h-full flex flex-col overflow-hidden">

      {/* ── Row A: Header ────────────────────────────────── */}
      <div className="flex-shrink-0 flex items-center gap-3 px-4 py-3 border-b border-slate-800/60 bg-slate-900/40">
        <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-500 via-purple-500 to-pink-500 flex items-center justify-center flex-shrink-0">
          <SparklesIcon className="w-4 h-4 text-white" />
        </div>
        <div className="flex-1 min-w-0">
          <h2 className="font-bold text-white text-sm leading-tight">Astrologer Mode</h2>
          <p className="text-[11px] text-slate-500 truncate">
            {chart?.ok
              ? `${chart.name} · ☀️ ${chart.sun} · 🌙 ${chart.moon} · ⬆️ ${chart.asc}`
              : 'Real ephemeris-based birth chart analysis'}
          </p>
        </div>
        {/* New chart button — only shown after chart is generated */}
        {chart?.ok && (
          <button
            onClick={() => { setChart(null); setMessages([]); setChartCollapsed(false) }}
            className="flex-shrink-0 flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] text-slate-400 hover:text-red-400 hover:bg-red-900/20 transition-colors border border-slate-700/50"
          >
            <XMarkIcon className="w-3.5 h-3.5" /> New chart
          </button>
        )}
      </div>

      {/* ── Row B: Birth form (hidden once chart is ready) ── */}
      {!chart && (
        <div className="flex-shrink-0 px-4 py-3 border-b border-slate-800/60 overflow-y-auto" style={{ maxHeight: '55%' }}>
          <p className="text-xs font-semibold text-purple-300 uppercase tracking-wide mb-3">Enter Birth Details</p>
          <div className="grid grid-cols-2 gap-2 mb-3">
            {/* Name spans full width */}
            <div className="col-span-2">
              <label className="text-[11px] text-slate-500 mb-1 block">Full Name</label>
              <input value={name} onChange={e => setName(e.target.value)}
                placeholder="e.g. Arjun Sharma"
                className="w-full px-3 py-2 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-500 mb-1 block">Date of Birth</label>
              <input type="date" value={dob} onChange={e => setDob(e.target.value)}
                className="w-full px-3 py-2 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-500 mb-1 block">Birth Time (exact)</label>
              <input type="time" value={tob} onChange={e => setTob(e.target.value)}
                className="w-full px-3 py-2 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-500 mb-1 block">Birth City</label>
              <input value={city} onChange={e => setCity(e.target.value)}
                placeholder="e.g. Mumbai"
                className="w-full px-3 py-2 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-500 mb-1 block">Country Code</label>
              <input value={nation} onChange={e => setNation(e.target.value.toUpperCase())}
                placeholder="IN / US / GB"
                maxLength={2}
                className="w-full px-3 py-2 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500 uppercase"
              />
            </div>
          </div>

          {formError && (
            <div className="flex items-center gap-2 text-red-400 text-xs mb-3">
              <ExclamationCircleIcon className="w-4 h-4 flex-shrink-0" />
              {formError}
            </div>
          )}

          <button onClick={generateChart} disabled={chartLoading}
            className="w-full py-2.5 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 rounded-xl text-white font-semibold text-sm transition-all disabled:opacity-60 flex items-center justify-center gap-2"
          >
            {chartLoading
              ? <><ArrowPathIcon className="w-4 h-4 animate-spin" />Calculating chart…</>
              : '✨ Generate Birth Chart'}
          </button>
        </div>
      )}

      {/* ── Row C: Chart panel (collapsible) ──────────────── */}
      {chart?.ok && (
        <div className="flex-shrink-0 border-b border-slate-800/60">

          {/* Collapse toggle bar */}
          <button
            onClick={() => setChartCollapsed(v => !v)}
            className="w-full flex items-center justify-between px-4 py-2 bg-slate-900/60 hover:bg-slate-800/60 transition-colors group"
          >
            <div className="flex items-center gap-3 text-xs text-slate-400 group-hover:text-slate-200 transition-colors">
              <span className="flex gap-3">
                <span>☀️ <span className="text-white font-medium">{chart.sun}</span></span>
                <span>🌙 <span className="text-white font-medium">{chart.moon}</span></span>
                <span>⬆️ <span className="text-white font-medium">{chart.asc}</span></span>
              </span>
              <span className="text-slate-600">·</span>
              <span className="text-slate-500">{chart.name} · {chart.birth}</span>
            </div>
            <div className="flex items-center gap-1 text-slate-500 group-hover:text-slate-300 transition-colors">
              <span className="text-[11px]">{chartCollapsed ? 'Show chart' : 'Hide chart'}</span>
              {chartCollapsed
                ? <ChevronDownIcon className="w-3.5 h-3.5" />
                : <ChevronUpIcon   className="w-3.5 h-3.5" />
              }
            </div>
          </button>

          {/* Collapsible planet grid */}
          <AnimatePresence initial={false}>
            {!chartCollapsed && (
              <motion.div
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: 'auto', opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.22, ease: 'easeInOut' }}
                className="overflow-hidden"
              >
                <div className="px-4 py-2.5 bg-slate-900/30">
                  {chart.planets && chart.planets.length > 0 ? (
                    <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-5 lg:grid-cols-6 gap-1.5">
                      {chart.planets.map((p, i) => (
                        <div key={i}
                          className="flex items-center gap-1.5 bg-slate-800/70 rounded-lg px-2 py-1.5 text-[11px] min-w-0"
                          title={`${p.name}: ${p.sign} ${p.deg}° House ${p.house}${p.retrograde ? ' (Retrograde)' : ''}`}
                        >
                          <span className="text-purple-300 flex-shrink-0 text-xs w-4 text-center">
                            {planetGlyph(p.name)}
                          </span>
                          <span className="text-slate-400 truncate flex-shrink-0 w-12 hidden sm:block">
                            {p.name}
                          </span>
                          <span className="text-white font-medium flex-shrink-0">
                            {glyph(p.sign)}{p.sign}
                          </span>
                          <span className="text-slate-500 flex-shrink-0 ml-auto hidden md:block">
                            {p.deg.toFixed(0)}°
                          </span>
                          {p.retrograde && (
                            <span className="text-orange-400 flex-shrink-0 text-[10px]">Rx</span>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500 text-center py-1">No planet data available</p>
                  )}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}

      {/* ── Row D: Chat messages (flex-1, independent scroll) ── */}
      <div
        ref={chatScrollRef}
        className="flex-1 min-h-0 overflow-y-auto px-4 py-3 space-y-3"
      >
        {messages.length === 0 && !chart && (
          <div className="flex flex-col items-center justify-center h-full text-center text-slate-600 gap-3 py-8">
            <SparklesIcon className="w-10 h-10 opacity-30" />
            <p className="text-sm">Fill in your birth details above to generate your chart,<br/>then ask me anything about it.</p>
          </div>
        )}

        <AnimatePresence initial={false}>
          {messages.map(m => (
            <motion.div
              key={m.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.18 }}
              className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div className={`max-w-[85%] px-4 py-3 rounded-2xl text-sm leading-relaxed whitespace-pre-wrap break-words ${
                m.role === 'user'
                  ? 'bg-gradient-to-br from-indigo-600/80 to-purple-600/80 text-white'
                  : 'bg-slate-800/80 text-slate-200 border border-purple-500/20'
              }`}>
                {m.content ? m.content : (
                  <span className="flex gap-1 items-center py-0.5">
                    {[0, 150, 300].map(d => (
                      <span key={d} className="w-2 h-2 bg-purple-400 rounded-full animate-bounce"
                        style={{ animationDelay: `${d}ms` }} />
                    ))}
                  </span>
                )}
                <p className="text-[10px] opacity-40 mt-1.5 text-right">
                  {m.ts.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </p>
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
        <div ref={bottomRef} />
      </div>

      {/* ── Row E: Quick prompts (only when chart is ready) ── */}
      {chart?.ok && messages.length > 0 && (
        <div className="flex-shrink-0 px-4 py-2 border-t border-slate-800/50 flex flex-wrap gap-1.5">
          {QUICK_PROMPTS.map((q, i) => (
            <button key={i} onClick={() => sendMessage(q)} disabled={sending}
              className="px-2.5 py-1 text-[11px] bg-slate-800/60 hover:bg-slate-700/60 border border-slate-700/40 hover:border-purple-500/40 rounded-xl text-slate-400 hover:text-slate-200 transition-all disabled:opacity-40 whitespace-nowrap"
            >
              {q}
            </button>
          ))}
        </div>
      )}

      {/* ── Row F: Input bar (always pinned at bottom) ──────── */}
      {chart?.ok && (
        <div className="flex-shrink-0 px-4 py-3 border-t border-slate-800/60 bg-slate-900/50">
          <div className="flex items-end gap-2">
            <textarea
              ref={textareaRef}
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={handleKey}
              placeholder="Ask about your chart, transits, compatibility…"
              rows={1}
              disabled={sending}
              className="flex-1 px-4 py-2.5 bg-slate-800/60 border border-slate-700/50 rounded-xl resize-none focus:outline-none focus:ring-2 focus:ring-purple-500 text-white placeholder-slate-500 text-sm"
              style={{ minHeight: 42, maxHeight: 120 }}
              onInput={e => {
                const t = e.currentTarget
                t.style.height = 'auto'
                t.style.height = `${Math.min(t.scrollHeight, 120)}px`
              }}
            />
            <button
              onClick={() => sendMessage(input)}
              disabled={!input.trim() || sending}
              className="p-2.5 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 rounded-xl text-white disabled:opacity-40 transition-all flex-shrink-0"
              title="Send"
            >
              {sending
                ? <ArrowPathIcon className="w-4 h-4 animate-spin" />
                : <PaperAirplaneIcon className="w-4 h-4" />
              }
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
