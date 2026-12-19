'use client'

import { useState, useCallback } from 'react'
import { useDropzone } from 'react-dropzone'
import {
  DocumentArrowUpIcon,
  DocumentTextIcon,
  PhotoIcon,
  TableCellsIcon,
  XMarkIcon,
  EyeIcon,
  ClipboardDocumentIcon,
  ArrowDownTrayIcon,
  SparklesIcon,
  InformationCircleIcon,
  ExclamationCircleIcon
} from '@heroicons/react/24/outline'
import { motion, AnimatePresence } from 'framer-motion'

interface ScannedFile {
  id: string
  name: string
  mimeType: string
  size: number
  charCount: number
  wordCount: number
  extractedText: string
  summary: string
  metadata: Record<string, any>
  extractedAt: Date
  error?: string
}

interface FileScannerProps {
  addNotification: (message: string) => void
}

import { API_URL as API_BASE, authHeaders } from '@/lib/api'
import { logActivity } from './CommandHistory'

const MIME_META: Record<string, { icon: any; color: string; label: string }> = {
  'text/plain': { icon: DocumentTextIcon, color: 'text-blue-400', label: 'Text' },
  'application/pdf': { icon: DocumentTextIcon, color: 'text-red-400', label: 'PDF' },
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': { icon: DocumentTextIcon, color: 'text-blue-500', label: 'Word' },
  'application/msword': { icon: DocumentTextIcon, color: 'text-blue-500', label: 'Word' },
  'image/jpeg': { icon: PhotoIcon, color: 'text-green-400', label: 'Image' },
  'image/png': { icon: PhotoIcon, color: 'text-green-400', label: 'Image' },
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': { icon: TableCellsIcon, color: 'text-green-500', label: 'Excel' },
  'application/vnd.ms-excel': { icon: TableCellsIcon, color: 'text-green-500', label: 'Excel' },
}

function formatSize(bytes: number) {
  if (bytes === 0) return '0 B'
  const k = 1024, sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return `${(bytes / k ** i).toFixed(1)} ${sizes[i]}`
}

