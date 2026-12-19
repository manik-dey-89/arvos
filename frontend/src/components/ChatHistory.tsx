'use client'

import { useState, useEffect, useCallback, forwardRef, useImperativeHandle } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  PlusIcon,
  MagnifyingGlassIcon,
  TrashIcon,
  PencilIcon,
  CheckIcon,
  XMarkIcon,
  ChatBubbleLeftRightIcon,
  ArrowPathIcon
} from '@heroicons/react/24/outline'
import { API_URL as API } from '@/lib/api'
import { useAuth } from '@/contexts/AuthContext'

interface Conversation {
  id: string
  title: string
  created_at: string
  updated_at: string
  msg_count: number
}

interface ChatHistoryProps {
  activeConvId: string | null
  onSelect: (id: string) => void
  onNew: () => void
}

export interface ChatHistoryHandle {
  reload: () => void
}

function authHeaders(extra?: Record<string,string>): Record<string,string> {
  const token = typeof localStorage !== 'undefined' ? localStorage.getItem('arvos_token') : null
  const h: Record<string,string> = { ...extra }
  if (token) h['Authorization'] = `Bearer ${token}`
  return h
}

export const ChatHistory = forwardRef<ChatHistoryHandle, ChatHistoryProps>(
  function ChatHistory({ activeConvId, onSelect, onNew }, ref) {
    const [convs, setConvs]         = useState<Conversation[]>([])
    const [search, setSearch]       = useState('')
    const [loading, setLoading]     = useState(false)
    const [editId, setEditId]       = useState<string | null>(null)
    const [editTitle, setEditTitle] = useState('')
    const { user } = useAuth()

    const load = useCallback(async () => {
      setLoading(true)
      try {
        const url = search
          ? `${API}/api/conversations?search=${encodeURIComponent(search)}`
          : `${API}/api/conversations`
        const r = await fetch(url, { headers: authHeaders() })
        const d = await r.json()
        setConvs(d.conversations || [])
      } catch { /* backend not ready */ }
      finally { setLoading(false) }
    }, [search])

    // Expose reload() to the parent component
    useImperativeHandle(ref, () => ({ reload: load }), [load])

    // Reload when the authenticated user (by ID) or search term changes.
    const userId = user?.id ?? null
    useEffect(() => { load() }, [load, userId])

    const deleteConv = async (id: string, e: React.MouseEvent) => {
      e.stopPropagation()
      if (!confirm('Delete this conversation?')) return
      await fetch(`${API}/api/conversations/${id}`, { method: 'DELETE', headers: authHeaders() })
      setConvs(prev => prev.filter(c => c.id !== id))
      if (activeConvId === id) onNew()
    }

    const startEdit = (c: Conversation, e: React.MouseEvent) => {
      e.stopPropagation()
      setEditId(c.id)
      setEditTitle(c.title)
    }

    const saveEdit = async (id: string) => {
      if (!editTitle.trim()) { setEditId(null); return }
      await fetch(`${API}/api/conversations/${id}`, {
        method: 'PATCH',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ title: editTitle.trim() }),
      })
      setConvs(prev => prev.map(c => c.id === id ? { ...c, title: editTitle.trim() } : c))
      setEditId(null)
    }

    const fmtDate = (iso: string) => {
      const d    = new Date(iso)
      const now  = new Date()
      const diff = (now.getTime() - d.getTime()) / 1000
      if (diff < 60)    return 'just now'
      if (diff < 3600)  return `${Math.floor(diff / 60)}m ago`
      if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`
      return d.toLocaleDateString()
    }

    return (
      <div className="flex flex-col h-full bg-slate-900/80 border-r border-slate-800/50">
        {/* Header */}
        <div className="p-3 border-b border-slate-800/50 space-y-2">
          <button onClick={onNew}
            className="w-full flex items-center gap-2 px-3 py-2.5 bg-indigo-600/20 hover:bg-indigo-600/30 border border-indigo-500/30 rounded-xl text-indigo-300 text-sm font-medium transition-all"
          >
            <PlusIcon className="w-4 h-4 flex-shrink-0"/>
            New Conversation
          </button>
          <div className="relative">
            <MagnifyingGlassIcon className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500"/>
            <input
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Search history…"
              className="w-full pl-8 pr-3 py-2 bg-slate-800/50 rounded-xl text-white text-xs focus:outline-none focus:ring-1 focus:ring-indigo-500 placeholder-slate-600"
            />
          </div>
        </div>

        {/* List */}
        <div className="flex-1 overflow-y-auto">
          {loading && (
            <div className="flex justify-center py-6">
              <ArrowPathIcon className="w-5 h-5 text-slate-500 animate-spin"/>
            </div>
          )}
          {!loading && convs.length === 0 && (
            <div className="flex flex-col items-center justify-center py-10 text-slate-600 gap-2">
              <ChatBubbleLeftRightIcon className="w-8 h-8 opacity-50"/>
              <p className="text-xs">{search ? 'No results' : 'No conversations yet'}</p>
            </div>
          )}
          <AnimatePresence initial={false}>
            {convs.map(c => (
              <motion.div key={c.id}
                initial={{ opacity:0, x:-6 }} animate={{ opacity:1, x:0 }} exit={{ opacity:0, x:-6 }}
                onClick={() => onSelect(c.id)}
                className={`group px-3 py-2.5 cursor-pointer transition-colors border-b border-slate-800/30 ${
                  activeConvId === c.id
                    ? 'bg-indigo-600/15 border-l-2 border-l-indigo-500'
                    : 'hover:bg-slate-800/40'
                }`}
              >
                {editId === c.id ? (
                  <div className="flex items-center gap-1" onClick={e => e.stopPropagation()}>
                    <input
                      value={editTitle}
                      onChange={e => setEditTitle(e.target.value)}
                      onKeyDown={e => {
                        if (e.key === 'Enter')  saveEdit(c.id)
                        if (e.key === 'Escape') setEditId(null)
                      }}
                      autoFocus
                      className="flex-1 text-xs bg-slate-800 text-white px-2 py-1 rounded focus:outline-none"
                    />
                    <button onClick={() => saveEdit(c.id)} className="p-1 text-green-400 hover:text-green-300">
                      <CheckIcon className="w-3.5 h-3.5"/>
                    </button>
                    <button onClick={() => setEditId(null)} className="p-1 text-slate-400 hover:text-white">
                      <XMarkIcon className="w-3.5 h-3.5"/>
                    </button>
                  </div>
                ) : (
                  <>
                    <div className="flex items-start justify-between gap-1">
                      <p className="text-xs text-slate-200 font-medium line-clamp-1 flex-1">{c.title}</p>
                      <div className="flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0">
                        <button onClick={e => startEdit(c, e)} className="p-0.5 text-slate-400 hover:text-white">
                          <PencilIcon className="w-3 h-3"/>
                        </button>
                        <button onClick={e => deleteConv(c.id, e)} className="p-0.5 text-slate-400 hover:text-red-400">
                          <TrashIcon className="w-3 h-3"/>
                        </button>
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 mt-0.5">
                      <span className="text-[10px] text-slate-600">{fmtDate(c.updated_at)}</span>
                      {c.msg_count > 0 && (
                        <span className="text-[10px] text-slate-700">· {c.msg_count} msgs</span>
                      )}
                    </div>
                  </>
                )}
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
      </div>
    )
  }
)
