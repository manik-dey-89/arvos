'use client'

/**
 * SpotifyPlayer.tsx
 *
 * Full Spotify integration inside ARVOS Media & Music:
 *  - OAuth PKCE login via backend proxy
 *  - Track / artist / album / playlist search
 *  - Browse: user playlists, recently played, top tracks
 *  - Now-Playing bar with progress, volume, shuffle, prev/next
 *  - Web Playback SDK for Premium (plays inside ARVOS)
 *  - Open-in-Spotify fallback for Free users
 */

import {
  useState,
  useEffect,
  useRef,
  useCallback,
  useMemo,
} from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  MusicalNoteIcon,
  MagnifyingGlassIcon,
  PlayIcon,
  PauseIcon,
  BackwardIcon,
  ForwardIcon,
  ArrowPathIcon,
  ArrowTopRightOnSquareIcon,
  SpeakerWaveIcon,
  SpeakerXMarkIcon,
  ListBulletIcon,
  ClockIcon,
  ChartBarIcon,
  ArrowRightOnRectangleIcon,
  ArrowLeftOnRectangleIcon,
  ExclamationCircleIcon,
  CheckCircleIcon,
  QueueListIcon,
} from '@heroicons/react/24/outline'
import { SparklesIcon } from '@heroicons/react/24/solid'

// ─── Types ────────────────────────────────────────────────────
interface SpotifyTrack {
  id: string
  name: string
  artist: string
  album: string
  duration_ms: number
  image: string
  preview_url: string
  uri: string
  external_url: string
  explicit: boolean
  popularity: number
}

interface SpotifyPlaylist {
  id: string
  name: string
  owner: string
  image: string
  tracks_total: number
  uri: string
  external_url: string
}

interface SpotifyUser {
  id: string
  display_name: string
  email: string
  images: { url: string }[]
  product: string  // 'premium' | 'free' | 'open'
}

interface PlayerState {
  is_playing: boolean
  progress_ms: number
  volume_percent: number
  shuffle_state: boolean
  repeat_state: string
  track: SpotifyTrack | null
  device: { id: string; name: string; type: string; volume_percent: number } | null
}

type NavTab = 'search' | 'playlists' | 'recent' | 'top'

import { API_URL as API, authHeaders } from '@/lib/api'
const LS_SESSION = 'arvos_spotify_session'
const LS_USER    = 'arvos_spotify_user'

