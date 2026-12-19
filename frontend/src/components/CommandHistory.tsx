'use client'

import { useState, useEffect, useCallback } from 'react'
import {
  ClockIcon,
  MagnifyingGlassIcon,
  TrashIcon,
  ArrowDownTrayIcon,
  PlayIcon,
  MicrophoneIcon,
  ChatBubbleLeftRightIcon,
  FilmIcon,
  DocumentTextIcon,
  CloudIcon,
  ArrowPathIcon,
  PhotoIcon,
  BookmarkIcon,
  UserCircleIcon,
  FolderIcon,
  SparklesIcon
} from '@heroicons/react/24/outline'
import { motion, AnimatePresence } from 'framer-motion'
import { useAuth } from '@/contexts/AuthContext'

interface ActivityItem {
  id: string
  command: string
  type: 'voice' | 'text' | 'media' | 'file' | 'weather' | 'news' | 'app'
       | 'image' | 'memory' | 'auth' | 'folder' | 'astrology'
  response: string
  timestamp: string
  duration: number
  success: boolean
  source?: string
  conversation?: string
}

interface CommandHistoryProps {
  addNotification: (message: string) => void
}

const API = 'http://localhost:5000'

// Send the auth token so activities load for the logged-in user
// instead of falling back to the 'guest' scope.
function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const h: Record<string, string> = { ...extra }
  const token = localStorage.getItem('arvos_token')
  if (token) h['Authorization'] = `Bearer ${token}`
  return h
}

/** Log a non-chat activity directly from the browser. Fire-and-forget. */
export async function logActivity(
  type: ActivityItem['type'],
  command: string,
  response = '',
  source = 'browser',
  duration = 1.0,
  success = true,
) {
  try {
    await fetch(`${API}/api/activity/log`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ type, command, response, source, duration, success }),
    })
  } catch {
    // best-effort — never throw
  }
}

// Signed-out (guest) activity is scoped to the current browser session so the
// tab refreshes after sign-out instead of resurfacing old guest entries.
// AuthContext.logout mints 'arvos_guest_since' on every sign-out.
const PAGE_LOADED_AT = new Date().toISOString()
function guestSince(): string {
  try { return sessionStorage.getItem('arvos_guest_since') || PAGE_LOADED_AT } catch { return PAGE_LOADED_AT }
}

const commandTypes = [
  { id: 'all',     name: 'All',     icon: ClockIcon,              color: 'text-aurora-cyan' },
  { id: 'voice',   name: 'Voice',   icon: MicrophoneIcon,         color: 'text-blue-400' },
  { id: 'text',    name: 'Text',    icon: ChatBubbleLeftRightIcon,color: 'text-green-400' },
  { id: 'media',   name: 'Media',  icon: FilmIcon,               color: 'text-red-400' },
  { id: 'file',    name: 'File',    icon: DocumentTextIcon,       color: 'text-yellow-400' },
  { id: 'weather', name: 'Weather',icon: CloudIcon,              color: 'text-cyan-400' },
  { id: 'news',    name: 'News',   icon: DocumentTextIcon,       color: 'text-orange-400' },
  { id: 'app',     name: 'App',    icon: PlayIcon,               color: 'text-pink-400' },
  { id: 'image',   name: 'Image',   icon: PhotoIcon,              color: 'text-fuchsia-400' },
  { id: 'memory',  name: 'Memory',  icon: BookmarkIcon,           color: 'text-teal-400' },
  { id: 'auth',    name: 'Auth',    icon: UserCircleIcon,         color: 'text-sky-400' },
  { id: 'folder',  name: 'Folder',  icon: FolderIcon,             color: 'text-amber-400' },
  { id: 'astrology', name: 'Astrology', icon: SparklesIcon,       color: 'text-violet-400' },
]

