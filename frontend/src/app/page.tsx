'use client'

import { useState, useEffect, useRef, useCallback } from 'react'
import { motion, AnimatePresence, useMotionValue, useSpring, useTransform } from 'framer-motion'
import {
  MessageSquare,
  Mic,
  Grid,
  Menu,
  X,
  Sparkles,
  FileText,
  Music,
  PlayCircle,
  Settings,
  Clock,
  Brain,
  Volume2,
  Zap,
  Play,
  Radio,
  MapPin
} from 'lucide-react'
import { toast } from 'react-hot-toast'
import { API_URL } from '@/lib/api'
import { logActivity } from '@/components/CommandHistory'
import { ChatInterface }      from '@/components/ChatInterface'
import { AppLauncher }        from '@/components/AppLauncher'
import { FileScanner }        from '@/components/FileScanner'
import { MediaControls }      from '@/components/MediaControls'
import { SettingsPanel }      from '@/components/SettingsPanel'
import { StatusIndicator }    from '@/components/StatusIndicator'
import { NewsWidget }         from '@/components/NewsWidget'
import { WeatherWidget }      from '@/components/WeatherWidget'
import { CommandHistory }     from '@/components/CommandHistory'
import { MemoryPanel }        from '@/components/MemoryPanel'
import { FolderPermissions }  from '@/components/FolderPermissions'
import { AuthModal }          from '@/components/AuthModal'
import { UserMenu }           from '@/components/UserMenu'
import { ArvosLogo }          from '@/components/ArvosLogo'
import { EnergyRing }         from '@/components/EnergyRing'
import { LiveActivityChart }  from '@/components/LiveActivityChart'
import { useSettings }        from '@/contexts/SettingsContext'
import { useAuth }            from '@/contexts/AuthContext'
import { playNotificationSound, fireDesktopNotification } from '@/lib/notifications'
import dynamic from 'next/dynamic'

// Leaflet and face-api.js need browser APIs (window, document) — disable SSR
const EmergencyFinder = dynamic(
  () => import('@/components/EmergencyFinder').then(m => m.EmergencyFinder),
  { ssr: false, loading: () => (
    <div className="flex items-center justify-center h-full">
      <p className="text-slate-500 text-sm">Loading Emergency Location Finder…</p>
    </div>
  )}
)

type Tab = 'chat' | 'voice' | 'dashboard' | 'emergency'
type VoiceState = 'idle' | 'listening' | 'thinking' | 'speaking'

