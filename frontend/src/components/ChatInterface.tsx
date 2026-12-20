'use client'

import { useState, useRef, useEffect, useCallback } from 'react'
import {
  PaperAirplaneIcon,
  TrashIcon,
  ArrowDownTrayIcon,
  PhotoIcon,
  XMarkIcon,
  Bars3Icon,
  ArrowPathIcon,
  ArrowUpTrayIcon,
  PaintBrushIcon,
} from '@heroicons/react/24/outline'
import { motion, AnimatePresence } from 'framer-motion'
import { ChatHistory, type ChatHistoryHandle } from './ChatHistory'
import AstrologyMode           from './AstrologyMode'
import { FileUploadPanel }     from './FileUploadPanel'
import { ImageGeneratorPanel } from './ImageGeneratorPanel'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  source?: string
  image_data?: string | null
  created_at: string
  generated_image?: string | null
  file_name?: string
}

interface ChatInterfaceProps {
  addNotification: (message: string) => void
}

import { API_URL as API } from '@/lib/api'
import { useAuth } from '@/contexts/AuthContext'

// ── Auth header helper ──────────────────────────────────────
function authHeaders(extra?: Record<string,string>): Record<string,string> {
  const token = typeof localStorage !== 'undefined' ? localStorage.getItem('arvos_token') : null
  const h: Record<string,string> = { ...extra }
  if (token) h['Authorization'] = `Bearer ${token}`
  return h
}

// User-scoped localStorage key — isolates sessions across accounts.
function convKey(userId: string | null | undefined) {
  return `arvos_conv_${userId ?? 'guest'}`
}

function fmtTime(iso: string) {
  try { return new Date(iso).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}) }
  catch { return '' }
}
function imgSrc(b64: string | null | undefined, mime = 'image/jpeg') {
  if (!b64) return null
  return b64.startsWith('data:') ? b64 : `data:${mime};base64,${b64}`
}

const WELCOME_MSG = (id = 'welcome'): Message => ({
  id,
  role: 'assistant',
  content: `Hello! I'm ARVOS, your AI assistant. How can I help you today?\n\n💡 You can upload images for analysis, or switch to Astrology Mode using the button above.`,
  source: 'ai',
  created_at: new Date().toISOString(),
})

