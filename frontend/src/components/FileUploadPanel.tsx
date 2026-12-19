'use client'

import { useState, useRef, useCallback, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  DocumentIcon,
  PhotoIcon,
  MusicalNoteIcon,
  VideoCameraIcon,
  TableCellsIcon,
  PresentationChartBarIcon,
  DocumentTextIcon,
  XMarkIcon,
  ArrowUpTrayIcon,
  CheckCircleIcon,
  ExclamationCircleIcon,
  ArrowPathIcon,
  ArrowDownTrayIcon,
  SparklesIcon,
  EyeIcon,
} from '@heroicons/react/24/outline'

import { API_URL as API } from '@/lib/api'

export type FileType = 'image' | 'pdf' | 'doc' | 'ppt' | 'xls' | 'txt' | 'audio' | 'video'

interface UploadedFile {
  id: string
  file: File
  type: FileType
  status: 'pending' | 'uploading' | 'done' | 'error'
  progress: number
  analysis?: string
  preview?: string    // data URL for images
  imageB64?: string
  metadata?: Record<string, any>
  error?: string
}

interface FileUploadPanelProps {
  conversationId: string | null
  onAnalysisComplete?: (fileId: string, analysis: string, imageB64?: string) => void
  onConversationCreated?: (convId: string) => void
  onClose: () => void
}

const FILE_CONFIGS: Record<FileType, { label: string; icon: any; color: string; accept: string[] }> = {
  image: { label: 'Image',       icon: PhotoIcon,                  color: '#3b82f6', accept: ['.jpg','.jpeg','.png','.gif','.webp','.bmp','.tiff'] },
  pdf:   { label: 'PDF',         icon: DocumentIcon,               color: '#ef4444', accept: ['.pdf'] },
  doc:   { label: 'Word',        icon: DocumentTextIcon,           color: '#2563eb', accept: ['.doc','.docx'] },
  ppt:   { label: 'PowerPoint',  icon: PresentationChartBarIcon,   color: '#ea580c', accept: ['.ppt','.pptx'] },
  xls:   { label: 'Spreadsheet', icon: TableCellsIcon,             color: '#16a34a', accept: ['.xls','.xlsx','.csv'] },
  txt:   { label: 'Text/Code',   icon: DocumentTextIcon,           color: '#7c3aed', accept: ['.txt','.md','.json','.xml','.yaml','.py','.ts','.js','.html','.css','.log'] },
  audio: { label: 'Audio',       icon: MusicalNoteIcon,            color: '#db2777', accept: ['.mp3','.wav','.ogg','.m4a','.flac','.aac'] },
  video: { label: 'Video',       icon: VideoCameraIcon,            color: '#0891b2', accept: ['.mp4','.mov','.avi','.mkv','.webm'] },
}

const ALL_ACCEPT = Object.values(FILE_CONFIGS).flatMap(c => c.accept).join(',')

