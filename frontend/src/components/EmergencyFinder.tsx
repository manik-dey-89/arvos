'use client'

import { useState, useEffect, useRef, useCallback } from 'react'
import {
  MapPinIcon, BuildingOfficeIcon, BeakerIcon, ShieldExclamationIcon,
  FireIcon, CakeIcon, ShoppingBagIcon, BoltIcon, BanknotesIcon,
  PaperAirplaneIcon, AcademicCapIcon, HomeModernIcon, TruckIcon,
  ArrowPathIcon, PhoneIcon, GlobeAltIcon, MagnifyingGlassIcon,
  ExclamationCircleIcon, ArrowRightOnRectangleIcon, ArrowsRightLeftIcon,
  XMarkIcon, MapIcon,
} from '@heroicons/react/24/outline'
import { motion, AnimatePresence } from 'framer-motion'
import 'leaflet/dist/leaflet.css'
import { MapContainer, TileLayer, Marker, Popup, useMap, useMapEvents, Polyline } from 'react-leaflet'
import L from 'leaflet'

if (typeof window !== 'undefined') {
  delete (L.Icon.Default.prototype as any)._getIconUrl
  L.Icon.Default.mergeOptions({
    iconRetinaUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png',
    iconUrl:       'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
    shadowUrl:     'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
  })
}

import { API_URL as API } from '@/lib/api'

// Persisted "home" / current-location pin so the panel opens on the
// user's own address instead of a fresh, coarse GPS fix every session.
const HOME_KEY = 'arvos_home_location'

const CATEGORIES = [
  { id: 'hospital',     name: 'Hospitals',     icon: BuildingOfficeIcon,    color: '#ef4444' },
  { id: 'pharmacy',     name: 'Pharmacies',    icon: BeakerIcon,            color: '#10b981' },
  { id: 'police',       name: 'Police',        icon: ShieldExclamationIcon, color: '#3b82f6' },
  { id: 'fire_station', name: 'Fire Stations', icon: FireIcon,              color: '#f59e0b' },
  { id: 'restaurant',   name: 'Restaurants',   icon: CakeIcon,              color: '#8b5cf6' },
  { id: 'food_shop',    name: 'Grocery',       icon: ShoppingBagIcon,       color: '#06b6d4' },
  { id: 'fuel',         name: 'Fuel',          icon: BoltIcon,              color: '#eab308' },
  { id: 'atm',          name: 'ATMs & Banks',  icon: BanknotesIcon,         color: '#ec4899' },
  { id: 'airport',      name: 'Airports',      icon: PaperAirplaneIcon,     color: '#6366f1' },
  { id: 'school',       name: 'Schools',       icon: AcademicCapIcon,       color: '#14b8a6' },
  { id: 'hotel',        name: 'Hotels',        icon: HomeModernIcon,        color: '#a855f7' },
  { id: 'bus_stop',     name: 'Bus Stops',     icon: MapPinIcon,            color: '#f97316' },
  { id: 'railway',      name: 'Railway',       icon: TruckIcon,             color: '#64748b' },
]

const RADII = [
  { label: '1 km',  value: 1000  },
  { label: '2 km',  value: 2000  },
  { label: '5 km',  value: 5000  },
  { label: '10 km', value: 10000 },
]

const ICON_COLORS: Record<string, string> = {
  hospital: '#ef4444', pharmacy: '#10b981', police: '#3b82f6',
  fire: '#f59e0b', restaurant: '#8b5cf6', grocery: '#06b6d4',
  fuel: '#eab308', atm: '#ec4899', airport: '#6366f1',
  school: '#14b8a6', hotel: '#a855f7', bus: '#f97316',
  railway: '#64748b', place: '#94a3b8',
}

interface NearbyResult {
  id: string; name: string; lat: number; lon: number; distance: number
  category: string; phone: string; website: string; address: string
  hours: string; emergency: boolean
}
interface GeocodeResult {
  id: string; name: string; display_name: string; short_addr: string
  lat: number; lon: number; type: string; class: string; icon: string
  phone: string; website: string; hours: string; distance?: number
}
interface RouteData {
  coordinates: [number, number][]; distance: number; duration: number
  steps: { instruction: string; distance: number; duration: number }[]
  profile: string; estimated?: boolean
}
interface NavPoint { label: string; lat: number; lon: number }
type DestLike = { name: string; lat: number; lon: number }

function haversineMeters(a: [number, number], b: [number, number]) {
  const toRad = (d: number) => (d * Math.PI) / 180
  const dLat = toRad(b[0] - a[0]); const dLon = toRad(b[1] - a[1])
  const s = Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(a[0])) * Math.cos(toRad(b[0])) * Math.sin(dLon / 2) ** 2
  return 2 * 6371000 * Math.asin(Math.sqrt(s))
}