export function CommandHistory({ addNotification }: CommandHistoryProps) {
  const { user } = useAuth()
  const [activities, setActivities]         = useState<ActivityItem[]>([])
  const [searchQuery, setSearchQuery]       = useState('')
  const [selectedType, setSelectedType]     = useState('all')
  const [selectedActivity, setSelectedActivity] = useState<ActivityItem | null>(null)
  const [loading, setLoading]               = useState(false)

  const loadActivity = useCallback(async (search?: string) => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      params.set('limit', '50')
      if (search) params.set('search', search)
      // Guest scope: only entries from the current signed-out session
      if (!user) params.set('since', guestSince())
      const res = await fetch(`${API}/api/activity?${params.toString()}`, { headers: authHeaders() })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setActivities(data.activities || [])
    } catch (err) {
      console.error('Activity load error:', err)
      setActivities([])
    } finally {
      setLoading(false)
    }
  }, [user])

  // Refresh on mount and whenever the signed-in identity changes (login or
  // sign-out): clear the previous user's entries, then reload for the new scope.
  useEffect(() => {
    setActivities([])
    setSelectedActivity(null)
    loadActivity()
  }, [user?.id, loadActivity])

  // Auto-refresh every 30 s so new activities from other panels appear without manual refresh
  useEffect(() => {
    const id = setInterval(() => loadActivity(searchQuery), 30000)
    return () => clearInterval(id)
  }, [loadActivity, searchQuery])

  // Debounced search
  useEffect(() => {
    const t = setTimeout(() => {
      if (searchQuery !== undefined) loadActivity(searchQuery)
    }, 400)
    return () => clearTimeout(t)
  }, [searchQuery, loadActivity])

  const clearHistory = async () => {
    if (!confirm('Delete ALL activity history? This cannot be undone.')) return
    try {
      await fetch(`${API}/api/activity/clear`, { method: 'POST', headers: authHeaders() })
      setActivities([])
      setSelectedActivity(null)
      addNotification('Activity history cleared')
    } catch {
      addNotification('Failed to clear history')
    }
  }

  const exportHistory = () => {
    const data = JSON.stringify(activities, null, 2)
    const blob = new Blob([data], { type: 'application/json' })
    const url  = URL.createObjectURL(blob)
    const a    = document.createElement('a')
    a.href = url
    a.download = `arvos-activity-${new Date().toISOString().split('T')[0]}.json`
    a.click(); URL.revokeObjectURL(url)
    addNotification('Activity exported')
  }

  const replayCommand = (item: ActivityItem) => {
    // Re-send the command to the chat API
    addNotification(`Re-running: "${item.command.slice(0, 40)}…"`)
    fetch(`${API}/api/chat`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ message: item.command }),
    })
      .then(r => r.json())
      .then(d => {
        addNotification(`Response: ${(d.reply || '').slice(0, 60)}…`)
        loadActivity() // refresh list
      })
      .catch(() => addNotification('Replay failed — backend unavailable'))
  }

  const getTypeIcon = (type: string) => {
    const ct = commandTypes.find(t => t.id === type)
    if (ct) {
      const Icon = ct.icon
      return <Icon className={`w-5 h-5 ${ct.color}`} />
    }
    return <ClockIcon className="w-5 h-5 text-slate-400" />
  }

  const formatTimestamp = (ts: string) => {
    try {
      const d = new Date(ts)
      const now = new Date()
      const diff = (now.getTime() - d.getTime()) / 1000
      if (diff < 60)    return 'just now'
      if (diff < 3600)  return `${Math.floor(diff/60)}m ago`
      if (diff < 86400) return `${Math.floor(diff/3600)}h ago`
      return d.toLocaleDateString()
    } catch { return '' }
  }

  const filtered = activities.filter(a => {
    const matchType = selectedType === 'all' || a.type === selectedType
    return matchType
  })

  const stats = {
    total: activities.length,
    successful: activities.filter(a => a.success).length,
    failed: activities.filter(a => !a.success).length,
    avgDuration: activities.length > 0
      ? (activities.reduce((s, a) => s + a.duration, 0) / activities.length).toFixed(1)
      : '0',
  }

  return (
    <div className="h-full flex flex-col space-y-4">
      {/* Header + Stats */}
      <div className="glass-morphism p-5 rounded-xl">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-lg font-semibold text-aurora-cyan">Recent Activity</h3>
          <div className="flex items-center gap-2">
            <button onClick={() => loadActivity(searchQuery)} disabled={loading}
              className="p-1.5 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg transition-colors disabled:opacity-50"
              title="Refresh"
            >
              <ArrowPathIcon className={`w-4 h-4 text-slate-400 ${loading ? 'animate-spin' : ''}`} />
            </button>
            <span className="text-sm text-slate-400">{activities.length} entries</span>
          </div>
        </div>

        {/* Stats */}
        <div className="grid grid-cols-4 gap-3 mb-4">
          <div className="bg-white/5 border border-aurora-cyan/10 p-2.5 rounded-lg text-center">
            <p className="text-xl font-bold text-white">{stats.total}</p>
            <p className="text-[11px] text-slate-400">Total</p>
          </div>
          <div className="bg-green-600/20 p-2.5 rounded-lg text-center">
            <p className="text-xl font-bold text-green-400">{stats.successful}</p>
            <p className="text-[11px] text-green-300">Success</p>
          </div>
          <div className="bg-red-600/20 p-2.5 rounded-lg text-center">
            <p className="text-xl font-bold text-red-400">{stats.failed}</p>
            <p className="text-[11px] text-red-300">Failed</p>
          </div>
          <div className="bg-blue-600/20 p-2.5 rounded-lg text-center">
            <p className="text-xl font-bold text-blue-400">{stats.avgDuration}s</p>
            <p className="text-[11px] text-blue-300">Avg</p>
          </div>
        </div>

        {/* Search */}
        <div className="relative">
          <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            placeholder="Search activity…"
            className="w-full pl-9 pr-3 py-2.5 bg-slate-800/50 border border-slate-600/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-purple-500 text-white placeholder-slate-400 text-sm"
          />
        </div>
      </div>

      {/* Type filter */}
      <div className="glass-morphism p-3 rounded-xl">
        <div className="flex flex-wrap gap-2">
          {commandTypes.map(type => {
            const Icon = type.icon
            return (
              <button
                key={type.id}
                onClick={() => setSelectedType(type.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs transition-all ${
                  selectedType === type.id
                    ? 'bg-aurora-cyan/15 text-aurora-cyan border border-aurora-cyan/30'
                    : 'text-slate-400 hover:text-white hover:bg-slate-700/50'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{type.name}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* Activity list + details */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-2 gap-4 min-h-0">
        {/* List */}
        <div className="glass-morphism p-4 rounded-xl flex flex-col overflow-hidden">
          <div className="flex items-center justify-between mb-3">
            <h4 className="font-semibold text-aurora-cyan text-sm">Activity Log</h4>
            <span className="text-xs text-slate-400">{filtered.length} entries</span>
          </div>

          <div className="flex-1 overflow-y-auto space-y-2 min-h-0">
            {loading ? (
              <div className="flex flex-col items-center justify-center py-8">
                <ArrowPathIcon className="w-6 h-6 text-aurora-cyan animate-spin mb-2" />
                <p className="text-sm text-slate-500">Loading activity…</p>
              </div>
            ) : filtered.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-8 text-slate-500">
                <ClockIcon className="w-10 h-10 mb-2 opacity-40" />
                <p className="text-sm">{activities.length === 0 ? 'No activity yet — start chatting!' : 'No results'}</p>
              </div>
            ) : (
              <AnimatePresence initial={false}>
                {filtered.map((item, i) => (
                  <motion.div
                    key={item.id}
                    initial={{ opacity: 0, x: -15 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: i * 0.03 }}
                    className={`p-3 rounded-lg cursor-pointer transition-all ${
                      selectedActivity?.id === item.id
                        ? 'bg-aurora-cyan/10 ring-1 ring-aurora-cyan/40'
                        : 'bg-slate-800/50 hover:bg-slate-700/50'
                    }`}
                    onClick={() => setSelectedActivity(item)}
                  >
                    <div className="flex items-start gap-3">
                      <div className="flex-shrink-0 mt-0.5">{getTypeIcon(item.type)}</div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-0.5">
                          <p className="font-medium text-white text-sm truncate">{item.command}</p>
                          <div className={`w-2 h-2 rounded-full flex-shrink-0 ${item.success ? 'bg-green-400' : 'bg-red-400'}`} />
                        </div>
                        <p className={`text-xs line-clamp-2 mb-1 ${item.success ? 'text-slate-400' : 'text-red-300'}`}>{item.response}</p>
                        <div className="flex items-center gap-3 text-[11px] text-slate-500">
                          <span>{formatTimestamp(item.timestamp)}</span>
                          <span>·</span>
                          <span>{item.duration}s</span>
                          {item.source && item.source !== 'ai' && item.source !== 'user' && (
                            <>
                              <span>·</span>
                              <span className="text-slate-600 capitalize">{item.source}</span>
                            </>
                          )}
                        </div>
                      </div>
                    </div>
                  </motion.div>
                ))}
              </AnimatePresence>
            )}
          </div>
        </div>

        {/* Detail panel */}
        <div className="glass-morphism p-4 rounded-xl flex flex-col overflow-hidden">
          <div className="flex items-center justify-between mb-3">
            <h4 className="font-semibold text-aurora-cyan text-sm">Details</h4>
            {selectedActivity && (
              <button onClick={() => replayCommand(selectedActivity)}
                className="flex items-center gap-1 px-2.5 py-1 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg text-xs text-slate-300 transition-colors"
                title="Re-run command"
              >
                <PlayIcon className="w-3.5 h-3.5"/>Re-run
              </button>
            )}
          </div>

          <div className="flex-1 overflow-y-auto min-h-0">
            {selectedActivity ? (
              <div className="space-y-3">
                {/* Type + status */}
                <div className="flex items-center gap-3 pb-3 border-b border-slate-700/50">
                  {getTypeIcon(selectedActivity.type)}
                  <div>
                    <p className="font-medium text-white text-sm capitalize">{selectedActivity.type} Activity</p>
                    <p className="text-xs text-slate-400">
                      {(() => { try { return new Date(selectedActivity.timestamp).toLocaleString() } catch { return selectedActivity.timestamp } })()}
                    </p>
                  </div>
                  <span className={`ml-auto px-2 py-0.5 rounded-full text-[11px] ${
                    selectedActivity.success
                      ? 'bg-green-600/20 text-green-400'
                      : 'bg-red-600/20 text-red-400'
                  }`}>
                    {selectedActivity.success ? 'Success' : 'Failed'}
                  </span>
                </div>

                {/* Command */}
                <div>
                  <p className="text-xs font-semibold text-aurora-cyan uppercase tracking-wide mb-1.5">Command</p>
                  <div className="p-3 bg-slate-800/60 rounded-lg">
                    <p className="text-slate-200 text-sm whitespace-pre-wrap break-words">{selectedActivity.command}</p>
                  </div>
                </div>

                {/* Response / Error */}
                <div>
                  <p className={`text-xs font-semibold uppercase tracking-wide mb-1.5 ${selectedActivity.success ? 'text-aurora-cyan' : 'text-red-400'}`}>
                    {selectedActivity.success ? 'Response' : 'Error / Reason'}
                  </p>
                  <div className={`p-3 rounded-lg ${selectedActivity.success ? 'bg-slate-800/60' : 'bg-red-950/40 border border-red-500/30'}`}>
                    <p className={`text-sm whitespace-pre-wrap break-words ${selectedActivity.success ? 'text-slate-200' : 'text-red-200'}`}>{selectedActivity.response}</p>
                  </div>
                </div>

                {/* Meta */}
                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <p className="text-xs font-semibold text-aurora-cyan uppercase tracking-wide mb-1">Duration</p>
                    <p className="text-slate-200 text-sm">{selectedActivity.duration}s</p>
                  </div>
                  <div>
                    <p className="text-xs font-semibold text-aurora-cyan uppercase tracking-wide mb-1">Source</p>
                    <p className="text-slate-200 text-sm capitalize">{selectedActivity.source || 'ai'}</p>
                  </div>
                  <div>
                    <p className="text-xs font-semibold text-aurora-cyan uppercase tracking-wide mb-1">Type</p>
                    <p className="text-slate-200 text-sm capitalize">{selectedActivity.type}</p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center h-full text-slate-500">
                <ClockIcon className="w-10 h-10 mb-2 opacity-40" />
                <p className="text-sm">Select an activity to view details</p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Actions */}
      <div className="glass-morphism p-3 rounded-xl flex items-center justify-between">
        <span className="text-xs text-slate-500">All data is real — sourced from your chat history database</span>
        <div className="flex gap-2">
          <button onClick={() => setSelectedType('all')}
            className="px-3 py-1.5 bg-blue-600/20 hover:bg-blue-600/30 rounded-lg text-xs text-blue-400 transition-colors"
          >Clear Filters</button>
          <button onClick={exportHistory} disabled={activities.length === 0}
            className="px-3 py-1.5 bg-green-600/20 hover:bg-green-600/30 rounded-lg text-xs text-green-400 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >Export</button>
          <button onClick={clearHistory} disabled={activities.length === 0}
            className="px-3 py-1.5 bg-red-600/20 hover:bg-red-600/30 rounded-lg text-xs text-red-400 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >Clear All</button>
        </div>
      </div>
    </div>
  )
}
