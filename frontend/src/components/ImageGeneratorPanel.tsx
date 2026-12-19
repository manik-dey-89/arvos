'use client'

import { useState, useRef, useCallback, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  SparklesIcon,
  ArrowPathIcon,
  ArrowDownTrayIcon,
  XMarkIcon,
  PhotoIcon,
  PlusIcon,
  MinusIcon,
  CheckIcon,
  ExclamationCircleIcon,
  ClipboardDocumentIcon,
  ClockIcon,
} from '@heroicons/react/24/outline'

import { API_URL as API } from '@/lib/api'
import { logActivity } from './CommandHistory'

interface GeneratedImage {
  b64:             string
  url:             string
  size:            number
  source?:         string
  model?:          string
  is_placeholder?: boolean
}

interface ImageGeneratorPanelProps {
  conversationId: string | null
  initialPrompt?: string
  onImageGenerated?: (imageB64: string, prompt: string) => void
  onClose: () => void
}

const ASPECT_RATIOS = [
  { label: 'Square',       w: 512,  h: 512,  icon: '⬜' },
  { label: 'Portrait',     w: 512,  h: 768,  icon: '📱' },
  { label: 'Landscape',    w: 768,  h: 512,  icon: '🖥️' },
  { label: 'Wide',         w: 896,  h: 512,  icon: '🎬' },
  { label: 'HD Square',    w: 1024, h: 1024, icon: '🔲' },
  { label: 'HD Portrait',  w: 1024, h: 1536, icon: '📐' },
  { label: 'HD Landscape', w: 1536, h: 1024, icon: '🖼️' },
]

const STYLE_PRESETS = [
  { label: 'Photorealistic', suffix: 'photorealistic, 4k, ultra detailed, professional photography' },
  { label: 'Artistic',       suffix: 'digital art, concept art, vibrant colors, trending on artstation' },
  { label: 'Anime',          suffix: 'anime style, studio ghibli, beautiful anime art, detailed' },
  { label: 'Oil Painting',   suffix: 'oil painting, classical art, masterpiece, fine art' },
  { label: 'Sketch',         suffix: 'pencil sketch, detailed drawing, black and white, artistic' },
  { label: 'Fantasy',        suffix: 'fantasy art, magical, epic, cinematic lighting, 4k' },
  { label: 'Minimal',        suffix: 'minimalist, clean design, simple, vector style' },
  { label: 'None',           suffix: '' },
]

const QUICK_PROMPTS = [
  'A majestic mountain landscape at golden hour',
  'A futuristic city with flying cars at night',
  'A cute cat sitting in a cozy cafe',
  'An ancient temple surrounded by jungle',
  'A serene Japanese garden with cherry blossoms',
  'An astronaut floating in colorful nebula',
]

