'use client'

import { useState, useEffect, useRef } from 'react'
import { API_URL, authHeaders } from '@/lib/api'
import { logActivity } from './CommandHistory'
import { 
  CloudIcon, 
  SunIcon, 
  MapPinIcon,
  CalendarIcon,
  WindowIcon,
  EyeIcon,
  BeakerIcon,
  MagnifyingGlassIcon,
  CpuChipIcon
} from '@heroicons/react/24/outline'
import { motion } from 'framer-motion'

interface WeatherData {
  location: string
  temperature: number
  weather: string
  humidity: number
  windSpeed: number
  visibility: number
  pressure: number
  feelsLike: number
  uvIndex: number
  reportedAt: string
  localDate?: string
  timezone?: string
  icon: string
}

interface ForecastDay {
  date: string
  high: number
  low: number
  weather: string
  icon: string
  precipitation: number
}

interface WeatherWidgetProps {
  addNotification: (message: string) => void
}

export function WeatherWidget({ addNotification }: WeatherWidgetProps) {
  const [currentWeather, setCurrentWeather] = useState<WeatherData | null>(null)
  const [forecast, setForecast] = useState<ForecastDay[]>([])
  const [searchCity, setSearchCity] = useState('')
  const [loading, setLoading] = useState(false)
  const [selectedUnit, setSelectedUnit] = useState<'celsius' | 'fahrenheit'>('celsius')
  // The user's real position — used only to bias searches and to restore
  // the current-location view. The city being viewed is kept separate.
  const [userLocation, setUserLocation] = useState<{ lat: number; lon: number } | null>(null)
  const userLocationRef = useRef<{ lat: number; lon: number } | null>(null)

  // Fetch real weather (Open-Meteo via the backend) for coordinates,
  // with an optional resolved place label for searched cities.
  const loadWeatherByCoords = async (lat: number, lon: number, name?: string) => {
    setLoading(true)
    try {
      addNotification('Fetching real weather data...')
      const params = new URLSearchParams({ lat: String(lat), lon: String(lon) })
      if (name) params.set('name', name)
      const response = await fetch(`${API_URL}/api/weather/coords?${params}`, { headers: authHeaders() })
      const data = await response.json()

      if (response.ok) {
        setCurrentWeather(data)
        setForecast(data.forecast || [])
        addNotification(`Weather data loaded for ${data.location}`)
      } else {
        addNotification(`Error fetching weather: ${data.error}`)
        logActivity('weather', `Weather check: ${name || `location (${lat.toFixed(2)}, ${lon.toFixed(2)})`}`, data.error || `HTTP ${response.status}`, 'browser', 0, false)
      }
    } catch (error) {
      console.error('Weather API error:', error)
      addNotification('Could not connect to weather service')
      logActivity('weather', `Weather check: ${name || `location (${lat.toFixed(2)}, ${lon.toFixed(2)})`}`, 'Backend unreachable', 'browser', 0, false)
    } finally {
      setLoading(false)
    }
  }

  // Resolve a city query through the backend geocoder (biased toward the
  // user's own region when the name is ambiguous), then load the weather
  // for the resolved place — never mock data, never the user's own city.
  const loadWeatherBySearch = async (query: string) => {
    const q = query.trim()
    if (!q) return
    setLoading(true)
    try {
      addNotification(`Searching weather for ${q}...`)
      const params = new URLSearchParams({ q, limit: '5' })
      const origin = userLocationRef.current
      if (origin) {
        params.set('lat', String(origin.lat))
        params.set('lon', String(origin.lon))
      }
      const geoResponse = await fetch(`${API_URL}/api/geocode?${params}`)
      const geoData = await geoResponse.json()
      const top = geoResponse.ok ? geoData.results?.[0] : null
      if (!top) {
        addNotification(`No place found for "${q}"`)
        logActivity('weather', `Weather search: ${q}`, 'No matching place found', 'browser', 0, false)
        setLoading(false)
        return
      }
      await loadWeatherByCoords(top.lat, top.lon, top.display_name || top.name)
    } catch (error) {
      console.error('Weather search error:', error)
      addNotification('Could not connect to weather service')
      logActivity('weather', `Weather search: ${q}`, 'Backend unreachable', 'browser', 0, false)
      setLoading(false)
    }
  }

  // Load weather for the user's real current position.
  const loadCurrentLocationWeather = () => {
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (position) => {
          const { latitude, longitude } = position.coords
          const loc = { lat: latitude, lon: longitude }
          setUserLocation(loc)
          userLocationRef.current = loc
          loadWeatherByCoords(latitude, longitude)
        },
        (error) => {
          console.error('Geolocation error:', error)
          addNotification('Could not get your location, showing New York weather instead')
          loadWeatherBySearch('New York')
        }
      )
    } else {
      addNotification('Geolocation not supported, showing New York weather instead')
      loadWeatherBySearch('New York')
    }
  }

  useEffect(() => {
    // Default view: the user's current location. A saved GPS fix from the
    // navigation panel is preferred over a fresh browser prompt.
    try {
      const raw = localStorage.getItem('arvos_home_location')
      if (raw) {
        const h = JSON.parse(raw)
        if (Number.isFinite(h?.lat) && Number.isFinite(h?.lon)) {
          const loc = { lat: h.lat, lon: h.lon }
          setUserLocation(loc)
          userLocationRef.current = loc
          loadWeatherByCoords(h.lat, h.lon, h.label || undefined)
          return
        }
      }
    } catch { /* corrupt pin — fall through to GPS */ }
    loadCurrentLocationWeather()
  }, [])

  const searchWeather = () => {
    if (searchCity.trim()) {
      loadWeatherBySearch(searchCity)
    }
  }

  const getWeatherIcon = (iconType: string) => {
    switch (iconType) {
      case 'sunny':
        return <SunIcon className="w-16 h-16 text-yellow-400" />
      case 'cloudy':
        return <CloudIcon className="w-16 h-16 text-slate-400" />
      case 'rainy':
        return <CloudIcon className="w-16 h-16 text-blue-400 animate-pulse" />
      case 'partly-cloudy':
        return (
          <div className="relative">
            <SunIcon className="w-12 h-12 text-yellow-400 absolute top-0 left-0" />
            <CloudIcon className="w-16 h-16 text-slate-400" />
          </div>
        )
      default:
        return <SunIcon className="w-16 h-16 text-yellow-400" />
    }
  }

  const convertTemperature = (temp: number) => {
    if (selectedUnit === 'fahrenheit') {
      return Math.round((temp * 9/5) + 32)
    }
    return temp
  }

  const getUnitSymbol = () => {
    return selectedUnit === 'fahrenheit' ? '°F' : '°C'
  }

  return (
    <div className="h-full flex flex-col space-y-6">
      {/* Search Bar */}
      <div className="glass-morphism p-6 rounded-xl">
        <h3 className="text-lg font-semibold mb-4 text-gradient-aurora">Weather Forecast</h3>
        
        <div className="flex gap-3">
          <div className="flex-1 relative">
            <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
            <input
              type="text"
              value={searchCity}
              onChange={(e) => setSearchCity(e.target.value)}
              onKeyPress={(e) => e.key === 'Enter' && searchWeather()}
              placeholder="Enter city name..."
              className="w-full pl-10 pr-4 py-3 glass-input rounded-xl"
            />
          </div>
          
          <button
            onClick={searchWeather}
            disabled={loading}
            className="px-6 py-3 btn-primary-aurora rounded-xl font-semibold disabled:opacity-50"
          >
            {loading ? 'Loading...' : 'Search'}
          </button>
          
          <select
            value={selectedUnit}
            onChange={(e) => setSelectedUnit(e.target.value as any)}
            className="px-4 py-3 bg-slate-800/50 border border-slate-600/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
          >
            <option value="celsius">°C</option>
            <option value="fahrenheit">°F</option>
          </select>
        </div>
      </div>

      {/* Current Weather */}
      {currentWeather && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass-morphism p-8 rounded-xl"
        >
          <div className="flex items-center justify-between">
            <div>
              <div className="flex items-center gap-3 mb-2">
                <MapPinIcon className="w-5 h-5 text-purple-400" />
                <h2 className="text-2xl font-bold">{currentWeather.location}</h2>
              </div>
              <p className="text-slate-400 text-sm">
                Local time {currentWeather.reportedAt}{currentWeather.timezone ? ` · ${currentWeather.timezone}` : ''}
              </p>
              {currentWeather.localDate && (
                <p className="text-slate-500 text-xs">{currentWeather.localDate}</p>
              )}
            </div>
            
            <div className="text-right">
              <div className="text-4xl font-bold gradient-text">
                {convertTemperature(currentWeather.temperature)}{getUnitSymbol()}
              </div>
              <p className="text-slate-300">{currentWeather.weather}</p>
            </div>
          </div>

          <div className="flex items-center justify-center my-8">
            {getWeatherIcon(currentWeather.icon)}
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="bg-white/5 border border-aurora-cyan/10 p-4 rounded-lg hover:border-aurora-cyan/25 transition-all">
              <div className="flex items-center gap-2 mb-2">
                <BeakerIcon className="w-4 h-4 text-blue-400" />
                <span className="text-slate-400 text-sm">Humidity</span>
              </div>
              <p className="text-xl font-semibold">{currentWeather.humidity}%</p>
            </div>
            
            <div className="bg-white/5 border border-aurora-cyan/10 p-4 rounded-lg hover:border-aurora-cyan/25 transition-all">
              <div className="flex items-center gap-2 mb-2">
                <WindowIcon className="w-4 h-4 text-green-400" />
                <span className="text-slate-400 text-sm">Wind Speed</span>
              </div>
              <p className="text-xl font-semibold">{currentWeather.windSpeed} km/h</p>
            </div>
            
            <div className="bg-white/5 border border-aurora-cyan/10 p-4 rounded-lg hover:border-aurora-cyan/25 transition-all">
              <div className="flex items-center gap-2 mb-2">
                <EyeIcon className="w-4 h-4 text-purple-400" />
                <span className="text-slate-400 text-sm">Visibility</span>
              </div>
              <p className="text-xl font-semibold">{currentWeather.visibility} km</p>
            </div>
            
            <div className="bg-white/5 border border-aurora-cyan/10 p-4 rounded-lg hover:border-aurora-cyan/25 transition-all">
              <div className="flex items-center gap-2 mb-2">
                <SunIcon className="w-4 h-4 text-yellow-400" />
                <span className="text-slate-400 text-sm">UV Index</span>
              </div>
              <p className="text-xl font-semibold">{currentWeather.uvIndex}</p>
            </div>
          </div>
        </motion.div>
      )}

      {/* 5-Day Forecast */}
      {forecast.length > 0 && (
        <div className="flex-1 glass-morphism p-6 rounded-xl">
          <h3 className="text-lg font-semibold mb-4 text-aurora-cyan">5-Day Forecast</h3>
          
          <div className="space-y-3">
            {forecast.map((day, index) => (
              <motion.div
                key={index}
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: index * 0.1 }}
                className="bg-white/5 border border-aurora-cyan/10 p-4 rounded-lg flex items-center justify-between hover:bg-white/8 hover:border-aurora-cyan/25 transition-all duration-300"
              >
                <div className="flex items-center gap-4">
                  <div className="w-12 h-12 flex items-center justify-center">
                    {getWeatherIcon(day.icon)}
                  </div>
                  <div>
                    <p className="font-semibold text-white">{day.date}</p>
                    <p className="text-slate-400 text-sm">{day.weather}</p>
                  </div>
                </div>
                
                <div className="flex items-center gap-6">
                  <div className="text-right">
                    <p className="text-lg font-semibold text-white">
                      {convertTemperature(day.high)}{getUnitSymbol()}
                    </p>
                    <p className="text-slate-400 text-sm">
                      {convertTemperature(day.low)}{getUnitSymbol()}
                    </p>
                  </div>
                  
                  {day.precipitation > 0 && (
                    <div className="flex items-center gap-2 text-blue-400">
                      <CloudIcon className="w-4 h-4" />
                      <span className="text-sm">{day.precipitation}%</span>
                    </div>
                  )}
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      )}

      {/* Quick Actions */}
      <div className="glass-morphism p-4 rounded-xl">
        <div className="flex items-center justify-between">
          <h4 className="text-sm font-semibold text-aurora-cyan">Quick Actions</h4>
          <div className="flex gap-2">
            <button
              onClick={loadCurrentLocationWeather}
              className="px-3 py-1 bg-blue-600/20 hover:bg-blue-600/30 rounded-lg text-xs text-blue-400 transition-colors"
            >
              Current Location
            </button>
            <button
              onClick={() => addNotification('Weather alerts enabled')}
              className="px-3 py-1 bg-green-600/20 hover:bg-green-600/30 rounded-lg text-xs text-green-400 transition-colors"
            >
              Enable Alerts
            </button>
            <button
              onClick={() => addNotification('Weather report exported')}
              className="px-3 py-1 bg-purple-600/20 hover:bg-purple-600/30 rounded-lg text-xs text-purple-400 transition-colors"
            >
              Export Report
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