function RecenterMap({ center }: { center: [number, number] }) {
  const map = useMap()
  useEffect(() => { map.setView(center, map.getZoom()) }, [center[0], center[1]])
  return null
}
function FitBounds({ bounds }: { bounds: L.LatLngBoundsExpression | null }) {
  const map = useMap()
  useEffect(() => { if (bounds) map.fitBounds(bounds, { padding: [40, 40] }) }, [bounds])
  return null
}
function MapClickCatcher({ enabled, onPick }: { enabled: boolean; onPick: (lat: number, lon: number) => void }) {
  useMapEvents({
    click(e) { if (enabled) onPick(e.latlng.lat, e.latlng.lng) },
  })
  return null
}

export function EmergencyFinder({ addNotification }: { addNotification: (msg: string) => void }) {
  // ── Location ──────────────────────────────────────────────────
  // `userLocation` = the user's real GPS position (used as route origin
  // and search bias). `location` = where the map is currently centered,
  // which may be a searched place instead of the user's position.
  const [location, setLocation] = useState<[number, number] | null>(null)
  const [userLocation, setUserLocation] = useState<[number, number] | null>(null)
  const [userLabel, setUserLabel]   = useState<string>('')
  const [accuracy,  setAccuracy]   = useState<number | null>(null)
  const [pickMode,  setPickMode]    = useState(false)
  const [locating, setLocating] = useState(false)

  // ── Search ─────────────────────────────────────────────────────
  const [searchQuery,      setSearchQuery]      = useState('')
  const [searchResults,    setSearchResults]    = useState<GeocodeResult[]>([])
  const [searching,        setSearching]        = useState(false)
  const [showDropdown,     setShowDropdown]     = useState(false)
  const [selectedPlace, setSelectedPlace] = useState<GeocodeResult | null>(null)
  const searchRef  = useRef<HTMLDivElement>(null)
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // ── Nearby results ──────────────────────────────────────────────
  // FIX: Use a ref for the cache so the searchNearby callback never re-creates
  //      when the cache changes — breaking the stale-closure loop.
  const cacheRef    = useRef<Record<string, NearbyResult[]>>({})
  const [results,   setResults]   = useState<NearbyResult[]>([])
  const [loading,   setLoading]   = useState(false)
  const [error,     setError]     = useState<string | null>(null)
  const [category,  setCategory]  = useState('hospital')
  const [radius,    setRadius]    = useState(5000)
  const [source,    setSource]    = useState<string>('')
  const [selected,  setSelected]  = useState<NearbyResult | null>(null)

  // ── Routing ─────────────────────────────────────────────────────
  const [showNav,      setShowNav]      = useState(false)
  const [startPoint,   setStartPoint]   = useState<NavPoint | null>(null)
  const [endPoint,     setEndPoint]     = useState<NavPoint | null>(null)
  const [routeData,    setRouteData]    = useState<RouteData | null>(null)
  const [routeProfile, setRouteProfile] = useState<'driving'|'walking'|'cycling'>('driving')
  const [routing,      setRouting]      = useState(false)
  const [routeError,   setRouteError]   = useState<string | null>(null)
  const [routeBounds,  setRouteBounds]  = useState<L.LatLngBoundsExpression | null>(null)

  // ── Close dropdown on outside click ──────────────────────────
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) {
        setShowDropdown(false)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  // ── Address label for a coordinate ────────────────────────────
  const reverseLabel = useCallback(async (lat: number, lon: number): Promise<string> => {
    try {
      const res  = await fetch(`${API}/api/reverse?lat=${lat}&lon=${lon}`)
      const data = await res.json()
      if (res.ok && data.label) { setUserLabel(data.label); return data.label }
    } catch { /* offline */ }
    return ''
  }, [])

  // ── Geolocation ───────────────────────────────────────────────
  const getLocation = useCallback(() => {
    setLocating(true); setError(null)
    if (!navigator.geolocation) {
      setError('Geolocation not supported. Search for a place above.')
      setLocating(false)
      return
    }
    navigator.geolocation.getCurrentPosition(
      pos => {
        const p: [number, number] = [pos.coords.latitude, pos.coords.longitude]
        setUserLocation(p)
        setLocation(p)
        setAccuracy(pos.coords.accuracy ?? null)
        reverseLabel(p[0], p[1])
        setLocating(false)
        addNotification('Location found!')
      },
      () => { setError('Location access denied. Search for a place above.'); setLocating(false) },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    )
  }, [addNotification, reverseLabel])

  // On mount: restore the saved home pin (your address) when present —
  // a saved pin beats a fresh, possibly coarse browser fix. Only fall
  // back to live geolocation when nothing has been saved yet.
  const initialised = useRef(false)
  useEffect(() => {
    if (initialised.current) return
    initialised.current = true
    try {
      const raw = localStorage.getItem(HOME_KEY)
      if (raw) {
        const h = JSON.parse(raw)
        if (Number.isFinite(h?.lat) && Number.isFinite(h?.lon)) {
          const p: [number, number] = [h.lat, h.lon]
          setUserLocation(p); setLocation(p)
          setAccuracy(null)
          if (h.label) setUserLabel(h.label); else reverseLabel(h.lat, h.lon)
          return
        }
      }
    } catch { /* corrupt pin — fall through to GPS */ }
    getLocation()
  }, [getLocation, reverseLabel])

  // ── Manual "current location" pinning ────────────────────────
  const persistHome = (lat: number, lon: number, label: string) => {
    try { localStorage.setItem(HOME_KEY, JSON.stringify({ lat, lon, label })) } catch { /* storage full */ }
  }
  const pickHome = async (lat: number, lon: number) => {
    const p: [number, number] = [lat, lon]
    setUserLocation(p); setLocation(p)
    setPickMode(false); setAccuracy(null); setSelectedPlace(null)
    clearRoute()
    const label = await reverseLabel(lat, lon)
    persistHome(lat, lon, label || '')
    addNotification(label ? `Current location set to ${label}` : 'Current location set here')
  }
  const saveCurrentAsHome = () => {
    if (!userLocation) return
    persistHome(userLocation[0], userLocation[1], userLabel || '')
    addNotification(userLabel ? `Saved ${userLabel} as my location` : 'Saved as my location')
  }

  // ── Nominatim autocomplete ────────────────────────────────────
  const doGeocode = useCallback(async (q: string) => {
    if (!q.trim()) { setSearchResults([]); setShowDropdown(false); return }
    setSearching(true)
    try {
      const params = new URLSearchParams({ q: q.trim(), limit: '8' })
      // Bias suggestions toward the user's real position when we have it,
      // otherwise toward wherever the map is currently centered.
      const origin = userLocation ?? location
      if (origin) { params.set('lat', String(origin[0])); params.set('lon', String(origin[1])) }
      const res  = await fetch(`${API}/api/geocode?${params}`)
      const data = await res.json()
      if (res.ok && data.results?.length) {
        setSearchResults(data.results)
        setShowDropdown(true)
      } else {
        setSearchResults([])
        setShowDropdown(false)
      }
    } catch { /* network error */ } finally { setSearching(false) }
  }, [userLocation, location])

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current)
    debounceRef.current = setTimeout(() => doGeocode(searchQuery), 400)
    return () => { if (debounceRef.current) clearTimeout(debounceRef.current) }
  }, [searchQuery, doGeocode])

  const selectPlace = (r: GeocodeResult) => {
    // Move the map / nearby search to the chosen place, but keep the
    // user's own GPS position untouched — routes must start from there.
    setLocation([r.lat, r.lon])
    setSelectedPlace(r)
    setShowDropdown(false)
    setSearchQuery(r.name)
    addNotification(`Map moved to ${r.name}`)
  }

  // ── Nearby search — FIX: no resultCache in deps ───────────────
  // The key bug was: resultCache was in state, so updating it re-created
  // searchNearby, which triggered the useEffect, causing an infinite fetch loop.
  // Fix: cache lives in a ref (cacheRef) — invisible to useCallback deps.
  const searchNearby = useCallback(async (cat: string, rad: number, loc: [number, number]) => {
    const key = `${cat}_${rad}_${loc[0].toFixed(3)}_${loc[1].toFixed(3)}`

    // ① Instant cache hit
    if (cacheRef.current[key]) {
      setResults(cacheRef.current[key])
      setSource('cached')
      setLoading(false)
      return
    }

    // ② Fetch fresh data
    setLoading(true); setError(null); setSelected(null); setSource('')

    try {
      const res  = await fetch(`${API}/api/nearby?lat=${loc[0]}&lon=${loc[1]}&category=${cat}&radius=${rad}`)
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`)

      const fetched: NearbyResult[] = data.results || []
      cacheRef.current[key] = fetched   // store in ref — no re-render, no loop
      setResults(fetched)
      setSource(data.source || '')
      if (data.stale) setError('Showing cached results — live data temporarily unavailable')

      const catName = CATEGORIES.find(c => c.id === cat)?.name ?? cat
      addNotification(`${fetched.length} ${catName} found${data.source === 'cached' ? ' (cached)' : ''}`)
    } catch (err: any) {
      setError(err.message || 'Search failed')
      setResults([])
    } finally {
      setLoading(false)
    }
  }, [addNotification]) // ← only addNotification, NOT resultCache

  // Trigger search when location / category / radius changes
  useEffect(() => {
    if (location) searchNearby(category, radius, location)
  }, [location, category, radius, searchNearby])

  // ── Icons ──────────────────────────────────────────────────────
  const getMarkerIcon = (color: string, selected = false) => L.divIcon({
    className: '',
    html: `<div style="background:${color};width:${selected?26:20}px;height:${selected?26:20}px;
      border-radius:50% 50% 50% 0;transform:rotate(-45deg);border:2px solid white;
      box-shadow:0 2px ${selected?10:5}px rgba(0,0,0,0.4);transition:all .2s"></div>`,
    iconSize: [selected?26:20, selected?26:20], iconAnchor: [selected?13:10, selected?26:20],
  })
  const userIcon = L.divIcon({
    className: '',
    html: '<div style="background:#3b82f6;width:14px;height:14px;border-radius:50%;border:3px solid white;box-shadow:0 0 10px rgba(59,130,246,.9);"></div>',
    iconSize: [14,14], iconAnchor: [7,7],
  })
  const startIcon = L.divIcon({
    className: '',
    html: '<div style="background:#10b981;width:22px;height:22px;border-radius:50% 50% 50% 0;transform:rotate(-45deg);border:2px solid white;box-shadow:0 2px 8px rgba(16,185,129,.7);"></div>',
    iconSize: [22,22], iconAnchor: [11,22],
  })
  const destIcon = L.divIcon({
    className: '',
    html: '<div style="background:#ef4444;width:22px;height:22px;border-radius:50% 50% 50% 0;transform:rotate(-45deg);border:2px solid white;box-shadow:0 2px 8px rgba(239,68,68,.7);"></div>',
    iconSize: [22,22], iconAnchor: [11,22],
  })

  // ── Routing ───────────────────────────────────────────────────
  const fetchRoute = useCallback(async (slat:number,slon:number,elat:number,elon:number,profile:string) => {
    setRouting(true); setRouteError(null); setRouteData(null)
    try {
      const res  = await fetch(`${API}/api/route?start_lat=${slat}&start_lon=${slon}&end_lat=${elat}&end_lon=${elon}&profile=${profile}`)
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`)
      setRouteData(data)
      if (data.coordinates?.length > 1) setRouteBounds(L.latLngBounds(data.coordinates))
      addNotification(`Route: ${(data.distance/1000).toFixed(1)}km · ${Math.floor(data.duration/60)}min`)
    } catch (e:any) { setRouteError(e.message) } finally { setRouting(false) }
  }, [addNotification])

  const startDirectionsTo = (dest: DestLike) => {
    const origin = userLocation ?? location
    if (!origin) { addNotification('Need your location first'); return }
    setStartPoint({ label: 'Your Location', lat: origin[0], lon: origin[1] })
    setEndPoint({ label: dest.name, lat: dest.lat, lon: dest.lon })
    setShowNav(true)
    fetchRoute(origin[0], origin[1], dest.lat, dest.lon, routeProfile)
  }
  const startDirections = (dest: NearbyResult) => startDirectionsTo(dest)
  const swapPoints = () => {
    if (!startPoint || !endPoint) return
    const t = startPoint; setStartPoint(endPoint); setEndPoint(t)
    fetchRoute(endPoint.lat, endPoint.lon, startPoint.lat, startPoint.lon, routeProfile)
  }
  const clearRoute = () => {
    setRouteData(null); setRouteBounds(null); setRouteError(null)
    setShowNav(false); setStartPoint(null); setEndPoint(null)
  }

  // ── Helpers ───────────────────────────────────────────────────
  const fmtDist = (m:number) => m < 1000 ? `${m}m` : `${(m/1000).toFixed(1)}km`
  const fmtDur  = (s:number) => s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s/60)}min` : `${Math.floor(s/3600)}h ${Math.floor((s%3600)/60)}min`
  const activeCat = CATEGORIES.find(c => c.id === category)
  const userPos = userLocation ?? location

  // Map icon for autocomplete
  const geocodeIconColor = (icon: string) => ICON_COLORS[icon] ?? ICON_COLORS.place

  return (
    <div className="h-full flex flex-col gap-2.5 overflow-hidden p-3">

      {/* ── Search bar ─────────────────────────────────────── */}
      <div ref={searchRef} className="glass-morphism p-2.5 rounded-xl flex items-center gap-2 flex-shrink-0 relative z-50">
        <div className="flex items-center gap-2 mr-1">
          <motion.div
            className="w-2 h-2 rounded-full bg-red-500 flex-shrink-0"
            animate={{ scale:[1, 1.4, 1], opacity:[1, 0.6, 1] }}
            transition={{ repeat:Infinity, duration:1.2 }}
          />
        </div>
        <div className="flex-1 relative">
          <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500 pointer-events-none" />
          <input
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            onFocus={() => searchResults.length > 0 && setShowDropdown(true)}
            placeholder="Search hospital, restaurant, RG Kar Hospital, Kolkata…"
            className="w-full pl-9 pr-8 py-2 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 placeholder-slate-500"
          />
          {/* Spinner / clear */}
          {searching && <ArrowPathIcon className="absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 text-purple-400 animate-spin pointer-events-none" />}
          {!searching && searchQuery && (
            <button onClick={() => { setSearchQuery(''); setSearchResults([]); setShowDropdown(false); setSelectedPlace(null) }}
              className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-slate-500 hover:text-slate-300 rounded">
              <XMarkIcon className="w-3.5 h-3.5" />
            </button>
          )}

          {/* Autocomplete dropdown */}
          <AnimatePresence>
            {showDropdown && searchResults.length > 0 && (
              <motion.div
                initial={{ opacity:0, y:-4 }} animate={{ opacity:1, y:0 }} exit={{ opacity:0, y:-4 }}
                transition={{ duration:.15 }}
                className="absolute top-full left-0 right-0 mt-1 bg-slate-900/95 border border-slate-700/50 rounded-xl shadow-2xl overflow-hidden max-h-72 overflow-y-auto"
                style={{ zIndex: 9999 }}
              >
                {searchResults.map((r) => (
                  <button key={r.id} onClick={() => selectPlace(r)}
                    className="w-full flex items-start gap-3 px-3 py-2.5 text-left hover:bg-slate-700/60 transition-colors border-b border-slate-800/50 last:border-0 group"
                  >
                    {/* Colored pin */}
                    <div className="flex-shrink-0 mt-0.5 w-6 h-6 rounded-full flex items-center justify-center"
                      style={{ background: geocodeIconColor(r.icon) + '25', border: `1.5px solid ${geocodeIconColor(r.icon)}60` }}>
                      <MapPinIcon className="w-3.5 h-3.5" style={{ color: geocodeIconColor(r.icon) }} />
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm text-white font-medium truncate leading-tight">{r.name}</p>
                      <p className="text-xs text-slate-400 truncate mt-0.5 leading-tight">
                        {r.short_addr || r.display_name}
                      </p>
                      {r.type && (
                        <span className="text-[10px] text-slate-600 capitalize">{r.type.replace(/_/g,' ')}</span>
                      )}
                      {typeof r.distance === 'number' && (
                        <span className="text-[10px] text-indigo-400 ml-1">{fmtDist(r.distance)}</span>
                      )}
                    </div>
                    {r.phone && (
                      <span className="text-[10px] text-green-400 flex-shrink-0 self-center">{r.phone}</span>
                    )}
                  </button>
                ))}
                <div className="px-3 py-1.5 text-[10px] text-slate-600 border-t border-slate-800/50">
                  Powered by OpenStreetMap / Nominatim
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        <button onClick={getLocation} disabled={locating}
          className="flex-shrink-0 flex items-center gap-1.5 px-3 py-2 bg-slate-700/50 hover:bg-slate-600/50 rounded-xl text-xs text-slate-300 transition-colors disabled:opacity-50"
          title="Re-detect my location via GPS">
          {locating ? <ArrowPathIcon className="w-4 h-4 animate-spin" /> : <MapPinIcon className="w-4 h-4 text-green-400" />}
          <span className="hidden sm:inline">{locating ? 'Locating…' : 'My Location'}</span>
        </button>

        <button onClick={() => setPickMode(v => !v)}
          className={`flex-shrink-0 flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs transition-colors border ${
            pickMode
              ? 'bg-indigo-600/40 text-indigo-200 border-indigo-500/50'
              : 'bg-slate-700/50 hover:bg-slate-600/50 text-slate-300 border-transparent'}`}
          title="Click this, then click the map exactly where your home is — it is saved and reused">
          <HomeModernIcon className="w-4 h-4 text-indigo-300" />
          <span className="hidden sm:inline">{pickMode ? 'Click map…' : 'Set Home'}</span>
        </button>
      </div>

      {/* ── Selected place + route pointer ───────────────── */}
      {selectedPlace && (
        <div className="glass-morphism px-3 py-2 rounded-xl flex items-center gap-2 flex-shrink-0">
          <MapPinIcon className="w-4 h-4 text-indigo-400 flex-shrink-0" />
          <div className="flex-1 min-w-0">
            <p className="text-xs text-white font-medium truncate leading-tight">{selectedPlace.name}</p>
            <p className="text-[10px] text-slate-400 truncate leading-tight">
              {userPos ? `${fmtDist(Math.round(haversineMeters(userPos, [selectedPlace.lat, selectedPlace.lon])))} away · ` : ''}
              {selectedPlace.short_addr || selectedPlace.display_name}
            </p>
          </div>
          {routeData && showNav && endPoint?.label === selectedPlace.name && (
            <span className="text-[10px] text-indigo-300 flex-shrink-0 whitespace-nowrap">
              📏 {fmtDist(routeData.distance)} · ⏱️ {routeData.estimated ? '≈' : ''}{fmtDur(routeData.duration)}
            </span>
          )}
          <button onClick={() => startDirectionsTo(selectedPlace)}
            className="flex items-center gap-1.5 px-2.5 py-1.5 bg-indigo-600/30 hover:bg-indigo-600/50 border border-indigo-500/40 rounded-xl text-xs text-indigo-300 transition-colors flex-shrink-0"
            title="Show route and distance from your current location">
            {routing ? <ArrowPathIcon className="w-3.5 h-3.5 animate-spin" /> : <PaperAirplaneIcon className="w-3.5 h-3.5" />}
            <span className="hidden sm:inline">Route &amp; Distance</span>
          </button>
          <button onClick={() => setSelectedPlace(null)}
            className="p-1 text-slate-500 hover:text-slate-300 rounded flex-shrink-0" title="Dismiss">
            <XMarkIcon className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* ── Radius + Status row ───────────────────────────── */}
      <div className="flex items-center gap-2 flex-shrink-0">
        <div className="glass-morphism px-3 py-1.5 rounded-xl flex items-center gap-2 text-xs flex-1 min-w-0">
          {location
            ? <><MapPinIcon className="w-3.5 h-3.5 text-green-400 flex-shrink-0" />
               <span className="text-slate-300 truncate" title={userLabel || undefined}>
                 {userLabel || `${location[0].toFixed(4)}, ${location[1].toFixed(4)}`}
               </span>
               {accuracy != null && <span className="text-[10px] text-slate-500 flex-shrink-0">±{Math.round(accuracy)}m</span>}</>
            : <><ExclamationCircleIcon className="w-3.5 h-3.5 text-amber-400 flex-shrink-0" /><span className="text-slate-500">No location detected</span></>}
          {source && source !== 'cached' && (
            <span className="ml-auto text-[10px] text-slate-600">{source}</span>
          )}
        </div>
        <div className="glass-morphism p-1 rounded-xl flex gap-1 flex-shrink-0">
          {RADII.map(r => (
            <button key={r.value} onClick={() => setRadius(r.value)}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-medium transition-all ${
                radius === r.value ? 'bg-indigo-600/30 text-indigo-300 border border-indigo-500/40' : 'text-slate-400 hover:text-white hover:bg-slate-700/50'
              }`}>
              {r.label}
            </button>
          ))}
        </div>
      </div>

      {/* ── Category chips ─────────────────────────────────── */}
      <div className="glass-morphism p-2 rounded-xl flex-shrink-0">
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map(cat => {
            const Icon = cat.icon
            const active = category === cat.id
            return (
              <button key={cat.id} onClick={() => { setCategory(cat.id); setSelected(null) }}
                className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium transition-all border ${
                  active ? 'text-white' : 'text-slate-400 hover:text-white hover:bg-slate-700/50 border-transparent'
                }`}
                style={active ? { borderColor: cat.color+'60', background: cat.color+'20' } : {}}>
                <Icon className="w-3.5 h-3.5" style={{ color: active ? cat.color : undefined }} />
                <span>{cat.name}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* ── Error banner ─────────────────────────────────────── */}
      {error && (
        <div className="flex items-center gap-2 px-3 py-2 bg-amber-600/15 border border-amber-500/30 rounded-xl text-amber-400 text-xs flex-shrink-0">
          <ExclamationCircleIcon className="w-4 h-4 flex-shrink-0" /><span className="truncate">{error}</span>
        </div>
      )}

      {/* ── Map + List ─────────────────────────────────────── */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-5 gap-2.5 min-h-0">

        {/* Map — 3/5 */}
        <div className="glass-morphism rounded-2xl overflow-hidden flex flex-col lg:col-span-3">
          <div className="px-3 py-2 border-b border-slate-700/50 flex items-center justify-between flex-shrink-0">
            <h4 className="text-sm font-semibold text-purple-300 flex items-center gap-1.5">
              <MapIcon className="w-4 h-4" />
              <span>Map</span>
              {loading && <ArrowPathIcon className="w-3.5 h-3.5 text-purple-400 animate-spin ml-1" />}
            </h4>
            <span className="text-xs text-slate-400">{results.length} pins</span>
          </div>

          <div className={`flex-1 min-h-[280px] relative ${pickMode ? 'cursor-crosshair' : ''}`}>
            {location ? (
              <MapContainer center={location} zoom={14} style={{ height:'100%', width:'100%' }}>
                <TileLayer
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                />
                <RecenterMap center={location} />
                <MapClickCatcher enabled={pickMode} onPick={pickHome} />

                {/* User dot — always the user's real position when available */}
                {userPos && (
                  <Marker position={userPos} icon={userIcon}>
                    <Popup>
                      <div style={{ minWidth: 190 }}>
                        <b>You are here</b>
                        {userLabel && <p style={{ fontSize:11, color:'#64748b', marginTop:2 }}>{userLabel}</p>}
                        {accuracy != null && (
                          <p style={{ fontSize:11, color:'#94a3b8' }}>
                            GPS accuracy ±{Math.round(accuracy)}m{accuracy > 150 ? ' — use “Set Home” to pin your exact address' : ''}
                          </p>
                        )}
                        <button onClick={saveCurrentAsHome}
                          style={{ marginTop:6, fontSize:11, color:'#6366f1', textDecoration:'underline', background:'none', border:'none', cursor:'pointer', padding:0 }}>
                          Save as my location
                        </button>
                      </div>
                    </Popup>
                  </Marker>
                )}

                {/* Result markers */}
                {results.map((r, i) => {
                  const cat  = CATEGORIES.find(c => c.id === r.category)
                  const isSel = selected?.id === r.id
                  return (
                    <Marker key={r.id||i} position={[r.lat, r.lon]}
                      icon={getMarkerIcon(cat?.color||'#888', isSel)}
                      eventHandlers={{ click: () => setSelected(r) }}>
                      <Popup>
                        <div style={{ minWidth: 160 }}>
                          <p style={{ fontWeight:600, marginBottom:4 }}>{r.name}</p>
                          <p style={{ fontSize:11, color:'#64748b' }}>{fmtDist(r.distance)} away</p>
                          {r.phone   && <p style={{ fontSize:11 }}>📞 {r.phone}</p>}
                          {r.address && <p style={{ fontSize:11, color:'#64748b' }}>{r.address}</p>}
                          {r.hours   && <p style={{ fontSize:11 }}>🕒 {r.hours}</p>}
                          <button onClick={() => startDirections(r)}
                            style={{ marginTop:6, fontSize:11, color:'#6366f1', textDecoration:'underline', background:'none', border:'none', cursor:'pointer', padding:0 }}>
                            Get directions →
                          </button>
                        </div>
                      </Popup>
                    </Marker>
                  )
                })}

                {/* Marker for the place picked from search */}
                {selectedPlace && (
                  <Marker position={[selectedPlace.lat, selectedPlace.lon]} icon={getMarkerIcon('#6366f1', true)}>
                    <Popup>
                      <div style={{ minWidth: 180 }}>
                        <p style={{ fontWeight:600, marginBottom:4 }}>{selectedPlace.name}</p>
                        <p style={{ fontSize:11, color:'#64748b' }}>{selectedPlace.short_addr || selectedPlace.display_name}</p>
                        {userPos && (
                          <p style={{ fontSize:11, color:'#64748b' }}>
                            {fmtDist(Math.round(haversineMeters(userPos, [selectedPlace.lat, selectedPlace.lon])))} from you (straight line)
                          </p>
                        )}
                        <button onClick={() => startDirectionsTo(selectedPlace)}
                          style={{ marginTop:6, fontSize:11, color:'#6366f1', textDecoration:'underline', background:'none', border:'none', cursor:'pointer', padding:0 }}>
                          Get directions →
                        </button>
                      </div>
                    </Popup>
                  </Marker>
                )}

                {/* Route markers */}
                {startPoint && <Marker position={[startPoint.lat, startPoint.lon]} icon={startIcon}><Popup><b>Start: {startPoint.label}</b></Popup></Marker>}
                {endPoint   && <Marker position={[endPoint.lat,   endPoint.lon  ]} icon={destIcon }><Popup><b>Destination: {endPoint.label}</b></Popup></Marker>}

                {/* Route polyline */}
                {routeData && routeData.coordinates.length > 1 && (
                  <><Polyline positions={routeData.coordinates} pathOptions={{ color:'#6366f1', weight:5, opacity:0.85 }} />
                  <FitBounds bounds={routeBounds} /></>
                )}
              </MapContainer>
            ) : (
              <div className="flex flex-col items-center justify-center h-full text-slate-500">
                <MapPinIcon className="w-10 h-10 mb-2 opacity-30" />
                <p className="text-sm">Allow location or search for a place above</p>
              </div>
            )}
          </div>
        </div>

        {/* Results list — 2/5 */}
        <div className="glass-morphism rounded-2xl overflow-hidden flex flex-col lg:col-span-2">
          <div className="px-3 py-2 border-b border-slate-700/50 flex items-center justify-between flex-shrink-0">
            <h4 className="text-sm font-semibold text-purple-300">{activeCat?.name}</h4>
            <span className="text-xs text-slate-400">{results.length}</span>
          </div>

          {/* Nav panel */}
          {showNav && (
            <div className="p-3 border-b border-slate-700/50 space-y-2 bg-slate-900/50 flex-shrink-0">
              <div className="flex items-center gap-2 text-xs"><span className="text-green-400 font-bold w-4">A</span><span className="text-slate-300 truncate">{startPoint?.label}</span></div>
              <div className="flex items-center gap-2 text-xs"><span className="text-red-400 font-bold w-4">B</span><span className="text-slate-300 truncate">{endPoint?.label}</span></div>
              <div className="flex gap-1">
                {(['driving','walking','cycling'] as const).map(p => (
                  <button key={p} onClick={() => { setRouteProfile(p); if (startPoint&&endPoint) fetchRoute(startPoint.lat,startPoint.lon,endPoint.lat,endPoint.lon,p) }}
                    className={`px-2.5 py-1 rounded-lg text-xs capitalize transition-all ${routeProfile===p?'bg-indigo-600/30 text-indigo-300 border border-indigo-500/40':'text-slate-400 hover:text-white bg-slate-800/50'}`}>{p}</button>
                ))}
              </div>
              {routing  && <p className="text-xs text-slate-500 flex items-center gap-1.5"><ArrowPathIcon className="w-3 h-3 animate-spin"/>Calculating…</p>}
              {routeError && <p className="text-xs text-red-400">{routeError}</p>}
              {routeData && (
                <div className="flex items-center gap-3 text-xs text-slate-300">
                  <span>📏 {fmtDist(routeData.distance)}</span>
                  <span>⏱️ {routeData.estimated ? '≈' : ''}{fmtDur(routeData.duration)}</span>
                </div>
              )}
              <div className="flex gap-1.5">
                <button onClick={swapPoints} title="Swap" className="p-1.5 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg text-slate-400"><ArrowsRightLeftIcon className="w-3.5 h-3.5"/></button>
                <button onClick={() => window.open(`https://www.openstreetmap.org/directions?from=${startPoint?.lat},${startPoint?.lon}&to=${endPoint?.lat},${endPoint?.lon}`,'_blank')} className="p-1.5 bg-blue-600/20 hover:bg-blue-600/30 rounded-lg text-blue-400"><ArrowRightOnRectangleIcon className="w-3.5 h-3.5"/></button>
                <button onClick={clearRoute} className="p-1.5 bg-red-600/20 hover:bg-red-600/30 rounded-lg text-red-400"><XMarkIcon className="w-3.5 h-3.5"/></button>
              </div>
              {routeData?.steps && routeData.steps.length > 0 && (
                <div className="max-h-28 overflow-y-auto space-y-1 pt-1 border-t border-slate-700/50">
                  {routeData.steps.slice(0,10).map((s,i) => (
                    <div key={i} className="flex items-start gap-2 text-[11px] text-slate-400">
                      <span className="text-slate-600 w-4 flex-shrink-0">{i+1}.</span>
                      <span className="flex-1">{s.instruction}</span>
                      {s.distance > 0 && <span className="text-slate-600 flex-shrink-0">{fmtDist(s.distance)}</span>}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Results */}
          <div className="flex-1 overflow-y-auto p-2 space-y-1.5 min-h-0">
            {loading ? (
              <div className="flex flex-col items-center justify-center py-10">
                <ArrowPathIcon className="w-6 h-6 text-purple-400 animate-spin mb-2" />
                <p className="text-sm text-slate-500">Searching nearby…</p>
              </div>
            ) : results.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-10 text-slate-500">
                <MagnifyingGlassIcon className="w-8 h-8 mb-2 opacity-40" />
                <p className="text-sm">No {activeCat?.name.toLowerCase()} found</p>
                <p className="text-xs mt-1 opacity-60">Try a larger radius or different location</p>
              </div>
            ) : (
              <AnimatePresence initial={false}>
                {results.map((r, i) => {
                  const cat  = CATEGORIES.find(c => c.id === r.category)
                  const Icon = cat?.icon || MapPinIcon
                  const isSel = selected?.id === r.id
                  return (
                    <motion.div key={r.id||i}
                      initial={{ opacity:0, y:4 }} animate={{ opacity:1, y:0 }}
                      transition={{ delay: Math.min(i*.02,.25) }}
                      className={`p-2.5 rounded-xl cursor-pointer transition-all ${isSel ? 'bg-purple-900/30 ring-1 ring-purple-500/40' : 'bg-slate-800/50 hover:bg-slate-700/50'}`}
                      onClick={() => setSelected(r)}
                    >
                      <div className="flex items-start gap-2.5">
                        <div className="w-7 h-7 rounded-lg flex items-center justify-center flex-shrink-0"
                          style={{ background: (cat?.color||'#888')+'20' }}>
                          <Icon className="w-3.5 h-3.5" style={{ color: cat?.color }} />
                        </div>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-1.5 mb-0.5">
                            <p className="font-medium text-white text-xs truncate">{r.name}</p>
                            {r.emergency && <span className="text-[9px] bg-red-500/20 text-red-400 px-1 rounded-full">Emergency</span>}
                          </div>
                          <div className="flex items-center gap-2 text-[11px] text-slate-400 mb-0.5">
                            <span className="flex items-center gap-0.5"><MapPinIcon className="w-2.5 h-2.5"/>{fmtDist(r.distance)}</span>
                            {r.phone && <span className="flex items-center gap-0.5"><PhoneIcon className="w-2.5 h-2.5"/>{r.phone}</span>}
                          </div>
                          {r.address && <p className="text-[10px] text-slate-500 truncate">{r.address}</p>}
                          <div className="flex gap-1.5 mt-1.5">
                            <button onClick={e => { e.stopPropagation(); startDirections(r) }}
                              className="flex items-center gap-1 px-2 py-0.5 bg-blue-600/20 hover:bg-blue-600/30 rounded-lg text-[10px] text-blue-400 transition-colors">
                              <ArrowsRightLeftIcon className="w-2.5 h-2.5" /> Directions
                            </button>
                            {r.website && (
                              <a href={r.website} target="_blank" rel="noopener noreferrer" onClick={e => e.stopPropagation()}
                                className="flex items-center gap-1 px-2 py-0.5 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg text-[10px] text-slate-400 transition-colors">
                                <GlobeAltIcon className="w-2.5 h-2.5" /> Site
                              </a>
                            )}
                            {r.phone && (
                              <a href={`tel:${r.phone}`} onClick={e => e.stopPropagation()}
                                className="flex items-center gap-1 px-2 py-0.5 bg-green-600/20 hover:bg-green-600/30 rounded-lg text-[10px] text-green-400 transition-colors">
                                <PhoneIcon className="w-2.5 h-2.5" /> Call
                              </a>
                            )}
                          </div>
                        </div>
                      </div>
                    </motion.div>
                  )
                })}
              </AnimatePresence>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
