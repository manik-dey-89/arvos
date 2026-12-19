'use client'

import { useState, useEffect, useCallback } from 'react'
import {
  FolderOpenIcon,
  FolderPlusIcon,
  TrashIcon,
  CheckCircleIcon,
  ExclamationCircleIcon,
  ArrowPathIcon,
  ShieldCheckIcon,
  InformationCircleIcon
} from '@heroicons/react/24/outline'
import { motion, AnimatePresence } from 'framer-motion'

interface FolderPermissionsProps {
  addNotification: (message: string) => void
}

import { API_URL as API_BASE, authHeaders } from '@/lib/api'
import { logActivity } from './CommandHistory'

export function FolderPermissions({ addNotification }: FolderPermissionsProps) {
  const [folders, setFolders] = useState<string[]>([])
  const [newPath, setNewPath] = useState('')
  const [loading, setLoading] = useState(false)
  const [actionId, setActionId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const loadFolders = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch(`${API_BASE}/api/folders`, { headers: authHeaders() })
      const data = await res.json()
      if (res.ok) {
        setFolders(data.folders || [])
      } else {
        setError(data.error || 'Failed to load folders')
      }
    } catch {
      setError('Backend unreachable. Make sure the backend server is running.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadFolders()
  }, [loadFolders])

  const addFolder = async () => {
    const path = newPath.trim()
    if (!path) return
    setActionId('add')
    setError(null)
    try {
      const res = await fetch(`${API_BASE}/api/folders`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ path }),
      })
      const data = await res.json()
      if (res.ok) {
        setFolders(data.folders || [])
        setNewPath('')
        addNotification(`✅ Authorized: ${path}`)
      } else {
        setError(data.error || 'Failed to add folder')
        addNotification(`❌ ${data.error || 'Could not authorize folder'}`)
        logActivity('folder', `Authorize folder: ${path}`, data.error || `HTTP ${res.status}`, 'browser', 0, false)
      }
    } catch (err: any) {
      setError('Backend unreachable.')
      addNotification('❌ Backend unreachable')
      logActivity('folder', `Authorize folder: ${path}`, err?.message || 'Backend unreachable', 'browser', 0, false)
    } finally {
      setActionId(null)
    }
  }

  const removeFolder = async (folder: string) => {
    setActionId(folder)
    setError(null)
    try {
      const res = await fetch(`${API_BASE}/api/folders`, {
        method: 'DELETE',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ path: folder }),
      })
      const data = await res.json()
      if (res.ok) {
        setFolders(data.folders || [])
        addNotification(`🗑️ Revoked access: ${folder}`)
      } else {
        setError(data.error || 'Failed to remove folder')
        logActivity('folder', `Revoke folder: ${folder}`, data.error || `HTTP ${res.status}`, 'browser', 0, false)
      }
    } catch (err: any) {
      setError('Backend unreachable.')
      logActivity('folder', `Revoke folder: ${folder}`, err?.message || 'Backend unreachable', 'browser', 0, false)
    } finally {
      setActionId(null)
    }
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="glass-morphism p-5 rounded-xl">
        <div className="flex items-center gap-2 mb-1">
          <ShieldCheckIcon className="w-5 h-5 text-green-400" />
          <h3 className="text-lg font-semibold text-purple-300">Folder Permissions</h3>
        </div>
        <p className="text-xs text-slate-400 leading-relaxed">
          ARVOS only searches for files inside folders you explicitly authorize here.
          No other directory is ever accessed. You can add, remove, or revoke any folder at any time.
        </p>
      </div>

      {/* Add folder */}
      <div className="glass-morphism p-5 rounded-xl">
        <h4 className="text-sm font-semibold text-purple-300 mb-3">Authorize a New Folder</h4>
        <div className="flex gap-2">
          <div className="flex-1 relative">
            <FolderOpenIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              value={newPath}
              onChange={e => setNewPath(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && addFolder()}
              placeholder="e.g. C:\Users\YourName\Music"
              className="w-full pl-9 pr-4 py-2.5 bg-slate-800/50 border border-slate-600/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-green-500 text-white placeholder-slate-400 text-sm font-mono"
            />
          </div>
          <button
            onClick={addFolder}
            disabled={!newPath.trim() || actionId === 'add'}
            className="px-4 py-2.5 bg-gradient-to-r from-green-600 to-emerald-600 rounded-xl hover:from-green-500 hover:to-emerald-500 transition-all text-white text-sm font-semibold disabled:opacity-50 flex items-center gap-1.5"
          >
            {actionId === 'add'
              ? <ArrowPathIcon className="w-4 h-4 animate-spin" />
              : <FolderPlusIcon className="w-4 h-4" />
            }
            Authorize
          </button>
        </div>

        <div className="mt-3 p-3 bg-slate-800/30 rounded-lg flex items-start gap-2">
          <InformationCircleIcon className="w-4 h-4 text-blue-400 flex-shrink-0 mt-0.5" />
          <p className="text-xs text-slate-400">
            Windows example paths: <span className="text-slate-300 font-mono">C:\Users\YourName\Music</span>,{' '}
            <span className="text-slate-300 font-mono">D:\Movies</span>,{' '}
            <span className="text-slate-300 font-mono">E:\Downloads</span>.
            The folder must exist on the server's file system.
          </p>
        </div>

        {error && (
          <div className="mt-3 flex items-center gap-2 text-red-400 text-sm">
            <ExclamationCircleIcon className="w-4 h-4 flex-shrink-0" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {/* Authorized folders list */}
      <div className="glass-morphism p-5 rounded-xl">
        <div className="flex items-center justify-between mb-3">
          <h4 className="text-sm font-semibold text-purple-300">
            Authorized Folders ({folders.length})
          </h4>
          <button
            onClick={loadFolders}
            disabled={loading}
            className="p-1.5 bg-slate-700/50 hover:bg-slate-700 rounded-lg transition-colors"
            title="Refresh"
          >
            <ArrowPathIcon className={`w-4 h-4 text-slate-400 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-8">
            <ArrowPathIcon className="w-6 h-6 text-purple-400 animate-spin" />
          </div>
        ) : folders.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-10 text-slate-500">
            <FolderOpenIcon className="w-12 h-12 mb-3 opacity-40" />
            <p className="text-sm">No folders authorized yet</p>
            <p className="text-xs mt-1 opacity-70">Add a folder above to allow ARVOS to search it</p>
          </div>
        ) : (
          <AnimatePresence>
            <div className="space-y-2">
              {folders.map(folder => (
                <motion.div
                  key={folder}
                  initial={{ opacity: 0, x: -10 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: 10 }}
                  className="flex items-center gap-3 p-3 bg-slate-800/50 rounded-xl"
                >
                  <CheckCircleIcon className="w-5 h-5 text-green-400 flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-white text-sm font-mono truncate">{folder}</p>
                    <p className="text-slate-500 text-xs">Full recursive access granted</p>
                  </div>
                  <button
                    onClick={() => removeFolder(folder)}
                    disabled={actionId === folder}
                    className="p-1.5 bg-red-600/20 hover:bg-red-600/30 rounded-lg text-red-400 transition-colors disabled:opacity-50 flex-shrink-0"
                    title="Revoke access"
                  >
                    {actionId === folder
                      ? <ArrowPathIcon className="w-4 h-4 animate-spin" />
                      : <TrashIcon className="w-4 h-4" />
                    }
                  </button>
                </motion.div>
              ))}
            </div>
          </AnimatePresence>
        )}
      </div>
    </div>
  )
}
