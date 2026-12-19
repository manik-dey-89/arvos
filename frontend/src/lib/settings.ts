// settings.ts — canonical settings schema, helpers, and constants

export const DEFAULT_SETTINGS = {
  // General
  voiceEnabled: true,
  autoVoiceResponse: true,
  // Voice
  voiceStyle: 'polite' as string,     // polite|friendly|casual|professional|excited|calm
  voiceRate: 175,                      // slider 50-300; speed = voiceRate/175
  voiceVolume: 0.9,                    // 0.0-1.0
  voiceRecognition: true,
  // Appearance
  theme: 'dark' as string,             // light|dark|auto
  accentColor: 'purple' as string,     // purple|blue|green|red|orange
  fontSize: 'medium' as string,        // small|medium|large
  compactMode: false,
  // Notifications
  notificationsEnabled: true,
  soundAlerts: true,
  desktopNotifications: false,
  // Privacy & Security
  localProcessing: true,
  dataCollection: false,
  // System
  autoStart: false,
  systemTray: true,
  minimizeToTray: true,
  // API Settings
  llmApiEndpoint: '',
  llmApiKey: '',
  llmModel: 'phi3:mini',
  youtubeApiKey: '',
  spotifyClientId: '',
  weatherApiKey: '',
  newsApiKey: '',
}

export type SettingsSchema = typeof DEFAULT_SETTINGS

export const ACCENT_COLORS: Record<string, { hex: string; rgb: string }> = {
  purple: { hex: '#a855f7', rgb: '168,85,247' },
  blue:   { hex: '#3b82f6', rgb: '59,130,246' },
  green:  { hex: '#22c55e', rgb: '34,197,94' },
  red:    { hex: '#ef4444', rgb: '239,68,68' },
  orange: { hex: '#f97316', rgb: '249,115,22' },
}

export const VOICE_STYLES = ['polite', 'friendly', 'casual', 'professional', 'excited', 'calm'] as const

export const FONT_SIZE_PX: Record<string, string> = {
  small:  '14px',
  medium: '16px',
  large:  '18px',
}

