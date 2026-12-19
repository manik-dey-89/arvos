'use client'

import { useState, useRef, useCallback } from 'react'
import {
  PlayIcon,
  PauseIcon,
  MagnifyingGlassIcon,
  FilmIcon,
  MusicalNoteIcon,
  TvIcon,
  ArrowTopRightOnSquareIcon,
  ArrowPathIcon,
  ExclamationCircleIcon,
  XMarkIcon,
  FolderOpenIcon,
} from '@heroicons/react/24/outline'
import { motion, AnimatePresence } from 'framer-motion'
import { SpotifyPlayer } from './SpotifyPlayer'

interface YouTubeVideo {
  videoId: string
  title: string
  channel: string
  description: string
  thumbnail: string
  publishedAt: string
  watchUrl: string
  embedUrl: string
}

interface LocalFile {
  path: string
  name: string
  size: number
  type: string
  modified_at: string
}

interface MediaControlsProps {
  addNotification: (message: string) => void
}

import { API_URL as API_BASE, authHeaders } from '@/lib/api'
import { logActivity } from './CommandHistory'

type ActiveTab = 'spotify' | 'youtube' | 'local'

export function MediaControls({ addNotification }: MediaControlsProps) {
  const [searchQuery, setSearchQuery]   = useState('')
  const [activeTab, setActiveTab]       = useState<ActiveTab>('spotify')
  const [ytResults, setYtResults]       = useState<YouTubeVideo[]>([])
  const [localResults, setLocalResults] = useState<LocalFile[]>([])
  const [localType, setLocalType]       = useState<'music' | 'video' | 'all'>('all')
  const [loading, setLoading]           = useState(false)
  const [error, setError]               = useState<string | null>(null)
  const [playingVideo, setPlayingVideo] = useState<YouTubeVideo | null>(null)
  const [hasSearched, setHasSearched]   = useState(false)
  const iframeRef = useRef<HTMLIFrameElement>(null)

  const switchTab = (t: ActiveTab) => {
    setActiveTab(t)
    setHasSearched(false)
    setError(null)
    setYtResults([])
    setLocalResults([])
  }

  // ── YouTube Search ─────────────────────────────────────────────
  const searchYouTube = useCallback(async (q: string) => {
    if (!q.trim()) return
    setLoading(true); setError(null); setYtResults([]); setPlayingVideo(null); setHasSearched(true)
    try {
      const res  = await fetch(`${API_BASE}/api/youtube/search?q=${encodeURIComponent(q)}&max_results=8`, { headers: authHeaders() })
      const data = await res.json()
      if (!res.ok) { setError(data.error || `YouTube error (${res.status})`); return }
      setYtResults(data.videos || [])
      addNotification(`Found ${(data.videos || []).length} results for "${q}"`)
    } catch {
      setError('Backend unreachable.')
      logActivity('media', `YouTube search: ${q}`, 'Backend unreachable', 'browser', 0, false)
    } finally { setLoading(false) }
  }, [addNotification])

  // ── Local File Search ──────────────────────────────────────────
  const searchLocalFiles = useCallback(async (q: string, type: string) => {
    setLoading(true); setError(null); setLocalResults([]); setHasSearched(true)
    try {
      const params = new URLSearchParams()
      if (q.trim()) params.set('q', q.trim())
      params.set('type', type)
      const res  = await fetch(`${API_BASE}/api/files/search?${params}`, { headers: authHeaders() })
      const data = await res.json()
      if (!res.ok) { setError(data.error || `File search error (${res.status})`); return }
      setLocalResults(data.results || [])
      if (!(data.results || []).length) {
        addNotification(`No local ${type} files found. Add authorized folders in settings.`)
      } else {
        addNotification(`Found ${data.results.length} local ${type} files`)
      }
    } catch {
      setError('Backend unreachable.')
      logActivity('file', `Local file search: ${q || 'all'} [${type}]`, 'Backend unreachable', 'browser', 0, false)
    } finally { setLoading(false) }
  }, [addNotification])

  const openLocalFile = useCallback(async (path: string, name: string) => {
    try {
      const res  = await fetch(`${API_BASE}/api/files/open`, {
        method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ path }),
      })
      const data = await res.json()
      if (res.ok && data.success)   addNotification(`✅ Opening: ${name}`)
      else if (res.status === 403)  addNotification(`❌ Access denied: ${name}`)
      else                          addNotification(`❌ Could not open: ${name} — ${data.error}`)
    } catch { addNotification('❌ Backend unreachable')
      logActivity('file', `Open file: ${name}`, 'Backend unreachable', 'browser', 0, false)
    }
  }, [addNotification])

  const handleSearch = () => {
    if (activeTab === 'youtube') searchYouTube(searchQuery)
    else searchLocalFiles(searchQuery, localType)
  }

  const fmtSize = (bytes: number) => {
    if (!bytes) return ''
    const k = 1024, s = ['B','KB','MB','GB']
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return `${(bytes / k ** i).toFixed(1)} ${s[i]}`
  }

  // ── Tab switcher row (always visible) ─────────────────────────
  const TAB_BTN = (id: ActiveTab, label: string) => (
    <button key={id} onClick={() => switchTab(id)}
      className={`px-4 py-2 rounded-xl text-sm font-medium transition-all whitespace-nowrap ${
        activeTab === id
          ? id === 'spotify'
            ? 'bg-green-500/20 text-green-300 border border-green-500/30'
            : 'bg-purple-600/20 text-purple-300 border border-purple-500/30'
          : 'text-slate-400 hover:text-white hover:bg-slate-700/50'
      }`}>{label}</button>
  )

  return (
    <div className="h-full flex flex-col gap-3">

      {/* ── Embedded YouTube player ──────────────────────────── */}
      <AnimatePresence>
        {playingVideo && (
          <motion.div initial={{ opacity:0,height:0 }} animate={{ opacity:1,height:'auto' }}
            exit={{ opacity:0,height:0 }} className="glass-morphism rounded-xl overflow-hidden flex-shrink-0">
            <div className="flex items-center justify-between px-4 py-2 border-b border-slate-700/50">
              <div className="flex items-center gap-2 min-w-0">
                <PlayIcon className="w-4 h-4 text-red-400 flex-shrink-0" />
                <span className="text-sm font-medium text-white truncate">{playingVideo.title}</span>
                <span className="text-xs text-slate-400 flex-shrink-0">— {playingVideo.channel}</span>
              </div>
              <div className="flex gap-2 flex-shrink-0">
                <a href={playingVideo.watchUrl} target="_blank" rel="noopener noreferrer"
                  className="p-1.5 bg-red-600/20 hover:bg-red-600/30 rounded text-red-400 text-xs flex items-center gap-1">
                  <ArrowTopRightOnSquareIcon className="w-3.5 h-3.5" /> YouTube
                </a>
                <button onClick={() => setPlayingVideo(null)}
                  className="p-1.5 bg-slate-700/50 hover:bg-slate-700 rounded text-slate-400">
                  <XMarkIcon className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="relative w-full" style={{ paddingBottom:'56.25%' }}>
              <iframe ref={iframeRef} src={playingVideo.embedUrl} title={playingVideo.title}
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                allowFullScreen className="absolute inset-0 w-full h-full" />
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* ── Tab switcher (always visible) ─────────────────────── */}
      <div className="glass-morphism p-3 rounded-xl flex-shrink-0">
        <div className="flex items-center justify-between mb-0">
          <h3 className="text-sm font-semibold text-purple-300">Media & Music</h3>
        </div>
        <div className="flex gap-2 mt-2 flex-wrap">
          {TAB_BTN('spotify', '🎵 Spotify')}
          {TAB_BTN('youtube', '▶ YouTube')}
          {TAB_BTN('local',   '📁 Local Files')}
        </div>
      </div>

      {/* ── Spotify tab ───────────────────────────────────────── */}
      {activeTab === 'spotify' && (
        <div className="flex-1 glass-morphism p-3 rounded-xl overflow-hidden min-h-0">
          <SpotifyPlayer addNotification={addNotification} />
        </div>
      )}

      {/* ── YouTube / Local search bar ────────────────────────── */}
      {activeTab !== 'spotify' && (
        <div className="glass-morphism px-4 py-3 rounded-xl flex-shrink-0">
          <div className="flex gap-2">
            <div className="flex-1 relative">
              <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
              <input type="text" value={searchQuery} onChange={e => setSearchQuery(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleSearch()}
                placeholder={activeTab === 'youtube' ? 'Search songs, movies…' : 'Search local files…'}
                className="w-full pl-9 pr-4 py-2.5 bg-slate-800/50 border border-slate-600/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-purple-500 text-white placeholder-slate-400 text-sm"
              />
            </div>
            {activeTab === 'local' && (
              <select value={localType} onChange={e => setLocalType(e.target.value as any)}
                className="px-3 py-2.5 bg-slate-800/50 border border-slate-600/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500">
                <option value="all">All</option>
                <option value="music">Music</option>
                <option value="video">Video</option>
              </select>
            )}
            <button onClick={handleSearch} disabled={loading}
              className="px-4 py-2.5 bg-gradient-to-r from-blue-600 to-purple-600 rounded-xl hover:from-blue-700 hover:to-purple-700 transition-all text-white text-sm font-semibold disabled:opacity-50 flex items-center gap-1.5">
              {loading ? <ArrowPathIcon className="w-4 h-4 animate-spin" /> : <MagnifyingGlassIcon className="w-4 h-4" />}
              Search
            </button>
          </div>
          {activeTab === 'local' && (
            <p className="text-xs text-slate-500 mt-2">
              🔒 Only searches authorized folders. Manage in Folder Permissions.
            </p>
          )}
        </div>
      )}

      {/* ── YouTube / Local results ───────────────────────────── */}
      {activeTab !== 'spotify' && (
        <div className="flex-1 glass-morphism p-4 rounded-xl overflow-hidden flex flex-col min-h-0">

          {/* Loading */}
          {loading && (
            <div className="flex-1 flex flex-col items-center justify-center">
              <ArrowPathIcon className="w-8 h-8 text-purple-400 animate-spin mb-3" />
              <p className="text-slate-400 text-sm">Searching…</p>
            </div>
          )}

          {/* Error */}
          {!loading && error && (
            <div className="flex-1 flex flex-col items-center justify-center text-red-400">
              <ExclamationCircleIcon className="w-10 h-10 mb-3 opacity-70" />
              <p className="font-semibold mb-1 text-sm">Error</p>
              <p className="text-xs text-center text-red-300 max-w-xs">{error}</p>
              <button onClick={handleSearch} className="mt-3 px-3 py-1.5 bg-red-600/20 hover:bg-red-600/30 rounded-lg text-xs">Retry</button>
            </div>
          )}

          {/* YouTube results */}
          {!loading && !error && activeTab === 'youtube' && (
            <>
              {!hasSearched && (
                <div className="flex-1 flex flex-col items-center justify-center text-slate-500">
                  <MusicalNoteIcon className="w-12 h-12 mb-3 opacity-40" />
                  <p className="text-sm">Search for a song or video</p>
                  <p className="text-xs mt-1 opacity-70">Videos play embedded inside ARVOS</p>
                </div>
              )}
              {hasSearched && ytResults.length === 0 && (
                <div className="flex-1 flex flex-col items-center justify-center text-slate-500">
                  <MagnifyingGlassIcon className="w-10 h-10 mb-3 opacity-40" />
                  <p className="text-sm">No results found</p>
                </div>
              )}
              {ytResults.length > 0 && (
                <div className="flex-1 overflow-y-auto space-y-3 pr-1">
                  <p className="text-xs text-slate-400 mb-1">{ytResults.length} results</p>
                  {ytResults.map((v, idx) => (
                    <motion.div key={v.videoId} initial={{ opacity:0,y:10 }} animate={{ opacity:1,y:0 }}
                      transition={{ delay: idx * 0.04 }}
                      className={`flex gap-3 p-3 rounded-xl cursor-pointer transition-all ${
                        playingVideo?.videoId === v.videoId
                          ? 'bg-red-900/20 ring-1 ring-red-500/40'
                          : 'bg-slate-800/50 hover:bg-slate-700/50'
                      }`}
                      onClick={() => { setPlayingVideo(v); addNotification(`▶ ${v.title}`) }}>
                      <div className="relative flex-shrink-0">
                        {v.thumbnail
                          ? <img src={v.thumbnail} alt={v.title} className="w-28 h-16 object-cover rounded-lg" />
                          : <div className="w-28 h-16 bg-slate-700 rounded-lg flex items-center justify-center"><FilmIcon className="w-8 h-8 text-slate-500" /></div>
                        }
                        {playingVideo?.videoId === v.videoId && (
                          <div className="absolute inset-0 flex items-center justify-center bg-black/40 rounded-lg">
                            <PauseIcon className="w-6 h-6 text-white" />
                          </div>
                        )}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-white text-sm font-medium line-clamp-2 mb-0.5">{v.title}</p>
                        <p className="text-slate-400 text-xs mb-0.5">{v.channel}</p>
                        <p className="text-slate-500 text-xs">{v.publishedAt}</p>
                      </div>
                      <div className="flex flex-col gap-1 flex-shrink-0">
                        <button onClick={e => { e.stopPropagation(); setPlayingVideo(v) }}
                          className="p-1.5 bg-red-600/20 hover:bg-red-600/30 rounded text-red-400">
                          <PlayIcon className="w-4 h-4" />
                        </button>
                        <a href={v.watchUrl} target="_blank" rel="noopener noreferrer"
                          onClick={e => e.stopPropagation()}
                          className="p-1.5 bg-slate-700/50 hover:bg-slate-700 rounded text-slate-400">
                          <ArrowTopRightOnSquareIcon className="w-4 h-4" />
                        </a>
                      </div>
                    </motion.div>
                  ))}
                </div>
              )}
            </>
          )}

          {/* Local file results */}
          {!loading && !error && activeTab === 'local' && (
            <>
              {!hasSearched && (
                <div className="flex-1 flex flex-col items-center justify-center text-slate-500">
                  <FolderOpenIcon className="w-12 h-12 mb-3 opacity-40" />
                  <p className="text-sm">Search your authorized local folders</p>
                  <p className="text-xs mt-1 opacity-70">Add folders in Folder Permissions first</p>
                </div>
              )}
              {hasSearched && localResults.length === 0 && (
                <div className="flex-1 flex flex-col items-center justify-center text-slate-500">
                  <ExclamationCircleIcon className="w-10 h-10 mb-3 opacity-40" />
                  <p className="text-sm font-semibold">Not found in authorized folders</p>
                  <p className="text-xs mt-1 text-center max-w-xs opacity-70">
                    Authorize the correct folder in Folder Permissions.
                  </p>
                </div>
              )}
              {localResults.length > 0 && (
                <div className="flex-1 overflow-y-auto space-y-2 pr-1">
                  <p className="text-xs text-slate-400 mb-1">{localResults.length} files found</p>
                  {localResults.map((file, idx) => (
                    <motion.div key={file.path} initial={{ opacity:0,y:8 }} animate={{ opacity:1,y:0 }}
                      transition={{ delay: idx * 0.03 }}
                      className="flex items-center gap-3 p-3 bg-slate-800/50 hover:bg-slate-700/50 rounded-xl cursor-pointer transition-all"
                      onClick={() => openLocalFile(file.path, file.name)}>
                      <div className="w-10 h-10 bg-slate-700/50 rounded-lg flex items-center justify-center flex-shrink-0">
                        {file.type === 'music' ? <MusicalNoteIcon className="w-5 h-5 text-green-400" />
                          : file.type === 'video' ? <FilmIcon className="w-5 h-5 text-red-400" />
                          : <TvIcon className="w-5 h-5 text-blue-400" />}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-white text-sm font-medium truncate">{file.name}</p>
                        <p className="text-slate-500 text-xs truncate">{file.path}</p>
                        <p className="text-slate-500 text-xs">{fmtSize(file.size)}</p>
                      </div>
                      <button onClick={e => { e.stopPropagation(); openLocalFile(file.path, file.name) }}
                        className="p-2 bg-green-600/20 hover:bg-green-600/30 rounded-lg text-green-400 flex-shrink-0">
                        <PlayIcon className="w-4 h-4" />
                      </button>
                    </motion.div>
                  ))}
                </div>
              )}
            </>
          )}

        </div>
      )}
    </div>
  )
}