export function FileScanner({ addNotification }: FileScannerProps) {
  const [scannedFiles, setScannedFiles] = useState<ScannedFile[]>([])
  const [isScanning, setIsScanning] = useState(false)
  const [scanProgress, setScanProgress] = useState(0)
  const [scanStep, setScanStep] = useState('')
  const [selectedFile, setSelectedFile] = useState<ScannedFile | null>(null)
  const [activeView, setActiveView] = useState<'text' | 'summary'>('summary')

  const onDrop = useCallback((acceptedFiles: File[]) => {
    // Process sequentially so progress bar is readable
    acceptedFiles.reduce((promise, file) => promise.then(() => scanFile(file)), Promise.resolve())
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'text/plain': ['.txt'],
      'application/pdf': ['.pdf'],
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
      'application/msword': ['.doc'],
      'image/jpeg': ['.jpg', '.jpeg'],
      'image/png': ['.png'],
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'application/vnd.ms-excel': ['.xls'],
    },
    multiple: true,
  })

  const scanFile = async (file: File): Promise<void> => {
    setIsScanning(true)
    setScanProgress(10)
    setScanStep(`Uploading ${file.name}…`)
    addNotification(`Scanning ${file.name}…`)

    const formData = new FormData()
    formData.append('file', file)

    try {
      setScanProgress(30)
      setScanStep('Extracting text content…')

      const res = await fetch(`${API_BASE}/api/files/scan`, {
        method: 'POST',
        headers: authHeaders(),
        body: formData,
      })

      setScanProgress(70)
      setScanStep('Generating AI summary…')

      const data = await res.json()

      if (!res.ok) {
        // Still store the file entry with an error message
        const errFile: ScannedFile = {
          id: Date.now().toString(),
          name: file.name,
          mimeType: file.type,
          size: file.size,
          charCount: 0,
          wordCount: 0,
          extractedText: '',
          summary: '',
          metadata: {},
          extractedAt: new Date(),
          error: data.error || `Server error ${res.status}`,
        }
        setScannedFiles(prev => [errFile, ...prev])
        addNotification(`❌ Failed to scan ${file.name}: ${errFile.error}`)
        logActivity('file', `File scan: ${file.name}`, errFile.error!, 'browser', 0, false)
        return
      }

      setScanProgress(95)
      setScanStep('Done!')

      const scanned: ScannedFile = {
        id: Date.now().toString(),
        name: file.name,
        mimeType: data.mime_type || file.type,
        size: file.size,
        charCount: data.char_count || 0,
        wordCount: data.word_count || 0,
        extractedText: data.extracted_text || '',
        summary: data.summary || '',
        metadata: data.metadata || {},
        extractedAt: new Date(),
      }

      setScannedFiles(prev => [scanned, ...prev])
      setSelectedFile(scanned)
      addNotification(`✅ Scanned ${file.name} — ${data.word_count} words`)
    } catch (err) {
      const errFile: ScannedFile = {
        id: Date.now().toString(),
        name: file.name,
        mimeType: file.type,
        size: file.size,
        charCount: 0,
        wordCount: 0,
        extractedText: '',
        summary: '',
        metadata: {},
        extractedAt: new Date(),
        error: 'Backend unreachable. Make sure the backend server is running.',
      }
      setScannedFiles(prev => [errFile, ...prev])
      addNotification(`❌ Backend unreachable for ${file.name}`)
      logActivity('file', `File scan: ${file.name}`, 'Backend unreachable', 'browser', 0, false)
    } finally {
      setScanProgress(100)
      setTimeout(() => {
        setIsScanning(false)
        setScanProgress(0)
        setScanStep('')
      }, 500)
    }
  }

  const deleteScannedFile = (id: string) => {
    setScannedFiles(prev => prev.filter(f => f.id !== id))
    if (selectedFile?.id === id) setSelectedFile(null)
    addNotification('File removed from scan history')
  }

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text)
    addNotification('Copied to clipboard')
  }

  const exportContent = (file: ScannedFile) => {
    const blob = new Blob([
      `FILE: ${file.name}\nSCAN DATE: ${file.extractedAt.toLocaleString()}\n`,
      `WORDS: ${file.wordCount}  CHARS: ${file.charCount}\n`,
      `\n========== AI SUMMARY ==========\n${file.summary}\n`,
      `\n========== EXTRACTED TEXT ==========\n${file.extractedText}`
    ], { type: 'text/plain' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `scan-${file.name.replace(/\.[^/.]+$/, '')}.txt`
    a.click()
    URL.revokeObjectURL(url)
    addNotification(`Exported scan results for ${file.name}`)
  }

  const getFileIcon = (mimeType: string) => {
    const meta = MIME_META[mimeType]
    const Icon = meta?.icon ?? DocumentTextIcon
    const color = meta?.color ?? 'text-slate-400'
    return <Icon className={`w-7 h-7 ${color}`} />
  }

  return (
    <div className="h-full flex flex-col space-y-4">
      {/* Drop Zone */}
      <div className="glass-morphism p-6 rounded-xl">
        <h3 className="text-lg font-semibold mb-3 text-aurora-cyan">Smart File Scanner</h3>
        <p className="text-xs text-slate-400 mb-4">
          Drop files to extract their actual content and generate an AI-powered summary. Supports PDF, DOCX, TXT, XLSX.
        </p>

        <div
          {...getRootProps()}
          className={`border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-all ${
            isDragActive
              ? 'border-aurora-cyan bg-aurora-cyan/10'
              : 'border-white/10 hover:border-aurora-cyan/40 bg-white/3 hover:bg-white/5'
          }`}
        >
          <input {...getInputProps()} />
          <DocumentArrowUpIcon className="w-14 h-14 text-aurora-cyan mx-auto mb-3" />
          {isDragActive ? (
            <p className="text-aurora-cyan font-semibold">Drop to scan…</p>
          ) : (
            <>
              <p className="text-slate-300 font-semibold mb-1">Drag & drop files, or click to select</p>
              <p className="text-slate-500 text-sm">TXT · PDF · DOCX · XLSX · JPG · PNG</p>
            </>
          )}
        </div>

        {/* Progress */}
        <AnimatePresence>
          {isScanning && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              className="mt-4"
            >
              <div className="flex justify-between text-sm mb-1.5">
                <span className="text-slate-300">{scanStep}</span>
                <span className="text-aurora-cyan">{scanProgress}%</span>
              </div>
              <div className="w-full bg-slate-700/50 rounded-full h-2">
                <motion.div
                  className="bg-gradient-to-r from-blue-500 to-purple-500 h-2 rounded-full"
                  animate={{ width: `${scanProgress}%` }}
                  transition={{ duration: 0.3 }}
                />
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Scanned Files + Content */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Files List */}
        <div className="glass-morphism p-5 rounded-xl overflow-hidden flex flex-col">
          <h4 className="font-semibold text-aurora-cyan mb-3 text-sm">Scanned Files ({scannedFiles.length})</h4>
          <div className="flex-1 space-y-2 overflow-y-auto">
            {scannedFiles.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-12 text-slate-500">
                <DocumentTextIcon className="w-12 h-12 mb-3 opacity-40" />
                <p className="text-sm">No files scanned yet</p>
                <p className="text-xs mt-1 opacity-70">Drop files above to get started</p>
              </div>
            ) : (
              scannedFiles.map(file => (
                <motion.div
                  key={file.id}
                  initial={{ opacity: 0, x: -15 }}
                  animate={{ opacity: 1, x: 0 }}
                  className={`p-3 rounded-lg cursor-pointer transition-all ${
                    selectedFile?.id === file.id
                      ? 'bg-aurora-cyan/10 ring-1 ring-aurora-cyan/40'
                      : 'bg-white/5 hover:bg-white/8'
                  }`}
                  onClick={() => setSelectedFile(file)}
                >
                  <div className="flex items-center gap-3">
                    <div className="flex-shrink-0">{getFileIcon(file.mimeType)}</div>
                    <div className="flex-1 min-w-0">
                      <p className="text-white text-sm font-medium truncate">{file.name}</p>
                      {file.error ? (
                        <p className="text-red-400 text-xs flex items-center gap-1 mt-0.5">
                          <ExclamationCircleIcon className="w-3 h-3" /> {file.error}
                        </p>
                      ) : (
                        <p className="text-slate-400 text-xs mt-0.5">
                          {file.wordCount.toLocaleString()} words · {formatSize(file.size)}
                        </p>
                      )}
                    </div>
                    <button
                      onClick={e => { e.stopPropagation(); deleteScannedFile(file.id) }}
                      className="p-1 hover:bg-red-600/20 rounded transition-colors flex-shrink-0"
                    >
                      <XMarkIcon className="w-4 h-4 text-red-400" />
                    </button>
                  </div>
                </motion.div>
              ))
            )}
          </div>
        </div>

        {/* Content Preview */}
        <div className="glass-morphism p-5 rounded-xl overflow-hidden flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h4 className="font-semibold text-aurora-cyan text-sm">Extracted Content</h4>
            {selectedFile && !selectedFile.error && (
              <div className="flex items-center gap-2">
                {/* Tab switcher */}
                <div className="flex rounded-lg overflow-hidden border border-slate-700/50">
                  <button
                    onClick={() => setActiveView('summary')}
                    className={`px-3 py-1 text-xs flex items-center gap-1 transition-colors ${
                      activeView === 'summary'
                        ? 'bg-purple-600/30 text-aurora-cyan'
                        : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    <SparklesIcon className="w-3 h-3" /> Summary
                  </button>
                  <button
                    onClick={() => setActiveView('text')}
                    className={`px-3 py-1 text-xs flex items-center gap-1 transition-colors ${
                      activeView === 'text'
                        ? 'bg-aurora-violet/15 text-purple-300'
                        : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    <DocumentTextIcon className="w-3 h-3" /> Raw Text
                  </button>
                </div>
                <button
                  onClick={() => copyToClipboard(activeView === 'summary' ? selectedFile.summary : selectedFile.extractedText)}
                  className="p-1.5 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg transition-colors"
                  title="Copy"
                >
                  <ClipboardDocumentIcon className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => exportContent(selectedFile)}
                  className="p-1.5 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg transition-colors"
                  title="Export"
                >
                  <ArrowDownTrayIcon className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>

          <div className="flex-1 bg-white/5 border border-aurora-cyan/10 rounded-lg p-4 overflow-y-auto min-h-0">
            {!selectedFile ? (
              <div className="flex flex-col items-center justify-center h-full text-slate-500">
                <EyeIcon className="w-12 h-12 mb-3 opacity-40" />
                <p className="text-sm">Select a scanned file to view its content</p>
              </div>
            ) : selectedFile.error ? (
              <div className="flex flex-col items-center justify-center h-full text-red-400">
                <ExclamationCircleIcon className="w-12 h-12 mb-3 opacity-60" />
                <p className="font-semibold mb-1">Scan failed</p>
                <p className="text-sm text-center text-red-300">{selectedFile.error}</p>
              </div>
            ) : (
              <div>
                {/* File metadata header */}
                <div className="flex items-center gap-3 mb-4 pb-3 border-b border-slate-700/50">
                  {getFileIcon(selectedFile.mimeType)}
                  <div>
                    <p className="font-medium text-white text-sm">{selectedFile.name}</p>
                    <p className="text-slate-400 text-xs">
                      {selectedFile.wordCount.toLocaleString()} words ·{' '}
                      {selectedFile.charCount.toLocaleString()} chars ·{' '}
                      {formatSize(selectedFile.size)} ·{' '}
                      {selectedFile.extractedAt.toLocaleString()}
                    </p>
                    {Object.entries(selectedFile.metadata).map(([k, v]) => (
                      <span key={k} className="text-slate-500 text-xs mr-3">
                        {k}: {String(v)}
                      </span>
                    ))}
                  </div>
                </div>

                {activeView === 'summary' ? (
                  <div>
                    {selectedFile.summary ? (
                      <>
                        <div className="flex items-center gap-1.5 mb-2">
                          <SparklesIcon className="w-4 h-4 text-aurora-cyan" />
                          <span className="text-aurora-cyan text-xs font-semibold uppercase tracking-wide">AI Summary</span>
                        </div>
                        <pre className="text-slate-200 text-sm whitespace-pre-wrap font-sans leading-relaxed">
                          {selectedFile.summary}
                        </pre>
                      </>
                    ) : (
                      <div className="flex items-center gap-2 text-slate-400 text-sm">
                        <InformationCircleIcon className="w-4 h-4" />
                        <span>AI summary not available (Ollama may be offline). Switch to Raw Text.</span>
                      </div>
                    )}
                  </div>
                ) : (
                  <div>
                    <div className="flex items-center gap-1.5 mb-2">
                      <DocumentTextIcon className="w-4 h-4 text-indigo-400" />
                      <span className="text-indigo-400 text-xs font-semibold uppercase tracking-wide">Extracted Text</span>
                    </div>
                    <pre className="text-slate-200 text-xs whitespace-pre-wrap font-mono leading-relaxed">
                      {selectedFile.extractedText || '(empty)'}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Quick Actions */}
      <div className="glass-morphism p-3 rounded-xl">
        <div className="flex items-center justify-between">
          <span className="text-xs text-slate-400">
            {scannedFiles.filter(f => !f.error).length} files scanned successfully
          </span>
          <div className="flex gap-2">
            <button
              onClick={() => { setScannedFiles([]); setSelectedFile(null); addNotification('Cleared scan history') }}
              className="px-3 py-1.5 bg-red-600/20 hover:bg-red-600/30 rounded-lg text-xs text-red-400 transition-colors"
            >
              Clear All
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
