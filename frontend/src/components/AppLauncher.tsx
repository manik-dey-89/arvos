'use client'

import { useState, useCallback, useRef, useEffect } from 'react'
import {
  CubeIcon,
  PlayIcon,
  MagnifyingGlassIcon,
  Cog6ToothIcon,
  FolderIcon,
  DocumentIcon,
  GlobeAltIcon,
  FireIcon,
  CpuChipIcon,
  CameraIcon,
  ChatBubbleLeftRightIcon,
  MusicalNoteIcon,
  VideoCameraIcon,
  PaintBrushIcon,
  CalculatorIcon,
  ClockIcon,
  CheckCircleIcon,
  ExclamationCircleIcon,
  ArrowPathIcon,
  ArrowDownTrayIcon,
  XMarkIcon,
  ShoppingBagIcon,
} from '@heroicons/react/24/outline'
import { motion, AnimatePresence } from 'framer-motion'

// ─── Types ───────────────────────────────────────────────────────────────────

interface Application {
  id: string
  name: string
  icon: any
  category: string
  launchName: string
  description: string
  isUWP?: boolean
  color: string
}

interface SearchResult {
  key: string
  name: string
  publisher: string
  description: string
  official_url: string | null
  installer_type: 'exe' | 'store'
  store_id: string | null
  installed: boolean
  launch_key: string | null
}

interface AppLauncherProps {
  addNotification: (message: string) => void
}

// ─── Constants ────────────────────────────────────────────────────────────────

import { API_URL as API_BASE, authHeaders } from '@/lib/api'
import { logActivity } from './CommandHistory'

// ─── Component ────────────────────────────────────────────────────────────────

// ─── Deployed-environment Agent types ────────────────────────────────────────
interface AgentApp {
  name: string
  path: string
  icon: string
}

