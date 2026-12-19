'use client'

import React, { createContext, useContext, useEffect, useState, useCallback } from 'react'
import { DEFAULT_SETTINGS, SettingsSchema, mergeSettings, validateSettings, ACCENT_COLORS, FONT_SIZE_PX } from '@/lib/settings'
import { API_URL } from '@/lib/api'

const LS_KEY = 'arvos_settings'

interface SettingsContextValue {
  settings: SettingsSchema
  updateSetting: <K extends keyof SettingsSchema>(key: K, value: SettingsSchema[K]) => void
  updateSettings: (partial: Partial<SettingsSchema>) => void
  setAll: (s: SettingsSchema) => void
  resetSettings: () => void
}

const SettingsContext = createContext<SettingsContextValue | null>(null)

function applyThemeEffect(theme: string): void {
  if (typeof document === 'undefined') return
  const html = document.documentElement
  let isDark: boolean
  if (theme === 'dark') {
    isDark = true
  } else if (theme === 'light') {
    isDark = false
  } else {
    // auto — follow OS preference
    isDark = window.matchMedia('(prefers-color-scheme: dark)').matches
  }

  if (isDark) {
    html.classList.add('dark')
    html.setAttribute('data-theme', 'dark')
  } else {
    html.classList.remove('dark')
    html.setAttribute('data-theme', 'light')
  }

  // Apply background gradient directly on the shell element so light mode
  // isn't fighting hardcoded Tailwind dark classes on individual components.
  // The shell background switches; component text colours stay legible because
  // dark-mode Tailwind classes remain when data-theme=dark.
  const shell = document.querySelector('.app-shell-bg') as HTMLElement | null
  if (shell) {
    if (isDark) {
      shell.style.background = 'linear-gradient(to bottom right, #0f172a, #4c1d95 40%, #0f172a)'
    } else {
      shell.style.background = 'linear-gradient(to bottom right, #f0f4ff, #ede9fe 40%, #f0f4ff)'
    }
  }
}

function applyAccentEffect(accentColor: string): void {
  if (typeof document === 'undefined') return
  const c = ACCENT_COLORS[accentColor] ?? ACCENT_COLORS.purple
  const root = document.documentElement
  root.style.setProperty('--arvos-accent', c.hex)
  root.style.setProperty('--arvos-accent-rgb', c.rgb)
  // Override all the hardcoded Tailwind purple CSS variables so every
  // purple-* utility class picks up the chosen accent colour.
  // Tailwind's purple-* scale maps to HSL; we override with the accent hex.
  // We patch the three most-used shades used throughout the app.
  root.style.setProperty('--accent-500', c.hex)
  root.style.setProperty('--accent-600', c.hex)
  root.style.setProperty('--accent-400', c.hex)
  // Inject a <style> tag that overrides the purple Tailwind classes globally.
  // We use a known id so we can replace it on subsequent calls.
  const STYLE_ID = 'arvos-accent-override'
  let styleEl = document.getElementById(STYLE_ID) as HTMLStyleElement | null
  if (!styleEl) {
    styleEl = document.createElement('style')
    styleEl.id = STYLE_ID
    document.head.appendChild(styleEl)
  }
  const hex = c.hex
  const rgb = c.rgb
  styleEl.textContent = `
    /* ARVOS dynamic accent override */
    .bg-purple-600, .hover\\:bg-purple-600:hover { background-color: ${hex} !important; }
    .bg-purple-600\\/20 { background-color: ${hex}33 !important; }
    .bg-purple-600\\/30 { background-color: ${hex}4d !important; }
    .border-purple-500 { border-color: ${hex} !important; }
    .border-purple-500\\/30 { border-color: ${hex}4d !important; }
    .text-purple-300 { color: ${hex}cc !important; }
    .text-purple-400 { color: ${hex} !important; }
    .ring-purple-500, .focus\\:ring-purple-500:focus { --tw-ring-color: ${hex} !important; }
    .accent-purple-500 { accent-color: ${hex} !important; }
    .from-purple-900 { --tw-gradient-from: rgb(${rgb} / 0.6) !important; }
    .via-purple-900 { --tw-gradient-via: rgb(${rgb} / 0.4) !important; }
    input[type=range] { accent-color: ${hex}; }
  `
}

