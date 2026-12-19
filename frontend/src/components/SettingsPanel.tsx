'use client'

import { useState } from 'react'
import { 
  Cog6ToothIcon, 
  MicrophoneIcon,
  SpeakerWaveIcon,
  GlobeAltIcon,
  ShieldCheckIcon,
  BellIcon,
  MoonIcon,
  SunIcon,
  ComputerDesktopIcon,
} from '@heroicons/react/24/outline'
import { motion } from 'framer-motion'
import { useSettings } from '@/contexts/SettingsContext'
import { requestDesktopPermission } from '@/lib/notifications'
import { importSettingsJson, exportSettingsJson, ACCENT_COLORS } from '@/lib/settings'

interface SettingsPanelProps {
  addNotification: (message: string) => void
}

export function SettingsPanel({ addNotification }: SettingsPanelProps) {
  const [activeSection, setActiveSection] = useState('general')
  const [showResetConfirm, setShowResetConfirm] = useState(false)
  const { settings, updateSetting, setAll, resetSettings } = useSettings()

  const sections = [
    { id: 'general',      name: 'General',          icon: Cog6ToothIcon },
    { id: 'voice',        name: 'Voice',             icon: MicrophoneIcon },
    { id: 'appearance',   name: 'Appearance',        icon: SunIcon },
    { id: 'notifications',name: 'Notifications',     icon: BellIcon },
    { id: 'privacy',      name: 'Privacy & Security',icon: ShieldCheckIcon },
    { id: 'system',       name: 'System',            icon: ComputerDesktopIcon },
    { id: 'api',          name: 'API Settings',      icon: GlobeAltIcon }
  ]

  const handleExport = () => {
    const json = exportSettingsJson(settings)
    const blob = new Blob([json], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'arvos-settings.json'
    a.click()
    URL.revokeObjectURL(url)
    addNotification('Settings exported successfully')
  }

  const handleImport = () => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = '.json'
    input.onchange = (e) => {
      const file = (e.target as HTMLInputElement).files?.[0]
      if (!file) return
      const reader = new FileReader()
      reader.onload = (ev) => {
        const raw = ev.target?.result as string
        const result = importSettingsJson(raw)
        if (result.ok && result.settings) {
          setAll(result.settings)
          addNotification('Settings imported')
        } else {
          addNotification('Import failed: ' + (result.error ?? 'unknown error'))
        }
      }
      reader.readAsText(file)
    }
    input.click()
  }

  const handleDesktopNotificationsToggle = async (newValue: boolean) => {
    if (newValue) {
      const perm = await requestDesktopPermission()
      if (perm === 'denied' || perm === 'unsupported') {
        updateSetting('desktopNotifications', false)
        addNotification('Desktop notifications not available or denied')
        return
      }
    }
    updateSetting('desktopNotifications', newValue)
  }

  const renderSettingsContent = () => {
    switch (activeSection) {
      case 'general':
        return (
          <div className="space-y-6">
            <div>
              <h4 className="text-lg font-semibold text-purple-300 mb-4">General Settings</h4>
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Enable Voice Assistant</p>
                    <p className="text-sm text-slate-400">Allow voice commands and responses</p>
                  </div>
                  <button
                    onClick={() => updateSetting('voiceEnabled', !settings.voiceEnabled)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.voiceEnabled ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.voiceEnabled ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Auto Voice Response</p>
                    <p className="text-sm text-slate-400">Automatically respond with voice</p>
                  </div>
                  <button
                    onClick={() => updateSetting('autoVoiceResponse', !settings.autoVoiceResponse)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.autoVoiceResponse ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.autoVoiceResponse ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>
              </div>
            </div>
          </div>
        )

      case 'voice':
        return (
          <div className="space-y-6">
            <div>
              <h4 className="text-lg font-semibold text-purple-300 mb-4">Voice Settings</h4>
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">
                    Voice Style
                  </label>
                  <select
                    value={settings.voiceStyle}
                    onChange={(e) => updateSetting('voiceStyle', e.target.value)}
                    className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                  >
                    <option value="polite">Polite</option>
                    <option value="friendly">Friendly</option>
                    <option value="casual">Casual</option>
                    <option value="professional">Professional</option>
                    <option value="excited">Excited</option>
                    <option value="calm">Calm</option>
                  </select>
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">
                    Speech Rate: {settings.voiceRate} (speed: {(settings.voiceRate / 175).toFixed(2)}×)
                  </label>
                  <input
                    type="range"
                    min="50"
                    max="300"
                    value={settings.voiceRate}
                    onChange={(e) => updateSetting('voiceRate', Number(e.target.value))}
                    className="w-full accent-purple-500"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">
                    Volume: {Math.round(settings.voiceVolume * 100)}%
                  </label>
                  <input
                    type="range"
                    min="0"
                    max="100"
                    value={settings.voiceVolume * 100}
                    onChange={(e) => updateSetting('voiceVolume', Number(e.target.value) / 100)}
                    className="w-full accent-purple-500"
                  />
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Voice Recognition</p>
                    <p className="text-sm text-slate-400">Enable voice command recognition</p>
                  </div>
                  <button
                    onClick={() => updateSetting('voiceRecognition', !settings.voiceRecognition)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.voiceRecognition ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.voiceRecognition ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>
              </div>
            </div>
          </div>
        )

      case 'appearance':
        return (
          <div className="space-y-6">
            <div>
              <h4 className="text-lg font-semibold text-purple-300 mb-4">Appearance</h4>
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Theme</label>
                  <div className="grid grid-cols-3 gap-3">
                    {[
                      { id: 'light', name: 'Light', icon: SunIcon },
                      { id: 'dark',  name: 'Dark',  icon: MoonIcon },
                      { id: 'auto',  name: 'Auto',  icon: ComputerDesktopIcon }
                    ].map((theme) => {
                      const Icon = theme.icon
                      return (
                        <button
                          key={theme.id}
                          onClick={() => updateSetting('theme', theme.id)}
                          className={`flex flex-col items-center gap-2 p-4 rounded-lg border-2 transition-all ${
                            settings.theme === theme.id
                              ? 'border-purple-500 bg-purple-600/20'
                              : 'border-slate-600/50 bg-slate-800/50 hover:border-slate-500'
                          }`}
                        >
                          <Icon className="w-6 h-6" />
                          <span className="text-sm">{theme.name}</span>
                        </button>
                      )
                    })}
                  </div>
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Accent Color</label>
                  <div className="flex gap-3">
                    {(['purple', 'blue', 'green', 'red', 'orange'] as const).map((color) => (
                      <button
                        key={color}
                        onClick={() => updateSetting('accentColor', color)}
                        style={{ backgroundColor: ACCENT_COLORS[color].hex }}
                        className={`w-10 h-10 rounded-full border-2 transition-all ${
                          settings.accentColor === color ? 'border-white' : 'border-transparent'
                        }`}
                      />
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Font Size</label>
                  <select
                    value={settings.fontSize}
                    onChange={(e) => updateSetting('fontSize', e.target.value)}
                    className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                  >
                    <option value="small">Small</option>
                    <option value="medium">Medium</option>
                    <option value="large">Large</option>
                  </select>
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Compact Mode</p>
                    <p className="text-sm text-slate-400">Reduce spacing and padding</p>
                  </div>
                  <button
                    onClick={() => updateSetting('compactMode', !settings.compactMode)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.compactMode ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.compactMode ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>
              </div>
            </div>
          </div>
        )

      case 'notifications':
        return (
          <div className="space-y-6">
            <div>
              <h4 className="text-lg font-semibold text-purple-300 mb-4">Notifications</h4>
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Enable Notifications</p>
                    <p className="text-sm text-slate-400">Show system notifications</p>
                  </div>
                  <button
                    onClick={() => updateSetting('notificationsEnabled', !settings.notificationsEnabled)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.notificationsEnabled ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.notificationsEnabled ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Sound Alerts</p>
                    <p className="text-sm text-slate-400">Play sound for notifications</p>
                  </div>
                  <button
                    onClick={() => updateSetting('soundAlerts', !settings.soundAlerts)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.soundAlerts ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.soundAlerts ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Desktop Notifications</p>
                    <p className="text-sm text-slate-400">Show native desktop notifications</p>
                  </div>
                  <button
                    onClick={() => handleDesktopNotificationsToggle(!settings.desktopNotifications)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.desktopNotifications ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.desktopNotifications ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>
              </div>
            </div>
          </div>
        )

      case 'privacy':
        return (
          <div className="space-y-6">
            <div>
              <h4 className="text-lg font-semibold text-purple-300 mb-4">Privacy & Security</h4>
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Local Processing</p>
                    <p className="text-sm text-slate-400">Process data locally when possible</p>
                  </div>
                  <button
                    onClick={() => updateSetting('localProcessing', !settings.localProcessing)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.localProcessing ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.localProcessing ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Data Collection</p>
                    <p className="text-sm text-slate-400">Help improve ARVOS with usage data</p>
                  </div>
                  <button
                    onClick={() => updateSetting('dataCollection', !settings.dataCollection)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.dataCollection ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.dataCollection ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>
              </div>
            </div>
          </div>
        )

      case 'system':
        return (
          <div className="space-y-6">
            <div>
              <h4 className="text-lg font-semibold text-purple-300 mb-4">System Settings</h4>

              <div className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-3 text-amber-400 text-sm mb-4">
                ⚠️ Auto Start, System Tray, and Minimize to Tray require the Electron/desktop app to take effect. Preferences are saved.
              </div>

              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Auto Start</p>
                    <p className="text-sm text-slate-400">Launch ARVOS on system startup</p>
                  </div>
                  <button
                    onClick={() => updateSetting('autoStart', !settings.autoStart)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.autoStart ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.autoStart ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">System Tray</p>
                    <p className="text-sm text-slate-400">Show in system tray</p>
                  </div>
                  <button
                    onClick={() => updateSetting('systemTray', !settings.systemTray)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.systemTray ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.systemTray ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-white">Minimize to Tray</p>
                    <p className="text-sm text-slate-400">Minimize to system tray instead of taskbar</p>
                  </div>
                  <button
                    onClick={() => updateSetting('minimizeToTray', !settings.minimizeToTray)}
                    className={`w-12 h-6 rounded-full transition-colors ${
                      settings.minimizeToTray ? 'bg-purple-600' : 'bg-slate-600'
                    }`}
                  >
                    <div className={`w-5 h-5 bg-white rounded-full transition-transform ${
                      settings.minimizeToTray ? 'translate-x-6' : 'translate-x-0.5'
                    }`} />
                  </button>
                </div>
              </div>
            </div>
          </div>
        )

      case 'api':
        return (
          <div className="space-y-6">
            <div>
              <h4 className="text-lg font-semibold text-purple-300 mb-4">API Settings</h4>
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">LLM API Endpoint</label>
                  <input
                    type="text"
                    value={settings.llmApiEndpoint}
                    placeholder="https://api.openai.com (leave empty for local Ollama)"
                    onChange={(e) => updateSetting('llmApiEndpoint', e.target.value)}
                    className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white placeholder-slate-500"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">LLM API Key</label>
                  <input
                    type="password"
                    value={settings.llmApiKey}
                    onChange={(e) => updateSetting('llmApiKey', e.target.value)}
                    className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">LLM Model</label>
                  <input
                    type="text"
                    value={settings.llmModel}
                    onChange={(e) => updateSetting('llmModel', e.target.value)}
                    className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">YouTube API Key</label>
                  <input
                    type="password"
                    value={settings.youtubeApiKey}
                    onChange={(e) => updateSetting('youtubeApiKey', e.target.value)}
                    className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Spotify Client ID</label>
                  <input
                    type="password"
                    value={settings.spotifyClientId}
                    onChange={(e) => updateSetting('spotifyClientId', e.target.value)}
                    className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Weather API Key</label>
                  <input
                    type="password"
                    value={settings.weatherApiKey}
                    onChange={(e) => updateSetting('weatherApiKey', e.target.value)}
                    className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">News API Key</label>
                  <input
                    type="password"
                    value={settings.newsApiKey}
                    onChange={(e) => updateSetting('newsApiKey', e.target.value)}
                    className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                  />
                </div>
              </div>
            </div>
          </div>
        )

      default:
        return null
    }
  }

  return (
    <div className="h-full flex flex-col space-y-6">
      {/* Settings Header */}
      <div className="glass-morphism p-6 rounded-xl">
        <h3 className="text-lg font-semibold mb-4 text-purple-300">Settings</h3>
        
        <div className="flex gap-2 flex-wrap">
          {sections.map((section) => {
            const Icon = section.icon
            return (
              <button
                key={section.id}
                onClick={() => setActiveSection(section.id)}
                className={`flex items-center gap-2 px-4 py-2 rounded-lg transition-all ${
                  activeSection === section.id
                    ? 'bg-purple-600/20 text-purple-400 border border-purple-500/30'
                    : 'text-slate-400 hover:text-white hover:bg-slate-700/50'
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{section.name}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* Settings Content */}
      <div className="flex-1 glass-morphism p-6 rounded-xl overflow-y-auto">
        {renderSettingsContent()}
      </div>

      {/* Actions */}
      <div className="glass-morphism p-4 rounded-xl">
        <div className="flex items-center justify-between">
          <h4 className="text-sm font-semibold text-purple-300">Settings Management</h4>
          <div className="flex gap-2">
            <button
              onClick={handleImport}
              className="px-3 py-1 bg-blue-600/20 hover:bg-blue-600/30 rounded-lg text-xs text-blue-400 transition-colors"
            >
              Import
            </button>
            <button
              onClick={handleExport}
              className="px-3 py-1 bg-green-600/20 hover:bg-green-600/30 rounded-lg text-xs text-green-400 transition-colors"
            >
              Export
            </button>
            <button
              onClick={() => setShowResetConfirm(true)}
              className="px-3 py-1 bg-red-600/20 hover:bg-red-600/30 rounded-lg text-xs text-red-400 transition-colors"
            >
              Reset All
            </button>
          </div>
        </div>
      </div>

      {/* Reset Confirm Modal */}
      {showResetConfirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm">
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="bg-slate-900 border border-slate-700 rounded-2xl p-6 max-w-sm w-full mx-4 shadow-2xl"
          >
            <h3 className="text-lg font-semibold text-white mb-2">Reset All Settings?</h3>
            <p className="text-slate-400 text-sm mb-6">
              Reset all settings to defaults? This cannot be undone.
            </p>
            <div className="flex gap-3 justify-end">
              <button
                onClick={() => setShowResetConfirm(false)}
                className="px-4 py-2 text-sm text-slate-400 hover:text-white bg-slate-800 hover:bg-slate-700 rounded-lg transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  resetSettings()
                  setShowResetConfirm(false)
                  addNotification('Settings reset to defaults')
                }}
                className="px-4 py-2 text-sm text-white bg-red-600 hover:bg-red-700 rounded-lg transition-colors"
              >
                Confirm
              </button>
            </div>
          </motion.div>
        </div>
      )}
    </div>
  )
}