export function AppLauncher({ addNotification }: AppLauncherProps) {
  const [searchQuery, setSearchQuery]     = useState('')
  const [gridFilter, setGridFilter]       = useState('')   // drives the grid independently
  const [selectedCategory, setSelectedCategory] = useState('all')
  const [recentApps, setRecentApps]       = useState<string[]>([])
  const [launchingId, setLaunchingId]     = useState<string | null>(null)
  const [appStatuses, setAppStatuses]     = useState<Record<string, 'success' | 'error' | 'not_found'>>({})

  // Smart search state
  const [searchResults, setSearchResults]       = useState<SearchResult[] | null>(null)
  const [searchLoading, setSearchLoading]       = useState(false)
  const [searchError, setSearchError]           = useState<string | null>(null)
  const [confirmDownload, setConfirmDownload]   = useState<SearchResult | null>(null)
  const [downloadingKey, setDownloadingKey]     = useState<string | null>(null)

  const searchInputRef = useRef<HTMLInputElement>(null)

  // ─── App catalogue (grid) ──────────────────────────────────────────────────

  const applications: Application[] = [
    // System
    { id: 'cmd',        name: 'Command Prompt', icon: Cog6ToothIcon,            category: 'system',        launchName: 'cmd',      description: 'Windows command line',   color: 'text-gray-400' },
    { id: 'calculator', name: 'Calculator',      icon: CalculatorIcon,           category: 'system',        launchName: 'calc',     description: 'Perform calculations',   color: 'text-blue-400' },
    { id: 'explorer',   name: 'File Explorer',   icon: FolderIcon,               category: 'system',        launchName: 'explorer', description: 'Browse files',           color: 'text-yellow-400' },
    // Communication
    { id: 'discord',    name: 'Discord',          icon: ChatBubbleLeftRightIcon,  category: 'communication', launchName: 'discord',  description: 'Voice and text chat',    color: 'text-purple-400' },
    { id: 'zoom',       name: 'Zoom',             icon: VideoCameraIcon,          category: 'communication', launchName: 'zoom',     description: 'Video conferencing',     color: 'text-blue-400' },
    { id: 'whatsapp',   name: 'WhatsApp',         icon: ChatBubbleLeftRightIcon,  category: 'communication', launchName: 'whatsapp', description: 'Messaging app',          color: 'text-green-400' },
    // Gaming
    { id: 'steam',      name: 'Steam',            icon: FireIcon,                 category: 'gaming',        launchName: 'steam',    description: 'Gaming platform',        color: 'text-blue-500' },
    { id: 'epic',       name: 'Epic Games',       icon: CpuChipIcon,              category: 'gaming',        launchName: 'epic',     description: 'Game launcher',          color: 'text-purple-500' },
    { id: 'ea',         name: 'EA App',           icon: FireIcon,                 category: 'gaming',        launchName: 'ea',       description: 'EA games platform',      color: 'text-orange-500' },
    { id: 'xbox',       name: 'Xbox',             icon: CpuChipIcon,              category: 'gaming',        launchName: 'xbox',     description: 'Xbox app',   isUWP: true, color: 'text-green-500' },
    // Development
    { id: 'vscode',     name: 'VS Code',          icon: CpuChipIcon,              category: 'development',   launchName: 'vscode',   description: 'Code editor',            color: 'text-blue-500' },
    { id: 'pycharm',    name: 'PyCharm',          icon: CpuChipIcon,              category: 'development',   launchName: 'pycharm',  description: 'Python IDE',             color: 'text-green-500' },
    // Media
    { id: 'vlc',        name: 'VLC',              icon: VideoCameraIcon,          category: 'media',         launchName: 'vlc',      description: 'Media player',           color: 'text-orange-400' },
    { id: 'audacity',   name: 'Audacity',         icon: MusicalNoteIcon,          category: 'media',         launchName: 'audacity', description: 'Audio editor',           color: 'text-blue-600' },
    { id: 'spotify',    name: 'Spotify',          icon: MusicalNoteIcon,          category: 'media',         launchName: 'spotify',  description: 'Music streaming',        color: 'text-green-400' },
    { id: 'davinci',    name: 'DaVinci Resolve',  icon: VideoCameraIcon,          category: 'media',         launchName: 'davinci',  description: 'Video editing',          color: 'text-purple-600' },
    // Productivity
    { id: 'chrome',     name: 'Chrome',           icon: GlobeAltIcon,             category: 'productivity',  launchName: 'chrome',   description: 'Web browser',            color: 'text-red-500' },
    { id: 'edge',       name: 'Edge',             icon: GlobeAltIcon,             category: 'productivity',  launchName: 'edge',     description: 'Web browser',            color: 'text-blue-600' },
    // Windows Store
    { id: 'photos',     name: 'Photos',           icon: CameraIcon,               category: 'windows-store', launchName: 'photos',   description: 'Photo viewer', isUWP: true, color: 'text-blue-400' },
    { id: 'camera',     name: 'Camera',           icon: CameraIcon,               category: 'windows-store', launchName: 'camera',   description: 'Camera app',   isUWP: true, color: 'text-purple-400' },
    { id: 'clock',      name: 'Clock',            icon: ClockIcon,                category: 'windows-store', launchName: 'clock',    description: 'Clock & alarms', isUWP: true, color: 'text-green-400' },
    { id: 'store',      name: 'MS Store',         icon: CubeIcon,                 category: 'windows-store', launchName: 'store',    description: 'Windows Store', isUWP: true, color: 'text-blue-500' },
  ]

  const categories = [
    { id: 'all',           name: 'All',           icon: CubeIcon },
    { id: 'system',        name: 'System',        icon: Cog6ToothIcon },
    { id: 'communication', name: 'Communication', icon: ChatBubbleLeftRightIcon },
    { id: 'gaming',        name: 'Gaming',        icon: FireIcon },
    { id: 'development',   name: 'Development',   icon: CpuChipIcon },
    { id: 'media',         name: 'Media',         icon: VideoCameraIcon },
    { id: 'creative',      name: 'Creative',      icon: PaintBrushIcon },
    { id: 'productivity',  name: 'Productivity',  icon: DocumentIcon },
    { id: 'windows-store', name: 'WinStore',      icon: CubeIcon },
  ]

  // ─── Helpers ───────────────────────────────────────────────────────────────

  const clearStatus = (id: string) =>
    setTimeout(() => setAppStatuses(prev => { const n = { ...prev }; delete n[id]; return n }), 4000)

  // ─── Launch (grid app) ────────────────────────────────────────────────────

  const launchApplication = useCallback(async (app: Application) => {
    if (launchingId) return
    setLaunchingId(app.id)
    addNotification(`Launching ${app.name}…`)
    try {
      const res  = await fetch(`${API_BASE}/api/apps/launch`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ name: app.launchName }),
      })
      const data = await res.json()
      if (res.ok && data.success) {
        addNotification(`✅ ${app.name} launched successfully`)
        setAppStatuses(prev => ({ ...prev, [app.id]: 'success' }))
        setRecentApps(prev => [app.id, ...prev.filter(id => id !== app.id)].slice(0, 6))
      } else if (res.status === 404) {
        addNotification(`❌ ${app.name} not found on this system`)
        setAppStatuses(prev => ({ ...prev, [app.id]: 'not_found' }))
        // Not installed — find the official download source and offer it
        try {
          const sres  = await fetch(`${API_BASE}/api/apps/search`, {
            method: 'POST',
            headers: authHeaders({ 'Content-Type': 'application/json' }),
            body: JSON.stringify({ query: app.name }),
          })
          if (sres.ok) {
            const sdata = await sres.json()
            const miss = (sdata.results as SearchResult[]).find(r => !r.installed && r.official_url)
            if (miss) setConfirmDownload(miss)
          }
        } catch { /* backend unreachable — already reported above */ }
      } else {
        addNotification(`❌ Failed to launch ${app.name}: ${data.error || 'Unknown error'}`)
        setAppStatuses(prev => ({ ...prev, [app.id]: 'error' }))
      }
    } catch {
      addNotification(`❌ Backend unreachable. Is the backend running?`)
      setAppStatuses(prev => ({ ...prev, [app.id]: 'error' }))
      logActivity('app', `Launch app: ${app.name}`, 'Backend unreachable', 'browser', 0, false)
    } finally {
      setLaunchingId(null)
      clearStatus(app.id)
    }
  }, [launchingId, addNotification])

  // ─── Launch (search result, already installed) ────────────────────────────

  const launchSearchResult = useCallback(async (result: SearchResult) => {
    if (!result.launch_key || launchingId) return
    setLaunchingId(`sr-${result.key}`)
    addNotification(`Launching ${result.name}…`)
    try {
      const res  = await fetch(`${API_BASE}/api/apps/launch`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ name: result.launch_key }),
      })
      const data = await res.json()
      if (res.ok && data.success) {
        addNotification(`✅ ${result.name} launched successfully`)
      } else if (res.status === 404) {
        addNotification(`❌ ${result.name} not found on this system`)
      } else {
        addNotification(`❌ Failed to launch ${result.name}: ${data.error || 'Unknown error'}`)
      }
    } catch {
      addNotification(`❌ Backend unreachable.`)
      logActivity('app', `Launch app: ${result.name}`, 'Backend unreachable', 'browser', 0, false)
    } finally {
      setLaunchingId(null)
    }
  }, [launchingId, addNotification])

  // ─── Smart search ─────────────────────────────────────────────────────────

  const runSearch = useCallback(async () => {
    const q = searchQuery.trim()
    if (!q) return
    setSearchLoading(true)
    setSearchError(null)
    setSearchResults(null)
    setConfirmDownload(null)
    setGridFilter('')   // grid shows all apps while results panel is active
    try {
      const res  = await fetch(`${API_BASE}/api/apps/search`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ query: q }),
      })
      const data = await res.json()
      if (!res.ok) { setSearchError(data.error || 'Search failed'); return }
      setSearchResults(data.results as SearchResult[])
      if (data.results.length === 0) setSearchError(`No results found for "${q}"`)
    } catch {
      setSearchError('Backend unreachable. Is the backend running?')
      logActivity('app', `App search: ${searchQuery}`, 'Backend unreachable', 'browser', 0, false)
    } finally {
      setSearchLoading(false)
    }
  }, [searchQuery])

  const clearSearch = () => {
    setSearchResults(null)
    setSearchError(null)
    setConfirmDownload(null)
    setSearchQuery('')
    setGridFilter('')
  }

  // ─── Download / Install ───────────────────────────────────────────────────

  const openDownload = useCallback((result: SearchResult) => {
    if (!result.official_url) return
    setDownloadingKey(result.key)
    addNotification(`Opening official download page for ${result.name}…`)

    if (result.installer_type === 'store' && result.store_id) {
      // Open directly in Microsoft Store
      window.open(`ms-windows-store://pdp/?productid=${result.store_id}`, '_self')
    } else {
      window.open(result.official_url, '_blank', 'noopener,noreferrer')
    }

    setTimeout(() => {
      setDownloadingKey(null)
      addNotification(`✅ Download page for ${result.name} opened — install it, then relaunch from here.`)
      setConfirmDownload(null)
    }, 1500)
  }, [addNotification])

  // ─── Derived state ────────────────────────────────────────────────────────

  const filteredApps = applications.filter(app => {
    const q = gridFilter.toLowerCase()
    const matchesSearch = !q ||
      app.name.toLowerCase().includes(q) ||
      app.description.toLowerCase().includes(q)
    const matchesCategory = selectedCategory === 'all' || app.category === selectedCategory
    return matchesSearch && matchesCategory
  })

  const getStatusIcon = (appId: string) => {
    const s = appStatuses[appId]
    if (!s) return null
    if (s === 'success')   return <CheckCircleIcon    className="w-4 h-4 text-green-400 absolute top-1 right-1" />
    if (s === 'not_found') return <ExclamationCircleIcon className="w-4 h-4 text-yellow-400 absolute top-1 right-1" />
    return                        <ExclamationCircleIcon className="w-4 h-4 text-red-400 absolute top-1 right-1" />
  }

  // ─── Deployed environment: companion agent state ──────────────────────────
  const isDeployed = !API_BASE.includes('localhost') && !API_BASE.includes('127.0.0.1')

  const [agentConnected, setAgentConnected]           = useState(false)
  const [agentApps, setAgentApps]                     = useState<AgentApp[]>([])
  const [agentPairingToken, setAgentPairingToken]     = useState<string | null>(null)
  const [agentTokenLoading, setAgentTokenLoading]     = useState(false)
  const [agentCheckingConn, setAgentCheckingConn]     = useState(false)
  const [agentLaunchingPath, setAgentLaunchingPath]   = useState<string | null>(null)
  const [agentLaunchStatus, setAgentLaunchStatus]     = useState<Record<string, 'success' | 'error'>>({})
  const [agentAppFilter, setAgentAppFilter]           = useState('')

  useEffect(() => {
    if (!isDeployed) return
    fetch(`${API_BASE}/api/agent/status`, { headers: authHeaders() })
      .then(r => r.json())
      .then(d => {
        setAgentConnected(d.connected === true)
        if (d.connected) {
          fetch(`${API_BASE}/api/agent/apps`, { headers: authHeaders() })
            .then(r => r.json())
            .then(d2 => { if (d2.apps) setAgentApps(d2.apps) })
            .catch(() => {})
        } else {
          setAgentTokenLoading(true)
          fetch(`${API_BASE}/api/agent/pair`, { method: 'POST', headers: authHeaders() })
            .then(r => r.json())
            .then(d2 => { if (d2.token) setAgentPairingToken(d2.token) })
            .catch(() => {})
            .finally(() => setAgentTokenLoading(false))
        }
      })
      .catch(() => {})
  }, [isDeployed])

  const checkAgentConnection = useCallback(async () => {
    setAgentCheckingConn(true)
    try {
      const r = await fetch(`${API_BASE}/api/agent/status`, { headers: authHeaders() })
      const d = await r.json()
      setAgentConnected(d.connected === true)
      if (d.connected) {
        const r2 = await fetch(`${API_BASE}/api/agent/apps`, { headers: authHeaders() })
        const d2 = await r2.json()
        if (d2.apps) setAgentApps(d2.apps)
        addNotification('✅ Agent connected! Your apps are loaded.')
      } else {
        addNotification('❌ Agent not connected yet. Make sure the companion agent is running.')
      }
    } catch {
      addNotification('❌ Could not reach backend.')
    } finally {
      setAgentCheckingConn(false)
    }
  }, [addNotification])

  const launchAgentApp = useCallback(async (agentApp: AgentApp) => {
    setAgentLaunchingPath(agentApp.path)
    addNotification(`Launching ${agentApp.name}…`)
    try {
      const r = await fetch(`${API_BASE}/api/agent/launch`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ path: agentApp.path, name: agentApp.name }),
      })
      const d = await r.json()
      if (r.ok && d.success) {
        addNotification(`✅ ${agentApp.name} launched on your device`)
        setAgentLaunchStatus(prev => ({ ...prev, [agentApp.path]: 'success' }))
        setTimeout(() => setAgentLaunchStatus(prev => { const n = { ...prev }; delete n[agentApp.path]; return n }), 4000)
      } else {
        addNotification(`❌ Failed to launch ${agentApp.name}: ${d.error || 'Unknown error'}`)
        setAgentLaunchStatus(prev => ({ ...prev, [agentApp.path]: 'error' }))
        setTimeout(() => setAgentLaunchStatus(prev => { const n = { ...prev }; delete n[agentApp.path]; return n }), 4000)
      }
    } catch {
      addNotification(`❌ Backend unreachable.`)
    } finally {
      setAgentLaunchingPath(null)
    }
  }, [addNotification])

  // ─── Render ───────────────────────────────────────────────────────────────

  return (
    <div className="h-full flex flex-col space-y-4">

      {/* ── Deployed companion agent panel ──────────────────────────── */}
      {isDeployed && (
        <div className="space-y-4">
          {!agentConnected ? (
            <AgentConnectionPanel
              pairingToken={agentPairingToken}
              loadingToken={agentTokenLoading}
              onCheckConnection={checkAgentConnection}
              checking={agentCheckingConn}
            />
          ) : (
            <AgentAppGrid
              apps={agentApps}
              onLaunch={launchAgentApp}
              launchingPath={agentLaunchingPath}
              launchStatus={agentLaunchStatus}
              filterQuery={agentAppFilter}
              onFilterChange={setAgentAppFilter}
            />
          )}
        </div>
      )}

      {/* ── Header + Search bar ─────────────────────────────────────────── */}
      {/* On deployed site: only show localhost UI when agent is connected (agent UI handles everything else) */}
      <div className={isDeployed ? 'hidden' : ''}>
      <div className="glass-morphism p-5 rounded-xl">
        <h3 className="text-lg font-semibold mb-3 text-purple-300">Application Launcher</h3>

        {/* Main search row */}
        <div className="flex gap-2 mb-2">
          <div className="flex-1 relative">
            <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
            <input
              ref={searchInputRef}
              type="text"
              value={searchQuery}
              onChange={e => { setSearchQuery(e.target.value); setGridFilter(e.target.value); setSearchResults(null); setSearchError(null) }}
              onKeyDown={e => e.key === 'Enter' && runSearch()}
              placeholder="Search or find any application…"
              className="w-full pl-10 pr-4 py-2.5 glass-input rounded-xl"
            />
          </div>
          <button
            onClick={runSearch}
            disabled={!searchQuery.trim() || searchLoading}
            className="px-4 py-2 btn-primary-aurora rounded-xl text-white text-sm disabled:opacity-40 flex items-center gap-1.5 whitespace-nowrap"
          >
            {searchLoading
              ? <ArrowPathIcon className="w-4 h-4 animate-spin" />
              : <MagnifyingGlassIcon className="w-4 h-4" />}
            Search
          </button>
          {(searchResults !== null || searchError) && (
            <button
              onClick={clearSearch}
              className="px-3 py-2 bg-slate-700/50 hover:bg-slate-600/50 rounded-xl transition-all text-slate-400 hover:text-white"
              title="Clear search"
            >
              <XMarkIcon className="w-4 h-4" />
            </button>
          )}
        </div>

        <p className="text-xs text-slate-500">
          Search finds both installed and uninstalled apps — with official download links for missing ones.
        </p>
      </div>

      {/* ── Confirm download dialog ─────────────────────────────────────── */}
      <AnimatePresence>
        {confirmDownload && (
          <motion.div
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="glass-morphism p-4 rounded-xl border border-amber-500/30 bg-amber-900/10"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex-1">
                <p className="text-amber-300 font-semibold text-sm mb-1">
                  Download {confirmDownload.name}?
                </p>
                <p className="text-slate-400 text-xs mb-1">
                  <span className="text-slate-300">Publisher:</span> {confirmDownload.publisher}
                </p>
                <p className="text-slate-400 text-xs mb-2">
                  <span className="text-slate-300">Source:</span>{' '}
                  <span className="text-blue-400 break-all">{confirmDownload.official_url}</span>
                </p>
                <p className="text-xs text-slate-500">
                  {confirmDownload.installer_type === 'store'
                    ? 'This will open the Microsoft Store listing. Install from there.'
                    : 'This will open the official publisher website in your browser. Download and run the installer from there.'}
                </p>
              </div>
              <button onClick={() => setConfirmDownload(null)} className="text-slate-500 hover:text-white mt-0.5">
                <XMarkIcon className="w-4 h-4" />
              </button>
            </div>
            <div className="flex gap-2 mt-3">
              <button
                onClick={() => openDownload(confirmDownload)}
                disabled={downloadingKey === confirmDownload.key}
                className="flex items-center gap-1.5 px-4 py-2 bg-amber-600 hover:bg-amber-500 disabled:opacity-50 rounded-lg text-white text-sm transition-all"
              >
                {downloadingKey === confirmDownload.key
                  ? <ArrowPathIcon className="w-4 h-4 animate-spin" />
                  : confirmDownload.installer_type === 'store'
                    ? <ShoppingBagIcon className="w-4 h-4" />
                    : <ArrowDownTrayIcon className="w-4 h-4" />}
                {confirmDownload.installer_type === 'store' ? 'Open in MS Store' : 'Go to Download Page'}
              </button>
              <button
                onClick={() => setConfirmDownload(null)}
                className="px-4 py-2 bg-slate-700/60 hover:bg-slate-600/60 rounded-lg text-slate-300 text-sm transition-all"
              >
                Cancel
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* ── Smart search results ────────────────────────────────────────── */}
      <AnimatePresence>
        {(searchResults !== null || searchError || searchLoading) && (
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            className="glass-morphism p-4 rounded-xl"
          >
            <div className="flex items-center justify-between mb-3">
              <h4 className="text-sm font-semibold text-purple-300">
                {searchLoading ? 'Searching…' : searchError ? 'No results' : `Search results for "${searchQuery}"`}
              </h4>
              {searchResults && (
                <span className="text-xs text-slate-400">
                  {searchResults.filter(r => r.installed).length} installed ·{' '}
                  {searchResults.filter(r => !r.installed).length} not installed
                </span>
              )}
            </div>

            {searchLoading && (
              <div className="flex items-center gap-2 text-slate-400 text-sm py-4 justify-center">
                <ArrowPathIcon className="w-5 h-5 animate-spin" />
                Checking installed applications…
              </div>
            )}

            {searchError && !searchLoading && (
              <div className="flex items-center gap-2 text-slate-400 text-sm py-2">
                <ExclamationCircleIcon className="w-5 h-5 text-yellow-400" />
                {searchError}
              </div>
            )}

            {searchResults && !searchLoading && (
              <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                {searchResults.map(result => (
                  <motion.div
                    key={result.key}
                    initial={{ opacity: 0, x: -8 }}
                    animate={{ opacity: 1, x: 0 }}
                    className={`flex items-center justify-between gap-3 p-3 rounded-xl border transition-all ${
                      result.installed
                        ? 'bg-green-900/10 border-green-600/20'
                        : 'bg-white/5 border-white/10'
                    }`}
                  >
                    {/* Info */}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-0.5">
                        <span className="text-sm font-medium text-white truncate">{result.name}</span>
                        {result.installed
                          ? <span className="text-[10px] px-1.5 py-0.5 bg-green-700/40 text-green-400 rounded-full whitespace-nowrap">Installed</span>
                          : <span className="text-[10px] px-1.5 py-0.5 bg-slate-700/60 text-slate-400 rounded-full whitespace-nowrap">Not installed</span>
                        }
                        {result.installer_type === 'store' && (
                          <span className="text-[10px] px-1.5 py-0.5 bg-blue-700/30 text-blue-400 rounded-full whitespace-nowrap">Store</span>
                        )}
                      </div>
                      <p className="text-xs text-slate-400 truncate">{result.publisher} · {result.description}</p>
                    </div>

                    {/* Action */}
                    <div className="shrink-0">
                      {result.installed ? (
                        <button
                          onClick={() => launchSearchResult(result)}
                          disabled={launchingId === `sr-${result.key}`}
                          className="flex items-center gap-1.5 px-3 py-1.5 bg-purple-600/20 hover:bg-purple-600/40 border border-purple-500/30 rounded-lg text-purple-300 text-xs transition-all disabled:opacity-50"
                        >
                          {launchingId === `sr-${result.key}`
                            ? <ArrowPathIcon className="w-3.5 h-3.5 animate-spin" />
                            : <PlayIcon className="w-3.5 h-3.5" />}
                          Launch
                        </button>
                      ) : result.official_url ? (
                        <button
                          onClick={() => setConfirmDownload(result)}
                          className="flex items-center gap-1.5 px-3 py-1.5 bg-amber-600/20 hover:bg-amber-600/40 border border-amber-500/30 rounded-lg text-amber-300 text-xs transition-all"
                        >
                          {result.installer_type === 'store'
                            ? <ShoppingBagIcon className="w-3.5 h-3.5" />
                            : <ArrowDownTrayIcon className="w-3.5 h-3.5" />}
                          {result.installer_type === 'store' ? 'Get from Store' : 'Download'}
                        </button>
                      ) : (
                        <span className="text-xs text-slate-500 italic">No source available</span>
                      )}
                    </div>
                  </motion.div>
                ))}
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>

      {/* ── Category Tabs ───────────────────────────────────────────────── */}
      <div className="glass-morphism p-3 rounded-xl">
        <div className="flex flex-wrap gap-2">
          {categories.map(cat => {
            const Icon = cat.icon
            return (
              <button
                key={cat.id}
                onClick={() => setSelectedCategory(cat.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm transition-all ${
                  selectedCategory === cat.id
                    ? 'bg-purple-600/20 text-purple-400 border border-purple-500/30'
                    : 'text-slate-400 hover:text-white hover:bg-slate-700/50'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{cat.name}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* ── Recent Apps ─────────────────────────────────────────────────── */}
      {recentApps.length > 0 && (
        <div className="glass-morphism p-4 rounded-xl">
          <h4 className="font-semibold text-purple-300 mb-3 text-sm">Recently Launched</h4>
          <div className="flex flex-wrap gap-3">
            {recentApps.map(appId => {
              const app = applications.find(a => a.id === appId)
              if (!app) return null
              const Icon = app.icon
              return (
                <motion.button
                  key={appId}
                  whileHover={{ scale: 1.05 }}
                  whileTap={{ scale: 0.95 }}
                  onClick={() => launchApplication(app)}
                  disabled={launchingId === app.id}
                  className="relative flex flex-col items-center gap-1.5 p-3 bg-white/5 rounded-lg hover:bg-white/10 hover:border hover:border-aurora-cyan/20 transition-all duration-200"
                >
                  <div className="w-10 h-10 bg-aurora-cyan/10 rounded-lg flex items-center justify-center">
                    {launchingId === app.id
                      ? <ArrowPathIcon className="w-5 h-5 text-purple-400 animate-spin" />
                      : <Icon className={`w-5 h-5 ${app.color}`} />}
                  </div>
                  <span className="text-xs text-slate-300">{app.name}</span>
                  {getStatusIcon(app.id)}
                </motion.button>
              )
            })}
          </div>
        </div>
      )}

      {/* ── Apps Grid ───────────────────────────────────────────────────── */}
      <div className="flex-1 glass-morphism p-5 rounded-xl overflow-hidden">
        <div className="flex items-center justify-between mb-3">
          <h4 className="font-semibold text-purple-300 text-sm capitalize">
            {selectedCategory === 'all' ? 'All Applications' : selectedCategory}
          </h4>
          <span className="text-xs text-slate-400">{filteredApps.length} apps</span>
        </div>

        <div className="overflow-y-auto h-full pb-4">
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3">
            {filteredApps.map((app, idx) => {
              const Icon   = app.icon
              const status = appStatuses[app.id]
              return (
                <motion.button
                  key={app.id}
                  initial={{ opacity: 0, y: 15 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: idx * 0.03 }}
                  whileHover={{ scale: 1.04 }}
                  whileTap={{ scale: 0.96 }}
                  onClick={() => launchApplication(app)}
                  disabled={launchingId === app.id}
                  className={`relative flex flex-col items-center gap-2 p-3 rounded-xl transition-all
                    ${status === 'success'   ? 'bg-green-900/20 border border-green-600/30'  :
                      status === 'not_found' ? 'bg-yellow-900/20 border border-yellow-600/30' :
                      status === 'error'     ? 'bg-red-900/20 border border-red-600/30'       :
                      'bg-white/5 hover:bg-white/8 border border-transparent hover:border-aurora-cyan/20'}`}
                >
                  <div className="w-12 h-12 bg-aurora-cyan/10 rounded-xl flex items-center justify-center">
                    {launchingId === app.id
                      ? <ArrowPathIcon className="w-6 h-6 text-purple-400 animate-spin" />
                      : <Icon className={`w-6 h-6 ${app.color}`} />}
                  </div>
                  <span className="text-xs text-white text-center leading-tight">{app.name}</span>
                  {app.isUWP && <span className="text-[9px] text-slate-500">Store</span>}
                  {getStatusIcon(app.id)}
                </motion.button>
              )
            })}
          </div>

          {filteredApps.length === 0 && !searchResults && (
            <div className="flex flex-col items-center justify-center py-12 text-slate-500">
              <MagnifyingGlassIcon className="w-10 h-10 mb-3" />
              <p className="text-sm mb-2">No apps match "{gridFilter}" in the grid</p>
              <button
                onClick={runSearch}
                disabled={searchLoading}
                className="flex items-center gap-1.5 px-4 py-2 bg-purple-600/20 hover:bg-purple-600/40 border border-purple-500/30 rounded-lg text-purple-300 text-sm transition-all"
              >
                {searchLoading ? <ArrowPathIcon className="w-4 h-4 animate-spin" /> : <MagnifyingGlassIcon className="w-4 h-4" />}
                Search all apps including uninstalled
              </button>
            </div>
          )}
        </div>
      </div>
      {/* End of localhost-only launcher UI */}
      </div>
    </div>
  )
}


// --- Deployed-environment Agent UI Components -----------------------------

interface AgentConnectionPanelProps {
  pairingToken: string | null
  loadingToken: boolean
  onCheckConnection: () => void
  checking: boolean
}

export function AgentConnectionPanel({ pairingToken, loadingToken, onCheckConnection, checking }: AgentConnectionPanelProps) {
  return (
    <div className="glass-morphism p-5 rounded-xl border border-cyan-500/30">
      <h4 className="text-base font-semibold text-cyan-300 mb-1">
        Connect Your Device
      </h4>
      <p className="text-xs text-slate-400 mb-4">
        Run the ARVOS Companion Agent on your Windows PC to launch apps from this website.
      </p>

      {!pairingToken && !loadingToken && (
        <div className="mb-4 p-3 bg-amber-500/10 border border-amber-500/30 rounded-lg text-sm text-amber-300">
          <strong>Step 0:</strong> Click <strong>Sign In</strong> (top right) to get your personal pairing token.
        </div>
      )}

      <ol className="space-y-3 text-sm text-slate-300 mb-4">
        <li className="flex gap-2">
          <span className="text-cyan-400 font-bold flex-shrink-0">1.</span>
          <span>Install <strong>Python 3.9+</strong> from <a href="https://python.org" target="_blank" rel="noreferrer" className="text-cyan-400 underline">python.org</a></span>
        </li>
        <li className="flex gap-2">
          <span className="text-cyan-400 font-bold flex-shrink-0">2.</span>
          <span>
            Download the agent file:{' '}
            <a
              href="https://raw.githubusercontent.com/manik-dey-89/arvos/main/companion/agent.py"
              download="agent.py"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 px-2 py-0.5 bg-cyan-500/15 border border-cyan-500/30 rounded text-cyan-300 hover:bg-cyan-500/25 transition-all"
            >
              ⬇ Download agent.py
            </a>
          </span>
        </li>
        <li className="flex gap-2">
          <span className="text-cyan-400 font-bold flex-shrink-0">3.</span>
          <span>Open <strong>Command Prompt</strong> (press <code className="text-cyan-300 bg-slate-800 px-1 rounded">Win+R</code> → type <code className="text-cyan-300 bg-slate-800 px-1 rounded">cmd</code> → Enter), then navigate to your Downloads folder:</span>
        </li>
        <li className="flex gap-2 flex-col">
          <div className="flex gap-2">
            <span className="text-cyan-400 font-bold flex-shrink-0"></span>
          </div>
          <div className="ml-4 p-2 bg-slate-900/80 border border-cyan-500/20 rounded-lg font-mono text-xs text-green-300 select-all">
            cd %USERPROFILE%\Downloads
          </div>
        </li>
        <li className="flex gap-2">
          <span className="text-cyan-400 font-bold flex-shrink-0">4.</span>
          <span>Install the required package:</span>
        </li>
        <li className="flex gap-2 flex-col">
          <div className="flex gap-2">
            <span className="text-cyan-400 font-bold flex-shrink-0"></span>
          </div>
          <div className="ml-4 p-2 bg-slate-900/80 border border-cyan-500/20 rounded-lg font-mono text-xs text-green-300 select-all">
            pip install websockets
          </div>
        </li>
        <li className="flex gap-2 flex-col">
          <div className="flex gap-2">
            <span className="text-cyan-400 font-bold flex-shrink-0">5.</span>
            <span>Run the agent with your token:</span>
          </div>
          {loadingToken ? (
            <div className="ml-4 text-slate-400 text-xs animate-pulse">Loading your token...</div>
          ) : pairingToken ? (
            <div className="ml-4 p-3 bg-slate-900/80 border border-cyan-500/20 rounded-lg font-mono text-xs text-green-300 break-all select-all">
              python agent.py --token {pairingToken} --server wss://arvos-backend.onrender.com
            </div>
          ) : (
            <div className="ml-4 text-xs text-amber-400">Sign in first to see your command</div>
          )}
        </li>
      </ol>

      <button
        onClick={onCheckConnection}
        disabled={checking}
        className="flex items-center gap-2 px-4 py-2 btn-glass rounded-lg text-cyan-300 text-sm transition-all disabled:opacity-50"
      >
        {checking ? (
          <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
          </svg>
        ) : null}
        {checking ? 'Checking...' : 'Check Connection'}
      </button>
    </div>
  )
}

interface AgentAppGridProps {
  apps: AgentApp[]
  onLaunch: (app: AgentApp) => void
  launchingPath: string | null
  launchStatus: Record<string, 'success' | 'error'>
  filterQuery: string
  onFilterChange: (q: string) => void
}

// Map app names to relevant emoji icons
function getAppEmoji(name: string): string {
  const n = name.toLowerCase()
  if (n.includes('chrome') || n.includes('firefox') || n.includes('edge') || n.includes('browser')) return '🌐'
  if (n.includes('code') || n.includes('visual studio') || n.includes('cursor') || n.includes('intellij') || n.includes('pycharm') || n.includes('webstorm')) return '💻'
  if (n.includes('terminal') || n.includes('cmd') || n.includes('powershell') || n.includes('command prompt')) return '⌨️'
  if (n.includes('spotify') || n.includes('music') || n.includes('itunes') || n.includes('media player') || n.includes('vlc')) return '🎵'
  if (n.includes('discord') || n.includes('slack') || n.includes('teams') || n.includes('zoom') || n.includes('whatsapp') || n.includes('telegram')) return '💬'
  if (n.includes('word') || n.includes('excel') || n.includes('powerpoint') || n.includes('outlook') || n.includes('office') || n.includes('notion')) return '📄'
  if (n.includes('photoshop') || n.includes('illustrator') || n.includes('figma') || n.includes('paint') || n.includes('gimp') || n.includes('canva')) return '🎨'
  if (n.includes('steam') || n.includes('game') || n.includes('epic') || n.includes('minecraft') || n.includes('valorant')) return '🎮'
  if (n.includes('file') || n.includes('explorer') || n.includes('finder')) return '📁'
  if (n.includes('calculator') || n.includes('calc')) return '🧮'
  if (n.includes('camera') || n.includes('photo') || n.includes('gallery') || n.includes('lightroom')) return '📷'
  if (n.includes('video') || n.includes('youtube') || n.includes('netflix') || n.includes('premiere') || n.includes('davinci')) return '🎬'
  if (n.includes('note') || n.includes('memo') || n.includes('keep') || n.includes('obsidian')) return '📝'
  if (n.includes('mail') || n.includes('gmail') || n.includes('thunderbird')) return '📧'
  if (n.includes('python') || n.includes('node') || n.includes('git') || n.includes('docker') || n.includes('anaconda')) return '⚙️'
  if (n.includes('antivirus') || n.includes('defender') || n.includes('security') || n.includes('firewall')) return '🛡️'
  if (n.includes('bluetooth') || n.includes('wifi') || n.includes('network') || n.includes('vpn')) return '📡'
  if (n.includes('clock') || n.includes('calendar') || n.includes('alarm') || n.includes('timer')) return '⏰'
  if (n.includes('map') || n.includes('gps') || n.includes('location')) return '🗺️'
  if (n.includes('store') || n.includes('shop') || n.includes('market')) return '🛒'
  if (n.includes('control panel') || n.includes('settings') || n.includes('system')) return '⚙️'
  if (n.includes('recycle') || n.includes('cleanup') || n.includes('cleaner')) return '🗑️'
  if (n.includes('phone') || n.includes('dialer')) return '📞'
  if (n.includes('translate') || n.includes('language')) return '🌍'
  if (n.includes('pdf') || n.includes('acrobat') || n.includes('reader')) return '📑'
  if (n.includes('zip') || n.includes('winrar') || n.includes('7zip') || n.includes('archive')) return '🗜️'
  if (n.includes('database') || n.includes('sql') || n.includes('mongodb')) return '🗄️'
  if (n.includes('help') || n.includes('support') || n.includes('manual')) return '❓'
  if (n.includes('update') || n.includes('install') || n.includes('setup') || n.includes('uninstall')) return '🔧'
  return '🖥️'
}

export function AgentAppGrid({ apps, onLaunch, launchingPath, launchStatus, filterQuery, onFilterChange }: AgentAppGridProps) {
  const filtered = apps.filter(a => a.name.toLowerCase().includes(filterQuery.toLowerCase()))
  return (
    <div className="glass-morphism p-5 rounded-xl">
      <div className="flex items-center justify-between mb-3">
        <h4 className="text-sm font-semibold text-purple-300">Your Device Apps ({apps.length})</h4>
        <input
          type="text"
          value={filterQuery}
          onChange={e => onFilterChange(e.target.value)}
          placeholder="Filter apps�"
          className="px-3 py-1.5 glass-input rounded-lg text-sm w-40"
        />
      </div>
      {filtered.length === 0 ? (
        <p className="text-slate-500 text-sm py-4 text-center">No apps match &quot;{filterQuery}&quot;</p>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3 max-h-72 overflow-y-auto pr-1">
          {filtered.map(app => {
            const status = launchStatus[app.path]
            return (
              <button
                key={app.path}
                onClick={() => onLaunch(app)}
                disabled={launchingPath === app.path}
                className={`relative flex flex-col items-center gap-2 p-3 rounded-xl border transition-all text-center ${
                  status === 'success' ? 'bg-green-900/20 border-green-600/30' :
                  status === 'error'   ? 'bg-red-900/20 border-red-600/30' :
                  'bg-white/5 hover:bg-white/8 border-transparent hover:border-aurora-cyan/20'
                }`}
              >
                <div className="w-10 h-10 bg-aurora-cyan/10 rounded-xl flex items-center justify-center text-xl">
                  {launchingPath === app.path ? (
                    <svg className="w-5 h-5 animate-spin text-purple-400" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
                    </svg>
                  ) : (
                    <span>{getAppEmoji(app.name)}</span>
                  )}
                </div>
                <span className="text-xs text-white leading-tight truncate w-full">{app.name}</span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}