// ── Root page ─────────────────────────────────────────────────
export default function Home() {
  const [activeTab, setActiveTab]     = useState<Tab>('voice')
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [isMobile, setIsMobile]       = useState(false)
  const [expandedSection, setExpandedSection] = useState<string | null>(null)
  const [authModalOpen, setAuthModalOpen] = useState(false)
  const [authMode, setAuthMode]       = useState<'login' | 'signup' | 'face-enroll'>('login')
  const [backendStatus, setBackendStatus] = useState<'connected'|'disconnected'|'connecting'>('connecting')

  const { settings } = useSettings()

  const addNotification = useCallback((message: string) => {
    if (!settings.notificationsEnabled) return
    toast.success(message)
    if (settings.soundAlerts) playNotificationSound()
    if (settings.desktopNotifications) fireDesktopNotification('ARVOS', message)
  }, [settings.notificationsEnabled, settings.soundAlerts, settings.desktopNotifications])

  const openAuth = (mode: 'login' | 'signup' | 'face-enroll') => {
    setAuthMode(mode)
    setAuthModalOpen(true)
  }

  // ── Backend status ping ──────────────────────────────────────
  useEffect(() => {
    let retryCount = 0
    const checkBackend = async () => {
      // Use longer timeout on first check — Render free tier takes up to 50s to wake
      const timeout = retryCount === 0 ? 60000 : 8000
      try {
        const controller = new AbortController()
        const tid = setTimeout(() => controller.abort(), timeout)
        const r = await fetch(`${API_URL}/api/ping`, { signal: controller.signal })
        clearTimeout(tid)
        if (r.ok) {
          setBackendStatus('connected')
          retryCount = 0
          return
        }
      } catch {
        // ping failed — try /api/health as secondary probe
      }
      try {
        const controller2 = new AbortController()
        const tid2 = setTimeout(() => controller2.abort(), timeout)
        const r2 = await fetch(`${API_URL}/api/health`, { signal: controller2.signal })
        clearTimeout(tid2)
        if (r2.ok) { setBackendStatus('connected'); retryCount = 0; return }
      } catch {
        // both probes failed
      }
      retryCount++
      // Only show disconnected after 3 consecutive failures (not just 2)
      setBackendStatus(retryCount >= 3 ? 'disconnected' : 'connecting')
    }
    checkBackend()
    const id = setInterval(checkBackend, 30000)
    return () => clearInterval(id)
  }, [])

  useEffect(() => {
    const check = () => setIsMobile(window.innerWidth < 768)
    check()
    window.addEventListener('resize', check)
    return () => window.removeEventListener('resize', check)
  }, [])

  return (
    <div className="min-h-screen text-white font-sans overflow-hidden">
      <div className="flex h-screen">
        <Sidebar
          activeTab={activeTab} setActiveTab={setActiveTab}
          isOpen={sidebarOpen} onToggle={() => setSidebarOpen(v => !v)}
          isMobile={isMobile} status={backendStatus}
        />
        <main className="flex-1 flex flex-col min-w-0">
          <Header activeTab={activeTab} onMenuClick={() => setSidebarOpen(v => !v)} isMobile={isMobile} onOpenAuth={openAuth} />
          <div className="flex-1 overflow-hidden">
            <AnimatePresence mode="wait">
              {activeTab === 'chat' && (
                <motion.div key="chat" initial={{ opacity:0,scale:0.98 }} animate={{ opacity:1,scale:1 }} exit={{ opacity:0,scale:0.98 }} transition={{ duration:0.2 }} className="h-full">
                  <ChatInterface addNotification={addNotification} />
                </motion.div>
              )}
              {activeTab === 'voice' && (
                <motion.div key="voice" initial={{ opacity:0,scale:0.98 }} animate={{ opacity:1,scale:1 }} exit={{ opacity:0,scale:0.98 }} transition={{ duration:0.2 }} className="h-full overflow-y-auto">
                  <VoiceAssistantPage addNotification={addNotification} />
                </motion.div>
              )}
              {activeTab === 'dashboard' && (
                <motion.div key="dashboard" initial={{ opacity:0,scale:0.98 }} animate={{ opacity:1,scale:1 }} exit={{ opacity:0,scale:0.98 }} transition={{ duration:0.2 }} className="h-full overflow-y-auto p-6">
                  <DashboardPage
                    addNotification={addNotification}
                    expandedSection={expandedSection}
                    toggleSection={s => setExpandedSection(v => v===s ? null : s)}
                  />
                </motion.div>
              )}
              {activeTab === 'emergency' && (
                <motion.div key="emergency" initial={{ opacity:0,scale:0.98 }} animate={{ opacity:1,scale:1 }} exit={{ opacity:0,scale:0.98 }} transition={{ duration:0.2 }} className="h-full">
                  <EmergencyFinder addNotification={addNotification} />
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </main>
      </div>
      <AuthModal isOpen={authModalOpen} onClose={() => setAuthModalOpen(false)} initialMode={authMode} />
    </div>
  )
}

// ── Sidebar ───────────────────────────────────────────────────
function Sidebar({ activeTab, setActiveTab, isOpen, onToggle, isMobile, status }: {
  activeTab: Tab; setActiveTab: (t: Tab) => void
  isOpen: boolean; onToggle: () => void
  isMobile: boolean; status: 'connected'|'disconnected'|'connecting'
}) {
  const navItems = [
    { id:'chat'      as Tab, icon: MessageSquare, label:'Chat'      },
    { id:'voice'     as Tab, icon: Mic,           label:'Voice'     },
    { id:'dashboard' as Tab, icon: Grid,          label:'Dashboard' },
    { id:'emergency' as Tab, icon: MapPin,         label:'Location Finder' },
  ]
  if (isMobile && !isOpen) return null
  return (
    <>
      {isMobile && isOpen && <div className="fixed inset-0 bg-black/70 z-40 backdrop-blur-sm" onClick={onToggle} />}
      <motion.aside initial={false}
        animate={{ width: isOpen ? (isMobile ? '100%' : 280) : 80, x: isMobile && !isOpen ? -280 : 0 }}
        style={{ backgroundImage: 'linear-gradient(180deg, rgba(6,182,212,0.03) 0%, transparent 50%, rgba(139,92,246,0.03) 100%)' }}
        className="fixed md:relative z-50 h-full bg-midnight-navy/80 backdrop-blur-2xl border-r border-aurora-cyan/10 shadow-[0_0_30px_rgba(6,182,212,0.05)] flex flex-col shadow-2xl"
      >
        <div className="p-6 border-b border-aurora-cyan/10 relative">
          <div className="absolute inset-0 opacity-20 pointer-events-none"
            style={{ background: 'radial-gradient(ellipse at center, rgba(6,182,212,0.15) 0%, transparent 70%)', animation: 'breathing 4s ease-in-out infinite' }} />
          <div className="flex items-center gap-3 relative z-10">
            {isOpen ? (
              <motion.div initial={{ opacity:0,x:-20 }} animate={{ opacity:1,x:0 }} className="flex items-center gap-2 flex-1 min-w-0">
                <ArvosLogo variant="horizontal" size={44} showGlow className="opacity-90" />
              </motion.div>
            ) : (
              <ArvosLogo variant="emblem" size={40} showGlow />
            )}
            {isMobile && isOpen && (
              <button onClick={onToggle} className="ml-auto p-2 hover:bg-aurora-cyan/10 rounded-xl transition-colors flex-shrink-0">
                <X className="w-5 h-5" />
              </button>
            )}
          </div>
        </div>
        <nav className="flex-1 p-4 space-y-2 relative">
          {navItems.map(item => (
            <button key={item.id}
              onClick={() => { setActiveTab(item.id); if (isMobile) onToggle() }}
              className={`w-full flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-300 relative overflow-hidden group ${
                activeTab === item.id
                  ? 'text-cyan-400 border border-cyan-500/20'
                  : 'text-white/50 hover:text-white'
              }`}
            >
              {activeTab === item.id && (
                <motion.div layoutId="active-nav-indicator"
                  className="absolute inset-0 rounded-xl bg-gradient-to-r from-cyan-500/10 via-violet-600/10 to-purple-500/10"
                  transition={{ type: 'spring', stiffness: 300, damping: 30 }}
                />
              )}
              {/* Hover shimmer */}
              <span className="absolute inset-0 rounded-xl opacity-0 group-hover:opacity-100 bg-gradient-to-r from-transparent via-cyan-500/5 to-transparent transition-opacity duration-300 pointer-events-none" />
              {/* Active left bar */}
              <span className="absolute left-0 top-0 bottom-0 w-0.5 rounded-full"
                style={activeTab === item.id
                  ? { background: 'linear-gradient(to bottom, #06b6d4, #8b5cf6)', opacity: 1 }
                  : { opacity: 0 }} />
              <item.icon className="w-5 h-5 relative z-10" />
              {isOpen && <span className="font-medium whitespace-nowrap relative z-10">{item.label}</span>}
              {activeTab === item.id && isOpen && (
                <motion.div className="ml-auto w-1.5 h-1.5 rounded-full bg-cyan-400 relative z-10"
                  animate={{ scale:[1,1.5,1] }} transition={{ repeat:Infinity, duration:2 }} />
              )}
            </button>
          ))}
        </nav>
        <div className="p-4 border-t border-aurora-cyan/10">
          <StatusIndicator status={status} />
        </div>
      </motion.aside>
    </>
  )
}

// ── Header ────────────────────────────────────────────────────
function Header({ activeTab, onMenuClick, isMobile, onOpenAuth }: {
  activeTab: Tab; onMenuClick: () => void; isMobile: boolean
  onOpenAuth: (mode: 'login' | 'signup' | 'face-enroll') => void
}) {
  const titles: Record<Tab,string> = {
    chat:'Chat Interface', voice:'Voice Assistant', dashboard:'Smart Dashboard', emergency:'Emergency Location Finder'
  }
  return (
    <header className="h-16 bg-midnight-navy/60 backdrop-blur-2xl border-b border-aurora-cyan/10 flex items-center px-6 z-30">
      {isMobile && (
        <button onClick={onMenuClick} className="p-2 hover:bg-aurora-cyan/10 rounded-xl transition-colors mr-4">
          <Menu className="w-5 h-5" />
        </button>
      )}
      <h2 className="text-lg font-semibold bg-gradient-to-r from-cyan-400 to-violet-400 bg-clip-text text-transparent flex-1">
        {titles[activeTab]}
      </h2>
      <div className="flex-shrink-0">
        <UserMenu onOpenAuth={onOpenAuth} />
      </div>
    </header>
  )
}

// ── Auth header helper (defined once at module level) ─────────
function authHeaders(extra?: Record<string,string>): Record<string,string> {
  const token = typeof localStorage !== 'undefined' ? localStorage.getItem('arvos_token') : null
  const h: Record<string,string> = { ...extra }
  if (token) h['Authorization'] = `Bearer ${token}`
  return h
}

// ═══════════════════════════════════════════════════════════════
// VOICE ASSISTANT PAGE
// Architecture:
//   • Energy-based VAD via AnalyserNode (not browser timeout)
//   • SpeechRecognition runs in continuous mode purely for transcript
//   • VAD commits after 1.4 s of silence → sends to backend
//   • Backend decides whether to web-search, runs Ollama, streams SSE
//   • TTS plays back sentence-chunked (Chromium 200-char limit fix)
//   • Full session history shown inline
// ═══════════════════════════════════════════════════════════════
function VoiceAssistantPage({ addNotification }: { addNotification: (msg: string) => void }) {

  // ── Auth ──────────────────────────────────────────────────────
  const { user } = useAuth()

  // ── Settings from store ───────────────────────────────────────
  const {
    settings: {
      voiceEnabled,
      voiceStyle: storeVoiceStyle,
      voiceRate,
      voiceVolume,
      voiceRecognition,
      autoVoiceResponse,
    },
    updateSetting,
  } = useSettings()

  // ── UI State ──────────────────────────────────────────────────
  const [vs, setVs]       = useState<VoiceState>('idle')
  const [transcript, setTranscript]     = useState('')
  const [interimText, setInterimText]   = useState('')
  const [response, setResponse]         = useState('')
  const [sources, setSources]           = useState<{title:string;url:string}[]>([])
  const [responseSource, setResponseSource] = useState<'ai'|'web'|'local'>('ai')
  const [isSearching, setIsSearching]   = useState(false)
  const [voices, setVoices]             = useState<SpeechSynthesisVoice[]>([])
  const [selectedVoiceIdx, setSelectedVoiceIdx] = useState(-1)
  const [showControls, setShowControls] = useState(false)
  const [showVoiceList, setShowVoiceList] = useState(false)
  const [audioLevel, setAudioLevel]     = useState(0)
  const [history, setHistory]           = useState<{role:'user'|'assistant';text:string;src?:string}[]>([])
  const [showHistory, setShowHistory]   = useState(false)
  const [vadStatus, setVadStatus]           = useState('')
  const [liveTime, setLiveTime]             = useState('')

  // Persist voice history to localStorage — scoped to current user
  const voiceHistoryKey = `arvos_voice_history_${user?.id ?? 'guest'}`

  useEffect(() => {
    // On user change, reload history from the user-scoped key
    try {
      const saved = localStorage.getItem(voiceHistoryKey)
      if (saved) setHistory(JSON.parse(saved))
      else setHistory([])
    } catch {}
  }, [voiceHistoryKey])

  useEffect(() => {
    try { localStorage.setItem(voiceHistoryKey, JSON.stringify(history.slice(-100))) }
    catch {}
  }, [history, voiceHistoryKey])

  // Live IST clock from backend
  useEffect(() => {
    const tick = async () => {
      try {
        const r = await fetch(`${API_URL}/api/datetime`)
        const d = await r.json()
        setLiveTime(d.ist?.time ?? '')
      } catch {
        const now = new Date()
        const ist = new Date(now.getTime() + (5.5*60 - now.getTimezoneOffset())*60000)
        setLiveTime(ist.toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit',hour12:true}))
      }
    }
    tick()
    const id = setInterval(tick, 15000)
    return () => clearInterval(id)
  }, [])

  const voiceStyles = [
    { id:'polite',       name:'Polite',       rate:0.85, pitch:1.0  },
    { id:'friendly',     name:'Friendly',     rate:0.95, pitch:1.02 },
    { id:'casual',       name:'Casual',       rate:1.0,  pitch:0.98 },
    { id:'professional', name:'Professional', rate:0.8,  pitch:1.0  },
    { id:'excited',      name:'Excited',      rate:1.1,  pitch:1.08 },
    { id:'calm',         name:'Calm',         rate:0.75, pitch:0.95 },
  ]

  // ── Engine ref: ALL mutable state lives here (no stale closures) ──
  const E = useRef({
    rec:          null as any,
    active:       false,
    processing:   false,
    speaking:     false,
    restarts:     0,
    restartTimer: null as ReturnType<typeof setTimeout> | null,
    accumulated:  '',          // transcript accumulated across recognition sessions
    // VAD
    audioCtx:     null as AudioContext | null,
    analyser:     null as AnalyserNode | null,
    micStream:    null as MediaStream | null,
    rafId:        null as number | null,
    isSpeech:     false,
    silenceTimer: null as ReturnType<typeof setTimeout> | null,
    // TTS settings (synced from state via useEffect)
    volume:  0.9, speed: 1.0, style: 'friendly', voiceIdx: -1,
  })

  useEffect(() => { E.current.volume   = voiceVolume  }, [voiceVolume])
  useEffect(() => { E.current.speed    = voiceRate / 175  }, [voiceRate])
  useEffect(() => { E.current.style    = storeVoiceStyle  }, [storeVoiceStyle])
  useEffect(() => { E.current.voiceIdx = selectedVoiceIdx }, [selectedVoiceIdx])

  // ── Voices ───────────────────────────────────────────────────
  useEffect(() => {
    if (!window.speechSynthesis) return
    const load = () => { const v = window.speechSynthesis.getVoices(); if (v.length) setVoices(v) }
    load(); window.speechSynthesis.onvoiceschanged = load
  }, [])

  // ── Cleanup ───────────────────────────────────────────────────
  useEffect(() => () => {
    const e = E.current
    if (e.rafId)        cancelAnimationFrame(e.rafId)
    if (e.restartTimer) clearTimeout(e.restartTimer)
    if (e.silenceTimer) clearTimeout(e.silenceTimer)
    if (e.micStream)    e.micStream.getTracks().forEach(t => t.stop())
    if (e.rec)          { try { e.rec.abort() } catch {} }
    if (e.audioCtx && e.audioCtx.state !== 'closed') e.audioCtx.close()
    window.speechSynthesis?.cancel()
  }, [])

  // ── Pick best TTS voice ───────────────────────────────────────
  const pickVoice = useCallback((): SpeechSynthesisVoice | null => {
    const all = window.speechSynthesis.getVoices()
    const idx = E.current.voiceIdx
    if (idx >= 0 && idx < all.length) return all[idx]
    return (
      all.find(v => /zira|david|mark|aria|jenny|guy/i.test(v.name)) ??
      all.find(v => v.lang.startsWith('en')) ?? all[0] ?? null
    )
  }, [])

  // ── TTS with sentence chunking ────────────────────────────────
  const speak = useCallback((text: string) => {
    if (!window.speechSynthesis) return
    window.speechSynthesis.cancel()
    const e     = E.current
    const style = voiceStyles.find(s => s.id === e.style) ?? voiceStyles[1]
    const voice = pickVoice()

    e.speaking = true
    setVs('speaking')
    // Stop recognition while speaking (prevent self-echo)
    if (e.rec) { try { e.rec.abort() } catch {} e.rec = null }

    const chunks = (text.match(/[^.!?\n]+[.!?\n]*/g) ?? [text]).map(s => s.trim()).filter(Boolean)
    let i = 0
    const next = () => {
      if (i >= chunks.length) {
        e.speaking = false
        setVs('idle')
        if (e.active) e.restartTimer = setTimeout(() => startRecFn(), 500)
        return
      }
      const u = new SpeechSynthesisUtterance(chunks[i++])
      u.rate   = style.rate * e.speed
      u.volume = e.volume
      u.pitch  = style.pitch
      if (voice) u.voice = voice
      u.onend   = next
      u.onerror = (ev) => { console.warn('TTS:', ev.error); next() }
      window.speechSynthesis.speak(u)
    }
    next()
  }, [voiceStyles, pickVoice])

  // ── Backend call ──────────────────────────────────────────────
  const callAPI = useCallback(async (text: string) => {
    E.current.processing = true
    setVs('thinking')
    setResponse('')
    setSources([])
    setIsSearching(false)
    if (/latest|news|current|today|price|score|who won|search/i.test(text)) setIsSearching(true)

    try {
      const res = await fetch(`${API_URL}/api/chat/stream`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        // voice: true → backend tags this turn as a voice activity entry
        body: JSON.stringify({ message: text, voice: true }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)

      const reader  = res.body!.getReader()
      const decoder = new TextDecoder()
      let full = '', buf = ''
      let srcType: 'ai'|'web'|'local' = 'ai'

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buf += decoder.decode(value, { stream: true })
        const lines = buf.split('\n'); buf = lines.pop() ?? ''
        for (const line of lines) {
          const t = line.trim()
          if (!t.startsWith('data:')) continue
          const raw = t.slice(5).trim(); if (!raw) continue
          try {
            const d = JSON.parse(raw)
            if (d.source && d.source !== 'ai') { srcType = d.source; setIsSearching(false) }
            if (d.content) { full += d.content; setResponse(full) }
            if (d.done && d.sources?.length) setSources(d.sources)
          } catch { /* partial */ }
        }
      }

      setResponseSource(srcType)
      setHistory(h => [...h, {role:'user',text}, {role:'assistant',text:full,src:srcType}])
      E.current.processing = false
      setIsSearching(false)
      if (full.trim()) {
        if (autoVoiceResponse) {
          speak(full.trim())
        } else {
          setVs('idle')
          if (E.current.active) setTimeout(() => startRecFn(), 400)
        }
      } else {
        logActivity('voice', `Voice: ${text.slice(0, 80)}`, 'No response generated — backend/LMM unavailable', 'browser', 0, false)
        setVs('idle'); if (E.current.active) setTimeout(() => startRecFn(), 400)
      }

    } catch (err: any) {
      toast.error(`Backend error: ${err.message}`)
      // Record the failed voice turn so it shows in Recent Activity
      logActivity('voice', `Voice: ${text.slice(0, 80)}`, err.message || 'Backend unreachable', 'browser', 0, false)
      E.current.processing = false
      setIsSearching(false)
      setVs('idle')
      if (E.current.active) setTimeout(() => startRecFn(), 500)
    }
  }, [speak, autoVoiceResponse])

  // ── VAD: energy sampling ──────────────────────────────────────
  const VAD_SILENCE_MS = 1400
  const SPEECH_THRESH  = 0.012
  const SILENCE_THRESH = 0.008

  // onVADSilence is defined after callAPI but referenced inside startVAD.
  // Use a ref to avoid a circular dependency.
  const onSilenceRef = useRef<() => void>(() => {})

  const startVAD = useCallback(async () => {
    const e = E.current
    try {
      if (!e.audioCtx || e.audioCtx.state === 'closed')
        e.audioCtx = new (window.AudioContext || (window as any).webkitAudioContext)()
      if (e.audioCtx.state === 'suspended') await e.audioCtx.resume()
      if (!e.analyser) {
        e.analyser = e.audioCtx.createAnalyser()
        e.analyser.fftSize = 512
        e.analyser.smoothingTimeConstant = 0.4
      }
      if (!e.micStream || e.micStream.getTracks().every(t => t.readyState === 'ended')) {
        e.micStream = await navigator.mediaDevices.getUserMedia({ audio:true, video:false })
        e.audioCtx.createMediaStreamSource(e.micStream).connect(e.analyser)
      }

      const buf = new Float32Array(e.analyser.fftSize)
      const tick = () => {
        if (!e.active) return
        e.analyser!.getFloatTimeDomainData(buf)
        let sum = 0
        for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i]
        const rms = Math.sqrt(sum / buf.length)
        setAudioLevel(Math.min(rms * 8, 1))

        if (rms > SPEECH_THRESH && !e.processing && !e.speaking) {
          if (!e.isSpeech) { e.isSpeech = true; setVadStatus('🎤') }
          if (e.silenceTimer) { clearTimeout(e.silenceTimer); e.silenceTimer = null }
        } else if (e.isSpeech && rms < SILENCE_THRESH && !e.processing && !e.speaking) {
          if (!e.silenceTimer) {
            setVadStatus('⏱️')
            e.silenceTimer = setTimeout(() => {
              e.isSpeech = false; e.silenceTimer = null
              setVadStatus('')
              onSilenceRef.current()
            }, VAD_SILENCE_MS)
          }
        }
        e.rafId = requestAnimationFrame(tick)
      }
      tick()
    } catch (err) { console.warn('VAD:', err) }
  }, [])

  const stopVAD = useCallback(() => {
    const e = E.current
    if (e.rafId) { cancelAnimationFrame(e.rafId); e.rafId = null }
    if (e.silenceTimer) { clearTimeout(e.silenceTimer); e.silenceTimer = null }
    e.isSpeech = false
    setAudioLevel(0); setVadStatus('')
  }, [])

  // Wire up the silence callback (always uses latest interimText via closure)
  const interimRef = useRef(interimText)
  useEffect(() => { interimRef.current = interimText }, [interimText])

  useEffect(() => {
    onSilenceRef.current = () => {
      const e = E.current
      if (!e.active || e.processing || e.speaking) return
      const text = (e.accumulated + ' ' + interimRef.current).trim()
      if (!text) return
      e.accumulated = ''
      setTranscript(text); setInterimText('')
      toast.success(`You: "${text.length > 55 ? text.slice(0,55)+'…' : text}"`, { duration:2500 })
      callAPI(text)
    }
  }, [callAPI])

  // ── SpeechRecognition (accumulates transcript; VAD commits it) ──
  // Defined via a ref so it can call itself recursively without
  // circular useCallback dependencies.
  const startRecFnRef = useRef<() => void>(() => {})
  const startRecFn = useCallback(() => startRecFnRef.current(), [])

  useEffect(() => {
    startRecFnRef.current = () => {
      const e = E.current
      if (!e.active || e.processing || e.speaking) return
      if (e.restarts >= 150) {
        e.active = false; setVs('idle')
        toast.error('Voice recognition stopped. Tap mic to restart.')
        return
      }

      const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      if (!SR) {
        toast.error('Use Chrome or Edge for voice recognition.')
        e.active = false; setVs('idle'); return
      }

      if (e.rec) { try { e.rec.abort() } catch {} e.rec = null }

      const rec = new SR()
      rec.continuous      = true   // keep running — VAD decides when to submit
      rec.interimResults  = true
      rec.lang            = 'en-US'
      rec.maxAlternatives = 1

      rec.onstart = () => {
        e.restarts = 0
        setVs('listening')
        startVAD()
      }

      rec.onresult = (ev: any) => {
        let final = '', interim = ''
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          if (ev.results[i].isFinal) final   += ev.results[i][0].transcript
          else                       interim += ev.results[i][0].transcript
        }
        if (interim) setInterimText(interim)
        if (final) {
          e.accumulated += ' ' + final.trim()
          setTranscript(e.accumulated.trim()); setInterimText('')
          // Immediate-submit commands (don't wait for VAD silence)
          if (/^(stop|stop listening|goodbye|bye)$/i.test(final.trim())) {
            stopMicFn(); return
          }
        }
      }

      rec.onerror = (ev: any) => {
        const err: string = ev.error
        if (err === 'no-speech' || err === 'aborted') return
        if (err === 'not-allowed' || err === 'service-not-allowed') {
          toast.error('Microphone access denied — allow it in browser settings.')
          e.active = false; setVs('idle'); stopVAD(); return
        }
        console.warn('rec.onerror:', err)
      }

      rec.onend = () => {
        if (!e.active || e.processing || e.speaking) return
        e.restarts++
        if (e.restartTimer) clearTimeout(e.restartTimer)
        e.restartTimer = setTimeout(() => startRecFnRef.current(), 250)
      }

      e.rec = rec
      try { rec.start() } catch (err) {
        e.restarts++
        e.restartTimer = setTimeout(() => startRecFnRef.current(), 400)
      }
    }
  }, [startVAD, stopVAD])

  // ── Stop mic ──────────────────────────────────────────────────
  const stopMicFn = useCallback(() => {
    const e = E.current
    e.active = false; e.restarts = 0; e.accumulated = ''
    if (e.restartTimer) { clearTimeout(e.restartTimer); e.restartTimer = null }
    if (e.rec) { try { e.rec.abort() } catch {} e.rec = null }
    stopVAD()
    setVs('idle'); setInterimText('')
    toast('Mic off', { icon:'🎙️' })
  }, [stopVAD])

  const stopSpeakingFn = useCallback(() => {
    window.speechSynthesis?.cancel()
    E.current.speaking = false
    setVs(E.current.active ? 'listening' : 'idle')
    if (E.current.active) setTimeout(() => startRecFn(), 300)
  }, [startRecFn])

  const toggleMic = useCallback(() => {
    const e = E.current
    if (!voiceEnabled) {
      addNotification('Voice is disabled in settings')
      return
    }
    if (e.active) { stopMicFn(); return }
    e.active = true; e.restarts = 0; e.accumulated = ''
    setTranscript(''); setInterimText(''); setResponse(''); setSources([])
    setVs('listening')
    if (voiceRecognition) {
      startRecFn()
    }
    // Unlock TTS on HTTPS deployed sites — requires a user gesture
    // Speaking a silent utterance here primes the audio context
    if (window.speechSynthesis) {
      const unlock = new SpeechSynthesisUtterance('')
      unlock.volume = 0
      window.speechSynthesis.speak(unlock)
    }
    toast('Listening — speak naturally, pause to submit', { icon:'🎙️', duration:2500 })
  }, [stopMicFn, startRecFn, voiceEnabled, voiceRecognition, addNotification])

  const isListening  = vs === 'listening'
  const isProcessing = vs === 'thinking'
  const isSpeaking   = vs === 'speaking'

  const statusLabel: Record<VoiceState,string> = {
    idle:      'Tap to start',
    listening: 'Listening — speak naturally',
    thinking:  isSearching ? 'Searching the web…' : 'Thinking…',
    speaking:  'Speaking…',
  }

  // ── Render ────────────────────────────────────────────────────
  return (
    <div className="min-h-full flex flex-col items-center justify-start pt-8 pb-16 px-4">
      <div className="w-full max-w-2xl space-y-5">

        {/* ── Orb ────────────────────────────────────────────── */}
        <div className="flex flex-col items-center gap-5">
          <div className="relative flex items-center justify-center">
            {(isListening || isSpeaking) && [0,1,2].map(i => (
              <motion.div key={i}
                className="absolute rounded-full border border-cyan-500/20"
                style={{ width: 176 + i*40, height: 176 + i*40 }}
                animate={{ scale:[1, 1+audioLevel*0.3, 1], opacity:[0.5-i*0.13, 0.2, 0] }}
                transition={{ repeat:Infinity, duration:1.2+i*0.3, delay:i*0.15 }}
              />
            ))}

            {vs === 'idle' && [0,1,2].map(i => (
              <motion.div key={`idle-ring-${i}`}
                className="absolute rounded-full border border-cyan-500/15"
                style={{ width: 176 + i*48, height: 176 + i*48 }}
                animate={{ scale:[1, 1.08, 1], opacity:[0.3 - i*0.08, 0.1, 0.3 - i*0.08] }}
                transition={{ repeat:Infinity, duration:2 + i*0.5, delay:i*0.6, ease:'easeInOut' }}
              />
            ))}

            {isProcessing && (
              <motion.div className="absolute rounded-full border-2 border-purple-500/40"
                style={{ width: 220, height: 220 }}
                animate={{ rotate: 360 }}
                transition={{ repeat:Infinity, duration:2, ease:'linear' }}
              />
            )}

            <button onClick={toggleMic} disabled={isProcessing}
              className={`relative w-44 h-44 rounded-full flex items-center justify-center shadow-2xl
                transition-all duration-300 focus:outline-none focus:ring-4 focus:ring-indigo-500/40
                ${vs==='idle' ? 'animate-breathing' : ''}
                ${vs==='idle'      ? 'bg-gradient-to-br from-cyan-500 via-violet-600 to-purple-600 hover:scale-105 shadow-cyan-500/30' :
                  vs==='listening' ? 'bg-gradient-to-br from-red-500 via-orange-500 to-amber-400 shadow-orange-500/40' :
                  vs==='thinking'  ? 'bg-gradient-to-br from-purple-600 via-blue-600 to-indigo-700 shadow-purple-500/40' :
                                     'bg-gradient-to-br from-green-500 via-emerald-500 to-teal-500 shadow-green-500/40'}`}
            >
              {isListening ? (
                <div className="flex items-end gap-1 h-12">
                  {[...Array(9)].map((_,i) => (
                    <motion.div key={i} className="w-1.5 bg-white rounded-full"
                      style={{ originY: 1 }}
                      animate={{ height:[`${8 + i%3*4}px`, `${20+audioLevel*100+i*3}px`, `${8+i%2*4}px`] }}
                      transition={{ repeat:Infinity, duration:0.3+i*0.04, delay:i*0.03, ease:'easeInOut' }}
                    />
                  ))}
                </div>
              ) : isProcessing ? (
                <div className="flex flex-col items-center gap-2">
                  <motion.div className="w-10 h-10 border-[3px] border-white/30 border-t-white rounded-full"
                    animate={{ rotate:360 }} transition={{ repeat:Infinity, duration:0.9, ease:'linear' }} />
                  {isSearching && <span className="text-white/70 text-[10px] font-medium tracking-wide">WEB SEARCH</span>}
                </div>
              ) : isSpeaking ? (
                <div className="flex items-end gap-1 h-12">
                  {[...Array(7)].map((_,i) => (
                    <motion.div key={i} className="w-1.5 bg-white rounded-full"
                      animate={{ height:['8px','28px','8px'] }}
                      transition={{ repeat:Infinity, duration:0.35+i*0.05, delay:i*0.06, ease:'easeInOut' }}
                    />
                  ))}
                </div>
              ) : (
                <Mic className="w-16 h-16 text-white" />
              )}
            </button>
          </div>

          {/* Status */}
          <div className="text-center space-y-1">
            {liveTime && (
              <p className="text-xs text-slate-600 font-mono">🕒 {liveTime} IST</p>
            )}
            <motion.p key={vs} initial={{opacity:0,y:5}} animate={{opacity:1,y:0}}
              className={`text-xl font-semibold ${
                vs==='idle'      ? 'text-slate-400' :
                vs==='listening' ? 'text-orange-300' :
                vs==='thinking'  ? 'text-indigo-300' : 'text-green-300'
              }`}
            >{statusLabel[vs]}</motion.p>

            {isListening && (
              <p className="text-xs text-slate-500">
                {vadStatus ? `VAD: ${vadStatus}` : 'Waiting for speech…'} · Say "stop" to turn off
              </p>
            )}
          </div>

          {isSpeaking && (
            <motion.button initial={{opacity:0,scale:0.9}} animate={{opacity:1,scale:1}}
              onClick={stopSpeakingFn}
              className="flex items-center gap-2 px-4 py-2 bg-red-600/20 hover:bg-red-600/30 border border-red-500/30 rounded-xl text-red-400 text-sm transition-all"
            ><X className="w-4 h-4"/>Stop Speaking</motion.button>
          )}
        </div>

        {/* ── Transcript ──────────────────────────────────────── */}
        <AnimatePresence>
          {(transcript || interimText) && (
            <motion.div key="tx" initial={{opacity:0,y:8}} animate={{opacity:1,y:0}} exit={{opacity:0}}
              className="glass-morphism p-4 rounded-2xl"
            >
              <p className="text-xs font-semibold text-aurora-cyan uppercase tracking-wide mb-1.5">You</p>
              <p className="text-slate-200 leading-relaxed">
                {transcript}
                {interimText && <span className="text-slate-500 italic"> {interimText}</span>}
              </p>
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── Response ────────────────────────────────────────── */}
        <AnimatePresence>
          {response && (
            <motion.div key="resp" initial={{opacity:0,y:8}} animate={{opacity:1,y:0}} exit={{opacity:0}}
              className="glass-morphism p-4 rounded-2xl"
            >
              <div className="flex items-center gap-2 mb-2 flex-wrap">
                <p className="text-xs font-semibold text-purple-400 uppercase tracking-wide">ARVOS</p>
                {responseSource === 'web' && (
                  <span className="flex items-center gap-1 text-[10px] bg-blue-500/15 text-blue-300 px-2 py-0.5 rounded-full border border-blue-500/25">
                    🌐 live web search
                  </span>
                )}
                {isSpeaking && (
                  <span className="flex items-center gap-1 text-[10px] text-green-400">
                    <Volume2 className="w-3 h-3 animate-pulse"/>speaking
                  </span>
                )}
                {!isSpeaking && response && (
                  <button
                    onClick={() => speak(response.trim())}
                    className="flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-green-500/15 border border-green-500/25 text-green-300 hover:bg-green-500/25 transition-colors"
                    title="Read aloud"
                  >
                    <Volume2 className="w-3 h-3"/>🔊 Speak
                  </button>
                )}
              </div>
              <p className="text-slate-200 leading-relaxed whitespace-pre-wrap">{response}</p>

              {sources.length > 0 && (
                <div className="mt-3 pt-3 border-t border-slate-700/50 space-y-1">
                  <p className="text-[10px] text-slate-500 uppercase tracking-wide mb-1.5">Sources</p>
                  {sources.map((s,i) => (
                    <a key={i} href={s.url} target="_blank" rel="noopener noreferrer"
                      className="flex items-start gap-2 text-xs text-blue-400 hover:text-blue-300 transition-colors"
                    >
                      <span className="flex-shrink-0 w-4 h-4 mt-0.5 bg-blue-500/15 rounded text-center text-[10px] leading-4">{i+1}</span>
                      <span className="line-clamp-1">{s.title}</span>
                    </a>
                  ))}
                </div>
              )}
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── Quick commands ────────────────────────────────────── */}
        <div className="glass-morphism p-4 rounded-2xl">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-3">Quick Commands</p>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {[
              "What's in the news today?",
              "What time is it?",
              "Tell me a joke",
              "Search latest AI news",
              "Who are you?",
              "Search Bitcoin price",
            ].map((cmd,i) => (
              <button key={i}
                onClick={() => {
                  if (E.current.processing || E.current.speaking) return
                  setTranscript(cmd); callAPI(cmd)
                }}
                disabled={isProcessing || isSpeaking}
                className="px-3 py-2 text-xs text-slate-300 bg-white/5 hover:bg-white/8 border border-white/10 hover:border-aurora-cyan/30 rounded-xl transition-all disabled:opacity-40 text-left leading-relaxed"
              >{cmd}</button>
            ))}
          </div>
        </div>

        {vs === 'idle' && (
          <motion.div initial={{ opacity:0, y:10 }} animate={{ opacity:1, y:0 }} transition={{ delay:0.3 }}
            className="flex justify-center gap-6 py-2"
          >
            <EnergyRing size={72} color="cyan"   value={87} label="VAD" sublabel="Active"  speed="slow" />
            <EnergyRing size={72} color="violet" value={94} label="NLP" sublabel="Ready"   speed="medium" />
            <EnergyRing size={72} color="purple" value={99} label="TTS" sublabel="Online"  speed="fast" />
          </motion.div>
        )}

        {/* ── Toolbar ──────────────────────────────────────────── */}
        <div className="flex justify-between items-center flex-wrap gap-2">
          <button onClick={() => setShowHistory(v=>!v)}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-white/5 hover:bg-white/8 border border-aurora-cyan/15 hover:border-aurora-cyan/35 text-slate-400 hover:text-aurora-cyan text-sm transition-all duration-300"
          >
            <Clock className="w-4 h-4"/>
            {showHistory ? 'Hide' : 'History'} ({history.length})
          </button>
          <div className="flex gap-2">
            {history.length > 0 && (
              <button onClick={() => { setHistory([]); setTranscript(''); setResponse(''); setSources([]) }}
                className="px-3 py-2 text-xs text-red-400 bg-red-900/20 hover:bg-red-900/30 rounded-xl border border-red-800/30 transition-all"
              >Clear</button>
            )}
            <button onClick={() => setShowControls(v=>!v)}
              className="flex items-center gap-2 px-4 py-2 rounded-xl bg-white/5 hover:bg-white/8 border border-aurora-cyan/15 hover:border-aurora-cyan/35 text-slate-400 hover:text-aurora-cyan text-sm transition-all duration-300"
            ><Settings className="w-4 h-4"/>Controls</button>
          </div>
        </div>

        {/* ── Conversation history ──────────────────────────────── */}
        <AnimatePresence>
          {showHistory && history.length > 0 && (
            <motion.div initial={{opacity:0,height:0}} animate={{opacity:1,height:'auto'}} exit={{opacity:0,height:0}}
              className="overflow-hidden glass-morphism rounded-2xl"
            >
              <div className="p-4 max-h-80 overflow-y-auto space-y-3">
                {history.map((m,i) => (
                  <div key={i} className={`flex ${m.role==='user'?'justify-end':'justify-start'}`}>
                    <div className={`max-w-[85%] px-4 py-2.5 rounded-2xl text-sm leading-relaxed ${
                      m.role==='user'
                        ? 'bg-gradient-to-r from-cyan-500/20 to-cyan-600/10 border border-cyan-500/20'
                        : 'bg-gradient-to-r from-violet-600/15 to-purple-500/10 border border-violet-500/20'
                    }`}>
                      {m.text}
                      {m.src==='web' && <span className="ml-2 text-[10px] text-blue-400">🌐</span>}
                    </div>
                  </div>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── Voice Controls ────────────────────────────────────── */}
        <AnimatePresence>
          {showControls && (
            <motion.div initial={{opacity:0,height:0}} animate={{opacity:1,height:'auto'}} exit={{opacity:0,height:0}}
              className="overflow-hidden"
            >
              <div className="glass-morphism p-5 rounded-2xl space-y-5">

                <div>
                  <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2">Voice Style</p>
                  <div className="grid grid-cols-3 gap-2">
                    {voiceStyles.map(s => (
                      <button key={s.id} onClick={() => updateSetting('voiceStyle', s.id)}
                        className={`py-2 rounded-lg text-sm font-medium transition-all ${
                          storeVoiceStyle===s.id
                            ? 'bg-gradient-to-r from-cyan-500 to-violet-600 text-white'
                            : 'bg-white/5 hover:bg-white/8 text-slate-300 border border-white/10'
                        }`}
                      >{s.name}</button>
                    ))}
                  </div>
                </div>

                <div>
                  <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2 flex items-center gap-1.5">
                    <Volume2 className="w-3.5 h-3.5"/>Voice Engine
                  </p>
                  <button onClick={() => setShowVoiceList(v=>!v)}
                    className="w-full px-4 py-2.5 glass-input rounded-xl text-sm text-left flex justify-between items-center text-slate-300"
                  >
                    <span>{selectedVoiceIdx>=0&&voices[selectedVoiceIdx]
                      ? `${voices[selectedVoiceIdx].name} (${voices[selectedVoiceIdx].lang})`
                      : 'Auto — best English voice'}</span>
                    <Settings className="w-3.5 h-3.5 text-slate-500"/>
                  </button>
                  <AnimatePresence>
                    {showVoiceList && (
                      <motion.div initial={{opacity:0,y:-4}} animate={{opacity:1,y:0}} exit={{opacity:0}}
                        className="mt-1 max-h-48 overflow-y-auto glass-card rounded-xl shadow-2xl"
                      >
                        <button onClick={() => { setSelectedVoiceIdx(-1); setShowVoiceList(false) }}
                          className={`w-full px-4 py-2.5 text-left text-sm border-b border-slate-700 ${selectedVoiceIdx===-1?'text-aurora-cyan':'text-slate-400 hover:bg-white/5'}`}
                        >Auto</button>
                        {voices.map((v,i) => (
                          <button key={i} onClick={() => {
                            setSelectedVoiceIdx(i); setShowVoiceList(false)
                            const u = new SpeechSynthesisUtterance("Hello! I'm ARVOS, your AI assistant.")
                            u.voice=v; window.speechSynthesis.speak(u)
                          }}
                            className={`w-full px-4 py-2.5 text-left text-sm transition-colors ${selectedVoiceIdx===i?'bg-aurora-cyan/10 text-aurora-cyan':'text-slate-300 hover:bg-white/5'}`}
                          >{v.name} ({v.lang})</button>
                        ))}
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2">Volume {Math.round(voiceVolume*100)}%</p>
                    <input type="range" min="0.1" max="1" step="0.05" value={voiceVolume}
                      onChange={e => updateSetting('voiceVolume', parseFloat(e.target.value))} className="w-full accent-indigo-500"/>
                  </div>
                  <div>
                    <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2">Speed {(voiceRate/175).toFixed(1)}×</p>
                    <input type="range" min="50" max="300" step="5" value={voiceRate}
                      onChange={e => updateSetting('voiceRate', parseInt(e.target.value))} className="w-full accent-purple-500"/>
                  </div>
                </div>

                <div className="text-xs text-slate-600 space-y-0.5 border-t border-slate-800 pt-3">
                  <p>VAD: 1.4 s silence → submit  •  Continuous recognition mode</p>
                  <p>Web search auto-triggers for news/prices/current events</p>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

      </div>
    </div>
  )
}

// ── Dashboard ─────────────────────────────────────────────────
function DashboardPage({ addNotification, expandedSection, toggleSection }: {
  addNotification: (msg:string) => void
  expandedSection: string | null
  toggleSection: (s:string) => void
}) {
  const sections = [
    { id:'apps',     name:'App Launcher',      icon:PlayCircle, gradient:'from-blue-500 to-cyan-500',    component:<AppLauncher addNotification={addNotification}/> },
    { id:'files',    name:'File Scanner',       icon:FileText,   gradient:'from-purple-500 to-pink-500',  component:<FileScanner addNotification={addNotification}/> },
    { id:'media',    name:'Media & Music',      icon:Play,       gradient:'from-pink-500 to-rose-500',    component:<MediaControls addNotification={addNotification}/> },
    { id:'folders',  name:'Folder Permissions', icon:Settings,   gradient:'from-green-500 to-teal-500',   component:<FolderPermissions addNotification={addNotification}/> },
    { id:'weather',  name:'Weather',            icon:Zap,        gradient:'from-yellow-500 to-orange-500',component:<WeatherWidget addNotification={addNotification}/> },
    { id:'news',     name:'News',               icon:Clock,      gradient:'from-green-500 to-emerald-500',component:<NewsWidget addNotification={addNotification}/> },
    { id:'history',  name:'Recent Activity',    icon:Clock,      gradient:'from-indigo-500 to-violet-500',component:<CommandHistory addNotification={addNotification}/> },
    { id:'memory',   name:'AI Memory',          icon:Brain,      gradient:'from-purple-500 to-indigo-500',component:<MemoryPanel addNotification={addNotification}/> },
    { id:'settings', name:'Settings',           icon:Settings,   gradient:'from-slate-500 to-slate-700',  component:<SettingsPanel addNotification={addNotification}/> },
  ]
  return (
    <div className="max-w-7xl mx-auto">
      <motion.div initial={{ opacity:0, y:-16 }} animate={{ opacity:1, y:0 }} transition={{ duration:0.5 }}
        className="mb-6 space-y-4"
      >
        {/* System stats row */}
        <div className="flex items-center gap-4 flex-wrap">
          <EnergyRing size={64} color="cyan"   value={99.8} label="99.8%" sublabel="Uptime"  speed="slow" />
          <EnergyRing size={64} color="violet" value={85}   label="15ms"  sublabel="Latency" speed="medium" />
          <EnergyRing size={64} color="purple" value={100}  label="100%"  sublabel="AI Ready" speed="fast" />
          <div className="flex-1 min-w-48">
            <LiveActivityChart />
          </div>
        </div>
      </motion.div>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {sections.map((s, i) => (
          <motion.div
            key={s.id}
            layout
            initial={{ opacity:0, y:24 }}
            animate={{ opacity:1, y:0 }}
            transition={{ delay: i * 0.08, duration: 0.35 }}
            className={expandedSection === s.id ? 'col-span-1 md:col-span-2 lg:col-span-3' : ''}
          >
            <DashboardCard id={s.id} name={s.name} icon={s.icon} gradient={s.gradient}
              isExpanded={expandedSection===s.id} onToggle={() => toggleSection(s.id)}
            >{s.component}</DashboardCard>
          </motion.div>
        ))}
      </div>
    </div>
  )
}

function DashboardCard({ id, name, icon:Icon, gradient, children, isExpanded, onToggle }: {
  id:string; name:string; icon:any; gradient:string; children:React.ReactNode
  isExpanded:boolean; onToggle:() => void
}) {
  const ref = useRef<HTMLDivElement>(null)
  const rawRotateX = useMotionValue(0)
  const rawRotateY = useMotionValue(0)
  const rotateX = useSpring(rawRotateX, { stiffness: 150, damping: 20 })
  const rotateY = useSpring(rawRotateY, { stiffness: 150, damping: 20 })
  const lightX = useMotionValue(50)
  const lightY = useMotionValue(50)

  // Build the overlay gradient by transforming lightX only, reading lightY imperatively
  const overlayBg = useTransform(
    lightX,
    (x: number) =>
      `radial-gradient(circle at ${x}% ${lightY.get()}%, rgba(6,182,212,0.08), transparent 60%)`
  )

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = ref.current?.getBoundingClientRect()
    if (!rect) return
    const cx = rect.left + rect.width / 2
    const cy = rect.top + rect.height / 2
    const dx = (e.clientX - cx) / (rect.width / 2)
    const dy = (e.clientY - cy) / (rect.height / 2)
    rawRotateY.set(dx * 8)
    rawRotateX.set(-dy * 8)
    lightX.set(((e.clientX - rect.left) / rect.width) * 100)
    lightY.set(((e.clientY - rect.top) / rect.height) * 100)
  }

  const handleMouseLeave = () => {
    rawRotateX.set(0)
    rawRotateY.set(0)
    lightX.set(50)
    lightY.set(50)
  }

  return (
    <motion.div
      ref={ref}
      layout
      style={{ rotateX, rotateY, transformPerspective: 1000 }}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className={`glass-card-animated glass-card-animated-slow rounded-2xl overflow-hidden transition-all duration-300`}
    >
      {/* Light reflection overlay */}
      <motion.div
        className="pointer-events-none absolute inset-0 rounded-2xl"
        style={{ background: overlayBg, zIndex: 3 }}
      />
      <button onClick={onToggle}
        className="w-full px-6 py-5 flex items-center justify-between hover:bg-white/5 transition-colors group relative z-10"
      >
        <div className="flex items-center gap-4">
          <div className={`w-12 h-12 rounded-xl bg-gradient-to-br ${gradient} flex items-center justify-center shadow-lg`}>
            <Icon className="w-6 h-6 text-white"/>
          </div>
          <span className="font-semibold text-lg text-slate-100">{name}</span>
        </div>
        <motion.div animate={{ rotate: isExpanded ? 180 : 0 }} transition={{ duration:0.3 }}
          className="text-slate-400 group-hover:text-slate-200 transition-colors"
        >
          <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7"/>
          </svg>
        </motion.div>
      </button>
      <AnimatePresence>
        {isExpanded && (
          <motion.div
            initial={{ height:0, opacity:0 }} animate={{ height:'auto', opacity:1 }} exit={{ height:0, opacity:0 }}
            transition={{ duration:0.3, ease:'easeInOut' }} className="overflow-hidden relative z-10"
          >
            <div className="p-6 pt-0 border-t border-aurora-cyan/10">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  )
}