export function ImageGeneratorPanel({ conversationId, initialPrompt, onImageGenerated, onClose }: ImageGeneratorPanelProps) {
  const [prompt,         setPrompt]         = useState(initialPrompt || '')
  const [negativePrompt, setNegativePrompt] = useState('blurry, low quality, distorted, ugly, deformed')
  const [selectedRatio,  setSelectedRatio]  = useState(ASPECT_RATIOS[0])
  const [selectedStyle,  setSelectedStyle]  = useState(STYLE_PRESETS[0])
  const [numImages,      setNumImages]      = useState(1)
  const [generating,     setGenerating]     = useState(false)
  const [generatedImages, setGeneratedImages] = useState<GeneratedImage[]>([])
  const [error,          setError]          = useState<string | null>(null)
  const [enhancedPrompt, setEnhancedPrompt] = useState('')
  const [showNeg,        setShowNeg]        = useState(false)
  const [copied,         setCopied]         = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  interface ProviderStatus {
    cloudflare:   boolean
    pollinations: boolean
    stability_ai: boolean
    local:        boolean
  }
  interface HistoryRecord {
    id:          string
    prompt:      string
    width:       number
    height:      number
    style:       string
    provider:    string
    model:       string
    created_at:  string
    image_count: number
  }
  const [providers,     setProviders]     = useState<ProviderStatus | null>(null)
  const [showHistory,   setShowHistory]   = useState(false)
  const [history,       setHistory]       = useState<HistoryRecord[]>([])
  const [historyLoaded, setHistoryLoaded] = useState(false)

  useEffect(() => {
    const token = localStorage.getItem('arvos_token')
    const headers: Record<string, string> = {}
    if (token) headers['Authorization'] = `Bearer ${token}`
    fetch(`${API}/api/image-providers`, { headers })
      .then(r => r.json())
      .then((d: { providers?: ProviderStatus }) => setProviders(d.providers ?? null))
      .catch(() => {})
  }, [])

  const fetchHistory = useCallback(async () => {
    if (historyLoaded) return
    const token = localStorage.getItem('arvos_token')
    const headers: Record<string, string> = {}
    if (token) headers['Authorization'] = `Bearer ${token}`
    try {
      const r = await fetch(`${API}/api/image-history`, { headers })
      const d = (await r.json()) as { history?: HistoryRecord[] }
      setHistory((d.history ?? []).slice(0, 10))
      setHistoryLoaded(true)
    } catch { /* ignore */ }
  }, [historyLoaded])

  const generate = useCallback(async () => {
    if (!prompt.trim() || generating) return
    setGenerating(true)
    setError(null)
    setGeneratedImages([])
    setEnhancedPrompt('')

    const fullPrompt = selectedStyle.suffix
      ? `${prompt.trim()}, ${selectedStyle.suffix}`
      : prompt.trim()

    const token = localStorage.getItem('arvos_token')
    const headers: Record<string,string> = { 'Content-Type': 'application/json' }
    if (token) headers['Authorization'] = `Bearer ${token}`

    try {
      const res = await fetch(`${API}/api/generate-image`, {
        method:  'POST',
        headers,
        body: JSON.stringify({
          prompt:          prompt.trim(),
          negative_prompt: negativePrompt,
          width:           selectedRatio.w,
          height:          selectedRatio.h,
          num_images:      numImages,
          conversation_id: conversationId,
          style_suffix:    selectedStyle.suffix,
        }),
      })
      const data = await res.json()

      if (!res.ok) {
        setError(data.error || `HTTP ${res.status}`)
        logActivity('image', `Generate image: ${prompt.trim().slice(0, 80)}`, data.error || `HTTP ${res.status}`, 'browser', 0, false)
        return
      }

      setGeneratedImages(data.images || [])
      setEnhancedPrompt(data.enhanced_prompt || '')

      // Notify parent with first image
      if (data.images?.length > 0) {
        onImageGenerated?.(data.images[0].b64, prompt.trim())
      }

    if (data.errors?.length && !data.images?.length) {
        setError(`Generation failed — ${data.errors[0]}`)
        logActivity('image', `Generate image: ${prompt.trim().slice(0, 80)}`, `Generation failed — ${data.errors[0]}`, 'browser', 0, false)
      } else if (data.errors?.length) {
        // partial success
        setError(`${data.errors.length} image(s) failed, but ${data.images.length} succeeded`)
      }
    } catch (err) {
      const errMsg = err instanceof Error ? err.message : 'Network error — is the backend running?'
      setError(errMsg)
      logActivity('image', `Generate image: ${prompt.trim().slice(0, 80)}`, errMsg, 'browser', 0, false)
    } finally {
      setGenerating(false)
    }
  }, [prompt, negativePrompt, selectedRatio, numImages, conversationId, generating, onImageGenerated])

  const downloadImage = (img: GeneratedImage, idx: number) => {
    const a = document.createElement('a')
    a.href = img.url
    a.download = `arvos-gen-${Date.now()}-${idx + 1}.png`
    a.click()
  }

  const copyPrompt = () => {
    navigator.clipboard.writeText(prompt)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const providerLabel = (source: string | undefined): string => {
    switch (source) {
      case 'cloudflare':   return '☁️ Cloudflare FLUX'
      case 'pollinations': return '🌸 Pollinations'
      case 'stability':    return '🔷 Stability AI'
      case 'local':        return '🖼️ Local'
      default:             return '🤖 AI'
    }
  }

  return (
    <div className="flex flex-col h-full">
      {/* ── Header ──────────────────────────────────────────── */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-slate-700/50 flex-shrink-0">
        <div className="flex items-center gap-2">
          <SparklesIcon className="w-5 h-5 text-purple-400" />
          <h3 className="font-semibold text-white text-sm">AI Image Generator</h3>
          <span className="text-[10px] text-slate-500 px-2 py-0.5 rounded-full bg-slate-700/50">
            FLUX · Multi-Provider
          </span>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={() => { setShowHistory(v => !v); if (!historyLoaded) fetchHistory() }}
            className="p-1.5 hover:bg-slate-700/50 rounded-lg text-slate-400 hover:text-white transition-colors"
            title="Generation history"
          >
            <ClockIcon className="w-4 h-4" />
          </button>
          <button onClick={onClose} className="p-1.5 hover:bg-slate-700/50 rounded-lg text-slate-400 hover:text-white transition-colors">
            <XMarkIcon className="w-4 h-4" />
          </button>
        </div>
      </div>

      {providers && (
        <div className="flex items-center gap-3 px-4 py-2 border-b border-slate-700/30 flex-shrink-0">
          <span className="text-[10px] text-slate-500">Providers:</span>
          {([
            { key: 'cloudflare'   as keyof ProviderStatus, label: 'Cloudflare' },
            { key: 'pollinations' as keyof ProviderStatus, label: 'Pollinations' },
            { key: 'stability_ai' as keyof ProviderStatus, label: 'Stability AI' },
            { key: 'local'        as keyof ProviderStatus, label: 'Local' },
          ]).map(p => (
            <div key={p.key} className="flex items-center gap-1">
              <span className={`w-1.5 h-1.5 rounded-full ${providers[p.key] ? 'bg-green-400' : 'bg-slate-600'}`} />
              <span className="text-[10px] text-slate-400">{p.label}</span>
            </div>
          ))}
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-4 space-y-4">

        {/* ── History panel ───────────────────────────────── */}
        {showHistory && (
          <div className="bg-slate-800/40 rounded-xl border border-slate-700/40 p-3">
            <h4 className="text-xs text-slate-400 font-medium mb-2">Recent Generations</h4>
            {history.length === 0 ? (
              <p className="text-xs text-slate-500">No history yet.</p>
            ) : (
              <div className="space-y-2">
                {history.map(h => (
                  <div key={h.id} className="text-xs text-slate-300 border-b border-slate-700/30 pb-2 last:border-0">
                    <p className="truncate font-medium">{h.prompt}</p>
                    <p className="text-slate-500 mt-0.5">{h.provider} · {h.width}×{h.height} · {new Date(h.created_at).toLocaleDateString()}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* ── Prompt ──────────────────────────────────────── */}
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label className="text-xs text-slate-400 font-medium">Prompt</label>
            <button onClick={copyPrompt} className="flex items-center gap-1 text-[10px] text-slate-500 hover:text-slate-300 transition-colors">
              {copied ? <CheckIcon className="w-3 h-3 text-green-400" /> : <ClipboardDocumentIcon className="w-3 h-3" />}
              {copied ? 'Copied!' : 'Copy'}
            </button>
          </div>
          <textarea ref={textareaRef} value={prompt} onChange={e => setPrompt(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter' && e.ctrlKey) generate() }}
            placeholder="Describe the image you want to generate… (Ctrl+Enter to generate)"
            rows={3}
            className="w-full px-3 py-2.5 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500 placeholder-slate-500 resize-none"
          />
          {/* Quick prompts */}
          <div className="flex flex-wrap gap-1.5 mt-2">
            {QUICK_PROMPTS.map((q, i) => (
              <button key={i} onClick={() => setPrompt(q)}
                className="text-[10px] px-2 py-1 bg-slate-800/50 hover:bg-slate-700/50 border border-slate-700/40 hover:border-purple-500/40 rounded-lg text-slate-400 hover:text-slate-200 transition-all">
                {q.length > 30 ? q.slice(0, 30) + '…' : q}
              </button>
            ))}
          </div>
        </div>

        {/* ── Style presets ────────────────────────────────── */}
        <div>
          <label className="text-xs text-slate-400 font-medium mb-1.5 block">Style</label>
          <div className="flex flex-wrap gap-1.5">
            {STYLE_PRESETS.map(s => (
              <button key={s.label} onClick={() => setSelectedStyle(s)}
                className={`px-2.5 py-1.5 text-xs rounded-lg font-medium transition-all ${
                  selectedStyle.label === s.label
                    ? 'bg-purple-600/30 text-purple-300 border border-purple-500/40'
                    : 'text-slate-400 hover:text-white bg-slate-800/50 hover:bg-slate-700/50 border border-transparent'
                }`}>
                {s.label}
              </button>
            ))}
          </div>
        </div>

        {/* ── Aspect ratio ─────────────────────────────────── */}
        <div>
          <label className="text-xs text-slate-400 font-medium mb-1.5 block">Aspect Ratio</label>
          <div className="grid grid-cols-4 gap-2">
            {ASPECT_RATIOS.map(r => (
              <button key={r.label} onClick={() => setSelectedRatio(r)}
                className={`flex flex-col items-center gap-1 py-2 rounded-xl text-xs font-medium transition-all border ${
                  selectedRatio.label === r.label
                    ? 'bg-indigo-600/20 text-indigo-300 border-indigo-500/40'
                    : 'text-slate-400 hover:text-white bg-slate-800/50 hover:bg-slate-700/50 border-transparent'
                }`}>
                <span className="text-base">{r.icon}</span>
                <span>{r.label}</span>
                <span className="text-[9px] text-slate-600">{r.w}×{r.h}</span>
              </button>
            ))}
          </div>
        </div>

        {/* ── Number of images ─────────────────────────────── */}
        <div>
          <label className="text-xs text-slate-400 font-medium mb-1.5 block">
            Number of Images: {numImages}
          </label>
          <div className="flex items-center gap-3">
            <button onClick={() => setNumImages(n => Math.max(1, n - 1))}
              className="w-8 h-8 flex items-center justify-center bg-slate-700/50 hover:bg-slate-600/50 rounded-lg text-slate-300 transition-colors">
              <MinusIcon className="w-4 h-4" />
            </button>
            <div className="flex-1 flex gap-2">
              {[1, 2, 3, 4].map(n => (
                <button key={n} onClick={() => setNumImages(n)}
                  className={`flex-1 py-1.5 rounded-lg text-xs font-medium transition-all ${
                    numImages === n ? 'bg-indigo-600/30 text-indigo-300 border border-indigo-500/40' : 'bg-slate-800/50 text-slate-400 hover:text-white'
                  }`}>{n}</button>
              ))}
            </div>
            <button onClick={() => setNumImages(n => Math.min(4, n + 1))}
              className="w-8 h-8 flex items-center justify-center bg-slate-700/50 hover:bg-slate-600/50 rounded-lg text-slate-300 transition-colors">
              <PlusIcon className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* ── Negative prompt toggle ───────────────────────── */}
        <div>
          <button onClick={() => setShowNeg(v => !v)}
            className="text-xs text-slate-500 hover:text-slate-300 transition-colors flex items-center gap-1">
            {showNeg ? '▼' : '▶'} Negative prompt (what to avoid)
          </button>
          <AnimatePresence>
            {showNeg && (
              <motion.div initial={{ height:0,opacity:0 }} animate={{ height:'auto',opacity:1 }} exit={{ height:0,opacity:0 }} className="overflow-hidden">
                <textarea value={negativePrompt} onChange={e => setNegativePrompt(e.target.value)}
                  rows={2}
                  className="w-full mt-2 px-3 py-2 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-purple-500 placeholder-slate-500 resize-none"
                />
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        {/* ── Error ───────────────────────────────────────── */}
        {error && (
          <div className="flex items-start gap-2 px-3 py-2.5 bg-red-600/15 border border-red-500/30 rounded-xl text-red-400 text-xs">
            <ExclamationCircleIcon className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <div>
              <p>{error}</p>
              <p className="text-red-500/70 mt-0.5 text-[10px]">
                {error.includes('failed') ? 'Retrying with a different model may help.' : 'Check your internet connection and try again.'}
              </p>
            </div>
          </div>
        )}

        {/* ── Generate button ──────────────────────────────── */}
        <button onClick={generate} disabled={!prompt.trim() || generating}
          className={`w-full py-3 rounded-xl font-semibold text-sm transition-all flex items-center justify-center gap-2 ${
            !prompt.trim() || generating
              ? 'bg-slate-700/50 text-slate-500 cursor-not-allowed'
              : 'bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white shadow-lg shadow-purple-500/20'
          }`}
        >
          {generating ? (
            <><ArrowPathIcon className="w-4 h-4 animate-spin" />Generating image{numImages > 1 ? 's' : ''}…</>
          ) : (
            <><SparklesIcon className="w-4 h-4" />Generate {numImages > 1 ? `${numImages} images` : 'Image'}</>
          )}
        </button>

        {/* ── Generating placeholder ───────────────────────── */}
        {generating && (
          <div className="grid grid-cols-2 gap-3">
            {Array.from({ length: numImages }).map((_, i) => (
              <div key={i} className="aspect-square bg-slate-800/50 rounded-xl flex items-center justify-center border border-slate-700/40">
                <div className="text-center space-y-2">
                  <div className="w-8 h-8 border-2 border-purple-500/30 border-t-purple-500 rounded-full animate-spin mx-auto" />
                  <p className="text-[10px] text-slate-500">Generating…</p>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* ── Results ─────────────────────────────────────── */}
        <AnimatePresence>
          {generatedImages.length > 0 && !generating && (
            <motion.div initial={{ opacity:0,y:8 }} animate={{ opacity:1,y:0 }} className="space-y-3">
              {enhancedPrompt && enhancedPrompt !== prompt && (
                <p className="text-[10px] text-slate-500">
                  <span className="text-slate-600">Enhanced prompt:</span> {enhancedPrompt}
                </p>
              )}
              {generatedImages.some(img => img.is_placeholder) && (
                <div className="flex items-start gap-2 px-3 py-2 bg-amber-900/30 border border-amber-600/40 rounded-lg text-xs text-amber-300">
                  <ExclamationCircleIcon className="w-4 h-4 flex-shrink-0 mt-0.5" />
                  <span>⚠️ All AI providers unavailable — showing placeholder. Configure API keys in backend/.env.</span>
                </div>
              )}
              <div className={`grid gap-3 ${generatedImages.length > 1 ? 'grid-cols-2' : 'grid-cols-1'}`}>
                {generatedImages.map((img, i) => (
                  <motion.div key={i} initial={{ opacity:0,scale:0.95 }} animate={{ opacity:1,scale:1 }}
                    transition={{ delay: i * 0.1 }}
                    className="relative group rounded-xl overflow-hidden bg-slate-900"
                  >
                    <img src={img.url} alt={`Generated ${i+1}`}
                      className="w-full object-contain max-h-80" />
                    {/* Overlay actions */}
                    <div className="absolute inset-0 bg-black/60 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center gap-3">
                      <button onClick={() => downloadImage(img, i)}
                        className="flex items-center gap-1.5 px-3 py-2 bg-white/90 hover:bg-white rounded-lg text-black text-xs font-medium transition-colors">
                        <ArrowDownTrayIcon className="w-3.5 h-3.5" /> Download
                      </button>
                      <button onClick={generate}
                        className="flex items-center gap-1.5 px-3 py-2 bg-purple-600/90 hover:bg-purple-600 rounded-lg text-white text-xs font-medium transition-colors">
                        <ArrowPathIcon className="w-3.5 h-3.5" /> Regenerate
                      </button>
                    </div>
                    {img.source && (
                      <div className="absolute bottom-2 left-2 bg-black/60 backdrop-blur-sm rounded-md px-2 py-0.5 text-[10px] text-white">
                        {providerLabel(img.source)}
                      </div>
                    )}
                    <div className="absolute bottom-2 right-2 text-[9px] text-white/50 bg-black/40 px-1.5 py-0.5 rounded">
                      {selectedRatio.w}×{selectedRatio.h}
                    </div>
                  </motion.div>
                ))}
              </div>
              {/* Bulk actions */}
              <div className="flex gap-2">
                {generatedImages.map((img, i) => (
                  <button key={i} onClick={() => downloadImage(img, i)}
                    className="flex items-center gap-1.5 px-3 py-2 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg text-xs text-slate-300 transition-colors">
                    <ArrowDownTrayIcon className="w-3.5 h-3.5" /> Save {i+1}
                  </button>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}