// ─── Utility helpers ─────────────────────────────────────────
const fmtMs = (ms: number) => {
  const s = Math.floor(ms / 1000)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

// ─── Main Component ───────────────────────────────────────────
export function SpotifyPlayer({ addNotification }: { addNotification: (m: string) => void }) {
  // ── Auth state ───────────────────────────────────────────────
  const [sessionId, setSessionId]   = useState<string>('')
  const [user, setUser]             = useState<SpotifyUser | null>(null)
  const [connecting, setConnecting] = useState(false)
  const [authError, setAuthError]   = useState('')

  // ── Navigation ────────────────────────────────────────────────
  const [tab, setTab]               = useState<NavTab>('search')

  // ── Search ────────────────────────────────────────────────────
  const [query, setQuery]           = useState('')
  const [searchType, setSearchType] = useState<'track' | 'artist' | 'album' | 'playlist'>('track')
  const [tracks, setTracks]         = useState<SpotifyTrack[]>([])
  const [playlists, setPlaylists]   = useState<SpotifyPlaylist[]>([])
  const [albums, setAlbums]         = useState<any[]>([])
  const [artists, setArtists]       = useState<any[]>([])
  const [searching, setSearching]   = useState(false)
  const [searchErr, setSearchErr]   = useState('')
  const [hasSearched, setHasSearched] = useState(false)

  // ── Browse tabs ───────────────────────────────────────────────
  const [userPlaylists, setUserPlaylists]     = useState<SpotifyPlaylist[]>([])
  const [recentTracks, setRecentTracks]       = useState<SpotifyTrack[]>([])
  const [topTracks, setTopTracks]             = useState<SpotifyTrack[]>([])
  const [browseLoading, setBrowseLoading]     = useState(false)
  const [openPlaylist, setOpenPlaylist]       = useState<SpotifyPlaylist | null>(null)
  const [playlistTracks, setPlaylistTracks]   = useState<SpotifyTrack[]>([])
  const [loadingPl, setLoadingPl]             = useState(false)

  // ── Player ────────────────────────────────────────────────────
  const [player, setPlayer]         = useState<PlayerState | null>(null)
  const [sdkReady, setSdkReady]     = useState(false)
  const [sdkDeviceId, setSdkDeviceId] = useState('')
  const [polling, setPolling]       = useState(false)
  const pollRef                     = useRef<ReturnType<typeof setInterval> | null>(null)
  const sdkRef                      = useRef<any>(null)

  // ── Restore session from localStorage ────────────────────────
  useEffect(() => {
    const sid = localStorage.getItem(LS_SESSION)
    const usr = localStorage.getItem(LS_USER)
    if (sid) {
      // Validate the session is still alive on the backend
      fetch(`${API}/api/spotify/validate-session?session_id=${sid}`)
        .then(r => r.json())
        .then(d => {
          if (d.valid) {
            setSessionId(sid)
            if (usr) { try { setUser(JSON.parse(usr)) } catch {} }
          } else {
            // Session expired (backend restarted), clear stale data
            localStorage.removeItem(LS_SESSION)
            localStorage.removeItem(LS_USER)
          }
        })
        .catch(() => {
          // Backend unreachable — keep session optimistically
          setSessionId(sid)
          if (usr) { try { setUser(JSON.parse(usr)) } catch {} }
        })
    }
  }, [])

  // ── OAuth popup listener ──────────────────────────────────────
  useEffect(() => {
    const handler = (evt: MessageEvent) => {
      if (evt.data?.type === 'spotify_auth_success') {
        const { session_id } = evt.data
        localStorage.setItem(LS_SESSION, session_id)
        setSessionId(session_id)
        setConnecting(false)
        setAuthError('')
        addNotification('✅ Spotify connected!')
        fetchMe(session_id)
      } else if (evt.data?.type === 'spotify_error') {
        setConnecting(false)
        setAuthError(evt.data.error || 'Spotify login failed')
        addNotification(`❌ Spotify login: ${evt.data.error}`)
      }
    }
    window.addEventListener('message', handler)
    return () => window.removeEventListener('message', handler)
  }, [])

  // ── Fetch current user profile ────────────────────────────────
  const fetchMe = useCallback(async (sid: string) => {
    try {
      const r = await fetch(`${API}/api/spotify/me?session_id=${sid}`)
      if (!r.ok) return
      const u: SpotifyUser = await r.json()
      setUser(u)
      localStorage.setItem(LS_USER, JSON.stringify(u))
    } catch {}
  }, [])

  // ── Load user data for browse tabs ────────────────────────────
  const loadBrowseTab = useCallback(async (t: NavTab) => {
    if (!sessionId) return
    setBrowseLoading(true)
    try {
      if (t === 'playlists') {
        const r = await fetch(`${API}/api/spotify/playlists?session_id=${sessionId}&limit=50`)
        const d = await r.json()
        setUserPlaylists(d.playlists || [])
      } else if (t === 'recent') {
        const r = await fetch(`${API}/api/spotify/recently-played?session_id=${sessionId}&limit=20`)
        const d = await r.json()
        setRecentTracks(d.tracks || [])
      } else if (t === 'top') {
        const r = await fetch(`${API}/api/spotify/top-tracks?session_id=${sessionId}&limit=20`)
        const d = await r.json()
        setTopTracks(d.tracks || [])
      }
    } catch {}
    setBrowseLoading(false)
  }, [sessionId])

  useEffect(() => {
    if (sessionId && tab !== 'search') {
      loadBrowseTab(tab)
    }
  }, [tab, sessionId, loadBrowseTab])

  // ── Polling for player state ──────────────────────────────────
  const fetchPlayer = useCallback(async () => {
    if (!sessionId) return
    try {
      const r = await fetch(`${API}/api/spotify/player?session_id=${sessionId}`)
      const d = await r.json()
      if (!d.error) setPlayer(d)
    } catch {}
  }, [sessionId])

  useEffect(() => {
    if (sessionId) {
      fetchPlayer()
      // Poll every 5 seconds when active
      pollRef.current = setInterval(fetchPlayer, 5000)
      setPolling(true)
    }
    return () => { if (pollRef.current) clearInterval(pollRef.current) }
  }, [sessionId, fetchPlayer])

  // ── Spotify Web Playback SDK ──────────────────────────────────
  useEffect(() => {
    if (!sessionId || !user || user.product !== 'premium') return

    // Load SDK script
    if (!(window as any).Spotify) {
      const script = document.createElement('script')
      script.src = 'https://sdk.scdn.co/spotify-player.js'
      script.async = true
      document.head.appendChild(script)
    }

    ;(window as any).onSpotifyWebPlaybackSDKReady = () => {
      const sdk = new (window as any).Spotify.Player({
        name: 'ARVOS Player',
        getOAuthToken: async (cb: (t: string) => void) => {
          const r = await fetch(`${API}/api/spotify/token?session_id=${sessionId}`)
          const d = await r.json()
          cb(d.access_token || '')
        },
        volume: 0.7,
      })

      sdk.addListener('ready', ({ device_id }: any) => {
        setSdkDeviceId(device_id)
        setSdkReady(true)
        addNotification('🎵 ARVOS Player ready (Premium)')
      })
      sdk.addListener('not_ready', () => setSdkReady(false))
      sdk.addListener('player_state_changed', (state: any) => {
        if (!state) return
        const t = state.track_window?.current_track
        if (!t) return
        const album = t.album || {}
        setPlayer(prev => ({
          ...(prev || { shuffle_state: false, repeat_state: 'off', device: null }),
          is_playing: !state.paused,
          progress_ms: state.position,
          volume_percent: Math.round((prev?.volume_percent || 70)),
          track: {
            id: t.id || '',
            name: t.name,
            artist: t.artists?.map((a: any) => a.name).join(', ') || '',
            album: album.name || '',
            duration_ms: state.duration,
            image: (album.images || [])[0]?.url || '',
            preview_url: '',
            uri: t.uri || '',
            external_url: '',
            explicit: false,
            popularity: 0,
          },
        }))
      })

      sdk.connect()
      sdkRef.current = sdk
    }

    return () => {
      sdkRef.current?.disconnect()
      sdkRef.current = null
    }
  }, [sessionId, user])

  // ── OAuth Login ───────────────────────────────────────────────
  const login = async () => {
    setConnecting(true)
    setAuthError('')
    try {
      const r = await fetch(`${API}/api/spotify/auth-url`)
      const d = await r.json()
      if (d.error) { setAuthError(d.error); setConnecting(false); return }
      window.open(d.url, '_blank', 'width=500,height=700,scrollbars=yes')
    } catch (e: any) {
      setAuthError(e.message)
      setConnecting(false)
    }
  }

  const logout = () => {
    sdkRef.current?.disconnect()
    localStorage.removeItem(LS_SESSION)
    localStorage.removeItem(LS_USER)
    setSessionId('')
    setUser(null)
    setPlayer(null)
    setSdkReady(false)
    setSdkDeviceId('')
    addNotification('Spotify disconnected')
  }

  // ── Search ────────────────────────────────────────────────────
  const doSearch = async () => {
    if (!query.trim()) return
    setSearching(true)
    setSearchErr('')
    setHasSearched(true)
    setTracks([]); setArtists([]); setAlbums([]); setPlaylists([])
    try {
      const url = `${API}/api/spotify/search?q=${encodeURIComponent(query)}&type=${searchType}&limit=20${sessionId ? `&session_id=${sessionId}` : ''}`
      const r = await fetch(url)
      const d = await r.json()
      if (!r.ok) {
        if (r.status === 403 && d.spotify_dev_mode) {
          setSearchErr(
            'Your Spotify app is in Development Mode. To enable search:\n' +
            '1. Go to Spotify Developer Dashboard → your app → Settings → User Management\n' +
            '2. Add your Spotify account email as a test user, OR\n' +
            '3. Apply for Extended Quota Mode in the dashboard.\n' +
            'Once added, log in with Spotify above and search will work.'
          )
        } else {
          setSearchErr(d.error || 'Search failed')
        }
        return
      }
      setTracks(d.tracks || [])
      setArtists(d.artists || [])
      setAlbums(d.albums || [])
      setPlaylists(d.playlists || [])
      if (!d.tracks?.length && !d.artists?.length && !d.albums?.length && !d.playlists?.length) {
        setSearchErr('No results found for that query.')
      }
    } catch (e: any) {
      setSearchErr(e.message)
    } finally {
      setSearching(false)
    }
  }

  // ── Play a track ──────────────────────────────────────────────
  const playTrack = useCallback(async (track: SpotifyTrack) => {
    if (!sessionId) {
      window.open(track.external_url, '_blank')
      addNotification(`Opening ${track.name} in Spotify app`)
      return
    }

    // Premium + SDK ready → play in ARVOS
    if (user?.product === 'premium' && sdkDeviceId) {
      await fetch(`${API}/api/spotify/player/play`, {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ uris: [track.uri], session_id: sessionId, device_id: sdkDeviceId }),
      })
      addNotification(`▶ Playing: ${track.name} — ${track.artist}`)
      setTimeout(fetchPlayer, 500)
      return
    }

    // Free user or no SDK — try to play on active device
    if (user?.product === 'premium') {
      await fetch(`${API}/api/spotify/player/play`, {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ uris: [track.uri], session_id: sessionId }),
      })
      addNotification(`▶ Playing on active Spotify device`)
      setTimeout(fetchPlayer, 500)
      return
    }

    // Free user → open in Spotify app/web
    window.open(track.external_url, '_blank')
    addNotification(`Opening ${track.name} in Spotify`)
  }, [sessionId, user, sdkDeviceId, fetchPlayer, addNotification])

  const togglePlay = async () => {
    if (!sessionId) return
    if (player?.is_playing) {
      await fetch(`${API}/api/spotify/player/pause`, {
        method: 'PUT', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ session_id: sessionId }),
      })
    } else {
      await fetch(`${API}/api/spotify/player/play`, {
        method: 'PUT', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ session_id: sessionId }),
      })
    }
    setTimeout(fetchPlayer, 300)
  }

  const skipNext = async () => {
    if (!sessionId) return
    await fetch(`${API}/api/spotify/player/next`, {
      method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ session_id: sessionId }),
    })
    setTimeout(fetchPlayer, 500)
  }

  const skipPrev = async () => {
    if (!sessionId) return
    await fetch(`${API}/api/spotify/player/prev`, {
      method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ session_id: sessionId }),
    })
    setTimeout(fetchPlayer, 500)
  }

  const setVolume = async (v: number) => {
    if (!sessionId) return
    await fetch(`${API}/api/spotify/player/volume`, {
      method: 'PUT', headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ session_id: sessionId, volume_percent: v }),
    })
    setPlayer(p => p ? { ...p, volume_percent: v } : p)
  }

  const toggleShuffle = async () => {
    if (!sessionId || !player) return
    await fetch(`${API}/api/spotify/player/shuffle`, {
      method: 'PUT', headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ session_id: sessionId, state: !player.shuffle_state }),
    })
    setPlayer(p => p ? { ...p, shuffle_state: !p.shuffle_state } : p)
  }

  const openPlaylistDetail = async (pl: SpotifyPlaylist) => {
    setOpenPlaylist(pl)
    setLoadingPl(true)
    try {
      const r = await fetch(`${API}/api/spotify/playlist/${pl.id}?session_id=${sessionId}&limit=50`)
      const d = await r.json()
      setPlaylistTracks(d.tracks || [])
    } catch {}
    setLoadingPl(false)
  }

  // ── Track card ────────────────────────────────────────────────
  const TrackCard = useCallback(({ track, idx }: { track: SpotifyTrack; idx: number }) => {
    const isPlaying = player?.track?.id === track.id && player?.is_playing
    return (
      <motion.div key={track.id} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
        transition={{ delay: idx * 0.03 }}
        className={`flex items-center gap-3 p-2.5 rounded-xl cursor-pointer transition-all group ${
          isPlaying ? 'bg-green-900/30 ring-1 ring-green-500/40' : 'bg-slate-800/50 hover:bg-slate-700/50'
        }`}
        onClick={() => playTrack(track)}
      >
        <div className="relative flex-shrink-0 w-10 h-10">
          {track.image ? (
            <img src={track.image} alt={track.album} className="w-10 h-10 rounded-lg object-cover" />
          ) : (
            <div className="w-10 h-10 rounded-lg bg-slate-700 flex items-center justify-center">
              <MusicalNoteIcon className="w-5 h-5 text-slate-500" />
            </div>
          )}
          {isPlaying && (
            <div className="absolute inset-0 flex items-center justify-center bg-black/50 rounded-lg">
              <div className="flex gap-0.5 items-end h-4">
                {[0,1,2].map(i => (
                  <motion.div key={i} className="w-1 bg-green-400 rounded-full"
                    animate={{ height: ['6px','12px','6px'] }}
                    transition={{ repeat: Infinity, duration: 0.6, delay: i * 0.15 }} />
                ))}
              </div>
            </div>
          )}
        </div>
        <div className="flex-1 min-w-0">
          <p className={`text-sm font-medium truncate ${isPlaying ? 'text-green-300' : 'text-white'}`}>{track.name}</p>
          <p className="text-xs text-slate-400 truncate">{track.artist} · {track.album}</p>
        </div>
        <div className="flex items-center gap-1.5 flex-shrink-0">
          <span className="text-xs text-slate-500">{fmtMs(track.duration_ms)}</span>
          <a href={track.external_url} target="_blank" rel="noopener noreferrer"
            onClick={e => e.stopPropagation()}
            className="p-1 rounded text-slate-500 hover:text-green-400 opacity-0 group-hover:opacity-100 transition-all"
            title="Open in Spotify">
            <ArrowTopRightOnSquareIcon className="w-3.5 h-3.5" />
          </a>
        </div>
      </motion.div>
    )
  }, [player, playTrack])

  // ── If not logged in ──────────────────────────────────────────
  if (!sessionId) {
    return (
      <div className="h-full flex flex-col items-center justify-center gap-6 p-8">
        <div className="w-20 h-20 rounded-full bg-green-500/20 flex items-center justify-center">
          <svg viewBox="0 0 24 24" className="w-12 h-12 fill-green-400">
            <path d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/>
          </svg>
        </div>
        <div className="text-center">
          <h3 className="text-xl font-bold text-white mb-2">Connect to Spotify</h3>
          <p className="text-sm text-slate-400 max-w-sm">
            Log in with your Spotify account to search music, view playlists, and control playback.
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Premium users get in-app playback · Free users open tracks in Spotify
          </p>
        </div>
        {authError && (
          <div className="flex items-center gap-2 text-red-400 text-sm">
            <ExclamationCircleIcon className="w-4 h-4" /> {authError}
          </div>
        )}
        <button onClick={login} disabled={connecting}
          className="flex items-center gap-3 px-6 py-3 bg-green-500 hover:bg-green-400 disabled:opacity-60 rounded-full text-black font-bold text-sm transition-all shadow-lg shadow-green-500/30">
          {connecting ? <ArrowPathIcon className="w-5 h-5 animate-spin" /> : (
            <svg viewBox="0 0 24 24" className="w-5 h-5 fill-black">
              <path d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/>
            </svg>
          )}
          {connecting ? 'Opening Spotify…' : 'Log in with Spotify'}
        </button>
        {!connecting && (
          <p className="text-xs text-slate-600 max-w-xs text-center">
            A Spotify authorization window will open. After approving, return here.
            <br/><br/>
            <span className="text-slate-700">
              Note: If your Spotify app is in Development Mode, only users added in the{' '}
              <a href="https://developer.spotify.com/dashboard" target="_blank" rel="noopener noreferrer"
                className="text-green-700 underline">Spotify Developer Dashboard</a>{' '}
              can use this feature.
            </span>
          </p>
        )}
      </div>
    )
  }

  // ── Logged in ─────────────────────────────────────────────────
  return (
    <div className="h-full flex flex-col gap-3 overflow-hidden">
      {/* ── Now Playing Bar ───────────────────────────────────── */}
      <AnimatePresence>
        {player?.track && (
          <motion.div initial={{ opacity:0, height:0 }} animate={{ opacity:1, height:'auto' }}
            exit={{ opacity:0, height:0 }}
            className="glass-morphism rounded-xl overflow-hidden flex-shrink-0"
          >
            <div className="p-3 flex items-center gap-3">
              {/* Album art */}
              {player.track.image ? (
                <img src={player.track.image} alt="" className="w-12 h-12 rounded-lg object-cover flex-shrink-0" />
              ) : (
                <div className="w-12 h-12 rounded-lg bg-green-900/30 flex items-center justify-center flex-shrink-0">
                  <MusicalNoteIcon className="w-6 h-6 text-green-400" />
                </div>
              )}
              {/* Track info */}
              <div className="flex-1 min-w-0">
                <p className="text-sm font-semibold text-white truncate">{player.track.name}</p>
                <p className="text-xs text-slate-400 truncate">{player.track.artist}</p>
                {/* Progress bar */}
                <div className="mt-1.5 w-full bg-slate-700/50 rounded-full h-1">
                  <div className="h-1 rounded-full bg-green-400 transition-all duration-500"
                    style={{ width: `${player.track.duration_ms > 0 ? (player.progress_ms / player.track.duration_ms) * 100 : 0}%` }} />
                </div>
                <div className="flex justify-between text-[10px] text-slate-600 mt-0.5">
                  <span>{fmtMs(player.progress_ms)}</span>
                  <span>{fmtMs(player.track.duration_ms)}</span>
                </div>
              </div>
              {/* Controls */}
              <div className="flex items-center gap-1 flex-shrink-0">
                <button onClick={toggleShuffle}
                  className={`p-1.5 rounded-lg transition-colors ${player.shuffle_state ? 'text-green-400 bg-green-500/20' : 'text-slate-400 hover:text-white hover:bg-slate-700/50'}`}
                  title="Shuffle">
                  <SparklesIcon className="w-3.5 h-3.5" />
                </button>
                <button onClick={skipPrev} className="p-1.5 text-slate-400 hover:text-white rounded-lg hover:bg-slate-700/50 transition-colors">
                  <BackwardIcon className="w-4 h-4" />
                </button>
                <button onClick={togglePlay}
                  className="p-2 bg-green-500 hover:bg-green-400 rounded-full text-black transition-all">
                  {player.is_playing ? <PauseIcon className="w-4 h-4" /> : <PlayIcon className="w-4 h-4" />}
                </button>
                <button onClick={skipNext} className="p-1.5 text-slate-400 hover:text-white rounded-lg hover:bg-slate-700/50 transition-colors">
                  <ForwardIcon className="w-4 h-4" />
                </button>
                {/* Volume */}
                <div className="flex items-center gap-1 ml-1">
                  <button onClick={() => setVolume(player.volume_percent > 0 ? 0 : 70)}
                    className="p-1.5 text-slate-400 hover:text-white rounded-lg hover:bg-slate-700/50 transition-colors">
                    {player.volume_percent === 0 ? <SpeakerXMarkIcon className="w-3.5 h-3.5" /> : <SpeakerWaveIcon className="w-3.5 h-3.5" />}
                  </button>
                  <input type="range" min={0} max={100} value={player.volume_percent}
                    onChange={e => setVolume(Number(e.target.value))}
                    className="w-16 accent-green-400 h-1" />
                </div>
                {/* Open in Spotify */}
                <a href={player.track.external_url} target="_blank" rel="noopener noreferrer"
                  className="p-1.5 text-slate-500 hover:text-green-400 rounded-lg hover:bg-slate-700/50 transition-colors" title="Open in Spotify">
                  <ArrowTopRightOnSquareIcon className="w-3.5 h-3.5" />
                </a>
              </div>
            </div>
            {/* SDK / device info */}
            <div className="px-3 pb-2 flex items-center gap-2">
              {sdkReady ? (
                <span className="text-[10px] text-green-400 flex items-center gap-1">
                  <CheckCircleIcon className="w-3 h-3" /> Playing in ARVOS
                </span>
              ) : (
                <span className="text-[10px] text-slate-500 flex items-center gap-1">
                  {player.device ? `🔊 ${player.device.name}` : 'No active device'}
                </span>
              )}
              {user?.product !== 'premium' && (
                <span className="text-[10px] text-amber-400 ml-auto">Free account — opens in Spotify</span>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* ── User + Nav header ─────────────────────────────────── */}
      <div className="flex items-center gap-2 flex-shrink-0">
        {/* User avatar */}
        {user && (
          <div className="flex items-center gap-2 glass-morphism px-3 py-1.5 rounded-xl">
            {user.images?.[0]?.url ? (
              <img src={user.images[0].url} alt={user.display_name}
                className="w-6 h-6 rounded-full" />
            ) : (
              <div className="w-6 h-6 rounded-full bg-green-500/30 flex items-center justify-center text-green-400 text-xs font-bold">
                {user.display_name?.[0]?.toUpperCase() || 'S'}
              </div>
            )}
            <span className="text-xs text-slate-300 font-medium max-w-[90px] truncate">{user.display_name}</span>
            {user.product === 'premium' && (
              <span className="text-[9px] bg-green-500/20 text-green-400 px-1.5 py-0.5 rounded-full">Premium</span>
            )}
          </div>
        )}
        {/* Nav tabs */}
        <div className="flex gap-1 flex-1 glass-morphism p-1 rounded-xl">
          {([
            { id: 'search',    icon: MagnifyingGlassIcon, label: 'Search' },
            { id: 'playlists', icon: ListBulletIcon,     label: 'Playlists' },
            { id: 'recent',    icon: ClockIcon,          label: 'Recent' },
            { id: 'top',       icon: ChartBarIcon,       label: 'Top' },
          ] as { id: NavTab; icon: any; label: string }[]).map(t => {
            const Icon = t.icon
            return (
              <button key={t.id} onClick={() => { setTab(t.id); if (t.id !== 'search') setOpenPlaylist(null) }}
                className={`flex-1 flex items-center justify-center gap-1 py-1.5 rounded-lg text-xs font-medium transition-all ${
                  tab === t.id ? 'bg-green-500/20 text-green-400 border border-green-500/30' : 'text-slate-400 hover:text-white hover:bg-slate-700/50'
                }`}>
                <Icon className="w-3.5 h-3.5" />{t.label}
              </button>
            )
          })}
        </div>
        {/* Logout */}
        <button onClick={logout}
          className="p-2 glass-morphism rounded-xl text-slate-400 hover:text-red-400 transition-colors" title="Disconnect Spotify">
          <ArrowRightOnRectangleIcon className="w-4 h-4" />
        </button>
      </div>

      {/* ── Search tab ────────────────────────────────────────── */}
      {tab === 'search' && (
        <div className="flex flex-col gap-3 flex-1 min-h-0 overflow-hidden">
          {/* Search bar */}
          <div className="flex gap-2 flex-shrink-0">
            <div className="flex-1 relative">
              <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
              <input value={query} onChange={e => setQuery(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && doSearch()}
                placeholder="Search Spotify…"
                className="w-full pl-9 pr-3 py-2.5 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-green-500 placeholder-slate-500"
              />
            </div>
            <select value={searchType} onChange={e => setSearchType(e.target.value as any)}
              className="px-3 py-2 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-green-500">
              <option value="track">Tracks</option>
              <option value="artist">Artists</option>
              <option value="album">Albums</option>
              <option value="playlist">Playlists</option>
            </select>
            <button onClick={doSearch} disabled={searching}
              className="px-4 py-2.5 bg-green-500 hover:bg-green-400 disabled:opacity-50 rounded-xl text-black text-sm font-semibold transition-all flex items-center gap-1.5">
              {searching ? <ArrowPathIcon className="w-4 h-4 animate-spin" /> : <MagnifyingGlassIcon className="w-4 h-4" />}
            </button>
          </div>

          {/* Search results */}
          <div className="flex-1 overflow-y-auto space-y-1.5 min-h-0 pr-1">
            {searching && (
              <div className="flex flex-col items-center justify-center py-10">
                <ArrowPathIcon className="w-6 h-6 text-green-400 animate-spin mb-2" />
                <p className="text-sm text-slate-500">Searching Spotify…</p>
              </div>
            )}
            {searchErr && (
              <div className="p-4 bg-amber-900/20 border border-amber-500/30 rounded-xl">
                <p className="text-sm text-amber-400 font-medium mb-1">⚠️ Spotify Search Unavailable</p>
                <pre className="text-xs text-amber-300/80 whitespace-pre-wrap leading-relaxed">{searchErr}</pre>
              </div>
            )}
            {!searching && !searchErr && !hasSearched && (
              <div className="flex flex-col items-center justify-center py-10 text-slate-500">
                <MusicalNoteIcon className="w-10 h-10 mb-2 opacity-30" />
                <p className="text-sm">Search Spotify's entire catalog</p>
              </div>
            )}
            {/* Tracks */}
            {tracks.map((t, i) => <TrackCard key={t.id} track={t} idx={i} />)}
            {/* Artists */}
            {artists.map((a, i) => (
              <motion.div key={a.id} initial={{ opacity:0, y:6 }} animate={{ opacity:1, y:0 }}
                transition={{ delay: i * 0.03 }}
                className="flex items-center gap-3 p-2.5 bg-slate-800/50 hover:bg-slate-700/50 rounded-xl cursor-pointer"
                onClick={() => window.open(`https://open.spotify.com/artist/${a.id}`, '_blank')}>
                {a.image ? <img src={a.image} alt={a.name} className="w-10 h-10 rounded-full object-cover flex-shrink-0" />
                  : <div className="w-10 h-10 rounded-full bg-slate-700 flex items-center justify-center flex-shrink-0"><MusicalNoteIcon className="w-5 h-5 text-slate-500" /></div>}
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-white truncate">{a.name}</p>
                  <p className="text-xs text-slate-400">{a.genres?.slice(0,2).join(', ') || 'Artist'}</p>
                </div>
                <ArrowTopRightOnSquareIcon className="w-4 h-4 text-slate-500 flex-shrink-0" />
              </motion.div>
            ))}
            {/* Albums */}
            {albums.map((a, i) => (
              <motion.div key={a.id} initial={{ opacity:0, y:6 }} animate={{ opacity:1, y:0 }}
                transition={{ delay: i * 0.03 }}
                className="flex items-center gap-3 p-2.5 bg-slate-800/50 hover:bg-slate-700/50 rounded-xl cursor-pointer"
                onClick={() => window.open(`https://open.spotify.com/album/${a.id}`, '_blank')}>
                {a.image ? <img src={a.image} alt={a.name} className="w-10 h-10 rounded-lg object-cover flex-shrink-0" />
                  : <div className="w-10 h-10 rounded-lg bg-slate-700 flex items-center justify-center flex-shrink-0"><MusicalNoteIcon className="w-5 h-5 text-slate-500" /></div>}
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-white truncate">{a.name}</p>
                  <p className="text-xs text-slate-400 truncate">{a.artist} · {a.release_date?.split('-')[0]}</p>
                </div>
                <span className="text-xs text-slate-500">{a.total_tracks} tracks</span>
              </motion.div>
            ))}
            {/* Playlists from search */}
            {playlists.map((pl, i) => (
              <motion.div key={pl.id} initial={{ opacity:0, y:6 }} animate={{ opacity:1, y:0 }}
                transition={{ delay: i * 0.03 }}
                className="flex items-center gap-3 p-2.5 bg-slate-800/50 hover:bg-slate-700/50 rounded-xl cursor-pointer"
                onClick={() => { setTab('playlists'); openPlaylistDetail(pl) }}>
                {pl.image ? <img src={pl.image} alt={pl.name} className="w-10 h-10 rounded-lg object-cover flex-shrink-0" />
                  : <div className="w-10 h-10 rounded-lg bg-slate-700 flex items-center justify-center flex-shrink-0"><QueueListIcon className="w-5 h-5 text-slate-500" /></div>}
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-white truncate">{pl.name}</p>
                  <p className="text-xs text-slate-400 truncate">by {pl.owner} · {pl.tracks_total} tracks</p>
                </div>
                <ListBulletIcon className="w-4 h-4 text-slate-500 flex-shrink-0" />
              </motion.div>
            ))}
          </div>
        </div>
      )}

      {/* ── Playlists tab ─────────────────────────────────────── */}
      {tab === 'playlists' && (
        <div className="flex-1 overflow-y-auto min-h-0">
          {/* Back button */}
          {openPlaylist && (
            <button onClick={() => { setOpenPlaylist(null); setPlaylistTracks([]) }}
              className="flex items-center gap-1.5 text-sm text-slate-400 hover:text-white mb-3 transition-colors">
              ← Back to playlists
            </button>
          )}
          {!openPlaylist && (
            <div className="space-y-1.5">
              {browseLoading && <div className="flex justify-center py-6"><ArrowPathIcon className="w-6 h-6 text-green-400 animate-spin" /></div>}
              {userPlaylists.map((pl, i) => (
                <motion.div key={pl.id} initial={{ opacity:0, y:6 }} animate={{ opacity:1, y:0 }}
                  transition={{ delay: i * 0.03 }}
                  className="flex items-center gap-3 p-2.5 bg-slate-800/50 hover:bg-slate-700/50 rounded-xl cursor-pointer"
                  onClick={() => openPlaylistDetail(pl)}>
                  {pl.image ? <img src={pl.image} alt={pl.name} className="w-12 h-12 rounded-lg object-cover flex-shrink-0" />
                    : <div className="w-12 h-12 rounded-lg bg-slate-700 flex items-center justify-center flex-shrink-0"><QueueListIcon className="w-6 h-6 text-slate-500" /></div>}
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-semibold text-white truncate">{pl.name}</p>
                    <p className="text-xs text-slate-400">{pl.tracks_total} tracks · by {pl.owner}</p>
                  </div>
                  <a href={pl.external_url} target="_blank" rel="noopener noreferrer"
                    onClick={e => e.stopPropagation()}
                    className="p-1 text-slate-500 hover:text-green-400 transition-colors"><ArrowTopRightOnSquareIcon className="w-4 h-4" /></a>
                </motion.div>
              ))}
              {!browseLoading && userPlaylists.length === 0 && (
                <p className="text-center text-slate-500 text-sm py-8">No playlists found</p>
              )}
            </div>
          )}
          {/* Playlist detail */}
          {openPlaylist && (
            <div>
              <div className="flex items-center gap-3 mb-3">
                {openPlaylist.image && <img src={openPlaylist.image} alt="" className="w-16 h-16 rounded-xl object-cover" />}
                <div>
                  <p className="font-bold text-white">{openPlaylist.name}</p>
                  <p className="text-xs text-slate-400">{openPlaylist.tracks_total} tracks · {openPlaylist.owner}</p>
                </div>
              </div>
              {loadingPl && <div className="flex justify-center py-4"><ArrowPathIcon className="w-6 h-6 text-green-400 animate-spin" /></div>}
              <div className="space-y-1.5">
                {playlistTracks.map((t, i) => <TrackCard key={t.id + i} track={t} idx={i} />)}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── Recent + Top tabs ─────────────────────────────────── */}
      {(tab === 'recent' || tab === 'top') && (
        <div className="flex-1 overflow-y-auto min-h-0 space-y-1.5">
          {browseLoading && <div className="flex justify-center py-6"><ArrowPathIcon className="w-6 h-6 text-green-400 animate-spin" /></div>}
          {(tab === 'recent' ? recentTracks : topTracks).map((t, i) => (
            <TrackCard key={t.id + i} track={t} idx={i} />
          ))}
          {!browseLoading && (tab === 'recent' ? recentTracks : topTracks).length === 0 && (
            <p className="text-center text-slate-500 text-sm py-8">
              {tab === 'recent' ? 'No recently played tracks' : 'No top tracks found'}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
