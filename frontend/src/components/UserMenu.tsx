'use client'

import { useState, useRef, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { useAuth } from '@/contexts/AuthContext'
import { toast } from 'react-hot-toast'
import {
  UserCircleIcon,
  ArrowRightOnRectangleIcon,
  FaceSmileIcon,
  TrashIcon,
  ChevronDownIcon,
  ShieldCheckIcon,
  Cog6ToothIcon
} from '@heroicons/react/24/outline'

interface UserMenuProps {
  onOpenAuth: (mode: 'login' | 'signup' | 'face-enroll') => void
}

export function UserMenu({ onOpenAuth }: UserMenuProps) {
  const { user, token, logout, deleteFaceData, isGuest } = useAuth()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  if (isGuest || !user) {
    return (
      <div className="flex gap-2">
        <button onClick={() => onOpenAuth('signup')}
          className="px-3 py-1.5 bg-indigo-600/20 hover:bg-indigo-600/30 border border-indigo-500/30 rounded-lg text-xs text-indigo-300 transition-all"
        >
          Sign Up
        </button>
        <button onClick={() => onOpenAuth('login')}
          className="px-3 py-1.5 bg-slate-700/50 hover:bg-slate-600/50 rounded-lg text-xs text-slate-300 transition-all"
        >
          Sign In
        </button>
      </div>
    )
  }

  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen(v => !v)}
        className="flex items-center gap-2 px-3 py-1.5 bg-slate-800/60 hover:bg-slate-700/60 rounded-lg transition-colors"
      >
        <div className="w-6 h-6 rounded-full bg-gradient-to-br from-indigo-500 to-purple-500 flex items-center justify-center text-white text-xs font-bold">
          {user.name?.[0]?.toUpperCase() || 'U'}
        </div>
        <span className="text-sm text-slate-200 max-w-[100px] truncate">{user.name || 'User'}</span>
        <ChevronDownIcon className="w-3.5 h-3.5 text-slate-500" />
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.15 }}
            className="absolute right-0 mt-2 w-56 glass-morphism rounded-xl shadow-2xl overflow-hidden z-50"
          >
            {/* User info */}
            <div className="px-4 py-3 border-b border-slate-700/50">
              <p className="text-sm font-medium text-white truncate">{user.name}</p>
              <p className="text-xs text-slate-400 truncate">{user.email}</p>
              {user.has_face && (
                <span className="inline-flex items-center gap-1 mt-1 text-[10px] text-indigo-400">
                  <FaceSmileIcon className="w-3 h-3" /> Face ID enabled
                </span>
              )}
            </div>

            {/* Actions */}
            <div className="p-1">
              {/* Enroll face biometric */}
              {!user.has_face && (
                <button onClick={() => { onOpenAuth('face-enroll'); setOpen(false) }}
                  className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-slate-300 hover:bg-slate-700/50 transition-colors"
                >
                  <FaceSmileIcon className="w-4 h-4 text-indigo-400" />
                  Add Face Biometric
                </button>
              )}

              {/* Delete face data */}
              {user.has_face && (
                <button onClick={async () => {
                  if (!confirm('Delete your face biometric data? You can re-enroll anytime.')) return
                  const result = await deleteFaceData()
                  if (result.ok) toast.success('Face biometric data deleted')
                  else toast.error('Failed to delete face data')
                }}
                  className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-red-400 hover:bg-red-600/20 transition-colors"
                >
                  <TrashIcon className="w-4 h-4" />
                  Delete Face Data
                </button>
              )}

              {/* Sign out */}
              <button onClick={() => { logout(); setOpen(false); toast.success('Signed out') }}
                className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-slate-300 hover:bg-slate-700/50 transition-colors"
              >
                <ArrowRightOnRectangleIcon className="w-4 h-4 text-slate-400" />
                Sign Out
              </button>
            </div>

            <div className="px-4 py-2 border-t border-slate-700/50 flex items-center gap-1 text-[10px] text-slate-500">
              <ShieldCheckIcon className="w-3 h-3" />
              Data encrypted & isolated
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