export function validateSettings(obj: unknown): { ok: boolean; settings: SettingsSchema; errors: string[] } {
  const errors: string[] = []
  const merged = mergeSettings((obj && typeof obj === 'object' ? obj : {}) as Partial<SettingsSchema>)

  // Type / range checks
  if (typeof merged.voiceEnabled !== 'boolean') { merged.voiceEnabled = DEFAULT_SETTINGS.voiceEnabled; errors.push('voiceEnabled must be boolean') }
  if (typeof merged.autoVoiceResponse !== 'boolean') { merged.autoVoiceResponse = DEFAULT_SETTINGS.autoVoiceResponse; errors.push('autoVoiceResponse must be boolean') }
  if (typeof merged.voiceStyle !== 'string' || !VOICE_STYLES.includes(merged.voiceStyle as typeof VOICE_STYLES[number])) { merged.voiceStyle = DEFAULT_SETTINGS.voiceStyle; errors.push('invalid voiceStyle') }
  if (typeof merged.voiceRate !== 'number' || merged.voiceRate < 50 || merged.voiceRate > 300) { merged.voiceRate = DEFAULT_SETTINGS.voiceRate; errors.push('voiceRate must be 50-300') }
  if (typeof merged.voiceVolume !== 'number' || merged.voiceVolume < 0 || merged.voiceVolume > 1) { merged.voiceVolume = DEFAULT_SETTINGS.voiceVolume; errors.push('voiceVolume must be 0.0-1.0') }
  if (typeof merged.voiceRecognition !== 'boolean') { merged.voiceRecognition = DEFAULT_SETTINGS.voiceRecognition; errors.push('voiceRecognition must be boolean') }
  if (typeof merged.theme !== 'string' || !['light', 'dark', 'auto'].includes(merged.theme)) { merged.theme = DEFAULT_SETTINGS.theme; errors.push('invalid theme') }
  if (typeof merged.accentColor !== 'string' || !(merged.accentColor in ACCENT_COLORS)) { merged.accentColor = DEFAULT_SETTINGS.accentColor; errors.push('invalid accentColor') }
  if (typeof merged.fontSize !== 'string' || !(merged.fontSize in FONT_SIZE_PX)) { merged.fontSize = DEFAULT_SETTINGS.fontSize; errors.push('invalid fontSize') }
  if (typeof merged.compactMode !== 'boolean') { merged.compactMode = DEFAULT_SETTINGS.compactMode; errors.push('compactMode must be boolean') }
  if (typeof merged.notificationsEnabled !== 'boolean') { merged.notificationsEnabled = DEFAULT_SETTINGS.notificationsEnabled; errors.push('notificationsEnabled must be boolean') }
  if (typeof merged.soundAlerts !== 'boolean') { merged.soundAlerts = DEFAULT_SETTINGS.soundAlerts; errors.push('soundAlerts must be boolean') }
  if (typeof merged.desktopNotifications !== 'boolean') { merged.desktopNotifications = DEFAULT_SETTINGS.desktopNotifications; errors.push('desktopNotifications must be boolean') }
  if (typeof merged.localProcessing !== 'boolean') { merged.localProcessing = DEFAULT_SETTINGS.localProcessing; errors.push('localProcessing must be boolean') }
  if (typeof merged.dataCollection !== 'boolean') { merged.dataCollection = DEFAULT_SETTINGS.dataCollection; errors.push('dataCollection must be boolean') }
  if (typeof merged.autoStart !== 'boolean') { merged.autoStart = DEFAULT_SETTINGS.autoStart; errors.push('autoStart must be boolean') }
  if (typeof merged.systemTray !== 'boolean') { merged.systemTray = DEFAULT_SETTINGS.systemTray; errors.push('systemTray must be boolean') }
  if (typeof merged.minimizeToTray !== 'boolean') { merged.minimizeToTray = DEFAULT_SETTINGS.minimizeToTray; errors.push('minimizeToTray must be boolean') }
  if (typeof merged.llmApiEndpoint !== 'string') { merged.llmApiEndpoint = DEFAULT_SETTINGS.llmApiEndpoint; errors.push('llmApiEndpoint must be string') }
  if (typeof merged.llmApiKey !== 'string') { merged.llmApiKey = DEFAULT_SETTINGS.llmApiKey; errors.push('llmApiKey must be string') }
  if (typeof merged.llmModel !== 'string') { merged.llmModel = DEFAULT_SETTINGS.llmModel; errors.push('llmModel must be string') }
  if (typeof merged.youtubeApiKey !== 'string') { merged.youtubeApiKey = DEFAULT_SETTINGS.youtubeApiKey; errors.push('youtubeApiKey must be string') }
  if (typeof merged.spotifyClientId !== 'string') { merged.spotifyClientId = DEFAULT_SETTINGS.spotifyClientId; errors.push('spotifyClientId must be string') }
  if (typeof merged.weatherApiKey !== 'string') { merged.weatherApiKey = DEFAULT_SETTINGS.weatherApiKey; errors.push('weatherApiKey must be string') }
  if (typeof merged.newsApiKey !== 'string') { merged.newsApiKey = DEFAULT_SETTINGS.newsApiKey; errors.push('newsApiKey must be string') }

  return { ok: errors.length === 0, settings: merged, errors }
}

export function mergeSettings(partial: Partial<SettingsSchema>): SettingsSchema {
  return { ...DEFAULT_SETTINGS, ...partial }
}

export function exportSettingsJson(settings: SettingsSchema): string {
  return JSON.stringify(
    {
      _meta: {
        app: 'ARVOS',
        version: '1.0',
        exportedAt: new Date().toISOString(),
      },
      settings,
    },
    null,
    2
  )
}

export function importSettingsJson(raw: string): { ok: boolean; settings: SettingsSchema | null; error: string | null } {
  try {
    const parsed = JSON.parse(raw)
    const obj = parsed && typeof parsed === 'object' && parsed.settings ? parsed.settings : parsed
    const { ok, settings, errors } = validateSettings(obj)
    if (!ok && errors.length > 0) {
      // We still use the merged/corrected settings but report the issues
      return { ok: true, settings, error: `Fixed ${errors.length} invalid field(s)` }
    }
    return { ok: true, settings, error: null }
  } catch (err) {
    return { ok: false, settings: null, error: err instanceof Error ? err.message : 'Parse error' }
  }
}