export function ChatInterface({ addNotification }: ChatInterfaceProps) {
  const { user } = useAuth()

  // ── Core state ─────────────────────────────────────────────
  // activeConvId === null  means "no conversation saved yet — will be created on first send"
  const [activeConvId, setActiveConvId] = useState<string | null>(null)
  const [messages, setMessages]         = useState<Message[]>([WELCOME_MSG()])
  const [input, setInput]               = useState('')
  const [sending, setSending]           = useState(false)
  const [historyOpen, setHistoryOpen]   = useState(true)
  const [mode, setMode]                 = useState<'chat' | 'astrology'>('chat')
  const [liveTime, setLiveTime]         = useState('')

  type Panel = 'none' | 'upload' | 'imagegen'
  const [panel, setPanel] = useState<Panel>('none')

  const [pendingImage, setPendingImage] = useState<File | null>(null)
  const [imagePreview, setImagePreview] = useState<string | null>(null)
  const fileInputRef  = useRef<HTMLInputElement>(null)

  const messagesEndRef  = useRef<HTMLDivElement>(null)
  const textareaRef     = useRef<HTMLTextAreaElement>(null)
  const historyRef      = useRef<ChatHistoryHandle>(null)

  // Guard against concurrent initialisation when user changes.
  const initLockRef = useRef(false)

  // ── Live IST clock ─────────────────────────────────────────
  useEffect(() => {
    const tick = async () => {
      try {
        const r = await fetch(`${API}/api/datetime`)
        const d = await r.json()
        setLiveTime(d.ist?.time ?? '')
      } catch {
        const now = new Date()
        const ist = new Date(now.getTime() + (5.5 * 60 - now.getTimezoneOffset()) * 60000)
        setLiveTime(ist.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: true }))
      }
    }
    tick()
    const id = setInterval(tick, 10000)
    return () => clearInterval(id)
  }, [])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // ── Load a conversation from the backend ───────────────────
  const loadConversation = useCallback(async (id: string): Promise<boolean> => {
    try {
      const r = await fetch(`${API}/api/conversations/${id}`, { headers: authHeaders() })
      if (!r.ok) return false
      const d = await r.json()
      setActiveConvId(id)
      setMessages(d.messages.filter((m: any) => m && m.id && m.role).length > 0
        ? d.messages.filter((m: any) => m && m.id && m.role)
        : [WELCOME_MSG()])
      return true
    } catch {
      return false
    }
  }, [])

  // ── Initialise on mount and on user change ─────────────────
  //
  // Rules:
  //   1. Never create a conversation eagerly — only on first send.
  //   2. Use a user-scoped localStorage key so account switching
  //      never loads the wrong conversation.
  //   3. After login, call /api/conversations/cleanup to remove
  //      any stale empty placeholder rows left by previous sessions.
  //   4. The lock prevents the effect from running twice on fast
  //      React strict-mode double-invocations.
  const prevUserIdRef = useRef<string | null | undefined>(undefined)

  useEffect(() => {
    const userId  = user?.id ?? null
    const prevId  = prevUserIdRef.current

    // Skip if user hasn't actually changed (strict-mode second call)
    if (prevId === userId && prevId !== undefined) return
    prevUserIdRef.current = userId

    if (initLockRef.current) return
    initLockRef.current = true

    const run = async () => {
      // Reset UI for the incoming user
      setInput('')
      setActiveConvId(null)
      setMessages([WELCOME_MSG()])
      setPendingImage(null)
      setImagePreview(null)

      // After a real login, clean up any empty placeholder rows
      if (userId) {
        try {
          await fetch(`${API}/api/conversations/cleanup`, {
            method: 'POST',
            headers: authHeaders(),
          })
        } catch { /* non-critical */ }
      }

      // Try to restore the last conversation for this user
      const key   = convKey(userId)
      const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(key) : null
      if (saved) {
        const ok = await loadConversation(saved)
        if (!ok) {
          // Stale key — remove it; show welcome screen (no empty conv created)
          localStorage.removeItem(key)
        }
      }
      // If nothing was restored, the welcome message is already set.
      // We deliberately do NOT create a conversation row here.
    }

    run().finally(() => { initLockRef.current = false })
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  // ── Select from history sidebar ────────────────────────────
  const handleSelectConv = useCallback((id: string) => {
    if (id === activeConvId) return
    loadConversation(id).then(ok => {
      if (ok) localStorage.setItem(convKey(user?.id), id)
    })
  }, [activeConvId, loadConversation, user])

  // ── New conversation (button in sidebar / clear button) ────
  // Does NOT hit the backend — just resets UI state.
  // A real conversation row is created on the first message send.
  const handleNewConv = useCallback(() => {
    setActiveConvId(null)
    setMessages([WELCOME_MSG()])
    setInput('')
    clearImage()
    // Remove the saved key so we don't reload the previous conv on refresh
    localStorage.removeItem(convKey(user?.id))
  }, [user])

  // ── Image handling ─────────────────────────────────────────
  const handleImageSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    if (file.size > 10 * 1024 * 1024) { addNotification('Image must be under 10 MB'); return }
    setPendingImage(file)
    const reader = new FileReader()
    reader.onload = ev => setImagePreview(ev.target?.result as string)
    reader.readAsDataURL(file)
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  const clearImage = () => { setPendingImage(null); setImagePreview(null) }

  // NOTE: No eager conversation creation here — the conversation is created
  // reliably inside onImageGenerated once we know the prompt.

  // ── Image generation trigger detection ─────────────────────
  const isImageGenPrompt = (text: string) =>
    /^(generate|create|draw|make|paint|design|show me|give me)\s+an?\s+(image|picture|photo|illustration|artwork|painting|drawing)/i.test(text.trim())
    || /^imagine:/i.test(text.trim())
    || /^\/image\s+/i.test(text.trim())

  // ── Send message ───────────────────────────────────────────
  const sendMessage = useCallback(async (text: string) => {
    if ((!text.trim() && !pendingImage) || sending) return

    // Auto-detect image generation shortcut
    if (text.trim() && isImageGenPrompt(text) && !pendingImage) {
      setPanel('imagegen')
      const cleanPrompt = text.trim()
        .replace(/^(generate|create|draw|make|paint|design|show me|give me)\s+an?\s+(image|picture|photo|illustration|artwork|painting|drawing)\s+(of|showing|depicting)?\s*/i, '')
        .replace(/^imagine:\s*/i, '')
        .replace(/^\/image\s+/i, '')
      sessionStorage.setItem('arvos_imggen_prompt', cleanPrompt || text.trim())
      return
    }

    setSending(true)
    const now = new Date().toISOString()

    // ── Lazy conversation creation ─────────────────────────
    // A backend row is created only here, on the first actual send.
    // Every subsequent message goes to the same row.
    let convId = activeConvId
    if (!convId) {
      try {
        const r = await fetch(`${API}/api/conversations`, {
          method: 'POST',
          headers: authHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ title: (text.trim() || 'Image Chat').slice(0, 60) }),
        })
        const d = await r.json()
        convId = d.id
        setActiveConvId(convId)
        localStorage.setItem(convKey(user?.id), convId!)
      } catch {
        // Offline — use a temporary local ID; messages won't persist
        convId = `local-${Date.now()}`
        setActiveConvId(convId)
      }
    }

    const tmpUser: Message = {
      id: `tmp-u-${Date.now()}`, role: 'user',
      content: text.trim() || '[Image]',
      image_data: imagePreview?.split(',')[1] ?? null,
      source: 'user', created_at: now,
    }
    const tmpAsst: Message = {
      id: `tmp-a-${Date.now()}`, role: 'assistant',
      content: '', source: 'ai', created_at: now,
    }
    setMessages(prev => {
      // Replace the welcome message on the first real send
      const without = prev.filter(m => m && m.id !== 'welcome')
      return [...without, tmpUser, tmpAsst]
    })
    setInput('')
    clearImage()

    try {
      const res = await fetch(`${API}/api/conversations/${convId}/messages`, {
        method: 'POST',
        body: pendingImage
          ? (() => {
              const fd = new FormData()
              fd.append('message', text.trim())
              fd.append('image', pendingImage)
              return fd
            })()
          : JSON.stringify({ message: text.trim() }),
        headers: pendingImage
          ? authHeaders()
          : authHeaders({ 'Content-Type': 'application/json' }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()

      setMessages(prev => {
        const without = prev.filter(m => m && m.id && !m.id.startsWith('tmp-'))
        return [...without, data.user_message, data.assistant_message]
      })
      // Refresh the history sidebar now that this conversation has messages
      historyRef.current?.reload()
      addNotification('Response received')
    } catch (err: any) {
      setMessages(prev => prev.map(m =>
        m.id === tmpAsst.id
          ? { ...m, content: `Error: ${err.message}. Is the backend running?` }
          : m
      ))
      addNotification('Failed to get response')
    } finally {
      setSending(false)
    }
  }, [sending, activeConvId, pendingImage, imagePreview, addNotification, user])

  const handleKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(input) }
  }

  const exportChat = () => {
    const txt = messages
      .filter(m => m && m.id !== 'welcome')
      .map(m => `[${fmtTime(m.created_at)}] ${m.role.toUpperCase()}: ${m.content}`)
      .join('\n\n')
    const blob = new Blob([txt], { type: 'text/plain' })
    const url  = URL.createObjectURL(blob)
    const a    = document.createElement('a')
    a.href = url
    a.download = `arvos-chat-${new Date().toISOString().slice(0,10)}.txt`
    a.click()
    URL.revokeObjectURL(url)
    addNotification('Chat exported')
  }

  // ── Source badge ───────────────────────────────────────────
  const SourceBadge = ({ source }: { source?: string }) => {
    if (!source || source === 'ai' || source === 'user') return null
    const map: Record<string,[string,string]> = {
      web:       ['🌐 Web',       'text-blue-300 bg-blue-500/15 border-blue-500/25'],
      local:     ['⚡ Fast',      'text-yellow-300 bg-yellow-500/15 border-yellow-500/25'],
      vision:    ['👁️ Vision',   'text-purple-300 bg-purple-500/15 border-purple-500/25'],
      astrology: ['✨ Astro',     'text-pink-300 bg-pink-500/15 border-pink-500/25'],
      image_gen: ['🎨 Generated','text-violet-300 bg-violet-500/15 border-violet-500/25'],
      pdf:       ['📄 PDF',       'text-red-300 bg-red-500/15 border-red-500/25'],
      doc:       ['📝 Word',      'text-blue-300 bg-blue-500/15 border-blue-500/25'],
      ppt:       ['📊 PPT',       'text-orange-300 bg-orange-500/15 border-orange-500/25'],
      xls:       ['📈 Excel',     'text-green-300 bg-green-500/15 border-green-500/25'],
      txt:       ['📋 Text',      'text-slate-300 bg-slate-500/15 border-slate-500/25'],
      audio:     ['🎵 Audio',     'text-pink-300 bg-pink-500/15 border-pink-500/25'],
      video:     ['🎬 Video',     'text-cyan-300 bg-cyan-500/15 border-cyan-500/25'],
      image:     ['🖼️ Image',    'text-blue-300 bg-blue-500/15 border-blue-500/25'],
    }
    const [label, cls] = map[source] ?? ['ai', '']
    return <span className={`text-[10px] px-2 py-0.5 rounded-full border ${cls}`}>{label}</span>
  }

  return (
    <div className="h-full flex relative">
      {/* ── History sidebar ────────────────────────────────── */}
      <AnimatePresence initial={false}>
        {historyOpen && (
          <motion.div
            initial={{ width:0, opacity:0 }} animate={{ width:220, opacity:1 }} exit={{ width:0, opacity:0 }}
            transition={{ duration:0.25 }} className="overflow-hidden flex-shrink-0"
          >
            <ChatHistory
              ref={historyRef}
              activeConvId={activeConvId}
              onSelect={handleSelectConv}
              onNew={handleNewConv}
            />
          </motion.div>
        )}
      </AnimatePresence>

      {/* ── Main panel ─────────────────────────────────────── */}
      <div className="flex-1 flex flex-col min-w-0">

        {/* Header */}
        <motion.div
          initial={{ opacity:0, y:-12 }}
          animate={{ opacity:1, y:0 }}
          transition={{ duration:0.3 }}
        >
        <div className="glass-card px-4 py-3 rounded-t-none border-b border-cyan-500/15 flex items-center justify-between flex-shrink-0">
          <div className="flex items-center gap-3">
            <button onClick={() => setHistoryOpen(v => !v)}
              className="p-1.5 hover:bg-slate-700/50 rounded-lg transition-colors text-slate-400 hover:text-white"
              title="Toggle history"
            >
              <Bars3Icon className="w-5 h-5"/>
            </button>
            <div>
              <h2 className="text-sm font-semibold gradient-text">ARVOS Chat</h2>
              {liveTime && <p className="text-[10px] text-slate-500">🕐 {liveTime} IST</p>}
            </div>
            <div className="flex gap-1 ml-2">
              {(['chat','astrology'] as const).map(m => (
                <button key={m} onClick={() => setMode(m)}
                  className={`px-3 py-1 text-xs rounded-lg font-medium transition-all ${
                    mode===m
                      ? 'bg-cyan-600/30 text-cyan-300 border border-cyan-500/40'
                      : 'text-slate-500 hover:text-white hover:bg-slate-700/50'
                  }`}
                >
                  {m==='chat' ? '💬 Chat' : '✨ Astrology'}
                </button>
              ))}
            </div>
          </div>

          <div className="flex gap-2">
            <button onClick={() => setPanel(p => p==='upload' ? 'none' : 'upload')}
              title="Upload files for AI analysis"
              className={`p-2 rounded-lg transition-colors ${panel==='upload' ? 'bg-aurora-cyan/15 text-aurora-cyan border border-aurora-cyan/35' : 'bg-white/5 hover:bg-white/8 text-slate-400 hover:text-white'}`}>
              <ArrowUpTrayIcon className="w-4 h-4"/>
            </button>
            <button onClick={() => setPanel(p => p==='imagegen' ? 'none' : 'imagegen')}
              title="Generate AI images"
              className={`p-2 rounded-lg transition-colors ${panel==='imagegen' ? 'bg-aurora-violet/15 text-purple-300 border border-aurora-violet/30' : 'bg-white/5 hover:bg-white/8 text-slate-400 hover:text-white'}`}>
              <PaintBrushIcon className="w-4 h-4"/>
            </button>
            <button onClick={exportChat} className="p-2 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg transition-colors" title="Export chat">
              <ArrowDownTrayIcon className="w-4 h-4"/>
            </button>
            <button onClick={handleNewConv} className="p-2 bg-red-600/20 hover:bg-red-600/30 rounded-lg transition-colors" title="New chat">
              <TrashIcon className="w-4 h-4 text-red-400"/>
            </button>
          </div>
        </div>
        </motion.div>

        {/* Content area */}
        {mode === 'astrology' ? (
          <div className="flex-1 overflow-hidden">
            <AstrologyMode onConvSaved={() => historyRef.current?.reload()} />
          </div>
        ) : (
          <>
            {/* Panel overlays */}
            <AnimatePresence>
              {panel !== 'none' && (
                <motion.div
                  initial={{ opacity:0, x:20 }} animate={{ opacity:1, x:0 }} exit={{ opacity:0, x:20 }}
                  transition={{ duration:0.2 }}
                  className="absolute top-0 right-0 bottom-0 z-30 w-full sm:w-[420px] bg-midnight-navy/95 backdrop-blur-xl border-l border-aurora-cyan/15 shadow-2xl flex flex-col"
                >
                  {panel === 'upload' && (
                    <FileUploadPanel
                      conversationId={activeConvId}
                      onConversationCreated={(convId) => {
                        // The scan happened before any chat message was sent,
                        // so the backend created the conversation — adopt it
                        // so the exchange shows in history immediately.
                        setActiveConvId(convId)
                        localStorage.setItem(convKey(user?.id), convId)
                        historyRef.current?.reload()
                      }}
                      onClose={() => setPanel('none')}
                      onAnalysisComplete={(fileId, analysis, imageB64) => {
                        const now = new Date().toISOString()
                        setMessages(prev => [...prev, {
                          id: `file-${fileId}`, role: 'assistant', content: analysis,
                          source: 'vision', image_data: imageB64 || null, created_at: now,
                        }])
                        addNotification('File analysed and added to chat')
                      }}
                    />
                  )}
                  {panel === 'imagegen' && (
                    <ImageGeneratorPanel
                      conversationId={activeConvId}
                      initialPrompt={sessionStorage.getItem('arvos_imggen_prompt') || ''}
                      onClose={() => { setPanel('none'); sessionStorage.removeItem('arvos_imggen_prompt') }}
                      onImageGenerated={async (imageB64, prompt) => {
                        // Ensure a conversation row exists before saving the image.
                        // If activeConvId is still null (the race condition: the user
                        // clicked Generate before any eager creation resolved), we
                        // create the conversation here, guaranteed, before touching the DB.
                        // Then we save the image message explicitly so the conversation
                        // has at least one message and shows up correctly in history.
                        let convId = activeConvId
                        if (!convId) {
                          try {
                            const r = await fetch(`${API}/api/conversations`, {
                              method: 'POST',
                              headers: authHeaders({ 'Content-Type': 'application/json' }),
                              body: JSON.stringify({ title: `Image: ${prompt.slice(0, 50)}` }),
                            })
                            const d = await r.json()
                            convId = d.id ?? null
                            if (convId) {
                              setActiveConvId(convId)
                              localStorage.setItem(convKey(user?.id), convId)
                            }
                          } catch { /* non-critical — show image in UI without history */ }
                        }
                        // Persist the generated image to the conversation so it
                        // survives a reload. We pass image_data as b64 so the backend
                        // stores it in the messages table.
                        if (convId) {
                          try {
                            await fetch(`${API}/api/conversations/${convId}/messages`, {
                              method: 'POST',
                              headers: authHeaders({ 'Content-Type': 'application/json' }),
                              body: JSON.stringify({
                                message: `Generate: ${prompt}`,
                                image_data: imageB64,
                                source: 'image_gen',
                              }),
                            })
                          } catch { /* non-critical — image still visible in UI */ }
                        }
                        const now = new Date().toISOString()
                        setMessages(prev => {
                          const without = prev.filter(m => m && m.id !== 'welcome')
                          return [...without,
                            { id:`imggen-u-${Date.now()}`, role:'user', content:`🎨 Generate an image: ${prompt}`, source:'user', created_at:now },
                            { id:`imggen-a-${Date.now()}`, role:'assistant', content:`Here's your AI-generated image for: **${prompt}**`, source:'image_gen', image_data:imageB64, created_at:now },
                          ]
                        })
                        historyRef.current?.reload()
                        addNotification('Image generated!')
                      }}
                    />
                  )}
                </motion.div>
              )}
            </AnimatePresence>

            {/* Messages */}
            <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
              <AnimatePresence initial={false}>
                {messages.filter(msg => msg && msg.role).map(msg => (
                  <motion.div key={msg.id}
                    initial={{ opacity:0, y:20, scale:0.95 }}
                    animate={{ opacity:1, y:0, scale:1 }}
                    transition={{ duration:0.25, ease:'easeOut' }}
                    className={`flex ${msg.role==='user'?'justify-end':'justify-start'}`}
                  >
                    <motion.div className={`max-w-2xl ${
                      msg.role==='user'
                        ? 'bg-gradient-to-r from-cyan-500/20 to-cyan-600/10 border border-cyan-500/20'
                        : 'bg-gradient-to-r from-violet-600/15 to-purple-500/10 border border-violet-500/20'
                    } rounded-2xl p-4`}
                      whileHover={{ boxShadow: msg.role === 'user'
                        ? '0 0 20px rgba(6,182,212,0.15)'
                        : '0 0 20px rgba(139,92,246,0.15)' }}
                      transition={{ duration:0.2 }}
                    >
                      <div className="flex items-start gap-3">
                        <div className={`w-7 h-7 rounded-full flex items-center justify-center flex-shrink-0 text-sm font-bold ${
                          msg.role==='user' ? 'bg-white/20' : 'bg-gradient-to-r from-purple-500 to-pink-500'
                        }`}>
                          {msg.role==='user' ? 'U' : 'A'}
                        </div>
                        <div className="flex-1 min-w-0">
                          {msg.image_data && (
                            <img src={imgSrc(msg.image_data) ?? ''} alt="image"
                              className={`rounded-lg mb-2 object-contain bg-slate-900/50 ${
                                msg.source==='image_gen' ? 'max-w-sm max-h-80' : 'max-w-xs max-h-48'
                              }`}
                            />
                          )}
                          {msg.content ? (
                            <p className={`text-sm leading-relaxed whitespace-pre-wrap ${
                              msg.role==='user' ? 'text-white' : 'text-slate-200'
                            }`}>{msg.content}</p>
                          ) : (
                            <div className="flex gap-1.5 items-center h-5">
                              {[0,1,2].map(i => (
                                <motion.span
                                  key={i}
                                  className="w-2 h-2 rounded-full bg-violet-400 inline-block"
                                  animate={{ y: [0, -8, 0] }}
                                  transition={{
                                    repeat: Infinity,
                                    duration: 0.9,
                                    delay: i * 0.18,
                                    ease: [0.45, 0, 0.55, 1],
                                  }}
                                />
                              ))}
                            </div>
                          )}
                          <div className="flex items-center gap-2 mt-1.5">
                            <span className={`text-xs ${msg.role==='user'?'text-blue-200':'text-slate-500'}`}>
                              {fmtTime(msg.created_at)}
                            </span>
                            <SourceBadge source={msg.source} />
                          </div>
                        </div>
                      </div>
                    </motion.div>
                  </motion.div>
                ))}
              </AnimatePresence>
              <div ref={messagesEndRef} />
            </div>

            {/* Image preview */}
            <AnimatePresence>
              {imagePreview && (
                <motion.div initial={{opacity:0,height:0}} animate={{opacity:1,height:'auto'}} exit={{opacity:0,height:0}}
                  className="px-4 py-2 border-t border-slate-700/50 flex items-center gap-3"
                >
                  <div className="relative">
                    <img src={imagePreview} alt="preview" className="h-16 w-auto rounded-lg object-contain bg-slate-800"/>
                    <button onClick={clearImage}
                      className="absolute -top-1 -right-1 w-5 h-5 bg-red-600 rounded-full flex items-center justify-center"
                    ><XMarkIcon className="w-3 h-3 text-white"/></button>
                  </div>
                  <p className="text-xs text-slate-400">Image ready — add a question or send to analyse</p>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Input */}
            <div className="glass-card px-4 py-3 border-t border-cyan-500/15 flex-shrink-0">
              <div className="flex items-end gap-2">
                <div className="flex-1 relative">
                  <textarea
                    ref={textareaRef}
                    value={input}
                    onChange={e => setInput(e.target.value)}
                    onKeyDown={handleKey}
                    placeholder={pendingImage ? "Ask about this image… (or just send to auto-analyse)" : "Type your message…"}
                    rows={1}
                    disabled={sending}
                    className="w-full px-4 py-3 glass-input rounded-xl resize-none focus:outline-none text-white placeholder-slate-400 text-sm focus:shadow-[0_0_20px_rgba(6,182,212,0.25),0_0_40px_rgba(6,182,212,0.1)] transition-shadow duration-300"
                    style={{ minHeight:48, maxHeight:120 }}
                    onInput={e => {
                      const t = e.currentTarget
                      t.style.height = 'auto'
                      t.style.height = `${Math.min(t.scrollHeight, 120)}px`
                    }}
                  />
                </div>
                <div className="flex gap-2 pb-1">
                  <button onClick={() => setPanel(p => p==='upload' ? 'none' : 'upload')}
                    title="Upload files"
                    className={`p-3 rounded-xl transition-all ${panel==='upload' ? 'bg-aurora-cyan/15 text-aurora-cyan border border-aurora-cyan/30' : 'bg-white/5 hover:bg-white/8 text-slate-400 hover:text-white'}`}
                  ><ArrowUpTrayIcon className="w-5 h-5"/></button>
                  <button onClick={() => setPanel(p => p==='imagegen' ? 'none' : 'imagegen')}
                    title="Generate AI images"
                    className={`p-3 rounded-xl transition-all ${panel==='imagegen' ? 'bg-purple-600/30 text-purple-400 border border-purple-500/30' : 'bg-white/5 hover:bg-white/8 text-slate-400 hover:text-white'}`}
                  ><PaintBrushIcon className="w-5 h-5"/></button>
                  <button onClick={() => fileInputRef.current?.click()} title="Quick image upload"
                    className={`p-3 rounded-xl transition-all ${imagePreview ? 'bg-blue-600/30 text-blue-400 border border-blue-500/30' : 'bg-white/5 hover:bg-white/8 text-slate-400 hover:text-white'}`}
                  ><PhotoIcon className="w-5 h-5"/></button>
                  <input ref={fileInputRef} type="file" accept="image/*" onChange={handleImageSelect} className="hidden"/>
                  <button onClick={() => sendMessage(input)}
                    disabled={(!input.trim() && !pendingImage) || sending}
                    className={`p-3 rounded-xl transition-all ${
                      (input.trim() || pendingImage) && !sending
                        ? 'btn-primary-aurora bg-gradient-to-r from-cyan-500 to-violet-600 animate-shimmer'
                        : 'bg-slate-700/50 opacity-50 cursor-not-allowed'
                    }`}
                  >
                    {sending
                      ? <ArrowPathIcon className="w-5 h-5 animate-spin"/>
                      : <PaperAirplaneIcon className="w-5 h-5"/>
                    }
                  </button>
                </div>
              </div>

              {/* Quick suggestions */}
              <div className="mt-2 flex flex-wrap gap-1.5">
                {[
                  { label:'What is the current date?',     type:'chat'   },
                  { label:'🎨 Generate a sunset painting', type:'imggen' },
                  { label:'📄 Upload a PDF to analyse',    type:'upload' },
                  { label:'Latest news today',             type:'chat'   },
                ].map((s, i) => (
                  <button key={i}
                    onClick={() => {
                      if (s.type==='imggen') { setPanel('imagegen'); return }
                      if (s.type==='upload') { setPanel('upload');   return }
                      sendMessage(s.label)
                    }}
                    disabled={sending}
                    className="px-2.5 py-1 bg-slate-700/30 hover:bg-slate-700/60 rounded-full text-xs text-slate-400 hover:text-white transition-colors disabled:opacity-40"
                  >{s.label}</button>
                ))}
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