function applyFontSizeEffect(fontSize: string): void {
  if (typeof document === 'undefined') return
  // Set a CSS custom property that scales text via em units.
  // We also set it on <html> and patch a <style> for Tailwind text utilities.
  const STYLE_ID = 'arvos-font-override'
  let styleEl = document.getElementById(STYLE_ID) as HTMLStyleElement | null
  if (!styleEl) {
    styleEl = document.createElement('style')
    styleEl.id = STYLE_ID
    document.head.appendChild(styleEl)
  }
  // Map to scale multipliers relative to Tailwind defaults
  const scale: Record<string, string> = {
    small:  '0.875',  // 14/16
    medium: '1',
    large:  '1.125',  // 18/16
  }
  const s = scale[fontSize] ?? '1'
  styleEl.textContent = `
    /* ARVOS dynamic font size override */
    :root { --arvos-font-scale: ${s}; }
    body, .app-shell-bg {
      font-size: calc(16px * ${s}) !important;
    }
    /* Scale all Tailwind text utilities proportionally */
    .text-xs  { font-size: calc(0.75rem  * ${s}) !important; }
    .text-sm  { font-size: calc(0.875rem * ${s}) !important; }
    .text-base{ font-size: calc(1rem     * ${s}) !important; }
    .text-lg  { font-size: calc(1.125rem * ${s}) !important; }
    .text-xl  { font-size: calc(1.25rem  * ${s}) !important; }
    .text-2xl { font-size: calc(1.5rem   * ${s}) !important; }
    .text-3xl { font-size: calc(1.875rem * ${s}) !important; }
  `
}

function applyAllEffects(s: SettingsSchema): void {
  applyThemeEffect(s.theme)
  applyAccentEffect(s.accentColor)
  applyFontSizeEffect(s.fontSize)
}

function loadFromLocalStorage(): Partial<SettingsSchema> {
  try {
    const raw = localStorage.getItem(LS_KEY)
    if (!raw) return {}
    const { settings } = validateSettings(JSON.parse(raw))
    return settings
  } catch {
    return {}
  }
}

function saveToLocalStorage(s: SettingsSchema): void {
  try {
    localStorage.setItem(LS_KEY, JSON.stringify(s))
  } catch {
    // quota exceeded or private mode
  }
}

async function fetchRemoteSettings(): Promise<Partial<SettingsSchema>> {
  try {
    const res = await fetch(`${API_URL}/api/settings`, { credentials: 'include' })
    if (!res.ok) return {}
    const data = await res.json()
    const { settings } = validateSettings(data.settings ?? {})
    return settings
  } catch {
    return {}
  }
}

function persistRemoteSettings(s: SettingsSchema): void {
  fetch(`${API_URL}/api/settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ settings: s }),
  }).catch(() => {/* best-effort */})
}

export function SettingsProvider({ children }: { children: React.ReactNode }) {
  const [settings, setSettings] = useState<SettingsSchema>(() => {
    // SSR-safe: start with defaults
    return { ...DEFAULT_SETTINGS }
  })

  // After mount: load localStorage then merge remote
  useEffect(() => {
    const local = loadFromLocalStorage()
    const withLocal = mergeSettings(local)
    setSettings(withLocal)
    applyAllEffects(withLocal)

    fetchRemoteSettings().then(remote => {
      setSettings(prev => {
        // local overrides remote (local is most recent write)
        const final = mergeSettings({ ...remote, ...local })
        applyAllEffects(final)
        return final
      })
    })

    // Listen for OS dark-mode changes when theme=auto
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const handleOsChange = () => {
      setSettings(prev => {
        if (prev.theme === 'auto') applyThemeEffect('auto')
        return prev
      })
    }
    mq.addEventListener('change', handleOsChange)
    return () => mq.removeEventListener('change', handleOsChange)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const persist = useCallback((s: SettingsSchema) => {
    saveToLocalStorage(s)
    persistRemoteSettings(s)
  }, [])

  const updateSetting = useCallback(<K extends keyof SettingsSchema>(key: K, value: SettingsSchema[K]) => {
    setSettings(prev => {
      const next = { ...prev, [key]: value }
      applyAllEffects(next)
      persist(next)
      return next
    })
  }, [persist])

  const updateSettings = useCallback((partial: Partial<SettingsSchema>) => {
    setSettings(prev => {
      const next = mergeSettings({ ...prev, ...partial })
      applyAllEffects(next)
      persist(next)
      return next
    })
  }, [persist])

  const setAll = useCallback((s: SettingsSchema) => {
    setSettings(s)
    applyAllEffects(s)
    persist(s)
  }, [persist])

  const resetSettings = useCallback(() => {
    const s = { ...DEFAULT_SETTINGS }
    setSettings(s)
    applyAllEffects(s)
    persist(s)
  }, [persist])

  return (
    <SettingsContext.Provider value={{ settings, updateSetting, updateSettings, setAll, resetSettings }}>
      {children}
    </SettingsContext.Provider>
  )
}

export function useSettings(): SettingsContextValue {
  const ctx = useContext(SettingsContext)
  if (!ctx) throw new Error('useSettings must be used inside SettingsProvider')
  return ctx
}
