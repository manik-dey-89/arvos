'use client'

import { useState, useEffect, useCallback } from 'react'
import {
  ClockIcon,
  PlusIcon,
  TrashIcon,
  PencilIcon,
  XMarkIcon,
  MagnifyingGlassIcon,
  CpuChipIcon,
  CheckIcon
} from '@heroicons/react/24/outline'
import { motion } from 'framer-motion'
import { API_URL as API } from '@/lib/api'
import { logActivity } from './CommandHistory'

interface MemoryItem {
  id: string
  key: string
  value: string
  category: string
  created_at: string
  updated_at: string
}

interface MemoryPanelProps {
  addNotification: (message: string) => void
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = typeof window !== 'undefined' ? localStorage.getItem('arvos_token') : null
  const h: Record<string, string> = { 'Content-Type': 'application/json', ...extra }
  if (token) h['Authorization'] = `Bearer ${token}`
  return h
}

export function MemoryPanel({ addNotification }: MemoryPanelProps) {
  const [memories, setMemories] = useState<MemoryItem[]>([])
  const [loading, setLoading] = useState(true)
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('all')
  const [isAddingMemory, setIsAddingMemory] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [newMemory, setNewMemory] = useState({ key: '', value: '', category: 'general' })
  const [editMemory, setEditMemory] = useState({ key: '', value: '', category: 'general' })

  const categories = [
    { id: 'all',         name: 'All',         color: 'text-purple-400' },
    { id: 'personal',    name: 'Personal',    color: 'text-blue-400' },
    { id: 'work',        name: 'Work',        color: 'text-green-400' },
    { id: 'preferences', name: 'Preferences', color: 'text-yellow-400' },
    { id: 'important',   name: 'Important',   color: 'text-red-400' },
    { id: 'general',     name: 'General',     color: 'text-slate-400' },
  ]

  // ── Load memories from backend ────────────────────────────
  const loadMemories = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (searchQuery) params.set('search', searchQuery)
      if (selectedCategory !== 'all') params.set('category', selectedCategory)

      const r = await fetch(`${API}/api/memories?${params}`, { headers: authHeaders() })
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const d = await r.json()
      setMemories(d.memories ?? [])
    } catch (err: any) {
      addNotification(`Failed to load memories: ${err.message}`)
      logActivity('memory', 'Load memories', err.message || 'Backend unreachable', 'browser', 0, false)
    } finally {
      setLoading(false)
    }
  }, [searchQuery, selectedCategory, addNotification])

  useEffect(() => { loadMemories() }, [loadMemories])

  // ── Add ───────────────────────────────────────────────────
  const addMemory = async () => {
    if (!newMemory.key.trim() || !newMemory.value.trim()) {
      addNotification('Please fill in both key and value')
      return
    }
    try {
      const r = await fetch(`${API}/api/memories`, {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify(newMemory),
      })
      if (!r.ok) {
        const e = await r.json()
        throw new Error(e.error || `HTTP ${r.status}`)
      }
      const d = await r.json()
      setMemories(prev => [d.memory, ...prev])
      setNewMemory({ key: '', value: '', category: 'general' })
      setIsAddingMemory(false)
      addNotification(`Memory added: ${d.memory.key}`)
    } catch (err: any) {
      addNotification(`Failed to add memory: ${err.message}`)
      logActivity('memory', `Memory add: ${newMemory.key}`, err.message || 'Backend unreachable', 'browser', 0, false)
    }
  }

  // ── Update ────────────────────────────────────────────────
  const updateMemory = async () => {
    if (!editMemory.key.trim() || !editMemory.value.trim()) {
      addNotification('Please fill in both key and value')
      return
    }
    try {
      const r = await fetch(`${API}/api/memories/${editingId}`, {
        method: 'PUT',
        headers: authHeaders(),
        body: JSON.stringify(editMemory),
      })
      if (!r.ok) {
        const e = await r.json()
        throw new Error(e.error || `HTTP ${r.status}`)
      }
      setMemories(prev => prev.map(m =>
        m.id === editingId
          ? { ...m, ...editMemory, updated_at: new Date().toISOString() }
          : m
      ))
      setEditingId(null)
      setEditMemory({ key: '', value: '', category: 'general' })
      addNotification('Memory updated')
    } catch (err: any) {
      addNotification(`Failed to update memory: ${err.message}`)
      logActivity('memory', `Memory update: ${editMemory.key}`, err.message || 'Backend unreachable', 'browser', 0, false)
    }
  }

  // ── Delete ────────────────────────────────────────────────
  const deleteMemory = async (id: string) => {
    const memory = memories.find(m => m.id === id)
    try {
      const r = await fetch(`${API}/api/memories/${id}`, {
        method: 'DELETE',
        headers: authHeaders(),
      })
      if (!r.ok) {
        const e = await r.json()
        throw new Error(e.error || `HTTP ${r.status}`)
      }
      setMemories(prev => prev.filter(m => m.id !== id))
      addNotification(`Memory deleted: ${memory?.key}`)
    } catch (err: any) {
      addNotification(`Failed to delete memory: ${err.message}`)
      logActivity('memory', `Memory delete: ${memory?.key ?? id}`, err.message || 'Backend unreachable', 'browser', 0, false)
    }
  }

  // ── Clear all ─────────────────────────────────────────────
  const clearAllMemories = async () => {
    try {
      const r = await fetch(`${API}/api/memories`, {
        method: 'DELETE',
        headers: authHeaders(),
      })
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      setMemories([])
      addNotification('All memories cleared')
    } catch (err: any) {
      addNotification(`Failed to clear memories: ${err.message}`)
      logActivity('memory', 'Clear all memories', err.message || 'Backend unreachable', 'browser', 0, false)
    }
  }

  // ── Export ────────────────────────────────────────────────
  const exportMemories = () => {
    const dataStr = JSON.stringify(memories, null, 2)
    const blob = new Blob([dataStr], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'arvos-memories.json'
    a.click()
    URL.revokeObjectURL(url)
    addNotification('Memories exported successfully')
  }

  const startEdit = (memory: MemoryItem) => {
    setEditingId(memory.id)
    setEditMemory({ key: memory.key, value: memory.value, category: memory.category })
  }

  const cancelEdit = () => {
    setEditingId(null)
    setEditMemory({ key: '', value: '', category: 'general' })
  }

  const getCategoryColor = (category: string) => {
    return categories.find(c => c.id === category)?.color ?? 'text-slate-400'
  }

  const fmtDate = (iso: string) => {
    try { return new Date(iso).toLocaleDateString() } catch { return '' }
  }

  return (
    <div className="h-full flex flex-col space-y-6">
      {/* Header */}
      <div className="glass-morphism p-6 rounded-xl">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold text-purple-300">Memory Management</h3>
          <div className="flex items-center gap-2">
            <CpuChipIcon className="w-5 h-5 text-purple-400" />
            <span className="text-sm text-slate-400">{memories.length} memories</span>
          </div>
        </div>

        <div className="flex gap-3 mb-4">
          <div className="flex-1 relative">
            <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
              placeholder="Search memories..."
              className="w-full pl-10 pr-4 py-3 bg-slate-800/50 border border-slate-600/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-purple-500 text-white placeholder-slate-400"
            />
          </div>
          <button
            onClick={() => setIsAddingMemory(true)}
            className="px-4 py-3 bg-gradient-to-r from-blue-600 to-purple-600 rounded-xl hover:from-blue-700 hover:to-purple-700 transition-all font-semibold flex items-center gap-2"
          >
            <PlusIcon className="w-4 h-4" />
            Add Memory
          </button>
        </div>

        {/* Category Filter */}
        <div className="flex flex-wrap gap-2">
          {categories.map(category => (
            <button
              key={category.id}
              onClick={() => setSelectedCategory(category.id)}
              className={`px-3 py-1 rounded-lg transition-all ${
                selectedCategory === category.id
                  ? 'bg-purple-600/20 text-purple-400 border border-purple-500/30'
                  : 'text-slate-400 hover:text-white hover:bg-slate-700/50'
              }`}
            >
              {category.name}
            </button>
          ))}
        </div>
      </div>

      {/* Add Memory Form */}
      {isAddingMemory && (
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass-morphism p-6 rounded-xl"
        >
          <h4 className="font-semibold text-purple-300 mb-4">Add New Memory</h4>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">Key</label>
              <input
                type="text"
                value={newMemory.key}
                onChange={e => setNewMemory(prev => ({ ...prev, key: e.target.value }))}
                placeholder="e.g. Favorite Color"
                className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white placeholder-slate-400"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">Value</label>
              <textarea
                value={newMemory.value}
                onChange={e => setNewMemory(prev => ({ ...prev, value: e.target.value }))}
                placeholder="e.g. Blue"
                className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white placeholder-slate-400 resize-none"
                rows={3}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">Category</label>
              <select
                value={newMemory.category}
                onChange={e => setNewMemory(prev => ({ ...prev, category: e.target.value }))}
                className="w-full px-4 py-2 bg-slate-800/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
              >
                {categories.filter(c => c.id !== 'all').map(c => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div className="flex gap-3">
              <button
                onClick={addMemory}
                className="px-4 py-2 bg-gradient-to-r from-blue-600 to-purple-600 rounded-lg hover:from-blue-700 hover:to-purple-700 transition-all font-semibold"
              >
                Add Memory
              </button>
              <button
                onClick={() => { setIsAddingMemory(false); setNewMemory({ key: '', value: '', category: 'general' }) }}
                className="px-4 py-2 bg-slate-700/50 rounded-lg hover:bg-slate-600/50 transition-colors"
              >
                Cancel
              </button>
            </div>
          </div>
        </motion.div>
      )}

      {/* Memories List */}
      <div className="flex-1 glass-morphism p-6 rounded-xl overflow-hidden">
        <div className="overflow-y-auto h-full">
          {loading ? (
            <div className="text-center py-12">
              <div className="w-8 h-8 border-2 border-purple-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
              <p className="text-slate-400 text-sm">Loading memories…</p>
            </div>
          ) : memories.length === 0 ? (
            <div className="text-center py-12">
              <CpuChipIcon className="w-16 h-16 text-slate-600 mx-auto mb-4" />
              <p className="text-slate-400">No memories found</p>
              <p className="text-slate-500 text-sm mt-2">Add your first memory to get started</p>
            </div>
          ) : (
            <div className="space-y-3">
              {memories.map((memory, index) => (
                <motion.div
                  key={memory.id}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.04 }}
                  className="bg-slate-800/50 rounded-lg p-4"
                >
                  {editingId === memory.id ? (
                    <div className="space-y-3">
                      <input
                        type="text"
                        value={editMemory.key}
                        onChange={e => setEditMemory(prev => ({ ...prev, key: e.target.value }))}
                        className="w-full px-3 py-2 bg-slate-700/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                      />
                      <textarea
                        value={editMemory.value}
                        onChange={e => setEditMemory(prev => ({ ...prev, value: e.target.value }))}
                        className="w-full px-3 py-2 bg-slate-700/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white resize-none"
                        rows={2}
                      />
                      <select
                        value={editMemory.category}
                        onChange={e => setEditMemory(prev => ({ ...prev, category: e.target.value }))}
                        className="w-full px-3 py-2 bg-slate-700/50 border border-slate-600/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                      >
                        {categories.filter(c => c.id !== 'all').map(c => (
                          <option key={c.id} value={c.id}>{c.name}</option>
                        ))}
                      </select>
                      <div className="flex gap-2">
                        <button
                          onClick={updateMemory}
                          className="px-3 py-1 bg-green-600/20 hover:bg-green-600/30 rounded-lg text-green-400 transition-colors flex items-center gap-1"
                        >
                          <CheckIcon className="w-4 h-4" /> Save
                        </button>
                        <button
                          onClick={cancelEdit}
                          className="px-3 py-1 bg-red-600/20 hover:bg-red-600/30 rounded-lg text-red-400 transition-colors flex items-center gap-1"
                        >
                          <XMarkIcon className="w-4 h-4" /> Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-start justify-between">
                      <div className="flex-1">
                        <div className="flex items-center gap-3 mb-2">
                          <h5 className="font-semibold text-white">{memory.key}</h5>
                          <span className={`px-2 py-1 text-xs rounded-full bg-slate-700/50 ${getCategoryColor(memory.category)}`}>
                            {memory.category}
                          </span>
                        </div>
                        <p className="text-slate-300 mb-2">{memory.value}</p>
                        <div className="flex items-center gap-4 text-xs text-slate-500">
                          <div className="flex items-center gap-1">
                            <ClockIcon className="w-3 h-3" />
                            <span>Created: {fmtDate(memory.created_at)}</span>
                          </div>
                          {memory.updated_at !== memory.created_at && (
                            <span>Updated: {fmtDate(memory.updated_at)}</span>
                          )}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => startEdit(memory)}
                          className="p-2 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg transition-colors"
                          title="Edit memory"
                        >
                          <PencilIcon className="w-4 h-4 text-blue-400" />
                        </button>
                        <button
                          onClick={() => deleteMemory(memory.id)}
                          className="p-2 bg-slate-700/50 hover:bg-red-600/30 rounded-lg transition-colors"
                          title="Delete memory"
                        >
                          <TrashIcon className="w-4 h-4 text-red-400" />
                        </button>
                      </div>
                    </div>
                  )}
                </motion.div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Actions */}
      <div className="glass-morphism p-4 rounded-xl">
        <div className="flex items-center justify-between">
          <h4 className="text-sm font-semibold text-purple-300">Memory Actions</h4>
          <div className="flex gap-2">
            <button
              onClick={exportMemories}
              disabled={memories.length === 0}
              className="px-3 py-1 bg-blue-600/20 hover:bg-blue-600/30 rounded-lg text-xs text-blue-400 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Export
            </button>
            <button
              onClick={clearAllMemories}
              disabled={memories.length === 0}
              className="px-3 py-1 bg-red-600/20 hover:bg-red-600/30 rounded-lg text-xs text-red-400 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Clear All
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