function detectFileType(file: File): FileType {
  const ext = file.name.split('.').pop()?.toLowerCase() || ''
  for (const [type, cfg] of Object.entries(FILE_CONFIGS)) {
    if (cfg.accept.some(a => a.slice(1) === ext)) return type as FileType
  }
  if (file.type.startsWith('image/')) return 'image'
  if (file.type.startsWith('audio/')) return 'audio'
  if (file.type.startsWith('video/')) return 'video'
  return 'txt'
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes}B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`
  return `${(bytes / 1024 / 1024).toFixed(1)}MB`
}

export function FileUploadPanel({ conversationId, onAnalysisComplete, onConversationCreated, onClose }: FileUploadPanelProps) {
  const [files, setFiles]       = useState<UploadedFile[]>([])
  const [dragging, setDragging] = useState(false)
  const [question, setQuestion] = useState('')
  const [previewFile, setPreviewFile] = useState<UploadedFile | null>(null)
  const dropRef  = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  // ── Add files ─────────────────────────────────────────────────
  const addFiles = useCallback((rawFiles: FileList | File[]) => {
    const arr = Array.from(rawFiles).slice(0, 5)
    const newEntries: UploadedFile[] = arr.map(f => {
      const type = detectFileType(f)
      const entry: UploadedFile = {
        id:       `${Date.now()}-${Math.random().toString(36).slice(2)}`,
        file:     f,
        type,
        status:   'pending',
        progress: 0,
      }
      if (type === 'image') {
        const reader = new FileReader()
        reader.onload = ev => setFiles(prev =>
          prev.map(x => x.id === entry.id ? { ...x, preview: ev.target?.result as string } : x)
        )
        reader.readAsDataURL(f)
      }
      return entry
    })
    setFiles(prev => [...prev, ...newEntries])
  }, [])

  // ── Drag and drop ──────────────────────────────────────────────
  const onDragOver = useCallback((e: React.DragEvent) => { e.preventDefault(); setDragging(true) }, [])
  const onDragLeave = useCallback(() => setDragging(false), [])
  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault(); setDragging(false)
    if (e.dataTransfer.files.length) addFiles(e.dataTransfer.files)
  }, [addFiles])

  const removeFile = (id: string) => setFiles(prev => prev.filter(f => f.id !== id))

  // ── Upload all pending files ───────────────────────────────────
  const uploadAll = async () => {
    const pending = files.filter(f => f.status === 'pending')
    if (!pending.length) return

    // Adopt the conversation the backend created when this scan happened
    // before any chat message was sent, so later uploads reuse it.
    let activeConv = conversationId

    for (const uf of pending) {
      setFiles(prev => prev.map(f => f.id === uf.id ? { ...f, status: 'uploading', progress: 20 } : f))

      const fd = new FormData()
      fd.append('file', uf.file)
      if (question.trim()) fd.append('question', question.trim())
      if (activeConv)     fd.append('conversation_id', activeConv)

      const token = localStorage.getItem('arvos_token')
      const headers: Record<string,string> = {}
      if (token) headers['Authorization'] = `Bearer ${token}`

      try {
        setFiles(prev => prev.map(f => f.id === uf.id ? { ...f, progress: 50 } : f))

        const res  = await fetch(`${API}/api/upload-file`, { method: 'POST', body: fd, headers })
        const data = await res.json()

        if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`)

        const result = data.results?.[0]
        if (!result) throw new Error('No result returned')
        if (result.error) throw new Error(result.error)

        setFiles(prev => prev.map(f => f.id === uf.id ? {
          ...f,
          status:   'done',
          progress: 100,
          analysis: result.analysis,
          preview:  f.preview || (result.image_preview ? result.image_preview : undefined),
          imageB64: result.image_b64,
          metadata: result.metadata,
        } : f))

        if (data.conversation_id && !activeConv) {
          activeConv = data.conversation_id
          onConversationCreated?.(data.conversation_id)
        }

        onAnalysisComplete?.(uf.id, result.analysis, result.image_b64)
      } catch (err: any) {
        setFiles(prev => prev.map(f => f.id === uf.id ? { ...f, status: 'error', progress: 0, error: err.message } : f))
      }
    }
  }

  const hasPending = files.some(f => f.status === 'pending')
  const allDone    = files.length > 0 && files.every(f => f.status === 'done' || f.status === 'error')

  return (
    <div className="flex flex-col h-full">
      {/* ── Header ──────────────────────────────────────────── */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-slate-700/50 flex-shrink-0">
        <div className="flex items-center gap-2">
          <ArrowUpTrayIcon className="w-5 h-5 text-indigo-400" />
          <h3 className="font-semibold text-white text-sm">Upload & Analyse Files</h3>
          <span className="text-[10px] text-slate-500">up to 5 files · 50MB each</span>
        </div>
        <button onClick={onClose} className="p-1.5 hover:bg-slate-700/50 rounded-lg text-slate-400 hover:text-white transition-colors">
          <XMarkIcon className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* ── Supported types ─────────────────────────────── */}
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(FILE_CONFIGS).map(([type, cfg]) => {
            const Icon = cfg.icon
            return (
              <div key={type} className="flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-800/50 text-[11px]"
                style={{ color: cfg.color }}>
                <Icon className="w-3 h-3" />{cfg.label}
              </div>
            )
          })}
        </div>

        {/* ── Drop zone ───────────────────────────────────── */}
        <div ref={dropRef} onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop}
          onClick={() => inputRef.current?.click()}
          className={`border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer transition-all ${
            dragging ? 'border-indigo-500 bg-indigo-500/10' : 'border-slate-700/50 hover:border-slate-500/60 hover:bg-slate-800/30'
          }`}
        >
          <input ref={inputRef} type="file" accept={ALL_ACCEPT} multiple
            className="hidden" onChange={e => e.target.files && addFiles(e.target.files)} />
          <ArrowUpTrayIcon className="w-10 h-10 mx-auto text-slate-500 mb-3" />
          <p className="text-slate-300 text-sm font-medium">
            {dragging ? 'Drop files here' : 'Click or drag & drop files'}
          </p>
          <p className="text-slate-500 text-xs mt-1">
            Images · PDFs · Word · PowerPoint · Excel · Text · Audio · Video
          </p>
        </div>

        {/* ── Question input ──────────────────────────────── */}
        {files.length > 0 && (
          <div>
            <label className="text-xs text-slate-400 mb-1 block">
              Ask a question about the file(s) (optional)
            </label>
            <input value={question} onChange={e => setQuestion(e.target.value)}
              placeholder="e.g. Summarize this, What are the key points?, Translate this…"
              className="w-full px-3 py-2 bg-slate-800/60 border border-slate-700/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 placeholder-slate-500"
            />
          </div>
        )}

        {/* ── File list ───────────────────────────────────── */}
        <AnimatePresence initial={false}>
          {files.map(uf => {
            const cfg  = FILE_CONFIGS[uf.type]
            const Icon = cfg.icon
            return (
              <motion.div key={uf.id} initial={{ opacity:0,y:8 }} animate={{ opacity:1,y:0 }} exit={{ opacity:0,y:-4 }}
                className="glass-morphism rounded-xl overflow-hidden"
              >
                {/* File header */}
                <div className="flex items-center gap-3 p-3">
                  {uf.preview ? (
                    <img src={uf.preview} alt="" className="w-10 h-10 rounded-lg object-cover flex-shrink-0 bg-slate-800" />
                  ) : (
                    <div className="w-10 h-10 rounded-lg flex items-center justify-center flex-shrink-0"
                      style={{ background: cfg.color + '20' }}>
                      <Icon className="w-5 h-5" style={{ color: cfg.color }} />
                    </div>
                  )}
                  <div className="flex-1 min-w-0">
                    <p className="text-sm text-white font-medium truncate">{uf.file.name}</p>
                    <p className="text-xs text-slate-500">
                      {cfg.label} · {formatSize(uf.file.size)}
                      {uf.metadata && Object.keys(uf.metadata).length > 0 && (
                        <span className="ml-2 text-slate-600">
                          {Object.entries(uf.metadata).map(([k,v]) => `${k}: ${v}`).join(' · ')}
                        </span>
                      )}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    {uf.status === 'done' && <CheckCircleIcon className="w-5 h-5 text-green-400" />}
                    {uf.status === 'error' && <ExclamationCircleIcon className="w-5 h-5 text-red-400" />}
                    {uf.status === 'uploading' && <ArrowPathIcon className="w-5 h-5 text-purple-400 animate-spin" />}
                    {uf.status === 'done' && uf.analysis && (
                      <button onClick={() => setPreviewFile(uf)}
                        className="p-1 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg text-slate-400 hover:text-white transition-colors">
                        <EyeIcon className="w-4 h-4" />
                      </button>
                    )}
                    {(uf.status === 'pending' || uf.status === 'error') && (
                      <button onClick={() => removeFile(uf.id)}
                        className="p-1 hover:bg-red-600/20 rounded-lg text-slate-500 hover:text-red-400 transition-colors">
                        <XMarkIcon className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                </div>

                {/* Progress bar */}
                {uf.status === 'uploading' && (
                  <div className="px-3 pb-2">
                    <div className="w-full bg-slate-700/50 rounded-full h-1.5">
                      <motion.div className="h-1.5 rounded-full bg-gradient-to-r from-indigo-500 to-purple-500"
                        initial={{ width: 0 }} animate={{ width: `${uf.progress}%` }} transition={{ duration: 0.4 }} />
                    </div>
                    <p className="text-[10px] text-slate-500 mt-1">Analysing…</p>
                  </div>
                )}

                {/* Error */}
                {uf.status === 'error' && uf.error && (
                  <div className="px-3 pb-3">
                    <p className="text-xs text-red-400">{uf.error}</p>
                  </div>
                )}

                {/* Analysis preview */}
                {uf.status === 'done' && uf.analysis && (
                  <div className="px-3 pb-3 border-t border-slate-700/30 pt-2 mt-1">
                    <p className="text-[11px] text-slate-400 font-medium mb-1 flex items-center gap-1">
                      <SparklesIcon className="w-3 h-3 text-purple-400" /> AI Analysis
                    </p>
                    <p className="text-xs text-slate-300 line-clamp-3 leading-relaxed">{uf.analysis}</p>
                  </div>
                )}
              </motion.div>
            )
          })}
        </AnimatePresence>
      </div>

      {/* ── Action bar ──────────────────────────────────────── */}
      {files.length > 0 && (
        <div className="flex-shrink-0 px-4 py-3 border-t border-slate-700/50 flex items-center gap-2">
          {hasPending && (
            <button onClick={uploadAll}
              className="flex-1 flex items-center justify-center gap-2 py-2.5 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 rounded-xl text-white text-sm font-semibold transition-all"
            >
              <SparklesIcon className="w-4 h-4" />
              Analyse {files.filter(f=>f.status==='pending').length} file{files.filter(f=>f.status==='pending').length > 1 ? 's' : ''}
            </button>
          )}
          {allDone && (
            <button onClick={onClose}
              className="flex-1 flex items-center justify-center gap-2 py-2.5 bg-green-600/20 hover:bg-green-600/30 border border-green-500/30 rounded-xl text-green-300 text-sm font-medium transition-all"
            >
              <CheckCircleIcon className="w-4 h-4" /> Done — View in Chat
            </button>
          )}
          <button onClick={() => setFiles([])}
            className="px-3 py-2.5 bg-slate-700/50 hover:bg-slate-600/50 rounded-xl text-slate-400 text-xs transition-all">
            Clear
          </button>
        </div>
      )}

      {/* ── Full analysis preview modal ──────────────────── */}
      <AnimatePresence>
        {previewFile && (
          <motion.div initial={{ opacity:0 }} animate={{ opacity:1 }} exit={{ opacity:0 }}
            className="absolute inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4"
            onClick={() => setPreviewFile(null)}
          >
            <motion.div initial={{ scale:0.95 }} animate={{ scale:1 }} exit={{ scale:0.95 }}
              onClick={e => e.stopPropagation()}
              className="glass-morphism rounded-2xl w-full max-w-lg max-h-[80vh] flex flex-col"
            >
              <div className="flex items-center justify-between px-4 py-3 border-b border-slate-700/50">
                <p className="font-semibold text-white text-sm">{previewFile.file.name}</p>
                <button onClick={() => setPreviewFile(null)} className="p-1 text-slate-400 hover:text-white">
                  <XMarkIcon className="w-4 h-4" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto p-4 space-y-3">
                {previewFile.preview && (
                  <img src={previewFile.preview} alt="" className="max-h-48 mx-auto rounded-xl object-contain" />
                )}
                <div>
                  <p className="text-xs font-semibold text-purple-400 uppercase tracking-wide mb-2">AI Analysis</p>
                  <p className="text-sm text-slate-200 leading-relaxed whitespace-pre-wrap">{previewFile.analysis}</p>
                </div>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
