'use client'

import React, { createContext, useContext, useState, useEffect, useCallback } from 'react'

interface User {
  id: string
  email: string
  name: string
  has_face?: boolean
  face_consent?: boolean
}

interface AuthState {
  user: User | null
  token: string | null
  loading: boolean
  isGuest: boolean
}

interface AuthContextType extends AuthState {
  login: (email: string, password: string) => Promise<{ok: boolean; error?: string}>
  signup: (name: string, email: string, password: string) => Promise<{ok: boolean; error?: string}>
  loginWithGoogle: (token: string, email: string, name: string) => Promise<{ok: boolean; error?: string}>
  loginWithFace: (descriptor: number[]) => Promise<{ok: boolean; error?: string; matchDistance?: number; bestDistance?: number}>
  registerFace: (descriptor: number[], consent: boolean) => Promise<{ok: boolean; error?: string}>
  deleteFaceData: () => Promise<{ok: boolean; error?: string}>
  logout: () => void
  refreshToken: () => Promise<void>
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000'

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<AuthState>({
    user: null,
    token: null,
    loading: true,
    isGuest: true,
  })

  // Restore session from localStorage on mount
  useEffect(() => {
    const saved = localStorage.getItem('arvos_token')
    if (saved) {
      // Verify token with backend
      fetch(`${API}/api/auth/me`, {
        headers: { Authorization: `Bearer ${saved}` }
      })
        .then(r => r.json())
        .then(d => {
          if (d.authenticated && d.user) {
            setState({ user: d.user, token: saved, loading: false, isGuest: false })
          } else {
            localStorage.removeItem('arvos_token')
            setState({ user: null, token: null, loading: false, isGuest: true })
          }
        })
        .catch(() => {
          localStorage.removeItem('arvos_token')
          setState({ user: null, token: null, loading: false, isGuest: true })
        })
    } else {
      setState({ user: null, token: null, loading: false, isGuest: true })
    }
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    try {
      const res = await fetch(`${API}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      })
      const data = await res.json()
      if (res.ok && data.token) {
        localStorage.setItem('arvos_token', data.token)
        setState({ user: data.user, token: data.token, loading: false, isGuest: false })
        return { ok: true }
      }
      return { ok: false, error: data.error || 'Login failed' }
    } catch {
      return { ok: false, error: 'Cannot reach server' }
    }
  }, [])

  const signup = useCallback(async (name: string, email: string, password: string) => {
    try {
      const res = await fetch(`${API}/api/auth/signup`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, email, password }),
      })
      const data = await res.json()
      if (res.ok && data.token) {
        localStorage.setItem('arvos_token', data.token)
        setState({ user: data.user, token: data.token, loading: false, isGuest: false })
        return { ok: true }
      }
      return { ok: false, error: data.error || 'Signup failed' }
    } catch {
      return { ok: false, error: 'Cannot reach server' }
    }
  }, [])

  const loginWithGoogle = useCallback(async (token: string, email: string, name: string) => {
    try {
      const res = await fetch(`${API}/api/auth/google`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token, email, name }),
      })
      const data = await res.json()
      if (res.ok && data.token) {
        localStorage.setItem('arvos_token', data.token)
        setState({ user: data.user, token: data.token, loading: false, isGuest: false })
        return { ok: true }
      }
      return { ok: false, error: data.error || 'Google login failed' }
    } catch {
      return { ok: false, error: 'Cannot reach server' }
    }
  }, [])

  const loginWithFace = useCallback(async (descriptor: number[]) => {
    try {
      const res = await fetch(`${API}/api/auth/face/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ face_descriptor: descriptor }),
      })
      const data = await res.json()
      if (res.ok && data.token) {
        localStorage.setItem('arvos_token', data.token)
        setState({ user: data.user, token: data.token, loading: false, isGuest: false })
        return { ok: true, matchDistance: data.match_distance }
      }
      return { ok: false, error: data.error || 'Face not recognized', bestDistance: data.best_distance }
    } catch {
      return { ok: false, error: 'Cannot reach server' }
    }
  }, [])

  const registerFace = useCallback(async (descriptor: number[], consent: boolean) => {
    if (!state.token) return { ok: false, error: 'Not authenticated' }
    try {
      const res = await fetch(`${API}/api/auth/face/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: state.token, face_descriptor: descriptor, consent }),
      })
      const data = await res.json()
      return { ok: res.ok, error: data.error }
    } catch {
      return { ok: false, error: 'Cannot reach server' }
    }
  }, [state.token])

  const deleteFaceData = useCallback(async () => {
    if (!state.token) return { ok: false, error: 'Not authenticated' }
    try {
      const res = await fetch(`${API}/api/auth/face/delete`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${state.token}` },
        body: JSON.stringify({}),
      })
      return { ok: res.ok }
    } catch {
      return { ok: false, error: 'Cannot reach server' }
    }
  }, [state.token])

  const logout = useCallback(async () => {
    const saved = localStorage.getItem('arvos_token')
    if (saved) {
      try {
        await fetch(`${API}/api/auth/logout`, {
          method: 'POST',
          headers: { Authorization: `Bearer ${saved}` }
        })
      } catch {}
    }
    localStorage.removeItem('arvos_token')
    // Fresh activity scope for the signed-out session: Recent Activity only
    // shows guest entries created from this moment on.
    try { sessionStorage.setItem('arvos_guest_since', new Date().toISOString()) } catch {}
    setState({ user: null, token: null, loading: false, isGuest: true })
  }, [])

  const refreshToken = useCallback(async () => {
    const saved = localStorage.getItem('arvos_token')
    if (!saved) return
    try {
      const res = await fetch(`${API}/api/auth/me`, { headers: { Authorization: `Bearer ${saved}` } })
      const d = await res.json()
      if (d.authenticated && d.user) {
        setState(s => ({ ...s, user: d.user, isGuest: false }))
      }
    } catch {}
  }, [])

  return (
    <AuthContext.Provider value={{ ...state, login, signup, loginWithGoogle, loginWithFace, registerFace, deleteFaceData, logout, refreshToken }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
